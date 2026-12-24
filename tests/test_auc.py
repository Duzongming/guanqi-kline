"""每天自动下载竞价：什么时候该取、存取、9:25 到 9:30 之间用报价的量、休市不存。不联网。"""
import datetime as dt, os, shutil, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gq import auc as A, data as D, fetch as F, live as V, tide as K, upd as U

Z = dt.timezone(dt.timedelta(hours=8))
at = lambda d, h, m, s=0: dt.datetime(2026, 12, d, h, m, s, tzinfo=Z)         # 24 日是周四
IDS = ['sh600000', 'sz000001', 'sz300001']


def q(price, vol, day, pre=10.0):
    v = [''] * 40
    v[3], v[4], v[5], v[30], v[35] = str(price), str(pre), str(price), '%d092503' % day, '%s/%s/%s' % (price, vol, price * vol * 100)
    return v


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.now = at(24, 9, 25, 30); self.day = 20261224; self.end = 20261223; self.calls = []
        import struct
        row = struct.pack('<IIIIIfII', 20261223, 1000, 1000, 1000, 1000, 1e6, 50000, 65536)
        for p in [mock.patch.object(D, 'CACHE', self.d), mock.patch.object(A, 'bj', lambda: self.now), mock.patch.object(U, 'ends', lambda: self.end), mock.patch.object(D, 'universe', lambda: {i: dict(kind='A', name=i) for i in IDS}),
                  mock.patch.object(U, '_qt', lambda b: {i: q(10.5, 300, self.day) for i in b}), mock.patch.object(U, '_row', lambda i: row), mock.patch.object(A.D, 'book', self.book), mock.patch.object(D, 'auc_final', lambda i, d: (10.6, 40000)),
                  mock.patch.dict(A.st, run=False, err='', t=0.0), mock.patch.dict(F.st, ok=True, run=False), mock.patch.object(U, 'go', lambda a=None, *z: self.calls.append(a)), mock.patch.object(U, 'early', lambda: 0), mock.patch.object(K, 'meta', lambda k: 0)]:
            p.start(); self.addCleanup(p.stop)
        A._have[0] = None; A._ix.clear(); A._off.clear(); A._redo.clear(); A._day[0] = 0; A._chk[0] = A._seen[0] = 0; D._mem.clear()
        self.addCleanup(shutil.rmtree, self.d, True)

    def book(self, i, d):
        return [(555, 0, 10.2, 100, -20), (560, 0, 10.4, 200, 10), (564, 57, 10.5, 280, 33)]

    def wipe(self):
        os.remove(A._path(self.day)); A._have[0] = None; A._ix.clear()

    def test_want(self):
        self.assertEqual(A.want(at(24, 9, 25, 0)), 20261223)            # 还没到点，先补上一个交易日
        self.assertEqual(A.want(at(24, 9, 25, 20)), 20261224)
        self.assertEqual(A.want(at(24, 20, 0)), 20261224)               # 晚上才打开也补当天
        self.end = 20261225
        self.assertEqual(A.want(at(26, 10, 0)), 20261225)               # 周末补周五
        A._off.add(20261224); self.end = 20261223
        self.assertEqual(A.want(at(24, 10, 0)), 20261223)               # 今天休市

    def test_live(self):
        """开盘前取的：量用报价里的，是准的。"""
        self.assertEqual(A.grab(20261224), 3)
        self.assertEqual(A.dates(), [20261224]); self.assertEqual(A.want(), 0)
        r = A.index(20261224)['ix']['sh600000']; self.assertEqual(r[2:], [10.5, 30000, 3300, 10.0, 50000, 1])
        a, ex = A.get('sh600000', 20261224); self.assertTrue(ex); self.assertEqual(a[0], [0, 10.2, 0, 10000, -2000]); self.assertEqual(a[-1], [10, 10.5, 30000, 30000, 3300])

    def test_two(self):
        """先存价和量，再补明细；明细没补完就断了要接着补，9:25 的准量不能丢。"""
        seen = []

        def book(i, d):
            v = A.index(d)
            seen.append((v['part'], len(v['ix']), v['ix'][i][3], v['ix'][i][7], len(A.get(i, d)[0])))
            raise OSError('断了')
        with mock.patch.object(A.D, 'book', book):
            A._run(self.day)
        self.assertEqual(seen, [(True, 3, 30000, 1, 1)] * 3)
        self.assertTrue(A.part(self.day)); self.assertEqual(A.want(), self.day)
        self.now = at(24, 10, 0)                                       # 开盘以后再补：报价里已经是盘中的量
        with mock.patch.object(U, '_qt', lambda b: {i: q(11.0, 9999, self.day) for i in b}), mock.patch.object(D, 'auc_final', lambda i, d: None):
            self.assertEqual(A.want(), self.day); A._run(self.day)
        r = A.index(self.day)['ix']['sh600000']; self.assertEqual(r[2:], [10.5, 30000, 3300, 10.0, 50000, 1])
        self.assertFalse(A.part(self.day)); self.assertEqual(A.want(), 0); self.assertEqual(len(A.get('sh600000', self.day)[0]), 4)

    def test_livebar(self):
        """盘中的个股页：日线后面接上当天的，训练用的日线不变；报价不是今天的、没开盘、周末都不接。"""
        B = [D.Bar(20261216 + k, 10, 10.2, 9.9, 10.0, 1000, 1e4) for k in range(8)]
        m = dict(id='sh600000', kind='A', name='x', code='600000', board='主板', st=False)
        s = D.Series(m, B, [1.0] * 8, [10] * 8, [None] * 8, [''] * 8, [0.0] * 8, [0] * 8)
        z = [''] * 40; z[3], z[4], z[5], z[33], z[34], z[30], z[35], z[38] = '10.4', '10.0', '10.1', '10.5', '10.0', '20261224100003', '10.4/300/312000', '1.2'
        with mock.patch.object(D, 'universe', lambda: {'sh600000': m}), mock.patch.object(D, 'series', lambda i, net=True: s), mock.patch.object(D, 'events', lambda i: []), mock.patch.object(D, 'calendar', lambda: {}), \
                mock.patch.object(U, '_qt', lambda b: {'sh600000': z}):
            V._q.clear(); self.now = at(24, 10, 0, 5); r = V.series('sh600000')
            self.assertEqual(r.bars[-1], D.Bar(20261224, 10.1, 10.5, 10.0, 10.4, 30000, 312000.0)); self.assertEqual(r.limit[-1], (11.0, 9.0)); self.assertEqual(len(s.bars), 8)
            z[4] = '9.5'; V._q.clear(); r = V.series('sh600000')       # 今天除权，本机还没有资料
            self.assertEqual((r.ref[-1], r.limit[-1]), (9.5, (10.45, 8.55))); self.assertAlmostEqual(r.factor[-1], 10 / 9.5)
            for n, d in ((at(24, 9, 0), '20261224'), (at(24, 10, 0), '20261223'), (at(26, 10, 0), '20261224')):
                self.now = n; z[30] = d + '100003'; V._q.clear(); self.assertIsNone(V.series('sh600000'))
            z[30] = '20261224100003'; z[5] = '0.00'; self.now = at(24, 10, 0); V._q.clear(); self.assertIsNone(V.series('sh600000'))      # 停牌
        self.assertTrue(V.on(at(24, 14, 0))); self.assertFalse(V.on(at(24, 15, 2))); self.assertFalse(V.on(at(26, 14, 0)))

    def test_zero(self):
        """9:25 刚过报价里量是 0：不当成准的，用撮合明细的量；存坏了的开盘后重取，最多 3 次。"""
        with mock.patch.object(U, '_qt', lambda b: {i: q(10.5, 0, self.day) for i in b}):
            self.assertEqual(A.grab(self.day), -1); self.assertEqual(A.dates(), [])    # 竞价期间：先不存，过会再取
            self.now = at(24, 9, 31)
            A._run(self.day)
        self.assertEqual(A.index(self.day)['ix']['sh600000'][3], 40000)     # 开盘后取：逐只补准的最终量
        self.assertFalse(A.bad(self.day)); self.wipe()
        with mock.patch.object(A.D, 'book', lambda i, d: [(564, 57, 10.5, 0, 33)]), mock.patch.object(D, 'auc_final', lambda i, d: None), mock.patch.object(U, '_qt', lambda b: {i: q(10.5, 0, self.day) for i in b}):
            A._run(self.day)
            self.assertTrue(A.bad(self.day))
            self.assertEqual(A.want(at(24, 10, 0)), self.day)          # 开盘后重取
            A._run(self.day); A._run(self.day)
            self.assertEqual(A.want(at(24, 10, 0)), 0)                 # 3 次还不行就算了

    def test_rough(self):
        """9:26 报价还没有量：先存估算的给人看，有了量换成准的；一直没有，收盘后补准。"""
        z = mock.patch.object(U, '_qt', lambda b: {i: q(10.5, 0, self.day) for i in b})
        self.now = at(24, 9, 26, 10)
        with z:
            A._run(self.day); v = A.index(self.day)
            self.assertEqual(v['ix']['sh600000'][3], 28000); self.assertEqual(v['ix']['sh600000'][7], 0); self.assertFalse(v['live'])
            self.assertEqual(A.want(), self.day); self.assertEqual(A.grab(self.day), -1)          # 已经有估算的：只看报价，不整个重取
        self.assertEqual(A.want(at(24, 10, 0)), 0); self.assertEqual(A.want(at(24, 15, 3)), self.day)
        A._run(self.day); self.assertEqual(A.index(self.day)['ix']['sh600000'][3], 30000); self.assertEqual(A.want(), 0)
        self.assertEqual(A.want(at(24, 15, 3)), 0)
        self.wipe()
        with z, mock.patch.object(D, 'auc_final', lambda i, d: None):                             # 补不到准的：3 次为止
            self.now = at(24, 15, 3)
            for k in range(3):
                A._run(self.day)
            self.assertTrue(A.rough(self.day)); self.assertEqual(A.want(), 0)

    def test_late(self):
        """开盘以后才取的：报价里的量不能当竞价的量，高开的另外补准。"""
        self.now = at(24, 11, 0)
        self.assertEqual(A.grab(20261224), 3)
        self.assertEqual(A.index(20261224)['ix']['sz000001'][2:4] + A.index(20261224)['ix']['sz000001'][7:], [10.6, 40000, 1])

    def test_closed(self):
        """节假日：报价停在前一天，不存，过了开盘就不再问。"""
        self.day = 20261223; self.now = at(24, 9, 33)
        A._run(20261224); self.assertEqual((A.dates(), A.st['err']), ([], '')); self.assertIn(20261224, A._off)

    def test_slow(self):
        """有报价、明细还没给：不算休市，过一会再取。"""
        self.now = at(24, 9, 33)
        with mock.patch.object(A.D, 'book', lambda i, d: []), mock.patch.object(D, 'auc_final', lambda i, d: None):
            A._run(20261224)
        self.assertEqual(A.dates(), []); self.assertNotIn(20261224, A._off)

    def test_tick(self):
        """收盘后补日线；没补到，刚收盘那半小时两分钟看一次。"""
        with mock.patch.object(A, 'go', lambda d: None), mock.patch.object(U, '_today', lambda: 20261224), mock.patch.dict(U._st, run=False, err=''):
            A.tick(at(24, 15, 2, 10)); A.tick(at(24, 15, 2, 20)); self.assertEqual(self.calls, ['start'])
            A._day[0] -= 130; A.tick(at(24, 15, 5)); self.assertEqual(self.calls, ['start', 'start'])
            self.end = 20261224; A._day[0] -= 1000; A.tick(at(24, 15, 10)); self.assertEqual(len(self.calls), 2)

    def test_weekend(self):
        """周末查过一次没有新的，就不再反复查。"""
        with mock.patch.object(A, 'go', lambda d: None), mock.patch.object(U, '_today', lambda: 20261226), mock.patch.dict(U._st, run=False, err=''):
            for _ in range(4):
                A.tick(at(26, 16, 0)); A._day[0] -= 1000
        self.assertEqual(self.calls, ['start'])

    def test_keep(self):
        with mock.patch.object(A, 'KEEP', 2):
            for d in (20261221, 20261222, 20261223):
                A.write(d, {'sh600000': ([1, 2, 3, 4, 5, 1], [[0, 1, 0]])}, False)
        self.assertEqual(A.dates(), [20261223, 20261222]); self.assertEqual(sorted(os.listdir(self.d)), ['auc_20261222.bin', 'auc_20261223.bin'])


if __name__ == '__main__':
    unittest.main()
