// ===== v5：街並みのリアル化（実在の建物・町家・ビル・路面・電柱・袖看板）と、写実寄りの昔話の鬼 =====
// テクスチャはすべてページ内で描く（外部の画像は読み込めないため）
function canvasTex(w, h, draw, repeat) {
  const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c); if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; }
  t.anisotropy = 4; return t;
}
const rnd = (a, b) => a + Math.random() * (b - a);
// ビルの外壁：1タイル＝横4窓×縦4階（12m×13.6m）。点灯している窓だけ光らせる別マスクも作る
function facadeTex() {
  const lit = [];
  for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) lit.push(Math.random() < 0.4);
  const draw = (mask) => (g, W, H) => {
    g.fillStyle = mask ? "#000" : "#b9b4aa"; g.fillRect(0, 0, W, H);
    if (!mask) { for (let i = 0; i < 900; i++) { g.fillStyle = `rgba(0,0,0,${Math.random() * 0.06})`; g.fillRect(Math.random() * W, Math.random() * H, 2, 2); }
      g.fillStyle = "#a39e94"; for (let r = 0; r < 4; r++) g.fillRect(0, r * 64 + 56, W, 8); }
    for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) {
      const on = lit[r * 4 + k], x = 8 + k * 64, y = 10 + r * 64;
      if (mask) { if (on) { g.fillStyle = Math.random() < 0.5 ? "#ffd58a" : "#fff0c8"; g.fillRect(x, y, 48, 40); } continue; }
      g.fillStyle = on ? "#ffe2a0" : "#2c3445"; g.fillRect(x, y, 48, 40);
      g.fillStyle = "rgba(255,255,255,.08)"; g.fillRect(x, y, 48, 6); g.fillStyle = "#5e5a52"; g.fillRect(x + 23, y, 2, 40);
    }
  };
  return {map: canvasTex(256, 256, draw(false), true), glow: canvasTex(256, 256, draw(true), true)};
}
// 町家の表（1タイル＝間口3m、高さは建物全体）：1階は格子、2階は虫籠窓、上に庇
function machiyaTex() {
  return canvasTex(128, 256, (g, W, H) => {
    g.fillStyle = "#3b2a1d"; g.fillRect(0, 0, W, H);
    g.fillStyle = "#d9d2c2"; g.fillRect(0, 20, W, 86);                          // 2階の漆喰
    g.fillStyle = "#2a1d13"; for (let x = 18; x < W - 10; x += 12) g.fillRect(x, 40, 6, 46);   // 虫籠窓
    g.fillStyle = "#4a4a4a"; g.fillRect(0, 106, W, 14);                        // 一階の庇（瓦）
    g.fillStyle = "#6b4a2e"; g.fillRect(0, 120, W, 136);                       // 1階の格子
    g.fillStyle = "#2f2016"; for (let x = 2; x < W; x += 7) g.fillRect(x, 124, 3, 130);
    if (Math.random() < 0.5) { g.fillStyle = "rgba(255,190,110,.55)"; g.fillRect(14, 150, 40, 90); }   // 奥の灯り
  }, true);
}
const plasterTex = () => canvasTex(64, 64, (g, W, H) => { g.fillStyle = "#cfc8b8"; g.fillRect(0, 0, W, H); for (let i = 0; i < 300; i++) { g.fillStyle = `rgba(80,60,40,${Math.random() * 0.08})`; g.fillRect(Math.random() * W, Math.random() * H, 2, 2); } }, true);
const roofTex = () => canvasTex(64, 64, (g, W, H) => { g.fillStyle = "#3c3f44"; g.fillRect(0, 0, W, H); g.fillStyle = "#2a2c30"; for (let x = 0; x < W; x += 8) g.fillRect(x, 0, 3, H); g.fillStyle = "#4a4e54"; for (let y = 0; y < H; y += 16) g.fillRect(0, y, W, 2); }, true);
const shopTex = () => canvasTex(256, 64, (g, W, H) => {
  for (let k = 0; k < 4; k++) { const x = k * 64, kind = Math.random();
    if (kind < 0.25) { g.fillStyle = "#6e7480"; g.fillRect(x, 0, 64, H); g.fillStyle = "#5a606b"; for (let y = 4; y < H; y += 5) g.fillRect(x, y, 64, 2); }   // シャッター
    else { const c = ["#ffe6b0", "#fff6e0", "#cfe8ff", "#ffd0c0"][(Math.random() * 4) | 0]; g.fillStyle = c; g.fillRect(x, 0, 64, H); g.fillStyle = "rgba(0,0,0,.25)"; g.fillRect(x + 30, 6, 4, H - 6); g.fillStyle = ["#b3261e", "#1d4e89", "#2d6a3e", "#222"][(Math.random() * 4) | 0]; g.fillRect(x, 0, 64, 12); } }
}, true);
const asphaltTex = () => canvasTex(256, 256, (g, W, H) => { g.fillStyle = "#3a3d44"; g.fillRect(0, 0, W, H); for (let i = 0; i < 5000; i++) { const v = (Math.random() * 40) | 0; g.fillStyle = `rgba(${90 + v},${92 + v},${98 + v},${Math.random() * 0.25})`; g.fillRect(Math.random() * W, Math.random() * H, 1.5, 1.5); } g.strokeStyle = "rgba(20,20,24,.5)"; g.lineWidth = 1; for (let i = 0; i < 6; i++) { g.beginPath(); let x = Math.random() * W, y = Math.random() * H; g.moveTo(x, y); for (let k = 0; k < 6; k++) { x += rnd(-20, 20); y += rnd(-20, 20); g.lineTo(x, y); } g.stroke(); } }, true);
const pavingTex = () => canvasTex(128, 128, (g, W, H) => { g.fillStyle = "#77736b"; g.fillRect(0, 0, W, H); g.strokeStyle = "#5f5b54"; g.lineWidth = 2; for (let x = 0; x <= W; x += 32) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke(); } for (let y = 0; y <= H; y += 32) { g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke(); } }, true);
const stripeTex = () => canvasTex(64, 64, (g, W, H) => { g.clearRect(0, 0, W, H); g.fillStyle = "rgba(235,235,230,.92)"; for (let x = 0; x < W; x += 16) g.fillRect(x, 0, 9, H); });
const dashTex = () => canvasTex(16, 64, (g, W, H) => { g.clearRect(0, 0, W, H); g.fillStyle = "rgba(240,240,235,.9)"; g.fillRect(0, 0, W, 34); }, true);

