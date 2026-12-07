"""v6.16 試作（?map=fict3d）：Blender（bpy）で架空の街を組み立て、Cycles で光と影を焼き付けて、ゲーム用に書き出す
使い方（Blender 5.2。すべて blender/ のスクリプトから同じ街ができる）：
  set B="C:/Program Files/Blender Foundation/Blender 5.2/blender.exe"
  "$B" -b --factory-startup -P blender/build.py -- scene            # 街を組み立てて blender/out/city.blend に保存（看板の絵も描く）
  "$B" -b blender/out/city.blend -P blender/build.py -- still [view…] [samples]   # Cycles の静止画（shots/blender-trial/<view>_a.png）
  "$B" -b blender/out/city.blend -P blender/build.py -- bake [samples]           # ライトマップを焼く（blender/out/lm_p<k>.exr）
  "$B" -b blender/out/city.blend -P blender/build.py -- bake sun [samples]       # v6.21：晴れの光で焼く（blender/out/lm_sun_p<k>.exr と空 sky_sun.exr。city.blend は曇りのまま）
  "$B" -b blender/out/city.blend -P blender/build.py -- export                   # game/fict3d/ に glb とテクスチャを書き出す
"""
import sys, os, math, time, json
D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, D)
import bpy
import numpy as np

# v6.25：FICT_MAP（省略時 f1）でマップを切り替える。f1 以外は blender/out_<名前>/ と game/fict3d_<名前>/ に書く
MAPN = os.environ.get("FICT_MAP", "f1").lower(); SUF = "" if MAPN == "f1" else "_" + MAPN
ROOT = os.path.dirname(D); OUT = os.path.join(D, "out" + SUF); ASSETS = os.path.join(D, "assets"); GAME = os.path.join(ROOT, "game", "fict3d" + SUF); SHOTS = os.path.join(ROOT, "shots", "blender-trial")
os.makedirs(OUT, exist_ok=True)
PAGE = 4096; PAD = 3; CELL = 100.0
EXPOSURE = 0.0; SKY_STRENGTH = 1.0; LIGHT_STRENGTH = 40.0   # v6.18：店の中の照明の強さ
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

def log(*a): print("[fict3d]", *a, flush=True)

# ---------- 共通：Cycles と GPU ----------
def setup_cycles(sc, samples=128):
    sc.render.engine = "CYCLES"
    pr = bpy.context.preferences.addons["cycles"].preferences
    pr.compute_device_type = "OPTIX"; pr.get_devices()
    for d in pr.devices: d.use = d.type == "OPTIX"
    sc.cycles.device = "GPU"; sc.cycles.samples = samples
    sc.cycles.max_bounces = 6; sc.cycles.diffuse_bounces = 3; sc.cycles.glossy_bounces = 2; sc.cycles.transmission_bounces = 2; sc.cycles.caustics_reflective = False; sc.cycles.caustics_refractive = False
    sc.cycles.sample_clamp_indirect = 4.0
    sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"; sc.view_settings.exposure = EXPOSURE

# ---------- 材質 ----------
def nodes_helpers(nt):
    N = nt.nodes; Lk = nt.links
    def node(t, **kw):
        n = N.new(t)
        for k, v in kw.items():
            if k.startswith("_"): n.inputs[int(k[1:])].default_value = v
            else: setattr(n, k, v)
        return n
    def link(a, b): Lk.new(a, b)
    def math_(op, a, b=None, clamp=False):
        n = N.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: Lk.new(v, n.inputs[i])
        return n.outputs[0]
    return node, link, math_

