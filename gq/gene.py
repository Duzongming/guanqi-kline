"""股性：一只股票历史上涨停以后怎样、近一年有没有当过龙头。只用到指定那天为止的真实日线，不预测。"""
import bisect, threading
from . import data as D, tide

_l, _mem, _top = threading.Lock(), {}, {}


def marks(d):
    """那天谁显眼 → ({全市场最高板的}, {行业里领头的})。最高板至少 2 板；行业至少 3 只涨停才算，取板数最高的，一样就看成交额。"""
    if d not in _top:
        from . import wind
        y, ind = tide.day(d), wind.inds()[0]
        up = sorted((r for r in y['L'] if r['n']), key=lambda r: (-r['n'], -r['amt'], r['i'])) if y else []
        lead, seen = set(), {}
        for r in up:
            seen.setdefault(ind.get(r['i']), []).append(r['i'])
        for c, L in seen.items():
            if c and len(L) >= 3:
                lead.add(L[0])
        _top[d] = {r['i'] for r in up if r['n'] == up[0]['n'] > 1}, lead
    return _top[d]


def stat(s, L, x):
    """L 是涨停的那些根，看各自的下一根 → {n 次数, m 有下一天的, o 开, c 收, h 最高, og 高开占, cg 收红占, ag 又涨停占}"""
    av = lambda q: round(sum(q) / len(q), 4) if q else None
    N = [y + 1 for y in L if y < x and s.ref[y + 1]]
    f = lambda k: [getattr(s.bars[y], k) / s.ref[y] - 1 for y in N]
    o, c = f('o'), f('c')
    return dict(n=len(L), m=len(N), o=av(o), c=av(c), h=av(f('h')), og=av([v > 0 for v in o]), cg=av([v > 0 for v in c]), ag=av([D.is_up(s, y) for y in N]))


def gene(i, d):
    """到 d 那天收盘为止的股性；那天以前没有日线是 None。"""
    d = int(d)
    key = i, d
    if key in _mem:
        return _mem[key]
    from . import pick
    s = D.series(i)
    B = s.bars
    x = bisect.bisect_right(B, d, key=lambda b: b.date) - 1
    if x < 1:
        return None
    a = 60 if pick.listed(s) else 1                      # 新股上市头 60 天的一字板不算
    U = [y for y in range(a, x + 1) if D.is_up(s, y)]
    Y = [y for y in U if B[y].date > d - 10000]
    run, R = 0, {}
    for y in U:
        run = R.get(y - 1, 0) + 1
        R[y] = run
    zha = sum(1 for y in range(max(a, bisect.bisect_right(B, d - 10000, key=lambda b: b.date)), x + 1) if s.limit[y] and B[y].h >= s.limit[y][0] - 1e-6 and not D.is_up(s, y))
    e = x
    while e in R:
        e -= 1
    was = [y for y in U if y <= e]
    ds = tide.market()[0] if tide.ready() else []
    W = ds[bisect.bisect_right(ds, d - 10000):bisect.bisect_right(ds, d)]
    M = [marks(q) for q in W]
    top, lead = sum(i in m[0] for m in M), sum(i in m[1] for m in M)
    E = [y for y in U if y + 1 not in R and R[y] > 1]      # 每一波连板停在哪根
    lad = lambda q: [sum(min(R[y], 5) == b for y in q) for b in (2, 3, 4, 5)]
    n, mx = len(Y), max((R[y] for y in Y), default=0)
    L = [dict(d=B[y].date, b=R[y], o=round(B[y + 1].o / s.ref[y + 1] - 1, 4), c=round(B[y + 1].c / s.ref[y + 1] - 1, 4), up=int(D.is_up(s, y + 1))) if y < x and s.ref[y + 1] else dict(d=B[y].date, b=R[y]) for y in U[-10:]][::-1]
    r = dict(all=stat(s, U, x), y=stat(s, Y, x), zha=zha, mx=mx, mxa=max(R.values(), default=0), mxd=B[max(E, key=lambda y: (R[y], y))].date if E else 0, lb=lad([y for y in E if B[y].date > d - 10000]), lba=lad(E), gap=e - was[-1] + 1 if was and e < x else None, top=top, lead=lead, L=L, since=B[a].date if a < len(B) else 0,
             hot='活跃' if n >= 9 else '沉闷' if n <= 2 else '一般', rec='高' if top or lead >= 3 else '中' if lead or mx >= 3 else '低')
    if B[x].date == d:                                   # 日线没更新到那天的不记，更新了再算
        with _l:
            if len(_mem) > 3000:
                _mem.clear()
            _mem[key] = r
    return r


def blind(i, d):
    """训练里用的：去掉日期。"""
    r = gene(i, d)
    return r and dict({k: v for k, v in r.items() if k not in ('since', 'mxd')}, L=[{k: v for k, v in z.items() if k != 'd'} for z in r['L']])


def brief(i, d):
    """盯盘表上用的一行。"""
    r = gene(i, d)
    return r and {k: r[k] for k in ('all', 'y', 'mx', 'mxa', 'top', 'lead', 'hot', 'rec', 'since')}
