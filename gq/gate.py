"""进软件前的两道门：有新版本要先更新，用过功能以后要用公众号验证码登录。
最新版本号写在仓库根目录的 release.json，新版发布后自动改（.github/workflows/force.yml），所有人下次打开就生效，
验证码由玄学网（公众号后面的网站）核对，这里只留一个登录名；不传训练记录，也没有任何密钥。"""
import http.client, json, os, re, sys, threading, time, urllib.error, urllib.parse, urllib.request
from . import VERSION, db, net
from .engine import Reject

SITE = 'https://xuanxueziyuan.com'
PAGE = 'https://github.com/Duzongming/guanqi-kline/releases/latest'
SRC = ['https://raw.githubusercontent.com/Duzongming/guanqi-kline/main/release.json'] + [
    'https://%s.jsdelivr.net/gh/Duzongming/guanqi-kline@main/release.json' % h for h in ('cdn', 'fastly', 'gcore')]
OFF = bool(os.environ.get('GQ_NOGATE'))                  # 开发和自动测试用：不登录、不查版本
WEB = bool(os.environ.get('GQ_WEB'))                     # 网页版：服务器上跑的就是最新的，不查版本
PLAT = 'android' if os.environ.get('GQ_APP') else 'src' if not os.environ.get('GQ_DESK') else {'win32': 'windows', 'darwin': 'mac'}.get(sys.platform, 'src')
_ck, _qr, _lock = [0.0], [0.0, ''], threading.Lock()


class _Stay(urllib.request.HTTPRedirectHandler):         # 登录信息在跳转那一步里，不能自动跟着跳走
    def redirect_request(self, *a, **k):
        return None


def _openers():
    """先直连；电脑上开了系统代理的，直连不通再走代理。"""
    o = [urllib.request.build_opener(urllib.request.ProxyHandler({}), net._HS(), net._HP(), _Stay())]
    if urllib.request.getproxies():
        o.append(urllib.request.build_opener(_Stay()))
    return o


def _get(url, data=None, head=None, timeout=10):
    """→ (状态码, 响应头, 内容)；连不上抛 OSError。"""
    e = None
    for o in _openers():
        q = urllib.request.Request(url, data, dict({'User-Agent': 'Mozilla/5.0 (compatible; DuanxianDaochang)'}, **(head or {})))
        try:
            with o.open(q, timeout=timeout) as r:
                return r.status, r.headers, r.read(2_000_000)
        except urllib.error.HTTPError as x:
            with x:
                return x.code, x.headers, x.read(2_000_000)
        except (OSError, ValueError, http.client.HTTPException) as x:
            e = x
    raise OSError(str(e))


# ---- 版本要求 ----
def ver(s):
    """'1.10.0' → (1, 10, 0, 0)；看不懂返回 None。"""
    s = str(s or '')
    return tuple([int(x) for x in s.split('.')] + [0] * 4)[:4] if re.fullmatch(r'\d{1,5}(\.\d{1,5}){1,3}', s) else None


def policy(x):
    """只认填写完整的，看不懂就当没有，免得把人锁在外面。"""
    if not isinstance(x, dict) or type(x.get('n')) is not int or not ver(x.get('latest')):
        return None
    u = x.get('url') if isinstance(x.get('url'), dict) else {}
    s = lambda k, d='', n=300: x[k].strip()[:n] if isinstance(x.get(k), str) and x[k].strip() else d
    return dict(n=x['n'], latest=x['latest'], login=x.get('login') is not False, account=s('account', '互联网机会档案', 40), message=s('message'), code=s('code', '', 40),
                url={k: v for k, v in u.items() if isinstance(v, str) and re.match(r'https://[^\s/]+/', v)})


def saved():
    return policy(db.kv('gate_policy')) or policy(dict(n=0, latest='0.0'))


