"""v6.25：架空の街のマップ（F2 など）の道を作り、コース作りの3条件で確かめる（networkx を使わない）
使い方：
  python -I sim/fict_maps.py make f2            # 下の DESIGNS から game/fictmaps/f2.json を書く（交差点の点を両方の道に入れる）
  python -I sim/fict_maps.py check f2           # 道の数・交差点・行き止まり・コースの3条件を表示
  python -I sim/fict_maps.py search f2          # ゴールを固定して、3条件を満たすスタートと鬼の位置を探す
道の形は game/fict.js の makeGraph() と同じ（20m ごとに点を足す。点は 0.1m に丸めて同じなら同じ点）。
3条件は sim/courses.py と同じ考え方：
  ① 最短より 15〜40% 長い別の道があり（最短と共通の辺が半分未満）、② 分かれるまでの距離が最短の半分未満、
  ③ 選ぶ道で鬼との差が 30m 以上変わる分かれ道が 2つ以上（ゴールへの残りが 1.4 倍以内の選択肢どうし）
"""
import sys, os, json, math, heapq, random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTDIR = os.path.join(ROOT, "game", "fictmaps")

# 道の種類：band＝道の帯の片側の幅（当たり判定・路面）、h＝道の格（鬼の見え方などに使う値。F1 と同じ尺度）、zone＝沿いの建物の種類（blender/layout.py）
KIND = {"mid": dict(hw=4.5, h=4.5, zone="mid"), "lane": dict(hw=2.6, h=3, zone="narrow"), "alley": dict(hw=1.4, h=1, zone="alley"),
        # v6.26（F3）：アーケード（屋根のある商店街。歩くだけの石畳、幅 7m）と、アーケードと裏路地を結ぶ抜け道（幅 2.4m）
        "arcade": dict(hw=3.5, h=4.5, zone="arcade"), "passage": dict(hw=1.2, h=1, zone="alley")}

