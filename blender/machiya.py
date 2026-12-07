"""v6.16 試作（?map=fict3d）：町家・今どきの家・銭湯・コンビニ・コインパーキング・車・自転車（架空）
瓦屋根は、瓦の段（約 0.27m）と波（約 0.3m）を形で作る（1枚ずつの凹凸が分かる程度）
"""
import math
from citygen import MI, add, sub, mul, cross, norm, dot, Parent, tdir
from buildings import (Lotf, wall_frame, bar, sill, fill_sash, fill_door, fill_koshi, fill_mushiko, fill_wooddoor, fill_shop, fill_shutter,
                       downpipe, acunit, meter, bldg_box, roof_flat, tower, fascia, SASH, WALLT, SHOP, curtain)

WOOD = [(0.42, 0.30, 0.20), (0.36, 0.26, 0.18), (0.50, 0.40, 0.30), (0.55, 0.50, 0.44), (0.30, 0.22, 0.16), (0.62, 0.56, 0.48)]   # 新しめ〜色あせて銀色っぽい
KABE = [(0.90, 0.88, 0.82), (0.78, 0.68, 0.52), (0.62, 0.55, 0.45), (0.45, 0.44, 0.42), (0.86, 0.80, 0.68)]   # 漆喰・聚楽・土壁・鼠
KAWARA = [(0.36, 0.37, 0.40), (0.30, 0.31, 0.33), (0.42, 0.42, 0.43), (0.33, 0.33, 0.32)]

def kawara(C, P0, along, down, Wd, Ls, rho, tint, age=0.7, eave_drop=0.05, back=False):
    """瓦屋根の1面：P0＝棟側の端（左）、along＝棟に沿う向き（水平の単位ベクトル）、down＝軒へ下る向き（単位）、幅 Wd・長さ Ls
    chart は屋根の面1枚。瓦の凹凸（段と波）はその chart の中の面として焼く。返り値：Parent"""
    n = norm(cross(down, along))
    if n[2] < 0: n = mul(n, -1)
    ch = C.chart(Wd, Ls, rho)
    par = Parent(ch, P0, along, down, Wd, Ls)
    M = MI["roof"]
    if back:   # 裏の面：形は平らで絵だけ（見えにくいので軽くする）
        V = [P0, add(P0, mul(along, Wd)), add(add(P0, mul(along, Wd)), mul(down, Ls)), add(P0, mul(down, Ls))]
        C.face(V[::-1] if dot(cross(sub(V[1], V[0]), sub(V[2], V[0])), n) < 0 else V, M, tint, age, ch, [(0, 0), (Wd, 0), (Wd, Ls), (0, Ls)])
        return par
    wave = 0.3; prof = [0.0, 0.04, 0.018]   # 1つの波の高さ（丸い山と平ら）
    nx = max(1, int(round(Wd / wave))); xs = []; hs = []
    for i in range(nx):
        for k, h in enumerate(prof):
            xs.append((i + k / len(prof)) * Wd / nx); hs.append(h)
    xs.append(Wd); hs.append(0.0)
    course = 0.3; nc = max(1, int(round(Ls / course))); cl = Ls / nc; lip = 0.025
    def V3(x, y, h): return add(add(add(P0, mul(along, x)), mul(down, y)), mul(n, h))
    # 色ムラ：瓦ごとに少し明るさを変える（古い瓦の差し替え）
    # 棟に近い上の方（軒から 3.2m より上）は道から見えにくいので、平らな面に絵だけ（形を軽くする）
    c0 = max(0, nc - int(3.2 / cl))
    if c0 > 0:
        yt = c0 * cl; V = [V3(0, 0, 0.0), V3(Wd, 0, 0.0), V3(Wd, yt, 0.0), V3(0, yt, 0.0)]; LL = [(0, 0), (Wd, 0), (Wd, yt), (0, yt)]
        if dot(cross(sub(V[1], V[0]), sub(V[3], V[0])), n) < 0: V = V[::-1]; LL = LL[::-1]
        C.face(V, M, tint, age, ch, LL)
        for i in range(len(xs) - 1):   # 平らな面と最初の段のつなぎ
            C.det(par, [V3(xs[i], yt, 0.0), V3(xs[i + 1], yt, 0.0), V3(xs[i + 1], yt, hs[i + 1]), V3(xs[i], yt, hs[i])], M, tuple(v * 0.6 for v in tint), age)
    for c in range(c0, nc):
        y0, y1 = c * cl, (c + 1) * cl
        for i in range(len(xs) - 1):
            k = 1.0 + (C.R.random() - 0.5) * 0.08 if i % len(prof) == 0 else 1.0
            t = tuple(min(1, v * k) for v in tint)
            a = V3(xs[i], y0, hs[i]); b = V3(xs[i + 1], y0, hs[i + 1]); cc = V3(xs[i + 1], y1, hs[i + 1] + lip); d = V3(xs[i], y1, hs[i] + lip)
            V = [a, b, cc, d]; LL = [(xs[i], y0), (xs[i + 1], y0), (xs[i + 1], y1), (xs[i], y1)]
            if dot(cross(sub(b, a), sub(d, a)), n) < 0: V = V[::-1]; LL = LL[::-1]
            C.face(V, M, t, age, ch, LL)
            # 段（次の段との間の小さな垂直の面）
            if c < nc - 1:
                e = V3(xs[i], y1, hs[i]); f = V3(xs[i + 1], y1, hs[i + 1])
                C.det(par, [d, cc, f, e], M, tuple(v * 0.6 for v in tint), age)
    # 軒先（軒瓦の垂れ）
    for i in range(len(xs) - 1):
        a = V3(xs[i], Ls, hs[i] + lip); b = V3(xs[i + 1], Ls, hs[i + 1] + lip)
        C.det(par, [a, b, add(b, (0, 0, -eave_drop - 0.04)), add(a, (0, 0, -eave_drop - 0.04))], M, tuple(v * 0.9 for v in tint), age)
    return par

