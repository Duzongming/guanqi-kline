// 关于和联系方式：一个弹窗，「工具」最下面和「设置 → 版本和账号」里点开
(function (G) {
'use strict';
const Q = G.GQ, { $, esc } = Q;
// 发新版时要改：版本号、日期、这一版改了什么
const NEWS = ['1.6.0', '2026-12-29', ['打开就能用，用过一会儿功能后再请你用公众号登录，登录一次就行', '出了新版本，旧版要先更新才能继续用', '新增「关于和联系方式」']];
// 标签、名字、说明、链接、要不要复制按钮
const WHO = [['微信号 1', 'QvQ888688', '项目合作、反馈与交流', '', 1], ['微信号 2', 'YHY31419', '备用联系号，可直接一键复制', '', 1], ['微信公众号', '瀚萌要分享', '内容更新与品牌动态', '', 1], ['抖音号', '瀚小萌神算子', '短视频内容与日常更新', 'https://v.douyin.com/Sz9Z0OrDwhU/'],
  ['Bilibili / B站', '瀚萌要分享', 'B 站内容主页，可按账号名搜索关注', 'https://search.bilibili.com/upuser?keyword=' + encodeURIComponent('瀚萌要分享'), 1]];
const WEB = [['本软件', '短线道场', '源码、安装包、更新记录', 'https://github.com/Duzongming/guanqi-kline'], ['作者的另一个软件', '知命AI', '排盘、案例库、AI Prompt', 'https://zhimingai.xuanxueziyuan.com/app'], ['站点导航', '瀚萌网', '每日更新最新的网赚项目', 'https://hanmengwang.com/'], ['站点导航', '玄学网', '更新最新的命理预测的玄学资料', 'https://xuanxueziyuan.com/']];
const rows = L => '<div class="rw">' + L.map(([t, n, s, u, c]) => '<div class="lr"><span><small>' + t + '</small><b>' + (u ? '<a href="' + esc(u) + '" target="_blank" rel="noopener">' + n + ' ↗</a>' : n) + '</b><small>' + s + '</small></span>' + (c ? '<button class="btn s" data-cp="' + n + '" aria-label="复制 ' + n + '">复制</button>' : '') + '</div>').join('') + '</div>';
// 最近的出错记录，只放在内存里，用户自己点复制才会带上
const ER = [], note = m => { ER.unshift(new Date().toLocaleTimeString('zh-CN', { hour12: false }) + ' ' + String(m).slice(0, 300)); ER.length = Math.min(ER.length, 10); };
addEventListener('error', e => { if (e.message) note(e.message + (e.filename ? ' ' + e.filename.split('/').pop() + ':' + e.lineno : '')); }); addEventListener('unhandledrejection', e => note(e.reason && e.reason.message || e.reason));
const PF = { android: '安卓版', windows: 'Windows 版', mac: 'Mac 版', src: '源码运行' };
const diag = s => ['【短线道场 诊断信息】', '版本：' + s.ver, '平台：' + (PF[s.plat] || s.plat), '窗口：' + innerWidth + '×' + innerHeight + '，缩放 ' + devicePixelRatio, '主题：' + Q.S.theme, '页面：' + (location.hash.slice(2).split('/')[0] || 'home'), '浏览器：' + navigator.userAgent, '时间：' + new Date().toLocaleString('zh-CN', { hour12: false }),
  ER.length ? '最近的出错记录（新的在前）：\n' + ER.join('\n') : '最近没有出错记录。', '（不含训练记录、笔记和账号）'].join('\n');
Q.about = async () => {
  const s = await Q.api('gate', {}, 1).catch(() => ({ ver: NEWS[0], plat: '' })), g = $('#nav .brand svg');
  return Q.modal('关于和联系方式', '<p>短线道场用真实的历史行情练短线，也能看盘、选股和复盘。</p><h4>作者联系方式</h4>' + rows(WHO) + '<h4>站点</h4>' + rows(WEB)
    + '<h4>遇到问题</h4><p>复制诊断信息，连同你做了什么一起发给作者。里面只有版本、设备和最近的出错记录，不含训练记录、笔记和账号。</p><button class="btn" data-dg>复制诊断信息</button><h4>这一版改了什么（' + NEWS[0] + '，' + NEWS[1] + '）</h4><ul>' + NEWS[2].map(x => '<li>' + esc(x) + '</li>').join('') + '</ul>',
    [['关闭', null, 'p']], { cls: 'abo', init(m) {
      const h = $('header', m), t = document.createElement('div'); t.className = 't'; t.innerHTML = '短线道场<small>版本 ' + esc(s.ver) + '</small>'; h.firstChild.replaceWith(t); if (g) { const c = g.cloneNode(true); c.setAttribute('class', 'lgo'); h.prepend(c); }
      $('.dlg', m).setAttribute('role', 'dialog'); $('.dlg', m).setAttribute('aria-label', '关于和联系方式');
      m.addEventListener('click', async e => { const b = e.target.closest('[data-cp],[data-dg]'); if (!b) return; const w = b.textContent; if (await Q.copy(b.dataset.cp || diag(s)) && w !== '已复制') { b.textContent = '已复制'; setTimeout(() => b.textContent = w, 1800); } });
    } });
};
})(window);
