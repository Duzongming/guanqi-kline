"""最强风口：把一天的涨停股按题材分组，给出几天几板、几点封上。
题材名单是本机通达信现在的，不是当年的，看早年的只能参考；那天还没有的题材不用。"""
import json, os, re, threading, time, zlib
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


# 弱、中、强：2018～2026 年 16427 个「题材或行业 × 天」，按涨停只数加权。[多少个, 涨停股第二天平均开盘, 第二天又涨停占比, 开盘买到收盘平均]
# 2018～2021 和 2022 年以后分开看，又涨停占比都是 弱 < 中 < 强（17、22、28% 和 17、21、26%）；开盘买到收盘却是越强越亏，所以强不等于能追
RATE = [[4864, .019, .167, -.0014], [7751, .0242, .212, -.0032], [3812, .03, .268, -.0062]]


def rate(v, e):
    """这条线强不强 → {s: 分, q: 0 弱 1 中 2 强, why: [加分的], bad: [不足的]}。v：涨停的行，领头的在最前；e：extra 的结果。只看当天和以前。"""
    top, up, n, s, why, bad = v[0]['n'], sum(r['n'] > 1 for r in v), len(v), 0, [], []

    def add(p, t):
        nonlocal s
        s += p
        (why if p > 0 else bad).append(t)
    if top > 1:
        add(2 if top >= 4 else 1, '最高 %d 板' % top)
    else:
        bad.append('全是首板')
    if up > 1:
        add(2 if up >= 3 else 1, '连板 %d 只' % up)
    if n >= 6:
        add(2 if n >= 10 else 1, '涨停 %d 只' % n)
    if e['hot'] >= 3:
        add(1, '热了 10 天以上' if e['hot'] > 9 else '热了 %d 天' % e['hot'])
    if e['pn'] >= 2 and e['ret'] >= .04:
        add(1, '昨天涨停的今天平均 %+.1f%%' % (e['ret'] * 100))
    elif e['pn'] >= 2 and e['ret'] < .01:
        add(-1, '昨天涨停的今天平均 %+.1f%%' % (e['ret'] * 100))
    return dict(s=s, q=2 if s >= 4 else 1 if s >= 1 else 0, why=why, bad=bad)


def line(key, v, k):
    e = extra(key, k)
    return dict(e, rk=rate(v, e))


def extra(key, k):
    """这条线：最近 5 天每天涨停几只、连着几天有 3 只以上、今天炸了几只、昨天涨停的今天平均涨跌。"""
    ds, r = tide.market()[0], {}
    J = [tide.day(d)['L'] for d in ds[max(0, k - 9):k + 1]]
    n = [sum(1 for r in L if r['n'] and has(key, r['i'])) for L in J]
    hot = 0
    for x in reversed(n):
        if x < 3:
            break
        hot += 1
    t = [r for r in J[-1] if has(key, r['i'])]
    p = [r['chg'] for r in t if r['p']]
    return dict(n5=n[-5:], hot=hot, zha=sum(r['hit'] and not r['n'] for r in t), ret=round(sum(p) / len(p), 4) if p else None, pn=len(p))


_hi = {}


def past(k):
    """近一年辨识度高的 → {id: (最高几连板, 当过几天全市场最高板, 几天行业领头)}：当过最高板，或者 3 天以上行业领头。只查涨停档案，不读日线。"""
    from . import gene
    ds, top, lead, mx = tide.market()[0], {}, {}, {}
    for d in ds[:k + 1][-260:]:
        if d <= ds[k] - 10000:
            continue
        if d not in _hi:
            _hi[d] = {r['i']: r['n'] for r in tide.day(d)['L'] if r['n']}
        for i, n in _hi[d].items():
            mx[i] = max(mx.get(i, 0), n)
        a, b = gene.marks(d)
        for q, z in ((a, top), (b, lead)):
            for i in q:
                z[i] = z.get(i, 0) + 1
    return {i: (n, top.get(i, 0), lead.get(i, 0)) for i, n in mx.items() if i in top or lead.get(i, 0) > 2}


