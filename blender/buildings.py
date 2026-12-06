"""v6.16 試作（?map=fict3d）：建物を組み立てる（citygen.City に面を足す）。看板・店名はすべて架空
- 表（道に面した壁）：窓は開口＋見込み＋ガラス＋サッシ＋水切り。1階は店先（ガラス・シャッター・テント・看板）
- 横と裏：配管・雨どい・室外機・非常階段・継ぎ目・小窓。高さ・奥行き・壁の位置は少しずつずらす
"""
import math
from citygen import MI, MATS, hexc, add, sub, mul, Parent, tdir, sdir
from layout import BLM, BLD, NA, NB, ALLEY, AHW, MAIN, MID

SHOP = {
    "bar": ["スナック 夜鷹", "スナック 澪", "BAR 月の舟", "ラウンジ 白檀", "BAR しじま", "スナック 小夜", "クラブ 蘭奢", "スナック ゆうがお", "BAR 青時雨", "パブ 夜長"],
    "food": ["居酒屋 ほたる火", "炉端 灯", "焼鳥 とりかご", "らーめん 鬼灯", "中華 紅蓮亭", "おばんざい 菫", "串揚げ 小槌", "寿司 汐見", "うどん 箔", "餃子 銀杏屋", "カレー ひぐらし", "定食 まどろみ", "割烹 石蕗"],
    "svc": ["カラオケ ねこまた", "麻雀 白檀荘", "整骨院 たちばな", "歯科 かえで", "質 月見屋", "英会話 ハルニレ", "占い 星読み", "司法書士 柏木", "漫画喫茶 ヨルノマド", "囲碁 烏鷺会", "美容室 しずく", "鍼灸 ひだまり"],
    "office": ["朧辻ビル", "第二白鷺ビル", "鈴虫町会館", "笹舟ビルヂング", "月見第一ビル", "夜鷹ビル", "白檀ビル", "藍染ビル", "小槌ビル", "柊ビル"],
    "mansion": ["メゾン朧", "ハイツ鈴虫", "コーポ笹舟", "グランシャトー白鷺", "ヴィラ月見", "サンハイム柊", "ロイヤル藍", "パレス夜長"],
    "retail": ["文具 ささき", "古書 雨宿り", "茶舗 しじま園", "和菓子 月乃", "履物 はなお", "酒店 たちばな", "薬局 ひいらぎ", "花屋 すずらん", "金物 かねまつ", "クリーニング 白鷺", "時計 秒針堂", "眼鏡 ことり"],
}
SASH = [(0.74, 0.75, 0.74), (0.62, 0.63, 0.62), (0.30, 0.26, 0.21), (0.20, 0.19, 0.18)]   # アルミ（銀・つや消し・ブロンズ・黒）
WALLT = {   # 外壁の色味（tint）。絵の色に掛ける
    "mortar": [(0.93, 0.92, 0.88), (0.88, 0.85, 0.78), (0.80, 0.80, 0.78), (0.84, 0.86, 0.82), (0.95, 0.90, 0.80), (0.72, 0.70, 0.66)],
    "beige": [(1.0, 1.0, 1.0), (0.95, 0.97, 1.0), (0.85, 0.85, 0.84), (1.0, 0.96, 0.9)],
    "rc": [(1.0, 1.0, 1.0), (0.9, 0.9, 0.92), (1.05, 1.03, 1.0)],
    "tileD": [(1.0, 1.0, 1.0), (1.25, 1.2, 1.15), (0.85, 0.9, 1.0)],
    "tileS": [(1.0, 1.0, 1.0), (1.3, 1.25, 1.2)],
    "stile": [(1.0, 1.0, 1.0), (0.9, 0.95, 1.0), (1.0, 0.95, 0.85)],
}

def curtain(C, kind="res"):
    r = C.R.random()
    if kind == "office":
        return C.pick([(0.06, 0.07, 0.075), (0.30, 0.32, 0.33), (0.42, 0.43, 0.43), (0.10, 0.11, 0.12)]) if r < 0.8 else (0.5, 0.48, 0.44)
    if r < 0.45: return (0.035, 0.038, 0.042)
    if r < 0.7: return C.pick([(0.62, 0.62, 0.58), (0.55, 0.53, 0.48)])   # レースのカーテン
    if r < 0.85: return C.pick([(0.45, 0.40, 0.32), (0.35, 0.36, 0.38)])   # ブラインド・カーテン
    return (0.12, 0.10, 0.09)

# ---------- 開口の中身 ----------
def nobake(fn):
    """v6.18：この部品の細かい面は焼き付けのときに隠す。細かい部品は後ろの壁の明るさを借りるので、壁にぴったり付いた箱（看板・室外機）が
    焼き付けで壁をふさぐと、自分の借りる明るさが真っ黒になる（v6.16 で店の看板や袖看板が黒ずんでいた）"""
    def wrap(C, *a, **k):
        i0 = len(C.faces); r = fn(C, *a, **k); C.nobake.update(range(i0, len(C.faces))); return r
    wrap.__name__ = fn.__name__; wrap.__doc__ = fn.__doc__
    return wrap

def bar(C, W, par, sa, sb, za, zb, t0, t1, mat, tint, age=0.3, sides=True, front=True):
    """壁に沿った角材（s: sa〜sb、z: za〜zb、t: t0〜t1。t は外向き）。sides：True＝4面、False＝表だけ、文字列＝"tblr" のうち見える面だけ。
    front=False：表の面を作らない（看板の絵の面を代わりに置くとき。v6.18：表の面と絵の面が 5mm で重なり、遠くでちらついて無地に見えていた）"""
    F = [W(sa, za, t1), W(sb, za, t1), W(sb, zb, t1), W(sa, zb, t1)]
    if front: C.det(par, F, mat, tint, age)
    sd = "tblr" if sides is True else (sides or "")
    if "t" in sd: C.det(par, [W(sa, zb, t0), W(sa, zb, t1), W(sb, zb, t1), W(sb, zb, t0)], mat, tint, age)
    if "b" in sd: C.det(par, [W(sb, za, t0), W(sb, za, t1), W(sa, za, t1), W(sa, za, t0)], mat, tint, age)
    if "l" in sd: C.det(par, [W(sa, za, t0), W(sa, za, t1), W(sa, zb, t1), W(sa, zb, t0)][::-1], mat, tint, age)
    if "r" in sd: C.det(par, [W(sb, za, t0), W(sb, za, t1), W(sb, zb, t1), W(sb, zb, t0)], mat, tint, age)

def sill(C, W, par, s0, s1, z, mat=None, tint=(0.72, 0.73, 0.72)):
    """水切り（窓の下の金属の板。少し外へ出て下がる）"""
    mat = MI["metal"] if mat is None else mat
    a, b = s0 - 0.04, s1 + 0.04
    C.det(par, [W(a, z - 0.02, 0.06), W(b, z - 0.02, 0.06), W(b, z + 0.01, 0.0), W(a, z + 0.01, 0.0)], mat, tint, 0.4)
    C.det(par, [W(a, z - 0.05, 0.065), W(b, z - 0.05, 0.065), W(b, z - 0.02, 0.06), W(a, z - 0.02, 0.06)], mat, tint, 0.4)