// 頂点バッファに四角形・三角形を積むための小さな道具
function Buf() { this.p = []; this.n = []; this.u = []; }
Buf.prototype.tri = function (a, b, c, na, ua, ub, uc) { this.p.push(...a, ...b, ...c); for (let i = 0; i < 3; i++) this.n.push(...na); this.u.push(...ua, ...ub, ...uc); };
Buf.prototype.mesh = function (mat) {
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(this.p, 3));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(this.n, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(this.u, 2));
  return new THREE.Mesh(g, mat);
};
// 壁：地面上の2点 A,B（x,y）と外向きの法線 N。外から見て反時計回りになるよう並べる
function wall(buf, A, B, N, h0, h1, uS, vS, vFit) {
  const R = [N[1], -N[0]];                               // 外から見た右方向（x,y 平面）
  if ((B[0] - A[0]) * R[0] + (B[1] - A[1]) * R[1] < 0) [A, B] = [B, A];
  const len = Math.hypot(B[0] - A[0], B[1] - A[1]), n3 = [N[0], 0, -N[1]];
  const v0 = vFit ? 0 : h0 / vS, v1 = vFit ? 1 : h1 / vS, u1 = len / uS;
  const BL = [A[0], h0, -A[1]], BR = [B[0], h0, -B[1]], TR = [B[0], h1, -B[1]], TL = [A[0], h1, -A[1]];
  buf.tri(BL, BR, TR, n3, [0, v0], [u1, v0], [u1, v1]); buf.tri(BL, TR, TL, n3, [0, v0], [u1, v1], [0, v1]);
}
function flatTop(buf, pts, h) {
  const tris = THREE.ShapeUtils.triangulateShape(pts.map(p => new THREE.Vector2(p[0], p[1])), []);
  for (const [a, b, c] of tris) { const P = i => [pts[i][0], h, -pts[i][1]], U = i => [pts[i][0] / 8, pts[i][1] / 8]; buf.tri(P(a), P(c), P(b), [0, 1, 0], U(a), U(c), U(b)); }
}