GP = ('高度', '主线', '人气和资金', '高辨识度', '负反馈')


def leaders(k, G=None):
    """第 k 天收盘后，第二天 9:25 该盯谁 → [(行, [角色], [为什么], [这条线的 key], 第几组)]，按 GP 五组排。只用到当天。
    高度：最高板、其他连板；主线：每个题材领头的、大题材里成交最大的；人气和资金：成交额最大、龙虎榜净买最多；高辨识度：近一年当过最高板或多次行业领头的；负反馈：断板、连板后炸板、高位大跌。"""
    ds = tide.market()[0]
    y = tide.day(ds[k])['L']
    G = G if G is not None else group(y, ds[k])
    out, at = {}, {r['i']: key for key, _, v in G if key for r in v}

    def add(p, r, role, why, key=''):
        o = out.setdefault(r['i'], (r, [], [], [key or at.get(r['i'], '')], p))
        o[1].append(role)
        o[2].append(why)
    up = sorted((r for r in y if r['n']), key=lambda r: (-r['n'], -r['amt'], r['i']))
    top = up[0]['n'] if up else 0
    if top > 1:
        for r in [r for r in up if r['n'] == top][:3]:
            add(0, r, '最高板', '全市场最高 %d 板，看高度还能不能往上走' % top)
        for r in [r for r in up if 1 < r['n'] < top][:5]:
            add(0, r, '连板', '%d 板%s，看能不能再进一板' % (r['n'], '，今天一字没怎么换手' if r['yz'] else ''))
    T = [g for g in G if g[0]]                            # 每个成片的题材（3 只以上涨停）都要有领头的
    for key, n, v in T:
        add(1, v[0], '领头', '#涨停 %d 只，它领头，看这条线还热不热' % len(v), key)
        o = out[v[0]['i']]
        if '最高板' not in o[1]:                           # 领头的归到主线，只有最高板留在高度
            out[v[0]['i']] = o[:4] + (1,)
    for key, n, v in T[:4]:
        r = max(v, key=lambda r: r['amt'])
        if len(v) >= 5 and r is not v[0]:
            add(1, r, '中军', '#里成交最大，%.1f 亿，看大资金还在不在' % r['amt'], key)
    for r in sorted(up, key=lambda r: -r['amt'])[:3]:
        add(2, r, '成交最大', '今天涨停股里成交额排前三，%.1f 亿' % r['amt'])
    N = sorted(((v[0], i) for i, v in nets([r['i'] for r in up], ds[k]).items() if v and v[0] > 0 and v[1] == 1), reverse=True)[:3]
    R = {r['i']: r for r in y}
    for v, i in N:
        add(2, R[i], '龙虎榜', '龙虎榜净买 %.2f 亿，今天涨停股里排前三' % (v / 1e8))
    old = past(k)
    for r in sorted((r for r in up if r['i'] in old), key=lambda r: (-old[r['i']][1], -old[r['i']][2], -r['amt'])):
        n, a, b = old[r['i']]
        s = '近一年' + '、'.join(['当过 %d 天全市场最高板' % a] * (a > 0) + ['%d 天行业领头' % b] * (b > 0))
        if r['n'] == 1 and n > 2:
            add(3, r, '老龙头', s + '，做到过 %d 连板，今天重新首板，看资金认不认' % n)
        else:
            add(3, r, '辨识度高', s + '，市场认得它，看有没有人接')
    K = tide.kings(k)
    for r in [r for r in K if not r['n']][:2]:
        add(4, r, '断板', '昨天最高的 %d 板今天断了，看高位还有没有人接' % r['p'])
    B = sorted((r for r in y if r['p'] > 1 and not r['n'] and r['i'] not in out), key=lambda r: (-r['p'], -r['amt'], r['i']))
    for r in [r for r in B if r['hit']][:2]:
        add(4, r, '炸板', '昨天 %d 板，今天冲到涨停没封住，看能不能反包' % r['p'])
    for r in sorted((r for r in B if r['chg'] <= -.07 and r['i'] not in out), key=lambda r: r['chg'])[:2]:
        add(4, r, '大跌', '昨天 %d 板，今天跌 %.1f%%，看恐慌还在不在扩散' % (r['p'], -r['chg'] * 100))
    return sorted(out.values(), key=lambda o: o[4])


