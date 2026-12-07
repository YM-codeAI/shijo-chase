// v6.16 試作：Blender で作って光と影を焼き付けた架空の街（?map=fict3d のときだけ index.html が読み込む）
// - 道のデータ（当たり判定・鬼・ゴール・ミニマップ）は fict.js の data() をそのまま使い、見た目だけをこの街に置き換える
// - 形は fict3d/city.glb（Draco で圧縮）。色は「素材の絵（アトラス）× 頂点の色味 × 焼き付けた明るさ（ライトマップ）」をシェーダーで掛けるだけ。光の計算はしない
// - スマホ（指で操作する端末）と ?q=1 は、テクスチャを半分の大きさにした *_sp.jpg を読む
// - three.js r128 用の GLTFLoader・DRACOLoader を CDN から読む（three.js 本体と同じ r128）
// - v6.21：?sky=sun で晴れの焼き付け（lm*_sun_*.jpg・sky_sun_*.jpg、meta.sun）。v6.22 から晴れが標準で、?sky=cloud で曇り（?sky=sun も晴れ）
(function () {
"use strict";
const T = THREE, BASE = "fict3d/", CDN = "https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/";
const loadScript = src => new Promise((res, rej) => { const s = document.createElement("script"); s.src = src; s.onload = res; s.onerror = () => rej(new Error("load " + src)); document.head.appendChild(s); });
const VS = `
in vec3 position; in vec3 normal; in vec2 uv; in vec2 uv2; in vec4 color;
uniform mat4 modelMatrix, viewMatrix, projectionMatrix;
out vec2 vUv; out vec2 vUv2; out vec4 vCol; out vec3 vN; out vec3 vW; out float vD;
void main(){ vUv = uv; vUv2 = uv2; vCol = color; vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; vN = normalize(mat3(modelMatrix) * normal);
  vec4 mv = viewMatrix * w; vD = -mv.z; gl_Position = projectionMatrix * mv; }`;
const COMMON = `
precision highp float; precision highp int;
vec3 toLin(vec3 c){ return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }
vec3 toSRGB(vec3 c){ c = clamp(c, 0.0, 1.0); return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }
uniform sampler2D sky;
// 空の正距円筒の絵（Blender の向き：three の (x, y, z) → Blender の (x, -z, y)）
vec3 skyLin(vec3 d){ float u = atan(-d.z, -d.x) / 6.2831853 + 0.5; float v = atan(d.y, length(d.xz)) / 3.1415927 + 0.5; return toLin(texture(sky, vec2(u, 1.0 - v)).rgb); }`;
const FS = COMMON + `
uniform sampler2D atlas, lm, signs; uniform float lmScale, pad, fogNear, fogFar; uniform vec3 fogLin, camPos;
in vec2 vUv; in vec2 vUv2; in vec4 vCol; in vec3 vN; in vec3 vW; in float vD; out vec4 outColor;
void main(){
  float id = floor(vCol.a * 31.0 + 0.5);
  vec3 L = toLin(texture(lm, vUv2).rgb) * lmScale;
  vec3 c;
  if (id < 15.5) {
    vec2 u = vec2(vUv.x, 1.0 - vUv.y);   // glTF は v を反転して書き出すので、Blender の向きに戻す
    vec2 org = vec2(mod(id, 4.0), floor(id / 4.0)) * 0.25; float k = 0.25 * (1.0 - 2.0 * pad);
    vec2 a = org + 0.25 * pad + fract(u) * k;
    vec3 alb = toLin(textureGrad(atlas, vec2(a.x, 1.0 - a.y), dFdx(u) * k * vec2(1.0, -1.0), dFdy(u) * k * vec2(1.0, -1.0)).rgb);
    c = alb * vCol.rgb * L;
  } else if (id < 16.5) {   // ガラス：奥（カーテン・部屋）の色 × 明るさ ＋ 空の映り込み
    vec3 V = normalize(vW - camPos); vec3 N = normalize(vN); if (dot(N, V) > 0.0) N = -N; vec3 R = reflect(V, N);
    float fr = 0.04 + 0.96 * pow(1.0 - max(0.0, dot(-V, N)), 5.0);
    vec3 env = R.y > 0.02 ? skyLin(R) : vec3(0.06, 0.06, 0.065);
    env = mix(env, vec3(0.08, 0.085, 0.09), smoothstep(0.35, 0.0, R.y) * 0.6);   // 低い所は向かいの建物が映る（暗く）
    float lum = dot(L, vec3(0.333)); c = vCol.rgb * L + env * fr * clamp(lum * 1.6, 0.25, 1.0);
  } else if (id < 17.5) {
    c = toLin(texture(signs, vUv).rgb) * L;
  } else {   // v6.18：照明（店の中の天井の灯り）。光の計算なしで色そのまま
    c = vCol.rgb;
  }
  float f = smoothstep(fogNear, fogFar, vD);
  outColor = vec4(toSRGB(mix(c, fogLin, f)), 1.0);
}`;
const SKY_VS = `in vec3 position; uniform mat4 modelMatrix, viewMatrix, projectionMatrix; out vec3 vDir;
void main(){ vDir = position; vec4 p = projectionMatrix * mat4(mat3(viewMatrix)) * vec4(position, 1.0); gl_Position = p.xyww; }`;
const SKY_FS = COMMON + `in vec3 vDir; out vec4 outColor; uniform vec3 fogLin;
void main(){ vec3 d = normalize(vDir); vec3 c = d.y > 0.0 ? skyLin(d) : fogLin; c = mix(c, fogLin, smoothstep(0.12, 0.0, d.y) * 0.85); outColor = vec4(toSRGB(c), 1.0); }`;

function build(ctx) {
  const {scene, ren, cam} = ctx, small = ctx.quality < 2, sfx = small ? "_sp" : "_pc", wantSun = new URLSearchParams(location.search).get("sky") !== "cloud";   // v6.22：晴れが標準。?sky=cloud で曇り
  const st = {ready: false, error: null, t0: performance.now(), loadMs: 0, bytes: 0};
  const group = new T.Group(); group.name = "fict3d"; scene.add(group);
  // 曇りの昼：霧と光（鬼・アイテムなど動く物の明るさを、焼き付けた街に合わせる）
  const fogc = new T.Color(0xb9bec4); scene.background = fogc.clone(); scene.fog = new T.Fog(fogc.getHex(), 70, 260);
  scene.traverse(o => { if (o.isHemisphereLight) { o.color.set(0xdfe4ea); o.groundColor.set(0x5b5852); o.intensity = 0.95; } if (o.isDirectionalLight) { o.color.set(0xf2f0ea); o.intensity = 0.35; o.position.set(-30, 120, 40); } });
  const uni = {atlas: {value: null}, lm: {value: null}, signs: {value: null}, sky: {value: null}, lmScale: {value: 1}, pad: {value: 32 / 1024},
    fogNear: {value: 70}, fogFar: {value: 260}, fogLin: {value: new T.Vector3(0.48, 0.52, 0.56)}, camPos: {value: new T.Vector3()}};
  const tl = new T.TextureLoader();
  const tex = (name, mip) => new Promise((res, rej) => tl.load(BASE + name, t => { t.flipY = false; t.wrapS = t.wrapT = T.ClampToEdgeWrapping; t.anisotropy = ctx.maxAni || 4;
    if (!mip) { t.generateMipmaps = false; t.minFilter = T.LinearFilter; } t.needsUpdate = true; res(t); }, undefined, rej));
  const fetchJSON = name => fetch(BASE + name).then(r => { if (!r.ok) throw new Error(name + " " + r.status); return r.json(); });
  const mats = [];
  st.promise = Promise.all([loadScript(CDN + "loaders/GLTFLoader.js"), loadScript(CDN + "loaders/DRACOLoader.js"), fetchJSON("meta.json")]).then(([, , meta]) => {
    const sun = wantSun && meta.sun ? meta.sun : null; st.sun = !!sun;
    st.meta = meta; uni.lmScale.value = sun ? sun.lmScale : meta.lmScale; uni.pad.value = meta.tilePad;
    const h = sun ? sun.horizon.map(v => Math.min(1, v)) : meta.horizon; uni.fogLin.value.set(h[0], h[1], h[2]);
    if (sun) {   // 晴れ：霧を遠く薄く、動く物（鬼・アイテム）の光を太陽の向きに
      uni.fogNear.value = 110; uni.fogFar.value = 380; scene.fog.near = 110; scene.fog.far = 380;
      const d = sun.dir;   // Blender の (x, y, z) → three の (x, z, -y)
      scene.traverse(o => { if (o.isHemisphereLight) { o.color.set(0xcfe0ff); o.groundColor.set(0x6b6257); o.intensity = 0.7; } if (o.isDirectionalLight) { o.color.set(0xfff2e0); o.intensity = 0.9; o.position.set(d[0] * 100, d[2] * 100, -d[1] * 100); } });
    }
    const fs = new T.Color().setRGB(...h.map(v => Math.pow(Math.min(1, v), 1 / 2.2))); scene.background = fs; scene.fog.color.copy(fs);
    const draco = new T.DRACOLoader(); draco.setDecoderPath(CDN + "libs/draco/gltf/");
    const gl = new T.GLTFLoader(); gl.setDRACOLoader(draco);
    const glb = new Promise((res, rej) => gl.load(BASE + "city.glb", res, undefined, rej));
    const lms = []; for (let k = 0; k < meta.pages; k++) lms.push(tex(sun ? `lm${k}_sun${sfx}.jpg` : `lm${k}${sfx}.jpg`, false));
    return Promise.all([glb, tex(`atlas${sfx}.jpg`, true), tex(`signs${sfx}.jpg`, true), tex(sun ? `sky_sun${sfx}.jpg` : `sky${sfx}.jpg`, false), fetchJSON("wires.json"), Promise.all(lms)]);
  }).then(([g, atlas, signs, sky, wires, lms]) => {
    atlas.wrapS = atlas.wrapT = T.ClampToEdgeWrapping; uni.atlas.value = atlas; uni.signs.value = signs; uni.sky.value = sky;
    const mk = lmt => { const u = T.UniformsUtils.clone(uni); u.lm.value = lmt; u.atlas.value = atlas; u.signs.value = signs; u.sky.value = sky; u.fogLin.value = uni.fogLin.value; u.camPos.value = uni.camPos.value;
      const m = new T.RawShaderMaterial({vertexShader: VS, fragmentShader: FS, uniforms: u, glslVersion: T.GLSL3, side: T.DoubleSide}); mats.push(m); return m; };
    const byPage = lms.map(mk);
    g.scene.traverse(o => { if (o.isMesh) { const pg = +(/^G_P(\d+)_/.exec(o.name) || [0, 0])[1]; o.material = byPage[pg] || byPage[0]; o.frustumCulled = true; } });
    group.add(g.scene);
    // 電線（細い線）
    const pts = []; for (const w of wires.wires) for (let i = 0; i < w.length - 1; i++) { const a = w[i], b = w[i + 1]; pts.push(a[0], a[2], -a[1], b[0], b[2], -b[1]); }
    const wg = new T.BufferGeometry(); wg.setAttribute("position", new T.Float32BufferAttribute(pts, 3));
    group.add(new T.LineSegments(wg, new T.LineBasicMaterial({color: 0x151618, fog: true})));
    // 空
    const skyM = new T.RawShaderMaterial({vertexShader: SKY_VS, fragmentShader: SKY_FS, uniforms: {sky: {value: sky}, fogLin: uni.fogLin}, glslVersion: T.GLSL3, side: T.BackSide, depthWrite: false});
    const skyMesh = new T.Mesh(new T.SphereGeometry(10, 32, 16), skyM); skyMesh.frustumCulled = false; skyMesh.renderOrder = -1; group.add(skyMesh);
    st.ready = true; st.loadMs = Math.round(performance.now() - st.t0);
    st.bytes = performance.getEntriesByType("resource").filter(r => r.name.includes("/fict3d/")).reduce((s, r) => s + (r.transferSize || r.encodedBodySize || 0), 0);
    console.log("fict3d ready", st.loadMs + "ms", Math.round(st.bytes / 1024) + "KB");
  }).catch(err => { st.error = err; console.error("fict3d", err); });
  const views = {cross: {x: -9.6, y: -15, yaw: 58, pitch: 5, h: 1.6}, machiya: {x: 36, y: 71.2, yaw: 2, pitch: 3, h: 1.6}, alley: {x: 119.6, y: 14.5, yaw: 122, pitch: 6, h: 1.6}};
  return {group, views, state: st,
    render() { uni.camPos.value.copy(cam.position); ren.render(scene, cam); },
    resize() {}, calls: () => ren.info.render.calls};
}
window.FICT3D_CITY = {build};
})();
