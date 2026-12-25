"""短线实战：买卖、计划、周期规则、风口分组。"""
import unittest
from unittest import mock
from gq import data as D, game as G, tide, wind
from tests.test_wave import made


def q(o, h, l, c, u=1.1, d=.9):
    return dict(o=o, h=h, l=l, c=c, up=c >= u - 1e-6, dn=c <= d + 1e-6, u=u, d=d)


X = dict(i='a', ind='', way='open', size=.5, lo=-.02, hi=.05, exit='board', stop=.05)


class Trade(unittest.TestCase):
    def test_fill(self):
        self.assertIsNone(G.fill(q(1.1, 1.1, 1.1, 1.1), 'open')[0])            # 一字买不进
        self.assertIsNone(G.fill(q(1.1, 1.1, 1.1, 1.1), 'board')[0])
        self.assertEqual(G.fill(q(1.02, 1.1, 1.0, 1.05), 'open')[0], 1.02)
        self.assertEqual(G.fill(q(1.02, 1.1, 1.0, 1.05), 'board')[0], 1.1)     # 炸板也算买到，不能只算封住的
        self.assertIsNone(G.fill(q(1.02, 1.08, 1.0, 1.05), 'board')[0])
        self.assertIsNone(G.fill(None, 'open')[0])

    def test_money(self):
        b = G.Book()
        z = q(1.02, 1.1, 1.0, 1.05)
        self.assertTrue(b.buy(X, z, 1, 1)[0])
        b.close({'a': z})
        self.assertAlmostEqual(b.eq[-1], 1 - .5 * G.FEE + .5 * (1.05 / 1.02 - 1), 9)
        b.sell(b.H[0], .98, 2, '')
        self.assertAlmostEqual(b.total(), 1 - .5 * (1 + G.FEE) + .5 / 1.02 * 1.05 * .98 * (1 - G.FEE - G.TAX), 9)

    def test_due(self):
        h = dict(X, t0=1, v=1.0, cost=1.0)
        self.assertEqual(G.due(h, q(1, 1, .9, .92), 1, True), '')              # 当天买的卖不了
        self.assertTrue(G.due(h, q(1, 1.1, 1, 1.05), 2, True))                 # 没封板
        self.assertEqual(G.due(h, q(1, 1.1, 1, 1.1), 2, True), '')
        self.assertEqual(G.due(dict(h, exit='stop'), q(1, 1, .9, .94), 2, True), '到止损了')

    def test_follow(self):
        """真实计划对照：开盘范围、买没买到、第二天；还没到那天的只说等。"""
        s = made([.02, 'u', -.03])                          # made 的开盘价等于昨收
        with mock.patch.object(D, 'series', lambda i, net=True: s), mock.patch.object(tide, 'ready', lambda: False):
            p = dict(sid='sh600001', when='2023-03-12', sp=dict(lo=-.02, hi=.05, way='open', b=1))
            s.bars[:] = [b._replace(date=int((D.dt.date(2023, 1, 1) + D.dt.timedelta(days=k)).strftime('%Y%m%d'))) for k, b in enumerate(s.bars)]
            r = G.follow(p)
            self.assertEqual((r['state'], r['d'], r['fit']), ('ok', 20230312, True))
            self.assertAlmostEqual(r['gain'], s.bars[70].c / s.bars[70].o - 1)
            self.assertAlmostEqual(r['nx'][1], s.bars[71].c / s.bars[70].o - 1)
            self.assertFalse(G.follow(dict(p, sp=dict(lo=.03, hi=.05)))['fit'])
            self.assertEqual(G.follow(dict(p, when='2030-01-01'))['state'], 'wait')
            self.assertEqual(G.follow(dict(p, when=''))['state'], 'no')

    def test_hope(self):
        """动态三档：系数齐全、界线不会高过涨停价、条件越好界线越高、没有数据的不算。"""
        from unittest import mock
        from gq import hope
        M = hope.model()
        for a, (lo, hi) in M['L'].items():
            self.assertLess(lo, hi)
            self.assertEqual(len(M['T'][a]), 3)
        r = dict(i='sz000001', n=1, yz=0, t=5)
        def go(f, w, k):
            with mock.patch.object(hope, 'look', lambda *a: (f, w, {'lim': .1})):
                return hope.expect(r, k)
        a = go({'龙虎榜': 3, '开板': 0}, dict(lhb='x', seal='x'), -1)
        b = go({'龙虎榜': 0, '开板': 3}, dict(lhb='x', seal='x'), -2)
        c = go({}, {}, -3)
        self.assertGreater(a['lo'], c['lo'])
        self.assertGreater(c['lo'], b['lo'])
        self.assertLessEqual(a['hi'], .098)
        self.assertEqual((c['s'], c['lo'], [x[2] for x in c['why']]), (0, c['l0'], [None] * len(c['why'])))
        self.assertAlmostEqual(sum(x[2] or 0 for x in b['why']), b['s'], 3)
        self.assertIsNone(hope.expect(dict(r, n=0), -4))
        with mock.patch.object(hope.tide, 'ready', lambda: True), mock.patch.object(hope.tide, 'market', lambda: ([20240102], [])), mock.patch.object(hope.tide, 'day', lambda d: dict(L=[r, dict(r, i='x', n=0)])), \
                mock.patch.object(hope, 'look', lambda *a: ({}, {}, {'lim': .1})):
            m = hope.many(['sz000001', 'x', 'y'], 20240102)
            self.assertEqual([bool(m[i]) for i in ('sz000001', 'x', 'y')], [True, False, False])
            self.assertEqual(hope.many(['x'], 20240103), {'x': None})

    def test_leaders(self):
        """盯谁：连板、炸板、大跌、龙虎榜都挑得到，一只只出现一次，三天累计的榜不算。"""
        from unittest import mock
        from gq import wind
        def r(i, n=0, p=0, hit=0, chg=0., amt=1.):
            return dict(i=i, n=n, p=p, hit=hit, chg=chg, amt=amt, yz=0, t=5)
        y = [r('a', 4, 3), r('b', 2, 1), r('c', 1, amt=9), r('d', 1), r('e', 0, 3, 1, .02), r('f', 0, 2, 0, -.09), r('g', 0, 5)]
        with mock.patch.object(wind.tide, 'market', lambda: ([20240102], [])), mock.patch.object(wind.tide, 'day', lambda d: dict(L=y)), mock.patch.object(wind.tide, 'kings', lambda k: [y[6]]), \
                mock.patch.object(wind, 'nets', lambda ids, d: {'d': [2e8, 1], 'b': [9e8, 3], 'c': None}), mock.patch.object(wind, 'past', lambda k: {'c': (4, 1, 0), 'd': (2, 0, 5), 'a': (4, 2, 0)}):
            L = wind.leaders(0, [('g:x', 'x', [y[0], y[2]])])
        R = {x[0]['i']: (wind.GP[x[4]], x[1]) for x in L}
        self.assertEqual(len(R), len(L))
        self.assertEqual(R['a'], ('高度', ['最高板', '领头', '成交最大', '辨识度高']))
        self.assertNotIn('龙虎榜', R['b'][1])
        self.assertIn('老龙头', R['c'][1])
        self.assertIn('辨识度高', R['d'][1])
        self.assertIn('龙虎榜', R['d'][1])
        self.assertEqual([R[k] for k in 'gef'], [('负反馈', ['断板']), ('负反馈', ['炸板']), ('负反馈', ['大跌'])])

    def test_judge(self):
        """第二天对照：竞价优先、没竞价用开盘价、一字板的竞价量界线单独一档；没有下一天的不给。"""
        from unittest import mock
        from gq import wind, hope, auc
        e = dict(lo=.01, hi=.05, v=[.02, .06])
        Y = [dict(i='b', gap=.02, chg=.1, n=2)]
        with mock.patch.object(wind.tide, 'market', lambda: ([20240102, 20240103], [])), mock.patch.object(wind.tide, 'day', lambda d: dict(L=Y)), \
                mock.patch.object(auc, 'index', lambda d: dict(ix=dict(a=[0, 0, 10.6, 700, 0, 10., 10000, 0]))), mock.patch.object(auc, 'dates', lambda: [20240104]):
            q = wind.opened(20240103)
            a, b, c = [wind.verdict(i, e, *q) for i in 'abc']
            self.assertEqual((a['t'], a['vt'], a['c']), (2, 2, None))
            self.assertEqual((b['t'], b['vt'], b['b']), (1, None, 2))
            self.assertEqual((c['g'], c['t']), (None, None))
            self.assertEqual([wind.after(d) for d in (20240102, 20240103, 20240104)], [20240103, 20240104, 0])
            self.assertIsNone(hope.check(20240103))
        z = lambda yz, n, t: hope.vol(dict(yz=yz, n=n, t=t))
        self.assertGreater(z(1, 1, 1)[0], z(0, 1, 1)[1])
        self.assertGreater(z(0, 2, 5)[0], z(0, 1, 5)[0])

    def test_tier(self):
        """三档：正好压线算符合；没有同类统计就不分档。"""
        e = dict(lo=-.01, hi=.04)
        self.assertEqual([tide.tier(e, g) for g in (-.011, -.01, 0, .04, .041)], [0, 1, 1, 1, 2])
        self.assertIsNone(tide.tier(None, .05))

    def test_gene(self):
        """股性只看到那天为止：次日还没到的不算进次日统计。"""
        from gq import gene
        s = made(['u', .03, 'u', 'u', -.02])
        s.bars[:] = [b._replace(date=int((D.dt.date(2023, 1, 1) + D.dt.timedelta(days=k)).strftime('%Y%m%d'))) for k, b in enumerate(s.bars)]
        n = len(s.bars)
        with mock.patch.object(D, 'series', lambda i, net=True: s), mock.patch.object(tide, 'ready', lambda: False), mock.patch('gq.pick.listed', lambda s: False):
            gene._mem.clear()
            r = gene.gene('sh600001', s.bars[n - 2].date)          # 停在连续第二个涨停那天
            self.assertEqual((r['y']['n'], r['y']['m'], r['mx']), (3, 2, 2))
            self.assertAlmostEqual(r['y']['ag'], .5)
            self.assertNotIn('o', r['L'][0])
            r = gene.gene('sh600001', s.bars[n - 1].date)
            self.assertEqual(r['y']['m'], 3)
            self.assertEqual((r['mxa'], r['lba'], r['mxd']), (2, [1, 0, 0, 0], s.bars[n - 2].date))
            gene._mem.clear()

    def test_num(self):
        for v in ('nan', 'x', None, 9):
            self.assertRaises(G.Reject, G.num, v, 0, 1, '仓位')


