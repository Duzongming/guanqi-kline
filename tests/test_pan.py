"""盘中撮合、真实税费、整手：不联网，用编的数据。"""
import json, unittest
from gq import pan
from gq.engine import Book, Reject


def O(side, p, q, **k):
    return dict(dict(i='sh600000', side=side, p=p, q=q, left=q, stop=0, ahead=0), **k)


class Match(unittest.TestCase):
    def test_better_price(self):                          # 挂得比成交价高，按真实成交价买
        o = O(1, 10.1, 500)
        self.assertEqual(pan.match(o, [(10.0, 300, 0), (10.02, 400, 0)]), [(10.0, 300), (10.02, 200)])
        self.assertEqual(o['left'], 0)

    def test_queue(self):                                 # 涨停价排队：前面 1000 股没成交完，轮不到
        o = O(1, 11.0, 300, ahead=1000)
        self.assertEqual(pan.match(o, [(11.0, 600, 1)]), [])
        self.assertEqual(pan.match(o, [(11.0, 600, 1)]), [(11.0, 200)])
        self.assertEqual(o['left'], 100)

    def test_sweep(self):                                 # 封板前别人主动买，跟着扫
        self.assertEqual(pan.match(O(1, 11.0, 300, ahead=1e9), [(11.0, 600, 0)]), [(11.0, 300)])

    def test_never_above_limit(self):
        self.assertEqual(pan.match(O(1, 10.0, 300), [(10.01, 9999, 0)]), [])
        self.assertEqual(pan.match(O(-1, 10.0, 300), [(9.99, 9999, 1)]), [])

    def test_whole_lots(self):                            # 买进来都是整手
        self.assertEqual(pan.match(O(1, 10.1, 500), [(10.0, 250, 0)]), [(10.0, 200)])

    def test_stop(self):                                  # 跌到触发价，从下一笔起按市价卖
        o = O(-1, 9.0, 200, stop=9.8)
        self.assertEqual(pan.match(o, [(10.0, 500, 1), (9.8, 500, 1), (9.7, 500, 1)]), [(9.7, 200)])

    def test_opening(self):
        s = dict(o=10.2, u=11.0, dn=9.0)
        self.assertEqual(pan.opening(O(1, 10.3, 100), s), [(10.2, 100)])
        self.assertEqual(pan.opening(O(1, 10.1, 100), s), [])
        self.assertEqual(pan.opening(O(1, 11.0, 100), dict(s, o=11.0)), [])       # 一字板买不进
        self.assertEqual(pan.opening(O(-1, 9.0, 100), dict(s, o=9.0)), [])        # 一字跌停卖不出

    def test_fee(self):
        self.assertEqual(pan.fee(1, 1000, 20240102), 5.01)                         # 最低 5 元
        self.assertEqual(pan.fee(1, 100000, 20240102), 26.0)
        self.assertEqual(pan.fee(-1, 100000, 20240102), 76.0)
        self.assertEqual(pan.fee(-1, 100000, 20230801), 126.0)

    def test_lot(self):
        self.assertEqual(pan.lot('sh600000', 300, 1), 300)
        for i, q, s, l in (('sh600000', 150, 1, 0), ('sh688001', 100, 1, 0), ('sh600000', 150, -1, 250), ('sh600000', 0, 1, 0)):
            self.assertRaises(Reject, pan.lot, i, q, s, l)
        self.assertEqual(pan.lot('sh600000', 250, -1, 250), 250)
        self.assertEqual(pan.full('sh600000', 10000, 10.0), 900)
        self.assertEqual(pan.full('sh688001', 10000, 60.0), 0)

    def test_clock(self):
        self.assertEqual([pan.hm(m) for m in (0, 1, 120, 121, 240)], ['9:25', '9:31', '11:30', '13:01', '15:00'])


class Seen(unittest.TestCase):
    def day(self):
        y = pan.Day.__new__(pan.Day)
        y.S = {'a': dict(t=50, u=11.0, dn=9.0, ref=10.0, o=10.0, n=0, ev=[(80, '封板')], m=[(10.0, 100)] * 49 + [(10.7, 100)] * 30 + [(11.0, 100)] * 161, a=[1.0] * 240)}
        return y

    def test_no_leak(self):                               # 冲到 7% 之前不上榜，封板之前看不出会封
        y = self.day()
        self.assertEqual([y.seen(m) for m in (0, 49, 50)], [[], [], ['a']])
        self.assertEqual(y.row('a', 79)[3:5], [0, -1])
        self.assertEqual(y.row('a', 80)[3:5], [2, 80])


class Real(unittest.TestCase):
    def book(self, bal=10000, **k):
        b = Book(bal, dict(real=True, step=100, t1=True, ban=True, tax=.0005, **k))
        b.price = 10.0
        return b

    def test_lot_and_fee(self):
        b = self.book()
        self.assertEqual(b.maxopen(), 900)
        self.assertRaises(Reject, b.open, 1, 50)
        b.open(1, 450)                                    # 往下取整手
        self.assertEqual(b.q, 400)
        self.assertAlmostEqual(b.bal, 10000 - 5.04)
        self.assertRaises(Reject, b.close)                # T+1
        b.newday()
        b.close()
        self.assertAlmostEqual(b.bal, 10000 - 5.04 - 7.04)

    def test_poor(self):
        self.assertEqual(self.book(900).maxopen(), 0)
        self.assertEqual(self.book(1500, least=200).maxopen(), 0)

    def test_old_rule_same(self):                         # 关掉以后和原来一样
        b = Book(10000, {})
        b.price = 10.0
        b.open(1, 333)
        self.assertEqual((b.q, b.bal), (333, 9999.0))



class Seal(unittest.TestCase):
    def test_only_finished_days(self):
        """封单是全天的数：当天没走完、还没走到的都不给。"""
        from gq.rounds import Round, FULL

        class R:
            kind, tf, i, sid, dates = 'A', 'd', 1, 'sz000001', [20240102, 20240103, 20240104]
        r = R()
        for y, sub, ok in ((1, FULL, 1), (1, 240, 0), (1, 0, 0), (1, 'touch', 0), (0, 0, 1), (2, FULL, 0), (-1, FULL, 0)):
            r.sub = sub
            self.assertEqual(Round.sealday(r, y), ('sz000001', R.dates[y]) if ok else None, (y, sub))


if __name__ == '__main__':
    unittest.main()
