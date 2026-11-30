"""v6.4：道の帯と PLATEAU の建物の重なりを直し、看板の名前を日本語の表記に整える（game/data.json をその場で書き換える）。
使い方: python -I sim/fit_roads.py game/data.json osm/osm-shijo-karasuma.json plateau/raw/bldg_parsed.json sim/plateau_drop.json
（export_game.py のあと、export_real.py・export_plateau.py の前に実行する。何度実行しても同じ結果になる）

1. 道の帯（ゲームで歩ける・路面を描く範囲）は、これまで OSM の道の種類から決めた幅（片側 h＋0.8m）だった。
   京都の細い通りでは実際の建物の間より広く、路面が建物の下に入り込み「道の上に建物が建っている」ように見えていた。
   - 建物は実在の位置（PLATEAU）なので動かさない。道の帯を、区切り（10m まで）ごと・左右ごとに、建物の壁の手前まで細くする
     → 各辺の 5 番目の値 W＝[左, 右, 左, 右, …]（区切りごとの片側の幅、m。左右は a→b の向きで見て）
   - 道の中心線から 1.3m（名前の無い細い道は 1.0m、歩道は 0.6m）より内側に建物がある場所（道の上・道の真ん中に建つ建物）
     - 名前の無い細い道・歩道が大きな建物（150m² 以上）に掛かるもの（建物の中の通路・建物の縁に引かれた歩道・敷地の中の道）：
       建物（百貨店・大きなビルなど）は残し、その道をゲームから外す。ただし外すとコース（4コース・ランダム）のスタート・ゴール・鬼が
       つながらなくなる道、最短の道のりが 3%（最低 15m）より長くなる道は外さず、建物の方を消す。4コースの最短の道のり（L0）は書き直す
     - それ以外（通りの上の小さな建物など）：建物を消す（sim/plateau_drop.json に書き、export_plateau.py が読む）
   - 自動配置の建物（PLATEAU を読めないときの街。blds・real）は、帯と重なるものを消す
   - 帯の外の電柱・腕木が建物に刺さる電柱は、帯の端から 0.85m 内側へ寄せる（腕木が壁に刺さらないように）
2. 看板の名前（pois・コースの看板・袖看板）は name_ja() で日本語の表記にする（export_real.py と同じ規則）
"""
import json, math, sys, re, heapq, collections

DATA, OSM, PARSED, DROP = sys.argv[1:5]
D = json.load(open(DATA, encoding="utf-8"))
pos = D["nodes"]
raw = json.load(open(OSM, encoding="utf-8"))["elements"]
LAT0 = 35.0035; MX = 111320 * math.cos(math.radians(LAT0)); MY = 110574
def oxy(lat, lon): return ((lon - 135.762) * MX, (lat - LAT0) * MY)

# ---------------- 名前 ----------------
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from names_ja import name_ja, JP

# OSM の名前つきの施設（位置つき）
osm_named = []
rn = {e["id"]: e for e in raw if e["type"] == "node"}
for e in raw:
    t = e.get("tags", {})
    if not t.get("name"): continue
    if e["type"] == "node": x, y = oxy(e["lat"], e["lon"])
    elif e["type"] == "way":
        P = [oxy(rn[r]["lat"], rn[r]["lon"]) for r in e["nodes"] if r in rn]
        if not P: continue
        x, y = sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P)
    else: continue
    osm_named.append((x, y, t))
def lookup(name, x, y, r=3.0):
    """data.json の名前（以前は途中で切っていた）と位置から、元の OSM のタグを探す"""
    best = None
    for ox, oy, t in osm_named:
        d = math.hypot(ox - x, oy - y)
        if d > r: continue
        cands = {t.get("name", ""), t.get("name:ja", ""), name_ja(t) or ""}
        if any(c and (c.startswith(name.strip()) or name.strip().startswith(c)) for c in cands):
            if best is None or d < best[0]: best = (d, t)
    return best[1] if best else None

