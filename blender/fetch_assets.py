"""v6.16 試作（?map=fict3d）：Blender で使う CC0 素材を Poly Haven から取ってくる（登録不要・無料。https://polyhaven.com/license）
使い方：python -I blender/fetch_assets.py
- blender/assets/<名前>/ に 2K の JPG（色・法線（OpenGL）・粗さ・AO）と、空の HDRI（4K）を置く。Git には入れない（.gitignore）
- md5 をサイトの値と照らし合わせる。もう取ってあるファイルは取り直さない
- 素材の一覧と出典は CREDITS.md にも書く（ここを変えたら CREDITS.md も直す）
"""
import hashlib, json, os, sys, urllib.request

UA = {"User-Agent": "fict3d-asset-fetch"}
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
# 名前 → 使いみち（blender/city.py の MATS と合わせる）
TEXTURES = {
    "asphalt_02": "車道のアスファルト",
    "road_damaged_clean": "補修跡のあるアスファルト（継ぎはぎ）",
    "interlocking_concrete_pavers": "歩道のブロック",
    "concrete_floor_02": "側溝・縁石・駐車場の土間",
    "rectangular_facade_tiles": "ビルの外壁タイル（濃い色）",
    "rectangular_facade_tiles_02": "マンションの外壁タイル",
    "concrete_wall_008": "打ち放し・塗装コンクリートの外壁",
    "white_plaster_rough_02": "モルタル・漆喰の壁",
    "beige_wall_001": "塗り壁（家・雑居ビルの側面）",
    "corrugated_iron_02": "トタンの波板",
    "painted_metal_shutter": "シャッター",
    "weathered_planks": "町家の板壁・格子（古い木）",
    "japanese_cedar_planks": "町家の新しめの木部",
    "square_tiled_wall": "銭湯・コンビニの小さなタイル",
    "metal_plate": "金属の小物（電柱の足元・ふた・箱）",
    "grey_roof_tiles_02": "屋根の素材（瓦の色ムラ）",
}
HDRIS = {"kloofendal_overcast_puresky": "曇り空（光と背景）"}
MAPS = {"Diffuse": "diff", "nor_gl": "nor", "Rough": "rough", "AO": "ao"}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r: return r.read()

def fetch(url, md5, path):
    if os.path.exists(path) and hashlib.md5(open(path, "rb").read()).hexdigest() == md5: return "skip"
    b = get(url)
    if hashlib.md5(b).hexdigest() != md5: raise RuntimeError("md5 mismatch " + url)
    open(path, "wb").write(b); return len(b)

def main():
    os.makedirs(ROOT, exist_ok=True); meta = {}
    for name in list(TEXTURES) + list(HDRIS):
        info = json.loads(get("https://api.polyhaven.com/info/" + name)); files = json.loads(get("https://api.polyhaven.com/files/" + name))
        d = os.path.join(ROOT, name); os.makedirs(d, exist_ok=True)
        meta[name] = {"name": info["name"], "authors": list(info.get("authors", {})), "dimensions_mm": info.get("dimensions"), "url": "https://polyhaven.com/a/" + name}
        if name in HDRIS:
            f = files["hdri"]["4k"]["hdr"]; r = fetch(f["url"], f["md5"], os.path.join(d, "sky_4k.hdr")); print(name, "hdr", r); continue
        for k, short in MAPS.items():
            f = files[k]["2k"]["jpg"]; r = fetch(f["url"], f["md5"], os.path.join(d, short + ".jpg")); print(name, short, r)
    json.dump(meta, open(os.path.join(ROOT, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
