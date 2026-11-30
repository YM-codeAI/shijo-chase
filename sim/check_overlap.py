"""v6.4：道と建物、看板どうし・看板と建物・障害物の重なりを自動で調べる。
使い方: python -I sim/check_overlap.py game/data.json game/real.json game/plateau plateau/raw/bldg_parsed.json [results/check_overlap.json]

調べること（ゲームに出すデータそのものを読む）
A. 道の帯と建物
   A1 PLATEAU の建物（game/plateau/c_*.bin の壁）の足元の線が、道の帯（ゲームで歩ける・路面を描く範囲）の内側 5cm より奥にあるか
   A2 自動配置の建物（PLATEAU を読めないときの街。data.json の blds・real）が帯と重なるか
   A3 電柱（腕木の先まで）・街灯・駅の出入口の小屋が建物に入っているか、帯からはみ出しているか
B. 看板（店名・袖看板・百貨店の名前・交差点名・駅・錦市場の門・コースの看板）
   B1 建物にめり込む（看板の面のどこかが建物の足元の形の中）／壁付けの看板が壁から離れすぎ（0.3m 超）・近すぎ（0.05m 未満）
   B2 同じ文字の看板が 80m 以内に2枚以上（交差点名は、同じ交差点へ向かう道ごとに1枚なので、同じ向きに2枚あるときだけ）
   B3 看板どうしが重なる（10cm 未満まで近づき、高さも重なる）
   B4 看板が障害物（電柱・街灯・標識の柱・アーケードの柱・錦市場の門の柱・駅の出入口の小屋）にかかる
"""
import json, math, sys, os, struct, glob, collections

DATA, REAL, PDIR, PARSED = sys.argv[1:5]
OUTF = sys.argv[5] if len(sys.argv) > 5 else None
D = json.load(open(DATA, encoding="utf-8")); R = json.load(open(REAL, encoding="utf-8"))
pos = D["nodes"]
DROPF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plateau_drop.json")
DJ = json.load(open(DROPF, encoding="utf-8")) if os.path.exists(DROPF) else {"drop": [], "entr": []}
DROP = set(DJ["drop"])
# 例外：外すとコースがつながらなくなる、建物の入口へ入る数 m の小道（fit_roads.py の ENTR）。建物も道も残している
ENTR = {(tuple(a), tuple(b)) for a, b, _ in DJ.get("entr", [])}
ENTR_E = {j for j, e in enumerate(D["edges"]) if (tuple(pos[e[0]]), tuple(pos[e[1]])) in ENTR}

# ---- 道の帯（ゲームの bandOut() と同じ） ----
egrid = collections.defaultdict(list)
for j, e in enumerate(D["edges"]):
    A, B = pos[e[0]], pos[e[1]]; L = math.dist(A, B) or 1
    for q in range(int(L / 4) + 2):
        f = min(1, q * 4 / L); egrid[(math.floor((A[0] + (B[0] - A[0]) * f) / 20), math.floor((A[1] + (B[1] - A[1]) * f) / 20))].append(j)
def eW(e, p, sd): return e[4][2 * p + (0 if sd > 0 else 1)]
def band_out(x, y):
    best = (1e9, -1); cands = set()
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1): cands.update(egrid.get((math.floor(x / 20) + dx, math.floor(y / 20) + dy), []))
    for j in cands:
        e = D["edges"][j]; A, B = pos[e[0]], pos[e[1]]; L = math.dist(A, B) or 1e-9; ux, uy = (B[0] - A[0]) / L, (B[1] - A[1]) / L
        t = (x - A[0]) * ux + (y - A[1]) * uy; s = -(x - A[0]) * uy + (y - A[1]) * ux; k = len(e[4]) // 2
        p = min(k - 1, max(0, math.floor(t / L * k)))
        out = abs(s) - eW(e, p, 1 if s >= 0 else -1)
        if t < 0: out = max(out, -t - e[5][0])
        elif t > L: out = max(out, t - L - e[5][1])
        if out < best[0]: best = (out, j)
    return best

