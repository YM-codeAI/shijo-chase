"""v3 の仕組み（体力つきダッシュ・鬼の追加・嗅ぎつけ）で模擬プレイする。アイテムは入れない（なしの基準値）。
使い方: python simulate_v3.py graph.pkl courses.json 回数 出力.json
数値は game/index.html の v3 の定数に合わせてある。手触りを再現するものではなく、コース同士の比較用。"""
import math, pickle, random, sys, json
import networkx as nx

D = pickle.load(open(sys.argv[1], "rb")); G = D["G"]
courses = json.load(open(sys.argv[2])); RUNS = int(sys.argv[3]); OUT = sys.argv[4]
P = {n: (a["x"], a["y"]) for n, a in G.nodes(data=True)}
NODES = list(G.nodes)

DT, LIMIT, WAIT, HINT = 0.5, 150.0, 6.0, 35.0
VRUN, VDASH, VC, VG, VH = 6.0, 11.0, 6.6, 6.0, 5.0
ST_MAX, ST_DRAIN, ST_REGEN, ONI_EVERY, ONI_MAX = 100, 20, 14, 40, 4
CATCH, GOAL_R, SEE_GOAL = 2.5, 22.0, 60.0

def nearest(x, y):
    return min(NODES, key=lambda n: (P[n][0] - x) ** 2 + (P[n][1] - y) ** 2)

class Mover:
    def __init__(s, node): s.cur, s.nxt, s.prog = node, None, 0.0
    def pos(s):
        if s.nxt is None: return P[s.cur]
        L = G[s.cur][s.nxt]["length"]; f = min(1, s.prog / L)
        (x1, y1), (x2, y2) = P[s.cur], P[s.nxt]
        return (x1 + (x2 - x1) * f, y1 + (y2 - y1) * f)
    def street(s): return G[s.cur][s.nxt]["name"] if s.nxt is not None else ""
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
    gx, gy = c["goal_xy"]; gnode = c["goal_node"]
    sigma = rng.uniform(60, 220); ang = rng.uniform(0, 2 * math.pi); r = abs(rng.gauss(0, sigma))
    belief = [gx + r * math.cos(ang), gy + r * math.sin(ang)]
    pl = Mover(c["start"]); visited = {}; prev = [None]
    onis = [{"m": Mover(c["oni"]), "mode": "go", "last": c["start"], "hunt": None, "ret": 0.0, "lost": 0.0}]
    st, lock, idle, t, nxt_oni, seen = ST_MAX, False, 0.0, 0.0, WAIT + ONI_EVERY, 0
    threat_xy = [None]

    def p_choose(u):
        best, bs = None, 1e18
        for v in G[u]:
            sc = math.dist(P[v], belief) + rng.gauss(0, 15) + visited.get(v, 0) * 30
            if v == prev[0]: sc += 40
            if threat_xy[0] is not None: sc += max(0, 90 - math.dist(P[v], threat_xy[0])) * 2.5
            if sc < bs: best, bs = v, sc
        prev[0] = u; visited[u] = visited.get(u, 0) + 1
        return best

    def o_choose_factory(o):
        def ch(u):
            if o["mode"] == "chase": tgt = pl.nxt if pl.nxt is not None else pl.cur
            elif o["mode"] == "go" and u != o["last"]: tgt = o["last"]
            else:
                o["mode"] = "hunt"
                if o["hunt"] is None or t > o["ret"]:
                    px, py = pl.pos(); rr = 70 * rng.random(); a = rng.random() * 6.28
                    o["hunt"] = nearest(px + rr * math.cos(a), py + rr * math.sin(a)); o["ret"] = t + 5
                tgt = o["hunt"]
            if tgt == u:
                o["hunt"] = None; return rng.choice(list(G[u]))
            return nx.shortest_path(G, u, tgt, weight="length")[1]
        return ch

    min_d_hist = 1e9
    while t < LIMIT:
        t += DT
        if t >= HINT and t - DT < HINT:
            belief[0] = gx + (belief[0] - gx) / 2; belief[1] = gy + (belief[1] - gy) / 2
        pp = pl.pos()
        # 脅威：追われているか、40m以内に鬼がいる
        dists = [math.dist(pp, o["m"].pos()) for o in onis]
        near_i = min(range(len(onis)), key=lambda i: dists[i])
        threatened = t > WAIT and (onis[near_i]["mode"] == "chase" or dists[near_i] < 40)
        threat_xy[0] = onis[near_i]["m"].pos() if threatened else None
        dash = threatened and not lock and st > 0
        if dash:
            st -= ST_DRAIN * DT; idle = 0
            if st <= 0: st, lock = 0, True
        else:
            idle += DT
            if idle > 0.3: st = min(ST_MAX, st + ST_REGEN * DT)
        if lock and st >= ST_MAX * 0.25: lock = False
        pl.step(VDASH if dash else VRUN, p_choose)
        pp = pl.pos()
        if math.dist(pp, (gx, gy)) < SEE_GOAL: belief[:] = [gx, gy]
        if math.dist(pp, (gx, gy)) < GOAL_R or math.dist(pp, P[gnode]) < 15:
            return "clear", t, len(onis), seen, min_d_hist
        if t >= nxt_oni and len(onis) < ONI_MAX:
            nxt_oni += ONI_EVERY
            far = [n for n in NODES if 150 < math.dist(P[n], pp) < 260]
            if far:
                onis.append({"m": Mover(rng.choice(far)), "mode": "go", "last": nearest(*pp), "hunt": None, "ret": 0.0, "lost": 0.0})
        if t > WAIT:
            for o in onis:
                d = math.dist(pp, o["m"].pos())
                sees = d < 30 or (d < 140 and pl.street() and pl.street() == o["m"].street())
                if sees:
                    if o["mode"] != "chase": seen += 1
                    o["mode"] = "chase"; o["last"] = pl.nxt if pl.nxt is not None else pl.cur; o["lost"] = 0
                elif o["mode"] == "chase":
                    o["lost"] += DT
                    if o["lost"] > 1.5: o["mode"] = "go"
                o["m"].step({"chase": VC, "go": VG, "hunt": VH}[o["mode"]], o_choose_factory(o))
        dmin = min(math.dist(pl.pos(), o["m"].pos()) for o in onis)
        min_d_hist = min(min_d_hist, dmin)
        if dmin < CATCH:
            return "caught", t, len(onis), seen, min_d_hist
    return "timeout", t, len(onis), seen, min_d_hist

def evaluate(c, runs, seed):
    rng = random.Random(seed)
    res = {"clear": 0, "caught": 0, "timeout": 0}; times = []; onis_at_end = []; esc = 0
    for _ in range(runs):
        out, t, n, seen, md = run(c, rng)
        res[out] += 1; onis_at_end.append(n)
        if out == "clear":
            times.append(t)
            if seen: esc += 1
    return {"clear": round(res["clear"] / runs, 2), "caught": round(res["caught"] / runs, 2),
            "timeout": round(res["timeout"] / runs, 2),
            "escaped": round(esc / max(1, res["clear"]), 2),
            "clear_time": round(sum(times) / len(times)) if times else None,
            "avg_onis": round(sum(onis_at_end) / runs, 1)}

if __name__ == "__main__":
    out = []
    for i, c in enumerate(courses):
        r = evaluate(c, RUNS, 1000 + i)
        r.update({"id": c.get("id", f"P{i:02d}"), "goal": c["goal_label"], "L0": c["L0"]})
        out.append(r); print(json.dumps(r, ensure_ascii=False), flush=True)
    json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1)
