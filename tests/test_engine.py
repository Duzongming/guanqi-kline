"""用实际成交算例核对撮合。"""
import sys, os, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gq.engine import Book, Reject


def A(bal=10000, **k):
    b = Book(bal, k)
    return b


class T(unittest.TestCase):
    def test_market_whole_shares(self):
        b = A(); b.price = 19.0
        self.assertEqual(b.maxopen(), 526)
        b.open(1, 526)
        self.assertEqual(b.fees, 3.00)

    def test_short5x_real_round(self):
        b = A(13226.21, lev=5, short=True); b.price = 4.17
        self.assertEqual(b.maxopen(), 15835)
        b.open(-1, 15835); v = b.view()
        self.assertEqual((v['equity'], v['avail'], v['margin'], v['liq']), (13206.40, 0.01, 13206.39, 4.54))
        b.feed(4.18, 4.23, 4.10, 4.13); v = b.view()
        self.assertEqual((v['equity'], v['avail'], v['margin']), (13839.80, 760.09, 13079.71))
        self.assertAlmostEqual(v['keep'], 1.0581, 4)
        # 同一根同时碰到止损 4.38 和强平价 4.54：强平优先
        b.price = 4.27
        b.protect('tp', 4.04); b.protect('sl', 4.38)
        b.feed(4.26, 4.54, 4.22, 4.35)
        self.assertTrue(b.liq); self.assertEqual(b.q, 0); self.assertEqual(b.orders, [])
        self.assertAlmostEqual(b.equity, 7325.88, 1)
        self.assertEqual(b.fills[0]['pnl'] if b.fills[0].get('pnl') else [f for f in b.fills if f['why'] == '自动强平'][0]['pnl'], -5880.52)

    def test_pending(self):
        b = A(7325.89, lev=5, short=True); b.price = 4.35
        with self.assertRaises(Reject): b.place('limit', 1, 4.5, 2000)
        b.place('limit', 1, 4.3, 2000); self.assertEqual(b.view()['avail'], 5602.31)
        b.place('limit', 1, 4.1, 1000); self.assertEqual(b.view()['avail'], 4780.08)
        b.place('limit', -1, 4.6, 1000); self.assertEqual(b.view()['avail'], 3857.70)
        b.place('up', 1, 4.55, 500); b.place('down', 1, 4.2, 500)
        self.assertEqual(b.view()['avail'], 3857.70)
        b.feed(4.34, 4.39, 4.28, 4.32)
        self.assertEqual((b.q, b.avg), (2000, 4.3)); self.assertFalse([o for o in b.orders if o['side'] < 0])
        b.feed(4.3, 4.49, 4.27, 4.38); b.feed(4.33, 4.33, 4.0, 4.09)
        self.assertEqual(b.q, 3500)
        self.assertEqual([f['price'] for f in b.fills if f.get('open')], [4.3, 4.1, 4.2])
        b.feed(4.04, 4.11, 4.03, 4.08); v = b.view()
        self.assertEqual((v['equity'], v['liq'], v['pnl']), (6801.45, 2.38, -524.44))

    def test_gap_open(self):
        b = A(6797.16, lev=5); b.price = 4.15
        b.place('limit', 1, 4.13, 1000); b.place('down', 1, 4.12, 1000)
        b.feed(4.1, 4.11, 4.03, 4.03)
        self.assertEqual([f['price'] for f in b.fills], [4.1, 4.1]); self.assertEqual(b.view()['equity'], 6654.70)

    def test_first_placed_wins(self):
        for order, px in ((('tp', 'sl'), 3.91), (('sl', 'tp'), 3.89)):
            b = A(6000); b.price = 3.9; b.open(1, 1000)
            for o in order: b.protect(o, 3.91 if o == 'tp' else 3.89)
            b.feed(3.9, 3.99, 3.88, 3.97)
            self.assertEqual(b.fills[-2]['price'], px); self.assertEqual(b.orders, [])

    def test_trailing(self):
        b = A(5973.77, trail='diff'); b.price = 4.88
        self.assertEqual(b.maxopen(), 1223); b.open(1, 1223)
        b.price = 4.95; b.protect('sl', 4.80)
        b.feed(4.87, 5.15, 4.83, 5.02); self.assertEqual(b.orders[0]['price'], 5.00)
        b.feed(4.96, 5.07, 4.88, 5.02)
        self.assertEqual(b.q, 0); self.assertAlmostEqual(b.equity, 6068.00, 1)

    def test_t1_limit(self):
        b = A(t1=True, ban=True); b.price = 10; b.open(1, 100)
        with self.assertRaises(Reject): b.close()
        b.newday(); b.feed(9, 9, 9, 9, 11, 9)
        with self.assertRaises(Reject): b.close()          # 封跌停
        b.newday(); b.feed(9.9, 9.9, 9.9, 9.9, 9.9, 8.1)
        with self.assertRaises(Reject): b.open(1, 100)     # 封涨停
        b.close(); self.assertEqual(b.q, 0)

    def test_limit_board_blocks_orders(self):
        b = A(ban=True); b.price = 10; b.place('up', 1, 10.5, 100)
        b.feed(11, 11, 11, 11, 11, 9); self.assertEqual(b.q, 0)
        b.feed(11.5, 12, 11.2, 11.8, 12.1, 9.9); self.assertEqual(b.q, 100)

    def test_b_fraction_layers(self):
        b = Book(10000, dict(frac=True)); b.price = 7.77; b.open(1, b.maxopen())
        self.assertAlmostEqual(b.view()['value'], 9997.0, 1); self.assertAlmostEqual(b.avail, 0, 2)
        b = Book(10000, dict(frac=True)); b.price = 10; b.target(2, 5); self.assertAlmostEqual(b.margin, 4000, -1)
        b.target(5, 5); self.assertAlmostEqual(b.avail, 0, 1); b.target(1, 5); self.assertAlmostEqual(b.margin, 2000, -1)

    def test_b_autos(self):
        b = Book(10000, dict(frac=True, tp=.2, sl=.08)); b.price = 10; b.open(1, 100)
        b.feed(10, 12.5, 9.5, 12); self.assertAlmostEqual(b.fills[1]['price'], 12.0036, 4)
        b = Book(10000, dict(autosell=5)); b.price = 10; b.open(1, 100)
        for k in range(4): b.newday(); b.feed(10, 10, 10, 10)
        self.assertEqual(b.q, 0)

    def test_b_measured(self):
        """止损按成本价，平仓费按净值；2 倍、20 倍杠杆。"""
        b = Book(1008.42, dict(frac=True, sl=.03)); b.price = 4.76; b.open(1, b.maxopen())
        self.assertAlmostEqual(b.equity, 1008.12, 2); b.feed(4.73, 4.74, 4.45, 4.47); self.assertAlmostEqual(b.equity, 977.88, 1)
        b = Book(10000, dict(frac=True, lev=5, short=True, call=True)); b.price = 3519; b.open(1, b.maxopen())
        self.assertAlmostEqual(b.cost, 3520.06, 2); b.feed(3500, 3523, 3490, 3523); self.assertAlmostEqual(b.equity, 10041.82, 1)
        b = Book(1376.9, dict(frac=True, lev=20, short=True, call=True)); b.price = 5750; b.open(1, b.maxopen())
        self.assertAlmostEqual(b.view()['rate'], -.006, 4); b.feed(5700, 6022, 5618, 5771); self.assertAlmostEqual(b.equity, 1469.22, 1)
        b.feed(5767, 5767, 5390, 5391); self.assertAlmostEqual(b.equity, -350.18, 0); b.topup(351.11); self.assertAlmostEqual(b.view()['rate'], -.9995, 3)

    def test_cycle_net_of_fees(self):
        b = A(6245.41, lev=5); b.price = 3.43; b.open(1, 9090); b.protect('sl', 3.42); b.feed(3.41, 3.66, 3.41, 3.59)
        c = b.cycles[0]; self.assertEqual((c['pnl'], c['fee']), (-200.45, 18.65)); self.assertAlmostEqual(c['rate'], -.0321, 4)

    def test_fraction_step(self):
        b = A(); b.price = 19250.0
        self.assertEqual(b.maxopen(), 0)
        b = A(step=.01); b.price = 19250.0
        self.assertEqual(b.maxopen(), .51)
        b.open(1, .51); b.close(.17); self.assertAlmostEqual(b.q, .34, 6)
        b.price = 19500.0; b.close(.34)
        self.assertEqual((b.q, len(b.cycles)), (0, 1)); self.assertGreater(b.bal, 10000)
        old = b.dump(); old['cfg'] = {k: v for k, v in old['cfg'].items() if k != 'step'}       # 旧存档没有这一项
        self.assertEqual(Book.load(old).view()['step'], 1)

    def test_move(self):
        """改价：钱不够时少挂，方向不对时原单不动，止损能往上提。"""
        b = A(step=100); b.price = 10.0; b.place('limit', 1, 9.5, 1000); i = b.orders[0]['id']
        b.move(i, 9.99); self.assertEqual((b.orders[0]['price'], b.orders[0]['qty'], len(b.orders)), (9.99, 1000, 1))
        for p in (10, 11, 0):
            self.assertRaises(Reject, b.move, i, p)
        self.assertEqual(b.orders[0]['price'], 9.99); self.assertRaises(Reject, b.move, 99, 9)
        b.cancel(i); b.open(1, 500); b.protect('sl', 9.0); b.protect('tp', 11.0); s, t = b.orders
        b.move(s['id'], 9.6); b.move(t['id'], 10.5); self.assertEqual((s['price'], t['price']), (9.6, 10.5))
        self.assertRaises(Reject, b.move, s['id'], 10.1); self.assertRaises(Reject, b.move, t['id'], 9.9)

    def test_roundtrip_dump(self):
        b = A(); b.price = 5; b.open(1, 10); self.assertEqual(Book.load(b.dump()).view(), b.view())


if __name__ == '__main__':
    unittest.main()