function buildCity() {
  const F = facadeTex(), mats = {
    conc: new THREE.MeshLambertMaterial({map: F.map, emissive: 0xffffff, emissiveMap: F.glow, emissiveIntensity: 0.9}),
    mach: new THREE.MeshLambertMaterial({map: machiyaTex(), emissive: 0x150c04}),
    plas: new THREE.MeshLambertMaterial({map: plasterTex()}),
    roof: new THREE.MeshLambertMaterial({map: roofTex(), side: THREE.DoubleSide}),
    top: new THREE.MeshLambertMaterial({color: 0x55585e, side: THREE.DoubleSide}),
    shop: new THREE.MeshLambertMaterial({map: shopTex(), emissive: 0xffffff, emissiveMap: null, emissiveIntensity: 0.0}),
    temple: new THREE.MeshLambertMaterial({color: 0x5a3b26}),
  };
  mats.shop.emissiveMap = mats.shop.map; mats.shop.emissiveIntensity = 0.75;
  const B = {conc: new Buf(), mach: new Buf(), plas: new Buf(), roof: new Buf(), top: new Buf(), shop: new Buf(), temple: new Buf()};
  // 実在の建物（OSM の形）
  for (const [H, kind, , poly] of D.real) {
    let area = 0; for (let i = 0; i < poly.length; i++) { const [x1, y1] = poly[i], [x2, y2] = poly[(i + 1) % poly.length]; area += x1 * y2 - x2 * y1; }
    const s = area > 0 ? 1 : -1, buf = kind === "j" ? B.temple : B.conc, h = kind === "j" ? Math.min(H, 9) : H;
    for (let i = 0; i < poly.length; i++) { const A = poly[i], C = poly[(i + 1) % poly.length], dx = C[0] - A[0], dy = C[1] - A[1], l = Math.hypot(dx, dy) || 1;
      wall(buf, A, C, [s * dy / l, -s * dx / l], 0, h, 3, 3.4, false); }
    try { flatTop(kind === "j" ? B.roof : B.top, poly, h); } catch (_) {}
  }
  // 埋める建物（町家・ビル・商店）
  for (const [x, y, w, d, ht, ang, kind, side] of D.blds) {
    const c = Math.cos(ang), s = Math.sin(ang), U = [c, s], Nn = [-s, c], P = (a, b) => [x + U[0] * a + Nn[0] * b, y + U[1] * a + Nn[1] * b];
    const c1 = P(-w / 2, -d / 2), c2 = P(w / 2, -d / 2), c3 = P(w / 2, d / 2), c4 = P(-w / 2, d / 2);
    const front = [-side * Nn[0], -side * Nn[1]], back = [side * Nn[0], side * Nn[1]];
    const fA = side > 0 ? c1 : c4, fB = side > 0 ? c2 : c3, bA = side > 0 ? c4 : c1, bB = side > 0 ? c3 : c2;
    if (kind === "m") {
      wall(B.mach, fA, fB, front, 0, ht, 3, 1, true);
      wall(B.plas, bA, bB, back, 0, ht, 4, 4, false); wall(B.plas, c2, c3, U, 0, ht, 4, 4, false); wall(B.plas, c4, c1, [-U[0], -U[1]], 0, ht, 4, 4, false);
      // 平入りの切妻屋根（棟は道に平行）。軒を少し出す
      const o = 0.6, r = ht + 2.0, L = (a, b, z) => { const p = P(a, b); return [p[0], z, -p[1]]; };
      const eF = L(-w / 2, -side * (d / 2 + o), ht - 0.2), eF2 = L(w / 2, -side * (d / 2 + o), ht - 0.2), rA = L(-w / 2, 0, r), rB = L(w / 2, 0, r);
      const eB = L(-w / 2, side * (d / 2 + o), ht - 0.2), eB2 = L(w / 2, side * (d / 2 + o), ht - 0.2);
      const nf = [front[0] * 0.6, 0.8, -front[1] * 0.6], nb = [back[0] * 0.6, 0.8, -back[1] * 0.6], uw = w / 2;
      B.roof.tri(eF, eF2, rB, nf, [0, 0], [uw, 0], [uw, 1]); B.roof.tri(eF, rB, rA, nf, [0, 0], [uw, 1], [0, 1]);
      B.roof.tri(eB2, eB, rA, nb, [0, 0], [uw, 0], [uw, 1]); B.roof.tri(eB2, rA, rB, nb, [0, 0], [uw, 1], [0, 1]);
      const g1 = L(-w / 2, -d / 2, ht), g2 = L(-w / 2, d / 2, ht), g3 = L(w / 2, -d / 2, ht), g4 = L(w / 2, d / 2, ht);
      B.plas.tri(g1, g2, rA, [-U[0], 0, U[1]], [0, 0], [1, 0], [0.5, 0.5]); B.plas.tri(g4, g3, rB, [U[0], 0, -U[1]], [0, 0], [1, 0], [0.5, 0.5]);
    } else {
      const shopH = 3.6;
      wall(B.shop, fA, fB, front, 0, shopH, 4 * 3, 3.6, true);
      wall(B.conc, fA, fB, front, shopH, ht, 3, 3.4, false);
      wall(B.conc, bA, bB, back, 0, ht, 3, 3.4, false); wall(B.conc, c2, c3, U, 0, ht, 3, 3.4, false); wall(B.conc, c4, c1, [-U[0], -U[1]], 0, ht, 3, 3.4, false);
      flatTop(B.top, [c1, c2, c3, c4], ht);
    }
  }
  const g = new THREE.Group();
  for (const k in B) if (B[k].p.length) g.add(B[k].mesh(mats[k]));
  return g;
}

