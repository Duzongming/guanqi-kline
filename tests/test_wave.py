"""妖股、龙头名录：分波、归类、抽起点。"""
import unittest
from unittest import mock
from gq import data as D, wave


def made(moves, i='sh600001', d0=20230101, new=False):
    """moves：每天涨幅，'u' 是涨停 → Series"""
    p, B, ref, lim = 10.0, [], [], []
    for k, m in enumerate([0] * 70 + list(moves)):
        r = p
        u = (D.rnd(r * 1.1), D.rnd(r * .9))
        p = u[0] if m == 'u' else D.rnd(r * (1 + m))
        B.append(D.Bar(d0 + k, r, max(r, p), min(r, p), p, 1000, 1000))
        ref.append(r)
        lim.append(u)
    n = len(B)
    return D.Series(dict(id=i, name='甲', board='主板', kind='A', code=i[2:]), B, [1.0] * n, ref, lim, [''] * n, [1e6] * n, [0] * n)


class T(unittest.TestCase):
    def setUp(self):
        self.p = [mock.patch('gq.pick.listed', lambda s: False), mock.patch.object(D, 'industries', lambda: {'T1': ('某业', ['a', 'b', 'c', 'd', 'e'])}), mock.patch.object(D, 'EASE', 0)]
        [p.start() for p in self.p]

    def tearDown(self):
        [p.stop() for p in self.p]

    def test_split(self):
        s = made(['u'] * 7 + [-.09] * 4 + [0] * 20 + ['u', 'u', -.08, -.08, -.08] + [0] * 20)
        a, b = wave.split(s)
        self.assertEqual((a[0], a[1], a[2]), (69, 76, 7))
        self.assertGreater(a[4], .9)                       # 7 连板涨 95%
        self.assertLess(a[6], -.3)
        self.assertEqual((b[2], b[4]), (2, 0))             # 不到 3 个涨停不算 10 天涨幅

    def test_halt(self):
        """停牌很久再跳上去的，不和停牌前连成一波。"""
        s = made(['u'] * 3 + [3] + ['u'] * 2 + [-.09] * 4 + [0] * 20)
        s.limit[73] = None
        s.bars[73:] = [b._replace(date=b.date + 200) for b in s.bars[73:]]
        self.assertEqual([z[:3] for z in wave.split(s)], [(69, 72, 3), (73, 75, 2)])
        self.assertEqual((wave.gap(20240930, 20241008), wave.gap(20241231, 20250102), wave.gap(20141024, 20151117) > 300), (8, 1, True))

    def test_lonely(self):
        """十几天前孤零零的一个板，不算启动。"""
        a = wave.split(made(['u'] + [.002] * 13 + ['u'] * 4 + [0] * 20))
        self.assertEqual([z[:3] for z in a][-1], (83, 87, 4))

    def test_class(self):
        dn = [-.09] * 4 + [0] * 20
        S = dict(a=made(['u'] * 8 + dn), b=made([0, 'u', 'u', 'u'] + dn), c=made([0, 0, 'u', 'u'] + dn), d=made([0, 0, 'u'] + dn), e=made([0] * 40 + ['u'] * 5 + dn))
        W, H, M = wave.scan(list(S), S.__getitem__)
        k = {w[0]: w[9] for w in W}
        self.assertEqual(k, dict(a='b', b='x', c='x', e='x'))      # a 妖股兼龙头；e 五连板但没有同行一起涨
        d = str(S['a'].bars[72].date)                       # 那天 a 3连板、b 2连板、c d 首板
        self.assertEqual((H['T1'][d], M[d][:3]), ([4, 3], [4, 0, 3]))
        self.assertAlmostEqual(M[d][3], .1, places=2)

    def test_spots(self):
        """好坏两种的起点条件一样：都是收盘创新高的日子；差别只在后面。"""
        s = made(['u'] * 9 + [-.09] * 4 + [0] * 20)
        w = ['sh600001', s.bars[69].date, s.bars[78].date]
        self.assertEqual(wave.spots(s, w, 1, True), [70, 71])
        self.assertEqual(wave.spots(s, w, 1, False), [])
        self.assertEqual(wave.spots(s, w, 2, True), [72, 73, 74, 75, 76])
        self.assertEqual(wave.spots(s, w, 3, False), [76, 77, 78])
        p = [b.c for b in s.bars]
        self.assertTrue(all(p[78] >= 1.25 * p[x] and p[x] >= 1.5 * p[69] for x in wave.spots(s, w, 3, True)))

    def test_of(self):
        s = made(['u'] * 9 + [-.09] * 4 + [0] * 20)
        w = ['sh600001', s.bars[69].date, s.bars[78].date, 9, 1.35, 1.35, 9, 0, -.3, 'y', 0, 0]
        with mock.patch.object(wave, 'table', lambda: dict(w=[w])), mock.patch.object(D, 'series', lambda *a: s), mock.patch.object(D, 'industry', lambda i: ''):
            r = wave.of('sh600001', s.bars[72].date)
            self.assertEqual((r['at'], r['up'], r['left'], r['k']), (3, 3, 6, 'y'))
            self.assertAlmostEqual(r['more'], .77, places=1)
            self.assertIsNone(wave.of('sh600001', s.bars[90].date))

    def test_unit(self):
        """早年日线的量，来源不同有的是手有的是股，都要换成股。"""
        self.assertEqual(D._unit([[20150105, 10, 10, 10, 10.0, 5000, 50000]] * 3), 1)
        self.assertEqual(D._unit([[20150105, 10, 10, 10, 10.0, 50, 50000]] * 3), 100)
        self.assertEqual(D._unit([[20150105, 10, 10, 10, 10.0, 50, 0]]), 100)

    def test_boards(self):
        self.assertEqual(wave.boards([1, 0, 0, 0, 0, 1, 0, 1, 1], 8), (4, 3, 2))      # 4天3板，2连板
        self.assertEqual(wave.boards([0, 1, 0], 2), (2, 1, 0))
        self.assertEqual(wave.boards([1, 0, 0, 0, 0], 4), (0, 0, 0))

    def test_seal(self):
        m = [[z, 1] for z in (10, 11, 11, 10.9, 11, 11)]
        self.assertEqual(wave.seal(m, 11), [2, 1, 1])
        self.assertEqual(wave.seal(m[:4], 11), [2, 1, 0])
        self.assertIsNone(wave.seal(m[:1], 11))


if __name__ == '__main__':
    unittest.main()
