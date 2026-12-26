"""席位标签：只用当时已经揭晓的记录；改过名的席位连得上；外号能改、不提前出现。"""
import os, random, sys, tempfile, unittest
from unittest import mock
from gq import engine, follow, lhb, seat


def made(n=420, seed=5):
    """造一段行情：甲买完第二天就卖，乙卖完第二天就跌，丙随便。"""
    R = random.Random(seed)
    days = [y * 10000 + m * 100 + d for y in (2021, 2022, 2023) for m in range(1, 13) for d in range(1, 21)][:n]
    B, X, Y, t = [], [], [], 0
    for k, d in enumerate(days):
        for j in range(4):
            t += 1
            s = '60000%d.SH' % j
            B.append((t, d, s, '日换手率达到20%的前5只证券', R.uniform(-1, 1) - (6 if j == 1 else 0), R.uniform(-3, 3)))
            nm = '甲营业部' if k < 200 else '甲新名营业部'
            if j == 0:
                (X if k % 2 == 0 else Y).append((t, d, s, '11', nm, 100 * (k % 2 == 0), 100 * (k % 2)))
            if j == 1:
                Y.append((t, d, s, '22', '乙营业部', 0, 100))
            if j == 2:
                X.append((t, d, s, '33', '丙营业部', 100, 90))
            Y.append((str(t), d, s, '0', '机构专用', 0, 5))
    return days, B, X, Y


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(**({'ignore_cleanup_errors': True} if sys.version_info > (3, 10) else {}))
        self.p = [mock.patch.object(seat, 'PATH', os.path.join(self.t.name, 's.db')), mock.patch.object(seat, 'NICK', os.path.join(self.t.name, 'n.json')), mock.patch.object(seat, '_c', [None]),
                  mock.patch.object(seat, '_prof', {}), mock.patch.object(seat, '_nk', [None, 0])]
        [p.start() for p in self.p]

    def tearDown(self):
        if seat._c[0]:
            seat._c[0].close()
        [p.stop() for p in self.p]
        self.t.cleanup()

    def test_tags(self):
        days, *a = made()
        seat.put(*seat.count(*a), 0, 99999)
        z = seat.prof('甲营业部', days[-1])
        self.assertIn('一日游', z['t'])
        self.assertEqual(z, seat.prof('甲新名营业部', days[-1]))       # 换过名字的是同一个席位
        self.assertIn('砸盘王', seat.prof('乙营业部', days[-1])['t'])
        self.assertEqual(seat.prof('丙营业部', days[-1])['two'], 100)
        self.assertIsNone(seat.prof('机构专用', days[-1]))
        self.assertIsNone(seat.prof('没见过的营业部', days[-1]))
        self.assertIsNone(seat.prof('甲营业部', days[10]))              # 次数不够

    def test_nofuture(self):
        """把某天及以后的数据全部删掉，那天看到的标签必须一个数都不差。"""
        days, B, X, Y = made()
        seat.put(*seat.count(B, X, Y), 0, 99999)
        for k in (150, 233, 301, 399):
            d = days[k]
            full = [seat.prof(n, d) for n in ('甲营业部', '乙营业部', '丙营业部')]
            P, _ = seat.count(*[[r for r in L if r[1] < d] for L in (B, X, Y)])
            for n, c, f in zip('甲乙丙', ('11', '22', '33'), full):
                R = [z for (q, m), z in P.items() if q == c and seat.ym(d) - seat.SPAN <= m < seat.ym(d)]
                z = [sum(x) for x in zip(*R)]
                self.assertEqual(f['n'], z[seat.N], (n, d))
                self.assertEqual(f['t'], seat.tags(z))
                self.assertAlmostEqual(f['s1'] or 0, z[seat.S1] / z[seat.NS] if z[seat.NS] else 0, places=1)

    def test_reuse(self):
        """名字后来换给别的席位用：以前的日子还是查到原来那个。"""
        days, B, X, Y = made()
        X = [r[:3] + ('44', '丙营业部') + r[5:] if r[3] == '33' and r[1] >= days[300] else r for r in X]
        seat.put(*seat.count(B, X, Y), 0, 99999)
        self.assertEqual((seat.code('丙营业部', days[299]), seat.code('丙营业部', days[300]), seat.code('丙营业部', 20200101)), ('33', '44', None))

    def test_month(self):
        """每月补一段，和一次算完的一样。"""
        days, B, X, Y = made()
        P, names = seat.count(B, X, Y)
        m = seat.ym(20220801)
        lo = 20220601
        Q, _ = seat.count(*[[r for r in L if lo <= r[1] < 20221001] for L in (B, X, Y)])
        for c in ('11', '22', '33'):
            self.assertEqual([round(x, 6) for x in P[c, m]], [round(x, 6) for x in Q[c, m]])

    def test_nick(self):
        seat.setnick('甲营业部', '老甲', 2024, '某报')
        self.assertIsNone(seat.prof('甲营业部', 20231231))
        self.assertEqual(seat.prof('甲营业部', 20240105)['k'], '老甲')
        a, b = lhb.Prof(), lhb.Prof(True)
        a('甲营业部', 20240105), b('甲营业部', 20240105)
        self.assertEqual((a.L[0]['src'], b.L[0]['src']), ('', '某报'))      # 训练里不给出处，免得露出年份
        seat.setnick('甲营业部', '我起的')
        self.assertEqual(seat.prof('甲营业部', 20100105)['k'], '我起的')
        seat.setnick('甲营业部', '')
        self.assertIsNone(seat.prof('甲营业部', 20240105))
        self.assertRaises(ValueError, seat.setnick, '机构专用', '某某')

    def test_follow(self):
        seat.setnick('甲营业部', '老甲')
        L = lambda *B: [dict(w=['x'], d=1, b=0, s=0, a=0, B=[list(b) for b in B], S=[])]
        m = {20240102: L(('机构专用', 9, 0), ('甲营业部', 5, 1), ('高盛(中国)证券有限责任公司上海', 5, 1), ('深股通专用', 1, 9)), 20240110: L(('乙营业部', 5, 1))}
        with mock.patch.object(lhb, 'of', lambda i, d=0: m):
            self.assertEqual(follow.who('x', 20240103), (20240102, ['机构', '外资券商', '@老甲']))
            self.assertEqual(follow.who('x', 20240101), (0, []))          # 还没公布的不能算
            self.assertEqual(follow.who('x', 20240109), (0, []))          # 隔太久
            self.assertEqual(follow.who('x', 20240110), (20240110, ['其他营业部']))

    def test_see(self):
        """每一笔记下开仓时已经收盘的最近一根。"""
        for see, want in ((None, 4), (5, 5)):
            b = engine.Book(10000)
            b.t, b.price, b.see = 5, 10.0, see
            b.open(1, 100)
            b.t = b.day = 7
            b.frozen = 0
            b.close()
            self.assertEqual(b.cycles[0]['v'], want)


if __name__ == '__main__':
    unittest.main()
