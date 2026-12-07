"""v6.16 試作（?map=fict3d）：道と小物（路面・補修跡・マンホール・白線のかすれ・側溝・縁石・電柱と電線・街灯・ガードレール・信号・標識・カーブミラー・自販機・自転車・植木鉢・ゴミ置き場）
配置は game/fict.js と同じ考え方（表通りは無電柱、細い通り・中通り・路地に電柱）
"""
import math
from citygen import MI, add, sub, mul, norm, cross, dot, Parent
from layout import MAIN, MID, BLM, BLD, NA, NB, ALLEY, AHW
from buildings import wall_frame, bar
from machiya import bike, car, scooter

class Ground:
    """路面の区画（20m ごとの chart）。点から下の区画を探して、白線などの明るさに使う"""
    def __init__(s): s.rects = []
    def add(s, x0, y0, x1, y1, par, z): s.rects.append((x0, y0, x1, y1, par, z))
    def at(s, x, y):
        best = None
        for r in s.rects:
            if r[0] - 1e-6 <= x <= r[2] + 1e-6 and r[1] - 1e-6 <= y <= r[3] + 1e-6:
                if best is None or r[5] > best[5]: best = r
        return best

def rect(C, G, x0, y0, x1, y1, z, mat, tint, age, rho, step=20.0):
    """軸に沿った長方形の路面を step ごとの chart に分けて敷く"""
    nx = max(1, math.ceil((x1 - x0) / step)); ny = max(1, math.ceil((y1 - y0) / step))
    for i in range(nx):
        for j in range(ny):
            a, b = x0 + (x1 - x0) * i / nx, x0 + (x1 - x0) * (i + 1) / nx; c, d = y0 + (y1 - y0) * j / ny, y0 + (y1 - y0) * (j + 1) / ny
            par = C.own([(a, c, z), (b, c, z), (b, d, z), (a, d, z)], mat, tint, age, rho)
            G.add(a, c, b, d, par, z)

def decal(C, G, pts, z, mat, tint, age=0.6):
    """路面に貼る印（白線・補修跡・側溝のふた）。下の路面の明るさを借りる"""
    cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
    r = G.at(cx, cy); par = r[4] if r else None; base = r[5] if r else 0.0
    V = [(p[0], p[1], base + z) for p in pts]
    if par is None: C.face(V, mat, tint, age, None, None)
    else: C.det(par, V, mat, tint, age)

def line(C, G, a, b, w, z, tint=(0.9, 0.9, 0.87), mat=None, seg=8.0, age=0.8):
    dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy) or 1; nx, ny = -dy / L * w / 2, dx / L * w / 2
    n = max(1, math.ceil(L / seg))
    for k in range(n):
        p = (a[0] + dx * k / n, a[1] + dy * k / n); q = (a[0] + dx * (k + 1) / n, a[1] + dy * (k + 1) / n)
        # かすれ：区切りごとに白さを変える
        t = tuple(v * (0.82 + 0.18 * C.R.random()) for v in tint)
        decal(C, G, [(p[0] + nx, p[1] + ny), (p[0] - nx, p[1] - ny), (q[0] - nx, q[1] - ny), (q[0] + nx, q[1] + ny)][::-1], z, MI["mortar"] if mat is None else mat, t, age)

def dashed(C, G, a, b, w, on, off, z):
    dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy); ux, uy = dx / L, dy / L; s = 0.0
    while s < L:
        e = min(L, s + on); line(C, G, (a[0] + ux * s, a[1] + uy * s), (a[0] + ux * e, a[1] + uy * e), w, z); s += on + off

def disc(C, G, x, y, r, z, n=14, tint=(0.25, 0.25, 0.25), mat=None):
    pts = [(x + r * math.cos(2 * math.pi * k / n), y + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    decal(C, G, pts, z, MI["metal"] if mat is None else mat, tint, 0.8)

def curb(C, a, b, N, h=0.15, rho="hi"):
    """縁石（車道側の立ち上がり＋上面の帯）"""
    ux, uy = b[0] - a[0], b[1] - a[1]; L = math.hypot(ux, uy); ux, uy = ux / L, uy / L
    C.wall(a, b, N, 0.0, h, MI["conc"], (0.78, 0.78, 0.76), 0.8, rho)
    w = 0.15; ia = (a[0] - N[0] * w, a[1] - N[1] * w); ib = (b[0] - N[0] * w, b[1] - N[1] * w)
    V = [(a[0], a[1], h), (b[0], b[1], h), (ib[0], ib[1], h + 0.003), (ia[0], ia[1], h + 0.003)]
    if (V[1][0] - V[0][0]) * (V[2][1] - V[0][1]) - (V[1][1] - V[0][1]) * (V[2][0] - V[0][0]) < 0: V = V[::-1]
    C.own(V, MI["conc"], (0.85, 0.85, 0.83), 0.7, rho)

# ---------- 電柱と電線 ----------
POLES = []
def pole(C, x, y, across, lamp=None, ad=None):
    """コンクリートの電柱：先細り、足場ボルト、黄黒の巻き、腕木、碍子、変圧器、街灯、電柱広告"""
    ang = math.atan2(across[1], across[0]); M = MI["metal"]
    C.gbegin(ang)
    C.cyl((x, y, 0.0), (x, y, 12.0), 0.19, 12, MI["conc"], (0.72, 0.71, 0.68), 0.8, r2=0.13)
    C.cyl((x, y, 12.0), (x, y, 12.08), 0.135, 12, MI["conc"], (0.6, 0.6, 0.58), 0.8)
    for k in range(6):
        C.cyl((x, y, 0.25 + k * 0.3), (x, y, 0.55 + k * 0.3), 0.198, 12, MI["metal"], (0.88, 0.7, 0.12) if k % 2 == 0 else (0.08, 0.08, 0.08), 0.6, caps=False)
    for k in range(10):   # 足場ボルト
        z = 2.6 + k * 0.45; s = 1 if k % 2 else -1; t = (-across[1] * s, across[0] * s, 0)
        C.beam((x, y, z), (x + t[0] * 0.32, y + t[1] * 0.32, z), 0.025, M, (0.4, 0.4, 0.4))
    for z in (10.6, 11.4):
        C.box((x, y, z), ang, 1.9, 0.09, 0.09, M, (0.45, 0.46, 0.45), 0.6)
        for s in (-0.8, -0.3, 0.3, 0.8):
            px, py = x + across[0] * s, y + across[1] * s
            C.cyl((px, py, z + 0.09), (px, py, z + 0.3), 0.055, 6, MI["stile"], (0.95, 0.95, 0.93), own=False)
    if C.chance(0.4):   # 変圧器（柱上トランス）
        tx, ty = x - across[1] * 0.5, y + across[0] * 0.5
        C.cyl((tx, ty, 8.3), (tx, ty, 9.5), 0.33, 12, M, (0.6, 0.62, 0.62), 0.6)
        C.box((tx, ty, 9.5), ang, 0.3, 0.3, 0.12, M, (0.4, 0.4, 0.4))
        C.beam((x, y, 8.4), (tx, ty, 8.4), 0.06, M, (0.45, 0.45, 0.45)); C.beam((x, y, 9.3), (tx, ty, 9.3), 0.06, M, (0.45, 0.45, 0.45))
    C.box((x + across[0] * 0.2, y + across[1] * 0.2, 2.3), ang, 0.02, 0.22, 0.42, M, (0.95, 0.95, 0.95))   # 番号札
    sid_ad = None
    if ad:
        C.box((x - across[1] * 0.2, y + across[0] * 0.2, 1.9), ang + math.pi / 2, 0.04, 0.34, 1.25, M, (0.95, 0.85, 0.2))
    if lamp:
        lx, ly = x + lamp[0] * 1.2, y + lamp[1] * 1.2
        C.beam((x, y, 6.4), (lx, ly, 6.2), 0.05, M, (0.55, 0.55, 0.55)); C.box((lx, ly, 6.05), ang, 0.42, 0.2, 0.12, M, (0.75, 0.75, 0.73))
    C.gend("hi")
    if ad:
        sid = C.sign(64, 224, "polead", text=ad)
        t = (-across[1], across[0]); c = (x - across[1] * 0.2 + t[0] * 0.021, y + across[0] * 0.2 + t[1] * 0.021)
        # 板の表（across の向き）
        n = across; r = (-n[1], n[0])
        V = [(c[0] - r[0] * 0.16 + n[0] * 0.021, c[1] - r[1] * 0.16 + n[1] * 0.021, 1.92), (c[0] + r[0] * 0.16 + n[0] * 0.021, c[1] + r[1] * 0.16 + n[1] * 0.021, 1.92),
             (c[0] + r[0] * 0.16 + n[0] * 0.021, c[1] + r[1] * 0.16 + n[1] * 0.021, 3.13), (c[0] - r[0] * 0.16 + n[0] * 0.021, c[1] - r[1] * 0.16 + n[1] * 0.021, 3.13)]
        C.signquad(sid, V, facing=(n[0], n[1], 0.0))
    POLES.append(dict(x=x, y=y, across=across))

def catenary(C, a, b, sag, n=14):
    pts = []
    for i in range(n + 1):
        t = i / n; pts.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t - sag * 4 * t * (1 - t)))
    C.wires.append(pts)