# ---------------- 建物（PLATEAU の足元の形） ----------------
xs_ = [p[0] for p in pos]; ys_ = [p[1] for p in pos]
X0, X1, Y0, Y1 = min(xs_) - 30, max(xs_) + 30, min(ys_) - 30, max(ys_) + 30
BL = []          # [id, [多角形], 面積, bbox]
for o in json.load(open(PARSED)):
    F = o["F"]
    if not F: continue
    P = [q for f in (o["F"] or o["R"] or o["W"]) for q in f]
    cx = sum(q[0] for q in P) / len(P); cy = sum(q[1] for q in P) / len(P)
    if not (X0 <= cx <= X1 and Y0 <= cy <= Y1): continue
    polys = [[(p[0], p[1]) for p in f] for f in F if len(f) >= 3]
    area = sum(abs(sum(P[i][0] * P[i - 1][1] - P[i - 1][0] * P[i][1] for i in range(len(P)))) / 2 for P in polys)
    bb = (min(p[0] for P in polys for p in P), min(p[1] for P in polys for p in P), max(p[0] for P in polys for p in P), max(p[1] for P in polys for p in P))
    BL.append([o["id"], polys, area, bb])
G = 8.0
bgrid = collections.defaultdict(list)       # 区画 → 建物の番号
for k, (_, polys, _, bb) in enumerate(BL):
    for gx in range(math.floor(bb[0] / G), math.floor(bb[2] / G) + 1):
        for gy in range(math.floor(bb[1] / G), math.floor(bb[3] / G) + 1): bgrid[(gx, gy)].append(k)
def inpoly(x, y, P):
    c = False
    for i in range(len(P)):
        x1, y1 = P[i]; x2, y2 = P[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c
def bldg_at(x, y, alive):
    for k in bgrid.get((math.floor(x / G), math.floor(y / G)), []):
        if k in alive:
            bb = BL[k][3]
            if bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3] and any(inpoly(x, y, P) for P in BL[k][1]): return k
    return None
def ray(x, y, dx, dy, tmax, alive):
    """(x,y) から (dx,dy) へ進んで最初に当たる建物の壁までの距離と、その建物"""
    best = (tmax, None)
    seen = set()
    steps = int(tmax / G) + 2
    for s in range(steps + 1):
        cx, cy = x + dx * s * G, y + dy * s * G
        for gx in range(math.floor(cx / G) - 1, math.floor(cx / G) + 2):
            for gy in range(math.floor(cy / G) - 1, math.floor(cy / G) + 2):
                for k in bgrid.get((gx, gy), []):
                    if k in seen or k not in alive: continue
                    seen.add(k)
                    for P in BL[k][1]:
                        for i in range(len(P)):
                            (x1, y1), (x2, y2) = P[i - 1], P[i]; ex, ey = x2 - x1, y2 - y1
                            den = dx * ey - dy * ex
                            if abs(den) < 1e-9: continue
                            tt = ((x1 - x) * ey - (y1 - y) * ex) / den; uu = ((x1 - x) * dy - (y1 - y) * dx) / den
                            if 0 <= uu <= 1 and 0 <= tt < best[0]: best = (tt, k)
    return best

# ---------------- 道 ----------------
def R0(h): return 1.6 if h == 1 else h + 0.8          # これまでの片側の幅
def CORE(h, nm=1): return 0.6 if h == 1 else 1.0 if (h <= 3.5 and not nm) else 1.3   # これより内側の建物は消す（歩道 0.6m、名前の無い細い道 1.0m、通り 1.3m）
PIECE = 10.0
edges = [e[:4] for e in D["edges"]]
names = D["names"]

def graph(E):
    adj = collections.defaultdict(list)
    for a, b, nm, h in E: L = math.dist(pos[a], pos[b]); adj[a].append((b, L)); adj[b].append((a, L))
    return adj
def dij(adj, s):
    d = {s: 0.0}; q = [(0.0, s)]
    while q:
        du, u = heapq.heappop(q)
        if du > d[u]: continue
        for v, L in adj[u]:
            if du + L < d.get(v, 1e18): d[v] = du + L; heapq.heappush(q, (du + L, v))
    return d
pairs = [(c["start"], c["gn"]) for c in D["courses"]] + [(p[4], p[3]) for p in D["pool"]]
pairs += [(c["oni"], c["start"]) for c in D["courses"]] + [(p[5], p[4]) for p in D["pool"]]
def course_lengths(E):
    adj = graph(E); out = {}
    for s in {s for s, _ in pairs}:
        d = dij(adj, s)
        for s2, g in pairs:
            if s2 == s: out[(s, g)] = d.get(g, 1e18)
    return out

