"""ブラウザ版の試作用データを書き出す：道路・仮の建物（白箱）・看板・4コース。"""
import json, math, pickle, random, sys, re
import networkx as nx

D = pickle.load(open(sys.argv[1], "rb")); G = D["G"]
courses = json.load(open(sys.argv[2])); OUT = sys.argv[3]
rng = random.Random(3)
P = {n: (a["x"], a["y"]) for n, a in G.nodes(data=True)}
ids = {n: i for i, n in enumerate(G.nodes)}
HALF = {"trunk": 11, "primary": 9, "secondary": 8, "tertiary": 6, "unclassified": 4.5,
        "residential": 4, "service": 3, "pedestrian": 3.5, "living_street": 3.5}
FOOT = {"footway", "path", "steps", "track"}

nodes = [[round(P[n][0], 1), round(P[n][1], 1)] for n in G.nodes]
names = sorted({e["name"] for *_, e in G.edges(data=True) if e["name"]})
nidx = {s: i + 1 for i, s in enumerate(names)}
edges = [[ids[a], ids[b], nidx.get(e["name"], 0), 1 if e["hw"] in FOOT else HALF.get(e["hw"], 3)]
         for a, b, e in G.edges(data=True)]

# --- 道からの距離を測るための格子 ---
CELL = 20
grid = {}
for a, b, e in G.edges(data=True):
    (x1, y1), (x2, y2) = P[a], P[b]
    L = max(1, math.dist(P[a], P[b]))
    for k in range(int(L // 5) + 2):
        f = min(1, k * 5 / L); x, y = x1 + (x2 - x1) * f, y1 + (y2 - y1) * f
        grid.setdefault((int(x // CELL), int(y // CELL)), []).append((x1, y1, x2, y2, HALF.get(e["hw"], 2)))
def road_clear(x, y, margin):
    gx, gy = int(x // CELL), int(y // CELL)
    for i in range(gx - 1, gx + 2):
        for j in range(gy - 1, gy + 2):
            for (x1, y1, x2, y2, h) in grid.get((i, j), []):
                dx, dy = x2 - x1, y2 - y1; L2 = dx * dx + dy * dy or 1
                t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / L2))
                if math.dist((x, y), (x1 + dx * t, y1 + dy * t)) < h + margin:
                    return False
    return True

# --- 仮の建物：通り沿いに白箱を並べる（PLATEAU に差し替えるまでの代用品） ---
occ = set(); blds = []
for a, b, e in G.edges(data=True):
    if e["hw"] in FOOT:
        continue
    h = HALF.get(e["hw"], 3)
    (x1, y1), (x2, y2) = P[a], P[b]
    L = math.dist(P[a], P[b])
    if L < 8:
        continue
    ux, uy = (x2 - x1) / L, (y2 - y1) / L; nx_, ny_ = -uy, ux
    ang = math.atan2(uy, ux)
    s = 5.0
    while s < L - 5:
        w = rng.uniform(7, 13); dpt = rng.uniform(9, 16)
        for side in (1, -1):
            off = h + 1.5 + dpt / 2
            cx, cy = x1 + ux * s + nx_ * off * side, y1 + uy * s + ny_ * off * side
            key = (int(cx // 7), int(cy // 7))
            if key in occ or not road_clear(cx, cy, dpt / 2 - 0.5):
                continue
            occ.add(key)
            tall = 1.6 if e["hw"] in ("trunk", "primary") else 1.0
            ht = rng.choice([7, 9, 10, 12, 14]) * tall * rng.uniform(0.8, 1.3)
            blds.append([round(cx, 1), round(cy, 1), round(w, 1), round(dpt, 1), round(ht, 1), round(ang, 3)])
        s += w + rng.uniform(0.5, 2)

# --- 看板：分岐点ごとに通り名＋近くの施設名（ゴールの答えになるものは除外） ---
signs_all = D["signs"]
EXTRA = {"錦市場": ["錦"], "京都府京都文化博物館": ["文化博物館"], "京都文化博物館": ["文化博物館"], "御射山公園": ["御射山"], "京都市学校歴史博物館": ["学校歴史"]}
def bad_for(goal, text):
    if any(t in text for t in EXTRA.get(goal, [])):
        return True
    core = re.sub(r"[（(].*", "", goal)
    toks = [core] + [t for t in re.split(r"[・ 　]", core) if len(t) >= 2]
    return any(t and t in text for t in toks)

out_courses = []
for c in courses:
    s, gnode = c["start"], c["goal_node"]
    sp = nx.shortest_path(G, s, gnode, weight="length")
    dist_g = nx.single_source_dijkstra_path_length(G, gnode, weight="length")
    # 迂回路も含め、ゴールに向かう道沿いの分岐点を集める
    dist_s = nx.single_source_dijkstra_path_length(G, s, weight="length")
    near = [n for n in G.nodes if dist_g.get(n, 1e9) + dist_s.get(n, 1e9) <= 1.4 * dist_g[s]]
    dec = [n for n in near if G.degree(n) >= 3]
    rng.shuffle(dec)
    picked, signs = [], []
    for n in dec:
        if any(math.dist(P[n], P[m]) < 45 for m in picked):
            continue
        if math.dist(P[n], c["goal_xy"]) < 80:   # ゴール直前には出さない
            continue
        picked.append(n)
        st = sorted({G[n][v]["name"] for v in G[n] if G[n][v]["name"] and not bad_for(c["goal_label"], G[n][v]["name"])})
        poi = [p for p in signs_all if math.dist((p["x"], p["y"]), P[n]) < 35 and not bad_for(c["goal_label"], p["name"])]
        poi.sort(key=lambda p: math.dist((p["x"], p["y"]), P[n]))
        lines = []
        if st: lines.append("・".join(st[:2]))
        if poi: lines.append(poi[0]["name"][:14])
        if lines:
            signs.append({"n": ids[n], "t": lines})
        if len(picked) >= 14:
            break
    gx, gy = c["goal_xy"]
    out_courses.append({"id": c["id"], "goal": c["goal_label"], "gx": round(gx, 1), "gy": round(gy, 1),
                        "gn": ids[gnode], "start": ids[s], "oni": ids[c["oni"]], "L0": c["L0"], "signs": signs})

# ランダムモード用：知名度のあるゴール候補と、看板にする施設名
RGOALS = ["頂法寺", "京都府京都文化博物館", "錦市場", "錦天満宮", "髙島屋", "Daimaru", "藤井大丸", "佛光寺", "誓願寺",
          "京都芸術センター", "八坂神社御旅所", "京都市学校歴史博物館", "御射山公園", "京都大神宮", "矢田寺",
          "京都伝統工芸館", "匂天神社", "MOVIX京都", "京都市下京図書館"]
RDISP = {"頂法寺": "六角堂（頂法寺）", "Daimaru": "大丸京都店", "京都府京都文化博物館": "京都文化博物館"}
lmd = {l["name"]: l for l in D["landmarks"]}
def nearest_node(x, y):
    return min(G.nodes, key=lambda n: (P[n][0] - x) ** 2 + (P[n][1] - y) ** 2)
rgoals = []
for g in RGOALS:
    if g in lmd:
        l = lmd[g]; gn = nearest_node(l["x"], l["y"])
        rgoals.append([RDISP.get(g, g), round(l["x"], 1), round(l["y"], 1), ids[gn]])
pois = [[p["name"][:14], round(p["x"], 1), round(p["y"], 1)] for p in signs_all]
json.dump({"rgoals": rgoals, "pois": pois, "nodes": nodes, "edges": edges, "names": [""] + names, "blds": blds,
           "courses": out_courses, "osm_base": D["osm_base"]},
          open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
print("nodes", len(nodes), "edges", len(edges), "blds", len(blds),
      {c["id"]: len(c["signs"]) for c in out_courses})
for c in out_courses:
    print(c["id"], c["goal"], [s["t"] for s in c["signs"]][:6])