def fill_sash(style="slide", sash=None, cur=None, grill=False, kiri=False, transom=False):
    def f(C, W, o, ipar, d):
        s0, s1, za, zb = o["s0"], o["s1"], o["z0"], o["z1"]; col = sash or SASH[0]; M = MI["metal"]; fw = 0.045
        gz = -d + 0.03; tf = -d + 0.09
        cu = cur or curtain(C, o.get("ck", "res"))
        # 外枠
        bar(C, W, ipar, s0, s1, za, za + fw, -d, tf, M, col, sides="t"); bar(C, W, ipar, s0, s1, zb - fw, zb, -d, tf, M, col, sides="b")
        bar(C, W, ipar, s0, s0 + fw, za + fw, zb - fw, -d, tf, M, col, sides="r"); bar(C, W, ipar, s1 - fw, s1, za + fw, zb - fw, -d, tf, M, col, sides="l")
        zt = zb - fw
        if transom and zb - za > 2.0:
            zt = zb - 0.45; bar(C, W, ipar, s0 + fw, s1 - fw, zt - 0.04, zt, -d, tf, M, col)
            C.back(ipar, [W(s0 + fw, zt, gz), W(s1 - fw, zt, gz), W(s1 - fw, zb - fw, gz), W(s0 + fw, zb - fw, gz)], MI["glass"], cu)
            zt -= 0.04
        if style == "fix" or s1 - s0 < 0.7:
            C.back(ipar, [W(s0 + fw, za + fw, gz), W(s1 - fw, za + fw, gz), W(s1 - fw, zt, gz), W(s0 + fw, zt, gz)], MI["glass"], cu)
        else:
            n = 2 if s1 - s0 < 3.2 else 4; w = (s1 - s0 - 2 * fw) / n
            for k in range(n):
                a = s0 + fw + k * w; b = a + w; tt = gz + (0.035 if k % 2 == 0 else 0.0)
                C.back(ipar, [W(a, za + fw, tt), W(b, za + fw, tt), W(b, zt, tt), W(a, zt, tt)], MI["glass"], cu if C.R.random() < 0.8 else curtain(C, o.get("ck", "res")))
                # 障子（框）
                fz = 0.035
                bar(C, W, ipar, a, a + fz, za + fw, zt, tt, tt + 0.04, M, col, sides="lr" if k else "r"); bar(C, W, ipar, b - fz, b, za + fw, zt, tt, tt + 0.04, M, col, sides="lr" if k < n - 1 else "l")
                bar(C, W, ipar, a + fz, b - fz, za + fw, za + fw + 0.05, tt, tt + 0.04, M, col, sides=False)
                bar(C, W, ipar, a + fz, b - fz, zt - 0.04, zt, tt, tt + 0.04, M, col, sides=False)
        sill(C, W, o["wpar"], s0, s1, za)
        wp = o["wpar"]
        if grill:   # 面格子
            nb = max(3, int((s1 - s0) / 0.11)); gc = (0.68, 0.69, 0.68) if C.R.random() < 0.6 else col
            bar(C, W, wp, s0 - 0.03, s1 + 0.03, za + 0.05, za + 0.09, 0.05, 0.09, M, gc); bar(C, W, wp, s0 - 0.03, s1 + 0.03, zb - 0.09, zb - 0.05, 0.05, 0.09, M, gc)
            for k in range(nb):
                x = s0 + (k + 0.5) * (s1 - s0) / nb; bar(C, W, wp, x - 0.012, x + 0.012, za + 0.05, zb - 0.05, 0.06, 0.085, M, gc, sides="lr")
            for x in (s0 - 0.03, s1 + 0.01): bar(C, W, wp, x, x + 0.02, za + 0.03, zb - 0.03, 0.0, 0.09, M, gc)
        if kiri:   # 霧よけ（小さな庇）
            a, b = s0 - 0.15, s1 + 0.15; z = zb + 0.12
            C.det(wp, [W(a, z + 0.08, 0.0), W(b, z + 0.08, 0.0), W(b, z, 0.42), W(a, z, 0.42)][::-1], M, (0.55, 0.55, 0.53), 0.5)
            C.det(wp, [W(a, z, 0.42), W(b, z, 0.42), W(b, z - 0.05, 0.42), W(a, z - 0.05, 0.42)], M, (0.55, 0.55, 0.53), 0.5)
            C.det(wp, [W(a, z - 0.05, 0.42), W(b, z - 0.05, 0.42), W(b, z + 0.03, 0.0), W(a, z + 0.03, 0.0)], M, (0.45, 0.45, 0.43), 0.5)
    return f

def fill_shutter(housing=True, col=(0.75, 0.76, 0.75), open_part=0.0):
    def f(C, W, o, ipar, d):
        s0, s1, za, zb = o["s0"], o["s1"], o["z0"], o["z1"]
        zs = za + (zb - za) * open_part
        if open_part > 0:
            C.back(ipar, [W(s0, za, -d - 0.6), W(s1, za, -d - 0.6), W(s1, zs, -d - 0.6), W(s0, zs, -d - 0.6)], MI["glass"], (0.15, 0.14, 0.12))
        C.back(ipar, [W(s0, zs, -d), W(s1, zs, -d), W(s1, zb, -d), W(s0, zb, -d)], MI["shutter"], col)
        bar(C, W, ipar, s0, s0 + 0.06, za, zb, -d, -d + 0.08, MI["metal"], (0.55, 0.56, 0.55)); bar(C, W, ipar, s1 - 0.06, s1, za, zb, -d, -d + 0.08, MI["metal"], (0.55, 0.56, 0.55))
        bar(C, W, ipar, s0 + 0.06, s1 - 0.06, zs, zs + 0.05, -d, -d + 0.04, MI["metal"], (0.5, 0.5, 0.5))
        if housing: bar(C, W, o["wpar"], s0 - 0.08, s1 + 0.08, zb, zb + 0.42, 0.0, 0.32, MI["metal"], col, 0.5)
    return f

def fill_shop(cur=(0.42, 0.40, 0.36), mull=(0.62, 0.63, 0.62), door=True):
    def f(C, W, o, ipar, d):
        s0, s1, za, zb = o["s0"], o["s1"], o["z0"], o["z1"]; M = MI["metal"]; fw = 0.06; gz = -d + 0.04
        # 店の中：奥の壁と棚（暗い奥行き）
        C.back(ipar, [W(s0, za, gz), W(s1, za, gz), W(s1, zb, gz), W(s0, zb, gz)], MI["glass"], cur)
        n = max(1, int((s1 - s0) / 1.8))
        for k in range(n + 1):
            x = s0 + (s1 - s0) * k / n; bar(C, W, ipar, max(s0, x - fw / 2), min(s1, x + fw / 2), za, zb, -d, gz + 0.06, M, mull)
        bar(C, W, ipar, s0, s1, zb - 0.08, zb, -d, gz + 0.06, M, mull); bar(C, W, ipar, s0, s1, za, za + 0.12, -d, gz + 0.06, M, mull)
        if zb - za > 2.8: bar(C, W, ipar, s0, s1, za + 2.3, za + 2.36, -d, gz + 0.06, M, mull)
    return f

def up_quad(V):
    """上向き（法線が +z）になるように並べ替える"""
    from citygen import fnormal
    return V if fnormal(V)[2] > 0 else V[::-1]

def fill_open(cat, wallc):
    """v6.18：開いている店。ガラスを入れず、奥行き 2.6〜3.2m の店の中（奥の壁・床・棚・カウンター・天井の照明）を形で作る。
    照明は焼き付けで光って店の中を照らし、ゲームでは光の計算なしで明るく描く（素材 light）。棚とカウンターは焼き付けで隠す（奥の壁の明るさを借りるため）"""
    def f(C, W, o, ipar, d):
        s0, s1, za, zb = o["s0"], o["s1"], o["z0"], o["z1"]; M = MI["metal"]; w = s1 - s0; out = tdir(W)
        C.back(ipar, [W(s0, za, -d), W(s1, za, -d), W(s1, zb, -d), W(s0, zb, -d)], MI["mortar"], wallc)
        i0 = len(C.faces)
        # 床（タイル。床の明るさを借りる薄い面）
        C.det(ipar, up_quad([W(s0 + 0.02, za + 0.004, -d + 0.02), W(s1 - 0.02, za + 0.004, -d + 0.02), W(s1 - 0.02, za + 0.004, -0.03), W(s0 + 0.02, za + 0.004, -0.03)]), MI["conc"], (0.72, 0.7, 0.64), 0.4)
        # 奥の棚（品物の絵）。飲食はカウンターと後ろの酒棚、物販は棚を並べる
        wood = C.pick([(0.55, 0.4, 0.26), (0.75, 0.62, 0.45), (0.3, 0.22, 0.16), (0.85, 0.85, 0.82)])
        nb = max(1, int((w - 0.4) / 1.3)); bw = (w - 0.4) / nb; sh = min(zb - za - 0.6, 2.0)
        for k in range(nb):
            a = s0 + 0.2 + k * bw + 0.04; b = a + bw - 0.08
            bar(C, W, ipar, a, b, za, za + sh, -d, -d + 0.42, MI["oldwood"], wood, front=False, sides="tlr")
            sid = C.sign(192, 144, "goods", text=("b%d" if cat in ("food", "bar") else "g%d") % C.ri(0, 3))
            C.signquad(sid, [W(a, za, -d + 0.42), W(b, za, -d + 0.42), W(b, za + sh, -d + 0.42), W(a, za + sh, -d + 0.42)], par=ipar, facing=out)
        if cat in ("food", "bar"):
            ca, cb = s0 + 0.3, s0 + 0.3 + min(2.4, w * 0.55); tc = -d * 0.45
            bar(C, W, ipar, ca, cb, za, za + 1.0, tc - 0.5, tc, MI["oldwood"], wood)
            bar(C, W, ipar, ca - 0.05, cb + 0.05, za + 1.0, za + 1.05, tc - 0.55, tc + 0.05, MI["oldwood"], tuple(v * 0.8 for v in wood))
            for x in (ca + 0.3, ca + 0.9, ca + 1.5):   # 椅子
                if x < cb - 0.2: C.cyl(W(x, za, tc + 0.35), W(x, za + 0.7, tc + 0.35), 0.15, 8, M, (0.3, 0.3, 0.3), 0.4, par=ipar)
        else:
            for k in range(max(1, int(w / 2.2))):   # 平台
                x = s0 + 0.8 + k * 2.2
                if x + 0.9 < s1 - 0.3: bar(C, W, ipar, x, x + 0.9, za, za + 0.8, -d * 0.6, -d * 0.6 + 0.7, MI["oldwood"], wood)
        C.nobake.update(range(i0, len(C.faces)))
        # 天井の照明（光る）
        for t in (-d * 0.3, -d * 0.72):
            n = max(1, int(w / 1.8))
            for k in range(n):
                x = s0 + (k + 0.5) * w / n
                q = up_quad([W(x - 0.5, zb - 0.3, t - 0.12), W(x + 0.5, zb - 0.3, t - 0.12), W(x + 0.5, zb - 0.3, t + 0.12), W(x - 0.5, zb - 0.3, t + 0.12)])
                C.det(ipar, q[::-1], MI["light"], (1.0, 0.94, 0.82), 0.1); C.det(ipar, q, MI["light"], (1.0, 0.94, 0.82), 0.1)   # 吊り下げ（上下とも光って天井も照らす）
        # 表の枠（細い柱と鴨居）
        for x in (s0, s1 - 0.06): bar(C, W, o["wpar"], x, x + 0.06, za, zb, -0.08, 0.0, M, (0.35, 0.35, 0.36), sides="lr")
        bar(C, W, o["wpar"], s0, s1, zb - 0.1, zb, -0.08, 0.0, M, (0.35, 0.35, 0.36), sides="b")
        if cat == "food" and C.chance(0.7):   # 暖簾
            nw = min(w - 0.4, 2.6); a = s0 + (w - nw) / 2
            sid = C.sign(256, 160, "noren", text=C.pick(["めし", "そば", "うどん", "酒", "やきとり", "中華", "甘味"]), bg=C.pick([(0.15, 0.2, 0.35), (0.12, 0.12, 0.12), (0.5, 0.2, 0.12), (0.85, 0.8, 0.7)]))
            C.signquad(sid, [W(a, zb - 0.85, -0.12), W(a + nw, zb - 0.85, -0.12), W(a + nw, zb - 0.12, -0.12), W(a, zb - 0.12, -0.12)], par=o["wpar"], facing=out)
    return f

