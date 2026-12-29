// 数据新旧：隔一会问一次每样数据到哪天了，有新的就刷新正在看的页面；点「行情…」能看明细、马上更新
(function (G) {
'use strict';
const Q = G.GQ, { $, $$, esc, day, api } = Q, md = d => d ? day(d).slice(5) : '没有';
let R = null, tm = 0, busy = false, dlg = null, chip = null;
const NAME = ['日线行情', '集合竞价', '集合竞价', '涨停档案', '龙虎榜'], AUTO = ['wind', 'open', 'node', 'signals', 'watch', 'plan', 'wave', 'pred'];
const run = () => R && R.L.find(x => x.run), get = k => R.L.find(x => x.k === k), bad = () => R && !run() && R.L.find(x => x.err && x.want);
const text = () => { if (!R) return '行情…'; const r = run(), b = bad(); return r ? '正在更新' + r.n + ' ' + Math.round(r.p * 100) + '%' : b ? b.n + '没更新成功' : '行情 ' + md(get('day').d) + ' · 竞价 ' + md(get('auc').d); };
Q.frs = () => '<button class="frs" data-frs title="看每样数据更新到哪天">' + esc(text()) + '</button>';
const list = m => { $('#frl', m).innerHTML = !R ? '正在看…' : '<table class="trd frt">' + R.L.map(x => '<tr><th>' + x.n + '</th><td><b>' + (x.d ? day(x.d) : '没有') + '</b></td><td>' + (x.run ? '正在取 ' + Math.round(x.p * 100) + '%' : x.err && x.want ? '<span class="dn">没成功：' + esc(x.err) + '</span>' : x.want ? '等着取' : '最新') + '<div class="sub">' + x.say + '</div></td></tr>').join('') + '</table>'; };
const paint = () => { $$('.frs').forEach(b => { b.textContent = text(); b.classList.toggle('run', !!run()); b.classList.toggle('bad', !!bad()); }); if (dlg && dlg.isConnected) list(dlg); };
const beat = async act => {
  clearTimeout(tm); tm = 1; while (busy) { if (!act) return; await new Promise(r => setTimeout(r, 100)); } busy = true; let r = null;
  try { r = await api('pulse', { act }, 1); } catch (e) { } busy = false;
  if (r) { const old = R; R = r; paint(); const c = old ? r.k.findIndex((v, i) => v > old.k[i]) : -1; if (c >= 0) fresh(c); }
  tm = setTimeout(beat, document.hidden ? 60000 : dlg && dlg.isConnected ? 1500 : run() ? 3000 : R && (R.on || R.L.some(x => x.want)) ? 8000 : 30000);
};
// 有新的了：正在看的页面跟着刷新。开着弹窗、在打字、已经往下看的，不打断，给个按钮
const fresh = c => {
  const n = location.hash.slice(2).split('/'), go = Q.onfresh || (n.length === 1 && AUTO.includes(n[0]) ? Q.render : null), t = c === 1 ? md(R.k[1]) + ' 的集合竞价到了' : c === 2 ? '集合竞价的逐笔明细补好了' : NAME[c] + '更新到 ' + md(R.k[c]);
  if (!go) { if (['home', 'tools', ''].includes(n[0])) Q.toast(t); return; }
  if (!Q.mods.length && $('#page').scrollTop < 250 && !/INPUT|TEXTAREA|SELECT/.test((document.activeElement || {}).tagName)) { Q.toast(t); go(); return; }
  if (chip) chip.remove();
  const at = location.hash, b = chip = document.createElement('button'); b.className = 'btn p frc'; b.textContent = t + '，点这里刷新';
  b.onclick = () => { b.remove(); if (location.hash === at) go(); }; document.body.append(b);
};
addEventListener('hashchange', () => { if (chip) chip.remove(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden && R) beat(); });
document.addEventListener('click', e => { if (!e.target.closest('[data-frs]')) return; Q.modal('数据更新到哪天', '<div id="frl"></div><p class="sub">开着程序会到点自己取；关着时错过的，下次打开马上补。周末和节假日没有新的。</p>', [['关闭', null], ['现在检查更新', async () => { await beat('go'); }, 'p']], { cls: 'sm', init(m) { dlg = m; list(m); beat(); } }); });
Q.beaton = () => { if (!tm) beat(); };
})(window);
