"""节点选股：最高标断板、逆势日、233 日线附近的首板和二板、穿越票。只用本机日线，每天收盘后算。
条件和「以前的成绩」是同一套口径，REC 里的数字由同一段代码对 2019 年以来的全部日线算出。"""
import bisect, json, os
import concurrent.futures as cf
import statistics as S
import threading, time
from . import data as D, pick

KEY, KEEP, HI, WARM = 'node4', 250, 5, 120               # HI：最高标至少几板；WARM：多往前看多少天，好接上之前的断板和均值
_st, _mem, _l = dict(run=False, p=0.0, err='', bad=0), [None], threading.Lock()
KEYS = ('t2', 'n2', 't1', 'n1', 'cy')                     # A 档二板 节点二板 A 档首板 节点首板 穿越票；l2 l1 h1（低位二板 低位首板 横盘再起）只当标签
ICE, LED = 3, 3                                          # 冰点三板：最高不过几板才算冰点；同板块至少几只涨停才算带动
KM = (5, 7, 20, 34, 60, 120, 233)
# 每种 [[次数, 走成龙头%, 买得到的次数, 平均每笔%, 赚钱的占%], …]：2019～2022、2023～2026
REC = dict(t2=[[167, 44.9, 55, .10, 35], [396, 41.7, 130, .10, 35]], n2=[[139, 20.1, 112, .35, 39], [344, 18.9, 249, 1.78, 43]], t1=[[1105, 9.3, 792, -1.06, 33], [2242, 10.0, 1588, -.21, 38]],
           n1=[[275, 6.9, 244, .69, 39], [631, 8.1, 515, -.05, 37]], cy=[[74, 44.6, 24, 2.35, 50], [183, 38.3, 75, 3.10, 55]], b1=[[16145, 2.4, 15224, .23, 45], [34826, 2.8, 31934, .10, 44]], b2=[[2506, 15.5, 2038, -.12, 41], [5763, 17.1, 4443, -.32, 41]])
# 分档 A（最高的一成）B（再往下两成）C 的 [次数, 次日晋级%, 走成龙头%, 买得到的平均%]
GRADE = dict(b1=dict(A=[[1105, 34.8, 9.3, -1.06], [2242, 33.2, 10.0, -.21]], B=[[2839, 21.2, 4.1, -.13], [5671, 21.4, 4.5, -.23]], C=[[12201, 12.4, 1.4, .40], [26913, 14.1, 1.9, .19]]),
             b2=dict(A=[[167, 67.1, 44.9, .10], [396, 66.2, 41.7, .10]], B=[[447, 43.6, 22.4, -1.05], [1023, 50.6, 30.0, -1.27]], C=[[1892, 26.3, 11.3, .05], [4344, 26.1, 11.8, -.19]]))
# 二板次日按开盘分：低开、高开 0～5%、高开 5% 以上、一字买不到；各是两段的 [次数, 走成龙头%, 平均每笔%]
OPEN = dict(t2=[[[6, 0, -2.45], [25, 12.0, 1.10]], [[25, 24.0, 3.13], [50, 14.0, 3.89]], [[24, 20.8, -2.42], [55, 14.5, -3.80]], [[112, 57.1, None], [266, 55.3, None]]],
            n2=[[[35, 8.6, .84], [91, 5.5, 3.31]], [[59, 13.6, -.60], [97, 5.2, -1.22]], [[18, 38.9, 2.54], [61, 26.2, 4.28]], [[27, 37.0, None], [95, 41.1, None]]],
            b2=[[[578, 2.9, .56], [1611, 4.0, .06]], [[1061, 8.3, .03], [1962, 6.4, -.35]], [[399, 19.0, -1.47], [874, 19.7, -.95]], [[468, 44.4, None], [1316, 47.2, None]]])