# (b) 区切りごと・左右ごとの幅。建物の足元の形の辺を、区切りの長方形で切って、中心線に一番近い所を求める（見落としが無いように解析的に）。
#     CORE より内側に入る建物は消す
def clip(ta, sa, tb, sb, tlo, thi, slo, shi):
    """線分 (ta,sa)-(tb,sb) のうち、長方形 [tlo,thi]×[slo,shi] の中にある部分の両端（無ければ None）"""
    u0, u1 = 0.0, 1.0
    for p0, dp, lo, hi in ((ta, tb - ta, tlo, thi), (sa, sb - sa, slo, shi)):
        if abs(dp) < 1e-12:
            if p0 < lo or p0 > hi: return None
            continue
        v0, v1 = (lo - p0) / dp, (hi - p0) / dp
        if v0 > v1: v0, v1 = v1, v0
        u0, u1 = max(u0, v0), min(u1, v1)
        if u0 > u1: return None
    return [(ta + (tb - ta) * u, sa + (sb - sa) * u) for u in (u0, u1)]
def local_polys(i, x0, y0, x1, y1):
    """辺 i の座標（t：沿う方向、s：左が正）に直した、近くの建物の足元の辺"""
    a, b, nm, h = edges[i]; A, B = pos[a], pos[b]; L = math.dist(A, B) or 1e-9; ux, uy = (B[0] - A[0]) / L, (B[1] - A[1]) / L
    ks = set()
    for gx in range(math.floor(x0 / G), math.floor(x1 / G) + 1):
        for gy in range(math.floor(y0 / G), math.floor(y1 / G) + 1): ks.update(k for k in bgrid.get((gx, gy), []) if k in alive)
    out = []
    for k in ks:
        for P in BL[k][1]:
            Q = [((x - A[0]) * ux + (y - A[1]) * uy, -(x - A[0]) * uy + (y - A[1]) * ux) for x, y in P]
            for j in range(len(Q)): out.append((k, Q[j - 1], Q[j]))
    return out, L
def widths(i):
    """区切りごとの [左, 右] の幅と、CORE より内側に入る建物"""
    a, b, nm, h = edges[i]; A, B = pos[a], pos[b]; r = R0(h) + 0.2
    segs, L = local_polys(i, min(A[0], B[0]) - r - 1, min(A[1], B[1]) - r - 1, max(A[0], B[0]) + r + 1, max(A[1], B[1]) + r + 1)
    k = max(1, math.ceil(L / PIECE)); out, core = [], {}
    for p in range(k):
        t0, t1 = p * L / k, (p + 1) * L / k; ws = []
        for sd in (1, -1):
            w = R0(h)
            for kb, (ta, sa), (tb, sb) in segs:
                c = clip(ta, sa, tb, sb, t0 - 0.3, t1 + 0.3, 0 if sd > 0 else -r, r if sd > 0 else 0)   # 境目の角を見落とさないよう 0.3m ずつ重ねる
                if not c: continue
                m = min(abs(c[0][1]), abs(c[1][1]))
                if m < CORE(h, nm): core[kb] = m
                w = min(w, m - 0.15)
            ws.append(w)
        out.append(ws)
    return out, core
alive = set(range(len(BL)))
drop_reason = {}
kept = list(range(len(edges)))
# (a) 道の中心線の近く（CORE より内側）に建物があるもの
#     名前の無い細い道・歩道が大きな建物（150m² 以上）に掛かるとき（建物の中の通路、建物の縁に引かれた歩道など）は、建物ではなく道を外す。
#     ただし外すとコース（4コース・ランダム）のスタート・ゴール・鬼がつながらなくなる道、最短の道のりが 5%（最低 20m）より長くなる道は外さない。
#     その道（駅の出入口から建物の入口へ入る数 m の行き止まり、C02 のゴールの学校の敷地の小道など）は例外として、建物も道も残す（ENTR）
conf = {}
for i in range(len(edges)):
    _, core = widths(i)
    if core: conf[i] = core
