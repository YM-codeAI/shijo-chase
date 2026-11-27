"""OSM (Overpass JSON) から歩行用の道路グラフと、ゴール候補のランドマークを作る。"""
import json, math, sys, pickle
import networkx as nx

SRC, OUT = sys.argv[1], sys.argv[2]
d = json.load(open(SRC))
el = d["elements"]
nodes = {e["id"]: e for e in el if e["type"] == "node"}
ways = [e for e in el if e["type"] == "way"]

LAT0 = 35.0035
MX = 111320 * math.cos(math.radians(LAT0))
MY = 110574
def xy(lat, lon):
    return ((lon - 135.762) * MX, (lat - LAT0) * MY)

WALK = {"footway", "service", "residential", "pedestrian", "path", "unclassified",
        "steps", "tertiary", "primary", "trunk", "secondary", "living_street", "track"}

G = nx.Graph()
for w in ways:
    t = w.get("tags", {})
    if t.get("highway") not in WALK:
        continue
    name = t.get("name", "")
    refs = [r for r in w["nodes"] if r in nodes]
    for a, b in zip(refs, refs[1:]):
        pa = xy(nodes[a]["lat"], nodes[a]["lon"]); pb = xy(nodes[b]["lat"], nodes[b]["lon"])
        L = math.dist(pa, pb)
        if L < 0.01:
            continue
        G.add_node(a, x=pa[0], y=pa[1]); G.add_node(b, x=pb[0], y=pb[1])
        G.add_edge(a, b, length=L, name=name, hw=t["highway"])

# 最大連結成分だけ使う
comp = max(nx.connected_components(G), key=len)
G = G.subgraph(comp).copy()

# 次数2のノードは経路上の中間点。交差点（次数≠2）だけを「分岐点」とみなす
# ゴール候補：誰でも名前で目指せるランドマーク
def is_landmark(t):
    if "name" not in t:
        return None
    if t.get("railway") == "station" or t.get("public_transport") == "station":
        return "駅"
    if t.get("tourism") in ("museum", "gallery", "attraction"):
        return "観光・博物館"
    if t.get("amenity") in ("place_of_worship",):
        return "寺社"
    if "historic" in t:
        return "史跡"
    if t.get("amenity") in ("townhall", "library", "theatre", "cinema", "university", "school"):
        return "公共施設"
    if t.get("shop") == "department_store":
        return "百貨店"
    if t.get("leisure") == "park":
        return "公園"
    return None

lm = {}
for e in el:
    t = e.get("tags", {})
    kind = is_landmark(t)
    if not kind:
        continue
    if e["type"] == "node":
        p = xy(e["lat"], e["lon"])
    else:
        pts = [xy(nodes[r]["lat"], nodes[r]["lon"]) for r in e["nodes"] if r in nodes]
        if not pts:
            continue
        p = (sum(a for a, _ in pts) / len(pts), sum(b for _, b in pts) / len(pts))
    nm = t["name"]
    if nm in lm:
        continue
    lm[nm] = {"name": nm, "kind": kind, "x": p[0], "y": p[1]}

# 看板候補：名前つきの店・施設（ゴール判定とは別）
signs = []
for e in el:
    t = e.get("tags", {})
    if e["type"] == "node" and "name" in t and ("shop" in t or "amenity" in t or "office" in t or "tourism" in t):
        p = xy(e["lat"], e["lon"])
        signs.append({"name": t["name"], "x": p[0], "y": p[1]})

pickle.dump({"G": G, "landmarks": list(lm.values()), "signs": signs,
             "osm_base": d["osm3s"]["timestamp_osm_base"]}, open(OUT, "wb"))
deg = dict(G.degree())
print("nodes", G.number_of_nodes(), "edges", G.number_of_edges(),
      "intersections", sum(1 for v in deg.values() if v >= 3),
      "total_km", round(sum(d["length"] for *_, d in G.edges(data=True)) / 1000, 1))
print("landmarks", len(lm), {k: sum(1 for v in lm.values() if v["kind"] == k) for k in set(v["kind"] for v in lm.values())})
print("signs", len(signs))
