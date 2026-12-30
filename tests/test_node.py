"""节点选股：盘面（最高标断板、逆势）、首板二板的归类、不泄露以后的成绩。"""
import unittest
from unittest import mock
from gq import data as D, node
from tests.test_wave import made as mk


def made(moves, i, cap=1e6, name='甲', board='主板'):
    s = mk([0] * 200 + list(moves), i)
    s = s._replace(meta=dict(s.meta, name=name, board=board), shares=[cap] * len(s.bars))
    return s


class T(unittest.TestCase):
    def setUp(self):
        self.p = [mock.patch('gq.pick.listed', lambda s: False), mock.patch.object(D, 'industries', lambda: {'T1': ('某业', ['sh600001', 'sh600002'])}), mock.patch.object(D, 'EASE', 0)]
        [p.start() for p in self.p]

    def tearDown(self):
        [p.stop() for p in self.p]

    def run_(self, S, tail=9):
        days = [b.date for b in next(iter(S.values())).bars]
        return days, node.scan(list(S), S.__getitem__, days[270], days)

    def test_break(self):
        """甲 5 板断板那天跌停，乙 同一天首板、第二天二板 → 节点首板、节点二板。"""
        S = dict(sh600001=made(['u'] * 5 + [-.09, 0, 0, 0], 'sh600001'), sh600002=made([0] * 5 + ['u', 'u', 0, 0], 'sh600002'),
                 **{'sh60001%d' % k: made(['u'] * 5 + [-.05, 0, 0, 0], 'sh60001%d' % k) for k in range(5)})
        days, R = self.run_(S)
        a, b, c = (R[days[k]] for k in (275, 276, 277))
        self.assertEqual((a['x']['k'], a['x']['top'][1], b['x']['k'], c['x']['k']), (0, 5, 1, 2))
        self.assertIn(0, a['x']['why'])                    # 昨天涨停的今天平均下跌
        f = lambda z: {q['i']: q['k'] for q in z['L']}
        self.assertIn('n1', f(a)['sh600002'])
        self.assertIn('n2', f(b)['sh600002'])
        self.assertEqual(f(c), {})
        q = next(q for q in a['L'] if q['i'] == 'sh600002')
        self.assertEqual((q['aft'][1], q['aft'][4], q['aft'][5]), (True, 2, 4))

    def test_no_break(self):
        """有一只晋级，就不算最高标断板；没有断板就没有节点票。"""
        S = dict(sh600001=made(['u'] * 5 + [-.09, 0, 0], 'sh600001'), sh600003=made(['u'] * 6 + [0, 0], 'sh600003'), sh600002=made([0] * 5 + ['u', 0, 0], 'sh600002'))
        days, R = self.run_(S)
        self.assertIsNone(R[days[275]]['x']['k'])
        self.assertFalse(any('n1' in q['k'] for q in R[days[275]]['L']))
        self.assertEqual(R[days[276]]['x']['k'], 0)

    def test_cross(self):
        """断板那天还封得住的 4 板以上，换手低 → 穿越票；换手高的不算。"""
        S = dict(sh600001=made([0] + ['u'] * 5 + [-.09, 0, 0], 'sh600001'), sh600002=made([0] * 3 + ['u'] * 4 + [0, 0], 'sh600002'))
        days, R = self.run_(S)
        self.assertEqual([q['k'] for q in R[days[276]]['L']], [['cy']])
        S['sh600002'] = made([0] * 3 + ['u'] * 4 + [0, 0], 'sh600002', cap=1e4)
        self.assertEqual(self.run_(S)[1][days[276]]['L'], [])

    def test_big(self):
        """创业板 2020-08-24 以前是 10%，那时要 4 板才算龙头；以后 3 板。"""
        s = made(['u', 0, 0], 'sz300001', board='创业板')
        u = [D.is_up(s, x) if x else False for x in range(len(s.bars))]
        self.assertEqual([node.row(s, u, 270, 1, None, m)['aft'][5] for m in (.1, .2)], [4, 3])

    def test_st(self):
        S = dict(sh600001=made(['u'] * 5 + [-.09, 0, 0], 'sh600001'), sh600002=made([0] * 5 + ['u', 0, 0], 'sh600002', name='*ST甲'))
        days, R = self.run_(S)
        self.assertFalse(any(q['i'] == 'sh600002' for z in R.values() for q in z['L']))

    def test_get(self):
        """只统计看的那天以前已经卖掉的；以后的不能算进去。"""
        q = lambda d, r: ['sh600000', '甲', ['n1'], 1, 5, 10, 20, 1, 0, 5, 1, [1, 1, r, d, 4, 4], 20, 5]
        x = dict(k=None, top=None, why=[], up=1, dn=0, pv=None, hot=1, hi=1, lad=[], brk=[], jin=[])
        c = dict(last=5, days={'1': dict(x=x, L=[q(3, 10)]), '2': dict(x=x, L=[q(5, -50)]), '4': dict(x=x, L=[]), '5': dict(x=x, L=[])})
        with mock.patch.object(node, '_mem', [c]), mock.patch.object(D, 'local_day', lambda i: [D.Bar(5, 1, 1, 1, 1, 1, 1)]), mock.patch.object(D, 'universe', lambda: {}), mock.patch.object(D, 'industry', lambda i: ''):
            self.assertEqual([(y['b'], y['avg']) if y else None for y in (node.get(d)['year']['n1'] for d in (3, 4, 5, 2))], [(1, 10), (1, 10), (1, 10), None])

        with mock.patch.object(D, 'universe', lambda: {}):
            self.assertEqual([z[0] for z in node.curve(c, '4')], [1, 2, 4])        # 曲线也只到看的那天

    def test_ladder(self):
        S = dict(sh600001=made(['u'] * 5 + [-.09, 0, 0], 'sh600001'), sh600002=made([0] * 3 + ['u'] * 4 + [0], 'sh600002'), sh600003=made([0] * 4 + ['u'] + [0] * 3, 'sh600003'))
        days, R = self.run_(S)
        a, b = R[days[274]]['x'], R[days[275]]['x']
        self.assertEqual((a['lad'], b['lad']), ([[5, ['sh600001']], [2, ['sh600002']]], [[3, ['sh600002']]]))
        self.assertEqual([z[:2] for z in b['brk']], [['sh600001', 5]])
        self.assertEqual(b['jin'], [[0, 1], [1, 1], [0, 1]])           # 丙 1 板没进 2，乙 2 进 3，甲 5 板断

    def test_grade(self):
        """打分表齐全、单调；没有的数据不加不减到报错；分档在两段时间里都是 A > B > C。"""
        for r in (1, 2):
            m = node.model()[str(r)]
            self.assertEqual((len(m['q']), m['q']), (99, sorted(m['q'])))
            for e, w in m['f'].values():
                self.assertEqual((e, len(w)), (sorted(e), len(e) + 2))
            s = made(['u'] * r + [0, 0], 'sh600001')
            x = 270 + r - 1
            p = [b.c * f for b, f in zip(s.bars, s.factor)]
            cs = [0.0]
            for c in p:
                cs.append(cs[-1] + c)
            u = [D.is_up(s, y) if y else False for y in range(len(p))]
            f = node.feats(s, p, u, [b.v / q for b, q in zip(s.bars, s.shares)], lambda y, k: (cs[y + 1] - cs[y + 1 - k]) / k, x, r)
            self.assertLessEqual(set(m['f']), set(f))
            g, n, w = node.grade(r, f)
            self.assertEqual((g, len(w)), ('A' if n >= 90 else 'B' if n >= 70 else 'C', len(m['f'])))
            self.assertIsNone(f['nx'])
            lo = dict(f, cap=20, price=4)
            self.assertGreater(node.grade(r, lo)[1], node.grade(r, dict(f, cap=900, price=90))[1])
        for k in node.GRADE.values():
            for j in (0, 1):
                self.assertTrue(k['A'][j][1] > k['B'][j][1] > k['C'][j][1] and k['A'][j][2] > k['B'][j][2] > k['C'][j][2])

    def test_no_leak(self):
        """打分只看当天为止：后面的日线改掉，分数不变。"""
        a, b = ({'sh600002': made(['u', 'u'] + z, 'sh600002')} for z in ([0] * 4, [-.09, -.09, 'u', .05]))
        ga, gb = [], []
        for S, o in ((a, ga), (b, gb)):
            s = S['sh600002']
            node._one('sh600002', s, s.bars[270].date, 0, lambda *z: 0, lambda d, q: o.append(q['m']))
        self.assertTrue(ga[0])
        self.assertEqual(ga[:2], gb[:2])

    def test_fail(self):
        """算失败的那天不反复重试；有了新的一天自动再算。"""
        day, go = [5], mock.Mock()
        with mock.patch.object(node, '_mem', [None]), mock.patch.object(D, 'cget', lambda *a: None), mock.patch.object(D, 'local_day', lambda i: [D.Bar(day[0], 1, 1, 1, 1, 1, 1)]), mock.patch.dict(node._st, run=False, err='坏', bad=5), mock.patch.object(node.threading, 'Thread', go):
            self.assertEqual((node.get()['err'], go.called), ('坏', False))
            day[0] = 6
            self.assertEqual((node.get()['err'], go.called), ('', True))

    def test_ice(self):
        """高度压到 3 板以内、又跌又亏 → 冰点；同行业 3 只涨停才进名单，断掉的老龙不进；第二天不再是冰点日。"""
        ids = ['sh600002', 'sh600003', 'sh600004']
        S = {i: made([0] * 6 + ['u'] + [.06, 0, 0], i) for i in ids}
        S['sh600005'] = made([0] * 6 + ['u'] + [0] * 3, 'sh600005')          # 别的行业，只有自己
        S.update({'sh60001%02d' % k: made([0] * 5 + ['u', -.1, 0, 0, 0], 'sh60001%02d' % k) for k in range(20)})
        with mock.patch.object(D, 'industries', lambda: {'T1': ('某业', ids)}), mock.patch.object(D, 'industry', lambda i: '某业'), mock.patch.object(D, 'universe', lambda: {i: dict(name=i) for i in S}):
            days, R = self.run_(S)
            a, b = R[days[276]], R[days[277]]
            self.assertEqual((a['x']['ice'], a['x']['ik'], b['x']['ik'], b['I']), ([1, 1, 0, 1], 0, 1, []))
            L = [node.ice(q) for q in a['I']]
            self.assertEqual({q[0] for q in L}, set(ids) | {'sh600005'})
            o = node.iced(L, {})
            self.assertEqual(({q[0] for q in o}, o[0][10]), (set(ids), ['某业', 3]))
            self.assertEqual(len(node.iced(L, {'sh600005': ['某题材', 4]})), 4)
            c = dict(days={str(d): dict(x=z['x'], I=[node.ice(q) for q in z['I']]) for d, z in R.items()})
            ds = sorted(c['days'], reverse=True)
            self.assertEqual((node.cold(c, ds, str(days[276]))[0], node.cold(c, ds, str(days[276]))[2]), (0, None))     # 当天的结果不提前露出来
            self.assertEqual((node.cold(c, ds, str(days[279]))[0], node.cold(c, ds, str(days[279]))[2]['n']), (1, 3))

    def test_ice_high(self):
        """有 4 板以上的，就算跌停多、昨天涨停的亏钱，也不是冰点。"""
        S = dict(sh600001=made([0] * 3 + ['u'] * 4 + [0, 0], 'sh600001'), **{'sh60001%02d' % k: made([0] * 5 + ['u', -.1, 0, 0], 'sh60001%02d' % k) for k in range(20)})
        days, R = self.run_(S)
        self.assertEqual((R[days[276]]['x']['ice'][0], R[days[276]]['x']['ik']), (0, None))

    def test_rec(self):
        self.assertEqual(set(node.REC), set(node.KEYS) | {'b1', 'b2'})
        self.assertTrue(all(len(z) == 2 and len(z[0]) == 5 for z in node.REC.values()))


if __name__ == '__main__':
    unittest.main()
