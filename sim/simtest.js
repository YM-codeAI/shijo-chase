// 自動プレイでクリア率を測る（ブラウザでゲームの step() を早回しする）。v6.5 で使ったものを整理した版
// 使い方は CLAUDE.md の「自動プレイでクリア率を測る」を参照。要点：
//   1. ローカルで game/ を配信し（キャッシュを切ったサーバー）、http://127.0.0.1:8765/ を開く（__dev() は localhost / 127.0.0.1 だけ）
//   2. このファイルの中身を開発者ツールのコンソールに貼って実行する
//   3. await __simrun(["C10","C08","C02","C07","RND"], 400)   // コースごとに 400回。結果は {C10: {clear, caught, timeout, dash_s, err}, ...}
// プレイヤーの考え方は sim/simulate_v3.py と同じ（v6.2 から）：
//   - ゴールのおおよその位置を「思い込み」（ゴールから正規分布でずれた点）として持ち、交差点ごとに思い込みへ近い道を選ぶ（少し乱数、来た道と何度も通った道は避ける）
//   - 35秒で直線距離が出たら思い込みを半分ゴールへ寄せる。ゴールから 60m 以内ならゴールが見えたことにする
//   - 鬼に追われている、または 40m 以内にいるときは、鬼から離れる道を選び、体力があればダッシュする。アイテムは道の上にあれば拾う
// 注意：
//   - 画面を描かずに走らせるので速い（1回 15ミリ秒ほど）。千回単位なら __simrun で小分けにする（1回の呼び出しが長いと自動操作のツールが時間切れになる）
//   - AudioContext が止まったまま（自動操作のブラウザ）でも、v6.5 から音の部品は作らないので溜まらない
//   - 終わったらゲームは止まった状態（game = null）になる。画面はタイトルではなくコース選択のまま
(function () {
  const gauss = () => { let u = 0, v = 0; while (!u) u = Math.random(); while (!v) v = Math.random(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); };
  // ids：コースの ID（"RND" はランダム）、runs：回数、opt.extraDrain：ダッシュ中に余分に減らす体力（毎秒。v6.4 の 20/秒を再現するなら 20 - 40/3）
  // opt.tune：ONI_TUNE を一時的に変える（{firstRange: 80, firstSlow: true, grace: 4} など）、opt.trace：途中の状態を localStorage の "trace" に残す
  window.__simtest = function (ids, runs, opt) {
    opt = opt || {};
    const dv = __dev(), {pos, adj, step, start} = dv, res = {}, INP = {f: 1, s: 0, dash: false, turn: 0};
    dv.setInput(INP);
    const save = {...dv.ONI_TUNE}; Object.assign(dv.ONI_TUNE, opt.tune || {});
    try {
      for (const id of ids) {
        const r = {clear: 0, caught: 0, timeout: 0, dashT: 0, err: 0, stuck: 0};
        for (let k = 0; k < runs; k++) {
          start(id); const g = __dev().game, gx = g.c.gx, gy = g.c.gy;
          const sig = 60 + Math.random() * 160, a0 = Math.random() * 6.283, rr = Math.abs(gauss() * sig);
          const belief = [gx + rr * Math.cos(a0), gy + rr * Math.sin(a0)];
          const visited = new Map(); let prev = null, cur = g.c.start, tgt = null, hinted = false;
          const choose = (u, threat) => { let best = null, bs = Infinity;
            for (const e of adj[u]) { const v = e.to; let sc = Math.hypot(pos[v][0] - belief[0], pos[v][1] - belief[1]) + gauss() * 15 + (visited.get(v) || 0) * 30;
              if (v === prev) sc += 40; if (threat) sc += Math.max(0, 90 - Math.hypot(pos[v][0] - threat[0], pos[v][1] - threat[1])) * 2.5;
              if (sc < bs) { bs = sc; best = v; } }
            prev = u; visited.set(u, (visited.get(u) || 0) + 1); return best; };
          try {
            let it = 0;
            while (!g.done && g.t < 200) {
              if (++it > 7000) { r.stuck++; break; }   // 1/30秒 × 7000 ＝ 233秒。制限の 150秒を超えても終わらないのは異常
              if (!hinted && g.t >= 35) { hinted = true; belief[0] = gx + (belief[0] - gx) / 2; belief[1] = gy + (belief[1] - gy) / 2; }
              if (Math.hypot(g.x - gx, g.y - gy) < 60) { belief[0] = gx; belief[1] = gy; }
              let near = null, nd = Infinity; for (const o of g.onis) { const p = dv.where(o), d = Math.hypot(p[0] - g.x, p[1] - g.y); if (d < nd) { nd = d; near = {o, p}; } }
              const threatened = g.t > 6 && near && (near.o.mode === "chase" || nd < 40);
              if (tgt == null || Math.hypot(pos[tgt][0] - g.x, pos[tgt][1] - g.y) < 2.5) { if (tgt != null) cur = tgt; tgt = choose(cur, threatened ? near.p : null); }
              g.yaw = Math.atan2(pos[tgt][1] - g.y, pos[tgt][0] - g.x);
              g.dashOn = threatened && !g.stLock && g.st > 0; INP.dash = g.dashOn;
              if (opt.trace && it % 10 === 0) localStorage.setItem("trace", JSON.stringify({t: g.t, x: g.x, y: g.y, onis: g.onis.map(o => [o.a, o.b, o.prog, o.mode])}));
              step(1 / 30);
              if (g.dashing) { r.dashT += 1 / 30;
                if (opt.extraDrain && !g.fx.speed && !g.done) { g.st -= opt.extraDrain / 30; if (g.st <= 0) { g.st = 0; g.stLock = true; g.dashOn = false; } } }
            }
          } catch (e) { r.err++; r.lastErr = String(e); continue; }
          const kind = g.t >= 150 ? "timeout" : (Math.hypot(g.x - gx, g.y - gy) < 23 || Math.hypot(g.x - pos[g.c.gn][0], g.y - pos[g.c.gn][1]) < 16) ? "clear" : "caught";
          r[kind]++;
        }
        res[id] = {runs, clear: +(r.clear / runs).toFixed(3), caught: +(r.caught / runs).toFixed(3), timeout: +(r.timeout / runs).toFixed(3),
          dash_s: +(r.dashT / runs).toFixed(1), err: r.err, stuck: r.stuck, lastErr: r.lastErr};
      }
    } finally { Object.assign(dv.ONI_TUNE, save); dv.setInput(null); dv.setGame(null); }
    return res;
  };
  // 回数が多いときは chunk 回ずつに分けて回し、合計を返す（間に画面の更新を挟むのでタブが固まらない）
  window.__simrun = async function (ids, runs, chunk, opt) {
    chunk = chunk || 20; const out = {};
    for (const id of ids) {
      const s = {clear: 0, caught: 0, timeout: 0, dash: 0, err: 0, stuck: 0};
      for (let done = 0; done < runs; done += chunk) {
        const n = Math.min(chunk, runs - done), r = __simtest([id], n, opt)[id];
        s.clear += r.clear * n; s.caught += r.caught * n; s.timeout += r.timeout * n; s.dash += r.dash_s * n; s.err += r.err; s.stuck += r.stuck;
        await new Promise(res => setTimeout(res, 0));
      }
      out[id] = {runs, clear: +(s.clear / runs).toFixed(3), caught: +(s.caught / runs).toFixed(3), timeout: +(s.timeout / runs).toFixed(3), dash_s: +(s.dash / runs).toFixed(1), err: s.err, stuck: s.stuck};
    }
    return out;
  };
  // 乱数を種つきにする（同じ種なら同じ展開になる。不具合を再現するとき用）。元に戻すにはページを読み込み直す
  window.__seeded = s => { let a = s >>> 0; Math.random = () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; };
  // 種を1つずつ変えて1回ずつ回し、いま回している種を localStorage の "hunt" に残す（タブが固まったら、読み込み直してその種で再現する）
  window.__hunt = (id, n, seed0, trace) => { for (let k = 0; k < n; k++) { const sd = seed0 + k; localStorage.setItem("hunt", JSON.stringify({id, sd})); __seeded(sd); __simtest([id], 1, {trace}); }
    localStorage.setItem("hunt", JSON.stringify({id, done: seed0 + n})); return "ok"; };
  return "simtest ready";
})();