def ridge(C, a, b, par, tint, h=0.28, w=0.26):
    """棟（のし瓦を積んだ形と、上の丸い冠瓦）"""
    d = norm(sub(b, a)); side = norm(cross(d, (0, 0, 1)))
    for k in range(3):
        ww = w - k * 0.04; z = k * h / 3
        for s in (1, -1):
            p = add(add(a, mul(side, s * ww / 2)), (0, 0, z)); q = add(add(b, mul(side, s * ww / 2)), (0, 0, z))
            V = [p, q, add(q, (0, 0, h / 3)), add(p, (0, 0, h / 3))]
            C.det(par, V if s > 0 else [V[1], V[0], V[3], V[2]], MI["roof"], tuple(v * (0.85 + 0.05 * k) for v in tint), 0.8)
    C.cyl(add(a, (0, 0, h)), add(b, (0, 0, h)), 0.09, 6, MI["roof"], tint, 0.8, par=par, caps=True)
    # 鬼瓦（両端）
    for p in (a, b):
        C.box(add(p, (0, 0, 0.0)), math.atan2(d[1], d[0]), 0.12, 0.42, h + 0.3, MI["roof"], tuple(v * 0.8 for v in tint), 0.8, par=par)

def gable_roof(C, F, ze, depth, over, slope, rho, tint, ridge_along_u=True, front_detail=True, back_detail=False):
    """切妻屋根：棟は間口（u）に平行。ze＝軒の高さ、over＝軒の出、slope＝勾配（高さ/水平）"""
    hw = depth / 2; Ls = math.hypot(hw + over, (hw + over) * slope)
    zr = ze + hw * slope
    u = (F.u[0], F.u[1], 0.0); fr = (F.front[0], F.front[1], 0.0); bk = (F.n[0], F.n[1], 0.0)
    g = 0.25   # けらば（横）の出
    mid = F.P(-g, depth / 2); top = (mid[0], mid[1], zr)
    dfront = norm((fr[0], fr[1], -slope)); dback = norm((bk[0], bk[1], -slope))
    W = F.w + 2 * g
    # 表の面：P0 は棟の左端（左から右へ along＝u）
    pf = kawara(C, top, u, dfront, W, Ls, rho, tint, back=not front_detail)
    pb = kawara(C, add(top, mul(u, W)), mul(u, -1), dback, W, Ls, "lo" if not back_detail else rho, tint, back=not back_detail)
    ridge(C, top, add(top, mul(u, W)), pf, tint)
    # 破風・けらばの板
    for s0, sgn in ((0.0, -1), (W, 1)):
        p = add(top, mul(u, s0))
        for dd in (dfront, dback):
            q = add(p, mul(dd, Ls))
            C.beam(add(p, (0, 0, -0.06)), add(q, (0, 0, -0.06)), 0.1, MI["oldwood"], (0.3, 0.26, 0.22), 0.7, par=pf)
    # 妻壁（三角）
    return zr, pf, pb

