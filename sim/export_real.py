"""v6.3「その土地の人が、ここだと分かる」ための街の目印を game/real.json に書き出す。
使い方: python -I sim/export_real.py game/data.json osm/osm-shijo-karasuma.json plateau/raw/bldg_parsed.json game/real.json [sim/plateau_drop.json]
（v6.4：fit_roads.py のあとに実行する。道の帯の幅（data.json の各辺の W）と、消した建物（plateau_drop.json）を使う）

書き出すもの（座標はゲームと同じ。x＝東、y＝北、m。向きはラジアン）
- arcade : 四条通のアーケード（烏丸〜範囲の東端、歩道の上の屋根）。[x1, y1, x2, y2, 車道側の距離, 建物側の距離, 側(1/-1)]
- arcol  : アーケードの柱の位置 [x, y]
- nishiki: 錦市場の屋根と両端の入口。{"seg": [[x1,y1,x2,y2,左の幅,右の幅]], "gates": [[x, y, 面の向き, 文字, 左の幅, 右の幅, 道の向き]]}
- exits  : 地下鉄・阪急の出入口。[x, y, 道の向き, 種類("subway"/"hankyu"), 駅名, 番号, 道のある側(1/-1)]
- xsigns : 交差点名の標識。[x, y, 面の向き, 日本語, "", 片側の幅, 柱の x, 柱の y]（v6.4 からローマ字は出さない）
- shops  : 店名の看板（壁に沿って貼る）。[x, y, 壁の向き, 文字, 種類, 幅]。x, y は壁から 0.12m 道の側
- sode   : 袖看板（壁から道へ突き出す縦長の看板）。[x, y, 壁の向き, 文字]。袖看板を出した店は壁の看板（shops）を出さない
- lm     : 目印の建物（百貨店・銀行・寺社）。[名前, 種類, x, y, [多角形 or なし]]。export_plateau.py が外観の分類に使う
- lmsigns: 百貨店の大きな縦長の名前。[x, y, 道へ向かう向き, 文字, 種類, 幅, 高さ, 地上からの高さ]
看板の名前は names_ja.py の規則で日本語の表記にする。同じ名前の看板は 80m 以内に2枚出さない。
看板どうし・電柱・街灯・駅の出入口・標識の柱・アーケードの柱と重なるものは、壁に沿ってずらし、それでも重なれば出さない。
ゴールの答えになる文字はゲーム側（answerTokens）で隠す。
"""
import json, math, sys, re, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from names_ja import name_ja

DATA, OSM, PARSED, OUT = sys.argv[1:5]
DROPF = sys.argv[5] if len(sys.argv) > 5 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "plateau_drop.json")
DROP = set(json.load(open(DROPF, encoding="utf-8"))["drop"]) if os.path.exists(DROPF) else set()
D = json.load(open(DATA, encoding="utf-8"))
pos, names = D["nodes"], D["names"]
LAT0 = 35.0035; MX = 111320 * math.cos(math.radians(LAT0)); MY = 110574
def oxy(lat, lon): return ((lon - 135.762) * MX, (lat - LAT0) * MY)
R1 = lambda v: round(v, 1)
R2 = lambda v: round(v, 2)
R3 = lambda v: round(v, 3)

raw = json.load(open(OSM, encoding="utf-8"))["elements"]
rn = {e["id"]: e for e in raw if e["type"] == "node"}
def way_pts(e): return [oxy(rn[r]["lat"], rn[r]["lon"]) for r in e["nodes"] if r in rn]
def centroid(P): return (sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P))

# ---- 道（v6.4：区切りごとの左右の幅つき） ----
def R0(h): return 1.6 if h == 1 else h + 0.8
EDG = []
for i, e in enumerate(D["edges"]):
    a, b, nm, h = e[:4]
    Wf = e[4] if len(e) > 4 else [R0(h), R0(h)]
    EDG.append((pos[a], pos[b], names[nm], h, Wf, e[5] if len(e) > 5 else [min(Wf), min(Wf)]))
edges = [(A, B, nm, h) for A, B, nm, h, _, _ in EDG]
egrid = collections.defaultdict(list)
for j, (A, B, *_r) in enumerate(EDG):
    L = math.dist(A, B) or 1
    for q in range(int(L / 5) + 2):
        f = min(1, q * 5 / L); egrid[(math.floor((A[0] + (B[0] - A[0]) * f) / 20), math.floor((A[1] + (B[1] - A[1]) * f) / 20))].append(j)
