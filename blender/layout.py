"""v6.16 試作（?map=fict3d）：架空の街の配置（道・敷地・小物の位置）。Blender に依存しない（city.py から読み込む）
- 道は game/fict.js の PATHS と同じ（交差点1つ、町家の通り2本、曲がった路地1本）。当たり判定・鬼・ゴールはゲーム側で fict.js の data() をそのまま使う
- 敷地の並べ方も fict.js の frontage()・lotOK() と同じ考え方（道の帯に 1m の格子で掛からない、敷地どうしが重ならない）。乱数は Python の random（種は固定）
座標：ゲームの (x, y, 高さ) ＝ Blender の (x, y, z)。glTF に書き出すと three.js の (x, 高さ, -y) になる（ゲームと同じ）
"""
import math, random, os, json

# v6.25：マップの切り替え。環境変数 FICT_MAP（省略時 f1）。f1 以外は game/fictmaps/<名前>.json の道を使う（sim/fict_maps.py が作る。ゲームも同じファイルを読む）
MAP = os.environ.get("FICT_MAP", "f1").lower()
MAPJS = None
if MAP != "f1":
    MAPJS = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "game", "fictmaps", MAP + ".json"), encoding="utf-8"))

MAIN = dict(hw=7.0, sw=4.5); MID = dict(hw=4.5, sw=4.0)
BLM = MAIN["hw"] + MAIN["sw"]; BLD = MID["hw"] + MID["sw"]
NA = dict(y=72, hw=3.0, x0=0, x1=182); NB = dict(x=-75, hw=2.75, y0=0, y1=-185)
ALLEY = [(112, 72), (111, 63), (106.5, 53), (104, 44), (105.5, 35), (110.5, 27), (117.5, 19), (121, 10), (121, 0)]; AHW = 1.3
PATHS = [
    dict(nm=1, h=7, hw=BLM, pts=[(0, -190), (0, 0), (0, 72), (0, 190)]),
    dict(nm=2, h=4.5, hw=BLD, pts=[(-190, 0), (-75, 0), (0, 0), (121, 0), (190, 0)]),
    dict(nm=3, h=3, hw=NA["hw"], pts=[(0, 72), (112, 72), (182, 72)]),
    dict(nm=4, h=2.2, hw=NB["hw"], pts=[(-75, 0), (-75, -185)]),
    dict(nm=5, h=1, hw=AHW, pts=ALLEY),
]

if MAPJS:   # v6.25：マップの JSON の道（F1 の定数は他のファイルが読み込むので残す）
    PATHS = [dict(nm=P["nm"], h=P["h"], hw=P["hw"], kind=P["kind"], zone=P["zone"], pts=[tuple(q) for q in P["pts"]]) for P in MAPJS["paths"]]

def edges():
    out = []
    for P in PATHS:
        pts = P["pts"]
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]; L = math.hypot(x2 - x1, y2 - y1); n = max(1, math.ceil(L / 20))
            for k in range(n):
                a = (x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n); b = (x1 + (x2 - x1) * (k + 1) / n, y1 + (y2 - y1) * (k + 1) / n)
                first = i == 0 and k == 0; last = i == len(pts) - 2 and k == n - 1
                out.append((a, b, P["hw"], 0.2 if first else P["hw"], 0.2 if last else P["hw"], P["nm"]))
    return out
EDGES = edges()

def band_out(e, x, y):
    A, B, hw, e0, e1, _ = e; L = math.hypot(B[0] - A[0], B[1] - A[1]) or 1e-9; ux = (B[0] - A[0]) / L; uy = (B[1] - A[1]) / L
    t = (x - A[0]) * ux + (y - A[1]) * uy; sd = -(x - A[0]) * uy + (y - A[1]) * ux; out = abs(sd) - hw
    if t < 0: out = max(out, -t - e0)
    elif t > L: out = max(out, t - L - e1)
    return out

def in_band(x, y, m=0.0): return any(band_out(e, x, y) < -m for e in EDGES)

class Lot(dict):
    __getattr__ = dict.get
    def P(s, a, t): return (s.A[0] + s.u[0] * a + s.n[0] * t, s.A[1] + s.u[1] * a + s.n[1] * t)

def mk_lot(A, u, n, w, d, **o):
    o = {k: v for k, v in o.items() if k not in ("w", "d")}
    F1 = (A[0] + u[0] * w, A[1] + u[1] * w); B1 = (F1[0] + n[0] * d, F1[1] + n[1] * d); B0 = (A[0] + n[0] * d, A[1] + n[1] * d)
    return Lot(A=A, u=u, n=n, w=w, d=d, poly=[A, F1, B1, B0], **o)