# ---------- 店先の小物（v6.18） ----------
def aboard(C, p, n, cat):
    """立て看板（A 型）。p：足元の中心、n：表の向き（道の方）"""
    r = (-n[1], n[0], 0.0); M = MI["metal"]
    title = C.pick({"food": ["本日のおすすめ", "日替わり定食", "ランチ", "生ビール"], "bar": ["営業中", "飲み放題", "生ビール"], "retail": ["営業中", "大売出し", "新入荷"], "svc": ["営業中", "受付中", "ご予約"]}.get(cat, ["営業中"]))
    sid = C.sign(96, 144, "aboard", text=title, bg=C.pick([(0.1, 0.22, 0.15), (0.12, 0.12, 0.13), (0.3, 0.2, 0.12)]))
    C.gbegin(math.atan2(n[1], n[0]))
    for sg in (1, -1):
        bot = (p[0] + n[0] * 0.24 * sg, p[1] + n[1] * 0.24 * sg, 0.0); top = (p[0] + n[0] * 0.04 * sg, p[1] + n[1] * 0.04 * sg, 0.92)
        V = [add(bot, mul(r, -0.28)), add(bot, mul(r, 0.28)), add(top, mul(r, 0.28)), add(top, mul(r, -0.28))]
        C.signquad(sid, V, facing=(n[0] * sg, n[1] * sg, 0.3))
        inner = [add(v, (-n[0] * 0.012 * sg, -n[1] * 0.012 * sg, 0.0)) for v in V]
        C.face(inner if sg < 0 else inner[::-1], M, (0.45, 0.42, 0.38), 0.5, None, None)
    C.gend("mid")

def nobori(C, p, along, text):
    """のぼり（竿と縦長の旗。旗は通りの向きに読める）"""
    M = MI["metal"]; col = {"営業中": (0.8, 0.1, 0.1), "ランチ": (0.95, 0.75, 0.1), "生ビール": (0.95, 0.85, 0.15), "焼きたて": (0.85, 0.45, 0.1), "大売出し": (0.8, 0.1, 0.1), "テイクアウト": (0.15, 0.45, 0.25), "やきとり": (0.12, 0.12, 0.12), "甘味処": (0.45, 0.2, 0.4)}[text]
    sid = C.sign(64, 256, "nobori", text=text, bg=col)
    C.gbegin(math.atan2(along[1], along[0]))
    C.cyl((p[0], p[1], 0.0), (p[0], p[1], 2.5), 0.018, 6, M, (0.75, 0.75, 0.72), 0.4, own=False)
    C.box((p[0], p[1], 0.0), 0.0, 0.3, 0.3, 0.12, MI["conc"], (0.5, 0.5, 0.48), 0.6)
    n = (-along[1], along[0], 0.0)
    for sg in (1, -1):
        V = [(p[0] + along[0] * 0.02, p[1] + along[1] * 0.02, 0.6), (p[0] + along[0] * 0.47, p[1] + along[1] * 0.47, 0.6), (p[0] + along[0] * 0.47, p[1] + along[1] * 0.47, 2.4), (p[0] + along[0] * 0.02, p[1] + along[1] * 0.02, 2.4)]
        V = [add(v, mul(n, 0.002 * sg)) for v in V]
        C.signquad(sid, V, facing=mul(n, sg))
    C.gend("mid")