def refresh(wait=8, every=600):
    """几个地方同时问，取编号最大的一份：镜像会晚更新，旧的盖不掉新的。都问不到就用上次的。"""
    with _lock:
        if OFF or WEB or time.time() - _ck[0] < every:
            return
        got = []

        def one(u):
            try:
                c, _, b = _get(u, timeout=wait)
                p = policy(json.loads(b)) if c == 200 else None
                if p:
                    got.append(p)
            except (OSError, ValueError):
                pass
        ts, end = [threading.Thread(target=one, args=(u,), daemon=True) for u in SRC], time.time() + wait
        for t in ts:
            t.start()
        for t in ts:
            t.join(max(0, end - time.time()))
        p = max(list(got), key=lambda p: p['n'], default=None)
        if p:
            _ck[0] = time.time()
            if p['n'] >= saved()['n']:
                db.setkv('gate_policy', p)


def state():
    p, u, v = saved(), db.kv('gate_user'), ver(VERSION)
    up = dict(ver=p['latest'], url=p['url'].get(PLAT) or PAGE, message=p['message'], code=p['code'])
    return dict(ver=VERSION, plat=PLAT, web=WEB, must=not OFF and not WEB and v < ver(p['latest']), up=up,
                login=not OFF and p['login'] and not u, used=bool(db.kv('gate_used')), user=(u or {}).get('name', '') if u else None, account=p['account'])


# ---- 公众号登录 ----
def _cookies(h):
    o = {}
    for x in h.get_all('Set-Cookie') or []:
        k, _, v = x.split(';')[0].partition('=')
        o[k.strip()] = v.strip()
    return o


def _open():
    c, h, b = _get(SITE + '/oauth/weixingzh', head={'X-Requested-With': 'XMLHttpRequest'})
    m = re.search(r'src="(data:image/(?:png|jpe?g|gif|webp);base64,[A-Za-z0-9+/=]{100,400000})"', str(json.loads(b).get('html') or ''))
    if m:
        _qr[:] = [time.time(), m[1]]
    return _cookies(h)


def qr():
    """公众号二维码，存一小时；取不到就只显示公众号名称。"""
    if time.time() - _qr[0] > 3600:
        try:
            _open()
        except (OSError, ValueError, AttributeError):
            pass
    return _qr[1]


def name_of(ck):
    """网站的登录信息：登录名|到期时间|令牌|签名。只取登录名，其余不留。"""
    for k, v in ck.items():
        p = urllib.parse.unquote_plus(v).split('|')
        if k.startswith('wordpress_logged_in_') and len(p) == 4 and p[0] and p[1].isdigit() and int(p[1]) > time.time():
            return p[0][:60]
    return ''


def login(code):
    code = re.sub(r'\s+', '', str(code or ''))
    if not re.fullmatch(r'[0-9A-Za-z]{3,12}', code):
        raise Reject('请填写公众号发来的验证码')
    busy = '验证码服务暂时连不上，请检查网络，过一会儿再试'
    try:
        ck = _open()
        c, h, b = _get(SITE + '/oauth/weixingzh/callback', urllib.parse.urlencode(dict(action='code_check', code=code)).encode(),
                       {'X-Requested-With': 'XMLHttpRequest', 'Referer': SITE + '/', 'Cookie': '; '.join('%s=%s' % x for x in ck.items())}, 15)
    except (OSError, ValueError, AttributeError):
        raise Reject(busy)
    try:
        r = json.loads(b)
    except ValueError:
        r = None
    if isinstance(r, dict) and r.get('error'):
        raise Reject(re.sub(r'<[^>]*>', '', str(r.get('msg') or ''))[:80] or '验证码错误或已过期，请重新获取')
    n = name_of(_cookies(h))
    # 验证码对时，网站回 {reload, goto}（网页再打开 goto 才给登录信息）或直接跳转。错的一定带 error。
    # 所以没报错就算登录成功，不能因为没认出账号就拦住：没注册过网站的人也要能进
    if not n and not (c == 200 and isinstance(r, dict) and r or 300 <= c < 400):
        raise Reject(busy)
    db.setkv('gate_user', dict(name=n, at=int(time.time())))
    return state()


def used():
    db.setkv('gate_used', int(time.time()))
    return state()


def logout():
    db.run('delete from kv where k=?', 'gate_user')
    return state()