def minor(i): return edges[i][3] == 1 or (edges[i][3] <= 3.5 and not names[edges[i][2]])
cand_rm = sorted((i for i, core in conf.items() if minor(i) and any(BL[kb][2] >= 150 for kb in core)), key=lambda i: -max(BL[kb][2] for kb in conf[i]))
base_len = course_lengths(edges)
remove_edges = set(); kept_minor = []
for i in cand_rm:
    E2 = [e for j, e in enumerate(edges) if j not in remove_edges and j != i]
    now = course_lengths(E2)
    if all(now[k] <= base_len[k] + max(20, base_len[k] * 0.05) for k in base_len): remove_edges.add(i)
    else: kept_minor.append(i)
final_len = course_lengths([e for j, e in enumerate(edges) if j not in remove_edges])
for c in D["courses"]: c["L0"] = round(final_len[(c["start"], c["gn"])])
len_change = {c["id"]: round(final_len[(c["start"], c["gn"])] - base_len[(c["start"], c["gn"])], 1) for c in D["courses"]}
pool_change = max(final_len[k] - base_len[k] for k in base_len)
kept = [j for j in range(len(edges)) if j not in remove_edges]
ENTR = {i: {kb for kb in conf[i] if BL[kb][2] >= 150} for i in kept_minor}     # 例外の道と、残す建物

for rep in range(6):          # 消した建物の分だけ幅が戻るので、くり返す
    W, newly = {}, 0
    for i in kept:
        W[i], core = widths(i)
        for kb, m in core.items():
            if kb in ENTR.get(i, ()): continue
            if kb in alive: alive.discard(kb); newly += 1; drop_reason[BL[kb][0]] = "道の真ん中に入り込む（%s、中心から %.1fm）" % (names[edges[i][2]] or "名前の無い道", m)
    if not newly: break

# ---------------- 書き出し ----------------
old_edges = D["edges"]
D["edges"] = [list(edges[i][:4]) + [[round(max(0.35 if i in ENTR else CORE(edges[i][3], edges[i][2]), w), 2) for ws in W[i] for w in ws]] for i in kept]
narrow = sum(1 for i in kept for ws in W[i] for w in ws if w < R0(edges[i][3]) - 0.05)
pieces = sum(len(W[i]) * 2 for i in kept)

# 電柱：帯の端から 0.3m 内側へ（建物の壁から離す）。電線は柱どうしを結ぶので、柱の番号は変えない
egrid = collections.defaultdict(list)
for j, e in enumerate(D["edges"]):
    a, b = e[0], e[1]
    for q in range(int(math.dist(pos[a], pos[b]) / 5) + 2):
        f = min(1, q * 5 / (math.dist(pos[a], pos[b]) or 1)); x = pos[a][0] + (pos[b][0] - pos[a][0]) * f; y = pos[a][1] + (pos[b][1] - pos[a][1]) * f
        egrid[(math.floor(x / 20), math.floor(y / 20))].append(j)
# 辺の両端の延長（交差点の角を埋める。以前は片側の幅の分だけ延ばしていた）：その先の建物の壁の手前まで
for j, e in enumerate(D["edges"]):
    i = kept[j]; a, b, nm, h, Wf = e; A, B = pos[a], pos[b]; r = R0(h) + 0.2
    segs, L = local_polys(i, min(A[0], B[0]) - r - 1, min(A[1], B[1]) - r - 1, max(A[0], B[0]) + r + 1, max(A[1], B[1]) + r + 1)
    ext = []
    for end, wl, wr in ((0, Wf[0], Wf[1]), (1, Wf[-2], Wf[-1])):
        m = min(wl, wr)
        for kb, (ta, sa), (tb, sb) in segs:
            c = clip(ta, sa, tb, sb, -m - 0.2, 0, -wr, wl) if end == 0 else clip(ta, sa, tb, sb, L, L + m + 0.2, -wr, wl)
            if not c: continue
            d = min(-c[0][0], -c[1][0]) if end == 0 else min(c[0][0] - L, c[1][0] - L)
            m = min(m, d - 0.15)
        ext.append(round(max(0.0, m), 2))
    e.append(ext)