def machiya(C, L):
    F = Lotf(L); R = C.R
    wood = C.pick(WOOD); kabe = C.pick(KABE); kw = C.pick(KAWARA); age = C.rr(0.4, 1.0)
    z1 = C.rr(2.9, 3.15)       # 1階の庇の付け根
    ze = z1 + C.rr(2.2, 2.7)   # 2階の軒
    modern = C.chance(0.28)    # 1階をアルミサッシにした町家・2階をトタンで覆った町家（継ぎ足し）
    tin2 = C.chance(0.18)
    # 1階の表：格子と戸口
    ent_w = C.rr(1.5, 1.9); ent_a = C.pick([0.35, F.w - ent_w - 0.35]) if F.w > 4.5 else 0.3
    ops1 = []
    ops1.append(dict(s0=ent_a, s1=ent_a + ent_w, z0=0.0, z1=2.15, d=0.18, fill=fill_wooddoor(wood), drip=False, rmat=MI["oldwood"], rtint=wood))
    ka, kb = (ent_a + ent_w + 0.35, F.w - 0.35) if ent_a < F.w / 2 else (0.35, ent_a - 0.35)
    if kb - ka > 0.8:
        if modern: ops1.append(dict(s0=ka, s1=kb, z0=0.75, z1=2.05, d=0.12, fill=fill_sash("slide", C.pick(SASH), grill=C.chance(0.7)), rmat=MI["oldwood"], rtint=wood))
        else: ops1.append(dict(s0=ka, s1=kb, z0=0.0 if C.chance(0.5) else 0.45, z1=2.15, d=0.16, fill=fill_koshi(wood), drip=False, rmat=MI["oldwood"], rtint=wood))
    A, B, N = F.P(0, 0), F.P(F.w, 0), F.front
    p1, W1 = C.wall(A, B, N, 0.0, z1, MI["oldwood"], wood, age, "hi", ops1)
    # 2階の表：虫籠窓（または今どきの窓）
    ops2 = []
    nwin = 1 if F.w < 6 else 2
    for j in range(nwin):
        ww = min(1.6, F.w / nwin - 0.9); a = (j + 0.5) * F.w / nwin - ww / 2; zz = z1 + 0.7
        if tin2 or C.chance(0.25): ops2.append(dict(s0=a, s1=a + ww, z0=zz, z1=min(ze - 0.25, zz + 1.0), d=0.1, fill=fill_sash("slide", C.pick(SASH))))
        else: ops2.append(dict(s0=a, s1=a + ww, z0=zz, z1=min(ze - 0.3, zz + 0.85), d=0.16, fill=fill_mushiko(MI["mortar"], kabe), rmat=MI["mortar"], rtint=kabe))
    m2 = MI["corr"] if tin2 else MI["mortar"]; t2 = C.pick([(0.55, 0.52, 0.48), (0.42, 0.45, 0.48), (0.6, 0.38, 0.28)]) if tin2 else kabe
    p2, W2 = C.wall(F.P(0, 0.35), F.P(F.w, 0.35), N, z1, ze, m2, t2, age, "hi", ops2)
    # 1階の庇（瓦）と、2階の壁の足元
    Lf, Wf = wall_frame(A, B, N)
    hz = z1 + 0.08; hd = C.rr(0.85, 1.05)
    dd = norm((N[0], N[1], -0.42)); Ls = math.hypot(hd, hd * 0.42)
    hp = kawara(C, (A[0] - F.u[0] * 0.15 + N[0] * -0.35, A[1] - F.u[1] * 0.15 + N[1] * -0.35, hz + 0.35 * 0.42), (F.u[0], F.u[1], 0.0), dd, F.w + 0.3, Ls + 0.35 * 1.08, "hi", kw)
    # 腕木（庇を支える木）
    for x in [0.15] + ([F.w / 2] if F.w > 6 else []) + [F.w - 0.15]:
        C.beam(Wf(x, z1 - 0.05, 0.0), Wf(x, z1 - 0.05, hd - 0.1), 0.09, MI["oldwood"], wood, age, par=p1)
    C.beam(Wf(-0.1, z1 - 0.02, hd - 0.12), Wf(F.w + 0.1, z1 - 0.02, hd - 0.12), 0.08, MI["oldwood"], wood, age, par=p1)
    # 2階の壁の下（庇の上に見える下見板）
    C.own([F.P(0, 0.35) + (z1,), F.P(F.w, 0.35) + (z1,), F.P(F.w, 0.0) + (z1,), F.P(0, 0.0) + (z1,)], MI["oldwood"], wood, age, "lo")
    # 犬矢来（格子の前の、竹の曲がった柵）
    if not modern and C.chance(0.6):
        a, b = (ka, kb) if kb - ka > 0.8 else (0.3, F.w - 0.3)
        if b - a > 0.8:
            prof = [(0.0, 0.0), (0.18, 0.05), (0.32, 0.18), (0.42, 0.4), (0.46, 0.7), (0.47, 0.95)]
            bam = (0.52, 0.42, 0.28) if C.chance(0.5) else (0.33, 0.26, 0.18)
            nb = int((b - a) / 0.05)
            for k in range(len(prof) - 1):
                (t0, z0), (t1, z1b) = prof[k], prof[k + 1]
                C.det(p1, [Wf(a, z1b, 0.47 - t1 + 0.0), Wf(b, z1b, 0.47 - t1), Wf(b, z0, 0.47 - t0), Wf(a, z0, 0.47 - t0)][::-1], MI["cedar"], bam, 0.7)
            for z in (0.35, 0.8):
                bar(C, Wf, p1, a, b, z, z + 0.03, 0.0, 0.47 - [t for t, zz in prof if zz >= z][0] + 0.03, MI["oldwood"], (0.15, 0.12, 0.1), sides=False)
    # のれん・提灯（店をしている町家）
    if C.chance(0.35):
        sid = C.sign(256, 160, "noren", text=C.pick(["そば", "茶", "米", "酒", "菓子", "あんみつ", "古書", "よろず"]), bg=C.pick([(0.15, 0.2, 0.35), (0.12, 0.12, 0.12), (0.5, 0.2, 0.12), (0.85, 0.8, 0.7)]))
        a = ent_a + 0.05; b = ent_a + ent_w - 0.05
        C.signquad(sid, [Wf(a, 1.35, 0.25), Wf(b, 1.35, 0.25), Wf(b, 2.12, 0.25), Wf(a, 2.12, 0.25)], par=p1, facing=tdir(Wf))
        C.cyl(Wf(a - 0.1, 2.14, 0.25), Wf(b + 0.1, 2.14, 0.25), 0.015, 4, MI["metal"], (0.2, 0.2, 0.2), par=p1, caps=False)
    else:
        # 表札・郵便受け・電気のメーター
        meter(C, Wf, p1, C.pick([0.2, F.w - 0.2]), 1.4)
    # 横と裏の壁：漆喰・トタン張り（色あせ・さび）
    side = C.pick([(MI["corr"], (0.55, 0.45, 0.38)), (MI["corr"], (0.5, 0.5, 0.48)), (MI["mortar"], kabe), (MI["oldwood"], wood)])
    for (a, b, Nn, rho) in ((F.P(F.w, 0.0), F.P(F.w, F.d), F.u, "mid"), (F.P(0, F.d), F.P(0, 0), (-F.u[0], -F.u[1]), "mid"), (F.P(F.w, F.d), F.P(0, F.d), F.n, "lo")):
        ps, Ws = C.wall(a, b, Nn, 0.0, ze, side[0], side[1], age, rho)
        if ps is not None and rho == "mid" and C.chance(0.4):
            Ls2, Ws2 = wall_frame(a, b, Nn); downpipe(C, Ws2, ps, C.rr(0.4, Ls2 - 0.4), 0.0, ze, col=(0.4, 0.36, 0.3))
    # 屋根（切妻・平入り）と妻壁の三角
    zr, pf, pb = gable_roof(C, Lotf(type("L", (), dict(A=F.P(0, 0.35), u=F.u, n=F.n, w=F.w, d=F.d - 0.35))()), ze, F.d - 0.35, 0.6, C.rr(0.42, 0.5), "mid", kw)
    for (x, Nn) in ((F.w, F.u), (0.0, (-F.u[0], -F.u[1]))):
        a = F.P(x, 0.35); b = F.P(x, F.d); m = F.P(x, 0.35 + (F.d - 0.35) / 2)
        V = [(a[0], a[1], ze), (b[0], b[1], ze), (m[0], m[1], zr - 0.05)]
        if dot(cross(sub(V[1], V[0]), sub(V[2], V[0])), (Nn[0], Nn[1], 0)) < 0: V = V[::-1]
        C.own(V, side[0], side[1], age, "lo")
    # 2階の表の壁と庇の間（下屋の上の小屋根の裏の暗がり）は省略

