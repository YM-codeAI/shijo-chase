"""v6.16 試作（?map=fict3d）：焼き付けた街を game/fict3d/ に書き出す（build.py の export から呼ぶ。Blender の中で動く）
- city.glb：形だけ（Draco で圧縮）。TEXCOORD_0＝絵の座標（素材ごとに繰り返す。看板はアトラスの座標）、TEXCOORD_1＝ライトマップの座標、
  COLOR_0＝(色味 r, g, b, 素材の番号/31)。材質は持たない（ゲームのシェーダーで描く）
- テクスチャ（PC 用 *_pc.jpg・スマホ用 *_sp.jpg）：atlas（素材 16 種を 4×4 に並べる）、lm<k>（ライトマップ）、signs（看板）、sky（空）
- meta.json：ライトマップの明るさの倍率、ページ数など。wires.json：電線
"""
import os, json, math, shutil
import bpy, numpy as np

D = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(D, "out"); ROOT = os.path.dirname(D); GAME = os.path.join(ROOT, "game", "fict3d"); ASSETS = os.path.join(D, "assets")
TILE_PAD = 32 / 1024   # アトラスの1枚の周りの余白（割合）

def log(*a): print("[export]", *a, flush=True)

def srgb(x): x = np.clip(x, 0, 1); return np.where(x > 0.0031308, 1.055 * np.power(x, 1 / 2.4) - 0.055, x * 12.92)
def lin(x): return np.where(x > 0.04045, ((x + 0.055) / 1.055) ** 2.4, x / 12.92)

def save_rgb(arr, path, quality=85):
    """arr：(H, W, 3) の sRGB 0〜1（行 0 が下＝Blender の並び）"""
    H, W = arr.shape[:2]
    im = bpy.data.images.new("tmp_save", W, H); im.pixels.foreach_set(np.concatenate([arr.astype(np.float32), np.ones((H, W, 1), np.float32)], 2).ravel())
    im.filepath_raw = path; im.file_format = "JPEG"
    try: im.save(filepath=path, quality=quality)
    except TypeError: im.save()
    bpy.data.images.remove(im)
    return os.path.getsize(path)

def load_arr(path, size=None):
    im = bpy.data.images.load(path)
    if size and tuple(im.size) != tuple(size): im.scale(*size)
    W, H = im.size; a = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)
    bpy.data.images.remove(im); return a

def resize(a, W, H):
    im = bpy.data.images.new("tmp_rs", a.shape[1], a.shape[0], float_buffer=True)
    b = a if a.shape[2] == 4 else np.concatenate([a, np.ones(a.shape[:2] + (1,), np.float32)], 2)
    im.pixels.foreach_set(b.astype(np.float32).ravel()); im.scale(W, H)
    r = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)[:, :, :a.shape[2]]; bpy.data.images.remove(im); return r

def atlas(T):
    """素材の絵（彩度と明るさをそろえたもの）に AO を少し掛け、1枚 T px の 4×4 に並べる。周りは繰り返しで埋める（ミップマップのにじみ対策）"""
    from citygen import MATS
    A = np.zeros((T * 4, T * 4, 3), np.float32); pad = int(round(T * TILE_PAD)); inner = T - 2 * pad
    for i, m in enumerate(MATS[:16]):
        name, asset = m[0], m[1]
        a = load_arr(os.path.join(OUT, "tex", name + ".png"), (inner, inner))[:, :, :3]
        ao = load_arr(os.path.join(ASSETS, asset, "ao.jpg"), (inner, inner))[:, :, :1]
        a = srgb(lin(a) * np.power(np.clip(ao, 0.05, 1), 0.6))
        idx = (np.arange(T) - pad) % inner
        tile = a[idx][:, idx]
        r, c = i // 4, i % 4
        A[r * T:(r + 1) * T, c * T:(c + 1) * T] = tile   # 行 0 が下：番号 0〜3 が一番下の段
    return A

