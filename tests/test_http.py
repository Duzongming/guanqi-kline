"""网页服务的安全检查：只认本机地址和本站来源，不能读到网页目录以外的文件。"""
import sys, os, tempfile, threading, unittest, http.client
R0 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R0)
os.environ.setdefault('GQ_DB', os.path.join(tempfile.mkdtemp(), 't.db'))
from gq import server as S, db


class T(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        db.con()
        c.s = S.S(('127.0.0.1', 0), S.H); c.p = c.s.server_address[1]
        threading.Thread(target=c.s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(c):
        c.s.shutdown(); c.s.server_close()

    def rq(self, m, u, h=None, b=None):
        k = http.client.HTTPConnection('127.0.0.1', self.p, timeout=8)
        k.putrequest(m, u, skip_host=True); h = dict({'Host': '127.0.0.1:%d' % self.p}, **(h or {}))
        if b is not None: h['Content-Length'] = str(len(b))
        for x in h: k.putheader(x, h[x])
        k.endheaders(b); r = k.getresponse(); t = r.read(); k.close()
        return r.status, t

    def test_page(self):
        self.assertEqual(self.rq('GET', '/')[0], 200)
        self.assertEqual(self.rq('POST', '/api/boot', {'Content-Type': 'application/json', 'Origin': 'http://127.0.0.1:%d' % self.p}, b'{}')[0], 200)

    def test_foreign(self):
        self.assertEqual(self.rq('GET', '/', {'Host': 'evil.com'})[0], 403)
        self.assertEqual(self.rq('POST', '/api/boot', {'Origin': 'http://evil.com', 'Content-Type': 'application/json'}, b'{}')[0], 403)
        self.assertEqual(self.rq('POST', '/api/boot', {'Origin': 'null', 'Content-Type': 'application/json'}, b'{}')[0], 403)

    def test_traversal(self):
        for u in ('/../main.py', '/..%2fmain.py', '/%2e%2e/main.py', '/..\\main.py', '/..%5cmain.py', '/js/../../gq/db.py', '/D:/guanqi-kline/main.py', '//127.0.0.1/c$/x'):
            s, t = self.rq('GET', u); self.assertNotIn(b'import', t, u); self.assertIn(s, (403, 404), u)


    def test_page_attr(self):
        """html/body 上不能有页面按钮也在用的 data- 属性，否则 closest() 会把所有点击都截走。"""
        import re, glob
        js = ''.join(open(f, encoding='utf-8').read() for f in glob.glob(os.path.join(R0, 'web', 'js', '*.js')))
        used = set(re.findall(r"closest\('\[data-([a-z0-9]+)", js))
        top = set(re.findall(r'documentElement\.dataset\.([a-z0-9]+)', js))
        self.assertTrue(top); self.assertFalse(used & top)


if __name__ == '__main__':
    unittest.main()
