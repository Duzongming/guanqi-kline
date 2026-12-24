"""电脑PK 的高手：不偷看后面、缺数据不出错、三档都能打；竞价题的归类。不联网。"""
import sys, os, math, random, unittest
from types import SimpleNamespace as O
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gq import brain, pk, quiz as Q, data as D


def rows(n, seed=1):
    g, c, r = random.Random(seed), 10.0, []
    for k in range(n):
        p, o = c, c * (1 + g.gauss(0, .005))
        c = max(p * .905, min(p * 1.095, o * (1 + g.gauss(0, .02))))
        r.append(dict(p=[o, max(o, c) * 1.005, min(o, c) * .995, c], v=g.randint(10000, 90000), t=2.0, i=1000 * math.exp(g.gauss(0, .01)), l=[p * 1.1, p * .9]))
    return r


class T(unittest.TestCase):
    def test_no_peek(self):
        a = rows(400)
        for d in (20100101, 20200101):
            g = brain.guess(a, 300, 399, d)
            self.assertEqual(len(g), 100); self.assertTrue(all(abs(x) < .3 for z in g for x in z)); self.assertGreater(len(set(g)), 20)
            b = a[:351] + [dict(x, p=[1.0] * 4, v=1, i=0, l=None) for x in a[351:]]
            self.assertEqual(brain.guess(b, 300, 350, d), g[:51])
        self.assertNotEqual(brain.guess(a, 300, 320, 20100101), brain.guess(a, 300, 320, 20200101))

    def test_missing(self):
        """上市不久、没有大盘、没有涨跌停价也能判断。"""
        a = [dict(x, i=0, l=None, t=0) for x in rows(80)]
        self.assertEqual(len(brain.guess(a, 0, 79, 20200101)), 80)

    def test_bot(self):
        a = rows(400); g = brain.guess(a, 250, 399, 20200101)
        for _, _, z, _ in pk.LEVELS.values():
            for t in pk.TEMPER:
                self.assertEqual(len(pk._bot(a, 250, 399, 0, None if z is None else pk._wish(g, z, t))), 150)
        up = [(True, False)] * 150
        self.assertAlmostEqual(pk._bot(a, 250, 399, 0, up)[-1], a[399]['p'][3] / a[250]['p'][3] - 1, delta=.002)

    def test_peek(self):
        """只有宗师、股神偷看，偷看越多赚得越多；不偷看的天和大师一样。"""
        self.assertEqual([k for k, v in pk.LEVELS.items() if v[3]], ['gm', 'god'])
        a = rows(400); w = pk._wish(brain.guess(a, 250, 399, 20200101), 0, pk.TEMPER[0])
        self.assertEqual(pk._peek(w, a, 250, 0), w)
        pk.R.seed(5); n = sum(x != y for x, y in zip(pk._peek(w, a, 250, .15), w)); self.assertTrue(3 < n < 40, n)
        for k, (b, s) in enumerate(pk._peek(w, a, 250, 1)[:-1]):
            r = a[251 + k]['p'][3] / a[250 + k]['p'][3] - 1
            if abs(r) > .001:
                self.assertEqual((b, s), (r > 0, r < 0))
        f = lambda p: sum(pk._bot(a, 250, 399, 0, pk._peek(w, a, 250, p))[-1] for _ in range(30)) / 30
        self.assertTrue(f(0) < f(.15) < f(1)); pk.R.seed()

    def test_auday(self):
        """竞价题只按昨天、开盘和收盘归类。"""
        m = dict(kind='A', name='x', board='主板', code='600000')

        def s(o, c, yc=10.0, yh=10.2):
            B = [O(date=20260100 + k, o=10, h=10.2, l=9.8, c=10.0, v=1e6) for k in range(3)] + [O(date=20260104, o=10, h=yh, l=9.8, c=yc, v=1e6), O(date=20260105, o=o, h=max(o, c), l=min(o, c), c=c, v=1e6)]
            return O(meta=m, bars=B, ref=[10, 10, 10, 10, yc], limit=[(11, 9)] * 4 + [(D.rnd(yc * 1.1), D.rnd(yc * .9))], label=[''] * 5, halt=[0] * 5, factor=[1] * 5)
        self.assertIs(Q._auday('au_qiang', s(10.5, 10.0), 4), True); self.assertIs(Q._auday('au_qiang', s(10.5, 10.8), 4), False); self.assertIsNone(Q._auday('au_qiang', s(10.0, 9.0), 4)); self.assertIsNone(Q._auday('au_qiang', s(11, 11), 4))
        self.assertIsNone(Q._auday('au_rzq', s(9.9, 9.5), 4)); self.assertIs(Q._auday('au_rzq', s(9.9, 9.5, yh=11), 4), True); self.assertIs(Q._auday('au_rzq', s(9.9, 10.2, yh=11), 4), False)
        self.assertIs(Q._auday('au_xi', s(9.7, 10.2), 4), True); self.assertIs(Q._auday('au_xi', s(9.7, 9.5), 4), False)

    def test_auday_up(self):
        """昨天走弱或涨停、今天能不能封住的三种题。"""
        def s(o, c, yc, yh):
            B = [O(date=20260100 + k, o=10, h=10.2, l=9.8, c=10.0, v=1e6) for k in range(3)] + [O(date=20260104, o=10, h=yh, l=9.8, c=yc, v=1e6), O(date=20260105, o=o, h=max(o, c), l=min(o, c), c=c, v=1e6)]
            return O(bars=B, ref=[10, 10, 10, 10, yc], limit=[(11, 9)] * 4 + [(D.rnd(yc * 1.1), D.rnd(yc * .9))], label=[''] * 5, halt=[0] * 5)
        for k, w in (((10.3, 11, 10, 11), True), ((10.3, 10.1, 10, 11), False), ((10.3, 10.6, 10, 11), None), ((10.3, 11, 10, 10.2), None), ((10.1, 11, 10, 11), None)):
            self.assertIs(Q._auday('au_feng', s(*k), 4), w, k)
        for k, w in (((11.3, 12.1, 11, 11), True), ((11.3, 11, 11, 11), False), ((11, 12.1, 11, 11), None), ((10.3, 11, 10, 11), None)):
            self.assertIs(Q._auday('au_jj', s(*k), 4), w, k)
        for k, w in (((10.7, 11.6, 11, 11), True), ((10.7, 10.4, 11, 11), False), ((10.9, 11.6, 11, 11), None)):
            self.assertIs(Q._auday('au_fan', s(*k), 4), w, k)

    def test_books(self):
        """每本练习册都分了组，每组都有题；日线题按第二天归类。"""
        self.assertEqual(sorted(k for _, ks in Q.GROUPS for k in ks), sorted(Q.BOOKS))

        def s(*c):
            c = [10.0] * 15 + list(c); ref = [10.0] + c[:-1]
            return O(bars=[O(o=r, h=max(r, z) + .01, l=min(r, z), c=z, v=1e6) for r, z in zip(ref, c)], ref=ref, limit=[(D.rnd(r * 1.1), D.rnd(r * .9)) for r in ref], factor=[1] * len(c), halt=[0] * len(c)), c, 15
        self.assertIs(Q._lian2(*s(11, 12.1)), True); self.assertIs(Q._lian2(*s(11, 11)), False); self.assertIsNone(Q._lian2(*s(11, 11.5))); self.assertIsNone(Q._lian2(*s(10.5, 11)))
        self.assertIs(Q._he(*s(11, 10)), True); self.assertIs(Q._he(*s(11, 11.2)), False); self.assertIsNone(Q._he(*s(11, 10.8)))
        z, c, x = s(11, 12.1, 12)
        self.assertIsNone(Q._lian2(z, c, 16)); self.assertIs(Q._lian3(z, c, 16), False)
        z.halt[17] = 3
        self.assertIsNone(Q._lian3(z, c, 16))
        for a, w in (((11, 12.1, 12, 13.2, 13, 13, 13, 13), True), ((11, 12.1, 12, 12, 12, 11, 11, 11), False)):
            z, c, x = s(*a)
            self.assertIs(Q._duan(z, c, 17), w)

    def test_st_limit(self):
        m = dict(kind='A', name='*ST甲', board='主板', code='600000')
        self.assertEqual(D.limit_pct(m, 20260703, 999, True), .05); self.assertEqual(D.limit_pct(m, 20260706, 999, True), .10)

    def test_guess(self):
        """快速练手：猜对猜错、收益方向、复权基准。"""
        from unittest import mock
        from gq import guess as Z, signals, db
        n = 330; c = [10.0] * 300 + [10 + .1 * k for k in range(1, 31)]; f = [1.0] * 305 + [2.0] * 25          # 第 305 根除权
        c = [x / y for x, y in zip(c, f)]
        s = O(meta=dict(id='sh600000', name='甲', code='600000', kind='A'), bars=[O(date=20230000 + k, o=x, h=x, l=x, c=x, v=1, amt=1) for k, x in enumerate(c)], factor=f, ref=c, limit=[None] * n, shares=[1] * n)
        q = dict(sid='sh600000', date=20230299, days=10, pool='any'); kept = {}
        with mock.patch.object(D, 'series', lambda i, net=True: s), mock.patch.object(Z.quiz, 'bars', lambda i, a, z, b=None: [[a + k, b] for k in range(z - a + 1)]), mock.patch.object(db, 'one', lambda *a: dict(data=db.J(q))), \
                mock.patch.object(db, 'run', lambda t, *a: kept.update(d=a[0])), mock.patch.object(db, 'q', lambda *a: [dict(data=kept['d'])]):
            for way, ok in (('up', True), ('down', False)):
                a = Z.answer(1, way, 9)
                self.assertIs(a['ok'], ok); self.assertAlmostEqual(a['r'], .1, 4); self.assertEqual((a['conf'], len(a['after']), a['after'][0]), (3, 20, [300, 299]))
                self.assertAlmostEqual(a['stats']['avg'], .1 if ok else -.1, 4); self.assertEqual(a['stats']['run'], int(ok))
            for way in ('left', None):
                with self.assertRaises(Exception):
                    Z.answer(1, way, 1)
            with mock.patch.object(D, 'local_day', lambda i: [O(date=20230000 + k, c=100 + k) for k in range(n)]):
                p = signals.check(dict(sid='sh600000', dir='down', days=10, date=20230299, price=10))
                self.assertEqual((p['state'], p['win'], p['gone']), ('到期', False, 10)); self.assertAlmostEqual(p['r'], -.1); self.assertAlmostEqual(p['worst'], -.1); self.assertAlmostEqual(p['idx'], 409 / 399 - 1)
                self.assertFalse(signals.check(dict(sid='sh600000', dir='down', days=5, date=20230200, price=10))['win'])     # 没动不算对
                self.assertEqual(signals.check(dict(sid='sh600000', dir='up', days=20, date=20230319, price=10))['state'], '进行中')

    def test_span(self):
        from gq import pick as P
        with self.assertRaises(P.NoPick):
            P.span({'from': '1998-01', 'to': '1999-12'})
        self.assertEqual(P.span({'from': '2005-01', 'to': '2006-12'}), (20050100, 20061231))

    def test_rest(self):
        """触板或走到一半以后，剩下那段的高低不含已经走过的。"""
        from gq import rounds as Z
        r = Z.Round(); r.rows = [dict(p=[10, 11, 9.5, 11], l=[11, 9])]; r.i = 0; r.mins = {0: [[9.5, 1], [10.2, 1], [11, 1], [10.8, 1], [11, 1]]}; r.book = O(price=11)
        for u, w in (('touch', [11, 11, 10.8, 11]), (1, [11, 11, 10.2, 11]), (0, [10, 11, 9.5, 11]), (Z.FULL, [10, 11, 9.5, 11])):
            r.sub = u
            self.assertEqual(r._rest(), w, u)
        r.sub, r.mins = 'touch', {0: []}
        self.assertEqual(r._rest(), [11, 11, 11, 11])

    def test_aubook(self):
        way = [[k, 10 + k * .05, 0, 1000 + k * 100, 50] for k in range(10)] + [[9.5, 10.5, 0, 2100, 50]]
        a = way + [[10, 10.6, 60000, 60000, 50]]
        self.assertTrue(Q._aubook('au_qiang', a, 1e6)); self.assertFalse(Q._aubook('au_qiang', a, 1e7)); self.assertTrue(Q._aubook('au_rzq', a, 1e6)); self.assertFalse(Q._aubook('au_xi', a, 1e6)); self.assertFalse(Q._aubook('au_qiang', a[-1:], 1e6))
        self.assertTrue(Q._aubook('au_xi', way[::-1][:0] + way + [[10, 9.8, 60000, 60000, -50]], 1e6))


if __name__ == '__main__':
    unittest.main()