def wire_span(C, p, q):
    for z, off in ((11.55, -0.8), (11.55, 0.8), (11.55, 0.3), (10.75, -0.3), (10.75, 0.3), (8.6, 0.1), (7.6, -0.1), (7.2, 0.15)):
        a = (p["x"] + p["across"][0] * off, p["y"] + p["across"][1] * off, z); b = (q["x"] + q["across"][0] * off, q["y"] + q["across"][1] * off, z)
        catenary(C, a, b, C.rr(0.25, 0.7) * math.hypot(a[0] - b[0], a[1] - b[1]) / 25)

def pole_row(C, pts):
    prev = None
    for pp in pts:
        pole(C, *pp); cur = POLES[-1]
        if prev and math.hypot(prev["x"] - cur["x"], prev["y"] - cur["y"]) < 45: wire_span(C, prev, cur)
        prev = cur

def street_lamp(C, x, y, toward, h=9.0):
    ang = math.atan2(toward[1], toward[0]); M = MI["metal"]; col = (0.42, 0.44, 0.46)
    C.gbegin(ang)
    C.cyl((x, y, 0.0), (x, y, h), 0.11, 10, M, col, 0.5, r2=0.07)
    C.cyl((x, y, 0.0), (x, y, 0.5), 0.15, 10, M, col, 0.6)
    pts = [(x + toward[0] * 1.8 * t, y + toward[1] * 1.8 * t, h - 0.6 + 0.6 * math.sin(t * math.pi / 2)) for t in (0, 0.33, 0.66, 1.0)]
    for a, b in zip(pts, pts[1:]): C.beam(a, b, 0.07, M, col)
    hx, hy = x + toward[0] * 1.95, y + toward[1] * 1.95
    C.cbox((hx, hy, h - 0.12), ang, 0.65, 0.28, 0.14, 0.03, M, (0.35, 0.37, 0.38))
    C.gend("hi")

def guard_seg(C, x, y0, y1):
    """横断防止柵（白いパイプ）"""
    C.gbegin(math.pi / 2); M = MI["metal"]; col = (0.88, 0.88, 0.86)
    y = y0
    while y <= y1 + 1e-6:
        C.cyl((x, y, 0.15), (x, y, 0.95), 0.03, 6, M, col, 0.6, own=False); y += 2.0
    for z in (0.5, 0.92): C.cyl((x, y0, z), (x, y1, z), 0.03, 6, M, col, 0.6, own=False, caps=False)
    C.gend("hi")

def signal_head(C, c, facing, z, ped=False, lit=0):
    """車の信号（3灯、ひさしつき）。c＝中心、facing＝光の向き（2D）"""
    ang = math.atan2(facing[1], facing[0]) - math.pi / 2; M = MI["metal"]
    C.box((c[0], c[1], z - 0.22), ang, 1.25, 0.25, 0.44, M, (0.3, 0.32, 0.32), 0.5, bottom=True)
    r = (-facing[1], facing[0])
    for k, col in enumerate(((0.1, 0.55, 0.45), (0.6, 0.45, 0.1), (0.55, 0.08, 0.06))):
        d = (k - 1) * 0.4; p = (c[0] + r[0] * d + facing[0] * 0.13, c[1] + r[1] * d + facing[1] * 0.13)
        C.cyl((p[0], p[1], z), (p[0] + facing[0] * 0.01, p[1] + facing[1] * 0.01, z), 0.15, 12, MI["glass"], col if k == lit else tuple(v * 0.3 for v in col), 0.2, own=False)
        # ひさし（上半分の筒）
        n = 6
        for i in range(n):
            a0, a1 = math.pi * i / n, math.pi * (i + 1) / n
            q0 = (p[0] + r[0] * math.cos(a0) * 0.17, p[1] + r[1] * math.cos(a0) * 0.17, z + math.sin(a0) * 0.17)
            q1 = (p[0] + r[0] * math.cos(a1) * 0.17, p[1] + r[1] * math.cos(a1) * 0.17, z + math.sin(a1) * 0.17)
            e = (facing[0] * 0.2, facing[1] * 0.2, -0.03)
            C.face([q1, q0, add(q0, e), add(q1, e)], M, (0.28, 0.3, 0.3), 0.5, None, None)

def signals(C):
    for sx in (1, -1):
        for sy in (1, -1):
            px, py = sx * (MAIN["hw"] + 0.6), sy * (MID["hw"] + 0.6); M = MI["metal"]; col = (0.55, 0.57, 0.58)
            C.gbegin(0.0)
            C.cyl((px, py, 0.0), (px, py, 6.4), 0.12, 10, M, col, 0.6, r2=0.09)
            # 車の信号の腕（表通りの車へ）
            arm = (px - sx * 5.5, py); C.beam((px, py, 5.7), (arm[0], arm[1], 5.7), 0.09, M, col)
            C.beam((px, py, 5.1), (px - sx * 2.0, py, 5.7), 0.05, M, col)
            signal_head(C, (arm[0], arm[1] - sy * 0.15), (0, -sy), 5.35, lit=0)
            arm2 = (px, py - sy * 4.0); C.beam((px, py, 5.0), (arm2[0], arm2[1], 5.0), 0.08, M, col)
            signal_head(C, (arm2[0] - sx * 0.15, arm2[1]), (-sx, 0), 4.7, lit=2)
            # 歩行者の信号と押しボタンの箱
            for N3, on in (((0, -sy), 0), ((-sx, 0), 1)):
                bx, by = px + N3[0] * 0.22, py + N3[1] * 0.22
                C.box((bx, by, 2.25), math.atan2(N3[1], N3[0]) + math.pi / 2, 0.36, 0.24, 0.78, M, (0.3, 0.32, 0.32), 0.5, bottom=True)
            C.box((px - sx * 0.14, py, 1.1), 0.0, 0.14, 0.12, 0.3, M, (0.9, 0.82, 0.2), 0.5)
            C.gend("hi")
            for N3, on in (((0, -sy), 0), ((-sx, 0), 1)):
                bx, by = px + N3[0] * 0.22, py + N3[1] * 0.22; r = (-N3[1], N3[0]); f = 0.125
                for k, zz in enumerate((2.62, 2.27)):
                    sid = C.sign(64, 64, "ped", red=(k == 0), on=(k == 0) == bool(on))
                    c0 = (bx + N3[0] * f, by + N3[1] * f)
                    V = [(c0[0] + r[0] * 0.14, c0[1] + r[1] * 0.14, zz - 0.15), (c0[0] - r[0] * 0.14, c0[1] - r[1] * 0.14, zz - 0.15), (c0[0] - r[0] * 0.14, c0[1] - r[1] * 0.14, zz + 0.15), (c0[0] + r[0] * 0.14, c0[1] + r[1] * 0.14, zz + 0.15)]
                    C.signquad(sid, V, facing=(N3[0], N3[1], 0.0))
            # 通り名の標識（架空。青地に白）
            nm = "白鷺通" if sy > 0 else "朧辻通"
            sid = C.sign(320, 96, "street", text=nm, sub="Shirasagi-dori" if sy > 0 else "Oborotsuji-dori")
            C.gbegin(0.0); C.box((px, py, 3.25), math.pi / 2, 1.7, 0.05, 0.48, M, (0.25, 0.4, 0.7), 0.4, bottom=True, skip=("-y", "+y")); C.gend("hi")   # v6.18：表裏は文字の面だけ（1mm の重なりで文字がつぶれていた）
            for s in (1, -1):
                xx = px + s * 0.025
                V = [(xx, py - 0.82 * s, 3.27), (xx, py + 0.82 * s, 3.27), (xx, py + 0.82 * s, 3.71), (xx, py - 0.82 * s, 3.71)]
                C.signquad(sid, V, facing=(float(s), 0.0, 0.0))

def mirror(C, x, y, N):
    M = MI["metal"]; ang = math.atan2(N[1], N[0])
    C.gbegin(ang)
    C.cyl((x, y, 0.0), (x, y, 3.0), 0.04, 8, M, (0.9, 0.45, 0.12), 0.6)
    c = (x + N[0] * 0.12, y + N[1] * 0.12, 3.05)
    C.cyl(c, (c[0] + N[0] * 0.08, c[1] + N[1] * 0.08, c[2] - 0.01), 0.42, 20, M, (0.9, 0.45, 0.12), 0.6, own=False)
    C.cyl((c[0] + N[0] * 0.08, c[1] + N[1] * 0.08, c[2] - 0.01), (c[0] + N[0] * 0.085, c[1] + N[1] * 0.085, c[2] - 0.011), 0.37, 20, MI["glass"], (0.55, 0.58, 0.6), 0.2, own=False)
    C.gend("hi")

