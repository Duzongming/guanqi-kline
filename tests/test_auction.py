import os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gq import data as D


class T(unittest.TestCase):
    def go(self, book):
        D._mem.clear()
        U = {'sz000001': dict(kind='A')}
        with mock.patch.object(D, 'universe', lambda: U), mock.patch.object(D, 'cget', lambda *a: None), mock.patch.object(D, 'cput') as put, \
             mock.patch.object(D.tdx, 'auction', lambda *a: [(555, 1000, 0, 8), (565, 1010, 30, 2)]), \
             mock.patch.object(D.tdx, 'auction_book', side_effect=[book]):
            return D.auction('sz000001', 20251210), put.called

    def test_book(self):
        r, saved = self.go([(555, 0, 10.0, 5, -2), (560, 30, 10.05, 9, 4), (564, 57, 10.1, 28, 6), (897, 3, 11, 1, 1)])
        self.assertEqual(r, [[0, 10.0, 0, 500, -200], [5.5, 10.05, 0, 900, 400], [9.95, 10.1, 0, 2800, 600], [10, 10.1, 3000, 3000, 600]])
        self.assertTrue(saved)

    def test_none(self):
        self.assertEqual(self.go([])[0], [[0, 10.0, 0], [10, 10.1, 3000]])

    def test_net_down_not_cached(self):
        """明细没取到就报错，不能把缺明细的存成最终结果。"""
        with self.assertRaises(OSError):
            self.go(OSError('断网'))

    def test_vols(self):
        D._mem.clear()
        U, got = {'sz000001': dict(kind='A'), 'IF': dict(kind='F')}, []

        def vol(m, c, d):
            got.append(d)
            if d == 20240104:
                raise OSError
            return {20240102: 966, 20240103: 0}.get(d)
        with mock.patch.object(D, 'universe', lambda: U), mock.patch.object(D, 'cget', lambda *a: None), mock.patch.object(D, 'cput'), mock.patch.object(D.tdx, 'auction_vol', vol):
            q = [20150105, 20240102, 20240103, 20240104, 20240105, 20990101]
            for _ in (0, 1):
                self.assertEqual(D.auction_vols('sz000001', q), {20150105: None, 20240102: 966, 20240103: 0, 20240104: None, 20240105: None, 20990101: None})
            self.assertEqual(D.auction_vols('IF', [20240102]), {})
        self.assertEqual(sorted(got), [20240102, 20240103, 20240104, 20240104, 20240105, 20240105])      # 取到的存下来，没取到的下次再取

    def test_no_future(self):
        from gq import server as S
        import threading
        r = mock.Mock(tf='d', i=2, dates=[1, 2, 3, 4], sid='x', lock=threading.Lock())
        with mock.patch.object(S, 'rnd', lambda a: r), mock.patch.object(D, 'auction_vols', lambda i, ds: {d: d * 10 for d in ds}):
            self.assertEqual(S.aucvol(dict(id=1, ys=[0, 2, 3, -1]))['v'], [10, 30, None, None])

    def test_closing_no_future(self):
        """收盘竞价：当天没走到收盘不给。"""
        from gq import rounds as R
        r = mock.Mock(kind='A', tf='d', i=1, sub=239, dp=2, dates=[1, 2, 3], sid='x', rows=[dict(k=2)] * 3)
        with mock.patch.object(D, 'closing', lambda i, d: [[0.15, 5.0, 100, -200]]):
            f = lambda y: R.Round.closing(r, y)
            self.assertEqual([f(0), f(1), f(2), f(-1)], [[[0.15, 10.0, 100, -200]], None, None, None])
            r.sub = R.FULL
            self.assertEqual(f(1), [[0.15, 10.0, 100, -200]])

    def test_sides_no_future(self):
        from gq import rounds as R
        day = [[1, 2]] * 240
        r = mock.Mock(kind='A', tf='d', i=1, sub=10, dates=[1, 2, 3], sid='x')
        with mock.patch.object(D, 'sides', lambda i, d: day):
            f = lambda y: R.Round.sides(r, y)
            self.assertEqual([f(0), f(1), f(2), f(-1)], [[240, 480], [10, 20], None, None])
            r.sub = 'touch'
            r._tk = lambda y: None
            self.assertIsNone(f(1))

    def test_facts_hidden(self):
        from gq import rounds as R
        r = mock.Mock(kind='A', known=False, dates=[20200103, 20200106, 20200107], sid='x', zg=None)
        ev = [dict(date=20100101, zong=5.0), dict(date=20200106, zong=6.0), dict(date=20200107, zong=9.0)]
        with mock.patch.object(D, 'profile', lambda i: dict(ss=20200101, lt=1.0, dy='安徽', gn=['甲'], zy='乙', dw='丙')), mock.patch.object(D, 'free_shares', lambda i: 3), mock.patch.object(D, 'events', lambda i: ev):
            r.ck = [[0, 2.0, 1, 2], [2, 3.0, 2, 3]]
            v = R.Round._facts(r, 1)
            self.assertEqual(v['ck'], [[0, 2.0, 1, 2]])
            self.assertEqual((v['age'], v['zg']), (5, [[0, 5e4], [1, 6e4]]))        # 之后的股本变动不给
            self.assertFalse({'dy', 'gn', 'zy', 'dw'} & set(v))
            r.known = True
            self.assertEqual(R.Round._facts(r, 2)['gn'], '甲')


if __name__ == '__main__':
    unittest.main()
