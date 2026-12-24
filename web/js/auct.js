// 集合竞价：每个交易日 9:25 后自动下载的全部 A 股，按高开、抢筹、昨日涨停等分开看
(function (G) {
'use strict';
const Q = G.GQ, { $, $$, esc, num, cl, day, api } = Q, T = Q.tl, { wrap, hd, chips } = T;
const TAB = [['zt', '昨日涨停'], ['qiang', '抢筹'], ['up', '高开'], ['dn', '低开'], ['watch', '自选']], SAY = { zt: '昨天涨停的，今天竞价开成什么样。', qiang: '高开 2% 以上，竞价量到了昨天全天的 5%，最后剩的是买单。', up: '高开 3% 以上。', dn: '低开 3% 以上。', watch: '自选里的股票。' };
const wan = v => v >= 1e8 ? (v / 1e8).toFixed(2) + '亿' : v >= 1e4 ? Math.round(v / 1e4) + '万' : Math.round(v), sg = v => (v > 0 ? '+' : '') + v.toFixed(2) + '%';
// 每行是 [sid, 名称, 价, 涨幅%, 量占昨天%, 成交额, 剩余占成交%（正买负卖）, 量准不准, 昨天几连板, 行业]
Q.R.auct = async el => {
  const f = Q.af = Q.af || { k: 'zt', sort: -1 }; let d = null, dead = false, cur = null, tm = 0, seq = 0;
  const get = q => api('aucday', Object.assign({ k: f.k, date: d && d.date !== d.dates[0] ? d.date : undefined }, q), 1);
  const load = async q => { const r = await get(q); if (dead) return; d = r; draw(); tick(); };
  const say = () => d.st.run ? '正在下载 ' + day(d.st.want) + ' 的竞价 ' + (d.st.p * 100).toFixed(0) + '%' : d.st.err ? '没下载成功：' + esc(d.st.err) + ' <button class="lk" data-a="go">再试</button>' : d.st.want ? day(d.st.want) + ' 的还没下载 <button class="lk" data-a="go">现在下载</button>' : '';
  const tick = () => { clearTimeout(tm); tm = setTimeout(async () => { const n = d.dates.length ? d.dates[0] : 0, t = d.t, r = await get().catch(() => null); if (dead) return; if (r) { if ((r.dates[0] || 0) !== n || r.t !== t || !!r.zw !== !!d.zw) { d = r; draw(); if ((r.dates[0] || 0) !== n) Q.toast(day(r.dates[0]) + ' 的竞价下载好了'); } else { d.st = r.st; const s = $('#aus', el); if (s) s.innerHTML = say(); } } tick(); }, d.st.run || d.zw ? 1500 : 15000); };
  const body = async (h, s) => { const n = ++seq; h.innerHTML = '<div class="empty">正在取竞价…</div>'; const r = await api('aucone', { sid: s, date: d.date }, 1).catch(e => ({ e: e.message })); if (n !== seq || !h.isConnected) return; if (r.e) h.innerHTML = '<div class="empty">' + esc(r.e) + '</div>'; else Q.aufig(h, r); };
  const show = s => { const x = d.rows.find(z => z[0] === s), h = $('#ac', el); if (!x) return; cur = s; $$('tr[data-s]', el).forEach(t => t.classList.toggle('on', t.dataset.s === s)); const t = '<b>' + esc(x[1]) + '</b><span class="sub">' + s.slice(2) + (x[9] ? ' · ' + esc(x[9]) : '') + '</span>';
    if (h && h.offsetParent) { $('#at', el).innerHTML = t + '<span class="sp"></span><button class="btn s" data-g="' + s + '">个股页</button>'; body(h, s); return true; } };
  const pop = s => { const x = d.rows.find(z => z[0] === s); Q.modal(esc(x[1]) + ' ' + day(d.date), '<div class="auc" id="am"></div>', [['关闭', null], ['个股页', () => { Q.go('stock/' + s); }, 'p']], { init(m) { requestAnimationFrame(() => body($('#am', m), s)); } }); };
  const draw = () => {
    const at = d.dates.indexOf(d.date), val = x => x[f.sort] === null ? -1e9 : x[f.sort], L = f.sort < 0 ? d.rows : d.rows.slice().sort((a, b) => f.k === 'dn' && f.sort === 3 ? val(a) - val(b) : val(b) - val(a)), h = (i, t) => '<th data-so="' + i + '" class="so">' + t + (f.sort === i ? '↓' : '') + '</th>';
    el.innerHTML = wrap(hd('集合竞价', '交易日 9:25 后自动下载，15:00 收盘后自动补当天日线。', d.dates.length ? '<span class="dn2"><button class="btn" data-day="1" title="前一天"' + (at < d.dates.length - 1 ? '' : ' disabled') + '>‹</button><select id="ad" aria-label="日期">' + d.dates.map(x => '<option' + (x === d.date ? ' selected' : '') + ' value="' + x + '">' + day(x) + '</option>').join('') + '</select><button class="btn" data-day="-1" title="后一天"' + (at > 0 ? '' : ' disabled') + '>›</button></span>' : '')
      + '<div class="card"><div class="row">' + chips('k', TAB.map(([k, t]) => [k, t, d.n && !(k === 'zt' && d.zw) ? d.n[k] : undefined]), f.k) + '<span class="sp"></span><span class="sub" id="aus">' + say() + '</span></div><p class="sub" style="margin:8px 0 0">' + SAY[f.k] + '</p></div>'
      + (!d.dates.length ? '<div class="card empty">还没有下载过竞价</div>' : '<div class="wl sig"><div class="card"><div class="tw"><table><tr><th>股票</th>' + h(3, '竞价') + h(4, '量占昨天') + h(6, '剩余') + '</tr>' + (L.map(x => '<tr class="hv" data-s="' + x[0] + '"><td>' + esc(x[1]) + (x[8] ? ' <span class="pill up">' + (x[8] > 1 ? x[8] + '连板' : '首板') + '</span>' : '') + '<div class="sub">' + x[0].slice(2) + (x[9] ? ' · ' + esc(x[9]) : '') + '</div></td><td class="' + cl(x[3]) + '">' + sg(x[3]) + '<div class="sub">' + num(x[2]) + '</div></td><td>' + (x[4] === null ? '--' : (x[7] ? '' : '约 ') + x[4].toFixed(1) + '%') + '<div class="sub">' + wan(x[5]) + '</div></td><td class="' + cl(x[6] || 0) + '">' + (x[6] ? (x[6] > 0 ? '买 ' : '卖 ') + Math.abs(x[6]).toFixed(0) + '%' : '--') + '</td></tr>').join('') || '<tr><td colspan="4" class="empty">' + (f.k === 'zt' && d.zw ? '正在算昨天涨停的，要一分钟左右，算完自动显示' : '这一天没有') + '</td></tr>') + '</table></div><p class="sub">' + L.length + ' 只' + (d.more ? '，只列前 ' + L.length + ' 只，共 ' + d.more + ' 只' : '') + '。量占昨天：竞价成交量和昨天全天的比，下面是成交额。剩余是没成交的单子和成交量的比。' + (d.live ? '' : '带「约」的是最后一次撮合的量，点开看到的是准的。') + '</p></div><div class="card rt"><div class="row" id="at"></div><div class="auc" id="ac"></div></div></div>'));
    const k = L.find(x => x[0] === cur) || L[0]; if (k) show(k[0]);
  };
  await load();
  el.onclick = async e => { let b; if (b = e.target.closest('[data-ch] button')) { f.k = b.dataset.v; f.sort = -1; load(); } else if (b = e.target.closest('[data-day]')) load({ date: d.dates[d.dates.indexOf(d.date) + +b.dataset.day] }); else if (b = e.target.closest('[data-so]')) { const i = +b.dataset.so; f.sort = f.sort === i ? -1 : i; draw(); } else if (b = e.target.closest('[data-g]')) Q.go('stock/' + b.dataset.g); else if (e.target.closest('[data-a=go]')) load({ act: 'go' }); else if (b = e.target.closest('tr[data-s]')) { if (!show(b.dataset.s)) pop(b.dataset.s); } };
  el.onchange = e => { if (e.target.id === 'ad') load({ date: +e.target.value }); };
  return () => { dead = true; seq++; clearTimeout(tm); el.onclick = el.onchange = null; };
};
})(window);
