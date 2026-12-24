"""每天一份市场档案：谁涨停、几板、炸没炸、昨天涨停的今天怎样、各行业涨跌，以及按公开规则算的情绪周期。
短线实战（game.py）按天取用；存在 data/tide.db，从 2018 年算起。不算 ST、北交所、上市 60 天内的；退市的没有行情，也不在里面。"""
import bisect, json, os, sqlite3, threading, time, zlib
from . import data as D

PATH = os.path.join(D.HOME, 'data', 'tide.db')
VER, FROM = 3, 20170101                                  # 头一年只用来做比较，抽题从 2018 年起
R = ('i', 'n', 'p', 'hit', 'yz', 'chg', 'gap', 't', 'amt', 'g10', 'low', 'dy', 'bn', 'ph', 'dd')
DD = -.12                                                # 当天从最高点回落这么多（占昨收）算大幅回撤
# 品种 今天几连板 昨天几连板 碰过涨停 一字 涨跌 开盘涨跌 换手% 成交额(亿) 10天涨幅 比60天最低价高多少 几天 几板 昨天炸板没 当天从最高点回落
M = ('up', 'down', 'zha', 'top', 'ret', 'gap', 'rise', 'fall', 'first', 'lian', 'jin', 'big', 'lret', 'zret', 'dd', 'lad', 'lr')
# 涨停 跌停 炸板 最高几板 昨天涨停的今天平均涨跌 平均高开 上涨家数 下跌家数 首板 连板 晋级率 昨天2板以上今天跌5%以上的只数
# 昨天2板以上的今天平均 昨天炸板的今天平均 大幅回撤只数 [一板 二板 三板 四板 五板以上] 各自的连板率（昨天的 n-1 板今天有多少成了 n 板；昨天没有是 None）
_l, _c, _day, _mk, st = threading.RLock(), [None], {}, [None, None], dict(run=False, p=0.0, err='', wait=0)
CYC = ('冰点', '启动', '发酵', '高潮', '分歧', '退潮')
# 每种周期最多几成仓。按 2018 年以来的结果排：前一天的涨停股，第二天开盘买、收盘看，冰点平均 +0.5%、启动 +0.2%、发酵 -0.2%、退潮 -0.1%、高潮 -0.4%、分歧 -0.6%，
# 2018～2022 和 2023 以后两段的次序一样。冰点涨跌很散，所以没给最高。
CAP = {'冰点': .5, '启动': .8, '发酵': .5, '高潮': .3, '分歧': .2, '退潮': .3}


def con():
    if _c[0] is None:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        c = _c[0] = sqlite3.connect(PATH, check_same_thread=False, isolation_level=None)
        c.executescript('''pragma journal_mode=wal; pragma synchronous=normal; create table if not exists d(d integer primary key, m text, h text, z blob);
create table if not exists meta(k text primary key, v integer);''')
    return _c[0]


def meta(k):
    if _c[0] is None and not os.path.exists(PATH):
        return 0
    with _l:
        r = con().execute('select v from meta where k=?', (k,)).fetchone()
    return r[0] if r else 0


# ---------- 建档 ----------
def rows(s, a):
    """一只股票 → 每天 (日期, 涨跌, 跌停没, 要不要记的那行)"""
    from .wave import boards
    B, L, F = s.bars, len(s.bars), [0]
    x0 = bisect.bisect_left([b.date for b in B], a)
    k, ph = 0, 0
    for x in range(1, L):
        b, r, l = B[x], s.ref[x], s.limit[x]
        p, up = k, D.is_up(s, x)
        k = k + 1 if up else 0
        F.append(int(up))
        hit = bool(l) and b.h >= l[0] - 1e-6
        z, ph = ph, int(hit and not up)
        if x < x0 or not r:
            continue
        c, dd = b.c / r - 1, (b.c - b.h) / r
        row = None
        if hit or p or z or dd <= DD:
            f = lambda y: B[y].c * s.factor[y]
            lo = min(B[y].l * s.factor[y] for y in range(max(0, x - 59), x + 1))
            row = [s.meta['id'], k, p, int(hit), int(hit and b.l >= b.h - 1e-6), round(c, 4), round(b.o / r - 1, 4), round(b.v / s.shares[x] * 100, 1) if s.shares[x] else 0,
                   round(b.amt / 1e8, 2), round(f(x) / f(max(0, x - 10)) - 1, 3), round(f(x) / lo - 1, 3), *(boards(F, x)[:2] if up else (0, 0)), z, round(dd, 4)]
        yield x, b.date, c, D.is_down(s, x), row