_sh, _job, _jl, _src = {}, {}, threading.Lock(), [0]       # 算好的盯盘表 {日期: 存着的}，正在算的 {日期: 进度}


def _sig():
    """算法和档案都没变，存着的才能接着用。"""
    if not _src[0]:
        h = os.path.dirname(os.path.abspath(__file__))
        for f in ('hope.py', 'hope.json', 'gene.py', 'wind.py', 'tide.py'):
            try:
                with open(os.path.join(h, f), 'rb') as q:
                    _src[0] = zlib.crc32(q.read(), _src[0])
            except OSError:
                pass
    return [_src[0], tide.meta('t')]


def _kept(d):
    """存着的盯盘表；没有或者过期了是 None。"""
    v = _sh.get(d)
    if not v:
        v = D.cget('sheet_%d' % d)
        if v:
            _sh[d] = v
    return v if v and v['s'] == _sig() else None


def _calc(k, d, j, old):
    """盯哪几只先出来，再一只只算股性和预期；j 里随时能看到算到哪了。"""
    from . import gene, hope
    try:
        U, C = D.universe(), inds()[1]
        nm = lambda c: c[2:] if c[:2] == 'g:' else C.get(c, '')
        c, lh = tide.cycle(k), hope.lhb_ok(d)
        z = dict(d0=d, cyc=c and dict(c=c[0], f=tide.facts().get(c[0])), tip=tide.tips(k), mass=tide.mass(k))
        T = leaders(k)
        L = [dict(i=r['i'], n=U.get(r['i'], {}).get('name', r['i']), b=r['n'], role=a, why=[w.replace('#', '「%s」' % nm(c[0])) for w in y], line=nm(c[0]), p=GP[p], calc=1) for r, a, y, c, p in T]
        j.update(z=z, L=L)
        S = seals([x[0]['i'] for x in T if x[0]['n']], d)      # 一起取，比一只只快
        for q, (r, *_) in enumerate(T):
            if not j['hot']:
                time.sleep(.05)                          # 没人等着看，慢慢算，不抢正在用的页面
            x = dict(L[q], g=gene.brief(r['i'], d), e=hope.expect(r, k))
            x.pop('calc')
            L[q] = x
        v = dict(s=_sig(), t=time.time(), lhb=lh, seal=all(S.get(x[0]['i']) or x[0]['yz'] for x in T if x[0]['n']), n=(old or {}).get('n', 0) + 1, z=dict(z, L=L))
        v = json.loads(json.dumps(v))
        while len(_sh) > 30:
            _sh.pop(next(iter(_sh)), None)
        _sh[d] = v
        D.cput('sheet_%d' % d, v)
    except Exception as x:
        j['err'] = x
    finally:
        with _jl:
            _job.pop(d, None)
        j['ev'].set()


def start(k, hot=True):
    """→ (存着的盯盘表, 正在算的进度)，两样只有一样。存着的缺龙虎榜或分时，先用着，后台补算。"""
    from . import hope
    d = tide.market()[0][k]
    with _jl:
        v, j = _kept(d), _job.get(d)
        redo = v and not j and time.time() - v['t'] > 600 and (not v['lhb'] and hope.lhb_ok(d) or not v['seal'] and v['n'] < 4)
        if not v and not j or redo:
            j = _job[d] = dict(ev=threading.Event(), z=None, L=[], err=None, hot=hot)
            threading.Thread(target=_calc, args=(k, d, j, v), daemon=True).start()
        if j and hot:
            j['hot'] = True
        return (v['z'], None) if v else (None, j)


