"""v6.16 試作（?map=fict3d）：架空の街の形を作る（Blender に依存しない。build.py が Blender の中で読み込む）
面（face）ごとに：頂点・素材の番号・色味（tint）・古さ（age）・雨だれ（drip）・焼き付け用の展開（chart と、その中の位置 m）を持つ
- 焼き付け（ライトマップ）の展開は自前：壁・屋根・地面などの大きな面は1枚ずつ「chart」（長方形）を持つ。
  窓枠・水切り・格子などの細かい部品は、後ろの壁の chart に投影して同じ明るさを使う（detail）。小物は外接する箱の6面に投影する（group）
- 窓は絵で描かない：壁に穴を開け、見込み（奥行き）・ガラス・サッシ・水切りを形で作る
"""
import math, random
from layout import build_layout, MAIN, MID, BLM, BLD, NA, NB, ALLEY, AHW, EDGES, in_band

# 素材（番号はゲームのシェーダーと同じ。0〜15 は CC0 の絵を 4×4 に並べたアトラス、16 ガラス、17 看板の絵、18 照明（v6.18。焼き付けでは光り、ゲームでは光の計算なしで色そのまま））
MATS = [  # 名前, Poly Haven の素材, 1枚の大きさ（m）, 彩度（1＝元のまま）, 平均の明るさ（リニア）, 濃淡の強さ（1＝元のまま）。色味（tint）で色を付ける素材は灰色に寄せる
    ("asph", "asphalt_02", 3.0, 0.5, 0.11, 1.0), ("patch", "road_damaged_clean", 2.2, 0.3, 0.12, 1.0), ("paver", "interlocking_concrete_pavers", 1.8, 0.55, 0.18, 1.0), ("conc", "concrete_floor_02", 2.0, 0.25, 0.35, 0.7),
    ("tileD", "rectangular_facade_tiles", 2.0, 0.9, 0.12, 1.0), ("tileS", "rectangular_facade_tiles_02", 2.1, 0.8, 0.2, 1.0), ("rc", "concrete_wall_008", 2.7, 0.2, 0.38, 0.8), ("mortar", "white_plaster_rough_02", 2.5, 0.1, 0.62, 0.45),
    ("beige", "beige_wall_001", 3.0, 0.5, 0.5, 0.7), ("corr", "corrugated_iron_02", 2.7, 0.2, 0.45, 1.0), ("shutter", "painted_metal_shutter", 2.0, 0.2, 0.5, 1.0), ("oldwood", "weathered_planks", 2.0, 0.3, 0.45, 1.0),
    ("cedar", "japanese_cedar_planks", 1.13, 0.35, 0.5, 1.0), ("stile", "square_tiled_wall", 2.0, 0.7, 0.45, 1.0), ("metal", "metal_plate", 0.5, 0.0, 0.55, 0.6), ("roof", "grey_roof_tiles_02", 1.5, 0.3, 0.3, 1.0),
    ("glass", None, 1.0, 1, 1, 1), ("sign", None, 1.0, 1, 1, 1), ("light", None, 1.0, 1, 1, 1),
]
MI = {m[0]: i for i, m in enumerate(MATS)}
SCALE = [m[2] for m in MATS]

def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def mul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def norm(a):
    l = math.sqrt(dot(a, a)) or 1e-9; return (a[0] / l, a[1] / l, a[2] / l)
def fnormal(V):
    n = (0.0, 0.0, 0.0)
    for i in range(len(V)):
        a, b = V[i], V[(i + 1) % len(V)]; n = add(n, ((a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])))
    return norm(n)
def tdir(W):
    """壁の座標関数 W(s, z, t) の外向き（t の向き）"""
    return norm(sub(W(0.0, 0.0, 1.0), W(0.0, 0.0, 0.0)))
def sdir(W):
    """壁の座標関数 W(s, z, t) の横向き（s の向き）"""
    return norm(sub(W(1.0, 0.0, 0.0), W(0.0, 0.0, 0.0)))
def hexc(h, k=1.0): return (((h >> 16) & 255) / 255 * k, ((h >> 8) & 255) / 255 * k, (h & 255) / 255 * k)

