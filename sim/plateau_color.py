"""v6.7 試作（tex-trial）：PLATEAU の写真テクスチャから、建物ごとの代表色（壁と屋根）だけを取り出す。
写真そのものは配信しない。ゲームの外壁は今の手描き（窓明かりつき）のまま、頂点の色だけをこの色にする（export_plateau.py が読む）。

使い方（順に。どれも何度実行しても同じ結果）：
  python -I sim/plateau_color.py parse   … 区画の CityGML から、LOD2 の建物の壁・屋根の面のテクスチャ座標を読む → plateau/raw/color/parsed.json
  python -I sim/plateau_color.py fetch   … 使う画像だけを PLATEAU の zip から HTTP の範囲指定で取り出す → plateau/raw/color/src/
  powershell -NoProfile -ExecutionPolicy Bypass -File sim/plateau_sample.ps1
                                         … 画像を 64px 以内に縮めた画素（B, G, R）を書き出す → plateau/raw/color/samples.bin・samples.json
  python -I sim/plateau_color.py color   … 建物ごとの代表色 → sim/plateau_colors.json
  そのあと export_plateau.py を実行し直す

代表色の決め方：壁（または屋根）の面の uv の中にある画素を集め、明るさの下半分（影）と上 5%（反射・白飛び）を除いて平均する。
写真ごとの明るさの違いは、明るさを狭い範囲に縮めて補正する（色合いは残し、少しだけ鮮やかにする）。
出典：3D都市モデル（Project PLATEAU）京都市（2025年度）（国土交通省）を加工して作成, PDL1.0
"""
import sys, os, json, math, struct, glob
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "plateau", "raw"); WORK = os.path.join(RAW, "color"); SRCIMG = os.path.join(WORK, "src")
MESHES = ["52354600", "52354601", "52354610"]
LAT0 = 35.0035; MX = 111320 * math.cos(math.radians(LAT0)); MY = 110574
def xy(lat, lon): return ((lon - 135.762) * MX, (lat - LAT0) * MY)
G = "{http://www.opengis.net/gml}"; Bn = "{http://www.opengis.net/citygml/building/2.0}"; APP = "{http://www.opengis.net/citygml/appearance/2.0}"

def jdump(o, fn):
    os.makedirs(os.path.dirname(fn), exist_ok=True)
    json.dump(o, open(fn, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

def newell(P):
    n = [0.0, 0.0, 0.0]
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2]); n[1] += (a[2] - b[2]) * (a[0] + b[0]); n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n

# ---------- parse ----------
def parse():
    out = {}; stat = {"bldg": 0, "W": 0, "R": 0, "uv": 0}
    for m in MESHES:
        fn = os.path.join(RAW, f"{m}_bldg_6697_op.gml")
        rings = {}   # ring id → (建物, 壁か屋根か)
        for ev, el in ET.iterparse(fn, events=("end",)):
            if el.tag == Bn + "Building":
                bid = el.get(G + "id"); got = False
                for bb in el.findall(Bn + "boundedBy"):
                    for s in bb:
                        t = s.tag.split("}")[1]; m2 = s.find(Bn + "lod2MultiSurface")
                        if m2 is None or t == "GroundSurface": continue
                        for poly in m2.iter(G + "Polygon"):
                            ex = poly.find(G + "exterior"); ring = ex.find(G + "LinearRing") if ex is not None else None
                            pl = ring.find(G + "posList") if ring is not None else None
                            if pl is None: continue
                            v = list(map(float, pl.text.split()))
                            P = [xy(v[i], v[i + 1]) + (v[i + 2],) for i in range(0, len(v) - 2, 3)]
                            n = newell(P); L = math.sqrt(sum(c * c for c in n))
                            if L < 1e-9: continue
                            nz = n[2] / L
                            # 区画の書き出しと同じ分け方：ほぼ垂直なら壁、上向きなら屋根（下向きは使わない）
                            k = "W" if abs(nz) < 0.3 else "R" if (t == "RoofSurface" or nz > 0) else None
                            if k: rings[ring.get(G + "id")] = (bid, k); got = True
                if got: stat["bldg"] += 1
                el.clear()
            elif el.tag == APP + "ParameterizedTexture":
                img = el.findtext(APP + "imageURI")
                for tg in el.findall(APP + "target"):
                    tc = tg.find(".//" + APP + "textureCoordinates")
                    if tc is None or not tc.text: continue
                    r = rings.get((tc.get("ring") or "").lstrip("#"))
                    if not r: continue
                    v = list(map(float, tc.text.split()))
                    uv = [[round(v[i], 4), round(v[i + 1], 4)] for i in range(0, len(v) - 1, 2)]
                    out.setdefault(r[0], {}).setdefault(r[1], []).append([img, uv]); stat[r[1]] += 1; stat["uv"] += 1
                el.clear()
        print(m, stat, flush=True)
    jdump(out, os.path.join(WORK, "parsed.json"))
    print("buildings with uv", len(out))