def lightmaps(name="lm_p%d.exr"):
    sc = bpy.context.scene; npg = int(sc.get("npages", 1)); arrs = []
    for k in range(npg):
        a = load_arr(os.path.join(OUT, name % k))[:, :, :3]
        # 少しだけぼかす（焼き付けの粒を減らす。chart の周りは 3px 以上の余白と広げた縁がある）
        b = a.copy()
        for ax in (0, 1):
            b = (np.roll(b, 1, ax) + 2 * b + np.roll(b, -1, ax)) / 4
        arrs.append(b)
    allv = np.concatenate([x.reshape(-1, 3) for x in arrs]); v = allv.max(1); v = v[v > 1e-4]
    scale = float(np.percentile(v, 99.7)) / 0.95
    log("lightmap scale", scale)
    return arrs, scale

def sky_image():
    im = bpy.data.images.load(os.path.join(ASSETS, "kloofendal_overcast_puresky", "sky_4k.hdr")); im.scale(2048, 1024)
    a = np.array(im.pixels[:], dtype=np.float32).reshape(1024, 2048, 4)[:, :, :3]; bpy.data.images.remove(im)
    import build
    a = a * build.SKY_STRENGTH * (2 ** build.EXPOSURE)
    hor = a[500:540].reshape(-1, 3).mean(0)
    return srgb(a), hor

def geometry(path):
    """ページ×区画ごとに本体と詳細をまとめ、色の属性に素材の番号を入れて glb に書き出す"""
    sc = bpy.context.scene
    groups = {}
    for o in sc.objects:
        if o.type == "MESH" and o.name[:1] == "P" and "page" in o: groups.setdefault(o.name[:-2], []).append(o)
    bpy.ops.object.select_all(action="DESELECT")
    outs = []
    for key, obs in sorted(groups.items()):
        cps = []
        for o in obs:
            c = o.copy(); c.data = o.data.copy(); sc.collection.objects.link(c); cps.append(c)
        bpy.ops.object.select_all(action="DESELECT")
        for c in cps: c.select_set(True)
        bpy.context.view_layer.objects.active = cps[0]
        if len(cps) > 1: bpy.ops.object.join()
        ob = bpy.context.view_layer.objects.active; me = ob.data; ob.name = "G_" + key
        # 素材の番号 → 色の属性の a
        mids = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get("material_index", mids)
        tot = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get("loop_total", tot)
        lm = np.repeat(mids, tot).astype(np.float32)
        col = np.zeros(len(me.loops) * 4, np.float32); me.color_attributes["Col"].data.foreach_get("color", col); col = col.reshape(-1, 4)
        col[:, 3] = lm / 31.0
        me.color_attributes.remove(me.color_attributes["Col"])
        ca = me.color_attributes.new("Col", "BYTE_COLOR", "CORNER"); ca.data.foreach_set("color", col.ravel()); me.color_attributes.active_color = ca
        for nm in ("age", "drip"):
            if nm in me.attributes: me.attributes.remove(me.attributes[nm])
        me.materials.clear()
        outs.append(ob)
    bpy.ops.object.select_all(action="DESELECT")
    for o in outs: o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=False, export_texcoords=True, export_normals=True,
                              export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7, export_draco_position_quantization=14,
                              export_draco_normal_quantization=7, export_draco_texcoord_quantization=16, export_draco_color_quantization=8,
                              export_vertex_color="ACTIVE", export_materials="NONE", export_cameras=False, export_lights=False, export_yup=True)
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in outs)
    return len(outs), tris

