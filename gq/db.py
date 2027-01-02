"""SQLite 存储：账户、训练记录、逐笔、笔记类、进行中的局。"""
import os, sys, json, sqlite3, tempfile, threading, time, contextvars
from .data import HOME



def _testing():
    """是不是在跑测试：不管用哪种方式跑，测试都不许碰真的记录。"""
    m = sys.modules.get('__main__')
    s = getattr(getattr(m, '__spec__', None), 'name', '') or ''
    f = os.path.abspath(getattr(m, '__file__', '') or '')
    return s.split('.')[0] in ('unittest', 'pytest') or os.path.basename(os.path.dirname(f)) == 'tests'


PATH = os.environ.get('GQ_DB') or (os.path.join(tempfile.mkdtemp(), 't.db') if _testing() else os.path.join(HOME, 'data', 'guanqi.db'))
_l = threading.RLock()
_cs = {}                                                 # 库文件 → 连接；本机版只有一个，网页版每人一个
# 网页版（GQ_WEB=1）每个请求先设好这一位用户的库，见 gq/web.py；本机版一直是 PATH
CUR = contextvars.ContextVar('gq_db', default=None)


def who():
    """现在这个请求用的是哪个库：本机版就是 PATH。"""
    return CUR.get() or PATH


def con():
    p = who()
    c = _cs.get(p)
    if c is None:
        with _l:
            c = _cs.get(p)
            if c is None:
                c = _open(p)
                if len(_cs) >= 300:                      # 网页版人多时关掉最早打开的，下次用到再开
                    for k in list(_cs)[:50]:
                        if k != PATH:
                            _cs.pop(k).close()
                _cs[p] = c
    return c


def _open(p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    _c = sqlite3.connect(p, check_same_thread=False, isolation_level=None)
    _c.row_factory = sqlite3.Row
    _c.executescript('''
pragma journal_mode=wal; pragma synchronous=normal;
create table if not exists accounts(id integer primary key, mode text, name text, init real, bal real, up integer default 0, down integer default 0, created real, peak real, data text default '{}');
create table if not exists rounds(id integer primary key, acc integer, mode text, entry text, title text, sid text, name text, t real, secs real, eq0 real, pnl real, rate real,
  section real, n integer, opens integer, closes integer, wins integer, fees real, hold integer, plan text, fav integer default 0, note text default '', counted integer default 1, reset integer default 0, data text);
create table if not exists cycles(id integer primary key, rid integer, acc integer, t real, pnl real, fee real, rate real, side integer, days integer, fav integer default 0, note text default '', reset integer default 0, data text);
create table if not exists active(id text primary key, acc integer, updated real, info text, fixed text, state text);
create table if not exists kv(k text primary key, v text);
create table if not exists items(id integer primary key, kind text, t real, sid text default '', data text);
create index if not exists i1 on rounds(acc,t); create index if not exists i2 on cycles(acc,t); create index if not exists i3 on items(kind,t);''')
    for t in ('rounds', 'cycles'):
        if not any(r[1] == 'favt' for r in _c.execute('pragma table_info(%s)' % t)):
            _c.execute('alter table %s add column favt real default 0' % t)
    for m, n in (('A', '默认账户'), ('B', '默认账户')):
        if not _c.execute('select 1 from accounts where mode=?', (m,)).fetchone():
            _c.execute('insert into accounts(mode,name,init,bal,created,peak) values(?,?,10000,10000,?,10000)', (m, n, time.time()))
    return _c


def q(sql, *a):
    with _l:
        return [dict(r) for r in con().execute(sql, a).fetchall()]


def one(sql, *a):
    r = q(sql, *a)
    return r[0] if r else None


def run(sql, *a):
    with _l:
        return con().execute(sql, a).lastrowid


class tx:
    def __enter__(self):
        _l.acquire()
        con().execute('begin')

    def __exit__(self, t, v, b):
        con().execute('rollback' if t else 'commit')
        _l.release()


def J(x):
    return json.dumps(x, ensure_ascii=False, separators=(',', ':'))


def kv(k, d=None):
    r = one('select v from kv where k=?', k)
    return json.loads(r['v']) if r else d


def setkv(k, v):
    run('insert or replace into kv values(?,?)', k, J(v))
