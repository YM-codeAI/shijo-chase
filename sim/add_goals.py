"""v6.13：ランダムモードの新しいゴールとコースを、ゲームの道（data.json）から直接作る。
courses.py と同じ3条件（①15〜40%長い別経路 ②早い分岐 ③鬼との差が30m以上変わる分岐点2つ以上）で選ぶ。networkx は使わない。
- ①②：最短経路の前半 60% の道を通らない一番短い道のりが、最短の 1.15〜1.40 倍（最初の道から分かれる＝早い分岐、共通は後半 40% まで）
- 鬼の初期位置：スタートから道のりで 80〜140m、ゴールと反対側（courses.py と同じ）
使い方：
  python -I sim/add_goals.py list game/data.json osm/osm-shijo-karasuma.json                  # ゴール候補の一覧（OSM の名前つきの目印）
  python -I sim/add_goals.py make game/data.json osm/osm-shijo-karasuma.json sim/goals_v613.json sim/pool_v613_all.json
    goals_v613.json：[[表示名, OSM の名前], ...]（ゴールにするものを手で選ぶ）
    pool_v613_all.json：[[表示名, gx, gy, ゴールの点, スタートの点, 鬼の点, L0], ...]（ゲームの D.pool と同じ形＋L0）
  python -I sim/add_goals.py merge game/data.json sim/pool_v613.json
    ブラウザの自動プレイ（sim/simtest.js）でクリア率 20〜85% だった新しいコース（pool_v613.json）を data.json の pool に足し、
    pool_v613.json の "drop" に挙げた既存のコース（v6.13 の鬼の設定で範囲を外れたもの）を外す。何度実行しても同じ結果になる
"""
import json, math, sys, heapq, random

LAT0 = 35.0035; MX = 111320 * math.cos(math.radians(LAT0)); MY = 110574
def oxy(lat, lon): return ((lon - 135.762) * MX, (lat - LAT0) * MY)   # export_game.py と同じ

def is_landmark(t):   # build_graph.py と同じ
    if "name" not in t: return None
    if t.get("railway") == "station" or t.get("public_transport") == "station": return "駅"
    if t.get("tourism") in ("museum", "gallery", "attraction"): return "観光・博物館"
    if t.get("amenity") == "place_of_worship": return "寺社"
    if "historic" in t: return "史跡"
    if t.get("amenity") in ("townhall", "library", "theatre", "cinema", "university", "school"): return "公共施設"
    if t.get("shop") == "department_store": return "百貨店"
    if t.get("leisure") == "park": return "公園"
    return None

def landmarks(O):
    el = O["elements"]; nodes = {e["id"]: e for e in el if e["type"] == "node"}; lm = {}
    for e in el:
        t = e.get("tags", {}); k = is_landmark(t)
        if not k: continue
        if e["type"] == "node": p = oxy(e["lat"], e["lon"])
        elif e["type"] == "way":
            pts = [oxy(nodes[r]["lat"], nodes[r]["lon"]) for r in e.get("nodes", []) if r in nodes]
            if not pts: continue
            p = (sum(a for a, _ in pts) / len(pts), sum(b for _, b in pts) / len(pts))
        else: continue
        nm = t["name"]
        if nm not in lm: lm[nm] = {"name": nm, "kind": k, "x": p[0], "y": p[1], "tags": t}
    return lm

class Graph:
    def __init__(s, D):
        s.P = D["nodes"]; n = len(s.P); s.adj = [[] for _ in range(n)]
        for e in D["edges"]:
            a, b = e[0], e[1]; L = math.dist(s.P[a], s.P[b])
            s.adj[a].append((b, L)); s.adj[b].append((a, L))
        # 一番大きくつながった網（ゲームの LIVE と同じ）
        seen = [-1] * n; best = None
        for i in range(n):
            if seen[i] >= 0 or not s.adj[i]: continue
            comp = [i]; seen[i] = i; st = [i]
            while st:
                u = st.pop()
                for v, _ in s.adj[u]:
                    if seen[v] < 0: seen[v] = i; comp.append(v); st.append(v)
            if best is None or len(comp) > len(best): best = comp
        s.live = set(best)
    def dij(s, src, ban=None, cutoff=1e18):
        d = {src: 0.0}; pr = {src: None}; h = [(0.0, src)]
        while h:
            du, u = heapq.heappop(h)
            if du > d.get(u, 1e18) or du > cutoff: continue
            for v, L in s.adj[u]:
                if ban and ((u, v) in ban or (v, u) in ban): continue
                nd = du + L
                if nd < d.get(v, 1e18): d[v] = nd; pr[v] = u; heapq.heappush(h, (nd, v))
        return d, pr
    def nearest(s, x, y):
        return min(s.live, key=lambda i: (s.P[i][0] - x) ** 2 + (s.P[i][1] - y) ** 2)

