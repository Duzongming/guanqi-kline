// 自动短线复盘：缺数据不报错、有没有照计划、赚亏：node tests/test_recap.js
const fs = require('fs'), path = require('path'); let bad = 0; const has = (t, s, y = true) => { if (t.includes(s) !== y) { bad++; console.log('错', y ? '缺' : '多了', s); } };
const pct = (v, n) => (v > 0 ? '+' : '') + (v * 100).toFixed(n) + '%', G = { GQ: { pct, day: String, esc: String, wx: { p0: v => v === null ? '--' : (v * 100).toFixed(0) + '%', p1: v => pct(v, 1), TI: ['不及预期', '符合预期', '超预期'], TPD: ['', '', '', ''], wayS: () => '', rel: s => s, bj: () => 1 } } };
new Function('window', fs.readFileSync(path.join(__dirname, '../web/js/recap.js'), 'utf8'))(G);
const now = { up: 0, down: 3, zha: 0, ret: null, gap: null, lret: null, zret: null, rise: 1, fall: 2, dd: 0, top: 0, lad: [0, 0, 0, 0, 0], lr: [null, null, null] }, r = { d: 20241220, mood: { now, was: null, lr: [null, null, null] }, ix: null, dd: [], kings: [], g: [], cyc: null, sheet: null };
const run = (P, D) => G.GQ.recapOf(r, null, P, D, null).map(x => x[0] + '\n' + x[1].join('\n')).join('\n'), b = (i, side, price, when, o) => Object.assign({ iid: +i, sid: 's' + i, sidn: '股' + i, side, price, qty: 100, when }, o);
let t = run([], []); has(t, '没有这天的记录'); has(t, 'NaN', false); has(t, 'undefined', false); has(t, 'null', false);
t = run([{ sid: 's2', sidn: '股2', act: '买入', when: '2024-12-20' }, { sid: 's3', sidn: '股3', sp: {}, chk: { d: 20241220, o: .09, fit: false, c: .01 } }], [b(1, '买入', 10, '2024-12-20T10:00'), b(2, '买入', 10, '2024-12-20T10:00'), b(3, '买入', 10, '2024-12-20T10:00'), b(4, '买入', 10, '2024-12-19T10:00'), Object.assign(b(4, '卖出', 9, '2024-12-20T10:00'), { iid: 9 })]);
has(t, '买 股1 10：不在计划里'); has(t, '买 股2 10：按计划买的'); has(t, '买 股3 10：开盘 +9.0% 不在计划范围里'); has(t, '卖 股4 9：亏 10.0%'); has(t, '有 2 笔没照计划'); has(t, '买 股4', false);
console.log(bad ? '自动短线复盘：' + bad + ' 处不对' : '自动短线复盘：通过'); process.exit(bad ? 1 : 0);
