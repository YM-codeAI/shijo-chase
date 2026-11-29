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

# --- 実在の建物：OSM の建物の形（424棟。階数があれば高さに使う） ---
OSM = sys.argv[5] if len(sys.argv) > 5 else None
LAT0 = 35.0035; MX = 111320 * math.cos(math.radians(LAT0)); MY = 110574
def oxy(lat, lon): return ((lon - 135.762) * MX, (lat - LAT0) * MY)
real = []
if OSM:
    raw = json.load(open(OSM)); rn = {e["id"]: e for e in raw["elements"] if e["type"] == "node"}
    TYPE_H = {"temple": 9, "shrine": 7, "house": 7, "apartments": 24, "hotel": 30, "office": 26, "commercial": 18, "retail": 12}
    for e in raw["elements"]:
        t = e.get("tags", {})
        if e["type"] != "way" or "building" not in t: continue
        pts = [oxy(rn[r]["lat"], rn[r]["lon"]) for r in e["nodes"] if r in rn]
        if len(pts) < 4: continue
        if pts[0] == pts[-1]: pts = pts[:-1]
        try: lv = float(str(t.get("building:levels", "")).split(";")[0])
        except ValueError: lv = None
        try: ht = float(str(t.get("height", "")).replace("m", ""))
        except ValueError: ht = None
        H = ht or (lv * 3.4 if lv else TYPE_H.get(t["building"], 12))
        kind = "j" if t["building"] in ("temple", "shrine") or t.get("amenity") == "place_of_worship" else "r"
        real.append([round(H, 1), kind, t.get("name", "")[:16], [[round(x, 1), round(y, 1)] for x, y in pts]])
def in_poly(x, y, poly):
    inside = False; n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-9) + x1: inside = not inside
    return inside
