"""v6.3「その土地の人が、ここだと分かる」ための街の目印を game/real.json に書き出す。
使い方: python -I sim/export_real.py game/data.json osm/osm-shijo-karasuma.json plateau/raw/bldg_parsed.json game/real.json

書き出すもの（座標はゲームと同じ。x＝東、y＝北、m）
- arcade : 四条通のアーケード（烏丸〜範囲の東端、歩道の上の屋根）。[x1, y1, x2, y2, 車道側の距離, 建物側の距離, 側(1/-1)]
- nishiki: 錦市場の屋根（錦小路通の道に沿う）と、両端の入口。{"seg": [[x1,y1,x2,y2,半幅]], "gates": [[x, y, 向き, 文字]]}
- exits  : 地下鉄・阪急の出入口。[x, y, 向き, 種類("subway"/"hankyu"), 駅名, 出入口の番号]
- xsigns : 交差点名の標識。[x, y, 向き, 日本語, ローマ字]（向きは標識の面が向く方向）
- shops  : 店名の看板（OSM の位置から道へ向かって最初に当たる PLATEAU の壁に貼る）。[x, y, 向き, 文字, 種類, 幅]
- lm     : 目印の建物（百貨店・銀行・寺社）。[名前, 種類, x, y, [多角形 or なし]]。export_plateau.py が外観の分類に使う
- lmsigns: 目印の建物の大きな名前（百貨店の縦長の看板など）。[x, y, 向き, 文字, 種類, 幅, 高さ, 地上からの高さ]
ゴールの答えになる文字はゲーム側（answerTokens）で隠す。
"""
import json, math, sys, re

DATA, OSM, PARSED, OUT = sys.argv[1:5]
D = json.load(open(DATA, encoding="utf-8"))
pos, names = D["nodes"], D["names"]
LAT0 = 35.0035; MX = 111320 * math.cos(math.radians(LAT0)); MY = 110574
def oxy(lat, lon): return ((lon - 135.762) * MX, (lat - LAT0) * MY)
R1 = lambda v: round(v, 1)
R3 = lambda v: round(v, 3)

raw = json.load(open(OSM, encoding="utf-8"))["elements"]
rn = {e["id"]: e for e in raw if e["type"] == "node"}
def way_pts(e): return [oxy(rn[r]["lat"], rn[r]["lon"]) for r in e["nodes"] if r in rn]
def centroid(P): return (sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P))

edges = [(pos[a], pos[b], names[nm], h) for a, b, nm, h in D["edges"]]
def nearest_edge(x, y, pred=lambda e: True):
    best = None
    for e in edges:
        if not pred(e): continue
        (x1, y1), (x2, y2) = e[0], e[1]; dx, dy = x2 - x1, y2 - y1; L2 = dx * dx + dy * dy or 1
        t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / L2)); qx, qy = x1 + dx * t, y1 + dy * t
        d = math.hypot(x - qx, y - qy)
        if best is None or d < best[0]: best = (d, qx, qy, math.atan2(dy, dx), e)
    return best

out = {}

# ---- 四条通のアーケード：烏丸通の東から範囲の東端まで、両側の歩道 ----
KARASUMA_X = -205
arc = []
for (A, B, nm, h) in edges:
    if nm != "四条通" or max(A[0], B[0]) < KARASUMA_X + 12: continue
    if min(A[0], B[0]) < KARASUMA_X + 12:          # 烏丸の交差点の中には掛けない
        f = (KARASUMA_X + 12 - A[0]) / ((B[0] - A[0]) or 1e-9)
        if A[0] < B[0]: A = (A[0] + (B[0] - A[0]) * f, A[1] + (B[1] - A[1]) * f)
        else: B = (A[0] + (B[0] - A[0]) * f, A[1] + (B[1] - A[1]) * f)
    if math.dist(A, B) < 2: continue
    for side in (1, -1):
        arc.append([R1(A[0]), R1(A[1]), R1(B[0]), R1(B[1]), 4.8, 11.5, side])
out["arcade"] = arc

