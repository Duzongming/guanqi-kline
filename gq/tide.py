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
        from . import upd
        a, t = meta('last'), upd._today()
        T = scan([i for i, m in D.universe().items() if m['kind'] == 'A' and m['board'] != '北交所' and not D.is_st(m)], lambda i: D.series(i, False), a + 1, lambda x: st.update(p=x))
        T = {d: v for d, v in T.items() if d <= t}       # 没收盘，今天的不算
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
    from . import upd
    t = upd._today()
    return next((d for d in reversed(D.calendar()) if d <= t), 0)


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


def why(k):
    """第 k 天周期的依据 → {near 靠近分界线、也说得通的, h 3 天平均温度, was 前 3 天平均, L [[指标, 当天的值, 比之前 250 天里百分之几的日子高]]}"""
    X = market()[1]
    c, W, t = cycle(k, X), X[max(0, k - 250):k], X[k]
    if not c:
        return None
    f = lambda n: round(sum((w[n] < t[n]) + .5 * (w[n] == t[n]) for w in W) / len(W), 3)
    return dict(near=[n for n in c[1] if n != c[0]], h=c[2], was=round(c[2] - c[3], 3), now=round(heat(k, X), 3), L=[[n, t[n], f(n)] for n in ('up', 'top', 'ret', 'jin', 'down')])


_ft, _fl, _ix = [None], threading.Lock(), {}


def turn(t):
    """换手分档"""
    return sum(t >= x for x in (3, 8, 15, 25))


def gate(g):
    """开盘涨跌分档"""
    return sum(g >= x - 1e-9 for x in (-.03, 0, .03, .06))


TURN, GATE = ('3% 以下', '3%～8%', '8%～15%', '15%～25%', '25% 以上'), ('低开 3% 以上', '低开不到 3%', '高开不到 3%', '高开 3%～6%', '高开 6% 以上')


STATS = os.path.join(D.ROOT, 'web', 'stats.json')        # 只有汇总的平均数，没有个股行情；python -X utf8 -m gq.tide 重新生成


def export():
    """用本机 2018 年以来的完整档案算一遍，写进程序里给历史不全的设备用。"""
    if market()[0][0] > FROM + 10000:
        raise SystemExit('本机历史不全，不能生成')
    F = _facts()
    with open(STATS, 'w', encoding='utf-8', newline='\n') as f:
        json.dump([F[1], *[list(x.items()) for x in F[2:5]], *F[5:]], f, ensure_ascii=False, separators=(',', ':'))
    return os.path.getsize(STATS)