def side_w(j, t, sd):
    A, B, nm, h, Wf, _ = EDG[j]; L = math.dist(A, B) or 1e-9; k = len(Wf) // 2; p = min(k - 1, max(0, int(t / L * k)))
    return Wf[2 * p + (0 if sd > 0 else 1)]
def band(x, y):
    """一番近い帯：(はみ出し量（負なら中）, 辺, t, 側)。ゲームの onRoad() と同じ形"""
    best = None; cands = set()
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1): cands.update(egrid.get((math.floor(x / 20) + dx, math.floor(y / 20) + dy), []))
    for j in cands:
        A, B, nm, h, Wf, ext = EDG[j]; L = math.dist(A, B) or 1e-9; ux, uy = (B[0] - A[0]) / L, (B[1] - A[1]) / L
        t = (x - A[0]) * ux + (y - A[1]) * uy; s = (x - A[0]) * -uy + (y - A[1]) * ux
        sd = 1 if s >= 0 else -1; out = abs(s) - side_w(j, t, sd)
        if t < 0: out = max(out, -t - ext[0])
        elif t > L: out = max(out, t - L - ext[1])
        if best is None or out < best[0]: best = (out, j, t, sd)
    return best
def nearest_edge(x, y, pred=lambda e: True):
    best = None
    for j, e in enumerate(edges):
        if not pred(e): continue
        (x1, y1), (x2, y2) = e[0], e[1]; dx, dy = x2 - x1, y2 - y1; L2 = dx * dx + dy * dy or 1
        t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / L2)); qx, qy = x1 + dx * t, y1 + dy * t
        d = math.hypot(x - qx, y - qy)
        if best is None or d < best[0]: best = (d, qx, qy, math.atan2(dy, dx), e, j, t * math.sqrt(L2))
    return best

# ---- PLATEAU の壁と足元の形（消した建物は除く） ----
xs_ = [p[0] for p in pos]; ys_ = [p[1] for p in pos]
X0, X1, Y0, Y1 = min(xs_) - 30, max(xs_) + 30, min(ys_) - 30, max(ys_) + 30
WG, CW = {}, 8.0
FP, FG = [], collections.defaultdict(list)
for o in json.load(open(PARSED)):
    if o["id"] in DROP: continue
    for f in o["F"] or []:
        if len(f) < 3 or not (X0 <= f[0][0] <= X1 and Y0 <= f[0][1] <= Y1): continue
        P = [(p[0], p[1]) for p in f]; bb = (min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P))
        FP.append((P, bb))
        for gx in range(math.floor(bb[0] / CW), math.floor(bb[2] / CW) + 1):
            for gy in range(math.floor(bb[1] / CW), math.floor(bb[3] / CW) + 1): FG[(gx, gy)].append(len(FP) - 1)
    for w in o["W"]:
        if len(w) < 3: continue
        zs = [p[2] for p in w]
        if max(zs) - min(zs) < 2.5: continue
        lo = [p for p in w if p[2] < min(zs) + 0.3]
        if len(lo) < 2: continue
        a, b = max(((p, q) for i, p in enumerate(lo) for q in lo[i + 1:]), key=lambda pq: math.dist(pq[0][:2], pq[1][:2]))
        if math.dist(a[:2], b[:2]) < 1.2: continue
        if not (X0 <= a[0] <= X1 and Y0 <= a[1] <= Y1): continue
        seg2 = (a[0], a[1], b[0], b[1], max(zs) - min(zs))
        for gx in range(math.floor(min(a[0], b[0]) / CW), math.floor(max(a[0], b[0]) / CW) + 1):
            for gy in range(math.floor(min(a[1], b[1]) / CW), math.floor(max(a[1], b[1]) / CW) + 1):
                WG.setdefault((gx, gy), []).append(seg2)
def inpoly(x, y, P):
    c = False
    for i in range(len(P)):
        x1, y1 = P[i]; x2, y2 = P[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c
def in_bldg(x, y):
    for k in FG.get((math.floor(x / CW), math.floor(y / CW)), []):
        P, bb = FP[k]
        if bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3] and inpoly(x, y, P): return True
    return False