def stop_sign(C, x, y, N):
    M = MI["metal"]
    C.gbegin(math.atan2(N[1], N[0]))
    C.cyl((x, y, 0.0), (x, y, 2.9), 0.035, 8, M, (0.65, 0.65, 0.65), 0.6)
    r = (-N[1], N[0]); c = (x + N[0] * 0.05, y + N[1] * 0.05)
    tri = [(c[0] - r[0] * 0.42, c[1] - r[1] * 0.42, 2.95), (c[0] + r[0] * 0.42, c[1] + r[1] * 0.42, 2.95), (c[0], c[1], 2.22)]
    C.face(tri if (tri[1][0] - tri[0][0]) * N[1] - (tri[1][1] - tri[0][1]) * N[0] < 0 else tri[::-1], M, (0.75, 0.1, 0.1), 0.5, None, None)
    C.face(tri if (tri[1][0] - tri[0][0]) * N[1] - (tri[1][1] - tri[0][1]) * N[0] > 0 else tri[::-1], M, (0.6, 0.6, 0.6), 0.5, None, None)
    C.gend("hi")
    sid = C.sign(128, 76, "stop")
    e = (N[0] * 0.006, N[1] * 0.006, 0)
    V = [add((c[0] - r[0] * 0.22, c[1] - r[1] * 0.22, 2.62), e), add((c[0] + r[0] * 0.22, c[1] + r[1] * 0.22, 2.62), e), add((c[0] + r[0] * 0.22, c[1] + r[1] * 0.22, 2.88), e), add((c[0] - r[0] * 0.22, c[1] - r[1] * 0.22, 2.88), e)]
    if (V[1][0] - V[0][0]) * N[1] - (V[1][1] - V[0][1]) * N[0] > 0: V = [V[1], V[0], V[3], V[2]]
    C.signquad(sid, V, facing=(N[0], N[1], 0.0))

def vending(C, p, N):
    M = MI["metal"]; ang = math.atan2(N[1], N[0]) - math.pi / 2
    body = C.pick([(0.92, 0.92, 0.9), (0.75, 0.1, 0.1), (0.15, 0.3, 0.6), (0.2, 0.2, 0.2)])
    C.gbegin(ang)
    C.cbox((p[0], p[1], 0.05), ang, 1.0, 0.72, 1.83, 0.03, M, body, 0.4)
    C.box((p[0], p[1], 0.0), ang, 1.04, 0.76, 0.06, MI["conc"], (0.6, 0.6, 0.58), 0.6)
    C.gend("hi")
    sid = C.sign(128, 240, "vending", body=body)
    r = (-N[1], N[0]); f = 0.362
    c = (p[0] + N[0] * f, p[1] + N[1] * f)
    V = [(c[0] - r[0] * 0.46, c[1] - r[1] * 0.46, 0.12), (c[0] + r[0] * 0.46, c[1] + r[1] * 0.46, 0.12), (c[0] + r[0] * 0.46, c[1] + r[1] * 0.46, 1.84), (c[0] - r[0] * 0.46, c[1] - r[1] * 0.46, 1.84)]
    V = [V[1], V[0], V[3], V[2]] if (N[0] * (V[1][1] - V[0][1]) - N[1] * (V[1][0] - V[0][0])) > 0 else V
    C.signquad(sid, V, facing=(N[0], N[1], 0.0))
    # 横の空き缶入れ
    q = (p[0] + r[0] * 0.75 + N[0] * 0.1, p[1] + r[1] * 0.75 + N[1] * 0.1)
    C.gbegin(ang); C.cyl((q[0], q[1], 0.0), (q[0], q[1], 0.75), 0.2, 10, M, (0.85, 0.85, 0.82), 0.6, own=False); C.gend("hi")

def pots(C, x, y, along, n=3):
    for k in range(n):
        px, py = x + along[0] * k * C.rr(0.35, 0.55), y + along[1] * k * C.rr(0.35, 0.55)
        r = C.rr(0.13, 0.24); h = r * C.rr(1.2, 1.7)
        C.gbegin(0.0)
        C.cyl((px, py, 0.0), (px, py, h), r * 0.8, 10, MI["conc"], C.pick([(0.55, 0.3, 0.2), (0.3, 0.3, 0.3), (0.6, 0.55, 0.48), (0.25, 0.35, 0.45)]), 0.7, r2=r, own=False)
        # 葉（細長い葉を放射状に。根元から外へ弧を描いて垂れる）
        nl = C.ri(9, 18); g0 = C.pick([(0.16, 0.28, 0.1), (0.22, 0.34, 0.12), (0.12, 0.22, 0.08), (0.26, 0.32, 0.14)])
        for j in range(nl):
            a = C.rr(0, 2 * math.pi); ln = C.rr(0.25, 0.6) * (r / 0.2); w = C.rr(0.03, 0.07); up = C.rr(0.6, 1.3); g = tuple(v * C.rr(0.75, 1.2) for v in g0)
            d = (math.cos(a), math.sin(a)); sd = (-d[1] * w / 2, d[0] * w / 2)
            pts = [(px + d[0] * ln * t * 0.9, py + d[1] * ln * t * 0.9, h + ln * up * (t - t * t * 0.9)) for t in (0.0, 0.35, 0.7, 1.0)]
            for q in range(3):
                k0 = 1.0 - q / 3 * 0.6; k1 = 1.0 - (q + 1) / 3 * 0.6 if q < 2 else 0.0
                A, B = pts[q], pts[q + 1]
                V = [(A[0] - sd[0] * k0, A[1] - sd[1] * k0, A[2]), (A[0] + sd[0] * k0, A[1] + sd[1] * k0, A[2]), (B[0] + sd[0] * k1, B[1] + sd[1] * k1, B[2]), (B[0] - sd[0] * k1, B[1] - sd[1] * k1, B[2])]
                C.face(V, MI["mortar"], g, 0.4, None, None); C.face(V[::-1], MI["mortar"], tuple(v * 0.7 for v in g), 0.4, None, None)
        C.gend("hi")

def trash(C, x, y, a):
    C.gbegin(a)
    C.box((x, y, 0.0), a, 1.4, 0.85, 0.7, MI["metal"], (0.12, 0.3, 0.55), 0.6, top=False)
    for k in range(6):
        cx, cy = x + C.rr(-0.5, 0.5), y + C.rr(-0.28, 0.28); s = C.rr(0.2, 0.3)
        C.cbox((cx, cy, 0.0), C.rr(0, 3), s * 1.4, s * 1.2, s * 1.5, s * 0.4, MI["mortar"], C.pick([(0.88, 0.9, 0.88), (0.8, 0.85, 0.9), (0.9, 0.88, 0.75)]), 0.3)
    C.gend("hi")

def _inside(poly, x, y):
    c = False; n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]): c = not c
    return c

def gap_walls(C, lay, pts, hw, h=1.6, avoid=None):
    """道に面した空き地の前に、ブロック塀（笠木つき）を立てる。建物の表があるところには立てない"""
    lots = lay["lots"]
    for i in range(len(pts) - 1):
        (x1, y1), (x2, y2) = pts[i], pts[i + 1]; L = math.hypot(x2 - x1, y2 - y1); ux, uy = (x2 - x1) / L, (y2 - y1) / L
        for sd in (1, -1):
            nx, ny = -uy * sd, ux * sd; off = hw + 0.12; n = max(1, int(L / 1.0)); run = None
            def flush(run, end):
                if run is None: return
                a = (x1 + ux * run + nx * off, y1 + uy * run + ny * off); b = (x1 + ux * end + nx * off, y1 + uy * end + ny * off)
                p, W = C.wall(a, b, (-nx, -ny), 0.0, h, MI["conc"], (0.72, 0.71, 0.68), 1.0, "hi")
                C.wall(b, a, (nx, ny), 0.0, h, MI["conc"], (0.7, 0.7, 0.68), 1.0, "lo")
                if p is not None:
                    a2 = (a[0] + nx * 0.12, a[1] + ny * 0.12); b2 = (b[0] + nx * 0.12, b[1] + ny * 0.12)
                    V = [(a[0], a[1], h), (b[0], b[1], h), (b2[0], b2[1], h), (a2[0], a2[1], h)]
                    if (V[1][0] - V[0][0]) * (V[2][1] - V[0][1]) - (V[1][1] - V[0][1]) * (V[2][0] - V[0][0]) < 0: V = V[::-1]
                    C.own(V, MI["conc"], (0.6, 0.6, 0.58), 0.9, "lo")
            for k in range(n):
                t = (k + 0.5) * L / n; px, py = x1 + ux * t + nx * (off + 0.5), y1 + uy * t + ny * (off + 0.5)
                free = not any(_inside(l["poly"], px, py) for l in lots) and not any(_inside(l["poly"], x1 + ux * t + nx * (off + 2.0), y1 + uy * t + ny * (off + 2.0)) for l in lots if l["type"] != "filler")
                # v6.25：横から入ってくる道の入口（道の帯の中）には立てない
                if free and avoid is not None and (avoid(x1 + ux * t + nx * off, y1 + uy * t + ny * off) or avoid(px, py)): free = False
                if free and run is None: run = k * L / n
                if not free and run is not None: flush(run, k * L / n); run = None
            flush(run, L)

