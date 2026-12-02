"""PLATEAU の建物（plateau_parse.py の出力）を、ゲームで区画ごとに読み込めるバイナリへ書き出す。
使い方: python -I sim/export_plateau.py plateau/raw/bldg_parsed.json game/data.json game/plateau [game/real.json] [sim/plateau_drop.json]

- 範囲は data.json の道路（nodes）の範囲＋余白 30m
- 160m 四方の区画に分け、区画ごとに c_<i>_<j>.bin を書く。index.json に区画の一覧を書く
- 軽量化：0.1m に丸め、重なった点・一直線上の点・面積 0.3m² 未満の面を捨てる。三角形分割はここで済ませる
- 見た目の分類（group）。外壁はスマホで重くならないよう 5 種類にまとめる
    0 ビル（業務・商業・宿泊など）  1 町家（低い住宅・店舗併用）  2 寺社  3 傾いた屋根（瓦）  4 平らな屋根
    5 マンション（共同住宅・3階以上の住宅）  6 1階の店先（大通りに面した商業系の建物の、高さ 3.6m までの壁）
    7 低い今どきの家・町家の側面と裏（モルタル・小窓）  8 目印の建物（百貨店・銀行の石張り。game/real.json の lm）
- v6.4：道の上・道の真ん中に入り込む建物（fit_roads.py が sim/plateau_drop.json に書いたもの）は書き出さない
- v6.3：町家の格子は道に面した壁だけにし、低い住宅の半分ほどは今どきの家（7）にする（茶色い格子が続きすぎないように）
- 建物ごとに色味（rgb）と窓明かりの割合（lit）を変え、頂点ごとに Uint8 で持たせる（同じ建物は毎回同じ値）
- ビル・マンションの窓の段は、建物の高さ÷地上階数に合わせる
- バイナリ（リトルエンディアン）: 先頭に Uint32 の group 数、続いて group ごとに
    Uint32 頂点数 n, Int16 位置[n*3]（dm、区画の中心から。x, 高さ, y の順）, Int16 uv[n*2]（×64）, Int8 法線[n*3]（×127）,
    （n*3 が奇数なら 1 バイト詰める）, Uint8 色[n*4]（r, g, b, 窓明かりの割合）
出典：3D都市モデル（Project PLATEAU）京都市（2025年度）（国土交通省）を加工して作成, PDL1.0
"""
import sys, os, json, math, struct, random, hashlib

CHUNK = 160.0
SRC, DATA, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
REAL = sys.argv[4] if len(sys.argv) > 4 else None
DROPF = sys.argv[5] if len(sys.argv) > 5 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "plateau_drop.json")
DROP = set(json.load(open(DROPF, encoding="utf-8"))["drop"]) if os.path.exists(DROPF) else set()
# v6.7 試作 → v6.8 で本番：PLATEAU の写真から取り出した建物ごとの壁・屋根の色（sim/plateau_color.py）。無ければ今までの色
COLF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plateau_colors.json")
COLORS = json.load(open(COLF, encoding="utf-8"))["colors"] if os.path.exists(COLF) else {}
NG = 9

def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def norm(v):
    l = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2); return (v[0] / l, v[1] / l, v[2] / l) if l > 1e-9 else None

def newell(P):
    n = [0.0, 0.0, 0.0]
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2]); n[1] += (a[2] - b[2]) * (a[0] + b[0]); n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n

def clean(P):
    q = []
    for p in P:
        p = (round(p[0], 1), round(p[1], 1), round(max(p[2], 0.0), 1))
        if not q or p != q[-1]: q.append(p)
    if len(q) > 1 and q[0] == q[-1]: q.pop()
    changed = True
    while changed and len(q) >= 3:
        changed = False
        for i in range(len(q)):
            a, b, c = q[i - 1], q[i], q[(i + 1) % len(q)]
            cr = cross(sub(b, a), sub(c, b))
            if math.sqrt(sum(x * x for x in cr)) < 0.02:   # 一直線上（ほぼ）
                q.pop(i); changed = True; break
    return q