def crates(C, p, yaw):
    """ビールケースの山（黄・赤・緑。中に瓶の頭）"""
    col = C.pick([(0.9, 0.7, 0.08), (0.75, 0.1, 0.08), (0.12, 0.4, 0.2), (0.15, 0.25, 0.55)])
    cs, sn = math.cos(yaw), math.sin(yaw)
    C.gbegin(yaw)
    for k in range(C.ri(2, 5)):
        dx = (k // 3) * 0.48; z = (k % 3) * 0.3
        c = (p[0] + cs * dx, p[1] + sn * dx, z)
        C.cbox(c, yaw, 0.46, 0.33, 0.29, 0.02, MI["metal"], col, 0.5)
    C.gend("mid")

def bin_(C, p):
    C.gbegin(0.0)
    col = C.pick([(0.35, 0.36, 0.38), (0.15, 0.3, 0.55), (0.25, 0.4, 0.25)])
    C.cyl((p[0], p[1], 0.0), (p[0], p[1], 0.62), 0.2, 10, MI["metal"], col, 0.5, own=False, r2=0.22)
    C.cyl((p[0], p[1], 0.62), (p[0], p[1], 0.68), 0.23, 10, MI["metal"], tuple(v * 0.7 for v in col), 0.5, own=False)
    C.gend("mid")

def ground_ac(C, p, n):
    """地面に置いた室外機（ブロックの台の上）"""
    yaw = math.atan2(n[1], n[0]) + math.pi / 2; r = (-n[1], n[0], 0.0)
    C.gbegin(yaw)
    C.box((p[0], p[1], 0.0), yaw, 0.8, 0.3, 0.1, MI["conc"], (0.6, 0.6, 0.58), 0.7)
    C.cbox((p[0], p[1], 0.1), yaw, 0.8, 0.3, 0.6, 0.03, MI["metal"], (0.82, 0.82, 0.79), 0.5)
    sid = C.sign(64, 48, "acfan")
    c = (p[0] + n[0] * 0.151, p[1] + n[1] * 0.151, 0.0)
    C.signquad(sid, [add(c, add(mul(r, -0.36), (0, 0, 0.15))), add(c, add(mul(r, 0.2), (0, 0, 0.15))), add(c, add(mul(r, 0.2), (0, 0, 0.65))), add(c, add(mul(r, -0.36), (0, 0, 0.65)))], facing=(n[0], n[1], 0.0))
    C.gend("mid")

def shopfront(C, W, L, cat, is_open):
    """店先（歩道の建物寄り 0.3〜0.9m）に小物を置く：立て看板・植木鉢・のぼり・ビールケース・ゴミ箱・室外機"""
    from street import pots
    n = tdir(W); s = sdir(W); used = []
    def spot(w):
        for _ in range(6):
            a = C.rr(0.3, max(0.31, L - 0.3 - w))
            if all(a + w < u0 - 0.15 or a > u1 + 0.15 for u0, u1 in used): used.append((a, a + w)); return a
        return None
    if cat in ("food", "bar", "retail", "svc") and C.chance(0.65 if is_open else 0.4):
        a = spot(0.6)
        if a is not None: aboard(C, W(a + 0.3, 0.0, 0.7), n, cat)
    if C.chance(0.5):
        a = spot(1.4)
        if a is not None: q = W(a + 0.2, 0.0, 0.35); pots(C, q[0], q[1], s, C.ri(2, 4))
    if cat in ("food", "retail") and C.chance(0.45):
        txt = C.pick(["営業中", "ランチ", "生ビール", "焼きたて", "テイクアウト", "やきとり", "甘味処"] if cat == "food" else ["営業中", "大売出し", "焼きたて", "テイクアウト"])
        for k in range(C.ri(1, 2)):
            a = spot(0.55)
            if a is not None: nobori(C, W(a, 0.0, 0.55), s, txt)
    if cat in ("food", "bar") and C.chance(0.4):
        a = spot(1.0)
        if a is not None: crates(C, W(a, 0.0, 0.3), math.atan2(s[1], s[0]))
    if C.chance(0.3):
        a = spot(0.5)
        if a is not None: bin_(C, W(a + 0.25, 0.0, 0.35))
    if C.chance(0.25):
        a = spot(0.9)
        if a is not None: ground_ac(C, W(a + 0.45, 0.0, 0.25), n)

def fill_door(mat="metal", col=(0.45, 0.47, 0.5), glass=True):
    def f(C, W, o, ipar, d):
        s0, s1, za, zb = o["s0"], o["s1"], o["z0"], o["z1"]; M = MI["metal"]; gz = -d + 0.02
        C.back(ipar, [W(s0, za, gz), W(s1, za, gz), W(s1, zb, gz), W(s0, zb, gz)], MI[mat], col)
        if glass and s1 - s0 > 0.7:
            a, b = s0 + 0.15, s0 + min(0.35, (s1 - s0) * 0.35)
            C.det(ipar, [W(a, za + 1.0, gz + 0.005), W(b, za + 1.0, gz + 0.005), W(b, zb - 0.3, gz + 0.005), W(a, zb - 0.3, gz + 0.005)], MI["glass"], (0.1, 0.1, 0.11))
        bar(C, W, ipar, s0, s1, zb - 0.05, zb, -d, gz + 0.05, M, (0.55, 0.55, 0.55))
        hx = s1 - 0.12; bar(C, W, ipar, hx - 0.02, hx + 0.02, za + 0.95, za + 1.1, gz, gz + 0.06, M, (0.8, 0.8, 0.78))
    return f

def fill_koshi(wood, dark=(0.05, 0.04, 0.035), pitch=0.075, slat=0.032, thick=0.045):
    """町家の格子：奥は暗く、手前に細い縦の格子（1本ずつ形で作る）"""
    def f(C, W, o, ipar, d):
        s0, s1, za, zb = o["s0"], o["s1"], o["z0"], o["z1"]; W0 = MI["oldwood"]
        C.back(ipar, [W(s0, za, -d), W(s1, za, -d), W(s1, zb, -d), W(s0, zb, -d)], MI["glass"], dark)
        n = int((s1 - s0) / pitch)
        for k in range(n):
            x = s0 + (k + 0.5) * (s1 - s0) / n
            # 何本かに1本、長い格子（親子格子）
            top = zb if k % 4 == 0 else zb - 0.12
            bar(C, W, ipar, x - slat / 2, x + slat / 2, za + 0.08, top, -d * 0.5 - thick / 2, -d * 0.5 + thick / 2, W0, wood, 0.6, sides="lr")
        for z in (za + 0.02, zb - 0.12, (za + zb) / 2):
            bar(C, W, ipar, s0, s1, z, z + 0.07, -d * 0.5 - 0.04, -d * 0.5 - 0.0, W0, wood, 0.6, sides=False)
    return f

def fill_mushiko(plaster, ptint, dark=(0.06, 0.05, 0.045)):
    """虫籠窓：塗り込めた太い縦の格子"""
    def f(C, W, o, ipar, d):
        s0, s1, za, zb = o["s0"], o["s1"], o["z0"], o["z1"]
        C.back(ipar, [W(s0, za, -d), W(s1, za, -d), W(s1, zb, -d), W(s0, zb, -d)], MI["glass"], dark)
        n = max(3, int((s1 - s0) / 0.16))
        for k in range(1, n):
            x = s0 + k * (s1 - s0) / n; bar(C, W, ipar, x - 0.035, x + 0.035, za, zb, -d, -0.02, plaster, ptint, 0.6, sides="lr")
    return f

def fill_wooddoor(wood):
    def f(C, W, o, ipar, d):
        s0, s1, za, zb = o["s0"], o["s1"], o["z0"], o["z1"]; W0 = MI["oldwood"]; m = (s0 + s1) / 2
        for a, b, t in ((s0, m + 0.02, -d + 0.02), (m - 0.02, s1, -d + 0.05)):
            C.back(ipar, [W(a, za, t), W(b, za, t), W(b, zb, t), W(a, zb, t)], MI["glass"], (0.18, 0.16, 0.13))
            bar(C, W, ipar, a, a + 0.06, za, zb, t, t + 0.04, W0, wood); bar(C, W, ipar, b - 0.06, b, za, zb, t, t + 0.04, W0, wood)
            bar(C, W, ipar, a, b, za, za + 0.25, t, t + 0.04, W0, wood, sides=False); bar(C, W, ipar, a, b, zb - 0.08, zb, t, t + 0.04, W0, wood, sides=False)
            nk = int((b - a) / 0.09)
            for k in range(1, nk):
                x = a + k * (b - a) / nk; bar(C, W, ipar, x - 0.012, x + 0.012, za + 0.25, zb - 0.08, t + 0.01, t + 0.035, W0, wood, sides=False)
    return f

# ---------- 壁に付けるもの ----------
def downpipe(C, W, par, sv, z0, z1, col=(0.62, 0.62, 0.6)):
    """縦どい：壁から少し離して、留め金具つき"""
    a = W(sv, z0 + 0.15, 0.09); b = W(sv, z1, 0.09)
    C.cyl(a, b, 0.045, 6, MI["metal"], col, 0.6, par=par, caps=False)
    C.cyl(W(sv, z0, 0.09), a, 0.055, 6, MI["metal"], col, 0.6, par=par, caps=False)
    z = z0 + 1.2
    while z < z1 - 0.3:
        C.beam(W(sv, z, 0.0), W(sv, z, 0.06), 0.03, MI["metal"], col, 0.5, par=par); z += 1.8
    # 上の集水器
    bar(C, W, par, sv - 0.11, sv + 0.11, z1 - 0.25, z1, 0.02, 0.2, MI["metal"], col)

@nobake
def acunit(C, W, par, sv, z, t=0.0, bracket=True):
    """室外機（面取りした箱と、ファンの絵）"""
    col = (0.80, 0.80, 0.77)
    if bracket:
        for x in (sv - 0.28, sv + 0.28): bar(C, W, par, x - 0.02, x + 0.02, z - 0.08, z, 0.0, 0.42, MI["metal"], (0.5, 0.5, 0.48))
    bar(C, W, par, sv - 0.4, sv + 0.4, z, z + 0.58, t + 0.04, t + 0.31, MI["metal"], col)
    sid = C.sign(64, 48, "acfan")
    V = [W(sv - 0.36, z + 0.04, t + 0.315), W(sv + 0.20, z + 0.04, t + 0.315), W(sv + 0.20, z + 0.54, t + 0.315), W(sv - 0.36, z + 0.54, t + 0.315)]
    C.signquad(sid, V, par=par, facing=tdir(W))
    # 冷媒の配管（化粧カバー）
    C.beam(W(sv + 0.3, z + 0.3, t + 0.1), W(sv + 0.55, z + 0.3, 0.06), 0.08, MI["metal"], (0.85, 0.84, 0.8), par=par)
    C.beam(W(sv + 0.55, z + 0.3, 0.05), W(sv + 0.55, z + 0.3 + C.rr(1.0, 2.2), 0.05), 0.08, MI["metal"], (0.85, 0.84, 0.8), par=par)

def meter(C, W, par, sv, z):
    bar(C, W, par, sv - 0.16, sv + 0.16, z, z + 0.45, 0.0, 0.14, MI["metal"], (0.78, 0.78, 0.74))
    bar(C, W, par, sv - 0.1, sv + 0.1, z + 0.18, z + 0.36, 0.14, 0.15, MI["glass"], (0.3, 0.3, 0.3), sides=False)

def seams(C, W, par, L, z0, z1, every=1.8, col=(0.5, 0.5, 0.5)):
    """外壁の目地（継ぎ目）"""
    z = z0 + every
    while z < z1 - 0.3:
        bar(C, W, par, 0.0, L, z - 0.012, z + 0.012, 0.0, 0.006, MI["mortar"], col, 0.8, sides=False); z += every

def side_stair(C, W, par, s0, z_top, fh, gf, width=1.1):
    """非常階段（鉄骨。踊り場と手すり）。壁の外側 t=0〜width"""
    col = C.pick([(0.42, 0.44, 0.45), (0.62, 0.6, 0.55), (0.3, 0.33, 0.3)]); M = MI["metal"]; age = 0.7
    run = 2.6
    z = gf
    for k in range(40):
        if z > z_top - 0.5: break
        # 踊り場
        bar(C, W, par, s0, s0 + run + 1.0, z - 0.12, z, 0.0, width, M, col, age)
        # 手すり（外側）
        bar(C, W, par, s0, s0 + run + 1.0, z + 1.05, z + 1.1, width - 0.04, width, M, col, age)
        for x in (s0, s0 + run + 1.0 - 0.05):
            bar(C, W, par, x, x + 0.05, z, z + 1.1, width - 0.05, width, M, col, age)
        # 階段（斜めの板を段で）
        nz = int(fh / 0.2); ss0 = s0 + 1.0 if k % 2 == 0 else s0
        for i in range(nz):
            a = ss0 + run * i / nz if k % 2 == 0 else ss0 + run * (nz - 1 - i) / nz + 1.0 - 1.0
            a = min(max(a, s0), s0 + run + 0.8)
            bar(C, W, par, a, a + run / nz + 0.02, z + fh * (i + 1) / nz - 0.04, z + fh * (i + 1) / nz, 0.05, width * 0.5, M, col, age, sides=False)
        z += fh
    # 柱
    for x in (s0 + 0.02, s0 + run + 0.95):
        bar(C, W, par, x, x + 0.08, 0.0, min(z_top, z), width - 0.1, width - 0.02, M, col, age)

# ---------- 建物 ----------
class Lotf:
    def __init__(s, L):
        s.L = L; s.A = L.A; s.u = L.u; s.n = L.n; s.w = L.w; s.d = L.d
    def P(s, a, t): return (s.A[0] + s.u[0] * a + s.n[0] * t, s.A[1] + s.u[1] * a + s.n[1] * t)
    @property
    def front(s): return (-s.n[0], -s.n[1])

def bldg_box(C, F, H, mats, rho_front, opts):
    """箱の4面：表（openings）・右・裏・左。表は z_split で上下2枚に分ける（下の方を細かく焼く）"""
    out = {}
    fmat, ftint, age = mats
    t0 = opts.get("t0", 0.0)
    walls = [("front", F.P(0, t0), F.P(F.w, t0), F.front), ("right", F.P(F.w, t0), F.P(F.w, F.d), F.u), ("back", F.P(F.w, F.d), F.P(0, F.d), F.n), ("left", F.P(0, F.d), F.P(0, t0), (-F.u[0], -F.u[1]))]
    for nm, A, B, N in walls:
        mat, tint = opts.get(nm + "_mat", (fmat, ftint))
        ops = opts.get(nm + "_ops", [])
        zs = opts.get("z_split", None) if nm == "front" else opts.get("side_split", None)
        rho = rho_front if nm == "front" else opts.get("rho_" + nm, "mid" if nm in ("left", "right") else "lo")
        if zs and zs < H - 0.5:
            p1, W1 = C.wall(A, B, N, 0.0, zs, mat, tint, age, rho if rho != "lo" else "lo", [o for o in ops if o["z1"] <= zs + 1e-6])
            p2, W2 = C.wall(A, B, N, zs, H, mat, tint, age, "mid" if rho == "hi" else "lo", [o for o in ops if o["z0"] >= zs - 1e-6])
            out[nm] = (p1, W1, p2, W2, A, B, N)
        else:
            p1, W1 = C.wall(A, B, N, 0.0, H, mat, tint, age, rho, ops)
            out[nm] = (p1, W1, p1, W1, A, B, N)
    return out

def wall_frame(A, B, N):
    """壁の座標関数（openings の s は A からの距離。wall() の並べ替えと同じ向きに合わせる）"""
    ux, uy = B[0] - A[0], B[1] - A[1]; L = math.hypot(ux, uy); ux, uy = ux / L, uy / L
    return L, (lambda sv, z, t=0.0: (A[0] + ux * sv + N[0] * t, A[1] + uy * sv + N[1] * t, z))

def roof_flat(C, F, H, t0=0.0, para=(0.9, 0.2), mat=None, tint=None, big=False, eq=True):
    """平屋根：防水の面、パラペット（笠木つき）、塔屋・高置水槽・室外機・アンテナ"""
    poly = [F.P(0, t0), F.P(F.w, t0), F.P(F.w, F.d), F.P(0, F.d)]
    rt = C.pick([(0.55, 0.56, 0.55), (0.42, 0.45, 0.44), (0.62, 0.6, 0.55)])
    C.own([(p[0], p[1], H) for p in poly], MI["conc"], rt, 0.8, "lo")
    ph, pw = para; mat = MI["mortar"] if mat is None else mat; tint = tint or (0.8, 0.8, 0.78)
    for i in range(4):
        a, b = poly[i], poly[(i + 1) % 4]
        # 内側の面
        ux, uy = b[0] - a[0], b[1] - a[1]; L = math.hypot(ux, uy) or 1; ux, uy = ux / L, uy / L
        nin = (-uy, ux)   # 左回り → 内向き
        a2 = (a[0] + nin[0] * pw, a[1] + nin[1] * pw); b2 = (b[0] + nin[0] * pw, b[1] + nin[1] * pw)
        C.own([(b2[0], b2[1], H), (a2[0], a2[1], H), (a2[0], a2[1], H + ph), (b2[0], b2[1], H + ph)], mat, tint, 0.8, "lo")
        # 外側（壁の続き）
        C.own([(a[0], a[1], H), (b[0], b[1], H), (b[0], b[1], H + ph), (a[0], a[1], H + ph)], mat, tint, 0.8, "lo")
        # 笠木（金属の天板。少し張り出す）
        C.own([(a[0] - nin[0] * 0.03, a[1] - nin[1] * 0.03, H + ph + 0.03), (b[0] - nin[0] * 0.03, b[1] - nin[1] * 0.03, H + ph + 0.03), (b2[0], b2[1], H + ph + 0.03), (a2[0], a2[1], H + ph + 0.03)], MI["metal"], (0.7, 0.7, 0.68), 0.6, "lo")
        C.own([(a[0] - nin[0] * 0.03, a[1] - nin[1] * 0.03, H + ph - 0.06), (b[0] - nin[0] * 0.03, b[1] - nin[1] * 0.03, H + ph - 0.06), (b[0] - nin[0] * 0.03, b[1] - nin[1] * 0.03, H + ph + 0.03), (a[0] - nin[0] * 0.03, a[1] - nin[1] * 0.03, H + ph + 0.03)], MI["metal"], (0.7, 0.7, 0.68), 0.6, "lo")
    if not eq or F.w < 5 or F.d < 6: return
    yaw = math.atan2(F.u[1], F.u[0])
    if C.chance(0.65):   # 塔屋（階段室）
        a0 = C.rr(0.8, max(0.9, F.w - 4.2)); t1 = C.rr(F.d * 0.45, max(F.d * 0.46, F.d - 4.2))
        G = Lotf(type("L", (), dict(A=F.P(a0, t1), u=F.u, n=F.n, w=3.4, d=3.6))())
        bldg_box(C, G, H + 2.9, (mat, tint, 0.7), "lo", {"t0": 0.0, "front_ops": [dict(s0=1.2, s1=2.1, z0=H, z1=H + 2.1, d=0.08, fill=fill_door(col=(0.5, 0.52, 0.5), glass=False))]})
        C.own([(p[0], p[1], H + 2.9) for p in [G.P(0, 0), G.P(G.w, 0), G.P(G.w, G.d), G.P(0, G.d)]], MI["conc"], rt, 0.8, "lo")
    if C.chance(0.45):   # 高置水槽（FRP のパネル）
        p = F.P(C.rr(1.8, F.w - 1.8), C.rr(F.d * 0.5, F.d - 1.8)); C.gbegin(yaw)
        C.box((p[0], p[1], H), yaw, 2.2, 1.6, 0.8, MI["metal"], (0.5, 0.5, 0.5))
        C.box((p[0], p[1], H + 0.8), yaw, 2.0, 1.4, 1.4, MI["stile"], (0.95, 0.95, 0.9))
        C.gend("lo")
    nac = C.ri(1, 6 if big else 3)
    for k in range(nac):
        p = F.P(C.rr(0.8, F.w - 0.8), C.rr(1.2, F.d - 1.0)); C.gbegin(yaw)
        C.cbox((p[0], p[1], H), yaw + (0 if C.chance(0.5) else math.pi / 2), 0.85, 0.32, 0.65, 0.03, MI["metal"], (0.82, 0.82, 0.79)); C.gend("lo")
    if C.chance(0.35):   # アンテナ
        p = F.P(C.rr(1, F.w - 1), C.rr(1, F.d - 1)); C.cyl((p[0], p[1], H), (p[0], p[1], H + 4.0), 0.025, 5, MI["metal"], (0.6, 0.6, 0.6), own=False, rho="lo")
        for z in (3.2, 3.6, 3.9): C.beam((p[0] - F.u[0] * 0.6, p[1] - F.u[1] * 0.6, H + z), (p[0] + F.u[0] * 0.6, p[1] + F.u[1] * 0.6, H + z), 0.02, MI["metal"], (0.7, 0.7, 0.7))

def roof_gable_metal(C, F, H):
    """v6.18 段階3：トタンの切妻屋根（棟は間口に平行。前後に 0.3m 軒を出す）"""
    rise = min(2.2, F.d * 0.16); tint = C.pick([(0.35, 0.45, 0.6), (0.6, 0.25, 0.2), (0.55, 0.55, 0.53), (0.45, 0.35, 0.28), (0.3, 0.42, 0.35)])
    P = lambda a, t, z: (F.P(a, t)[0], F.P(a, t)[1], z)
    m = F.d / 2; ov = 0.3; dz = rise * ov / m
    for t0, t1 in ((-ov, m), (F.d + ov, m)):
        V = up_quad([P(-0.15, t0, H - dz), P(F.w + 0.15, t0, H - dz), P(F.w + 0.15, t1, H + rise), P(-0.15, t1, H + rise)])
        C.own(V, MI["corr"], tint, 0.8, "lo"); C.own(V[::-1], MI["corr"], tuple(v * 0.6 for v in tint), 0.8, "lo")   # 裏（軒下）
    from citygen import fnormal, dot
    for a, sg in ((0.0, -1), (F.w, 1)):   # 妻の三角（壁の続き）
        T = [P(a, 0.0, H), P(a, F.d, H), P(a, m, H + rise)]
        if dot(fnormal(T), (F.u[0] * sg, F.u[1] * sg, 0.0)) < 0: T = T[::-1]
        C.face(T, MI["mortar"], (0.8, 0.8, 0.78), 0.7, None, None)

def floors(C, nF, gf, fh):
    return [0.0] + [gf + k * fh for k in range(nF)]

def ground_shop(C, F, gf, kind, name_cat=None):
    """1階の店先。openings を返す（表の壁、s は 0〜F.w）"""
    w = F.w; ops = []
    r = C.R.random()
    # v6.18：半分ほどを「開いている店」（店の中が見える）に。シャッターは 17% → 約12%
    if kind != "glass" and r < 0.5 and w > 3.0:
        wallc = C.pick([(0.93, 0.91, 0.86), (0.9, 0.86, 0.78), (0.86, 0.88, 0.88), (0.95, 0.9, 0.8)])
        ops.append(dict(s0=0.35, s1=w - 0.35, z0=0.0, z1=gf - 0.55, d=C.rr(2.6, 3.2), fill=fill_open(name_cat or "retail", wallc), drip=False, rmat=MI["mortar"], rtint=wallc, open=True))
    elif kind == "glass" or r < 0.75:
        ops.append(dict(s0=0.35, s1=w - 0.35, z0=0.0, z1=gf - 0.55, d=0.35, fill=fill_shop(cur=C.pick([(0.42, 0.40, 0.36), (0.55, 0.52, 0.45), (0.3, 0.3, 0.32), (0.5, 0.45, 0.38), (0.72, 0.68, 0.58), (0.8, 0.76, 0.66)])), drip=False, rmat=MI["metal"], rtint=(0.5, 0.5, 0.5)))
    elif r < 0.87:
        a = 0.3; b = w - 0.3; m = min(b, a + max(2.4, (b - a) * 0.6))
        ops.append(dict(s0=a, s1=m, z0=0.0, z1=gf - 0.7, d=0.2, fill=fill_shutter(col=C.pick([(0.78, 0.79, 0.78), (0.6, 0.62, 0.62), (0.75, 0.72, 0.62)]), open_part=0.0 if C.chance(0.35) else C.rr(0.7, 0.95)), drip=False))
        if b - m > 1.0: ops.append(dict(s0=m + 0.3, s1=b, z0=0.0, z1=2.1, d=0.15, fill=fill_door(), drip=False))
    else:
        a = 0.3; b = w - 0.3
        ops.append(dict(s0=a, s1=max(a + 1.2, b - 1.3), z0=0.0, z1=gf - 0.6, d=0.3, fill=fill_shop(cur=(0.35, 0.3, 0.26)), drip=False))
        if b - a > 2.6: ops.append(dict(s0=b - 1.0, s1=b, z0=0.0, z1=2.1, d=0.12, fill=fill_door(col=(0.35, 0.3, 0.25)), drip=False))
    return ops

@nobake
def awning(C, W, par, s0, s1, z, depth, col):
    """テント（布の庇）。斜めの面と垂れ"""
    C.det(par, [W(s0, z, 0.0), W(s1, z, 0.0), W(s1, z - 0.5, depth), W(s0, z - 0.5, depth)][::-1], MI["mortar"], col, 0.5)
    C.det(par, [W(s0, z - 0.5, depth), W(s1, z - 0.5, depth), W(s1, z - 0.75, depth), W(s0, z - 0.75, depth)], MI["mortar"], col, 0.5)
    for sv in (s0, s1):
        C.det(par, [W(sv, z, 0.0), W(sv, z - 0.5, depth), W(sv, z - 0.75, depth)], MI["mortar"], col, 0.5)

@nobake
def fascia(C, W, par, s0, s1, z0, z1, text, cat):
    bg, fg = C.pick([((0.96, 0.95, 0.9), (0.7, 0.13, 0.1)), ((0.12, 0.12, 0.12), (0.95, 0.84, 0.25)), ((0.15, 0.25, 0.45), (1, 1, 1)), ((0.95, 0.95, 0.95), (0.1, 0.25, 0.5)), ((0.5, 0.12, 0.1), (1, 0.96, 0.88)), ((0.2, 0.35, 0.22), (1, 1, 1))])
    wpx = int(max(192, min(1536, (s1 - s0) * 96))); hpx = int(max(48, (z1 - z0) * 96))   # v6.18：64→96px/m（文字がぼやけていた。看板の絵 4096 四方に収まる上限）
    sid = C.sign(wpx, hpx, "fascia", text=text, bg=bg, fg=fg)
    bar(C, W, par, s0, s1, z0, z1, 0.0, 0.1, MI["metal"], bg, front=False)
    C.signquad(sid, [W(s0, z0, 0.1), W(s1, z0, 0.1), W(s1, z1, 0.1), W(s0, z1, 0.1)], par=par, facing=tdir(W))

@nobake
def sode(C, W, par, sv, z0, z1, names, both=True):
    """袖看板（壁から直角に張り出す縦長の看板。テナントごとに段）"""
    # v6.18：段の板の表裏そのものを看板の絵の面にする（v6.16 は板の面から 5mm 浮かせて絵を貼っていて、遠くでは無地の板が勝って「文字の無い段」に見えた）。
    # 絵は1段 96px 幅・高さは板の縦横比に合わせて 64px 刻み（同じ店名・色・高さの段は1枚の絵を使い回す）。縁取りは絵の側で描く
    n = len(names); h = (z1 - z0) / n; out = 0.9; a, b = 0.2, 0.2 + out
    S = sdir(W)
    P = lambda t, z, side: W(sv + side * 0.09, z, t)
    for k, nm in enumerate(names):
        bg, fg = C.pick([((0.96, 0.95, 0.9), (0.1, 0.1, 0.1)), ((0.95, 0.85, 0.2), (0.1, 0.1, 0.1)), ((0.6, 0.1, 0.12), (1, 1, 1)), ((0.1, 0.1, 0.12), (1, 0.85, 0.3)), ((0.3, 0.2, 0.5), (1, 1, 1)), ((0.12, 0.35, 0.25), (1, 1, 1)), ((0.98, 0.6, 0.7), (0.2, 0.05, 0.1))])
        za = z0 + k * h + 0.04; zb = za + h - 0.08
        hpx = max(192, int(round(96 * (zb - za) / out / 64.0)) * 64)
        sid = C.sign(96, hpx, "sode", text=nm, bg=bg, fg=fg)
        # 板（厚み 0.18）：先と上下の縁は金属、表裏は絵
        C.det(par, [P(b, za, -1), P(b, za, 1), P(b, zb, 1), P(b, zb, -1)][::-1], MI["metal"], (0.6, 0.6, 0.6))
        C.det(par, [P(a, zb, -1), P(b, zb, -1), P(b, zb, 1), P(a, zb, 1)][::-1], MI["metal"], (0.6, 0.6, 0.6))
        C.det(par, [P(a, za, -1), P(b, za, -1), P(b, za, 1), P(a, za, 1)], MI["metal"], (0.6, 0.6, 0.6))
        for side in (1, -1):
            C.signquad(sid, [P(a, za, side), P(b, za, side), P(b, zb, side), P(a, zb, side)], par=par, facing=tuple(c * side for c in S))
    # 支持の腕（壁から板まで。上下2本と、板の根元の縦の金具）
    for z in (z0, z1): bar(C, W, par, sv - 0.03, sv + 0.03, z - 0.05, z, 0.0, a + 0.05, MI["metal"], (0.45, 0.45, 0.45))
    bar(C, W, par, sv - 0.04, sv + 0.04, z0, z1, 0.0, a, MI["metal"], (0.4, 0.4, 0.4))

def tower(C, L, kind):
    F = Lotf(L); nF = L.nF or 4; R = C.R
    if kind == "office":
        gf = C.rr(4.0, 4.6); fh = C.rr(3.5, 3.9)
        fmat = C.pick(["tileD", "rc", "rc", "beige", "stile", "tileS"])
    elif kind == "mansion":
        gf = C.rr(3.0, 3.6); fh = C.rr(2.85, 3.0)
        fmat = C.pick(["tileS", "beige", "beige", "mortar", "stile", "tileD", "rc", "beige"])
    elif kind == "zakkyo":
        gf = C.rr(3.6, 4.2); fh = C.rr(3.1, 3.4)
        fmat = C.pick(["mortar", "tileD", "stile", "beige", "rc", "mortar", "corr"])
    elif kind == "shop":
        gf = C.rr(3.4, 4.0); fh = C.rr(2.9, 3.2)
        fmat = C.pick(["mortar", "beige", "stile", "corr"])
    else:
        gf = C.rr(3.0, 3.4); fh = C.rr(2.9, 3.3); fmat = C.pick(["mortar", "mortar", "beige", "rc", "tileD", "corr"])
    tint = C.pick(WALLT.get(fmat, [(0.9, 0.9, 0.88)])); age = C.rr(0.25, 1.0)
    H = gf + (nF - 1) * fh
    fl = floors(C, nF, gf, fh)
    sash = C.pick(SASH)
    smat = C.pick(["mortar", "beige", "rc"]); stint = C.pick(WALLT[smat])   # 横と裏は安い仕上げ
    filler = kind == "filler"
    opts = {"left_mat": (MI[smat], stint), "right_mat": (MI[smat], stint), "back_mat": (MI[smat], stint)}
    front = []
    # 表の壁を道から少し下げる・上の階を下げる、は後で（マンションはバルコニーの奥行きぶん下げる）
    t0 = 0.0
    if kind == "mansion": t0 = C.rr(1.0, 1.3)
    ck = "office" if kind == "office" else "res"
    shopcat = "office" if kind == "office" else C.pick(["food", "food", "retail", "svc", "bar"])   # v6.18：店の中を作るので先に決める
    if not filler:
        # 1階
        if L.end: pass
        elif kind == "mansion":
            # エントランス（ガラス戸）と、集合ポストの見える壁・駐輪場の開口
            e0 = C.rr(0.6, max(0.7, F.w - 3.6))
            front.append(dict(s0=e0, s1=e0 + 2.4, z0=0.0, z1=2.5, d=0.6, fill=fill_shop(cur=(0.35, 0.33, 0.3)), drip=False))
            if F.w - (e0 + 2.4) > 3.5: front.append(dict(s0=e0 + 3.0, s1=F.w - 0.5, z0=0.0, z1=gf - 0.6, d=1.0, fill=fill_shop(cur=(0.12, 0.12, 0.12), door=False), drip=False))
        else:
            front += ground_shop(C, F, gf, "glass" if kind == "office" else "mix", shopcat)
        # 上の階
        if kind == "office":
            # v6.18 段階3：窓の割り付けを4通りに（柱間ごとの窓・横長の帯・ガラスの壁・縦長の窓）
            style = C.pick(["punch", "punch", "ribbon", "curtain", "vertical"])
            bay = C.rr(3.0, 4.2); nb = max(1, int((F.w - 0.6) / bay)); bw = (F.w - 0.6) / nb
            nv = max(2, int((F.w - 0.8) / C.rr(1.2, 1.7))); vw = (F.w - 0.8) / nv
            for k in range(1, nF):
                z = fl[k]
                if style == "ribbon":
                    front.append(dict(s0=0.5, s1=F.w - 0.5, z0=z + 0.8, z1=z + fh - 0.5, d=0.12, fill=fill_sash("fix" if C.chance(0.3) else "slide", sash), ck=ck))
                elif style == "curtain":
                    front.append(dict(s0=0.25, s1=F.w - 0.25, z0=z + 0.12, z1=z + fh - 0.12, d=0.06, fill=fill_sash("slide", sash, transom=True), ck=ck, drip=False))
                elif style == "vertical":
                    for b in range(nv):
                        a = 0.4 + b * vw; front.append(dict(s0=a + 0.3, s1=a + vw - 0.3, z0=z + 0.5, z1=z + fh - 0.35, d=0.2, fill=fill_sash("fix", sash), ck=ck))
                else:
                    for b in range(nb):
                        a = 0.3 + b * bw; front.append(dict(s0=a + 0.35, s1=a + bw - 0.35, z0=z + 0.85, z1=z + fh - 0.55, d=0.15, fill=fill_sash("slide", sash), ck=ck))
        elif kind == "zakkyo":
            # v6.18 段階3：1つ窓（位置がばらばら）・2つ窓・横長の帯
            style = C.pick(["one", "one", "two", "band"])
            for k in range(1, nF):
                z = fl[k]
                if style == "two" and F.w > 6:
                    ww = min(1.6, F.w / 2 - 1.0)
                    for j in range(2):
                        a = (j + 0.5) * F.w / 2 - ww / 2; front.append(dict(s0=a, s1=a + ww, z0=z + 0.8, z1=z + fh - 0.6, d=0.13, fill=fill_sash("slide", sash, grill=C.chance(0.2)), ck=ck))
                elif style == "band":
                    front.append(dict(s0=0.6, s1=F.w - 0.6, z0=z + 0.9, z1=z + fh - 0.7, d=0.1, fill=fill_sash("slide", sash), ck=ck))
                else:
                    ww = min(F.w - 1.6, C.rr(1.8, 3.6)); a = C.rr(0.6, max(0.61, F.w - ww - 1.4))
                    front.append(dict(s0=a, s1=a + ww, z0=z + 0.75, z1=z + fh - 0.55, d=0.13, fill=fill_sash("slide", sash, grill=C.chance(0.2)), ck=ck))
        elif kind in ("shop", "filler"):
            for k in range(1, nF):
                z = fl[k]; nwin = 1 if F.w < 6 else 2
                for j in range(nwin):
                    ww = min(1.7, F.w / nwin - 1.0); a = (j + 0.5) * F.w / nwin - ww / 2
                    front.append(dict(s0=a, s1=a + ww, z0=z + 0.85, z1=z + 0.85 + C.pick([1.1, 1.3, 1.5]), d=0.12, fill=fill_sash("slide", sash, grill=C.chance(0.35), kiri=C.chance(0.3)), ck=ck))
        elif kind == "mansion":
            pass   # 表はバルコニーの奥の壁（掃き出し窓）
    else:
        for k in range(nF):
            z = fl[k]
            if C.chance(0.5):
                ww = C.rr(0.8, 1.5); a = C.rr(0.5, max(0.6, F.w - ww - 0.5))
                front.append(dict(s0=a, s1=a + ww, z0=z + 0.9, z1=z + 2.0, d=0.1, fill=None))
    # 横の壁の小窓（トイレ・階段の窓）
    side_ops = {"left": [], "right": []}
    if not filler:
        for nm in ("left", "right"):
            for k in range(1, nF):
                if C.chance(0.6):
                    a = C.rr(F.d * 0.2, max(F.d * 0.21, F.d - 1.6)); z = fl[k] + 1.2
                    side_ops[nm].append(dict(s0=a, s1=a + C.rr(0.45, 0.8), z0=z, z1=z + C.rr(0.5, 0.9), d=0.1, fill=fill_sash("fix" if C.chance(0.5) else "slide", (0.7, 0.7, 0.7), grill=C.chance(0.6))))
    # mansion：表の壁はバルコニーの奥（t0）。掃き出し窓
    if kind == "mansion":
        uw = C.rr(3.2, 4.6); nu = max(1, int(F.w / uw)); uw = F.w / nu
        for k in range(1, nF):
            for j in range(nu):
                a = j * uw
                front.append(dict(s0=a + 0.5, s1=a + uw - 0.9, z0=fl[k] + 0.05, z1=fl[k] + 2.05, d=0.12, fill=fill_sash("slide", sash, transom=False), drip=False))
                if uw > 3.6: front.append(dict(s0=a + uw - 0.75, s1=a + uw - 0.3, z0=fl[k] + 1.0, z1=fl[k] + 1.9, d=0.1, fill=fill_sash("fix", sash, grill=True)))
    opts["front_ops"] = front; opts["left_ops"] = side_ops["left"]; opts["right_ops"] = side_ops["right"]
    opts["t0"] = t0
    zs = fl[min(len(fl) - 1, 3)] if len(fl) > 3 else None
    opts["z_split"] = zs; opts["side_split"] = None
    rho_front = "lo" if filler or L.end else "hi"
    if filler: opts.update(rho_left="lo", rho_right="lo")
    out = bldg_box(C, F, H, (MI[fmat], tint, age), rho_front, opts)
    # mansion：表の壁の手前、1階のピロティの天井（t0 ぶん）を埋める
    if t0 > 0:
        a, b = F.P(0, 0), F.P(F.w, 0); a2, b2 = F.P(0, t0), F.P(F.w, t0)
        C.own([(a[0], a[1], gf), (a2[0], a2[1], gf), (b2[0], b2[1], gf), (b[0], b[1], gf)], MI["conc"], (0.8, 0.8, 0.78), 0.5, "mid")
        # 両端の袖壁
        for (p, q, N) in ((F.P(0, 0), F.P(0, t0), (-F.u[0], -F.u[1])), (F.P(F.w, t0), F.P(F.w, 0), F.u)):
            C.wall(p, q, N, 0.0, H, MI[fmat], tint, age, "mid")
        for (p, q, N) in ((F.P(0.25, t0), F.P(0.25, 0), F.u), (F.P(F.w - 0.25, 0), F.P(F.w - 0.25, t0), (-F.u[0], -F.u[1]))):
            C.wall(p, q, N, 0.0, H, MI[fmat], tint, age, "mid")
        C.own([(p[0], p[1], H) for p in [F.P(0, 0), F.P(F.w, 0), F.P(F.w, t0), F.P(0, t0)]], MI["conc"], (0.6, 0.6, 0.58), 0.7, "lo")
        balconies(C, F, fl[1:], uw, nu, t0, fmat, tint, age, sash)
    # 表の付属物
    p1, W1, p2, W2, A, B, N = out["front"]
    if p1 is not None and not filler:
        Lf, Wf = wall_frame(A, B, N)
        if not L.end and kind in ("zakkyo", "shop", "office"):
            # 店の看板（1階の上）・テント
            cat = shopcat
            nm = C.pick(SHOP[cat if cat != "office" else "office"])
            if kind != "office" or C.chance(0.6):
                fascia(C, Wf, p1, 0.3, Lf - 0.3, gf - 0.55, gf - 0.05, nm, cat)
            if kind in ("shop", "zakkyo") and C.chance(0.5 if kind == "shop" else 0.25):
                awning(C, Wf, p1, 0.4, Lf - 0.4, gf - 0.62, 1.1, C.pick([(0.6, 0.12, 0.1), (0.15, 0.3, 0.2), (0.2, 0.25, 0.45), (0.85, 0.8, 0.7), (0.5, 0.35, 0.2)]))
            if kind != "office": shopfront(C, Wf, Lf, cat, any(o.get("open") for o in front))
        if kind == "zakkyo" and not L.end:
            names = [C.pick(SHOP[C.pick(["bar", "bar", "food", "svc"])]) for _ in range(max(2, nF - 1))]
            zt = min(H - 0.4, gf + (nF - 1) * fh - 0.3)
            sode(C, Wf, p2 if p2 is not None else p1, C.pick([0.12, Lf - 0.12]), gf + 0.2, zt, names)
        if kind == "office":
            # 階ごとの帯（庇・スラブの縁）
            if C.chance(0.6):
                for k in range(1, nF):
                    z = fl[k] + 0.05; par = p1 if (zs is None or z < zs) else p2
                    bar(C, Wf, par, -0.05, Lf + 0.05, z - 0.12, z, 0.0, C.rr(0.08, 0.35), MI[fmat], tuple(min(1, c * 1.05) for c in tint), age)
            nm = C.pick(SHOP["office"])
            sid = C.sign(256, 64, "plate", text=nm, bg=(0.2, 0.2, 0.2), fg=(0.9, 0.9, 0.88))
            a = C.rr(0.4, max(0.5, Lf - 2.6)); C.signquad(sid, [Wf(a, gf + 0.1, 0.02), Wf(a + 2.2, gf + 0.1, 0.02), Wf(a + 2.2, gf + 0.65, 0.02), Wf(a, gf + 0.65, 0.02)], par=p1, facing=tdir(Wf))
        if kind != "mansion":
            # 雨どい（表の端）
            downpipe(C, Wf, p2 if p2 is not None else p1, C.pick([0.15, Lf - 0.15]), 0.0, H, col=C.pick([(0.62, 0.62, 0.6), (0.4, 0.36, 0.3)]))
    # 横の壁：雨どい・室外機・配管・目地・非常階段
    for nm in ("left", "right"):
        p1s, W1s, _, _, A, B, N = out[nm]
        if p1s is None: continue
        Ls, Ws = wall_frame(A, B, N)
        if not filler:
            downpipe(C, Ws, p1s, C.rr(0.3, Ls - 0.3), 0.0, H)
            for k in range(1, nF):
                if C.chance(0.45): acunit(C, Ws, p1s, C.rr(Ls * 0.2, Ls - 0.8), fl[k] + C.rr(0.2, 1.4))
            if C.chance(0.5): meter(C, Ws, p1s, C.rr(Ls * 0.4, Ls - 0.5), 1.3)
            if C.chance(0.6): seams(C, Ws, p1s, Ls, 0.0, H, every=C.pick([0.9, 1.8, 2.7]), col=tuple(c * 0.85 for c in stint))
            if kind in ("zakkyo", "office") and C.chance(0.35) and nF >= 4 and Ls > 8 and nm == ("left" if C.chance(0.5) else "right"):
                side_stair(C, Ws, p1s, Ls - 4.2, H - 0.5, fh, gf)
    # v6.18 段階3：低い店の一部はトタンの切妻屋根。事務所の一部は屋上の縁を高く厚く（冠のような帯）
    if kind == "shop" and nF <= 3 and C.chance(0.45):
        roof_gable_metal(C, F, H)
    else:
        para = (C.rr(1.3, 1.8), 0.3) if kind == "office" and C.chance(0.3) else (0.9, 0.2)
        roof_flat(C, F, H, t0=0.0, para=para, mat=MI[fmat] if fmat in ("mortar", "beige", "rc") else MI["mortar"], tint=tint if fmat in ("mortar", "beige", "rc") else stint, big=kind == "office", eq=not filler or C.chance(0.4))
    # 屋上の看板（架空の広告）
    if kind in ("zakkyo", "office", "shop") and not L.end and C.chance(0.3) and F.w > 6 and nF >= 3:
        ad_on_roof(C, F, H)
    return H

def ad_on_roof(C, F, H):
    w = min(F.w - 1, C.rr(4, 8)); h = C.rr(1.6, 2.6); a = (F.w - w) / 2; t = C.rr(1.0, 2.5)
    A = F.P(a, t); B = F.P(a + w, t); N = F.front
    L, W = wall_frame(A, B, N)
    C.gbegin(math.atan2(F.u[1], F.u[0]))
    for x in (0.3, w / 2, w - 0.3):
        C.beam(W(x, H, 0.0), W(x, H + 0.8 + h, 0.0), 0.08, MI["metal"], (0.45, 0.45, 0.43))
        C.beam(W(x, H, -1.2), W(x, H + 0.8 + h, 0.0), 0.06, MI["metal"], (0.45, 0.45, 0.43))
    C.box((W(w / 2, 0, -0.08)[0], W(w / 2, 0, -0.08)[1], H + 0.8), math.atan2(F.u[1], F.u[0]), w, 0.12, h, MI["metal"], (0.85, 0.85, 0.82))
    sid = C.sign(384, int(384 * h / w), "ad", text=C.pick(["月見そば", "しじま不動産", "夜鷹タクシー", "ほたる火酒造", "白鷺歯科", "ねこまた質店", "朧辻ホテル", "鬼灯ラムネ"]))
    C.signquad(sid, [W(0.05, H + 0.85, 0.005), W(w - 0.05, H + 0.85, 0.005), W(w - 0.05, H + 0.75 + h, 0.005), W(0.05, H + 0.75 + h, 0.005)], facing=tdir(W))
    C.gend("mid")

def balconies(C, F, zf, uw, nu, t0, fmat, tint, age, sash):
    """マンションのバルコニー：床・手すり壁（または金属の手すり）・隔て板・室外機・物干し金物"""
    solid = C.chance(0.6); rmat = MI[fmat] if fmat != "stile" else MI["mortar"]; rtint = tint
    rail = C.pick([(0.72, 0.73, 0.72), (0.35, 0.3, 0.26), (0.2, 0.2, 0.2)])
    yaw = math.atan2(F.u[1], F.u[0])
    for z in zf:
        for j in range(nu):
            a = j * uw; b = a + uw
            A = F.P(a, 0); B = F.P(b, 0); N = F.front
            L, W = wall_frame(A, B, N)
            C.gbegin(yaw)
            # 床（厚み 0.18、表に水切りの段）
            C.face([W(0, z, -t0), W(L, z, -t0), W(L, z, 0), W(0, z, 0)][::-1], MI["conc"], (0.75, 0.75, 0.72), 0.6, None, None)
            C.face([W(0, z - 0.18, 0), W(L, z - 0.18, 0), W(L, z - 0.18, -t0), W(0, z - 0.18, -t0)][::-1], MI["conc"], (0.85, 0.85, 0.82), 0.5, None, None)
            C.face([W(0, z - 0.18, 0), W(L, z - 0.18, 0), W(L, z, 0), W(0, z, 0)], rmat, rtint, age, None, None)
            if solid:
                # 手すり壁（厚み 0.12）と、上部の金属の笠木
                C.face([W(0, z, 0), W(L, z, 0), W(L, z + 1.1, 0), W(0, z + 1.1, 0)], rmat, rtint, age, None, None)
                C.face([W(0, z, -0.12), W(L, z, -0.12), W(L, z + 1.1, -0.12), W(0, z + 1.1, -0.12)][::-1], rmat, rtint, age * 0.6, None, None)
                C.face([W(0, z + 1.1, -0.12), W(L, z + 1.1, -0.12), W(L, z + 1.1, 0.02), W(0, z + 1.1, 0.02)][::-1], MI["metal"], rail, 0.4, None, None)
                if C.chance(0.3):   # 下に隙間（スリット）のある手すり壁
                    pass
            else:
                # 金属の手すり（縦の格子）と、すりガラスの板
                C.face([W(0, z + 0.15, -0.05), W(L, z + 0.15, -0.05), W(L, z + 0.95, -0.05), W(0, z + 0.95, -0.05)], MI["glass"], (0.55, 0.57, 0.58), 0.3, None, None)
                for x in [0.03 + k * 0.6 for k in range(int(L / 0.6) + 1)]:
                    C.box(W(min(x, L - 0.03), z, -0.05), yaw, 0.04, 0.04, 1.1, MI["metal"], rail)
                C.box(W(L / 2, z + 1.05, -0.05), yaw, L, 0.07, 0.06, MI["metal"], rail)
            # 隔て板（となりとの仕切り）
            if j < nu - 1:
                C.face([W(L - 0.02, z, -t0 + 0.1), W(L - 0.02, z, -0.15), W(L - 0.02, z + 1.9, -0.15), W(L - 0.02, z + 1.9, -t0 + 0.1)], MI["metal"], (0.9, 0.9, 0.88), 0.4, None, None)
                C.face([W(L - 0.02, z, -0.15), W(L - 0.02, z, -t0 + 0.1), W(L - 0.02, z + 1.9, -t0 + 0.1), W(L - 0.02, z + 1.9, -0.15)], MI["metal"], (0.9, 0.9, 0.88), 0.4, None, None)
            # 室外機・物干し
            if C.chance(0.75):
                x = L - 0.6 if C.chance(0.5) else 0.6; c = W(x, z, -t0 + 0.35)
                C.cbox(c, yaw, 0.8, 0.3, 0.6, 0.03, MI["metal"], (0.83, 0.83, 0.8))
                sid = C.sign(64, 48, "acfan"); C.signquad(sid, [W(x - 0.36, z + 0.05, -t0 + 0.505), W(x + 0.2, z + 0.05, -t0 + 0.505), W(x + 0.2, z + 0.55, -t0 + 0.505), W(x - 0.36, z + 0.55, -t0 + 0.505)], facing=tdir(W))
            if C.chance(0.5):
                C.cyl(W(0.3, z + 1.7, -0.5), W(L - 0.3, z + 1.7, -0.5), 0.015, 4, MI["metal"], (0.75, 0.75, 0.75), caps=False, own=False)
            C.gend("mid")