def band(x, y):
    """一番近い帯：(はみ出し量（負なら中）, 辺, 中心線への足, 側, 区切り)。ゲームの onRoad() と同じ形（区切りごとの長方形＋両端の延長）"""
    best = None
    cands = set()
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1): cands.update(egrid.get((math.floor(x / 20) + dx, math.floor(y / 20) + dy), []))
    for j in cands:
        a, b, nm, h, Wf, ext = D["edges"][j]; A, B = pos[a], pos[b]; L = math.dist(A, B) or 1e-9
        ux, uy = (B[0] - A[0]) / L, (B[1] - A[1]) / L
        t = (x - A[0]) * ux + (y - A[1]) * uy; s = (x - A[0]) * -uy + (y - A[1]) * ux
        k = len(Wf) // 2; p = min(k - 1, max(0, int(t / L * k)))
        wl, wr = Wf[2 * p], Wf[2 * p + 1]
        out = (s - wl) if s >= 0 else (-s - wr)
        if t < 0: out = max(out, -t - ext[0])
        elif t > L: out = max(out, t - L - ext[1])
        if best is None or out < best[0]: best = (out, j, t, 1 if s >= 0 else -1, p)
    return best
moved = 0
for P in D["poles"]:
    x, y = P[0], P[1]
    arm = [(x + math.cos(P[2] + math.pi / 2) * 0.85 * q, y + math.sin(P[2] + math.pi / 2) * 0.85 * q) for q in (1, -1)]
    if bldg_at(x, y, alive) is None and all(bldg_at(ax, ay, alive) is None for ax, ay in arm) and (band(x, y) or (1,))[0] <= 0: continue   # 帯の中で、腕木も壁に刺さらなければ動かさない
    bd = band(x, y)
    if not bd: continue
    _, j, t, sd, p = bd; a, b, nm, h, Wf, _ = D["edges"][j]; A, B = pos[a], pos[b]; L = math.dist(A, B) or 1e-9
    ux, uy = (B[0] - A[0]) / L, (B[1] - A[1]) / L; t = max(0, min(L, t)); w = Wf[2 * p + (0 if sd > 0 else 1)]
    done = False
    for arm_a in (P[2], math.atan2(uy, ux) - math.pi / 2):   # 腕木の向き：元のまま、だめなら道に沿う向き
        for o in (w - 0.85, w - 1.3, w - 1.8, 0.6, 0.0):      # 腕木（長さ 1.6m）が壁に刺さらない位置
            o = max(0.0, o); x2, y2 = A[0] + ux * t - uy * o * sd, A[1] + uy * t + ux * o * sd
            arm = [(x2 + math.cos(arm_a + math.pi / 2) * 0.85 * q, y2 + math.sin(arm_a + math.pi / 2) * 0.85 * q) for q in (1, -1)]
            if bldg_at(x2, y2, alive) is None and all(bldg_at(ax, ay, alive) is None for ax, ay in arm): done = True; break
        if done: P[2] = round(arm_a, 3); break
    P[0], P[1] = round(x2, 1), round(y2, 1); moved += 1

# 道から外れた電柱（外した道の電柱など）・どうしても建物に刺さる電柱は消し、その電柱につながる電線も消す
def pole_bad(P):
    x, y, a = P; arm = [(x + math.cos(a + math.pi / 2) * 0.85 * q, y + math.sin(a + math.pi / 2) * 0.85 * q) for q in (1, -1)]
    bd = band(x, y)
    return not bd or bd[0] > 0 or bldg_at(x, y, alive) is not None or any(bldg_at(ax, ay, alive) is not None for ax, ay in arm)
keep_p = [k for k, P in enumerate(D["poles"]) if not pole_bad(P)]
newi = {k: n for n, k in enumerate(keep_p)}
poles_removed = len(D["poles"]) - len(keep_p)
D["poles"] = [D["poles"][k] for k in keep_p]
D["wires"] = [[newi[i], newi[j]] for i, j in D["wires"] if i in newi and j in newi]
# 大通りの街灯（以前はゲームの中で片側 h+0.3m に置いていた）：左側の帯の端から 0.5m 内側
lamps = []
for a, b, nm, h, Wf, _ in D["edges"]:
    if h < 6: continue
    A, B = pos[a], pos[b]; L = math.dist(A, B) or 1e-9; ux, uy = (B[0] - A[0]) / L, (B[1] - A[1]) / L; k = len(Wf) // 2
    for q in range(0, int(L), 26):
        p = min(k - 1, int(q / L * k)); o = Wf[2 * p] - 0.5
        lamps.append([round(A[0] + ux * q - uy * o, 1), round(A[1] + uy * q + ux * o, 1)])