# 打分表 node.json：首板、二板各一份，{f: {条件: [分界, 每段加减多少]}, q: 总分的 1～99 百分位}。学的是「能不能走成龙头」，用 2019～2025-12-17 的首板、二板；
# 上面几张表不是用它自己算的：2021 年起，每年只用以前的数据学、给当年打分，所以是没见过的成绩。页面上能翻到的日子也都在它学的范围以后。
_mod = [None]


def _one(i, s, since, warm, emit, cand, low=None):
    """一只股票：emit(日期, 板数, 昨天板数, 当天涨幅, 跌停, 炸板)；cand(日期, 行)；low(日期, 3 板以内的行)。"""
    B, n = s.bars, len(s.bars)
    if n < 70:
        return
    fa, m = s.factor, s.meta
    a0 = next((x for x in range(n) if B[x].date >= warm), n)
    p = [b.c * f for b, f in zip(B, fa)]
    cs = [0.0]
    for c in p:
        cs.append(cs[-1] + c)
    ma = lambda x, k: (cs[x + 1] - cs[x + 1 - k]) / k
    v = [b.v / (q or 1) for b, q in zip(B, s.shares)]
    u = [False] + [D.is_up(s, x) for x in range(1, n)]
    new, r, f1 = pick.listed(s), 0, None                 # 新股上市后连着的一字板不算，要等 40 天后断过才算
    big = m['board'] in ('科创板', '创业板')
    for x in range(1, n):
        b, pr = B[x], r
        r = r + 1 if u[x] else 0
        if new:
            if x >= 40 and not r:
                new = False
            continue
        if x < a0 or not s.ref[x]:
            f1 = None if not r else f1
            continue
        lim = .2 if big and b.date >= 20200824 else .1
        g = b.c / s.ref[x] - 1
        bad = not r and bool(s.limit[x]) and b.h >= s.limit[x][0] - 1e-6      # 碰过涨停没封住
        if r or pr or bad or g <= -lim + .005:
            emit(b.date, r, pr, g, g <= -lim + .005, bad)
        if low and 0 < r <= ICE and b.date >= since:
            low(b.date, dict(row(s, u, x, r, None, lim), v1=B[x - r + 1].v / 100))
        if r == 1:
            f1 = first(B, p, u, ma, s, x) if x >= 245 and not any(u[x - 5:x]) else None
        elif not r:
            f1 = None
        if r and b.date >= since and x >= 70 and (f1 or r >= 4):
            q = row(s, u, x, r, f1 if r < 3 else None, lim)
            q['m'] = grade(r, feats(s, p, u, v, ma, x, r)) if r < 3 and s.shares[x] else None
            cand(b.date, q)


def first(B, p, u, ma, s, T):
    """首板前一天收盘时的样子；h：之前是不是「233 附近涨停、横盘」。"""
    x = T - 1
    M = [ma(x, k) for k in KM]
    f = dict(d=B[T].date, pos=p[x] / M[6] - 1, wid=(max(M) - min(M)) / p[x], s5=M[0] > M[1] > M[2], cap=B[x].c * s.shares[x] / 1e8 if s.shares[x] else None, price=B[x].c, h=False)
    z = next((y for y in range(T - 6, max(T - 61, 240), -1) if u[y]), None)
    if z and near(f['pos']) and near(p[z] / ma(z, 233) - 1):
        q = [c / p[z] - 1 for c in p[z + 1:T]]
        f['h'] = min(q) >= -.1 and max(q) <= .08
    return f


