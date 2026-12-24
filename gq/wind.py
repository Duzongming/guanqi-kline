"""最强风口：把一天的涨停股按题材分组，给出几天几板、几点封上。
题材名单是本机通达信现在的，不是当年的，看早年的只能参考；那天还没有的题材不用。"""
import re, threading, time
from . import data as D, tide

_gn, _ic, _sl = [None, None], [None], {}


def inds():
    if _ic[0] is None:
        I = D.industries()
        _ic[0] = {i: c for c, (_, L) in I.items() for i in L}, {c: n for c, (n, _) in I.items()}
    return _ic[0]


def themes(d):
    """那天已经有的题材 → [(名字, 成员)]；成员太多的（四百只以上）说明不了什么，不要。"""
    if _gn[0] is None:
        L = []
        try:
            t = D._hq('infoharbor_block.dat').decode('gbk', 'replace')
        except OSError:
            t = ''
        for x in re.split(r'(?m)^#', t):
            c = x.split('\n', 1)[0].split(',')
            if c[0][:3] == 'GN_' and '通达信' not in c[0] and c[0][3:5] != '含H' and c[0][3:5] != '含B' and len(c) > 3 and c[3].strip().isdigit():
                m = {D._MK.get(a, '') + b for a, b in re.findall(r'(\d)#(\d{6})', x)}
                if 8 <= len(m) <= 400:
                    L.append((c[0][3:], int(c[3]), m))
        _gn[:] = L, {n: m for n, _, m in L}
    return [(n, m) for n, c, m in _gn[0] if c <= d]


def has(key, i):
    """这只股票在不在这条线上。key：行业代码，或者 'g:题材名'。"""
    if not key:
        return False
    if key[:2] == 'g:':
        themes(0)
        return i in _gn[1].get(key[2:], ())
    return inds()[0].get(i) == key


def group(L, d):
    """涨停的行 → [(key, 名字, 行们)]，一只只放一组：先挑涨停占比突出的题材，剩下的按行业，再剩下的归「其他」。"""
    left, T, out, up = {r['i']: r for r in L if r['n']}, themes(d), [], lambda r: (-r['n'], -r['bn'], -r['amt'], r['i'])
    while left:
        c = [(len(u) / len(m) ** .5, n, u) for n, m in T for u in [m & left.keys()] if len(u) >= 3]
        if not c:
            break
        _, n, u = max(c, key=lambda x: x[:2])
        out.append(('g:' + n, n, sorted((left.pop(i) for i in u), key=up)))
    ind, nm = inds()
    H = {}
    for i, r in left.items():
        H.setdefault(ind.get(i, ''), []).append(r)
    rest = []
    for c, v in H.items():
        if c and len(v) >= 3:
            out.append((c, nm[c], sorted(v, key=up)))
        else:
            rest += v
    out.sort(key=lambda x: (-len(x[2]), -x[2][0]['n']))
    return out + ([('', '其他', sorted(rest, key=up))] if rest else [])


def seals(ids, d):
    """{id: [开盘后第几分钟头一次封上, 开过几次, 收盘封没封]}；没有分时的是 None。一次别太多，要联网取。"""
    from . import wave
    out = {}
    todo = [i for i in ids if (i, d) not in _sl]
    if len(_sl) > 20000:
        _sl.clear()

    def one(i):
        s = D.series(i)
        x = next((x for x in range(len(s.bars) - 1, -1, -1) if s.bars[x].date <= d), -1)
        if x < 0 or s.bars[x].date != d or not s.limit[x]:
            return
        if s.bars[x].l >= s.bars[x].h - 1e-6:
            _sl[i, d] = [0, 0, 1]                        # 一字，9:25 就封了
            return
        m = D.minutes_many(i, [d]).get(d)
        if m is not None:                                # 没取到（断网）的不记，下回再取
            _sl[i, d] = wave.seal(m, s.limit[x][0]) if m else None
    T = [threading.Thread(target=lambda q: [_q(one, i) for i in q], args=(todo[k::4],), daemon=True) for k in range(4) if todo[k::4]]
    [t.start() for t in T]
    [t.join(20) for t in T]
    return {i: _sl.get((i, d)) for i in ids}


def _q(f, i):
    try:
        f(i)
    except Exception:
        pass


def page(d=None):
    """当天（或挑的一天）的风口，真名真日期。"""
    ok = tide.ready()
    o = dict(ok=ok, run=tide.st['run'], p=tide.st['p'], err=tide.st['err'])
    if not ok:
        return o
    ds, X = tide.market()
    import bisect
    k = max(0, min(len(ds) - 1, bisect.bisect_right(ds, int(d)) - 1)) if d else len(ds) - 1
    y, U, (ind, nm) = tide.day(ds[k]), D.universe(), inds()
    G = [dict(n=n, L=[dict(i=r['i'], n=U.get(r['i'], {}).get('name', r['i']), ind=nm.get(ind.get(r['i']), ''), **{a: r[a] for a in ('dy', 'bn', 'yz', 'chg', 't', 'amt')}, b=r['n']) for r in v]) for _, n, v in group(y['L'], ds[k])]
    c = tide.cycle(k)
    return dict(o, d=ds[k], prev=ds[k - 1] if k else 0, next=ds[k + 1] if k + 1 < len(ds) else 0, last=ds[-1], first=ds[0], mood=tide.mood(k), days=ds[max(0, k - 55):k + 1], g=G,
                dd=[dict(i=r['i'], n=U.get(r['i'], {}).get('name', r['i']), ind=nm.get(ind.get(r['i']), ''), chg=r['chg'], dd=r['dd']) for r in sorted(y['L'], key=lambda r: r['dd']) if r['dd'] <= tide.DD][:50], cyc=c and dict(c=c[0], h=c[2]))