rgrid = {}
for i, (_, _, _, poly) in enumerate(real):
    xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
    for gx in range(int(min(xs) // 20) - 1, int(max(xs) // 20) + 2):
        for gy in range(int(min(ys) // 20) - 1, int(max(ys) // 20) + 2):
            rgrid.setdefault((gx, gy), []).append(i)
def hits_real(cx, cy, hw, hd, ang):
    c, s_ = math.cos(ang), math.sin(ang)
    for dx, dy in ((0, 0), (hw, hd), (-hw, hd), (hw, -hd), (-hw, -hd), (hw, 0), (-hw, 0), (0, hd), (0, -hd)):
        x, y = cx + dx * c - dy * s_, cy + dx * s_ + dy * c
        for i in rgrid.get((int(x // 20), int(y // 20)), []):
            if in_poly(x, y, real[i][3]): return True
    return False

# --- 実在の建物がない所を埋める建物：大通り沿いはビル（c）、細い道は町家（m）、商店街は低い店（s） ---
MAIN = {"trunk", "primary", "secondary", "tertiary"}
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
    kind = "c" if e["hw"] in MAIN else "s" if e["hw"] == "pedestrian" else "m"
    s = 5.0
    while s < L - 5:
        if kind == "m": w = rng.uniform(5.5, 8.5); dpt = rng.uniform(10, 16)
        else: w = rng.uniform(8, 14); dpt = rng.uniform(10, 18)
        for side in (1, -1):
            off = h + (1.0 if kind == "m" else 1.5) + dpt / 2
            cx, cy = x1 + ux * s + nx_ * off * side, y1 + uy * s + ny_ * off * side
            key = (int(cx // 6), int(cy // 6))
            if key in occ or not road_clear(cx, cy, dpt / 2 - 0.5) or hits_real(cx, cy, w / 2, dpt / 2, ang):
                continue
            occ.add(key)
            if kind == "m": ht = rng.choice([6.5, 7, 7.5, 8]) if rng.random() < 0.8 else rng.uniform(9, 15)
            elif kind == "s": ht = rng.uniform(7, 11)
            else: ht = rng.choice([12, 15, 18, 22, 26, 30]) * rng.uniform(0.85, 1.2)
            k = kind if not (kind == "m" and ht > 9) else "c"   # 細い道でも高いものはビル
            # 向きは道に沿わせ、表（間口）が道を向くよう side を記録
            blds.append([round(cx, 1), round(cy, 1), round(w, 1), round(dpt, 1), round(ht, 1), round(ang, 3), k, side])
        s += w + rng.uniform(0.3, 1.2) * (0.4 if kind == "m" else 1)

# --- 電柱と電線（細い道）、横断歩道（大通りの交差点）、袖看板（大通り沿いの店名） ---
poles, wires, cross = [], [], []
for a, b, e in G.edges(data=True):
    if e["hw"] not in ("residential", "unclassified", "service", "living_street"): continue
    (x1, y1), (x2, y2) = P[a], P[b]; L = math.dist(P[a], P[b])
    if L < 20: continue
    ux, uy = (x2 - x1) / L, (y2 - y1) / L; off = HALF.get(e["hw"], 3) + 0.4
    prev = None; s = 6.0
    while s < L - 4:
        px, py = x1 + ux * s - uy * off, y1 + uy * s + ux * off
        poles.append([round(px, 1), round(py, 1), round(math.atan2(uy, ux), 2)])
        if prev is not None: wires.append([len(poles) - 2, len(poles) - 1])
        prev = len(poles) - 1; s += 28
for n in G.nodes:
    mains = [v for v in G[n] if G[n][v]["hw"] in MAIN]
    if len(mains) >= 2 and G.degree(n) >= 3:
        for v in mains:
            h = HALF.get(G[n][v]["hw"], 6); L = G[n][v]["length"]
            if L < 20: continue
            ux, uy = (P[v][0] - P[n][0]) / L, (P[v][1] - P[n][1]) / L
            # 直交する道の幅ぶん離した所に、道を横切る縞を置く
            other = max(HALF.get(G[n][w]["hw"], 3) for w in G[n] if w != v)
            d = other + 3.0
            cross.append([round(P[n][0] + ux * d, 1), round(P[n][1] + uy * d, 1), round(math.atan2(uy, ux), 3), h])
kanban = []
main_edges = [(a, b, e) for a, b, e in G.edges(data=True) if e["hw"] in MAIN]
for p in sorted(D["signs"], key=lambda p: p["name"]):
    best = None
    for a, b, e in main_edges:
        (x1, y1), (x2, y2) = P[a], P[b]; dx, dy = x2 - x1, y2 - y1; L2 = dx * dx + dy * dy or 1
        t = max(0, min(1, ((p["x"] - x1) * dx + (p["y"] - y1) * dy) / L2)); qx, qy = x1 + dx * t, y1 + dy * t
        d = math.dist((p["x"], p["y"]), (qx, qy))
        if best is None or d < best[0]: best = (d, qx, qy, math.atan2(dy, dx), HALF.get(e["hw"], 6), (p["x"] - qx, p["y"] - qy))
    if best and 4 < best[0] < 22:
        d, qx, qy, ang, h, (vx, vy) = best; vl = math.hypot(vx, vy) or 1
        kx, ky = qx + vx / vl * (h + 1.2), qy + vy / vl * (h + 1.2)
        if all(math.dist((kx, ky), (k[0], k[1])) > 9 for k in kanban):
            kanban.append([round(kx, 1), round(ky, 1), round(ang, 3), p["name"][:8]])
    if len(kanban) >= 90: break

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
# ランダムモードの検証済みプール（courses.py の第3引数で書き出した全候補）。建物が大きくゴール判定に届きにくい髙島屋は除く
import os
# v6.2：ゲームの自動プレイ（sim/simulate_v3.py と同じ考え方のプレイヤー、各60回）で、30秒以内に捕まる割合が 20% 以上だった5本も除く
EARLY_CATCH = {"P24", "P31", "P38", "P43", "P55"}
pool = []
if len(sys.argv) > 4 and os.path.exists(sys.argv[4]):
    for c in json.load(open(sys.argv[4])):
        if c["goal"] == "髙島屋" or c.get("id") in EARLY_CATCH:
            continue
        pool.append([c["goal_label"], round(c["goal_xy"][0], 1), round(c["goal_xy"][1], 1), ids[c["goal_node"]], ids[c["start"]], ids[c["oni"]]])
json.dump({"pool": pool, "rgoals": rgoals, "pois": pois, "nodes": nodes, "edges": edges, "names": [""] + names, "blds": blds, "real": real, "poles": poles, "wires": wires, "cross": cross, "kanban": kanban,
           "courses": out_courses, "osm_base": D["osm_base"]},
          open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
print("real", len(real), "poles", len(poles), "cross", len(cross), "kanban", len(kanban))
print("nodes", len(nodes), "edges", len(edges), "blds", len(blds),
      {c["id"]: len(c["signs"]) for c in out_courses})
for c in out_courses:
    print(c["id"], c["goal"], [s["t"] for s in c["signs"]][:6])