def path(pr, t):
    p = []
    while t is not None: p.append(t); t = pr[t]
    return p[::-1]

def make_for_goal(G, label, gx, gy, rng, want=4):
    gn = G.nearest(gx, gy)
    if math.dist(G.P[gn], (gx, gy)) > 60: return []
    dg, prg = G.dij(gn)
    deg = lambda u: len(G.adj[u])
    starts = [n for n, d in dg.items() if 400 <= d <= 800 and deg(n) >= 3 and n in G.live]
    rng.shuffle(starts); out = []
    for s in starts[:80]:
        if any(math.dist(G.P[s], G.P[o[4]]) < 120 for o in out): continue
        L0 = dg[s]; sp = path(prg, s)[::-1]   # s → ゴール（prg はゴールからの木。path() は根（ゴール）から並べるので逆にする）
        # 最短経路の前半 60%（道のり）の道を通らない道（ゴールへの最後の小道は共通でもよい：courses.py の「共通 50% 未満・分かれるのが前半」に合わせる）
        ban, acc = set(), 0.0
        for u, v in zip(sp, sp[1:]):
            if acc >= 0.6 * L0: break
            ban.add((u, v)); acc += math.dist(G.P[u], G.P[v])
        da, _ = G.dij(s, ban=ban)
        La = da.get(gn)
        if La is None or not (1.15 * L0 <= La <= 1.40 * L0): continue
        sx, sy = G.P[s]
        ds, _ = G.dij(s, cutoff=160)
        behind = [n for n, d in ds.items() if 80 <= d <= 140 and ((G.P[n][0] - sx) * (gx - sx) + (G.P[n][1] - sy) * (gy - sy)) < 0]
        if not behind: continue
        oni = rng.choice(sorted(behind))
        do, _ = G.dij(oni)
        dec = 0
        for u in sp:
            if deg(u) < 3: continue
            opts = [do.get(v, 1e9) for v, L in G.adj[u] if L + dg.get(v, 1e9) <= 1.4 * dg[u]]
            if len(opts) >= 2 and max(opts) - min(opts) >= 30: dec += 1
        if dec < 2: continue
        out.append([label, round(gx, 1), round(gy, 1), gn, s, oni, round(L0)])
        if len(out) >= want: break
    return out

def main():
    mode, dpath = sys.argv[1:3]
    if mode == "merge":
        D = json.load(open(dpath, encoding="utf-8")); M = json.load(open(sys.argv[3], encoding="utf-8"))
        key = lambda p: (p[0], p[3], p[4], p[5])
        drop = {tuple(k) for k in M["drop"]}; pool = [p for p in D["pool"] if key(p) not in drop]
        have = {key(p) for p in pool}; pool += [p[:6] for p in M["add"] if key(p) not in have]
        print("pool", len(D["pool"]), "->", len(pool), "goals", len({p[0] for p in pool}))
        D["pool"] = pool; json.dump(D, open(dpath, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        return
    opath = sys.argv[3]
    D = json.load(open(dpath, encoding="utf-8")); O = json.load(open(opath, encoding="utf-8"))
    lm = landmarks(O)
    xs = [p[0] for p in D["nodes"]]; ys = [p[1] for p in D["nodes"]]
    inside = lambda l: min(xs) + 80 < l["x"] < max(xs) - 80 and min(ys) + 80 < l["y"] < max(ys) - 80
    if mode == "list":
        have = {p[0] for p in D["pool"]}
        for l in sorted(lm.values(), key=lambda l: (l["kind"], l["name"])):
            if inside(l): print(l["kind"], l["name"], round(l["x"]), round(l["y"]), "（既存）" if l["name"] in have else "", l["tags"].get("name:ja", ""), l["tags"].get("religion", ""), sep="\t")
        return
    goals = json.load(open(sys.argv[4], encoding="utf-8")); G = Graph(D); rng = random.Random(613); allc = []
    for label, osmname in goals:
        l = lm[osmname]; c = make_for_goal(G, label, l["x"], l["y"], rng)
        print(label, len(c), [x[6] for x in c]); allc += c
    json.dump(allc, open(sys.argv[5], "w", encoding="utf-8"), ensure_ascii=False)
    print("total", len(allc))

if __name__ == "__main__":
    main()
