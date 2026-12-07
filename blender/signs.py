"""v6.16 試作（?map=fict3d）：看板の絵（アトラス）を Blender で描く。店名・ロゴはすべて架空
字体は BIZ UDゴシック（Windows に入っている。SIL Open Font License 1.1）。CREDITS.md に記載
- 同じ看板（種類・文字・色が同じ）は1枚にまとめる
- 平面と文字を正射影のカメラで1枚に描き、blender/out/signs.png に書き出す。位置は sign_rects（px、左下が原点）
"""
import math
try:
    import bpy
except ImportError: bpy = None

FONT_B = "C:/Windows/Fonts/BIZ-UDGothicB.ttc"
FONT_R = "C:/Windows/Fonts/BIZ-UDGothicR.ttc"
PX = 0.01   # 1px の大きさ（Blender の単位）

def lin(c):
    return tuple(((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92 for v in c[:3])

def key(sg):
    return tuple(sorted((k, str(v)) for k, v in sg.items()))

def pack(signs, W=4096):
    """看板を棚詰めする。返り値：各看板のアトラスの長方形（x, y, w, h）と、アトラスの高さ"""
    uniq = {}; order = []
    for sg in signs:
        k = key(sg)
        if k not in uniq: uniq[k] = len(order); order.append(sg)
    idx = sorted(range(len(order)), key=lambda i: -order[i]["h"])
    rects = [None] * len(order); x = y = rowh = 0; pad = 8   # v6.18：4→8（縁の塗り足し 3px とミップマップのにじみの分）
    for i in idx:
        w, h = order[i]["w"], order[i]["h"]
        if x + w + pad > W: x = 0; y += rowh + pad; rowh = 0
        rects[i] = (x + pad // 2, y + pad // 2, w, h); x += w + pad; rowh = max(rowh, h)
    H = 1
    while H < y + rowh + pad: H *= 2
    per = [rects[uniq[key(sg)]] for sg in signs]
    return per, order, rects, W, H

class Canvas:
    def __init__(s, W, H):
        s.W, s.H = W, H; s.z = 0.0; s.mats = {}; s.texts = []
        s.col = bpy.data.collections.new("SIGNS")
        s.fb = bpy.data.fonts.load(FONT_B, check_existing=True); s.fr = bpy.data.fonts.load(FONT_R, check_existing=True)
    def mat(s, c):
        c = lin(c); k = tuple(round(v, 4) for v in c)
        if k not in s.mats:
            m = bpy.data.materials.new("sg%d" % len(s.mats)); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
            e = nt.nodes.new("ShaderNodeEmission"); e.inputs[0].default_value = (*c, 1); o = nt.nodes.new("ShaderNodeOutputMaterial")
            nt.links.new(e.outputs[0], o.inputs[0]); s.mats[k] = m
        return s.mats[k]
    def rect(s, x, y, w, h, c):
        s.z += 0.001
        me = bpy.data.meshes.new("r"); me.from_pydata([(x * PX, y * PX, s.z), ((x + w) * PX, y * PX, s.z), ((x + w) * PX, (y + h) * PX, s.z), (x * PX, (y + h) * PX, s.z)], [], [(0, 1, 2, 3)])
        me.materials.append(s.mat(c)); ob = bpy.data.objects.new("r", me); s.col.objects.link(ob)
    def poly(s, pts, c):
        s.z += 0.001
        me = bpy.data.meshes.new("p"); me.from_pydata([(x * PX, y * PX, s.z) for x, y in pts], [], [tuple(range(len(pts)))])
        me.materials.append(s.mat(c)); ob = bpy.data.objects.new("p", me); s.col.objects.link(ob)
    def circle(s, cx, cy, r, c, n=24):
        s.poly([(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)], c)
    def text(s, t, x, y, w, h, c, bold=True, vertical=False, fill=0.86):
        """長方形 (x, y, w, h) の中に収まるように文字を置く（縦書きは1字ずつ改行）"""
        s.z += 0.001
        cu = bpy.data.curves.new("t", "FONT"); cu.body = "\n".join(t) if vertical else t
        cu.font = s.fb if bold else s.fr; cu.align_x = "CENTER"; cu.align_y = "CENTER"; cu.size = 1.0
        if vertical: cu.space_line = 0.92
        ob = bpy.data.objects.new("t", cu); ob.data.materials.append(s.mat(c)); s.col.objects.link(ob)
        ob.location = ((x + w / 2) * PX, (y + h / 2) * PX, s.z)
        s.texts.append((ob, w * PX * fill, h * PX * fill))
    def fit(s):
        bpy.context.view_layer.update()
        for ob, w, h in s.texts:
            d = ob.dimensions
            k = min(w / max(d.x, 1e-6), h / max(d.y, 1e-6)); ob.scale = (k, k, 1)

def draw(cv, sg, r):
    x, y, w, h = r; k = sg["kind"]; bg = sg.get("bg", (0.9, 0.9, 0.9)); fg = sg.get("fg", (0.1, 0.1, 0.1)); t = sg.get("text", "")
    R = cv.rect; T = cv.text
    if k in ("fascia", "plate"):
        R(x - 3, y - 3, w + 6, h + 6, bg); R(x, y, w, h, bg); R(x + 2, y + 2, w - 4, 2, tuple(v * 0.8 for v in bg)); T(t, x + h * 0.3, y, w - h * 0.6, h, fg, fill=0.8)
    elif k == "sode":
        # v6.18：金属の縁（にじみ防止に外へ 3px はみ出して塗る）→ 地 → 縦書き（1字ずつ。長音は縦棒、空白は詰める）。上下左右に余白
        edge = tuple(v * 0.55 for v in bg) if sum(bg) > 1.2 else (0.55, 0.55, 0.55)
        R(x - 3, y - 3, w + 6, h + 6, edge); R(x + 5, y + 5, w - 10, h - 10, bg)
        tv = t.replace(" ", "").replace("　", "").replace("ー", "丨").replace("-", "丨")
        T(tv, x + 14, y + 16, w - 28, h - 32, fg, vertical=True, fill=1.0)
    elif k == "polead":
        R(x, y, w, h, (0.95, 0.85, 0.2)); R(x + 4, y + h - 40, w - 8, 36, (0.1, 0.1, 0.1))
        T("この先", x + 4, y + h - 40, w - 8, 36, (0.95, 0.85, 0.2), fill=0.8); T(t.replace(" ", ""), x + 6, y + 6, w - 12, h - 52, (0.1, 0.1, 0.1), vertical=True)
    elif k == "chimney":
        R(x, y, w, h, (0.16, 0.15, 0.14)); T(t, x + 4, y + 8, w - 8, h - 16, (0.95, 0.93, 0.88), vertical=True)
    elif k == "board":
        R(x, y, w, h, bg); R(x + 8, y + 8, w - 16, h - 16, tuple(v * 1.2 for v in bg)); T(t, x + 20, y + 10, w - 40, h - 20, fg)
    elif k == "noren":
        R(x, y, w, h, bg)
        for i in (1, 2): R(x + w * i / 3 - 2, y, 4, h * 0.82, tuple(v * 0.55 for v in bg))
        T(t, x + w * 0.1, y + h * 0.12, w * 0.8, h * 0.7, (0.96, 0.95, 0.92))
    elif k == "conbini":
        R(x, y, w, h, (0.96, 0.94, 0.88))
        for i, c in enumerate(((0.45, 0.08, 0.16), (0.95, 0.62, 0.12), (0.45, 0.08, 0.16))): R(x + 10 + i * 26, y + 8, 18, h - 16, c)
        T("ヨミセマート", x + 100, y, w - 140, h, (0.45, 0.08, 0.16), fill=0.78)
        R(x, y, w, 5, (0.45, 0.08, 0.16))
    elif k == "parkP":
        R(x, y, w, h, (0.96, 0.96, 0.96)); R(x + 10, y + h - w + 10, w - 20, w - 20, (0.1, 0.3, 0.7)); T("P", x + 10, y + h - w + 10, w - 20, w - 20, (1, 1, 1), fill=0.8)
        T("パークあかり", x + 8, y + 56, w - 16, 44, (0.1, 0.3, 0.7)); T("30分 200円", x + 8, y + 10, w - 16, 40, (0.15, 0.15, 0.15), bold=False)
    elif k == "street":
        R(x, y, w, h, (0.1, 0.3, 0.62)); R(x + 5, y + 5, w - 10, h - 10, (0.96, 0.96, 0.96)); R(x + 9, y + 9, w - 18, h - 18, (0.1, 0.3, 0.62))
        T(t, x + 14, y + h * 0.36, w - 28, h * 0.56, (1, 1, 1)); T(sg.get("sub", ""), x + 14, y + 10, w - 28, h * 0.26, (1, 1, 1), bold=False)
    elif k == "stop":
        R(x, y, w, h, (0.78, 0.1, 0.1)); T("止まれ", x + 4, y + 4, w - 8, h - 8, (1, 1, 1))
    elif k == "ped":
        R(x, y, w, h, (0.04, 0.04, 0.04)); on = sg.get("on"); red = sg.get("red")
        c = ((0.95, 0.15, 0.1) if red else (0.1, 0.9, 0.6)) if on else ((0.2, 0.06, 0.05) if red else (0.05, 0.2, 0.14))
        cv.circle(x + w / 2, y + h * 0.8, h * 0.1, c); R(x + w * 0.4, y + h * 0.38, w * 0.2, h * 0.3, c)
        if red: R(x + w * 0.4, y + h * 0.1, w * 0.08, h * 0.3, c); R(x + w * 0.52, y + h * 0.1, w * 0.08, h * 0.3, c)
        else: cv.poly([(x + w * 0.4, y + h * 0.38), (x + w * 0.48, y + h * 0.38), (x + w * 0.36, y + h * 0.1), (x + w * 0.28, y + h * 0.1)], c); cv.poly([(x + w * 0.52, y + h * 0.38), (x + w * 0.6, y + h * 0.38), (x + w * 0.72, y + h * 0.1), (x + w * 0.64, y + h * 0.1)], c)
    elif k == "acfan":
        R(x, y, w, h, (0.82, 0.82, 0.79)); cv.circle(x + h * 0.5 + 2, y + h / 2, h * 0.44, (0.3, 0.3, 0.3))
        for rr in (0.36, 0.27, 0.18): cv.circle(x + h * 0.5 + 2, y + h / 2, h * rr, (0.12, 0.12, 0.12) if rr != 0.27 else (0.35, 0.35, 0.35))
        cv.circle(x + h * 0.5 + 2, y + h / 2, h * 0.08, (0.6, 0.6, 0.6))
        for i in range(5): R(x + h + 4, y + 6 + i * (h - 12) / 5, w - h - 8, 2, (0.6, 0.6, 0.58))
    elif k == "vending":
        b = sg.get("body", (0.9, 0.9, 0.9)); R(x, y, w, h, b)
        R(x + 8, y + h * 0.42, w - 16, h * 0.52, (0.85, 0.88, 0.9))
        cols = [(0.8, 0.1, 0.1), (0.95, 0.75, 0.1), (0.1, 0.3, 0.7), (0.15, 0.5, 0.2), (0.9, 0.9, 0.9), (0.4, 0.2, 0.1), (0.95, 0.5, 0.1), (0.1, 0.1, 0.1)]
        for row in range(3):
            for i in range(6):
                cx = x + 12 + i * (w - 24) / 6; cy = y + h * 0.45 + row * h * 0.165
                R(cx + 2, cy + 10, (w - 24) / 6 - 4, h * 0.11, cols[(row * 5 + i * 3) % len(cols)])
                R(cx + 4, cy + 2, (w - 24) / 6 - 8, 5, (0.2, 0.2, 0.2))
        R(x + 10, y + h * 0.2, w - 20, h * 0.16, (0.1, 0.1, 0.12)); R(x + w * 0.62, y + h * 0.25, w * 0.2, h * 0.06, (0.2, 0.6, 0.3))
        R(x + 14, y + 8, w - 28, h * 0.08, (0.05, 0.05, 0.05))
    elif k == "payfront":
        R(x, y, w, h, (0.85, 0.84, 0.78)); R(x + 8, y + h * 0.62, w - 16, h * 0.22, (0.1, 0.25, 0.3)); T("精算機", x + 8, y + h * 0.86, w - 16, h * 0.12, (0.1, 0.3, 0.7))
        for i in range(3):
            for j in range(3): R(x + 10 + i * (w - 20) / 3, y + h * 0.32 + j * h * 0.08, (w - 20) / 3 - 4, h * 0.06, (0.6, 0.6, 0.6))
        R(x + 10, y + h * 0.1, w - 20, h * 0.1, (0.15, 0.15, 0.15))
    elif k == "num":
        R(x, y, w, h, (0.2, 0.2, 0.21)); T(t, x + 4, y + 4, w - 8, h - 8, (0.95, 0.95, 0.92))
    elif k == "ad":
        bgc = [(0.95, 0.85, 0.2), (0.12, 0.3, 0.6), (0.85, 0.2, 0.15), (0.96, 0.95, 0.9), (0.15, 0.45, 0.3)][hash(t) % 5]
        fgc = (0.1, 0.1, 0.1) if bgc[0] + bgc[1] > 1.5 else (1, 1, 1)
        R(x, y, w, h, bgc); R(x, y, w, h * 0.12, tuple(v * 0.7 for v in bgc)); T(t, x + w * 0.06, y + h * 0.18, w * 0.88, h * 0.72, fgc)
    elif k == "goods":   # v6.18：店の棚の品物（段ごとに色とりどりの箱と瓶。種類 g0〜g3）
        import random as _r
        rnd = _r.Random(t); R(x - 3, y - 3, w + 6, h + 6, (0.35, 0.3, 0.25)); R(x, y, w, h, (0.82, 0.8, 0.74))
        pal = [(0.85, 0.15, 0.12), (0.95, 0.75, 0.15), (0.15, 0.35, 0.7), (0.2, 0.55, 0.3), (0.95, 0.95, 0.92), (0.55, 0.3, 0.15), (0.95, 0.5, 0.2), (0.2, 0.2, 0.22), (0.9, 0.6, 0.7)]
        rows = 4; rh = h / rows; bottles = t.startswith("b")   # b0〜b3：飲食の店の瓶の棚
        if bottles: pal = [(0.12, 0.3, 0.15), (0.35, 0.2, 0.08), (0.75, 0.8, 0.78), (0.1, 0.12, 0.25), (0.55, 0.12, 0.1), (0.85, 0.7, 0.3)]
        for rr in range(rows):
            yy = y + rr * rh; R(x, yy, w, 4, (0.45, 0.38, 0.3))
            xx = x + 3
            while xx < x + w - 6:
                if bottles:
                    c = rnd.choice(pal); bh = rnd.uniform(0.6, 0.9) * (rh - 8); R(xx, yy + 4, 7, bh * 0.7, c); R(xx + 2, yy + 4, 3, bh, c); R(xx + 1, yy + 4 + bh * 0.35, 5, bh * 0.2, (0.92, 0.9, 0.82)); xx += 7 + rnd.randint(1, 3)
                else:
                    bw = rnd.randint(6, 16); bh = rnd.uniform(0.45, 0.85) * (rh - 6)
                    R(xx, yy + 4, min(bw, x + w - 3 - xx), bh, rnd.choice(pal)); xx += bw + rnd.randint(1, 3)
    elif k == "aboard":   # v6.18：立て看板（黒板に手書き風の文字）
        R(x - 3, y - 3, w + 6, h + 6, (0.45, 0.32, 0.2)); R(x + 6, y + 6, w - 12, h - 12, bg)
        T(t, x + 12, y + h * 0.55, w - 24, h * 0.36, (0.96, 0.95, 0.88), fill=0.9)
        T("おいしい" if "ランチ" in t or "定食" in t or "おすすめ" in t else "どうぞ", x + 12, y + h * 0.32, w - 24, h * 0.18, (0.95, 0.85, 0.4), bold=False, fill=0.85)
        if "ランチ" in t or "定食" in t: T("800円", x + 12, y + 12, w - 24, h * 0.18, (0.96, 0.95, 0.88), fill=0.85)
    elif k == "nobori":   # v6.18：のぼり（縦書き。上に白い帯）
        R(x - 3, y - 3, w + 6, h + 6, bg); R(x, y + h - 22, w, 22, (0.96, 0.95, 0.92))
        T(t.replace("ー", "丨"), x + 8, y + 10, w - 16, h - 42, (1, 1, 1) if sum(bg) < 1.9 else (0.12, 0.1, 0.1), vertical=True, fill=1.0)
    else:
        R(x, y, w, h, bg); T(t, x, y, w, h, fg)

def render_atlas(signs, path):
    per, order, rects, W, H = pack(signs)
    sc = bpy.data.scenes.new("SIGNS"); cv = Canvas(W, H); sc.collection.children.link(cv.col)
    for sg, r in zip(order, rects): draw(cv, sg, r)
    cv.fit()
    cam = bpy.data.objects.new("scam", bpy.data.cameras.new("scam")); cam.data.type = "ORTHO"; cam.data.ortho_scale = max(W, H) * PX
    cam.location = (W * PX / 2, H * PX / 2, 10); sc.collection.objects.link(cam); sc.camera = cam
    sc.render.engine = "CYCLES"; sc.cycles.samples = 16; sc.cycles.use_denoising = False; sc.render.resolution_x = W; sc.render.resolution_y = H; sc.render.resolution_percentage = 100
    sc.render.filter_size = 1.0; sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"
    sc.world = bpy.data.worlds.new("sw"); sc.world.color = (0, 0, 0)
    sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGB"; sc.render.filepath = path
    sc.cycles.device = "GPU"
    bpy.ops.render.render(write_still=True, scene=sc.name)
    return per, W, H