def shrink(poly, k):
    cx = sum(p[0] for p in poly) / len(poly); cy = sum(p[1] for p in poly) / len(poly)
    return [(cx + (p[0] - cx) * k, cy + (p[1] - cy) * k) for p in poly]

def sat(A, B):
    for Pq in (A, B):
        for i in range(len(Pq)):
            p, q = Pq[i], Pq[(i + 1) % len(Pq)]; nx, ny = q[1] - p[1], p[0] - q[0]
            da = [v[0] * nx + v[1] * ny for v in A]; db = [v[0] * nx + v[1] * ny for v in B]
            if max(da) <= min(db) or max(db) <= min(da): return False
    return True

def build_layout(seed=1234):
    if MAPJS: return build_layout_map(seed)
    R = random.Random(seed * 7919 + 13)
    rr = lambda a, b: a + R.random() * (b - a); ri = lambda a, b: R.randint(a, b); pick = lambda a: a[int(R.random() * len(a))]; chance = lambda p: R.random() < p
    LOTS = []
    EB = []
    for e in EDGES:
        A, B = e[0], e[1]; m = e[2] + max(e[3], e[4]) + 0.5
        EB.append((min(A[0], B[0]) - m, min(A[1], B[1]) - m, max(A[0], B[0]) + m, max(A[1], B[1]) + m, e))
    def lot_ok(poly):
        s = shrink(poly, 0.97)
        if any(abs(p[0]) > 205 or abs(p[1]) > 205 for p in s): return False
        x0 = min(p[0] for p in s); x1 = max(p[0] for p in s); y0 = min(p[1] for p in s); y1 = max(p[1] for p in s)
        es = [b[4] for b in EB if b[0] < x1 and b[2] > x0 and b[1] < y1 and b[3] > y0]
        if es:
            a, b, _, d = s; ux, uy = b[0] - a[0], b[1] - a[1]; vx, vy = d[0] - a[0], d[1] - a[1]
            nu = max(2, math.ceil(math.hypot(ux, uy))); nv = max(2, math.ceil(math.hypot(vx, vy)))
            for i in range(nu + 1):
                for j in range(nv + 1):
                    x = a[0] + ux * i / nu + vx * j / nv; y = a[1] + uy * i / nu + vy * j / nv
                    if any(band_out(e, x, y) < -0.05 for e in es): return False
        return not any(sat(s, L.poly) for L in LOTS)
    def lot_spec(zone):
        # v6.18 段階3：大通りにも 2〜3階の店と駐車場を混ぜ、階数の幅を広げる（スカイラインを凸凹に）
        if zone == "main":
            t = pick(["office", "office", "mansion", "mansion", "zakkyo", "zakkyo", "zakkyo", "shop", "shop", "parking"])
            if t == "office": return dict(type=t, w=rr(12, 22), d=rr(16, 26), nF=ri(4, 12))
            if t == "mansion": return dict(type=t, w=rr(12, 19), d=rr(13, 17), nF=ri(5, 11))
            if t == "shop": return dict(type=t, w=rr(6, 11), d=rr(10, 15), nF=ri(2, 3))
            if t == "parking": return dict(type=t, w=rr(10, 14), d=rr(10, 14))
            return dict(type=t, w=rr(6.5, 10.5), d=rr(14, 20), nF=ri(3, 8))
        if zone == "mid":
            t = pick(["zakkyo", "zakkyo", "zakkyo", "shop", "shop", "office", "mansion"])
            if t == "zakkyo": return dict(type=t, w=rr(6, 10), d=rr(12, 18), nF=ri(3, 8))
            if t == "shop": return dict(type=t, w=rr(6, 11), d=rr(10, 15), nF=ri(2, 4))
            if t == "office": return dict(type=t, w=rr(10, 16), d=rr(14, 20), nF=ri(4, 9))
            return dict(type=t, w=rr(10, 15), d=rr(12, 16), nF=ri(4, 8))
        if zone == "narrow":
            r = R.random()
            if r < 0.68: return dict(type="machiya", w=rr(5.2, 8.2), d=rr(11, 15))
            if r < 0.8: return dict(type="mansion", w=rr(9, 12), d=rr(10, 13), nF=ri(3, 4), small=True)
            if r < 0.95: return dict(type="house", w=rr(6, 8), d=rr(8, 11), nF=ri(2, 3))
            return dict(type="parking", w=rr(10, 14), d=rr(10, 14))
        if zone == "alley":
            return dict(type="house", w=rr(4.5, 6.5), d=rr(6, 8), nF=2, alley=True) if chance(0.55) else dict(type="machiya", w=rr(4.8, 6.2), d=rr(7, 9), alley=True)
        return dict(type="filler", w=rr(8, 12), d=rr(8, 12))
    def frontage(A, B, n, zone):
        L = math.hypot(B[0] - A[0], B[1] - A[1]); u = ((B[0] - A[0]) / L, (B[1] - A[1]) / L); s = 0.0
        while s < L - 2.5:
            spec = lot_spec(zone); placed = False; w = min(spec["w"], L - s)
            while w >= min(3.5, spec["w"]) and not placed:
                d = spec["d"]
                while d >= 5 and not placed:
                    # 壁の位置を少しずつずらす（まっすぐ揃えすぎない）：表を道から 0〜0.6m 下げる
                    back = 0.0 if zone in ("alley",) else rr(0.0, 0.6) if zone != "main" else rr(0.0, 0.9)
                    A2 = (A[0] + u[0] * s + n[0] * back, A[1] + u[1] * s + n[1] * back)
                    sp = {k: v for k, v in spec.items() if k not in ("w", "d")}; sp.update(zone=zone, back=back)
                    lot = mk_lot(A2, u, n, w, d, **sp)
                    if lot_ok(lot.poly): LOTS.append(lot); s += w; placed = True
                    d -= 2
                w -= 1.2
            if not placed: s += 1.2
    LOTS.append(mk_lot((BLM, BLD), (1, 0), (0, 1), 16, 15, type="conbini", nF=6, zone="main", back=0))
    LOTS.append(mk_lot((182.4, 81), (0, -1), (1, 0), 18, 14, type="sento", zone="narrow", back=0))
    LOTS.append(mk_lot((124, NA["y"] + NA["hw"]), (1, 0), (0, 1), 13, 13, type="parking", zone="narrow", back=0))
    for s in (-1, 1):
        LOTS.append(mk_lot((-14, s * 190.4), (1, 0), (0, s), 28, 14, type="office", nF=7, zone="main", end=True, back=0))
        LOTS.append(mk_lot((s * 190.4, 11), (0, -1), (s, 0), 22, 14, type="zakkyo", nF=6, zone="mid", end=True, back=0))
    LOTS.append(mk_lot((NB["x"] - 6, NB["y1"] - 0.4), (1, 0), (0, -1), 12, 10, type="machiya", zone="narrow", end=True, back=0))
    for sx in (1, -1):
        frontage((sx * BLM, -BLD), (sx * BLM, -190), (sx, 0), "main"); frontage((sx * BLM, BLD), (sx * BLM, 190), (sx, 0), "main")
    for sy in (1, -1):
        frontage((BLM, sy * BLD), (190, sy * BLD), (0, sy), "mid"); frontage((-BLM, sy * BLD), (-190, sy * BLD), (0, sy), "mid")
    for sy in (1, -1): frontage((BLM, NA["y"] + sy * NA["hw"]), (NA["x1"], NA["y"] + sy * NA["hw"]), (0, sy), "narrow")
    for sx in (1, -1): frontage((NB["x"] + sx * NB["hw"], -BLD), (NB["x"] + sx * NB["hw"], NB["y1"]), (sx, 0), "narrow")
    for i in range(len(ALLEY) - 1):
        for sd in (1, -1):
            (x1, y1), (x2, y2) = ALLEY[i], ALLEY[i + 1]; L = math.hypot(x2 - x1, y2 - y1); ux, uy = (x2 - x1) / L, (y2 - y1) / L; nx, ny = -uy * sd, ux * sd
            frontage((x1 + nx * (AHW + 0.05), y1 + ny * (AHW + 0.05)), (x2 + nx * (AHW + 0.05), y2 + ny * (AHW + 0.05)), (nx, ny), "alley")
    x = -196
    while x < 196:
        y = -196
        while y < 196:
            if chance(0.8):
                w, d = rr(7, 10), rr(7, 10); lot = mk_lot((x + rr(-1, 1), y + rr(-1, 1)), (1, 0), (0, 1), w, d, type="filler", zone="fill", nF=ri(2, 6), back=0)
                if lot_ok(lot.poly): LOTS.append(lot)
            y += 9
        x += 9
    # 小さなすき間を埋める建物（道の近くの空き地を減らす）
    x = -198
    while x < 198:
        y = -198
        while y < 198:
            w, d = rr(4.5, 7), rr(4.5, 7); lot = mk_lot((x + rr(-0.5, 0.5), y + rr(-0.5, 0.5)), (1, 0), (0, 1), w, d, type="filler", zone="fill", nF=ri(2, 4), back=0)
            if lot_ok(lot.poly): LOTS.append(lot)
            y += 5
        x += 5
    for i, L in enumerate(LOTS): L["bid"] = i + 1; L["seed"] = R.random()
    return dict(lots=LOTS, rand=R)

