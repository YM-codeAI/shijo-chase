"""v6.7（試作）：PLATEAU の写真テクスチャを、選んだ建物だけに貼る。
対象：大丸京都店・京都経済センター・COCON KARASUMA・LAQUE 四条烏丸の4棟と、それぞれの周り約100m の建物、各コースのゴールの建物。
それ以外の建物は今の見た目のまま（ゲームで ?tex=0 を付けると、対象の建物も今の見た目に戻る）。

使い方（順に実行。どれも何度実行しても同じ結果）：
  python -I sim/plateau_tex.py select   … 対象の建物を選ぶ → plateau/raw/tex/select.json
  python -I sim/plateau_tex.py parse    … CityGML から対象の建物の面とテクスチャ座標を読む → plateau/raw/tex/parsed.json
  python -I sim/plateau_tex.py fetch    … 使う画像だけを PLATEAU の zip から HTTP の範囲指定で取り出す → plateau/raw/tex/src/
  python -I sim/plateau_tex.py layout   … 画像を縮小して並べる位置を決める → plateau/raw/tex/layout.json
  powershell -File sim/plateau_atlas.ps1 … layout.json のとおりに画像を縮小・並べてアトラス（JPEG）にする → game/plateau/tex/a*.jpg
  python -I sim/plateau_tex.py geom     … 面を三角形に分け、アトラスの uv にして書き出す → game/plateau/tex/tex.bin, tex.json, sim/plateau_tex_ids.json
  そのあと export_plateau.py を実行し直す（対象の建物を除いた区画 c_i_j_t.bin を書く）

tex.bin（リトルエンディアン）：Uint32 アトラス数、アトラスごとに Uint32 頂点数 n, Int16 位置[n*3]（dm、x, 高さ, y）,
  Uint16 uv[n*2]（×65535、v は下から）, Int8 法線[n*3]（×127）,（n*3 が奇数なら 1 バイト詰める）
出典：3D都市モデル（Project PLATEAU）京都市（2025年度）（国土交通省）を加工して作成, PDL1.0
"""
import sys, os, json, math, struct, glob
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from export_plateau import earcut2d, newell, norm, cross, sub   # 三角形分割は区画の書き出しと同じものを使う

RAW = os.path.join(ROOT, "plateau", "raw"); WORK = os.path.join(RAW, "tex"); SRCIMG = os.path.join(WORK, "src")
OUT = os.path.join(ROOT, "game", "plateau", "tex")
LAT0 = 35.0035; MX = 111320 * math.cos(math.radians(LAT0)); MY = 110574
def xy(lat, lon): return ((lon - 135.762) * MX, (lat - LAT0) * MY)

LANDMARKS = {205748651: "大丸京都店", 205748674: "京都経済センター", 205732486: "COCON KARASUMA", 344477489: "LAQUE四条烏丸"}
NEAR = 100.0                 # 4棟の足元の形から、建物の中心までの距離（m）
ATLAS = 2048                 # アトラスの1辺
MAXPX = 512                  # 1枚の画像の最大の辺
PAD = 4                      # 画像のまわりの余白（にじみ止め。端の色を延ばす）
DENS = 4.0                   # 壁 1m あたりの画素数の上限（元は約16。25cm に1画素。アトラスを5枚ほどに収めるため）

def inpoly(x, y, P):
    c = False
    for i in range(len(P)):
        x1, y1 = P[i][0], P[i][1]; x2, y2 = P[i - 1][0], P[i - 1][1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c
def dseg(px, py, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]; L = dx * dx + dy * dy or 1
    t = max(0, min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / L)); return math.hypot(a[0] + dx * t - px, a[1] + dy * t - py)
def dpoly(x, y, P): return 0.0 if inpoly(x, y, P) else min(dseg(x, y, P[i - 1], P[i]) for i in range(len(P)))

def mesh_code(x, y):
    lat, lon = LAT0 + y / MY, 135.762 + x / MX
    a = lat * 1.5; p = int(a); u = int(lon - 100)
    b = (a - p) * 8; q = int(b); c = (lon - 100 - u) * 8; v = int(c)
    r = int((b - q) * 10); w = int((c - v) * 10)
    return f"{p}{u}{q}{v}{r}{w}"

