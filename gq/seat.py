"""席位的脾气：按月累计每个席位买卖之后的表现，贴上「一日游」「砸盘王」这类标签；外加自己填的外号。
看某天的榜，只用那个月以前、而且结果早已揭晓的记录（往前 24 个月），不会用到以后才知道的事。
统计存在 data/seat.db，外号存在 data/seats.json，都只在本机。没有统计库就只显示官方身份和外号。"""
import collections, json, math, os, sqlite3, threading, time
from . import data as D, lhb

PATH = os.path.join(D.HOME, 'data', 'seat.db')
NICK = os.path.join(D.HOME, 'data', 'seats.json')
SPAN, LAG, MIN = 24, 10, 30                              # 看多少个月；一笔记录过多少个交易日才算揭晓；少于几次不贴标签
N, T, NB, FR, VIS, OUT, B1, B5, NK, NS, S1, S2 = range(12)
# n 上榜次数 t 同一天又买又卖 nb 净买 fr 其中头一次上榜的票 vis 净买后第二天票还在榜 out 其中它在卖 b1 b5 净买后 1、5 天比同天上榜的平均多涨多少 nk 有几笔 ns 净卖 s1 s2 净卖后 1 天
_l, _c, _prof, _at, _nk = threading.RLock(), [None], {}, [0.0], [None, 0]


def con():
    if _c[0] is None:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        c = _c[0] = sqlite3.connect(PATH, check_same_thread=False, isolation_level=None)
        c.executescript('''pragma journal_mode=wal; pragma synchronous=normal; create table if not exists p(code text, m integer, z text, primary key(code,m)) without rowid;
create table if not exists name(n text, d integer, code text, primary key(n,d)) without rowid; create table if not exists meta(k text primary key, v integer);''')
    return _c[0]


def upto():
    """统计做到了哪个月（年×12+月），没有是 0。"""
    if _c[0] is None and not os.path.exists(PATH):
        return 0
    with _l:
        r = con().execute("select v from meta where k='m'").fetchone()
    return r[0] if r else 0


def ym(d):
    return d // 10000 * 12 + d // 100 % 100


# ---------- 统计 ----------
def count(bang, buy, sell):
    """榜 (编号, 日期, 证券, 原因, 后1日%, 后5日%)；买、卖 (编号, 日期, 证券, 席位号, 席位名, 买, 卖) → ({(席位号, 揭晓的月): 累计}, [(名字, 从哪天起, 席位号)])。
    只用当天的榜，几天合计的不算。一笔记录归到它揭晓的那个月，头尾凑不齐前后交易日的不算准，由调用的人多取几天。"""
    B = {}
    for t, d, s, e, d1, d5 in bang:
        if lhb.why(e or '')[1] == 1:
            B[int(t)] = (s, int(d), d1, d5)
    days = sorted({v[1] for v in B.values()})
    at = {d: k for k, d in enumerate(days)}
    info, avg, on, E, seen = {}, {}, {}, {}, set()
    for s, d, d1, d5 in B.values():
        info[s, at[d]] = (d1, d5)
    for (s, k), v in info.items():
        on.setdefault(s, []).append(k)
        for j in (0, 1):
            if v[j] is not None:
                a = avg.setdefault((k, j), [0.0, 0])
                a[0] += v[j]
                a[1] += 1
    prev = {}
    for s, L in on.items():
        L.sort()
        for x, y in zip([-99] + L, L):
            prev[s, y] = x
    for L in (buy, sell):
        for t, d, s, c, n, b, x in L:
            n = (n or '').strip()
            if lhb.kind(n) or '投资者' in n or not c:
                continue
            seen.add((n, int(d), str(c)))
            v = B.get(int(t))
            if v:
                E[str(c), v[0], at[v[1]]] = (b or 0, x or 0)
    names, was = [], (None, None)
    for n, d, c in sorted(seen):                             # 营业部名字会换给别的席位用，要记住哪天起是谁
        if (n, c) != was:
            names.append((n, d, c))
            was = n, c
    P = collections.defaultdict(lambda: [0.0] * 12)
    for (c, s, k), (b, x) in E.items():
        if k + LAG >= len(days):                             # 结果还没揭晓
            continue
        z = P[c, ym(days[k + LAG])]
        r = [v - avg[k, j][0] / avg[k, j][1] if v is not None else None for j, v in enumerate(info[s, k])]
        z[N] += 1
        z[T] += min(b, x) >= .3 * max(b, x)
        if b >= 1.5 * x:
            z[NB] += 1
            z[FR] += k - prev[s, k] > 10
            if (s, k + 1) in info:
                z[VIS] += 1
                z[OUT] += E.get((c, s, k + 1), (0, 0))[1] >= .5 * b
            if None not in r:
                z[NK] += 1
                z[B1] += r[0]
                z[B5] += r[1]
        elif x >= 1.5 * b and r[0] is not None:
            z[NS] += 1
            z[S1] += r[0]
            z[S2] += r[0] * r[0]
    return P, names


def put(P, names, a, b):
    """存 a～b 月的累计（含两头），别的月不动。"""
    R = [(c, m, json.dumps([round(x, 2) if x % 1 else int(x) for x in z], separators=(',', ':'))) for (c, m), z in P.items() if a <= m <= b]
    with _l:
        k = con()
        k.execute('begin')
        try:
            k.executemany('insert or replace into p values(?,?,?)', R)
            k.executemany('insert or replace into name values(?,?,?)', [x for x in names if code(x[0], x[1]) != x[2]] if upto() else names)
            k.execute("insert or replace into meta values('m',?)", (b,))
            k.execute('commit')
        except Exception:
            k.execute('rollback')
            raise
        _prof.clear()