def build_layout_map(seed=1234):
    """v6.25：マップの JSON（F2 など）の敷地の並べ方。道の種類ごとの zone で、道の両側に敷地を並べ、すき間を埋める。
    考え方は F1 の build_layout と同じ（道の帯に 1m の格子で掛からない・敷地どうしが重ならない）"""
    R = random.Random(seed * 7919 + 13 + sum(map(ord, MAP)))
    rr = lambda a, b: a + R.random() * (b - a); ri = lambda a, b: R.randint(a, b); pick = lambda a: a[int(R.random() * len(a))]; chance = lambda p: R.random() < p
    ex = MAPJS["extent"]; EXX, EXY = ((ex[0], ex[1]) if isinstance(ex, list) else (ex, ex)); EXX += 1.0; EXY += 1.0; LOTS = []; EB = []   # v6.26：縦横で別の広さも
    for e in EDGES:
        A, B = e[0], e[1]; m = e[2] + max(e[3], e[4]) + 0.5
        EB.append((min(A[0], B[0]) - m, min(A[1], B[1]) - m, max(A[0], B[0]) + m, max(A[1], B[1]) + m, e))
    def lot_ok(poly):
        s = shrink(poly, 0.97)
        if any(abs(p[0]) > EXX + 6 or abs(p[1]) > EXY + 6 for p in s): return False
        x0 = min(p[0] for p in s); x1 = max(p[0] for p in s); y0 = min(p[1] for p in s); y1 = max(p[1] for p in s)
        es = [b[4] for b in EB if b[0] < x1 and b[2] > x0 and b[1] < y1 and b[3] > y0]
        if es:
            a, b, _, d = s; ux, uy = b[0] - a[0], b[1] - a[1]; vx, vy = d[0] - a[0], d[1] - a[1]
            nu = max(2, math.ceil(math.hypot(ux, uy))); nv = max(2, math.ceil(math.hypot(vx, vy)))
            for i in range(nu + 1):
                for j in range(nv + 1):
                    x = a[0] + ux * i / nu + vx * j / nv; y = a[1] + uy * i / nu + vy * j / nv
                    if any(band_out(e, x, y) < -0.05 for e in es): return False
        return not any(sat(s, L.poly) for L in LOTS)
    def lot_spec(zone):
        if zone == "mid":   # 商店の通り：2〜3階の店・町家・低い雑居ビル
            r = R.random()
            if r < 0.45: return dict(type="shop", w=rr(6, 10), d=rr(10, 14), nF=ri(2, 3))
            if r < 0.7: return dict(type="machiya", w=rr(5.5, 8), d=rr(11, 14))
            if r < 0.92: return dict(type="zakkyo", w=rr(6, 9), d=rr(11, 15), nF=ri(3, 5))
            return dict(type="parking", w=rr(10, 13), d=rr(10, 13))
        if zone == "narrow":   # 細い通り：今どきの家を多めに（町家は形が重いので F1 より少なく）
            r = R.random()
            if r < 0.3: return dict(type="machiya", w=rr(5.2, 8.0), d=rr(10, 14))
            if r < 0.78: return dict(type="house", w=rr(6, 8.5), d=rr(8, 11), nF=ri(2, 3))
            if r < 0.92: return dict(type="mansion", w=rr(9, 12), d=rr(10, 13), nF=ri(3, 4), small=True)
            return dict(type="parking", w=rr(9, 12), d=rr(9, 12))
        if zone == "alley":
            return dict(type="house", w=rr(4.5, 6.5), d=rr(6, 8), nF=2, alley=True) if chance(0.75) else dict(type="machiya", w=rr(4.8, 6.2), d=rr(7, 9), alley=True)
        if zone == "arcade":   # v6.26：アーケードの両側は間口の狭い店を密に（2〜3階。ときどき 4〜5階の雑居ビル）
            r = R.random()
            if r < 0.78: return dict(type="shop", w=rr(4.5, 7.5), d=rr(10, 14), nF=ri(2, 3), arcade=True)
            if r < 0.95: return dict(type="zakkyo", w=rr(6, 8), d=rr(11, 14), nF=ri(4, 5), arcade=True)
            return dict(type="machiya", w=rr(5.5, 7.5), d=rr(10, 13), arcade=True)
        return dict(type="filler", w=rr(8, 12), d=rr(8, 12))
    def frontage(A, B, n, zone):
        L = math.hypot(B[0] - A[0], B[1] - A[1]); u = ((B[0] - A[0]) / L, (B[1] - A[1]) / L); s = 0.0
        while s < L - 2.5:
            spec = lot_spec(zone); placed = False; w = min(spec["w"], L - s)
            while w >= min(3.5, spec["w"]) and not placed:
                d = spec["d"]
                while d >= 5 and not placed:
                    back = 0.0 if zone in ("alley", "arcade") else rr(0.0, 0.5)
                    A2 = (A[0] + u[0] * s + n[0] * back, A[1] + u[1] * s + n[1] * back)
                    sp = {k: v for k, v in spec.items() if k not in ("w", "d")}; sp.update(zone=zone, back=back)
                    lot = mk_lot(A2, u, n, w, d, **sp)
                    if lot_ok(lot.poly): LOTS.append(lot); s += w; placed = True
                    d -= 2
                w -= 1.2
            if not placed: s += 1.2
    # ゴールの銭湯（名前は JSON）
    g = MAPJS["goal"]; gl = g["lot"]
    LOTS.append(mk_lot(tuple(gl["A"]), tuple(gl["u"]), tuple(gl["n"]), gl["w"], gl["d"], type="sento", zone="narrow", back=0, name=g["name"]))
    # 地図の端で終わる道の突き当たりに建物（道の先が空っぽに見えないように）
    for P in PATHS:
        for i0, i1 in ((0, 1), (-1, -2)):
            E, Q = P["pts"][i0], P["pts"][i1]
            if abs(E[0]) < EXX - 2 and abs(E[1]) < EXY - 2: continue
            L = math.hypot(E[0] - Q[0], E[1] - Q[1]); dx, dy = (E[0] - Q[0]) / L, (E[1] - Q[1]) / L; u = (dy, -dx); w = 2 * P["hw"] + 10
            A = (E[0] + dx * 0.6 - u[0] * w / 2, E[1] + dy * 0.6 - u[1] * w / 2)
            spec = lot_spec(P["zone"]); sp = {k: v for k, v in spec.items() if k not in ("w", "d")}
            if sp["type"] == "parking": sp["type"] = "house"; sp["nF"] = 2
            lot = mk_lot(A, u, (dx, dy), w, 11, **dict(sp, zone=P["zone"], end=True, back=0))
            if lot_ok(lot.poly): LOTS.append(lot)
    # 道の両側（帯の端から）
    for P in PATHS:
        pts = P["pts"]; off = P["hw"] + (0.05 if P["zone"] == "alley" else 0.0)
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]; L = math.hypot(x2 - x1, y2 - y1); ux, uy = (x2 - x1) / L, (y2 - y1) / L
            for sd in (1, -1):
                nx, ny = -uy * sd, ux * sd
                frontage((x1 + nx * off, y1 + ny * off), (x2 + nx * off, y2 + ny * off), (nx, ny), P["zone"])
    # すき間を埋める建物（F1 と同じ）
    x = -EXX
    while x < EXX:
        y = -EXY
        while y < EXY:
            if chance(0.8):
                w, d = rr(7, 10), rr(7, 10); lot = mk_lot((x + rr(-1, 1), y + rr(-1, 1)), (1, 0), (0, 1), w, d, type="filler", zone="fill", nF=ri(2, 4), back=0)
                if lot_ok(lot.poly): LOTS.append(lot)
            y += 9
        x += 9
    x = -EXX - 2
    while x < EXX + 2:
        y = -EXY - 2
        while y < EXY + 2:
            w, d = rr(4.5, 7), rr(4.5, 7); lot = mk_lot((x + rr(-0.5, 0.5), y + rr(-0.5, 0.5)), (1, 0), (0, 1), w, d, type="filler", zone="fill", nF=ri(2, 3), back=0)
            if lot_ok(lot.poly): LOTS.append(lot)
            y += 5
        x += 5
    for i, L in enumerate(LOTS): L["bid"] = i + 1; L["seed"] = R.random()
    return dict(lots=LOTS, rand=R)

VIEWS = {   # 見比べ用の3つの視点（ゲームの座標・度。fict.js の views と同じ）
    "cross": dict(x=-9.6, y=-15, yaw=58, pitch=5, h=1.6),
    "machiya": dict(x=36, y=71.2, yaw=2, pitch=3, h=1.6),
    "alley": dict(x=119.6, y=14.5, yaw=122, pitch=6, h=1.6),
}

if __name__ == "__main__":
    lay = build_layout()
    from collections import Counter
    print(len(lay["lots"]), Counter(L.type for L in lay["lots"]))