def ray_wall(qx, qy, dx, dy, tmax):
    """(qx,qy) から (dx,dy) 方向へ進んで、最初に当たる壁。(t, 壁の向き, 高さ, 壁の線分) を返す"""
    best = None; t = 0.0; seen = set()
    while t <= tmax + CW:
        cx, cy = qx + dx * t, qy + dy * t
        for gx in range(math.floor(cx / CW) - 1, math.floor(cx / CW) + 2):
            for gy in range(math.floor(cy / CW) - 1, math.floor(cy / CW) + 2):
                for s in WG.get((gx, gy), []):
                    if id(s) in seen: continue
                    seen.add(id(s))
                    x1, y1, x2, y2, hh = s; ex, ey = x2 - x1, y2 - y1
                    den = dx * ey - dy * ex
                    if abs(den) < 1e-6: continue
                    tt = ((x1 - qx) * ey - (y1 - qy) * ex) / den; uu = ((x1 - qx) * dy - (y1 - qy) * dx) / den
                    if 0 <= uu <= 1 and 0.3 < tt <= tmax and (best is None or tt < best[0]): best = (tt, math.atan2(ey, ex), hh, s)
        if best and best[0] < t: break
        t += CW
    return best

out = {}
stat = collections.Counter()
# 障害物（看板と重ねないもの）：2D の円 (x, y, 半径, 高さの下, 上, 名前)
OBST = [(p[0], p[1], 0.2, 0, 10, "電柱") for p in D["poles"]] + [(p[0], p[1], 0.35, 0, 6.4, "街灯") for p in D.get("lamps", [])]

# ---- 四条通のアーケード：烏丸通の東から範囲の東端まで、両側の歩道。建物側は帯の端（壁の手前）まで ----
KARASUMA_X = -205
arc, arcol = [], []
for j, (A, B, nm, h) in enumerate(edges):
    if nm != "四条通" or max(A[0], B[0]) < KARASUMA_X + 12: continue
    L = math.dist(A, B) or 1e-9; k = len(EDG[j][4]) // 2
    for p in range(k):
        t0, t1 = p * L / k, (p + 1) * L / k
        P0 = (A[0] + (B[0] - A[0]) * t0 / L, A[1] + (B[1] - A[1]) * t0 / L); P1 = (A[0] + (B[0] - A[0]) * t1 / L, A[1] + (B[1] - A[1]) * t1 / L)
        if max(P0[0], P1[0]) < KARASUMA_X + 12: continue
        if min(P0[0], P1[0]) < KARASUMA_X + 12:      # 烏丸の交差点の中には掛けない
            f = (KARASUMA_X + 12 - P0[0]) / ((P1[0] - P0[0]) or 1e-9); Q = (P0[0] + (P1[0] - P0[0]) * f, P0[1] + (P1[1] - P0[1]) * f)
            if P0[0] < P1[0]: P0 = Q
            else: P1 = Q
        if math.dist(P0, P1) < 0.5: continue
        for side in (1, -1):
            w = EDG[j][4][2 * p + (0 if side > 0 else 1)]
            if w < 7: continue
            arc.append([R1(P0[0]), R1(P0[1]), R1(P1[0]), R1(P1[1]), 4.8, R2(w), side])
for x1, y1, x2, y2, o1, o2, sd in arc:
    L = math.hypot(x2 - x1, y2 - y1) or 1; ux, uy = (x2 - x1) / L, (y2 - y1) / L; nx, ny = -uy * sd, ux * sd
    for t in range(0, int(L), 8):
        c = (x1 + ux * (t + 2) + nx * (o1 + 0.2), y1 + uy * (t + 2) + ny * (o1 + 0.2))
        if all(math.dist(c, q) > 5 for q in arcol): arcol.append([R1(c[0]), R1(c[1])])
out["arcade"] = arc; out["arcol"] = arcol
OBST += [(x, y, 0.2, 0, 5.3, "アーケードの柱") for x, y in arcol]
def under_arcade(x, y):
    for x1, y1, x2, y2, o1, o2, sd in arc:
        L = math.hypot(x2 - x1, y2 - y1) or 1; ux, uy = (x2 - x1) / L, (y2 - y1) / L
        t = (x - x1) * ux + (y - y1) * uy; s = ((x - x1) * -uy + (y - y1) * ux) * sd
        if -1 <= t <= L + 1 and o1 - 1 <= s <= o2 + 3.0: return True    # 屋根の端と壁の間（帯を細くした所）も含める
    return False