def feats(s, p, u, v, ma, x, r):
    """第 r 板那天收盘时的条件（百分数都是小数）。首板前一天是 y；训练打分表时用的也是这一段。"""
    B, fa, T = s.bars, s.factor, x - r + 1
    y, b = T - 1, B[x]
    M, hi = [ma(y, k) for k in KM], lambda a, z: max(B[i].h * fa[i] for i in range(max(0, a), z))
    L = [z for z in range(max(1, T - 250), T) if u[z]]
    n = [p[z + 1] / p[z] - 1 for z in L if z + 1 < T]
    return dict(cap=B[y].c * s.shares[y] / 1e8, price=B[y].c, big=bool(s.limit[x] and s.limit[x][0] / s.ref[x] > 1.15), s5=M[0] > M[1] > M[2], wid=(max(M) - min(M)) / p[y],
                to=v[x] * 100, to1=v[T] * 100, amt=b.amt / 1e8, gap=b.o / s.ref[x] - 1, yz=b.l >= b.h - 1e-6, dip=b.l / s.ref[x] - 1, vr=v[x] / (sum(v[y - 4:y + 1]) / 5 or 1), vy=v[x] / (v[x - 1] or 1),
                to20=sum(v[y - 19:y + 1]) * 5, g5=p[y] / p[y - 5] - 1, g20=p[y] / p[y - 20] - 1, h60=p[x] / hi(y - 59, y + 1) - 1, h250=p[x] / hi(y - 244, y + 1) - 1, nx=S.mean(n) if n else None)


def model():
    if _mod[0] is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'node.json'), encoding='utf-8') as f:
            _mod[0] = json.load(f)
    return _mod[0]


def grade(r, f):
    """→ [档, 比历史上百分之几的首板（二板）强, [[条件, 值, 加减多少], …影响大的在前]]"""
    m = model()[str(r)]
    w = [[k, None if f[k] is None else round(float(f[k]), 4), e[1][0 if f[k] is None else 1 + bisect.bisect_right(e[0], f[k])]] for k, e in m['f'].items()]
    n = bisect.bisect_right(m['q'], sum(z[2] for z in w))
    return ['A' if n >= 90 else 'B' if n >= 70 else 'C', n, sorted(w, key=lambda z: -abs(z[2]))]


def near(v):
    return -.12 <= v <= .05


def row(s, u, x, r, f, lim):
    """→ dict；aft 是后来的事：[次日开盘涨幅, 买不买得到, 卖出收益, 卖出日期, 这一波最后几板, 几板算龙头]，还没发生的是 None。"""
    B, fa, n = s.bars, s.factor, len(s.bars)
    aft, t = [None] * 5 + [r + 2 if r >= 4 else 3 if lim > .15 else 4], r      # 主板 4 板算龙头，20% 的 3 板；穿越票要再走 2 板以上
    while x + t - r + 1 < n and u[x + t - r + 1]:
        t += 1
    if x + 1 < n:
        aft[4] = t if x + t - r + 1 < n else None
        o = B[x + 1].o / s.ref[x + 1] - 1 if s.ref[x + 1] else 0
        aft[:2] = [o, o < lim - .006]
        y = x + 2
        while y < n and u[y]:
            y += 1
        if y < n:
            aft[2:4] = [B[y].c * fa[y] / (B[x + 1].o * fa[x + 1]) - 1, B[y].date]
    return dict(i=s.meta['id'], r=r, c=B[x].c, g=B[x].c / s.ref[x] - 1, cap=B[x].c * s.shares[x] / 1e8 if s.shares[x] else None, to=B[x].v / s.shares[x] * 100 if s.shares[x] else None, f=f, aft=aft)


