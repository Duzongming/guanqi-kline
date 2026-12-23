// 画线工具。点用（第几根, 价格）存，换周期、缩放都不会跑位。
(function (G) {
'use strict';
const T = {}, FIB = [0, .236, .382, .5, .618, .786, 1, 1.618], add = (g, k, n, c, f, o) => { T[k] = Object.assign({ g, k, n, c, f }, o); };
const mid = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
const far = (z, a, b, one) => { const dx = b.x - a.x, dy = b.y - a.y; if (!dx && !dy) return [a, b]; const k = 4000 / Math.max(1, Math.hypot(dx, dy)); return [one ? a : { x: a.x - dx * k, y: a.y - dy * k }, { x: b.x + dx * k, y: b.y + dy * k }]; };
const head = (z, a, b) => { const t = Math.atan2(b.y - a.y, b.x - a.x), s = 7 + z.w * 2; z.poly([{ x: b.x - s * Math.cos(t - .45), y: b.y - s * Math.sin(t - .45) }, b, { x: b.x - s * Math.cos(t + .45), y: b.y - s * Math.sin(t + .45) }], false, false); };
const pct = (a, b) => (b.p / a.p - 1) * 100, sg = x => (x > 0 ? '+' : '') + x.toFixed(2) + '%';
add('线', 'ext', '延长线', 2, (z, P) => z.line(...far(z, P[0], P[1])));
add('线', 'ray', '射线', 2, (z, P) => z.line(...far(z, P[0], P[1], 1)));
add('线', 'seg', '趋势线', 2, (z, P) => z.line(P[0], P[1]));
add('线', 'h', '水平线', 1, (z, P) => { z.line({ x: 0, y: P[0].y }, { x: z.W, y: P[0].y }); z.text(z.fmt(P[0].p), z.W - 4, P[0].y - 4, 'right'); });
add('线', 'arrow', '箭头线', 2, (z, P) => { z.line(P[0], P[1]); head(z, P[0], P[1]); });
add('线', 'chan', '通道线', 3, (z, P) => { z.line(...far(z, P[0], P[1])); if (P[2]) { const dy = P[2].y - (P[0].y + (P[1].y - P[0].y) * ((P[2].x - P[0].x) / ((P[1].x - P[0].x) || 1))), q = [{ x: P[0].x, y: P[0].y + dy }, { x: P[1].x, y: P[1].y + dy }]; z.line(...far(z, ...q)); const a = far(z, P[0], P[1]), b = far(z, ...q); z.fill([a[0], a[1], b[1], b[0]]); z.dash(1); z.line(...far(z, mid(P[0], q[0]), mid(P[1], q[1]))); z.dash(0); } });
add('线', 'reg', '回归趋势', 2, (z, P) => { const a = Math.round(Math.min(P[0].i, P[1].i)), b = Math.round(Math.max(P[0].i, P[1].i)), c = z.closes(a, b), n = c.length; if (n < 2) return z.line(P[0], P[1]); let x = 0, y = 0, xy = 0, xx = 0; c.forEach((v, i) => { x += i; y += v; xy += i * v; xx += i * i; }); const k = (n * xy - x * y) / (n * xx - x * x), m = (y - k * x) / n; let s = 0; c.forEach((v, i) => s += (v - m - k * i) ** 2); s = Math.sqrt(s / n) * 2; const g = o => [z.at(a, m + o), z.at(b, m + k * (n - 1) + o)]; z.line(...g(0)); z.line(...g(s)); z.line(...g(-s)); z.fill([...g(s), ...g(-s).reverse()]); });
add('线', 'cross', '十字线', 1, (z, P) => { z.line({ x: 0, y: P[0].y }, { x: z.W, y: P[0].y }); z.line({ x: P[0].x, y: 0 }, { x: P[0].x, y: z.H }); });
add('线', 'v', '垂直线', 1, (z, P) => z.line({ x: P[0].x, y: 0 }, { x: P[0].x, y: z.H }));
add('线', 'angle', '趋势角度', 2, (z, P) => { z.line(P[0], P[1]); const t = Math.atan2(P[0].y - P[1].y, P[1].x - P[0].x); z.dash(1); z.line(P[0], { x: P[0].x + 60, y: P[0].y }); z.dash(0); z.arc(P[0], 26, -Math.max(t, 0), -Math.min(t, 0)); z.text((t * 180 / Math.PI).toFixed(1) + '°', P[0].x + 32, P[0].y - 6); });
add('线', 'poly', '多点折线', -1, (z, P) => z.poly(P, false, false));
const box = P => [P[0], { x: P[1].x, y: P[0].y }, P[1], { x: P[0].x, y: P[1].y }];
add('区域', 'rect', '矩形', 2, (z, P) => z.poly(box(P), true, true));
add('区域', 'dia', '菱形', 2, (z, P) => { const m = mid(P[0], P[1]); z.poly([{ x: m.x, y: P[0].y }, { x: P[1].x, y: m.y }, { x: m.x, y: P[1].y }, { x: P[0].x, y: m.y }], true, true); });
add('区域', 'quad', '四边形', 4, (z, P) => z.poly(P, true, true));
add('区域', 'tri', '三角形', 3, (z, P) => z.poly(P, true, true));
const ell = (z, c, rx, ry) => { const q = []; for (let k = 0; k < 48; k++) q.push({ x: c.x + rx * Math.cos(k * Math.PI / 24), y: c.y + ry * Math.sin(k * Math.PI / 24) }); z.poly(q, true, true); };
add('区域', 'circ', '圆', 2, (z, P) => { const r = Math.hypot(P[1].x - P[0].x, P[1].y - P[0].y); ell(z, P[0], r, r); });
add('区域', 'ell', '椭圆', 2, (z, P) => ell(z, mid(P[0], P[1]), Math.abs(P[1].x - P[0].x) / 2, Math.abs(P[1].y - P[0].y) / 2));
add('区域', 'fan', '扇形', 3, (z, P) => { const r = Math.hypot(P[1].x - P[0].x, P[1].y - P[0].y), a = Math.atan2(P[1].y - P[0].y, P[1].x - P[0].x); if (!P[2]) return z.line(P[0], P[1]); let b = Math.atan2(P[2].y - P[0].y, P[2].x - P[0].x), d = b - a; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; const q = [P[0]]; for (let k = 0; k <= 30; k++) q.push({ x: P[0].x + r * Math.cos(a + d * k / 30), y: P[0].y + r * Math.sin(a + d * k / 30) }); z.poly(q, true, true); });
const flat = (z, P) => { z.line(P[0], P[1]); if (P[2]) { const a = { x: P[0].x, y: P[2].y }, b = { x: P[1].x, y: P[2].y }; z.line(a, b); z.fill([P[0], P[1], b, a]); } };
add('区域', 'ftop', '平顶', 3, flat); add('区域', 'fbot', '平底', 3, flat);
add('区域', 'fib', '黄金分割', 2, (z, P) => { const x = Math.min(P[0].x, P[1].x), e = z.o.fibext ? z.W : Math.max(P[0].x, P[1].x), s = z.o.fibext ? 0 : x; z.dash(1); z.line(P[0], P[1]); z.dash(0); let q = null; (z.o.fibs || FIB).forEach(f => { const p = P[1].p + (P[0].p - P[1].p) * f, y = z.y(p); z.line({ x: s, y }, { x: e, y }); z.text(f + '  ' + z.fmt(p), s + 4, y - 3); if (q !== null) z.fill([{ x: s, y: q }, { x: e, y: q }, { x: e, y }, { x: s, y }], .5); q = y; }); });
const pl = d => (z, P) => { const a = P[0], b = P[1], x = Math.min(a.x, b.x), e = Math.max(a.x, b.x), g = b.p - a.p, sp = a.p - g / 2, up = d > 0 ? '#e04b4b' : '#e04b4b', q = (p1, p2, c) => { z.col(c); z.poly([{ x, y: z.y(p1) }, { x: e, y: z.y(p1) }, { x: e, y: z.y(p2) }, { x, y: z.y(p2) }], true, true); }; const ok = g * d > 0; q(a.p, b.p, ok ? up : '#1f9d6b'); q(a.p, sp, ok ? '#1f9d6b' : up); z.col(null); z.text('目标 ' + z.fmt(b.p) + '  ' + sg(pct(a, b) * d), x + 5, z.y(b.p) + (b.y < a.y ? 13 : -5)); z.text('止损 ' + z.fmt(sp) + '  盈亏比 2:1', x + 5, z.y(sp) + (b.y < a.y ? -5 : 13)); };
add('区域', 'long', '做多盈亏', 2, pl(1)); add('区域', 'short', '做空盈亏', 2, pl(-1));
const pat = (N, tri, r) => (z, P) => { z.poly(P, false, false); tri.forEach(t => { if (t.every(i => P[i])) z.fill(t.map(i => P[i])); }); P.forEach((p, i) => N[i] && z.text(N[i], p.x, p.y + (P[i ? i - 1 : 1] && P[i ? i - 1 : 1].y > p.y ? -8 : 16), 'center')); (r || []).forEach(([a, b, c, d]) => { if (P[a] && P[b] && P[c] && P[d]) { const v = Math.abs(P[d].p - P[c].p) / (Math.abs(P[b].p - P[a].p) || 1), m = mid(P[b], P[d]); z.dash(1); z.line(P[b], P[d]); z.dash(0); z.text(v.toFixed(3), m.x, m.y - 3, 'center'); } }); };
add('形态', 'xabcd', 'XABCD', 5, pat('XABCD', [[0, 1, 2], [2, 3, 4]], [[0, 1, 1, 2], [1, 2, 2, 3], [2, 3, 3, 4]]));
add('形态', 'cyp', '赛福形态', 5, pat('XABCD', [[0, 1, 2], [2, 3, 4]], [[0, 1, 1, 2], [0, 1, 0, 3], [0, 3, 3, 4]]));
add('形态', 'hs', '头肩形态', 7, pat(['', '左肩', '', '头', '', '右肩', ''], [[0, 1, 2], [2, 3, 4], [4, 5, 6]]));
add('形态', 'abcd', 'ABCD', 4, pat('ABCD', [], [[0, 1, 1, 2], [1, 2, 2, 3]]));
add('形态', 'tpat', '三角形态', 4, (z, P) => { pat('ABCD', [])(z, P); if (P[3]) { z.line(...far(z, P[0], P[2], 1)); z.line(...far(z, P[1], P[3], 1)); } });
add('形态', 'drv', '三驱形态', 7, pat(['', '1', '', '2', '', '3', ''], [], [[1, 2, 2, 3], [3, 4, 4, 5]]));
add('标注', 'text', '文字', 1, (z, P, d) => z.text(d.text || '文字', P[0].x, P[0].y, 'left', d.s.fs || 14, 1), { ask: 1 });
add('标注', 'note', '笔记', 1, (z, P, d) => z.note(P[0], d.text || '笔记'), { ask: 1 });
add('标注', 'price', '价格标注', 1, (z, P) => z.note(P[0], z.fmt(P[0].p)));
add('标注', 'flag', '标记', 1, (z, P) => { const p = P[0]; z.poly([p, { x: p.x, y: p.y - 26 }, { x: p.x + 16, y: p.y - 20 }, { x: p.x, y: p.y - 14 }], false, true); });
add('标注', 'amark', '箭头标记', 2, (z, P, d) => { z.line(P[0], P[1]); head(z, P[0], P[1]); if (d.text) z.text(d.text, P[0].x, P[0].y + 14, 'center'); }, { ask: 1 });
const ar = s => (z, P) => { const p = P[0], q = (x, y) => ({ x: p.x + x, y: p.y + y * s }); z.solid([q(0, 0), q(8, 10), q(3, 10), q(3, 24), q(-3, 24), q(-3, 10), q(-8, 10)]); };
add('标注', 'up', '向上箭头', 1, ar(1)); add('标注', 'down', '向下箭头', 1, ar(-1));
add('自由笔', 'brush', '笔刷', 0, (z, P) => z.poly(P, false, false)); add('自由笔', 'hi', '荧光笔', 0, (z, P) => z.hi(P));
add('区域', 'fibv', '垂直黄金分割', 2, (z, P) => { const w = P[1].i - P[0].i; [0, .382, .5, .618, 1, 1.618, 2.618].forEach(f => { const x = z.at(P[0].i + w * f, P[0].p).x; z.line({ x, y: 0 }, { x, y: z.H }); z.text(String(f), x + 3, 12); }); });
G.DRAW = { T, FIB, B: ['chan', 'ray', 'h', 'seg', 'poly', 'brush', 'fib', 'fibv'], NB: { seg: '线段', poly: '折线', brush: '涂鸦', fib: '水平黄金分割' },
  // 画一条并登记可点中的线段
  paint(x, cell, d, P, sel) {
    const s = d.s || {}, w = s.w || 1.5, hits = []; let c = s.c || '#3b82f6', c0 = c; x.save(); x.lineWidth = w; x.lineJoin = x.lineCap = 'round'; x.strokeStyle = x.fillStyle = c; const da = k => x.setLineDash(k || s.d ? [5, 4] : []); da(0);
    const rec = (a, b) => hits.push([a.x, a.y, b.x, b.y]);
    const z = { W: cell.pw, H: cell.mh, w, o: cell.st.o, fmt: p => cell.fmt(p), y: p => cell.y(p), at: (i, p) => ({ x: cell.x(i), y: cell.y(p), i, p }), closes: (a, b) => cell.ag.c.slice(Math.max(0, a), b + 1), dash: da, col: q => { x.strokeStyle = x.fillStyle = c = q || c0; },
      line(a, b) { x.beginPath(); x.moveTo(a.x, a.y); x.lineTo(b.x, b.y); x.stroke(); rec(a, b); },
      poly(p, cl, fi) { if (!p.length) return; x.beginPath(); p.forEach((q, i) => { i ? x.lineTo(q.x, q.y) : x.moveTo(q.x, q.y); if (i) rec(p[i - 1], q); }); if (cl) { x.closePath(); rec(p[p.length - 1], p[0]); } if (fi) { x.globalAlpha = .12; x.fill(); x.globalAlpha = 1; } x.stroke(); },
      fill(p, k) { x.beginPath(); p.forEach((q, i) => i ? x.lineTo(q.x, q.y) : x.moveTo(q.x, q.y)); x.globalAlpha = .1 * (k || 1); x.fill(); x.globalAlpha = 1; }, solid(p) { x.beginPath(); p.forEach((q, i) => i ? x.lineTo(q.x, q.y) : x.moveTo(q.x, q.y)); x.closePath(); x.fill(); rec(p[0], p[3]); rec(p[0], p[4]); },
      arc(p, r, a, b) { x.beginPath(); x.arc(p.x, p.y, r, a, b); x.stroke(); }, text(t, a, b, al, fs, hit) { x.font = (fs || 11) + 'px sans-serif'; x.textAlign = al || 'left'; String(t).split('\n').forEach((q, i) => x.fillText(q, a, b + i * (fs || 11) * 1.3)); if (hit) rec({ x: a, y: b - 5 }, { x: a + x.measureText(t).width, y: b - 5 }); },
      note(p, t) { x.font = '12px sans-serif'; const L = String(t).split('\n'), wd = Math.max(...L.map(q => x.measureText(q).width)) + 14, h = L.length * 16 + 8, a = p.x + 10, b = p.y - h - 10; x.beginPath(); x.moveTo(p.x, p.y); x.lineTo(a + 6, b + h); x.lineTo(a + 16, b + h); x.fill(); x.globalAlpha = .92; x.fillRect(a, b, wd, h); x.globalAlpha = 1; x.fillStyle = '#fff'; x.textAlign = 'left'; L.forEach((q, i) => x.fillText(q, a + 7, b + 16 + i * 16)); x.fillStyle = c; rec({ x: a, y: b + h / 2 }, { x: a + wd, y: b + h / 2 }); rec(p, { x: a + 10, y: b + h }); },
      hi(p) { x.globalAlpha = .3; x.lineWidth = w * 8; z.poly(p, false, false); x.globalAlpha = 1; x.lineWidth = w; } };
    try { if (P.length > 1 || T[d.k].c === 1) T[d.k].f(z, P, d); } catch (e) { console.error(e); }
    x.setLineDash([]); if (sel && T[d.k].c) P.forEach(p => { x.beginPath(); x.arc(p.x, p.y, 5, 0, 7); x.fillStyle = '#fff'; x.fill(); x.lineWidth = 2; x.strokeStyle = c0; x.stroke(); }); x.restore(); return hits;
  },
  near(h, x, y) { let m = 1e9; for (const [a, b, c, d] of h) { const L = (c - a) ** 2 + (d - b) ** 2, t = L ? Math.max(0, Math.min(1, ((x - a) * (c - a) + (y - b) * (d - b)) / L)) : 0; m = Math.min(m, Math.hypot(x - a - t * (c - a), y - b - t * (d - b))); } return m; } };
})(window);
