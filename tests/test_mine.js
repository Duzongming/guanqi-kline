// 自己的交易统计、9:25 分组：node tests/test_mine.js
const fs = require('fs'), path = require('path'), a = require('assert'), rd = f => fs.readFileSync(path.join(__dirname, '../web/js', f), 'utf8');
const w = { GQ: { R: {}, tl: {}, wx: {} } }; for (const f of ['notes.js', 'morn.js']) new Function('window', rd(f))(w);
const T = w.GQ.tl, mk = (c, x, g) => ({ c, w: x, g }), t = (iid, sid, side, when, price, qty, m) => ({ iid, sid, sidn: sid, side, when, price, qty, mk: m, t: 0 });
const B = T.book([t(1, 'a', '买入', '2026-01-05', 10, 100, mk('冰点', '首板', 1)), t(2, 'a', '买入', '2026-01-06', 12, 100, mk('启动', '一进二', 0)), t(3, 'a', '卖出', '2026-01-07', 12, 100), t(4, 'a', '卖出', '2026-01-08', 13, 100),
  t(5, 'a', '买入', '2026-01-09', 20, 100, mk('高潮', '连板接力', 2)), t(6, 'a', '卖出', '2026-01-12', 18, 50), t(7, 'b', '买入', '2026-01-09', 5, 100, null), t(8, 'b', '卖出', '2026-01-12', 6, 100), t(9, 'c', '卖出', '2026-01-12', 6, 100), t(10, 'd', '买入', '2026-01-12', 6, 100, mk('冰点', '首板', 1))]);
a.strictEqual(B.trips.length, 3); a.strictEqual(B.done.length, 4);          // 分两次卖合成一笔；没卖过的不算；没有买入记录的不算
a.ok(Math.abs(B.trips[0].r - 300 / 2200) < 1e-9); a.strictEqual(B.trips[0].mk.w, '首板'); a.ok(Math.abs(B.trips[1].r + .1) < 1e-9);
const S = T.split(B.trips, 'cw'); a.deepStrictEqual(S.map(x => x.k), ['冰点 · 首板', '高潮 · 连板接力', '对不上']); a.strictEqual(S.reduce((s, x) => s + x.pnl, 0), 300 - 100 + 100);
a.deepStrictEqual(T.split(B.trips, 'g').map(x => x.k), ['一般', '谨慎', '对不上']);
const p = (r, o) => w.GQ.mput(Object.assign({ e: {}, r }, o)); // 每种情况归到哪一组
a.deepStrictEqual([p({ g: null }), p({ g: .03, t: 2 }), p({ g: .1, t: 2, z: true }), p({ g: 0, t: 1 }), p({ g: -.03, t: 0 }), p({ g: 0 }, { e: null }), p({ g: .02, t: 2 }, { buy: true, lo: -.02, hi: .02 }), p({ g: .05, t: 1 }, { buy: true, lo: -.02, hi: .02 })], ['no', 'up', 'top', 'ok', 'weak', 'mood', 'in', 'out']);
console.log('自己的交易、9:25 分组：通过');