function buildStreets(scene) {
  // 路面：車道はアスファルト、歩道（footway）は石畳。uv は世界座標（m）から
  const road = new Buf(), walk = new Buf();
  D.edges.forEach(([a, b, nm, h]) => {
    const [x1, y1] = pos[a], [x2, y2] = pos[b]; const L = Math.hypot(x2 - x1, y2 - y1) || 1;
    const ux = (x2 - x1) / L, uy = (y2 - y1) / L, hw = h === 1 ? 1.6 : h + 0.8, nx = -uy * hw, ny = ux * hw;
    const ax = x1 - ux * hw, ay = y1 - uy * hw, bx = x2 + ux * hw, by = y2 + uy * hw, yy = h === 1 ? 0.03 : 0.02;
    const q = [[ax + nx, ay + ny], [ax - nx, ay - ny], [bx - nx, by - ny], [bx + nx, by + ny]], V = k => [q[k][0], yy, -q[k][1]], Uv = k => [q[k][0] / 8, q[k][1] / 8];
    const buf = h === 1 ? walk : road;
    buf.tri(V(0), V(2), V(1), [0, 1, 0], Uv(0), Uv(2), Uv(1)); buf.tri(V(0), V(3), V(2), [0, 1, 0], Uv(0), Uv(3), Uv(2));
  });
  scene.add(road.mesh(new THREE.MeshLambertMaterial({map: asphaltTex(), side: THREE.DoubleSide})));
  scene.add(walk.mesh(new THREE.MeshLambertMaterial({map: pavingTex(), side: THREE.DoubleSide})));
  // 大通りの白線：中央の破線と、両端の実線
  const dash = new Buf(), edge = new Buf();
  D.edges.forEach(([a, b, nm, h]) => {
    if (h < 6) return;
    const [x1, y1] = pos[a], [x2, y2] = pos[b]; const L = Math.hypot(x2 - x1, y2 - y1) || 1; if (L < 6) return;
    const ux = (x2 - x1) / L, uy = (y2 - y1) / L, nx = -uy, ny = ux;
    const strip = (buf, off, wd, vrep) => { const p = t => [x1 + ux * t + nx * off, y1 + uy * t + ny * off];
      const A = p(3), Bp = p(L - 3), Q = [[A[0] + nx * wd, A[1] + ny * wd], [A[0] - nx * wd, A[1] - ny * wd], [Bp[0] - nx * wd, Bp[1] - ny * wd], [Bp[0] + nx * wd, Bp[1] + ny * wd]];
      const V = k => [Q[k][0], 0.045, -Q[k][1]], ev = (L - 6) / vrep;
      buf.tri(V(0), V(2), V(1), [0, 1, 0], [0, 0], [1, ev], [1, 0]); buf.tri(V(0), V(3), V(2), [0, 1, 0], [0, 0], [0, ev], [1, ev]); };
    strip(dash, 0, 0.08, 6); strip(edge, h - 0.4, 0.08, 1); strip(edge, -(h - 0.4), 0.08, 1);
  });
  scene.add(dash.mesh(new THREE.MeshBasicMaterial({map: dashTex(), transparent: true, depthWrite: false})));
  scene.add(edge.mesh(new THREE.MeshBasicMaterial({color: 0xe8e8e2})));
  // 横断歩道
  const cw = new Buf();
  for (const [x, y, ang, h] of D.cross) {
    const ux = Math.cos(ang), uy = Math.sin(ang), nx = -uy, ny = ux, hw = h, dd = 2.2;
    const Q = [[x - ux * dd + nx * hw, y - uy * dd + ny * hw], [x - ux * dd - nx * hw, y - uy * dd - ny * hw], [x + ux * dd - nx * hw, y + uy * dd - ny * hw], [x + ux * dd + nx * hw, y + uy * dd + ny * hw]];
    const V = k => [Q[k][0], 0.05, -Q[k][1]], r = hw * 2 / 1.6;
    cw.tri(V(0), V(2), V(1), [0, 1, 0], [r, 0], [0, 1], [0, 0]); cw.tri(V(0), V(3), V(2), [0, 1, 0], [r, 0], [r, 1], [0, 1]);
  }
  const st = stripeTex(); st.wrapS = THREE.RepeatWrapping;
  scene.add(cw.mesh(new THREE.MeshBasicMaterial({map: st, transparent: true, depthWrite: false})));
  // 電柱と電線（細い道）
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler();
  const pole = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.13, 0.17, 10, 6), new THREE.MeshLambertMaterial({color: 0x8a867c}), D.poles.length);
  const arm = new THREE.InstancedMesh(new THREE.BoxGeometry(1.6, 0.12, 0.12), new THREE.MeshLambertMaterial({color: 0x55524c}), D.poles.length);
  D.poles.forEach(([x, y, a], i) => { m.makeTranslation(x, 5, -y); pole.setMatrixAt(i, m); e.set(0, a + Math.PI / 2, 0); q.setFromEuler(e); m.compose(new THREE.Vector3(x, 9.2, -y), q, new THREE.Vector3(1, 1, 1)); arm.setMatrixAt(i, m); });
  scene.add(pole, arm);
  const wv = [];
  for (const [i, j] of D.wires) { const [x1, y1] = D.poles[i], [x2, y2] = D.poles[j];
    for (const [hh, off] of [[9.1, 0.6], [9.1, -0.6], [8.4, 0]]) { const a = D.poles[i][2] + Math.PI / 2, ox = Math.cos(a) * off, oy = Math.sin(a) * off, mx = (x1 + x2) / 2 + ox, my = (y1 + y2) / 2 + oy;
      wv.push(x1 + ox, hh, -(y1 + oy), mx, hh - 0.5, -my, mx, hh - 0.5, -my, x2 + ox, hh, -(y2 + oy)); } }
  const wg = new THREE.BufferGeometry(); wg.setAttribute("position", new THREE.Float32BufferAttribute(wv, 3));
  scene.add(new THREE.LineSegments(wg, new THREE.LineBasicMaterial({color: 0x15161a})));
  // 街灯（大通り）：柱＋灯り
  const lamps = []; D.edges.forEach(([a, b, nm, h]) => { if (h < 6) return; const L = dist(pos[a], pos[b]); for (let s = 0; s < L; s += 26) { const f = s / L, ux = (pos[b][0] - pos[a][0]) / (L || 1), uy = (pos[b][1] - pos[a][1]) / (L || 1); lamps.push([pos[a][0] + (pos[b][0] - pos[a][0]) * f - uy * (h + 0.3), pos[a][1] + (pos[b][1] - pos[a][1]) * f + ux * (h + 0.3)]); } });
  const lp = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.08, 0.1, 6, 6), new THREE.MeshLambertMaterial({color: 0x3c3f45}), lamps.length);
  const lb = new THREE.InstancedMesh(new THREE.SphereGeometry(0.32, 10, 8), new THREE.MeshBasicMaterial({color: 0xfff1c8}), lamps.length);
  lamps.forEach(([x, y], i) => { m.makeTranslation(x, 3, -y); lp.setMatrixAt(i, m); m.makeTranslation(x, 6.1, -y); lb.setMatrixAt(i, m); });
  scene.add(lp, lb);
  // 光だまり（地面の柔らかい光）
  const pool = canvasTex(64, 64, (g) => { const gr = g.createRadialGradient(32, 32, 0, 32, 32, 32); gr.addColorStop(0, "rgba(255,225,160,.5)"); gr.addColorStop(1, "rgba(255,225,160,0)"); g.fillStyle = gr; g.fillRect(0, 0, 64, 64); });
  const pm = new THREE.InstancedMesh(new THREE.PlaneGeometry(9, 9), new THREE.MeshBasicMaterial({map: pool, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending}), lamps.length);
  e.set(-Math.PI / 2, 0, 0); q.setFromEuler(e); lamps.forEach(([x, y], i) => { m.compose(new THREE.Vector3(x, 0.06, -y), q, new THREE.Vector3(1, 1, 1)); pm.setMatrixAt(i, m); }); scene.add(pm);
}

