"""网页版（GQ_WEB=1）：只认配置的域名；每个浏览器一份自己的记录，互相看不到；登录后跟着登录名走；改全局的操作不给点。
要单独一个进程跑（它会设 GQ_WEB），见 tools/check.sh。"""
import sys, os, json, tempfile, threading, time, unittest, http.client
R0 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R0)
H0 = tempfile.mkdtemp()
os.environ.update(GQ_WEB='1', GQ_HOSTS='dd.example.com', GQ_HOME=H0, GQ_NOFIND='1', GQ_NOGATE='1', GQ_DB=os.path.join(H0, 'x.db'))
from gq import server as S, web, db, gate, rounds, pick
from gq.engine import Reject

HOST = 'dd.example.com'


class T(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        web.start()
        c.s = S.S(('127.0.0.1', 0), S.H); c.p = c.s.server_address[1]
        threading.Thread(target=c.s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(c):
        c.s.shutdown(); c.s.server_close()

    def rq(self, m, u, h=None, b=None, host=HOST):
        k = http.client.HTTPConnection('127.0.0.1', self.p, timeout=8)
        k.putrequest(m, u, skip_host=True); h = dict({'Host': host, 'X-Real-IP': '10.0.0.%d' % (id(self) % 200)}, **(h or {}))
        if b is not None: h['Content-Length'] = str(len(b))
        for x in h: k.putheader(x, h[x])
        k.endheaders(b); r = k.getresponse(); t = r.read(); k.close()
        return r.status, t, r.getheader('Set-Cookie')

    def api(self, name, a=None, ck=None):
        h = {'Content-Type': 'application/json', 'Origin': 'https://' + HOST}
        if ck:
            h['Cookie'] = ck
        s, t, sc = self.rq('POST', '/api/' + name, h, json.dumps(a or {}).encode())
        self.assertEqual(s, 200, t)
        return json.loads(t), (sc.split(';')[0] if sc else ck)

    def test_hosts(self):
        self.assertEqual(self.rq('GET', '/')[0], 200)
        self.assertEqual(self.rq('GET', '/', host='evil.com')[0], 403)
        self.assertEqual(self.rq('POST', '/api/boot', {'Origin': 'https://evil.com'}, b'{}')[0], 403)
        self.assertEqual(self.rq('POST', '/api/boot', {'Origin': 'null'}, b'{}')[0], 403)
        self.assertEqual(self.rq('POST', '/api/boot', {'Origin': 'https://' + HOST}, b'{}')[0], 200)

    def test_cookie(self):
        s, t, sc = self.rq('POST', '/api/boot', {'Origin': 'https://' + HOST}, b'{}')
        self.assertTrue(json.loads(t)['web'])
        for x in ('gq_sid=', 'HttpOnly', 'Secure', 'SameSite=Lax'):
            self.assertIn(x, sc)
        _, ck = self.api('boot')
        _, ck2 = self.api('boot', ck=ck)
        self.assertEqual(ck, ck2)                        # 带着 Cookie 来的不再发新的
        _, bad = self.api('boot', ck='gq_sid=../../etc')  # 乱写的 Cookie 当新访客
        self.assertNotEqual(bad, 'gq_sid=../../etc')

    def test_apart(self):
        _, a = self.api('boot')
        _, b = self.api('boot')
        self.api('settings', dict(v=dict(mine='A')), a)
        self.assertEqual(self.api('boot', ck=a)[0]['settings'], dict(mine='A'))
        self.assertEqual(self.api('boot', ck=b)[0]['settings'], {})

    def test_block(self):
        r, _ = self.api('nettest')
        self.assertIn('网页版', r['error'])
        r, _ = self.api('save', dict(name='x.txt', b64=''))
        self.assertIn('网页版', r['error'])
        old = dict(pick.RULES)
        self.api('settings', dict(v={}, rules=dict(leg=0.99)))
        self.assertEqual(pick.RULES, old)
        a = dict(act='start')
        self.assertIsNone(web.allowed('upd', a)); self.assertNotIn('act', a)
        a = dict(act='retry')
        self.assertIsNone(web.allowed('setup', a)); self.assertNotIn('act', a)

    def test_login(self):
        real = gate.login
        try:
            def fake(code):
                db.setkv('gate_user', dict(name='张三', at=1))
                return dict(gate.state(), user='张三')
            gate.login = fake
            _, a = self.api('boot')
            self.api('settings', dict(v=dict(n=1)), a)   # 登录前练的
            r, a = self.api('gate', dict(act='login', code='123456'), a)
            self.assertEqual(r['user'], '张三')
            self.assertEqual(self.api('boot', ck=a)[0]['settings'], dict(n=1))   # 第一次登录整份带过去
            _, b = self.api('boot')                        # 换一台设备
            self.api('settings', dict(v=dict(n=2)), b)
            r, b = self.api('gate', dict(act='login', code='654321'), b)
            self.assertEqual(self.api('boot', ck=b)[0]['settings'], dict(n=1))   # 用以前那份，不是这台临时的
            r, b = self.api('gate', dict(act='logout'), b)
            self.assertIsNone(r['user'])
            self.assertEqual(self.api('boot', ck=b)[0]['settings'], {})
            self.assertEqual(self.api('boot', ck=a)[0]['settings'], dict(n=1))   # 另一台还在登录
        finally:
            gate.login = real

    def test_rounds(self):
        """别人的局就算还在内存里，也拿不到。"""
        class R:
            acc = 1
        z = R(); z.id = 'abc123abc123'
        tk = db.CUR.set(web.path_of('a' + '1' * 24))
        try:
            rounds._keep(z)
        finally:
            db.CUR.reset(tk)
        tk = db.CUR.set(web.path_of('a' + '2' * 24))
        try:
            with self.assertRaises(Reject):
                rounds.Round.load(z.id)
        finally:
            db.CUR.reset(tk)
            rounds.LIVE.pop(z.id, None)

    def test_sweep(self):
        p = web.path_of('a' + 'f' * 24)
        os.makedirs(web.USERS, exist_ok=True)
        open(p, 'w').close()
        _, a = self.api('boot'); self.api('settings', dict(v={}), a)
        kept = web.path_of(web._q('select user from sessions where sid=?', a.split('=')[1])[0][0])
        web.sweep()
        self.assertFalse(os.path.exists(p))
        self.assertTrue(os.path.exists(kept))

    def test_slow(self):
        ip = '10.9.9.9'
        self.assertFalse(any(web.slow(ip) for _ in range(240)))
        self.assertTrue(web.slow(ip))
        h = {'Content-Type': 'application/json', 'Origin': 'https://' + HOST, 'X-Real-IP': '10.8.8.8'}
        b = json.dumps(dict(act='login', code='x')).encode()
        got = [self.rq('POST', '/api/gate', h, b)[0] for _ in range(11)]
        self.assertEqual(got[:10], [200] * 10); self.assertEqual(got[10], 429)


if __name__ == '__main__':
    unittest.main()
