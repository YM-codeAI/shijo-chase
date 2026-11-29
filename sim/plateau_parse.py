"""PLATEAU CityGML（bldg）を読み、ゲームの座標（m、build_graph.py と同じ投影）へ変換した中間データを書き出す。
使い方: python -I sim/plateau_parse.py plateau/raw plateau/bldg_parsed.json
1棟 = {"id", "h"(measuredHeight), "use", "st"(地上階数), "z0"(地面の標高), "R":[屋根の多角形], "W":[壁の多角形], "F":[足元の多角形]}
多角形は [[x, y, z], ...]（z は地面からの高さ）。LOD2 が無い棟は LOD1 の立体を壁・屋根に分けて使う。
"""
import sys, os, json, math, glob
import xml.etree.ElementTree as ET

LAT0 = 35.0035
MX = 111320 * math.cos(math.radians(LAT0)); MY = 110574
def xy(lat, lon): return ((lon - 135.762) * MX, (lat - LAT0) * MY)

NS = {"gml": "http://www.opengis.net/gml", "bldg": "http://www.opengis.net/citygml/building/2.0",
      "uro": "https://www.geospatial.jp/iur/uro/3.1"}
G = "{http://www.opengis.net/gml}"; B = "{http://www.opengis.net/citygml/building/2.0}"

def rings(el):
    out = []
    for pl in el.iter(G + "posList"):
        v = list(map(float, pl.text.split()))
        pts = [(v[i], v[i + 1], v[i + 2]) for i in range(0, len(v) - 2, 3)]
        if len(pts) > 1 and pts[0] == pts[-1]: pts = pts[:-1]
        if len(pts) >= 3: out.append(pts)
    return out

def exteriors(el):
    # 穴（interior）は使わない。exterior の posList だけ
    res = []
    for poly in el.iter(G + "Polygon"):
        ex = poly.find(G + "exterior")
        if ex is not None: res += rings(ex)
    return res

def conv(poly, z0):
    o = []
    for lat, lon, z in poly:
        x, y = xy(lat, lon); o.append([round(x, 2), round(y, 2), round(z - z0, 2)])
    return o

def main(src, out):
    res = []; stat = {"lod2": 0, "lod1": 0, "none": 0}
    for fn in sorted(glob.glob(os.path.join(src, "*_bldg_*.gml"))):
        for ev, el in ET.iterparse(fn, events=("end",)):
            if el.tag != B + "Building": continue
            R, W, F = [], [], []
            for bb in el.findall(B + "boundedBy"):
                for s in bb:
                    t = s.tag.split("}")[1]; m2 = s.find(B + "lod2MultiSurface")
                    if m2 is None: continue
                    ps = exteriors(m2)
                    (R if t == "RoofSurface" else W if t == "WallSurface" else F if t == "GroundSurface" else W).extend(ps)
            lod = 2
            if not (R or W):
                lod = 1; sol = el.find(B + "lod1Solid")
                if sol is None: stat["none"] += 1; el.clear(); continue
                for p in exteriors(sol):
                    zs = [q[2] for q in p]
                    if max(zs) - min(zs) < 0.01: (F if not F or zs[0] <= min(q[2] for f in F for q in f) else R).append(p)
                    else: W.append(p)
            allz = [q[2] for p in (F or W or R) for q in p]
            z0 = min(allz)
            def tx(tag):
                e = el.find(tag); return e.text if e is not None else None
            h = tx(B + "measuredHeight"); st = tx(B + "storeysAboveGround")
            gid = el.get(G + "id")
            res.append({"id": gid, "h": float(h) if h else None, "use": tx(B + "usage"), "st": int(st) if st else 0, "lod": lod,
                        "R": [conv(p, z0) for p in R], "W": [conv(p, z0) for p in W], "F": [conv(p, z0) for p in F]})
            stat["lod%d" % lod] += 1
            el.clear()
        print(os.path.basename(fn), len(res), stat, flush=True)
    json.dump(res, open(out, "w"), separators=(",", ":"))

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