def house(C, L):
    """今どきの家（2〜3階）：サイディングかモルタル、面格子・霧よけの窓、庇つきの玄関、屋根は切妻か片流れか平ら"""
    F = Lotf(L); nF = L.nF or 2; fh = C.rr(2.75, 2.95); H = nF * fh + 0.3
    m = C.pick(["beige", "mortar", "mortar", "corr", "stile"]); tint = C.pick(WALLT.get(m, [(0.85, 0.85, 0.85)])); age = C.rr(0.2, 0.8); sash = C.pick(SASH)
    if m == "corr": tint = C.pick([(0.45, 0.48, 0.5), (0.3, 0.3, 0.3), (0.75, 0.72, 0.66), (0.42, 0.4, 0.36)])
    ops = []
    da = C.pick([0.4, F.w - 1.4]) if F.w > 3 else 0.3
    ops.append(dict(s0=da, s1=da + 0.95, z0=0.15, z1=2.2, d=0.15, fill=fill_door(col=C.pick([(0.35, 0.28, 0.22), (0.5, 0.5, 0.48), (0.2, 0.2, 0.22)])), drip=False))
    for k in range(nF):
        z = k * fh + 0.3
        for j in range(1 if F.w < 6 else 2):
            ww = C.pick([0.8, 1.2, 1.6]); a = (j + 0.5) * F.w / (1 if F.w < 6 else 2) - ww / 2
            if k == 0 and abs(a + ww / 2 - (da + 0.475)) < ww / 2 + 0.7: continue
            hh = C.pick([0.9, 1.1, 1.3]) if k == 0 else C.pick([1.1, 1.3, 2.0])
            z0 = z + (0.9 if hh < 2 else 0.05)
            ops.append(dict(s0=a, s1=a + ww, z0=z0, z1=min(z0 + hh, z + fh - 0.25), d=0.1, fill=fill_sash("slide", sash, grill=k == 0 and C.chance(0.7), kiri=C.chance(0.5))))
    out = bldg_box(C, F, H, (MI[m], tint, age), "hi" if not L.alley else "hi", {"front_ops": ops, "left_mat": (MI[m], tint), "right_mat": (MI[m], tint), "back_mat": (MI[m], tint), "rho_left": "mid", "rho_right": "mid"})
    p1, W1, p2, W2, A, B, N = out["front"]
    if p1 is not None:
        Lf, Wf = wall_frame(A, B, N)
        # 玄関の庇
        bar(C, Wf, p1, da - 0.3, da + 1.25, 2.4, 2.48, 0.0, 0.9, MI["metal"], (0.6, 0.6, 0.58))
        meter(C, Wf, p1, da + 1.45 if da < F.w / 2 else da - 0.45, 1.2)
        downpipe(C, Wf, p1, C.pick([0.12, Lf - 0.12]), 0.0, H, col=C.pick([(0.6, 0.6, 0.58), (0.3, 0.3, 0.3), (0.5, 0.45, 0.38)]))
        if C.chance(0.6): acunit(C, Wf, p1, C.rr(0.8, Lf - 0.8), 0.15, bracket=False)
        # 表札
        sid = C.sign(64, 32, "plate", text=C.pick(["柏木", "白石", "月岡", "小槌", "鈴木", "笹本", "藤森", "夜長", "朝霧", "椿"]), bg=(0.85, 0.82, 0.75), fg=(0.1, 0.1, 0.1))
        C.signquad(sid, [Wf(da + 1.05, 1.5, 0.02), Wf(da + 1.3, 1.5, 0.02), Wf(da + 1.3, 1.62, 0.02), Wf(da + 1.05, 1.62, 0.02)], par=p1, facing=tdir(Wf))
    r = C.R.random()
    if r < 0.6:
        gable_roof(C, Lotf(type("L", (), dict(A=F.P(0, 0), u=F.u, n=F.n, w=F.w, d=F.d))()), H, F.d, 0.45, C.rr(0.35, 0.5), "mid", C.pick([(0.22, 0.24, 0.27), (0.35, 0.25, 0.2), (0.3, 0.32, 0.3), (0.18, 0.2, 0.25)]), front_detail=False)
        for (x, Nn) in ((F.w, F.u), (0.0, (-F.u[0], -F.u[1]))):
            a = F.P(x, 0); b = F.P(x, F.d); mm = F.P(x, F.d / 2); zr = H + F.d / 2 * 0.42
            V = [(a[0], a[1], H), (b[0], b[1], H), (mm[0], mm[1], zr - 0.05)]
            if dot(cross(sub(V[1], V[0]), sub(V[2], V[0])), (Nn[0], Nn[1], 0)) < 0: V = V[::-1]
            C.own(V, MI[m], tint, age, "lo")
    else:
        roof_flat(C, F, H, para=(0.5, 0.15), mat=MI[m], tint=tint, eq=False)