# ---- 建物の足元の形（PLATEAU。書き出したものと同じく、消した建物は除く） ----
xs_ = [p[0] for p in pos]; ys_ = [p[1] for p in pos]
X0, X1, Y0, Y1 = min(xs_) - 30, max(xs_) + 30, min(ys_) - 30, max(ys_) + 30
FP, FG, CW = [], collections.defaultdict(list), 8.0
for o in json.load(open(PARSED)):
    if o["id"] in DROP: continue
    for f in o["F"] or []:
        if len(f) < 3 or not (X0 <= f[0][0] <= X1 and Y0 <= f[0][1] <= Y1): continue
        P = [(p[0], p[1]) for p in f]; bb = (min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P))
        FP.append((P, bb, o["id"]))
        for gx in range(math.floor(bb[0] / CW), math.floor(bb[2] / CW) + 1):
            for gy in range(math.floor(bb[1] / CW), math.floor(bb[3] / CW) + 1): FG[(gx, gy)].append(len(FP) - 1)
def inpoly(x, y, P):
    c = False
    for i in range(len(P)):
        x1, y1 = P[i]; x2, y2 = P[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c
def in_bldg(x, y):
    for k in FG.get((math.floor(x / CW), math.floor(y / CW)), []):
        P, bb, _ = FP[k]
        if bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3] and inpoly(x, y, P): return True
    return False
def pseg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]; L2 = dx * dx + dy * dy or 1e-12
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2)); return math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t)
def wall_dist(x, y, r=1.0):
    """一番近い建物の足元の線までの距離（r より遠ければ r）"""
    best = r
    for gx in range(math.floor((x - r) / CW), math.floor((x + r) / CW) + 1):
        for gy in range(math.floor((y - r) / CW), math.floor((y + r) / CW) + 1):
            for k in FG.get((gx, gy), []):
                P = FP[k][0]
                for i in range(len(P)): best = min(best, pseg((x, y), P[i - 1], P[i]))
    return best
def segdist(a, b, c, d):
    def cr(p, q, r): return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if cr(a, b, c) * cr(a, b, d) < 0 and cr(c, d, a) * cr(c, d, b) < 0: return 0.0
    return min(pseg(a, c, d), pseg(b, c, d), pseg(c, a, b), pseg(d, a, b))

rep = collections.OrderedDict()
def add(key, item):
    rep.setdefault(key, []).append(item)

# ---- A1：PLATEAU の壁（バイナリ）と帯 ----
CH = json.load(open(os.path.join(PDIR, "index.json"), encoding="utf-8"))["chunk"]
WALLG = {0, 1, 2, 5, 6, 7, 8}
nwall = 0; viol_pts = 0; viol_walls = []
for fn in sorted(glob.glob(os.path.join(PDIR, "c_*.bin"))):
    i, j = map(int, os.path.basename(fn)[2:-4].split("_")); ox, oy = (i + 0.5) * CH, (j + 0.5) * CH
    buf = open(fn, "rb").read(); off = 0
    ng = struct.unpack_from("<I", buf, off)[0]; off += 4
    for g in range(ng):
        n = struct.unpack_from("<I", buf, off)[0]; off += 4
        P = struct.unpack_from("<%dh" % (n * 3), buf, off); off += n * 6
        off += n * 4                     # uv
        off += n * 3 + ((n * 3) % 2)     # 法線
        off += n * 4                     # 色
        if g not in WALLG: continue
        for t in range(0, n, 3):
            V = [(P[(t + k) * 3] / 10 + ox, P[(t + k) * 3 + 1] / 10, P[(t + k) * 3 + 2] / 10 + oy) for k in range(3)]
            low = [v for v in V if v[1] < 0.3]
            if len(low) < 2: continue
            a, b = low[0], low[1]; L = math.hypot(b[0] - a[0], b[2] - a[2]); nwall += 1
            worst = None
            for q in range(int(L / 0.25) + 1):
                f = q * 0.25 / L if L > 0 else 0; x, y = a[0] + (b[0] - a[0]) * f, a[2] + (b[2] - a[2]) * f
                out, ej = band_out(x, y)
                if out < -0.05 and (worst is None or out < worst[0]): worst = (out, x, y, ej)
            if worst and worst[3] in ENTR_E:
                add("A1_例外：建物の入口へ入る行き止まりの小道（建物も道も残す）", [round(worst[1], 1), round(worst[2], 1), round(-worst[0], 2)])
            elif worst:
                viol_pts += 1; viol_walls.append([round(worst[1], 1), round(worst[2], 1), round(-worst[0], 2), D["names"][D["edges"][worst[3]][2]] or "名前の無い道"])
rep["A1_PLATEAU壁の足元の線（三角形の辺）"] = nwall
for v in viol_walls: add("A1_道の帯に入り込む壁", v)