# ---- 錦市場：OSM の屋根（building=roof）の範囲にある錦小路通。屋根は両側の壁まで ----
nish = next(e for e in raw if e["type"] == "way" and e.get("tags", {}).get("name") == "錦市場")
NP = way_pts(nish); NX0, NX1 = min(p[0] for p in NP), max(p[0] for p in NP)
seg = []
for j, (A, B, nm, h) in enumerate(edges):
    if nm != "錦小路通": continue
    if max(A[0], B[0]) < NX0 or min(A[0], B[0]) > NX1: continue
    L = math.dist(A, B) or 1e-9; k = len(EDG[j][4]) // 2
    for p in range(k):
        P0 = (A[0] + (B[0] - A[0]) * p / k, A[1] + (B[1] - A[1]) * p / k); P1 = (A[0] + (B[0] - A[0]) * (p + 1) / k, A[1] + (B[1] - A[1]) * (p + 1) / k)
        def clipx(P, Q):
            x = max(NX0, min(NX1, P[0])); f = (x - P[0]) / ((Q[0] - P[0]) or 1e-9); return (x, P[1] + (Q[1] - P[1]) * f) if P[0] != x else P
        A2, B2 = clipx(P0, P1), clipx(P1, P0)
        if math.dist(A2, B2) > 0.3: seg.append([R1(A2[0]), R1(A2[1]), R1(B2[0]), R1(B2[1]), R2(EDG[j][4][2 * p]), R2(EDG[j][4][2 * p + 1])])
gates = []
for X, ang in ((NX0, math.pi), (NX1, 0.0)):     # 西（高倉通側）と東（寺町通側）の入口。面は外を向く
    ends = [(s[0], s[1], s) for s in seg] + [(s[2], s[3], s) for s in seg]
    gx, gy, s = min(ends, key=lambda p: abs(p[0] - X))
    ra = math.atan2(s[3] - s[1], s[2] - s[0])
    gates.append([R1(gx), R1(gy), R3(ang), "錦市場", s[4], s[5], R3(ra)])
    for sd, w in ((1, s[4]), (-1, s[5])):
        OBST.append((gx - math.sin(ra) * w * sd, gy + math.cos(ra) * w * sd, 0.25, 0, 6.6, "錦市場の門の柱"))
out["nishiki"] = {"seg": seg, "gates": gates}
def under_nishiki(x, y):
    for x1, y1, x2, y2, wl, wr in seg:
        L = math.hypot(x2 - x1, y2 - y1) or 1; ux, uy = (x2 - x1) / L, (y2 - y1) / L
        t = (x - x1) * ux + (y - y1) * uy; s = (x - x1) * -uy + (y - y1) * ux
        if -0.5 <= t <= L + 0.5 and -wr - 0.5 <= s <= wl + 0.5: return True
    return False

# ---- 地下鉄・阪急の出入口：小屋（道に沿って 4.4m×2.4m）が帯の中に収まり、建物に入らない位置へ寄せる ----
def zen2han(s): return s.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
def hut_ok(x, y, ang):
    ux, uy = math.cos(ang), math.sin(ang)
    for a in (-2.3, 0, 2.3):
        for b in (-1.3, 0, 1.3):
            px, py = x + ux * a - uy * b, y + uy * a + ux * b
            bd = band(px, py)
            if in_bldg(px, py) or not bd or bd[0] > -0.1: return False
    for ox, oy, r, z0, z1, what in OBST:          # 電柱・街灯・アーケードの柱と重ねない（看板の高さ 3.2m まで）
        if z0 > 3.3: continue
        a, b = (ox - x) * ux + (oy - y) * uy, -(ox - x) * uy + (oy - y) * ux
        if abs(a) < 2.3 + r + 0.15 and abs(b) < 1.3 + r + 0.15: return False
    return True