def sheet(k):
    """真实的盯盘表，存进交易计划用。"""
    z, j = start(k)
    if z:
        return z
    j['ev'].wait()
    if j['err']:
        raise j['err']
    return _sh[tide.market()[0][k]]['z']


def mine(p, plans):
    """同一天打算买的（交易计划里带开盘条件的），一起盯。"""
    from . import gene, hope
    import bisect
    out = []
    for x in plans:
        z = x.get('sp')
        if z and x.get('sid') and not x.get('done') and str(x.get('when'))[:10] == str(p.get('when'))[:10]:
            r = next((r for r in (tide.day(z.get('d0')) or {}).get('L', []) if r['i'] == x['sid']), None)
            out.append(dict(i=x['sid'], n=x.get('sidn') or x['sid'], b=r['n'] if r else 0, role=['计划买'], why=['开盘 %+.1f%%～%+.1f%% 才买' % (z['lo'] * 100, z['hi'] * 100)], line=z.get('line', ''), lo=z['lo'], hi=z['hi'], g=gene.brief(x['sid'], z['d0']) if z.get('d0') else None, e=hope.expect(r, bisect.bisect_left(tide.market()[0], z['d0'])) if r else None))
    return out


def compare(p, plans=()):
    """盯盘表到了那天 9:25 落在哪一档。有当天集合竞价就用竞价，没有就用日线的开盘价；都没有就还在等。"""
    from . import auc
    z, me = p['sheet'], mine(p, plans)
    wait = dict(state='wait', mine=me)
    w = int(str(p.get('when') or '')[:10].replace('-', '') or 0)
    ds = tide.market()[0]
    d = next((x for x in ds if x >= w), 0) if w else 0
    if not d:
        d = next((x for x in sorted(auc.dates()) if x >= w), 0) if w else 0
    if not d or d <= z['d0']:
        return wait
    return dict(judge(z, z['L'] + [m for m in me if all(m['i'] != y['i'] for y in z['L'])], d) or wait, mine=me)


def opened(d):
    """d 那天开得怎样 → (函数 品种 → (开盘涨跌, 竞价量占前一天多少), {品种: 收盘的行})。先用本机的集合竞价，没有就用日线开盘价；没收盘的那天第二项是空的。"""
    from . import auc
    ds = tide.market()[0]
    ix = (auc.index(d) or {}).get('ix', {})
    Y = {r['i']: r for r in (tide.day(d) or {}).get('L', [])} if d <= ds[-1] else {}

    def one(i):
        a = ix.get(i)
        if a and a[2] and a[5]:
            return a[2] / a[5] - 1, a[3] / a[6] if a[3] and a[6] else None
        return (Y[i]['gap'], None) if i in Y else (None, None)
    return one, Y


def after(d):
    """d 的下一个交易日；还没开盘、手上没有竞价是 0。"""
    from . import auc
    ds = tide.market()[0]
    return next((x for x in ds if x > d), 0) or next((x for x in sorted(auc.dates()) if x > d), 0)


def verdict(i, e, one, Y):
    g, v = one(i)
    r = Y.get(i)
    return dict(i=i, g=g, v=v, t=None if g is None else tide.tier(e, g), vt=None if v is None or not e else 0 if v < e['v'][0] else 2 if v > e['v'][1] else 1, c=r and r['chg'], b=r and r['n'])