def context(E, days):
    """每天的盘面：逆势日的三条、最高标断板。E：{日期: [(id, 板数, 昨天板数, 涨幅, 跌停, 炸板)]}"""
    out, ups, dns, last, top, cold = {}, [], [], None, None, None
    for k, d in enumerate(days):
        L = E.get(d, [])
        up, pv = sum(1 for e in L if e[1]), [e[3] for e in L if e[2]]
        w = ups[-20:]
        c = dict(up=up, dn=sum(1 for e in L if e[4]), pv=sum(pv) / len(pv) if len(pv) >= 5 else None, hot=up / (sum(w) / len(w)) if w and sum(w) else 1, hi=max((e[1] for e in L), default=0))
        c['why'] = [j for j, z in enumerate((c['pv'] is not None and c['pv'] < 0, c['dn'] >= 20, c['hot'] < .6)) if z]
        ups.append(up)
        z, a = sum(1 for e in L if e[5]), dns[-20:]
        c['zb'] = z / (z + up) if z + up else None
        c['ice'] = [int(c['hi'] <= ICE), int(c['dn'] >= 20 or c['dn'] >= 10 and bool(a) and c['dn'] >= 2 * sum(a) / len(a)), int(c['zb'] is not None and c['zb'] > .5), int(c['pv'] is not None and c['pv'] < 0)]
        dns.append(c['dn'])
        if c['ice'][0] and sum(c['ice']) >= 3:           # 高度压到 3 板以内，另外三条至少占两条
            cold = k
        c['ik'] = k - cold if cold is not None else None
        m = max((e[1] for e in E.get(days[k - 1], [])), default=0) if k else 0
        if m >= HI:
            bk = [e for e in L if e[2] == m and not e[1]]
            if bk and not any(e[1] == m + 1 for e in L):
                last, top = k, [bk[0][0], m, bk[0][3], d]
        c['k'], c['top'] = k - last if last is not None else None, top
        lad = {}
        for e in L:
            if e[1] > 1:
                lad.setdefault(e[1], []).append(e[0])
        c['lad'] = [[b, lad[b]] for b in sorted(lad, reverse=True)]                    # 连板梯队
        c['brk'] = [[e[0], e[2], round(e[3] * 100, 2)] for e in sorted(L, key=lambda e: (-e[2], e[3])) if e[2] > 2 and not e[1]]     # 昨天 3 板以上、今天断了的
        c['jin'] = [[sum(1 for e in L if f(e[2]) and e[1]), sum(1 for e in L if f(e[2]))] for f in (lambda v: v == 1, lambda v: v == 2, lambda v: v > 2)]   # 1进2、2进3、3板以上晋级
        out[d] = c
    return out


def keys(q, c, c1, itop):
    """这一行算哪几种。c 当天盘面，c1 首板那天的盘面。"""
    f, r, o = q['f'], q['r'], []
    if r >= 4 and c['k'] == 0 and q['to'] is not None and q['to'] < 5 and itop:
        o.append('cy')
    if not f or r > 2:
        return o
    g = (q.get('m') or 'C')[0]
    if g == 'A':
        o.append('t%d' % r)
    low = near(f['pos']) and f['s5'] and f['cap'] is not None and f['cap'] < 30
    if r == 1:
        if c['k'] == 0 and c['why'] and g != 'C':
            o.append('n1')
        if low and f['wid'] < .1:
            o.append('l1')
        if f['h']:
            o.append('h1')
    else:
        if c['k'] == 1 and c1 and c1['why']:            # 第二天又有最高标断板的（k 变回 0）成绩差，不算
            o.append('n2')
        if low and f['price'] < 10:
            o.append('l2')
    return o


def scan(ids, get, since, days, prog=lambda x: None):
    """→ {日期: dict(x=盘面, L=[行])}。days：交易日，从早到晚。"""
    a = next((k for k, d in enumerate(days) if d >= since), len(days))
    days = days[max(0, a - WARM):]
    E, C, I, ind = {}, {}, {}, {i: c for c, (_, L) in D.industries().items() for i in L}
    for n, i in enumerate(ids):
        prog(n / len(ids))
        if D.EASE:
            time.sleep(.005)
        try:
            s = get(i)
            if D.is_st(s.meta):
                continue
            _one(i, s, since, days[0], lambda d, *z: E.setdefault(d, []).append((i,) + z), lambda d, q: C.setdefault(d, []).append(q), lambda d, q: I.setdefault(d, []).append(q))
        except (D.DataError, OSError, ValueError, KeyError, IndexError):
            continue
    X, out = context(E, days), {}
    for d in days:
        if d < since:
            continue
        hi, num = {}, {}
        for e in E.get(d, []):
            c = ind.get(e[0])
            hi[c] = max(hi.get(c, 0), e[1])
            num[c] = num.get(c, 0) + (e[1] > 0)
        L = []
        for q in C.get(d, []):
            f = q['f']
            k = keys(q, X[d], X.get(f['d']) if f and 'd' in f else None, q['r'] >= hi.get(ind.get(q['i']), 0))
            if set(k) & set(KEYS):
                L.append(dict(q, k=k))
        old = X[d]['top'] and X[d]['top'][0]                 # 断掉的老龙不算新龙头
        out[d] = dict(x=X[d], L=L, I=[dict(q, n=num[ind[q['i']]] if q['i'] in ind else 1, top=q['r'] >= hi.get(ind.get(q['i']), 0)) for q in I.get(d, []) if q['i'] != old] if X[d]['ik'] == 0 else [])
    return out