class Tide(unittest.TestCase):
    def test_cycle(self):
        c = lambda H: tide.cycle(5, H=H)[0]
        self.assertEqual(c([.3, .3, .3, .2, .2, .2]), '冰点')
        self.assertEqual(c([.3, .3, .3, .45, .45, .45]), '启动')
        self.assertEqual(c([.4, .4, .4, .6, .6, .6]), '发酵')
        self.assertEqual(c([.6, .6, .6, .9, .9, .9]), '高潮')
        self.assertEqual(c([.9, .9, .9, .6, .6, .6]), '分歧')
        self.assertEqual(c([.6, .6, .6, .4, .4, .4]), '退潮')
        self.assertIsNone(tide.cycle(5, H=[None] + [.5] * 5))

    def test_grade(self):
        g = lambda *L: tide.GRADE[tide.grade(L)]
        self.assertEqual([g(), g('ice'), g('ice', 'few'), g('many'), g('peak', 'jhigh', 'dear')], ['一般', '一般', '好做', '谨慎', '风险大'])
        self.assertEqual(g('split', 'panic', 'few', 'drop'), '谨慎')            # 分歧、高潮最好也只算谨慎

    def test_touch(self):
        """四种打法：触板价买、第二天开盘卖，炸板的也算，一字的不算。"""
        r = lambda i, n, p, hit, yz, chg, dd, gap=0: [i, n, p, hit, yz, chg, gap, 5, 1, 0, 0, 1, 1, 0, dd]
        L = [r('a', 1, 0, 1, 0, .1, 0), r('b', 0, 0, 1, 0, .05, -.05), r('c', 2, 1, 1, 0, .1, 0), r('d', 3, 2, 1, 1, .1, 0), r('e', 1, 0, 1, 0, .1, 0), r('f', 0, 2, 0, 0, .02, 0)]
        N = [r(i, 0, 1, 0, 0, 0, 0, gap) for i, gap in (('a', .1), ('b', -.02), ('c', -.05), ('d', .1), ('e', .03), ('f', 0))]
        A, B, C, E = tide._touch({'e'}, L, N)
        self.assertAlmostEqual(A[0], (.1 + 1.05 * .98 / 1.1 - 1) / 2)
        self.assertEqual((A[1:], B[1:], C, E[1:]), ([2, 1], [1, 1], None, [1, 1]))
        self.assertAlmostEqual(B[0], -.05)
        self.assertAlmostEqual(E[0], .03)

    def test_short(self):
        """历史不全的手机，用随程序带的全历史统计，不用几年的样本算。"""
        with mock.patch.object(tide, '_ft', [None]), mock.patch.object(tide, 'meta', lambda k: 1), mock.patch.object(D, 'cget', lambda k: None), mock.patch.object(tide, 'market', lambda: ([20211101], [])):
            F = tide._facts()
        self.assertEqual(set(F[1]), set(tide.CYC))
        self.assertGreater(F[5]['all'][0], 2000)
        self.assertIn((1, 'yz'), F[2])
        self.assertEqual((len(F[6]['0']), len(F[7]['冰点']['b'])), (4, 2))

    def test_why(self):
        """写出来的五项平均要和温度一样。"""
        import random
        random.seed(9)
        A = [dict(up=random.randint(5, 99), top=random.randint(2, 9), ret=random.random(), jin=random.random(), down=random.randint(0, 50)) for _ in range(300)]
        with mock.patch.object(tide, 'market', lambda: ([], A)):
            w, c = tide.why(290), tide.cycle(290)
        v = [x[2] for x in w['L']]
        self.assertAlmostEqual((sum(v[:4]) + 1 - v[4]) / 5, w['now'], 2)
        self.assertEqual((w['h'], sorted(w['near'] + [c[0]])), (c[2], sorted(c[1])))

    def test_score_past(self):
        """成绩单里的提示只看当天和以前：后面的日子改了，前面的提示不变；还没有结果的不算。"""
        import json, random, sqlite3, zlib
        random.seed(11)
        m = lambda: dict(up=random.randint(5, 99), top=random.randint(2, 9), ret=random.random(), jin=random.random(), gap=random.random(), down=random.randint(0, 50))
        row = lambda i, n, p, chg, gap: [i, n, p, 1, 0, chg, gap, 5, 1, 0, 0, 1, 1, 0, 0]
        A, ds = [m() for _ in range(300)], list(range(20250001, 20250301))
        z = zlib.compress(json.dumps([row('a', 1, 0, .1, .02), row('b', 2, 1, .1, .05)]).encode())
        c = sqlite3.connect(':memory:', check_same_thread=False)
        c.execute('create table d(d integer, z blob)')
        c.executemany('insert into d values(?,?)', [(d, z) for d in ds])
        F = [0] * 6 + [{'0': [[0] * 5 + [t] for t in (0, None, 1, -1)]}]
        def run(X):
            with mock.patch.object(tide, 'market', lambda: (ds, X)), mock.patch.object(tide, '_facts', lambda: F), mock.patch.object(tide, 'con', lambda: c), mock.patch.object(tide, '_sc', [None, None]), mock.patch.object(tide, 'meta', lambda k: 1):
                return tide.score(30)
        S, T = run(A), run(A[:290] + [m() for _ in range(10)])
        self.assertEqual([x for x in S if x['d'] < ds[290]], [x for x in T if x['d'] < ds[290]])
        self.assertEqual((S[0]['d'], S[0]['w'], S[1]['w'][0] is not None), (ds[-2], None, True))
        self.assertAlmostEqual(S[0]['q'], round((1.1 / 1.02 + 1.1 / 1.05) / 2 - 1, 4))
        self.assertTrue(all((x['up'], x['no']) == (([2], [3]) if x['g'] == 0 else ([], [])) for x in S))

    def test_entry(self):
        """真实买入归到哪种打法：只看前一天收盘；前一天的档案没有就对不上。"""
        row = lambda i, n, p: dict(i=i, n=n, p=p)
        L = [row('sz000001', 1, 0), row('sz000002', 3, 2), row('sz000003', 0, 2), row('sz000004', 0, 1)]
        ds = [20260105, 20260106, 20260107]
        bar = lambda d: mock.Mock(date=d, c=10.0)
        s = mock.Mock(bars=[bar(20260107), bar(20260108)], limit=[(11, 9), (11, 9)])
        with mock.patch.object(tide, 'market', lambda: (ds, [0] * 3)), mock.patch.object(tide, 'day', lambda d: dict(L=L)), mock.patch.object(tide, 'cycle', lambda k: ('冰点', 0, .1)), mock.patch.object(tide, 'signs', lambda k: []), \
                mock.patch.object(tide, 'grade', lambda x: 1), mock.patch.object(tide.D, 'calendar', lambda: ds + [20260108, 20260109]), mock.patch.object(tide.D, 'series', lambda i, a: s):
            w = lambda i, p, d=20260108: (tide.entry(i, d, p) or {}).get('w')
            self.assertEqual([w('sz000001', 9), w('sz000002', 9), w('sz000003', 9), w('sz000004', 9), w('sz000005', 10.95), w('sz000005', 10.5)], ['一进二', '连板接力', '断板反包', '其他', '首板', '其他'])
            self.assertIsNone(tide.entry('sz000001', 20260112, 9))      # 8、9 日的档案还没有
            self.assertIsNone(tide.entry('sz000001', 20260105, 9))

    def test_sheet_kept(self):
        """盯盘表算一次存着；没算好先给名单；档案变了、龙虎榜出来了才重算。"""
        import threading, time
        from gq import gene, hope, wind
        go, n, box, lhb, t = threading.Event(), [0], {}, [False], [1]
        rows = [dict(i='sz00000%d' % i, n=1, yz=0) for i in range(3)]
        def ex(r, k):
            go.wait(5)
            n[0] += 1
            return dict(lo=.01, hi=.02)
        P = lambda o, k, f: mock.patch.object(o, k, f)
        with P(tide, 'market', lambda: ([20260105], [0])), P(tide, 'cycle', lambda k: None), P(tide, 'tips', lambda k: None), P(tide, 'mass', lambda k: None), P(tide, 'meta', lambda k: t[0]), P(wind, 'inds', lambda: ({}, {})), P(wind.D, 'universe', lambda: {}), \
                P(wind, 'leaders', lambda k: [(r, ['领头'], ['#热'], [''], 0) for r in rows]), P(wind, 'seals', lambda i, d: {x: [1, 0, 1] for x in i}), P(gene, 'brief', lambda i, d: None), P(hope, 'expect', ex), P(hope, 'lhb_ok', lambda d: lhb[0]), \
                P(wind.D, 'cget', lambda k: box.get(k)), P(wind.D, 'cput', box.__setitem__), P(wind, '_sh', {}), P(wind, '_job', {}):
            z, j = wind.start(0)
            self.assertIsNone(z)
            for _ in range(100):
                if j['L']:
                    break
                time.sleep(.01)
            self.assertTrue(len(j['L']) == 3 and all(x.get('calc') and 'e' not in x for x in j['L']))
            self.assertIs(wind.start(0)[1], j)           # 正在算的不会再开一份
            go.set()
            self.assertTrue(all(x['e']['lo'] == .01 and 'calc' not in x for x in wind.sheet(0)['L']))
            self.assertEqual(n[0], 3)
            wind._sh.clear()                             # 相当于重启：从存着的读，不重算
            wind.sheet(0)
            self.assertEqual(n[0], 3)
            box['sheet_20260105']['t'] -= 9999
            lhb[0] = True                                # 龙虎榜出来了：先用旧的，后台重算
            self.assertTrue(wind.start(0)[0])
            for _ in range(200):
                if n[0] == 6 and not wind._job:
                    break
                time.sleep(.01)
            self.assertEqual((n[0], wind._sh[20260105]['lhb']), (6, True))
            t[0] = 2                                     # 档案重建过，存着的作废
            wind.sheet(0)
            self.assertEqual(n[0], 9)

    def test_topped(self):
        r = lambda i, n, p, gap=0: [i, n, p, 1, 0, .1, gap]
        self.assertEqual([tide.topped(L) for L in ([], [r('a', 0, 5), r('b', 4, 3)], [r('a', 0, 5), r('b', 6, 5)], [r('a', 1, 0)])], [(0, False), (5, True), (5, False), (0, False)])
        a, b = tide._after([r('a', 1, 0), r('b', 1, 0), r('c', 3, 2)], [r('a', 2, 1, .04), r('b', 0, 1, -.02)])
        self.assertEqual((round(a[0], 6), a[1], b), (.01, .5, None))

    def test_signs_past(self):
        """提示只看当天和以前。"""
        import random
        random.seed(5)
        m = lambda: dict(up=random.randint(5, 99), top=random.randint(2, 9), ret=random.random(), jin=random.random(), gap=random.random(), down=random.randint(0, 50))
        A = [m() for _ in range(300)]
        B = A[:280] + [m() for _ in range(20)]
        self.assertEqual([tide.signs(k, A) for k in range(260, 280)], [tide.signs(k, B) for k in range(260, 280)])

    def test_past_only(self):
        """改掉后面的日子，前面的温度和强度不能变。"""
        import random
        random.seed(3)
        m = lambda: dict(up=random.randint(5, 99), top=random.randint(2, 9), ret=random.random(), lret=random.random(), jin=random.random(), down=random.randint(0, 50))
        A = [m() for _ in range(300)]
        B = A[:280] + [m() for _ in range(20)]
        self.assertEqual(tide.heat(279, A), tide.heat(279, B))
        self.assertEqual(tide.strong(279, A), tide.strong(279, B))

    def test_rows(self):
        s = made(['u', 'u', -.02, 'u'])
        R = {x: r for x, _, _, _, r in tide.rows(s, 0) if r}
        k = lambda x, n: R[x][tide.R.index(n)]
        self.assertEqual([k(70, 'n'), k(71, 'n'), k(72, 'n'), k(72, 'p'), k(73, 'n')], [1, 2, 0, 2, 1])
        self.assertEqual((k(73, 'dy'), k(73, 'bn')), (4, 3))                    # 4 天 3 板

    def test_ladder(self):
        r = lambda n, p, c: ['x', n, p, 1, 0, c, 0, 0, 0, 0, 0, 1, 1, 0, 0]
        m = dict(zip(tide.M, tide.sums(1, 1, 0, [r(1, 0, .1), r(2, 1, .1), r(0, 1, -.05), r(3, 2, .1), r(7, 6, .1)])))
        self.assertEqual(m['lad'], [1, 1, 1, 0, 1])
        self.assertEqual(m['lr'], [None, .5, 1.0, None, 1.0])                   # 昨天没有三板，四板连板率是没有，不是 0
        self.assertAlmostEqual(m['lret'], .1)


