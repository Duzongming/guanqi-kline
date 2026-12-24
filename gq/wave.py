"""妖股、龙头名录：把每只股票的历史切成一波一波，挑出妖股、行业龙头和中途失败的，给沉浸式训练抽题。
妖股：10 个交易日内涨 80% 以上并且至少 3 个涨停。龙头：同行业一起涨停的那一波里涨停最多的（一样多比涨幅），至少 4 个涨停、涨 40%，行业按现在的分类，是近似。
失败：也连着涨停过，但没走成妖股、龙头，见顶后 10 天内跌掉 15% 以上。名录是事后看的，训练时一个字也不发给页面，结算才说。"""
import bisect, os, random, threading, time
import concurrent.futures as cf
from . import data as D

KEY, OLD = 'waves4', 20211101                              # 本机日线从 2021 年 8 月开始，更早的要先补历史
_l, _mem, st = threading.Lock(), [None, 0], dict(run=False, p=0.0, t='', err='')
R = random.SystemRandom()
F = ('i', 'd0', 'd1', 'n', 'gain', 'r10', 'days', 'yz', 'drop', 'k', 'hot', 'peer')
# 品种 启动前一天 见顶那天 涨停数 总涨幅 10天最大涨幅 几根 一字板数 见顶后10天最大跌幅 y妖股 l龙头 b都是 x失败 -别的；同行业一天最多几只涨停；同行业第二名几个涨停


def ups(s):
    """每根是不是涨停。现在是 ST 的，以前多半不是，10% 的板也认。"""
    st5 = D.is_st(s.meta) and s.meta['board'] not in ('科创板', '创业板')
    r = [False] * len(s.bars)
    for x in range(1, len(r)):
        r[x] = bool(D.is_up(s, x)) or st5 and s.ref[x] and abs(s.bars[x].c - D.rnd(D.rnd(s.ref[x]) * 1.1)) < .0051
    return r