# ---------- fetch ----------
def fetch():
    sys.path.insert(0, HERE); import fetch_plateau
    P = json.load(open(os.path.join(WORK, "parsed.json"), encoding="utf-8"))
    need = sorted({f[0] for b in P.values() for fs in b.values() for f in fs})
    todo = [n for n in need if not os.path.exists(os.path.join(SRCIMG, *n.split("/")))]
    print("images", len(need), "to fetch", len(todo), flush=True)
    if not todo: return
    z = fetch_plateau.open_zip(); idx = {i.filename: i for i in z.infolist()}
    # zip の中の順に読む（範囲指定の読み込みが続きになり速い）
    todo.sort(key=lambda n: idx["udx/bldg/" + n].header_offset if "udx/bldg/" + n in idx else 0)
    got = 0
    for n in todo:
        info = idx.get("udx/bldg/" + n)
        if info is None: print("not in zip", n); continue
        dst = os.path.abspath(os.path.join(SRCIMG, *n.split("/")))
        if os.path.commonpath([dst, os.path.abspath(SRCIMG)]) != os.path.abspath(SRCIMG): continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with z.open(info) as s: data = s.read()
        open(dst, "wb").write(data); got += 1
        if got % 500 == 0: print("got", got, flush=True)
    print("fetched", got)

# ---------- color ----------
def inpoly(x, y, P):
    c = False
    for i in range(len(P)):
        x1, y1 = P[i]; x2, y2 = P[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c

def correct(rgb, lo, hi, mid):
    """明るさを [lo, hi] に縮め（写真ごとの露出の違いをならす）、色合いは残して少し鮮やかにする"""
    r, g, b = rgb; L = 0.299 * r + 0.587 * g + 0.114 * b
    if L < 1e-3: return [round(lo * 255)] * 3
    s = 1.35   # 写真は青みの夜の光でくすむので、少しだけ鮮やかに
    c = [L + (x - L) * s for x in (r, g, b)]
    B = max(lo, min(hi, mid + 0.6 * (L - 0.45)))
    Lc = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] or 1e-3
    return [max(0, min(255, round(x / Lc * B * 255))) for x in c]

def color():
    P = json.load(open(os.path.join(WORK, "parsed.json"), encoding="utf-8"))
    S = json.load(open(os.path.join(WORK, "samples.json"), encoding="utf-8")); data = open(os.path.join(WORK, "samples.bin"), "rb").read()
    out = {}; stat = {"W": 0, "R": 0, "no_px": 0}
    for bid, kinds in P.items():
        res = {}
        for k, faces in kinds.items():
            px = []
            for img, uv in faces:
                s = S.get(img)
                if not s: continue
                off, w, h = s
                poly = [(u * w, (1 - v) * h) for u, v in uv]
                xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
                x0, x1 = max(0, int(min(xs))), min(w - 1, int(max(xs))); y0, y1 = max(0, int(min(ys))), min(h - 1, int(max(ys)))
                n0 = len(px)
                for yy in range(y0, y1 + 1):
                    for xx in range(x0, x1 + 1):
                        if inpoly(xx + 0.5, yy + 0.5, poly):
                            o = off + (yy * w + xx) * 3; px.append((data[o + 2], data[o + 1], data[o]))   # samples.bin は B, G, R の順
                if len(px) == n0:   # 小さな面：中心の1画素
                    cx = min(w - 1, max(0, int(sum(xs) / len(xs)))); cy = min(h - 1, max(0, int(sum(ys) / len(ys))))
                    o = off + (cy * w + cx) * 3; px.append((data[o + 2], data[o + 1], data[o]))
            if len(px) < 4: stat["no_px"] += 1; continue
            px.sort(key=lambda p: 0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2])
            sel = px[len(px) // 2: max(len(px) // 2 + 1, int(len(px) * 0.95))]   # 影（暗い半分）と白飛び（上 5%）を除く
            avg = [sum(p[i] for p in sel) / len(sel) / 255 for i in range(3)]
            res[k] = correct(avg, 0.62, 1.04, 0.84) if k == "W" else correct(avg, 0.62, 1.08, 0.86)
            stat[k] += 1
        if res: out[bid] = res
    jdump({"source": "3D都市モデル（Project PLATEAU）京都市（2025年度）のテクスチャから建物ごとの色を取り出して加工", "meshes": MESHES, "colors": out},
          os.path.join(HERE, "plateau_colors.json"))
    print("buildings", len(out), stat)

if __name__ == "__main__":
    {"parse": parse, "fetch": fetch, "color": color}[sys.argv[1]]()