def earcut2d(pts):
    """単純な耳切り。pts は 2D の点。三角形の添字を返す（反時計回りに揃える）"""
    n = len(pts)
    if n == 3: return [(0, 1, 2)]
    area = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    idx = list(range(n)) if area > 0 else list(range(n))[::-1]
    def ccw(a, b, c): return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    def inside(p, a, b, c): return ccw(a, b, p) >= 0 and ccw(b, c, p) >= 0 and ccw(c, a, p) >= 0
    tris, guard = [], 0
    while len(idx) > 3 and guard < 10000:
        guard += 1; m = len(idx); found = False
        for k in range(m):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % m]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if ccw(a, b, c) <= 1e-9: continue
            if any(inside(pts[j], a, b, c) for j in idx if j not in (i0, i1, i2)): continue
            tris.append((i0, i1, i2)); idx.pop(k); found = True; break
        if not found: break
    if len(idx) == 3: tris.append(tuple(idx))
    elif len(idx) > 3:   # 分割に失敗したら扇形で埋める
        for k in range(1, len(idx) - 1): tris.append((idx[0], idx[k], idx[k + 1]))
    return tris

def triangulate(P, nrm):
    ax = max(range(3), key=lambda i: abs(nrm[i]))
    keep = [i for i in range(3) if i != ax]
    pts = [(p[keep[0]], p[keep[1]]) for p in P]
    if nrm[ax] < 0: pts = [(x, -y) for x, y in pts]   # 投影で裏返らないように
    out = []
    for a, b, c in earcut2d(pts):
        n = norm(cross(sub(P[b], P[a]), sub(P[c], P[a])))
        if n is None: continue
        if n[0] * nrm[0] + n[1] * nrm[1] + n[2] * nrm[2] < 0: b, c = c, b
        out.append((P[a], P[b], P[c]))
    return out

def inpoly(x, y, P):
    c = False
    for i in range(len(P)):
        x1, y1 = P[i][0], P[i][1]; x2, y2 = P[i - 1][0], P[i - 1][1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c

SHOP_H = 3.6
# 店先を付ける用途：業務・商業・宿泊・商業系複合・店舗等併用住宅・店舗等併用共同住宅と、不明（461）。
# 大通り沿いは用途不明の建物が多く、実際には1階が店のことが多いので含める
COMMERCIAL = {"401", "402", "403", "404", "413", "414", "461"}

def clip_z(P, z, keep_below):
    """壁の多角形を高さ z の水平面で切る（Sutherland–Hodgman）"""
    out = []
    for i in range(len(P)):
        a, b = P[i - 1], P[i]
        ina = a[2] <= z if keep_below else a[2] >= z
        inb = b[2] <= z if keep_below else b[2] >= z
        if ina != inb:
            t = (z - a[2]) / (b[2] - a[2]); out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, z))
        if inb: out.append(b)
    return out

def rng_for(gid):
    return random.Random(int(hashlib.md5(gid.encode()).hexdigest()[:8], 16))

def temple_hall(o, H):
    """v6.8：寺社の境内（OSM）にある建物のうち、寺社の外観（木の壁・窓なし）にするのは、瓦の傾いた屋根が主のお堂だけ。
    境内の平らな屋根の箱・高い建物・店や住宅（社務所・本殿の覆い屋・境内のビル）は、ふつうの外壁と窓にする
    （C10 のスタートわきの本殿の覆い屋や、境内の5階建ての店が、窓の無い茶色の箱で「未完成」に見えたため）"""
    if H > 16 or o["use"] in ("401", "403", "404", "411", "412", "413", "414"): return False
    sl = fl = 0.0
    for raw in o["R"] + o["W"]:
        Q = clean([(p[0], p[1], p[2]) for p in raw])
        if len(Q) < 3: continue
        nw = newell(Q); a = 0.5 * math.sqrt(sum(v * v for v in nw)); n = norm(nw)
        if n[2] > 0.3:
            if n[2] < 0.985: sl += a
            else: fl += a
    return sl >= 40 and sl >= 0.6 * (sl + fl)