DESIGNS = {
    # F2「路地の住宅街」：約 250m 四方。南の商店の通り1本、細い通り（車1台分）7本、路地（人だけ）10本。交差点の間隔は 30〜60m
    "f2": dict(
        title="路地の住宅街", extent=125,
        names=["", "藤棚通", "柊町通", "桔梗通", "蛍ヶ辻通", "千鳥通", "釣瓶通", "糸屋通", "鳴子通",
               "狸ノ図子", "井筒ノ辻子", "鈴蘭ノ図子", "提灯小路", "糸車ノ図子", "風車ノ図子", "行灯ノ図子", "時雨ノ図子", "小槌ノ図子", "鬼灯ノ図子"],
        paths=[
            (1, "mid", [(-125, -90), (125, -90)]),
            (2, "lane", [(-95, -90), (-95, 115)]),
            (3, "lane", [(-35, -90), (-35, -20), (-31, 40), (-31, 115)]),
            (4, "lane", [(25, -90), (25, 115)]),
            (5, "lane", [(85, -90), (81, 36), (89, 115)]),
            (6, "lane", [(-125, -20), (125, -23)]),
            (7, "lane", [(-125, 40), (-31, 40), (25, 44), (81, 36), (125, 40)]),
            (8, "lane", [(-95, 115), (89, 115)]),
            (9, "alley", [(-95, 10), (-65, 12), (-33.2, 10)]),
            (10, "alley", [(-65, -90), (-67, -55), (-65, -20)]),
            (11, "alley", [(-31, 78), (-3, 80), (25, 76)]),
            (12, "alley", [(-3, -90), (-5, -55), (-2, -21)]),
            (13, "alley", [(25, 8), (53, 11), (82, 8)]),
            (14, "alley", [(53, 11), (52, -22)]),
            (15, "alley", [(-65, 40), (-64, 72)]),            # 行き止まり
            (16, "alley", [(53, 115), (54, 90)]),             # 行き止まり
            (17, "alley", [(85, 78), (105, 80), (125, 78)]),
            (18, "alley", [(-125, 78), (-95, 78)]),
        ],
        # ゴール：北東の行き止まりの路地（16）の奥の銭湯（架空）。路地の突き当たりに正面を向ける
        goal=dict(name="狐火湯", node=(54, 90), front=(0, 1), w=16, d=13),   # front＝建物の正面が向く向き（路地は北から来て、ここで行き止まり）
        scale=1.15,   # 形はそのままで 1.15 倍（スタートからゴールまでの道のりを長くするため）
        # コース（拡大後の座標）：search の結果から。スタートは南の商店の通り（藤棚通）と桔梗通の交差点、鬼は西の柊町通の北（道のりで約101m）
        course=dict(start=(-40.25, -103.5), oni=(-109.25, -71.46)),
        oniTune=None,   # このマップだけの鬼の設定（自動プレイで決める）
        lv=["n", "ふつう"],
    ),
    # F3「商店街とアーケードと裏路地」：約 300m×220m。東西に長いアーケード（約250m。遠くまで見通せて危ない）、並行する南北の裏路地、
    # アーケードと裏路地を 20〜35m ごとに結ぶ抜け道（2本は行き止まり）、外側の細い通り。名前はすべて架空
    "f3": dict(
        title="商店街とアーケード", extent=(150, 110), arcade_name="宵宮商店街",
        names=["", "宵宮商店街", "桐ノ木通", "楓通", "雀町通", "燕町通", "柳通", "榎通", "北裏小路", "南裏小路",
               "鼠ノ抜け", "猫ノ抜け", "兎ノ抜け", "狸ノ抜け", "狐ノ抜け", "鶴ノ抜け", "亀ノ抜け", "鷺ノ抜け", "鴨ノ抜け",
               "糸巻ノ図子", "風鈴ノ図子", "竹籠ノ図子", "団扇ノ図子"],
        paths=[
            (1, "arcade", [(-125, 0), (125, 0)]),
            (2, "lane", [(-125, -110), (-125, 110)]),
            (3, "lane", [(125, -110), (125, 110)]),
            (4, "lane", [(-150, 85), (150, 85)]),
            (5, "lane", [(-150, -85), (150, -85)]),
            (6, "lane", [(-35, -85), (-35, 85)]),
            (7, "lane", [(45, -85), (45, 85)]),
            (8, "alley", [(-125, 30), (-80, 32), (-35, 29), (5, 31), (45, 29), (85, 32), (125, 30)]),
            (9, "alley", [(-125, -30), (-80, -32), (-35, -29), (5, -31), (45, -29), (85, -32), (125, -30)]),
            # 抜け道（北）
            (10, "passage", [(-100, 0), (-100, 31.1)]),
            (11, "passage", [(-60, 0), (-60, 30.9)]),
            (12, "passage", [(-5, 0), (-5, 18)]),            # 行き止まり
            (13, "passage", [(70, 0), (70, 30.9)]),
            (14, "passage", [(100, 0), (100, 31.2)]),
            # 抜け道（南）
            (15, "passage", [(-80, 0), (-80, -32)]),
            (16, "passage", [(-15, 0), (-15, -30)]),
            (17, "passage", [(20, 0), (20, -18)]),           # 行き止まり
            (18, "passage", [(85, 0), (85, -32)]),
            # 裏路地から外の通りへ
            (19, "alley", [(-80, 32), (-80, 62)]),            # 行き止まり
            (20, "alley", [(20, 30.25), (20, 85)]),
            (21, "alley", [(-60, -30.7), (-60, -85)]),
            (22, "alley", [(100, 85), (100, 103)]),           # 行き止まり（奥にゴール）
        ],
        goal=dict(name="笹鳴湯", node=(100, 103), front=(0, -1), w=16, d=13),
        scale=(1.2, 1.0),   # 東西だけ 1.2 倍（アーケード約 300m。スタートからゴールまで 400m 以上にし、スタートの背後に鬼を置けるように）
        # コース（拡大後の座標）：スタートは南裏小路の西の入口（桐ノ木通との交差点。北 30m がアーケードの西の門）、鬼は燕町通の西（道のりで約85m）。
        # アーケードの西の門の前からだと最短 372m（3条件は満たす）だったので、400m 以上になるこちらにした（search の結果）
        course=dict(start=(-150, -30), oni=(-180, -85)),
        oniTune=None,
        lv=["n", "ふつう"],
    ),
}