# ---- A2：自動配置の建物 ----
def rect_pts(x, y, w, d, ang):
    c, s = math.cos(ang), math.sin(ang)
    return [(x + c * a - s * b, y + s * a + c * b) for a in (-w / 2, 0, w / 2) for b in (-d / 2, 0, d / 2)]
for bb in D["blds"]:
    for px, py in rect_pts(bb[0], bb[1], bb[2], bb[3], bb[5]):
        out, ej = band_out(px, py)
        if out < -0.05: add("A2_自動配置の建物が道の帯に入る", [bb[0], bb[1], round(-out, 2)]); break
for r in D["real"]:
    P = r[3]; hit = False
    for i in range(len(P)):
        (x1, y1), (x2, y2) = P[i - 1], P[i]
        for f in (0, 0.25, 0.5, 0.75):
            out, ej = band_out(x1 + (x2 - x1) * f, y1 + (y2 - y1) * f)
            if out < -0.05: hit = True; break
        if hit: break
    if hit: add("A2_OSM の建物（予備の街）が道の帯に入る", [round(P[0][0], 1), round(P[0][1], 1)])
rep["A2_自動配置の建物の数"] = [len(D["blds"]), len(D["real"])]

# ---- A3：電柱・街灯・出入口の小屋 ----
for x, y, a in D["poles"]:
    arm = [(x + math.cos(a + math.pi / 2) * 0.8 * s, y + math.sin(a + math.pi / 2) * 0.8 * s) for s in (1, -1)]
    if in_bldg(x, y) or any(in_bldg(*p) for p in arm): add("A3_電柱（腕木）が建物に入る", [x, y])
    elif band_out(x, y)[0] > 0: add("A3_電柱が道の帯の外", [x, y])
for x, y in D.get("lamps", []):
    if in_bldg(x, y) or wall_dist(x, y, 0.3) < 0.15: add("A3_街灯が建物に入る", [x, y])
HUTS = []
for x, y, ang, kind, stn, num, side in R["exits"]:
    ux, uy = math.cos(ang), math.sin(ang); rect = [(x + ux * a - uy * b, y + uy * a + ux * b) for a in (-2.2, 0, 2.2) for b in (-1.2, 0, 1.2)]
    HUTS.append((x, y, ang))
    if any(in_bldg(*p) for p in rect): add("A3_駅の出入口の小屋が建物に入る", [x, y, stn, num])
    if any(band_out(*p)[0] > 0 for p in rect): add("A3_駅の出入口の小屋が道の帯の外", [x, y, stn, num])

# ---- B：看板の面（ゲームの buildReal()・start() と同じ置き方） ----
def jshash(t):
    h = 0
    for ch in t:
        c = ord(ch)
        if c > 0xFFFF: c = 0xD800 + ((c - 0x10000) >> 10)
        h = (h * 31 + c) & 0xFFFFFFFF
    if h >= 0x80000000: h -= 0x100000000
    return abs(h)
SIGNS = []    # (種類, 文字, 中心x, 中心y, 面の向き, 幅, z0, z1, 壁付けか)
def quad(kind, text, x, y, ang, w, z0, z1, wall=False, nface=1):
    # ang は面が向く方向。看板の横の向きは ang−90°
    rx, ry = math.sin(ang), -math.cos(ang)
    SIGNS.append(dict(kind=kind, text=text, x=x, y=y, ang=ang, w=w, z0=z0, z1=z1, wall=wall,
                      p1=(x - rx * w / 2, y - ry * w / 2), p2=(x + rx * w / 2, y + ry * w / 2)))
for x, y, wang, text, kind, w in R["shops"]:
    ang = wang + math.pi / 2
    if kind == "temple": quad("寺社の札", text, x, y, ang, 0.6, 1.0, 3.4, True); continue
    hh = 0.75 if kind == "bank" else 0.55; z = 3.6 if kind == "bank" else 2.7 + (jshash(text) % 5) * 0.12
    quad("店名の看板", text, x, y, ang, w, z, z + hh, True)