exits = []
for e in raw:
    t = e.get("tags", {})
    if t.get("railway") != "subway_entrance" or "lat" not in e: continue
    x, y = oxy(e["lat"], e["lon"]); nm = zen2han(t.get("name", "")); ref = t.get("ref") or ""
    m = re.search(r"(\d+)", nm); num = ref or (m.group(1) if m else "")
    # 名前に駅名があればそれを使う。無ければ位置で決める（烏丸通の下＝地下鉄、四条通の下＝阪急）。
    if "地下鉄" in nm or "四条駅" in nm: kind, stn = "subway", "四条駅"
    elif "阪急" in nm or (abs(x - KARASUMA_X) > 25 and abs(y - 25) < 40):
        kind = "hankyu"
        # 駅名が名前に無い出入口は、どちらの駅か確かめられないので駅名を出さない（「阪急電車」と番号だけ）
        stn = "京都河原町駅" if "河原町" in nm else "烏丸駅" if "烏丸" in nm else ""
    elif y > 400: kind, stn = "subway", "烏丸御池駅"
    else: kind, stn = "subway", "四条駅"
    # 出入口は大通り（片側 6m 以上）の歩道にある。細い通りの角にあっても、大通りの方へ寄せる（細い通りをふさがない）
    ne = nearest_edge(x, y, lambda e: e[3] >= 6)
    if not ne or ne[0] > 25: ne = nearest_edge(x, y, lambda e: e[3] > 1)
    if not ne: continue
    d, qx, qy, ang, _, j, tq = ne
    vx, vy = (qx - x), (qy - y); vl = math.hypot(vx, vy) or 1
    placed = None
    for k in range(0, 41):      # 道の中心線の方へ 0.25m ずつ寄せる（最大 10m）
        px, py = x + vx / vl * 0.25 * k, y + vy / vl * 0.25 * k
        if math.hypot(qx - px, qy - py) < 2.5: break
        if hut_ok(px, py, ang): placed = (px, py); break
    if not placed: stat["出入口を置けない：%s %s" % (stn or kind, num)] += 1; continue
    px, py = placed
    side = 1 if (qx - px) * -math.sin(ang) + (qy - py) * math.cos(ang) > 0 else -1
    exits.append([R1(px), R1(py), R3(ang), kind, stn, num, side])
out["exits"] = exits
for x, y, ang, *_r in exits: OBST.append((x, y, 2.5, 0, 2.8, "駅の出入口"))

# ---- 交差点名の標識：OSM の信号の名前＋大通りどうしの交差点（v6.4：日本語だけ） ----
deg = [0] * len(pos); inc = [[] for _ in pos]
for i, e in enumerate(D["edges"]):
    a, b, nm, h = e[:4]
    deg[a] += 1; deg[b] += 1; inc[a].append((b, names[nm], h, i)); inc[b].append((a, names[nm], h, i))
cand = {}
for e in raw:
    t = e.get("tags", {})
    if t.get("highway") == "traffic_signals" and t.get("name") and "lat" in e:
        cand.setdefault(t["name"], []).append(oxy(e["lat"], e["lon"]))
# 大通り（片側 6m 以上）どうしが交わる点。京都の呼び方：四条通との交差点は「四条◯◯」、それ以外は南北の通りを先に
for n in range(len(pos)):
    big = {nm for _, nm, h, _ in inc[n] if h >= 6 and nm}
    if len(big) < 2: continue
    nn = sorted(big)
    short = [s[:-1] if s.endswith("通") else s for s in nn]
    if "四条" in short: o = "四条"; other = [s for s in short if s != "四条"][0]; label = o + other
    else:
        ns = [s for s, full in zip(short, nn) if any(abs(pos[v][0] - pos[n][0]) < abs(pos[v][1] - pos[n][1]) for v, nm2, _, _ in inc[n] if nm2 == full)]
        ew = [s for s in short if s not in ns]
        if not ns or not ew: continue
        label = ns[0] + ew[0]
    cand.setdefault(label, []).append(tuple(pos[n]))
# 河原町通は道のデータが四条通の 50m 手前で切れているので、四条河原町だけは位置を直接与える（四条通と河原町通の交点）
cand.setdefault("四条河原町", []).append((638.0, 29.0))
xs = []
for label, pts in cand.items():
    if not re.search(r"[㐀-鿿]", label): continue
    cx, cy = centroid(pts)
    best = min((n for n in range(len(pos)) if deg[n] >= 3), key=lambda n: math.dist(pos[n], (cx, cy)))
    if math.dist(pos[best], (cx, cy)) > 40: continue
    P = pos[best]
    for v, nm, h, ei in inc[best]:
        if h < 4: continue
        L = math.dist(P, pos[v]) or 1; ux, uy = (pos[v][0] - P[0]) / L, (pos[v][1] - P[1]) / L
        other = max([hh for w, _, hh, _ in inc[best] if w != v] + [3])
        d = min(L * 0.6, other + 2.5)
        # 向かってくる人（v から交差点へ進む人）の左側の歩道の端に柱を立て、標識は柱から道の中ほどへ張り出す
        a, b = D["edges"][ei][:2]; fwd = (a == best)          # 辺の向き（a→b）が交差点→v と同じか
        tt = d if fwd else L - d; sd_edge = -1 if fwd else 1    # 交差点から v を見て右＝v から来る人の左
        w = side_w(ei, tt, sd_edge)
        rx, ry = uy, -ux                                        # 交差点から v を見て右
        o = max(0.6, w - 0.35)
        px, py = P[0] + ux * d + rx * o, P[1] + uy * d + ry * o
        sx, sy = px - rx * 1.2, py - ry * 1.2
        if in_bldg(px, py): continue
        xs.append([R1(sx), R1(sy), R3(math.atan2(uy, ux)), label, "", R1(h), R1(px), R1(py)])
