"""网页版（GQ_WEB=1）：放在网站上给很多人用。平时的本机版不走这里。

- 每个浏览器一个会话（Cookie gq_sid），每人一个自己的库：data/users/<编号>.db，互相看不到。
- 没登录时是临时身份；用公众号验证码登录后，换成跟着登录名走的库，换电脑、换手机登录还是同一份记录。
  登录前练的那些：这个登录名第一次来，就整份带过去；以前来过的，用以前那份。
- 服务还是只听 127.0.0.1，前面放 nginx（宝塔的反向代理）。GQ_HOSTS 写网站的域名，别的域名一律 403。
- 改全局的操作（补日线、检测网络、改抽题标准、存到电脑的下载目录）网页版不给用户点。
"""
import os, re, time, sqlite3, hashlib, secrets, threading, contextvars
from . import db
from .data import HOME

ON = bool(os.environ.get('GQ_WEB'))
HOSTS = {h.strip().lower() for h in (os.environ.get('GQ_HOSTS') or '').split(',') if h.strip()}
USERS = os.path.join(HOME, 'data', 'users')
PATH = os.path.join(HOME, 'data', 'web.db')
COOKIE = 'gq_sid'
BODY = 20_000_000                                        # 网页版一次最多收 20 MB（导入备份用得到）
# 只给看状态、不给动手的接口：键是接口名，值是允许的 act
READONLY = {'setup': {None, ''}, 'upd': {None, ''}}
BLOCK = {'save', 'nettest'}
ANON_DAYS, SESSION_DAYS = 30, 180                        # 没登录的临时记录留 30 天；会话 180 天没来就作废

_l = threading.RLock()
_c = [None]
_hits = {}                                               # IP → [时间戳]，粗略限速
NOW = contextvars.ContextVar('gq_session', default=None)


def con():
    if _c[0] is None:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        c = sqlite3.connect(PATH, check_same_thread=False, isolation_level=None)
        c.executescript('''pragma journal_mode=wal;
create table if not exists sessions(sid text primary key, user text, t real, seen real);
create table if not exists users(name text primary key, user text, t real);''')
        _c[0] = c
    return _c[0]


def _q(sql, *a):
    with _l:
        return con().execute(sql, a).fetchall()


def host_ok(host, origin_host):
    """Host 必须是配置的域名（或本机，方便宝塔探活）；带了 Origin 的，Origin 也必须是配置的域名。"""
    h = (host or '').rsplit(':', 1)[0].lower()
    local = h in ('127.0.0.1', 'localhost')
    if not (h in HOSTS or local):
        return False
    if origin_host is None:
        return True
    o = origin_host.lower()
    return o in HOSTS or local and o in ('127.0.0.1', 'localhost')


def path_of(user):
    return os.path.join(USERS, user + '.db')


def _anon():
    return 'a' + secrets.token_hex(12)


def _named(name):
    return 'u' + hashlib.sha256(('guanqi|' + name).encode()).hexdigest()[:24]


def cookie_sid(header):
    for part in (header or '').split(';'):
        k, _, v = part.strip().partition('=')
        if k == COOKIE and re.fullmatch(r'[0-9a-f]{32}', v):
            return v
    return None


class Session:
    """一个请求的会话：sid、用户编号、要不要回 Set-Cookie。"""

    def __init__(self, cookie_header):
        now = time.time()
        sid = cookie_sid(cookie_header)
        row = _q('select user, seen from sessions where sid=?', sid) if sid else []
        self.new = not row
        if row:
            self.sid, self.user = sid, row[0][0]
            if now - row[0][1] > 3600:
                _q('update sessions set seen=? where sid=?', now, sid)
        else:
            self.sid, self.user = secrets.token_hex(16), _anon()
            _q('insert into sessions values(?,?,?,?)', self.sid, self.user, now, now)

    def enter(self):
        self._tok = db.CUR.set(path_of(self.user)), NOW.set(self)

    def leave(self):
        db.CUR.reset(self._tok[0])
        NOW.reset(self._tok[1])

    def cookie(self):
        if not self.new:
            return None
        return '%s=%s; Path=/; Max-Age=%d; HttpOnly; Secure; SameSite=Lax' % (COOKIE, self.sid, SESSION_DAYS * 86400)

    def _switch(self, user):
        self.user = user
        _q('update sessions set user=? where sid=?', user, self.sid)
        db.CUR.set(path_of(user))

    def login(self, name, got):
        """公众号验证码对了以后：换到这个登录名自己的库。name 为空（网站没给登录名）就留在现在这份。"""
        if not name:
            return
        row = _q('select user from users where name=?', name)
        if row:
            user = row[0][0]
        else:
            user = _named(name)
            _q('insert or ignore into users values(?,?,?)', name, user, time.time())
            old, new = path_of(self.user), path_of(user)
            if self.user.startswith('a') and os.path.exists(old) and not os.path.exists(new):
                _close(old)
                for x in ('', '-wal', '-shm'):
                    if os.path.exists(old + x):
                        os.replace(old + x, new + x)
        if user != self.user:
            self._switch(user)
            db.setkv('gate_user', got)

    def logout(self):
        self._switch(_anon())


def _close(p):
    with db._l:
        c = db._cs.pop(p, None)
        if c:
            c.close()


def slow(ip, per=60, n=240):
    """同一个 IP 一分钟超过 240 次接口就先拒掉，挡一挡乱刷的。"""
    now = time.time()
    with _l:
        L = [t for t in _hits.get(ip, ()) if now - t < per]
        L.append(now)
        _hits[ip] = L
        if len(_hits) > 20000:
            for k in [k for k, v in _hits.items() if now - v[-1] > per]:
                _hits.pop(k, None)
        return len(L) > n


def allowed(name, a):
    if name in BLOCK:
        return '网页版没有这个功能'
    if name in READONLY and a.get('act') not in READONLY[name]:
        a.pop('act', None)                               # 只给看进度，不给从网页上发起下载
    if name == 'settings':
        a.pop('rules', None)                             # 抽题标准是全站共用的，网页版不给改
    return None


def sweep():
    """清掉过期的会话，和 30 天没来过、也没登录过的临时记录。"""
    now = time.time()
    _q('delete from sessions where seen<?', now - SESSION_DAYS * 86400)
    _q("delete from sessions where user like 'a%' and seen<?", now - ANON_DAYS * 86400)
    keep = {r[0] for r in _q('select user from sessions')}
    if not os.path.isdir(USERS):
        return 0
    n = 0
    for f in os.listdir(USERS):
        m = re.fullmatch(r'(a[0-9a-f]{24})\.db', f)
        if m and m[1] not in keep:
            p = os.path.join(USERS, f)
            _close(p)
            for x in ('', '-wal', '-shm'):
                try:
                    os.remove(p + x)
                except OSError:
                    pass
            n += 1
    return n


def start():
    """网页版启动时：检查设置，之后每天清一次。"""
    if not HOSTS:
        raise SystemExit('网页版要先设置 GQ_HOSTS=你的域名（多个用逗号隔开）')
    os.makedirs(USERS, exist_ok=True)

    def loop():
        while True:
            try:
                sweep()
            except Exception:
                pass
            time.sleep(86400)
    threading.Thread(target=loop, daemon=True).start()