def after(a, r2=lambda v: None if v is None else round(v, 2)):
    return [r2(None if a[0] is None else a[0] * 100), None if a[1] is None else int(a[1]), r2(None if a[2] is None else a[2] * 100), a[3], a[4], a[5]]


def ice(q):
    """冰点日 3 板以内的一只 → [id, 名称, 板数, 收盘, 当日%, 同行业几只涨停, 是不是行业里最高, 首板成交几手, 流通市值亿, 后来的事]"""
    return [q['i'], D.universe()[q['i']]['name'], q['r'], q['c'], round(q['g'] * 100, 2), q['n'], int(q['top']), int(q['v1']), None if q['cap'] is None else round(q['cap'], 1), after(q['aft'])]


def iced(L, T):
    """挑出带动板块的：同行业或同题材至少 LED 只涨停，自己是行业里最高的。→ 每行后面加 [板块名, 几只]"""
    o = []
    for q in L:
        t = T.get(q[0])
        n = [t[0], t[1]] if t and t[1] >= q[5] else [D.industry(q[0]), q[5]]
        if n[1] >= LED and q[6]:
            o.append(q + [n])
    return sorted(o, key=lambda q: (-q[2], -q[10][1], q[8] or 1e9))


def cold(c, ds, d):
    """看的那天以前的冰点日，次日怎么样：[冰点几天, 高开 5% 以上的, 全部候选]。只算那天以前已经卖掉的。"""
    L = [q for e in ds if e < d for q in iced(c['days'][e].get('I', []), {}) if q[9][3] and q[9][3] < int(d)]
    return [sum(1 for e in ds if e < d and c['days'][e]['x'].get('ik') == 0), tally([{11: q[9]} for q in L if q[9][0] >= 5]), tally([{11: q[9]} for q in L])]


def slim(q):
    f, r2 = q['f'] or {}, lambda v, n=2: None if v is None else round(v, n)
    a = q['aft']
    return [q['i'], D.universe()[q['i']]['name'], q['k'], q['r'], q['c'], r2(q['g'] * 100), r2(q['cap'], 1), r2(q['to']), r2(f['pos'] * 100, 1) if f else None, r2(f['wid'] * 100, 1) if f else None, int(bool(f.get('s5'))),
            after(a), r2(f.get('cap'), 1), f.get('price'), q.get('m')]


def _build():
    days = []
    try:
        ids = [i for i, m in D.universe().items() if m['kind'] == 'A' and m['board'] != '北交所']
        days = [b.date for b in D.local_day('sh000001')]
        if len(days) < 300:
            raise D.DataError('本机日线不够，要先有一年多的日线')

        with cf.ThreadPoolExecutor(5) as ex:              # 除权和股本过期的先一起取，一只一只等太慢
            for n, _ in enumerate(ex.map(D.events, ids)):
                _st['p'] = n / len(ids) * .2

        def get(i):
            try:
                return D.series(i, False)
            finally:
                D._mem.pop((i, False), None)
        R = scan(ids, get, days[-KEEP], days, lambda x: _st.update(p=.2 + x * .8))
        v = dict(last=days[-1], days={str(d): dict(x=z['x'], L=[slim(q) for q in z['L']], I=[ice(q) for q in z['I']]) for d, z in R.items()})
        _mem[0] = D.cput(KEY, v) or v
        _st['err'] = ''
    except Exception as e:
        _st.update(err=str(e) or repr(e), bad=days[-1] if days else 0)          # 这一天不再自动重试，有新的一天再算
    finally:
        _st['run'] = False