def sento(C, L):
    """銭湯「月見湯」（架空。v6.25 から名前は敷地の name。F2 は「狐火湯」）：妻入りの大きな瓦屋根、正面の唐破風風の入口、のれん「ゆ」、高い煙突"""
    F = Lotf(L); age = 0.8; kw = (0.32, 0.33, 0.35)
    H = 6.2; wood = (0.38, 0.27, 0.18)
    ops = [dict(s0=F.w / 2 - 1.4, s1=F.w / 2 + 1.4, z0=0.0, z1=2.4, d=0.4, fill=fill_wooddoor(wood), drip=False, rmat=MI["oldwood"], rtint=wood)]
    for a in (1.2, F.w - 2.6):
        ops.append(dict(s0=a, s1=a + 1.4, z0=1.0, z1=2.2, d=0.15, fill=fill_koshi(wood)))
    for a in (2.0, F.w - 3.8):
        ops.append(dict(s0=a, s1=a + 1.8, z0=3.6, z1=5.2, d=0.15, fill=fill_sash("slide", (0.3, 0.26, 0.21), cur=(0.5, 0.48, 0.42))))
    out = bldg_box(C, F, H, (MI["stile"], (0.95, 0.93, 0.88), age), "hi", {"front_ops": ops, "left_mat": (MI["mortar"], (0.85, 0.83, 0.78)), "right_mat": (MI["mortar"], (0.85, 0.83, 0.78)), "back_mat": (MI["mortar"], (0.8, 0.8, 0.78))})
    # 妻入りの屋根：棟は奥行き方向（u を n に置き換えた区画で作る）
    G = Lotf(type("L", (), dict(A=F.P(F.w, 0), u=F.n, n=(-F.u[0], -F.u[1]), w=F.d, d=F.w))())
    zr, pf, pb = gable_roof(C, G, H, F.w, 0.7, 0.55, "hi", kw, front_detail=True, back_detail=True)
    # 正面の三角の妻壁と看板
    a = F.P(0, 0); b = F.P(F.w, 0); m = F.P(F.w / 2, 0)
    V = [(a[0], a[1], H), (b[0], b[1], H), (m[0], m[1], zr - 0.05)]
    N = F.front
    if dot(cross(sub(V[1], V[0]), sub(V[2], V[0])), (N[0], N[1], 0)) < 0: V = V[::-1]
    pg = C.own(V, MI["mortar"], (0.9, 0.88, 0.82), age, "hi")
    Lf, Wf = wall_frame(F.P(0, 0), F.P(F.w, 0), N)
    sid = C.sign(512, 192, "board", text=L.get("name") or "月見湯", bg=(0.25, 0.17, 0.1), fg=(0.95, 0.9, 0.78))
    C.signquad(sid, [Wf(F.w / 2 - 2.0, H + 0.4, 0.06), Wf(F.w / 2 + 2.0, H + 0.4, 0.06), Wf(F.w / 2 + 2.0, H + 1.9, 0.06), Wf(F.w / 2 - 2.0, H + 1.9, 0.06)], par=pg, facing=tdir(Wf))
    p1 = out["front"][0]
    # 入口の唐破風風の庇（中央が持ち上がった曲線の瓦屋根を、細かく折って作る）
    cx = F.w / 2; hw = 2.1; zc = 3.0
    segs = 8; prev = None
    for k in range(segs + 1):
        x = -hw + 2 * hw * k / segs; zz = zc + 0.55 * math.cos(math.pi * x / (2 * hw)) ** 2 - 0.15 * (abs(x) / hw) ** 3
        cur = (Wf(cx + x, zz, 0.0), Wf(cx + x, zz - 0.2, 1.4))
        if prev:
            C.det(p1, [prev[0], cur[0], cur[1], prev[1]], MI["roof"], kw, 0.7)
            C.det(p1, [prev[1], cur[1], add(cur[1], (0, 0, -0.25)), add(prev[1], (0, 0, -0.25))], MI["oldwood"], (0.3, 0.22, 0.15), 0.7)
        prev = cur
    for x in (cx - hw + 0.15, cx + hw - 0.15): bar(C, Wf, p1, x - 0.1, x + 0.1, 0.0, zc - 0.1, 1.2, 1.4, MI["oldwood"], wood)
    sid = C.sign(256, 160, "noren", text="ゆ", bg=(0.15, 0.22, 0.42))
    C.signquad(sid, [Wf(cx - 1.3, 1.45, 0.42), Wf(cx + 1.3, 1.45, 0.42), Wf(cx + 1.3, 2.38, 0.42), Wf(cx - 1.3, 2.38, 0.42)], par=p1, facing=tdir(Wf))
    # 煙突（裏手）
    p = F.P(F.w * 0.7, F.d - 2.0)
    C.cyl((p[0], p[1], 0.0), (p[0], p[1], 19.0), 0.75, 16, MI["conc"], (0.62, 0.58, 0.54), 0.9, r2=0.55, rho="mid")
    for z in (6.0, 12.0, 18.0): C.cyl((p[0], p[1], z), (p[0], p[1], z + 0.3), 0.8 - z * 0.012, 16, MI["metal"], (0.3, 0.3, 0.3), 0.9, own=False)
    sid = C.sign(64, 512, "chimney", text=L.get("name") or "月見湯")
    d = norm((F.front[0], F.front[1], 0)); r = 0.76 - 9 * 0.011; c = add((p[0], p[1], 0), mul(d, r + 0.02)); t = (-d[1], d[0], 0)
    C.signquad(sid, [add(c, add(mul(t, -0.35), (0, 0, 8.0))), add(c, add(mul(t, 0.35), (0, 0, 8.0))), add(c, add(mul(t, 0.35), (0, 0, 13.5))), add(c, add(mul(t, -0.35), (0, 0, 13.5)))][::-1] if False else
                [add(c, add(mul(t, 0.35), (0, 0, 8.0))), add(c, add(mul(t, -0.35), (0, 0, 8.0))), add(c, add(mul(t, -0.35), (0, 0, 13.5))), add(c, add(mul(t, 0.35), (0, 0, 13.5)))], facing=d)

