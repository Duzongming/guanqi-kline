"""筹码衰减系数：按公告日生效，不提前用没公布的季报。"""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['GQ_DB'] = os.path.join(tempfile.mkdtemp(), 't.db')
from gq import data as D
from gq.rounds import Round


def rows(e, up, q, t='A股', n=10):
    return [dict(END_DATE=e + ' 00:00:00', UPDATE_DATE=up and up + ' 00:00:00', HOLD_NUM=q * 1e4, FREE_HOLDNUM_RATIO=q, SHARES_TYPE=t) for _ in range(n)]


class T(unittest.TestCase):
    def test_rows(self):
        r = D.top10_rows(rows('2026-09-30', '2026-10-31', 5) + rows('2026-06-30', None, 4) + rows('2025-12-31', '2026-04-29', 3) + rows('2026-03-31', '2026-04-29', 2))
        self.assertEqual([(x[0], x[1], x[3]) for x in r], [(20260429, 20260331, 20), (20260831, 20260630, 40), (20261031, 20260930, 50)])
        r = D.top10_rows(rows('2026-09-30', '2026-10-31', 5, n=6) + rows('2026-09-30', '2026-10-31', 5, 'H股', 4))
        self.assertEqual((r[0][2], r[0][3]), (300000, None))
        r = D.top10_rows(rows('2026-09-30', '2026-10-31', 5, 'A股,H股', 2) + rows('2026-09-30', '2026-10-31', 5, 'H股', 4))
        self.assertEqual((r[0][2], r[0][3]), (100000, None))

    def test_decay(self):
        o = object.__new__(Round)
        o.sid, o.dates = 'x', [20261029, 20261030, 20261102, 20261103]

        class S:
            bars, shares = [], []
        old, D.series = D.series, lambda i: S
        try:
            r = o._decay([[20260831, 20260630, 40, 40.0], [20261031, 20260930, 50, 50.0], [20261104, 20261103, 60, 60.0]])
        finally:
            D.series = old
        self.assertEqual([x[:2] for x in r], [[0, 1.6667], [2, 2.0]])


if __name__ == '__main__':
    unittest.main()
