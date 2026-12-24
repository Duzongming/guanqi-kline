"""盘中行情和数据新旧：个股页接上当天没走完的那根日线和分时；告诉界面每样数据到哪天了，有新的好自动刷新。
只给看行情的页面用，训练里不用：训练的都是走完的日子。"""
import datetime as dt, os, struct, threading, time
from . import auc, data as D, lhb, tdx, tide, upd

_q, _l = {}, threading.Lock()                            # {品种: (取的时间, 报价)}


def quote(i, age=2.5):
    """现在的报价 → dict(d 日期, t 'HHMMSS', o h l c, v 量(股), amt, pre 昨收, tor 换手%)；没有是 None。几个页面一起问只取一次。"""
    c = _q.get(i)
    if c and time.time() - c[0] < age:
        return c[1]
    with _l:
        c = _q.get(i)
        if c and time.time() - c[0] < age:
            return c[1]
        r = None
        try:
            r = parse(upd._qt([i]).get(i) or [], D.universe()[i]['kind'])
        except (D.DataError, OSError, ValueError, IndexError):
            pass
        while len(_q) > 50:
            _q.pop(next(iter(_q)))
        _q[i] = time.time(), r
    return r


def parse(v, kind):
    if len(v) < 40 or len(v[30]) < 14:
        return None
    vol, amt = [float(z) for z in v[35].split('/')[1:3]]
    o, h, l, c = [float(v[z]) for z in (5, 33, 34, 3)]
    if not (o > 0 and vol > 0 and min(h, l, c) > 0):     # 停牌，或者还没开盘
        return None
    if kind == 'I' or amt / vol > c * 10:                # 多数按手给，科创板等按股给
        vol *= 100
    return dict(d=int(v[30][:8]), t=v[30][8:14], o=o, h=h, l=l, c=c, v=int(vol), amt=amt, pre=float(v[4]), tor=float(v[38] or 0))


def _ok(i):
    return D.universe().get(i, {}).get('kind') in ('A', 'E', 'I')


def series(i):
    """日线后面接上当天的；不用接是 None。"""
    if not _ok(i):
        return None
    n = auc.bj()
    s = D.series(i)
    if not s.bars or auc._num(n) <= s.bars[-1].date or n.weekday() > 4 or auc._sec(n) < auc.OPEN:
        return None
    q = quote(i)
    if not q or q['d'] != auc._num(n):
        return None
    return join(s, q)


def join(s, q):
    r = D.build(s.meta, s.bars + [D.Bar(q['d'], q['o'], q['h'], q['l'], q['c'], q['v'], q['amt'])])
    if q['pre'] > 0 and abs(r.ref[-1] - q['pre']) > .0051:       # 今天除权，本机的除权资料还没有：按报价的昨收算
        r.factor[-1] *= r.ref[-1] / q['pre']
        r.ref[-1] = q['pre']
        p = D.limit_pct(s.meta, q['d'], len(s.bars), False)
        if p:
            n = 3 if s.meta['kind'] == 'E' else 2
            r.limit[-1] = (D.rnd(q['pre'] * (1 + p), n), D.rnd(q['pre'] * (1 - p), n))
    return r


def on(n=None):
    """现在是不是开着盘（含中午），界面隔几秒问一次。"""
    n = n or auc.bj()
    return n.weekday() < 5 and auc.OPEN <= auc._sec(n) < 15 * 3600 + 90


def tag(i, last):
    """个股页上的那行小字：d 最后一根是哪天，cur 是不是当天没走完的。"""
    if not _ok(i):
        return None
    q = _q.get(i)
    q = q and q[1]
    cur = bool(q and q['d'] == last and last > _ends(i))
    return dict(on=on(), cur=cur, t=q['t'] if cur else '')


def _ends(i):
    b = D.daily(i, False)
    return b[-1].date if b else 0


def now(i, m=False):
    """盘中刷新用：报价，要的话带上分时。"""
    q = quote(i) if _ok(i) else None
    if not q or q['d'] != auc._num(auc.bj()):
        return dict(q=None, on=on())
    return dict(q=q, on=on(), m=_mins(i, q) if m else None)


def _mins(i, q):
    """当天走到现在的分时 [[价, 量]]。"""
    if q['t'] < '093000':
        return []
    try:
        r = tdx.minutes_now({'sz': 0, 'sh': 1, 'bj': 2}[i[:2]], i[2:])
    except (OSError, struct.error):
        return None
    dv = 1000.0 if D.universe()[i]['kind'] == 'E' else 100.0
    r = [[a / dv, v * 100] for a, v in r]
    return r if r and min(x[0] for x in r) > 0 and abs(r[-1][0] / q['c'] - 1) < .03 else []      # 和报价对不上，是昨天的


def mins(i, d, au=None):
    """个股页要当天的分时；不是当天、或者日线已经有了，是 None，走平常的。"""
    if not _ok(i) or d != auc._num(auc.bj()) or d <= _ends(i):
        return None
    s = series(i)
    if not s or s.bars[-1].date != d:
        return None
    a = None
    if au:
        try:
            a = D.auction(i, d)
        except Exception:
            pass
    return dict(m=_mins(i, quote(i, 60)) or [], tt=None, n=240, au=a, pre=s.ref[-1], open=s.bars[-1].o, l=s.limit[-1], cur=1)


def pulse(act=None):
    """每样数据到哪天、该到哪天、正不正在取。k 一变，就是有新的了。"""
    if act == 'go':
        auc._day[0] = auc.st['t'] = 0
        auc._chk[0] = 0
        lhb._at[0] = 0
        if upd.ends() < upd._today():
            upd.go('start')
        auc.go()
        lhb.tick()
    n = auc.bj()
    a, u, t = (auc.dates() or [0])[0], upd.ends(), tide.meta('last') if tide.meta('ver') == tide.VER else 0
    z = lhb.whole() if os.path.exists(lhb.PATH) else 0
    L = [dict(k='day', n='日线行情', d=u, want=u < upd._today() and n.weekday() < 5, run=upd._st['run'], p=upd._st['p'], err=upd._st['err'], say='交易日 15:02 起'),
         dict(k='auc', n='集合竞价', d=a, want=bool(auc.want(n)), run=auc.st['run'], p=auc.st['p'], err=auc.st['err'], say='交易日 9:25 起，先出价和量，再补逐笔'),
         dict(k='tide', n='涨停档案', d=t, want=bool(t and t < u), run=tide.st['run'], p=tide.st['p'], err=tide.st['err'], say='日线更新完接着算')]
    if z:
        L.append(dict(k='lhb', n='龙虎榜', d=z, want=z < lhb.out(), run=False, p=0, err='', say='交易日 18:30 起'))
    v = auc.index(a) if a else None
    return dict(k=[u, a, round(v['t']) if v else 0, t, z], L=L, on=on(n), today=auc._num(n))