def streets(C, lay):
    gap_walls(C, lay, ALLEY, AHW)
    gap_walls(C, lay, [(BLM, NA["y"]), (NA["x1"], NA["y"])], NA["hw"])
    gap_walls(C, lay, [(NB["x"], -BLD), (NB["x"], NB["y1"])], NB["hw"])
    G = Ground(); C.ground = G
    # 地面（すき間・敷地の中。暗いコンクリート）
    C.RHO["ground"] = 1.0
    rect(C, G, -200, -200, 200, 200, 0.0, MI["conc"], (0.55, 0.55, 0.53), 0.9, "ground", step=100)
    # 表通り（南北）と中通り（東西）の車道
    rect(C, G, -MAIN["hw"], -192, MAIN["hw"], 192, 0.01, MI["asph"], (0.72, 0.72, 0.73), 0.6, "road")
    for sx in (1, -1):
        rect(C, G, min(sx * MAIN["hw"], sx * 192), -MID["hw"], max(sx * MAIN["hw"], sx * 192), MID["hw"], 0.01, MI["asph"], (0.74, 0.74, 0.75), 0.6, "road")
    # 細い通り
    rect(C, G, BLM, NA["y"] - NA["hw"], NA["x1"] + 3, NA["y"] + NA["hw"], 0.01, MI["asph"], (0.78, 0.78, 0.78), 0.8, "road")
    rect(C, G, NB["x"] - NB["hw"], NB["y1"] - 3, NB["x"] + NB["hw"], -BLD, 0.01, MI["asph"], (0.78, 0.78, 0.78), 0.8, "road")
    # 路地（石畳。曲がりに合わせて折る）
    for i in range(len(ALLEY) - 1):
        (x1, y1), (x2, y2) = ALLEY[i], ALLEY[i + 1]; L = math.hypot(x2 - x1, y2 - y1); nx, ny = -(y2 - y1) / L * (AHW + 0.15), (x2 - x1) / L * (AHW + 0.15)
        # 折れ目で隣の区間と重ならないように両端を縮める（重なった面を焼くと黒くなる）。すき間は円（下の明るさを借りる）で埋める
        ux, uy = (x2 - x1) / L, (y2 - y1) / L; ca = (AHW + 0.15) if i > 0 else 0.0; cb = (AHW + 0.15) if i < len(ALLEY) - 2 else 0.0
        a0 = (x1 + ux * ca, y1 + uy * ca); b0 = (x2 - ux * cb, y2 - uy * cb)
        V = [(a0[0] + nx, a0[1] + ny, 0.02), (a0[0] - nx, a0[1] - ny, 0.02), (b0[0] - nx, b0[1] - ny, 0.02), (b0[0] + nx, b0[1] + ny, 0.02)]
        if (V[1][0] - V[0][0]) * (V[2][1] - V[0][1]) - (V[1][1] - V[0][1]) * (V[2][0] - V[0][0]) < 0: V = V[::-1]
        par = C.own(V, MI["conc"], (0.78, 0.76, 0.72), 0.9, "hi")
        r = AHW + 0.15; n = 10   # 折れ目のすき間を円で埋める（下の路面の明るさを借りる。重なった面を焼くと黒くなる）
        C.det(par, [(x2 + r * math.cos(2 * math.pi * k / n), y2 + r * math.sin(2 * math.pi * k / n), 0.021) for k in range(n)], MI["conc"], (0.78, 0.76, 0.72), 0.9)
        # 路地の真ん中の排水の溝
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        C.det(par, [(x1 - nx * 0.1, y1 - ny * 0.1, 0.024), (x2 - nx * 0.1, y2 - ny * 0.1, 0.024), (x2 + nx * 0.1, y2 + ny * 0.1, 0.024), (x1 + nx * 0.1, y1 + ny * 0.1, 0.024)][::-1], MI["conc"], (0.6, 0.58, 0.55), 0.9)
    # 歩道（ブロック）と縁石
    h = 0.15
    for sx in (1, -1):
        x0, x1 = sorted((sx * MAIN["hw"], sx * BLM))
        for y0, y1 in ((-190, -MID["hw"]), (MID["hw"], 190)):
            rect(C, G, x0, y0, x1, y1, h, MI["paver"], (0.85, 0.83, 0.8), 0.7, "hi")
            curb(C, (sx * MAIN["hw"], y0), (sx * MAIN["hw"], y1), (-sx, 0))
            yy = y0 if y0 == MID["hw"] else y1
            curb(C, (x0, yy), (x1, yy), (0, -1 if y0 == MID["hw"] else 1))
        for sy in (1, -1):
            ya, yb = sorted((sy * MID["hw"], sy * BLD))
            for xa, xb in ((BLM, 190), (-190, -BLM)):
                rect(C, G, xa, ya, xb, yb, h, MI["paver"], (0.86, 0.84, 0.8), 0.7, "hi")
                curb(C, (xa, sy * MID["hw"]), (xb, sy * MID["hw"]), (0, -sy))
    # 点字ブロック（黄色）
    for sx in (1, -1):
        for y0, y1 in ((-188, -MID["hw"] - 0.6), (MID["hw"] + 0.6, 188)): line(C, G, (sx * 9.6, y0), (sx * 9.6, y1), 0.3, 0.004, tint=(0.95, 0.72, 0.1), mat=MI["mortar"], age=0.5)
    # 車道の白線・中央線・横断歩道・停止線（かすれ）
    z = 0.006
    def xw(cx, cy, along_x, half, ln):
        s = -half + 0.3
        while s < half - 0.2:
            a = (cx + s, cy - ln / 2) if along_x else (cx - ln / 2, cy + s); b = (cx + s, cy + ln / 2) if along_x else (cx + ln / 2, cy + s)
            line(C, G, a, b, 0.45, z, seg=2.0); s += 0.9
    for sy in (1, -1):
        xw(0, sy * (BLD + 2.4), True, MAIN["hw"], 4)
        line(C, G, (0 if sy > 0 else -MAIN["hw"] + 0.2, sy * (BLD + 5.2)), (MAIN["hw"] - 0.2 if sy > 0 else 0, sy * (BLD + 5.2)), 0.45, z)
        for x in (-0.12, 0.12): line(C, G, (x, sy * (BLD + 6)), (x, sy * 189), 0.12, z, tint=(0.9, 0.72, 0.15))
        for x in (-3.5, 3.5): dashed(C, G, (x, sy * (BLD + 6)), (x, sy * 189), 0.12, 5, 5, z)
        for x in (-6.75, 6.75): line(C, G, (x, sy * (BLD + 6)), (x, sy * 189), 0.15, z)
    for sx in (1, -1):
        xw(sx * (BLM + 2.4), 0, False, MID["hw"], 4)
        line(C, G, (sx * (BLM + 5.2), -MID["hw"] + 0.2 if sx > 0 else 0), (sx * (BLM + 5.2), 0 if sx > 0 else MID["hw"] - 0.2), 0.45, z)
        dashed(C, G, (sx * (BLM + 6), 0), (sx * 189, 0), 0.12, 5, 5, z)
        for y in (-4.25, 4.25): line(C, G, (sx * (BLM + 6), y), (sx * 189, y), 0.15, z)
    for sy in (1, -1): line(C, G, (BLM + 1, NA["y"] + sy * (NA["hw"] - 0.5)), (NA["x1"], NA["y"] + sy * (NA["hw"] - 0.5)), 0.12, z)
    for sx in (1, -1): line(C, G, (NB["x"] + sx * (NB["hw"] - 0.45), -BLD - 1), (NB["x"] + sx * (NB["hw"] - 0.45), NB["y1"]), 0.12, z)
    line(C, G, (BLM + 1.6, NA["y"] - NA["hw"] + 0.4), (BLM + 1.6, NA["y"] + NA["hw"] - 0.4), 0.4, z)
    line(C, G, (NB["x"] - NB["hw"] + 0.4, -BLD - 1.6), (NB["x"] + NB["hw"] - 0.4, -BLD - 1.6), 0.4, z)
    # アスファルトの補修跡（継ぎはぎ・掘り返した跡の細長い帯）
    zp = 0.003
    for k in range(70):
        r = C.R.random()
        if r < 0.35: x0, x1, y0, y1 = -MAIN["hw"], MAIN["hw"], -188, 188
        elif r < 0.6: x0, x1, y0, y1 = -188, 188, -MID["hw"], MID["hw"]
        elif r < 0.8: x0, x1, y0, y1 = BLM, NA["x1"], NA["y"] - NA["hw"], NA["y"] + NA["hw"]
        else: x0, x1, y0, y1 = NB["x"] - NB["hw"], NB["x"] + NB["hw"], NB["y1"], -BLD
        if C.chance(0.4):   # 道に沿った長い帯（配管工事の跡）
            alongx = (x1 - x0) > (y1 - y0); ln = C.rr(8, 30); w = C.rr(0.6, 1.4)
            if alongx: cx = C.rr(x0, x1 - ln); cy = C.rr(y0 + w, y1 - w); pts = [(cx, cy), (cx + ln, cy), (cx + ln, cy + w), (cx, cy + w)]
            else: cy = C.rr(y0, y1 - ln); cx = C.rr(x0 + w, x1 - w); pts = [(cx, cy), (cx + w, cy), (cx + w, cy + ln), (cx, cy + ln)]
        else:
            cx, cy = C.rr(x0 + 1, x1 - 1), C.rr(y0 + 1, y1 - 1); a, b = C.rr(0.6, 2.5), C.rr(0.6, 2.0)
            pts = [(cx - a, cy - b), (cx + a, cy - b), (cx + a, cy + b), (cx - a, cy + b)]
            if min(x1 - x0, y1 - y0) < 7: pts = [(min(max(p[0], x0), x1), min(max(p[1], y0), y1)) for p in pts]
        decal(C, G, pts, zp, MI["patch"], C.pick([(0.62, 0.62, 0.64), (0.85, 0.85, 0.86), (0.55, 0.55, 0.57)]), 0.7)
    # マンホール・消火栓のふた・雨水ます
    for x, y in ((3.5, 40), (-3.5, -60), (40, 2), (-120, -2), (60, NA["y"]), (NB["x"], -90), (2, -130), (-2.5, 120), (150, -1.5), (-40, 1.8), (95, NA["y"] + 0.8), (NB["x"] + 0.6, -150)):
        disc(C, G, x, y, 0.33, 0.007, tint=(0.28, 0.27, 0.26)); disc(C, G, x, y, 0.36, 0.0055, tint=(0.4, 0.4, 0.4))
    for sx in (1, -1):
        y = -180
        while y < 180:
            if abs(y) > BLD + 4: decal(C, G, [(sx * (MAIN["hw"] - 0.55), y), (sx * (MAIN["hw"] - 0.05), y), (sx * (MAIN["hw"] - 0.05), y + 0.9), (sx * (MAIN["hw"] - 0.55), y + 0.9)][::(1 if sx < 0 else -1)], 0.006, MI["metal"], (0.18, 0.18, 0.18))
            y += 20
    # 細い通りの側溝（コンクリートのふたと、ところどころ鉄の格子）
    for sy in (1, -1):
        yy = NA["y"] + sy * (NA["hw"] - 0.2); x = BLM + 1.2
        while x < NA["x1"]:
            grating = C.chance(0.12); t = (0.2, 0.2, 0.2) if grating else (0.7, 0.7, 0.68)
            decal(C, G, [(x, yy - 0.2), (x + 0.58, yy - 0.2), (x + 0.58, yy + 0.2), (x, yy + 0.2)], 0.008, MI["metal"] if grating else MI["conc"], t, 0.9); x += 0.6
    for sx in (1, -1):
        xx = NB["x"] + sx * (NB["hw"] - 0.2); y = -BLD - 1.2
        while y > NB["y1"]:
            grating = C.chance(0.12); t = (0.2, 0.2, 0.2) if grating else (0.7, 0.7, 0.68)
            decal(C, G, [(xx - 0.2, y - 0.58), (xx + 0.2, y - 0.58), (xx + 0.2, y), (xx - 0.2, y)], 0.008, MI["metal"] if grating else MI["conc"], t, 0.9); y -= 0.6
    # 街灯（表通り・中通り）とガードレール
    for sx in (1, -1):
        y = -180 + (0 if sx > 0 else 12)
        while y <= 180:
            if abs(y) > BLD + 3: street_lamp(C, sx * (MAIN["hw"] + 0.5), y, (-sx, 0))
            y += 24
    for sy in (1, -1):
        x = -180 + (0 if sy > 0 else 11)
        while x <= 180:
            if abs(x) > BLM + 3: street_lamp(C, x, sy * (MID["hw"] + 0.4), (0, -sy), 7.5)
            x += 22
    for sx in (1, -1):
        for y0, y1 in ((-186, -BLD - 6), (BLD + 6, 186)):
            y = y0
            while y < y1:
                e = min(y1, y + 20)
                if not (sx > 0 and y0 > 0 and e > NA["y"] - 5 and y < NA["y"] + 5): guard_seg(C, sx * (MAIN["hw"] + 0.25), y, e)
                y = e
    signals(C)
    # 電柱と電線（中通り・細い通り。表通りは無電柱）
    ads = ["歯科 かえで →", "整骨院 たちばな", "質 月見屋 ←", "英会話 ハルニレ", "鍼灸 ひだまり", "司法書士 柏木", "美容室 しずく →"]
    row = []; x = BLM + 6
    while x < NA["x1"] - 3:
        sd = 1 if len(row) % 2 else -1; row.append((x, NA["y"] + sd * (NA["hw"] - 0.3), (0, 1), (0, -sd), C.pick(ads) if C.chance(0.4) else None)); x += C.rr(22, 28)
    pole_row(C, row)
    row = []; y = -BLD - 6
    while y > NB["y1"] + 3:
        sd = 1 if len(row) % 2 else -1; row.append((NB["x"] + sd * (NB["hw"] - 0.3), y, (1, 0), (-sd, 0), C.pick(ads) if C.chance(0.4) else None)); y -= C.rr(22, 28)
    pole_row(C, row)
    for sy in (1, -1):
        row = []; x = -185 + (6 if sy > 0 else 18)
        while x < 185:
            if abs(x) > BLM + 4: row.append((x, sy * (MID["hw"] + 0.35), (0, 1), None, None))
            x += 30
        pole_row(C, row)
    # 引き込み線（電柱から建物へ）
    for p in POLES:
        for k in range(2):
            sd = 1 if C.chance(0.5) else -1
            tx = p["x"] + p["across"][0] * sd * C.rr(3, 6) + p["across"][1] * C.rr(-7, 7); ty = p["y"] + p["across"][1] * sd * C.rr(3, 6) - p["across"][0] * C.rr(-7, 7)
            catenary(C, (p["x"], p["y"], 7.4), (tx, ty, C.rr(4.8, 6.5)), 0.3, 8)
    # 路地：壁の灯り・引き込みの電線
    for i in range(0, len(ALLEY) - 2, 2):
        (x1, y1), q = ALLEY[i], ALLEY[i + 2]
        catenary(C, (x1 + 1.4, y1, 4.8), (q[0] - 1.4, q[1], 5.1), 0.4, 10); catenary(C, (x1 + 1.4, y1, 4.4), (q[0] - 1.4, q[1], 4.6), 0.5, 10)
    # 標識・ミラー・自販機・ゴミ置き場・自転車・植木鉢
    stop_sign(C, BLM + 1.0, NA["y"] - NA["hw"] + 0.25, (-1, 0)); mirror(C, BLM + 1.0, NA["y"] + NA["hw"] - 0.25, (-0.7, -0.7))
    stop_sign(C, NB["x"] + NB["hw"] - 0.25, -BLD - 1.0, (0, 1)); mirror(C, NB["x"] - NB["hw"] + 0.25, -BLD - 1.0, (0.7, 0.7))
    mirror(C, ALLEY[0][0] + 1.6, NA["y"] - NA["hw"] + 0.2, (-0.5, 0.86)); mirror(C, ALLEY[-2][0] + 1.6, BLD + 0.2, (-0.6, -0.8))
    vending(C, (88, NA["y"] + NA["hw"] - 0.4), (0, -1)); vending(C, (89.1, NA["y"] + NA["hw"] - 0.4), (0, -1))
    vending(C, (NB["x"] - NB["hw"] + 0.4, -120), (1, 0)); vending(C, (BLM - 0.45, -40), (-1, 0)); vending(C, (BLM - 0.45, -41.1), (-1, 0))
    trash(C, 60, NA["y"] - NA["hw"] + 0.5, 0); trash(C, NB["x"] + NB["hw"] - 0.5, -60, math.pi / 2); trash(C, ALLEY[3][0] + 1.0, ALLEY[3][1], 1.4)
    for x in (24, 47, 71, 140, 160):
        for k in range(C.ri(1, 3)): bike(C, (x + k * 0.6, NA["y"] - NA["hw"] + 0.45), math.pi / 2 - 0.15 + C.rr(-0.1, 0.1))
    for y in (-30, -55, -100, -140):
        for k in range(C.ri(1, 3)): bike(C, (NB["x"] + NB["hw"] - 0.45, y - k * 0.6), math.pi + 0.15)
    for y in (-25, -70, 30, 110):
        sx = 1 if y > 0 else -1
        for k in range(C.ri(2, 4)): bike(C, (sx * 10.6, y + k * 0.6, 0.15), 0.0 if y > 0 else math.pi)
    for x, y, a in ((30, NA["y"] + NA["hw"] - 0.25, (1, 0)), (52, NA["y"] - NA["hw"] + 0.25, (1, 0)), (100, NA["y"] + NA["hw"] - 0.25, (1, 0)), (NB["x"] - NB["hw"] + 0.25, -45, (0, -1)), (NB["x"] + NB["hw"] - 0.25, -80, (0, -1)),
                    (ALLEY[2][0] + 1.25, ALLEY[2][1], (0.2, -1)), (ALLEY[4][0] - 1.2, ALLEY[4][1], (0, -1)), (ALLEY[6][0] - 1.1, ALLEY[6][1], (0.5, -0.8)), (150, NA["y"] - NA["hw"] + 0.25, (1, 0))):
        pots(C, x, y, a, C.ri(2, 5))
    # 中通りの駐車中の車
    for x, sy in ((60, -1), (-100, 1), (-150, -1)):
        car(C, (x, sy * (MID["hw"] - 1.0)), 0.0 if sy < 0 else math.pi, 0.01)
    # v6.18：表通りの路上駐車（左側通行。西側は北向き、東側は南向き。交差点の近くとスタート地点の真横は空ける）。色は car() がばらつかせる
    # ※ ゲームの当たり判定には入らない（見た目だけ。走って通り抜けられる）
    for sx, ys in ((-1, (-150, -126, -96, -58, 38, 64, 118, 150)), (1, (-138, -104, -76, -40, 46, 92, 132, 160))):
        for y in ys:
            if C.chance(0.85): car(C, (sx * (MAIN["hw"] - 1.05), y + C.rr(-3, 3)), math.pi / 2 if sx < 0 else -math.pi / 2, 0.01)
    # 中通りにも少し
    for x, sy in ((-40, 1), (-130, -1), (35, 1), (150, 1)):
        car(C, (x + C.rr(-3, 3), sy * (MID["hw"] - 1.0)), 0.0 if sy < 0 else math.pi, 0.01)
    # 原付（自転車置き場の端と、細い通りの店先）
    for x, y, a in ((10.6, -21.5, math.pi), (-10.6, -66.0, 0.0), (10.6, 33.5, math.pi), (-10.6, 113.5, 0.0), (-10.4, -130.0, 0.0), (10.4, -150.0, math.pi), (10.4, 80.0, math.pi)):
        for k in range(C.ri(1, 2)): scooter(C, (x, y + k * 0.75), a + C.rr(-0.12, 0.12))
    for x in (36, 88, 128):
        scooter(C, (x, NA["y"] + NA["hw"] - 0.5), C.rr(-0.1, 0.1) + math.pi / 2)
    # 表通りの自販機を足す
    vending(C, (BLM - 0.45, 58), (-1, 0)); vending(C, (-BLM + 0.45, -88), (1, 0)); vending(C, (-BLM + 0.45, -89.1), (1, 0))