class Wind(unittest.TestCase):
    def test_rate(self):
        """强弱：高标、连板、只数、热度、昨天涨停的表现加减分；全是首板的是弱；历史结果弱到强一路变高。"""
        r = lambda n: dict(n=n)
        e = lambda **k: dict(dict(hot=1, pn=0, ret=None), **k)
        a = wind.rate([r(4), r(2), r(2)] + [r(1)] * 7, e(hot=12, pn=3, ret=.05))
        self.assertEqual((a['s'], a['q'], a['bad'], len(a['why'])), (8, 2, [], 5))
        b = wind.rate([r(1)] * 3, e(pn=2, ret=-.01))
        self.assertEqual((b['s'], b['q'], b['why'], len(b['bad'])), (-1, 0, [], 2))
        self.assertEqual(wind.rate([r(2), r(1), r(1)], e(pn=1, ret=-.05))['q'], 1)      # 昨天只有 1 只的不算
        self.assertEqual([x[2] for x in wind.RATE], sorted(x[2] for x in wind.RATE))

    def test_names(self):
        """训练里用真名：重名的加代码，行业题材重名的加括号；以前用代号的局打开就换成真名。"""
        U = dict(sh600001=dict(name='甲股'), sz000002=dict(name='乙股'), sz000003=dict(name='甲股'))
        with mock.patch.object(D, 'universe', lambda: U), mock.patch.object(wind, 'inds', lambda: ({}, {'T1': '芯片'})):
            g = dict(lab={'sh600001': 'A01', 'sz000002': 'A02'}, il={'g:芯片': '题材1', 'T1': '板块1'}, ck=[[1, 'A02', 1, 'x'], [1, '', 1, 'y']], msg=['A01 开盘卖出，+1.0%'], done=False)
            with mock.patch.object(G.db, 'one', lambda *a: dict(data=G.json.dumps(g))):
                z = G.load(1)
            self.assertEqual((z['lab'], z['il']), ({'sh600001': '甲股', 'sz000002': '乙股'}, {'g:芯片': '芯片', 'T1': '芯片（行业）'}))
            self.assertEqual((z['ck'][0][1], z['ck'][1][1], z['msg']), ('乙股', '', ['甲股 开盘卖出，+1.0%']))
            self.assertEqual((G.lab(z, 'sz000003'), G.who(z, '甲股000003'), G.glab(z, '')), ('甲股000003', 'sz000003', '其他'))

    def test_seal(self):
        """封单列表认得出、样子不对的不要；涨停价成交量和日线对不上就不给。"""
        from gq import seal
        r = lambda c, a, z: [c] + [0] * 7 + [z] + [0] * 14 + [a, 0]
        self.assertEqual(seal.parse([r('600001', 300, 100), r('300002', 5, 5), r('920003', 9, 1), r('000004', 1, 9), r('longhu.com', 9, 1), ['600005'], r('600006', None, 1), r('600007', 8, 0)]),
                         {'sh600001': [300, 100], 'sz300002': [5, 5], 'bj920003': [9, 1], 'sh600007': [8, None]})
        T = [(1099, 60), (1100, 30), (1100, 10)]
        self.assertEqual(seal.share(T, 11.0, 10000), 4000)
        self.assertEqual(seal.share(T, 11.0, 100), 40)       # 逐笔按股给的
        self.assertIsNone(seal.share(T, 11.0, 20000))
        self.assertIsNone(seal.share([], 11.0, 10000))

    def test_group(self):
        """一只只放一组，一只不少；还没有的题材不能用。"""
        T = [('甲', 20200101, set('abc')), ('乙', 20300101, set('abcd')), ('丙', 20200101, set('cde') | {'z%d' % k for k in range(200)})]
        L = [dict(i=c, n=1 + (c == 'b'), bn=1, amt=1) for c in 'abcdefg'] + [dict(i='h', n=0, bn=0, amt=1)]
        with mock.patch.object(wind, '_gn', [T, {n: m for n, _, m in T}]), mock.patch.object(wind, '_ic', [({'d': 'T1', 'e': 'T1', 'f': 'T1'}, {'T1': '某业'})]):
            g = wind.group(L, 20250101)
            self.assertTrue(wind.has('g:甲', 'a') and wind.has('T1', 'e') and not wind.has('', 'a'))
        self.assertEqual([(n, ''.join(r['i'] for r in v)) for _, n, v in g], [('甲', 'bac'), ('某业', 'def'), ('其他', 'g')])


if __name__ == '__main__':
    unittest.main()