def tally(L):
    """一批行后来怎么样：次数、走成龙头、买得到的、平均、中间、赚钱的占比。还没走完的不算。"""
    L = [q for q in L if q[11][4] is not None and (q[11][2] is not None or not q[11][1])]
    w = sorted(q[11][2] for q in L if q[11][1])
    if not L:
        return None
    return dict(n=len(L), d=sum(q[11][4] >= q[11][5] for q in L) / len(L), b=len(w), avg=sum(w) / len(w) if w else None, mid=w[len(w) // 2] if w else None, win=sum(z > 0 for z in w) / len(w) if w else None)


def get(date=None):
    z = D.local_day('sh000001')
    last = z[-1].date if z else 0
    busy = _st['run']
    if not _mem[0]:
        _mem[0] = D.cget(KEY)
    c = _mem[0]
    if (not c or c['last'] < last) and not busy and not (_st['err'] and _st['bad'] == last):
        with _l:
            if not _st['run']:
                _st.update(run=True, p=0.0, err='')
                threading.Thread(target=_build, daemon=True).start()
    if not c:
        return dict(building=_st['run'], p=_st['p'], err=_st['err'])
    ds = sorted(c['days'], reverse=True)
    d = str(date) if date and str(date) in c['days'] else ds[0]
    v, U = c['days'][d], D.universe()
    x = dict(v['x'])
    if x['top']:
        x['top'] = [x['top'][0], U.get(x['top'][0], {}).get('name', '')] + x['top'][1:]
    nm = lambda i: U.get(i, {}).get('name', i)
    x['lad'] = [[b, [[i, nm(i)] for i in L]] for b, L in x['lad']]
    x['brk'] = [[i, nm(i), b, g] for i, b, g in x['brk']]
    T, cyc, cap = lines(int(d))
    past = [q for e in ds if e < d for q in c['days'][e]['L']]                 # 只统计看的这天以前的，不提前泄露
    return dict(dates=ds, date=d, cold=iced(v.get('I', []), T), ice=cold(c, ds, d), x=x, rows=[q + [D.industry(q[0]), T.get(q[0])] for q in v['L']], curve=curve(c, d), cyc=cyc, pos=cap, th=T and {i: T[i][0] for _, L in x['lad'] for i, _ in L if i in T}, grade=GRADE, open=OPEN, year={k: tally([q for q in past if k in q[2] and q[11][3] and q[11][3] < int(d)]) for k in KEYS}, rec=REC, building=_st['run'], p=_st['p'], err=_st['err'])


def curve(c, d, n=60):
    """情绪曲线，只到看的这天：[日期, 最高板, 涨停, 跌停, 断板没, 逆势没, 昨涨停今均%, 断的是谁, 断前几板]"""
    U, o = D.universe(), []
    for e in sorted(e for e in c['days'] if e <= d)[-n:]:
        x = c['days'][e]['x']
        z = x['k'] == 0 and x['top']
        o.append([int(e), x['hi'], x['up'], x['dn'], int(x['k'] == 0), int(bool(x['why'])), None if x['pv'] is None else round(x['pv'] * 100, 2), U.get(z[0], {}).get('name', '') if z else '', z[1] if z else 0])
    return o


def lines(d):
    """涨停档案里那天的题材 → ({品种: [题材, 涨停几只]}, 情绪周期, 最多几成仓)；档案还没建或没到那天就给空，不在这里触发建档。"""
    from . import tide, wind
    try:
        if tide.meta('ver') != tide.VER:
            return {}, None, None
        ds = tide.market()[0]
        if d not in ds:
            return {}, None, None
        c = tide.cycle(ds.index(d))
        return {r['i']: [n, len(v)] for k, n, v in wind.group(tide.day(d)['L'], d) if k for r in v}, c and c[0], c and tide.CAP.get(c[0])
    except Exception:
        return {}, None, None


def retry():
    _st['err'] = ''