out["xsigns"] = xs
OBST += [(s[6], s[7], 0.15, 0, 5.6, "標識の柱") for s in xs]

# ---- 店名の看板：OSM の店・飲食店・銀行など ----
SKIP_AM = {"parking", "bicycle_parking", "motorcycle_parking", "vending_machine", "toilets", "atm", "post_box", "bench", "waste_basket",
           "telephone", "parking_entrance", "drinking_water", "taxi", "bus_station", "charging_station", "recycling", "shelter", "fountain", "clock"}
KIND = lambda t: ("bank" if t.get("amenity") == "bank" else "temple" if t.get("amenity") == "place_of_worship" else
                  "food" if t.get("amenity") in ("restaurant", "cafe", "fast_food", "bar", "pub", "izakaya", "ice_cream") else
                  "hotel" if t.get("tourism") in ("hotel", "hostel", "guest_house") else "conv" if t.get("shop") == "convenience" else "shop")
pois = []
for e in raw:
    t = e.get("tags", {})
    if not t.get("name"): continue
    if not (t.get("shop") or (t.get("amenity") and t["amenity"] not in SKIP_AM) or t.get("tourism") in ("hotel", "hostel", "museum", "guest_house")): continue
    if t.get("amenity") == "marketplace": continue
    nm = name_ja(t, 12)
    if not nm: stat["名前を出さない（ローマ字だけ・長すぎる）"] += 1; continue
    if e["type"] == "node": x, y = oxy(e["lat"], e["lon"])
    elif e["type"] == "way":
        P = way_pts(e)
        if len(P) < 3: continue
        x, y = centroid(P)
    else: continue
    pois.append((nm, KIND(t), x, y))

class Placed:
    """置いた看板の箱（2D の線分＋高さ）。重なりを調べる"""
    def __init__(self): self.items = []
    def hits(self, p1, p2, z0, z1, gap=0.25):
        for q1, q2, a0, a1, what in self.items:
            if z1 <= a0 or a1 <= z0: continue
            if segdist(p1, p2, q1, q2) < gap: return what
        return None
    def add(self, p1, p2, z0, z1, what): self.items.append((p1, p2, z0, z1, what))
def pseg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]; L2 = dx * dx + dy * dy or 1e-12
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2)); return math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t)
def segdist(a, b, c, d):
    def cr(p, q, r): return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if cr(a, b, c) * cr(a, b, d) < 0 and cr(c, d, a) * cr(c, d, b) < 0: return 0.0
    return min(pseg(a, c, d), pseg(b, c, d), pseg(c, a, b), pseg(d, a, b))
def obst_hit(p1, p2, z0, z1, gap):
    for x, y, r, a0, a1, what in OBST:
        if z1 <= a0 or a1 <= z0: continue
        if pseg((x, y), p1, p2) < r + gap: return what
    return None
PL = Placed()
# 標識・出入口・錦市場の門の看板も、重なりを調べる対象に入れておく
for s in xs:
    ang = s[2]; rx, ry = math.sin(ang), -math.cos(ang)
    PL.add((s[0] - rx * 1.15, s[1] - ry * 1.15), (s[0] + rx * 1.15, s[1] + ry * 1.15), 4.4, 5.16, "交差点名の標識")
for x, y, ang, *_r in exits:
    ux, uy = math.cos(ang), math.sin(ang); PL.add((x - ux * 2.3, y - uy * 2.3), (x + ux * 2.3, y + uy * 2.3), 2.5, 3.3, "駅の出入口の看板")