# ---------- v6.25：マップの JSON の道（F2 など）。道の帯に沿って路面・白線・側溝・塀・電柱・小物を置く ----------
class GroundP(Ground):
    """斜めの区画も扱える路面の表（点を含む多角形のうち、いちばん高いもの）"""
    def __init__(s): super().__init__(); s.polys = []
    def add_poly(s, poly, par, z): s.polys.append((poly, par, z))
    def at(s, x, y):
        best = None
        for poly, par, z in s.polys:
            if _inside(poly, x, y) and (best is None or z > best[5]): best = (0, 0, 0, 0, par, z)
        r = Ground.at(s, x, y)
        if r is not None and (best is None or r[5] > best[5]): best = r
        return best

def _ccw(V):
    a = sum(V[i][0] * V[(i + 1) % len(V)][1] - V[(i + 1) % len(V)][0] * V[i][1] for i in range(len(V)))
    return V if a > 0 else V[::-1]

def streets_map(C, lay, js):
    import random as _r
    from layout import PATHS, EDGES, band_out
    G = GroundP(); C.ground = G; C.RHO["ground"] = 1.0
    ex = js["extent"]; EX, EY = (ex[0] + 8, ex[1] + 8) if isinstance(ex, list) else (ex + 8, ex + 8)   # v6.26：縦横で別の広さも
    rect(C, G, -EX, -EY, EX, EY, 0.0, MI["conc"], (0.55, 0.55, 0.53), 0.9, "ground", step=100)
    # 塀（道に面した空き地の前）
    for P in PATHS:
        if P["kind"] in ("lane", "alley", "mid"):
            others = [e for e in EDGES if e[5] != P["nm"]]
            gap_walls(C, lay, P["pts"], P["hw"], avoid=lambda x, y, es=others: any(band_out(e, x, y) < 0.3 for e in es))
    # 点ごとの、集まる道の一番広い片側の幅（交差点・折れ目の丸い路面に使う）
    hw_at = {}; deg = {}
    for P in PATHS:
        for i, q in enumerate(P["pts"]):
            k = (round(q[0], 1), round(q[1], 1)); hw_at[k] = max(hw_at.get(k, 0), P["hw"]); deg[k] = deg.get(k, 0) + (1 if i in (0, len(P["pts"]) - 1) else 2)
    def look(kind):
        if kind in ("alley", "passage"): return MI["conc"], (0.78, 0.76, 0.72), 0.9, "hi", 0.02
        if kind == "arcade": return MI["paver"], (0.9, 0.87, 0.82), 0.6, "road", 0.01   # v6.26：アーケードの床は石畳
        return MI["asph"], (0.77, 0.77, 0.78), 0.8, "road", 0.01
    # 路面：区間ごとに、交差点・折れ目の手前で切った長方形（20m ごとの chart）。切ったところは丸い路面で埋める（少し低く敷いて下に隠す）
    joints = {}; arms = {}
    for P in PATHS:
        mat, tint, age, rho, z = look(P["kind"]); pts = P["pts"]
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]; L = math.hypot(x2 - x1, y2 - y1); ux, uy = (x2 - x1) / L, (y2 - y1) / L; nx, ny = -uy, ux; hw = P["hw"] + 0.15
            def cut(q):
                k = (round(q[0], 1), round(q[1], 1))
                if deg.get(k, 0) < 2: return 0.0
                # 交差点の丸い路面の半径：一番広い道の帯の √2 倍（直角に交わる2本の道の重なる正方形を覆う）。
                # 各道の路面は、その円の縁で切る（長方形の角が円の上に来る）。交わる道どうしの路面が重ならない（重なった面を焼くと黒くなる）
                R = math.sqrt(2.0) * (hw_at[k] + 0.15); joints[k] = (R, None)
                return math.sqrt(max(0.0, R * R - hw * hw))
            ca, cb = cut(pts[i]), cut(pts[i + 1])
            for q, c, d in ((pts[i], ca, (ux, uy)), (pts[i + 1], cb, (-ux, -uy))):   # 交差点の路面の角（切り口の両端）
                kq = (round(q[0], 1), round(q[1], 1))
                if kq in joints: arms.setdefault(kq, []).extend([(q[0] + d[0] * c - d[1] * hw, q[1] + d[1] * c + d[0] * hw), (q[0] + d[0] * c + d[1] * hw, q[1] + d[1] * c - d[0] * hw)])
            if L - ca - cb < 0.2: continue
            n = max(1, math.ceil((L - ca - cb) / 20.0))
            for k in range(n):
                ta = ca + (L - ca - cb) * k / n; tb = ca + (L - ca - cb) * (k + 1) / n
                a = (x1 + ux * ta, y1 + uy * ta); b = (x1 + ux * tb, y1 + uy * tb)
                poly = [(a[0] + nx * hw, a[1] + ny * hw), (a[0] - nx * hw, a[1] - ny * hw), (b[0] - nx * hw, b[1] - ny * hw), (b[0] + nx * hw, b[1] + ny * hw)]
                V = _ccw([(p[0], p[1], z) for p in poly]); par = C.own(V, mat, tint, age, rho); G.add_poly(poly, par, z)
            if P["kind"] in ("alley", "passage"):   # 路地の真ん中の排水の溝
                line(C, G, (x1 + ux * ca, y1 + uy * ca), (x2 - ux * cb, y2 - uy * cb), 0.2, 0.004, tint=(0.62, 0.6, 0.57), mat=MI["conc"], seg=10.0, age=0.9)
    # 交差点・折れ目の路面：集まる道の切り口の角を結んだ凸の多角形（道の路面と重ならない。同じ高さ）
    def hull(P):
        P = sorted(set((round(x, 3), round(y, 3)) for x, y in P))
        if len(P) < 3: return P
        def cr(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
        lo, up = [], []
        for p in P:
            while len(lo) >= 2 and cr(lo[-2], lo[-1], p) <= 0: lo.pop()
            lo.append(p)
        for p in reversed(P):
            while len(up) >= 2 and cr(up[-2], up[-1], p) <= 0: up.pop()
            up.append(p)
        return lo[:-1] + up[:-1]
    for k, pts4 in arms.items():
        best = max((P for P in PATHS if any((round(q[0], 1), round(q[1], 1)) == k for q in P["pts"])), key=lambda P: P["hw"])
        mat, tint, age, rho, z = look(best["kind"]); poly = hull(pts4)
        if len(poly) < 3: continue
        par = C.own(_ccw([(p[0], p[1], z) for p in poly]), mat, tint, age, rho); G.add_poly(poly, par, z)
    zl = 0.006
    def near_joint(x, y, r): return any(math.hypot(x - k[0], y - k[1]) < r + v[0] for k, v in joints.items())
    # 細い通り・商店の通り：両端の白線と側溝のふた、マンホール、補修跡
    for P in PATHS:
        if P["kind"] in ("alley", "passage", "arcade"): continue
        pts = P["pts"]; hw = P["hw"]
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]; L = math.hypot(x2 - x1, y2 - y1); ux, uy = (x2 - x1) / L, (y2 - y1) / L; nx, ny = -uy, ux
            for sd in (1, -1):
                # 白線（交差点の中には引かない）
                t = 0.0; run = None
                while t <= L:
                    x, y = x1 + ux * t + nx * sd * (hw - 0.5), y1 + uy * t + ny * sd * (hw - 0.5); ok = not near_joint(x, y, 0.6)
                    if ok and run is None: run = t
                    if (not ok or t + 1.0 > L) and run is not None:
                        e = t if not ok else L
                        if e - run > 1.5: line(C, G, (x1 + ux * run + nx * sd * (hw - 0.5), y1 + uy * run + ny * sd * (hw - 0.5)), (x1 + ux * e + nx * sd * (hw - 0.5), y1 + uy * e + ny * sd * (hw - 0.5)), 0.12, zl)
                        run = None
                    t += 1.0
                # 側溝のふた（ところどころ鉄の格子）
                t = 0.6
                while t < L - 0.6:
                    x, y = x1 + ux * t + nx * sd * (hw - 0.2), y1 + uy * t + ny * sd * (hw - 0.2)
                    if not near_joint(x, y, 0.3):
                        grating = C.chance(0.12); a = (x - ux * 0.29, y - uy * 0.29); b = (x + ux * 0.29, y + uy * 0.29)
                        decal(C, G, [(a[0] - nx * 0.2, a[1] - ny * 0.2), (b[0] - nx * 0.2, b[1] - ny * 0.2), (b[0] + nx * 0.2, b[1] + ny * 0.2), (a[0] + nx * 0.2, a[1] + ny * 0.2)][::-1 if C.chance(0) else 1],
                              0.008, MI["metal"] if grating else MI["conc"], (0.2, 0.2, 0.2) if grating else (0.7, 0.7, 0.68), 0.9)
                    t += 0.6
            # マンホール・補修跡
            t = C.rr(8, 30)
            while t < L - 4:
                x, y = x1 + ux * t + nx * C.rr(-0.8, 0.8), y1 + uy * t + ny * C.rr(-0.8, 0.8)
                if not near_joint(x, y, 1.0): disc(C, G, x, y, 0.33, 0.007, tint=(0.28, 0.27, 0.26)); disc(C, G, x, y, 0.36, 0.0055, tint=(0.4, 0.4, 0.4))
                t += C.rr(35, 70)
            for k in range(int(L / 25)):
                t = C.rr(3, L - 3); w = C.rr(0.6, 1.2); ln = C.rr(1.5, 6); o = C.rr(-hw + w + 0.6, hw - w - 0.6) if hw > 2 * w + 1.2 else 0.0
                c = (x1 + ux * t + nx * o, y1 + uy * t + ny * o)
                if near_joint(c[0], c[1], 1.5): continue
                pts4 = [(c[0] - ux * ln / 2 - nx * w / 2, c[1] - uy * ln / 2 - ny * w / 2), (c[0] + ux * ln / 2 - nx * w / 2, c[1] + uy * ln / 2 - ny * w / 2), (c[0] + ux * ln / 2 + nx * w / 2, c[1] + uy * ln / 2 + ny * w / 2), (c[0] - ux * ln / 2 + nx * w / 2, c[1] - uy * ln / 2 + ny * w / 2)]
                decal(C, G, _ccw([(p[0], p[1]) for p in pts4]), 0.003, MI["patch"], C.pick([(0.62, 0.62, 0.64), (0.85, 0.85, 0.86), (0.55, 0.55, 0.57)]), 0.7)
    # 電柱と電線（細い通り・商店の通り。約 25m おきに左右交互、交差点の中は避ける）
    ads = ["歯科 こもれび →", "整骨院 ささなみ", "質 狐屋 ←", "書道教室 すずり", "鍼灸 ゆうなぎ", "司法書士 楠", "美容室 まどろみ →", "そろばん塾 たまゆら"]
    for P in PATHS:
        if P["kind"] in ("alley", "passage", "arcade"): continue
        pts = P["pts"]; hw = P["hw"]; row = []
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]; L = math.hypot(x2 - x1, y2 - y1); ux, uy = (x2 - x1) / L, (y2 - y1) / L; nx, ny = -uy, ux
            t = C.rr(6, 14)
            while t < L - 4:
                sd = 1 if len(row) % 2 else -1; x, y = x1 + ux * t + nx * sd * (hw - 0.3), y1 + uy * t + ny * sd * (hw - 0.3)
                if not near_joint(x, y, 2.5): row.append((x, y, (ux, uy), (-nx * sd, -ny * sd), C.pick(ads) if C.chance(0.3) else None))
                t += C.rr(22, 28)
        pole_row(C, row)
    for p in POLES:   # 引き込み線（電柱から建物へ）
        for k in range(2):
            sd = 1 if C.chance(0.5) else -1
            tx = p["x"] + p["across"][1] * sd * C.rr(3, 6) + p["across"][0] * C.rr(-7, 7); ty = p["y"] - p["across"][0] * sd * C.rr(3, 6) + p["across"][1] * C.rr(-7, 7)
            catenary(C, (p["x"], p["y"], 7.4), (tx, ty, C.rr(4.8, 6.5)), 0.3, 8)
    # 路地：軒から軒への電線
    for P in PATHS:
        if P["kind"] not in ("alley", "passage"): continue
        pts = P["pts"]
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]; L = math.hypot(x2 - x1, y2 - y1); ux, uy = (x2 - x1) / L, (y2 - y1) / L; nx, ny = -uy, ux; t = 4.0
            while t < L - 6:
                e = min(L - 2, t + C.rr(10, 18)); a = (x1 + ux * t + nx * 1.4, y1 + uy * t + ny * 1.4); b = (x1 + ux * e - nx * 1.4, y1 + uy * e - ny * 1.4)
                catenary(C, (a[0], a[1], C.rr(4.4, 5.0)), (b[0], b[1], C.rr(4.4, 5.0)), 0.4, 10); t = e + C.rr(4, 10)
    # 小物：カーブミラー（細い通りの交差点）、自販機、ゴミ置き場、自転車、植木鉢、原付、駐車中の車（商店の通りだけ）
    def spots(kind_ok, every, inset):
        out = []
        for P in PATHS:
            if P["kind"] not in kind_ok: continue
            pts = P["pts"]; hw = P["hw"]
            for i in range(len(pts) - 1):
                (x1, y1), (x2, y2) = pts[i], pts[i + 1]; L = math.hypot(x2 - x1, y2 - y1); ux, uy = (x2 - x1) / L, (y2 - y1) / L; nx, ny = -uy, ux; t = C.rr(3, every)
                while t < L - 3:
                    sd = C.pick((1, -1)); x, y = x1 + ux * t + nx * sd * (hw - inset), y1 + uy * t + ny * sd * (hw - inset)
                    if not near_joint(x, y, 2.0) and not any(math.hypot(x - q["x"], y - q["y"]) < 2.0 for q in POLES): out.append((x, y, (ux, uy), (-nx * sd, -ny * sd)))
                    t += C.rr(every * 0.6, every * 1.4)
        C.R.shuffle(out); return out
    for k, (R, kind) in list(joints.items()):
        if hw_at[k] < 2.0 or deg.get(k, 0) < 3 or not C.chance(0.4): continue   # 細い通りどうしの交差点の角（道の帯の内側）に、交差点の中を向けて
        sx, sy = C.pick((1, -1)), C.pick((1, -1)); h = hw_at[k] - 0.25; x, y = k[0] + sx * h, k[1] + sy * h
        if not any(band_out(e, x, y) < -0.1 for e in EDGES): continue
        mirror(C, x, y, (-sx * 0.7, -sy * 0.7))
    for x, y, al, N in spots(("lane", "mid"), 90, 0.4)[:8]: vending(C, (x, y), N)
    for x, y, al, N in spots(("lane",), 120, 0.5)[:6]: trash(C, x, y, math.atan2(al[1], al[0]))
    for P in PATHS:
        if P["kind"] == "arcade": arcade(C, G, P, PATHS, js, joints, hw_at)
    for x, y, al, N in spots(("lane", "alley", "mid"), 40, 0.45)[:24]:
        for k in range(C.ri(1, 3)): bike(C, (x + al[0] * k * 0.6, y + al[1] * k * 0.6), math.atan2(N[1], N[0]) + C.rr(-0.15, 0.15))
    for x, y, al, N in spots(("lane", "alley"), 30, 0.25)[:40]: pots(C, x, y, al, C.ri(2, 5))
    for x, y, al, N in spots(("lane", "mid"), 60, 0.5)[:8]: scooter(C, (x, y), math.atan2(al[1], al[0]) + C.rr(-0.1, 0.1))
    for x, y, al, N in spots(("mid",), 40, 1.1)[:4]: car(C, (x, y), math.atan2(al[1], al[0]) + (math.pi if C.chance(0.5) else 0.0), 0.01)


