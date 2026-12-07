// v6.14 試作：「存在しそうで存在しない京都の街」1ブロック分（?map=fict のときだけ index.html が読み込む）
// - 道：表通り（片側2車線）と中くらいの通りの交差点、町家の細い通り2本、曲がった路地1本。index.html の道のデータ（D.nodes・D.edges）と同じ形で作るので、
//   移動・当たり判定（道の帯）・鬼・ゴール・ミニマップは今の仕組みのまま動く
// - 建物は部品を組み合わせて生成する（?seed= で並びが変わる）。看板・店名・ロゴはすべて架空
// - テクスチャはすべて canvas で生成する（外部素材なし）
// - 描画の呼び出しを減らすため、建物・小物・光る面・路面の印はそれぞれ1つの形にまとめ、光だまり・映り込み・にじみはインスタンスで描く
(function () {
"use strict";
const T = THREE;
// ---------- 乱数（?seed= で変わる） ----------
function mulberry(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
let R = Math.random;
const rr = (a, b) => a + R() * (b - a), ri = (a, b) => Math.floor(a + R() * (b - a + 1)), pick = a => a[Math.floor(R() * a.length)], chance = p => R() < p;
const hexc = (h, k) => { const c = new T.Color(h); k = k == null ? 1 : k; return [c.r * k, c.g * k, c.b * k]; };

// ---------- 道（架空の通り名） ----------
const NAMES = ["", "白鷺通", "朧辻通", "鈴虫町通", "笹舟通", "猫ノ図子"];
const MAIN = {hw: 7.0, sw: 4.5}, MID = {hw: 4.5, sw: 4.0};
const BLM = MAIN.hw + MAIN.sw, BLD = MID.hw + MID.sw;            // 建物の並ぶ線（表通り 11.5m、中通り 8.5m）
const NA = {y: 72, hw: 3.0, x0: 0, x1: 182}, NB = {x: -75, hw: 2.75, y0: 0, y1: -185};
const ALLEY = [[112, 72], [111, 63], [106.5, 53], [104, 44], [105.5, 35], [110.5, 27], [117.5, 19], [121, 10], [121, 0]], AHW = 1.3;
const PATHS = [
  {nm: 1, h: 7, hw: BLM, pts: [[0, -190], [0, 0], [0, 72], [0, 190]]},
  {nm: 2, h: 4.5, hw: BLD, pts: [[-190, 0], [-75, 0], [0, 0], [121, 0], [190, 0]]},
  {nm: 3, h: 3, hw: NA.hw, pts: [[0, 72], [112, 72], [182, 72]]},
  {nm: 4, h: 2.2, hw: NB.hw, pts: [[-75, 0], [-75, -185]]},
  {nm: 5, h: 1, hw: AHW, pts: ALLEY},
];
let G = null;   // {nodes, edges}
function makeGraph(paths) {
  paths = paths || PATHS;
  const nodes = [], key = new Map(), edges = [];
  const nid = (x, y) => { const k = Math.round(x * 10) + "," + Math.round(y * 10); if (!key.has(k)) { key.set(k, nodes.length); nodes.push([+x.toFixed(2), +y.toFixed(2)]); } return key.get(k); };
  for (const P of paths) for (let i = 0; i < P.pts.length - 1; i++) {
    const [x1, y1] = P.pts[i], [x2, y2] = P.pts[i + 1], L = Math.hypot(x2 - x1, y2 - y1), n = Math.max(1, Math.ceil(L / 20));
    // v6.25：区切りの両端は元の点の値をそのまま使う（割り算の誤差で 0.1m の丸めがずれ、交差点が別の点になるのを防ぐ。F1 は整数の座標なので結果は同じ）
    const at = k => k === 0 ? [x1, y1] : k === n ? [x2, y2] : [x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n];
    for (let k = 0; k < n; k++) {
      const a = nid(...at(k)), b = nid(...at(k + 1));
      const first = i === 0 && k === 0, lastS = i === P.pts.length - 2 && k === n - 1;
      edges.push([a, b, P.nm, P.h, [P.hw, P.hw], [first ? 0.2 : P.hw, lastS ? 0.2 : P.hw]]);
    }
  }
  return {nodes, edges};
}
// 点が辺の帯からどれだけはみ出しているか（負なら中）。index.html の bandOut と同じ
function bandOut(e, x, y) {
  const A = G.nodes[e[0]], B = G.nodes[e[1]], L = Math.hypot(B[0] - A[0], B[1] - A[1]) || 1e-9, ux = (B[0] - A[0]) / L, uy = (B[1] - A[1]) / L;
  const t = (x - A[0]) * ux + (y - A[1]) * uy, sd = -(x - A[0]) * uy + (y - A[1]) * ux;
  let out = Math.abs(sd) - e[4][0];
  if (t < 0) out = Math.max(out, -t - e[5][0]); else if (t > L) out = Math.max(out, t - L - e[5][1]);
  return out;
}
const inBand = (x, y, m) => G.edges.some(e => bandOut(e, x, y) < -(m || 0));

// v6.25：map を渡すと、そのマップの JSON（game/fictmaps/<名前>.json。sim/fict_maps.py が作る）の道・通り名・コースを使う（F2 など。見た目は ?map=fict3d だけ）
function dataMap(seed, M) {
  R = mulberry(seed); G = makeGraph(M.paths);
  const N = G.nodes, near = (x, y) => { let b = 0, bd = 1e9; N.forEach((p, i) => { const d = Math.hypot(p[0] - x, p[1] - y); if (d < bd) { bd = d; b = i; } }); return b; };
  const adj = N.map(() => []); G.edges.forEach(([a, b]) => { const L = Math.hypot(N[a][0] - N[b][0], N[a][1] - N[b][1]); adj[a].push([b, L]); adj[b].push([a, L]); });
  const dij = s => { const d = N.map(() => Infinity); d[s] = 0; const q = [s]; while (q.length) { q.sort((a, b) => d[a] - d[b]); const u = q.shift(); for (const [v, L] of adj[u]) if (d[u] + L < d[v]) { d[v] = d[u] + L; q.push(v); } } return d; };
  const c = M.course, g = M.goal, start = near(c.start[0], c.start[1]), gn = near(g.node[0], g.node[1]), oni = near(c.oni[0], c.oni[1]), L0 = Math.round(dij(gn)[start]);
  // ゴールの判定の中心：銭湯の敷地の正面の真ん中から奥へ（F1 の gx・gy と同じく、行き止まりの先の建物の中）
  const lot = g.lot, gx = lot.A[0] + lot.u[0] * lot.w / 2 + lot.n[0] * 7, gy = lot.A[1] + lot.u[1] * lot.w / 2 + lot.n[1] * 7;
  // 交差点の看板：2つ以上の名前の道が集まる点に「広い道・次の道」の名前（ゴールの名前は含まない）
  const byNode = new Map(); M.paths.forEach(P => P.pts.forEach(q => { const k = near(q[0], q[1]); if (Math.hypot(N[k][0] - q[0], N[k][1] - q[1]) > 0.2) return; if (!byNode.has(k)) byNode.set(k, []); if (!byNode.get(k).some(o => o.nm === P.nm)) byNode.get(k).push({nm: P.nm, h: P.h}); }));
  const signs = [...byNode].filter(([, v]) => v.length >= 2).map(([n, v]) => ({n, t: [v.sort((a, b) => b.h - a.h).slice(0, 2).map(o => M.names[o.nm]).join("・")]}));
  return {pool: [], rgoals: [], pois: [], nodes: N, edges: G.edges, names: M.names, blds: [], real: [], poles: [], wires: [], cross: [], kanban: [], lamps: [], osm_base: "",
    fict: {seed, signals: [], map: M.id}, oniTune: M.oniTune || null,
    courses: [{id: M.id, goal: g.name, gx, gy, gn, start, oni, L0, signs}]};
}
function data(seed, map) {
  if (map) return dataMap(seed, map);
  R = mulberry(seed); G = makeGraph();
  const N = G.nodes, near = (x, y) => { let b = 0, bd = 1e9; N.forEach((p, i) => { const d = Math.hypot(p[0] - x, p[1] - y); if (d < bd) { bd = d; b = i; } }); return b; };
  // 最短の道のり（スタート→ゴール）
  const adj = N.map(() => []); G.edges.forEach(([a, b]) => { const L = Math.hypot(N[a][0] - N[b][0], N[a][1] - N[b][1]); adj[a].push([b, L]); adj[b].push([a, L]); });
  const dij = s => { const d = N.map(() => Infinity); d[s] = 0; const q = [s]; while (q.length) { q.sort((a, b) => d[a] - d[b]); const u = q.shift(); for (const [v, L] of adj[u]) if (d[u] + L < d[v]) { d[v] = d[u] + L; q.push(v); } } return d; };
  const start = near(0, -170), gn = near(182, 72), oni = near(-150, 0), L0 = Math.round(dij(gn)[start]);
  const sign = (x, y, t) => ({n: near(x, y), t});
  return {pool: [], rgoals: [], pois: [], nodes: N, edges: G.edges, names: NAMES, blds: [], real: [], poles: [], wires: [], cross: [], kanban: [], lamps: [], osm_base: "",
    fict: {seed, signals: [[0, 0]]},
    // v6.24：このマップだけの鬼の設定（index.html の ONI_TUNE に上書き）。天音さんの決定「案2」：見つける距離を短く、追う速さを 8→7m/s
    // （F1 は長い直線が多く、遠くから見つかりやすいため。自動プレイのクリア 0.16〜0.18 → 約0.33）
    oniTune: {near: 20, firstRange: 50, street: 100, vc: 7},
    courses: [{id: "F1", goal: "月見湯", gx: 189, gy: 72, gn, start, oni, L0,
      signs: [sign(0, 0, ["白鷺通・朧辻通"]), sign(0, 72, ["白鷺通・鈴虫町通"]), sign(112, 72, ["鈴虫町通・猫ノ図子"]), sign(121, 0, ["朧辻通・猫ノ図子"]), sign(-75, 0, ["朧辻通・笹舟通"])]}]};
}

// ---------- 形をまとめる道具 ----------
const F0 = [14, 0, 0, 0];
class GB {
  constructor() { this.p = []; this.n = []; this.u = []; this.c = []; this.f = []; }
  v(P, N, U, C, F) { this.p.push(P[0], P[1], P[2]); this.n.push(N[0], N[1], N[2]); this.u.push(U[0], U[1]); this.c.push(C[0], C[1], C[2]); F = F || F0; this.f.push(F[0], F[1], F[2], F[3]); }
  tri(a, b, c, N, ua, ub, uc, C, F) { this.v(a, N, ua, C, F); this.v(b, N, ub, C, F); this.v(c, N, uc, C, F); }
  quad(a, b, c, d, N, ua, ub, uc, ud, C, F) { this.tri(a, b, c, N, ua, ub, uc, C, F); this.tri(a, c, d, N, ua, uc, ud, C, F); }
  add(geo, m, C, F, uvR) {
    let g = NI.get(geo); if (!g) { g = geo.index ? geo.toNonIndexed() : geo; NI.set(geo, g); }
    const P = g.attributes.position, Nn = g.attributes.normal, U = g.attributes.uv, nm = new T.Matrix3().getNormalMatrix(m), v = new T.Vector3(), n = new T.Vector3();
    for (let i = 0; i < P.count; i++) {
      v.fromBufferAttribute(P, i).applyMatrix4(m); n.fromBufferAttribute(Nn, i).applyMatrix3(nm).normalize();
      let uu = U ? [U.getX(i), U.getY(i)] : [0, 0]; if (uvR) uu = [uvR.u0 + (uvR.u1 - uvR.u0) * uu[0], uvR.v0 + (uvR.v1 - uvR.v0) * uu[1]];
      this.v([v.x, v.y, v.z], [n.x, n.y, n.z], uu, C, F);
    }
  }
  get count() { return this.p.length / 3; }
  geo() {
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.Float32BufferAttribute(this.p, 3)); g.setAttribute("normal", new T.Float32BufferAttribute(this.n, 3));
    g.setAttribute("uv", new T.Float32BufferAttribute(this.u, 2)); g.setAttribute("color", new T.Float32BufferAttribute(this.c, 3));
    g.setAttribute("fxa", new T.Float32BufferAttribute(this.f, 4)); g.computeBoundingSphere(); return g;
  }
}
const NI = new Map();
const BOX = new T.BoxGeometry(1, 1, 1), CYL = new T.CylinderGeometry(1, 1, 1, 12, 1), CYL6 = new T.CylinderGeometry(1, 1, 1, 6, 1), SPH = new T.SphereGeometry(1, 10, 7),
  TOR = new T.TorusGeometry(1, 0.11, 6, 20), PLANE = new T.PlaneGeometry(1, 1), CONE = new T.ConeGeometry(1, 1, 10);
const YAX = new T.Vector3(0, 1, 0);
// ゲームの座標（x 東・y 北・h 高さ）、向き a（x 軸から反時計回り）、大きさ sx（向きの方向）・sy（直角）・sz（高さ）
function M(x, y, h, a, sx, sy, sz) { return new T.Matrix4().compose(new T.Vector3(x, h, -y), new T.Quaternion().setFromAxisAngle(YAX, a || 0), new T.Vector3(sx, sz, sy)); }
const box = (gb, x, y, h0, a, sx, sy, sz, C, F, uv) => gb.add(BOX, M(x, y, h0 + sz / 2, a, sx, sy, sz), C, F, uv);
const cyl = (gb, x, y, h0, h1, r, C, geo) => gb.add(geo || CYL, M(x, y, (h0 + h1) / 2, 0, r, r, h1 - h0), C);
// 2点の間の棒（3次元、ゲームの座標 [x,y,h]）
function beam(gb, P, Q, w, C, geo) {
  const a = new T.Vector3(P[0], P[2], -P[1]), b = new T.Vector3(Q[0], Q[2], -Q[1]), d = b.clone().sub(a), L = d.length();
  const q = new T.Quaternion().setFromUnitVectors(YAX, d.clone().normalize());
  gb.add(geo || BOX, new T.Matrix4().compose(a.clone().add(b).multiplyScalar(0.5), q, new T.Vector3(w, L, w)), C);
}
const t3 = (x, y, h) => [x, h, -y];

// ---------- テクスチャ（canvas で生成） ----------
let MAXANI = 4;
function texOf(cv, rep) { const t = new T.CanvasTexture(cv); if (rep) t.wrapS = t.wrapT = T.RepeatWrapping; t.anisotropy = MAXANI; return t; }
function noise(g, W, H, n, cols, a, s) { for (let i = 0; i < n; i++) { g.fillStyle = `rgba(${pick(cols)},${(R() * a).toFixed(3)})`; const z = s || 2; g.fillRect(R() * W, R() * H, z, z); } }

// 外壁の素材：16種類を 4×4 に並べた 2048 四方の絵（1マス＝間口1区画×1階）と、窓明かりの絵（1024 四方、同じ並び）
// 0 茶のタイル  1 打ち放しと横長の窓  2 金属パネル  3 ガラス張り  4 白タイルの雑居ビル  5 マンションの表（掃き出し窓）  6 ベージュのタイル（小窓）  7 モルタルの家
// 8 町家の2階（虫籠窓）  9 町家の1階（格子）  10 町家の1階（暖簾の入口）  11 ガラス張りの店  12 シャッター  13 飲食店（暖簾と障子）  14 無地の壁（雨だれ）  15 瓦
function facadeAtlas() {
  const S = 512, P = 16, I = S - 2 * P;
  const cv = document.createElement("canvas"); cv.width = cv.height = 2048; const g = cv.getContext("2d");
  const ec = document.createElement("canvas"); ec.width = ec.height = 1024; const e = ec.getContext("2d"); e.fillStyle = "#000"; e.fillRect(0, 0, 1024, 1024);
  let G2, E2;
  const r = (x0, y0, x1, y1, c, gg) => { const q = gg || G2; q.fillStyle = c; q.fillRect(P + x0 * I, P + (1 - y1) * I, (x1 - x0) * I, (y1 - y0) * I); };
  const bg = c => { G2.fillStyle = c; G2.fillRect(0, 0, S, S); };
  const grid = (sx, sy, c) => { G2.fillStyle = c; for (let x = 0; x <= S; x += sx) G2.fillRect(x, 0, 2, S); for (let y = 0; y <= S; y += sy) G2.fillRect(0, y, S, 2); };
  const stains = (x0, x1, y1, a) => { for (let i = 0; i < 6; i++) { const x = P + (x0 + R() * (x1 - x0)) * I, y = P + (1 - y1) * I, h = rr(40, 220), gr = G2.createLinearGradient(0, y, 0, y + h); gr.addColorStop(0, `rgba(30,28,25,${a})`); gr.addColorStop(1, "rgba(30,28,25,0)"); G2.fillStyle = gr; G2.fillRect(x, y, rr(3, 10), h); } };
  const glass = (x0, y0, x1, y1, c) => { const X0 = P + x0 * I, Y0 = P + (1 - y1) * I, w = (x1 - x0) * I, h = (y1 - y0) * I, gr = G2.createLinearGradient(X0, Y0, X0 + w, Y0 + h);
    gr.addColorStop(0, c || "#2a3445"); gr.addColorStop(0.55, "#121822"); gr.addColorStop(1, "#1d2533"); G2.fillStyle = gr; G2.fillRect(X0, Y0, w, h); };
  // 窓の中（明かり）：天井の灯り・ブラインド・カーテンなど。col は基本の色
  const room = (x0, y0, x1, y1, kind) => { const q = E2; const X0 = P + x0 * I, Y0 = P + (1 - y1) * I, w = (x1 - x0) * I, h = (y1 - y0) * I;
    const gr = q.createLinearGradient(0, Y0, 0, Y0 + h);
    if (kind === "office") { gr.addColorStop(0, "#f4f8ff"); gr.addColorStop(0.3, "#c8d2e0"); gr.addColorStop(1, "#8890a0"); }
    else if (kind === "shop") { gr.addColorStop(0, "#f0c890"); gr.addColorStop(1, "#8a6040"); }
    else { gr.addColorStop(0, "#ffd8a0"); gr.addColorStop(1, "#c08850"); }
    q.fillStyle = gr; q.fillRect(X0, Y0, w, h);
    if (kind === "office") { q.fillStyle = "rgba(0,0,0,.35)"; for (let k = 0; k < 4; k++) q.fillRect(X0 + R() * w, Y0 + h * 0.45, rr(10, 40), h * 0.55); q.fillStyle = "rgba(255,255,255,.9)"; q.fillRect(X0, Y0 + 4, w, 5); }
    else if (kind === "home") { if (chance(0.5)) { q.fillStyle = `rgba(${ri(120, 200)},${ri(70, 120)},${ri(40, 90)},.65)`; q.fillRect(X0, Y0, w * rr(0.25, 0.45), h); q.fillRect(X0 + w * rr(0.6, 0.8), Y0, w, h); } q.fillStyle = "rgba(0,0,0,.3)"; q.fillRect(X0 + w * 0.3, Y0 + h * 0.6, w * 0.3, h * 0.4); }
    else if (kind === "blind") { q.fillStyle = "rgba(0,0,0,.35)"; for (let y = Y0; y < Y0 + h; y += 9) q.fillRect(X0, y, w, 3); } };
  const D = [
    () => { bg("#5e4b3d"); grid(24, 12, "rgba(0,0,0,.18)"); stains(0.1, 0.9, 0.2, 0.25); glass(0.1, 0.24, 0.9, 0.84); r(0.1, 0.24, 0.9, 0.26, "#2a2622"); r(0.49, 0.24, 0.51, 0.84, "#2a2622"); r(0.08, 0.2, 0.92, 0.24, "#7a6a5a"); E2 && (room(0.11, 0.26, 0.49, 0.83, R() < 0.5 ? "office" : "blind"), room(0.51, 0.26, 0.89, 0.83, "office")); },
    () => { bg("#8c8a85"); noise(G2, S, S, 2500, ["0,0,0", "255,255,255"], 0.08); stains(0, 1, 0.32, 0.3); glass(0, 0.34, 1, 0.82); r(0, 0.32, 1, 0.34, "#6f6d68"); r(0.49, 0.34, 0.51, 0.82, "#30343a"); r(0, 0.34, 0.01, 0.82, "#30343a"); E2 && room(0, 0.35, 1, 0.81, "office"); },
    () => { bg("#a4a9ae"); G2.fillStyle = "rgba(60,64,70,.6)"; G2.fillRect(0, S / 2, S, 2); G2.fillRect(S / 2, 0, 2, S); G2.fillRect(0, 0, S, 2); G2.fillRect(0, 0, 2, S); glass(0.14, 0.26, 0.86, 0.86, "#33404f"); r(0.14, 0.24, 0.86, 0.26, "#6d737a"); E2 && room(0.15, 0.27, 0.85, 0.85, R() < 0.5 ? "office" : "blind"); },
    () => { bg("#1d2733"); glass(0, 0.22, 1, 1, "#3a4a5c"); r(0, 0, 1, 0.2, "#2c3540"); r(0, 0.2, 1, 0.22, "#5a6470"); r(0, 0, 0.012, 1, "#5a6470"); r(0.494, 0.2, 0.506, 1, "#5a6470"); E2 && room(0.01, 0.23, 0.99, 0.99, "office"); },
    () => { bg("#d8d4cc"); grid(16, 16, "rgba(120,110,100,.25)"); stains(0.2, 0.8, 0.28, 0.25); r(0.2, 0.28, 0.8, 0.76, "#b8bcc0"); glass(0.23, 0.31, 0.77, 0.73); r(0.495, 0.31, 0.505, 0.73, "#b8bcc0"); E2 && room(0.24, 0.32, 0.76, 0.72, pick(["home", "blind", "office"])); },
    () => { bg("#c9bfae"); noise(G2, S, S, 1500, ["0,0,0"], 0.06); r(0.05, 0.02, 0.57, 0.88, "#c0c4c8"); glass(0.07, 0.03, 0.55, 0.86); r(0.305, 0.03, 0.315, 0.86, "#c0c4c8"); r(0.63, 0.4, 0.95, 0.82, "#c0c4c8"); glass(0.65, 0.42, 0.93, 0.8); E2 && (room(0.08, 0.04, 0.54, 0.85, "home"), room(0.66, 0.43, 0.92, 0.79, "home")); },
    () => { bg("#b9a78c"); grid(20, 10, "rgba(70,50,30,.2)"); stains(0.3, 0.7, 0.4, 0.2); r(0.34, 0.4, 0.66, 0.74, "#a8acb0"); glass(0.36, 0.42, 0.64, 0.72); E2 && room(0.37, 0.43, 0.63, 0.71, "home"); },
    () => { bg("#d3cdc0"); noise(G2, S, S, 2000, ["60,50,40"], 0.07); stains(0.2, 0.8, 0.34, 0.2); r(0.18, 0.34, 0.82, 0.8, "#9a9a96"); glass(0.2, 0.36, 0.8, 0.78); G2.fillStyle = "rgba(225,225,220,.85)"; for (let k = 1; k < 6; k++) r(0.2 + k * 0.1, 0.36, 0.207 + k * 0.1, 0.78, "rgba(225,225,220,.85)"); r(0.2, 0.56, 0.8, 0.567, "rgba(225,225,220,.85)"); E2 && room(0.21, 0.37, 0.79, 0.77, "home"); },
    () => { bg("#d6ccb8"); noise(G2, S, S, 2500, ["90,70,40"], 0.08); r(0, 0.9, 1, 1, "#3a2a1e"); r(0, 0, 1, 0.08, "#3a2a1e"); r(0.1, 0.26, 0.9, 0.78, "#241a12");
      if (E2) { room(0.1, 0.26, 0.9, 0.78, "home"); E2.fillStyle = "#000"; for (let x = 0.1; x < 0.9; x += 0.07) E2.fillRect(P + x * I, P + 0.22 * I, 0.035 * I, 0.52 * I); }
      for (let x = 0.1; x < 0.9; x += 0.07) r(x, 0.26, x + 0.035, 0.78, "#cdbfa6"); },
    () => { bg("#3b2a1e"); r(0, 0, 1, 0.1, "#55524e"); r(0, 0.1, 1, 0.95, "#140d08"); if (E2) { const gr = E2.createLinearGradient(0, P, 0, S); gr.addColorStop(0, "rgba(255,190,110,.55)"); gr.addColorStop(1, "rgba(255,160,80,.15)"); E2.fillStyle = gr; E2.fillRect(P, P + 0.05 * I, I, 0.85 * I); E2.fillStyle = "#000"; for (let x = 0; x < 1; x += 0.045) E2.fillRect(P + x * I, 0, 0.028 * I, S); }
      for (let x = 0; x < 1; x += 0.045) r(x, 0.1, x + 0.028, 0.95, "#6e4f35"); r(0, 0.42, 1, 0.44, "#4a3424"); r(0, 0.93, 1, 0.95, "#4a3424"); },
    () => { bg("#3b2a1e"); r(0, 0, 1, 0.1, "#55524e"); r(0, 0.1, 0.5, 0.95, "#140d08"); for (let x = 0; x < 0.5; x += 0.045) r(x, 0.1, x + 0.028, 0.95, "#6e4f35");
      r(0.55, 0.1, 0.95, 0.92, "#6a5440"); if (E2) { room(0.56, 0.1, 0.94, 0.55, "shop"); E2.fillStyle = "rgba(255,170,90,.35)"; E2.fillRect(P, P + 0.05 * I, 0.5 * I, 0.85 * I); E2.fillStyle = "#000"; for (let x = 0; x < 0.5; x += 0.045) E2.fillRect(P + x * I, 0, 0.028 * I, S); }
      for (let k = 0; k < 3; k++) { r(0.56 + k * 0.128, 0.55, 0.555 + (k + 1) * 0.128, 0.92, "#1f2c4c"); G2.fillStyle = "#e8e2d0"; G2.beginPath(); G2.arc(P + (0.62 + k * 0.128) * I, P + (1 - 0.8) * I, 0.03 * I, 0, 7); G2.fill(); } },
    () => { bg("#2a2a2c"); r(0, 0.86, 1, 1, "#1d1d1f"); r(0.03, 0.05, 0.97, 0.84, "#9c968a"); for (let k = 0; k < 4; k++) { const y = 0.12 + k * 0.17; r(0.05, y, 0.95, y + 0.02, "#888"); for (let x = 0.06; x < 0.94; x += 0.035) r(x, y + 0.02, x + 0.026, y + 0.02 + rr(0.04, 0.11), `hsl(${ri(0, 360)},${ri(30, 70)}%,${ri(35, 65)}%)`); }
      r(0.495, 0.05, 0.505, 0.84, "#2a2a2c"); if (E2) { E2.fillStyle = "#b8b2a6"; E2.fillRect(P + 0.03 * I, P + 0.16 * I, 0.94 * I, 0.79 * I); E2.fillStyle = "rgba(0,0,0,.25)"; for (let k = 0; k < 4; k++) E2.fillRect(P + 0.05 * I, P + (1 - (0.12 + k * 0.17)) * I - 0.1 * I, 0.9 * I, 0.08 * I); } },
    () => { bg("#7b8088"); for (let y = 0; y < S; y += 7) { G2.fillStyle = y % 14 ? "rgba(255,255,255,.08)" : "rgba(0,0,0,.18)"; G2.fillRect(0, y, S, 3); } r(0, 0.88, 1, 1, "#5c6168"); r(0, 0, 1, 0.03, "#4c5056"); stains(0, 1, 0.88, 0.3); },
    () => { bg("#2a1b12"); r(0.07, 0.33, 0.45, 0.82, "#efe4cc"); G2.fillStyle = "#3a2516"; for (let x = 0.07; x < 0.45; x += 0.063) r(x, 0.33, x + 0.012, 0.82, "#3a2516"); for (let y = 0.33; y < 0.82; y += 0.08) r(0.07, y, 0.45, y + 0.012, "#3a2516");
      r(0.54, 0.04, 0.93, 0.86, "#4a3020"); r(0.56, 0.05, 0.91, 0.55, "#e9dcc2"); r(0.56, 0.55, 0.91, 0.85, "#7d1b1b"); r(0.67, 0.55, 0.675, 0.85, "#2a1b12"); r(0.79, 0.55, 0.795, 0.85, "#2a1b12");
      if (E2) { room(0.07, 0.33, 0.45, 0.82, "shop"); E2.fillStyle = "#000"; for (let x = 0.07; x < 0.45; x += 0.063) E2.fillRect(P + x * I, 0, 0.012 * I, S); room(0.56, 0.05, 0.91, 0.55, "home"); } },
    () => { bg("#8a877f"); noise(G2, S, S, 3000, ["0,0,0", "255,255,255"], 0.07); G2.fillStyle = "rgba(0,0,0,.25)"; for (let x = 32; x < S; x += 64) for (let y = 32; y < S; y += 64) G2.fillRect(x, y, 4, 4); stains(0, 1, 1, 0.22); stains(0, 1, 0.5, 0.15); },
    () => { bg("#3b3e42"); for (let y = 0; y < S; y += S / 8) { const gr = G2.createLinearGradient(0, y, 0, y + S / 8); gr.addColorStop(0, "#5a5e63"); gr.addColorStop(0.35, "#3d4045"); gr.addColorStop(1, "#24262a"); G2.fillStyle = gr; G2.fillRect(0, y, S, S / 8); }
      G2.fillStyle = "rgba(0,0,0,.35)"; for (let x = 0; x < S; x += S / 10) G2.fillRect(x, 0, 3, S); },
  ];
  for (let t = 0; t < 16; t++) {
    const ox = (t % 4) * S, oy = Math.floor(t / 4) * S;
    g.save(); g.translate(ox, oy); g.beginPath(); g.rect(0, 0, S, S); g.clip(); G2 = g; E2 = null; D[t](); g.restore();
    e.save(); e.translate(ox / 2, oy / 2); e.scale(0.5, 0.5); e.beginPath(); e.rect(0, 0, S, S); e.clip(); G2 = document.createElement("canvas").getContext("2d"); E2 = e; D[t](); e.restore();
  }
  const map = texOf(cv), em = texOf(ec); map.generateMipmaps = em.generateMipmaps = true; return {map, em};
}

// 光る面の絵（看板・自販機・信号・コンビニなど）。棚詰めで 2048 四方に描いていく
function SignAtlas() {
  const S = 2048, cv = document.createElement("canvas"); cv.width = cv.height = S; const g = cv.getContext("2d");
  g.fillStyle = "#fff"; g.fillRect(0, 0, 16, 16);
  let x = 18, y = 0, rowH = 16;
  const alloc = (w, h) => { if (x + w > S) { x = 0; y += rowH + 2; rowH = 0; } const r = {x, y, w, h}; x += w + 2; rowH = Math.max(rowH, h); return r; };
  const uv = r => ({u0: (r.x + 0.5) / S, u1: (r.x + r.w - 0.5) / S, v0: 1 - (r.y + r.h - 0.5) / S, v1: 1 - (r.y + 0.5) / S});
  const draw = (w, h, fn) => { const r = alloc(w, h); g.save(); g.translate(r.x, r.y); g.beginPath(); g.rect(0, 0, w, h); g.clip(); fn(g, w, h); g.restore(); return uv(r); };
  const font = (wt, px) => `${wt} ${px}px "M PLUS 1p", "Hiragino Sans", sans-serif`;
  return {
    cv, white: {u0: 4 / S, u1: 12 / S, v0: 1 - 12 / S, v1: 1 - 4 / S}, draw, font,
    // 縦の袖看板の1枚（縦書き）
    vsign(text, bg, fg, sub) { return draw(96, 320, (q, w, h) => { q.fillStyle = bg; q.fillRect(0, 0, w, h); q.strokeStyle = fg; q.globalAlpha = 0.5; q.lineWidth = 4; q.strokeRect(5, 5, w - 10, h - 10); q.globalAlpha = 1;
      const ch = [...text], n = ch.length, sz = Math.min(64, (h - (sub ? 70 : 24)) / n); q.fillStyle = fg; q.font = font(800, sz); q.textAlign = "center"; q.textBaseline = "middle";
      ch.forEach((c, i) => q.fillText(c, w / 2, 14 + sz * (i + 0.5), w - 12));
      if (sub) { q.font = font(500, 18); q.fillText(sub, w / 2, h - 22, w - 8); } }); },
    hsign(text, bg, fg, w, h, sub) { return draw(w || 512, h || 96, (q, W, H) => { q.fillStyle = bg; q.fillRect(0, 0, W, H); q.fillStyle = fg; q.textAlign = "center"; q.textBaseline = "middle";
      q.font = font(800, Math.min(H * 0.62, W / Math.max(3, [...text].length) * 0.95)); q.fillText(text, W / 2, sub ? H * 0.4 : H / 2, W - 16);
      if (sub) { q.font = font(500, H * 0.22); q.fillText(sub, W / 2, H * 0.8, W - 16); } }); },
  };
}

// 路面の印（白線・黄線・止まれ・マンホール・点字ブロック）
function markAtlas() {
  const cv = document.createElement("canvas"); cv.width = cv.height = 512; const g = cv.getContext("2d");
  g.clearRect(0, 0, 512, 512);
  g.fillStyle = "rgba(236,236,228,1)"; g.fillRect(0, 0, 64, 64);                 // 白
  g.fillStyle = "rgba(226,178,40,1)"; g.fillRect(64, 0, 64, 64);                 // 黄
  // 止まれ（縦長に引き伸ばして描く）
  g.fillStyle = "#ececE4"; g.font = '800 92px "M PLUS 1p", sans-serif'; g.textAlign = "center"; g.textBaseline = "middle";
  g.save(); g.translate(320, 64); g.scale(1, 1.3); g.fillText("止まれ", 0, 0); g.restore();
  // マンホール
  g.save(); g.translate(64, 192); g.fillStyle = "#3a3a3a"; g.beginPath(); g.arc(0, 0, 60, 0, 7); g.fill(); g.strokeStyle = "#555"; g.lineWidth = 4; for (let r = 14; r < 60; r += 12) { g.beginPath(); g.arc(0, 0, r, 0, 7); g.stroke(); }
  for (let a = 0; a < 6.28; a += 0.52) { g.beginPath(); g.moveTo(0, 0); g.lineTo(Math.cos(a) * 58, Math.sin(a) * 58); g.stroke(); } g.restore();
  // 点字ブロック（黄色に突起）
  g.fillStyle = "#c9a42a"; g.fillRect(128, 128, 128, 128); g.fillStyle = "#e6c34a"; for (let i = 0; i < 4; i++) g.fillRect(136 + i * 30, 132, 14, 120);
  const t = new T.CanvasTexture(cv); t.anisotropy = MAXANI; return t;
}
const MK = {white: [0.02, 0.98, 0.115, 0.885], yellow: [0.14, 0.98, 0.235, 0.885], stop: [0.27, 0.99, 0.98, 0.76], hole: [0.0, 0.75, 0.25, 0.5], tactile: [0.26, 0.74, 0.49, 0.51]};   // [u0,v1,u1,v0]

function asphaltMaps() {
  const S = 1024, cv = document.createElement("canvas"); cv.width = cv.height = S; const g = cv.getContext("2d");
  g.fillStyle = "#2c2e33"; g.fillRect(0, 0, S, S);
  for (let i = 0; i < 60000; i++) { const v = ri(0, 40); g.fillStyle = `rgba(${70 + v},${72 + v},${78 + v},${(R() * 0.25).toFixed(3)})`; g.fillRect(R() * S, R() * S, 1.5, 1.5); }
  for (let i = 0; i < 6; i++) { g.fillStyle = `rgba(${ri(20, 50)},${ri(20, 50)},${ri(25, 55)},.35)`; g.fillRect(R() * S, R() * S, rr(80, 260), rr(60, 200)); }   // 補修の跡
  g.strokeStyle = "rgba(15,15,18,.45)"; g.lineWidth = 2; for (let i = 0; i < 8; i++) { g.beginPath(); let x = R() * S, y = R() * S; g.moveTo(x, y); for (let k = 0; k < 8; k++) { x += rr(-40, 40); y += rr(-40, 40); g.lineTo(x, y); } g.stroke(); }
  // 水たまり（粗さの絵：暗い所ほどつるつる＝濡れて光る）。重ねた値ノイズで不規則な形にする（丸い模様の繰り返しに見えないように）
  const N = 512, rc = document.createElement("canvas"); rc.width = rc.height = N; const q = rc.getContext("2d"), img = q.createImageData(N, N);
  const L = [16, 32, 64].map(n => { const a = new Float32Array(n * n); for (let i = 0; i < a.length; i++) a[i] = R(); return {n, a}; });
  const vn = (L1, x, y) => { const n = L1.n, X = x * n, Y = y * n, i = Math.floor(X), j = Math.floor(Y), fx = X - i, fy = Y - j, A = (a, b) => L1.a[((b % n + n) % n) * n + ((a % n + n) % n)];
    const sx = fx * fx * (3 - 2 * fx), sy = fy * fy * (3 - 2 * fy); return (A(i, j) * (1 - sx) + A(i + 1, j) * sx) * (1 - sy) + (A(i, j + 1) * (1 - sx) + A(i + 1, j + 1) * sx) * sy; };
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const u = x / N, v = y / N, n = vn(L[0], u, v) * 0.55 + vn(L[1], u, v) * 0.3 + vn(L[2], u, v) * 0.15;
    const wet = Math.min(1, Math.max(0, (n - 0.56) / 0.06)), r = Math.round(255 * (0.5 - 0.46 * wet) + (R() - 0.5) * 14), k = (y * N + x) * 4;
    img.data[k] = img.data[k + 1] = img.data[k + 2] = Math.max(0, Math.min(255, r)); img.data[k + 3] = 255; }
  q.putImageData(img, 0, 0);
  return {map: texOf(cv, true), rough: texOf(rc, true)};
}
function pavingTex() {
  const S = 512, cv = document.createElement("canvas"); cv.width = cv.height = S; const g = cv.getContext("2d");
  g.fillStyle = "#5c5a56"; g.fillRect(0, 0, S, S);
  for (let y = 0; y < S; y += 64) for (let x = 0; x < S; x += 64) { const v = ri(-12, 12); g.fillStyle = `rgb(${110 + v},${107 + v},${101 + v})`; g.fillRect(x + 2, y + 2, 60, 60); }
  noise(g, S, S, 12000, ["0,0,0", "255,255,255"], 0.08);
  return texOf(cv, true);
}

// ---------- 建物と小物の生成 ----------
function build(ctx) {
  const {scene, ren, cam} = ctx, D = ctx.D, seed = D.fict.seed, Q = ctx.quality;
  MAXANI = ctx.maxAni || 4; R = mulberry(seed * 7919 + 13);
  const GL2 = ren.capabilities.isWebGL2;
  // 夜・雨上がり：霧を濃く、空の色を暗く、月明かりを弱く
  const fogc = 0x0b0e17; scene.background = new T.Color(fogc); scene.fog = new T.Fog(fogc, 28, 190);
  scene.traverse(o => { if (o.isHemisphereLight) { o.intensity = 0.42; o.color.set(0x5a6a99); o.groundColor.set(0x1a1612); } if (o.isDirectionalLight) o.intensity = 0.22; });
  const FA = facadeAtlas(), SA = SignAtlas(), AM = asphaltMaps();
  const B = new GB(), P = new GB(), GL = new GB(), MKB = new GB(), SW = new GB(), WIRES = [];
  const LS = [];   // 光の源 {x,y,h,c:[r,g,b],i,r, pool, streak, halo}
  const light = (x, y, h, hex, i, r, o) => { const c = hexc(hex); LS.push(Object.assign({x, y, h, c, i, r}, o || {})); };
  let bid = 1;
  const WHITE = SA.white;

  // 壁：A→B（地面の2点）、外向きの法線 N、高さ h0〜h1、素材 tile（間口 bw・階高 fh、模様の始まりの高さ vOff）
  function wall(A, Bp, N, h0, h1, tile, bw, fh, vOff, C, F) {
    F = F || [tile, 0, 0, 0];
    const rx = -N[1], ry = N[0];
    if ((Bp[0] - A[0]) * rx + (Bp[1] - A[1]) * ry < 0) [A, Bp] = [Bp, A];
    const len = Math.hypot(Bp[0] - A[0], Bp[1] - A[1]); if (len < 0.05 || h1 - h0 < 0.05) return;
    const nc = Math.max(1, Math.ceil(len / 3)), rows = [h0]; for (const b of [1.2, 2.6, 4.5, 7, 10]) if (b > h0 + 0.2 && b < h1 - 0.2) rows.push(b); rows.push(h1);
    const n3 = [N[0], 0, -N[1]];
    for (let i = 0; i < nc; i++) for (let j = 0; j < rows.length - 1; j++) {
      const s0 = len * i / nc, s1 = len * (i + 1) / nc, z0 = rows[j], z1 = rows[j + 1];
      const p = s => [A[0] + (Bp[0] - A[0]) * s / len, A[1] + (Bp[1] - A[1]) * s / len];
      const a = p(s0), b = p(s1), U = s => s / bw, V = z => (z - vOff) / fh;
      B.quad(t3(a[0], a[1], z0), t3(b[0], b[1], z0), t3(b[0], b[1], z1), t3(a[0], a[1], z1), n3, [U(s0), V(z0)], [U(s1), V(z0)], [U(s1), V(z1)], [U(s0), V(z1)], C, F);
    }
  }
  function flat(pts, h, tile, C, scale) {   // 平らな上面（凸の四角形）
    const sc = scale || 3, U = p => [p[0] / sc, p[1] / sc], F = [tile, 0, 0, 0];
    for (let i = 1; i < pts.length - 1; i++) B.tri(t3(pts[0][0], pts[0][1], h), t3(pts[i][0], pts[i][1], h), t3(pts[i + 1][0], pts[i + 1][1], h), [0, 1, 0], U(pts[0]), U(pts[i]), U(pts[i + 1]), C, F);
  }
  // 光る板（看板など）：中心 (x,y,h)、向き（法線 N の方向を向く）、幅 w・高さ hh、絵 uv
  function panel(gb, x, y, h, N, w, hh, uv, C) {
    const rx = -N[1], ry = N[0], a = [x - rx * w / 2, y - ry * w / 2], b = [x + rx * w / 2, y + ry * w / 2], n3 = [N[0], 0, -N[1]];
    gb.quad(t3(a[0], a[1], h - hh / 2), t3(b[0], b[1], h - hh / 2), t3(b[0], b[1], h + hh / 2), t3(a[0], a[1], h + hh / 2), n3, [uv.u0, uv.v0], [uv.u1, uv.v0], [uv.u1, uv.v1], [uv.u0, uv.v1], C || [1, 1, 1]);
  }

  // ===== 区画（敷地）を並べる =====
  const LOTS = [];
  const sh = (poly, k) => { const cx = poly.reduce((s, p) => s + p[0], 0) / poly.length, cy = poly.reduce((s, p) => s + p[1], 0) / poly.length; return poly.map(p => [cx + (p[0] - cx) * k, cy + (p[1] - cy) * k]); };
  function sat(A, Bq) { for (const Pq of [A, Bq]) for (let i = 0; i < Pq.length; i++) { const p = Pq[i], q = Pq[(i + 1) % Pq.length], nx = q[1] - p[1], ny = p[0] - q[0];
    let a0 = 1e9, a1 = -1e9, b0 = 1e9, b1 = -1e9; for (const v of A) { const d = v[0] * nx + v[1] * ny; a0 = Math.min(a0, d); a1 = Math.max(a1, d); } for (const v of Bq) { const d = v[0] * nx + v[1] * ny; b0 = Math.min(b0, d); b1 = Math.max(b1, d); }
    if (a1 <= b0 || b1 <= a0) return false; } return true; }
  // 敷地が道の帯にかからないか：敷地の中を 1m おきの格子で調べる（v6.14：数点だけだと、幅 2.6m の路地が点の間をすり抜けて建物でふさがれた）
  const EB = G.edges.map(e => { const A = G.nodes[e[0]], Bq = G.nodes[e[1]], m = e[4][0] + Math.max(e[5][0], e[5][1]) + 0.5; return [Math.min(A[0], Bq[0]) - m, Math.min(A[1], Bq[1]) - m, Math.max(A[0], Bq[0]) + m, Math.max(A[1], Bq[1]) + m, e]; });
  function lotOK(poly) {
    const s = sh(poly, 0.97);
    if (s.some(p => Math.abs(p[0]) > 205 || Math.abs(p[1]) > 205)) return false;
    const x0 = Math.min(...s.map(p => p[0])), x1 = Math.max(...s.map(p => p[0])), y0 = Math.min(...s.map(p => p[1])), y1 = Math.max(...s.map(p => p[1]));
    const es = EB.filter(b => b[0] < x1 && b[2] > x0 && b[1] < y1 && b[3] > y0).map(b => b[4]);
    if (es.length) { const [a, b, , d] = s, ux = b[0] - a[0], uy = b[1] - a[1], vx = d[0] - a[0], vy = d[1] - a[1], nu = Math.max(2, Math.ceil(Math.hypot(ux, uy))), nv = Math.max(2, Math.ceil(Math.hypot(vx, vy)));
      for (let i = 0; i <= nu; i++) for (let j = 0; j <= nv; j++) { const x = a[0] + ux * i / nu + vx * j / nv, y = a[1] + uy * i / nu + vy * j / nv; if (es.some(e => bandOut(e, x, y) < -0.05)) return false; } }
    return !LOTS.some(L => sat(s, L.poly));
  }
  const mkLot = (A, u, n, w, d, o) => { const F0p = A, F1p = [A[0] + u[0] * w, A[1] + u[1] * w], B1p = [F1p[0] + n[0] * d, F1p[1] + n[1] * d], B0p = [A[0] + n[0] * d, A[1] + n[1] * d];
    return Object.assign({A, u, n, w, d, poly: [F0p, F1p, B1p, B0p]}, o); };
  function frontage(A, Bp, n, zone) {
    const L = Math.hypot(Bp[0] - A[0], Bp[1] - A[1]), u = [(Bp[0] - A[0]) / L, (Bp[1] - A[1]) / L]; let s = 0;
    while (s < L - 2.5) {
      const spec = lotSpec(zone); let placed = false;
      for (let w = Math.min(spec.w, L - s); w >= Math.min(3.5, spec.w) && !placed; w -= 1.2) for (let d = spec.d; d >= 5 && !placed; d -= 2) {
        const lot = mkLot([A[0] + u[0] * s, A[1] + u[1] * s], u, n, w, d, Object.assign({}, spec, {zone, w, d}));
        if (lotOK(lot.poly)) { LOTS.push(lot); s += w; placed = true; }
      }
      if (!placed) s += 1.2;
    }
  }
  function lotSpec(zone) {
    if (zone === "main") { const t = pick(["office", "office", "mansion", "mansion", "zakkyo", "zakkyo", "zakkyo"]);
      return t === "office" ? {type: t, w: rr(12, 22), d: rr(16, 26), nF: ri(6, 10)} : t === "mansion" ? {type: t, w: rr(12, 19), d: rr(13, 17), nF: ri(6, 10)} : {type: t, w: rr(6.5, 10.5), d: rr(14, 20), nF: ri(5, 8)}; }
    if (zone === "mid") { const t = pick(["zakkyo", "zakkyo", "zakkyo", "shop", "shop", "office", "mansion"]);
      return t === "zakkyo" ? {type: t, w: rr(6, 10), d: rr(12, 18), nF: ri(5, 8)} : t === "shop" ? {type: t, w: rr(6, 11), d: rr(10, 15), nF: ri(3, 4)} : t === "office" ? {type: t, w: rr(10, 16), d: rr(14, 20), nF: ri(5, 8)} : {type: t, w: rr(10, 15), d: rr(12, 16), nF: ri(5, 8)}; }
    if (zone === "narrow") { const r = R();
      return r < 0.68 ? {type: "machiya", w: rr(5.2, 8.2), d: rr(11, 15)} : r < 0.8 ? {type: "mansion", w: rr(9, 12), d: rr(10, 13), nF: ri(3, 4), small: true} : r < 0.95 ? {type: "house", w: rr(6, 8), d: rr(8, 11), nF: ri(2, 3)} : {type: "parking", w: rr(10, 14), d: rr(10, 14)}; }
    if (zone === "alley") return chance(0.55) ? {type: "house", w: rr(4.5, 6.5), d: rr(6, 8), nF: 2, alley: true} : {type: "machiya", w: rr(4.8, 6.2), d: rr(7, 9), alley: true};
    return {type: "filler", w: rr(8, 12), d: rr(8, 12)};
  }
  // 特別な区画：角のコンビニ（表通りと中通りの北東の角）、ゴールの銭湯（鈴虫町通の東の突き当たり）、コインパーキング
  LOTS.push(mkLot([BLM, BLD], [1, 0], [0, 1], 16, 15, {type: "conbini", nF: 6, zone: "main"}));
  LOTS.push(mkLot([182.4, 81], [0, -1], [1, 0], 18, 14, {type: "sento", zone: "narrow"}));
  LOTS.push(mkLot([124, NA.y + NA.hw], [1, 0], [0, 1], 13, 13, {type: "parking", zone: "narrow"}));
  // 通りの突き当たり（霧の先）をふさぐ建物
  for (const s of [-1, 1]) { LOTS.push(mkLot([-14, s * 190.4], [1, 0], [0, s], 28, 14, {type: "office", nF: 7, zone: "main", end: true}));
    LOTS.push(mkLot([s * 190.4, 11], [0, -1], [s, 0], 22, 14, {type: "zakkyo", nF: 6, zone: "mid", end: true})); }
  LOTS.push(mkLot([NB.x - 6, NB.y1 - 0.4], [1, 0], [0, -1], 12, 10, {type: "machiya", zone: "narrow", end: true}));
  // 表通り（南北）・中通り（東西）・細い通り・路地の順に並べる
  for (const sx of [1, -1]) { frontage([sx * BLM, -BLD], [sx * BLM, -190], [sx, 0], "main"); frontage([sx * BLM, BLD], [sx * BLM, 190], [sx, 0], "main"); }
  for (const sy of [1, -1]) { frontage([BLM, sy * BLD], [190, sy * BLD], [0, sy], "mid"); frontage([-BLM, sy * BLD], [-190, sy * BLD], [0, sy], "mid"); }
  for (const sy of [1, -1]) frontage([BLM, NA.y + sy * NA.hw], [NA.x1, NA.y + sy * NA.hw], [0, sy], "narrow");
  for (const sx of [1, -1]) frontage([NB.x + sx * NB.hw, -BLD], [NB.x + sx * NB.hw, NB.y1], [sx, 0], "narrow");
  for (let i = 0; i < ALLEY.length - 1; i++) for (const sd of [1, -1]) {
    const [x1, y1] = ALLEY[i], [x2, y2] = ALLEY[i + 1], L = Math.hypot(x2 - x1, y2 - y1), ux = (x2 - x1) / L, uy = (y2 - y1) / L, nx = -uy * sd, ny = ux * sd;
    frontage([x1 + nx * (AHW + 0.05), y1 + ny * (AHW + 0.05)], [x2 + nx * (AHW + 0.05), y2 + ny * (AHW + 0.05)], [nx, ny], "alley");
  }
  // 街区の奥のすき間を埋める建物（通りからは裏側や上の方だけが見える）
  for (let x = -196; x < 196; x += 9) for (let y = -196; y < 196; y += 9) {
    if (!chance(0.8)) continue; const w = rr(7, 10), d = rr(7, 10), lot = mkLot([x + rr(-1, 1), y + rr(-1, 1)], [1, 0], [0, 1], w, d, {type: "filler", zone: "fill", nF: ri(2, 6)});
    if (lotOK(lot.poly)) LOTS.push(lot);
  }

  // ===== 建物を組み立てる =====
  const tints = {tile: [[1, 1, 1], [0.92, 0.95, 1], [1, 0.95, 0.88], [0.85, 0.85, 0.85], [1.05, 1.02, 0.95]]};
  const tint = () => { const t = pick(tints.tile), b = rr(0.82, 1.05); return t.map(v => v * b); };
  const shopNames = {
    bar: ["スナック 夜鷹", "スナック 澪", "BAR 月の舟", "ラウンジ 白檀", "BAR しじま", "スナック 小夜", "クラブ 蘭奢", "スナック ゆうがお", "BAR 青時雨", "パブ 夜長"],
    food: ["居酒屋 ほたる火", "炉端 灯", "焼鳥 とりかご", "らーめん 鬼灯", "中華 紅蓮亭", "おばんざい 菫", "串揚げ 小槌", "寿司 汐見", "うどん 箔", "餃子 銀杏屋", "カレー ひぐらし", "定食 まどろみ", "割烹 石蕗"],
    svc: ["カラオケ ねこまた", "麻雀 白檀荘", "整骨院 たちばな", "歯科 かえで", "質 月見屋", "英会話 ハルニレ", "占い 星読み", "司法書士 柏木", "漫画喫茶 ヨルノマド", "囲碁 烏鷺会", "美容室 しずく", "鍼灸 ひだまり"],
  };
  const signCol = () => pick([["#f4f1e8", "#b3261e"], ["#ffd53a", "#1a1a1a"], ["#b3261e", "#fff4e0"], ["#1a1a1a", "#ffd53a"], ["#4b2a7a", "#fff"], ["#f4f1e8", "#1d3f7a"], ["#0f5a3a", "#fff"], ["#ff8fb0", "#2a0a14"]]);
  const hexOf = s => { const c = new T.Color(s); return [c.r, c.g, c.b]; };
  const P2 = (L, s, t) => [L.A[0] + L.u[0] * s + L.n[0] * t, L.A[1] + L.u[1] * s + L.n[1] * t];
  const FR = L => [-L.n[0], -L.n[1]];   // 表の外向き
  const gnd = (x, y) => (Math.abs(x) <= BLM && Math.abs(x) >= MAIN.hw && Math.abs(y) < 190) || (Math.abs(y) <= BLD && Math.abs(y) >= MID.hw && Math.abs(x) < 190) ? 0.15 : 0;

  function boxWalls(L, h0, h1, opt) {   // 4面（表は別に描くときは skipFront）
    const [a, b, c, d] = L.poly, sideT = opt.side ?? 14, C = opt.C, F = [sideT, L.bid, opt.lit ?? 0.3, opt.cool ?? 0];
    if (!opt.skipFront) wall(a, b, FR(L), h0, h1, opt.front ?? sideT, opt.bw ?? 3, opt.fh ?? 3.2, opt.vOff ?? 0, C, [opt.front ?? sideT, L.bid, opt.lit ?? 0.3, opt.cool ?? 0]);
    const sb = opt.sbw ?? 3.2, sf = opt.sfh ?? opt.fh ?? 3.2;
    wall(b, c, L.u, h0, h1, sideT, sb, sf, opt.vOff ?? 0, C, F); wall(c, d, L.n, h0, h1, opt.back ?? sideT, sb, sf, opt.vOff ?? 0, C, [opt.back ?? sideT, L.bid, opt.lit ?? 0.3, opt.cool ?? 0]);
    wall(d, a, [-L.u[0], -L.u[1]], h0, h1, sideT, sb, sf, opt.vOff ?? 0, C, F);
  }
  // 平屋根の上：パラペット・塔屋・給水タンク・室外機・看板の骨組み
  function roofTop(L, H, big) {
    const [a, b, c, d] = L.poly, C = tint().map(v => v * 0.8);
    flat(L.poly, H, 14, C.map(v => v * 0.75));
    const pin = sh(L.poly, Math.max(0.5, 1 - 0.5 / Math.min(L.w, L.d)));
    for (let i = 0; i < 4; i++) { const p = L.poly[i], q = L.poly[(i + 1) % 4], N = i === 0 ? FR(L) : i === 1 ? L.u : i === 2 ? L.n : [-L.u[0], -L.u[1]];
      wall(p, q, N, H, H + 0.9, 14, 3, 3, 0, C, [14, L.bid, 0, 0]); const pi = pin[i], qi = pin[(i + 1) % 4]; wall(pi, qi, [-N[0], -N[1]], H, H + 0.9, 14, 3, 3, 0, C, [14, L.bid, 0, 0]); }
    if (L.w < 5 || L.d < 6) return;
    const P3 = (s, t) => P2(L, s, t), ang = Math.atan2(L.u[1], L.u[0]);
    // 塔屋（階段室）
    if (chance(0.7)) { const s = rr(1, Math.max(1.2, L.w - 4)), t = rr(L.d * 0.45, L.d - 4), pt = P3(s + 1.6, t + 1.6), q = mkLot(P3(s, t), L.u, L.n, 3.2, 3.2, {bid: L.bid});
      boxWalls(q, H, H + 3, {C: C, side: 14, lit: 0}); flat(q.poly, H + 3, 14, C.map(v => v * 0.7)); }
    if (chance(0.45)) { const pt = P3(rr(1.5, L.w - 1.5), rr(L.d * 0.5, L.d - 1.5)); for (const [dx, dy] of [[-0.8, -0.8], [0.8, -0.8], [0.8, 0.8], [-0.8, 0.8]]) box(P, pt[0] + dx, pt[1] + dy, H, 0, 0.12, 0.12, 1.1, hexc(0x55595e));
      cyl(P, pt[0], pt[1], H + 1.1, H + 3, rr(0.9, 1.2), hexc(pick([0xd8d4c8, 0x9fb8c8, 0xc8c0a8]))); }
    const nac = ri(1, big ? 7 : 4); for (let k = 0; k < nac; k++) { const pt = P3(rr(0.8, L.w - 0.8), rr(1, L.d - 1)); box(P, pt[0], pt[1], H, ang + (chance(0.5) ? 0 : Math.PI / 2), 0.85, 0.32, 0.65, hexc(0xc9cbc6)); }
    if (chance(0.25)) { const pt = P3(rr(1, L.w - 1), rr(1, L.d - 1)); beam(P, [pt[0], pt[1], H], [pt[0], pt[1], H + 4.5], 0.05, hexc(0x777777)); for (const z of [3.4, 4.0, 4.4]) beam(P, [pt[0] - L.u[0] * 0.7, pt[1] - L.u[1] * 0.7, H + z], [pt[0] + L.u[0] * 0.7, pt[1] + L.u[1] * 0.7, H + z], 0.03, hexc(0x888888)); }
    // 看板の骨組み（表通り・中通りの角に多い）。半分は光る広告、半分は空の骨組み
    if (big && chance(0.3) && L.w > 7) {
      const w = Math.min(L.w - 1, rr(6, 10)), hh = rr(2.6, 3.6), s0 = (L.w - w) / 2, t0 = 1.2, fr = FR(L);
      for (let k = 0; k <= 3; k++) { const p = P3(s0 + w * k / 3, t0); beam(P, [p[0], p[1], H], [p[0], p[1], H + hh + 0.8], 0.12, hexc(0x3a3c40)); const pb = P3(s0 + w * k / 3, t0 + 1.4); beam(P, [p[0], p[1], H + hh], [pb[0], pb[1], H], 0.08, hexc(0x3a3c40)); }
      for (const z of [0.8, hh + 0.8]) { const p = P3(s0, t0), q = P3(s0 + w, t0); beam(P, [p[0], p[1], H + z], [q[0], q[1], H + z], 0.1, hexc(0x3a3c40)); }
      const cpt = P3(s0 + w / 2, t0 - 0.08);
      if (chance(0.55)) { const ad = pick([["月白酒造", "純米 しじま"], ["しろがね信用金庫", "まちと、ともに。"], ["夜鷹タクシー", "京のよる、どこへでも"], ["みなも眼科", "駅前すぐ"], ["京あかり歯科", "夜20時まで診療"], ["ハルニレ英会話", "はじめての英語"]]);
        const [bgc, fgc] = pick([["#f4f1e8", "#1d3f7a"], ["#1d3f7a", "#fff"], ["#7a1d1d", "#fff4e0"], ["#f4f1e8", "#7a1d1d"]]);
        const uv = SA.hsign(ad[0], bgc, fgc, 640, 200, ad[1]); panel(GL, cpt[0], cpt[1], H + 0.8 + hh / 2, fr, w, hh, uv, [0.9, 0.9, 0.9]);
        light(cpt[0] + fr[0], cpt[1] + fr[1], H + 0.8 + hh / 2, bgc === "#f4f1e8" ? 0xffffff : 0xc0d0ff, 0.5, 10, {halo: {s: 3, i: 0.25}, streak: null}); }
    }
  }
  // 1階の店構え：ガラス張り・シャッター・飲食店。表の看板（光る）と光だまり
  function storefront(L, gH, kind, H) {
    const fr = FR(L), C = [1, 1, 1], nb = Math.max(1, Math.round(L.w / 4));
    const tile = kind === "glass" ? 11 : kind === "shutter" ? 12 : 13;
    wall(L.poly[0], L.poly[1], fr, 0, gH - 0.9, tile, L.w / nb, gH - 0.9, 0, C, [tile, L.bid, 1, kind === "glass" ? 0.7 : 0]);
    // 看板の帯（ファサードサイン）
    const cs = signCol(), name = kind === "food" ? pick(shopNames.food) : pick(chance(0.5) ? shopNames.svc : shopNames.food), mid = P2(L, L.w / 2, -0.06);
    if (kind !== "shutter" || chance(0.4)) { const uv = SA.hsign(name, cs[0], cs[1], 640, 110); panel(GL, mid[0], mid[1], gH - 0.45, fr, L.w - 0.2, 0.8, uv, kind === "shutter" ? [0.35, 0.35, 0.35] : [0.95, 0.95, 0.95]);
      if (kind !== "shutter") light(mid[0] + fr[0] * 0.5, mid[1] + fr[1] * 0.5, gH - 0.5, cs[0], 0.35, 6, {streak: {w: 0.8, i: 0.5}}); }
    else wall(L.poly[0], L.poly[1], fr, gH - 0.9, gH, 14, 3, 3, 0, [0.4, 0.4, 0.42], [14, L.bid, 0, 0]);
    if (kind !== "shutter") { const p = P2(L, L.w / 2, -1.2); light(p[0], p[1], 1.8, kind === "glass" ? 0xf4f6ff : 0xffc890, 0.9, 9, {pool: {r: Math.min(5, L.w * 0.45), i: 0.55}, streak: {w: 1.2, i: 0.55}}); }
    // 飲食店：暖簾の上の提灯
    if (kind === "food" && chance(0.6)) { const p = P2(L, L.w * rr(0.55, 0.8), -0.35); lantern(p[0], p[1], gH - 1.3, 0.22); }
  }
  function lantern(x, y, h, r) {
    const uv = SA.draw(64, 96, (q, w, hh) => { const gr = q.createRadialGradient(w / 2, hh / 2, 4, w / 2, hh / 2, w / 2 + 8); gr.addColorStop(0, "#fff2c0"); gr.addColorStop(0.5, "#ff9a3a"); gr.addColorStop(1, "#b02a10"); q.fillStyle = gr; q.fillRect(0, 0, w, hh);
      q.fillStyle = "rgba(60,10,0,.6)"; for (let k = 10; k < hh; k += 12) q.fillRect(0, k, w, 2); q.fillStyle = "#1a1a1a"; q.fillRect(0, 0, w, 8); q.fillRect(0, hh - 8, w, 8); q.fillStyle = "#2a0a00"; q.font = '800 30px "M PLUS 1p"'; q.textAlign = "center"; q.fillText("灯", w / 2, hh / 2 + 10); });
    GL.add(CYL, M(x, y, h, 0, r, r, r * 2.6), [1, 1, 1], null, uv);
    light(x, y, h, 0xff9a40, 0.6, 5, {halo: {s: 1.4, i: 0.5}, pool: {r: 2.2, i: 0.35}, streak: {w: 0.5, i: 0.45}});
  }
  // 縦の袖看板（何枚も）：雑居ビルの表の端から道へ張り出す
  function sodeColumn(L, s, h0, h1, fh) {
    const fr = FR(L), base = P2(L, s, 0), out = 0.85, ang = Math.atan2(L.u[1], L.u[0]);
    const n = Math.max(1, Math.floor((h1 - h0) / fh));
    for (let k = 0; k < n; k++) {
      const z0 = h0 + k * fh + 0.12, hh = fh - 0.24, c = [base[0] + fr[0] * (out / 2 + 0.1), base[1] + fr[1] * (out / 2 + 0.1)];
      const cs = signCol(), nm = pick(chance(0.6) ? shopNames.bar : chance(0.5) ? shopNames.food : shopNames.svc), uv = SA.vsign(nm.replace(" ", ""), cs[0], cs[1], `${k + 2}F`);
      // 箱（縁は暗い色）と、両面の光る絵
      box(P, c[0], c[1], z0, ang, 0.26, out, hh, hexc(0x2a2a2e));
      for (const sd of [1, -1]) { const N = [L.u[0] * sd, L.u[1] * sd]; panel(GL, c[0] + N[0] * 0.135, c[1] + N[1] * 0.135, z0 + hh / 2, N, out - 0.06, hh - 0.06, uv, [1, 1, 1]); }
      light(c[0], c[1], z0 + hh / 2, cs[0] === "#1a1a1a" ? cs[1] : cs[0], 0.35, 6, {halo: {s: 1.6, i: 0.18}, streak: {w: 0.5, i: 0.35}});
    }
    box(P, base[0] + fr[0] * 0.5, base[1] + fr[1] * 0.5, h0 + n * fh, ang, 0.3, out + 0.1, 0.25, hexc(0x2a2a2e));
  }
  function tower(L) {
    const T0 = L.type, nF = L.nF || 6, gH = T0 === "mansion" ? 3.2 : 4.2, fh = T0 === "mansion" ? 2.95 : T0 === "zakkyo" ? 3.2 : rr(3.5, 3.9), H = gH + (nF - 1) * fh;
    const C = tint(), fr = FR(L);
    const up = T0 === "office" ? pick([0, 1, 2, 3, 1, 0]) : T0 === "zakkyo" ? pick([4, 4, 0, 6]) : T0 === "mansion" ? 5 : T0 === "shop" ? pick([6, 7, 4]) : pick([6, 14]);
    const cool = T0 === "office" ? 1 : T0 === "zakkyo" ? rr(0.2, 0.7) : 0, lit = T0 === "office" ? rr(0.25, 0.55) : T0 === "zakkyo" ? rr(0.45, 0.8) : rr(0.35, 0.6);
    const ubw = L.w / Math.max(1, Math.round(L.w / (T0 === "office" ? 3.3 : T0 === "mansion" ? 3.6 : 2.6)));
    // 1階：表通り・中通りは店（角のコンビニは別）。マンション・オフィスはガラスの入口
    const kind = T0 === "mansion" || T0 === "office" ? (chance(0.5) ? "glass" : chance(0.5) ? "food" : "shutter") : pick(["glass", "food", "food", "shutter", "glass"]);
    if (L.zone === "fill") { boxWalls(L, 0, (L.nF || 3) * 3.1, {C, side: pick([14, 6]), lit: 0.25, front: pick([14, 6])}); flat(L.poly, (L.nF || 3) * 3.1, 14, C.map(v => v * 0.6)); return; }
    storefront(L, gH, kind, H);
    wall(L.poly[0], L.poly[1], fr, gH, H, up, ubw, fh, gH, C, [up, L.bid, lit, cool]);
    boxWalls(L, 0, H, {C, side: chance(0.6) ? 14 : 6, back: 6, lit: lit * 0.6, cool, skipFront: true, fh});
    // 階ごとの帯（打ち放し・金属パネル）
    const ang = Math.atan2(L.u[1], L.u[0]);
    if (up === 1 || up === 2 || T0 === "shop") for (let k = 1; k < nF; k++) { const p = P2(L, L.w / 2, -0.07); box(B, p[0], p[1], gH + (k - 1) * fh + (up === 1 ? fh * 0.3 : 0) - 0.08, ang, L.w, 0.16, 0.16, C.map(v => v * 0.85), [14, L.bid, 0, 0]); }
    if (up === 2) for (let k = 0; k <= Math.round(L.w / ubw); k++) { const p = P2(L, k * ubw, -0.18); box(P, p[0], p[1], gH, ang, 0.12, 0.36, H - gH, hexc(0x9aa0a6)); }
    // マンションのベランダ（床・手すり壁・仕切り・室外機）
    if (T0 === "mansion") {
      const glassy = chance(0.5), pc = glassy ? hexc(0x8fa3b0, 0.9) : C.map(v => v * 0.9);
      for (let k = 1; k < nF; k++) { const z = gH + (k - 1) * fh, p = P2(L, L.w / 2, -0.6);
        box(B, p[0], p[1], z - 0.15, ang, L.w - 0.3, 1.2, 0.15, C.map(v => v * 0.95), [14, L.bid, 0, 0]);
        const q = P2(L, L.w / 2, -1.17); box(glassy ? P : B, q[0], q[1], z, ang, L.w - 0.3, 0.06, 1.05, pc, [14, L.bid, 0, 0]);
        for (let s = ubw; s < L.w - 0.5; s += ubw) { const d = P2(L, s, -0.6); box(P, d[0], d[1], z, ang + Math.PI / 2, 1.1, 0.05, 2.2, hexc(0xb8b4aa)); }
        if (Q >= 2 || k % 2) for (let s = ubw / 2; s < L.w; s += ubw) if (chance(0.55)) { const d = P2(L, s + rr(-0.6, 0.6), -1.0); box(P, d[0], d[1], z, ang, 0.8, 0.28, 0.6, hexc(0xd0d2cc)); }
      }
    }
    // 雑居ビル：縦の袖看板を何本も、窓に店名
    if (T0 === "zakkyo" || (T0 === "shop" && chance(0.5))) {
      const cols = T0 === "zakkyo" ? ri(1, 2) : 1; for (let c = 0; c < cols; c++) sodeColumn(L, c === 0 ? 0.35 : L.w - 0.35, gH + 0.2, H - 0.3, fh);
      for (let k = 1; k < Math.min(nF, 5); k++) if (chance(0.45)) { const cs = signCol(), p = P2(L, L.w / 2, -0.03), uv = SA.hsign(`${k + 1}F ${pick(shopNames.bar)}`, "rgba(0,0,0,0)", pick(["#ffd53a", "#ff7ab0", "#fff", "#7ae0ff"]), 512, 96);
        panel(GL, p[0], p[1], gH + (k - 1) * fh + fh * 0.55, fr, Math.min(L.w - 1, 4), 0.55, uv, [1, 1, 1]); }
    }
    roofTop(L, H, L.zone === "main" || L.zone === "mid");
    if (L.end) return;
    // 店先の自転車・自販機
    if ((T0 === "zakkyo" || T0 === "shop") && chance(Q >= 2 ? 0.45 : 0.25)) bikes(L, ri(2, 5));
    if (chance(0.15)) vending(P2(L, rr(0.8, L.w - 0.8), -0.45), fr);
  }
  function conbini(L) {
    const C = [0.85, 0.85, 0.85], nF = L.nF, gH = 4.4, fh = 3.4, H = gH + (nF - 1) * fh;
    // 1階は2面ともガラス張りで明るい店内（架空のチェーン「ヨミセマート」）。上は事務所
    const faces = [[L.poly[0], L.poly[1], FR(L)], [L.poly[3], L.poly[0], [-L.u[0], -L.u[1]]]];
    for (const [a, b, N] of faces) {
      const len = Math.hypot(b[0] - a[0], b[1] - a[1]), nb = Math.max(1, Math.round(len / 3.5));
      wall(a, b, N, 0, gH - 1.0, 11, len / nb, gH - 1.0, 0, [1.25, 1.25, 1.25], [11, L.bid, 2, 1]);
      const m = [(a[0] + b[0]) / 2 + N[0] * 0.08, (a[1] + b[1]) / 2 + N[1] * 0.08];
      const uv = SA.draw(1024, 128, (q, w, h) => { q.fillStyle = "#3a1d6e"; q.fillRect(0, 0, w, h); q.fillStyle = "#ffd23a"; q.fillRect(0, h - 18, w, 10); q.fillStyle = "#fff"; q.fillRect(0, h - 8, w, 8);
        q.fillStyle = "#ffd23a"; q.beginPath(); q.arc(90, 56, 38, 0, 7); q.fill(); q.fillStyle = "#3a1d6e"; q.beginPath(); q.arc(106, 46, 34, 0, 7); q.fill();
        q.fillStyle = "#fff"; q.font = '800 64px "M PLUS 1p"'; q.textBaseline = "middle"; q.fillText("ヨミセマート", 160, 56); q.font = '500 26px "M PLUS 1p"'; q.fillStyle = "#ffd23a"; q.fillText("24H", w - 110, 56); });
      panel(GL, m[0], m[1], gH - 0.5, N, len, 1.0, uv, [1, 1, 1]);
      const pl = [m[0] + N[0] * 2.5, m[1] + N[1] * 2.5];
      light(pl[0], pl[1], 2.2, 0xf2f6ff, 1.4, 16, {pool: {r: 8, i: 0.75}, streak: {w: 2.2, i: 0.8}, halo: {s: 2, i: 0.15}});
    }
    wall(L.poly[0], L.poly[1], FR(L), gH, H, 1, 3.3, fh, gH, C, [1, L.bid, 0.45, 1]); wall(L.poly[3], L.poly[0], [-L.u[0], -L.u[1]], gH, H, 1, 3.3, fh, gH, C, [1, L.bid, 0.45, 1]);
    wall(L.poly[1], L.poly[2], L.u, 0, H, 14, 3, 3, 0, C, [14, L.bid, 0, 0]); wall(L.poly[2], L.poly[3], L.n, 0, H, 14, 3, 3, 0, C, [14, L.bid, 0, 0]);
    roofTop(L, H, true);
    // 店の前：自転車、ゴミ箱、のぼり代わりの立て看板
    const p = P2(L, 10, -1.6); bikes(mkLot(P2(L, 9, 0), L.u, L.n, 6, 2, {}), 4);
    box(P, P2(L, 3, -0.6)[0], P2(L, 3, -0.6)[1], 0.15, Math.atan2(L.u[1], L.u[0]), 1.6, 0.5, 1.0, hexc(0x6a6f78));
  }
  function machiya(L) {
    const C = [rr(0.85, 1.05), rr(0.8, 0.95), rr(0.7, 0.88)], fr = FR(L), H2 = L.alley ? rr(5.6, 6.2) : rr(6.2, 7.0), g1 = 3.0;
    const nb = Math.max(1, Math.round(L.w / 2.8)), bw = L.w / nb;
    const k1 = chance(0.62) ? 9 : chance(0.55) ? 10 : chance(0.5) ? 13 : 11;
    wall(L.poly[0], L.poly[1], fr, 0, g1, k1, bw, g1, 0, [1, 1, 1], [k1, L.bid, k1 === 9 ? rr(0.2, 0.7) : 1, 0]);
    wall(L.poly[0], L.poly[1], fr, g1 + 0.3, H2, 8, bw, H2 - g1 - 0.3, g1 + 0.3, C, [8, L.bid, rr(0.15, 0.5), 0]);
    wall(L.poly[0], L.poly[1], fr, g1, g1 + 0.3, 14, 3, 3, 0, hexc(0x3a2a1e), [14, L.bid, 0, 0]);
    const cream = [rr(0.95, 1.1), rr(0.92, 1.02), rr(0.8, 0.9)];
    wall(L.poly[1], L.poly[2], L.u, 0, H2, 14, 3, 3, 0, cream, [14, L.bid, 0, 0]); wall(L.poly[2], L.poly[3], L.n, 0, H2, chance(0.5) ? 7 : 14, 2.6, 2.9, 0, cream, [7, L.bid, 0.3, 0]); wall(L.poly[3], L.poly[0], [-L.u[0], -L.u[1]], 0, H2, 14, 3, 3, 0, cream, [14, L.bid, 0, 0]);
    // 1階の庇（瓦）
    const ex = 0.9, kw = hexc(0x8a8d92);
    const e0 = P2(L, -0.1, -ex), e1 = P2(L, L.w + 0.1, -ex), w0 = P2(L, -0.1, 0), w1 = P2(L, L.w + 0.1, 0), up = [fr[0] * 0.4, 0.9, -fr[1] * 0.4];
    B.quad(t3(e0[0], e0[1], g1 - 0.05), t3(e1[0], e1[1], g1 - 0.05), t3(w1[0], w1[1], g1 + 0.35), t3(w0[0], w0[1], g1 + 0.35), up, [0, 0], [L.w, 0], [L.w, 1], [0, 1], kw, [15, 0, 0, 0]);
    // 切妻の瓦屋根（棟は道に平行）
    const o = 0.55, rH = H2 + L.d * 0.21, f0 = P2(L, -0.15, -o), f1 = P2(L, L.w + 0.15, -o), r0 = P2(L, -0.15, L.d / 2), r1 = P2(L, L.w + 0.15, L.d / 2), b0 = P2(L, -0.15, L.d + o), b1 = P2(L, L.w + 0.15, L.d + o);
    const sl = Math.hypot(L.d / 2 + o, rH - H2 + 0.15);
    B.quad(t3(f0[0], f0[1], H2 - 0.15), t3(f1[0], f1[1], H2 - 0.15), t3(r1[0], r1[1], rH), t3(r0[0], r0[1], rH), [fr[0] * 0.4, 0.92, -fr[1] * 0.4], [0, 0], [L.w, 0], [L.w, sl], [0, sl], kw, [15, 0, 0, 0]);
    B.quad(t3(b1[0], b1[1], H2 - 0.15), t3(b0[0], b0[1], H2 - 0.15), t3(r0[0], r0[1], rH), t3(r1[0], r1[1], rH), [L.n[0] * 0.4, 0.92, -L.n[1] * 0.4], [0, 0], [L.w, 0], [L.w, sl], [0, sl], kw, [15, 0, 0, 0]);
    const g0 = P2(L, 0, 0), g1p = P2(L, 0, L.d), gm = P2(L, 0, L.d / 2), h0 = P2(L, L.w, 0), h1 = P2(L, L.w, L.d), hm = P2(L, L.w, L.d / 2);
    B.tri(t3(g0[0], g0[1], H2), t3(g1p[0], g1p[1], H2), t3(gm[0], gm[1], rH - 0.05), [-L.u[0], 0, L.u[1]], [0, 0], [1, 0], [0.5, 0.5], cream, F0);
    B.tri(t3(h0[0], h0[1], H2), t3(h1[0], h1[1], H2), t3(hm[0], hm[1], rH - 0.05), [L.u[0], 0, -L.u[1]], [0, 0], [1, 0], [0.5, 0.5], cream, F0);
    const ang = Math.atan2(L.u[1], L.u[0]), rc = P2(L, L.w / 2, L.d / 2); box(P, rc[0], rc[1], rH - 0.1, ang, L.w + 0.3, 0.32, 0.26, hexc(0x2e3034));
    // 犬矢来（竹の囲い）・軒下の灯り・植木鉢・室外機
    if (k1 === 9 && chance(0.5)) for (let i = 0; i < 4; i++) { const t0 = -0.08 - Math.sin(i / 4 * 1.57) * 0.45, t1 = -0.08 - Math.sin((i + 1) / 4 * 1.57) * 0.45, z0 = Math.cos(i / 4 * 1.57) * 0.9, z1 = Math.cos((i + 1) / 4 * 1.57) * 0.9;
      const a0 = P2(L, 0.2, t0), a1 = P2(L, L.w - 0.2, t0), c0 = P2(L, 0.2, t1), c1 = P2(L, L.w - 0.2, t1); P.quad(t3(a0[0], a0[1], z0), t3(a1[0], a1[1], z0), t3(c1[0], c1[1], z1), t3(c0[0], c0[1], z1), [fr[0], 0.5, -fr[1]], [0, 0], [0, 0], [0, 0], [0, 0], hexc(0x5e4a2e)); }
    if (chance(0.45)) { const p = P2(L, rr(0.6, L.w - 0.6), -0.4); lantern(p[0], p[1], 2.55, 0.17); }
    else if (chance(0.5)) { const p = P2(L, rr(0.5, L.w - 0.5), -0.25); box(P, p[0], p[1], 2.5, 0, 0.18, 0.18, 0.24, hexc(0x333333)); box(GL, p[0], p[1], 2.3, 0, 0.14, 0.14, 0.2, [1, 0.85, 0.6], null, WHITE); light(p[0], p[1], 2.35, 0xffc070, 0.45, 4, {pool: {r: 1.8, i: 0.3}, halo: {s: 0.8, i: 0.35}, streak: {w: 0.35, i: 0.3}}); }
    if (chance(Q >= 2 ? 0.55 : 0.3)) pots(L);
    if (chance(0.25)) { const p = P2(L, chance(0.5) ? 0.5 : L.w - 0.5, -0.35); box(P, p[0], p[1], 0, ang, 0.8, 0.3, 0.62, hexc(0xc9cbc6)); }
    if (k1 === 11 || k1 === 13) { const p = P2(L, L.w / 2, -0.05), cs = signCol(), uv = SA.hsign(pick(shopNames.food), "#1e140c", "#f0e0c0", 512, 96); panel(GL, p[0], p[1], g1 + 0.15, fr, Math.min(L.w - 0.6, 3.2), 0.5, uv, [0.7, 0.65, 0.6]); }
  }
  function house(L) {
    const nF = L.nF || 2, fh = 2.9, H = nF * fh, C = [rr(0.9, 1.05), rr(0.88, 1.0), rr(0.85, 0.95)], fr = FR(L);
    boxWalls(L, 0, H, {C, front: 7, side: chance(0.6) ? 14 : 7, back: 7, bw: L.w / Math.max(1, Math.round(L.w / 2.6)), fh, lit: rr(0.25, 0.6), sfh: fh});
    const ang = Math.atan2(L.u[1], L.u[0]);
    if (chance(0.5)) { flat(L.poly, H, 14, C.map(v => v * 0.6)); roofTop(L, H, false); }
    else { const o = 0.4, rH = H + L.d * 0.15, f0 = P2(L, -0.1, -o), f1 = P2(L, L.w + 0.1, -o), r0 = P2(L, -0.1, L.d / 2), r1 = P2(L, L.w + 0.1, L.d / 2), b0 = P2(L, -0.1, L.d + o), b1 = P2(L, L.w + 0.1, L.d + o), kw = hexc(pick([0x5a5e66, 0x6b4a3a, 0x3e4a5a]));
      B.quad(t3(f0[0], f0[1], H), t3(f1[0], f1[1], H), t3(r1[0], r1[1], rH), t3(r0[0], r0[1], rH), [fr[0] * 0.3, 0.95, -fr[1] * 0.3], [0, 0], [L.w, 0], [L.w, L.d / 2], [0, L.d / 2], kw, [15, 0, 0, 0]);
      B.quad(t3(b1[0], b1[1], H), t3(b0[0], b0[1], H), t3(r0[0], r0[1], rH), t3(r1[0], r1[1], rH), [L.n[0] * 0.3, 0.95, -L.n[1] * 0.3], [0, 0], [L.w, 0], [L.w, L.d / 2], [0, L.d / 2], kw, [15, 0, 0, 0]);
      const g0 = P2(L, 0, 0), g1p = P2(L, 0, L.d), gm = P2(L, 0, L.d / 2), h0 = P2(L, L.w, 0), h1 = P2(L, L.w, L.d), hm = P2(L, L.w, L.d / 2);
      B.tri(t3(g0[0], g0[1], H), t3(g1p[0], g1p[1], H), t3(gm[0], gm[1], rH), [-L.u[0], 0, L.u[1]], [0, 0], [1, 0], [0.5, 0.5], C, F0); B.tri(t3(h0[0], h0[1], H), t3(h1[0], h1[1], H), t3(hm[0], hm[1], rH), [L.u[0], 0, -L.u[1]], [0, 0], [1, 0], [0.5, 0.5], C, F0); }
    // 玄関の戸と灯り、室外機、植木、自転車
    const dp = P2(L, rr(0.8, L.w - 1.6), -0.03); panel(P, dp[0], dp[1], 1.05, fr, 0.9, 2.1, {u0: 0, u1: 0, v0: 0, v1: 0}, hexc(0x3a3430));
    const lp = P2(L, 0.4, -0.12); box(GL, lp[0], lp[1], 2.2, ang, 0.16, 0.08, 0.2, [1, 0.9, 0.7], null, WHITE); light(lp[0], lp[1], 2.3, 0xffd8a0, 0.35, 4, {pool: {r: 1.5, i: 0.25}, halo: {s: 0.6, i: 0.3}});
    if (chance(0.6)) { const p = P2(L, chance(0.5) ? 0.45 : L.w - 0.45, -0.3); box(P, p[0], p[1], 0, ang, 0.8, 0.3, 0.62, hexc(0xc9cbc6)); }
    if (chance(0.4)) pots(L); if (chance(Q >= 2 ? 0.35 : 0.2)) bikes(mkLot(P2(L, L.w * 0.3, 0), L.u, L.n, 2.5, 1, {}), ri(1, 2));
    if (chance(0.3)) { const p = P2(L, L.w / 2, L.d * 0.5); beam(P, [p[0], p[1], H + 0.5], [p[0], p[1], H + 3], 0.04, hexc(0x777777)); for (const z of [2.2, 2.6, 2.9]) beam(P, [p[0] - L.u[0] * 0.6, p[1] - L.u[1] * 0.6, H + z], [p[0] + L.u[0] * 0.6, p[1] + L.u[1] * 0.6, H + z], 0.025, hexc(0x888888)); }
  }
  function sento(L) {
    // ゴール：銭湯「月見湯」（架空）。妻入りの大きな瓦屋根、暖簾の「ゆ」、高い煙突
    const fr = FR(L), C = [1, 0.95, 0.85], H2 = 6.2, ang = Math.atan2(L.u[1], L.u[0]);
    wall(L.poly[0], L.poly[1], fr, 0, 3.2, 9, 3, 3.2, 0, [1, 1, 1], [9, L.bid, 1, 0]); wall(L.poly[0], L.poly[1], fr, 3.2, H2, 14, 3, 3, 0, C, F0);
    boxWalls(L, 0, H2, {C, side: 14, skipFront: true});
    const kw = hexc(0x7a7e84), rH = H2 + 3.6, m0 = P2(L, L.w / 2, -0.8), m1 = P2(L, L.w / 2, L.d + 0.8);
    for (const [s0, nrm] of [[-0.6, -1], [L.w + 0.6, 1]]) { const a = P2(L, s0, -0.8), b = P2(L, s0, L.d + 0.8);
      B.quad(t3(a[0], a[1], H2 - 0.2), t3(b[0], b[1], H2 - 0.2), t3(m1[0], m1[1], rH), t3(m0[0], m0[1], rH), [L.u[0] * nrm * 0.5, 0.85, -L.u[1] * nrm * 0.5], [0, 0], [L.d, 0], [L.d, 5], [0, 5], kw, [15, 0, 0, 0]); }
    const g0 = P2(L, 0, 0), g1 = P2(L, L.w, 0), gm = P2(L, L.w / 2, 0); B.tri(t3(g0[0], g0[1], H2), t3(g1[0], g1[1], H2), t3(gm[0], gm[1], rH - 0.1), [fr[0], 0, -fr[1]], [0, 0], [1, 0], [0.5, 0.5], C, F0);
    const uv = SA.draw(256, 160, (q, w, h) => { q.fillStyle = "#1c2c5a"; q.fillRect(0, 0, w, h); q.fillStyle = "#0e1a3a"; q.fillRect(w / 3 - 2, 30, 4, h); q.fillRect(2 * w / 3 - 2, 30, 4, h); q.fillStyle = "#f4efe2"; q.font = '800 110px "M PLUS 1p"'; q.textAlign = "center"; q.textBaseline = "middle"; q.fillText("ゆ", w / 2, h / 2 + 8); });
    const np = P2(L, L.w / 2, -0.12); panel(GL, np[0], np[1], 2.5, fr, 3.0, 1.6, uv, [0.95, 0.95, 0.95]);
    const sg = SA.hsign("月見湯", "#2a1a10", "#f0e0b0", 512, 140); panel(GL, np[0] + fr[0] * 0.02, np[1] + fr[1] * 0.02, 4.4, fr, 4.5, 1.2, sg, [0.9, 0.85, 0.75]);
    light(np[0] + fr[0] * 1.5, np[1] + fr[1] * 1.5, 2.5, 0xffd8a0, 1.0, 10, {pool: {r: 4, i: 0.6}, streak: {w: 1.2, i: 0.6}});
    const cp = P2(L, L.w / 2, L.d - 2); cyl(P, cp[0], cp[1], 0, 24, 0.9, hexc(0x8a8278)); cyl(P, cp[0], cp[1], 24, 24.4, 1.0, hexc(0x4a4440));
    const cu = SA.vsign("月見湯", "#8a8278", "#f2eee6"); panel(GL, cp[0] + fr[0] * 0.92, cp[1] + fr[1] * 0.92, 16, fr, 0.9, 6, cu, [0.55, 0.55, 0.55]);
    lantern(...P2(L, 1.0, -0.4), 2.4, 0.22); lantern(...P2(L, L.w - 1.0, -0.4), 2.4, 0.22);
  }
  function parking(L) {
    const fr = FR(L), ang = Math.atan2(L.u[1], L.u[0]), n = Math.max(2, Math.floor(L.w / 2.6)), sw = L.w / n;
    for (let k = 0; k <= n; k++) { const a = P2(L, k * sw, 1.0), b = P2(L, k * sw, L.d - 0.5); mark(a, b, 0.12, MK.white); }
    for (let k = 0; k < n; k++) { const p = P2(L, (k + 0.5) * sw, L.d - 1.4); box(P, p[0], p[1], 0, ang, 1.4, 0.2, 0.12, hexc(0xd8c040)); }
    const pm = P2(L, 0.6, 0.6); box(P, pm[0], pm[1], 0, ang, 0.5, 0.5, 1.3, hexc(0xe0e0e0)); box(GL, pm[0] - fr[0] * 0.26, pm[1] - fr[1] * 0.26, 0.9, ang, 0.3, 0.02, 0.25, [0.5, 1, 0.7], null, WHITE);
    // 料金の看板（架空の会社「パークあかり」）
    const sp = P2(L, L.w - 0.8, 0.3); cyl(P, sp[0], sp[1], 0, 3.2, 0.06, hexc(0x8a8a8a));
    const uv = SA.draw(256, 320, (q, w, h) => { q.fillStyle = "#ffd23a"; q.fillRect(0, 0, w, h); q.fillStyle = "#1a3a8a"; q.fillRect(0, 0, w, 110); q.fillStyle = "#fff"; q.font = '800 96px "M PLUS 1p"'; q.textAlign = "center"; q.textBaseline = "middle"; q.fillText("P", 60, 58);
      q.font = '800 30px "M PLUS 1p"'; q.fillText("パーク", 170, 38); q.fillText("あかり", 170, 80); q.fillStyle = "#1a1a1a"; q.font = '800 40px "M PLUS 1p"'; q.fillText("20分 ¥200", w / 2, 160); q.font = '500 24px "M PLUS 1p"'; q.fillText("夜間最大 ¥600", w / 2, 210); q.fillText("24時間営業", w / 2, 250); q.fillStyle = "#b3261e"; q.font = '800 30px "M PLUS 1p"'; q.fillText("空", w / 2, 292); });
    panel(GL, sp[0] + fr[0] * 0.05, sp[1] + fr[1] * 0.05, 2.5, fr, 1.0, 1.25, uv, [1, 1, 1]); light(sp[0] + fr[0] * 0.6, sp[1] + fr[1] * 0.6, 2.5, 0xffe070, 0.5, 6, {halo: {s: 1.4, i: 0.25}, streak: {w: 0.6, i: 0.5}});
    const lp = P2(L, L.w / 2, L.d - 0.4); cyl(P, lp[0], lp[1], 0, 5.5, 0.07, hexc(0x777777)); box(GL, lp[0] - L.n[0] * 0.5, lp[1] - L.n[1] * 0.5, 5.3, ang, 0.5, 0.25, 0.1, [1, 1, 1], null, WHITE);
    light(lp[0] - L.n[0] * 0.6, lp[1] - L.n[1] * 0.6, 5.3, 0xe8f0ff, 0.7, 12, {pool: {r: 6, i: 0.45}, halo: {s: 1.2, i: 0.4}, streak: {w: 0.5, i: 0.5}});
    for (let k = 0; k < n; k++) if (chance(0.5)) car(P2(L, (k + 0.5) * sw, L.d / 2 + 0.3), ang + Math.PI / 2);
    // 縁の低い柵
    const f0 = P2(L, 0, 0.1), f1 = P2(L, L.w * 0.35, 0.1); beam(P, [f0[0], f0[1], 0.5], [f1[0], f1[1], 0.5], 0.05, hexc(0xd8d8d0));
  }

  // ===== 小物 =====
  function bikes(L, n) {
    const ang = Math.atan2(L.n[1], L.n[0]);
    for (let k = 0; k < n; k++) { const p = P2(L, 0.5 + k * 0.62, -1.3), a = ang + rr(-0.12, 0.12), c = hexc(pick([0x2a2a2a, 0xb8b8b8, 0x8a1c1c, 0x1c3a6a, 0xd8d0b8]));
      const ux = Math.cos(a), uy = Math.sin(a);
      for (const s of [-0.52, 0.52]) P.add(TOR, new T.Matrix4().compose(new T.Vector3(p[0] + ux * s, 0.34, -(p[1] + uy * s)), new T.Quaternion().setFromAxisAngle(YAX, a), new T.Vector3(0.33, 0.33, 0.33)), hexc(0x1a1a1a));
      beam(P, [p[0] - ux * 0.52, p[1] - uy * 0.52, 0.34], [p[0] + ux * 0.1, p[1] + uy * 0.1, 0.75], 0.035, c); beam(P, [p[0] + ux * 0.1, p[1] + uy * 0.1, 0.75], [p[0] + ux * 0.52, p[1] + uy * 0.52, 0.34], 0.035, c);
      beam(P, [p[0] - ux * 0.1, p[1] - uy * 0.1, 0.92], [p[0] + ux * 0.45, p[1] + uy * 0.45, 1.0], 0.03, c); box(P, p[0] - ux * 0.15, p[1] - uy * 0.15, 0.85, a, 0.24, 0.1, 0.06, hexc(0x111111));
      box(P, p[0] + ux * 0.6, p[1] + uy * 0.6, 0.75, a, 0.3, 0.35, 0.22, hexc(0x333333)); }
  }
  function pots(L) { const n = ri(2, 4); for (let k = 0; k < n; k++) { const p = P2(L, rr(0.3, L.w - 0.3), -rr(0.2, 0.45)), r = rr(0.12, 0.22); cyl(P, p[0], p[1], 0, r * 1.6, r, hexc(pick([0x6a3a22, 0x3a3a3a, 0x8a7a6a])));
    P.add(SPH, M(p[0], p[1], r * 1.6 + r * 0.6, 0, r * 1.2, r * 1.2, r * 1.1), hexc(pick([0x2a4a22, 0x3a5a2a, 0x1e3a1a]))); } }
  function vending(p, N) {
    const ang = Math.atan2(N[1], N[0]) + Math.PI / 2, c = hexc(pick([0xd8d8d8, 0xb02020, 0x1a4a8a, 0xe8e4d8]));
    box(P, p[0], p[1], 0, ang, 1.0, 0.72, 1.83, c);
    const uv = SA.draw(128, 232, (q, w, h) => { q.fillStyle = "#e8eef4"; q.fillRect(0, 0, w, h); for (let r2 = 0; r2 < 4; r2++) for (let k = 0; k < 6; k++) { q.fillStyle = `hsl(${ri(0, 360)},${ri(40, 80)}%,${ri(35, 60)}%)`; q.fillRect(6 + k * 20, 12 + r2 * 34, 14, 26); q.fillStyle = "#e33"; q.fillRect(8 + k * 20, 40 + r2 * 34, 10, 3); }
      q.fillStyle = "#222"; q.fillRect(0, 150, w, 82); q.fillStyle = "#3a6"; q.fillRect(90, 160, 28, 14); q.fillStyle = "#555"; q.fillRect(20, 200, 88, 24); });
    panel(GL, p[0] + N[0] * 0.37, p[1] + N[1] * 0.37, 1.1, N, 0.9, 1.6, uv, [1, 1, 1]);
    light(p[0] + N[0] * 0.8, p[1] + N[1] * 0.8, 1.2, 0xe0f0ff, 0.6, 4, {pool: {r: 2.2, i: 0.5}, halo: {s: 1.6, i: 0.2}, streak: {w: 0.7, i: 0.6}});
  }
  function car(p, a) {
    const c = hexc(pick([0xe8e8e8, 0x9aa0a8, 0x1a1a1e, 0x2a3a5a, 0x7a1a1a, 0xc8c0b0])), ux = Math.cos(a), uy = Math.sin(a);
    box(P, p[0], p[1], 0.25, a, 4.2, 1.7, 0.72, c); box(P, p[0] - ux * 0.25, p[1] - uy * 0.25, 0.97, a, 2.3, 1.5, 0.6, c.map(v => v * 0.9));
    box(P, p[0] - ux * 0.25, p[1] - uy * 0.25, 1.0, a, 2.32, 1.52, 0.5, hexc(0x14181e));
    for (const s of [-1.3, 1.3]) for (const t of [-0.8, 0.8]) P.add(CYL, new T.Matrix4().compose(new T.Vector3(p[0] + ux * s - uy * t, 0.32, -(p[1] + uy * s + ux * t)), new T.Quaternion().setFromEuler(new T.Euler(Math.PI / 2, a, 0, "YXZ")), new T.Vector3(0.32, 0.2, 0.32)), hexc(0x111111));
  }
  function mark(a, b, w, uvq, h) {   // 路面の印（細長い四角）
    const dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy) || 1, nx = -dy / L * w / 2, ny = dx / L * w / 2, z = h || 0.012;
    MKB.quad(t3(a[0] + nx, a[1] + ny, z), t3(a[0] - nx, a[1] - ny, z), t3(b[0] - nx, b[1] - ny, z), t3(b[0] + nx, b[1] + ny, z), [0, 1, 0], [uvq[0], uvq[3]], [uvq[2], uvq[3]], [uvq[2], uvq[1]], [uvq[0], uvq[1]], [1, 1, 1]);
  }
  function dashed(a, b, w, on, off, uvq) { const L = Math.hypot(b[0] - a[0], b[1] - a[1]), ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L; for (let s = 0; s < L; s += on + off) mark([a[0] + ux * s, a[1] + uy * s], [a[0] + ux * Math.min(L, s + on), a[1] + uy * Math.min(L, s + on)], w, uvq); }
  // 電柱：コンクリートの柱、黄黒の巻き、腕木、碍子、変圧器、街灯（細い通り）
  const POLES = [];
  function pole(x, y, across, opt) {
    const ang = Math.atan2(across[1], across[0]);
    cyl(P, x, y, 0, 10.6, 0.16, hexc(0x9c9a94)); cyl(P, x, y, 10.6, 10.7, 0.13, hexc(0x8a8882));
    for (let k = 0; k < 6; k++) cyl(P, x, y, 0.2 + k * 0.28, 0.48 + k * 0.28, 0.175, hexc(k % 2 ? 0x1a1a1a : 0xe0b020), CYL6);
    for (const z of [9.0, 9.8]) { box(P, x, y, z, ang, 1.7, 0.1, 0.1, hexc(0x555555)); for (const s of [-0.7, -0.25, 0.25, 0.7]) cyl(P, x + across[0] * s, y + across[1] * s, z + 0.1, z + 0.28, 0.05, hexc(0xe8e8e0)); }
    if (chance(0.35)) { const tx = x - across[1] * 0.45, ty = y + across[0] * 0.45; cyl(P, tx, ty, 7.1, 8.3, 0.34, hexc(0x8a8e90)); }
    box(P, x + across[0] * 0.17, y + across[1] * 0.17, 2.4, ang, 0.02, 0.22, 0.4, hexc(0xf0f0f0));
    if (opt && opt.lamp) { const lx = x + opt.lamp[0] * 1.1, ly = y + opt.lamp[1] * 1.1; beam(P, [x, y, 6.2], [lx, ly, 6.0], 0.05, hexc(0x777777)); box(GL, lx, ly, 5.88, ang, 0.35, 0.2, 0.08, [1, 0.95, 0.82], null, WHITE);
      light(lx, ly, 5.85, 0xffe2b0, 0.85, 13, {pool: {r: 6.5, i: 0.55}, halo: {s: 1.6, i: 0.5}, streak: {w: 0.5, i: 0.8}}); }
    POLES.push({x, y, across});
  }
  function catenary(a, b, sag, n) { const pts = []; for (let i = 0; i <= (n || 14); i++) { const t = i / (n || 14); pts.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t - sag * 4 * t * (1 - t)]); } for (let i = 0; i < pts.length - 1; i++) WIRES.push(pts[i], pts[i + 1]); }
  function wireSpan(p, q) {
    for (const [z, off] of [[9.95, -0.7], [9.95, 0.7], [9.15, -0.25], [9.15, 0.25], [7.0, 0.1], [6.6, -0.1]]) {
      const a = [p.x + p.across[0] * off, p.y + p.across[1] * off, z], b = [q.x + q.across[0] * off, q.y + q.across[1] * off, z]; catenary(a, b, rr(0.25, 0.6) * Math.hypot(a[0] - b[0], a[1] - b[1]) / 25);
    }
  }
  function streetLamp(x, y, toward, h) {   // 表通り・中通りの街灯（腕で道へ張り出す）
    h = h || 9; const hx = x + toward[0] * 1.6, hy = y + toward[1] * 1.6, ang = Math.atan2(toward[1], toward[0]);
    cyl(P, x, y, 0, h, 0.09, hexc(0x5a5e64)); beam(P, [x, y, h - 0.4], [hx, hy, h], 0.07, hexc(0x5a5e64));
    box(P, hx, hy, h - 0.05, ang, 0.7, 0.3, 0.15, hexc(0x4a4e54)); box(GL, hx, hy, h - 0.1, ang, 0.6, 0.24, 0.05, [1, 0.97, 0.9], null, WHITE);
    light(hx, hy, h - 0.15, 0xfff0d8, 1.0, 20, {pool: {r: 8.5, i: 0.5}, halo: {s: 2.2, i: 0.55}, streak: {w: 0.8, i: 1.6}});
  }

  // ----- 表通り・中通り：歩道（縁石つき）、街灯、ガードレール、信号、横断歩道、白線 -----
  const swalk = (x0, y0, x1, y1, tintc) => { const h = 0.15, C = tintc || [1, 1, 1], U = (x, y) => [x / 4, y / 4];
    SW.quad(t3(x0, y0, h), t3(x1, y0, h), t3(x1, y1, h), t3(x0, y1, h), [0, 1, 0], U(x0, y0), U(x1, y0), U(x1, y1), U(x0, y1), C); };
  const curb = (a, b, N) => { const n3 = [N[0], 0, -N[1]], C = [0.7, 0.7, 0.68]; SW.quad(t3(a[0], a[1], 0), t3(b[0], b[1], 0), t3(b[0], b[1], 0.15), t3(a[0], a[1], 0.15), n3, [0, 0], [1, 0], [1, 0.04], [0, 0.04], C); };
  for (const sx of [1, -1]) { const x0 = Math.min(sx * MAIN.hw, sx * BLM), x1 = Math.max(sx * MAIN.hw, sx * BLM);
    for (const [y0, y1] of [[-190, -MID.hw], [MID.hw, 190]]) { swalk(x0, y0, x1, y1); curb([sx * MAIN.hw, y0], [sx * MAIN.hw, y1], [-sx, 0]); curb([x0, y0 === MID.hw ? y0 : y1], [x1, y0 === MID.hw ? y0 : y1], [0, y0 === MID.hw ? -1 : 1]); }
    for (const sy of [1, -1]) { const ya = Math.min(sy * MID.hw, sy * BLD), yb = Math.max(sy * MID.hw, sy * BLD);
      for (const [xa, xb] of [[BLM, 190], [-190, -BLM]]) { swalk(xa, ya, xb, yb); curb([xa, sy * MID.hw], [xb, sy * MID.hw], [0, -sy]); }
      curb([sx * MAIN.hw, sy * MID.hw], [sx * BLM, sy * MID.hw], [0, -sy]); }
  }
  // 点字ブロック（歩道の中ほど）
  for (const sx of [1, -1]) for (const [y0, y1] of [[-188, -MID.hw - 0.6], [MID.hw + 0.6, 188]]) mark([sx * 9.6, y0], [sx * 9.6, y1], 0.3, MK.tactile, 0.155);
  for (const sy of [1, -1]) for (const [x0, x1] of [[BLM + 0.5, 188], [-188, -BLM - 0.5]]) mark([x0, sy * 6.6], [x1, sy * 6.6], 0.3, MK.tactile, 0.155);
  // 路地は石畳（歩道の絵を暖かい色で）
  for (let i = 0; i < ALLEY.length - 1; i++) { const [x1, y1] = ALLEY[i], [x2, y2] = ALLEY[i + 1], L = Math.hypot(x2 - x1, y2 - y1), nx = -(y2 - y1) / L * (AHW + 0.1), ny = (x2 - x1) / L * (AHW + 0.1), z = 0.02, C = [0.85, 0.78, 0.68], U = (x, y) => [x / 3, y / 3];
    SW.quad(t3(x1 + nx, y1 + ny, z), t3(x1 - nx, y1 - ny, z), t3(x2 - nx, y2 - ny, z), t3(x2 + nx, y2 + ny, z), [0, 1, 0], U(x1 + nx, y1 + ny), U(x1 - nx, y1 - ny), U(x2 - nx, y2 - ny), U(x2 + nx, y2 + ny), C);
    const r = AHW + 0.1; for (let k = 0; k < 8; k++) { const a0 = k / 8 * 6.283, a1 = (k + 1) / 8 * 6.283; SW.tri(t3(x2, y2, z), t3(x2 + Math.cos(a0) * r, y2 + Math.sin(a0) * r, z), t3(x2 + Math.cos(a1) * r, y2 + Math.sin(a1) * r, z), [0, 1, 0], U(x2, y2), U(x2 + 1, y2), U(x2, y2 + 1), C); } }
  // 白線・中央線・横断歩道・停止線
  const xw = (cx, cy, alongX, half, len) => { for (let s = -half + 0.3; s < half - 0.2; s += 0.9) { const a = alongX ? [cx + s, cy - len / 2] : [cx - len / 2, cy + s], b = alongX ? [cx + s, cy + len / 2] : [cx + len / 2, cy + s]; mark(a, b, 0.45, MK.white); } };
  for (const sy of [1, -1]) { xw(0, sy * (BLD + 2.4), true, MAIN.hw, 4); mark([sy > 0 ? 0 : -MAIN.hw + 0.2, sy * (BLD + 5.2)], [sy > 0 ? MAIN.hw - 0.2 : 0, sy * (BLD + 5.2)], 0.45, MK.white);
    for (const x of [-0.12, 0.12]) mark([x, sy * (BLD + 6)], [x, sy * 189], 0.12, MK.yellow); for (const x of [-3.5, 3.5]) dashed([x, sy * (BLD + 6)], [x, sy * 189], 0.12, 5, 5, MK.white);
    for (const x of [-6.75, 6.75]) mark([x, sy * (BLD + 6)], [x, sy * 189], 0.15, MK.white); }
  for (const sx of [1, -1]) { xw(sx * (BLM + 2.4), 0, false, MID.hw, 4); mark([sx * (BLM + 5.2), sx > 0 ? -MID.hw + 0.2 : 0], [sx * (BLM + 5.2), sx > 0 ? 0 : MID.hw - 0.2], 0.45, MK.white);
    dashed([sx * (BLM + 6), 0], [sx * 189, 0], 0.12, 5, 5, MK.white); for (const y of [-4.25, 4.25]) mark([sx * (BLM + 6), y], [sx * 189, y], 0.15, MK.white); }
  // 細い通り：路側帯の白線、止まれ
  for (const sy of [1, -1]) mark([BLM + 1, NA.y + sy * (NA.hw - 0.5)], [NA.x1, NA.y + sy * (NA.hw - 0.5)], 0.12, MK.white);
  for (const sx of [1, -1]) mark([NB.x + sx * (NB.hw - 0.45), -BLD - 1], [NB.x + sx * (NB.hw - 0.45), NB.y1], 0.12, MK.white);
  mark([BLM + 3.2, NA.y], [BLM + 5.4, NA.y], 2.4, MK.stop); mark([BLM + 1.6, NA.y - NA.hw + 0.4], [BLM + 1.6, NA.y + NA.hw - 0.4], 0.4, MK.white);
  mark([NB.x, -BLD - 3.4], [NB.x, -BLD - 5.6], 2.2, MK.stop); mark([NB.x - NB.hw + 0.4, -BLD - 1.6], [NB.x + NB.hw - 0.4, -BLD - 1.6], 0.4, MK.white);
  // マンホール
  for (const [x, y] of [[3.5, 40], [-3.5, -60], [40, 2], [-120, -2], [60, NA.y], [NB.x, -90], [2, -130]]) mark([x - 0.35, y], [x + 0.35, y], 0.7, MK.hole, 0.014);
  // 街灯（表通り・中通り）。ガードレール（表通り）
  for (const sx of [1, -1]) for (let y = -180 + (sx > 0 ? 0 : 12); y <= 180; y += 24) if (Math.abs(y) > BLD + 3) streetLamp(sx * (MAIN.hw + 0.5), y, [-sx, 0]);
  for (const sy of [1, -1]) for (let x = -180 + (sy > 0 ? 0 : 11); x <= 180; x += 22) if (Math.abs(x) > BLM + 3) streetLamp(x, sy * (MID.hw + 0.4), [0, -sy], 7.5);
  for (const sx of [1, -1]) for (const [y0, y1] of [[-186, -BLD - 6], [BLD + 6, 186]]) { const x = sx * (MAIN.hw + 0.25);
    for (let y = y0; y < y1; y += 2) { if (sx > 0 && y > NA.y - 5 && y < NA.y + 5) continue; cyl(P, x, y, 0.15, 0.95, 0.04, hexc(0xe8e8e2)); }
    for (const z of [0.55, 0.92]) for (const [a, b] of sx > 0 && y0 > 0 ? [[y0, NA.y - 5], [NA.y + 5, y1]] : [[y0, y1]]) beam(P, [x, a, z], [x, b, z], 0.05, hexc(0xe8e8e2)); }
  // 信号（表通りと中通りの交差点の4つの角）
  const sigLamp = (x, y, h, N, col, on) => { if (on) { box(GL, x, y, h - 0.14, Math.atan2(N[1], N[0]) + Math.PI / 2, 0.26, 0.04, 0.28, col, null, WHITE); light(x + N[0] * 0.2, y + N[1] * 0.2, h, new T.Color(...col).getHex(), 0.5, 5, {halo: {s: 1.3, i: 0.6}, streak: {w: 0.6, i: 1.0}}); }
    else box(P, x, y, h - 0.14, Math.atan2(N[1], N[0]) + Math.PI / 2, 0.26, 0.04, 0.28, hexc(0x1a1a1a)); };
  for (const sx of [1, -1]) for (const sy of [1, -1]) {
    const px = sx * (MAIN.hw + 0.6), py = sy * (MID.hw + 0.6); cyl(P, px, py, 0, 6.2, 0.11, hexc(0x8a8e92));
    // 車の信号（表通りの車へ向けて腕を張り出す：南北の車に青、東西の車に赤）
    const armTo = [px - sx * 5.5, py], N = [0, -sy];
    beam(P, [px, py, 5.6], [armTo[0], armTo[1], 5.6], 0.08, hexc(0x8a8e92)); box(P, armTo[0], armTo[1], 5.25, 0, 1.3, 0.3, 0.42, hexc(0x2a2c30));
    [[-0.42, [0.1, 1, 0.6]], [0, [1, 0.8, 0.1]], [0.42, [1, 0.12, 0.1]]].forEach(([d, c], k) => sigLamp(armTo[0] + d, armTo[1] + N[1] * 0.16, 5.46, N, c, k === 0));
    const arm2 = [px, py - sy * 4.0], N2 = [-sx, 0]; beam(P, [px, py, 5.0], [arm2[0], arm2[1], 5.0], 0.07, hexc(0x8a8e92)); box(P, arm2[0], arm2[1], 4.65, Math.PI / 2, 1.3, 0.3, 0.42, hexc(0x2a2c30));
    [[-0.42, [0.1, 1, 0.6]], [0, [1, 0.8, 0.1]], [0.42, [1, 0.12, 0.1]]].forEach(([d, c], k) => sigLamp(arm2[0] + N2[0] * 0.16, arm2[1] + d, 4.86, N2, c, k === 2));
    // 歩行者の信号（横断歩道の向こう岸へ向ける）
    for (const [N3, on] of [[[0, -sy], 0], [[-sx, 0], 1]]) { const bx = px + N3[0] * 0.2, by = py + N3[1] * 0.2; box(P, bx, by, 2.4, Math.atan2(N3[1], N3[0]) + Math.PI / 2, 0.32, 0.22, 0.7, hexc(0x2a2c30));
      const c = on ? [1, 0.15, 0.1] : [0.1, 0.95, 0.65], uv = SA.draw(64, 64, (q, w, h) => { q.fillStyle = "#111"; q.fillRect(0, 0, w, h); q.fillStyle = on ? "#ff3020" : "#20f0a0"; q.beginPath(); q.arc(32, 14, 7, 0, 7); q.fill(); q.fillRect(26, 22, 12, 22); q.fillRect(on ? 26 : 22, 44, 5, 16); q.fillRect(on ? 33 : 37, 44, 5, 16); });
      panel(GL, bx + N3[0] * 0.115, by + N3[1] * 0.115, on ? 2.6 : 2.25, N3, 0.28, 0.28, uv, [1, 1, 1]); light(bx + N3[0] * 0.3, by + N3[1] * 0.3, 2.4, new T.Color(...c).getHex(), 0.3, 3, {halo: {s: 0.8, i: 0.5}, streak: {w: 0.3, i: 0.6}}); }
    // 通り名の標識（架空）
    const nmUV = SA.draw(512, 128, (q, w, h) => { q.fillStyle = "#1d4fa0"; q.fillRect(0, 0, w, h); q.strokeStyle = "#fff"; q.lineWidth = 5; q.strokeRect(8, 8, w - 16, h - 16); q.fillStyle = "#fff"; q.textAlign = "center"; q.font = '800 56px "M PLUS 1p"'; q.fillText(sy > 0 ? "白鷺通" : "朧辻通", w / 2, 66); q.font = '500 24px "M PLUS 1p"'; q.fillText(sy > 0 ? "Shirasagi-dori" : "Oborotsuji-dori", w / 2, 104); });
    panel(GL, px + sx * 0.12, py, 3.4, [sx, 0], 1.6, 0.42, nmUV, [0.55, 0.55, 0.6]); panel(GL, px - sx * 0.12, py, 3.4, [-sx, 0], 1.6, 0.42, nmUV, [0.55, 0.55, 0.6]);
  }
  // 細い通り・中通り・路地の電柱と電線（表通りは無電柱）
  const poleRow = (pts) => { let prev = null; for (const pp of pts) { pole(pp[0], pp[1], pp[2], pp[3]); const cur = POLES[POLES.length - 1]; if (prev && Math.hypot(prev.x - cur.x, prev.y - cur.y) < 45) wireSpan(prev, cur); prev = cur; } };
  { const row = []; for (let x = BLM + 6; x < NA.x1 - 3; x += rr(22, 28)) { const sd = row.length % 2 ? 1 : -1; row.push([x, NA.y + sd * (NA.hw - 0.3), [0, 1], {lamp: [0, -sd]}]); } poleRow(row); }
  { const row = []; for (let y = -BLD - 6; y > NB.y1 + 3; y -= rr(22, 28)) { const sd = row.length % 2 ? 1 : -1; row.push([NB.x + sd * (NB.hw - 0.3), y, [1, 0], {lamp: [-sd, 0]}]); } poleRow(row); }
  for (const sy of [1, -1]) { const row = []; for (let x = -185 + (sy > 0 ? 6 : 18); x < 185; x += 30) if (Math.abs(x) > BLM + 4) row.push([x, sy * (MID.hw + 0.35), [0, 1]]); poleRow(row); }
  // 細い通りの入口：止まれの標識・カーブミラー
  const stopSign = (x, y, N) => { cyl(P, x, y, 0, 2.6, 0.04, hexc(0x9a9a9a)); const uv = SA.draw(128, 112, (q, w, h) => { q.fillStyle = "#fff"; q.beginPath(); q.moveTo(0, 0); q.lineTo(w, 0); q.lineTo(w / 2, h); q.fill(); q.fillStyle = "#c81e1e"; q.beginPath(); q.moveTo(8, 5); q.lineTo(w - 8, 5); q.lineTo(w / 2, h - 10); q.fill(); q.fillStyle = "#fff"; q.font = '800 26px "M PLUS 1p"'; q.textAlign = "center"; q.fillText("止まれ", w / 2, 40); });
    panel(GL, x + N[0] * 0.05, y + N[1] * 0.05, 2.65, N, 0.8, 0.7, uv, [0.55, 0.5, 0.5]); };
  const mirror = (x, y, N) => { cyl(P, x, y, 0, 3.0, 0.045, hexc(0xe07a20)); const c = [x + N[0] * 0.15, y + N[1] * 0.15];
    P.add(CYL, new T.Matrix4().compose(new T.Vector3(c[0], 3.05, -c[1]), new T.Quaternion().setFromUnitVectors(YAX, new T.Vector3(N[0], 0.1, -N[1]).normalize()), new T.Vector3(0.42, 0.06, 0.42)), hexc(0xe07a20));
    P.add(CYL, new T.Matrix4().compose(new T.Vector3(c[0] + N[0] * 0.035, 3.05, -(c[1] + N[1] * 0.035)), new T.Quaternion().setFromUnitVectors(YAX, new T.Vector3(N[0], 0.1, -N[1]).normalize()), new T.Vector3(0.36, 0.01, 0.36)), hexc(0xb8c4cc)); };
  stopSign(BLM + 1.0, NA.y - NA.hw + 0.25, [-1, 0]); mirror(BLM + 1.0, NA.y + NA.hw - 0.25, [-0.7, -0.7]);
  stopSign(NB.x + NB.hw - 0.25, -BLD - 1.0, [0, 1]); mirror(NB.x - NB.hw + 0.25, -BLD - 1.0, [0.7, 0.7]);
  mirror(ALLEY[0][0] + 1.6, NA.y - NA.hw + 0.2, [-0.5, 0.86]); mirror(ALLEY[ALLEY.length - 2][0] + 1.6, BLD + 0.2, [-0.6, -0.8]);
  // 路地：壁の灯り、引き込みの電線
  for (let i = 0; i < ALLEY.length - 1; i += 2) { const [x1, y1] = ALLEY[i], [x2, y2] = ALLEY[i + 1], L = Math.hypot(x2 - x1, y2 - y1), nx = -(y2 - y1) / L, ny = (x2 - x1) / L, sd = i % 4 ? 1 : -1;
    const p = [x1 + (x2 - x1) * 0.5 + nx * sd * (AHW + 0.05), y1 + (y2 - y1) * 0.5 + ny * sd * (AHW + 0.05)]; box(P, p[0], p[1], 3.4, 0, 0.12, 0.12, 0.2, hexc(0x333333));
    box(GL, p[0] - nx * sd * 0.12, p[1] - ny * sd * 0.12, 3.15, Math.atan2(ny, nx), 0.16, 0.16, 0.22, [1, 0.85, 0.6], null, WHITE); light(p[0] - nx * sd * 0.3, p[1] - ny * sd * 0.3, 3.2, 0xffc070, 0.7, 8, {pool: {r: 3.2, i: 0.55}, halo: {s: 0.9, i: 0.5}, streak: {w: 0.35, i: 0.5}});
    if (i + 2 < ALLEY.length) { const q = ALLEY[i + 2], a = [p[0], p[1], 4.6], b = [q[0] - nx * sd * (AHW + 0.05), q[1] - ny * sd * (AHW + 0.05), 4.9]; catenary(a, b, 0.4, 10); catenary([a[0], a[1], 4.2], [b[0], b[1], 4.5], 0.5, 10); } }
  // ゴミ置き場（青い網とゴミ袋）
  const trash = (x, y, a) => { box(P, x, y, 0, a, 1.3, 0.8, 0.55, hexc(0x1a3a5a)); for (let k = 0; k < 5; k++) P.add(SPH, M(x + rr(-0.45, 0.45), y + rr(-0.25, 0.25), 0.3 + rr(0, 0.2), rr(0, 3), rr(0.22, 0.3), rr(0.2, 0.26), rr(0.2, 0.26)), hexc(pick([0xd8dcd8, 0xc8d0d8, 0xe0e0d0]))); };
  trash(60, NA.y - NA.hw + 0.5, 0); trash(NB.x + NB.hw - 0.5, -60, Math.PI / 2); trash(ALLEY[3][0] + 1.0, ALLEY[3][1], 1.4);
  // 細い通りの自販機
  vending([88, NA.y + NA.hw - 0.4], [0, -1]); vending([NB.x - NB.hw + 0.4, -120], [1, 0]); vending([BLM - 0.45, -40], [-1, 0]);

  // 区画の建物を組み立てる
  for (const L of LOTS) { L.bid = bid++;
    if (L.type === "conbini") conbini(L); else if (L.type === "sento") sento(L); else if (L.type === "parking") parking(L); else if (L.type === "machiya") machiya(L);
    else if (L.type === "house") house(L); else tower(L); }
  // 電線：電柱から建物への引き込み線
  for (const p of POLES) for (let k = 0; k < (Q >= 2 ? 2 : 1); k++) { const sd = chance(0.5) ? 1 : -1, tx = p.x + p.across[0] * sd * rr(3, 5) + p.across[1] * rr(-6, 6), ty = p.y + p.across[1] * sd * rr(3, 5) - p.across[0] * rr(-6, 6);
    catenary([p.x, p.y, 7.0], [tx, ty, rr(4.5, 6)], 0.3, 8); }

  // ===== 光の焼き込み（頂点ごと）：近くの灯りが壁や小物を照らす。本物のライトは置かない =====
  const grid = new Map(), GC = 16, gk = (x, y) => Math.floor(x / GC) + "," + Math.floor(y / GC);
  LS.forEach(s => { const k = gk(s.x, s.y); if (!grid.has(k)) grid.set(k, []); grid.get(k).push(s); });
  function bake(gb, amt) {
    const n = gb.count, out = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const x = gb.p[i * 3], h = gb.p[i * 3 + 1], y = -gb.p[i * 3 + 2], nx = gb.n[i * 3], nh = gb.n[i * 3 + 1], ny = -gb.n[i * 3 + 2];
      let r = 0, g = 0, b = 0; const gx = Math.floor(x / GC), gy = Math.floor(y / GC);
      for (let a = gx - 1; a <= gx + 1; a++) for (let c = gy - 1; c <= gy + 1; c++) { const arr = grid.get(a + "," + c); if (!arr) continue;
        for (const s of arr) { const dx = s.x - x, dy = s.y - y, dh = s.h - h, d2 = dx * dx + dy * dy + dh * dh; if (d2 > s.r * s.r) continue; const d = Math.sqrt(d2) || 1e-3;
          const ndl = Math.max(0, (dx * nx + dy * ny + dh * nh) / d) * 0.85 + 0.15, f = (1 - d / s.r), at = s.i * f * f / (1 + d2 * 0.04) * ndl;
          r += s.c[0] * at; g += s.c[1] * at; b += s.c[2] * at; } }
      out[i * 3] = Math.min(1.6, r * amt); out[i * 3 + 1] = Math.min(1.6, g * amt); out[i * 3 + 2] = Math.min(1.6, b * amt);
    }
    return out;
  }
  const t0 = performance.now(), bkB = bake(B, 0.85), bkP = bake(P, 0.9); console.log("fict bake", Math.round(performance.now() - t0) + "ms", B.count + P.count, "verts", LS.length, "lights");

  // ===== 材質とメッシュ =====
  // 建物：外壁の絵を区画ごとに選び（頂点の fxa.x）、窓ごとに明かりを点ける（fxa.y＝建物の番号、fxa.z＝点く割合、fxa.w＝白っぽい明かり）
  const patch = (mat, opt) => { mat.onBeforeCompile = sh => {
    sh.uniforms.emAtlas = {value: FA.em};
    sh.vertexShader = sh.vertexShader.replace("#include <common>", "#include <common>\nattribute vec4 fxa; attribute vec3 bake; varying vec4 vFx; varying vec3 vBake;")
      .replace("#include <uv_vertex>", "#include <uv_vertex>\nvFx = fxa; vBake = bake;");
    sh.fragmentShader = sh.fragmentShader.replace("#include <common>", "#include <common>\nuniform sampler2D emAtlas; varying vec4 vFx; varying vec3 vBake;\nfloat h21(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }");
    if (opt.atlas) sh.fragmentShader = sh.fragmentShader.replace("#include <map_fragment>", `
      float tId = floor(vFx.x + 0.5); vec2 tOrg = vec2(mod(tId, 4.0) * 0.25, 1.0 - (floor(tId / 4.0) + 1.0) * 0.25);
      vec2 fu = fract(vUv); vec2 auv = tOrg + 0.25 * (0.03125 + fu * 0.9375);
      #if FX_GL2
        vec2 gx = dFdx(vUv) * 0.234, gy = dFdy(vUv) * 0.234; vec4 texelColor = textureGrad(map, auv, gx, gy); vec3 emT = textureGrad(emAtlas, auv, gx, gy).rgb;
      #else
        vec4 texelColor = texture2D(map, auv); vec3 emT = texture2D(emAtlas, auv).rgb;
      #endif
      diffuseColor *= texelColor;`).replace("#include <emissivemap_fragment>", `
      float bidf = floor(vFx.y + 0.5); float on = step(h21(floor(vUv + 0.0001) + vec2(mod(bidf * 7.0, 97.0), mod(bidf * 13.0, 89.0))), vFx.z);   // 建物の番号は丸めてから小さな数にする（大きいまま sin に入れると画素ごとに揺れて、窓がざらついた）
      totalEmissiveRadiance += emT * on * mix(vec3(1.0, 0.76, 0.48), vec3(0.86, 0.93, 1.0), vFx.w) * (tId == 11.0 ? (vFx.z > 1.5 ? 1.4 : 0.55) : 1.15);   // 店のガラスは控えめに、コンビニ（点く割合 2）だけ明るく
      totalEmissiveRadiance += diffuseColor.rgb * vBake;`);
    else sh.fragmentShader = sh.fragmentShader.replace("#include <emissivemap_fragment>", "totalEmissiveRadiance += diffuseColor.rgb * vBake;");
  }; mat.defines = Object.assign(mat.defines || {}, {FX_GL2: GL2 ? 1 : 0}); return mat; };
  const bMat = patch(new T.MeshLambertMaterial({map: FA.map, vertexColors: true, side: T.DoubleSide}), {atlas: true});
  const pMat = patch(new T.MeshLambertMaterial({vertexColors: true, side: T.DoubleSide}), {});
  const gB = B.geo(); gB.setAttribute("bake", new T.Float32BufferAttribute(bkB, 3));
  const gP = P.geo(); gP.setAttribute("bake", new T.Float32BufferAttribute(bkP, 3));
  const group = new T.Group(); group.name = "fict";
  group.add(new T.Mesh(gB, bMat), new T.Mesh(gP, pMat));
  const glowMat = new T.MeshBasicMaterial({map: texOf(SA.cv), vertexColors: true, side: T.DoubleSide, alphaTest: 0.4});
  group.add(new T.Mesh(GL.geo(), glowMat));
  // 濡れた路面：雨上がりの空と街の灯りを映す環境マップ（小さな場面から一度だけ作る）
  const pm = new T.PMREMGenerator(ren), es = new T.Scene();
  es.add(new T.Mesh(new T.SphereGeometry(50, 32, 16), new T.ShaderMaterial({side: T.BackSide, depthWrite: false, vertexShader: "varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: "varying vec3 vP; void main(){ float y = normalize(vP).y; vec3 c = mix(vec3(0.10,0.09,0.11), vec3(0.015,0.02,0.04), smoothstep(-0.05, 0.5, y)); c += vec3(0.25,0.16,0.08) * exp(-abs(y - 0.03) * 18.0); gl_FragColor = linearToOutputTexel(vec4(c, 1.0)); }"})));
  for (let k = 0; k < 40; k++) { const a = R() * 6.283, d = 40, m = new T.Mesh(new T.SphereGeometry(rr(0.6, 2.2), 8, 6), new T.MeshBasicMaterial({color: new T.Color().setHSL(pick([0.08, 0.1, 0.6, 0.95, 0.12]), rr(0.3, 0.9), rr(0.5, 0.75))}));
    m.position.set(Math.cos(a) * d, rr(1, 14), Math.sin(a) * d); es.add(m); }
  const env = pm.fromScene(es, 0.015).texture; pm.dispose();
  const asphalt = new T.MeshStandardMaterial({map: AM.map, roughnessMap: AM.rough, roughness: 1.0, metalness: 0.0, envMap: env, envMapIntensity: 1.25, color: 0x9a9aa0});
  AM.map.repeat.set(420 / 9, 420 / 9); AM.rough.repeat.set(420 / 41, 420 / 41);
  const ground = new T.Mesh(new T.PlaneGeometry(420, 420), asphalt); ground.rotation.x = -Math.PI / 2; ground.position.y = 0.002; group.add(ground);
  const pv = pavingTex(), swMat = new T.MeshStandardMaterial({map: pv, roughness: 0.42, metalness: 0, envMap: env, envMapIntensity: 0.7, vertexColors: true, color: 0xb0b0b0, side: T.DoubleSide});
  group.add(new T.Mesh(SW.geo(), swMat));
  const mkMat = new T.MeshStandardMaterial({map: markAtlas(), transparent: true, alphaTest: 0.35, roughness: 0.35, metalness: 0, envMap: env, envMapIntensity: 0.5, color: 0xa8a8a4, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2});
  group.add(new T.Mesh(MKB.geo(), mkMat));
  const wg = new T.BufferGeometry(); wg.setAttribute("position", new T.Float32BufferAttribute(WIRES.flatMap(p => t3(p[0], p[1], p[2])), 3));
  group.add(new T.LineSegments(wg, new T.LineBasicMaterial({color: 0x07080a})));

  // ===== 光だまり・映り込み・にじみ（インスタンスで1回ずつ描く） =====
  function instQuads(list, vs, fs, attrs) {
    const g = new T.InstancedBufferGeometry(); g.setAttribute("position", new T.Float32BufferAttribute([-1, 0, -1, 1, 0, -1, 1, 0, 1, -1, 0, -1, 1, 0, 1, -1, 0, 1], 3));
    for (const [nm, n, f] of attrs) g.setAttribute(nm, new T.InstancedBufferAttribute(new Float32Array(list.flatMap(f)), n));
    g.instanceCount = list.length;
    const m = new T.Mesh(g, new T.ShaderMaterial({vertexShader: vs, fragmentShader: fs, transparent: true, depthWrite: false, blending: T.AdditiveBlending, uniforms: {fogFar: {value: 175}}}));
    m.frustumCulled = false; return m;
  }
  const pools = LS.filter(s => s.pool), streaks = LS.filter(s => s.streak), halos = LS.filter(s => s.halo);
  group.add(instQuads(pools, `attribute vec4 iP; attribute vec3 iC; varying vec2 vQ; varying vec3 vC; varying float vF;
    void main(){ vQ = position.xz; vC = iC; vec3 w = vec3(iP.x + position.x * iP.w, iP.z, -iP.y + position.z * iP.w); vec4 mv = viewMatrix * vec4(w, 1.0); vF = 1.0 - smoothstep(60.0, 175.0, -mv.z); gl_Position = projectionMatrix * mv; }`,
    `varying vec2 vQ; varying vec3 vC; varying float vF; void main(){ float r = length(vQ); float a = pow(max(0.0, 1.0 - r), 2.2); gl_FragColor = vec4(vC * a * vF, 1.0); }`,
    [["iP", 4, s => [s.x, s.y, gnd(s.x, s.y) + 0.02, s.pool.r]], ["iC", 3, s => s.c.map(v => v * s.pool.i)]]));
  group.add(instQuads(streaks, `attribute vec4 iP; attribute vec4 iS; attribute vec3 iC; varying vec2 vQ; varying vec3 vC; varying float vF; varying vec2 vW;
    void main(){ vec3 base = vec3(iP.x, iP.z, -iP.y); vec2 toC = cameraPosition.xz - base.xz; float dc = length(toC); toC /= max(dc, 0.001); vec2 nrm = vec2(-toC.y, toC.x);
      float len = min(dc * 0.85, iP.w * 2.6 + 3.0); float t = position.z * 0.5 + 0.5; vec2 xz = base.xz + toC * mix(-0.6, len, t) + nrm * position.x * iS.x * (0.6 + t * 0.6);
      vQ = vec2(position.x, t); vC = iC * iS.y; vW = xz; vec4 mv = viewMatrix * vec4(xz.x, base.y, xz.y, 1.0); vF = 1.0 - smoothstep(50.0, 160.0, -mv.z); gl_Position = projectionMatrix * mv; }`,
    `varying vec2 vQ; varying vec3 vC; varying float vF; varying vec2 vW;
    float hs(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
    float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(hs(i), hs(i + vec2(1, 0)), f.x), mix(hs(i + vec2(0, 1)), hs(i + vec2(1, 1)), f.x), f.y); }
    void main(){ float a = exp(-vQ.x * vQ.x * 3.5) * pow(1.0 - vQ.y, 1.6) * smoothstep(0.0, 0.08, vQ.y + 0.02);
      float wet = 0.35 + 0.65 * smoothstep(0.35, 0.7, vn(vW * 0.18)); float rip = 0.75 + 0.25 * sin(vW.x * 9.0 + vW.y * 7.0) * vn(vW * 2.0);
      gl_FragColor = vec4(vC * a * wet * rip * vF, 1.0); }`,
    [["iP", 4, s => [s.x, s.y, gnd(s.x, s.y) + 0.025, s.h]], ["iS", 4, s => [s.streak.w, s.streak.i * s.i, 0, 0]], ["iC", 3, s => s.c]]));
  const haloK = ctx.bloom ? 0.55 : 1.0;
  group.add(instQuads(halos, `attribute vec4 iP; attribute vec3 iC; varying vec2 vQ; varying vec3 vC; varying float vF;
    void main(){ vQ = position.xz; vC = iC; vec4 mv = viewMatrix * vec4(iP.x, iP.z, -iP.y, 1.0); mv.xy += position.xz * iP.w; vF = 1.0 - smoothstep(70.0, 185.0, -mv.z); gl_Position = projectionMatrix * mv; }`,
    `varying vec2 vQ; varying vec3 vC; varying float vF; void main(){ float r = length(vQ); float a = pow(max(0.0, 1.0 - r), 2.6); gl_FragColor = vec4(vC * a * vF, 1.0); }`,
    [["iP", 4, s => [s.x, s.y, s.h, s.halo.s]], ["iC", 3, s => s.c.map(v => v * s.halo.i * haloK)]]));
  scene.add(group);

  // ===== 発光のにじみ（ブルーム）：PC だけ。明るい所だけ取り出して、ぼかして足す =====
  let bloom = null;
  if (ctx.bloom) bloom = makeBloom(ren, scene, cam);
  const views = {   // 見比べ用の3つの視点（ゲームの座標・度）
    cross: {x: -9.6, y: -15, yaw: 58, pitch: 5, h: 1.6}, machiya: {x: 36, y: 71.2, yaw: 2, pitch: 3, h: 1.6}, alley: {x: 119.6, y: 14.5, yaw: 122, pitch: 6, h: 1.6}};
  return {group, views, lights: LS.length, lots: LOTS.length, atlas: FA,
    render() { if (bloom) bloom.render(); else ren.render(scene, cam); },
    resize() { if (bloom) bloom.resize(); },
    calls: () => bloom ? bloom.calls : ren.info.render.calls};
}

function makeBloom(ren, scene, cam) {
  const sz = new T.Vector2(); ren.getDrawingBufferSize(sz);
  const pars = {minFilter: T.LinearFilter, magFilter: T.LinearFilter, format: T.RGBAFormat};
  const rtS = ren.capabilities.isWebGL2 ? new T.WebGLMultisampleRenderTarget(sz.x, sz.y, Object.assign({samples: 4}, pars)) : new T.WebGLRenderTarget(sz.x, sz.y, pars);
  const lv = [2, 4, 8].map(d => [new T.WebGLRenderTarget(1, 1, pars), new T.WebGLRenderTarget(1, 1, pars), d]);
  const quad = new T.Mesh(new T.PlaneGeometry(2, 2)), qs = new T.Scene(), qc = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1); qs.add(quad);
  const vs = "varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }";
  const bright = new T.ShaderMaterial({uniforms: {t: {value: null}}, vertexShader: vs, fragmentShader: "uniform sampler2D t; varying vec2 vUv; void main(){ vec3 c = texture2D(t, vUv).rgb; float l = max(c.r, max(c.g, c.b)); gl_FragColor = vec4(c * smoothstep(0.62, 0.95, l), 1.0); }"});
  const blur = new T.ShaderMaterial({uniforms: {t: {value: null}, d: {value: new T.Vector2()}}, vertexShader: vs, fragmentShader: `uniform sampler2D t; uniform vec2 d; varying vec2 vUv;
    void main(){ vec3 c = texture2D(t, vUv).rgb * 0.227; c += (texture2D(t, vUv + d * 1.38).rgb + texture2D(t, vUv - d * 1.38).rgb) * 0.316; c += (texture2D(t, vUv + d * 3.23).rgb + texture2D(t, vUv - d * 3.23).rgb) * 0.07; gl_FragColor = vec4(c, 1.0); }`});
  const comp = new T.ShaderMaterial({uniforms: {s: {value: null}, b1: {value: null}, b2: {value: null}, b3: {value: null}}, vertexShader: vs, fragmentShader: `uniform sampler2D s, b1, b2, b3; varying vec2 vUv;
    void main(){ vec3 c = texture2D(s, vUv).rgb + texture2D(b1, vUv).rgb * 0.55 + texture2D(b2, vUv).rgb * 0.7 + texture2D(b3, vUv).rgb * 0.8; gl_FragColor = vec4(c, 1.0); }`});
  const pass = (mat, target) => { quad.material = mat; ren.setRenderTarget(target); ren.render(qs, qc); };
  const B = {calls: 0, resize() { ren.getDrawingBufferSize(sz); rtS.setSize(sz.x, sz.y); for (const [a, b, d] of lv) { a.setSize(Math.max(1, sz.x / d | 0), Math.max(1, sz.y / d | 0)); b.setSize(Math.max(1, sz.x / d | 0), Math.max(1, sz.y / d | 0)); } },
    render() {
      ren.setRenderTarget(rtS); ren.render(scene, cam); B.calls = ren.info.render.calls;
      let src = rtS.texture;
      for (let i = 0; i < lv.length; i++) { const [a, b, d] = lv[i];
        if (i === 0) { bright.uniforms.t.value = src; pass(bright, a); } else { blur.uniforms.t.value = lv[i - 1][0].texture; blur.uniforms.d.value.set(0, 0); pass(blur, a); }
        blur.uniforms.t.value = a.texture; blur.uniforms.d.value.set(1 / a.width, 0); pass(blur, b); blur.uniforms.t.value = b.texture; blur.uniforms.d.value.set(0, 1 / a.height); pass(blur, a); }
      comp.uniforms.s.value = rtS.texture; comp.uniforms.b1.value = lv[0][0].texture; comp.uniforms.b2.value = lv[1][0].texture; comp.uniforms.b3.value = lv[2][0].texture; pass(comp, null);
    }};
  B.resize(); return B;
}

window.FICT_CITY = {data, build};
})();
