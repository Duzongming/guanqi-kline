"""补日线：差一天用批量报价，差几天一只只补；停牌不写，服务器不通也能补一天。不联网。"""
import sys, os, struct, tempfile, shutil, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gq import upd as U, data as D


def q(i, last, o=10.0, h=11.0, l=9.5, c=10.5, vol=1000, amt=1050000, pre=10.0):
    v = [''] * 40
    v[3], v[4], v[5], v[30], v[33], v[34], v[35] = str(c), str(pre), str(o), '%d160000' % last, str(h), str(l), '%s/%s/%s' % (c, vol, amt)
    return 'v_%s="%s";' % (i, '~'.join(v))


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.net = True; self.asked = []
        P = [mock.patch.object(D, 'TDX', self.d), mock.patch.object(U, '_today', lambda: 20250106), mock.patch.object(U, 'bars', self.bars),
             mock.patch.object(D, 'http', self.http), mock.patch.dict(U._st, run=True, p=0.0, n=0, err='', last=0)]
        for p in P:
            p.start(); self.addCleanup(p.stop)
        for i in ('sh000001', 'sh600000', 'sh688001', 'sz000002', 'sz159915', 'sh881001'):
            self.put(i, 20250103)
        self.put('sz000004', 20250102)                   # 停过牌，少一天
        self.addCleanup(shutil.rmtree, self.d, True)

    def put(self, i, d):
        assert U._path(i).startswith(self.d)             # 绝不能写到真的通达信目录里
        os.makedirs(os.path.dirname(U._path(i)), exist_ok=True)
        with open(U._path(i), 'wb') as f:
            f.write(struct.pack('<IIIIIfII', d, 1000, 1000, 1000, 1000, 1e6, 1000, 0))

    def rows(self, i):
        b = open(U._path(i), 'rb').read()
        return list(struct.iter_unpack('<IIIIIfII', b))

    def bars(self, m, c, n, idx, off=0):
        self.asked.append(c)
        if not self.net:
            raise OSError('没网')
        return [(d, 10000, 11000, 9500, 10500, 1.05e6, 1000.0, b'\0\0\1\0') for d in (20250102, 20250103, 20250106)][-n:]

    def http(self, url, *a, **k):
        E = dict(sh600000={}, sh688001=dict(vol=100000), sz000002=dict(o=0, vol=0, amt=0), sz159915=dict(o=2, h=2.2, l=1.9, c=2.1, amt=210000), sh000001={}, sz000004={})
        return ''.join(q(i, 20250106, **E[i]) for i in url.split('q=')[1].split(',') if i in E).encode('gbk')

    def test_one_day(self):
        U._run(True)
        self.assertEqual((U._st['err'], U._st['last'], U._st['run']), ('', 20250106, False))
        a = self.rows('sh600000'); self.assertEqual(len(a), 2); self.assertEqual((a[1][:5], a[1][6]), ((20250106, 1000, 1100, 950, 1050), 100000))
        self.assertEqual(self.rows('sh688001')[1][6], 100000)          # 科创板报价本来就是股
        self.assertEqual(self.rows('sz159915')[1][1:5], (2000, 2200, 1900, 2100))
        self.assertEqual(len(self.rows('sz000002')), 1)                # 停牌
        self.assertEqual([x[0] for x in self.rows('sz000004')], [20250102, 20250103, 20250106])
        self.assertNotIn('600000', self.asked); self.assertIn('881001', self.asked)
        U._run(True); self.assertEqual(len(self.rows('sh600000')), 2)  # 再来一次不会重复写

    def test_some_days(self):
        for i in ('sh000001', 'sh600000'):
            self.put(i, 20250102)
        U._run(); self.assertEqual(U._st['err'], ''); self.assertEqual([x[0] for x in self.rows('sh600000')], [20250102, 20250103, 20250106])

    def test_blocked(self):
        """行情服务器全不通：昨收对得上才补一天，对不上说明差得更多，不能跳着写。"""
        self.net = False
        U._run(); self.assertEqual((U._st['err'], U._st['last'], len(self.rows('sh600000'))), ('', 20250106, 2))
        for i in ('sh000001', 'sh600000'):
            self.put(i, 20250102)
        with open(U._path('sh000001'), 'r+b') as f:
            f.seek(16); f.write(struct.pack('<I', 900))
        U._run(); self.assertIn('没网', U._st['err']); self.assertEqual((U.ends(), len(self.rows('sh600000'))), (20250102, 1))


if __name__ == '__main__':
    unittest.main()