def jdump(o, fn):
    os.makedirs(os.path.dirname(fn), exist_ok=True)
    json.dump(o, open(fn, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

# ---------- select ----------
def select():
    O = json.load(open(os.path.join(ROOT, "osm", "osm-shijo-karasuma.json"), encoding="utf-8"))
    N = {e["id"]: e for e in O["elements"] if e["type"] == "node"}
    W = {e["id"]: [xy(N[i]["lat"], N[i]["lon"]) for i in e["nodes"] if i in N] for e in O["elements"] if e["type"] == "way"}
    D = json.load(open(os.path.join(ROOT, "game", "data.json"), encoding="utf-8"))
    drop = set(json.load(open(os.path.join(HERE, "plateau_drop.json"), encoding="utf-8"))["drop"])
    B = json.load(open(os.path.join(RAW, "bldg_parsed.json")))
    cand = []
    for o in B:
        if o["id"] in drop or o["lod"] != 2: continue
        foot = o["F"] or o["R"] or o["W"]; P = [q for p in foot for q in p]
        cx = sum(q[0] for q in P) / len(P); cy = sum(q[1] for q in P) / len(P)
        cand.append((o["id"], cx, cy, [[(q[0], q[1]) for q in f] for f in (o["F"] or [])]))
    why = {}
    for wid, nm in LANDMARKS.items():
        for bid, cx, cy, F in cand:
            if dpoly(cx, cy, W[wid]) <= NEAR: why.setdefault(bid, []).append(nm)
    goals = {c["id"]: c for c in D["courses"]}
    # C02 京都市学校歴史博物館：ゴールの点を含む建物（無ければ一番近い建物）
    g = goals["C02"]; gx, gy = g["gx"], g["gy"]
    hit = [b for b in cand if any(inpoly(gx, gy, f) for f in b[3])]
    if not hit: hit = [min(cand, key=lambda b: min((dpoly(gx, gy, f) for f in b[3]), default=1e9))]
    for b in hit: why.setdefault(b[0], []).append("C02 京都市学校歴史博物館")
    # C07 京都文化博物館：OSM の本館・別館の形の中にある建物
    for wid in (352042994, 313097319):
        for bid, cx, cy, F in cand:
            if inpoly(cx, cy, W[wid]): why.setdefault(bid, []).append("C07 京都文化博物館")
    # C08 錦市場：屋根（OSM）の両側に接する建物のうち、ゴールの点から 60m 以内
    g = goals["C08"]; roof = W[772134672]
    for bid, cx, cy, F in cand:
        if math.hypot(cx - g["gx"], cy - g["gy"]) <= 60 and F and min(dpoly(x, y, roof) for f in F for x, y in f) <= 3:
            why.setdefault(bid, []).append("C08 錦市場")
    # C10 御射山公園は公園で、ゴールの建物は無い
    pos = {b[0]: (b[1], b[2]) for b in cand}
    sel = [{"id": k, "mesh": mesh_code(*pos[k]), "why": v} for k, v in sorted(why.items())]
    jdump({"buildings": sel}, os.path.join(WORK, "select.json"))
    from collections import Counter
    print("selected", len(sel), Counter(w for s in sel for w in s["why"]), Counter(s["mesh"] for s in sel))

# ---------- parse ----------
G = "{http://www.opengis.net/gml}"; Bn = "{http://www.opengis.net/citygml/building/2.0}"
APP = "{http://www.opengis.net/citygml/appearance/2.0}"

def parse():
    sel = json.load(open(os.path.join(WORK, "select.json"), encoding="utf-8"))["buildings"]
    want = {s["id"] for s in sel}; meshes = sorted({s["mesh"] for s in sel})
    files = {os.path.basename(f)[:8]: f for f in glob.glob(os.path.join(RAW, "*_bldg_*.gml"))}
    order = [files[m] for m in meshes if m in files] + [f for m, f in sorted(files.items()) if m not in meshes]
    out, polyids, ringuv = {}, set(), {}
    for fn in order:
        if not (want - set(out)): break
        mine = set()
        for ev, el in ET.iterparse(fn, events=("end",)):
            if el.tag == Bn + "Building":
                bid = el.get(G + "id")
                if bid in want and bid not in out:
                    polys, allz = [], {"R": [], "W": [], "F": []}
                    for bb in el.findall(Bn + "boundedBy"):
                        for s in bb:
                            t = s.tag.split("}")[1]; m2 = s.find(Bn + "lod2MultiSurface")
                            if m2 is None: continue
                            k = "R" if t == "RoofSurface" else "W" if t == "WallSurface" else "F" if t == "GroundSurface" else "W"
                            for poly in m2.iter(G + "Polygon"):
                                ex = poly.find(G + "exterior")
                                if ex is None: continue
                                ring = ex.find(G + "LinearRing"); pl = ring.find(G + "posList") if ring is not None else None
                                if pl is None: continue
                                v = list(map(float, pl.text.split())); pts = [(v[i], v[i + 1], v[i + 2]) for i in range(0, len(v) - 2, 3)]
                                closed = len(pts) > 1 and pts[0] == pts[-1]
                                if closed: pts = pts[:-1]
                                if len(pts) < 3: continue
                                allz[k].append([p[2] for p in pts])
                                polys.append({"k": k, "pid": poly.get(G + "id"), "rid": ring.get(G + "id"), "ll": pts, "closed": closed})
                    if polys:
                        zs = allz["F"] or allz["W"] or allz["R"]; z0 = min(z for p in zs for z in p)
                        for p in polys:
                            p["p"] = [[round(c, 2) for c in xy(la, lo)] + [round(z - z0, 2)] for la, lo, z in p.pop("ll")]
                            polyids.add(p["pid"])
                        out[bid] = {"id": bid, "file": os.path.basename(fn), "polys": polys}; mine.add(bid)
                el.clear()
            elif el.tag == APP + "ParameterizedTexture":
                img = el.findtext(APP + "imageURI")
                for tg in el.findall(APP + "target"):
                    pid = (tg.get("uri") or "").lstrip("#")
                    if pid not in polyids: continue
                    tc = tg.find(".//" + APP + "textureCoordinates")
                    if tc is None or not tc.text: continue
                    v = list(map(float, tc.text.split()))
                    ringuv[(tc.get("ring") or "").lstrip("#")] = (img, [(v[i], v[i + 1]) for i in range(0, len(v) - 1, 2)])
                el.clear()
        print(os.path.basename(fn), "found", len(mine), "total", len(out), "of", len(want), flush=True)
    stat = {"poly": 0, "tex": 0, "lenfix": 0}
    for b in out.values():
        for p in b["polys"]:
            stat["poly"] += 1; t = ringuv.get(p["rid"])
            if not t: p["img"] = None; p["uv"] = None; continue
            img, uv = t
            if p.pop("closed") and len(uv) == len(p["p"]) + 1: uv = uv[:-1]
            elif len(uv) == len(p["p"]) + 1: uv = uv[:-1]
            if len(uv) != len(p["p"]): stat["lenfix"] += 1; p["img"] = None; p["uv"] = None; continue
            p["img"] = img; p["uv"] = [[round(a, 5), round(c, 5)] for a, c in uv]; stat["tex"] += 1
        for p in b["polys"]: p.pop("closed", None)
    jdump({"buildings": list(out.values())}, os.path.join(WORK, "parsed.json"))
    print("parsed", len(out), stat, "missing", len(want - set(out)))

# ---------- fetch ----------
def fetch():
    import fetch_plateau
    P = json.load(open(os.path.join(WORK, "parsed.json"), encoding="utf-8"))["buildings"]
    need = sorted({p["img"] for b in P for p in b["polys"] if p["img"]})
    todo = [n for n in need if not os.path.exists(os.path.join(SRCIMG, n))]
    print("images", len(need), "to fetch", len(todo), flush=True)
    if not todo: return
    z = fetch_plateau.open_zip(); idx = {i.filename: i for i in z.infolist()}; got = 0
    for n in todo:
        info = idx.get("udx/bldg/" + n)
        if info is None: print("not in zip", n); continue
        dst = os.path.join(SRCIMG, *n.split("/"))
        if os.path.commonpath([os.path.abspath(dst), os.path.abspath(SRCIMG)]) != os.path.abspath(SRCIMG): continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with z.open(info) as s: data = s.read()
        open(dst, "wb").write(data); got += 1
        if got % 50 == 0: print("got", got, flush=True)
    print("fetched", got)

# ---------- layout ----------
def jpeg_size(fn):
    with open(fn, "rb") as f: d = f.read()
    i = 2
    while i < len(d):
        if d[i] != 0xFF: i += 1; continue
        m = d[i + 1]
        if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack(">HH", d[i + 5:i + 9]); return w, h
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7: i += 2; continue
        i += 2 + struct.unpack(">H", d[i + 2:i + 4])[0]
    raise ValueError("no SOF " + fn)

def layout():
    P = json.load(open(os.path.join(WORK, "parsed.json"), encoding="utf-8"))["buildings"]
    imgs = sorted({p["img"] for b in P for p in b["polys"] if p["img"]})
    # 画像ごとの密度（壁 1m あたりの画素数）：使っている面の、uv の面積×画素数 ÷ 実際の面積
    acc = {}
    for b in P:
        for p in b["polys"]:
            if not p["img"]: continue
            nw = newell([tuple(q) for q in p["p"]]); uv = p["uv"]
            a = acc.setdefault(p["img"], [0.0, 0.0]); a[0] += 0.5 * math.sqrt(sum(v * v for v in nw))
            a[1] += abs(sum(uv[i][0] * uv[i - 1][1] - uv[i - 1][0] * uv[i][1] for i in range(len(uv)))) / 2
    items = []
    for n in imgs:
        fn = os.path.join(SRCIMG, *n.split("/"))
        if not os.path.exists(fn): continue
        w, h = jpeg_size(fn); Aw, Auv = acc[n]; dens = math.sqrt(Auv * w * h / max(Aw, 1e-6))
        s = min(1.0, MAXPX / max(w, h), DENS / max(dens, 1e-6))
        items.append({"img": n, "src": fn, "w0": w, "h0": h, "w": max(8, round(w * s)), "h": max(8, round(h * s))})
    # 棚詰め：高い順に並べ、左から右へ。あふれたら次の段、次のアトラスへ
    items.sort(key=lambda t: (-t["h"], -t["w"], t["img"]))
    atl, x, y, rowh = 0, 0, 16 + 2 * PAD, 0   # アトラス 0 の左上 16px は、テクスチャの無い面に使う灰色
    for t in items:
        cw, chh = t["w"] + 2 * PAD, t["h"] + 2 * PAD
        if x + cw > ATLAS: x, y, rowh = 0, y + rowh, 0
        if y + chh > ATLAS: atl, x, y, rowh = atl + 1, 0, 0, 0
        t["a"], t["x"], t["y"] = atl, x + PAD, y + PAD
        x += cw; rowh = max(rowh, chh)
    n = atl + 1
    # 最後のアトラスは使った高さまで縮める（2 の累乗に切り上げ）
    last_h = max(t["y"] + t["h"] + PAD for t in items if t["a"] == atl)
    sizes = [[ATLAS, ATLAS] for _ in range(n)]; sizes[-1][1] = 1 << max(6, math.ceil(math.log2(last_h)))
    jdump({"atlas": ATLAS, "sizes": sizes, "pad": PAD, "gray": [0, 0, 16, 16], "items": items,
           "out": [os.path.join(OUT, "a%d.jpg" % i) for i in range(n)]}, os.path.join(WORK, "layout.json"))
    px = sum(t["w"] * t["h"] for t in items)
    print("images", len(items), "atlases", n, sizes, "fill", round(px / (sum(a * b for a, b in sizes)), 2))

# ---------- geom ----------
def geom():
    P = json.load(open(os.path.join(WORK, "parsed.json"), encoding="utf-8"))["buildings"]
    L = json.load(open(os.path.join(WORK, "layout.json"), encoding="utf-8"))
    at = {t["img"]: t for t in L["items"]}; sizes = L["sizes"]
    groups = [[] for _ in sizes]; ids = []; stat = {"tri": 0, "textured_poly": 0, "gray_poly": 0, "clamped_uv": 0, "skip_down": 0, "bldg_no_tex": 0}
    for b in P:
        has = any(p["img"] in at for p in b["polys"])
        if not has: stat["bldg_no_tex"] += 1; continue
        ids.append(b["id"])
        main_atlas = max(range(len(sizes)), key=lambda a: sum(1 for p in b["polys"] if p["img"] in at and at[p["img"]]["a"] == a))
        for p in b["polys"]:
            Q = [tuple(q) for q in p["p"]]
            nw = newell(Q); n = norm(nw)
            if n is None or 0.5 * math.sqrt(sum(v * v for v in nw)) < 0.05: continue
            if abs(n[2]) >= 0.3 and not (p["k"] == "R" or n[2] > 0): stat["skip_down"] += 1; continue   # 下向きの面は省く（区画と同じ）
            t = at.get(p["img"])
            if t:
                a = t["a"]; AW, AH = sizes[a]; uvs = []
                for u, v in p["uv"]:
                    if not (-0.001 <= u <= 1.001 and -0.001 <= v <= 1.001): stat["clamped_uv"] += 1
                    u = min(1, max(0, u)); v = min(1, max(0, v))
                    px = t["x"] + u * t["w"]; py = t["y"] + (1 - v) * t["h"]
                    uvs.append((px / AW, 1 - py / AH))
                stat["textured_poly"] += 1
            else:
                a = main_atlas; AW, AH = sizes[a]
                gx, gy, gw, gh = L["gray"]
                uvs = [((gx + gw / 2) / AW, 1 - (gy + gh / 2) / AH)] * len(Q) if a == 0 else None
                if uvs is None:   # 灰色の場所はアトラス 0 にだけある
                    a = 0; AW, AH = sizes[0]; uvs = [((gx + gw / 2) / AW, 1 - (gy + gh / 2) / AH)] * len(Q)
                stat["gray_poly"] += 1
            ax = max(range(3), key=lambda i: abs(n[i])); keep = [i for i in range(3) if i != ax]
            pts = [(q[keep[0]], q[keep[1]]) for q in Q]
            if n[ax] < 0: pts = [(x, -y) for x, y in pts]
            for i0, i1, i2 in earcut2d(pts):
                tn = norm(cross(sub(Q[i1], Q[i0]), sub(Q[i2], Q[i0])))
                if tn is None: continue
                if tn[0] * n[0] + tn[1] * n[1] + tn[2] * n[2] < 0: i1, i2 = i2, i1
                groups[a].append((Q[i0], Q[i1], Q[i2], uvs[i0], uvs[i1], uvs[i2], n)); stat["tri"] += 1
    os.makedirs(OUT, exist_ok=True)
    buf = bytearray(struct.pack("<I", len(groups)))
    for tris in groups:
        pos, uv, nr = [], [], []
        for a, b, c, ua, ub, uc, n in tris:
            for p in (a, b, c): pos += [round(p[0] * 10), round(p[2] * 10), round(p[1] * 10)]
            for u in (ua, ub, uc): uv += [min(65535, max(0, round(u[0] * 65535))), min(65535, max(0, round(u[1] * 65535)))]
            nr += [round(n[0] * 127), round(n[2] * 127), round(n[1] * 127)] * 3
        cnt = len(pos) // 3
        buf += struct.pack("<I", cnt) + struct.pack("<%dh" % len(pos), *pos) + struct.pack("<%dH" % len(uv), *uv) + struct.pack("<%db" % len(nr), *nr)
        if len(nr) % 2: buf += b"\0"
    open(os.path.join(OUT, "tex.bin"), "wb").write(buf)
    jdump({"atlases": ["a%d.jpg" % i for i in range(len(sizes))], "count": len(ids),
           "source": "3D都市モデル（Project PLATEAU）京都市（2025年度）のテクスチャを加工して作成（縮小・アトラスへのまとめ・夜景用の色付け）"},
          os.path.join(OUT, "tex.json"))
    jdump({"ids": sorted(ids)}, os.path.join(HERE, "plateau_tex_ids.json"))
    print("buildings", len(ids), stat, "bytes", len(buf))

if __name__ == "__main__":
    {"select": select, "parse": parse, "fetch": fetch, "layout": layout, "geom": geom}[sys.argv[1]]()