for x, y, ang, text in R["sode"]: quad("袖看板", text, x, y, ang, 0.9, 4.5, 7.9)
for x, y, ang, text, kind, w, h, z in R["lmsigns"]: quad("百貨店の名前", text, x, y, ang + math.pi / 2, w, z, z + h)
for s in R["xsigns"]: quad("交差点名", s[3], s[0], s[1], s[2], 2.3, 4.4, 5.16)
for x, y, ang, kind, stn, num, side in R["exits"]:
    ux, uy = math.cos(ang), math.sin(ang); label = "%s %s" % (stn or kind, num)
    quad("駅の看板（正面）", label, x + ux * 2.25, y + uy * 2.25, ang, 2.4, 2.76, 3.21)
    quad("駅の看板（横）", label, x - uy * 1.25 * side, y + ux * 1.25 * side, ang + math.pi / 2 * side, 4.2, 2.76, 3.21)
for x, y, ang, text, wl, wr, ra in R["nishiki"]["gates"]:
    nx, ny = -math.sin(ra), math.cos(ra); cx, cy = x + nx * (wl - wr) / 2, y + ny * (wl - wr) / 2
    quad("錦市場の門", text, cx, cy, ang, wl + wr - 0.9, 5.0, 6.0)
# コースの看板（スプライト：どの向きから見ても幅 w。交差点の真上）
def node_half_w(n):
    m = 1e9
    for e in D["edges"]:
        k = len(e[4]) // 2
        if e[0] == n: m = min(m, eW(e, 0, 1), eW(e, 0, -1))
        if e[1] == n: m = min(m, eW(e, k - 1, 1), eW(e, k - 1, -1))
    return 3 if m == 1e9 else m
def under_nishiki(x, y):
    for x1, y1, x2, y2, wl, wr in R["nishiki"]["seg"]:
        L = math.hypot(x2 - x1, y2 - y1) or 1; ux, uy = (x2 - x1) / L, (y2 - y1) / L
        t = (x - x1) * ux + (y - y1) * uy; o = -(x - x1) * uy + (y - y1) * ux
        if -1 < t < L + 1 and -wr - 1 < o < wl + 1: return True
    return False
CS = []
for c in D["courses"]:
    for s in c["signs"]:
        x, y = pos[s["n"]]; w = max(2.4, min(4.2, node_half_w(s["n"]) * 2 - 0.4)); hgt = w * (64 + len(s["t"]) * 72) / 512
        zc = 3.7 if under_nishiki(x, y) else 6.2
        CS.append((c["id"], " / ".join(s["t"]), x, y, w, zc - hgt / 2, zc + hgt / 2))

# B1：めり込み・壁からの距離
for s in SIGNS:
    fx, fy = math.cos(s["ang"]) * 0.02, math.sin(s["ang"]) * 0.02      # 面の少し前（文字の見える側）
    pts = [(s["p1"][0] + (s["p2"][0] - s["p1"][0]) * f + fx, s["p1"][1] + (s["p2"][1] - s["p1"][1]) * f + fy) for f in (0, 0.25, 0.5, 0.75, 1)]
    if any(in_bldg(*p) for p in pts): add("B1_看板が建物にめり込む", [s["kind"], s["text"], round(s["x"], 1), round(s["y"], 1)])
    elif s["wall"]:
        bx, by = -math.cos(s["ang"]) * 0.4, -math.sin(s["ang"]) * 0.4    # 看板の裏 0.4m までに壁があるか
        d = min(wall_dist(px, py, 0.6) for px, py in pts[1:4])
        if d > 0.3: add("B1_壁付けの看板が壁から 0.3m より離れている", [s["kind"], s["text"], round(s["x"], 1), round(s["y"], 1), round(d, 2)])
        elif d < 0.05: add("B1_壁付けの看板が壁に近すぎる（5cm 未満）", [s["kind"], s["text"], round(s["x"], 1), round(s["y"], 1), round(d, 2)])
for cid, text, x, y, w, z0, z1 in CS:
    if any(in_bldg(x + math.cos(a) * w / 2, y + math.sin(a) * w / 2) for a in [k * math.pi / 8 for k in range(16)]):
        add("B1_コースの看板が建物にめり込む（どれかの向きから見たとき）", [cid, text, round(x, 1), round(y, 1), round(w, 1)])
# B2：同じ文字
by_text = collections.defaultdict(list)
for s in SIGNS:
    if s["kind"].startswith("駅の看板（横）"): continue       # 出入口の正面と横は同じ小屋の看板
    if s["kind"] == "交差点名": continue                       # 交差点名は、同じ交差点へ向かう道ごとに1枚（向きが違う）。別に調べる
    by_text[s["text"]].append(s)