// 袖看板（大通り沿いの実在の店名を縦書きで）。ゴールの答えになるものは start() で隠す
let kanbans = [];
function buildKanban(scene) {
  const pal = [["#b3261e", "#fff"], ["#1d3e6e", "#fff"], ["#f2efe6", "#1a1a1a"], ["#1b5e3a", "#fff"], ["#f6c443", "#1a1a1a"], ["#111", "#ffd23a"]];
  for (const [x, y, ang, text] of D.kanban) {
    const [bg, fg] = pal[(Math.random() * pal.length) | 0], chars = [...text].slice(0, 7);
    const tex = canvasTex(64, 256, (g, W, H) => { g.fillStyle = bg; g.fillRect(0, 0, W, H); g.strokeStyle = fg; g.lineWidth = 3; g.strokeRect(4, 4, W - 8, H - 8);
      g.fillStyle = fg; g.textAlign = "center"; g.textBaseline = "middle"; const fs = Math.min(40, 230 / Math.max(1, chars.length)); g.font = `800 ${fs}px "M PLUS 1p", sans-serif`;
      chars.forEach((ch, i) => g.fillText(ch, W / 2, 14 + fs / 2 + i * fs * 1.02)); });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(0.9, 3.4), new THREE.MeshBasicMaterial({map: tex, side: THREE.DoubleSide, fog: true}));
    mesh.position.set(x, 6.2, -y); mesh.rotation.y = ang;       // 面が道の向きを向く（行き交う人から読める）
    scene.add(mesh); kanbans.push({mesh, text});
  }
}