def grime_group():
    """汚れ（雨だれ・色ムラ・足元の泥はね・隅の暗がり）。入力：age（古さ）・drip（窓の下の雨だれ）。出力：明るさの倍率"""
    if "GRIME" in bpy.data.node_groups: return bpy.data.node_groups["GRIME"]
    ng = bpy.data.node_groups.new("GRIME", "ShaderNodeTree")
    ng.interface.new_socket("age", in_out="INPUT", socket_type="NodeSocketFloat"); ng.interface.new_socket("drip", in_out="INPUT", socket_type="NodeSocketFloat")
    ng.interface.new_socket("g", in_out="OUTPUT", socket_type="NodeSocketFloat")
    node, link, M = nodes_helpers(ng)
    gi = node("NodeGroupInput"); go = node("NodeGroupOutput"); geo = node("ShaderNodeNewGeometry")
    age = gi.outputs["age"]; drip = gi.outputs["drip"]
    sep = node("ShaderNodeSeparateXYZ"); link(geo.outputs["Normal"], sep.inputs[0]); vert = M("SUBTRACT", 1.0, M("ABSOLUTE", sep.outputs[2]))
    pz = node("ShaderNodeSeparateXYZ"); link(geo.outputs["Position"], pz.inputs[0])
    # 色ムラ（大きな斑）
    n1 = node("ShaderNodeTexNoise", _2=0.35, _3=4.0, _4=0.6); link(geo.outputs["Position"], n1.inputs["Vector"])
    mot = node("ShaderNodeMapRange", _1=0.3, _2=0.7, _3=0.86, _4=1.08); link(n1.outputs["Fac"], mot.inputs[0])
    mott = M("ADD", 1.0, M("MULTIPLY", M("SUBTRACT", mot.outputs[0], 1.0), M("ADD", 0.4, M("MULTIPLY", age, 0.6))))
    # 縦の雨だれ（横に細かく、縦に長いノイズ）
    mp = node("ShaderNodeMapping", vector_type="POINT"); mp.inputs["Scale"].default_value = (5.0, 5.0, 0.16); link(geo.outputs["Position"], mp.inputs[0])
    n2 = node("ShaderNodeTexNoise", _2=1.5, _3=2.0, _4=0.5); link(mp.outputs[0], n2.inputs["Vector"])
    st = node("ShaderNodeMapRange", _1=0.45, _2=0.75, _3=0.0, _4=1.0); st.clamp = True; link(n2.outputs["Fac"], st.inputs[0])
    sdark = M("SUBTRACT", 1.0, M("MULTIPLY", M("MULTIPLY", st.outputs[0], vert), M("MULTIPLY", age, 0.5)))
    # 窓の下の雨だれ（細かい筋）
    mp2 = node("ShaderNodeMapping", vector_type="POINT"); mp2.inputs["Scale"].default_value = (16.0, 16.0, 0.5); link(geo.outputs["Position"], mp2.inputs[0])
    n3 = node("ShaderNodeTexNoise", _2=1.2, _3=2.0, _4=0.5); link(mp2.outputs[0], n3.inputs["Vector"])
    st2 = node("ShaderNodeMapRange", _1=0.4, _2=0.7, _3=0.25, _4=1.0); st2.clamp = True; link(n3.outputs["Fac"], st2.inputs[0])
    ddark = M("SUBTRACT", 1.0, M("MULTIPLY", M("MULTIPLY", drip, st2.outputs[0]), M("ADD", 0.25, M("MULTIPLY", age, 0.3))))
    # 足元の泥はね（壁の下 0.6m）
    sp = node("ShaderNodeMapRange", _1=0.0, _2=0.7, _3=1.0, _4=0.0); sp.clamp = True; link(pz.outputs[2], sp.inputs[0])
    splash = M("SUBTRACT", 1.0, M("MULTIPLY", M("MULTIPLY", sp.outputs[0], vert), M("MULTIPLY", age, 0.25)))
    # 隅の暗がり（AO）
    ao = node("ShaderNodeAmbientOcclusion", samples=4); ao.inputs["Distance"].default_value = 0.7
    aot = M("ADD", 0.45, M("MULTIPLY", ao.outputs["AO"], 0.55))
    aot = M("ADD", 1.0, M("MULTIPLY", M("SUBTRACT", aot, 1.0), M("ADD", 0.5, M("MULTIPLY", age, 0.5))))
    # 焼くときは AO を使わない（焼き付け自体が隅の暗がりを含む。AO の光線が重く、焼き付けが何倍も遅くなる）
    md = node("ShaderNodeGroup"); md.node_tree = mode_group()
    aot = M("ADD", 1.0, M("MULTIPLY", M("SUBTRACT", aot, 1.0), md.outputs[0]))
    g = M("MULTIPLY", M("MULTIPLY", M("MULTIPLY", mott, sdark), M("MULTIPLY", ddark, splash)), aot)
    link(g, go.inputs["g"])
    return ng

def mode_group():
    """描く（1）か焼く（0）かの切り替え。焼くときは絵と色味を外し、汚れだけを白地に掛ける（色味はゲームで頂点の色として掛ける）"""
    if "MODE" in bpy.data.node_groups: return bpy.data.node_groups["MODE"]
    ng = bpy.data.node_groups.new("MODE", "ShaderNodeTree"); ng.interface.new_socket("v", in_out="OUTPUT", socket_type="NodeSocketFloat")
    v = ng.nodes.new("ShaderNodeValue"); v.name = "VAL"; v.outputs[0].default_value = 1.0; o = ng.nodes.new("NodeGroupOutput"); ng.links.new(v.outputs[0], o.inputs[0])
    return ng

