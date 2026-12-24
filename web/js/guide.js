// 使用教程：正文在 guide.md，# 开头的是一篇，这里只管排版
(function (G) {
'use strict';
const Q = G.GQ, { esc } = Q, { wrap, hd } = Q.tl; let txt = '';
const line = s => esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/\[([^\]]+)\]\((#\/[a-z0-9/]+)\)/g, '<a href="$2">$1</a>');
const html = L => {
  let o = '', k = ''; const sh = x => { if (k !== x) { o += (k ? '</' + k + '>' : '') + (x ? '<' + x + '>' : ''); k = x; } };
  for (let i = 0; i < L.length; i++) {
    const s = L[i].trim(); let m;
    if (!s) sh('');
    else if (m = /^(#{2,3}) (.+)/.exec(s)) { sh(''); o += m[1].length === 2 ? '<h3>' + line(m[2]) + '</h3>' : '<h4 class="gh">' + line(m[2]) + '</h4>'; }
    else if (s[0] === '|') {
      sh(''); const T = []; for (; i < L.length && L[i].trim()[0] === '|'; i++) T.push(L[i].trim().slice(1, -1).split('|').map(x => x.trim())); i--;
      o += '<div class="tw"><table class="trd gdt">' + T.filter((r, j) => j !== 1).map((r, j) => '<tr>' + r.map(x => j ? '<td>' + line(x) + '</td>' : '<th>' + line(x) + '</th>').join('') + '</tr>').join('') + '</table></div>';
    }
    else if (m = /^- (.+)/.exec(s)) { sh('ul'); o += '<li>' + line(m[1]) + '</li>'; }
    else if (m = /^\d+\. (.+)/.exec(s)) { sh('ol'); o += '<li>' + line(m[1]) + '</li>'; }
    else { sh(''); o += '<p>' + line(s) + '</p>'; }
  }
  sh(''); return o;
};
Q.R.guide = async (el, at) => {
  if (!txt) { const r = await fetch('guide.md'); if (!r.ok) throw Error('教程没有打开，请重启程序再试'); txt = await r.text(); }
  const P = txt.replace(/\r/g, '').split(/^# /m).slice(1).map(x => { const [t, ...b] = x.split('\n'); return { t: t.trim(), b }; }), n = Math.max(0, Math.min(P.length - 1, (+at || 1) - 1));
  if (!el.isConnected) return;
  el.innerHTML = wrap(hd('使用教程', '第一次用看第一篇；做短线的看后面几篇。') + '<div class="chips gdc">' + P.map((p, i) => '<a href="#/guide/' + (i + 1) + '"' + (i === n ? ' class="on"' : '') + '>' + esc(p.t) + '</a>').join('') + '</div><div class="card gd">' + html(P[n].b) + '</div><div class="row gdn">' + (n ? '<a class="btn" href="#/guide/' + n + '">上一篇</a>' : '') + '<span class="sp"></span>' + (n < P.length - 1 ? '<a class="btn p" href="#/guide/' + (n + 2) + '">下一篇：' + esc(P[n + 1].t) + '</a>' : '') + '</div>');
};
})(window);