# ---- 錦市場：OSM の屋根（building=roof）の範囲にある錦小路通 ----
nish = next(e for e in raw if e["type"] == "way" and e.get("tags", {}).get("name") == "錦市場")
NP = way_pts(nish); NX0, NX1 = min(p[0] for p in NP), max(p[0] for p in NP)
seg = []
for (A, B, nm, h) in edges:
    if nm != "錦小路通": continue
    if max(A[0], B[0]) < NX0 or min(A[0], B[0]) > NX1: continue
    def clipx(P, Q):
        x = max(NX0, min(NX1, P[0])); f = (x - P[0]) / ((Q[0] - P[0]) or 1e-9); return (x, P[1] + (Q[1] - P[1]) * f) if P[0] != x else P
    A2, B2 = clipx(A, B), clipx(B, A)
    if math.dist(A2, B2) > 1: seg.append([R1(A2[0]), R1(A2[1]), R1(B2[0]), R1(B2[1]), R1(h + 0.6)])
gates = []
for X, ang in ((NX0, math.pi), (NX1, 0.0)):     # 西（高倉通側）と東（寺町通側）の入口。面は外を向く
    ends = [(s[0], s[1]) for s in seg] + [(s[2], s[3]) for s in seg]
    gx, gy = min(ends, key=lambda p: abs(p[0] - X))
    gates.append([R1(gx), R1(gy), R3(ang), "錦市場"])
out["nishiki"] = {"seg": seg, "gates": gates}

# ---- 地下鉄・阪急の出入口 ----
def zen2han(s): return s.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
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
    ne = nearest_edge(x, y, lambda e: e[3] > 1)
    ang = ne[3] if ne else 0.0
    exits.append([R1(x), R1(y), R3(ang), kind, stn, num])
out["exits"] = exits

# ---- 交差点名の標識：OSM の信号の名前＋大通りどうしの交差点 ----
ROMA = {"四条": "Shijo", "烏丸": "Karasuma", "河原町": "Kawaramachi", "高辻": "Takatsuji", "松原": "Matsubara", "綾小路": "Ayanokoji",
        "室町": "Muromachi", "新町": "Shinmachi", "仏光寺": "Bukkoji", "万寿寺": "Manjuji", "三条": "Sanjo", "高倉": "Takakura",
        "寺町": "Teramachi", "西洞院": "Nishinotoin", "東洞院": "Higashinotoin", "堺町": "Sakaimachi", "柳馬場": "Yanaginobamba",
        "富小路": "Tominokoji", "麩屋町": "Fuyacho", "御幸町": "Gokomachi", "錦小路": "Nishikikoji", "蛸薬師": "Takoyakushi", "六角": "Rokkaku"}
deg = [0] * len(pos); inc = [[] for _ in pos]
for i, (a, b, nm, h) in enumerate(D["edges"]):
    deg[a] += 1; deg[b] += 1; inc[a].append((b, names[nm], h)); inc[b].append((a, names[nm], h))
cand = {}
for e in raw:
    t = e.get("tags", {})
    if t.get("highway") == "traffic_signals" and t.get("name") and "lat" in e:
        cand.setdefault(t["name"], []).append(oxy(e["lat"], e["lon"]))
# 大通り（片側 6m 以上）どうしが交わる点。京都の呼び方：四条通との交差点は「四条◯◯」、それ以外は南北の通りを先に
for n in range(len(pos)):
    big = {nm for _, nm, h in inc[n] if h >= 6 and nm}
    if len(big) < 2: continue
    nn = sorted(big)
    short = [s[:-1] if s.endswith("通") else s for s in nn]
    if "四条" in short: o = "四条"; other = [s for s in short if s != "四条"][0]; label = o + other
    else:
        ns = [s for s, full in zip(short, nn) if any(abs(pos[v][0] - pos[n][0]) < abs(pos[v][1] - pos[n][1]) for v, nm2, _ in inc[n] if nm2 == full)]
        ew = [s for s in short if s not in ns]
        if not ns or not ew: continue
        label = ns[0] + ew[0]
    cand.setdefault(label, []).append(tuple(pos[n]))