def conbini(C, L):
    """角のコンビニ「ヨミセマート」（架空）：1階は2面ガラス、上はマンション"""
    F = Lotf(L); nF = L.nF or 6; gf = 4.2; fh = 2.95; H = gf + (nF - 1) * fh; age = 0.4
    tint = (0.92, 0.9, 0.86); sash = SASH[0]
    def glass_ops(w):
        return [dict(s0=0.5, s1=w - 0.5, z0=0.0, z1=3.0, d=0.3, fill=fill_shop(cur=(0.78, 0.78, 0.74), mull=(0.85, 0.85, 0.84)), drip=False, rmat=MI["metal"], rtint=(0.8, 0.8, 0.8))]
    front = glass_ops(F.w); left = glass_ops(F.d)
    for k in range(1, nF):
        z = gf + (k - 1) * fh
        for j in range(3):
            a = 0.6 + j * (F.w - 1.2) / 3
            front.append(dict(s0=a + 0.4, s1=a + (F.w - 1.2) / 3 - 0.4, z0=z + 0.8, z1=z + 2.2, d=0.15, fill=fill_sash("slide", sash, kiri=False)))
        for j in range(2):
            a = 1.0 + j * (F.d - 2.0) / 2
            left.append(dict(s0=a + 0.6, s1=a + (F.d - 2.0) / 2 - 0.6, z0=z + 0.9, z1=z + 2.0, d=0.12, fill=fill_sash("slide", sash, grill=True)))
    out = bldg_box(C, F, H, (MI["tileS"], tint, age), "hi", {"front_ops": front, "left_ops": left, "z_split": gf + fh * 2, "rho_left": "hi"})
    for nm, w in (("front", F.w), ("left", F.d)):
        p1, W1, p2, W2, A, B, N = out[nm]; Lw, Ww = wall_frame(A, B, N)
        # 看板の帯（店の色：えんじと生成り。実在の店に似せない）
        bar(C, Ww, p1, 0.0, Lw, 3.0, 4.0, 0.0, 0.25, MI["metal"], (0.96, 0.95, 0.9))
        sid = C.sign(1024, 96, "conbini", text="ヨミセマート")
        C.signquad(sid, [Ww(0.2, 3.05, 0.255), Ww(Lw - 0.2, 3.05, 0.255), Ww(Lw - 0.2, 3.95, 0.255), Ww(0.2, 3.95, 0.255)], par=p1, facing=tdir(Ww))
    roof_flat(C, F, H, big=True)

def parking(C, L):
    """コインパーキング「パークあかり」（架空）：舗装・白線・車止め・ロック板・精算機・看板の柱・車"""
    F = Lotf(L); M = MI["metal"]
    poly = [F.P(0, 0) + (0.03,), F.P(F.w, 0) + (0.03,), F.P(F.w, F.d) + (0.03,), F.P(0, F.d) + (0.03,)]
    par = C.own(poly, MI["patch"], (0.85, 0.85, 0.86), 0.7, "hi")
    ns = max(2, int(F.w / 2.5)); sw = F.w / ns
    Lf, Wf = wall_frame(F.P(0, F.d), F.P(F.w, F.d), F.n)   # 奥の線から手前へ（t は奥へ正）
    def G(a, t, z=0.04): p = F.P(a, t); return (p[0], p[1], z)
    for k in range(ns + 1):
        a = k * sw; C.det(par, [G(a - 0.06, F.d - 5.2), G(a + 0.06, F.d - 5.2), G(a + 0.06, F.d - 0.3), G(a - 0.06, F.d - 0.3)][::-1], MI["mortar"], (0.85, 0.85, 0.82), 0.8)
    yaw = math.atan2(F.u[1], F.u[0])
    for k in range(ns):
        a = (k + 0.5) * sw
        for x in (-0.55, 0.55):
            p = F.P(a + x, F.d - 1.0); C.box((p[0], p[1], 0.03), yaw, 0.6, 0.15, 0.12, MI["conc"], (0.9, 0.88, 0.3) if C.chance(0.3) else (0.75, 0.75, 0.72), 0.8, par=par)
        p = F.P(a, F.d - 2.6); C.box((p[0], p[1], 0.03), yaw, 0.9, 0.5, 0.05, M, (0.25, 0.25, 0.25), 0.7, par=par)
        sid = C.sign(64, 64, "num", text=str(k + 1)); q = F.P(a - 0.2, F.d - 4.4)
        C.signquad(sid, [G(a - 0.25, F.d - 4.6, 0.045), G(a + 0.25, F.d - 4.6, 0.045), G(a + 0.25, F.d - 4.1, 0.045), G(a - 0.25, F.d - 4.1, 0.045)][::-1], par=par, facing=(0.0, 0.0, 1.0))
        if C.chance(0.55): car(C, F.P(a, F.d - 2.6), yaw + math.pi / 2 + (math.pi if C.chance(0.5) else 0), 0.03)
    # 精算機
    p = F.P(0.6, 0.8); C.gbegin(yaw + math.pi)
    C.cbox((p[0], p[1], 0.03), yaw + math.pi, 0.55, 0.45, 1.45, 0.04, M, (0.9, 0.88, 0.8))
    C.gend("hi")
    sid = C.sign(64, 96, "payfront")
    Lp, Wp = wall_frame(F.P(0.6 - 0.27, 0.8 - 0.23), F.P(0.6 + 0.27, 0.8 - 0.23), F.front)
    C.signquad(sid, [Wp(0.03, 0.5, 0.005), Wp(0.51, 0.5, 0.005), Wp(0.51, 1.4, 0.005), Wp(0.03, 1.4, 0.005)], facing=tdir(Wp))
    # 看板の柱（P・料金）
    p = F.P(F.w - 0.5, 0.4)
    C.cyl((p[0], p[1], 0.0), (p[0], p[1], 5.2), 0.07, 8, M, (0.7, 0.7, 0.7), 0.6)
    C.gbegin(yaw)
    C.box((p[0], p[1], 3.6), yaw, 1.2, 0.18, 1.5, M, (0.95, 0.95, 0.95))
    C.gend("hi")
    sid = C.sign(256, 320, "parkP", text="パークあかり")
    Lp, Wp = wall_frame(F.P(F.w - 1.1, 0.31), F.P(F.w + 0.1, 0.31), F.front)
    C.signquad(sid, [Wp(0.02, 3.62, 0.0), Wp(1.18, 3.62, 0.0), Wp(1.18, 5.08, 0.0), Wp(0.02, 5.08, 0.0)], facing=tdir(Wp))
    # 奥と横のフェンス（低いブロック塀と、ネットの代わりの横桟）
    for (a, b, Nn) in ((F.P(F.w, F.d), F.P(0, F.d), F.n), (F.P(F.w, 0.3), F.P(F.w, F.d), F.u)):
        pw, Ww = C.wall(a, b, (-Nn[0], -Nn[1]), 0.0, 0.6, MI["conc"], (0.72, 0.72, 0.7), 0.9, "mid")
        C.wall(b, a, Nn, 0.0, 0.6, MI["conc"], (0.72, 0.72, 0.7), 0.9, "lo")

