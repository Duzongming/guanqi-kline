"""写回通达信：只接通达信没有的日子，核对改过的同一天改掉那一根，重复跑不重复写；没打开选项不写。不联网。"""
import sys, os, struct, tempfile, shutil, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gq import data as D, tdxsync as S


def row(d, c=1000, v=1000):
    return struct.pack('<IIIIIfII', d, c, c, c, c, 1e6, v, 0)


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        P = [mock.patch.object(D, 'TDX', self.d), mock.patch.object(D, 'OVER', True), mock.patch.object(D, 'CACHE', self.d),
             mock.patch.object(D, 'HOME', self.d), mock.patch.dict(D._more, clear=True), mock.patch.object(S, '_done', [None])]
        for p in P:
            p.start(); self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, 'data'))
        for i in ('sh000001', 'sz000002'):
            assert S._path(i).startswith(self.d)         # 绝不能写到真的通达信目录里
            os.makedirs(os.path.dirname(S._path(i)), exist_ok=True)
            with open(S._path(i), 'wb') as f:
                f.write(row(20250102) + row(20250103))

    def days(self, i):
        b = open(S._path(i), 'rb').read()
        return [struct.unpack('<II', b[k:k + 4] + b[k + 16:k + 20]) for k in range(0, len(b), 32)]

    def test_off(self):
        D.more_add([('sh000001', row(20250106))])
        self.assertFalse(S.need())
        self.assertEqual(len(self.days('sh000001')), 2)

    def test_sync(self):
        open(S.flag(), 'w').close()
        D.more_add([('sh000001', row(20250106) + row(20250107)), ('sz000002', row(20250106))])
        self.assertTrue(S.need())
        self.assertEqual(S.run(), 2)
        self.assertEqual([d for d, _ in self.days('sh000001')], [20250102, 20250103, 20250106, 20250107])
        self.assertFalse(S.need())                       # 没有新东西不再跑
        self.assertEqual(S.run(), 0)                     # 硬跑也不重复写
        self.assertEqual(len(self.days('sh000001')), 4)
        D.more_set([('sh000001', row(20250107, c=1234))])  # 收盘后核对改了最后一根
        self.assertTrue(S.need())
        S.run()
        self.assertEqual(self.days('sh000001')[-1], (20250107, 1234))
        self.assertEqual(len(self.days('sh000001')), 4)

    def test_tdx_newer(self):
        """通达信自己已经下载到更新的日子，不动它。"""
        open(S.flag(), 'w').close()
        D.more_add([('sz000002', row(20250103, c=999))])
        with open(S._path('sz000002'), 'ab') as f:
            f.write(row(20250106))
        S.run()
        self.assertEqual(self.days('sz000002'), [(20250102, 1000), (20250103, 1000), (20250106, 1000)])

    def test_bad_input(self):
        """代码不像样的不碰；乱序的按日期接；日期、价格不对的那根不写。"""
        self.assertEqual(S.one('sh../../x', row(20250106)), 0)
        self.assertEqual(S.one('sz000002', row(20250108) + row(20250106) + row(0) + row(20250107, c=0)), 2)
        self.assertEqual([d for d, _ in self.days('sz000002')], [20250102, 20250103, 20250106, 20250108])

    def test_half_tail(self):
        open(S.flag(), 'w').close()
        with open(S._path('sz000002'), 'ab') as f:
            f.write(b'xx')                               # 上次写到一半
        D.more_add([('sz000002', row(20250106))])
        S.run()
        self.assertEqual([d for d, _ in self.days('sz000002')], [20250102, 20250103, 20250106])


if __name__ == '__main__':
    unittest.main()
