"""登录和强制更新：用本机假网站试，不联网。"""
import sys, os, json, re, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
R0 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R0)
os.environ.setdefault('GQ_DB', os.path.join(tempfile.mkdtemp(), 't.db'))
from gq import VERSION, db, gate, server
from gq.engine import Reject
B = {}


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def out(self, c, b, h=()):
        b = b if isinstance(b, bytes) else json.dumps(b).encode()
        self.send_response(c)
        for k, v in h:
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith('/oauth'):
            return self.out(200, {'html': '<img src="data:image/jpeg;base64,%s">' % ('A' * 200)}, [('Set-Cookie', 'PHPSESSID=s1; path=/')])
        x = B.get(self.path)
        self.out(200 if x else 404, x or b'no')

    def do_POST(self):
        t = self.rfile.read(int(self.headers['Content-Length'])).decode()
        B['cookie'], c = self.headers['Cookie'], re.search('code=(.*)', t)[1]
        ok = 'wordpress_logged_in_ab=%E5%B0%8F%E6%98%8E%7C' + str(int(time.time()) + 999) + '%7Ctok%7Csig; path=/; HttpOnly'
        if c == '1111':
            self.out(200, {'reload': 1, 'msg': 'ok'}, [('Set-Cookie', ok)])
        elif c == '2222':
            self.out(302, b'', [('Set-Cookie', ok), ('Location', '/x')])
        elif c == '3333':
            self.out(200, {'msg': '请绑定账号'})
        elif c == '0cna':
            self.out(200, {'reload': 1, 'goto': 'https://x.com/oauth/weixingzh/callback?action=login'})
        elif c == '4444':
            self.out(302, b'', [('Location', '/x')])
        elif c == '5555':
            self.out(500, b'<html>oops')
        else:
            self.out(200, {'error': 1, 'msg': '<b>验证码错误</b>或已过期'})