def judge(z, L, d):
    """盯盘表 z 里的 L，和 d 那天真实的开盘比；一只都没有是 None。"""
    ds = tide.market()[0]
    one, Y = opened(d)
    out = [verdict(x['i'], x.get('e'), one, Y) for x in L]
    G = [g for r in tide.day(z['d0'])['L'] if r['n'] for g in [one(r['i'])[0]] if g is not None] if z['d0'] in ds else []
    m = sum(G) / len(G) if G else None
    if all(x['g'] is None for x in out):
        return None
    return dict(state='ok', d=d, L=out, m=m, mt=None if m is None else tide.tier(z.get('mass'), m), mn=len(G), done=bool(Y))


# 9:25 开成这样，历史上当天后来怎样。2018 年以来 2178 天、11 万只次。整体开得弱比开得强好、单只不及的比超的好，2022 年以前和 2023 年以后都成立；正常那档两段正负不一样
# 整体（不及、符合、超）：[天数, 昨天涨停的开盘买到收盘平均, 赚钱天数占比, 又涨停占比, 连板接力触板买次日开盘卖]
# 单只（不及、符合、超）：[开盘买到收盘平均, 赚的占比, 又涨停占比]，开盘就涨停买不进的不算进前两项
MORN = dict(all=[[560, .0013, .51, .18, -.0188], [1089, -.0013, .46, .22, -.0256], [529, -.0026, .44, .28, -.0273]], one=[[.0049, .478, .063], [-.0017, .464, .177], [-.0116, .463, .468]])


def morning(d, plans=()):
    """9:25 一页看完：前一天收盘定的预期，对照 d 那天的竞价。d 是 0 就看最近的一天，交易日开盘前是当天（等竞价）。"""
    import bisect
    from . import auc
    o = dict(ok=tide.ready(), run=tide.st['run'], p=tide.st['p'], err=tide.st['err'])
    if not o['ok']:
        return o
    ds, n, U = tide.market()[0], auc.bj(), D.universe()
    now = auc._num(n)
    days = sorted(set(ds[121:]) | {x for x in auc.dates() if x > ds[121]} | ({now} if n.weekday() < 5 and now not in auc._off else set()))
    j = bisect.bisect_left(days, d) if d in days else len(days) - 1
    t = days[j]
    k = bisect.bisect_left(ds, t) - 1
    o.update(d=t, now=t == now, d0=ds[k], prev=days[j - 1] if j else 0, next=days[j + 1] if j + 1 < len(days) else 0)
    if max((x for x in D.calendar() if x < t), default=0) > ds[k]:      # 前一天的档案还没接上，不拿更早的凑数
        return dict(o, stale=True)
    w = lambda p: int(str(p.get('when') or '')[:10].replace('-', '') or 0)
    P = [p for p in plans if ds[k] < w(p) <= t]
    old = next((p for p in P if p.get('sheet') and p['sheet'].get('d0') == ds[k]), None)
    z, j = (old['sheet'], None) if old else start(k)
    if j:                                                # 还没算好：先把盯哪几只给出去，算好一只补一只
        j['ev'].wait(1 if j['L'] else 2.5)
        if j['err']:
            raise j['err']
        z = (_kept(ds[k]) or {}).get('z')
        if not z:
            Lp = list(j['L'])
            z = dict(j['z'] or dict(d0=ds[k]), L=Lp)
            o['part'] = [sum('calc' not in x for x in Lp), len(Lp)]
    L = {x['i']: dict(x) for x in z['L']}
    for s in sorted({str(p['when']) for p in P if p.get('sp')}):
        for m in mine(dict(when=s), plans):
            L[m['i']] = dict(L.get(m['i']) or m, lo=m['lo'], hi=m['hi'], buy=True)
    L = list(L.values())
    one, Y = opened(t)
    q = judge(z, L, t)
    o.update(tip=z.get('tip'), mass=z.get('mass'), saved=bool(old), do=z.get('do'), have=bool(q), M=MORN)
    if not q:
        return dict(o, L=L)
    R = {r['i']: r for r in q['L']}
    top = lambda i: (.2 if i[2:4] in ('30', '68') else .1) - .002       # 高开到涨停价，买不进
    for x in L:
        x['r'] = dict(R[x['i']], z=(R[x['i']]['g'] or 0) >= top(x['i']))
    up = [r for r in tide.day(ds[k])['L'] if r['n']]
    G = [(r['i'], g) for r in up for g in [one(r['i'])[0]] if g is not None]
    ix = (auc.index(t) or {}).get('ix', {})
    A = [a[2] / a[5] - 1 for i, a in ix.items() if a[2] and a[5] and U.get(i, {}).get('kind') == 'A']
    T = []
    for key, nm, v in group(tide.day(ds[k])['L'], ds[k]):
        V = [g for r in v for g in [one(r['i'])[0]] if g is not None] if key else []
        if len(V) >= 3:
            T.append(dict(n=nm, m=round(sum(V) / len(V), 4), c=len(V), up=sum(g > 0 for g in V)))
    B = [Y[i] for i, g in G if i in Y]
    C = [(1 + Y[i]['chg']) / (1 + g) - 1 for i, g in G if i in Y and g < top(i)]
    return dict(o, L=L, m=q['m'], mt=q['mt'], c=dict(n=len(G), up=sum(g > 0 for _, g in G), z=sum(g >= top(i) for i, g in G), low=sum(g <= -.05 for _, g in G)), ab=dict(up=sum(g > 0 for g in A), dn=sum(g < 0 for g in A)) if A else None,
                auc=bool(ix), T=sorted(T, key=lambda x: -x['m']), res=dict(m=sum(C) / len(C) if C else None, up=sum(r['n'] > 0 for r in B), n=len(B)) if B else None)