def wall_spot(x, y, dmax=30, hmin=1):
    """POI の位置から一番近い道へ戻り、そこから POI へ向かって最初に当たる壁。壁沿いの看板の置き場所を返す"""
    ne = nearest_edge(x, y, lambda e: e[3] > hmin)
    if not ne: return None
    d, qx, qy, ang, (A, Bp, rnm, h), j, tq = ne
    if d < 1.0 or d > dmax: return None
    dx, dy = (x - qx) / d, (y - qy) / d
    hit = ray_wall(qx, qy, dx, dy, d + 4)
    if not hit or hit[0] < 1.0: return None
    tt, wang, hh, s = hit
    hx, hy = qx + dx * tt, qy + dy * tt
    nx, ny = math.cos(wang + math.pi / 2), math.sin(wang + math.pi / 2)
    if nx * -dx + ny * -dy < 0: wang += math.pi; nx, ny = -nx, -ny     # 面（法線）は道の方へ
    return dict(hx=hx, hy=hy, wang=wang, nx=nx, ny=ny, hh=hh, seg=s, h=h, j=j)

GAP = 0.12        # 壁から浮かせる距離（m）
LMNAMES = {"大丸", "髙島屋", "藤井大丸"}   # 百貨店は大きな縦長の名前（lmsigns）を出すので、店名の看板は出さない
shops, cand = [], []
PRI = {"bank": 0, "temple": 1, "food": 2, "shop": 2, "conv": 2, "hotel": 3}
for nm, kind, x, y in pois:
    sp = wall_spot(x, y)
    if not sp: stat["壁が見つからない"] += 1; continue
    w = min(4.2, 0.9 + 0.42 * len(nm)) if kind != "temple" else 0.6
    cand.append((PRI[kind], -sp["h"], nm, kind, w, sp))
names_at = collections.defaultdict(list)
for pri, _, nm, kind, w, sp in sorted(cand, key=lambda c: c[:3]):
    if any(math.dist((sp["hx"], sp["hy"]), q) < 80 for q in names_at[nm]): stat["同じ名前が近くにある（重複）"] += 1; continue
    if nm in LMNAMES: stat["百貨店の大きな名前と重複"] += 1; continue
    x1, y1, x2, y2, hh = sp["seg"]; ux, uy = math.cos(sp["wang"]), math.sin(sp["wang"])
    # 壁の線分の上での位置（看板の中心）。壁の端からはみ出さないように寄せ、壁が短ければ縮める
    ta = (x1 - sp["hx"]) * ux + (y1 - sp["hy"]) * uy; tb = (x2 - sp["hx"]) * ux + (y2 - sp["hy"]) * uy
    lo, hi = min(ta, tb) + 0.1, max(ta, tb) - 0.1
    if hi - lo < min(w, 1.2): stat["壁が短い"] += 1; continue
    w = min(w, hi - lo)
    z0, z1 = (1.0, 3.4) if kind == "temple" else (3.6, 4.35) if kind == "bank" else (2.7, 3.75)
    if hh < z1 + 0.3: stat["壁が低い"] += 1; continue
    ok = None
    for sh in (0, 0.8, -0.8, 1.6, -1.6, 2.4, -2.4):
        c = max(lo + w / 2, min(hi - w / 2, sh))
        cx, cy = sp["hx"] + ux * c + sp["nx"] * GAP, sp["hy"] + uy * c + sp["ny"] * GAP
        p1, p2 = (cx - ux * w / 2, cy - uy * w / 2), (cx + ux * w / 2, cy + uy * w / 2)
        # めり込み：看板の両端・中央が（となりの）建物の中に入っていないか
        if any(in_bldg(px + sp["nx"] * 0.02, py + sp["ny"] * 0.02) for px, py in (p1, p2, (cx, cy))): why = "建物にめり込む"; continue
        why = PL.hits(p1, p2, z0, z1) or obst_hit(p1, p2, z0, z1, 0.3)
        if why: continue
        ok = (cx, cy, p1, p2); break
    if not ok: stat["置けない：" + re.sub(r"「.*」", "", why)] += 1; continue
    cx, cy, p1, p2 = ok
    PL.add(p1, p2, z0, z1, "店名の看板「%s」" % nm); names_at[nm].append((cx, cy))
    shops.append([R2(cx), R2(cy), R3(sp["wang"]), nm, kind, R2(w), sp])
    if len(shops) >= 600: break
