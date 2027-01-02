// 进软件前的两道门：有新版本先更新，用过功能以后再请用公众号登录。规则在 gq/gate.py
(function (G) {
'use strict';
const Q = G.GQ, { $, esc, api, toast } = Q; let box = null, st = null, last = 0;
const copy = Q.copy = async t => { let ok = false; try { await navigator.clipboard.writeText(t); ok = true; } catch (e) { const i = document.createElement('textarea'); i.value = t; (box || document.body).append(i); i.select(); ok = document.execCommand('copy'); i.remove(); } toast(ok ? '已复制' : '没有复制成功，请手动输入', !ok); return ok; };
// 门开着时，后面的页面点不到，快捷键也不起作用
const shut = on => { for (const e of document.body.children) if (e !== box && e.id !== 'toasts' && e.tagName !== 'SCRIPT') e.inert = on; };
addEventListener('keydown', e => { if (!box) return; e.stopImmediatePropagation(); if (!box.contains(e.target) && e.key !== 'Tab') e.preventDefault(); }, true);
const put = h => { if (!box) { box = document.createElement('div'); box.id = 'gate'; box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); document.body.append(box); } box.innerHTML = '<div class="gt">' + h + '</div>'; shut(true); };
const drop = () => { if (box) { shut(false); box.remove(); box = null; } };
Q.gated = () => !!box;

const update = s => {
  put('<h2>请先更新</h2><p>新版本 <b>' + esc(s.up.ver) + '</b> 已经发布，更新后才能继续用。你现在是 ' + esc(s.ver) + '。</p>' + (s.up.message ? '<p>' + esc(s.up.message) + '</p>' : '')
    + '<a class="btn p" href="' + esc(s.up.url) + '" target="_blank" rel="noopener">下载新版</a>' + (s.up.code ? '<button class="btn" data-c="' + esc(s.up.code) + '">复制提取码 ' + esc(s.up.code) + '</button>' : '') + '<button class="btn" data-r>已经更新，重新检查</button>'
    + '<p class="sub">' + ({ android: '下载后直接安装，不要先卸载旧版，卸载会丢训练记录。', src: '从源码运行的，拉取最新代码后重新启动。' }[s.plat] || '装好新版后重新打开，训练记录和设置都在。') + '</p>');
  box.onclick = async e => { const c = e.target.closest('[data-c]'), b = e.target.closest('[data-r]'); if (c) copy(c.dataset.c); else if (b && !b.disabled) { b.disabled = true; const r = await api('gate', { act: 'force' }, 1).catch(() => null); if (r && !r.must) location.reload(); else if (box) { b.disabled = false; toast('还是旧版 ' + s.ver + '，请装好新版再打开'); } } };
};
// 不一打开就要登录：功能页累计用满 30 秒，下次换页时才弹，不打断正在走的一局；弹过还没登录的，能看首页，再点功能还会弹
const FREE = new Set(['', 'home', 'tools', 'me', 'guide']), LONG = 3e4; let from = '', was = '', at = 0, sum = 0;
Q.toll = (n, h) => {
  if (h === was || !st) return; was = h; const f = from; if (f) sum += Date.now() - at; from = FREE.has(n) ? '' : n; at = Date.now();
  if (sum >= LONG && !st.used) { st.used = true; api('gate', { act: 'used' }, 1).catch(() => { }); }
  if (st.login && st.used && (f || from) && !box) ask();
};
const ask = async () => { const s = await login(st); st = s; if (s.must) update(s); else { drop(); at = Date.now(); toast('登录成功'); } };
Q.later = () => { if (!box || !$('[data-l]', box)) return false; drop(); from = ''; Q.go('home'); return true; };
const login = s => new Promise(done => {
  put('<h2>登录后继续使用</h2><ol><li>微信关注公众号 <b>' + esc(s.account) + '</b> <button class="btn s" type="button" data-c="' + esc(s.account) + '">复制</button></li><li>给公众号发送 <b>登录</b></li><li>把收到的验证码填在下面</li></ol><div class="gq"></div>'
    + '<form><label for="gcode">验证码</label><input id="gcode" autocomplete="one-time-code" autocapitalize="off" maxlength="12"><p class="wn" role="alert"></p><button class="btn p">登录</button></form><button class="btn" type="button" data-l>以后再说</button><p class="sub">' + (s.web ? '登录以后，训练记录跟着公众号账号走，换手机、换电脑登录还能看到。' : '只需要登录一次，以后断网也能用。训练记录只存在本机，不会上传。') + '</p>');
  const b = box, er = $('.wn', b), go = $('form button', b);
  api('gate', { act: 'qr' }, 1).then(r => { if (r.qr && b.isConnected && $('.gq', b)) $('.gq', b).innerHTML = '<img src="' + esc(r.qr) + '" width="150" height="150" alt="公众号「' + esc(s.account) + '」二维码"><small>微信扫一扫关注</small>'; }).catch(() => { });
  b.onclick = e => { const c = e.target.closest('[data-c]'); if (c) copy(c.dataset.c); else if (e.target.closest('[data-l]')) Q.later(); };
  $('form', b).onsubmit = async e => { e.preventDefault(); if (go.disabled) return; er.textContent = ''; go.disabled = true; go.textContent = '正在登录…'; try { done(await api('gate', { act: 'login', code: $('#gcode', b).value }, 1)); } catch (x) { er.textContent = x.message; } go.disabled = false; go.textContent = '登录'; };
});
// 问最新的版本要求；问不到就按上次的来，不拦人
const check = async () => { last = Date.now(); const s = await api('gate', { act: 'check' }, 1).catch(() => null); if (!s) return; st = s; if (s.must) update(s); };
Q.gate = async () => {
  st = await api('gate', {}, 1); const c = check();
  if (st.must) { update(st); await c; if (st.must) return new Promise(() => { }); drop(); }
};
document.addEventListener('visibilitychange', () => { if (st && !document.hidden && Date.now() - last > 6 * 3600e3) check(); });

// 设置页的一栏
Q.gateCard = async el => {
  const s = await api('gate', {}, 1).catch(() => null); if (!s || !el.isConnected) return;
  const draw = s => { el.innerHTML = '<div class="card"><h3>版本</h3><div class="row"><span>现在是 <b>' + esc(s.ver) + '</b></span><span class="sp"></span><button class="btn s" data-a="abo">关于和联系方式</button>' + (s.web ? '' : '<button class="btn s" data-a="gck">检查更新</button>') + '</div></div>'
    + '<div class="card"><h3>账号</h3><div class="row"><span>' + (s.user === null ? '没有登录' : '已用公众号登录' + (s.user ? '：<b>' + esc(s.user) + '</b>' : '')) + '</span><span class="sp"></span>' + (s.user === null ? '<button class="btn s p" data-a="gin">登录</button>' : '<button class="btn s" data-a="gout">退出登录</button>') + '</div><p class="sub">' + (s.web ? '训练记录、笔记和设置存在网站上，跟着登录名走，退出登录不会删。' : '训练记录、笔记和设置都存在本机，退出登录不会删。') + '</p></div>'; }; draw(s);
  return async e => { const b = e.target.closest('[data-a]'); if (!b || b.disabled) return; if (b.dataset.a === 'abo') Q.about(); else if (b.dataset.a === 'gck') { b.disabled = true; const r = await api('gate', { act: 'force' }, 1).catch(() => null); if (!el.isConnected) return; if (r) draw(r); else b.disabled = false; if (r && r.must) update(r); else toast(!r || !r.got ? '没有连上，过一会儿再试' : '已经是最新版'); }
    else if (b.dataset.a === 'gin') { await ask(); if (el.isConnected) draw(st); }
    else if (b.dataset.a === 'gout' && await Q.ask('退出登录', s.web ? '再用要重新获取验证码。训练记录留在你的登录名下，不会删。' : '再用要重新获取验证码。本机的训练记录不会删。', '退出')) { await api('gate', { act: 'logout' }); location.reload(); } };
};
})(window);
