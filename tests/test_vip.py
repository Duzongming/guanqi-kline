"""会员功能：历史数据PK、收藏夹、指数切换、期货分时、不限根数。"""
import sys, os, json, tempfile, unittest
R0 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R0)
os.environ['GQ_DB'] = os.path.join(tempfile.mkdtemp(), 't.db')
from gq import server as S, rounds, data as D
from gq.engine import Reject
A = S.API


class T(unittest.TestCase):
    def play(self, mode, entry, n=10, **cfg):
        v = A['new'](dict(mode=mode, entry=entry, cfg=dict(cfg, n=n)))
        return v, rounds.Round.load(v['id'])

    def acts(self, i, n, unit='bar'):
        """第 2 根买、第 6 根卖，走完。"""
        for k in range(n):
            if k == 2:
                A['order'](dict(id=i, act='full', side=1))
            if k == 6:
                try:
                    A['order'](dict(id=i, act='close'))
                except Reject:
                    pass
            v = A['step'](dict(id=i, unit=unit))
        return v

    def test_watch(self):
        """自选行情：加入当天涨跌为 0，分组整体改名、删掉都不丢股票。"""
        for sid, g in (('sh600519', '白酒'), ('sz000538', '')):
            A['items'](dict(kind='watch', act='save', data=dict(sid=sid, name='x', code=sid[2:], g=g)))
        A['items'](dict(kind='stocknote', act='save', data=dict(sid='sh600519', mood=7, text='t')))
        r = {x['sid']: x for x in A['watch']({})['rows']}
        self.assertEqual(r['sh600519']['mood'], 7); self.assertEqual(r['sh600519']['since'], 0); self.assertEqual(r['sz000538']['ind'], '中成药')
        b = D.local_day('sh600519'); self.assertEqual((r['sh600519']['price'], r['sh600519']['date']), (b[-1].c, b[-1].date))
        self.assertEqual(sorted(x.get('g') or '默认' for x in A['watch'](dict(act='group', **{'from': '白酒', 'to': '消费'}))['rows']), ['消费', '默认'])
        r = A['watch'](dict(act='group', **{'from': '消费', 'to': '默认'}))['rows']; self.assertEqual([x.get('g') or '默认' for x in r], ['默认'] * 2)

    def test_stock_kinds(self):
        """港股、美股、可转债、ETF 的个股页也要能打开。"""
        for k in 'HUCE':
            i = next(x['id'] for x in D.universe().values() if x['kind'] == k)
            self.assertGreater(len(A['stock'](dict(sid=i, n=200))['bars']), 50, k)

    def test_hpk_replay(self):
        """同样的操作重走一遍，收益必须和原来那场一样；途中不给名称、日期和对手后面的收益。"""
        for m, e, c, u in (('A', 'blind', dict(kind='A'), 'bar'), ('A', 'naked', dict(kind='A'), 'bar'), ('B', 'blind', dict(ratio=50, layers=1), 'bar'), ('A', 'blind', dict(kind='A', tf='60'), 'bar'), ('A', 'blind', dict(kind='A', tf='m'), 'day'), ('B', 'fut', dict(lev=5), 'bar'), ('B', 'zt', dict(touch=False, lian='1'), 'bar')):
            v, r = self.play(m, e, **c)
            self.acts(v['id'], r.n, u)
            f = A['finish'](dict(id=v['id']))['res']
            self.assertTrue(f['rid'], (m, e))
            n0 = len(A['history'](dict(acc=1))['rows']) + len(A['history'](dict(acc=2))['rows'])
            p = A['hpk'](dict(act='new', rid=f['rid']))
            q = rounds.Round.load(p['rid'])
            self.assertEqual((q.sid, q.dates[q.s], q.n), (r.sid, r.dates[r.s], r.n))
            for k in range(q.n):
                s = json.dumps([A['get'](dict(id=p['rid'])), A['hpk'](dict(act='view', pid=p['id']))], ensure_ascii=False)
                self.assertNotIn(q.name, s); self.assertNotIn(q.sid, s); self.assertNotIn(str(q.dates[q.s]), s)
                w = A['hpk'](dict(act='view', pid=p['id'])); self.assertEqual(len(w['curve']), k + 1)
                if k == 2:
                    A['order'](dict(id=p['rid'], act='full', side=1))
                if k == 6:
                    try:
                        A['order'](dict(id=p['rid'], act='close'))
                    except Reject:
                        pass
                A['step'](dict(id=p['rid'], unit=u))
            d = A['hpk'](dict(act='end', pid=p['id']))['done']
            self.assertAlmostEqual(d['mine'], d['his'], 4, (m, e, c))
            self.assertEqual(n0, len(A['history'](dict(acc=1))['rows']) + len(A['history'](dict(acc=2))['rows']))      # PK 不写进战绩

    def test_hpk_friend(self):
        v, r = self.play('A', 'blind', kind='A'); self.acts(v['id'], r.n); A['finish'](dict(id=v['id']))
        x = json.loads(json.dumps(A['export'](dict(acc=1))))
        i = A['hpk'](dict(act='add', name='小张', data=x))['id']
        L = A['hpk'](dict(act='list', fid=i)); s = json.dumps(L, ensure_ascii=False)
        self.assertNotIn(r.name, s); self.assertNotIn(r.sid, s)
        p = A['hpk'](dict(act='new', fid=i, k=0)); self.assertEqual(p['who'], '小张')
        a = A['hpk'](dict(act='info'))['n']; A['hpk'](dict(act='end', pid=p['id'])); A['hpk'](dict(act='end', pid=p['id']))
        self.assertEqual(A['hpk'](dict(act='info'))['n'], a + 1)
        with self.assertRaises(Reject): A['hpk'](dict(act='add', data=dict(app='x')))
        A['hpk'](dict(act='del', fid=i)); self.assertEqual(A['hpk'](dict(act='info'))['friends'], [])

    def test_folders(self):
        ids = []
        for _ in range(2):
            v, r = self.play('B', 'blind'); ids.append(A['finish'](dict(id=v['id']))['res']['rid'])
        ac = A['history'](dict(acc=2))['rows'][0]['acc']
        f = A['folders'](dict(act='new', name='打板', acc=ac))['rows'][-1]['id']
        with self.assertRaises(Reject): A['folders'](dict(act='new', name='打板', acc=ac))
        A['mark'](dict(rid=ids[0], fav=True)); A['mark'](dict(ids=ids, fav=f))
        self.assertEqual({x['id']: x['n'] for x in A['folders'](dict(acc=ac))['rows']}, {1: 0, f: 2})
        self.assertEqual(A['history'](dict(acc=ac, fav=1, folder=f, sort='fav'))['total'], 2)
        self.assertEqual(A['history'](dict(acc=ac, fav=1))['total'], 2)
        A['history'](dict(acc=ac, fav=1, view='cycles', sort='fav'))
        A['folders'](dict(act='del', fid=f, acc=ac)); self.assertEqual(A['folders'](dict(acc=ac))['rows'][0]['n'], 2)
        A['mark'](dict(ids=ids, fav=0)); self.assertEqual(A['history'](dict(acc=ac, fav=1))['total'], 0)

    def test_index_switch(self):
        v, r = self.play('A', 'spec', sid='sh600000', date='20240102', kind='A', n=5)
        a = [b[17] for b in v['bars']]
        w = A['idx'](dict(id=v['id'], idx='sz399006')); b = [z[17] for z in w['bars']]
        self.assertEqual(w['idx'], 'sz399006'); self.assertNotEqual(a, b); self.assertEqual(b[-1], 1000); self.assertEqual(len(b), v['i'] + 1)
        m = A['idx'](dict(idx='sz399006', **{'from': 20240102, 'to': 20240105}))['map']; self.assertEqual(len(m), 4)
        v, r = self.play('A', 'blind', kind='A', tf='60', n=8); A['step'](dict(id=v['id']))
        w = A['idx'](dict(id=v['id'], idx='sh000300')); self.assertEqual(w['bars'][-1][17], w['bars'][-2][17])   # 当天没收盘，不给当天指数

    def test_future_minutes(self):
        v, r = self.play('A', 'blind', kind='F', tf='m', n=5)
        A['step'](dict(id=v['id'], unit='min', k=1))
        w = A['step'](dict(id=v['id'], unit='min', k=70)); d = w['day']
        self.assertEqual(len(d['m']), r.sub); self.assertEqual(len(d['tt']), d['n']); self.assertGreater(d['n'], 200)
        x = json.dumps(dict(r.view(), secs=0)); y = r.i
        r.rows[y] = dict(r.rows[y], p=[r.rows[y]['p'][0], 9e9, 1, r.rows[y]['p'][3] * 1.1]); r.mins[y] = r.mins[y][:r.sub] + [[1, 1]] * (d['n'] - r.sub)
        self.assertEqual(x, json.dumps(dict(r.view(), secs=0)))
        w = A['step'](dict(id=v['id'], unit='day')); self.assertEqual(w['sub'], rounds.FULL); self.assertEqual(w['i'], v['i'] + 1)
        w = A['step'](dict(id=v['id'], unit='day', k=2)); self.assertEqual(w['i'], v['i'] + 3)

    def test_auction(self):
        a = D.auction('sh600519', 20261222); self.assertGreater(len(a), 20)
        self.assertEqual(a[-1][0], 10); self.assertAlmostEqual(a[-1][1], 1500.0); self.assertEqual(a[-1][2], 9200)
        self.assertTrue(all(z[2] == 0 for z in a[:-1])); self.assertEqual([z[0] for z in a], sorted(z[0] for z in a))
        b = D.auction('sz002840', 20230522); self.assertEqual(b, [[10, 16.70, 23200]])
        v, r = self.play('A', 'spec', sid='sh600519', date='20261201', kind='A', n=5)
        m = A['mins'](dict(id=v['id'], i=r.i)); self.assertAlmostEqual(m['au'][-1][1], m['open'], 2)
        self.assertEqual(A['mins'](dict(id=v['id'], i=r.i + 1))['m'], [])            # 下一天的竞价不能提前给
        self.assertNotIn('au', A['mins'](dict(id=v['id'], i=r.i + 1)))

    def test_future_daily(self):
        s = D.series('FRB'); self.assertLess(s.bars[0].date, 20100101); self.assertGreater(len(s.bars), 4000)
        self.assertEqual([b.date for b in s.bars], sorted({b.date for b in s.bars}))

    def test_unlimited(self):
        v, r = self.play('A', 'blind', n='max', kind='A', allpre=True)
        self.assertEqual(r.rows and r.dates[-1], D.series(r.sid).bars[-1].date); self.assertEqual(r.dates[0], D.series(r.sid).bars[0].date)


if __name__ == '__main__':
    unittest.main()