def look(o, temple, H, rnd, lmk=None):
    """外壁の種類と、色味（rgb 0〜255）・屋根の明るさ・窓明かりの割合（0〜255）を決める"""
    use, st = o["use"], o["st"] or 0
    if lmk in ("dept", "bank"):
        # 百貨店は明るいクリーム色、銀行は少し灰色寄りの石張り。窓明かりは多め
        base = (1.0, 0.95, 0.84) if lmk == "dept" else rnd.choice([(0.86, 0.86, 0.84), (0.93, 0.9, 0.84), (0.78, 0.76, 0.74)])
        return 8, tuple(round(c * 255) for c in base), min(255, round(rnd.uniform(0.75, 1.0) * 255)), round((0.8 if lmk == "dept" else 0.5) * 255)
    if temple: kind = 2
    elif H <= 10.5 and st <= 2 and use in ("411", "413", "402", "461", None):
        kind = 1 if rnd.random() < 0.5 else 7
    elif use in ("411", "412", "414") or (use is None and H < 20): kind = 5
    else: kind = 0
    b = rnd.uniform(0.85, 1.05)
    if kind == 0:
        base = rnd.choice([(1, 1, 1), (0.93, 0.88, 0.79), (0.80, 0.83, 0.90), (0.72, 0.70, 0.68), (0.96, 0.92, 0.86), (0.66, 0.72, 0.74)])
        lit = rnd.uniform(0.35, 0.8) if use == "403" else rnd.uniform(0.12, 0.6)
    elif kind == 5:
        base = rnd.choice([(1, 0.97, 0.9), (0.93, 0.82, 0.72), (0.9, 0.9, 0.93), (0.85, 0.80, 0.70)])
        lit = rnd.uniform(0.25, 0.7)
    elif kind == 1:
        w = rnd.uniform(0.7, 1.15); base = (w, w * rnd.uniform(0.92, 1.0), w * rnd.uniform(0.85, 1.0)); b = 1; lit = 0
    elif kind == 7:
        base = rnd.choice([(0.95, 0.93, 0.88), (0.86, 0.84, 0.8), (0.92, 0.86, 0.76), (0.75, 0.74, 0.72), (0.98, 0.97, 0.95)])
        lit = rnd.uniform(0.15, 0.55)
    else:
        base = (rnd.uniform(0.85, 1.1),) * 3; b = 1; lit = 0
    col = tuple(max(0, min(255, round(c * b * 255))) for c in base)
    return kind, col, min(255, round(rnd.uniform(0.75, 1.1) * 255)), round(lit * 255)