def car(C, p, yaw, z0=0.0):
    """乗用車（軽自動車〜小型車）：断面の形を幅方向に押し出し、角を丸め、窓・タイヤ・灯火を付ける"""
    col = C.pick([(0.92, 0.92, 0.9), (0.12, 0.12, 0.13), (0.6, 0.62, 0.64), (0.55, 0.1, 0.1), (0.25, 0.3, 0.4), (0.85, 0.82, 0.72), (0.35, 0.4, 0.33)])
    L = C.rr(3.4, 4.3); Wd = C.rr(1.48, 1.7); Hh = C.rr(1.45, 1.75)
    # 横から見た形（前→後ろ、(x, z)）
    hood = 0.75 if L < 3.6 else 1.05
    prof = [(0.0, 0.32), (0.05, 0.62), (0.2, 0.78), (hood, 0.9), (hood + 0.6, Hh - 0.05), (hood + 0.75, Hh), (L - 0.35, Hh), (L - 0.15, Hh - 0.15), (L - 0.02, 0.85), (L, 0.32)]
    cs, sn = math.cos(yaw), math.sin(yaw)
    def P(x, y, z): x -= L / 2; return (p[0] + cs * x - sn * y, p[1] + sn * x + cs * y, z0 + z)
    C.gbegin(yaw)
    M = MI["metal"]
    hw = Wd / 2
    inset = lambda z: 0.0 if z < 0.95 else 0.12 * (z - 0.95) / max(0.01, Hh - 0.95)
    for i in range(len(prof) - 1):
        (x0, zz0), (x1, zz1) = prof[i], prof[i + 1]
        glass = i in (4, 7)
        mat, t = (MI["glass"], (0.06, 0.07, 0.08)) if glass else (M, col)
        # 上面
        C.face([P(x0, -hw + inset(zz0), zz0), P(x1, -hw + inset(zz1), zz1), P(x1, hw - inset(zz1), zz1), P(x0, hw - inset(zz0), zz0)][::-1], mat, t, 0.3, None, None)
    # 側面（下半分は車体、上は窓）
    for sgn in (1, -1):
        y = sgn * hw
        low = [P(x, y - sgn * inset(z), z) for x, z in [(0.0, 0.32), (L, 0.32), (L, 0.85), (L - 0.02, 0.9), (hood, 0.9), (0.05, 0.62)]]
        C.face(low if sgn < 0 else low[::-1], M, col, 0.3, None, None)
        win = [P(hood + 0.65, y - sgn * 0.1, 0.95), P(L - 0.25, y - sgn * 0.1, 0.95), P(L - 0.3, y - sgn * 0.12, Hh - 0.12), P(hood + 0.8, y - sgn * 0.12, Hh - 0.12)]
        C.face(win if sgn < 0 else win[::-1], MI["glass"], (0.05, 0.06, 0.07), 0.3, None, None)
        top = [P(hood, y, 0.9), P(L - 0.02, y, 0.9), P(L - 0.25, y - sgn * 0.1, 0.95), P(hood + 0.65, y - sgn * 0.1, 0.95)]
        C.face(top if sgn < 0 else top[::-1], M, col, 0.3, None, None)
        # タイヤ
        for x in (0.7, L - 0.65):
            C.cyl(P(x, y - sgn * 0.05, 0.3), P(x, y + sgn * 0.02, 0.3), 0.29, 10, M, (0.07, 0.07, 0.07), 0.6, own=False)
            C.cyl(P(x, y + sgn * 0.02, 0.3), P(x, y + sgn * 0.025, 0.3), 0.18, 8, M, (0.6, 0.6, 0.6), 0.4, own=False)
        # 灯火
        C.box(P(0.02, y - sgn * 0.25, 0.68), yaw, 0.04, 0.3, 0.12, M, (0.95, 0.95, 0.9), skip=("-z",))
        C.box(P(L - 0.01, y - sgn * 0.22, 0.72), yaw, 0.04, 0.25, 0.14, M, (0.7, 0.08, 0.06), skip=("-z",))
    # 前後の面
    C.face([P(0.0, -hw, 0.32), P(0.0, hw, 0.32), P(0.05, hw, 0.62), P(0.05, -hw, 0.62)], M, col, 0.3, None, None)
    C.face([P(L, hw, 0.32), P(L, -hw, 0.32), P(L, -hw, 0.85), P(L, hw, 0.85)], M, col, 0.3, None, None)
    C.box(P(0.0, 0.0, 0.25), yaw, 0.06, Wd + 0.02, 0.12, M, (0.15, 0.15, 0.15))
    C.box(P(L, 0.0, 0.25), yaw, 0.06, Wd + 0.02, 0.12, M, (0.15, 0.15, 0.15))
    C.gend("hi")

