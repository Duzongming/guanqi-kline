"""龙虎榜：没收盘看不到当天的榜，也不能带出以后才知道的东西。"""
import json, os, sys, tempfile, unittest
from unittest import mock
from gq import data as D, lhb, rounds, server


def bang(t, d, why, b=300, s=100):
    return [t, d, '600000.SH', why, 1000, b, s]


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(**({'ignore_cleanup_errors': True} if sys.version_info > (3, 10) else {}))
        self.p = [mock.patch.object(lhb, 'PATH', os.path.join(self.t.name, 'l.db')), mock.patch.object(lhb, '_c', [None]), mock.patch.object(lhb, '_mem', {}), mock.patch.object(lhb, 'out', lambda: 20241231)]
        [p.start() for p in self.p]

    def tearDown(self):
        lhb.con().close()
        [p.stop() for p in self.p]
        self.t.cleanup()

    def test_why(self):
        for t, w in (('日涨幅偏离值达到7%的前五只证券', ('涨幅偏离7%', 1)), ('有价格涨跌幅限制的日收盘价格跌幅偏离值达到7%的前三只证券', ('跌幅偏离7%', 1)),
                     ('非ST、*ST和S证券连续三个交易日内收盘价格涨幅偏离值累计达到20%的证券', ('3天累计涨幅偏离20%', 3)), ('有价格涨跌幅限制的日换手率达到20％的前三只证券', ('换手20%', 1)),
                     ('有价格涨跌幅限制的连续10个交易日内收盘价格涨幅偏离值累计达到100%的证券', ('10天累计涨幅偏离100%', 3)), ('日价格涨幅达到20.00%', ('涨20%', 1)),
                     ('严重异常期间日收盘价格涨幅偏离值累计达到100%的证券', ('严重异动', 0)), ('连续10个交易日内4次出现同正向异常波动的证券', ('多次异动', 3))):
            self.assertEqual(lhb.why(t), w, t)

    def test_pack(self):
        """同一天两个原因、席位一样的并成一条；三天合计的单独一条，排在后面。席位编号两张表类型不同也要对得上。"""
        B = [[k, 20240102, '600000.SH', n, b, s] for k in ('1', '2', '3') for n, b, s in (('甲营业部', 100, 0), ('机构专用', 200, 5))]
        m = lhb.pack([bang(3, 20240102, '连续三个交易日内，涨幅偏离值累计达到20%的证券'), bang(1, 20240102, '日涨幅偏离值达到7%的前5只证券'), bang(2, 20240102, '日换手率达到20%的前5只证券')], B[:4] + [B[4]], [])
        L = m['sh600000'][20240102]
        self.assertEqual([(q['d'], q['w']) for q in L], [(1, ['涨幅偏离7%', '换手20%']), (3, ['3天累计涨幅偏离20%'])])
        self.assertEqual([r[0] for r in L[0]['B']], ['机构专用', '甲营业部'])
        v = lhb.view(L)[0]
        self.assertEqual((v['B'][0][3], v['B'][1][3], v['r']), ('j', '', 20.0))
        self.assertIsNone(lhb.view(L, True)[0]['r'])
        self.assertEqual(set(v), set('wdbsrBS'))             # 只有这些，没有日期、名字、以后的涨跌

    def test_kind(self):
        self.assertEqual([lhb.kind(n) for n in ('机构专用', '沪股通专用', '深股通投资者', '国泰君安证券股份有限公司（机构专用席位）', '海通证券股份有限公司机构业务部', '中小投资者')], ['j', 'h', 's', 'j', '', ''])

    def test_fetch(self):
        """没有底子的联网取一次就记下；断网时报错，不当成没有榜。"""
        n = []

        def http(url, *a, **k):
            n.append(url)
            self.assertNotIn('ADJCHRATE', url)
            self.assertNotIn('EXPLAIN%2C', url)
            if 'DETAILSNEW' not in url:
                return b'{"result":null,"code":9201}'
            return json.dumps(dict(result=dict(pages=1, data=[dict(TRADE_ID=1, TRADE_DATE='2024-01-02 00:00:00', SECUCODE='600000.SH', EXPLANATION='日换手率达到20%的前5只证券', ACCUM_AMOUNT=9, BILLBOARD_BUY_AMT=2, BILLBOARD_SELL_AMT=1)]))).encode()
        with mock.patch.object(D, 'http', http):
            self.assertEqual(list(lhb.of('sh600000', 20240105)), [20240102])
            lhb._mem.clear()
            lhb.of('sh600000', 20240601)
            self.assertEqual(len(n), 3)
        with mock.patch.object(D, 'http', side_effect=D.DataError('断网')):
            self.assertRaises(D.DataError, lhb.of, 'sh600001', 20240105)
            self.assertEqual(lhb._load('sh600001'), (0, {}))

    def test_whole(self):
        """有全市场底子的：没上过榜的不联网；补新的一天不丢旧的。"""
        lhb.put([bang(1, 20240102, '日换手率达到20%的前5只证券')], [], [], 20241230)
        with mock.patch.object(D, 'http', side_effect=AssertionError):
            self.assertEqual(lhb.of('sz000001', 20241230), {})
        with mock.patch.object(lhb, '_rows', lambda k, f: [bang(2, 20241231, '日换手率达到20%的前5只证券')] if k == 0 else []), mock.patch.object(lhb, '_bj', lambda: lhb.dt.datetime(2024, 12, 31, 19)):
            self.assertTrue(lhb.sync())
            self.assertFalse(lhb.sync())
        self.assertEqual(sorted(lhb.of('sh600000', 20241231)), [20240102, 20241231])

    def _round(self, **k):
        r = rounds.Round.__new__(rounds.Round)
        r.__dict__.update(dict(id='t', dates=[1, 2, 3, 4, 5], rows=[0] * 5, i=2, sub=rounds.FULL, done=False, kind='A', sid='sh600000', entry='zt', cfg={}, lock=mock.MagicMock()), **k)
        return r

    def test_shut(self):
        """当天的榜收盘后才给；小时K同一天有好几根，走完最后一根才给。"""
        self.assertEqual(self._round().shut(), (3, {1: 0, 2: 1, 3: 2}))
        for sub in (0, 1, 239, 'touch'):
            self.assertEqual(self._round(sub=sub).shut(), (2, {1: 0, 2: 1}))
        self.assertEqual(self._round(dates=[1, 1, 2, 2, 3], i=2).shut(), (3, {1: 1}))
        self.assertEqual(self._round(dates=[1, 1, 2, 2, 3], i=3).shut(2), (4, {2: 3}))
        self.assertEqual(self._round().shut(3), (3, {}))

    def test_api(self):
        """训练接口：走不到的日子一个字都不能给，也不能带出日期、代码。"""
        lhb.put([bang(d, 20240100 + d, '日换手率达到20%的前5只证券', b=1000 + d) for d in range(1, 6)], [], [], 20241231)
        ds = [20240100 + d for d in range(1, 6)]
        for k, want in ((dict(), [0, 1, 2]), (dict(sub=30), [0, 1]), (dict(entry='naked'), [0, 1, 2])):
            r = self._round(dates=ds, **k)
            with mock.patch.object(server, 'rnd', lambda a: r):
                o = server.lhbs(dict(id='t'))
            self.assertEqual(sorted(o['v']), want)
            t = json.dumps(o, ensure_ascii=False)
            self.assertFalse('600000' in t or '202401' in t)
            self.assertEqual(o['v'][0][0]['r'] is None, 'entry' in k)


if __name__ == '__main__':
    unittest.main()