def _facts():
    """把 2018 年以来每天的涨停股和它第二天对上，一次算出三张表。"""
    with _fl:
        if _ft[0] is None or _ft[0][0] != (meta('t'), meta('last')):
            key = meta('t'), meta('last')
            c = D.cget('facts4')
            ds, X = market()
            if ds and ds[0] > FROM + 10000:              # 本机日线不到 2018 年（手机只有近几年）：用全部历史算好、随程序带的，不拿几年的样本冒充
                try:
                    with open(STATS, encoding='utf-8') as f:
                        c = [key] + json.load(f)
                except (OSError, ValueError):
                    pass
            if c and tuple(c[0]) == key:                 # 上次算好存着的
                _ft[0] = key, c[1], *({tuple(k): v for k, v in L} for L in c[2:5]), *c[5:]
                return _ft[0]
            H = [heat(k, X) for k in range(len(X))]
            with _l:
                Z = dict(con().execute('select d,z from d where d>=20180101').fetchall())
            R, A, B, was, days, W, old, brk, V, tp = {}, {}, {}, None, [], [], [], set(), [], {}
            for k in range(bisect.bisect_left(ds, 20180101), len(X)):
                L = json.loads(zlib.decompress(Z[ds[k]]))
                if was:
                    c, q = cycle(k - 1, X, H) if k > 6 else None, []
                    for r in L:
                        y = was.get(r[0])
                        if not y:
                            continue
                        b = (1 + r[5]) / (1 + r[6]) - 1 if not r[4] and r[6] < .095 else None      # 能买到的，开盘买、收盘看
                        n, v = min(y[1], 4), (r[6], r[1] > 0, b)
                        A.setdefault((n, 'yz' if y[4] else turn(y[7])), []).append(v)
                        if b is not None:
                            q.append(b)
                            B.setdefault((n, gate(r[6])), []).append(v)
                    if c and q:
                        m = X[k]
                        days.append((k - 1, sum(q) / len(q)))
                        R.setdefault(c[0], []).append((m['gap'], m['ret'], m['jin'], sum(q) / len(q), sum(q) > 0, X[k - 1]['up'], X[k - 1]['zha']))
                if k - 2 >= bisect.bisect_left(ds, 20180101):
                    W.append((k - 2, _touch(brk, old, L)))
                    V.append((k - 1, W[-1][1], _after(old, L)))
                tp[k] = topped(L)
                brk, old = {r[0] for r in old if r[2] >= 2 and not r[1]}, L       # 上一天断板的，对上今天买的
                was = {r[0]: r for r in L if r[1]}
            mean = lambda L, j: round(sum(x[j] for x in L) / len(L), 4)

            def cut(L):
                b = [x[2] for x in L if x[2] is not None]
                return [len(L), mean(L, 0), mean(L, 1), round(sum(b) / len(b), 4) if b else None, round(sum(x > 0 for x in b) / len(b), 3) if b else None]

            def three(L):
                g = sorted(x[0] for x in L)
                lo, hi = g[len(g) // 4], min(g[len(g) * 3 // 4], .0949)      # 接近涨停开的都算超预期
                P = [[], [], []]
                for x in L:
                    P[0 if x[0] < lo else 2 if x[0] > hi else 1].append(x)
                return dict(lo=lo, hi=hi, T=[[c[0], c[2], c[3], c[4]] if len(p) >= 20 else None for p in P for c in [cut(p) if p else None]])
            _ft[0] = key, {c: [len(L)] + [mean(L, j) for j in range(5)] + [round(sum(x[5] for x in L) / max(1, sum(x[5] + x[6] for x in L)), 3)] for c, L in R.items()}, {k: cut(L) for k, L in A.items()}, {k: cut(L) for k, L in B.items()}, {k: three(L) for k, L in A.items() if len(L) >= 100}, _signs(days, X, H), _ways(W, ds, X, H), _tops(V, tp, ds, X, H)
            D.cput('facts4', [key, _ft[0][1], *[list(x.items()) for x in _ft[0][2:5]], *_ft[0][5:]])
        return _ft[0]


# ---------- 第二天的提示 ----------
# 收盘后能看到的盘面情况，哪些历史上能分出第二天好坏。2018～2022 和 2023 以后两段方向都一样、差别都够大的才留下；
# 「跌停多」「最高板断」这类常听说的，单看分不出好坏，或者和留下的重复，没放进来
SIGN = (('ice', 1), ('few', 1), ('drop', 1), ('panic', 1), ('start', 1), ('jlow', 1), ('split', -1), ('peak', -1), ('jhigh', -1), ('many', -1), ('dear', -1))
GRADE = ('好做', '一般', '谨慎', '风险大')


def _low(k, X, f):
    """第 k 天的 f 比之前 250 天里百分之几的日子高"""
    v, W = f(X[k]), [w for w in map(f, X[max(0, k - 250):k]) if w is not None]
    return sum(w < v for w in W) / len(W) if v is not None and len(W) >= 60 else .5


def signs(k, X=None, H=None):
    """第 k 天收盘后成立的情况 → [名字]"""
    X = X or market()[1]
    if k < 7 or not cycle(k, X, H) or not cycle(k - 1, X, H):
        return []
    c, z, m, w = cycle(k, X, H)[0], cycle(k - 1, X, H)[0], X[k], X[k - 1]
    up, jin, gap = (_low(k, X, lambda t, n=n: t[n]) for n in ('up', 'jin', 'gap'))
    T = dict(ice=c == '冰点', few=up < .15, drop=m['up'] <= .7 * w['up'], panic=m['down'] >= .5 * m['up'], start=c == '启动' and z != '启动', jlow=jin < .15,
             split=c == '分歧', peak=c == '高潮', jhigh=jin >= .85, many=.65 <= up < .85, dear=gap >= .85)
    return [n for n, _ in SIGN if T[n]]


def grade(L):
    """有利的减去不利的：多 2 个以上好做，差不多一般，不利的多就谨慎。"""
    s = sum(dict(SIGN)[n] for n in L)
    return 3 if s <= -3 else 2 if s < 0 or {'split', 'peak'} & set(L) else 0 if s >= 2 else 1


def _signs(days, X, H):
    """每种情况、每一档的第二天实际怎样 → {名字或第几档: [天数, 涨停股开盘买到收盘平均, 赚钱的天数占比, 亏 2% 以上的占比, 赚 2% 以上的占比]}"""
    P = {}
    for k, q in days:
        L = signs(k, X, H)
        for n in L + [str(grade(L)), 'all']:
            P.setdefault(n, []).append(q)
    return {n: [len(L), round(sum(L) / len(L), 4), *(round(sum(f(x) for x in L) / len(L), 3) for f in (lambda x: x > 0, lambda x: x < -.02, lambda x: x > .02))] for n, L in P.items()}


WAY = ('首板', '一进二', '连板接力', '断板反包')


def _touch(brk, L, N):
    """四种打法某一天的结果：碰到涨停价就买（一字的买不进，不算），第二天开盘卖；没封住的也算在内。
    brk 前一天断板的（断之前至少 2 板），L 买入那天，N 卖出那天 → [[平均, 只数, 封住几只]]，没有的是 None"""
    nx, Q = {r[0]: r[6] for r in N}, [[], [], [], []]
    for r in L:
        if r[3] and not r[4] and r[0] in nx:
            Q[3 if r[0] in brk else min(r[2], 2)].append(((1 + r[5]) * (1 + nx[r[0]]) / (1 + r[5] - r[14]) - 1, r[1] > 0))      # 当天最高价就是涨停价
    return [[sum(x[0] for x in q) / len(q), len(q), sum(x[1] for x in q)] if q else None for q in Q]


def _ways(W, ds, X, H):
    """每一档盘面下四种打法怎样 → {第几档: [[天数, 只数, 每天平均的平均, 赚钱天数占比, 封住率, 和这种打法平常比：1 好 / 0 差不多 / -1 差 / None 天数太少]]}
    好和差要 2022 年以前、2023 年以后两段都成立，差得都超过 0.3 个点才算。"""
    P = {}
    for k, q in W:
        if cycle(k, X, H):
            P.setdefault('all', []).append((k, q))
            P.setdefault(str(grade(signs(k, X, H))), []).append((k, q))
    cut = lambda g, j, a, b: [q[j] for k, q in P.get(g, []) if q[j] and a <= ds[k] < b]
    av = lambda L: sum(x[0] for x in L) / len(L)
    out = {}
    for g in P:
        out[g] = []
        for j in range(4):
            L, t = cut(g, j, 0, 99999999), None
            S = [(cut(g, j, *p), cut('all', j, *p)) for p in ((0, 20230101), (20230101, 99999999))]
            if all(len(a) >= 30 for a, _ in S):
                v = [av(a) - av(b) for a, b in S]
                t = 1 if min(v) >= .003 else -1 if max(v) <= -.003 else 0
            n = sum(x[1] for x in L)
            out[g].append([len(L), n, round(av(L), 4), round(sum(x[0] > 0 for x in L) / len(L), 3), round(sum(x[2] for x in L) / n, 3), t] if L else None)
    return out


def topped(L):
    """昨天的最高板今天怎样 → (几板, 断没断)；同是最高的有一只续上就不算断。行是档案里的原样"""
    t = max((r[2] for r in L), default=0)
    return t, bool(t) and not any(r[1] for r in L if r[2] == t)


def _after(L, N):
    """某天封住的首板、一进二（一字的不算），第二天 → [[平均高开, 又涨停的占比]]，没有的是 None"""
    nx = {r[0]: r for r in N}
    Q = [[nx[r[0]] for r in L if r[1] == n and not r[4] and r[0] in nx] for n in (1, 2)]
    return [[sum(r[6] for r in q) / len(q), sum(r[1] > 0 for r in q) / len(q)] if q else None for q in Q]


TOP = 4                                                  # 到了 4 板的最高标，断了才算数


def _tops(V, tp, ds, X, H):
    """最高标断板以后做首板、一进二怎样 → {day: 断板当天, hold: 最高标没断的当天, 周期: {b: 前一天断的, n: 前一天没断的, t: [[触板买的结果, 溢价和连板率] 各自是不是两段都更好]}}
    每格 [首板, 一进二] 各 [天数, 触板买第二天开盘卖, 封住的第二天高开, 又涨停占比]"""
    def st(B, j):
        a, c = [q[j][0] for _, q, _ in B if q[j]], [z[j] for *_, z in B if z[j]]
        return [len(a), *(round(sum(v) / len(v), 4) for v in (a, [x[0] for x in c], [x[1] for x in c]))] if a and c else None
    br = lambda b: b in tp and tp[b][1] and tp[b][0] >= TOP
    two = lambda B: [[x for x in B if x[0] in tp and ds[x[0]] < 20230101], [x for x in B if ds[x[0]] >= 20230101]]
    out = dict(day=[st([x for x in V if br(x[0])], j) for j in (0, 1)], hold=[st([x for x in V if tp.get(x[0], (0,))[0] >= TOP and not br(x[0])], j) for j in (0, 1)])
    for c in CYC:
        S = [x for x in V if x[0] - 1 in tp and (cycle(x[0] - 1, X, H) or [''])[0] == c]
        b, n = [x for x in S if br(x[0] - 1)], [x for x in S if not br(x[0] - 1)]
        t = []
        for j in (0, 1):
            P = [(st(x, j), st(y, j)) for x, y in zip(two(b), two(n))]
            ok = all(x and y and min(x[0], y[0]) >= 30 for x, y in P)
            t.append([ok and all(x[1] - y[1] >= .003 for x, y in P), ok and all(x[2] - y[2] >= .003 and x[3] - y[3] >= .02 for x, y in P)])
        out[c] = dict(b=[st(b, j) for j in (0, 1)], n=[st(n, j) for j in (0, 1)], t=t)
    return out


def tips(k):
    """第 k 天收盘后，对第二天的提示：{g 第几档, f 这一档的历史, L [[有利 1/不利 -1, 说明, 历史]], all 所有日子, high 高开 6% 以上追进去的历史, cap 仓位上限}。只用到当天为止。"""
    X, F = market()[1], _facts()
    S, m, w, L, c = F[5], X[k], X[k - 1], signs(k), cycle(k)
    if not c:
        return None
    pc = lambda v: '没有' if v is None else '%.0f%%' % (v * 100)
    say = dict(ice='情绪在冰点，没什么人接力', few='涨停只有 %d 只，近一年里算很少的' % m['up'], drop='涨停从 %d 只减到 %d 只，一天少了三成以上' % (w['up'], m['up']),
               panic='跌停 %d 只，到了涨停数的一半，恐慌放出来了' % m['down'], start='情绪刚从低处转成启动', jlow='晋级率只有 %s，近一年里算很低的' % pc(m['jin']),
               split='情绪在分歧，热度掉头往下', peak='情绪在高潮，已经很热', jhigh='晋级率 %s，近一年里算很高的，接力的人太挤' % pc(m['jin']), many='涨停 %d 只，近一年里偏多' % m['up'],
               dear='昨天涨停的今天平均高开 %.1f%%，近一年里算很高的，开盘就很贵' % (m['gap'] * 100))
    g = grade(L)
    return dict(g=g, say=GRADE[g], c=c[0], f=S.get(str(g)), L=[[dict(SIGN)[n], say[n], S.get(n)] for n in L], all=S['all'], high=F[3].get((1, 4)), ways=_way(k, g, F[6]), top=_top(k, c[0], F[7]), cap=CAP[c[0]])


def _top(k, c, S):
    """第 k 天最高标的情况 {n 昨天最高几板, now 今天最高几板, br 断没断, s 历史}；最高标不到 4 板的是 None"""
    L, m = day(market()[0][k])['L'], market()[1][k]['top']
    n, br = topped([[r['i'], r['n'], r['p']] for r in L])
    if br and n >= TOP:
        return dict(n=n, now=m, br=True, s=S[c], day=S['day'], hold=S['hold'])
    return dict(n=n, now=m, br=False, day=S['day'], hold=S['hold']) if m >= TOP else None


RULE, _sc = 20261224, [None, None]                       # 从这天的提示起，结果是定规则时还没发生的


def score(n=250):
    """提示卡最近 n 天说得准不准 → 从新到旧 [{d 哪天的提示, g 第几档, q 第二天涨停股开盘买到收盘的平均, w 四种打法触板买再过一天开盘卖, up 说亏得少的, no 说避开的}]。
    提示只用到 d 那天；q、w 是后来的真实结果，还没有的是 None。"""
    ds, X = market()
    key = meta('t'), meta('last'), n
    if _sc[0] == key:
        return _sc[1]
    F, a = _facts(), max(8, len(X) - n - 1)
    H = [None] * len(X)
    for k in range(max(0, a - 8), len(X)):
        H[k] = heat(k, X)
    with _l:
        Z = {d: json.loads(zlib.decompress(z)) for d, z in con().execute('select d,z from d where d>=?', (ds[a],)).fetchall()}
    out = []
    for k in range(a, len(X) - 1):
        if not cycle(k, X, H):
            continue
        g, L, N = grade(signs(k, X, H)), Z[ds[k]], Z[ds[k + 1]]
        was = {r[0] for r in L if r[1]}
        q = [(1 + r[5]) / (1 + r[6]) - 1 for r in N if r[0] in was and not r[4] and r[6] < .095]       # 开盘就涨停的买不进
        W = _touch({r[0] for r in L if r[2] >= 2 and not r[1]}, N, Z[ds[k + 2]]) if k + 2 < len(X) else None
        T = [w and w[5] for w in F[6].get(str(g), [None] * 4)]
        if q:
            out.append(dict(d=ds[k], g=g, q=round(sum(q) / len(q), 4), w=W and [x and round(x[0], 4) for x in W], up=[j for j in range(4) if T[j] == 1], no=[j for j in range(4) if T[j] == -1]))
    _sc[:] = key, out[::-1]
    return _sc[1]


def entry(i, d, price):
    """真实买入的那笔，买的时候是什么盘面、什么打法 → {d0 前一天, c 那天收盘的周期, g 提示第几档, w 打法}；对不上的是 None。
    只看买入前一天收盘的情况；打法按这只股票当时几连板分，没连板的，买价在涨停价 1.5% 以内算首板。"""
    ds, X = market()
    k = bisect.bisect_left(ds, d) - 1
    if k < 1 or max((x for x in D.calendar() if x < d), default=0) != ds[k]:
        return None
    c = cycle(k)
    if not c:
        return None
    r = next((r for r in day(ds[k])['L'] if r['i'] == i), None)
    if r and r['n']:
        w = '连板接力' if r['n'] > 1 else '一进二'
    elif r and r['p'] > 1:
        w = '断板反包'
    else:
        w = '其他'
        try:
            s = D.series(i, False)
            x = bisect.bisect_left([b.date for b in s.bars], d)
            if x < len(s.bars):
                top = s.limit[x][0] if s.bars[x].date == d and s.limit[x] else 0
            else:                                        # 当天的日线还没有，用前一天收盘推涨停价
                top = s.bars[-1].c * (1.2 if i[2:4] in ('30', '68') else 1.1)
            w = '首板' if top and price >= top * .985 else w
        except (D.DataError, IndexError):
            pass
    return dict(d0=ds[k], c=c[0], g=grade(signs(k)), w=w)


def _way(k, g, W):
    """[[打法, 当天够条件的只数（首板要第二天才知道，是 None）, 这一档的历史, 平常的历史]]"""
    L = day(market()[0][k])['L']
    n = [None, sum(r['n'] == 1 for r in L), sum(r['n'] > 1 for r in L), sum(r['p'] >= 2 and not r['n'] for r in L)]
    return [[WAY[j], n[j], W[str(g)][j], W['all'][j]] for j in range(4)] if str(g) in W else []


def facts():
    """每种周期的下一天实际怎样 → {周期: [天数, 涨停股第二天平均高开, 平均涨跌, 连板率, 能买到的开盘买到收盘, 这样赚钱的天数占比, 触板封住的比例]}，2018 年起。"""
    return _facts()[1]


def like(n, t, yz):
    """同样板数、同样换手的涨停股，第二天 → [多少次, 平均高开, 连板率, 能买到的开盘买到收盘, 这样赚钱的占比]；不到 100 次的不给。"""
    r = _facts()[2].get((min(n, 4), 'yz' if yz else turn(t)))
    return r if r and r[0] >= 100 else None


def opened(n, g):
    """同样板数、开盘涨跌差不多的，当天 → 同上"""
    r = _facts()[3].get((min(n, 4), gate(g)))
    return r and dict(t=GATE[gate(g)], v=r) if r and r[0] >= 100 else None


def tier(e, g):
    """开盘涨跌 g 落在哪一档：0 不及，1 符合，2 超"""
    return None if not e else 0 if g < e['lo'] - 1e-9 else 2 if g > e['hi'] + 1e-9 else 1


def mass(k):
    """第 k 天的涨停股，第二天整体平均开多少算不及、算超：看之前 250 天。"""
    L = sorted(x['gap'] for x in market()[1][max(0, k - 249):k + 1])
    return dict(lo=round(L[len(L) // 4], 4), hi=round(L[len(L) * 3 // 4], 4)) if len(L) >= 100 else None


def gates():
    """{几板: [[开盘怎样, 统计]]}：不同开法历史上怎样，写计划时看。"""
    return {n: [[GATE[g], _facts()[3].get((n, g))] for g in range(5)] for n in range(1, 5)}


def index(d):
    """大盘那天：{c 上证涨跌, a 沪深成交额(亿), v 比前一天, v5 比前 5 天平均}；没有是 None。"""
    if d not in _ix:
        try:
            S = [D.daily(i) for i in ('sh000001', 'sz399001')]
            P = [{b.date: j for j, b in enumerate(B)} for B in S]
            j = [p[d] for p in P]
            am = lambda o: sum(B[x - o].amt for B, x in zip(S, j)) / 1e8
            _ix[d] = dict(c=round(S[0][j[0]].c / S[0][j[0] - 1].c - 1, 4), a=round(am(0)), v=round(am(0) / am(1) - 1, 3), v5=round(am(0) / (sum(am(o) for o in range(1, 6)) / 5) - 1, 3)) if min(j) > 5 else None
        except Exception:
            return None
    return _ix[d]


def trend(k, n=10):
    """最近 n 天，一天一行，从近到远。周期只给到前一天，当天的留给人判断。"""
    X, ds, out = market()[1], market()[0], []
    for j in range(k, max(-1, k - n), -1):
        m, c = X[j], cycle(j) if j > 5 else None
        out.append(dict(d=ds[j], up=m['up'], down=m['down'], broke=broke(m), top=m['top'], lian=m['lian'], ret=m['ret'], lret=m['lret'], c=c and c[0]))
    return out


def kings(k):
    """前一天最高的几只，今天怎样 → [行]"""
    ds = market()[0]
    if not k:
        return []
    L = [r for r in day(ds[k])['L'] if r['p']]
    n = max((r['p'] for r in L), default=0)
    return [r for r in L if r['p'] == n][:5] if n > 1 else []


def cap(r):
    """流通市值(亿)：成交额 ÷ 换手"""
    return round(r['amt'] / r['t'] * 100, 1) if r['t'] else None


if __name__ == '__main__':
    print(export())