def scan(ids, load, a, tick=lambda x: None):
    """→ {日期: (市场 M, {行业: [涨停, 最高板, 平均涨跌, 只数]}, [涨停、炸板和昨天涨停的 R])}"""
    from . import pick
    ind = {i: c for c, (_, L) in D.industries().items() for i in L}
    T = {}
    for n, i in enumerate(ids):
        tick(n / len(ids))
        try:
            s = load(i)
        except Exception:
            continue
        new = len(s.bars) and pick.listed(s)
        c = ind.get(i)
        for x, d, g, dn, r in rows(s, a):
            if new and x < 60:
                continue
            t = T.get(d)
            if not t:
                t = T[d] = ([0, 0, 0], {}, [])
            t[0][0] += g > 0
            t[0][1] += g < 0
            t[0][2] += dn
            if c:
                h = t[1].setdefault(c, [0, 0, 0.0, 0])
                h[2] += g
                h[3] += 1
                if r and r[1]:
                    h[0] += 1
                    h[1] = max(h[1], r[1])
            if r:
                t[2].append(r)
        for k in (True, False):
            D._ser.pop((i, k), None)
            D._mem.pop((i, k), None)
        if D.EASE:
            time.sleep(.005)
    return {d: (sums(*t[0], t[2]), {c: [h[0], h[1], round(h[2] / h[3], 4), h[3]] for c, h in t[1].items()}, t[2]) for d, t in T.items()}


def sums(rise, fall, down, L):
    up, pre = [r for r in L if r[1]], [r for r in L if r[2]]
    av = lambda k: round(sum(r[k] for r in pre) / len(pre), 4) if pre else 0
    mean = lambda q: round(sum(r[5] for r in q) / len(q), 4) if q else None
    cut = lambda v: min(v, 5)
    lad = [sum(cut(r[1]) == n for r in up) for n in range(1, 6)]
    was = [sum(r[2] == n for r in pre) if n < 4 else sum(r[2] >= 4 for r in pre) for n in range(1, 5)]
    lr = [None] + [round(lad[n] / was[n - 1], 3) if was[n - 1] else None for n in range(1, 5)]
    return [len(up), down, sum(r[3] and not r[1] for r in L), max((r[1] for r in up), default=0), av(5), av(6), rise, fall, sum(r[1] == 1 for r in up), sum(r[1] > 1 for r in up),
            round(sum(r[1] > 0 for r in pre) / len(pre), 3) if pre else 0, sum(r[2] > 1 and r[5] <= -.05 for r in pre),
            mean([r for r in pre if r[2] > 1]), mean([r for r in L if r[13]]), sum(r[14] <= DD for r in L), lad, lr]


def _build():
    from . import wave
    try:
        deep = bool((wave.table() or {}).get('deep')) or all(os.path.exists(D._cpath('old_' + i)) for i in ('sh600000', 'sz000001', 'sh600036'))
        ids = [i for i, m in D.universe().items() if m['kind'] == 'A' and m['board'] != '北交所' and not D.is_st(m)]
        T = scan(ids, lambda i: D.series(i, deep), FROM if deep else 20211101, lambda x: st.update(p=x))
        if len(T) < 300:
            raise ValueError('本机日线太短，先补行情')
        with _l:
            k = con()
            k.execute('begin')
            k.execute('delete from d')
            put(k, T)
            k.executemany('insert or replace into meta values(?,?)', [('ver', VER), ('last', max(T)), ('t', int(time.time()))])
            k.execute('commit')
            _day.clear()
            _mk[:] = [None, None]
        st['err'] = ''
    except Exception as e:
        st['err'] = str(e)
    finally:
        st['run'] = False


