"""公式宝库：从表格导进来的大批公式，单独放一个库文件，名单和源码分开取。"""
import os, sqlite3
from .data import HOME

PATH = os.environ.get('GQ_KU') or os.path.join(HOME, 'data', 'gsku.db')


def _q(sql, a=()):
    if not os.path.exists(PATH):
        return []
    c = sqlite3.connect('file:%s?mode=ro' % PATH.replace('\\', '/'), uri=True)
    try:
        return c.execute(sql, a).fetchall()
    finally:
        c.close()


def rows():
    return [list(r) for r in _q('select id,n,main,lv,tag,d,fut,fs,h from ku order by id desc')]


def texts(ids):
    ids = [int(i) for i in ids][:200]
    r = _q('select id,n,main,d,fs,h,t from ku where id in (%s)' % ','.join('?' * len(ids)), ids) if ids else []
    return {str(i): dict(name=n, place='main' if m else 'sub', desc=d, fs=fs, note=h, text=t) for i, n, m, d, fs, h, t in r}