# ---------- v6.26：アーケード（F3）。区間（ほかの細い通りと交わる所で切る）ごとに柱・屋根（明かり取りのすき間つき）・梁・門・吊り看板・のぼり ----------
SHOPS_A = ["鈴木青果", "まるや", "呉服 ふじ乃", "金物 カネヨ", "珈琲 宵待", "たい焼 ひよこ", "本 よみかき", "茶舗 若竹", "履物 こま", "時計 カチコチ",
           "惣菜 ことこと", "パン 小麦堂", "古着 ひだまり", "文具 えんぴつ", "薬 あおば", "麺処 すすき", "団子 みたらし", "雑貨 ちりん", "魚 うおはち", "花 なでしこ",
           "肉 まるかく", "豆腐 しろたえ", "漬物 ぬかや", "せんべい いぶき", "おもちゃ からくり", "傘 あまおと", "眼鏡 まなざし", "写真館 ひかり", "床屋 くるくる", "質 ふくろう"]
def arcade(C, G, P, PATHS, js, joints, hw_at):
    pts = P["pts"]; hw = P["hw"]; name = js.get("arcadeName", "商店街")
    A0, B0 = pts[0], pts[-1]; L = math.hypot(B0[0] - A0[0], B0[1] - A0[1]); ux, uy = (B0[0] - A0[0]) / L, (B0[1] - A0[1]) / L; nx, ny = -uy, ux
    # 細い通り（車の通る道）と交わる所で区間を切る
    cuts = [0.0]
    for q in pts[1:-1]:
        k = (round(q[0], 1), round(q[1], 1))
        if any(Q["kind"] in ("lane", "mid") and any((round(v[0], 1), round(v[1], 1)) == k for v in Q["pts"]) for Q in PATHS if Q is not P):
            cuts.append(math.hypot(q[0] - A0[0], q[1] - A0[1]))
    cuts.append(L); M = MI["metal"]; steel = (0.62, 0.64, 0.66); zr0, zr1 = 8.2, 9.4; half = hw + 0.6
    at = lambda t, o, z: (A0[0] + ux * t + nx * o, A0[1] + uy * t + ny * o, z)
    for a, b in zip(cuts, cuts[1:]):
        lane_w = 2.6 + 1.2
        ta = a + (lane_w if a > 0 else 2.6 + 1.2); tb = b - lane_w   # 交差点（と両端の細い通り）の上には屋根を掛けない
        if tb - ta < 10: continue
        nseg = max(1, round((tb - ta) / 6.0)); step = (tb - ta) / nseg
        # 柱（両側、6m おき）と、柱の頭をつなぐ梁
        for i in range(nseg + 1):
            t = ta + step * i
            for sd in (1, -1):
                p0 = at(t, sd * (hw - 0.15), 0.0); C.gbegin(0.0); C.cyl(p0, (p0[0], p0[1], zr0), 0.11, 10, M, steel, 0.4); C.gend("hi")
            C.gbegin(math.atan2(ny, nx)); C.beam(at(t, -half, zr0), at(t, 0, zr1), 0.12, M, steel); C.beam(at(t, 0, zr1), at(t, half, zr0), 0.12, M, steel); C.gend("hi")
        C.gbegin(math.atan2(uy, ux))
        for sd in (1, -1): C.beam(at(ta, sd * (hw - 0.15), zr0), at(tb, sd * (hw - 0.15), zr0), 0.1, M, steel)
        C.beam(at(ta, 0, zr1), at(tb, 0, zr1), 0.1, M, steel)
        C.gend("hi")
        # 屋根：両側の斜めの板（下向きの面。下から見える側を焼く）。棟の両側 0.9m は明かり取りのすき間（1区画おきに 4m）
        for i in range(nseg):
            t0, t1 = ta + step * i, ta + step * (i + 1); sky = (i % 2 == 0)
            for sd in (1, -1):
                o_in = 0.9 if sky else 0.0
                z_in = zr1 - (zr1 - zr0) * o_in / half
                if sky:   # 明かり取りの区画：棟の近くは開けて、その外を板にする（区画の両端 1m も板）
                    for (s0, s1, oi) in ((t0, t0 + 1.0, 0.0), (t1 - 1.0, t1, 0.0), (t0 + 1.0, t1 - 1.0, o_in)):
                        zi = zr1 - (zr1 - zr0) * oi / half
                        V = [at(s0, sd * oi, zi), at(s1, sd * oi, zi), at(s1, sd * half, zr0), at(s0, sd * half, zr0)]
                        _roof(C, V)
                else:
                    V = [at(t0, 0.0, zr1), at(t1, 0.0, zr1), at(t1, sd * half, zr0), at(t0, sd * half, zr0)]; _roof(C, V)
        # 吊り看板（8m おき、左右交互。アーケードの向きに向けて両面）
        t = ta + 3.0; k = 0
        while t < tb - 2:
            sd = 1 if k % 2 else -1; o = sd * (hw - 1.0); txt = C.pick(SHOPS_A); col = C.pick([(0.92, 0.9, 0.84), (0.75, 0.12, 0.1), (0.12, 0.25, 0.5), (0.95, 0.82, 0.3), (0.2, 0.42, 0.28)])
            fg = (0.1, 0.1, 0.1) if sum(col) > 1.8 else (0.97, 0.96, 0.92)
            sid = C.sign(256, 96, "board", text=txt, bg=col, fg=fg)
            w2 = 0.75; z0, z1 = 4.3, 4.85
            for face in (1, -1):
                c = at(t + face * 0.02, o, 0)
                V = [(c[0] - nx * w2, c[1] - ny * w2, z0), (c[0] + nx * w2, c[1] + ny * w2, z0), (c[0] + nx * w2, c[1] + ny * w2, z1), (c[0] - nx * w2, c[1] - ny * w2, z1)]
                C.signquad(sid, V, facing=(ux * face, uy * face, 0.0))   # t+0.02 の面は +u（東）向き、t-0.02 の面は -u 向き
            C.gbegin(math.atan2(uy, ux)); c = at(t, o, 0)
            for s2 in (-0.6, 0.6): C.beam((c[0] + nx * s2, c[1] + ny * s2, z1), (c[0] + nx * s2, c[1] + ny * s2, zr0 - 0.1), 0.02, M, (0.3, 0.3, 0.3))
            C.gend("hi")
            t += C.rr(7, 9); k += 1
        # 門（区間の両端）：2本の柱と梁、商店街の名前の板（外向きと内向き）
        for tg, out in ((ta - 0.4, -1), (tb + 0.4, 1)):
            C.gbegin(math.atan2(ny, nx))
            for sd in (1, -1):
                p0 = at(tg, sd * (hw + 0.1), 0.0); C.box((p0[0], p0[1], 0.0), math.atan2(uy, ux), 0.5, 0.5, zr1 + 0.6, M, (0.55, 0.2, 0.16), 0.4)
            C.box(at(tg, 0.0, zr1 + 0.2)[:2] + (zr1 + 0.2,), math.atan2(uy, ux), 0.4, 2 * hw + 1.4, 0.4, M, (0.55, 0.2, 0.16), 0.4)
            C.gend("hi")
            sid = C.sign(768, 160, "board", text=name, bg=(0.12, 0.1, 0.09), fg=(0.98, 0.86, 0.45))
            for face in (1, -1):
                c = at(tg + face * 0.25, 0.0, 0)
                V = [(c[0] - nx * hw, c[1] - ny * hw, zr0 - 1.6), (c[0] + nx * hw, c[1] + ny * hw, zr0 - 1.6), (c[0] + nx * hw, c[1] + ny * hw, zr0 - 0.1), (c[0] - nx * hw, c[1] - ny * hw, zr0 - 0.1)]
                C.signquad(sid, V, facing=(ux * face, uy * face, 0.0))
        # のぼり・店先の台・自転車（店の前、帯の端から 0.6m）
        t = ta + 2.0
        while t < tb - 2:
            sd = C.pick((1, -1)); p = at(t, sd * (hw - 0.6), 0); r = C.R.random()
            from buildings import nobori, aboard, crates
            if r < 0.3: nobori(C, (p[0], p[1]), (ux, uy), C.pick(["大売出し", "営業中", "焼きたて", "ランチ", "甘味処", "テイクアウト", "やきとり"]))
            elif r < 0.55: aboard(C, (p[0], p[1]), (-nx * sd, -ny * sd), C.pick(["food", "retail", "svc"]))
            elif r < 0.75: crates(C, (p[0], p[1]), math.atan2(uy, ux))
            elif r < 0.85: bike(C, (p[0], p[1]), math.atan2(ny * sd, nx * sd) + C.rr(-0.2, 0.2))
            t += C.rr(3.5, 7)

def _roof(C, V):
    """アーケードの屋根の板：下向きの面（下から見える側を焼く）"""
    up = (V[1][0] - V[0][0]) * (V[2][1] - V[0][1]) - (V[1][1] - V[0][1]) * (V[2][0] - V[0][0])
    if up > 0: V = V[::-1]
    C.own(V, MI["corr"], (0.8, 0.8, 0.78), 0.6, "lo")