def _grow():
    """接上新的交易日，不重算以前的。"""
    try:
        a, now = meta('last'), time.localtime()
        T = scan([i for i, m in D.universe().items() if m['kind'] == 'A' and m['board'] != '北交所' and not D.is_st(m)], lambda i: D.series(i, False), a + 1, lambda x: st.update(p=x))
        if now.tm_hour * 60 + now.tm_min < 905:          # 没收盘，今天的不算
            T.pop(int(time.strftime('%Y%m%d')), None)
        with _l:
            k = con()
            k.execute('begin')
            put(k, T)
            if T:
                k.execute('insert or replace into meta values(?,?)', ('last', max(T)))
            k.execute('commit')
            _mk[:] = [None, None]
        st['err'] = ''
    except Exception as e:
        st['err'] = str(e)
    finally:
        st['run'] = False


def put(k, T):
    k.executemany('insert or replace into d values(?,?,?,?)', [(d, json.dumps(m), json.dumps(h), zlib.compress(json.dumps(L, separators=(',', ':')).encode())) for d, (m, h, L) in T.items()])


def newest():
    """本机日线到哪天了（已收盘的）。"""
    c, now = D.calendar(), time.localtime()
    t = int(time.strftime('%Y%m%d'))
    return next((d for d in reversed(c) if d < t or d == t and now.tm_hour * 60 + now.tm_min >= 905), 0)


def ready():
    """档案能不能用；没有就在后台建（两三分钟，只有第一次），一个月重建一次；有新的交易日就接上。"""
    ok = meta('ver') == VER
    full = not ok or time.time() - meta('t') > 30 * 86400
    if not st['run'] and time.time() > st['wait'] and (full or newest() > meta('last')):
        with _l:
            if not st['run']:
                st.update(run=True, p=0.0, err='', wait=time.time() + 300)       # 没接上的，过 5 分钟再试
                threading.Thread(target=_build if full else _grow, daemon=True).start()
    return ok


# ---------- 取用 ----------
def day(d):
    """{m 市场, h 行业, L 个股}"""
    with _l:
        if d not in _day:
            r = con().execute('select m,h,z from d where d=?', (d,)).fetchone()
            if len(_day) > 60:
                _day.pop(next(iter(_day)))
            _day[d] = r and dict(m=dict(zip(M, json.loads(r[0]))), h=json.loads(r[1]), L=[dict(zip(R, x)) for x in json.loads(zlib.decompress(r[2]))])
        return _day[d]


def market():
    """(日期们, [市场])，从早到晚。"""
    with _l:
        if not _mk[0]:
            r = con().execute('select d,m from d order by d').fetchall()
            _mk[:] = [[x[0] for x in r], [dict(zip(M, json.loads(x[1]))) for x in r]]
        return _mk[0], _mk[1]


def _in(v, W):
    """v 在 W 里排在百分之几"""
    W = [w for w in W if w is not None]
    return (sum(w < v for w in W) + .5 * sum(w == v for w in W)) / len(W) * 100 if v is not None and len(W) >= 60 else None


def broke(m):
    return round(m['zha'] / (m['up'] + m['zha']), 4) if m['up'] + m['zha'] else None


def strong(k, X):
    """连板强度 0～100：昨天涨停的今天表现、昨天连板的今天表现、晋级率，各自在之前 250 天里排在百分之几，取平均。"""
    W = X[max(0, k - 250):k]
    q = [v for v in (_in(X[k][n], [w[n] for w in W]) for n in ('ret', 'lret', 'jin')) if v is not None]
    return round(sum(q) / len(q)) if q else None


