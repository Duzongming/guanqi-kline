"""行情连接：挑能通的服务器、连接复用、坏了换一台、断网快速报错。不联网。"""
import os, sys, tempfile, time, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['GQ_DB'] = os.path.join(tempfile.mkdtemp(), 't.db')
from gq import data as D, rounds as R, tdx
from gq.engine import Reject


class S:
    def __init__(self, a):
        self.a, self.shut = a, False

    def close(self):
        self.shut = True


class T(unittest.TestCase):
    def setUp(self):
        tdx.reset(); tdx._idle.clear(); self.opened, self.dead = [], set()
        self.addCleanup(lambda: (tdx.reset(), tdx._idle.clear()))

        def op(a, hs, wait=4):
            if a in self.dead:
                raise OSError('连接被关闭')
            self.opened.append((a, hs)); return S(a)

        def raw(s, p):
            if s.a in self.dead or getattr(s, 'stale', 0):
                raise OSError('连接被关闭')
            return b'x' * 30
        for n, f in (('_open', op), ('_raw', raw)):
            p = mock.patch.object(tdx, n, f); p.start(); self.addCleanup(p.stop)

    def test_reuse(self):
        """连着要 50 次，只开一条连接（测速的不算）。"""
        with mock.patch.object(tdx, 'ping', lambda a, wait=3: .1):
            for _ in range(50):
                tdx.call(b'')
        self.assertEqual(len(self.opened), 1)

    def test_stale(self):
        """放着的连接断了，换新的再试，不怪服务器。"""
        with mock.patch.object(tdx, 'ping', lambda a, wait=3: .1):
            tdx.call(b''); n = len(tdx._good); tdx._idle[3][0][0].stale = 1
            self.assertEqual(tdx.call(b''), b'x' * 30); self.assertEqual(len(tdx._good), n)

    def test_switch(self):
        with mock.patch.object(tdx, 'ping', lambda a, wait=3: .1):
            tdx.call(b''); self.dead.add(self.opened[0][0]); tdx._idle.clear()
            for _ in range(5):
                self.assertEqual(tdx.call(b''), b'x' * 30)

    def test_only80(self):
        """7709 端口全被挡，走 80 端口的能顶上。"""
        def ping(a, wait=3):
            if a[1] != 80:
                raise OSError
            return .1
        with mock.patch.object(tdx, 'ping', ping):
            tdx.call(b'')
        self.assertEqual(self.opened[0][0][1], 80)

    def test_down(self):
        """断网：第一次试完就报错，之后 20 秒内立刻报错，不让界面干等。"""
        with mock.patch.object(tdx, 'ping', side_effect=OSError):
            self.assertRaises(tdx.Down, tdx.call, b''); t = time.time()
            for _ in range(20):
                self.assertRaises(tdx.Down, tdx.call, b'')
            self.assertLess(time.time() - t, .2)

    def test_not_empty(self):
        """没取到不能记成「这天没有分时」，网络好了要能再取到。"""
        r = R.Round(); r.rows = [dict(k=1, p=[1, 1, 1, 1])] * 3; r.dates = [1, 2, 3]; r.mins, r.tt = {}, {}; r.sid, r.kind, r.dp = 'x', 'A', 2
        with mock.patch.object(D, 'minute', side_effect=OSError):
            self.assertRaises(Reject, r._need, 1)
        with mock.patch.object(D, 'minute', lambda i, d: [[1.0, 5]] * 240):
            r._need(1)
        self.assertEqual(len(r.mins[1]), 240)


if __name__ == '__main__':
    unittest.main()