def run():
    import build
    os.makedirs(GAME, exist_ok=True); meta = {}
    sizes = {}
    # テクスチャ：PC（大）とスマホ（小）
    A = atlas(1024)
    sizes["atlas_pc.jpg"] = save_rgb(A, os.path.join(GAME, "atlas_pc.jpg"), 88)
    sizes["atlas_sp.jpg"] = save_rgb(resize(A, 2048, 2048), os.path.join(GAME, "atlas_sp.jpg"), 85)
    arrs, scale = lightmaps(); meta["lmScale"] = scale; meta["pages"] = len(arrs)
    for k, a in enumerate(arrs):
        e = srgb(a / scale); H, W = e.shape[:2]
        sizes["lm%d_pc.jpg" % k] = save_rgb(e, os.path.join(GAME, "lm%d_pc.jpg" % k), 88)
        sizes["lm%d_sp.jpg" % k] = save_rgb(resize(e, W // 2, H // 2), os.path.join(GAME, "lm%d_sp.jpg" % k), 85)
    s = load_arr(os.path.join(OUT, "signs.png"))[:, :, :3]; H, W = s.shape[:2]
    sizes["signs_pc.jpg"] = save_rgb(s, os.path.join(GAME, "signs_pc.jpg"), 88)
    sizes["signs_sp.jpg"] = save_rgb(resize(s, W // 2, H // 2), os.path.join(GAME, "signs_sp.jpg"), 85)
    sk, hor = sky_image(); meta["horizon"] = [float(x) for x in hor]
    sizes["sky_pc.jpg"] = save_rgb(sk, os.path.join(GAME, "sky_pc.jpg"), 85)
    sizes["sky_sp.jpg"] = save_rgb(resize(sk, 1024, 512), os.path.join(GAME, "sky_sp.jpg"), 80)
    meta["exposure"] = build.EXPOSURE; meta["tilePad"] = TILE_PAD
    # v6.21 段階4：晴れ（bake sun があれば）。明るさは「上位 0.3% の明るさが 1.8」になるように露出を合わせ、空の絵も同じ露出で書き出す
    if os.path.exists(os.path.join(OUT, "lm_sun_p0.exr")) and os.path.exists(os.path.join(OUT, "sky_sun.exr")):
        sarrs, raw = lightmaps("lm_sun_p%d.exr"); e = 1.8 / (raw * 0.95); out_scale = 1.9
        for k, a in enumerate(sarrs):
            enc = srgb(a * e / out_scale); H, W = enc.shape[:2]
            sizes["lm%d_sun_pc.jpg" % k] = save_rgb(enc, os.path.join(GAME, "lm%d_sun_pc.jpg" % k), 88)
            sizes["lm%d_sun_sp.jpg" % k] = save_rgb(resize(enc, W // 2, H // 2), os.path.join(GAME, "lm%d_sun_sp.jpg" % k), 85)
        sky = load_arr(os.path.join(OUT, "sky_sun.exr"))[:, :, :3] * e
        hor = sky[500:540].reshape(-1, 3).mean(0)
        sizes["sky_sun_pc.jpg"] = save_rgb(srgb(sky), os.path.join(GAME, "sky_sun_pc.jpg"), 85)
        sizes["sky_sun_sp.jpg"] = save_rgb(resize(srgb(sky), 1024, 512), os.path.join(GAME, "sky_sun_sp.jpg"), 80)
        sj = json.load(open(os.path.join(OUT, "sun.json")))
        meta["sun"] = {"lmScale": out_scale, "horizon": [float(x) for x in hor], "dir": sj["dir"], "exposure": e}
        log("sun exposure", e)
    n, tris = geometry(os.path.join(GAME, "city.glb")); sizes["city.glb"] = os.path.getsize(os.path.join(GAME, "city.glb"))
    meta["objects"] = n; meta["triangles"] = tris
    w = json.load(open(os.path.join(OUT, "wires.json")))
    json.dump({"wires": [[[round(c, 2) for c in p] for p in ws] for ws in w["wires"]]}, open(os.path.join(GAME, "wires.json"), "w"), separators=(",", ":"))
    sizes["wires.json"] = os.path.getsize(os.path.join(GAME, "wires.json"))
    meta["sizes"] = sizes
    json.dump(meta, open(os.path.join(GAME, "meta.json"), "w"), indent=1)
    log(json.dumps(meta))
