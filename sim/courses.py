"""コース（スタート×ゴール）の自動生成と、合意した3条件でのふるい分け。"""
import math, pickle, random, sys, json
import networkx as nx

D = pickle.load(open(sys.argv[1], "rb"))
G = D["G"]
OUT = sys.argv[2]
random.seed(7)

# プレイヤーが名前で目指せる、知名度のあるゴールだけに絞る
GOALS = ["頂法寺", "京都府京都文化博物館", "錦市場", "錦天満宮", "髙島屋", "Daimaru",
         "藤井大丸", "佛光寺", "誓願寺", "京都芸術センター", "八坂神社御旅所",
         "京都市学校歴史博物館", "御射山公園", "京都大神宮", "矢田寺", "京都伝統工芸館",
         "匂天神社", "MOVIX京都", "京都市下京図書館"]
DISPLAY = {"頂法寺": "六角堂（頂法寺）", "Daimaru": "大丸京都店", "京都府京都文化博物館": "京都文化博物館"}
lm = {l["name"]: l for l in D["landmarks"]}
P = {n: (a["x"], a["y"]) for n, a in G.nodes(data=True)}
deg = dict(G.degree())

def nearest(x, y):
    return min(G.nodes, key=lambda n: (P[n][0] - x) ** 2 + (P[n][1] - y) ** 2)

def path_len(p):
    return sum(G[a][b]["length"] for a, b in zip(p, p[1:]))

def edges(p):
    return {frozenset(e) for e in zip(p, p[1:])}

cands = []
for gname in GOALS:
    g = lm[gname]
    gnode = nearest(g["x"], g["y"])
    dist_g = nx.single_source_dijkstra_path_length(G, gnode, weight="length")
    starts = [n for n, d in dist_g.items() if 400 <= d <= 800 and deg[n] >= 3]
    random.shuffle(starts)
    for s in starts[:40]:
        sp = nx.shortest_path(G, s, gnode, weight="length")
        L0 = path_len(sp)
        # 条件①②：15〜40%長い別経路があり、最短経路と早い段階で分かれている
        alt = None
        for k, p in enumerate(nx.shortest_simple_paths(G, s, gnode, weight="length")):
            if k > 60:
                break
            L = path_len(p)
            if L > 1.40 * L0:
                break
            if L < 1.15 * L0:
                continue
            shared = len(edges(p) & edges(sp)) / max(1, len(edges(sp)))
            # 共通の出だし（分かれるまでの距離）
            pre = 0.0
            for a, b, c in zip(p, sp, p[1:]):
                if a != b:
                    break
                pre += G[a][c]["length"] if G.has_edge(a, c) else 0
            if shared < 0.5 and pre < 0.5 * L0:
                alt = (p, L, shared)
                break
        if not alt:
            continue
        # 鬼の初期位置：スタートから見てゴールと反対側、道路距離100m前後
        sx, sy = P[s]
        gx, gy = g["x"], g["y"]
        dist_s = nx.single_source_dijkstra_path_length(G, s, cutoff=160, weight="length")
        behind = [n for n, d in dist_s.items() if 80 <= d <= 140 and
                  ((P[n][0] - sx) * (gx - sx) + (P[n][1] - sy) * (gy - sy)) < 0]
        if not behind:
            continue
        oni = random.choice(behind)
        dist_o = nx.single_source_dijkstra_path_length(G, oni, weight="length")
        # 条件③：選ぶ道で鬼との差が30m以上変わる分岐点が2か所以上
        dec = 0
        for u in sp:
            if deg[u] < 3:
                continue
            opts = []
            for v in G[u]:
                rem = G[u][v]["length"] + dist_g[v]
                if rem <= 1.4 * dist_g[u]:
                    opts.append(dist_o[v] - (dist_s.get(v, 1e9) if False else 0))
            if len(opts) >= 2 and (max(opts) - min(opts)) >= 30:
                dec += 1
        if dec < 2:
            continue
        # 格子で「どこ曲がっても同じ」度合い（同じ長さの選択肢がある分岐点の割合）
        eq = sum(1 for u in sp if deg[u] >= 3 and
                 sum(1 for v in G[u] if abs(G[u][v]["length"] + dist_g[v] - dist_g[u]) < 0.03 * dist_g[u]) >= 2)
        cands.append({"goal": gname, "goal_label": DISPLAY.get(gname, gname), "goal_node": gnode,
                      "goal_xy": (gx, gy), "start": s, "oni": oni, "L0": round(L0),
                      "Lalt": round(alt[1]), "alt_shared": round(alt[2], 2),
                      "decisions": dec, "equal_ratio": round(eq / max(1, len(sp)), 2)})

print("candidates", len(cands))
if len(sys.argv) > 3:  # 3条件を満たした全候補（ランダムモードの検証済みプール用）
    json.dump(cands, open(sys.argv[3], "w"), ensure_ascii=False)
# 10本を選ぶ：ゴールの重複を避け、分岐点が多く「同じ長さ」が少ないものを優先
cands.sort(key=lambda c: (-c["decisions"], c["equal_ratio"]))
picked, used = [], {}
for c in cands:
    if used.get(c["goal"], 0) >= 1:
        continue
    if any(math.dist(P[c["start"]], P[p["start"]]) < 120 for p in picked):
        continue
    picked.append(c); used[c["goal"]] = 1
    if len(picked) == 10:
        break
for i, c in enumerate(picked, 1):
    c["id"] = f"C{i:02d}"
    print(c["id"], c["goal_label"], "最短", c["L0"], "別経路", c["Lalt"], "分岐点", c["decisions"], "同長比", c["equal_ratio"])
json.dump(picked, open(OUT, "w"), ensure_ascii=False, indent=1)