def gap(a, b):
    """两个日期差不多隔几天（一个月按 30 天）。"""
    return (b // 10000 - a // 10000) * 360 + (b // 100 % 100 - a // 100 % 100) * 30 + b % 100 - a % 100


def split(s, u=None):
    """一只股票 → [(启动前一根, 见顶那根, 涨停数, 涨幅, 10天最大涨幅, 一字数, 见顶后10天最大跌幅)]。跌回 20%、15 天不创新高、停牌满一个月算一波结束。"""
    from . import pick
    B, L = s.bars, len(s.bars)
    p = [b.c * f for b, f in zip(B, s.factor)]
    u = u or ups(s)
    out, x = [], 60 if L and pick.listed(s) else 5
    while x < L:
        if not u[x]:
            x += 1
            continue
        b, q, last, y = x - 1, x, x, x + 1
        while y < L and gap(B[y - 1].date, B[y].date) < 30:                      # 停牌一个月以上（多半是借壳重组）前后不算一波
            if p[y] > p[q]:
                q = y
            if u[y]:
                if y - last > 10 and p[last] / p[b] < 1.3:       # 很久以前的一个孤零零的板不算启动
                    b, q = y - 1, y
                last = y
            if p[y] <= .8 * p[q] or y - q >= 15:
                break
            y += 1
        k = [z for z in range(b + 1, q + 1) if u[z]]
        r10 = 0
        if len(k) >= 3:
            c = 0
            for z in range(b + 1, q + 1):
                a = min(range(max(b, z - 10), z), key=p.__getitem__)
                if sum(u[a + 1:z + 1]) >= 3:
                    r10 = max(r10, p[z] / p[a] - 1)
        if len(k) >= 2:
            t = p[q + 1:q + 11]
            out.append((b, q, len(k), p[q] / p[b] - 1, r10, sum(B[z].l >= B[z].h - 1e-6 for z in k), min(t) / p[q] - 1 if t else 0))
        x = max(y, q + 1)
    return out


def scan(ids, load, tick=lambda x: None):
    """→ (名录 [F 的次序], {行业: {日期: [涨停几只, 最高几板]}}, {日期: [涨停, 跌停, 最高几板, 昨天涨停的今天平均涨多少]})。后两个不算 ST 和刚上市的。"""
    from . import pick
    ind = {i: c for c, (_, L) in D.industries().items() for i in L}
    W, U, day, mk, M, H = [], {}, {}, {}, {}, {}
    for n, i in enumerate(ids):
        tick(n / len(ids))
        try:
            s = load(i)
        except Exception:
            continue
        if len(s.bars) < 80:
            continue
        u = ups(s)
        c = ind.get(i)
        ds = [s.bars[x].date for x in range(len(u)) if u[x]]
        U.setdefault(c, {})[i] = ds
        h = day.setdefault(c, {})
        for d in ds:
            h[d] = h.get(d, 0) + 1
            mk[d] = mk.get(d, 0) + 1
        if not D.is_st(s.meta):
            hi, z = H.setdefault(c, {}), 0
            for x in range(60 if pick.listed(s) else 1, len(u)):
                z = z + 1 if u[x] else 0
                dn = not z and D.is_down(s, x)
                if not (z or dn or u[x - 1]):
                    continue
                d = s.bars[x].date
                m = M.setdefault(d, [0, 0, 0, 0.0, 0])
                if z:
                    m[0] += 1
                    m[2] = max(m[2], z)
                    a = hi.setdefault(d, [0, 0])
                    a[0] += 1
                    a[1] = max(a[1], z)
                m[1] += dn
                if u[x - 1] and s.ref[x]:
                    m[3] += s.bars[x].c / s.ref[x] - 1
                    m[4] += 1
        for b, q, k, g, r, yz, dr in split(s, u):
            W.append([i, s.bars[b].date, s.bars[q].date, k, round(g, 3), round(r, 3), q - b, yz, round(dr, 3), '-', 0, 0])
        for k in (True, False):
            D._ser.pop((i, k), None)
            D._mem.pop((i, k), None)
        if D.EASE:
            time.sleep(.005)
    G = {}
    for w in W:
        G.setdefault(ind.get(w[0]), []).append(w)
    for c, L in G.items():
        L.sort(key=lambda w: w[1])
        h, S = day[c], sorted(day[c])
        for w in L:
            yao = w[5] >= .8
            lead = False
            a, z = bisect.bisect_right(S, w[1]), bisect.bisect_right(S, w[2])
            w[10] = max((h[d] for d in S[a:z] if mk[d] < 300), default=0)      # 全市场一起涨停的日子不算行业行情
            if c and w[3] >= 4 and w[4] >= .4 and w[10] >= 4:
                m = 0
                for i, ds in U[c].items():
                    if i != w[0]:
                        m = max(m, bisect.bisect_right(ds, w[2]) - bisect.bisect_right(ds, w[1]))
                w[11] = m
                lead = w[3] > m or w[3] == m and w[4] >= max((v[4] for v in L if v is not w and v[3] >= m and v[1] < w[2] and v[2] > w[1]), default=0)
            w[9] = 'b' if yao and lead else 'y' if yao else 'l' if lead else 'x' if w[8] <= -.15 and w[4] < .8 else '-'
    return W, {c: {str(d): n for d, n in h.items()} for c, h in H.items() if c}, {str(d): [*m[:3], round(m[3] / m[4], 4) if m[4] else None] for d, m in M.items()}


# ---------- 建表 ----------
def _all():
    return [i for i, m in D.universe().items() if m['kind'] == 'A' and m['board'] != '北交所']


def _build(deep):
    try:
        ids, t0 = _all(), 0.0
        if deep:                                         # 先把 2021 年以前的日线补到本机，约两分钟
            L, t0 = [i for i in ids if not os.path.exists(D._cpath('old_' + i))], .4
            st['t'] = '补 2000 年以来的日线'

            def get(i):
                try:
                    D.daily(i)
                    D._mem.pop((i, True), None)
                    return 1
                except Exception:
                    return 0
            with cf.ThreadPoolExecutor(5) as p:
                ok = 0
                for n, r in enumerate(p.map(get, L)):
                    ok += r
                    st['p'] = n / len(L) * t0
            if L and ok < len(L) * .95:
                raise IOError('早年的日线没有补齐，联网后再点一次，会接着补')
        st['t'] = '整理名单'
        W, H, M = scan(ids, lambda i: D.series(i, deep), lambda x: st.update(p=t0 + x * (1 - t0)))
        old = _mem[0]
        if not deep and old and old.get('deep'):          # 早年的不会变，只换新的一段
            W = [w for w in old['w'] if w[1] < OLD] + [w for w in W if w[1] >= OLD]
            for c, h in old['h'].items():
                H[c] = dict({d: n for d, n in h.items() if int(d) < OLD}, **{d: n for d, n in H.get(c, {}).items() if int(d) >= OLD})
            M = dict({d: m for d, m in old['m'].items() if int(d) < OLD}, **{d: m for d, m in M.items() if int(d) >= OLD})
        if W:
            z = D.local_day('sh000001')
            _mem[0] = D.cput(KEY, dict(w=W, h=H, m=M, deep=bool(deep or old and old.get('deep')), last=z[-1].date if z else 0))
        st['err'] = ''
    except Exception as e:
        st['err'] = str(e)
    finally:
        st['run'] = False


def build(deep=False):
    with _l:
        if not st['run']:
            st.update(run=True, p=0.0, t='准备', err='')
            threading.Thread(target=_build, args=(deep,), daemon=True).start()


def table():
    """名录；没有就在后台整理（约一分钟，只有第一次），这时返回 None。本机日线新了一周以上，后台更新。"""
    if not _mem[0]:
        _mem[0] = D.cget(KEY)
    if not _mem[0]:
        build()
    elif not st['run'] and time.time() - _mem[1] > 3600:
        _mem[1] = time.time()
        z = D.local_day('sh000001')
        if z and D.dt.date.fromisoformat(_iso(z[-1].date)) - D.dt.date.fromisoformat(_iso(_mem[0]['last'] or 20000101)) > D.dt.timedelta(days=7):
            build()
    return _mem[0]


def _iso(d):
    return '%d-%02d-%02d' % (d // 10000, d // 100 % 100, d % 100)


# ---------- 抽题 ----------
def spots(s, w, ph, good):
    """这一波里能当起点的 [第几根]。ph 1 启动 2 中途 3 高位；good：之后还有一大段。只挑收盘创这一波新高的日子，好坏两边看上去一样。"""
    D0 = [b.date for b in s.bars]
    b, q = bisect.bisect_left(D0, w[1]), bisect.bisect_left(D0, w[2])
    if q >= len(D0) or D0[b] != w[1] or D0[q] != w[2]:
        return []
    k = [x for x in range(b + 1, q + 1) if D.is_up(s, x)]
    if len(k) < 2:                                       # 现在是 ST 的，涨跌停价对不上，不出题
        return []
    p = {x: s.bars[x].c * s.factor[x] for x in range(b, q + 1)}
    if ph == 1:
        return [x for x in k[:2] if (p[q] >= 1.2 * p[x]) == good]
    top, hi = p[b], []
    for x in range(b + 1, q + 1):
        if p[x] > top:
            top = p[x]
            hi.append(x)
    if ph == 2:
        return [x for x in k[2:] if x in hi and (p[q] >= 1.2 * p[x]) == good]
    return [x for x in hi if p[x] >= 1.5 * p[b] and (p[q] >= 1.25 * p[x] if good else x >= q - 2)]


def draw(n, cfg, a, b, minpre):
    """→ (Series, x)。一半后面还有大段上涨，一半是失败的或已经快见顶的。"""
    from . import pick
    T = table()
    if not T:
        raise pick.NoPick('正在整理历史上的妖股和龙头，约一分钟，只有第一次要等（%d%%）' % (st['p'] * 100))
    ids, kk = set(pick.pool('A', cfg)), cfg.get('yk') or ''
    if cfg.get('sid'):
        ids &= {cfg['sid']}
    cls = {'y': 'yb', 'l': 'lb'}.get(kk, 'ylb')
    W = [w for w in T['w'] if w[9] != '-' and w[0] in ids and a <= w[1] <= b and w[7] <= .5 * w[3]]
    G, X = [w for w in W if w[9] in cls], [w for w in W if w[9] == 'x']
    if not G:
        raise pick.NoPick('按现在的条件没抽到，请放宽时间或条件' + ('' if T['deep'] else '。更早的要先在「妖股龙头」页补历史'))
    t0 = time.time()
    good = R.random() < .5
    while time.time() - t0 < 15:
        ph = int(cfg.get('yp') or R.choice((1, 2, 3)))
        L = G if good or ph == 3 or not X else X
        w = R.choice(L)
        try:
            s = D.series(w[0], w[1] < OLD + 400)
            xs = [x for x in spots(s, w, ph, good) if x >= minpre and x + n < len(s.bars)]
        except Exception:
            continue
        if xs:
            return pick.whole(s, R.choice(xs))
    raise pick.NoPick('这次没抽到合适的，请再点一次')


# ---------- 结算后、名录页 ----------
def of(i, d):
    """i 在 d 这天属于哪一波，说清楚当时走到哪了；没有是 None。只能在结算以后用。"""
    T = table()
    w = next((w for w in (T or {}).get('w', ()) if w[0] == i and w[1] <= d <= w[2]), None)
    if not w:
        return None
    s = D.series(i)
    D0 = [b.date for b in s.bars]
    x, b, q = (bisect.bisect_left(D0, z) for z in (d, w[1], w[2]))
    if q >= len(D0):
        return None
    p = lambda y: s.bars[y].c * s.factor[y]
    return dict(zip(F, w), hy=D.industry(i), at=x - b, up=sum(D.is_up(s, y) for y in range(b + 1, x + 1)), got=round(p(x) / p(b) - 1, 4), left=q - x, more=round(p(q) / p(x) - 1, 4))


def scene(i, ds):
    """{日期: [全市场涨停, 跌停, 最高几板, 昨天涨停的今天平均, 同行业涨停几只, 同行业最高几板]}，训练里收盘后才给。"""
    T = table()
    if not T:
        return {}
    h = T['h'].get(next((c for c, (_, L) in D.industries().items() if i in L), None), {})
    lo = 0 if T['deep'] else OLD + 100                   # 本机日线刚开始的两个月不全
    return {d: T['m'].get(str(d), [0, 0, 0, None]) + h.get(str(d), [0, 0]) for d in ds if lo <= d <= T['last']}


def boards(f, x):
    """涨停标记 f，到第 x 根为止 → (几天, 几板, 连着几板)。两个板之间隔 3 天以上就从后一个重新数。"""
    k, n, last, first = 0, 0, x, x
    while x - k >= 0 and f[x - k] == 1:
        k += 1
    for y in range(x, -1, -1):
        if last - y > 3:
            break
        if f[y] == 1:
            n, first, last = n + 1, y, y
    return (x - first + 1 if n else 0), n, k


def seal(m, up):
    """分时 [[价, 量]…]、涨停价 → [第几分钟头一次封上, 开过几次, 收盘封没封]；没碰到是 None。一分钟里打开又封回去的看不出来。"""
    on = [z[0] >= up - 1e-6 for z in m]
    if True not in on:
        return None
    return [on.index(True) + 1, sum(a and not b for a, b in zip(on, on[1:])), int(on[-1])]


def today(r, y):
    """一局里第 y 根（已收盘）这只股票自己的样子。"""
    q = r.rows[y]
    f = [z['f'] for z in r.rows[max(0, y - 40):y + 1]]
    o, h, l, c = q['p']
    e = dict(b=boards(f, len(f) - 1), c=round(c / q['r'] - 1, 4) if q['r'] else 0, t=q['t'], f=q['f'], hit=int(bool(q['l']) and h >= q['l'][0] - 1e-6))
    if e['hit']:
        e['k'] = '一字' if l >= h - 1e-6 else 'T字' if f[-1] == 1 and o >= h - 1e-6 else ''
        if e['k'] != '一字':
            m = r.mins.get(y)
            e['s'] = seal(m, q['l'][0]) if m else None
    return e


def story(i, w):
    """这一波从启动到见顶后 3 天，一天一行 [日期, 涨跌, 到那天一共涨了, 第几连板, 全市场涨停, 同行业涨停, 榜上当天净买]。结算以后才给。"""
    from . import lhb
    s = D.series(i)
    D0 = [b.date for b in s.bars]
    b, q = bisect.bisect_left(D0, w['d0']), bisect.bisect_left(D0, w['d1'])
    z = min(len(D0), q + 4)
    f = [1 if D.is_up(s, y) else 0 for y in range(z)]
    S = scene(i, D0[b + 1:z])
    try:
        L = lhb.of(i, D0[z - 1])
    except Exception:
        L = {}
    p = lambda y: s.bars[y].c * s.factor[y]
    net = lambda d: next((round(t['b'] - t['s']) for t in lhb.view(L[d]) if t['d'] == 1), None) if d in L else None
    return [[D0[y], round(s.bars[y].c / s.ref[y] - 1, 4) if s.ref[y] else 0, round(p(y) / p(b) - 1, 4), boards(f, y)[2], *(S[D0[y]][k] if D0[y] in S else None for k in (0, 4)), net(D0[y])] for y in range(b + 1, z)][-90:]


def lists(a):
    T = table()
    r = dict(run=st['run'], p=round(st['p'], 3), t=st['t'], err=st['err'], deep=bool(T and T['deep']), rows=[], n=0, years=[])
    if not T:
        return r
    U, k, q = D.universe(), {'y': 'yb', 'l': 'lb'}.get(a.get('k'), 'ylb'), str(a.get('q') or '').strip().upper()
    L = [w for w in T['w'] if w[9] in k and w[0] in U]
    r['years'] = sorted({w[2] // 10000 for w in L}, reverse=True)
    y = int(a.get('y') or 0)
    L = [w for w in L if (not y or w[2] // 10000 == y) and (not q or q in w[0].upper() or q in U[w[0]]['name'].upper())]
    L.sort(key=(lambda w: -w[2]) if a.get('sort') == 't' else lambda w: -w[4])
    r['n'] = len(L)
    r['rows'] = [dict(zip(F, w), name=U[w[0]]['name'], hy=D.industry(w[0])) for w in L[:200]]
    return r
