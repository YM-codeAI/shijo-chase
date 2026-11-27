"""模擬プレイ：自動のプレイヤーと鬼に各コースを何百回も走らせ、数字で比べる。
数値（速度・視界など）はPhase 0 の仮置き。実際のゲームの手触りを再現するものではない。"""
import math, pickle, random, sys, json
import networkx as nx

D = pickle.load(open(sys.argv[1], "rb")); G = D["G"]
courses = json.load(open(sys.argv[2]))
RUNS = int(sys.argv[3]); OUT = sys.argv[4]
OF = float(sys.argv[5]) if len(sys.argv) > 5 else 1.0   # 鬼の速さの倍率（感度確認用）
P = {n: (a["x"], a["y"]) for n, a in G.nodes(data=True)}

DT, LIMIT, WAIT = 0.5, 240.0, 10.0          # 刻み、制限4分、鬼は10秒後に動く
V_PLAYER = 4.0
V_CHASE, V_GO, V_DRIFT = 3.7 * OF, 3.3 * OF, 3.0 * OF   # m/s（走るプレイヤー > 追跡中の鬼 > 捜索中の鬼）
CATCH, SENSE, GOAL_R, SEE_GOAL = 3.0, 50.0, 25.0, 60.0
HINT_AT = 60.0                               # 直線距離の表示が出る時刻

class Mover:
    def __init__(s, node): s.cur = node; s.nxt = None; s.prog = 0.0
    def pos(s):
        if s.nxt is None: return P[s.cur]
        L = G[s.cur][s.nxt]["length"]; f = min(1, s.prog / L)
        (x1, y1), (x2, y2) = P[s.cur], P[s.nxt]
        return (x1 + (x2 - x1) * f, y1 + (y2 - y1) * f)
    def street(s):
        return G[s.cur][s.nxt]["name"] if s.nxt is not None else ""
    def step(s, v, choose):
        rem = v * DT
        while rem > 0:
            if s.nxt is None:
                s.nxt = choose(s.cur)
                if s.nxt is None: return
            L = G[s.cur][s.nxt]["length"]
            if s.prog + rem < L: s.prog += rem; return
            rem -= L - s.prog; s.cur, s.nxt, s.prog = s.nxt, None, 0.0

def run(c, rng):
    gx, gy = c["goal_xy"]
    sigma = rng.uniform(60, 220)               # ゴール位置の思い込みのズレ（プレイヤーの土地勘）
    ang = rng.uniform(0, 2 * math.pi); r = abs(rng.gauss(0, sigma))
    belief = [gx + r * math.cos(ang), gy + r * math.sin(ang)]
    pl, oni = Mover(c["start"]), Mover(c["oni"])
    visited = {}; prev = [None]
    last_seen = [c["start"]]; mode = ["go"]; route = [c["start"]]
    min_d, seen_count = 1e9, 0
    sp_edges = {frozenset(e) for e in zip(*(lambda p: (p, p[1:]))(nx.shortest_path(G, c["start"], c["goal_node"], weight="length")))}

    def p_choose(u):
        ox, oy = oni.pos(); px, py = P[u]
        threat = math.dist((px, py), (ox, oy)) < SENSE or mode[0] == "chase"
        best, bs = None, 1e18
        for v in G[u]:
            sc = math.dist(P[v], belief) + rng.gauss(0, 15) + visited.get(v, 0) * 30
            if v == prev[0]: sc += 40
            if threat: sc += max(0, 90 - math.dist(P[v], (ox, oy))) * 2.5
            if sc < bs: best, bs = v, sc
        prev[0] = u; visited[u] = visited.get(u, 0) + 1; route.append(best)
        return best

    def o_choose(u):
        tgt = None
        if mode[0] == "chase":
            tgt = pl.nxt if pl.nxt is not None else pl.cur
        elif mode[0] == "go" and u != last_seen[0]:
            tgt = last_seen[0]
        if tgt is not None and tgt != u:
            p = nx.shortest_path(G, u, tgt, weight="length")
            return p[1]
        mode[0] = "drift"                     # 最後に見た地点に着いたら、プレイヤーの方角へ寄る
        px, py = pl.pos(); ux, uy = P[u]
        want = math.atan2(py - uy, px - ux) + rng.uniform(-1.0, 1.0)
        return min(G[u], key=lambda v: abs(math.remainder(math.atan2(P[v][1] - uy, P[v][0] - ux) - want, 2 * math.pi)))

    t = 0.0
    while t < LIMIT:
        t += DT
        if t >= HINT_AT and t - DT < HINT_AT:   # 直線距離の表示で思い込みが半分に縮む
            belief[0] = gx + (belief[0] - gx) / 2; belief[1] = gy + (belief[1] - gy) / 2
        pl.step(V_PLAYER, p_choose)
        if math.dist(pl.pos(), (gx, gy)) < SEE_GOAL: belief[:] = [gx, gy]
        if math.dist(pl.pos(), (gx, gy)) < GOAL_R or math.dist(pl.pos(), P[c["goal_node"]]) < 15:
            return "clear", t, min_d, route, sp_edges, seen_count
        if t > WAIT:
            d = math.dist(pl.pos(), oni.pos())
            sees = d < 25 or (d < 120 and pl.street() and pl.street() == oni.street())
            if sees:
                if mode[0] != "chase": seen_count += 1
                mode[0] = "chase"; last_seen[0] = pl.nxt if pl.nxt is not None else pl.cur
            elif mode[0] == "chase":
                mode[0] = "go"
            v = {"chase": V_CHASE, "go": V_GO, "drift": V_DRIFT}[mode[0]]
            oni.step(v, o_choose)
        d = math.dist(pl.pos(), oni.pos()); min_d = min(min_d, d)
        if d < CATCH:
            return "caught", t, min_d, route, sp_edges, seen_count
    return "timeout", t, min_d, route, sp_edges, seen_count