D["lamps"] = lamps
# 横断歩道：長さ（片側）を、その場所の帯の幅までにする
for c in D["cross"]:
    bd = band(c[0], c[1])
    if bd:
        a, b, nm, h, Wf, _ = D["edges"][bd[1]]; p = bd[4]; c[3] = round(min(c[3], Wf[2 * p], Wf[2 * p + 1]), 2)

# 自動配置の建物（PLATEAU を読めないとき）：帯と重なるものは消す
def rect_hits(x, y, w, d, ang):
    c, s = math.cos(ang), math.sin(ang)
    for a in (-w / 2, 0, w / 2):
        for b in (-d / 2, 0, d / 2):
            px, py = x + c * a - s * b, y + s * a + c * b
            bd = band(px, py)
            if bd and bd[0] < -0.05: return True
    return False
nb0, nr0 = len(D["blds"]), len(D["real"])
D["blds"] = [bb for bb in D["blds"] if not rect_hits(bb[0], bb[1], bb[2], bb[3], bb[5])]
def poly_hits(P):
    for i in range(len(P)):
        (x1, y1), (x2, y2) = P[i - 1], P[i]
        for f in (0, 0.25, 0.5, 0.75):
            bd = band(x1 + (x2 - x1) * f, y1 + (y2 - y1) * f)
            if bd and bd[0] < -0.05: return True
    return False
D["real"] = [r for r in D["real"] if not poly_hits(r[3])]

# 名前：pois・コースの看板・袖看板
EXTRA = {"錦市場": ["錦"], "京都府京都文化博物館": ["文化博物館"], "京都文化博物館": ["文化博物館"], "御射山公園": ["御射山"], "京都市学校歴史博物館": ["学校歴史"]}
def bad_for(goal, text):
    if any(t in text for t in EXTRA.get(goal, [])): return True
    core = re.sub(r"[（(].*", "", goal); toks = [core, core[:2]] + [t for t in re.split(r"[・ 　]", core) if len(t) >= 2]
    return any(t and t in text for t in toks)
stat_names = collections.Counter()
newp = []
for nm, x, y in D["pois"]:
    t = lookup(nm, x, y)
    s = name_ja(t) if t else (nm.strip() if JP.search(nm) and not re.search(r"[A-Za-z]{3,}", nm) else None)
    stat_names["pois_" + ("same" if s == nm.strip() else "changed" if s else "dropped")] += 1
    if s: newp.append([s, x, y])
D["pois"] = newp
for c in D["courses"]:
    out = []
    for sg in c["signs"]:
        lines = []
        for k, ln in enumerate(sg["t"]):
            if k == 0 and ("通" in ln or "・" in ln) and not re.search(r"[A-Za-z]", ln): lines.append(ln); continue
            x, y = pos[sg["n"]]
            cand = [p for p in D["pois"] if math.hypot(p[1] - x, p[2] - y) < 35 and not bad_for(c["goal"], p[0])]
            cand.sort(key=lambda p: math.hypot(p[1] - x, p[2] - y))
            if cand: lines.append(cand[0][0])
            stat_names["course_line_" + ("same" if cand and cand[0][0] == ln.strip() else "changed" if cand else "dropped")] += 1
        if lines: out.append({"n": sg["n"], "t": lines})
    c["signs"] = out
D["kanban"] = []          # v6.4：袖看板は export_real.py が店名の看板と合わせて作る（同じ店の看板が二重に出ないように）

json.dump(D, open(DATA, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
drops = sorted(drop_reason.items())
json.dump({"drop": [k for k, _ in drops], "reason": dict(drops),
           "entr": [[pos[edges[i][0]], pos[edges[i][1]], [BL[kb][0] for kb in ENTR[i]]] for i in ENTR]}, open(DROP, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
rm = collections.Counter(("歩道" if edges[i][3] == 1 else names[edges[i][2]] or "名前の無い道") for i in remove_edges)
print({"edges": len(edges), "removed_edges": len(remove_edges), "entrance_exceptions": len(ENTR), "course_L0_change": len_change, "max_pool_change": round(pool_change, 1), "removed_by_kind": dict(rm), "drop_bldg": len(drops),
       "narrowed_pieces": narrow, "pieces": pieces, "poles_moved": moved, "poles_removed": poles_removed, "blds": (nb0, len(D["blds"])), "real": (nr0, len(D["real"])), **stat_names})
