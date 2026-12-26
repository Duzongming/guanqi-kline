"""开局、推进、结算和防泄露（用本机真实数据；开局抽题要读通达信目录）。"""
import sys, os, json, tempfile, unittest
R0 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R0)
os.environ['GQ_DB'] = os.path.join(tempfile.mkdtemp(), 't.db')
from gq import server as S, rounds
from gq.engine import Reject
A = S.API


class T(unittest.TestCase):
    def go(self, mode, entry, **cfg):
        return A['new'](dict(mode=mode, entry=entry, cfg=cfg))

    def test_no_future_leak(self):
        """训练中发给网页的内容不能有：未来K线、名称、代码、日期。"""
        for m, e, c in (('A', 'blind', dict(kind='A')), ('A', 'naked', dict(kind='A')), ('B', 'zt', dict(touch=True, ban=True, t1=True)), ('B', 'blind', dict(ban=True, t1=True))):
            v = self.go(m, e, **c)
            r = rounds.Round.load(v['id'])
            for k in range(12):
                self.assertEqual(len(v['bars']) + v['a'], v['i'] + 1)
                s = json.dumps(v, ensure_ascii=False)
                self.assertNotIn(r.name, s); self.assertNotIn(r.sid, s); self.assertNotIn('"code"', s)
                self.assertTrue(all(b[18] == 0 for b in v['bars']))
                self.assertNotIn('end', v); self.assertNotIn('total_rows', v)
                if v['sub'] == 'touch':
                    p = r.rows[r.i]['p']
                    self.assertEqual(v['bars'][-1][3], r.rows[r.i]['l'][0]); self.assertGreaterEqual(v['bars'][-1][2], p[2])
                v = A['step'](dict(id=v['id'], k=1, have=v['i'] + 1))
            m1 = A['mins'](dict(id=v['id'], i=r.i + 1)); self.assertEqual(m1['m'], [])
            f = A['finish'](dict(id=v['id'])); self.assertEqual(f['res']['name'], r.name)

    def test_partial_day_blind(self):
        """没走完的那一天：把后面的分钟、收盘、最高最低和全天量全改掉，发给网页的内容必须一字不差。"""
        for m, e, c, act in (('B', 'zt', dict(touch=True), []), ('B', 'blind', dict(tf='m'), [('min', 30)]), ('A', 'blind', dict(kind='A'), [('min', 30)]), ('B', 'zt', dict(ban=True, t1=True), [('min', 1), ('min', 60)]), ('A', 'blind', dict(kind='A', tf='m'), [('min', 1), ('min', 100)]), ('A', 'fs', dict(kind='A'), [('min', 45)]), ('B', 'blind', dict(openstep=True), [('bar', 1)])):
            v = self.go(m, e, **c)
            r = rounds.Round.load(v['id'])
            for u, k in act:
                A['step'](dict(id=v['id'], unit=u, k=k))
            if r.sub == rounds.FULL:
                continue
            x, y = json.dumps(dict(r.view(), secs=0)), r.i
            q, q2 = r.rows[y], dict(r.rows[y])
            u = 0.93 if r.sub != 'touch' else 0.97
            f = q['p'][3] * u
            t0 = q['t'] / q['v']
            q['v'] = q['v'] * 2; q['t'] = t0 * q['v']; q['a'] = q['a'] * 3
            q['m'] = q['m'] * u; q['p'] = [q['p'][0], q['p'][1] * 1.2, q['p'][2] * .8, f]; q['i'] = 1; q['f'] = 0
            for z in range(y + 1, len(r.rows)):
                r.rows[z] = dict(r.rows[z], p=[1, 1, 1, 1], v=1, m=1, a=1, l=[2, .5], x='改')
            if isinstance(r.sub, int) and r.mins.get(y):
                r.mins[y] = r.mins[y][:r.sub] + [[1.0, 9]] * (rounds.DAY - r.sub)
            self.assertEqual(x, json.dumps(dict(r.view(), secs=0)), (m, e, c, r.sub))

    def test_short_modes(self):
        """六种短线训练：起点符合规则，竞价两种停在当天开盘、打板停在触板，都不带未来数据。"""
        from gq import data as D, pick as P, spots
        for e, c in (('fanbao', {}), ('fanbao', dict(fst='break')), ('dragon', {}), ('dragon', dict(dst='back')), ('ultra', dict(tf='m')), ('daban', dict(dbk='2')), ('qiang', dict(tf='m')), ('rzq', dict(tf='d'))):
            v = self.go('A', e, kind='A', auf=True, t1=True, ban=True, **c)
            r = rounds.Round.load(v['id']); s = D.series(r.sid); x = [b.date for b in s.bars].index(r.dates[r.i])
            up = lambda y: D.is_up(s, y)
            self.assertEqual(len(v['bars']) + v['a'], r.i + 1)
            t = json.dumps(v, ensure_ascii=False); self.assertNotIn(r.name, t); self.assertNotIn(r.sid, t)
            if e == 'fanbao' and not c:
                self.assertTrue(not up(x - 1) or not up(x - 2)); self.assertGreater(s.bars[x].c / s.ref[x], 1.049)
            elif c.get('fst') or c.get('dst'):
                self.assertTrue(not up(x) and up(x - 1) and up(x - 2))
            elif e == 'dragon':
                self.assertTrue(up(x) and up(x - 1) and up(x - 2)); self.assertEqual(spots.table()['lead'][str(s.bars[x].date)][0], P.ups(s, x))
            elif e == 'daban':
                self.assertEqual(v['sub'], 'touch'); self.assertEqual(v['bars'][-1][3], r.rows[r.i]['l'][0]); self.assertTrue(up(x - 1) and not up(x - 2))
                A['order'](dict(id=v['id'], act='full', side=1)); self.assertGreater(r.book.q, 0)      # 触板当时按涨停价买得进
            elif e in P.AUC:
                self.assertEqual((r.sub, r.i), (0, r.s + 1)); self.assertEqual(len(set(v['bars'][-1][:4])), 1); self.assertGreaterEqual(s.bars[x].o / s.ref[x], 1.0199)
                q = r.rows[r.i]; z = json.dumps(dict(r.view(), secs=0)); q['m'] *= .9; q['p'] = [q['p'][0], q['p'][1] * 1.2, q['p'][2] * .8, q['p'][3] * .9]; q['v'] *= 3; q['a'] *= 3; q['t'] *= 3; q['f'] = 0
                self.assertEqual(z, json.dumps(dict(r.view(), secs=0)))
                A['order'](dict(id=v['id'], act='full', side=1)); self.assertGreater(r.book.q, 0)
            A['step'](dict(id=v['id'], k=1)); A['finish'](dict(id=v['id']))

    def test_more_modes(self):
        """后加的训练：起点符合规则；停在开盘的不带后面的数据；做T开局就有昨天的底仓。"""
        from gq import data as D, pick as P
        for e in ('erban', 'fanhe', 'zhaban', 'hui', 'tupo', 'cai', 'di', 'chaodi', 'gao', 'heng', 'xin', 'zuot'):
            v = self.go('A', e, kind='A', auf=True, t1=True, ban=True)
            r = rounds.Round.load(v['id']); s = D.series(r.sid); x = [b.date for b in s.bars].index(r.dates[r.s])
            self.assertEqual(r.n, rounds.A_ENTRY[e][1], e); self.assertTrue(P.ok(e, s, x, r.n, {}, P.adj(s)), e)
            t = json.dumps(v, ensure_ascii=False); self.assertNotIn(r.name, t); self.assertNotIn(r.sid, t)
            if e in P.OPEN:
                self.assertEqual((r.sub, r.i), (0, r.s + 1)); self.assertEqual(len(set(v['bars'][-1][:4])), 1); self.assertTrue(D.is_up(s, x))
                q = r.rows[r.i]; z = json.dumps(dict(r.view(), secs=0)); q['m'] *= .9; q['p'] = [q['p'][0], q['p'][1] * 1.2, q['p'][2] * .8, q['p'][3] * .9]; q['v'] *= 3; q['a'] *= 3; q['t'] *= 3; q['f'] = 0
                self.assertEqual(z, json.dumps(dict(r.view(), secs=0)))
            if e == 'zuot':
                b = r.book; q = b.q
                self.assertGreater(q, 0); self.assertEqual(b.closable, 0); self.assertAlmostEqual(q * b.price / b.start, .5, delta=.1)
                A['step'](dict(id=v['id'], unit='min', k=5)); self.assertEqual(b.closable, q)      # 第二天底仓能卖
                A['order'](dict(id=v['id'], act='open', side=1, qty=1)); self.assertEqual(b.closable, q)     # 当天买的不能卖
            A['finish'](dict(id=v['id']))

    def test_rest_of_day(self):
        """走到一半再往下走：挂单只能按后半段的价格成交，不能按已经过去的低点成交。"""
        v = self.go('A', 'spec', kind='A', sid='sh600519', date='20240605', n=30)
        for _ in range(25):
            v = A['step'](dict(id=v['id'], unit='min', k=121)); r = rounds.Round.load(v['id']); m = [z[0] for z in r.mins[r.i]]
            lo, now = min(m[:120]), m[119]
            if min(m[120:]) > lo + .5 and now > lo + .5:
                break
            v = A['step'](dict(id=v['id'], unit='day', k=1))
        else:
            self.skipTest('没有合适的一天')
        i = r.i
        A['order'](dict(id=v['id'], act='place', type='limit', side=1, price=lo, qty=1)); r.play = False
        A['step'](dict(id=v['id'], unit='bar', k=1))
        self.assertFalse([f for f in r.book.fills if f['t'] == i])

    def test_cancel_one(self):
        """撤单、改价带的是单子的编号，不能和这一局的编号混在一起。"""
        v = A['new'](dict(mode='A', entry='random', cfg=dict(bal=1000000, kind='A', n=20), acc=self.acc['id'])) if hasattr(self, 'acc') else A['new'](dict(mode='A', entry='random', cfg=dict(bal=1000000, kind='A', n=20)))
        p = v['book']['price']
        for k in (.95, .9):
            v = A['order'](dict(id=v['id'], act='place', type='limit', side=1, price=round(p * k, 2), qty=100))
        a, b = v['book']['orders']
        v = A['order'](dict(id=v['id'], act='move', oid=a['id'], price=round(p * .93, 2))); self.assertEqual(v['book']['orders'][0]['price'], round(p * .93, 2))
        v = A['order'](dict(id=v['id'], act='cancel', oid=a['id'])); self.assertEqual([o['id'] for o in v['book']['orders']], [b['id']])
        v = A['order'](dict(id=v['id'], act='cancel')); self.assertEqual(v['book']['orders'], [])

    def test_intrabar_blind(self):
        """5 分钟 / 1 小时：当天中途的市值不能是收盘市值，大盘只给到前一天。"""
        for tf in ('5', '60'):
            v = self.go('A', 'blind', kind='A', tf=tf)
            v = A['step'](dict(id=v['id'])); r = rounds.Round.load(v['id']); b = v['bars'][-1]; e = r.rows[r.i]
            last = [z for z in range(r.i, len(r.rows)) if r.dates[z] == r.dates[r.i]][-1]
            self.assertAlmostEqual(b[7] / b[3], r.rows[last]['m'] / r.rows[last]['p'][3], delta=b[7] / b[3] * .002)
            self.assertEqual(b[17], r.rows[r.s]['i'])

    def test_daily_play(self):
        """日线局切到分时播放：一分钟一分钟走，重开程序能接着播，按日线推进就把当天走完，结果和直接走一天一样。"""
        v = self.go('A', 'spec', kind='A', sid='sh600519', date='20240605', n=5)
        i = v['i']; self.assertNotIn('day', v)
        v = A['step'](dict(id=v['id'], unit='min', k=1))
        self.assertEqual((v['i'], v['sub'], len(v['day']['m'])), (i + 1, 0, 0)); self.assertEqual(len(set(v['bars'][-1][:4])), 1)
        v = A['step'](dict(id=v['id'], unit='min', k=50)); self.assertEqual((v['i'], v['sub'], len(v['day']['m'])), (i + 1, 50, 50))
        rounds.LIVE.pop(v['id'])
        v = A['step'](dict(id=v['id'], unit='min', k=1)); self.assertEqual((v['i'], v['sub'], len(v['day']['m'])), (i + 1, 51, 51))
        v = A['step'](dict(id=v['id'], unit='bar', k=1)); self.assertEqual((v['i'], v['sub'], len(v['day']['m'])), (i + 1, rounds.FULL, 240))
        r = rounds.Round.load(v['id']); self.assertEqual(v['bars'][-1][:4], r.rows[r.i]['p'])
        v = A['step'](dict(id=v['id'], unit='bar', k=1)); self.assertEqual((v['i'], v['sub']), (i + 2, rounds.FULL))
        v = A['step'](dict(id=v['id'], unit='min', k=11)); self.assertEqual(v['sub'], 10)
        v = A['step'](dict(id=v['id'], unit='day', k=1)); self.assertEqual((v['i'], v['sub']), (i + 3, rounds.FULL))

    def test_touch_play(self):
        """触板那一刻只给到触板那一分钟；接着播就从那里往下走，不能越界。"""
        for _ in range(12):
            v = self.go('B', 'zt', touch=True, ban=True, t1=True, n=5)
            r = rounds.LIVE[v['id']]; k = r._tk(r.i)
            self.assertEqual(v['sub'], 'touch')
            if k and k < len(r.mins[r.i]) - 1:
                break
        else:
            self.skipTest('没抽到带分时的触板日')
        d = A['mins'](dict(id=v['id'], i=v['i'])); self.assertEqual(len(d['m']), k); self.assertTrue(v['canbuy'])
        w = A['step'](dict(id=v['id'], unit='min', k=1))
        self.assertEqual((w['i'], w['sub'], len(w['day']['m'])), (v['i'], k + 1, k + 1)); self.assertGreaterEqual(w['bars'][-1][4], v['bars'][-1][4])
        w = A['step'](dict(id=v['id'], unit='day', k=1)); self.assertEqual((w['i'], w['sub'], w['bars'][-1][:4]), (v['i'], rounds.FULL, r.rows[r.i]['p']))

    def test_play_no_minutes(self):
        v = self.go('B', 'hk', n=5)
        with self.assertRaises(Reject):
            A['step'](dict(id=v['id'], unit='min', k=1))

    def test_minutes_partial(self):
        v = self.go('A', 'fs', kind='A')
        v = A['step'](dict(id=v['id'], unit='min', k=30, have=v['i']))
        r = rounds.Round.load(v['id'])
        d = A['mins'](dict(id=v['id'], i=r.i)); self.assertEqual(len(d['m']), r.sub)
        ps = [x[0] for x in d['m']] + [d['open']]
        self.assertAlmostEqual(v['bars'][-1][1], max(ps), 3); self.assertAlmostEqual(v['bars'][-1][3], d['m'][-1][0], 3)

    def test_touch_t1(self):
        v = self.go('B', 'zt', touch=True, ban=True, t1=True, sl=3, tp=5, ratio=10, layers=5)
        self.assertEqual(v['sub'], 'touch'); self.assertTrue(v['canbuy'])
        v = A['order'](dict(id=v['id'], act='target', k=3)); self.assertEqual(v['book']['layer'], 3)
        v = A['step'](dict(id=v['id'])); self.assertNotEqual(v['book']['q'], 0)       # 买入当天不会止损（T+1）
        with self.assertRaises(Reject): A['order'](dict(id=v['id'], act='target', k=0))

    def test_future_call(self):
        bal = A['stats'](dict(acc=[x for x in A['boot']({})['accounts'] if x['mode'] == 'B'][0]['id']))['bal']       # 和别的测试合跑时余额不一定是 10000
        v = self.go('B', 'fut', lev=20, ratio=10)
        r = rounds.Round.load(v['id'])
        A['order'](dict(id=v['id'], act='full', side=1))
        self.assertAlmostEqual(r.idle, bal * .9, 1)
        c = r.rows[r.i]['p'][3]; r.rows[r.i + 1]['p'] = [c, c, c * .9, c * .9]
        v = A['step'](dict(id=v['id'])); self.assertTrue(v['call'])
        with self.assertRaises(Reject): A['step'](dict(id=v['id']))
        v = A['topup'](dict(id=v['id'], pct=15)); self.assertFalse(v['call'])
        f = A['finish'](dict(id=v['id']))['res']; self.assertLess(f['pnl'], -1000); self.assertGreater(f['pnl'], -2600)
        with self.assertRaises(Reject): self.go('B', 'fut', lev=50)

    def test_stock_page_and_max(self):
        v = A['stock'](dict(sid='sh600000')); self.assertGreater(len(v['bars']), 200)
        v = A['new'](dict(mode='A', entry='spec', cfg=dict(sid='sh600000', date='20240102', n='max'))); self.assertGreater(v['n'], 100)

    def test_history_stats(self):
        v = self.go('A', 'blind', kind='A'); a = 1
        A['order'](dict(id=v['id'], act='full')); A['step'](dict(id=v['id'], k=5)); f = A['finish'](dict(id=v['id']))
        h = A['history'](dict(acc=a)); self.assertEqual(h['rows'][0]['pnl'], f['res']['pnl'])
        s = A['stats'](dict(acc=a)); self.assertAlmostEqual(s['bal'], round(10000 + s['pnl'], 2), 2)
        self.assertEqual(len(A['review'](dict(rid=f['res']['rid']))['book']['cycles']), 1)


if __name__ == '__main__':
    unittest.main()