def nets(ids, d):
    """{id: 那天龙虎榜净买(元)}；没上榜是 None。榜单底子还没补到那天的，一律不给，不假装没上榜。"""
    from . import lhb
    if lhb.whole() < d:
        return {}
    out = {}
    for i in ids:
        try:
            L = [q for q in lhb.of(i, d).get(d) or [] if q['d'] == 1] or lhb.of(i, d).get(d) or []
            out[i] = [L[0]['b'] - L[0]['s'], L[0]['d']] if L else None
        except Exception:
            pass
    return out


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
    G = [dict(n=n, L=[dict(i=r['i'], n=U.get(r['i'], {}).get('name', r['i']), ind=nm.get(ind.get(r['i']), ''), **{a: r[a] for a in ('dy', 'bn', 'yz', 'chg', 't', 'amt', 'g10')}, b=r['n'], cap=tide.cap(r), lk=tide.like(r['n'], r['t'], r['yz'])) for r in v], **(line(c, v, k) if c else {})) for c, n, v in group(y['L'], ds[k])]
    nmof = lambda i: U.get(i, {}).get('name', i)
    c, sh, nx = tide.cycle(k), sheet(k), after(ds[k])
    return dict(o, chk=judge(sh, sh['L'], nx) if nx else None, RT=RATE, d=ds[k], prev=ds[k - 1] if k else 0, next=ds[k + 1] if k + 1 < len(ds) else 0, last=ds[-1], first=ds[0], mood=tide.mood(k), sheet=sh, gates=tide.gates(), ix=tide.index(ds[k]), trend=tide.trend(k), kings=[dict(i=r['i'], n=nmof(r['i']), p=r['p'], b=r['n'], chg=r['chg'], hit=r['hit']) for r in tide.kings(k)], days=ds[max(0, k - 55):k + 1], g=G,
                dd=[dict(i=r['i'], n=U.get(r['i'], {}).get('name', r['i']), ind=nm.get(ind.get(r['i']), ''), chg=r['chg'], dd=r['dd']) for r in sorted(y['L'], key=lambda r: r['dd']) if r['dd'] <= tide.DD][:50], cyc=c and dict(c=c[0], why=tide.why(k), h=c[2], f=tide.facts().get(c[0])))