class Parent:
    """詳細な部品の明るさを借りる先：chart の原点 O と軸 e1・e2（m）"""
    def __init__(s, chart, O, e1, e2, w, h): s.chart, s.O, s.e1, s.e2, s.w, s.h = chart, O, e1, e2, w, h
    def loc(s, v):
        d = sub(v, s.O); return (min(s.w, max(0.0, dot(d, s.e1))), min(s.h, max(0.0, dot(d, s.e2))))

class City:
    def __init__(s, seed=1234):
        s.R = random.Random(seed * 31 + 7)
        s.faces = []      # (V, uv0, loc, chart, mat, tint, age, detail, drip)
        s.charts = []     # [w, h, rho]
        s.signs = []      # 看板の絵：{w, h（px）, kind, ...}
        s.wires = []      # 電線（折れ線）
        s.lamps = []
        s.group = None
        s.nobake = set()   # v6.18：焼き付けのときに隠す細かい部品（面の番号）。build.py の bake を参照
        s.RHO = {"hi": 10.0, "mid": 4.5, "lo": 2.0, "road": 4.0}
    # ---------- 乱数 ----------
    def rr(s, a, b): return a + s.R.random() * (b - a)
    def ri(s, a, b): return s.R.randint(a, b)
    def pick(s, a): return a[int(s.R.random() * len(a))]
    def chance(s, p): return s.R.random() < p
    # ---------- 面を足す ----------
    def chart(s, w, h, rho):
        s.charts.append([max(w, 0.01), max(h, 0.01), s.RHO[rho] if isinstance(rho, str) else rho]); return len(s.charts) - 1
    def uv0(s, V, n, mat, off):
        sc = SCALE[mat]
        if abs(n[2]) > 0.7: e1, e2 = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
        else:
            e1 = norm((-n[1], n[0], 0.0)); e2 = (0.0, 0.0, 1.0)
        uv = [(dot(v, e1) / sc + off[0], dot(v, e2) / sc + off[1]) for v in V]
        fu = math.floor(min(p[0] for p in uv)); fv = math.floor(min(p[1] for p in uv))
        return [(p[0] - fu, p[1] - fv) for p in uv]
    def face(s, V, mat, tint, age=0.3, chart=None, loc=None, detail=False, off=(0.0, 0.0), uv=None, drip=None):
        if len(V) < 3: return
        n = fnormal(V)
        if uv is None: uv = s.uv0(V, n, mat, off)
        if s.group is not None and chart is None:
            s.group["faces"].append(len(s.faces)); chart = -1; loc = [(0.0, 0.0)] * len(V)
        s.faces.append((V, uv, loc, chart, mat, tint, age, detail, drip))
    def own(s, V, mat, tint, age, rho, off=(0.0, 0.0), uv=None, drip=None):
        """平らな面に自分の chart を作って足す"""
        n = fnormal(V); e1 = norm(sub(V[1], V[0])); e2 = cross(n, e1)
        L = [(dot(sub(v, V[0]), e1), dot(sub(v, V[0]), e2)) for v in V]
        mx = min(p[0] for p in L); my = min(p[1] for p in L); L = [(p[0] - mx, p[1] - my) for p in L]
        c = s.chart(max(p[0] for p in L), max(p[1] for p in L), rho)
        s.face(V, mat, tint, age, c, L, off=off, uv=uv, drip=drip)
        return Parent(c, add(add(V[0], mul(e1, mx)), mul(e2, my)), e1, e2, s.charts[c][0], s.charts[c][1])
    def det(s, par, V, mat, tint, age=0.3, off=(0.0, 0.0), uv=None):
        """細かい部品：後ろの面（par）の明るさを借りる"""
        if par is None: return s.face(V, mat, tint, age, None, None, off=off, uv=uv)
        s.face(V, mat, tint, age, par.chart, [par.loc(v) for v in V], detail=True, off=off, uv=uv)
    # 小物のまとまり：外接する箱の6面に投影する（向き yaw の箱）
    def gbegin(s, yaw=0.0):
        s.group = {"faces": [], "yaw": yaw}
    def gend(s, rho="hi"):
        g = s.group; s.group = None
        if not g["faces"]: return
        c, sn = math.cos(g["yaw"]), math.sin(g["yaw"]); ax = ((c, sn, 0.0), (-sn, c, 0.0), (0.0, 0.0, 1.0))
        pts = [v for i in g["faces"] for v in s.faces[i][0]]
        lo = [min(dot(p, a) for p in pts) for a in ax]; hi = [max(dot(p, a) for p in pts) for a in ax]
        ext = [max(0.02, hi[k] - lo[k]) for k in range(3)]
        charts = {}
        for i in g["faces"]:
            V, uv, loc, ch, mat, tint, age, det, drip = s.faces[i]; n = fnormal(V)
            k = max(range(3), key=lambda j: abs(dot(n, ax[j]))); sgn = 1 if dot(n, ax[k]) >= 0 else -1
            o1, o2 = [j for j in range(3) if j != k]
            key = (k, sgn)
            if key not in charts: charts[key] = s.chart(ext[o1], ext[o2], rho)
            L = [(min(ext[o1], max(0, dot(v, ax[o1]) - lo[o1])), min(ext[o2], max(0, dot(v, ax[o2]) - lo[o2]))) for v in V]
            s.faces[i] = (V, uv, L, charts[key], mat, tint, age, det, drip)
    # ---------- 基本の形 ----------
    def box(s, c, yaw, sx, sy, sz, mat, tint, age=0.3, par=None, bottom=False, top=True, off=(0, 0), skip=()):
        """底の中心 c=(x,y,z)、向き yaw、大きさ sx（横）・sy（奥）・sz（高さ）。par があればその明るさを借りる。group 中なら group へ"""
        cs, sn = math.cos(yaw), math.sin(yaw)
        def P(a, b, h): return (c[0] + cs * a - sn * b, c[1] + sn * a + cs * b, c[2] + h)
        x, y = sx / 2, sy / 2
        F = {"-y": [P(-x, -y, 0), P(x, -y, 0), P(x, -y, sz), P(-x, -y, sz)], "+x": [P(x, -y, 0), P(x, y, 0), P(x, y, sz), P(x, -y, sz)],
             "+y": [P(x, y, 0), P(-x, y, 0), P(-x, y, sz), P(x, y, sz)], "-x": [P(-x, y, 0), P(-x, -y, 0), P(-x, -y, sz), P(-x, y, sz)],
             "+z": [P(-x, -y, sz), P(x, -y, sz), P(x, y, sz), P(-x, y, sz)], "-z": [P(-x, y, 0), P(x, y, 0), P(x, -y, 0), P(-x, -y, 0)]}
        for k, V in F.items():
            if k in skip or (k == "-z" and not bottom) or (k == "+z" and not top): continue
            if par is not None: s.det(par, V, mat, tint, age, off=off)
            else: s.face(V, mat, tint, age, None, None, off=off)
    def cbox(s, c, yaw, sx, sy, sz, ch, mat, tint, age=0.3, bottom=False):
        """角を面取りした箱（自販機・車・室外機など。単純な箱に見せない）"""
        cs, sn = math.cos(yaw), math.sin(yaw)
        def P(a, b, h): return (c[0] + cs * a - sn * b, c[1] + sn * a + cs * b, c[2] + h)
        x, y, z = sx / 2, sy / 2, sz; e = min(ch, x * 0.45, y * 0.45, z * 0.45)
        # 8角形の断面を高さ方向に3段（下の面取り・胴・上の面取り）
        def ring(h, k):
            return [P(-x + e * k, -y, h), P(x - e * k, -y, h), P(x, -y + e * k, h), P(x, y - e * k, h), P(x - e * k, y, h), P(-x + e * k, y, h), P(-x, y - e * k, h), P(-x, -y + e * k, h)]
        rings = [ring(0, 1), ring(e, 1), ring(z - e, 1), ring(z, 1)]
        r0 = [(c[0] + (p[0] - c[0]) * (1 - e / max(x, y)), c[1] + (p[1] - c[1]) * (1 - e / max(x, y)), p[2]) for p in rings[0]]
        r3 = [(c[0] + (p[0] - c[0]) * (1 - e / max(x, y)), c[1] + (p[1] - c[1]) * (1 - e / max(x, y)), p[2]) for p in rings[3]]
        RS = [r0, rings[1], rings[2], r3]
        for j in range(3):
            A, B = RS[j], RS[j + 1]
            for i in range(8):
                s.face([A[i], A[(i + 1) % 8], B[(i + 1) % 8], B[i]], mat, tint, age, None, None)
        s.face(r3, mat, tint, age, None, None)
        if bottom: s.face(r0[::-1], mat, tint, age, None, None)
    def cyl(s, a, b, r, n, mat, tint, age=0.3, par=None, caps=True, r2=None, rho="hi", own=True):
        """a→b の円柱（r2 で先細り）。own なら側面を1枚の chart に展開する"""
        d = sub(b, a); L = math.sqrt(dot(d, d)) or 1e-6; w = mul(d, 1 / L)
        t = norm(cross(w, (0, 0, 1) if abs(w[2]) < 0.9 else (1, 0, 0))); q = cross(w, t); r2 = r if r2 is None else r2
        ring = lambda c0, rad: [add(c0, add(mul(t, math.cos(2 * math.pi * i / n) * rad), mul(q, math.sin(2 * math.pi * i / n) * rad))) for i in range(n)]
        A, B = ring(a, r), ring(b, r2)
        circ = 2 * math.pi * max(r, r2)
        ch = s.chart(circ, L, rho) if (own and par is None and s.group is None) else None
        for i in range(n):
            V = [A[i], A[(i + 1) % n], B[(i + 1) % n], B[i]]
            if par is not None: s.det(par, V, mat, tint, age)
            elif ch is not None: s.face(V, mat, tint, age, ch, [(circ * i / n, 0), (circ * (i + 1) / n, 0), (circ * (i + 1) / n, L), (circ * i / n, L)], off=(i / n * circ / SCALE[mat], 0))
            else: s.face(V, mat, tint, age, None, None)
        if caps:
            for V in (B, A[::-1]):
                if par is not None: s.det(par, V, mat, tint, age)
                elif ch is not None: s.face(V, mat, tint, age, ch, [(0, 0)] * n)
                else: s.face(V, mat, tint, age, None, None)
    def beam(s, a, b, w, mat, tint, age=0.3, par=None):
        """a→b の角材（幅 w の正方形断面）"""
        d = sub(b, a); L = math.sqrt(dot(d, d)) or 1e-6; f = mul(d, 1 / L)
        t = norm(cross(f, (0, 0, 1) if abs(f[2]) < 0.9 else (1, 0, 0))); q = cross(f, t); h = w / 2
        C = [add(mul(t, h), mul(q, h)), add(mul(t, -h), mul(q, h)), add(mul(t, -h), mul(q, -h)), add(mul(t, h), mul(q, -h))]
        for i in range(4):
            V = [add(a, C[i]), add(a, C[(i + 1) % 4]), add(b, C[(i + 1) % 4]), add(b, C[i])]
            if par is not None: s.det(par, V, mat, tint, age)
            else: s.face(V, mat, tint, age, None, None)
    def sign(s, wpx, hpx, kind, **kw):
        s.signs.append(dict(w=wpx, h=hpx, kind=kind, **kw)); return len(s.signs) - 1
    def signquad(s, sid, V, age=0.15, par=None, facing=None):
        """看板の絵を貼る板（uv は後で看板のアトラスの位置に置き換える。ここでは 0〜1）
        v6.18：絵は面の表（頂点が反時計回りに見える側）からだけ正しく読める。facing（見る人の側への向き）と表が逆なら、
        左右の頂点を入れ替えて表を facing に向ける（v6.16 は壁の向きによって看板の約4割が裏向き＝鏡文字だった）。
        facing を省くと、par（壁など）の外向き（e1×e2）を使う"""
        if facing is None and par is not None and par.e1 is not None and par.e2 is not None: facing = cross(par.e1, par.e2)
        if facing is not None and dot(fnormal(V), facing) < 0: V = [V[1], V[0], V[3], V[2]]
        uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
        tint = (1.0, 1.0, 1.0)
        if par is not None: s.faces.append((V, uv, [par.loc(v) for v in V], par.chart, MI["sign"], tint, age, True, ("sign", sid)))
        elif s.group is not None:
            s.group["faces"].append(len(s.faces)); s.faces.append((V, uv, [(0, 0)] * 4, -1, MI["sign"], tint, age, False, ("sign", sid)))
        else:
            p = s.own(V, MI["sign"], tint, age, "hi", uv=uv); f = s.faces[-1]; s.faces[-1] = f[:8] + (("sign", sid),)

    # ---------- 壁（穴＝開口つき） ----------
    def wall(s, A, B, N, z0, z1, mat, tint, age, rho, openings=(), off=None, drip_under=True):
        """地面の2点 A→B、外向きの法線 N（2D）、高さ z0〜z1 の壁。openings：[{s0,s1,z0,z1,d（見込み）,fill(W, op, par)}]（s は A からの距離）
        返り値：Parent（この壁の chart。細かい部品の明るさに使う）と座標関数 W(s, z, t)（t は外向き）"""
        ux, uy = B[0] - A[0], B[1] - A[1]; L = math.hypot(ux, uy)
        if L < 0.05 or z1 - z0 < 0.05: return None, None
        ux, uy = ux / L, uy / L
        flip = (uy * N[0] - ux * N[1]) < 0   # 外向きが進む向きの右側になるように並べ替える
        if flip:
            A, B = B, A; ux, uy = -ux, -uy
            openings = [dict(o, s0=L - o["s1"], s1=L - o["s0"], flipped=True) for o in openings]
        n3 = (N[0], N[1], 0.0)
        W = lambda sv, z, t=0.0: (A[0] + ux * sv + N[0] * t, A[1] + uy * sv + N[1] * t, z)
        c = s.chart(L, z1 - z0, rho)
        par = Parent(c, (A[0], A[1], z0), (ux, uy, 0.0), (0.0, 0.0, 1.0), L, z1 - z0)
        if off is None: off = (s.R.random(), s.R.random())
        ops = [o for o in openings if o["s1"] > o["s0"] + 0.05 and o["z1"] > o["z0"] + 0.05 and o["s0"] >= -1e-6 and o["s1"] <= L + 1e-6 and o["z0"] >= z0 - 1e-6 and o["z1"] <= z1 + 1e-6]
        ss = sorted(set([0.0, L] + [o["s0"] for o in ops] + [o["s1"] for o in ops])); zz = sorted(set([z0, z1] + [o["z0"] for o in ops] + [o["z1"] for o in ops]))
        def inside(sm, zm): return any(o["s0"] < sm < o["s1"] and o["z0"] < zm < o["z1"] for o in ops)
        def under(sm, zm):   # 開口の真下のセル（雨だれ）
            for o in ops:
                if o["s0"] < sm < o["s1"] and zm < o["z0"] and o.get("drip", True): return o
            return None
        for j in range(len(zz) - 1):
            za, zb = zz[j], zz[j + 1]; i = 0
            while i < len(ss) - 1:
                sm = (ss[i] + ss[i + 1]) / 2; zm = (za + zb) / 2
                if inside(sm, zm): i += 1; continue
                o = under(sm, zm) if drip_under else None
                k = i + 1
                if o is None:
                    while k < len(ss) - 1 and not inside((ss[k] + ss[k + 1]) / 2, zm) and (not drip_under or under((ss[k] + ss[k + 1]) / 2, zm) is None): k += 1
                sa, sb = ss[i], ss[k]
                V = [W(sa, za), W(sb, za), W(sb, zb), W(sa, zb)]
                drip = None
                if o is not None:
                    # 開口の下端から 2.5m で消える
                    dt = lambda z: max(0.0, 1 - (o["z0"] - z) / 2.5)
                    drip = [dt(za), dt(za), dt(zb), dt(zb)]
                s.face(V, mat, tint, age, c, [(sa, za - z0), (sb, za - z0), (sb, zb - z0), (sa, zb - z0)], off=off, drip=drip)
                i = k
        for o in ops: s.opening(W, o, par, z0, mat, tint, age, off)
        return par, W
    def opening(s, W, o, par, z0, wmat, wtint, age, off):
        """開口の見込み（4つの側面）と、奥の面（ガラス・戸など。o['fill'] が作る）"""
        d = o.get("d", 0.15); s0, s1, za, zb = o["s0"], o["s1"], o["z0"], o["z1"]
        m = min(d, 0.25 * (s1 - s0), 0.25 * (zb - za))   # chart の中で見込みに割く幅
        L = lambda sv, z: (sv, z - z0)
        rmat = o.get("rmat", wmat); rtint = o.get("rtint", wtint)
        corners = [(s0, za), (s1, za), (s1, zb), (s0, zb)]; inner = [(s0 + m, za + m), (s1 - m, za + m), (s1 - m, zb - m), (s0 + m, zb - m)]
        for i in range(4):
            a, b = corners[i], corners[(i + 1) % 4]; ia, ib = inner[i], inner[(i + 1) % 4]
            V = [W(b[0], b[1], 0), W(a[0], a[1], 0), W(a[0], a[1], -d), W(b[0], b[1], -d)]; Lc = [L(*b), L(*a), L(*ia), L(*ib)]
            # v6.18：見込みの面は開口の中心へ向ける（外向きだと焼き付けで光を受けず黒くなる。奥行き 3m の店の中で目立った）
            cen = W((s0 + s1) / 2, (za + zb) / 2, -d / 2); fc = mul(add(add(V[0], V[1]), add(V[2], V[3])), 0.25)
            if dot(fnormal(V), sub(cen, fc)) < 0: V = V[::-1]; Lc = Lc[::-1]
            s.face(V, rmat, rtint, age, par.chart, Lc, off=off)
        # 奥の面：chart の中では内側の長方形に対応させる
        fill = o.get("fill")
        ipar = Parent(par.chart, None, None, None, 0, 0)
        sx = (s1 - s0 - 2 * m) / max(1e-6, s1 - s0); sz = (zb - za - 2 * m) / max(1e-6, zb - za)
        def iloc(v):
            # v（世界）→ 壁の (s, z) → 内側の長方形へ縮める
            dv = sub(v, par.O); sv = dot(dv, par.e1); zv = dot(dv, par.e2) + 0
            sv = min(s1, max(s0, sv)); zv = min(zb - z0, max(za - z0, zv))
            return (s0 + m + (sv - s0) * sx, za - z0 + m + (zv - (za - z0)) * sz)
        ipar.loc = iloc
        o["wpar"] = par
        if fill: fill(s, W, o, ipar, d)
        else: s.face([W(s0, za, -d), W(s1, za, -d), W(s1, zb, -d), W(s0, zb, -d)], MI["glass"], (0.05, 0.05, 0.06), 0.2, ipar.chart, [iloc(v) for v in [W(s0, za, -d), W(s1, za, -d), W(s1, zb, -d), W(s0, zb, -d)]], detail=False)
    # 奥の面を chart の内側に貼る（詳細ではなく本体として焼く）
    def back(s, ipar, V, mat, tint=(1,1,1), age=0.2, uv=None, sign=None):
        L = [ipar.loc(v) for v in V]
        if sign is not None: s.faces.append((V, [(0, 0), (1, 0), (1, 1), (0, 1)], L, ipar.chart, MI["sign"], (1, 1, 1), age, False, ("sign", sign)))
        else: s.face(V, mat, tint, age, ipar.chart, L, uv=uv)

def generate(seed=1234):
    from machiya import build_all
    C = City(seed)
    lay = build_layout(seed)
    build_all(C, lay)
    return C, lay

if __name__ == "__main__":
    import time, collections
    t = time.time(); C, lay = generate()
    print("faces", len(C.faces), "charts", len(C.charts), "signs", len(C.signs), "wires", len(C.wires), "%.1fs" % (time.time() - t))
    area = collections.Counter()
    for w, h, rho in C.charts: area[rho] += w * h
    print({k: round(v) for k, v in area.items()}, "px", round(sum(w * h * rho * rho for w, h, rho in C.charts) / 1e6, 2), "M")
    print(collections.Counter(MATS[f[4]][0] for f in C.faces))
