// 指标：全部只用已经走出来的K线计算。d = {o,h,l,c,v,t(换手),n}
(function (G) {
'use strict';
const N = NaN, num = x => x === x;
const F = {
  map: (a, f) => a.map(f),
  ref(a, n) { const r = new Array(a.length); for (let i = 0; i < a.length; i++) { const k = i - (typeof n === 'number' ? n : Math.round(n[i])); r[i] = k >= 0 && k < a.length ? a[k] : N; } return r; },
  ma(a, n) { const r = []; let s = 0, k = 0; for (let i = 0; i < a.length; i++) { if (num(a[i])) { s += a[i]; k++; } else { s = 0; k = 0; } if (k > n) { s -= a[i - n]; k = n; } r.push(k >= n ? s / n : N); } return r; },
  ema(a, n) { const r = [], q = 2 / (n + 1); let y = N; for (const x of a) { y = num(y) ? (num(x) ? q * x + (1 - q) * y : y) : x; r.push(y); } return r; },
  sma(a, n, m) { const r = []; let y = N; for (const x of a) { y = num(y) ? (num(x) ? (m * x + (n - m) * y) / n : y) : x; r.push(y); } return r; },
  wma(a, n) { return a.map((_, i) => { if (i < n - 1) return N; let s = 0; for (let k = 0; k < n; k++) s += a[i - k] * (n - k); return s * 2 / n / (n + 1); }); },
  sum(a, n) { const r = []; let s = 0, k = 0; for (let i = 0; i < a.length; i++) { const x = num(a[i]) ? a[i] : 0; s += x; k++; if (n && k > n) s -= num(a[i - n]) ? a[i - n] : 0; r.push(s); } return r; },
  ext(a, n, sg) { const r = [], q = []; for (let i = 0; i < a.length; i++) { while (q.length && !(a[q[q.length - 1]] * sg > a[i] * sg)) q.pop(); q.push(i); if (n) while (q[0] <= i - n) q.shift(); r.push(a[q[0]]); } return r; },
  hhv: (a, n) => F.ext(a, n, 1), llv: (a, n) => F.ext(a, n, -1),
  std(a, n, pop) { const m = F.ma(a, n); return a.map((_, i) => { if (!num(m[i])) return N; let s = 0; for (let k = 0; k < n; k++) s += (a[i - k] - m[i]) ** 2; return Math.sqrt(s / (pop ? n : Math.max(1, n - 1))); }); },
  avedev(a, n) { const m = F.ma(a, n); return a.map((_, i) => { if (!num(m[i])) return N; let s = 0; for (let k = 0; k < n; k++) s += Math.abs(a[i - k] - m[i]); return s / n; }); },
  z: (a, b, f) => a.map((x, i) => f(x, typeof b === 'number' ? b : b[i], i)),
  div: (a, b) => a.map((x, i) => b[i] ? x / b[i] : N),
};
const L = (name, data, o) => Object.assign({ name, data }, o);
const PAL = ['#f0a30a', '#3b82f6', '#e056b5', '#16a085', '#9b59b6', '#e67e22', '#607d8b', '#c0392b'];
const tr = d => d.h.map((h, i) => i ? Math.max(h - d.l[i], Math.abs(d.c[i - 1] - h), Math.abs(d.c[i - 1] - d.l[i])) : h - d.l[i]);
const rsv = (d, n) => { const lo = F.llv(d.l, n), hi = F.hhv(d.h, n); return d.c.map((c, i) => hi[i] > lo[i] ? (c - lo[i]) / (hi[i] - lo[i]) * 100 : 50); };
const mas = (a, p, pre) => p.map(n => L((pre || 'MA') + n, F.ma(a, n)));

function sar(d, st, mx) {
  const r = [], dir = []; let up = true, ep = d.h[0], s = d.l[0], af = st;
  for (let i = 0; i < d.n; i++) {
    if (i) {
      s += af * (ep - s);
      if (up) { s = Math.min(s, d.l[i - 1], i > 1 ? d.l[i - 2] : d.l[i - 1]); if (d.l[i] < s) { up = false; s = ep; ep = d.l[i]; af = st; } else if (d.h[i] > ep) { ep = d.h[i]; af = Math.min(mx, af + st); } }
      else { s = Math.max(s, d.h[i - 1], i > 1 ? d.h[i - 2] : d.h[i - 1]); if (d.h[i] > s) { up = true; s = ep; ep = d.h[i]; af = st; } else if (d.l[i] < ep) { ep = d.l[i]; af = Math.min(mx, af + st); } }
    }
    r.push(s); dir.push(up ? 1 : -1);
  }
  return [r, dir];
}

function supert(d, n, k) {
  const a = F.sma(tr(d), n, 1), up = [], dn = [], dir = []; let t = 1;
  for (let i = 0; i < d.n; i++) {
    const m = (d.h[i] + d.l[i]) / 2; let u = m - k * a[i], w = m + k * a[i];
    if (i) { if (d.c[i - 1] > up[i - 1]) u = Math.max(u, up[i - 1]); if (d.c[i - 1] < dn[i - 1]) w = Math.min(w, dn[i - 1]); if (t < 0 && d.c[i] > dn[i - 1]) t = 1; else if (t > 0 && d.c[i] < up[i - 1]) t = -1; }
    up.push(u); dn.push(w); dir.push(t);
  }
  const marks = [];
  for (let i = n; i < d.n; i++) if (dir[i] !== dir[i - 1]) marks.push({ i, p: dir[i] > 0 ? up[i] : dn[i], t: dir[i] > 0 ? 'BUY' : 'SELL', up: dir[i] > 0 });
  return { lines: [L('多', up.map((x, i) => dir[i] > 0 ? x : N), { color: '#e04b4b', w: 2 }), L('空', dn.map((x, i) => dir[i] < 0 ? x : N), { color: '#1f9d6b', w: 2 })], marks };
}

// 核回归：高斯核，只看当根及之前的K线
function kern(d, h, m) {
  const n = Math.min(100, Math.round(h * 5)), w = []; for (let k = 0; k < n; k++) w.push(Math.exp(-k * k / (2 * h * h)));
  const y = d.c.map((_, i) => { let s = 0, q = 0; for (let k = 0; k < n && k <= i; k++) { s += w[k] * d.c[i - k]; q += w[k]; } return s / q; });
  const e = F.ma(d.c.map((c, i) => Math.abs(c - y[i])), Math.min(n, 60));
  return [y, y.map((v, i) => v + m * e[i]), y.map((v, i) => v - m * e[i])];
}

// 缠论：包含处理 → 分型 → 笔 → 线段 → 中枢 → 买卖点
function chan(d, gap) {
  const K = []; let up = true;
  for (let i = 0; i < d.n; i++) {
    const h = d.h[i], l = d.l[i], k = K[K.length - 1];
    if (!k) { K.push({ h, l, hi: i, li: i, i }); continue; }
    if (h <= k.h && l >= k.l || h >= k.h && l <= k.l) {
      if (up) { if (h > k.h) { k.h = h; k.hi = i; } if (l > k.l) { k.l = l; k.li = i; } }
      else { if (l < k.l) { k.l = l; k.li = i; } if (h < k.h) { k.h = h; k.hi = i; } }
      k.i = i;
    } else { up = h > k.h; K.push({ h, l, hi: i, li: i, i }); }
  }
  const fx = [];
  for (let k = 1; k < K.length - 1; k++) {
    const a = K[k - 1], b = K[k], c = K[k + 1];
    if (b.h > a.h && b.h > c.h) fx.push({ k, i: b.hi, p: b.h, t: 1 }); else if (b.l < a.l && b.l < c.l) fx.push({ k, i: b.li, p: b.l, t: -1 });
  }
  const pt = [];
  for (const f of fx) {
    const z = pt[pt.length - 1];
    if (!z) pt.push(f);
    else if (z.t === f.t) { if (f.p * f.t > z.p * z.t) pt[pt.length - 1] = f; }
    else if (f.k - z.k >= gap && (f.p - z.p) * f.t > 0) pt.push(f);
  }
  // 线段：至少三笔，且同向新的端点被破坏后才换向
  const sg = [];
  if (pt.length > 3) {
    let s = 0, dir = pt[1].p > pt[0].p ? 1 : -1, e = 1; sg.push(pt[0]);
    for (let k = 3; k < pt.length; k++) {
      if (pt[k].t === dir) { if (pt[k].p * dir > pt[e].p * dir) e = k; }
      else if (k - e >= 3 && pt[k].p * dir < pt[e + 1].p * dir && e - s >= 3) { sg.push(pt[e]); s = e; e = k; dir = -dir; }
      else if (e - s < 3 && pt[k].p * dir < pt[s].p * dir) { if (sg.length > 1) { sg.pop(); s = pt.indexOf(sg[sg.length - 1]); } else { sg[0] = pt[e]; s = e; } dir = -dir; e = k; }
    }
    if (e > s) sg.push(pt[e]);
  }
  const zs = q => {
    const Z = []; let k = 0;
    while (k + 3 < q.length) {
      const r = j => [Math.min(q[j].p, q[j + 1].p), Math.max(q[j].p, q[j + 1].p)], a = r(k), b = r(k + 1), c = r(k + 2);
      const lo = Math.max(a[0], b[0], c[0]), hi = Math.min(a[1], b[1], c[1]);
      if (lo < hi) { let e = k + 3; while (e + 1 < q.length) { const x = r(e); if (x[0] > hi || x[1] < lo) break; e++; } Z.push({ a: q[k].i, b: q[e].i, lo, hi, s: k, e }); k = e; } else k++;
    }
    return Z;
  };
  const Z = zs(pt), M = F.z(F.ema(d.c, 12), F.ema(d.c, 26), (a, b) => a - b), m2 = F.z(M, F.ema(M, 9), (a, b) => (a - b) * 2);
  const area = j => { let s = 0; for (let i = pt[j].i; i <= pt[j + 1].i; i++) if (m2[i] * (pt[j + 1].p - pt[j].p) > 0) s += Math.abs(m2[i]); return s; };
  const bs = [], add = (j, t, n) => { if (!bs.some(b => b.i === pt[j].i)) bs.push({ i: pt[j].i, p: pt[j].p, t: (t > 0 ? 'B' : 'S') + n, up: t > 0 }); };
  for (const z of Z) {
    const j = z.e, t = pt[j] && pt[j].t; if (!t) continue;
    if (t < 0 && pt[j].p < z.lo || t > 0 && pt[j].p > z.hi) if (z.s > 0 && area(j - 1) < area(z.s - 1)) { add(j, -t, 1); if (pt[j + 2] && (pt[j + 2].p - pt[j].p) * -t > 0) add(j + 2, -t, 2); }
    if (pt[j + 1]) { if (t > 0 && pt[j + 1].p > z.hi) add(j + 1, 1, 3); if (t < 0 && pt[j + 1].p < z.lo) add(j + 1, -1, 3); }
  }
  return { fx, bi: pt, seg: sg, zs: Z, szs: zs(sg), bs };
}

// 高低点供需区
function pob(d, a, b, len) {
  const R = [];
  for (let i = a; i < d.n - b; i++) {
    let H = true, W = true;
    for (let k = i - a; k <= i + b && (H || W); k++) if (k !== i) { if (d.h[k] >= d.h[i]) H = false; if (d.l[k] <= d.l[i]) W = false; }
    if (H) R.push({ i, hi: d.h[i], lo: Math.max(d.o[i], d.c[i]), s: -1 }); if (W) R.push({ i, hi: Math.min(d.o[i], d.c[i]), lo: d.l[i], s: 1 });
  }
  for (const r of R) { r.e = Math.min(d.n - 1, r.i + len); r.dead = false; for (let k = r.i + b; k < d.n; k++) { if (r.s < 0 ? d.c[k] > r.hi : d.c[k] < r.lo) { r.dead = true; r.x = k; break; } } if (!r.dead) r.x = d.n - 1; }
  return R;
}

const macd = (d, a, b, m) => { const f = F.z(F.ema(d.c, a), F.ema(d.c, b), (x, y) => x - y), e = F.ema(f, m); return [f, e, F.z(f, e, (x, y) => (x - y) * 2)]; };

const M = { // 主图
  MA: { n: 'MA', p: [5, 10, 30], calc: (d, p) => ({ lines: mas(d.c, p) }) },
  EMA: { n: 'EMA', p: [5, 10, 30], calc: (d, p) => ({ lines: p.map(n => L('EMA' + n, F.ema(d.c, n))) }) },
  BOLL: { n: 'BOLL', p: [20, 2], lab: ['周期', '倍数'], calc(d, p) { const m = F.ma(d.c, p[0]), s = F.std(d.c, p[0]); return { lines: [L('MID', m), L('UP', F.z(m, s, (a, b) => a + p[1] * b)), L('DN', F.z(m, s, (a, b) => a - p[1] * b))], fill: [1, 2] }; } },
  BBIBOLL: { n: 'BBIBOLL', p: [11, 6, 3, 6, 12, 24], lab: ['周期', '倍数', '均1', '均2', '均3', '均4'], calc(d, p) { const q = p.slice(2).map(n => F.ma(d.c, n)), b = d.c.map((_, i) => (q[0][i] + q[1][i] + q[2][i] + q[3][i]) / 4), s = F.std(b, p[0]); return { lines: [L('BBI', b), L('UPR', F.z(b, s, (a, x) => a + p[1] * x)), L('DWN', F.z(b, s, (a, x) => a - p[1] * x))] }; } },
  ENE: { n: 'ENE', p: [25, 6, 6], lab: ['周期', '上轨%', '下轨%'], calc(d, p) { const m = F.ma(d.c, p[0]), u = m.map(x => x * (1 + p[1] / 100)), l = m.map(x => x * (1 - p[2] / 100)); return { lines: [L('ENE', F.z(u, l, (a, b) => (a + b) / 2)), L('UPPER', u), L('LOWER', l)] }; } },
  XS: { n: '薛斯通道', p: [13], calc(d, p) { const vc = F.z(d.c, d.v, (a, b) => a * b), q = [3, 6, 12, 24].map(n => F.div(F.ema(vc, n), F.ema(d.v, n))), v = F.ema(d.c.map((_, i) => (q[0][i] + q[1][i] + q[2][i] + q[3][i]) / 4), p[0]), e = F.ema(d.c, 9); return { lines: [L('SUP', v.map(x => x * 1.06)), L('SDN', v.map(x => x * .94)), L('LUP', F.ema(e.map(x => x * 1.14), 5)), L('LDN', F.ema(e.map(x => x * .86), 5))] }; } },
  NW: { n: '核回归', p: [8, 3], lab: ['带宽', '倍数'], calc(d, p) { const [y, u, l] = kern(d, p[0], p[1]); return { lines: [L('核', y, { w: 2 }), L('上轨', u), L('下轨', l)], fill: [1, 2] }; } },
  ST: { n: '超级趋势', p: [10, 3], lab: ['周期', '倍数'], calc: (d, p) => supert(d, p[0], p[1]) },
  CHAN: { n: '缠论', p: [4], lab: ['笔间隔'], flags: ['分型', '笔', '线段', '笔中枢', '段中枢', '买卖点'], calc: (d, p) => ({ lines: [], chan: chan(d, p[0]) }) },
  POB: { n: 'POB', p: [25, 25, 30], lab: ['左', '右', '长度'], style: ['扩展', '影线', '矩形'], calc: (d, p) => ({ lines: [], pob: pob(d, p[0], p[1], p[2]) }) },
  SAR: { n: 'SAR', p: [.02, .2], lab: ['步长', '极限'], calc(d, p) { const [r, q] = sar(d, p[0], p[1]); return { lines: [L('SAR', r, { t: 'dot', dir: q })] }; } },
};
const S = { // 副图
  VOL: { n: 'VOL', p: [5, 10], calc: (d, p) => ({ lines: [L('VOL', d.v, { t: 'vol' }), ...mas(d.v, p)] }) },
  MACD: { n: 'MACD', p: [12, 26, 9], calc(d, p) { const [a, b, c] = macd(d, ...p); return { lines: [L('DIF', a), L('DEA', b), L('MACD', c, { t: 'bar' })], zero: 1 }; } },
  KDJ: { n: 'KDJ', p: [9, 3, 3], calc(d, p) { const k = F.sma(rsv(d, p[0]), p[1], 1), e = F.sma(k, p[2], 1); return { lines: [L('K', k), L('D', e), L('J', F.z(k, e, (a, b) => 3 * a - 2 * b))], grid: [20, 80] }; } },
  KD: { n: 'KD', p: [9, 3, 3], calc(d, p) { const k = F.sma(rsv(d, p[0]), p[1], 1); return { lines: [L('K', k), L('D', F.sma(k, p[2], 1))], grid: [20, 80] }; } },
  SKDJ: { n: 'SKDJ', p: [9, 3], calc(d, p) { const k = F.ema(F.ema(rsv(d, p[0]), p[1]), p[1]); return { lines: [L('K', k), L('D', F.ma(k, p[1]))], grid: [20, 80] }; } },
  RSI: { n: 'RSI', p: [6, 12, 24], calc: (d, p) => ({ lines: p.map(n => { const q = F.ref(d.c, 1), u = F.sma(d.c.map((c, i) => i ? Math.max(c - q[i], 0) : 0), n, 1), a = F.sma(d.c.map((c, i) => i ? Math.abs(c - q[i]) : 0), n, 1); return L('RSI' + n, u.map((x, i) => a[i] ? x / a[i] * 100 : 50)); }), grid: [30, 70] }) },
  WR: { n: 'WR', p: [14], calc: (d, p) => ({ lines: p.map(n => L('WR' + n, rsv(d, n).map(x => 100 - x))), grid: [20, 80] }) },
  DMI: { n: 'DMI', p: [14, 6], calc(d, p) { const t = F.sum(tr(d), p[0]), H = d.h.map((h, i) => i ? h - d.h[i - 1] : 0), W = d.l.map((l, i) => i ? d.l[i - 1] - l : 0), a = F.div(F.sum(H.map((x, i) => x > 0 && x > W[i] ? x : 0), p[0]), t).map(x => x * 100), b = F.div(F.sum(W.map((x, i) => x > 0 && x > H[i] ? x : 0), p[0]), t).map(x => x * 100), x = F.ma(a.map((v, i) => v + b[i] ? Math.abs(v - b[i]) / (v + b[i]) * 100 : 0), p[1]); return { lines: [L('PDI', a), L('MDI', b), L('ADX', x), L('ADXR', F.z(x, F.ref(x, p[1]), (m, n) => (m + n) / 2))] }; } },
  ATR: { n: 'ATR', p: [14], calc: (d, p) => ({ lines: [L('ATR', F.ma(tr(d), p[0]))] }) },
  CCI: { n: 'CCI', p: [14], calc(d, p) { const t = d.c.map((c, i) => (c + d.h[i] + d.l[i]) / 3), m = F.ma(t, p[0]), a = F.avedev(t, p[0]); return { lines: [L('CCI', t.map((x, i) => a[i] ? (x - m[i]) / (.015 * a[i]) : num(m[i]) ? 0 : N))], grid: [-100, 100] }; } },
  CR: { n: 'CR', p: [26, 10, 20, 40, 62], calc(d, p) { const m = d.h.map((_, i) => i ? (d.h[i - 1] + d.l[i - 1]) / 2 : N), c = F.div(F.sum(d.h.map((h, i) => i ? Math.max(0, h - m[i]) : 0), p[0]), F.sum(d.l.map((l, i) => i ? Math.max(0, m[i] - l) : 0), p[0])).map((x, i) => i < p[0] ? N : x * 100); return { lines: [L('CR', c), ...p.slice(1).map((n, k) => L('MA' + (k + 1), F.ref(F.ma(c, n), Math.floor(n / 2.5 + 1))))] }; } },
  OBV: { n: 'OBV', p: [30], calc(d, p) { const o = F.sum(d.v.map((v, i) => i ? Math.sign(d.c[i] - d.c[i - 1]) * v : 0), 0); return { lines: [L('OBV', o), L('MAOBV', F.ma(o, p[0]))] }; } },
  TURN: { n: 'TURNOVER', p: [5, 10], calc: (d, p) => ({ lines: [L('换手', d.t, { t: 'vol' }), ...mas(d.t, p)] }) },
  CCL: { n: 'CCL', p: [5, 10], calc: (d, p) => ({ lines: [L('持仓', d.a), ...mas(d.a, p)], only: 'F' }) },
  LB: { n: '量比', p: [5], calc(d, p) { if (d.fs) { let s = 0; return { lines: [L('量比', d.v.map((v, i) => (s += v, d.v5 ? s / (i + 1) / d.v5 : N))), L('基准', d.v.map(() => 1), { dash: 1, nt: 1 })] }; } const m = F.ref(F.ma(d.v, p[0]), 1); return { lines: [L('量比', F.div(d.v, m)), L('基准', d.v.map(() => 1), { dash: 1, nt: 1 })] }; } },
  MTM: { n: 'MTM', p: [12, 6], calc(d, p) { const m = F.z(d.c, F.ref(d.c, p[0]), (a, b) => a - b); return { lines: [L('MTM', m), L('MTMMA', F.ma(m, p[1]))], zero: 1 }; } },
  DMA: { n: 'DMA', p: [10, 50, 10], calc(d, p) { const m = F.z(F.ma(d.c, p[0]), F.ma(d.c, p[1]), (a, b) => a - b); return { lines: [L('DIF', m), L('AMA', F.ma(m, p[2]))], zero: 1 }; } },
  TRIX: { n: 'TRIX', p: [12, 9], calc(d, p) { const e = F.ema(F.ema(F.ema(d.c, p[0]), p[0]), p[0]), t = e.map((x, i) => i ? (x / e[i - 1] - 1) * 100 : 0); return { lines: [L('TRIX', t), L('MATRIX', F.ma(t, p[1]))], zero: 1 }; } },
  BIAS: { n: 'BIAS', p: [6, 12, 24], calc: (d, p) => ({ lines: p.map(n => { const m = F.ma(d.c, n); return L('BIAS' + n, d.c.map((c, i) => (c / m[i] - 1) * 100)); }), zero: 1 }) },
  SBOLL: { n: 'BOLL副图', p: [20, 2], calc: (d, p) => ({ lines: [L('收', d.c), ...M.BOLL.calc(d, p).lines] }) },
  SSAR: { n: 'SAR副图', p: [.02, .2], calc: (d, p) => ({ lines: [L('收', d.c), ...M.SAR.calc(d, p).lines] }) },
};

// 筹码分布，按通达信实测校准：取最近 420 根，每天按「换手率 × 衰减系数」换掉旧筹码，当天的在高低价之间按等腰三角形摊开。
// 价格档 = 区间最高价的千分之一（不足一个最小价位按一个算）；每根K线各算各的窗口，后面的K线不会改动前面的结果
// 系数：每只股票按十大流通股东占比各算各的（到那根为止已公告的最新一期）；设置里填了数就固定用它；取不到时用 1.64
const CK = { k: 1.64, n: 420, at(st, i) { const f = +(st.o || {}).chipk, L = (st.co || {}).ck; if (f > 0) return f; let k = CK.k; for (const x of L || []) if (x[0] <= i) k = x[1]; else break; return k; } };
// from：图上往回看时按最新那根往前数的固定起点算，通达信也是这样
function chips(d, end, from, K) {
  K = K || d.ck && d.ck[end] || CK.k;
  const s = Math.max(0, from === undefined ? end - CK.n + 1 : from), tk = d.md > 0 && d.md < .01 ? d.md : .01; let mx = 0, mn = Infinity, sv = 0; for (let i = s; i <= end; i++) { mx = Math.max(mx, d.h[i]); mn = Math.min(mn, d.l[i]); sv += d.v[i] || 0; }
  const w = Math.max(1, Math.ceil(mx / 1000 / tk - 1e-9)) * tk, z = Math.round(mn / w), m = Math.max(1, Math.round(mx / w) - z + 1), b = new Float64Array(m), av = sv / (end - s + 1) || 1, any = d.t && d.t.some(x => x > 0); let P = 1;
  for (let i = end; i >= s && P > 1e-7; i--) {
    const t = Math.min(1, K * (any ? (d.t[i] || 0) / 100 : .02 * (d.v[i] || 0) / av)); if (!(t > 0)) continue;
    const x = Math.round(d.l[i] / w), y = Math.round(d.h[i] / w), c = (d.h[i] + d.l[i]) / 2, h = (d.h[i] - d.l[i]) / 2 + w * .01; let q = 0; for (let j = x; j <= y; j++) q += Math.max(1e-9, h - Math.abs(j * w - c));
    for (let j = x; j <= y; j++) b[j - z] += P * t * Math.max(1e-9, h - Math.abs(j * w - c)) / q; P *= 1 - t;
  }
  let T = 0, max = 0; const c = new Float64Array(m); for (let k = 0; k < m; k++) { c[k] = T += b[k]; if (b[k] > max) max = b[k]; }
  const win = p => { if (!T) return NaN; const k = Math.round(p / w) - z; return k < 0 ? 0 : c[Math.min(m - 1, k)] / T; };
  const cost = r => { const u = Math.max(0, Math.min(1, r)) * T - 1e-12; let a = 0, e = m - 1; while (a < e) { const k = a + e >> 1; if (c[k] >= u) e = k; else a = k + 1; } return (z + Math.max(0, r >= 1 ? a : a - 1)) * w; };
  const rng = r => { const p = cost((1 - r) / 2), q = cost((1 + r) / 2); return [p, q, (q - p) / mx * 100]; };
  return { lo: (z - .5) * w, w, b, avg: cost(.5), win: win(d.c[end]), r90: rng(.9), r70: rng(.7), max: max || 1, at: win, cost, peak: () => (z + b.indexOf(max)) * w };
}
G.IND = { F, M, S, PAL, chips, CK, chan, tr, sar };
})(typeof window === 'undefined' ? module.exports : window);