results = []
for c in courses:
    rng = random.Random(hash(c["id"]) & 0xffff)
    res = {"clear": 0, "caught": 0, "timeout": 0}; close = 0; escaped = 0; times = []; chased = 0
    by_route = {"近道寄り": [0, 0], "迂回寄り": [0, 0]}
    for _ in range(RUNS):
        out, t, md, route, spe, seen = run(c, rng)
        res[out] += 1
        if out == "clear":
            times.append(t)
            if md < 20: close += 1
            if seen: escaped += 1
        if seen: chased += 1
        tr = {frozenset(e) for e in zip(route, route[1:]) if e[1] is not None}
        share = len(tr & spe) / max(1, len(tr))
        k = "近道寄り" if share >= 0.4 else "迂回寄り"
        by_route[k][0] += 1; by_route[k][1] += out == "clear"
    clear = res["clear"] / RUNS
    rates = {k: (v[1] / v[0] if v[0] >= 15 else None) for k, v in by_route.items()}
    infl = abs(rates["近道寄り"] - rates["迂回寄り"]) if None not in rates.values() else 0.0
    balance = max(0, 1 - abs(clear - 0.55) / 0.55)
    close_rate = close / max(1, res["clear"])
    esc_rate = escaped / max(1, res["clear"])
    score = 0.4 * balance + 0.35 * min(1, esc_rate / 0.4) + 0.25 * min(1, infl / 0.3)
    r = {"id": c["id"], "goal": c["goal_label"], "L0": c["L0"], "Lalt": c["Lalt"],
         "decisions": c["decisions"], "equal_ratio": c["equal_ratio"],
         "clear": round(clear, 2), "caught": round(res["caught"] / RUNS, 2), "timeout": round(res["timeout"] / RUNS, 2),
         "close_call": round(close_rate, 2), "chased": round(chased / RUNS, 2), "escaped": round(esc_rate, 2),
         "clear_time": round(sum(times) / len(times)) if times else None,
         "clear_by_route": {k: (round(v, 2) if v is not None else None) for k, v in rates.items()},
         "route_counts": {k: v[0] for k, v in by_route.items()},
         "influence": round(infl, 2), "score": round(score, 3)}
    results.append(r); print(json.dumps(r, ensure_ascii=False))
json.dump(results, open(OUT, "w"), ensure_ascii=False, indent=1)