function buildSky(scene) {
  const tex = canvasTex(8, 256, (g, W, H) => { const gr = g.createLinearGradient(0, 0, 0, H); gr.addColorStop(0, "#04060f"); gr.addColorStop(0.55, "#101a3a"); gr.addColorStop(0.8, "#2a2148"); gr.addColorStop(1, "#3a2a40"); g.fillStyle = gr; g.fillRect(0, 0, W, H);
    g.fillStyle = "#fff"; for (let i = 0; i < 40; i++) g.fillRect(Math.random() * W, Math.random() * H * 0.5, 1, 1); });
  const sky = new THREE.Mesh(new THREE.SphereGeometry(380, 24, 16), new THREE.MeshBasicMaterial({map: tex, side: THREE.BackSide, fog: false, depthWrite: false}));
  scene.add(sky);
  const moon = new THREE.Sprite(new THREE.SpriteMaterial({map: canvasTex(64, 64, (g) => { const gr = g.createRadialGradient(32, 32, 10, 32, 32, 32); gr.addColorStop(0, "#fffbe8"); gr.addColorStop(0.45, "rgba(255,248,220,.9)"); gr.addColorStop(1, "rgba(255,248,220,0)"); g.fillStyle = gr; g.fillRect(0, 0, 64, 64); }), fog: false, depthWrite: false}));
  moon.scale.set(40, 40, 1); moon.position.set(-200, 210, -120); scene.add(moon);
}