def mood(k, n=56):
    """涨停表现、连板强度。高中低是和之前 250 天比：前三成算高，后三成算低。"""
    X = market()[1]
    W, t = X[max(0, k - 250):k], X[k]
    lv = lambda f: (lambda v: '' if v is None else '高' if v >= 70 else '低' if v <= 30 else '中')(_in(f(t), [f(w) for w in W]))
    return dict(now=t, was=X[k - 1] if k else None, broke=broke(t), lv=dict(broke=lv(broke), ret=lv(lambda m: m['ret']), lret=lv(lambda m: m['lret']), zret=lv(lambda m: m['zret'])),
                lr=[None] + [lv(lambda m, j=j: m['lr'][j]) for j in range(1, 5)], st=[strong(j, X) for j in range(max(0, k - n + 1), k + 1)], dd=[X[j]['dd'] for j in range(max(0, k - n + 1), k + 1)])


def heat(k, X=None):
    """第 k 天的情绪温度 0～1：涨停数、最高板、昨日涨停股表现、晋级率、跌停数（倒着算），各自在之前 250 天里排第几，取平均。只用到当天为止。"""
    X = X or market()[1]
    W, t = X[max(0, k - 250):k], X[k]
    if len(W) < 100:
        return None
    f = lambda n: sum((w[n] < t[n]) + .5 * (w[n] == t[n]) for w in W) / len(W)
    return (f('up') + f('top') + f('ret') + f('jin') + 1 - f('down')) / 5


def cycle(k, X=None, H=None):
    """第 k 天的情绪周期 → (名字, 说得通的几种, 温度, 比 3 天前高多少)。温度取 3 天平均，不然一天一变。
    规则是公开的约定，不是标准答案；挨着分界线的两种都算对。"""
    g = [H[j] if H else heat(j, X) for j in range(k - 5, k + 1)]
    if None in g:
        return None
    h = sum(g[3:]) / 3
    up = h - sum(g[:3]) / 3

    def name(h, up):
        if h <= .33:
            return '冰点'
        if h >= .7 and up > -.04:
            return '高潮'
        if up >= 0:
            return '启动' if h < .5 else '发酵'
        return '退潮' if h < .5 else '分歧'
    ok = {name(h + a, up + b) for a in (-.04, 0, .04) for b in (-.04, 0, .04)}
    return name(h, up), sorted(ok, key=CYC.index), round(h, 3), round(up, 3)


_ft = [None]


def facts():
    """每种周期的下一天实际怎样 → {周期: [天数, 涨停股第二天平均高开, 平均涨跌, 连板率, 能买到的开盘买到收盘, 这样赚钱的天数占比, 触板封住的比例]}，2018 年起。"""
    if _ft[0] is None or _ft[0][0] != meta('t'):
        ds, X = market()
        H = [heat(k, X) for k in range(len(X))]
        with _l:
            Z = dict(con().execute('select d,z from d where d>=20180101').fetchall())
        R = {}
        for k in range(bisect.bisect_left(ds, 20180101), len(X) - 1):
            c = cycle(k, X, H) if k > 5 else None
            if c:
                q = [(1 + r[5]) / (1 + r[6]) - 1 for r in json.loads(zlib.decompress(Z[ds[k + 1]])) if r[2] and not r[4] and r[6] < .095]
                if q:
                    R.setdefault(c[0], []).append((X[k + 1]['gap'], X[k + 1]['ret'], X[k + 1]['jin'], sum(q) / len(q), sum(q) > 0, X[k]['up'], X[k]['zha']))
        _ft[0] = meta('t'), {c: [len(L)] + [round(sum(x[j] for x in L) / len(L), 4) for j in range(5)] + [round(sum(x[5] for x in L) / max(1, sum(x[5] + x[6] for x in L)), 3)] for c, L in R.items()}
    return _ft[0][1]
