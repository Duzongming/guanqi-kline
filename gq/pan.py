"""盘中回放：某一天从 9:25 到 15:00，一分钟一分钟地走。看盘的榜单、封板炸板、逐笔成交，和按逐笔撮合的委托。
价格、成交都是当天真实的（通达信历史分时、逐笔）。历史上没有存下五档盘口和实时封单，所以排在前面还有多少是估的，见 ahead()。
名单收当天冲到过 +7% 的全部股票，不只收涨停的：不然名单上出现哪只，就等于提前告诉你它会涨停。"""
import json, os, sqlite3, threading, time, zlib
import concurrent.futures as cf
from . import data as D, seal, tdx, tide, wind
from .engine import Reject

UP, MAX = .07, 160 if D.SMALL else 320                   # 太热的日子只留前一天成交额大的这么多只
VER, FROM = 1, 20180101
PATH = os.path.join(os.path.dirname(tide.PATH), 'movers.db')
MK = {'sz': 0, 'sh': 1, 'bj': 2}
st = dict(run=False, p=0.0, err='', wait=0)
_l, _c = threading.RLock(), [None]


def hm(m):
    """走过 m 分钟是几点"""
    x = 565 if not m else 570 + m if m <= 120 else 660 + m
    return '%d:%02d' % (x // 60, x % 60)


# ---------- 每天冲到过 +7% 的有哪些 ----------
def con():
    if _c[0] is None:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        c = _c[0] = sqlite3.connect(PATH, check_same_thread=False, isolation_level=None)
        c.executescript('pragma journal_mode=wal; create table if not exists d(d integer primary key, z blob); create table if not exists meta(k text primary key, v integer);')
    return _c[0]


def meta(k):
    with _l:
        r = con().execute('select v from meta where k=?', (k,)).fetchone()
    return r[0] if r else 0


def find(s, a):
    """一只股票从 a 起冲到过 +7% 的日子 → [(日期, 前一天成交额 万)]"""
    B = s.bars
    return [(B[x].date, round(B[x - 1].amt / 1e4)) for x in range(1, len(B)) if B[x].date >= a and s.ref[x] and B[x].h >= s.ref[x] * (1 + UP)]


def _build(a):
    try:
        ds = tide.market()[0]
        deep, T = not a and ds[0] < 20210810, {}
        ids = [i for i, m in D.universe().items() if m['kind'] == 'A' and m['board'] != '北交所' and not D.is_st(m)]
        for n, i in enumerate(ids):
            st['p'] = n / len(ids)
            try:
                for d, v in find(D.series(i, deep), max(a, FROM)):
                    T.setdefault(d, []).append([i, v])
            except Exception:
                continue
            finally:
                for k in (True, False):
                    D._ser.pop((i, k), None)
                    D._mem.pop((i, k), None)
            if D.EASE:
                time.sleep(.005)
        T = {d: v for d, v in T.items() if d <= ds[-1]}
        with _l:
            k = con()
            k.execute('begin')
            if not a:
                k.execute('delete from d')
            k.executemany('insert or replace into d values(?,?)', [(d, zlib.compress(json.dumps(sorted(v, key=lambda x: -x[1])).encode())) for d, v in T.items()])
            k.executemany('insert or replace into meta values(?,?)', [('ver', VER), ('last', ds[-1])])
            k.execute('commit')
        st['err'] = ''
    except Exception as e:
        st['err'] = str(e)
    finally:
        st['run'] = False


def ready():
    """名单有没有；没有就在后台整理（一两分钟，只有第一次），有新的交易日就接上。"""
    ok = meta('ver') == VER
    if not st['run'] and time.time() > st['wait'] and tide.ready() and not tide.st['run'] and (not ok or meta('last') < tide.market()[0][-1]):
        with _l:
            if not st['run']:
                st.update(run=True, p=0.0, err='', wait=time.time() + 60)
                threading.Thread(target=_build, args=(meta('last') + 1 if ok else 0,), daemon=True).start()
    return ok


def movers(d):
    with _l:
        r = con().execute('select z from d where d=?', (d,)).fetchone()
    return json.loads(zlib.decompress(r[0])) if r else []


# ---------- 一天 ----------
class Day:
    """这天的分时都在后台，按走到第几分钟往外给。"""
    def __init__(y, d, prev):
        y.d, y.prev, y.S, y.T, y.lock = d, prev, {}, {}, threading.RLock()
        y.was = {r['i']: r['n'] for r in tide.day(prev)['L'] if r['n']} if prev else {}
        L = movers(d)
        y.cut = max(0, len(L) - MAX)
        ids = list(dict.fromkeys(list(y.was) + [i for i, _ in L[:MAX]]))
        bad = ids
        for k, n in enumerate((4 if D.EASE else 8, 3, 2)):   # 服务器忙的时候会漏，漏掉的慢一点再补，免得名单上悄悄少几只
            if k and bad:
                time.sleep(k)
            with cf.ThreadPoolExecutor(n) as ex:
                bad = [i for i, r in zip(bad, ex.map(y._try, bad)) if r is False]
        y.miss = len(bad)
        if ids and y.miss > max(2, len(ids) * .1):
            raise Reject('这天的分时没有取到：连不上行情服务器，请检查网络后再试')
        try:
            y.ix = [round(p / D.series('sh000001').ref[D.calendar()[d]] - 1, 5) for p, _ in D.minute('sh000001', d)]
        except Exception:
            y.ix = []
        try:
            y.fd = seal.day(d)                           # 当天最大封单，只在后台估排队用，不给界面
        except Exception:
            y.fd = {}
        y.ev = sorted((m, i, k) for i, s in y.S.items() for m, k in s['ev'])

    def _try(y, i):
        """没取到是 False；停牌、没有分时是 None"""
        try:
            return y.add(i)
        except (OSError, Reject):
            return False
        except Exception:
            return None

    def add(y, i):
        """→ 这只股票当天的 dict；停牌、没有分时是 None。"""
        if i in y.S:
            return y.S[i]
        s = D.series(i)
        x = next((x for x in range(len(s.bars) - 1, 0, -1) if s.bars[x].date <= y.d), 0)
        if not x or s.bars[x].date != y.d or not s.ref[x]:
            return None
        b, l = s.bars[x], s.limit[x]
        for k in range(3):
            try:
                m = [[p / 100, v * 100] for p, v in tdx.minutes(MK[i[:2]], i[2:], y.d)]
                break
            except OSError:
                if k == 2:
                    raise Reject('分时没有取到：连不上行情服务器，请稍等再点一次')
        if len(m) != 240 or min(z[0] for z in m) <= 0:
            return None
        ref = D.rnd(s.ref[x])
        z = y.S[i] = dict(i=i, o=b.o, m=m, ref=ref, u=l[0] if l else 0, dn=l[1] if l else 0, pv=s.bars[x - 1].v, n=y.was.get(i, 0), ev=[])
        u, on, was = z['u'], False, False
        z['t'] = 0 if z['n'] else next((k for k, p in enumerate([b.o] + [q[0] for q in m]) if p >= ref * (1 + UP) - 1e-6), 999)     # 从第几分钟起上榜
        for k, p in enumerate([b.o] + [q[0] for q in m]):
            up = bool(u) and p >= u - 1e-6
            if up != on:
                z['ev'].append((k, '回封' if up and was else '封板' if up else '炸板'))
                on, was = up, True
        a, z['a'] = 0.0, []
        for p, v in m:
            a += p * v
            z['a'].append(a)
        return z

    def px(y, i, m):
        s = y.S[i]
        return s['m'][m - 1][0] if m else s['o']

    def row(y, i, m):
        """[涨跌, 现价, 3 分钟涨速, 2 封着 1 炸了 0 普通 -1 跌停, 第几分钟头一次封, 开过几次, 成交额 亿]"""
        s, p = y.S[i], y.px(i, m)
        E = [e for e in s['ev'] if e[0] <= m]
        q = 2 if s['u'] and p >= s['u'] - 1e-6 else -1 if s['dn'] and p <= s['dn'] + 1e-6 else 1 if E else 0
        return [round(p / s['ref'] - 1, 4), round(p, 2), round(p / y.px(i, max(0, m - 3)) - 1, 4), q, E[0][0] if E else -1, sum(e[1] == '炸板' for e in E), round(s['a'][m - 1] / 1e8, 2) if m else 0]

    def seen(y, m):
        return [i for i, s in y.S.items() if s['t'] <= m]

    def lines(y, m):
        """眼下封着的，按题材分 → [(key, 名字, [id])]"""
        L = [dict(i=i, n=s['n'] + 1, bn=s['n'] + 1, amt=s['a'][m - 1] if m else 0) for i, s in y.S.items() if s['t'] <= m and s['u'] and y.px(i, m) >= s['u'] - 1e-6]
        return [(c, n, [r['i'] for r in v]) for c, n, v in wind.group(L, y.d)]

    def trades(y, i, soft=False):
        """[[(价, 股, 方向)…] × 240]；没有逐笔的用分时顶替。没取到（网络不通）：只是看的先用分时顶替，要撮合的报错，免得按两种数据成交。"""
        with y.lock:
            if i not in y.T:
                out = [[] for _ in range(240)]
                for n in range(1 if soft else 3):
                    try:
                        for k, p, v, a in tdx.trades(MK[i[:2]], i[2:], y.d):
                            out[k].append((p / 100, v * 100, a))
                        break
                    except (OSError, IndexError):
                        out = [[] for _ in range(240)]
                        if soft:
                            return [[(p, v, 2)] if v else [] for p, v in y.S[i]['m']]
                        if n == 2:
                            raise Reject('逐笔成交没有取到：连不上行情服务器，请稍等再点一次')
                if not any(out):
                    out = [[(p, v, 2)] if v else [] for p, v in y.S[i]['m']]
                y.T[i] = out
            return y.T[i]


_day, _busy = {}, {}


def day(d):
    """取好的一天；同一天两处一起要，只取一次。"""
    with _l:
        if d in _day:
            return _day[d]
        k = _busy.setdefault(d, threading.Lock())
    with k:
        if d not in _day:
            ds = tide.market()[0]
            x = ds.index(d)
            y = Day(d, ds[x - 1] if x else 0)
            with _l:
                while len(_day) >= (2 if D.SMALL else 4):
                    _day.pop(next(iter(_day)))
                _day[d] = y
        return _day[d]


def gap(d, i):
    """开盘涨跌；停牌是 None"""
    s = day(d).S.get(i)
    return round(s['o'] / s['ref'] - 1, 4) if s else None


def warm(d):
    """后台先取好，走到那天就不用等。"""
    def f():
        try:
            if ready():
                day(d)
        except Exception:
            pass
    if d not in _day:
        threading.Thread(target=f, daemon=True).start()


def board(y, m, frm, nm, extra=()):
    """看盘的榜单。nm：id → 名字；frm：上次走到第几分钟，中间的封板炸板都列出来。"""
    ind, N = wind.inds()[0], wind.inds()[1]
    ids = y.seen(m)
    R = {i: y.row(i, m) for i in dict.fromkeys(list(extra) + ids) if i in y.S}
    was = [R[i][0] for i in y.was if i in R]
    lian = [R[i][0] for i, n in y.was.items() if n > 1 and i in R]
    av = lambda L: round(sum(L) / len(L), 4) if L else None
    up = [i for i in ids if R[i][3] == 2]
    return dict(m=m, hm=hm(m), ix=y.ix[m - 1] if m and y.ix else None, up=len(up), zha=sum(R[i][3] == 1 for i in ids), dn=sum(R[i][3] == -1 for i in ids), was=av(was), wn=len(was), lian=av(lian), top=max((y.S[i]['n'] + 1 for i in up), default=0),
                cut=y.cut, miss=y.miss, rows=[[nm(i), y.S[i]['n'], N.get(ind.get(i), '')] + r for i, r in R.items()], gn=[[n, [nm(i) for i in v], c] for c, n, v in y.lines(m)],
                ev=[[k, hm(k), nm(i), w, y.S[i]['n']] for k, i, w in y.ev if frm < k <= m and y.S[i]['t'] <= m][-60:])


def look(y, i, m, frm=None):
    """一只股票的分时、竞价、逐笔、前 60 天日线，都只到第 m 分钟。"""
    if i not in y.S and not y.add(i):
        raise Reject('这只股票这天停牌，或者没有分时')
    s, S, T = y.S[i], D.series(i), y.trades(i, True)
    x = next(x for x in range(len(S.bars) - 1, 0, -1) if S.bars[x].date == y.d)
    f = lambda k, v: D.rnd(v * S.factor[k] / S.factor[x])
    try:
        au = [[a[0], a[1], a[2]] for a in D.auction(i, y.d)]
    except Exception:
        au = []
    tk, k = [], m - 1
    while k >= 0 and len(tk) < 40:                       # 从眼前往回凑 40 笔
        tk = [[hm(k + 1 if k != 119 else 120), p, v // 100, a, k] for p, v, a in T[k]] + tk
        k -= 1
    io = [0, 0]
    for q in T[:m]:
        for p, v, a in q:
            if a < 2:
                io[a] += v // 100
    PV = {}
    for q in T[:m]:
        for p, v, a in q:
            PV[p] = PV.get(p, 0) + v // 100
    return dict(ref=s['ref'], u=s['u'], dn=s['dn'], o=s['o'], pv=s['pv'], m=s['m'][:m], au=au, tk=tk[-60 if frm is None else -200:], io=io, pvs=sorted(PV.items(), key=lambda z: -z[1])[:8],
                k=[[S.bars[j].date, f(j, S.bars[j].o), f(j, S.bars[j].h), f(j, S.bars[j].l), f(j, S.bars[j].c), round(S.bars[j].v)] for j in range(max(0, x - 60), x)])


# ---------- 委托和撮合 ----------
def fee(side, amt, d):
    """佣金万 2.5（最低 5 元）、过户费十万分之一；卖出再收印花税（2023-08-28 起千分之 0.5，以前千分之 1）。"""
    return round(max(5.0, amt * .00025) + amt * .00001 + (amt * (.0005 if d >= 20230828 else .001) if side < 0 else 0), 2) if amt else 0.0


def lot(i, q, side, left=0):
    """数量合不合规矩：一手 100 股，科创板 200 股起；零股只能一次卖完。不合规矩抛错。"""
    q = int(q)
    if q <= 0:
        raise Reject('数量要大于 0')
    if side < 0:
        if q % 100 and q != left:
            raise Reject('卖出要是 100 股的整数倍，不足一手的要一次卖完')
    elif i[:5] == 'sh688':
        if q < 200:
            raise Reject('科创板一次最少买 200 股')
    elif q % 100:
        raise Reject('买入要是 100 股的整数倍')
    return q


def full(i, money, p):
    """这些钱按价 p 最多买多少股"""
    q = int(max(0, money - 5) / (p * 1.0003))
    return q // 100 * 100 if i[:5] != 'sh688' or q >= 200 else 0


def ahead(y, o, m):
    """排在前面的大约有多少股。历史上没有留下盘口，只能估：封在涨停的按当天最大封单的一半（封板前后一分钟内就挂上的按 15%），没有封单数据的按前一天成交量的一成；
    跌停排队卖也按一成；其他价位按到眼前为止平均一分钟的成交量。"""
    s, u = y.S[o['i']], o['p']
    if o['side'] > 0 and s['u'] and u >= s['u'] - 1e-6:
        t = next((k for k, w in reversed(s['ev']) if k <= m and w != '炸板'), None)
        z = (y.fd.get(o['i']) or [0])[0]
        v = z / u * .5 if z else s['pv'] * .1
        return v * .3 if t is None or m - t <= 1 else v
    if o['side'] < 0 and s['dn'] and u <= s['dn'] + 1e-6:
        return s['pv'] * .1
    return sum(z[1] for z in s['m'][:m]) / m if m else s['pv'] / 240


def match(o, T):
    """一张委托走过一分钟的逐笔 T → [(价, 股)]，改 o 里的 left、ahead。
    比委托价好的，按那笔真实成交价给（对手方向的加减一分）。正好等于委托价的：那笔是和你同方向主动成交的，说明对面还有货，直接成交；
    那笔是对面主动打过来的，说明大家都在这个价排队，要等前面的先成交。涨停扫板和封死以后排队就是这两种，不用另外写。"""
    out, b = [], o['side'] > 0
    for p, v, a in T:
        if o['left'] <= 0:
            break
        if o.get('stop'):                                # 条件单：跌到这个价就按市价卖
            if p > o['stop'] + 1e-6:
                continue
            o['stop'], o['hit'] = 0, 1
            continue
        d = (o['p'] - p) * (1 if b else -1)
        n = 0
        if d > .001:
            n, p = v, (min(o['p'], p + .01) if b and a == 1 else max(o['p'], p - .01) if not b and a == 0 else p)
        elif d > -.001:
            if a == (0 if b else 1):
                n = v
            else:
                o['ahead'] -= v
                n = min(v, -o['ahead']) if o['ahead'] < 0 else 0
        n = min(o['left'], int(n))
        if b and o['left'] > n:
            n = n // 100 * 100                           # 买进来的都是整手
        if n > 0:
            out.append((round(p, 2), n))
            o['left'] -= n
    return out


def opening(o, s):
    """9:25 集合竞价：开盘价比委托价好或相等就按开盘价成交；开在涨停的买不进、开在跌停的卖不出。"""
    if o.get('stop'):
        return []
    b = o['side'] > 0
    if (s['o'] > o['p'] + 1e-6 or s['u'] and s['o'] >= s['u'] - 1e-6) if b else (s['o'] < o['p'] - 1e-6 or s['dn'] and s['o'] <= s['dn'] + 1e-6):
        return []
    n, o['left'] = o['left'], 0
    return [(s['o'], n)]


# ---------- 只看不买：最强风口里的盘中回放 ----------
def replay(d, m, frm=-1, i=None):
    """某一天走到第 m 分钟的样子"""
    ds = tide.market()[0]
    if d not in ds:
        raise Reject('这天不是交易日，或者还没收盘')
    if not ready():
        return dict(wait=1, p=st['p'], err=st['err'])
    y, m, U = day(d), max(0, min(240, int(m))), D.universe()
    nm = lambda k: U[k]['name'] if k in U else k
    ids = {nm(k): k for k in y.S}
    if i:
        i = i if i in U else ids.get(i)
    o = board(y, m, frm, nm, [i] if i else ())
    if i:
        o['look'] = dict(look(y, i, m, frm), n=nm(i), i=i)
    return o