class T(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        db.con()
        c.s = ThreadingHTTPServer(('127.0.0.1', 0), Site)
        c.u = 'http://127.0.0.1:%d' % c.s.server_address[1]
        threading.Thread(target=c.s.serve_forever, daemon=True).start()
        c.old = gate.SITE, gate.SRC, gate.OFF, gate.urllib.request.getproxies
        gate.SITE, gate.SRC, gate.OFF = c.u, [c.u + '/a', c.u + '/b', c.u + '/none'], False
        gate.urllib.request.getproxies = dict

    @classmethod
    def tearDownClass(c):
        gate.SITE, gate.SRC, gate.OFF, gate.urllib.request.getproxies = c.old
        c.s.shutdown(); c.s.server_close()

    def setUp(self):
        db.run("delete from kv where k like 'gate_%'")
        B.clear(); gate._ck[0] = 0; gate._qr[:] = [0, '']

    def pol(self, n, hi, **k):
        return json.dumps(dict(dict(n=n, latest=hi), **k)).encode()

    def test_login(self):
        self.assertTrue(gate.state()['login'])
        for bad in ('', 'a b', '12', '验证码', '1' * 13):
            self.assertRaises(Reject, gate.login, bad)
        with self.assertRaisesRegex(Reject, '^验证码错误或已过期$'):
            gate.login('9999')
        self.assertRaises(Reject, gate.login, '5555')
        self.assertTrue(gate.state()['login'])
        for code, name in ((' 11 11', '小明'), ('2222', '小明'), ('3333', ''), ('0cna', ''), ('4444', '')):
            gate.logout()
            s = gate.login(code)
            self.assertEqual((s['login'], s['user']), (False, name), code)
        self.assertEqual(B['cookie'], 'PHPSESSID=s1')
        self.assertNotIn('tok', json.dumps(db.kv('gate_user')))         # 网站的令牌不留
        self.assertTrue(gate.logout()['login'])
        self.assertFalse(gate.state()['used'])
        self.assertTrue(server.gate_(dict(act='used'))['used'])

    def test_offline(self):
        gate.login('1111')
        gate._qr[:] = [0, '']
        keep, gate.SITE, gate.SRC = (gate.SITE, gate.SRC), 'http://127.0.0.1:9', ['http://127.0.0.1:9/x']
        try:
            gate.refresh()
            self.assertFalse(gate.state()['login'])                     # 登录过的，断网照样能进
            self.assertFalse(gate.state()['must'])
            self.assertEqual(gate.qr(), '')
            with self.assertRaisesRegex(Reject, '连不上'):
                gate.login('1111')
        finally:
            gate.SITE, gate.SRC = keep

    def test_update(self):
        B['/a'], B['/b'] = self.pol(3, '98.0'), self.pol(2, '0.1')
        gate.refresh()
        self.assertTrue(gate.state()['must'])                           # 镜像里旧的一份不算
        self.assertEqual(gate.state()['up']['url'], gate.PAGE)
        gate._ck[0] = 0; B['/a'] = B['/b'] = self.pol(2, '0.1')
        gate.refresh()
        self.assertTrue(gate.state()['must'])                           # 只问到旧的，不放行
        gate._ck[0] = 0; B['/b'] = self.pol(4, VERSION, login=False)
        gate.refresh()
        s = gate.state()
        self.assertEqual((s['must'], s['login']), (False, False))
        B['/b'] = self.pol(5, '98.0')
        gate.refresh()
        self.assertFalse(gate.state()['must'])                          # 十分钟内不重复问

    def test_bad_policy(self):
        for x in (None, [], {}, dict(n=1, latest='9'), dict(n='1', latest='1.0'), dict(n=1, latest='v2.0')):
            self.assertIsNone(gate.policy(x), x)
        p = gate.policy(dict(n=1, latest='1.10.0', url=dict(android='javascript:1', windows='https://a.com/x', mac=3)))
        self.assertEqual(p['url'], dict(windows='https://a.com/x'))
        self.assertTrue(p['login'])
        self.assertLess(gate.ver('1.9.9'), gate.ver('1.10.0'))
        self.assertEqual(gate.ver('1.6'), gate.ver('1.6.0'))

    def test_force(self):
        """发布后自动改版本号：安装包不齐不改，旧版本不倒退。"""
        from tools.force import PACK, bump
        rel = lambda v, k=4: dict(tagName='v' + v, assets=[dict(name='DuanxianDaochang-%s-%s' % (v, p)) for p in PACK[:k]])
        old = dict(n=3, latest='1.9.0', login=True)
        self.assertEqual(bump(old, rel('1.10.0')), dict(n=4, latest='1.10.0', login=True))
        self.assertIsNone(bump(old, rel('1.9.0')))
        self.assertIsNone(bump(old, rel('1.8.9')))
        self.assertRaises(SystemExit, bump, old, rel('1.10.0', 3))

    def test_api(self):
        self.assertTrue(server.gate_({})['login'])
        self.assertTrue(server.gate_(dict(act='qr'))['qr'].startswith('data:image/jpeg;base64,'))
        self.assertFalse(server.gate_(dict(act='check'))['got'])
        self.assertFalse(server.gate_(dict(act='login', code='1111'))['login'])

    def test_files(self):
        """仓库里的 release.json 填得对，不能比代码还新；安卓版本号跟着改了。"""
        rd = lambda *p: open(os.path.join(R0, *p), encoding='utf-8').read()
        p = gate.policy(json.loads(rd('release.json')))
        self.assertTrue(p)
        self.assertLessEqual(gate.ver(p['latest']), gate.ver(VERSION))
        self.assertIn("NEWS = ['%s'" % VERSION, rd('web', 'js', 'about.js'))
        self.assertIn("versionName '%s'" % VERSION, rd('android', 'app', 'build.gradle'))


if __name__ == '__main__':
    unittest.main()
