"""首次取行情：不联网，用假的服务器回应。"""
import os, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gq import data as D, fetch as F, tdxind, upd


def bar(d, c=1000):
    return (d, c, c + 20, c - 10, c + 10, 1e6, 500, b'\0\0\1\0')


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        for a, b in ((D, 'TDX'), (D, 'OWN')):
            p = mock.patch.object(a, b, self.d); p.start(); self.addCleanup(p.stop)
        F.st.update(run=False, ok=False, p=0.0, err=''); D._uni = None
        self.addCleanup(lambda: (setattr(D, '_uni', None), D._mem.clear(), D._ser.clear(), tdxind._c.clear()))

    def test_initials(self):
        self.assertEqual(F.initials('平安银行'), 'PAYH'); self.assertEqual(F.initials('TCL科技'), 'TCLKJ')

    def test_tnf(self):
        """写出来的名称表，读的那头能认；长名称不能切出半个字。"""
        F._w(os.path.join(F.HQ, 'szs.tnf'), F.tnf([('000001', '平安银行'), ('159999', '某某某某某某某某某某基金')]))
        r = D._tnf('sz')
        self.assertEqual(r['000001'], ('平安银行', 'PAYH')); self.assertEqual(r['159999'][0], '某' * 9)

    def test_kind(self):
        for i, k in (('sh600000', 'A'), ('sh688001', 'A'), ('sz300001', 'A'), ('bj920001', 'A'), ('sh510300', 'E'), ('sz123001', 'C'), ('sh000300', 'I'), ('sh900901', ''), ('sz200002', '')):
            self.assertEqual(F.kind(i), k, i)

    def test_file(self):
        """取到不满一段为止，后面多取的不要。"""
        b = bytes(range(256)) * 300
        with mock.patch.object(F, '_part', lambda n, o: b[o:o + 30000]), F.cf.ThreadPoolExecutor(4) as ex:
            self.assertEqual(F.file(ex, 'x'), b)

    def test_day(self):
        """两页接起来按日期排；最后收盘日以后的不要；个股价格折成分。"""
        P = {0: [bar(20250102 + k) for k in range(800)], 800: [bar(20240101)]}
        with mock.patch.object(upd, 'bars', lambda m, c, n, x, s: P[s]):
            F._w(F._day('sh600000'), F.day('sh600000', 'A', 20250104))
        r = D.local_day('sh600000')
        self.assertEqual([b.date for b in r], [20240101, 20250102, 20250103, 20250104]); self.assertEqual((r[0].o, r[0].v), (1.0, 50000))

    def test_run(self):
        """没网就报错、可重试；取完一半断了，下次接着取，不重复取。"""
        ids = {'sh%06d' % k: 'A' for k in range(600000, 600030)}; ids['sh000001'] = 'I'; got = []

        def bars(m, c, n, x=False, s=0):
            if c != '999999':
                got.append(c)
            return [bar(20250102 + k) for k in range(5)]
        with mock.patch.object(upd, '_today', lambda: 20250106), mock.patch.object(F, 'configs'), mock.patch.object(F, 'lists', lambda ex: ids), mock.patch.object(F, 'after'):
            with mock.patch.object(upd, 'bars', side_effect=OSError('没网')):
                F._run()
            self.assertEqual((F.st['ok'], F.st['err'], F.phase()), (False, '没网', 0))
            F._w(F._day('sh600000'), b'x' * 32); F._state(last=20250106); F.st['err'] = ''
            with mock.patch.object(upd, 'bars', bars):
                F._run()
        self.assertEqual((F.st['err'], F.st['ok'], F.phase()), ('', True, 2)); self.assertEqual(len(got), 29); self.assertEqual(upd.ends(), 20250106)

    def test_old_pack(self):
        """老安卓包自带的数据直接接着用，不重新下载。"""
        os.makedirs(os.path.join(self.d, 'vipdoc', 'sh', 'lday'))
        for k in range(1001):
            open(os.path.join(self.d, 'vipdoc', 'sh', 'lday', 'sh%06d.day' % k), 'w').close()
        open(os.path.join(self.d, F._day('sh000001')), 'w').close()
        self.assertEqual(F.phase(), 2)


if __name__ == '__main__':
    unittest.main()
