// 自动短线复盘：收盘后把盘面、题材、昨晚的提示、自己的操作、明天怎么做一次写完
(function (G) {
'use strict';
const Q = G.GQ, { $, esc, pct, day, api, toast } = Q, W = Q.wx, { p0, p1, TI } = W;
const tx = h => String(h).replace(/<[^>]+>/g, ''), sgn = (a, b) => a === null || b === null || a === undefined || b === undefined ? 0 : Math.sign(+(a - b).toFixed(4)), bn = b => b > 1 ? b + ' 板' : '首板', names = (L, n) => L.slice(0, n).join('、') + (L.length > n ? ' 等' : ''), hm = m => { const x = !m ? 565 : m <= 120 ? 570 + m : 660 + m; return (x / 60 | 0) + ':' + String(x % 60).padStart(2, '0'); };
const at = x => String(x.when || (x.t ? new Date(x.t * 1000 + 288e5).toISOString() : '')).slice(0, 10).replace(/-/g, ''), old = (h, d) => { const s = W.rel(h, d); return s === h && !/明天|昨晚/.test(h) || d === W.bj() ? s : s.replace(/明天/g, '第二天').replace(/第二天第二天/g, '第二天').replace(/昨晚/g, '前一晚'); };

/* r 当天的盘面，p 前一天的盘面（带今天的对照），P 交易计划，D 实盘日记，S 封板时间 → [[标题, [一句一句]]]。没有的数据就不写，不编 */
Q.recapOf = (r, p, P, D, S) => {
  const m = r.mood, t = m.now, w = m.was, out = [], fb = z => z.up + z.zha ? z.up / (z.up + z.zha) : null, tip = r.sheet && r.sheet.tip, oc = z => z.ret === null || z.gap === null || z.gap === undefined ? null : (1 + z.ret) / (1 + z.gap) - 1;
  // 结论
  if (w) { const K = [sgn(t.up, w.up), sgn(w.down, t.down), sgn(fb(t), fb(w)), sgn(t.ret, w.ret), sgn(t.lret, w.lret)], s = K.reduce((a, b) => a + b, 0), N = ['涨停家数', '跌停家数', '封板率', '昨天涨停股的表现', '昨天连板股的表现'], g = N.filter((_, i) => K[i] > 0), b = N.filter((_, i) => K[i] < 0);
    out.push(['结论', ['情绪' + (r.cyc ? '「' + r.cyc.c + '」，' : '') + '比昨天' + (s >= 3 ? '明显变强' : s > 0 ? '强一点' : s === 0 ? '差不多' : s > -3 ? '弱一点' : '明显变弱') + '。' + (g.length ? '变好的：' + g.join('、') + '。' : '') + (b.length ? '变差的：' + b.join('、') + '。' : ''), tip && tip.f ? '明天' + ['偏积极', '一般', '谨慎', '风险大'][tip.g] + '，仓位最多 ' + p0(tip.cap) + '。' : ''].filter(Boolean)]); }
  // 盘面
  const i = r.ix, z = oc(t), A = [i ? '上证 ' + pct(i.c, 2) + (i.a ? '，沪深成交 ' + (i.a / 1e4).toFixed(2) + ' 万亿' : '') + '，比昨天 ' + p1(i.v) + '。上涨 ' + t.rise + ' 只，下跌 ' + t.fall + ' 只。' : '', '涨停 ' + t.up + (w ? '（昨天 ' + w.up + '）' : '') + '，跌停 ' + t.down + (w ? '（' + w.down + '）' : '') + '，炸板 ' + t.zha + (w ? '（' + w.zha + '）' : '') + '，封板率 ' + p0(fb(t)) + (w ? '（' + p0(fb(w)) + '）' : '') + '。'];
  A.push('赚钱效应：昨天涨停的今天平均 ' + p1(t.ret) + (z === null ? '' : '，开盘就追进去大约 ' + p1(z)) + '；昨天连板的 ' + (t.lret === null ? '没有' : p1(t.lret)) + '。');
  A.push('亏钱效应：昨天炸板的今天平均 ' + (t.zret === null ? '没有' : p1(t.zret)) + '，从最高点回落 12% 以上的 ' + t.dd + ' 只' + (r.dd.length ? '，回落最多的是 ' + r.dd.slice(0, 3).map(x => x.n).join('、') : '') + '。'); out.push(['盘面', A.filter(Boolean)]);
  // 高度
  const B = [['一板', '二板', '三板', '四板', '五板以上'].map((n, j) => n + ' ' + t.lad[j]).join('，') + '。'], k = r.kings; if (k.length) B.push('昨天最高的 ' + k[0].p + ' 板：' + k.slice(0, 4).map(x => x.n + (x.b ? '晋级 ' + x.b + ' 板' : (x.hit ? '炸板 ' : '断板 ') + p1(x.chg))).join('，') + '。' + (k.some(x => x.b) ? '高度还在往上走。' : '高度断了，' + (t.top ? '现在最高 ' + t.top + ' 板。' : '')));
  const jl = [1, 2, 3].filter(j => t.lr[j] !== null && t.lr[j] !== undefined).map(j => ['', '一进二', '二进三', '三进四'][j] + ' ' + p0(t.lr[j]) + (m.lr[j] ? '（' + m.lr[j] + '）' : '')); if (jl.length) B.push('连板率：' + jl.join('，') + '。括号里是和之前 250 天比。'); out.push(['连板高度', B]);
  // 题材
  const T = r.g.filter(x => x.n !== '其他'), top = x => x.L.slice().sort((a, b) => b.b - a.b || b.bn - a.bn)[0], good = T.filter(x => x.rk && x.rk.q === 2), use = (good.length ? good : T.filter(x => x.rk && x.rk.q)).slice(0, 4), C = use.map(x => { const l = top(x), a = x.n5 && x.n5.length > 1 ? x.n5[x.n5.length - 2] : null, s = S && S[l.i] && S[l.i].s; return '「' + x.n + '」' + ['弱', '中', '强'][x.rk.q] + '：涨停 ' + x.L.length + ' 只' + (x.hot > 1 ? '，热了 ' + (x.hot > 9 ? '10 天以上' : x.hot + ' 天') : '，今天刚热') + (a === null ? '' : x.L.length > a ? '，比昨天多' : x.L.length < a ? '，比昨天少' : '') + '。领头 ' + l.n + '（' + bn(l.b) + (s ? '，' + hm(s[0]) + ' 封' + (s[1] ? '，开过 ' + s[1] + ' 次' : '') : '') + '）' + (x.zha ? '，炸板 ' + x.zha + ' 只' : '') + '。'; });
  if (!good.length) C.unshift('今天没有强的题材，没有明确主线。'); if (p && p.g) { const off = p.g.filter(x => x.n !== '其他' && x.rk && x.rk.q === 2 && ((T.find(y => y.n === x.n) || { L: [] }).L.length * 2 <= x.L.length)).map(x => '「' + x.n + '」'); if (off.length) C.push('退下去的：' + names(off, 4) + '，昨天还强，今天涨停少了一半以上。'); } out.push(['题材', C]);
  // 昨晚的提示
  const c = p && p.chk; if (c && c.state === 'ok' && c.d === r.d && c.done !== false) { const E = [], nm = y => (p.sheet.L.find(x => x.i === y.i) || {}).n, pt = p.sheet.tip, q = [0, 1, 2].map(j => c.L.filter(y => y.t === j && nm(y)));
    if (c.m !== null) E.push('昨天涨停的整体开 ' + p1(c.m) + '，' + TI[c.mt] + '。'); if (pt && pt.f && z !== null) E.push('昨晚的提示是「' + ['偏积极', '一般', '谨慎', '风险大'][pt.g] + '」，今天开盘追涨停股大约 ' + p1(z) + '，' + (pt.g === 1 ? '这一档不分对错。' : (pt.g === 0) === (z > 0) ? '说对了。' : '说错了。'));
    [[2, '超预期'], [0, '不及预期']].forEach(([j, n]) => { if (q[j].length) { const u = q[j].filter(y => y.b); E.push(n + ' ' + q[j].length + ' 只，又涨停 ' + u.length + ' 只：' + names(q[j].map(y => nm(y) + '开 ' + p1(y.g) + (y.c === null ? '' : ' 收 ' + p1(y.c))), 4) + '。'); } }); if (E.length) out.push(['昨晚的判断对不对', E]); }
  // 我的操作：从日记和计划里认
  const F = [], M = D.filter(x => at(x) === String(r.d) && x.sid), my = P.filter(x => x.chk && x.chk.d === r.d && x.sp), px = P.filter(x => !x.sp && !x.sheet && x.sid && x.act !== '卖出' && at(x) === String(r.d)), pos = {}; const ord = D.filter(x => x.sid && +x.qty && +x.price && at(x)).sort((a, b) => String(a.when) < String(b.when) ? -1 : String(a.when) > String(b.when) ? 1 : a.iid - b.iid); let bad = 0;
  for (const x of ord) { const h = pos[x.sid] = pos[x.sid] || { q: 0, c: 0 }, n = +x.qty, v = +x.price; if (x.side === '买入') { h.c = (h.c * h.q + v * n) / (h.q + n); h.q += n; } else { x._r = h.q ? v / h.c - 1 : null; h.q = Math.max(0, h.q - n); } }
  for (const x of M) { const pl = my.find(y => y.sid === x.sid); if (x.side === '买入') { const no = !pl && !x.plan && !px.some(y => y.sid === x.sid), of = pl && !pl.chk.fit; bad += no || of ? 1 : 0; F.push('买 ' + x.sidn + ' ' + x.price + (no ? '：不在计划里，临时买的。' : of ? '：开盘 ' + p1(pl.chk.o) + ' 不在计划范围里，按计划该放弃。' : '：按计划买的。')); } else F.push('卖 ' + x.sidn + ' ' + x.price + (x._r === null || x._r === undefined ? '' : '：' + (x._r > 0 ? '赚 ' : '亏 ') + (Math.abs(x._r) * 100).toFixed(1) + '%（没算手续费）') + '。'); }
  for (const y of my) if (!M.some(x => x.sid === y.sid)) F.push('计划买 ' + y.sidn + '：' + (y.chk.o === undefined || y.chk.o === null ? '没有开盘' : '开 ' + p1(y.chk.o) + '，' + (y.chk.fit ? '在范围里' : '不在范围里，该放弃')) + (y.chk.c === undefined || y.chk.c === null ? '' : '，收 ' + p1(y.chk.c)) + '；' + (y.done || '日记里没有买进') + '。');
  for (const y of px) if (!M.some(x => x.sid === y.sid)) F.push('计划里的 ' + y.sidn + '：' + (y.done || '日记里没有买卖') + '。');
  if (M.some(x => x.side === '买入')) F.push(bad ? '有 ' + bad + ' 笔没照计划，最该改的就是这个。' : '买入都照计划做了。'); if (!F.length) F.push('实盘日记和交易计划里都没有这天的记录。记了以后，这里会自动对照有没有照计划做。'); out.push(['我的操作', F]);
  // 明天
  const H = []; if (tip && tip.f) { H.push(W.TPD[tip.g] + '，仓位不超过 ' + p0(tip.cap) + '。'); const v = tx(W.wayS(tip)).trim(); if (v) H.push(v + (/[。；]$/.test(v) ? '' : '。')); tip.L.slice(0, 4).forEach(x => H.push((x[0] > 0 ? '有利：' : '风险：') + tx(x[1]) + '。')); }
  if (r.sheet && r.sheet.L.length) { H.push('盯这几只：' + r.sheet.L.filter(x => x.e).slice(0, 5).map(x => x.n + '（' + (x.b ? bn(x.b) + '，' : '') + '开 ' + p1(x.e.lo) + '～' + p1(x.e.hi) + ' 算正常）').join('，') + '。'); const a = r.sheet.mass; if (a) H.push('9:25 先看整体：涨停股平均开得低于 ' + p1(a.lo) + '，说明接力弱，新的先不买；高于 ' + p1(a.hi) + ' 是强，但不在计划范围外追高。'); }
  if (H.length) out.push(['明天怎么做', H]); return out;
};
const MY = '【我的补充】', plain = (L, d) => old(L.map(([h, a]) => '【' + h + '】\n' + a.join('\n')).join('\n\n'), d);

let on = 0;
Q.recap = async r => { if (on) return; on = 1; try {
  await Q.modal('自动短线复盘' + (r ? '　' + day(r.d) : ''), '<div id="rcp"><div class="empty"><span class="spin"></span><p>正在写，要几秒</p></div></div>', [['存进复盘笔记', async m => { if (!m._L) return undefined; const i = r.ix, N = (await api('items', { kind: 'note' }, 1)).rows, old = N.find(x => x.auto === r.d), my = old && String(old.text || '').split(MY)[1] || '\n', d = Object.assign({}, old, { auto: r.d, title: day(r.d) + ' 短线复盘', mkt: i ? i.c > .003 ? '上涨' : i.c < -.003 ? '下跌' : '震荡' : '震荡', text: plain(m._L, r.d) + '\n\n' + MY + my }), id = old && old.iid; delete d.iid; delete d.t; await api('items', { kind: 'note', act: 'save', iid: id, data: d }); toast(old ? '更新了这天的复盘，你补充的话还在' : '存好了，在「复盘笔记」里，可以接着补充'); return true; }, 'p']], { cls: 'wide', init: async m => { const b = $('footer .p', m); b.disabled = true; try {
    if (!r) { r = await api('wind', {}, 1); if (!r.ok) throw Error('每天的涨停档案还在整理，好了再来'); const h = $('header', m); h.firstChild.textContent = '自动短线复盘　' + day(r.d); }
    const lead = r.g.filter(x => x.n !== '其他').slice(0, 8).map(x => x.L.slice().sort((a, b) => b.b - a.b || b.bn - a.bn)[0].i), no = () => null, [p, P, D, S] = await Promise.all([r.prev ? api('wind', { d: r.prev }, 1).catch(no) : null, api('items', { kind: 'plan' }, 1).then(x => x.rows), api('items', { kind: 'diary' }, 1).then(x => x.rows), lead.length ? api('wind', { act: 'seal', d: r.d, L: lead }, 1).catch(no) : null]);
    if (!m.isConnected) return; m._L = Q.recapOf(r, p && p.ok ? p : null, P, D, S); $('#rcp', m).innerHTML = old(m._L.map(([h, a]) => '<section class="rcs"><h4>' + h + '</h4>' + a.map(x => '<p>' + esc(x) + '</p>').join('') + '</section>').join(''), r.d) + '<p class="sub">都是按当天数据自动写的，历史统计不是预测。</p>'; b.disabled = false;
  } catch (e) { if (m.isConnected) $('#rcp', m).innerHTML = '<div class="empty">没写成：' + esc(e.message) + '</div>'; } } }); } finally { on = 0; } };
})(window);
