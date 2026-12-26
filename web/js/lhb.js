// 龙虎榜：图上标点，点开看买卖席位。训练里只有收盘以后才拿得到当天的榜
(function (G) {
'use strict';
const Q = G.GQ, { $, esc, api } = Q, KIND = { j: '机构', h: '沪股通', s: '深股通' }, TIP = { 一日游: '买完第二天多半就卖', 格局王: '买完多半拿着，之后几天还强', 砸盘王: '它大卖之后，第二天明显比别的票弱', 点火王: '专挑头一次上榜的票', 接力王: '专买已经连着上榜的票', 疑似量化: '同一天又买又卖很多，成交票多', 疑似散户: '同一天又买又卖很多，买完第二天常跌' };
const wan = v => { const a = Math.abs(v); return a >= 1e8 ? (v / 1e8).toFixed(2) + '亿' : a >= 1e4 ? Math.round(v / 1e4) + '万' : String(Math.round(v)); }, sg = v => (v > 0 ? '+' : '') + wan(v), cl = v => v > 0 ? 'up' : v < 0 ? 'dn' : '';
// 营业部名字写短：去掉公司全称和「证券营业部」这些每家都有的字
const short = n => n.replace(/(股份有限公司|有限责任公司|有限公司)/g, '').replace(/(证券)?营业部$/, '').replace(/^东方财富证券/, '东财').replace(/^(中国)?(.{2,6}?)证券(?=.)/, '$1$2') || n;
// 买卖两边会重复列同一家，合起来算的时候只算一次
const uni = q => { const s = new Set(); return q.B.concat(q.S).filter(r => { const k = r[0] + '/' + r[1] + '/' + r[2]; return s.has(k) ? false : s.add(k); }); };
const sums = q => { const U = uni(q), f = t => U.filter(r => t.includes(r[3] || '-')), g = (n, L) => L.length ? { n, c: L.length, v: L.reduce((a, r) => a + r[1] - r[2], 0) } : null; return [g('机构', f('j')), g('北向', f('hs')), g('外资', f('w')), g('营业部', f('-'))].filter(Boolean); };
const span = q => q.d === 1 ? '当天' : q.d === 3 ? '几天合计' : '异动期合计';

// 席位名下面一行：外号、标签；点开是依据和次数
const chips = p => (p.k ? '<em class="kn">' + esc(p.k) + '</em>' : '') + p.t.map(t => '<em class="kt' + ({ 砸盘王: ' bad', 疑似散户: ' bad', 格局王: ' ok' }[t] || '') + '" title="' + TIP[t] + '">' + t + '</em>').join('');
const who = r => { const c = (r[3] === 'w' ? '<em class="kh">外资</em>' : '') + (r[4] ? chips(r[4]) : ''); return '<b>' + esc(short(r[0])) + '</b>' + (c ? '<small>' + c + '</small>' : ''); };
const pc = v => (v > 0 ? '+' : '') + v.toFixed(1) + '%';
const more = r => { const p = r[4] || { t: [], n: 0 }, L = []; if (p.n) { L.push('前两年上榜 <b>' + p.n + '</b> 次，' + Math.round(p.two) + '% 是同一天又买又卖'); if (p.vis >= 10) L.push('净买后第二天票还在榜的 ' + p.vis + ' 次里，<b>' + Math.round(p.out) + '%</b> 在卖'); if (p.nb >= 30) L.push('净买 ' + p.nb + ' 次，' + Math.round(p.fr) + '% 是头一次上榜的票；买后 1 天比同天上榜的平均 <b class="' + cl(p.b1) + '">' + pc(p.b1) + '</b>，5 天 <b class="' + cl(p.b5) + '">' + pc(p.b5) + '</b>'); if (p.ns >= 30) L.push('净卖 ' + p.ns + ' 次，之后 1 天比平均 <b class="' + cl(p.s1) + '">' + pc(p.s1) + '</b>'); } else L.push('那时候上榜不到 30 次，不贴标签');
  return '<div>' + esc(r[0]) + '</div>' + p.t.map(t => '<div><em class="kt">' + t + '</em>' + TIP[t] + '</div>').join('') + L.map(x => '<div>' + x + '</div>').join('') + (p.k ? '<div>外号「' + esc(p.k) + '」：' + (p.src === '自己填的' ? '自己填的' : (p.src ? esc(p.src) + '。' : '') + '网上流传的说法，席位常换人，不一定是本人') + '</div>' : '') + '<button data-ln>' + (p.k ? '改外号' : '起外号') + '</button>'; };
const link = r => { const P = r.p || [], v = r.v || r.d; for (const k in v) for (const q of v[k]) for (const L of [q.B, q.S]) for (const s of L) if (s.length > 4) s[4] = P[s[4]]; return v; };

function table(t, L, buy, open) {
  const mx = Math.max(1, ...L.map(r => Math.max(r[1], r[2])));
  return '<table><tr><th>' + t + '</th><th>买</th><th>卖</th><th>净买</th></tr>' + (L.map((r, i) => { const v = r[1] - r[2]; return '<tr' + (KIND[r[3]] ? '' : ' data-lr="' + (buy ? 'B' : 'S') + i + '"') + '><td title="' + esc(r[0]) + '"><i class="bar ' + (buy ? 'b' : 's') + '" style="width:' + (buy ? r[1] : r[2]) / mx * 100 + '%"></i><span>' + (KIND[r[3]] ? '<em class="k' + r[3] + '">' + KIND[r[3]] + '</em>' : who(r)) + '</span></td><td>' + (r[1] ? wan(r[1]) : '–') + '</td><td>' + (r[2] ? wan(r[2]) : '–') + '</td><td class="' + cl(v) + '">' + sg(v) + '</td></tr>' + (open === (buy ? 'B' : 'S') + i ? '<tr class="lm"><td colspan="4">' + more(r) + '</td></tr>' : ''); }).join('') || '<tr><td colspan="4" class="sub">没有公布席位</td></tr>') + '</table>';
}
const body = (L, k, open) => { const q = L[k]; return (L.length > 1 ? '<div class="lt">' + L.map((z, i) => '<button data-lt="' + i + '"' + (i === k ? ' class="on"' : '') + '>' + span(z) + '</button>').join('') + '</div>' : '')
  + '<div class="lw">' + (q.d !== 1 ? '<em class="kd">' + span(q) + '</em>' : '') + esc(q.w.join('、')) + '</div>'
  + '<div class="ls"><span>净买 <b class="' + cl(q.b - q.s) + '">' + sg(q.b - q.s) + '</b>' + (q.r === null ? '' : ' <small>占成交 ' + q.r.toFixed(1) + '%</small>') + '</span>' + sums(q).map(z => '<span>' + z.n + z.c + '家 <b class="' + cl(z.v) + '">' + sg(z.v) + '</b></span>').join('') + '</div>'
  + table('买入前五', q.B, 1, open) + table('卖出前五', q.S, 0, open); };
const line = q => '<b>龙虎榜</b><span>' + (q.d === 1 ? '' : span(q) + ' ') + esc(q.w[0]) + '</span><span>净买 <b class="' + cl(q.b - q.s) + '">' + sg(q.b - q.s) + '</b></span>' + sums(q).filter(z => z.n !== '营业部').map(z => '<span>' + z.n + ' <b class="' + cl(z.v) + '">' + sg(z.v) + '</b></span>').join('');

// 图上的一张榜单卡片。when(k)：这根是哪天
function panel(host, st, g, when, foot) {
  const e = document.createElement('div'); e.className = 'lhb'; e.hidden = true; host.append(e); let k = null, tab = 0, slim = false, open = '';
  const P = { get k() { return k; }, show(i, s) { if (i !== k) { tab = 0; open = ''; } k = i; slim = s; const L = st.lh[i]; if (!L) return P.hide(); st.lhp = i; e.hidden = false; e.classList.toggle('slim', !!s); const top = e.scrollTop; e.innerHTML = s ? '<button data-lo>' + line(L[0]) + '</button><button data-lx aria-label="关闭">×</button>' : '<header><b>龙虎榜</b><span class="sub">' + when(i) + '</span><span class="sp"></span>' + (foot ? foot() : '') + '<button data-lx aria-label="关闭">×</button></header><div class="lb">' + body(L, Math.min(tab, L.length - 1), open) + '</div>'; e.scrollTop = top; g.draw(); }, hide() { const on = k !== null; k = null; e.hidden = true; if (on) { st.lhp = null; g.draw(); } return on; } };
  // 只弹一行时别盖住分时图里的竞价：上面还有图就放到上面那张的底部，没有就让到右边
  g.onpos = () => { const c = slim && k !== null && g.cells.find(c => c.cf.per === 'fs' && c.W), t = c ? c.el.offsetTop : 0, a = t > 80, b = c && a ? host.clientHeight - t + 20 + 'px' : '', l = c && !a ? '36%' : ''; if (e.style.bottom !== b) e.style.bottom = b; if (e.style.left !== l) { e.style.left = l; e.style.maxWidth = l ? 'calc(64% - 6px)' : ''; } };
  const cur = () => { const q = st.lh[k][Math.min(tab, st.lh[k].length - 1)]; return q[open[0]][+open.slice(1)]; };
  const name = async () => { const r = cur(), t = await Q.askText('给这个席位起外号', r[4] && r[4].k || '', 12); if (t === null || t === undefined) return; await api('seat', { act: 'nick', n: r[0], k: t.trim() }); for (const d in st.lh) for (const q of st.lh[d]) for (const s of q.B.concat(q.S)) if (s[0] === r[0]) { s[4] = Object.assign({ t: [], n: 0 }, s[4]); if (t.trim()) { s[4].k = t.trim(); s[4].src = '自己填的'; } else delete s[4].k; } if (k !== null) P.show(k, false); };
  e.onclick = v => { v.stopPropagation(); const b = v.target.closest('button'), tr = !b && v.target.closest('[data-lr]'); if (tr) { open = open === tr.dataset.lr ? '' : tr.dataset.lr; P.pin && P.pin(k); return P.show(k, false); } if (!b) return; if ('ln' in b.dataset) return name(); const q = b.dataset; if ('lx' in q) { P.x && P.x(k); P.hide(); } else if ('lo' in q) { P.pin && P.pin(k); P.show(k, false); } else if ('lt' in q) { tab = +q.lt; open = ''; P.show(k, false); } else if ('lq' in q) P.quit(); };
  return P;
}

// 训练台、个股页、复盘
Q.lhb = (host, st, g, h) => {
  const V = h.V, mode = () => Q.S.pref.lhb || 'pop', ok = () => mode() !== 'off' && 'AC'.includes(V().kind); let n = 0, busy = false, wait = 0, gen = 0, pin = null, shut = null, pubd = '', said = 0; st.lh = {};
  const when = i => { const v = V(), d = v.i - i, b = st.bars[i]; return h.pub() || v.name ? Q.day(b && b[18]) : d <= 0 ? '今天收盘后公布' : d === 1 && v.tf !== '5' && v.tf !== '60' ? '前一天收盘后公布' : i === st.s ? '起始日' : i > st.s ? '第' + (i - st.s) + '根' : (i - st.s) + '根'; };
  const P = panel(host, st, g, when, () => h.quiet() || mode() !== 'pop' || innerWidth < 821 ? '' : '<button data-lq title="以后只在图上标点，点了才看。设置里可以改回来">不再自动弹</button>');
  // 手机：收成一个按钮，点一下展开整张榜。分时在看哪天就是哪天的，否则是最近收盘的那天
  const phone = () => innerWidth < 821, pb = document.createElement('button'); pb.className = 'fbt lbt'; pb.hidden = true; host.append(pb); let pk = null; pb.onclick = () => { pin = pk; draw(); };
  const pill = () => { const v = V(), day = st.fsday === null || st.fsday === undefined ? null : st.fsday, k = day === null ? n - 1 : day, L = st.lh[k]; pk = k; if (!phone() || h.dead() || !ok() || P.k !== null || !L) { pb.hidden = true; return; } const t = (k === (day === null ? v.i : day) ? '' : '前一天') + '龙虎榜 ▾'; if (pb.textContent !== t) pb.textContent = t; pb.hidden = false; const c = g.cells.find(c => c.cf.per === 'fs' && c.W && c.fbp); if (c) { pb.style.left = c.el.offsetLeft + c.fbp.l + (c.fbp.s ? 64 : 0) + 'px'; pb.style.top = c.el.offsetTop + c.fbp.t + 'px'; pb.style.bottom = ''; } else { pb.style.left = '6px'; pb.style.top = ''; pb.style.bottom = '24px'; } }; { const f = g.onpos; g.onpos = () => { f(); if (!g.cells.some(c => c.cf.per === 'fs')) pill(); }; g.onfs = pill; }
  P.x = k => { shut = k; pin = null; }; P.pin = k => { pin = k; }; P.quit = () => { Q.S.pref.lhb = 'dot'; Q.save(); pin = null; P.hide(); Q.toast('以后只在图上标点，点圆点看榜'); };
  // 训练中：最后收盘的那根有榜就弹；正在自动走，或屏幕窄，只弹一行
  const draw = () => { if (h.dead()) return; if (pin !== null && st.lh[pin]) return P.show(pin, false); if (phone()) { P.hide(); return pill(); } const k = n - 1; if (mode() !== 'pop' || h.quiet() || k < 0 || k === shut || !st.lh[k]) return P.hide(); P.show(k, h.slim()); };
  const shutn = () => { const v = V(); return h.pub() || v.sub === h.FULL ? st.bars.length : st.bars.length - 1; };
  const up = async () => {
    if (h.dead() || !ok()) { if (!ok()) { st.lh = {}; n = 0; P.hide(); } return; } const c = shutn();
    if (c < n) { n = c; gen++; for (const k in st.lh) if (+k >= c) delete st.lh[k]; g.draw(); }
    if (pin !== null && !h.pub()) pin = null; draw(); if (busy || Date.now() < wait) return;
    const pub = h.pub() && st.bars.length && st.bars[0][18], key = pub ? V().sid + '/' + st.bars.length : ''; if (pub ? key === pubd : c <= n) return; busy = true; const g0 = gen;
    try {
      if (pub) { const at = {}; st.bars.forEach((b, i) => { at[b[18]] = i; }); const r = await api('lhb', { sid: V().sid, from: st.bars[0][18], to: st.bars[st.bars.length - 1][18] }, 1), H = {}; link(r); for (const d in r.d) if (at[d] !== undefined) H[at[d]] = r.d[d]; st.lh = H; n = st.bars.length; pubd = key; }
      else { const r = await api('lhb', { id: V().id, have: n }, 1); if (g0 === gen) { Object.assign(st.lh, link(r)); Object.assign(st.env = st.env || {}, r.e); n = r.n; } }
    } catch (e) { wait = Date.now() + 15000; setTimeout(up, 15200); if (!said) { said = 1; Q.toast('龙虎榜没有取到，稍后自动再试'); } }
    busy = false; if (h.dead()) return; h.on && h.on(); g.draw(); draw(); if (Date.now() >= wait && !h.pub() && shutn() !== n) up();
  };
  g.onlhb = k => { if (P.k === k && pin === k) { pin = null; shut = k; return P.hide(); } pin = k; draw(); };
  return { up, draw, close() { if (P.k === null) return false; P.x(P.k); return P.hide(); } };
};
// 练习册、练手的小图：只标点，点了才看
Q.lhb.fixed = async (host, st, g, get) => {
  st.lh = {}; if (Q.S.pref.lhb === 'off') return; const P = panel(host, st, g, () => '图上圆点那天'); g.onlhb = k => P.k === k ? P.hide() : P.show(k, false);
  try { const r = await get(); st.lh = link(r); g.draw(); } catch (e) { }
};
const pr = v => Math.round(v * 100) + '%', tag = t => t[0] === '@' ? '<em class="kn">' + esc(t.slice(1)) + '</em>' : '<em class="kt" title="' + (TIP[t] || '') + '">' + t + '</em>';
Q.lhb.t = { short, sums, link };
// 妖股龙头训练：右边一直列着这一波每天的榜，新的在上面，点一条在图上看整张
const clock = m => { m = m <= 120 ? 570 + m : 660 + m; return (m / 60 | 0) + ':' + String(m % 60).padStart(2, '0'); }, sp = v => '<b class="' + cl(v) + '">' + (v > 0 ? '+' : '') + (v * 100).toFixed(1) + '%</b>';
// 这家席位 10 天内在这只票的当天榜上买过或卖过，今天又出现：它是跑了、加仓了，还是又回来了
const own = q => { const m = new Map(); for (const r of q.B.concat(q.S)) if (!KIND[r[3]] && !m.has(r[0])) m.set(r[0], r); return m; };
const moves = (st, K, k) => { const q = st.lh[k].find(x => x.d === 1); if (!q) return ''; const now = own(q), o = []; for (const [n, r] of now) { const v = r[1] - r[2]; for (const j of K) { if (j >= k || k - j > 10) continue; const p = st.lh[j].find(x => x.d === 1), a = p && own(p).get(n); if (!a) continue; const u = a[1] - a[2]; if (Math.abs(u) < 1e6 || Math.abs(v) < 1e6) break; o.push([Math.abs(v), '<i class="' + (v > 0 ? 'up' : 'dn') + '">' + esc(r[4] && r[4].k || short(n)) + '：' + (k - j === 1 ? '前一天' : (k - j) + ' 天前') + (u > 0 ? '买 ' : '卖 ') + wan(Math.abs(u)) + '，今天' + (v > 0 ? u > 0 ? '又买 ' : '买回 ' : u > 0 ? '卖 ' : '接着卖 ') + wan(Math.abs(v)) + '</i>']); break; } } return o.length ? '<small class="mv">' + o.sort((a, b) => b[0] - a[0]).slice(0, 2).map(x => x[1]).join('') + '</small>' : ''; };
// 收盘后的盘面：这只票自己、同行业、全市场
const scene = (st, V, k) => { const e = (st.env || {})[k]; if (!e || V.done) return ''; const [d, n, u] = e.b, m = e.m, L = [], pre = k > 0 && (st.env[k - 1] || {}).m;
  const me = e.f === 1 ? (u > 1 ? u + ' 连板' : '涨停') + (d > u ? '（' + d + ' 天 ' + n + ' 板）' : '') + (e.k ? '，' + e.k : '，换手板') : e.f === 2 ? '跌停' : (e.hit ? '炸板' : '没涨停') + (n ? '（' + d + ' 天 ' + n + ' 板）' : '');
  const s = e.s ? (e.s[0] <= 1 ? '开盘就封' : clock(e.s[0]) + ' 封上') + (e.s[1] ? '，开过 ' + e.s[1] + ' 次' : '，没开过') : '';
  L.push(['这只票', me + (s ? '，' + s : '') + '，换手 ' + e.t + '%']);
  if (m) { L.push(['同行业', m[4] ? '涨停 ' + m[4] + ' 只，最高 ' + m[5] + ' 板' + (u ? u >= m[5] ? '，它最高' : '，它 ' + u + ' 板' : '') : '没有涨停的']); L.push(['全市场', '涨停 ' + m[0] + ' 只' + (pre ? '（前一天 ' + pre[0] + '）' : '') + '，跌停 ' + m[1] + ' 只，最高 ' + m[2] + ' 板']); if (m[3] !== null) L.push(['接力效果', '昨天涨停的，今天平均 ' + sp(m[3]) + (m[3] >= .03 ? '，好赚' : m[3] <= 0 ? '，亏钱' : '')]); }
  const T = []; for (let j = k - 9; j <= k; j++) { const x = (st.env[j] || {}).m; if (x) T.push([x[0], j]); } const mx = Math.max(1, ...T.map(x => x[0]));
  return '<h4>盘面<span>' + (k === V.i ? '今天收盘' : '昨天收盘') + '</span></h4><dl class="sc">' + L.map(([a, b]) => '<dt>' + a + '</dt><dd>' + b + '</dd>').join('') + '</dl>' + (T.length > 2 ? '<div class="scb" title="最近几天全市场涨停几只">' + T.map(x => '<i style="height:' + Math.max(6, x[0] / mx * 100) + '%"></i>').join('') + '</div><p class="sub">最近 ' + T.length + ' 天全市场涨停只数</p>' : ''); };
Q.lhb.flow = (st, V) => {
  const s = V.s, K = Object.keys(st.lh || {}).map(Number).filter(k => k >= s - 12).sort((a, b) => b - a), last = V.sub === 9999 || V.done ? V.i : V.i - 1;
  const at = k => V.done && st.bars[k] && st.bars[k][18] ? Q.day(st.bars[k][18]) : k === s ? '开局那天' : k < s ? '开局前 ' + (s - k) + ' 天' : '第 ' + (k - s) + ' 天';
  const who = q => { const o = []; for (const r of q.B) if (r[1] > r[2]) for (const t of KIND[r[3]] ? [KIND[r[3]]] : r[4] ? (r[4].k ? ['@' + r[4].k] : []).concat(r[4].t) : []) if (!o.includes(t)) o.push(t); return o.slice(0, 4).map(tag).join(''); };
  return scene(st, V, last) + '<h4>龙虎榜流水</h4>' + (K.length ? K.map(k => { const q = st.lh[k][0]; return '<button data-lk="' + k + '"><b>' + at(k) + '</b><span>' + (q.d === 1 ? '' : span(q) + ' ') + esc(q.w[0]) + '</span><u class="' + cl(q.b - q.s) + '">' + sg(q.b - q.s) + '</u><small>' + (who(q) ? who(q) + '在买' : '普通营业部在买') + '</small>' + moves(st, K, k) + '</button>'; }).join('') : '<p class="sub">最近还没上过榜。上榜那天收盘后，这里会多一条。</p>');
};
const CLS = { y: '妖股', l: '行业龙头', b: '妖股，也是行业龙头', x: '中途失败的' };
// 结算后：这一波一天一行，标出自己哪天买、哪天卖
const daily = (D, w, F) => { if (!D || !D.length) return ''; const at = {}; for (const [d, s] of F || []) (at[d] = at[d] || new Set()).add(s > 0 ? 'B' : 'S'); const g = d => (D.find(x => x[0] === d) || [])[2], b = (F || []).find(x => x[1] > 0), s = (F || []).filter(x => x[1] < 0).pop(), gb = b && g(b[0]), gs = s && g(s[0]);
  return (gb !== undefined && gs !== undefined && gb !== null && b && s ? '<p>你头一次买，那天收盘这一波涨了 ' + sp(gb) + '；最后一次卖，那天收盘涨了 ' + sp(gs) + '；最高到过 ' + sp(w.gain) + '。</p>' : '') + '<details><summary>逐日看这一波</summary><div class="tw"><table class="lfs dly"><tr><th>日期</th><th>涨跌</th><th>累计</th><th>板</th><th title="全市场涨停几只">市场</th><th title="同行业涨停几只">行业</th><th>榜净买</th></tr>' + D.map(x => '<tr' + (x[0] === w.d1 ? ' class="ztop"' : '') + '><td>' + Q.day(x[0]).slice(5) + (at[x[0]] ? [...at[x[0]]].map(z => '<em class="' + z + '">' + (z === 'B' ? '买' : '卖') + '</em>').join('') : '') + (x[0] === w.d1 ? '<small>见顶</small>' : '') + '</td><td class="' + cl(x[1]) + '">' + (x[1] * 100).toFixed(1) + '</td><td>' + Math.round(x[2] * 100) + '%</td><td>' + (x[3] || '') + '</td><td>' + (x[4] === null ? '--' : x[4]) + '</td><td>' + (x[5] === null ? '--' : x[5]) + '</td><td class="' + cl(x[6] || 0) + '">' + (x[6] === null ? '' : sg(x[6])) + '</td></tr>').join('') + '</table></div></details>'; };
Q.lhb.wave = (w, r, D, F) => { if (!w) return ''; const P = v => '<b class="' + cl(v) + '">' + Q.pct(v) + '</b>'; return '<h4>这是哪种股票<span>' + (CLS[w.k] || '没归类') + '</span></h4><p>这一波 ' + w.days + ' 天，' + w.n + ' 个涨停，一共涨 ' + P(w.gain) + (w.r10 >= .8 ? '，最猛的 10 天涨 ' + P(w.r10) : '') + '；见顶后 10 天最多跌 ' + P(w.drop) + '。</p><p>你开局时已经涨了 ' + P(w.got) + '（' + w.up + ' 个涨停），' + (w.left <= 0 ? '那天就是最高收盘' : w.left <= 2 ? '离见顶只剩 ' + w.left + ' 天' : '离见顶还有 ' + w.left + ' 天，还能涨 ' + P(w.more)) + '。你这一局 ' + P(r || 0) + '。</p>' + daily(D, w, F) + (w.hot ? '<p class="sub">' + (w.hy ? esc(w.hy) + '：' : '') + '这一波同行业一天最多 ' + w.hot + ' 只涨停' + (w.peer ? '，别家涨停最多的有 ' + w.peer + ' 个' : '') + '。行业按现在的分类，只是近似。</p>' : ''); };

// ---- 跟榜复盘：买之前榜上是谁在买 ----
Q.lhb.stat = r => { const L = r.rows.concat(r.no ? [r.no] : []); if (!r.rows.length) return '<h3>跟着龙虎榜买</h3><p class="sub">还没有在上榜后三天内买入的记录。以后每次买之前榜上是谁在买，这里会自动记，看看跟哪类席位赚钱、跟哪类亏钱。</p>'; return '<h3>跟着龙虎榜买</h3><table class="lfs"><tr><th>买之前谁在净买</th><th>笔数</th><th>赚钱</th><th>平均每笔</th></tr>' + L.map(x => '<tr' + (x.n < 10 ? ' class="few"' : '') + '><td>' + (x.k === '没上榜' ? '没上榜' : tag(x.k)) + '</td><td>' + x.n + '</td><td>' + pr(x.win) + '</td><td class="' + cl(x.avg) + '">' + Q.pct(x.avg) + '</td></tr>').join('') + '</table><p class="sub">看的是买入前三天内最近一张榜。一张榜上常有好几类，会各算一次。不到 10 笔的颜色淡，先别当真。' + (r.miss ? '有些记录的榜没有取到，没算进来。' : '') + '</p>'; };
Q.lhb.one = r => { const L = r.one || []; return L.some(x => x.at) ? '<b>买之前的龙虎榜</b>' + L.map((x, i) => '<div class="lfo"><span>第 ' + (i + 1) + ' 笔 <b class="' + cl(x.rate) + '">' + Q.pct(x.rate) + '</b></span><span>' + (x.at ? (x.t.length ? x.t.map(tag).join('') + '在买' : '没有席位净买') : '前三天没上榜') + '</span></div>').join('') : ''; };
})(window);