def set_mode(v): bpy.data.node_groups["MODE"].nodes["VAL"].outputs[0].default_value = float(v)

def load_img(path, color=True):
    im = bpy.data.images.load(path, check_existing=True)
    im.colorspace_settings.name = "sRGB" if color else "Non-Color"
    return im

def prep_textures():
    """CC0 の色の絵を、素材ごとに彩度と明るさをそろえた絵にする（Blender の静止画とゲームのアトラスで同じものを使う）"""
    from citygen import MATS
    d = os.path.join(OUT, "tex"); os.makedirs(d, exist_ok=True)
    for name, asset, sc, sat, lum, con in MATS:
        if not asset: continue
        p = os.path.join(d, name + ".png")
        if os.path.exists(p): continue
        im = bpy.data.images.load(os.path.join(ASSETS, asset, "diff.jpg")); W, H = im.size
        a = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)[:, :, :3]
        lin = np.where(a > 0.04045, ((a + 0.055) / 1.055) ** 2.4, a / 12.92)
        L = lin @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
        Lm = float(L.mean()); lin = L[..., None] + sat * (lin - L[..., None]); lin = Lm + con * (lin - Lm)
        lin = np.clip(lin * (lum / max(1e-4, Lm)), 0, 1)
        srgb = np.where(lin > 0.0031308, 1.055 * lin ** (1 / 2.4) - 0.055, lin * 12.92)
        out = bpy.data.images.new(name + "_prep", W, H); out.pixels.foreach_set(np.concatenate([srgb, np.ones((H, W, 1), np.float32)], 2).ravel())
        out.filepath_raw = p; out.file_format = "PNG"; out.save(); bpy.data.images.remove(out); bpy.data.images.remove(im)
        log("prep", name)

def make_material(i, signs_path=None):
    from citygen import MATS
    name, asset, scale = MATS[i][:3]
    m = bpy.data.materials.new("M_" + name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    node, link, M = nodes_helpers(nt)
    out = node("ShaderNodeOutputMaterial"); bs = node("ShaderNodeBsdfPrincipled"); link(bs.outputs[0], out.inputs[0])
    uv = node("ShaderNodeUVMap", uv_map="UV0")
    col = node("ShaderNodeAttribute", attribute_name="Col", attribute_type="GEOMETRY")
    age = node("ShaderNodeAttribute", attribute_name="age", attribute_type="GEOMETRY"); drip = node("ShaderNodeAttribute", attribute_name="drip", attribute_type="GEOMETRY")
    gr = node("ShaderNodeGroup"); gr.node_tree = grime_group(); link(age.outputs["Fac"], gr.inputs["age"]); link(drip.outputs["Fac"], gr.inputs["drip"])
    md = node("ShaderNodeGroup"); md.node_tree = mode_group()
    g = gr.outputs["g"]
    if asset:
        d = os.path.join(ASSETS, asset)
        tx = node("ShaderNodeTexImage"); tx.image = load_img(os.path.join(OUT, "tex", name + ".png")); link(uv.outputs[0], tx.inputs[0])
        tn = node("ShaderNodeTexImage"); tn.image = load_img(os.path.join(d, "nor.jpg"), False); link(uv.outputs[0], tn.inputs[0])
        tr = node("ShaderNodeTexImage"); tr.image = load_img(os.path.join(d, "rough.jpg"), False); link(uv.outputs[0], tr.inputs[0])
        nm = node("ShaderNodeNormalMap", uv_map="UV0"); link(tn.outputs[0], nm.inputs["Color"]); link(nm.outputs[0], bs.inputs["Normal"])
        link(tr.outputs[0], bs.inputs["Roughness"])
        base = tx.outputs[0]
    elif name == "sign":
        tx = node("ShaderNodeTexImage"); tx.image = load_img(signs_path); tx.interpolation = "Linear"; link(uv.outputs[0], tx.inputs[0]); base = tx.outputs[0]
        bs.inputs["Roughness"].default_value = 0.45
    elif name == "light":   # v6.18：店の中の照明。焼き付けでは光って店の中を照らす（色は頂点の色味）
        base = None; link(col.outputs["Color"], bs.inputs["Emission Color"]); bs.inputs["Emission Strength"].default_value = LIGHT_STRENGTH
    else:   # ガラス
        base = None; bs.inputs["Roughness"].default_value = 0.03; bs.inputs["Specular IOR Level"].default_value = 0.6
    # 描く：絵 × 色味 × 汚れ／焼く：汚れだけ（白地）
    mixc = node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); mixc.inputs["Factor"].default_value = 1.0
    if base is not None: link(base, mixc.inputs["A"])
    else: mixc.inputs["A"].default_value = (1, 1, 1, 1)
    link(col.outputs["Color"], mixc.inputs["B"])
    rend = node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); rend.inputs["Factor"].default_value = 1.0; link(mixc.outputs["Result"], rend.inputs["A"])
    gcol = node("ShaderNodeCombineColor"); link(g, gcol.inputs[0]); link(g, gcol.inputs[1]); link(g, gcol.inputs[2])
    link(gcol.outputs[0], rend.inputs["B"])
    sw = node("ShaderNodeMix", data_type="RGBA"); link(md.outputs[0], sw.inputs["Factor"]); link(gcol.outputs[0], sw.inputs["A"]); link(rend.outputs["Result"], sw.inputs["B"])
    link(sw.outputs["Result"], bs.inputs["Base Color"])
    # 焼き付け用の絵（ページごとに差し替える）
    lu = node("ShaderNodeUVMap", uv_map="LM"); li = node("ShaderNodeTexImage"); li.name = "LMIMG"; link(lu.outputs[0], li.inputs[0])
    nt.nodes.active = li
    return m