def scooter(C, p, yaw):
    """v6.18：原付スクーター（ローポリ）。車輪2つ、足元の床、前の覆い、座席、ハンドル、後ろの箱"""
    col = C.pick([(0.9, 0.9, 0.88), (0.12, 0.12, 0.13), (0.7, 0.1, 0.1), (0.2, 0.35, 0.55), (0.85, 0.75, 0.45), (0.55, 0.6, 0.55)])
    cs, sn = math.cos(yaw), math.sin(yaw); M = MI["metal"]
    def P(x, z, y=0.0): return (p[0] + cs * x - sn * y, p[1] + sn * x + cs * y, z)
    C.gbegin(yaw)
    for cx in (-0.62, 0.6):
        C.cyl(P(cx, 0.24, -0.06), P(cx, 0.24, 0.06), 0.24, 10, M, (0.07, 0.07, 0.07), 0.6, own=False)
    C.box(P(-0.05, 0.25), yaw, 0.8, 0.3, 0.12, M, col, 0.4)                       # 足元の床
    C.cbox(P(-0.45, 0.32), yaw, 0.7, 0.34, 0.42, 0.06, M, col, 0.4)              # 後ろの胴
    C.box(P(-0.42, 0.74), yaw, 0.66, 0.3, 0.1, M, (0.1, 0.1, 0.1), 0.5)          # 座席
    C.cbox(P(0.42, 0.25), yaw, 0.22, 0.36, 0.72, 0.05, M, col, 0.4)              # 前の覆い
    C.beam(P(0.5, 0.95), P(0.56, 0.55), 0.05, M, (0.3, 0.3, 0.3))
    C.beam(P(0.5, 0.98, -0.32), P(0.5, 0.98, 0.32), 0.03, M, (0.15, 0.15, 0.15))  # ハンドル
    C.box(P(0.6, 0.62), yaw, 0.06, 0.2, 0.12, M, (0.95, 0.95, 0.85), 0.3)       # 前の灯り
    if C.chance(0.5): C.cbox(P(-0.78, 0.8), yaw, 0.34, 0.34, 0.3, 0.04, M, C.pick([(0.85, 0.85, 0.82), (0.15, 0.15, 0.15), (0.6, 0.1, 0.1)]), 0.4)   # 後ろの箱
    C.gend("mid")

def bike(C, p, yaw):
    """自転車（ママチャリ）：車輪（輪の管）、フレーム、かご、サドル、ハンドル"""
    col = C.pick([(0.85, 0.85, 0.85), (0.1, 0.1, 0.12), (0.5, 0.1, 0.1), (0.2, 0.3, 0.45), (0.85, 0.75, 0.5)])
    cs, sn = math.cos(yaw), math.sin(yaw)
    z0 = p[2] if len(p) > 2 else 0.0
    def P(x, z, y=0.0): return (p[0] + cs * x - sn * y, p[1] + sn * x + cs * y, z + z0)
    M = MI["metal"]; r = 0.33
    C.gbegin(yaw)
    for cx in (-0.55, 0.55):
        n = 12
        for k in range(n):
            a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
            C.beam(P(cx + r * math.cos(a0), r + r * math.sin(a0)), P(cx + r * math.cos(a1), r + r * math.sin(a1)), 0.035, M, (0.08, 0.08, 0.08))
        C.beam(P(cx, r, -0.04), P(cx, r, 0.04), 0.06, M, (0.6, 0.6, 0.6))
    for a, b in (((-0.55, r), (-0.05, 0.72)), ((-0.05, 0.72), (0.45, 0.9)), ((0.45, 0.9), (0.55, r)), ((-0.55, r), (0.0, 0.36)), ((0.0, 0.36), (-0.05, 0.72)), ((0.0, 0.36), (0.45, 0.9))):
        C.beam(P(*a), P(*b), 0.035, M, col)
    C.beam(P(-0.08, 0.72), P(-0.1, 0.92), 0.03, M, (0.6, 0.6, 0.6)); C.box(P(-0.12, 0.92), yaw, 0.26, 0.12, 0.06, M, (0.1, 0.1, 0.1))
    C.beam(P(0.45, 0.9), P(0.42, 1.05), 0.03, M, (0.6, 0.6, 0.6)); C.beam(P(0.38, 1.05, -0.28), P(0.38, 1.05, 0.28), 0.025, M, (0.6, 0.6, 0.6))
    C.box(P(0.68, 0.82), yaw, 0.32, 0.38, 0.24, M, (0.55, 0.55, 0.55), top=False)
    C.gend("hi")

def build_all(C, lay):
    from street import streets
    tw = 0
    for L in lay["lots"]:
        t = L["type"]
        if t == "filler":
            # 道から遠い（見えない）すき間の建物は作らない
            cx = sum(p[0] for p in L["poly"]) / 4; cy = sum(p[1] for p in L["poly"]) / 4
            from layout import EDGES, band_out
            if min(band_out(e, cx, cy) for e in EDGES) > 26: continue
            tower(C, L, "filler")
        elif t == "machiya": machiya(C, L)
        elif t == "house": house(C, L)
        elif t == "sento": sento(C, L)
        elif t == "conbini": conbini(C, L)
        elif t == "parking": parking(C, L)
        else: tower(C, L, t)
    from layout import MAPJS
    if MAPJS:
        from street import streets_map; streets_map(C, lay, MAPJS)   # v6.25：マップの JSON の道（F2 など）
    else: streets(C, lay)
