"""PLATEAU の建物（plateau_parse.py の出力）を、ゲームで区画ごとに読み込めるバイナリへ書き出す。
使い方: python -I sim/export_plateau.py plateau/raw/bldg_parsed.json game/data.json game/plateau

- 範囲は data.json の道路（nodes）の範囲＋余白 30m
- 160m 四方の区画に分け、区画ごとに c_<i>_<j>.bin を書く。index.json に区画の一覧を書く
- 軽量化：0.1m に丸め、重なった点・一直線上の点・面積 0.3m² 未満の面を捨てる。三角形分割はここで済ませる
- 見た目の分類（group）
    0 ビルの壁（窓明かりの外壁）  1 町家の壁  2 寺社の壁  3 傾いた屋根（瓦）  4 平らな屋根
- バイナリ（リトルエンディアン）: 先頭に Uint32 の group 数、続いて group ごとに
    Uint32 頂点数 n, Int16 位置[n*3]（dm、区画の中心から。x, 高さ, y の順）, Int16 uv[n*2]（×64）, Int8 法線[n*3]（×127）
出典：3D都市モデル（Project PLATEAU）京都市（2025年度）（国土交通省）を加工して作成, PDL1.0
"""
import sys, os, json, math, struct

CHUNK = 160.0
SRC, DATA, OUT = sys.argv[1], sys.argv[2], sys.argv[3]

def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def norm(v):
    l = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2); return (v[0] / l, v[1] / l, v[2] / l) if l > 1e-9 else None

def newell(P):
    n = [0.0, 0.0, 0.0]
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2]); n[1] += (a[2] - b[2]) * (a[0] + b[0]); n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n

def clean(P):
    q = []
    for p in P:
        p = (round(p[0], 1), round(p[1], 1), round(max(p[2], 0.0), 1))
        if not q or p != q[-1]: q.append(p)
    if len(q) > 1 and q[0] == q[-1]: q.pop()
    changed = True
    while changed and len(q) >= 3:
        changed = False
        for i in range(len(q)):
            a, b, c = q[i - 1], q[i], q[(i + 1) % len(q)]
            cr = cross(sub(b, a), sub(c, b))
            if math.sqrt(sum(x * x for x in cr)) < 0.02:   # 一直線上（ほぼ）
                q.pop(i); changed = True; break
    return q

def earcut2d(pts):
    """単純な耳切り。pts は 2D の点。三角形の添字を返す（反時計回りに揃える）"""
    n = len(pts)
    if n == 3: return [(0, 1, 2)]
    area = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    idx = list(range(n)) if area > 0 else list(range(n))[::-1]
    def ccw(a, b, c): return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    def inside(p, a, b, c): return ccw(a, b, p) >= 0 and ccw(b, c, p) >= 0 and ccw(c, a, p) >= 0
    tris, guard = [], 0
    while len(idx) > 3 and guard < 10000:
        guard += 1; m = len(idx); found = False
        for k in range(m):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % m]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if ccw(a, b, c) <= 1e-9: continue
            if any(inside(pts[j], a, b, c) for j in idx if j not in (i0, i1, i2)): continue
            tris.append((i0, i1, i2)); idx.pop(k); found = True; break
        if not found: break
    if len(idx) == 3: tris.append(tuple(idx))
    elif len(idx) > 3:   # 分割に失敗したら扇形で埋める
        for k in range(1, len(idx) - 1): tris.append((idx[0], idx[k], idx[k + 1]))
    return tris

def triangulate(P, nrm):
    ax = max(range(3), key=lambda i: abs(nrm[i]))
    keep = [i for i in range(3) if i != ax]
    pts = [(p[keep[0]], p[keep[1]]) for p in P]
    if nrm[ax] < 0: pts = [(x, -y) for x, y in pts]   # 投影で裏返らないように
    out = []
    for a, b, c in earcut2d(pts):
        n = norm(cross(sub(P[b], P[a]), sub(P[c], P[a])))
        if n is None: continue
        if n[0] * nrm[0] + n[1] * nrm[1] + n[2] * nrm[2] < 0: b, c = c, b
        out.append((P[a], P[b], P[c]))
    return out