# 袖看板：大通り（片側 6m 以上）に面した高い建物の店から、15m おきに。アーケード・錦市場の屋根の下には出さない
sode, has_sode = [], set()
for x, y, wang, nm, kind, w, sp in shops:
    if len(sode) >= 120: break
    if sp["h"] < 6 or kind in ("temple", "bank") or sp["hh"] < 9 or len(nm) > 8: continue
    if under_arcade(x, y) or under_nishiki(x, y): continue
    if any(math.dist((x, y), (s[0], s[1])) < 15 for s in sode): continue
    ux, uy = math.cos(wang), math.sin(wang)
    for sh in (1.0, -1.0, 2.0, -2.0):          # 店名の看板の横（壁沿いに少しずらす）
        bx, by = x + ux * (w / 2 + 0.3) * (1 if sh > 0 else -1) * abs(sh), y + uy * (w / 2 + 0.3) * (1 if sh > 0 else -1) * abs(sh)
        p1 = (bx + sp["nx"] * 0.15, by + sp["ny"] * 0.15); p2 = (bx + sp["nx"] * 1.05, by + sp["ny"] * 1.05)
        if in_bldg(*p1) or in_bldg(*p2): continue
        if PL.hits(p1, p2, 4.5, 7.9) or obst_hit(p1, p2, 4.5, 7.9, 0.3): continue
        PL.add(p1, p2, 4.5, 7.9, "袖看板「%s」" % nm)
        sode.append([R2((p1[0] + p2[0]) / 2), R2((p1[1] + p2[1]) / 2), R3(wang), nm]); has_sode.add(id(sp)); break
# 袖看板を出した店は、壁の看板を出さない（同じ店の看板が二重に見えないように）
out["shops"] = [s[:6] for s in shops if id(s[6]) not in has_sode]
out["sode"] = sode

# ---- 目印の建物：百貨店・銀行・寺社（外観を個別にする） ----
LMW = {"Daimaru": ("大丸", "dept"), "髙島屋": ("髙島屋", "dept"), "藤井大丸": ("藤井大丸", "dept")}
lm, lmsigns = [], []
for e in raw:
    t = e.get("tags", {}); nm = t.get("name", "")
    if e["type"] == "way" and nm in LMW:
        P = way_pts(e); cx, cy = centroid(P); disp, kind = LMW[nm]
        lm.append([disp, kind, R1(cx), R1(cy), [[R1(p[0]), R1(p[1])] for p in P]])
        # 大きな縦長の名前：四条通・河原町通・烏丸通に一番近い角に、壁から道へ突き出して出す（両面）
        best = None
        for px, py in P:
            ne = nearest_edge(px, py, lambda e: e[2] in ("四条通", "河原町通", "烏丸通"))
            if ne and (best is None or ne[0] < best[0]): best = (ne[0], px, py, ne)
        if best:
            _, px, py, (d, qx, qy, ang, _, j, tq) = best
            vx, vy = (px - qx), (py - qy); vl = math.hypot(vx, vy) or 1; vx, vy = vx / vl, vy / vl
            hit = ray_wall(qx, qy, vx, vy, vl + 6)
            if hit:
                hx, hy = qx + vx * hit[0], qy + vy * hit[0]; W = 1.8
                cx2, cy2 = hx - vx * (0.15 + W / 2), hy - vy * (0.15 + W / 2)
                lmsigns.append([R2(cx2), R2(cy2), R3(math.atan2(-vy, -vx)), disp, "dept", W, 7.5, 9.0])
                PL.add((hx - vx * 0.15, hy - vy * 0.15), (hx - vx * (0.15 + W), hy - vy * (0.15 + W)), 9.0, 16.5, "百貨店の名前")
    elif t.get("amenity") == "bank" and "lat" in e:
        x, y = oxy(e["lat"], e["lon"]); lm.append([nm, "bank", R1(x), R1(y), None])
    elif e["type"] == "way" and (t.get("building") in ("temple", "shrine") or t.get("amenity") == "place_of_worship") and nm:
        P = way_pts(e)
        if len(P) >= 3: cx, cy = centroid(P); lm.append([nm, "temple", R1(cx), R1(cy), [[R1(p[0]), R1(p[1])] for p in P]])
out["lm"] = lm; out["lmsigns"] = lmsigns

json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print({k: (len(v) if isinstance(v, list) else {kk: len(vv) for kk, vv in v.items()}) for k, v in out.items()})
print(dict(stat))
print("xsigns", sorted({s[3] for s in xs}))
print("exits", len(exits), "/", sum(1 for e in raw if e.get("tags", {}).get("railway") == "subway_entrance"))