for t, L in by_text.items():
    for i in range(len(L)):
        for j in range(i + 1, len(L)):
            if math.dist((L[i]["x"], L[i]["y"]), (L[j]["x"], L[j]["y"])) < 80:
                add("B2_同じ文字の看板が 80m 以内に2枚", [t, L[i]["kind"], L[j]["kind"], round(L[i]["x"], 1), round(L[i]["y"], 1), round(math.dist((L[i]["x"], L[i]["y"]), (L[j]["x"], L[j]["y"])), 1)])
# 交差点名：同じ交差点の同じ道の向きに2枚出ていないか
xs_seen = collections.Counter((s[3], round(s[2], 1)) for s in R["xsigns"])
for (t, a), n in xs_seen.items():
    if n > 1: add("B2_同じ交差点・同じ向きの交差点名が2枚", [t, a, n])
# B3：看板どうし
G2 = collections.defaultdict(list)
for k, s in enumerate(SIGNS): G2[(math.floor(s["x"] / 10), math.floor(s["y"] / 10))].append(k)
seen = set()
for k, s in enumerate(SIGNS):
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for m in G2.get((math.floor(s["x"] / 10) + dx, math.floor(s["y"] / 10) + dy), []):
                if m <= k or (k, m) in seen: continue
                t = SIGNS[m]
                if t["z1"] <= s["z0"] or s["z1"] <= t["z0"]: continue
                if s["text"] == t["text"] and s["kind"].startswith("駅") and t["kind"].startswith("駅"): continue   # 同じ小屋の正面と横
                if segdist(s["p1"], s["p2"], t["p1"], t["p2"]) < 0.1:
                    seen.add((k, m)); add("B3_看板どうしが重なる", [s["kind"], s["text"], t["kind"], t["text"], round(s["x"], 1), round(s["y"], 1)])
# B4：障害物
OB = [(x, y, 0.17, 0, 10, "電柱") for x, y, a in D["poles"]] + [(x, y, 0.32, 0, 6.4, "街灯") for x, y in D.get("lamps", [])]
OB += [(s[6], s[7], 0.11, 0, 5.6, "標識の柱") for s in R["xsigns"]] + [(x, y, 0.12, 0, 5.3, "アーケードの柱") for x, y in R["arcol"]]
for x, y, ang, text, wl, wr, ra in R["nishiki"]["gates"]:
    nx, ny = -math.sin(ra), math.cos(ra)
    for o in (wl - 0.25, -(wr - 0.25)): OB.append((x + nx * o, y + ny * o, 0.28, 0, 6.6, "錦市場の門の柱"))
for s in SIGNS:
    for x, y, r, z0, z1, what in OB:
        if z1 <= s["z0"] or s["z1"] <= z0: continue
        if what == "標識の柱" and s["kind"] == "交差点名": continue        # 標識は自分の柱に付いている
        if what == "錦市場の門の柱" and s["kind"] == "錦市場の門": continue
        if pseg((x, y), s["p1"], s["p2"]) < r + 0.05: add("B4_看板が障害物にかかる", [s["kind"], s["text"], what, round(s["x"], 1), round(s["y"], 1)]); break
    if s["kind"].startswith("駅"): continue
    for hx, hy, ha in HUTS:
        ux, uy = math.cos(ha), math.sin(ha)
        if s["z0"] < 2.8 and any(abs((px - hx) * ux + (py - hy) * uy) < 2.3 and abs(-(px - hx) * uy + (py - hy) * ux) < 1.3 for px, py in (s["p1"], s["p2"], (s["x"], s["y"]))):
            add("B4_看板が駅の出入口の小屋にかかる", [s["kind"], s["text"], round(s["x"], 1), round(s["y"], 1)]); break

# ---- まとめ ----
cnt = collections.Counter(s["kind"] for s in SIGNS)
summary = collections.OrderedDict()
summary["看板の数"] = dict(cnt, **{"コースの看板（4コース）": len(CS)})
for k, v in rep.items(): summary[k] = v if not isinstance(v, list) or (v and not isinstance(v[0], list)) else len(v)
print(json.dumps(summary, ensure_ascii=False, indent=1))
for k, v in rep.items():
    if isinstance(v, list) and v and isinstance(v[0], list):
        print(k, "例:", v[:5])
if OUTF:
    os.makedirs(os.path.dirname(OUTF) or ".", exist_ok=True)
    json.dump({"summary": summary, "detail": rep}, open(OUTF, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
