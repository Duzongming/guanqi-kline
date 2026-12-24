// 龙虎榜：图上标点，点开看买卖席位。训练里只有收盘以后才拿得到当天的榜
(function (G) {
'use strict';
const Q = G.GQ, { $, esc, api } = Q, KIND = { j: '机构', h: '沪股通', s: '深股通' };
const wan = v => { const a = Math.abs(v); return a >= 1e8 ? (v / 1e8).toFixed(2) + '亿' : a >= 1e4 ? Math.round(v / 1e4) + '万' : String(Math.round(v)); }, sg = v => (v > 0 ? '+' : '') + wan(v), cl = v => v > 0 ? 'up' : v < 0 ? 'dn' : '';
// 营业部名字写短：去掉公司全称和「证券营业部」这些每家都有的字
const short = n => n.replace(/(股份有限公司|有限责任公司|有限公司)/g, '').replace(/(证券)?营业部$/, '').replace(/^东方财富证券/, '东财').replace(/^(中国)?(.{2,6}?)证券(?=.)/, '$1$2') || n;
// 买卖两边会重复列同一家，合起来算的时候只算一次
const uni = q => { const s = new Set(); return q.B.concat(q.S).filter(r => { const k = r[0] + '/' + r[1] + '/' + r[2]; return s.has(k) ? false : s.add(k); }); };
const sums = q => { const U = uni(q), f = t => U.filter(r => t.includes(r[3] || '-')), g = (n, L) => L.length ? { n, c: L.length, v: L.reduce((a, r) => a + r[1] - r[2], 0) } : null; return [g('机构', f('j')), g('北向', f('hs')), g('营业部', f('-'))].filter(Boolean); };
const span = q => q.d === 1 ? '当天' : q.d === 3 ? '几天合计' : '异动期合计';

function table(t, L, buy) {
  const mx = Math.max(1, ...L.map(r => Math.max(r[1], r[2])));
  return '<table><tr><th>' + t + '</th><th>买</th><th>卖</th><th>净买</th></tr>' + (L.map(r => { const v = r[1] - r[2]; return '<tr><td title="' + esc(r[0]) + '"><i class="bar ' + (buy ? 'b' : 's') + '" style="width:' + (buy ? r[1] : r[2]) / mx * 100 + '%"></i><span>' + (r[3] ? '<em class="k' + r[3] + '">' + KIND[r[3]] + '</em>' : esc(short(r[0]))) + '</span></td><td>' + (r[1] ? wan(r[1]) : '–') + '</td><td>' + (r[2] ? wan(r[2]) : '–') + '</td><td class="' + cl(v) + '">' + sg(v) + '</td></tr>'; }).join('') || '<tr><td colspan="4" class="sub">没有公布席位</td></tr>') + '</table>';
}
const body = (L, k) => { const q = L[k]; return (L.length > 1 ? '<div class="lt">' + L.map((z, i) => '<button data-lt="' + i + '"' + (i === k ? ' class="on"' : '') + '>' + span(z) + '</button>').join('') + '</div>' : '')
  + '<div class="lw">' + (q.d !== 1 ? '<em class="kd">' + span(q) + '</em>' : '') + esc(q.w.join('、')) + '</div>'
  + '<div class="ls"><span>净买 <b class="' + cl(q.b - q.s) + '">' + sg(q.b - q.s) + '</b>' + (q.r === null ? '' : ' <small>占成交 ' + q.r.toFixed(1) + '%</small>') + '</span>' + sums(q).map(z => '<span>' + z.n + z.c + '家 <b class="' + cl(z.v) + '">' + sg(z.v) + '</b></span>').join('') + '</div>'
  + table('买入前五', q.B, 1) + table('卖出前五', q.S, 0); };
const line = q => '<b>龙虎榜</b><span>' + (q.d === 1 ? '' : span(q) + ' ') + esc(q.w[0]) + '</span><span>净买 <b class="' + cl(q.b - q.s) + '">' + sg(q.b - q.s) + '</b></span>' + sums(q).filter(z => z.n !== '营业部').map(z => '<span>' + z.n + ' <b class="' + cl(z.v) + '">' + sg(z.v) + '</b></span>').join('');

// 图上的一张榜单卡片。when(k)：这根是哪天
function panel(host, st, g, when, foot) {
  const e = document.createElement('div'); e.className = 'lhb'; e.hidden = true; host.append(e); let k = null, tab = 0, slim = false;
  const P = { get k() { return k; }, show(i, s) { if (i !== k) tab = 0; k = i; slim = s; const L = st.lh[i]; if (!L) return P.hide(); st.lhp = i; e.hidden = false; e.classList.toggle('slim', !!s); const top = e.scrollTop; e.innerHTML = s ? '<button data-lo>' + line(L[0]) + '</button><button data-lx aria-label="关闭">×</button>' : '<header><b>龙虎榜</b><span class="sub">' + when(i) + '</span><span class="sp"></span>' + (foot ? foot() : '') + '<button data-lx aria-label="关闭">×</button></header><div class="lb">' + body(L, Math.min(tab, L.length - 1)) + '</div>'; e.scrollTop = top; g.draw(); }, hide() { const on = k !== null; k = null; e.hidden = true; if (on) { st.lhp = null; g.draw(); } return on; } };
  e.onclick = v => { v.stopPropagation(); const b = v.target.closest('button'); if (!b) return; const q = b.dataset; if ('lx' in q) { P.x && P.x(k); P.hide(); } else if ('lo' in q) { P.pin && P.pin(k); P.show(k, false); } else if ('lt' in q) { tab = +q.lt; P.show(k, false); } else if ('lq' in q) P.quit(); };
  return P;
}

// 训练台、个股页、复盘
Q.lhb = (host, st, g, h) => {
  const V = h.V, mode = () => Q.S.pref.lhb || 'pop', ok = () => mode() !== 'off' && 'AC'.includes(V().kind); let n = 0, busy = false, wait = 0, gen = 0, pin = null, shut = null, pubd = '', said = 0; st.lh = {};
  const when = i => { const v = V(), d = v.i - i, b = st.bars[i]; return h.pub() || v.name ? Q.day(b && b[18]) : d <= 0 ? '今天收盘后公布' : d === 1 && v.tf !== '5' && v.tf !== '60' ? '前一天收盘后公布' : '图上圆点那天'; };
  const P = panel(host, st, g, when, () => h.quiet() || mode() !== 'pop' ? '' : '<button data-lq title="以后只在图上标点，点了才看。设置里可以改回来">不再自动弹</button>');
  P.x = k => { shut = k; pin = null; }; P.pin = k => { pin = k; }; P.quit = () => { Q.S.pref.lhb = 'dot'; Q.save(); pin = null; P.hide(); Q.toast('以后只在图上标点，点圆点看榜'); };
  // 训练中：最后收盘的那根有榜就弹；正在自动走，或屏幕窄，只弹一行
  const draw = () => { if (h.dead()) return; if (pin !== null && st.lh[pin]) return P.show(pin, false); const k = n - 1; if (mode() !== 'pop' || h.quiet() || k < 0 || k === shut || !st.lh[k]) return P.hide(); P.show(k, h.slim()); };
  const shutn = () => { const v = V(); return h.pub() || v.sub === h.FULL ? st.bars.length : st.bars.length - 1; };
  const up = async () => {
    if (h.dead() || !ok()) { if (!ok()) { st.lh = {}; n = 0; P.hide(); } return; } const c = shutn();
    if (c < n) { n = c; gen++; for (const k in st.lh) if (+k >= c) delete st.lh[k]; g.draw(); }
    if (pin !== null && !h.pub()) pin = null; draw(); if (busy || Date.now() < wait) return;
    const pub = h.pub() && st.bars.length && st.bars[0][18], key = pub ? V().sid + '/' + st.bars.length : ''; if (pub ? key === pubd : c <= n) return; busy = true; const g0 = gen;
    try {
      if (pub) { const at = {}; st.bars.forEach((b, i) => { at[b[18]] = i; }); const r = await api('lhb', { sid: V().sid, from: st.bars[0][18], to: st.bars[st.bars.length - 1][18] }, 1), H = {}; for (const d in r.d) if (at[d] !== undefined) H[at[d]] = r.d[d]; st.lh = H; n = st.bars.length; pubd = key; }
      else { const r = await api('lhb', { id: V().id, have: n }, 1); if (g0 === gen) { Object.assign(st.lh, r.v); n = r.n; } }
    } catch (e) { wait = Date.now() + 15000; setTimeout(up, 15200); if (!said) { said = 1; Q.toast('龙虎榜没有取到，稍后自动再试'); } }
    busy = false; if (h.dead()) return; g.draw(); draw(); if (Date.now() >= wait && !h.pub() && shutn() !== n) up();
  };
  g.onlhb = k => { if (P.k === k && pin === k) { pin = null; shut = k; return P.hide(); } pin = k; draw(); };
  return { up, draw, close() { if (P.k === null) return false; P.x(P.k); return P.hide(); } };
};
// 练习册、练手的小图：只标点，点了才看
Q.lhb.fixed = async (host, st, g, get) => {
  st.lh = {}; if (Q.S.pref.lhb === 'off') return; const P = panel(host, st, g, () => '图上圆点那天'); g.onlhb = k => P.k === k ? P.hide() : P.show(k, false);
  try { const r = await get(); st.lh = r.v; g.draw(); } catch (e) { }
};
Q.lhb.t = { short, sums };
})(window);
