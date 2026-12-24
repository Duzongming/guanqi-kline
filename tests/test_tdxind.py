"""通达信指标：读指标表、大盘数据防泄露，再用 node 把每个指标都算一遍。"""
import sys, os, json, tempfile, unittest, subprocess, shutil
R0 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R0)
os.environ['GQ_DB'] = os.path.join(tempfile.mkdtemp(), 't.db')
from gq import server as S, rounds, tdxind
A = S.API


HAS = unittest.skipUnless(tdxind.load(), '本机没装通达信，没有指标表可读')


class T(unittest.TestCase):
    @HAS
    def test_table(self):
        r = {x['n']: x for x in A['tdxind']({})['rows']}
        self.assertGreater(len(r), 200)
        self.assertEqual([p[3] for p in r['KDJ']['p']], [9, 3, 3]); self.assertEqual([p[0] for p in r['MACD']['p']], ['SHORT', 'LONG', 'MID'])
        self.assertTrue(r['BOLL']['main'] and r['SAR']['main'] and not r['MACD']['main'])

    def test_index_blind(self):
        """训练中的大盘数据：长度只到当前这根，没走完的那根不给，点位归一化，行业不给。"""
        v = A['new'](dict(mode='A', entry='blind', cfg=dict(kind='A')))
        A['step'](dict(id=v['id'], unit='min', k=30))
        r = rounds.Round.load(v['id'])
        x = A['xidx'](dict(id=v['id'], have=0))['rows']
        self.assertEqual(len(x), r.i + 1)
        if r.sub != rounds.FULL:
            self.assertIsNone(x[-1])
        self.assertAlmostEqual(x[r.s][3], 1000, delta=1)
        self.assertTrue(all(z is None or z[12:] == [None] * 4 for z in x))
        self.assertEqual(A['xidx'](dict(id=v['id'], have=r.i))['rows'], x[r.i:])

    def test_factor_hidden(self):
        """裸K的复权系数里不能带着真实价格。"""
        v = A['new'](dict(mode='A', entry='naked', cfg=dict(kind='A')))
        r = rounds.Round.load(v['id'])
        self.assertAlmostEqual(v['bars'][r.s][21], 1, places=4)

    def test_known(self):
        m = A['xidx'](dict(sid='sz000001', idx='sz399001', **{'from': 20240102, 'to': 20240105}))['map']
        self.assertEqual(len(m), 4); self.assertTrue(all(z[6] + z[7] > 1000 and z[15] for z in m.values()))

    @HAS
    @unittest.skipUnless(shutil.which('node'), '没装 node')
    def test_all(self):
        p = os.path.join(tempfile.mkdtemp(), 'rows.json')
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(tdxind.load(), f, ensure_ascii=False)
        q = subprocess.run(['node', os.path.join(R0, 'tests', 'test_tdxind.js'), p], capture_output=True, encoding='utf-8', timeout=100)
        self.assertEqual(q.returncode, 0, q.stdout + q.stderr)
        print(q.stdout.strip())


if __name__ == '__main__':
    unittest.main()