// ---- 鬼：写実寄りの昔話の鬼（赤い肌、角、牙、虎柄の腰布、金棒）。部品は共有して4体ぶん作る ----
let ONI_PARTS = null;
function oniParts() {
  if (ONI_PARTS) return ONI_PARTS;
  const skinT = canvasTex(64, 64, (g, W, H) => { g.fillStyle = "#9b2a1c"; g.fillRect(0, 0, W, H); for (let i = 0; i < 400; i++) { g.fillStyle = `rgba(${Math.random() < .5 ? "60,10,5" : "190,70,50"},${Math.random() * 0.15})`; g.fillRect(Math.random() * W, Math.random() * H, 2, 2); } }, true);
  const tiger = canvasTex(128, 64, (g, W, H) => { g.fillStyle = "#d9a12a"; g.fillRect(0, 0, W, H); g.fillStyle = "#1a1208"; for (let x = 4; x < W; x += 14) { g.beginPath(); g.moveTo(x, 0); g.quadraticCurveTo(x + 8, H / 2, x - 2, H); g.lineTo(x + 5, H); g.quadraticCurveTo(x + 13, H / 2, x + 5, 0); g.fill(); } }, true);
  const skin = new THREE.MeshLambertMaterial({map: skinT, emissive: 0x2a0500});
  ONI_PARTS = {
    skin, tiger: new THREE.MeshLambertMaterial({map: tiger, side: THREE.DoubleSide}),
    ivory: new THREE.MeshLambertMaterial({color: 0xf0e6cf}), hair: new THREE.MeshLambertMaterial({color: 0x15100c}),
    iron: new THREE.MeshLambertMaterial({color: 0x2b2d31}), eye: new THREE.MeshBasicMaterial({color: 0xffe14a}),
    // 胴：胸が厚く腰が締まった形を回転体で作り、前後に少しつぶす
    torso: new THREE.LatheGeometry([[0.01, 0], [0.30, 0.02], [0.33, 0.18], [0.31, 0.32], [0.38, 0.50], [0.44, 0.66], [0.42, 0.78], [0.25, 0.88], [0.12, 0.92]].map(([r, y]) => new THREE.Vector2(r, y)), 16),
    head: new THREE.SphereGeometry(0.24, 16, 12), jaw: new THREE.BoxGeometry(0.30, 0.13, 0.22), brow: new THREE.BoxGeometry(0.34, 0.06, 0.08),
    horn: new THREE.ConeGeometry(0.06, 0.38, 8), tusk: new THREE.ConeGeometry(0.025, 0.09, 6), eyeG: new THREE.SphereGeometry(0.035, 8, 6),
    upper: new THREE.CylinderGeometry(0.14, 0.11, 0.46, 10), lower: new THREE.CylinderGeometry(0.115, 0.09, 0.42, 10), fist: new THREE.SphereGeometry(0.11, 10, 8),
    thigh: new THREE.CylinderGeometry(0.18, 0.13, 0.56, 10), shin: new THREE.CylinderGeometry(0.125, 0.09, 0.52, 10), foot: new THREE.BoxGeometry(0.16, 0.08, 0.30),
    shoulder: new THREE.SphereGeometry(0.17, 10, 8), cloth: new THREE.CylinderGeometry(0.33, 0.38, 0.30, 16, 1, true), flap: new THREE.PlaneGeometry(0.30, 0.34),
    club: new THREE.CylinderGeometry(0.11, 0.06, 1.45, 10), stud: new THREE.ConeGeometry(0.03, 0.06, 5), spike: new THREE.ConeGeometry(0.07, 0.26, 6),
  };
  return ONI_PARTS;
}
function makeOni() {
  const P = oniParts(), M = (g, m) => new THREE.Mesh(g, m), root = new THREE.Group(), body = new THREE.Group();
  root.add(body); body.position.y = 1.12;                           // 腰の高さ
  const torso = new THREE.Group(); body.add(torso);
  const t = M(P.torso, P.skin); t.scale.set(1, 1, 0.72); torso.add(t);
  const cloth = M(P.cloth, P.tiger); cloth.position.y = 0.04; torso.add(cloth);
  const flap = M(P.flap, P.tiger); flap.position.set(0, -0.2, 0.3); torso.add(flap);
  // 頭
  const head = new THREE.Group(); head.position.y = 1.08; torso.add(head);
  const hd = M(P.head, P.skin); hd.scale.set(1, 1.08, 1); head.add(hd);
  const jaw = M(P.jaw, P.skin); jaw.position.set(0, -0.13, 0.08); head.add(jaw);
  const brow = M(P.brow, P.skin); brow.position.set(0, 0.07, 0.19); head.add(brow);
  for (const s of [-1, 1]) {
    const h1 = M(P.horn, P.ivory); h1.position.set(s * 0.12, 0.27, 0.02); h1.rotation.set(-0.25, 0, -s * 0.38); head.add(h1);
    const tk = M(P.tusk, P.ivory); tk.position.set(s * 0.09, -0.07, 0.2); head.add(tk);
    const ey = M(P.eyeG, P.eye); ey.position.set(s * 0.085, 0.03, 0.205); head.add(ey);
  }
  for (let i = 0; i < 9; i++) { const hr = M(P.horn, P.hair); const a = (i / 9) * Math.PI * 1.4 - Math.PI * 0.7; hr.position.set(Math.sin(a) * 0.17, 0.12, -Math.cos(a) * 0.17 - 0.04); hr.rotation.set(-Math.cos(a) * 1.1, 0, Math.sin(a) * 1.1); hr.scale.set(1.3, 0.9, 1.3); head.add(hr); }
  // 腕（肩→肘）。右手に金棒
  const arm = (s) => { const sh = new THREE.Group(); sh.position.set(s * 0.46, 0.80, 0); torso.add(sh);
    sh.add(M(P.shoulder, P.skin)); const up = M(P.upper, P.skin); up.position.y = -0.24; sh.add(up);
    const el = new THREE.Group(); el.position.y = -0.47; sh.add(el); const lo = M(P.lower, P.skin); lo.position.y = -0.21; el.add(lo);
    const fi = M(P.fist, P.skin); fi.position.y = -0.44; el.add(fi); return {sh, el, fi}; };
  const L = arm(-1), R = arm(1);
  const club = new THREE.Group(); club.position.y = -0.44; R.el.add(club);
  const cb = M(P.club, P.iron); cb.position.y = 0.55; club.add(cb);
  for (let i = 0; i < 14; i++) { const sp = M(P.stud, P.ivory); const a = i * 2.4, y = 0.5 + (i / 14) * 0.7, r = 0.06 + (i / 14) * 0.05; sp.position.set(Math.cos(a) * r, y, Math.sin(a) * r); sp.rotation.set(Math.sin(a) * 1.57, 0, -Math.cos(a) * 1.57); club.add(sp); }
  club.rotation.x = Math.PI * 0.55;
  // 脚（股→膝）
  const leg = (s) => { const hp = new THREE.Group(); hp.position.set(s * 0.17, 0.02, 0); body.add(hp);
    const th = M(P.thigh, P.skin); th.position.y = -0.28; hp.add(th);
    const kn = new THREE.Group(); kn.position.y = -0.56; hp.add(kn); const sn = M(P.shin, P.skin); sn.position.y = -0.26; kn.add(sn);
    const ft = M(P.foot, P.skin); ft.position.set(0, -0.54, 0.06); kn.add(ft); return {hp, kn}; };
  const LL = leg(-1), RL = leg(1);
  // 暗い路地でも見つけられるよう、ほのかな赤い気配だけ残す
  const c = document.createElement("canvas"); c.width = c.height = 64; const x = c.getContext("2d"), gr = x.createRadialGradient(32, 32, 2, 32, 32, 32);
  gr.addColorStop(0, "rgba(255,50,20,.45)"); gr.addColorStop(1, "rgba(255,0,0,0)"); x.fillStyle = gr; x.fillRect(0, 0, 64, 64);
  const halo = new THREE.Sprite(new THREE.SpriteMaterial({map: new THREE.CanvasTexture(c), depthWrite: false, transparent: true})); halo.scale.set(3.2, 3.2, 1); halo.position.y = 1.9; root.add(halo);
  const glow = new THREE.PointLight(0xff3a18, 1.4, 16); glow.position.set(0, 2.2, 0.6); root.add(glow);
  root.scale.setScalar(1.15);
  root.userData = {body, torso, head, L, R, LL, RL, club, phase: Math.random() * 6};
  return root;
}
// 走り・追跡・停止のアニメーション。speed は m/s、chase で金棒を振り上げる
function animateOni(m, dt, speed, chase, stopped) {
  const u = m.userData; if (!u.body) return;
  const cadence = stopped ? 0 : 1.2 + speed * 0.55; u.phase += dt * cadence * 2;
  const p = u.phase, amp = stopped ? 0 : Math.min(1, 0.35 + speed / 9);
  u.LL.hp.rotation.x = Math.sin(p) * 0.85 * amp; u.RL.hp.rotation.x = -Math.sin(p) * 0.85 * amp;
  u.LL.kn.rotation.x = Math.max(0, Math.sin(p + 1.6)) * 1.2 * amp; u.RL.kn.rotation.x = Math.max(0, -Math.sin(p + 1.6)) * 1.2 * amp;
  u.L.sh.rotation.x = -Math.sin(p) * 0.8 * amp; u.L.el.rotation.x = -0.6 - amp * 0.4;
  const raise = chase ? -2.3 + Math.sin(p * 0.5) * 0.35 : -Math.sin(-p) * 0.6 * amp;
  u.R.sh.rotation.x += (raise - u.R.sh.rotation.x) * Math.min(1, dt * 6); u.R.el.rotation.x = chase ? -0.4 : -0.5;
  u.torso.rotation.x = (chase ? 0.32 : 0.12) * amp; u.torso.rotation.y = Math.sin(p) * 0.12 * amp;
  u.body.position.y = 1.12 + Math.abs(Math.cos(p)) * 0.09 * amp - (chase ? 0.06 : 0);
  u.head.rotation.x = -u.torso.rotation.x * 0.7;
}
