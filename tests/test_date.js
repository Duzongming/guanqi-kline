// 写计划的默认日期、旧日期的说法：node tests/test_date.js
const fs = require('fs'), path = require('path'), s = fs.readFileSync(path.join(__dirname, '../web/js/game.js'), 'utf8'), L = n => s.match(new RegExp('^const ' + n + ' = .*', 'm'))[0], day = n => String(n).replace(/(\d{4})(\d\d)(\d\d)/, '$1-$2-$3');
const f = new Function('day', L('nextDay') + ';return nextDay')(day), rel = new Function(L('bj') + L('rel') + ';return rel')(), bj = new Function(L('bj') + ';return bj')()(); let bad = 0;
const eq = (a, b, t) => { if (a !== b) { bad++; console.log('错', t, a, '应为', b); } };
for (const [d, n, w] of [[20261224, '2026-12-25T00:50', '2026-12-25'], [20261224, '2026-12-24T16:00', '2026-12-25'], [20261225, '2026-12-25T16:00', '2026-12-28'], [20261225, '2026-12-27T10:00', '2026-12-28'], [20261223, '2026-12-25T08:00', '2026-12-25'], [20261224, '2026-12-25T16:00', '2026-12-28']]) eq(f(d, n), w, d + ' ' + n);
eq(rel('今天国际 今天断了，昨天 5 板', 0), '今天国际 当天断了，前一天 5 板', '旧日期'); eq(rel('今天断了', bj), '今天断了', '当天');
console.log(bad ? '日期说法：' + bad + ' 处不对' : '日期说法：通过'); process.exit(bad ? 1 : 0);