def sync():
    """每月一次：把上个月揭晓的补上。返回补了没有。"""
    a, b = upto(), ym(lhb.out()) - 1
    if not a or a >= b or b - a > 6:
        return False
    y, m = divmod(a + 1 - 1, 12)
    f = lhb._day((y * 100 + m + 1) * 100 + 1)
    d0 = D.dt.date.fromisoformat(f) - D.dt.timedelta(days=60)          # 往前多取：揭晓要隔 10 个交易日，看是不是头一次上榜又要 10 个
    f = "(TRADE_DATE>='%s')(TRADE_DATE<='%s')" % (d0, lhb._day(lhb.out()))
    side = 'TRADE_ID,TRADE_DATE,SECUCODE,OPERATEDEPT_CODE,OPERATEDEPT_NAME,BUY,SELL'
    P, names = count(lhb._rows(0, f, 'TRADE_ID,TRADE_DATE,SECUCODE,EXPLANATION,D1_CLOSE_ADJCHRATE,D5_CLOSE_ADJCHRATE'), lhb._rows(1, f, side), lhb._rows(2, f, side))
    put(P, names, a + 1, b)
    return True


def tick():
    if time.time() - _at[0] < 3600 or not upto() or upto() >= ym(lhb.out()) - 1:
        return
    _at[0] = time.time()
    threading.Thread(target=_try, daemon=True).start()


def _try():
    try:
        sync()
    except Exception as e:
        print('席位统计：', e)


# ---------- 标签 ----------
def tags(z):
    """累计 → 标签。门槛按 2010 年以来的分布定，贴上以后半年仍明显和别的席位不同才留用。"""
    o = []
    t, b1, b5 = z[T] / z[N] if z[N] else 0, z[B1] / z[NK] if z[NK] else 0, z[B5] / z[NK] if z[NK] else 0
    if z[N] >= 100:
        if t >= .4 and b1 <= -.9 or t >= .5 and b1 < 0:
            o.append('疑似散户')
        elif t >= .2 and z[N] >= 200:
            o.append('疑似量化')
    if z[VIS] >= MIN and z[OUT] / z[VIS] >= .75:
        o.append('一日游')
    if z[VIS] >= MIN and z[OUT] / z[VIS] <= .4 and b5 >= 1:
        o.append('格局王')
    if z[NS] >= MIN:
        m = z[S1] / z[NS]
        if m <= -1 and m * math.sqrt(z[NS]) <= -2 * math.sqrt(max(1e-9, z[S2] / z[NS] - m * m)):
            o.append('砸盘王')
    if z[NB] >= MIN and z[FR] / z[NB] >= .65:
        o.append('点火王')
    if z[NB] >= MIN and z[FR] / z[NB] <= .3:
        o.append('接力王')
    return o


def code(n, d=99999999):
    """这个名字在 d 那天是哪个席位。"""
    if not upto():
        return None
    with _l:
        r = con().execute('select code from name where n=? and d<=? order by d desc limit 1', (n.strip(), d)).fetchone()
    return r[0] if r else None


def prof(n, d):
    """席位 n 在 d 这天能知道的脾气和外号；什么都没有是 None。"""
    c, m = code(n, d), ym(d)
    k = (c, m)
    if c and k not in _prof:
        with _l:
            R = [json.loads(z) for z, in con().execute('select z from p where code=? and m>=? and m<?', (c, m - SPAN, m))]
        z = [sum(x) for x in zip(*R)] if R else [0] * 12
        if len(_prof) > 20000:
            _prof.clear()
        a = lambda x, y, q=1: round(x / y * q, 2) if y else None
        _prof[k] = None if z[N] < MIN else dict(t=tags(z), n=int(z[N]), two=a(z[T], z[N], 100), nb=int(z[NB]), fr=a(z[FR], z[NB], 100), vis=int(z[VIS]), out=a(z[OUT], z[VIS], 100), b1=a(z[B1], z[NK]), b5=a(z[B5], z[NK]), ns=int(z[NS]), s1=a(z[S1], z[NS]))
    o, q = _prof.get(k) if c else None, nick(n, c)
    if q and d // 10000 >= int(q.get('y') or 0):              # 外号也要那时候已经有人这么叫
        o = dict(o or dict(t=[], n=0), k=q['k'], src=q.get('src') or '')
    return o


# ---------- 外号 ----------
def nicks():
    """{席位号或名字: {k 外号, y 哪年起这么叫, src 出处, n 填的时候的名字}}"""
    try:
        m = os.path.getmtime(NICK)
    except OSError:
        return {}
    if _nk[1] != m:
        try:
            with open(NICK, encoding='utf-8') as f:
                _nk[:] = [json.load(f), m]
        except (OSError, ValueError):
            return _nk[0] or {}
    return _nk[0]


def nick(n, c=None):
    A = nicks()
    return A.get(c) or A.get(n.strip()) if A else None


def setnick(n, k, y=0, src='自己填的'):
    n, k = n.strip(), str(k or '').strip()[:12]
    if not n or lhb.kind(n):
        raise ValueError('这个席位不能起外号')
    with _l:
        A = dict(nicks())
        c = code(n) or n
        A.pop(n, None)
        if k:
            A[c] = dict(k=k, y=y, src=src, n=n)
        else:
            A.pop(c, None)
        t = NICK + '.tmp'
        with open(t, 'w', encoding='utf-8') as f:
            json.dump(A, f, ensure_ascii=False, indent=1)
        os.replace(t, NICK)
        _nk[1] = 0