def seg_inter(p, q, r, s):
    """線分 pq と rs の交点（端を含む）。なければ None"""
    d = (q[0] - p[0]) * (s[1] - r[1]) - (q[1] - p[1]) * (s[0] - r[0])
    if abs(d) < 1e-9: return None
    t = ((r[0] - p[0]) * (s[1] - r[1]) - (r[1] - p[1]) * (s[0] - r[0])) / d
    u = ((r[0] - p[0]) * (q[1] - p[1]) - (r[1] - p[1]) * (q[0] - p[0])) / d
    if -1e-6 <= t <= 1 + 1e-6 and -1e-6 <= u <= 1 + 1e-6: return (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]), t, u)
    return None

def proj(p, a, b):
    L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2; t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2))
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])), t

def make(name):
    D = DESIGNS[name]; k = D.get("scale", 1.0); kx, ky = (k, k) if not isinstance(k, (list, tuple)) else k   # v6.26：縦横で別の倍率も
    paths = [[nm, kind, [(float(p[0]) * kx, float(p[1]) * ky) for p in pts]] for nm, kind, pts in D["paths"]]
    # 1) 端の点が別の道の線分の 2m 以内なら、その上へ寄せる
    for i, P in enumerate(paths):
        for end in (0, -1):
            p = P[2][end]
            for j, Q in enumerate(paths):
                if i == j: continue
                for kq in range(len(Q[2]) - 1):
                    c, t = proj(p, Q[2][kq], Q[2][kq + 1])
                    if math.dist(c, p) < 2.0: P[2][end] = c
    # 2) 交点を両方の道の点として入れる
    pts_add = [set() for _ in paths]
    for i, P in enumerate(paths):
        for j, Q in enumerate(paths):
            if j <= i: continue
            for a in range(len(P[2]) - 1):
                for b in range(len(Q[2]) - 1):
                    x = seg_inter(P[2][a], P[2][a + 1], Q[2][b], Q[2][b + 1])
                    if x: pts_add[i].add((a, x[2], round(x[0], 1), round(x[1], 1))); pts_add[j].add((b, x[3], round(x[0], 1), round(x[1], 1)))
    out = []
    for i, (nm, kind, pts) in enumerate(paths):
        new = []
        for a in range(len(pts)):
            new.append((round(pts[a][0], 1), round(pts[a][1], 1)))
            if a < len(pts) - 1:
                for _, t, x, y in sorted(v for v in pts_add[i] if v[0] == a):
                    if 1e-6 < t < 1 - 1e-6: new.append((x, y))
        # 端の点と交点が同じ（T の字）なら、交点の値にそろえる
        for _, t, x, y in pts_add[i]:
            for e in (0, len(new) - 1):
                if math.dist(new[e], (x, y)) < 0.05: new[e] = (x, y)
        ded = [new[0]] + [q for p, q in zip(new, new[1:]) if math.dist(p, q) > 0.05]
        out.append(dict(nm=nm, kind=kind, h=KIND[kind]["h"], hw=KIND[kind]["hw"], zone=KIND[kind]["zone"], pts=[list(p) for p in ded]))
    G0 = D["goal"]; gx, gy = round(G0["node"][0] * kx, 1), round(G0["node"][1] * ky, 1); fx, fy = G0["front"]
    # 敷地：正面（道の側）の左端 A、正面に沿う向き u、奥への向き n（blender/layout.py の mk_lot と同じ）。道の帯の端から 0.6m 奥に正面
    n = (-fx, -fy); u = (n[1], -n[0]); w, d = G0["w"], G0["d"]
    A = (round(gx + n[0] * 0.6 - u[0] * w / 2, 2), round(gy + n[1] * 0.6 - u[1] * w / 2, 2))
    goal = dict(name=G0["name"], node=[gx, gy], lot=dict(A=list(A), u=list(u), n=list(n), w=w, d=d))
    ext = D["extent"]; ext = [round(ext[0] * kx), round(ext[1] * ky)] if isinstance(ext, (list, tuple)) else round(ext * k)
    js = dict(id=name.upper(), title=D["title"], extent=ext, names=D["names"], paths=out, goal=goal, course=D["course"], lv=D["lv"])
    if D.get("arcade_name"): js["arcadeName"] = D["arcade_name"]
    if D.get("oniTune"): js["oniTune"] = D["oniTune"]
    os.makedirs(OUTDIR, exist_ok=True)
    json.dump(js, open(os.path.join(OUTDIR, name + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", os.path.join(OUTDIR, name + ".json"))

# ---------- fict.js の makeGraph() と同じ道の網 ----------
def graph(js):
    nodes, key, edges = [], {}, []
    def nid(x, y):
        k = (round(x * 10), round(y * 10))
        if k not in key: key[k] = len(nodes); nodes.append((x, y))
        return key[k]
    for P in js["paths"]:
        pts = P["pts"]
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]; L = math.hypot(x2 - x1, y2 - y1); n = max(1, math.ceil(L / 20))
            # 区切りの両端は元の点の値をそのまま使う（割り算の誤差で 0.1m の丸めがずれ、交差点が別の点になるのを防ぐ。fict.js と同じ）
            at = lambda k: (x1, y1) if k == 0 else (x2, y2) if k == n else (x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n)
            for k in range(n):
                a = nid(*at(k)); b = nid(*at(k + 1))
                edges.append((a, b, P["nm"]))
    adj = [dict() for _ in nodes]
    for a, b, nm in edges:
        L = math.dist(nodes[a], nodes[b]); adj[a][b] = L; adj[b][a] = L
    return nodes, edges, adj

def dij(adj, s, banned=frozenset(), banned_nodes=frozenset()):
    d = {s: 0.0}; prev = {}; pq = [(0.0, s)]
    while pq:
        du, u = heapq.heappop(pq)
        if du > d.get(u, 1e18): continue
        for v, L in adj[u].items():
            if v in banned_nodes or (u, v) in banned or (v, u) in banned: continue
            if du + L < d.get(v, 1e18): d[v] = du + L; prev[v] = u; heapq.heappush(pq, (d[v], v))
    return d, prev

def path_to(prev, s, t):
    if t != s and t not in prev: return None
    p = [t]
    while p[-1] != s: p.append(prev[p[-1]])
    return p[::-1]

def plen(adj, p): return sum(adj[a][b] for a, b in zip(p, p[1:]))

def yen(adj, s, t, K=60):
    d, pr = dij(adj, s); first = path_to(pr, s, t)
    if not first: return
    A = [first]; B = []; yield first
    while len(A) < K:
        last = A[-1]
        for i in range(len(last) - 1):
            spur = last[i]; root = last[:i + 1]
            banned = set((p[i], p[i + 1]) for p in A if len(p) > i and p[:i + 1] == root)
            dd, pp = dij(adj, spur, frozenset(banned), frozenset(root[:-1]))
            sp = path_to(pp, spur, t)
            if sp:
                cand = root[:-1] + sp; c = (plen(adj, cand), tuple(cand))
                if c not in B: heapq.heappush(B, c)
        if not B: return
        L, p = heapq.heappop(B); p = list(p)
        while B and B[0][1] == tuple(p): heapq.heappop(B)
        A.append(p); yield p

def edset(p): return {frozenset(e) for e in zip(p, p[1:])}

def conditions(js, nodes, adj, s, g, oni):
    dg, _ = dij(adj, g); ds, prs = dij(adj, s); do, _ = dij(adj, oni)
    sp = path_to(prs, s, g); L0 = plen(adj, sp); alt = None
    for k, p in enumerate(yen(adj, s, g)):
        if k > 60: break
        L = plen(adj, p)
        if L > 1.40 * L0: break
        if L < 1.15 * L0: continue
        shared = len(edset(p) & edset(sp)) / max(1, len(edset(sp))); pre = 0.0
        for a, b, c in zip(p, sp, p[1:]):
            if a != b: break
            pre += adj[a].get(c, 0)
        if shared < 0.5 and pre < 0.5 * L0: alt = dict(L=round(L), shared=round(shared, 2), pre=round(pre)); break
    dec = 0
    for u in sp:
        if len(adj[u]) < 3: continue
        opts = [do[v] for v, L in adj[u].items() if L + dg[v] <= 1.4 * dg[u]]
        if len(opts) >= 2 and max(opts) - min(opts) >= 30: dec += 1
    oni_d = ds[oni]; behind = ((nodes[oni][0] - nodes[s][0]) * (nodes[g][0] - nodes[s][0]) + (nodes[oni][1] - nodes[s][1]) * (nodes[g][1] - nodes[s][1])) < 0
    return dict(L0=round(L0), alt=alt, decisions=dec, oni_road=round(oni_d), oni_behind=behind,
                ok=bool(alt) and dec >= 2 and 80 <= oni_d <= 140 and behind)

def near(nodes, xy): return min(range(len(nodes)), key=lambda i: math.dist(nodes[i], xy))

def stats(js):
    nodes, edges, adj = graph(js)
    deg = [len(a) for a in adj]
    junc = [i for i, k in enumerate(deg) if k >= 3]; dead = [i for i, k in enumerate(deg) if k == 1]
    length = sum(math.dist(nodes[a], nodes[b]) for a, b, _ in edges)
    # 交差点の間隔：交差点どうし（と行き止まり）を結ぶ道の長さ
    keyn = set(junc) | set(dead); spans = []; seen = set()
    for u in keyn:
        for v in adj[u]:
            if (u, v) in seen: continue
            prev, cur, L = u, v, adj[u][v]
            while cur not in keyn:
                nx = [w for w in adj[cur] if w != prev][0]; L += adj[cur][nx]; prev, cur = cur, nx
            seen.add((u, v)); seen.add((cur, prev)); spans.append(L)
    by = {}
    for P in js["paths"]:
        by.setdefault(P["kind"], 0.0)
        by[P["kind"]] += sum(math.dist(a, b) for a, b in zip(P["pts"], P["pts"][1:]))
    return dict(nodes=len(nodes), edges=len(edges), paths=len(js["paths"]), junctions=len(junc), dead_ends=len(dead), road_m=round(length),
                by_kind={k: round(v) for k, v in by.items()}, span_mean=round(sum(spans) / len(spans), 1), span_median=round(sorted(spans)[len(spans) // 2], 1), spans=len(spans)), (nodes, adj, deg, dead)

def search(name, n=400):
    js = json.load(open(os.path.join(OUTDIR, name + ".json"), encoding="utf-8")); st, (nodes, adj, deg, dead) = stats(js)
    g = near(nodes, js["goal"]["node"]); dg, _ = dij(adj, g); R = random.Random(7); res = []
    lo = float(os.environ.get("FICT_MIN_L0", "380"))   # スタートからゴールまでの最短の下限（sim/courses.py は 400）
    starts = [i for i in range(len(nodes)) if lo <= dg[i] <= 700 and deg[i] >= 3]
    R.shuffle(starts)
    for s in starts[:60]:
        ds, _ = dij(adj, s)
        behind = [o for o in range(len(nodes)) if 80 <= ds.get(o, 1e9) <= 140 and ((nodes[o][0] - nodes[s][0]) * (nodes[g][0] - nodes[s][0]) + (nodes[o][1] - nodes[s][1]) * (nodes[g][1] - nodes[s][1])) < 0]
        for o in behind[:6]:
            c = conditions(js, nodes, adj, s, g, o)
            if c["ok"]: res.append(dict(start=nodes[s], oni=nodes[o], **c))
    res.sort(key=lambda c: (-c["decisions"], -c["L0"]))
    for c in res[:12]: print(c)
    print("ok candidates", len(res))

if __name__ == "__main__":
    cmd, name = sys.argv[1], sys.argv[2]
    if cmd == "make": make(name)
    elif cmd == "check":
        js = json.load(open(os.path.join(OUTDIR, name + ".json"), encoding="utf-8")); st, (nodes, adj, deg, dead) = stats(js); print(st)
        if "course" in js:
            c = js["course"]; print(conditions(js, nodes, adj, near(nodes, c["start"]), near(nodes, js["goal"]["node"]), near(nodes, c["oni"])))
    elif cmd == "search": search(name)
    elif cmd == "statsjson":   # 任意の道の JSON（F1 の比較用など）
        js = json.load(open(name, encoding="utf-8")); print(stats(js)[0])