def main():
    B = json.load(open(SRC))
    D = json.load(open(DATA, encoding="utf-8"))
    xs = [n[0] for n in D["nodes"]]; ys = [n[1] for n in D["nodes"]]
    X0, X1, Y0, Y1 = min(xs) - 30, max(xs) + 30, min(ys) - 30, max(ys) + 30
    temples = [r[3] for r in D["real"] if r[1] == "j"]      # OSM で寺社とされている形
    # 目印の建物：百貨店は OSM の形の中に中心がある建物、銀行は OSM の点を含む建物
    lms = json.load(open(REAL, encoding="utf-8"))["lm"] if REAL and os.path.exists(REAL) else []
    lm_poly = [(k, poly) for _, k, _, _, poly in lms if k == "dept" and poly]
    lm_pt = [(k, x, y) for _, k, x, y, _ in lms if k == "bank"]
    # 町家の格子を付けるのは、道（どの道でも）に面した壁だけ
    roads = {}
    for a, b, nm, h, *_w in D["edges"]:
        (x1, y1), (x2, y2) = D["nodes"][a], D["nodes"][b]
        for gx in range(math.floor(min(x1, x2) / 40.0) - 1, math.floor(max(x1, x2) / 40.0) + 2):
            for gy in range(math.floor(min(y1, y2) / 40.0) - 1, math.floor(max(y1, y2) / 40.0) + 2):
                roads.setdefault((gx, gy), []).append((x1, y1, x2, y2, h))
    # 大通り（片側の幅 6m 以上：四条通・烏丸通・河原町通・高辻通）の線分を格子に入れる
    pos, G, major = D["nodes"], 40.0, {}
    for a, b, nm, h, *_w in D["edges"]:
        if h < 6: continue
        (x1, y1), (x2, y2) = pos[a], pos[b]
        for gx in range(math.floor(min(x1, x2) / G) - 1, math.floor(max(x1, x2) / G) + 2):
            for gy in range(math.floor(min(y1, y2) / G) - 1, math.floor(max(y1, y2) / G) + 2):
                major.setdefault((gx, gy), []).append((x1, y1, x2, y2, h))
    def faces_major(P, n, grid=major, extra=12):
        mx = sum(p[0] for p in P) / len(P); my = sum(p[1] for p in P) / len(P)
        for x1, y1, x2, y2, h in grid.get((math.floor(mx / G), math.floor(my / G)), []):
            dx, dy = x2 - x1, y2 - y1; L2 = dx * dx + dy * dy or 1
            t = max(0, min(1, ((mx - x1) * dx + (my - y1) * dy) / L2)); qx, qy = x1 + dx * t, y1 + dy * t
            d = math.hypot(qx - mx, qy - my)
            if d < h + extra and (qx - mx) * n[0] + (qy - my) * n[1] > 0.5 * d: return True
        return False
    chunks = {}; stat = {"bldg": 0, "tris": 0, "drop_small": 0}
    for o in B:
        if o["id"] in DROP: stat["drop_on_road"] = stat.get("drop_on_road", 0) + 1; continue
        foot = (o["F"] or o["R"] or o["W"])
        P = [q for p in foot for q in p]
        cx = sum(q[0] for q in P) / len(P); cy = sum(q[1] for q in P) / len(P)
        if not (X0 <= cx <= X1 and Y0 <= cy <= Y1): continue
        H = o["h"] or max(q[2] for p in o["W"] + o["R"] for q in p)
        temple = any(inpoly(cx, cy, t) for t in temples) and temple_hall(o, H)
        lmk = next((k for k, poly in lm_poly if inpoly(cx, cy, poly)), None)
        if not lmk and lm_pt and o["F"]:
            lmk = next((k for k, x, y in lm_pt if abs(x - cx) < 60 and abs(y - cy) < 60 and any(inpoly(x, y, f) for f in o["F"])), None)
        rnd = rng_for(o["id"])
        wallg, col, roofc, lit = look(o, temple, H, rnd, lmk)
        roofc = (roofc,) * 3
        pc = COLORS.get(o["id"])
        if pc:   # 写真の色：壁（寺社は除く）と屋根。外壁の手描きの模様と窓明かりはそのまま
            if "W" in pc and wallg != 2: col = tuple(pc["W"]); stat["photo_wall"] = stat.get("photo_wall", 0) + 1
            if "R" in pc: roofc = tuple(pc["R"]); stat["photo_roof"] = stat.get("photo_roof", 0) + 1
        if lmk: stat[lmk] = stat.get(lmk, 0) + 1
        st = o["st"] or max(1, round(H / 3.3))
        fh = min(4.5, max(2.8, H / st)) if H > 0 else 3.3    # 1階ぶんの高さ
        shop_ok = wallg in (0, 5, 8) and o["use"] in COMMERCIAL and H > SHOP_H + 1.5 and wallg != 8
        # v6.9：モルタルの壁（7）は、記録の階数ではなく高さから階を数える（約3.2m で1階）。以前は「1階建て・高さ 7.5m」の建物が
        # 1階 4.5m 扱いになり、間口 3m に小窓1つで「窓が1つしかない箱」に見えていた（C10 のスタートの左手など）
        fh7 = min(3.6, max(2.6, H / max(1, st, round(H / 3.2)))) if H > 0 else 3.0
        meta = {"H": H, "fh": fh, "fh7": fh7, "col": col, "lit": lit, "roof": roofc}
        key = (math.floor(cx / CHUNK), math.floor(cy / CHUNK))
        ch = chunks.setdefault(key, [[] for _ in range(NG)])
        stat["bldg"] += 1
        for kind, polys in (("W", o["W"]), ("R", o["R"])):
            for raw in polys:
                Q = clean([(p[0], p[1], p[2]) for p in raw])
                if len(Q) < 3: continue
                nw = newell(Q); area = 0.5 * math.sqrt(sum(v * v for v in nw))
                if area < 0.3: stat["drop_small"] += 1; continue
                n = norm(nw)
                # 屋根か壁かは、ラベルより法線の向きで決める（屋根でも垂直な面は壁として描く）
                if abs(n[2]) < 0.3: g = wallg
                elif kind == "R" or n[2] > 0: g = 3 if (abs(n[2]) < 0.985 or temple) else 4
                else: continue      # 下向きの面（軒裏など）は省く
                # 町家：道に面していない壁（側面・裏）は漆喰・モルタルにする
                if g == 1 and not faces_major(Q, n, roads, 6): g = 7; stat["mach_side"] = stat.get("mach_side", 0) + 1
                parts = [(g, Q)]
                if g in (0, 5) and shop_ok and min(p[2] for p in Q) < SHOP_H - 0.5 and faces_major(Q, n):
                    lo, hi = clip_z(Q, SHOP_H, True), clip_z(Q, SHOP_H, False)
                    parts = [(6, lo), (g, hi)]; stat["shop_walls"] = stat.get("shop_walls", 0) + 1
                for gg, QQ in parts:
                    if len(QQ) < 3: continue
                    for a, b, c in triangulate(QQ, n):
                        ch[gg].append((a, b, c, n, meta)); stat["tris"] += 1
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.startswith("c_") and f.endswith(".bin"): os.remove(os.path.join(OUT, f))
    index = []; total = 0
    for (i, j), groups in sorted(chunks.items()):
        ox, oy = (i + 0.5) * CHUNK, (j + 0.5) * CHUNK
        buf = bytearray(struct.pack("<I", len(groups)))
        for g, tris in enumerate(groups):
            pos, uv, nr, cl = [], [], [], []
            for a, b, c, n, m in tris:
                H = m["H"]
                h = (-n[1], n[0]); hl = math.hypot(*h) or 1; h = (h[0] / hl, h[1] / hl)
                if g in (0, 1, 2, 5, 6, 7, 8):   # 壁：u は水平方向、v は高さ
                    # 1タイル：ビル＝窓4列×4階（8m）、マンション＝2戸×4階（8m）、町家＝間口3m、寺社＝4m、店先＝4軒（12m）、
                    # 今どきの家＝窓1つ×1階（v6.9 から間口 2.4m）、目印の建物＝縦長の窓4列×4階（10m）
                    us = {0: 8.0, 1: 3.0, 2: 4.0, 5: 8.0, 6: 12.0, 7: 2.4, 8: 10.0}[g]
                    u0 = math.floor(min(p[0] * h[0] + p[1] * h[1] for p in (a, b, c)) / us)
                    for p in (a, b, c):
                        u = (p[0] * h[0] + p[1] * h[1]) / us - u0
                        if g == 1: v = min(p[2] / max(H, 3.0), 1.0)
                        elif g == 2: v = p[2] / 3.4
                        elif g == 6: v = min(p[2] / SHOP_H, 1.0)
                        elif g == 7: v = p[2] / m["fh7"]
                        else: v = p[2] / (m["fh"] * 4)
                        uv += [round(u * 64), round(v * 64)]
                else:                # 屋根：上から見た座標
                    u0 = math.floor(min(p[0] for p in (a, b, c)) / 4); v0 = math.floor(min(p[1] for p in (a, b, c)) / 4)
                    for p in (a, b, c): uv += [round((p[0] / 4 - u0) * 64), round((p[1] / 4 - v0) * 64)]
                if g in (3, 4): rgba = m["roof"] + (0,)
                elif g == 6: rgba = (255, 255, 255, max(150, m["lit"]))   # 店先は多めに灯す
                else: rgba = m["col"] + (m["lit"],)
                for p in (a, b, c):
                    pos += [round((p[0] - ox) * 10), round(p[2] * 10), round((p[1] - oy) * 10)]
                    nr += [round(n[0] * 127), round(n[2] * 127), round(n[1] * 127)]
                    cl += rgba
            cnt = len(pos) // 3
            buf += struct.pack("<I", cnt)
            buf += struct.pack("<%dh" % len(pos), *pos)
            buf += struct.pack("<%dh" % len(uv), *[max(-32768, min(32767, x)) for x in uv])
            buf += struct.pack("<%db" % len(nr), *nr)
            if len(nr) % 2: buf += b"\0"      # 2 バイト境界に揃える
            buf += bytes(cl)
        fn = "c_%d_%d.bin" % (i, j)
        open(os.path.join(OUT, fn), "wb").write(buf); total += len(buf)
        index.append([i, j, sum(len(t) for t in groups)])
    json.dump({"chunk": CHUNK, "chunks": index,
               "source": "3D都市モデル（Project PLATEAU）京都市（2025年度）",
               "source_url": "https://www.geospatial.jp/ckan/dataset/plateau-26100-kyoto-shi-2025"},
              open(os.path.join(OUT, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(stat, "chunks", len(index), "bytes", total)

main()
