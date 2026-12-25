// 每个周期各存一套指标：conf.by = { 周期: { main, sub, fsm } }。没单独设过的周期跟着日线走。组合是存下来随时套用的一套。
(function (G) {
'use strict';
const cl = x => JSON.parse(JSON.stringify(x)), on = L => (L || []).filter(z => !z.off);
const snap = c => ({ main: cl(c.main || []), sub: cl(c.sub || []), fsm: cl(c.fsm || []) });
const put = (conf, c) => { (conf.by = conf.by || {})[c.per] = snap(c); };
const get = (conf, p) => { const B = conf.by || {}; return B[p] || p !== 'fs' && B.d || null; };
const load = (conf, c) => { const q = get(conf, c.per); if (q) Object.assign(c, cl(q)); return c; };
const seed = conf => { if (!conf.by) for (const c of conf.cells) if (!(conf.by || {})[c.per]) put(conf, c); };
const sw = (conf, c, p) => { seed(conf); if (c.per === p) return c; c.per = p; return load(conf, c); };
// 不在屏幕上的周期也能设：给一份临时的，改完 put 回去
const ghost = (conf, p, c) => Object.assign({ per: p }, cl(get(conf, p) || snap(c)));
// 副图窗口数：少了就把后面的收起来，再加回来还是原来那几个；不够就补常用的
const count = (L, n, def) => { on(L).slice(n).forEach(z => { z.off = 1; }); for (const z of L) if (z.off && on(L).length < n) delete z.off; for (const k of def) if (on(L).length < n && !L.some(z => z.k === k)) L.push({ k }); return L; };
// 把第几个窗口换成另一个指标；它已经在别的窗口里就两个对调
const swap = (L, a, b) => { const i = L.findIndex(z => z.k === a), j = L.findIndex(z => z.k === b); if (i < 0 || a === b) return L; if (j >= 0 && !L[j].off) { [L[i], L[j]] = [L[j], L[i]]; return L; } const q = j >= 0 ? L[j] : { k: b }; delete q.off; L[i] = q; if (j >= 0) L.splice(j, 1); return L; };
// 分时的副图：成交量和 MACD 常驻。没有就补在最前；放不下那么多窗口（最多 cap 个）时它俩排到前面，先收别的。自己关掉的不管。动过返回 true
const PIN = ['VOL', 'MACD'];
const pin = (L, cap) => { const was = JSON.stringify(L); PIN.slice().reverse().forEach(k => { if (!L.some(z => z.k === k)) L.unshift({ k }); }); if (PIN.some(k => on(L).findIndex(z => z.k === k) >= cap)) { const p = z => PIN.includes(z.k) ? PIN.indexOf(z.k) : 9; L.sort((a, b) => p(a) - p(b)); } return JSON.stringify(L) !== was; };
const pack = (n, c) => { const fs = c.per === 'fs' ? 1 : 0; return { n, fs, main: cl(on(fs ? c.fsm : c.main)), sub: cl(on(c.sub)) }; };
const use = (c, q) => { c[c.per === 'fs' ? 'fsm' : 'main'] = cl(q.main); c.sub = cl(q.sub); return c; };
const same = (c, q) => { const w = pack(q.n, c); return w.fs === (q.fs ? 1 : 0) && JSON.stringify([w.main, w.sub]) === JSON.stringify([q.main, q.sub]); };
G.IP = { put, get, load, seed, sw, ghost, count, swap, pin, pack, use, same };
})(typeof window === 'undefined' ? module.exports : window);