# 河原町通は道のデータが四条通の 50m 手前で切れているので、四条河原町だけは位置を直接与える（四条通と河原町通の交点）
cand.setdefault("四条河原町", []).append((638.0, 29.0))
xs = []
for label, pts in cand.items():
    cx, cy = centroid(pts)
    best = min((n for n in range(len(pos)) if deg[n] >= 3), key=lambda n: math.dist(pos[n], (cx, cy)))
    if math.dist(pos[best], (cx, cy)) > 40: continue
    parts = []
    for k in sorted(ROMA, key=len, reverse=True):
        if k in label and k not in "".join(p for p, _ in parts): parts.append((k, label.index(k)))
    roma = " ".join(ROMA[k] for k, _ in sorted(parts, key=lambda p: p[1])) if parts else ""
    P = pos[best]
    for v, nm, h in inc[best]:
        if h < 4: continue
        L = math.dist(P, pos[v]) or 1; ux, uy = (pos[v][0] - P[0]) / L, (pos[v][1] - P[1]) / L
        other = max([hh for w, _, hh in inc[best] if w != v] + [3])
        d = min(L * 0.6, other + 2.5)
        # 向かってくる側（v から交差点へ進む人）の左の歩道に立て、面はその人の方（v の向き）へ向ける
        lx, ly = -uy, ux   # 交差点から v を見たときの左。v から来る人にとっては右なので、反対側へ
        sx, sy = P[0] + ux * d - lx * (h + 0.2), P[1] + uy * d - ly * (h + 0.2)
        xs.append([R1(sx), R1(sy), R3(math.atan2(uy, ux)), label, roma, R1(h)])
out["xsigns"] = xs

# ---- PLATEAU の壁（看板を貼る面を探す） ----
xs_ = [p[0] for p in pos]; ys_ = [p[1] for p in pos]
X0, X1, Y0, Y1 = min(xs_) - 30, max(xs_) + 30, min(ys_) - 30, max(ys_) + 30
B = json.load(open(PARSED))
WG, CW = {}, 8.0
for o in B:
    for w in o["W"]:
        if len(w) < 3: continue
        zs = [p[2] for p in w]
        if max(zs) - min(zs) < 2.5: continue
        lo = [p for p in w if p[2] < min(zs) + 0.3]
        if len(lo) < 2: continue
        # 底辺の両端（いちばん離れた2点）
        a, b = max(((p, q) for i, p in enumerate(lo) for q in lo[i + 1:]), key=lambda pq: math.dist(pq[0][:2], pq[1][:2]))
        if math.dist(a[:2], b[:2]) < 1.2: continue
        if not (X0 <= a[0] <= X1 and Y0 <= a[1] <= Y1): continue
        seg2 = (a[0], a[1], b[0], b[1], max(zs) - min(zs))
        for gx in range(math.floor(min(a[0], b[0]) / CW), math.floor(max(a[0], b[0]) / CW) + 1):
            for gy in range(math.floor(min(a[1], b[1]) / CW), math.floor(max(a[1], b[1]) / CW) + 1):
                WG.setdefault((gx, gy), []).append(seg2)
def ray_wall(qx, qy, dx, dy, tmax):
    """(qx,qy) から (dx,dy) 方向へ進んで、最初に当たる壁。(t, 壁の向き, 高さ) を返す"""
    best = None; t = 0.0
    seen = set()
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
                    if 0 <= uu <= 1 and 0.5 < tt <= tmax and (best is None or tt < best[0]): best = (tt, math.atan2(ey, ex), hh)
        if best and best[0] < t: break
        t += CW
    return best

# ---- 店名の看板：OSM の店・飲食店・銀行など ----
SKIP_AM = {"parking", "bicycle_parking", "motorcycle_parking", "vending_machine", "toilets", "atm", "post_box", "bench", "waste_basket",
           "telephone", "parking_entrance", "drinking_water", "taxi", "bus_station", "charging_station", "recycling", "shelter", "fountain", "clock"}
KIND = lambda t: ("bank" if t.get("amenity") == "bank" else "temple" if t.get("amenity") == "place_of_worship" else
                  "food" if t.get("amenity") in ("restaurant", "cafe", "fast_food", "bar", "pub", "izakaya", "ice_cream") else
                  "hotel" if t.get("tourism") in ("hotel", "hostel", "guest_house") else "conv" if t.get("shop") == "convenience" else "shop")