def wire_material():
    m = bpy.data.materials.new("M_wire"); m.use_nodes = True; bs = m.node_tree.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1); bs.inputs["Roughness"].default_value = 0.5
    return m

# ---------- 展開（chart を棚詰めしてページに置く） ----------
BIN = 1024   # 焼き付けは 1024px の区画（bin）ごとに行う（Blender の焼き付けは「画像の画素数×面の数」に比例して遅くなるため）
def pack_charts(charts):
    """chart を 1024px の bin に棚詰めし、bin を 4×4 でページ（4096px）に並べる。返り値：chart ごとの (page, x, y, bin)"""
    sz = []
    # v6.18：区画（1018px）に入らない chart（長さ 185m の縁石など 24個）は密度を下げて収める。
    # v6.16 は大きさだけ切り詰めて座標はそのままだったので、焼き付けの座標がとなりの chart にはみ出していた
    for c in charts:
        c[2] = min(c[2], (BIN - 2 * PAD - 2) / max(c[0], c[1]))
    for w, h, rho in charts:
        sz.append((min(BIN - 2 * PAD, max(2, math.ceil(w * rho) + 1)), min(BIN - 2 * PAD, max(2, math.ceil(h * rho) + 1))))
    order = sorted(range(len(charts)), key=lambda i: (-sz[i][1], -sz[i][0]))
    place = [None] * len(charts); b = 0; x = y = rowh = 0; per = (PAGE // BIN) ** 2; nb = PAGE // BIN
    for i in order:
        w, h = sz[i]; W, H = w + 2 * PAD, h + 2 * PAD
        if x + W > BIN: x = 0; y += rowh; rowh = 0
        if y + H > BIN: b += 1; x = y = rowh = 0
        pg, k = divmod(b, per); bx, by = k % nb, k // nb
        place[i] = (pg, bx * BIN + x + PAD, by * BIN + y + PAD, b); x += W; rowh = max(rowh, H)
    return place, b // per + 1, b + 1

# ---------- 街を組み立てる ----------
def build_scene():
    import citygen, signs
    from citygen import MATS, MI
    t0 = time.time(); C, lay = citygen.generate(); log("generate", len(C.faces), "faces", round(time.time() - t0, 1), "s")
    # 外接箱の group に入らずに chart が無い面：自分の面に chart を作る
    fix = 0
    for i, f in enumerate(C.faces):
        if f[3] is None or f[3] == -1:
            V = f[0]; from citygen import fnormal, sub, dot, norm, cross
            n = fnormal(V); e1 = norm(sub(V[1], V[0])); e2 = cross(n, e1)
            L = [(dot(sub(v, V[0]), e1), dot(sub(v, V[0]), e2)) for v in V]; mx = min(p[0] for p in L); my = min(p[1] for p in L); L = [(p[0] - mx, p[1] - my) for p in L]
            c = C.chart(max(p[0] for p in L), max(p[1] for p in L), "lo"); C.faces[i] = (V, f[1], L, c, f[4], f[5], f[6], False, f[8]); fix += 1
    log("charts without group fixed", fix)
    # 看板の絵
    sp = os.path.join(OUT, "signs.png")
    per, SW, SH = signs.render_atlas(C.signs, sp)
    log("signs", len(C.signs), "atlas", SW, SH)
    scene = bpy.data.scenes["Scene"]
    for nm in ("Cube", "Light", "Camera"):
        if nm in bpy.data.objects: bpy.data.objects.remove(bpy.data.objects[nm])
    # 展開
    place, npages, nbins = pack_charts(C.charts); log("lightmap pages", npages, "bins", nbins)
    prep_textures()
    mats = [make_material(i, sp) for i in range(len(MATS))]
    # 面をオブジェクトごとに分ける：(ページ, 区画, 種類)。種類 m＝本体、d＝細かい部品、n＝焼き付けのときに隠す細かい部品
    # v6.18：n は、地面に貼った模様（補修跡・白線など。地面と同じ高さに重なり、焼き付けで地面をふさいで真っ黒な帯になっていた）、
    # 看板の絵、C.nobake に入れた部品（看板の箱・袖看板・室外機）
    def nob(fi, f):
        if not f[7]: return False
        if fi in C.nobake or f[4] == MI["sign"]: return True
        V = f[0]; from citygen import fnormal
        return max(v[2] for v in V) < 0.15 and fnormal(V)[2] > 0.9
    buckets = {}; nnb = 0
    for fi, f in enumerate(C.faces):
        V = f[0]; cx = sum(v[0] for v in V) / len(V); cy = sum(v[1] for v in V) / len(V)
        cell = (int(math.floor(cx / CELL)), int(math.floor(cy / CELL)))
        kind = "m" if not f[7] else ("n" if nob(fi, f) else "d"); nnb += kind == "n"
        k = (place[f[3]][0], cell, kind); buckets.setdefault(k, []).append(fi)
    log("faces hidden while baking", nnb)
    col = bpy.data.collections.new("CITY"); scene.collection.children.link(col)
    for (pg, cell, det), idx in sorted(buckets.items()):
        verts = []; faces = []; uv0 = []; uv2 = []; cols = []; ages = []; drips = []; mids = []
        for fi in idx:
            V, uv, loc, ch, mat, tint, age, d, drip = C.faces[fi]
            pgx, ox, oy, _b = place[ch]; rho = C.charts[ch][2]
            b = len(verts); verts += V; faces.append(tuple(range(b, b + len(V))))
            if isinstance(drip, tuple) and drip and drip[0] == "sign":
                x, y, w, h = per[drip[1]]
                uv = [((x + u * w) / SW, (y + v * h) / SH) for u, v in uv]; drip = None
            uv0 += uv
            uv2 += [((ox + l[0] * rho) / PAGE, (oy + l[1] * rho) / PAGE) for l in loc]
            cols += [(min(1.0, tint[0]), min(1.0, tint[1]), min(1.0, tint[2]), 1.0)] * len(V)
            drips += drip if isinstance(drip, list) else [0.0] * len(V)
            ages.append(age); mids.append(mat)
        me = bpy.data.meshes.new("m"); me.from_pydata(verts, [], faces)
        u0 = me.uv_layers.new(name="UV0"); u0.data.foreach_set("uv", np.array(uv0, dtype=np.float32).ravel())
        u2 = me.uv_layers.new(name="LM"); u2.data.foreach_set("uv", np.array(uv2, dtype=np.float32).ravel())
        ca = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER"); ca.data.foreach_set("color", np.array(cols, dtype=np.float32).ravel())
        aa = me.attributes.new("age", "FLOAT", "FACE"); aa.data.foreach_set("value", np.array(ages, dtype=np.float32))
        da = me.attributes.new("drip", "FLOAT", "CORNER"); da.data.foreach_set("value", np.array(drips, dtype=np.float32))
        for m in mats: me.materials.append(m)
        me.polygons.foreach_set("material_index", np.array(mids, dtype=np.int32))
        me.validate(); me.update()
        ob = bpy.data.objects.new("P%d_%d_%d_%s" % (pg, cell[0], cell[1], det), me); col.objects.link(ob)
        ob["page"] = pg; ob["detail"] = det != "m"; ob["nobake"] = det == "n"
    # 焼き付け用：本体の面を bin ごとのオブジェクトにも作る（ふだんは描かない。焼くときだけ本体と入れ替える）
    bcol = bpy.data.collections.new("BAKE"); scene.collection.children.link(bcol)
    bins = {}
    for fi, f in enumerate(C.faces):
        if not f[7]: bins.setdefault(place[f[3]][3], []).append(fi)
    for b, idx in sorted(bins.items()):
        verts = []; faces = []; uv0 = []; uv2 = []; cols = []; ages = []; drips = []; mids = []
        bx0 = (b % ((PAGE // BIN) ** 2)) % (PAGE // BIN) * BIN; by0 = (b % ((PAGE // BIN) ** 2)) // (PAGE // BIN) * BIN
        for fi in idx:
            V, uv, loc, ch, mat, tint, age, d, drip = C.faces[fi]
            _, ox, oy, _b = place[ch]; rho = C.charts[ch][2]
            k0 = len(verts); verts += V; faces.append(tuple(range(k0, k0 + len(V))))
            if isinstance(drip, tuple) and drip and drip[0] == "sign":
                x, y, w, h = per[drip[1]]; uv = [((x + u * w) / SW, (y + v * h) / SH) for u, v in uv]; drip = None
            uv0 += uv; uv2 += [((ox - bx0 + l[0] * rho) / BIN, (oy - by0 + l[1] * rho) / BIN) for l in loc]
            cols += [(min(1.0, tint[0]), min(1.0, tint[1]), min(1.0, tint[2]), 1.0)] * len(V)
            drips += drip if isinstance(drip, list) else [0.0] * len(V); ages.append(age); mids.append(mat)
        me = bpy.data.meshes.new("b"); me.from_pydata(verts, [], faces)
        me.uv_layers.new(name="UV0").data.foreach_set("uv", np.array(uv0, dtype=np.float32).ravel())
        me.uv_layers.new(name="LM").data.foreach_set("uv", np.array(uv2, dtype=np.float32).ravel())
        me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER").data.foreach_set("color", np.array(cols, dtype=np.float32).ravel())
        me.attributes.new("age", "FLOAT", "FACE").data.foreach_set("value", np.array(ages, dtype=np.float32))
        me.attributes.new("drip", "FLOAT", "CORNER").data.foreach_set("value", np.array(drips, dtype=np.float32))
        for m in mats: me.materials.append(m)
        me.polygons.foreach_set("material_index", np.array(mids, dtype=np.int32)); me.validate(); me.update()
        ob = bpy.data.objects.new("B%d" % b, me); bcol.objects.link(ob); ob["bin"] = b; ob.hide_render = True
    scene["nbins"] = nbins
    # 電線
    wm = wire_material(); cu = bpy.data.curves.new("wires", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.009; cu.bevel_resolution = 1
    for pts in C.wires:
        sp_ = cu.splines.new("POLY"); sp_.points.add(len(pts) - 1)
        for k, p in enumerate(pts): sp_.points[k].co = (p[0], p[1], p[2], 1)
    wo = bpy.data.objects.new("WIRES", cu); wo.data.materials.append(wm); col.objects.link(wo)
    json.dump({"wires": [[[round(c, 3) for c in p] for p in w] for w in C.wires]}, open(os.path.join(OUT, "wires.json"), "w"))
    # 空・カメラ
    world(scene)
    setup_cycles(scene)
    scene["npages"] = npages
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "city.blend"))
    log("saved", time.time() - t0)

def world(scene):
    w = bpy.data.worlds.new("SKY"); w.use_nodes = True; nt = w.node_tree; nt.nodes.clear()
    env = nt.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(os.path.join(ASSETS, "kloofendal_overcast_puresky", "sky_4k.hdr"))
    bg = nt.nodes.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = SKY_STRENGTH; out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(env.outputs[0], bg.inputs[0]); nt.links.new(bg.outputs[0], out.inputs[0]); scene.world = w

# ---------- 静止画 ----------
VIEWS = {"cross": dict(x=-9.6, y=-15, yaw=58, pitch=5, h=1.6), "machiya": dict(x=36, y=71.2, yaw=2, pitch=3, h=1.6), "alley": dict(x=119.6, y=14.5, yaw=122, pitch=6, h=1.6)}
def camera(scene, v, W=1920, H=1080):
    from mathutils import Vector
    cam = bpy.data.objects.get("VIEWCAM")
    if cam is None:
        cam = bpy.data.objects.new("VIEWCAM", bpy.data.cameras.new("VIEWCAM")); scene.collection.objects.link(cam)
    yw, pt = math.radians(v["yaw"]), math.radians(v["pitch"])
    d = Vector((math.cos(yw) * math.cos(pt), math.sin(yw) * math.cos(pt), math.sin(pt)))
    cam.location = (v["x"], v["y"], v["h"]); cam.rotation_mode = "QUATERNION"; cam.rotation_quaternion = d.to_track_quat("-Z", "Y")
    cam.data.sensor_fit = "VERTICAL"; cam.data.angle = math.radians(72); cam.data.clip_start = 0.1; cam.data.clip_end = 600
    scene.camera = cam; scene.render.resolution_x = W; scene.render.resolution_y = H; scene.render.resolution_percentage = 100
    return cam

def still(names, samples, half=False, suffix="_a"):
    sc = bpy.context.scene; setup_cycles(sc, samples); set_mode(1); sc.cycles.use_denoising = True
    os.makedirs(SHOTS, exist_ok=True)
    for nm in names:
        camera(sc, VIEWS[nm]); sc.render.resolution_percentage = 50 if half else 100
        sc.render.image_settings.file_format = "PNG"; sc.render.filepath = os.path.join(SHOTS if not half else OUT, nm + suffix + ".png")
        t = time.time(); bpy.ops.render.render(write_still=True); log("still", nm, round(time.time() - t, 1), "s")

# ---------- 焼き付け ----------
# ---------- v6.21 段階4：晴れ ----------
# v6.23（天音さんの決定）：高さ 60°・向き 315°・濃さ 6。向きは +x（東）から左回りで、地面から太陽への向き（+y が北）。
# 315° は南東の空（日本の午前の太陽）。v6.21・v6.22 の 140° は北西の空だった（以前のコメントの「南東」は誤り）
SUN_ELEV = 60.0; SUN_AZ = 315.0   # 太陽の高さと向き（度）
SUN_RATIO = 6.0                    # 太陽の光（真上から受けたときの明るさ）÷ 空からの光（水平な面が受ける明るさ）。影の濃さ

def sun_world(sc):
    """晴れの空（Blender の空の計算・太陽の円盤なし）と、それに合わせた太陽の光。空の全天球の絵（sky_sun.exr）も書き出す"""
    w = bpy.data.worlds.new("SKY_SUN"); w.use_nodes = True; nt = w.node_tree; nt.nodes.clear()
    sk = nt.nodes.new("ShaderNodeTexSky"); sk.sky_type = "MULTIPLE_SCATTERING"; sk.sun_disc = False
    sk.sun_elevation = math.radians(SUN_ELEV); sk.sun_rotation = math.radians(90.0 - SUN_AZ)   # 空の太陽の方角＝90°−回転（実測）
    bg = nt.nodes.new("ShaderNodeBackground"); out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sk.outputs[0], bg.inputs[0]); nt.links.new(bg.outputs[0], out.inputs[0]); sc.world = w
    # 空の全天球の絵：ゲームの skyLin（fict3d.js）の向きで撮る。Blender の環境テクスチャとは 180° ずれている（実測。曇りの空は一様なので見た目に出ない）。街を隠して、全天球のカメラで撮る
    hidden = [o for o in sc.objects if not o.hide_render]
    for o in hidden: o.hide_render = True
    cam = bpy.data.objects.new("PANOCAM", bpy.data.cameras.new("PANOCAM")); sc.collection.objects.link(cam)
    cam.data.type = "PANO"; cam.data.panorama_type = "EQUIRECTANGULAR"; cam.location = (0, 0, 0); cam.rotation_euler = (math.pi / 2, 0, math.pi / 2)
    sc.camera = cam; sc.render.resolution_x = 2048; sc.render.resolution_y = 1024; sc.render.resolution_percentage = 100
    sc.cycles.samples = 16; sc.cycles.use_denoising = False; sc.render.image_settings.file_format = "OPEN_EXR"; sc.render.filepath = os.path.join(OUT, "sky_sun.exr")
    bpy.ops.render.render(write_still=True)
    for o in hidden: o.hide_render = False
    im = bpy.data.images.load(os.path.join(OUT, "sky_sun.exr")); W, H = im.size
    a = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)[:, :, :3]; bpy.data.images.remove(im)
    # 水平な面が空から受ける明るさ E = Σ L cosθ dω（上半分）
    el = (np.arange(H) + 0.5) / H * math.pi - math.pi / 2   # 行 0 が下（-90°）
    wgt = (np.sin(np.clip(el, 0, None)) * np.cos(el))[:, None] * (2 * math.pi / W) * (math.pi / H)
    E = float((a.mean(2) * wgt).sum()); log("sky irradiance", round(E, 4))
    sun = bpy.data.objects.new("SUN", bpy.data.lights.new("SUN", "SUN")); sc.collection.objects.link(sun)
    sun.data.energy = SUN_RATIO * E; sun.data.angle = math.radians(0.6); sun.data.color = (1.0, 0.96, 0.9)
    az, elv = math.radians(SUN_AZ), math.radians(SUN_ELEV)
    from mathutils import Vector
    d = Vector((math.cos(az) * math.cos(elv), math.sin(az) * math.cos(elv), math.sin(elv)))   # 太陽の方向（地面から太陽へ）
    sun.rotation_mode = "QUATERNION"; sun.rotation_quaternion = (-d).to_track_quat("-Z", "Y")
    json.dump({"irradiance": E, "sun": SUN_RATIO * E, "dir": list(d), "elev": SUN_ELEV, "az": SUN_AZ}, open(os.path.join(OUT, "sun.json"), "w"))

def bake(samples, sun=False):
    sc = bpy.context.scene
    if sun: sun_world(sc)
    setup_cycles(sc, samples); set_mode(0); sc.cycles.use_denoising = False
    sc.cycles.diffuse_bounces = 2; sc.cycles.glossy_bounces = 0; sc.cycles.max_bounces = 3
    sc.render.bake.margin = 4; sc.render.bake.margin_type = "EXTEND"; sc.render.bake.use_pass_direct = True; sc.render.bake.use_pass_indirect = True; sc.render.bake.use_pass_color = True
    npages = int(sc.get("npages", 1)); nbins = int(sc.get("nbins", 1)); per = (PAGE // BIN) ** 2; nb = PAGE // BIN
    mains = [o for o in sc.objects if o.type == "MESH" and "page" in o and not o.get("detail")]
    binobs = {o["bin"]: o for o in sc.objects if o.type == "MESH" and "bin" in o}
    nobs = [o for o in sc.objects if o.type == "MESH" and o.get("nobake")]
    for o in mains + nobs: o.hide_render = True
    for o in binobs.values():
        o.hide_render = False; o.data.uv_layers.active = o.data.uv_layers["LM"]   # 焼き付けは「選ばれている UV」に書くので、ライトマップの UV を選ぶ
    pages = [np.zeros((PAGE, PAGE, 3), np.float32) for _ in range(npages)]
    img = bpy.data.images.new("lm_bin", BIN, BIN, float_buffer=True)
    for m in bpy.data.materials:
        if m.node_tree and "LMIMG" in m.node_tree.nodes:
            m.node_tree.nodes["LMIMG"].image = img; m.node_tree.nodes.active = m.node_tree.nodes["LMIMG"]
    t0 = time.time()
    for b in range(nbins):
        o = binobs.get(b)
        if o is None: continue
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        t = time.time(); bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT", "COLOR"}, margin=4, use_clear=True)
        a = np.array(img.pixels[:], dtype=np.float32).reshape(BIN, BIN, 4)[:, :, :3]
        pg, k = divmod(b, per); bx, by = k % nb, k // nb
        pages[pg][by * BIN:(by + 1) * BIN, bx * BIN:(bx + 1) * BIN] = a
        log("bake bin", b, len(o.data.polygons), "faces", round(time.time() - t, 1), "s")
    for o in mains + nobs: o.hide_render = False
    for o in binobs.values(): o.hide_render = True
    for pg, a in enumerate(pages):
        im = bpy.data.images.new("lm_p%d" % pg, PAGE, PAGE, float_buffer=True)
        im.pixels.foreach_set(np.concatenate([a, np.ones((PAGE, PAGE, 1), np.float32)], 2).ravel())
        im.filepath_raw = os.path.join(OUT, ("lm_sun_p%d.exr" if sun else "lm_p%d.exr") % pg); im.file_format = "OPEN_EXR"; im.save()
    log("bake total", round(time.time() - t0, 1), "s")

if __name__ == "__main__":
    if not argv: argv = ["scene"]
    step = argv[0]
    if step == "scene": build_scene()
    elif step == "still":
        names = [a for a in argv[1:] if a in VIEWS] or list(VIEWS); smp = [int(a) for a in argv[1:] if a.isdigit()]
        still(names, smp[0] if smp else 256, half="half" in argv, suffix="_a" if "half" not in argv else "_test")
    elif step == "bake":
        smp = [int(a) for a in argv[1:] if a.isdigit()]; bake(smp[0] if smp else 256, sun="sun" in argv)
    elif step == "export":
        import export3d; export3d.run()
