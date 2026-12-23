// 通达信自带指标。名称、参数、公式由后端从本机通达信里读出来；没有公开公式的几个在这里自己写。
(function (G) {
'use strict';
const nd = typeof window === 'undefined', FM = (nd ? require('./formula.js') : G).FORMULA, N = NaN;
// 通达信写死在程序里、看不到公式的指标：a=1 表示只能按说明做近似
const NAT = {
  MSI: { t: 'DIF:=ADVANCE-DECLINE;MSI:SUM(EMA(DIF,N)-EMA(DIF,M1),0);MA:MA(MSI,M2);' },
  'KDJ-TDX': { t: 'RSV:=(C-LLV(L,N))/(HHV(H,N)-LLV(L,N))*100;K:SMA(RSV,M,1);D:SMA(K,M,1);J:3*K-2*D;' },
  BB: { t: 'MID:=MA(C,20);W:=2*STD(C,20);BB:(C-MID+W)/(2*W)*100;MA:MA(BB,M);' },
  WIDTH: { t: 'MID:=MA(C,20);WIDTH:4*STD(C,20)/MID*100;MA:MA(WIDTH,M);' },
  ASI: { t: 'LC:=REF(C,1);AA:=ABS(H-LC);BB:=ABS(L-LC);CC:=ABS(H-REF(L,1));DD:=ABS(LC-REF(O,1));R:=IF(AA>BB AND AA>CC,AA+BB/2+DD/4,IF(BB>CC AND BB>AA,BB+AA/2+DD/4,CC+DD/4));X:=C-LC+(C-O)/2+LC-REF(O,1);SI:=16*X/R*MAX(AA,BB);ASI:SUM(SI,0);MA:MA(ASI,M);' },
  'BOLL-M': { t: 'BOLL:MA(C,M);UB:BOLL+2*STDP(C,M);LB:BOLL-2*STDP(C,M);' },
  SAR: { t: 'SAR:SAR(起始统计周期,加速因子增量,反向临界参数);' },
  TDXWAVE: { t: 'S1:=SAR(4,2,平滑因子);浪:PARTLINE(S1,IF(C>=S1,RGB(255,105,180),RGB(96,96,255)),0),LINETHICK2;', a: 1 },
  VTY: { js: vty, a: 1 },
  ZXNH: { t: 'ZXNH:ZIG(CLOSE,5);', a: 1 },
  PAV: { t: 'W:=WINNER(CLOSE)*100;GV:W;CV:W-100;MGV1:MA(GV,平均线参数A);MCV2:MA(CV,平均线参数B);DIFF:GV+CV,LINETHICK2;', a: 1 },
  MCST: { t: 'MCST:DMA(0.01*AMOUNT/VOL,VOL/CAPITAL);' },
  NVI: { t: 'NVI:100*EXP(SUM(IF(V<REF(V,1),LN(C/REF(C,1)),0),0));MA:MA(NVI,平均线参数);' },
  PVI: { t: 'PVI:100*EXP(SUM(IF(V>REF(V,1),LN(C/REF(C,1)),0),0));MA:MA(PVI,平均线参数);' },
  SSRP: { t: 'SSRP:COSTPEAK(0);MA1:MA(SSRP,平均线参数A);MA2:MA(SSRP,平均线参数B);' },
  SC: { t: 'D1:=EMA(C,12)-EMA(C,26);SC:10*(SIGN(MA(C,5)-MA(C,10))+SIGN(MA(V,5)-MA(V,10))+SIGN(D1-EMA(D1,9))),LINETHICK2;', a: 1 },
  NDB: { t: 'NDB:SUM(2*C-H-L,0);MA1:MA(NDB,M1);MA2:MA(NDB,M2);' },
};
const STOP = { XLPL: '通达信没有公开算法，说明也不够还原', PAVE: '通达信没有公开算法，说明也不够还原', 形态大师: '要通达信云端数据，本机没有', ZJL: '要基金净值，本机没有' };
// 波动停损：最高（低）收盘价减（加）平均真实波幅的倍数，碰到就换边
function vty(d, p) {
  const n = p[0], k = p[1] / 10, tr = d.h.map((h, i) => i ? Math.max(h - d.l[i], Math.abs(h - d.c[i - 1]), Math.abs(d.l[i] - d.c[i - 1])) : h - d.l[i]), r = [], q = []; let a = 0, up = 1, e = d.c[0];
  for (let i = 0; i < d.n; i++) { a = i < n ? (a * i + tr[i]) / (i + 1) : (a * (n - 1) + tr[i]) / n; let s = up > 0 ? e - k * a : e + k * a; if (i && (up > 0 ? d.c[i] < s : d.c[i] > s)) { up = -up; e = d.c[i]; s = up > 0 ? e - k * a : e + k * a; } e = up > 0 ? Math.max(e, d.c[i]) : Math.min(e, d.c[i]); r.push(i < n ? N : s); q.push(up); }
  return { lines: [{ name: 'VTY', data: r, t: 'dot', dir: q }] };
}
const IDX = /\b(INDEX[OHLCVA]|ADVANCE|DECLINE|HY_INDEX[OHLC])\b|\$AMO/i, FSO = ['DKCOL', 'FSCAGE'];
const T = { L: [], map: {}, cats: [] };
// rows: 后端给的指标表
T.load = rows => {
  T.L = []; T.map = {}; T.cats = [];
  for (const r of rows || []) {
    const z = NAT[r.n], t = z && z.t || r.t || '', q = { k: 't:' + r.n, n: r.n, d: r.d, cat: r.d === '云数据指标' ? '云数据' : r.cat, main: !!r.main, par: r.p, p: r.p.map(x => x[3]), t, js: z && z.js, g: r.g || [], h: r.h || '', near: z && z.a, idx: IDX.test(t), fut: FM.isfut(t) };
    if (/适用于期货/.test(r.d)) q.only = 'F'; if (/股指期货|金融期货/.test(r.d)) q.only = 'F'; q.fs = FSO.includes(r.n);
    q.no = STOP[r.n] || q.cat === '云数据' && '要通达信云端数据，本机没有' || !t && !q.js && '没有公开算法' || (t.match(/[A-Z][A-Z0-9_]+/gi) || []).map(w => FM.nosrc(w.toUpperCase())).find(Boolean) || '';
    T.L.push(q); T.map[q.k] = q; if (!T.cats.includes(q.cat)) T.cats.push(q.cat);
  }
  T.L.sort((a, b) => T.cats.indexOf(a.cat) - T.cats.indexOf(b.cat));
};
const pars = (q, p) => Object.fromEntries(q.par.map((x, i) => [x[0], p && p[i] !== undefined ? p[i] : x[3]]));
const ref = d => Object.assign((a, l, w) => { a = a.toUpperCase(); const q = T.map['t:' + a], k = a + (w ? '(' + w + ')' : ''); if (!q || q.no) return null; d._rf = d._rf || {}; if (!d._rf[k]) { d._rf[k] = {}; d._rf[k] = q.js ? {} : FM.run(q.t, T.pick(d, q.t), pars(q, w), ref(d)).env; } const v = d._rf[k][l.toUpperCase()]; return v === undefined ? null : v; }, { of: ref, first: a => { const q = T.map['t:' + a.toUpperCase()]; if (!q || q.no || !q.t) return null; try { return FM.run(q.t, T.pick(d, q.t), pars(q), ref(d)).lines[0].data; } catch (e) { return null; } } });
T.ref = ref;
T.calc = (k, d, p) => {
  const q = T.map[k]; if (!q) return { lines: [], n: k.slice(2), err: '本机通达信里没有这个指标' }; const o = { n: q.n, p: q.par.length ? q.p.map((x, i) => p && p[i] !== undefined ? p[i] : x) : undefined }; if (q.no) return Object.assign(o, { lines: [], err: q.no });
  try { const c = T.pick(d, q.t), r = q.js ? q.js(c, o.p) : FM.run(q.t, c, pars(q, o.p), ref(d)); r.lines = r.lines.filter(l => l.t !== undefined || l.val || !(l.data.length > 300) || l.data.some(x => x === x)); if (!q.main) { r.grid = q.g.length ? q.g : undefined; r.zero = 1; } return Object.assign(r, o); }
  catch (e) { return Object.assign(o, { lines: [], err: e.message, need: e.need }); }
};
// 把图上的一组K线整理成公式要的数据：量按手，额按复权口径
T.ctx = (g, st) => {
  const kd = st.kind, n = g.n, u = kd === 'A' || kd === 'E' || kd === 'I' ? 100 : kd === 'C' ? 10 : 1, tp = i => (g.h[i] + g.l[i] + g.c[i]) / 3, F = kd === 'F', raw = i => !F && g.a[i] || g.v[i] * tp(i), adj = i => !F && g.ak && g.ak[i] || g.v[i] * tp(i), L = st.bars[g.i1[n - 1]] || [];
  const d = { u, o: g.o, h: g.h, l: g.l, c: g.c, n, kind: kd, v: g.v.map(x => x / u), a: null, oi: F ? g.a : null, dark: st.o && st.o.ct && !['white', 'paper', 'eye'].includes(st.o.ct), md: 10 ** -(st.dp === undefined ? 2 : st.dp), per: g.min ? g.per || 0 : { d: 5, w: 6, M: 7, q: 10, y: 11, r: st.tf === '5' ? 1 : st.tf === '60' ? 4 : 5 }[g.pk] || 9 };
  d.raw = g.a.map((_, i) => raw(i)); d.adj = g.a.map((_, i) => adj(i)); d.a = d.raw;
  // 流通股本由换手率倒推，只在变化明显时才换
  if (g.min) { let q = 0; for (let i = st.bars.length - 1; i >= 0 && !q; i--) if (st.bars[i][6] > .3) q = st.bars[i][4] / st.bars[i][6] * 100; if (q) { d.cap = g.v.map(() => q); d.t = g.v.map(v => v / q * 100); } else d.t = g.t; }
  else { d.t = g.t; let q = 0; const cap = g.t.map((t, i) => { if (t > 0 && g.v[i] > 0) { const x = g.v[i] / t * 100; if (!q || Math.abs(x / q - 1) > .01 / t + .01) q = x; } return q || N; }); if (q) { const f = cap.find(x => x === x); d.cap = cap.map(x => x === x ? x : f); } }
  const ds = g.i1.map(i => { const b = st.bars[i]; return b ? b[18] ? b[18] - 19000000 : b[11] || i + 1 : i + 1; }); d.dt = ds; if (g.min || L[19]) d.tm = g.dt.map((t, i) => { let s = t; if (!g.min) s = (st.bars[g.i1[i]] || [])[19]; if (typeof s === 'string') return +s.replace(':', ''); if (!(s >= 0)) return 1500; const x = s <= 120 ? 570 + s : 660 + s; return (x / 60 | 0) * 100 + x % 60; });
  const lm = st.lim || g.fs && g.fs.l; d.lr = lm ? lm[0] / ((lm[0] + lm[1]) / 2) - 1 : 0; d.lm = g.min ? null : g.lim; d.set = lm && lm[0] / ((lm[0] + lm[1]) / 2) > 1.25 ? 2 : 1; d.open = st.walk === undefined ? 240 : st.walk; d.hy = st.hy || ''; d.name = st.name || ''; d.code = st.code || '';
  if (g.fs) { const c = g.c[n - 1], k = d.set === 2 ? 1.05 : 1.02, j = d.set === 2 ? .95 : .98; { const A = g.fs.au && g.fs.au[g.fs.au.length - 1]; if (A) d.oa = A[1] * A[2]; } d.dyn = { m: n, v5: g.v5 ? g.v5 / u : 0, oa: d.oa, pre: g.fs.pre, o: g.fs.open, h: Math.max(...g.h), l: Math.min(...g.l), v: d.v.reduce((a, b) => a + b, 0), a: d.raw.reduce((a, b) => a + b, 0), up: lm && lm[0], dn: lm && lm[1], cu: Math.min(Math.max(k * c, c + d.md * 10), lm ? lm[0] : 1e9), cd: Math.max(Math.min(j * c, c - d.md * 10), lm ? lm[1] : 0) }; }
  // 自由流通股本只有最新值；早年流通盘比它还小时，按当天流通股本算
  const co = st.co || {}; if (co.ff > 0) d.ff = d.cap ? d.cap.map(x => Math.min(x, co.ff)) : g.v.map(() => co.ff);
  d._cb = {}; { const k = (nd ? require('./ind.js') : G).IND.CK, L = co.ck || []; d.ck = g.i1.map(i => k.at(st, i)); if (L.length) { const at = f => g.i1.map(i => { let v = N; for (const x of L) if (x[0] <= i) v = x[f]; else break; return v; }); d.f10 = { 239: at(3), 244: at(2) }; } }
  if (kd === 'A') { d.ffz = co.ff; d.lt = co.lt; d.age = co.age; d.dyb = co.dy; d.gnb = co.gn; if (co.gn !== undefined) d.xs = { 10001: co.gn, 10010: co.dw, 10020: co.zy }; if (co.zg && co.zg.length) { let j = 0; d.tot = g.i1.map(i => { while (j + 1 < co.zg.length && co.zg[j + 1][0] <= i) j++; return co.zg[j][0] <= i ? co.zg[j][1] : N; }); } }
  if (st.sides && 'AEC'.includes(kd) && st.tf !== '5' && st.tf !== '60') d.sides = () => st.sides(g.i1[n - 1]);
  // 每天 9:25 的开盘竞价成交量：手；金额 = 量 × 当天没复权的开盘价。周线以上取这一段的头一天
  if (st.needa && !g.min && !g.fs && 'AEC'.includes(kd) && st.tf !== '5' && st.tf !== '60') {
    const jm = []; d.jw = () => g.i0.some(i => st.xav(i) === undefined);
    d.jv = k => { g.ja = 1; st.needa(); return jm[k] = jm[k] || g.i0.map((i, x) => { const v = st.xav(i); return v === null || v === undefined ? N : k ? v * u * g.o[x] / (st.bars[i][21] || 1) : v; }); };
  }
  // 大盘、行业：按当前周期把日线合起来
  const COL = { o: 0, h: 1, l: 2, c: 3, v: 4, a: 5, up: 6, dn: 7, m0: 8, m1: 9, m2: 10, m3: 11, ho: 12, hh: 13, hl: 14, hc: 15 }, mem = {};
  d.x = k => { if (mem[k]) return mem[k]; if (!'AECI'.includes(kd)) throw Error('这个品种没有对应的大盘'); if (g.min || st.tf === '5' || st.tf === '60') throw Error('大盘数据只有日线以上，换到日线看'); const X = st.xi; if (!X) { const e = Error('正在取大盘数据…'); e.need = 1; throw e; } const j = COL[k], md = /^(v|a|m\d)$/.test(k) ? 's' : /^h?h$/.test(k) ? 'h' : /^h?l$/.test(k) ? 'l' : /^h?o$/.test(k) ? 'o' : 'c'; let any = 0;
    const r = g.i0.map((x, i) => { let v = N; for (let y = x; y <= g.i1[i]; y++) { const w = X[y]; if (!w || w[j] === null || w[j] === undefined) continue; const q = w[j]; any = 1; if (v !== v) v = q; else if (md === 's') v += q; else if (md === 'h') v = Math.max(v, q); else if (md === 'l') v = Math.min(v, q); else if (md === 'c') v = q; } return v; });
    if (!any) throw Error(k[0] === 'h' && k.length === 2 ? '没有行业指数数据（隐藏名称时不显示）' : k === 'up' || k === 'dn' ? '涨跌家数只有 2021 年 8 月以后的' : k[0] === 'm' ? '市场成交额只有近几年的' : '这段时间没有大盘数据'); return mem[k] = r; };
  return d;
};
// 同一个公式里既有额又有量，才用复权口径的额，算出来的成本价才对得上图
T.pick = (d, t) => Object.assign(Object.create(d), { a: /\bAMO(UNT)?\b/i.test(t) && /\bV(OL)?\b/i.test(t) ? d.adj : d.raw });
G.TDX = T;
})(typeof window === 'undefined' ? module.exports : window);