pois = []
for e in raw:
    t = e.get("tags", {}); nm = t.get("name:ja") or t.get("name")
    if not nm or len(nm) > 18: continue
    if not (t.get("shop") or (t.get("amenity") and t["amenity"] not in SKIP_AM) or t.get("tourism") in ("hotel", "hostel", "museum", "guest_house")): continue
    if t.get("amenity") == "marketplace": continue
    if e["type"] == "node": x, y = oxy(e["lat"], e["lon"])
    elif e["type"] == "way":
        P = way_pts(e)
        if len(P) < 3: continue
        x, y = centroid(P)
    else: continue
    pois.append((nm, KIND(t), x, y))
shops, cand = [], []
PRI = {"bank": 0, "temple": 1, "food": 2, "shop": 2, "conv": 2, "hotel": 3}
for nm, kind, x, y in pois:
    ne = nearest_edge(x, y, lambda e: e[3] > 1)
    if not ne: continue
    d, qx, qy, ang, (A, Bp, rnm, h) = ne
    if d < 1.0 or d > 30: continue
    dx, dy = (x - qx) / d, (y - qy) / d
    hit = ray_wall(qx, qy, dx, dy, d + 4)
    if not hit or hit[0] < h * 0.6: continue
    tt, wang, hh = hit
    sx, sy = qx + dx * (tt - 0.15), qy + dy * (tt - 0.15)
    # 面は道の方へ向ける（壁の向きに合わせる）
    nx, ny = math.cos(wang + math.pi / 2), math.sin(wang + math.pi / 2)
    if nx * -dx + ny * -dy < 0: wang += math.pi
    w = min(4.2, 0.9 + 0.42 * len(nm)) if kind != "temple" else 0.7
    cand.append((PRI[kind], -h, nm, [R1(sx), R1(sy), R3(wang), nm, kind, R1(w)]))
# 銀行・寺社を先に、次に広い通り（四条・烏丸・河原町など）に面した店から選ぶ（多すぎるとスマホで重いので 600 まで）
for _, _, _, sg in sorted(cand, key=lambda c: c[:3]):
    if any(math.dist((sg[0], sg[1]), (s2[0], s2[1])) < 3.2 for s2 in shops): continue
    shops.append(sg)
    if len(shops) >= 600: break
out["shops"] = shops

# ---- 目印の建物：百貨店・銀行・寺社（外観を個別にする） ----
LMW = {"Daimaru": ("大丸", "dept"), "髙島屋": ("髙島屋", "dept"), "藤井大丸": ("藤井大丸", "dept")}
lm, lmsigns = [], []
for e in raw:
    t = e.get("tags", {}); nm = t.get("name", "")
    if e["type"] == "way" and nm in LMW:
        P = way_pts(e); cx, cy = centroid(P); disp, kind = LMW[nm]
        lm.append([disp, kind, R1(cx), R1(cy), [[R1(p[0]), R1(p[1])] for p in P]])
        # 大きな縦長の名前：四条通に面した角（四条通に一番近い多角形の点）に、道へ向けて出す
        best = None
        for px, py in P:
            ne = nearest_edge(px, py, lambda e: e[2] in ("四条通", "河原町通", "烏丸通"))
            if ne and (best is None or ne[0] < best[0]): best = (ne[0], px, py, ne)
        if best:
            _, px, py, (d, qx, qy, ang, _) = best
            vx, vy = (qx - px), (qy - py); vl = math.hypot(vx, vy) or 1
            lmsigns.append([R1(px + vx / vl * 0.6), R1(py + vy / vl * 0.6), R3(math.atan2(vy, vx)), disp, "dept", 1.8, 7.5, 9.0])
    elif t.get("amenity") == "bank" and "lat" in e:
        x, y = oxy(e["lat"], e["lon"]); lm.append([nm, "bank", R1(x), R1(y), None])
    elif e["type"] == "way" and (t.get("building") in ("temple", "shrine") or t.get("amenity") == "place_of_worship") and nm:
        P = way_pts(e)
        if len(P) >= 3: cx, cy = centroid(P); lm.append([nm, "temple", R1(cx), R1(cy), [[R1(p[0]), R1(p[1])] for p in P]])
out["lm"] = lm; out["lmsigns"] = lmsigns

json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print({k: (len(v) if isinstance(v, list) else {kk: len(vv) for kk, vv in v.items()}) for k, v in out.items()})
print("xsigns", sorted({s[3] + "/" + s[4] for s in xs}))
print("exits", [(e[3], e[4], e[5]) for e in exits])