def inpoly(x, y, P):
    c = False
    for i in range(len(P)):
        x1, y1 = P[i][0], P[i][1]; x2, y2 = P[i - 1][0], P[i - 1][1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c

def main():
    B = json.load(open(SRC))
    D = json.load(open(DATA, encoding="utf-8"))
    xs = [n[0] for n in D["nodes"]]; ys = [n[1] for n in D["nodes"]]
    X0, X1, Y0, Y1 = min(xs) - 30, max(xs) + 30, min(ys) - 30, max(ys) + 30
    temples = [r[3] for r in D["real"] if r[1] == "j"]      # OSM で寺社とされている形
    chunks = {}; stat = {"bldg": 0, "tris": 0, "drop_small": 0}
    for o in B:
        foot = (o["F"] or o["R"] or o["W"])
        P = [q for p in foot for q in p]
        cx = sum(q[0] for q in P) / len(P); cy = sum(q[1] for q in P) / len(P)
        if not (X0 <= cx <= X1 and Y0 <= cy <= Y1): continue
        H = o["h"] or max(q[2] for p in o["W"] + o["R"] for q in p)
        temple = any(inpoly(cx, cy, t) for t in temples)
        low = H <= 10.5 and (o["st"] or 2) <= 2 and o["use"] in ("411", "413", "414", "402", "461", None)
        wallg = 2 if temple else (1 if low else 0)
        key = (math.floor(cx / CHUNK), math.floor(cy / CHUNK))
        ch = chunks.setdefault(key, [[] for _ in range(5)])
        stat["bldg"] += 1
        for kind, polys in (("W", o["W"]), ("R", o["R"])):
            for raw in polys:
                Q = clean([(p[0], p[1], p[2]) for p in raw])
                if len(Q) < 3: continue
                nw = newell(Q); area = 0.5 * math.sqrt(sum(v * v for v in nw))
                if area < 0.3: stat["drop_small"] += 1; continue
                n = norm(nw)
                # 屋根か壁かは、ラベルより法線の向きで決める（屋根でも垂直な面は壁として描く）
                if abs(n[2]) < 0.3: g = wallg
                elif kind == "R" or n[2] > 0: g = 3 if (abs(n[2]) < 0.985 or temple) else 4
                else: continue      # 下向きの面（軒裏など）は省く
                for a, b, c in triangulate(Q, n):
                    ch[g].append((a, b, c, n, H)); stat["tris"] += 1
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.startswith("c_") and f.endswith(".bin"): os.remove(os.path.join(OUT, f))
    index = []; total = 0
    for (i, j), groups in sorted(chunks.items()):
        ox, oy = (i + 0.5) * CHUNK, (j + 0.5) * CHUNK
        buf = bytearray(struct.pack("<I", len(groups)))
        for g, tris in enumerate(groups):
            pos, uv, nr = [], [], []
            for a, b, c, n, H in tris:
                h = (-n[1], n[0]); hl = math.hypot(*h) or 1; h = (h[0] / hl, h[1] / hl)
                if g in (0, 1, 2):   # 壁：u は水平方向、v は高さ
                    us = {0: 3.0, 1: 3.0, 2: 4.0}[g]
                    u0 = math.floor(min(p[0] * h[0] + p[1] * h[1] for p in (a, b, c)) / us)
                    for p in (a, b, c):
                        u = (p[0] * h[0] + p[1] * h[1]) / us - u0
                        v = min(p[2] / max(H, 3.0), 1.0) if g == 1 else p[2] / 3.4
                        uv += [round(u * 64), round(v * 64)]
                else:                # 屋根：上から見た座標
                    u0 = math.floor(min(p[0] for p in (a, b, c)) / 4); v0 = math.floor(min(p[1] for p in (a, b, c)) / 4)
                    for p in (a, b, c): uv += [round((p[0] / 4 - u0) * 64), round((p[1] / 4 - v0) * 64)]
                for p in (a, b, c):
                    pos += [round((p[0] - ox) * 10), round(p[2] * 10), round((p[1] - oy) * 10)]
                    nr += [round(n[0] * 127), round(n[2] * 127), round(n[1] * 127)]
            cnt = len(pos) // 3
            buf += struct.pack("<I", cnt)
            buf += struct.pack("<%dh" % len(pos), *pos)
            buf += struct.pack("<%dh" % len(uv), *[max(-32768, min(32767, x)) for x in uv])
            buf += struct.pack("<%db" % len(nr), *nr)
            if len(nr) % 2: buf += b"\0"      # 次の Int16 の並びを 2 バイト境界に揃える
        fn = "c_%d_%d.bin" % (i, j)
        open(os.path.join(OUT, fn), "wb").write(buf); total += len(buf)
        index.append([i, j, sum(len(t) for t in groups)])
    json.dump({"chunk": CHUNK, "chunks": index,
               "source": "3D都市モデル（Project PLATEAU）京都市（2025年度）",
               "source_url": "https://www.geospatial.jp/ckan/dataset/plateau-26100-kyoto-shi-2025"},
              open(os.path.join(OUT, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(stat, "chunks", len(index), "bytes", total)

main()
