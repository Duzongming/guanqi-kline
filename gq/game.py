"""短线实战：从历史里抽一段，连着过 20 个交易日。每天收盘定周期、仓位、主线、选股和计划，第二天看竞价执行，尾盘处理持仓。
股票、题材、日期都是真的（名字是现在的叫法）；按规则算的周期等你判完才给。
两种走法：盘中（g['live']）从 9:25 按分钟走到收盘，真金额、整手、逐笔撮合，见 pan.py；快速的只有开盘和尾盘两步，买卖按日线算：集合竞价按开盘价，打板按涨停价，尾盘按收盘价。"""
import bisect, json, random, statistics as S, threading, time
from . import data as D, db, gene, hope, pan, seal, tide, wind
from .engine import Reject

N, FEE, TAX = 20, .0003, .0005
CYC, CAP = tide.CYC, tide.CAP
EXIT = {'open': '次日开盘就卖', 'board': '不封板就卖', 'stop': '只看止损'}
_l = threading.RLock()


# ---------- 行情 ----------
def at(i, d):
    """(Series, 第几根)；那天没有行情（停牌）是 (Series, None)"""
    s = D.series(i)
    x = bisect.bisect_left(s.bars, d, key=lambda b: b.date)
    return s, x if x < len(s.bars) and s.bars[x].date == d else None


def quote(i, d):
    """那天的 开、高、低、收（都除以昨收）、是不是涨停、跌停、涨停价倍数。停牌是 None。"""
    return quo(*at(i, d))


def quo(s, x):
    if x is None or not s.ref[x]:
        return None
    b, r, l = s.bars[x], s.ref[x], s.limit[x]
    return dict(o=b.o / r, h=b.h / r, l=b.l / r, c=b.c / r, up=D.is_up(s, x), dn=D.is_down(s, x), u=l[0] / r if l else 9, d=l[1] / r if l else 0)


def fill(q, way):
    """按哪个价买到（除以昨收），买不到是 None 加原因。"""
    if not q:
        return None, '停牌'
    if way == 'open':
        return (None, '开盘就涨停，买不进') if q['o'] >= q['u'] - 1e-6 else (q['o'], '')
    if q['h'] < q['u'] - 1e-6:
        return None, '没摸到涨停'
    if q['o'] >= q['u'] - .015 and q['l'] >= q['o'] - .01 and q['up']:
        return None, '开盘就封死，排不进'
    return q['u'], ''


class Book:
    """账本：总资产从 1 开始，持仓按市值记，所以分红送股不影响。"""
    def __init__(b, z=None):
        z = z or {}
        b.cash, b.H, b.T, b.eq = z.get('cash', 1.0), z.get('H', []), z.get('T', []), z.get('eq', [1.0])

    def dump(b):
        return dict(cash=b.cash, H=b.H, T=b.T, eq=b.eq)

    def total(b):
        return b.cash + sum(h['v'] for h in b.H)

    def sell(b, h, p, t, why):
        """p：成交价除以昨收"""
        got = h['v'] * p * (1 - FEE - TAX)
        b.cash += got
        b.H.remove(h)
        b.T.append(dict({k: v for k, v in h.items() if k != 'v'}, t1=t, got=got, why=why))

    def buy(b, o, q, t, base):
        """o：计划里的一只。返回买到没有、原因"""
        p, why = fill(q, o['way'])
        if p is None:
            return False, why
        w = min(o['size'] * base, b.cash / (1 + FEE))
        if w < .005:
            return False, '没钱了'
        b.cash -= w * (1 + FEE)
        b.H.append(dict(i=o['i'], ind=o['ind'], t0=t, cost=w * (1 + FEE), v=w / p, gap=q['o'] - 1, lo=o['lo'], hi=o['hi'], way=o['way'], exit=o['exit'], stop=o['stop'], bad=0))
        return True, ''

    def close(b, Q):
        for h in b.H:
            if Q.get(h['i']):
                h['v'] *= Q[h['i']]['c']
        b.eq.append(b.total())


def follow(p):
    """真实的交易计划到了那天怎样：{state, d 哪天, o 开, c 收, hi 最高, fit 开盘在不在范围里, buy 买没买到, no 原因, gain 买到收盘, nx 第二天开盘、收盘比买价, odds}"""
    z = p.get('sp') or {}
    try:
        s, w = D.series(p['sid'], False), int(str(p.get('when') or '')[:10].replace('-', ''))
    except Exception:
        return dict(state='no')
    x = bisect.bisect_left(s.bars, w, key=lambda b: b.date)
    now, day = time.localtime(), int(time.strftime('%Y%m%d'))
    if x >= len(s.bars) or s.bars[x].date == day and now.tm_hour * 60 + now.tm_min < 905:
        from . import auc
        r = (auc.index(w) or {}).get('ix', {}).get(p['sid'])      # 当天 9:25 以后先看竞价
        if r and r[2] and r[5]:
            g = r[2] / r[5] - 1
            return dict(state='open', d=w, o=g, v=r[3] / r[6] if r[3] and r[6] else None, fit=z.get('lo', -1) - 1e-9 <= g <= z.get('hi', 1) + 1e-9)
        return dict(state='wait')
    q = quo(s, x)
    if not q or D.dt.datetime.strptime(str(s.bars[x].date), '%Y%m%d') - D.dt.datetime.strptime(str(w), '%Y%m%d') > D.dt.timedelta(days=12):
        return dict(state='no')                          # 停牌太久，不算那天的计划了
    lo, hi = z.get('lo', -1), z.get('hi', 1)
    b, no = fill(q, z.get('way') or 'open')
    o = dict(state='ok', d=s.bars[x].date, o=q['o'] - 1, c=q['c'] - 1, hi=q['h'] - 1, up=bool(q['up']), fit=lo - 1e-9 <= q['o'] - 1 <= hi + 1e-9, no=no, gain=q['c'] / b - 1 if b else None, odds=tide.opened(z['b'], q['o'] - 1) if z.get('b') and tide.ready() else None)
    y = quo(s, x + 1) if x + 1 < len(s.bars) and not (s.bars[x + 1].date == day and now.tm_hour * 60 + now.tm_min < 905) else None
    if b and y:
        o['nx'] = [q['c'] / b * y['o'] - 1, q['c'] / b * y['c'] - 1]
    return o


def due(h, q, t, tail):
    """按当初的计划该不该卖。tail：尾盘；否则是开盘。"""
    if t <= h['t0'] or not q:
        return ''
    if not tail:
        return '计划次日开盘卖' if h['exit'] == 'open' else ''
    if h['v'] * q['c'] / h['cost'] - 1 <= -h['stop']:
        return '到止损了'
    return '没封住板' if h['exit'] == 'board' and not q['up'] else ''


# ---------- 局 ----------
def load(gid):
    r = db.one("select * from items where id=? and kind='game'", gid)
    if not r:
        raise Reject('这一局不存在')
    g = json.loads(r['data'])
    if not g['done'] and not g.get('real'):
        named(g)
    return g


def named(g):
    """以前开的局用的是代号：换成真名，已经记下的话也换。"""
    old, ol = g['lab'], g['il']
    g.update(lab={}, il={}, real=1)
    M = {n: lab(g, i) for i, n in old.items()}
    for c in ol:
        glab(g, c)
    for c in g['ck']:
        c[1] = M.get(c[1], c[1])
    g['msg'] = [' '.join(M.get(w, w) for w in m.split(' ')) for m in g['msg']]


def save(gid, g):
    db.run('update items set data=? where id=?', db.J(g), gid)


def new(live=False, cap=100000):
    if not tide.ready():
        raise Reject('每天的市场档案还没建好，建好就能开始')
    if live and not pan.ready():
        raise Reject('每天的盘中异动名单还在整理，好了就能开始')
    ds = tide.market()[0]
    a, z = max(253, bisect.bisect_left(ds, 20180101)), len(ds) - N - 5
    if z <= a:
        raise Reject('本机日线太短，先补行情')
    used = [json.loads(r['data'])['ds'][0] for r in db.q("select data from items where kind='game'")]
    U = [bisect.bisect_left(ds, d) for d in used]
    L = [k for k in range(a, z) if all(abs(k - u) > N for u in U)] or list(range(a, z))
    k = random.choice(L)
    g = dict(ds=ds[k:k + N + 1], t=0, stage='plan', b=Book().dump(), P=[], pos=[0], ck=[], lab={}, il={}, real=1, done=False, t0=time.time(), msg=[])
    if live:
        g.update(live=1, cap0=num(cap, 10000, 1e8, '本金'), m=0, O=[], F=[], W=[], oid=0)
        pan.warm(g['ds'][1])
    return dict(id=db.run('insert into items(kind,t,data) values(?,?,?)', 'game', time.time(), db.J(g)))


def lab(g, i):
    """股票的名字，页面和后台都靠它认，不能重。"""
    L = g['lab']
    if i not in L:
        n = D.universe().get(i, {}).get('name') or i[2:]
        L[i] = n + i[2:] if n in L.values() else n
    return L[i]


def ilab(g, c):
    """行业、题材（'g:题材名'）的名字；行业和题材重名的，后来的加个括号。"""
    if not c:
        return ''
    L = g['il']
    if c not in L:
        n = real(c) or c
        L[c] = n + ('（题材）' if c[:2] == 'g:' else '（行业）') if n in L.values() or n == '其他' else n
    return L[c]


def glab(g, k):
    return ilab(g, k) or '其他'


def real(k):
    return k[2:] if k[:2] == 'g:' else wind.inds()[1].get(k, '')


def who(g, x):
    for i, n in g['lab'].items():
        if n == x:
            return i
    raise Reject('没有这只股票')


def board(g, t):
    """第 t 天收盘后能看到的市场。"""
    d, (ds, X) = g['ds'][t], tide.market()
    k, y, ind = bisect.bisect_left(ds, d), tide.day(d), wind.inds()[0]
    back = sorted((r for r in y['L'] if r['dd'] <= tide.DD), key=lambda r: r['dd'])
    L = sorted((r for r in y['L'] if r['n'] or r['p'] or r['hit']), key=lambda r: (-r['n'], -r['p'], -r['amt']))
    top = {}
    for r in L:
        c = ind.get(r['i'])
        if r['n']:
            top[c] = max(top.get(c, 0), r['n'])
    J = [tide.day(q)['h'] for q in ds[k - 4:k + 1]]
    H = sorted((c for c, h in y['h'].items() if h[0]), key=lambda c: (-y['h'][c][0], -y['h'][c][1], -y['h'][c][2]))[:12]
    rows = [dict(n=lab(g, r['i']), ind=ilab(g, ind.get(r['i'])), b=r['n'], p=r['p'], yz=r['yz'], hit=r['hit'], chg=r['chg'], t=r['t'], amt=r['amt'], g10=r['g10'], low=r['low'], dy=r['dy'], bn=r['bn'], cap=tide.cap(r), lk=tide.like(r['n'], r['t'], r['yz']) if r['n'] else None,
                 lead=bool(r['n'] and r['n'] == top.get(ind.get(r['i'])) and (y['h'].get(ind.get(r['i'])) or [0])[0] >= 3)) for r in L]
    G = [dict(n=glab(g, c), k=len(v), top=v[0]['n'], L=[lab(g, r['i']) for r in v], **(wind.line(c, v, k) if c else {})) for c, _, v in wind.group(y['L'], d)]
    ix = tide.index(d)
    tr = [dict({a: v for a, v in x.items() if a != 'd'}, c=x['c'] if j else None) for j, x in enumerate(tide.trend(k))]
    av = lambda q: round(S.mean(r['chg'] for r in q), 4) if q else None
    f = [r for r in L if r['n'] == 1]
    return dict(days=ds[max(0, k - 150):k + 1], RT=wind.RATE, mood=tide.mood(k), sheet=eye(g, k), gates=tide.gates(), ix=ix and {a: ix[a] for a in ('c', 'v', 'v5')}, trend=tr, kings=[dict(n=lab(g, r['i']), p=r['p'], b=r['n'], chg=r['chg'], hit=r['hit']) for r in tide.kings(k)], dd=[dict(n=lab(g, r['i']), ind=ilab(g, ind.get(r['i'])), chg=r['chg'], dd=r['dd']) for r in back[:30]], rows=rows, inds=[dict(n=ilab(g, c), up=y['h'][c][0], top=y['h'][c][1], chg=y['h'][c][2], n5=[(h.get(c) or [0])[0] for h in J]) for c in H], gn=G,
                hl=dict(hi=av([r for r in L if r['p'] >= 2]), hn=sum(r['p'] >= 2 for r in L), first=len(f), low=sum(r['low'] < .3 for r in f)))


def look(g, t):
    """昨晚的盯盘表，今天 9:25 落在哪一档。"""
    k = bisect.bisect_left(tide.market()[0], g['ds'][t]) - 1
    z = eye(g, k)
    z['A'] = []                                          # 开盘另外放：x['g'] 是股性，不能盖掉
    for x in z['L']:
        q = quote(who(g, x['n']), g['ds'][t])
        v = round(q['o'] - 1, 4) if q else None
        z['A'].append(dict(n=x['n'], g=v, t=tide.tier(x['e'], v) if q else None))
    L = [r['gap'] for r in tide.day(g['ds'][t])['L'] if r['p']]
    z['mt'] = tide.tier(z['mass'], sum(L) / len(L)) if L else None
    return z


def dawn(g, t):
    """第 t 天 9:25 就能看到的：昨天涨停的、连板的、最高板的开得怎样，和前一天早上比。"""
    def f(d):
        L = [r for r in tide.day(d)['L'] if r['p']]
        av = lambda q: round(S.mean(r['gap'] for r in q), 4) if q else None
        return dict(n=len(L), gap=av(L), lian=av([r for r in L if r['p'] > 1]), low=round(sum(r['gap'] < 0 for r in L) / len(L), 3) if L else None), L
    ds = tide.market()[0]
    a = f(g['ds'][t])[0]
    return dict(now=a, was=f(ds[bisect.bisect_left(ds, g['ds'][t]) - 1])[0], eye=look(g, t))


def mates(g, t, x):
    """同一条线上昨天涨停的，今天平均开多少 → [只数, 平均]。先看它所在的主线、备选，再看行业。"""
    p = g['P'][t - 1]
    key = next((k for k in (p['main'], p['sub'], x['ind']) if wind.has(k, x['i'])), '')
    L = [r['gap'] for r in tide.day(g['ds'][t])['L'] if r['p'] and r['i'] != x['i'] and wind.has(key, r['i'])]
    return [len(L), round(S.mean(L), 4)] if L else None


def eye(g, k):
    """明早 9:25 盯谁。"""
    L = wind.leaders(k)
    wind.seals([x[0]['i'] for x in L if x[0]['n']], tide.market()[0][k])
    return dict(mass=tide.mass(k), L=[dict(n=lab(g, r['i']), b=r['n'], role=a, why=[w.replace('#', '「%s」' % glab(g, c[0])) for w in y], line=glab(g, c[0]) if c[0] else '', g=gene.brief(r['i'], tide.market()[0][k]), e=hope.expect(r, k, True), p=wind.GP[p]) for r, a, y, c, p in L])


def rule(g, t):
    ds = tide.market()[0]
    c = tide.cycle(bisect.bisect_left(ds, g['ds'][t]))
    return c and dict(c=c[0], ok=c[1], h=c[2], d=c[3])


def hold(g, b, stage):
    """持仓。开盘阶段只知道开盘价，尾盘才知道收盘价。"""
    out = []
    for h in b.H:
        q = quote(h['i'], g['ds'][g['t']]) if stage != 'plan' else None
        k = q['o'] if stage == 'open' and q else q['c'] if stage == 'tail' and q else 1
        o = dict(n=lab(g, h['i']), ind=ilab(g, h['ind']), v=h['v'] * k / b.total(), gain=h['v'] * k / h['cost'] - 1, day=g['t'] - h['t0'], exit=h['exit'], stop=h['stop'], halt=stage != 'plan' and not q, chg=k - 1 if q else None)
        if stage == 'tail':
            o['up'] = bool(q and q['up'])
        if stage != 'plan':
            lim = q and (q['o'] <= q['d'] + 1e-6 if stage == 'open' else q['dn'])
            o['can'] = bool(q) and g['t'] > h['t0'] and not lim
            o['no'] = '' if o['can'] else '停牌' if not q else '今天刚买，明天才能卖' if g['t'] <= h['t0'] else '跌停，卖不出'
            o['due'] = due(h, q, g['t'], stage == 'tail')
        z = g.get('live') and next((x for x in out if x['n'] == o['n']), None)
        if z:                                            # 分几次买的合成一行
            k = z['v'] / (1 + z['gain']) + o['v'] / (1 + o['gain'])
            z['v'] += o['v']
            z['gain'] = z['v'] / k - 1
            continue
        out.append(o)
    return out


def show(gid, g=None):
    g = g or load(gid)
    if g['done']:
        return dict(id=gid, done=True, **g['r'])
    n, b, t = len(g['lab']), Book(g['b']), g['t']
    o = dict(id=gid, done=False, t=t, d=g['ds'][t], n=N, stage=g['stage'], eq=b.eq, cash=b.cash / b.total(), pos=g['pos'], H=hold(g, b, g['stage']) if g['stage'] != 'live' else [], msg=g['msg'], cap=CAP)
    if g.get('live'):
        o.update(live=1, cap0=g['cap0'], money=round(b.total() * g['cap0'], 2))
    if g['stage'] == 'plan':
        o['mk'] = board(g, t)
        o['back'] = back(g, t - 1) if t else None
    elif g['stage'] == 'live':
        p = g['P'][-1]
        o['plan'] = dict(c=p['c'], cap=p['cap'], main=real(p['main']), sub=real(p['sub']), K=[dict(n=lab(g, x['i']), lo=x['lo'], hi=x['hi'], way=x['way'], size=x['size'], exit=x['exit'], stop=x['stop'], note=x.get('note', ''), gap=pan.gap(g['ds'][t], x['i'])) for x in p['K']])
        o['back'], o['dawn'], o['fee'] = back(g, t - 1), dawn(g, t), g['ds'][t] >= 20230828
        if o['back']:
            o['back']['tip'] = tide.tips(bisect.bisect_left(tide.market()[0], g['ds'][t - 1]))
        o['pan'] = screen(g, b, pan.day(g['ds'][t]), -1)
    else:
        p = g['P'][-1]
        o['plan'] = dict(c=p['c'], cap=p['cap'])
        o['back'] = back(g, t - 1)
        if g['stage'] == 'tail':
            j = bisect.bisect_left(tide.market()[0], g['ds'][t])
            o['now'] = [{a: tide.market()[1][y][a] for a in ('up', 'down', 'zha', 'top', 'ret', 'lret')} for y in (j, j - 1)]
        if g['stage'] == 'open':
            if o['back']:                                    # 周期已经判过了，才给提示；只用到刚收盘那天
                o['back']['tip'] = tide.tips(bisect.bisect_left(tide.market()[0], g['ds'][t - 1]))
            o['K'], o['dawn'] = [], dawn(g, t)
            was = {r['i']: r['n'] for r in tide.day(g['ds'][t - 1])['L']}
            for x in p['K']:
                q = quote(x['i'], g['ds'][t])
                o['K'].append(dict(n=lab(g, x['i']), ind=ilab(g, x['ind']), gap=q['o'] - 1 if q else None, lo=x['lo'], hi=x['hi'], way=x['way'], size=x['size'], exit=x['exit'], stop=x['stop'], b=was.get(x['i'], 0), mates=mates(g, t, x), odds=tide.opened(was[x['i']], q['o'] - 1) if q and was.get(x['i']) else None,
                                   fit=bool(q) and x['lo'] - 1e-9 <= q['o'] - 1 <= x['hi'] + 1e-9, no='停牌' if not q else '开盘就涨停' if x['way'] == 'open' and q['o'] >= q['u'] - 1e-6 else ''))
    if len(g['lab']) != n:
        save(gid, g)
    return o


def back(g, t):
    """第 t 天你判的周期对不对。规则只用到那天，不泄露后面。"""
    r = rule(g, t)
    return r and dict(r, you=g['P'][t]['c'] if t < len(g['P']) else '', fact=tide.facts().get(r['c']))


def num(v, a, z, what):
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise Reject('%s要填数字' % what)
    if not a <= v <= z:                                  # nan 也过不去
        raise Reject('%s不对' % what)
    return v


def step(gid, a):
    with _l:
        g = load(gid)
        if g['done']:
            return show(gid, g)
        if a.get('act') == 'end':
            finish(g)
            save(gid, g)
            return show(gid, g)
        if a.get('t') != g['t'] or a.get('stage') != g['stage']:
            raise Reject('这一步已经走过了，刷新看看')
        b = Book(g['b'])
        dict(plan=plan, open=opened, tail=tail, live=shut)[g['stage']](g, b, a)
        g['b'] = b.dump()
        save(gid, g)
        return show(gid, g)


def plan(g, b, a):
    c = a.get('c') or ''
    if c and c not in CYC:
        raise Reject('没有这个周期')
    cap = num(a.get('cap', 0), 0, 1, '仓位上限')
    il = {v: k for k, v in g['il'].items()}
    ind, K, seen = wind.inds()[0], [], set()
    for x in (a.get('K') or [])[:3]:
        i = who(g, x.get('n'))
        if i in seen or any(h['i'] == i for h in b.H):
            raise Reject('%s 已经有了' % x['n'])
        seen.add(i)
        if x.get('way') not in ('open', 'board') or x.get('exit') not in EXIT:
            raise Reject('买法或卖法没选')
        lo, hi = num(x.get('lo'), -.3, .3, '低开下限'), num(x.get('hi'), -.3, .3, '高开上限')
        if lo > hi:
            raise Reject('开盘范围写反了')
        K.append(dict(i=i, ind=ind.get(i, ''), way=x['way'], exit=x['exit'], lo=lo, hi=hi, size=num(x.get('size'), .05, 1, '仓位'), stop=num(x.get('stop'), .01, .5, '止损'), note=str(x.get('note') or '').strip()[:60]))
    g['P'].append(dict(c=c, cap=cap, main=il.get(a.get('main'), ''), sub=il.get(a.get('sub'), ''), K=K, acts=[]))
    g['t'] += 1
    g['msg'] = []
    if g.get('live'):
        begin(g, b, a)
    elif K or b.H:
        g['stage'] = 'open'
    else:
        over(g, b)


# ---------- 盘中 ----------
# 账本里的钱仍是「本金的几倍」，乘 cap0 就是元；持仓多记 q 股数、px 买入均价、oid 哪张单子买的。
def begin(g, b, a):
    """第二天 9:25：除权、隔夜单和竞价单先撮合。"""
    c0, d, p = g['cap0'], g['ds'][g['t']], g['P'][-1]
    g['b0'] = b.dump()                                   # 中途结束时退回到这里
    g['b0'] = json.loads(json.dumps(g['b0']))
    g.update(m=0, O=[], F=[], W=[], stage='live')
    if a.get('skip') and not p['K'] and not b.H:         # 空仓，直接过一天
        return over(g, b)
    y = pan.day(d)
    for h in b.H:
        s, x = at(h['i'], d)
        r = s.factor[x] / s.factor[x - 1] if x else 1
        if r > 1.00001:                                  # 除权除息：总值不变，折成更多的股
            q = int(h['q'] * r)
            b.cash += (h['q'] * r - q) * s.ref[x] / c0
            h['px'], h['q'], h['v'] = h['px'] / r, q, q * s.ref[x] / c0
            g['msg'].append('%s 今天除权（%s），按总值不变折成 %d 股' % (lab(g, h['i']), s.label[x] or '除权', q))
    au = set(a.get('auc') or [])
    for i in dict.fromkeys(h['i'] for h in b.H):
        z = y.add(i)
        if z and lab(g, i) in au:
            put(g, b, y, dict(i=i, side=-1, p=z['dn'] or D.rnd(z['ref'] * .7), q=sum(h['q'] for h in b.H if h['i'] == i), why='计划开盘卖'), 0)
    for x in p['K']:
        z = y.add(x['i'])
        n = lab(g, x['i'])
        if not z:
            g['msg'].append('%s 今天停牌' % n)
        elif x['way'] == 'open':
            pr = D.rnd(z['ref'] * (1 + x['hi']))
            pr = min(pr, z['u'] or pr)
            q = pan.full(x['i'], min(x['size'] * b.total() * c0, free(g, b)), pr)
            if q:
                put(g, b, y, dict(i=x['i'], side=1, p=pr, q=q, why='昨晚挂的单'), 0)
            else:
                g['msg'].append('%s 一手要 %.0f 元，%g 成仓不够，没挂单' % (n, pr * (200 if x['i'][:5] == 'sh688' else 100), x['size'] * 10))
    for o in list(g['O']):
        fills(g, b, y, o, pan.opening(o, y.S[o['i']]), 0)


def free(g, b):
    """还能用的钱（元）：减掉买单冻结的。"""
    return b.cash * g['cap0'] - sum(o['left'] * o['p'] * 1.0003 + 5 for o in g['O'] if o['side'] > 0)


def able(g, b, i):
    """今天能卖、还没挂出去的股数（T+1）"""
    return sum(h['q'] for h in b.H if h['i'] == i and h['t0'] < g['t']) - sum(o['left'] for o in g['O'] if o['side'] < 0 and o['i'] == i)


def put(g, b, y, a, m):
    """挂一张单。a：{i, side, p, q, stop 条件单的触发价, why}"""
    i, side, z = a['i'], 1 if int(a['side']) > 0 else -1, y.S[a['i']]
    p, stop = D.rnd(num(a['p'], .01, 1e5, '价格')), D.rnd(num(a.get('stop') or 0, 0, 1e5, '触发价'))
    if stop:
        side, p = -1, z['dn'] or D.rnd(z['ref'] * .5)
    if z['u'] and not z['dn'] - 1e-6 <= p <= z['u'] + 1e-6:
        raise Reject('价格要在跌停 %.2f 到涨停 %.2f 之间' % (z['dn'], z['u']))
    can = able(g, b, i)
    try:
        q = pan.lot(i, a['q'], side, can)
    except (TypeError, ValueError, OverflowError):
        raise Reject('数量不对')
    if side > 0:
        need = q * p * 1.0003 + 5
        if need > free(g, b) + .01:
            raise Reject('钱不够：要 %.0f 元，可用 %.0f 元' % (need, max(0, free(g, b))))
    elif q > can:
        raise Reject('今天买的明天才能卖' if can <= 0 and any(h['i'] == i for h in b.H) and not any(o['i'] == i and o['side'] < 0 for o in g['O']) else '最多能卖 %d 股' % max(0, can))
    if stop and stop >= y.px(i, m) - 1e-6:
        raise Reject('触发价要低于现价 %.2f' % y.px(i, m))
    g['oid'] += 1
    o = dict(id=g['oid'], i=i, side=side, p=p, q=q, left=q, stop=stop, cond=stop, amt=0.0, fee=0.0, m=m, why=str(a.get('why') or ''))
    o['ahead'] = round(pan.ahead(y, o, m))
    g['O'].append(o)
    return o


def fills(g, b, y, o, L, m):
    """成交记进账本。L：[(价, 股)]"""
    c0, d, i, t = g['cap0'], g['ds'][g['t']], o['i'], g['t']
    for p, n in L:
        was, o['amt'] = o['fee'], o['amt'] + p * n
        o['fee'] = pan.fee(o['side'], o['amt'], d)
        f = o['fee'] - was
        if o['side'] > 0:
            b.cash -= (p * n + f) / c0
            h = next((h for h in b.H if h.get('oid') == o['id']), None)
            if not h:
                k = next((x for x in g['P'][-1]['K'] if x['i'] == i), None)
                z = y.S[i]
                h = dict(i=i, ind=wind.inds()[0].get(i, ''), t0=t, cost=0.0, v=0.0, gap=z['o'] / z['ref'] - 1, lo=k['lo'] if k else -1, hi=k['hi'] if k else 1, way='live', exit=k['exit'] if k else 'board', stop=k['stop'] if k else .05, bad=0,
                         q=0, px=0.0, oid=o['id'], m=m, tmp=int(not k))
                b.H.append(h)
            h['px'] = (h['px'] * h['q'] + p * n) / (h['q'] + n)
            h['q'] += n
            h['cost'] += (p * n + f) / c0
            h['v'] = h['q'] * y.S[i]['ref'] / c0          # 收盘时再乘当天涨跌
        else:
            b.cash += (p * n - f) / c0
            left = n
            for h in [h for h in b.H if h['i'] == i and h['t0'] < t]:
                k = min(left, h['q'])
                if not k:
                    break
                w = k / h['q']
                got = (p * k - f * k / n) / c0
                x = next((x for x in b.T if x.get('so') == o['id'] and x['oid'] == h['oid'] and x['t1'] == t), None)
                if x:
                    x['sx'] = (x['sx'] * x['q'] + p * k) / (x['q'] + k)
                    x['q'] += k
                    x['cost'] += h['cost'] * w
                    x['got'] += got
                else:
                    b.T.append(dict({a: v for a, v in h.items() if a != 'v'}, q=k, cost=h['cost'] * w, t1=t, got=got, why='%s %s卖出' % (pan.hm(m), '止损条件单' if o.get('hit') else '竞价' if not m else ''), so=o['id'], sx=p, m1=m))
                h['q'] -= k
                h['cost'] *= 1 - w
                h['v'] *= 1 - w
                left -= k
            b.H[:] = [h for h in b.H if h['q'] > 0]
        g['F'].append(dict(m=m, i=i, side=o['side'], p=p, q=n, fee=round(f, 2), o=o['id']))
    if o['left'] <= 0 and o in g['O']:
        g['O'].remove(o)


def screen(g, b, y, frm, sel=None):
    """界面要的眼前这一刻。"""
    m, c0 = g['m'], g['cap0']
    nm, N = lambda i: lab(g, i), len(g['lab'])
    ext = [x['i'] for x in g['P'][-1]['K']] + [h['i'] for h in b.H] + g['W']
    o = pan.board(y, m, frm, nm, ext)
    H, mk = {}, 0.0
    for h in b.H:
        px = y.px(h['i'], m) if h['i'] in y.S else quote_px(h['i'], g['ds'][g['t']])
        mk += h['q'] * px
        z = H.setdefault(h['i'], dict(n=nm(h['i']), q=0, can=0, cost=0.0, px=px, halt=h['i'] not in y.S, day=0, exit=h['exit'], stop=h['stop']))
        z['q'] += h['q']
        z['cost'] += h['cost'] * c0
        z['day'] = max(z['day'], g['t'] - h['t0'])
    for i, z in H.items():
        z['can'] = 0 if z['halt'] else max(0, able(g, b, i))
        z['gain'] = z['q'] * z['px'] / z['cost'] - 1
        z['pnl'] = round(z['q'] * z['px'] - z['cost'], 2)
        z['cost'] = round(z['cost'] / z['q'], 3)
    tot = b.cash * c0 + mk
    o.update(H=list(H.values()), O=[dict(id=q['id'], n=nm(q['i']), side=q['side'], p=q['p'], q=q['q'], left=q['left'], stop=q['cond'], t=pan.hm(q['m']), wait=0 if (q['p'] - y.px(q['i'], m)) * q['side'] > 1e-6 and not q['cond'] else max(0, round(q['ahead'])), hit=q.get('hit', 0)) for q in g['O']],
             F=[dict(f, n=nm(f['i']), t=pan.hm(f['m'])) for f in g['F']], cash=round(free(g, b), 2), total=round(tot, 2), day=round(tot - total0(g), 2), mkv=round(mk, 2), W=[nm(i) for i in g['W']], K=[nm(x['i']) for x in g['P'][-1]['K']])
    if sel and y.add(sel):                               # 停牌的没有分时，别挡住往下走
        o['look'] = dict(pan.look(y, sel, m, frm), n=nm(sel), i=sel)
    o['new'] = len(g['lab']) != N
    return o


def quote_px(i, d):
    """停牌的按最近一次收盘价"""
    s = D.series(i)
    return s.bars[max(0, bisect.bisect_right(s.bars, d, key=lambda b: b.date) - 1)].c


def total0(g):
    z = g['b0']
    return (z['cash'] + sum(h['v'] for h in z['H'])) * g['cap0']


def live(gid, a):
    """盘中的一步：tick 走 k 分钟，buy / sell / stop 下单，cancel 撤单，look 看一只，add / del 自选。"""
    with _l:
        g = load(gid)
        if g['done'] or g['stage'] != 'live' or a.get('t') != g['t']:
            raise Reject('这一天已经收盘了，刷新看看')
        b, y, op, m = Book(g['b']), pan.day(g['ds'][g['t']]), a.get('op'), g['m']
        sel = who(g, a['n']) if a.get('n') else None
        frm = m
        if op == 'tick':
            if a.get('m') != m:
                raise Reject('这一分钟已经走过了')
            for _ in range(max(1, min(240, int(a.get('k') or 1)))):
                if g['m'] >= 240:
                    break
                g['m'] += 1
                n = len(g['F'])
                for o in list(g['O']):
                    fills(g, b, y, o, pan.match(o, y.trades(o['i'])[g['m'] - 1]), g['m'])
                if len(g['F']) > n and a.get('k', 1) > 1:    # 有成交就停下来看
                    break
        elif op in ('buy', 'sell', 'stop'):
            if m >= 240:
                raise Reject('已经收盘了')
            if not sel or not y.add(sel):
                raise Reject('这只股票今天停牌，或者没有分时')
            put(g, b, y, dict(i=sel, side=1 if op == 'buy' else -1, p=a.get('p') or .01, q=a.get('q'), stop=a.get('p') if op == 'stop' else 0), m)
        elif op == 'cancel':
            if 237 <= m < 240:
                raise Reject('14:57 以后是收盘竞价，不能撤单')
            g['O'] = [o for o in g['O'] if a.get('o') != 'all' and o['id'] != a.get('o')]
        elif op == 'add':
            i = a.get('i')
            if D.universe().get(i, {}).get('kind') != 'A' or not y.add(i):
                raise Reject('这只股票那天停牌，或者没有分时')
            if i not in g['W']:
                g['W'].append(i)
            sel = i
        elif op == 'del':
            g['W'] = [i for i in g['W'] if i != sel]
            sel = None
        if op == 'look' and sel and not y.add(sel):
            raise Reject('这只股票今天停牌，或者没有分时')
        r = screen(g, b, y, frm, sel)
        if op != 'look' or r['new']:
            g['b'] = b.dump()
            save(gid, g)
        return r


def shut(g, b, a):
    """收盘：没走完的先走完，照计划做没做记下来。"""
    y, t, p, ck = pan.day(g['ds'][g['t']]), g['t'], g['P'][-1], g['ck']
    while g['m'] < 240:
        g['m'] += 1
        for o in list(g['O']):
            fills(g, b, y, o, pan.match(o, y.trades(o['i'])[g['m'] - 1]), g['m'])
    got = {f['i'] for f in g['F'] if f['side'] > 0}
    for x in p['K']:
        q, n = quote(x['i'], g['ds'][t]), lab(g, x['i'])
        fit = bool(q) and x['lo'] - 1e-9 <= q['o'] - 1 <= x['hi'] + 1e-9
        if x['i'] in got:
            p['acts'].append([x['i'], 'buy', ''])
            ck.append([t, n, int(fit), '照计划买' if fit else '开盘不在计划范围里，还是买了'])
        else:
            tried = any(o['i'] == x['i'] and o['side'] > 0 for o in g['O'])
            p['acts'].append([x['i'], 'miss' if tried else 'skip', '挂了单，没成交' if tried else ''])
            if q and not tried:
                ck.append([t, n, .5 if fit else 1, '开盘符合计划，却没买' if fit else '不符合计划，放弃了'])
    for i in got - {x['i'] for x in p['K']}:
        ck.append([t, lab(g, i), .5, '不在昨晚的计划里，盘中临时买的'])
    sold = {f['i'] for f in g['F'] if f['side'] < 0}
    for h in b.H:
        q = quote(h['i'], g['ds'][t])
        w = q and t > h['t0'] and (due(h, q, t, False) or due(h, q, t, True))
        if w and not q['dn'] and h['i'] not in sold:
            h['bad'] = 1
            ck.append([t, lab(g, h['i']), 0, w + '，没卖'])
    for i in sold:
        ck.append([t, lab(g, i), 1, '卖出了'])
    say = {}
    for f in g['F']:
        z = say.setdefault((f['i'], f['side']), [0, 0.0])
        z[0] += f['q']
        z[1] += f['q'] * f['p']
    g['msg'] = ['%s %s %d 股，均价 %.2f' % (lab(g, i), '买进' if k > 0 else '卖出', v[0], v[1] / v[0]) for (i, k), v in say.items()] + ['%s 的%s单没成交，收盘自动撤了' % (lab(g, o['i']), '买' if o['side'] > 0 else '条件' if o['cond'] else '卖') for o in g['O']]
    g.update(O=[])
    over(g, b)


def opened(g, b, a):
    t, d, p = g['t'], g['ds'][g['t']], g['P'][-1]
    Q = {i: quote(i, d) for i in {h['i'] for h in b.H} | {x['i'] for x in p['K']}}
    say, ck = [], g['ck']
    S1 = {who(g, n) for n in a.get('sell') or []}
    base = b.total()
    for h in list(b.H):
        q, w = Q[h['i']], due(h, Q[h['i']], t, False)
        n = lab(g, h['i'])
        can = q and t > h['t0'] and q['o'] > q['d'] + 1e-6
        if h['i'] in S1:
            if not can:
                raise Reject('%s 现在卖不了' % n)
            if w:
                ck.append([t, n, 1, '照计划开盘卖'])
            b.sell(h, q['o'], t, w or '开盘卖出')
            say.append('%s 开盘卖出，%+.1f%%' % (n, (b.T[-1]['got'] / h['cost'] - 1) * 100))
        elif w and can:
            h['bad'] = 1
            ck.append([t, n, 0, '说好次日开盘卖，没卖'])
    B1 = {who(g, n) for n in a.get('buy') or []}
    for x in p['K']:
        q, n = Q[x['i']], lab(g, x['i'])
        fit = bool(q) and x['lo'] - 1e-9 <= q['o'] - 1 <= x['hi'] + 1e-9
        if x['i'] in B1:
            ok, why = b.buy(x, q, t, base)
            say.append('%s %s' % (n, '买进了' if ok else '没买到：' + why))
            p['acts'].append([x['i'], 'buy' if ok else 'miss', why])
            if q:
                ck.append([t, n, int(fit), '照计划买' if fit else '开盘不在计划范围里，还是买了'])
        else:
            p['acts'].append([x['i'], 'skip', ''])
            can = q and fill(q, 'open')[0] is not None or x['way'] == 'board' and q
            if can:
                ck.append([t, n, .5 if fit else 1, '开盘符合计划，却没买' if fit else '不符合计划，放弃了'])
    g['msg'] = say
    if any(t > h['t0'] and Q.get(h['i']) for h in b.H):
        g['stage'] = 'tail'
    else:
        over(g, b)


def tail(g, b, a):
    t, d = g['t'], g['ds'][g['t']]
    S1 = {who(g, n) for n in a.get('sell') or []}
    for h in list(b.H):
        q = quote(h['i'], d)
        n, w = lab(g, h['i']), due(h, q, t, True)
        can = q and t > h['t0'] and not q['dn']
        if h['i'] in S1:
            if not can:
                raise Reject('%s 现在卖不了' % n)
            if w:
                g['ck'].append([t, n, 1, '照计划卖：' + w])
            b.sell(h, q['c'], t, w or '尾盘卖出')
            g['msg'].append('%s 尾盘卖出，%+.1f%%' % (n, (b.T[-1]['got'] / h['cost'] - 1) * 100))
        elif w and can:
            h['bad'] = 1
            g['ck'].append([t, n, 0, w + '，没卖'])
    over(g, b)


def over(g, b):
    """收盘。"""
    t = g['t']
    b.close({h['i']: quote(h['i'], g['ds'][t]) for h in b.H})
    g['pos'].append(round(1 - b.cash / b.total(), 4))
    cap = g['P'][-1]['cap']
    if g['pos'][-1] > .005 or g['P'][-1]['K']:
        ok = g['pos'][-1] <= cap + .03
        g['ck'].append([t, '', int(ok), '仓位没超自己定的上限' if ok else '仓位 %d%%，超过自己定的 %d%%' % (g['pos'][-1] * 100, cap * 100)])
    g['stage'] = 'plan'
    if g.get('live') and t < N:
        pan.warm(g['ds'][t + 1])
    if t >= N:
        g['b'] = b.dump()
        finish(g)
        b.__init__(g['b'])


# ---------- 结算 ----------
def ahead(ds, k, n=3):
    """第 k 天之后 n 天，各行业和全市场的平均涨跌合计 → ({行业: 涨跌}, 市场)"""
    R, M = {}, 0.0
    for d in ds[k + 1:k + 1 + n]:
        h = {c: v for c, v in tide.day(d)['h'].items() if v[3] >= 5}
        M += sum(v[2] * v[3] for v in h.values()) / max(1, sum(v[3] for v in h.values()))
        for c, v in h.items():
            R[c] = R.get(c, 0) + v[2]
    return R, M


def rank(v, L):
    return (sum(x < v for x in L) + .5 * sum(x == v for x in L)) / len(L)


def strict(g):
    """完全照自己写的计划做，能赚多少。"""
    b = Book()
    for t in range(1, g['t'] + 1):
        d, p = g['ds'][t], g['P'][t - 1]
        Q = {i: quote(i, d) for i in {h['i'] for h in b.H} | {x['i'] for x in p['K']}}
        base = b.total()
        for h in list(b.H):
            q = Q[h['i']]
            if due(h, q, t, False) and q['o'] > q['d'] + 1e-6:
                b.sell(h, q['o'], t, '')
        room = p['cap'] - (b.total() - b.cash) / base
        for x in p['K']:
            q = Q[x['i']]
            if q and x['lo'] - 1e-9 <= q['o'] - 1 <= x['hi'] + 1e-9 and room > .01 and not any(h['i'] == x['i'] for h in b.H):
                if b.buy(dict(x, size=min(x['size'], room)), q, t, base)[0]:
                    room -= x['size']
        for h in list(b.H):
            q = Q[h['i']]
            if due(h, q, t, True) and not q['dn']:
                b.sell(h, q['c'], t, '')
        b.close(Q)
    return b.eq


def tops(g):
    """每天半仓买前一天最高的板，第二天开盘卖。"""
    b = Book()
    for t in range(1, g['t'] + 1):
        d = g['ds'][t]
        L = sorted((r for r in tide.day(g['ds'][t - 1])['L'] if r['n']), key=lambda r: (-r['n'], -r['amt']))
        Q = {h['i']: quote(h['i'], d) for h in b.H}
        base = b.total()
        for h in list(b.H):
            q = Q[h['i']]
            if q and q['o'] > q['d'] + 1e-6:
                b.sell(h, q['o'], t, '')
        for r in L[:8]:
            if any(h['i'] == r['i'] for h in b.H):
                continue
            q = Q[r['i']] = quote(r['i'], d)
            if b.buy(dict(i=r['i'], ind='', way='open', size=.5, lo=0, hi=0, exit='open', stop=1), q, t, base)[0]:
                break
        b.close(Q)
    return b.eq


def blame(g, x):
    """一笔亏损，最早错在哪一步 → (哪步, 一句话)。只认当时就能看出来的错；板块后来强不强、龙头跟风谁更好，历史上都分不出，不算错。"""
    t, p, r = x['t0'], g['P'][x['t0'] - 1], rule(g, x['t0'] - 1)
    lim = max(CAP[c] for c in r['ok']) if r else 1
    if r and g['pos'][t] > lim + .05:
        if p['c'] and p['c'] not in r['ok']:
            return '周期', '那天按规则是%s，你判成%s，仓位 %d%%，重了' % (r['c'], p['c'], g['pos'][t] * 100)
        return '仓位', '%s时仓位最多 %d%%，你有 %d%%' % (r['c'], lim * 100, g['pos'][t] * 100)
    if not wind.has(p['main'], x['i']) and not wind.has(p['sub'], x['i']):
        return '方向', '不在自己定的主线、备选里' if p['main'] or p['sub'] else '没定主线就买了'
    if not x['lo'] - 1e-9 <= x['gap'] <= x['hi'] + 1e-9:
        return '买点', '开盘 %+.1f%%，不在计划的范围里' % (x['gap'] * 100)
    if x.get('tmp'):
        return '买点', '不在昨晚的计划里，盘中临时买的'
    if x['bad']:
        return '纪律', '该卖的时候没照计划卖'
    return '正常', '每一步都没错，属于正常亏损'


def seen(g, x):
    """一笔买卖的当时和后来：当时几板、周期、竞价、理由；拿着时最多赚过多少，卖了以后 3 天又怎样。"""
    s, j = at(x['i'], g['ds'][x['t0']])
    e = at(x['i'], g['ds'][x['t1']])[1]
    p, r = g['P'][x['t0'] - 1], rule(g, x['t0'] - 1)
    b = next((y['n'] for y in tide.day(g['ds'][x['t0'] - 1])['L'] if y['i'] == x['i']), 0)
    o = dict(b=b, c=p['c'], rule=r and r['c'], ok=bool(r and p['c'] in r['ok']), gap=x['gap'], lo=x['lo'], hi=x['hi'], line=next((real(k) for k in (p['main'], p['sub']) if wind.has(k, x['i'])), ''),
             note=next((k.get('note', '') for k in p['K'] if k['i'] == x['i']), ''), odds=tide.opened(b, x['gap']) if b else None)
    if j is None or e is None:
        return o
    f = lambda y, v: v * s.factor[y]
    if x.get('px'):                                      # 盘中走的：真实成交均价；除权折过的，均价已经跟着折到卖出那天
        buy = f(e, x['px'])
        out = f(e, x.get('sx') or s.bars[e].c)
        o.update(px=round(x['px'], 2), sx=round(x.get('sx') or s.bars[e].c, 2), q=x['q'], m0=pan.hm(x['m']), m1=pan.hm(x['m1']) if x.get('m1') is not None else '')
    else:
        buy = f(j, s.bars[j].o if x['way'] == 'open' else s.limit[j][0])
        out = f(e, s.bars[e].o if '开盘' in x['why'] else s.bars[e].c)
    if e > j:
        o['best'] = round(max(f(y, s.bars[y].h) for y in range(j + 1, e + 1)) / buy - 1, 4)      # 当天买的当天卖不了，从第二天算
    if e + 3 < len(s.bars):
        o['aft'] = [round(f(e + 3, s.bars[e + 3].c) / out - 1, 4), round(max(f(y, s.bars[y].h) for y in range(e + 1, e + 4)) / out - 1, 4)]
    return o


def finish(g):
    b, T = Book(g['b']), g['t']
    if g['stage'] == 'live':
        b = Book(g['b0'])
    if g['stage'] in ('open', 'tail', 'live'):           # 中途结束：这天没走完，不算
        g['t'] = T = T - 1
        g['P'].pop()
        b.H = [h for h in b.H if h['t0'] <= T]
    for h in list(b.H):
        b.T.append(dict({k: v for k, v in h.items() if k != 'v'}, t1=T, got=h['v'], why='结束时还拿着'))
    ds = tide.market()[0]
    k0 = bisect.bisect_left(ds, g['ds'][0])
    U, nm = D.universe(), wind.inds()[1]
    A = dict(cyc=[], pos=[], dirs=[], pick=[])
    days = []
    for t in range(T):
        p, r = g['P'][t], rule(g, t)
        if r and p['c']:
            A['cyc'].append(p['c'] in r['ok'])
        if r:
            z = g['pos'][t + 1]
            A['pos'].append(0 if z > max(CAP[c] for c in r['ok']) + .05 else .5 if z < .15 and r['c'] in ('启动', '发酵') else 1)
        R, M = ahead(ds, k0 + t)
        o = dict(d=g['ds'][t], c=p['c'], r=r, cap=p['cap'], pos=g['pos'][t + 1], main=real(p['main']), sub=real(p['sub']), up=tide.day(g['ds'][t])['m']['up'], eq=b.eq[t + 1] / b.eq[t] - 1)
        if p['main'] in R:
            o['go'] = round(R[p['main']] - M, 4)
        L = [x['chg'] for x in tide.day(g['ds'][t + 1])['L'] if x['p']]
        o['K'] = []
        for x in p['K']:
            A['dirs'].append(wind.has(p['main'], x['i']) or wind.has(p['sub'], x['i']))
            q = quote(x['i'], g['ds'][t + 1])
            if q and L:
                A['pick'].append(rank(round(q['c'] - 1, 4), L))
            o['K'].append([U[x['i']]['name'], q and round(q['c'] - 1, 4)])
        days.append(o)
    sc = lambda L, n: round(S.mean(L) * 100) if len(L) >= n else None
    C = [c[2] for c in g['ck']]
    TT = []
    for x in b.T:
        gain = x['got'] / x['cost'] - 1
        w = blame(g, x) if gain < 0 else None
        TT.append(dict(seen(g, x), i=x['i'], name=U[x['i']]['name'], code=x['i'][2:], ind=nm.get(x['ind'], ''), t0=x['t0'], t1=x['t1'], d0=g['ds'][x['t0']], d1=g['ds'][x['t1']], gain=round(gain, 4), pnl=round(x['got'] - x['cost'], 5), way=x['way'], why=x['why'], blame=w))
    miss = []
    for t in range(1, T + 1):
        for x, (i, act, why) in zip(g['P'][t - 1]['K'], g['P'][t - 1]['acts']):
            q = quote(i, g['ds'][t])
            if act != 'buy' and q:
                miss.append(dict(i=i, name=U[i]['name'], d=g['ds'][t], act=act, why=why, gap=q['o'] - 1, fit=x['lo'] - 1e-9 <= q['o'] - 1 <= x['hi'] + 1e-9, c=q['c'] / q['o'] - 1, up=bool(q['up']), note=x.get('note', '')))
    W = {}
    for x in TT:
        if x['blame']:
            q = W.setdefault(x['blame'][0], [0, 0.0])
            q[0] += 1
            q[1] = round(q[1] + x['pnl'], 5)
    g['b'] = b.dump()
    g['O'] = g['F'] = []
    g['r'] = dict(cap0=g.get('cap0'), live=g.get('live', 0), d0=g['ds'][0], d1=g['ds'][T], n=T, eq=b.eq, gain=b.eq[-1] - 1, plan=strict(g), top=tops(g), trades=TT, wrong=W, days=days, miss=miss,
                  score=dict(周期=sc(A['cyc'], 5), 仓位=sc(A['pos'], 5), 方向=sc(A['dirs'], 3), 选股=sc(A['pick'], 3), 纪律=sc(C, 3)), bad=[c for c in g['ck'] if c[2] < 1])
    g.update(done=True, stage='done', H=[])


# ---------- 图 ----------
def spot(gid, n):
    g = load(gid)
    i = who(g, n)
    d = g['ds'][g['t'] if g['stage'] in ('plan', 'done') else g['t'] - 1]   # 没收盘的那天不给
    s = D.series(i)
    return g, i, d, bisect.bisect_right(s.bars, d, key=lambda b: b.date) - 1


def chart(gid, n):
    from . import quiz
    g, i, d, x = spot(gid, n)
    s, a = D.series(i), max(0, x - 119)
    B = quiz.bars(i, a, x, s=s)
    for y, b in enumerate(B):
        b[18] = s.bars[a + y].date
    return dict(bars=B, d=d, g=gene.gene(i, d), e=hope.many([i], d, True)[i])


def lhbs(gid, n):
    from . import quiz
    g, i, d, x = spot(gid, n)
    return quiz.onbars(i, max(0, x - 119), x, D.series(i))


def auc(gid):
    """9:25 的竞价量占前一天成交量多少；没有数据是 None。"""
    g = load(gid)
    if g['stage'] != 'open':
        return {}
    out = {}
    for i in [x['i'] for x in g['P'][-1]['K']] + [h['i'] for h in g['b']['H']]:
        s, x = at(i, g['ds'][g['t']])
        if x:
            try:
                v = D.auction_vols(i, [s.bars[x].date]).get(s.bars[x].date)
            except Exception:
                v = None
            out[lab(g, i)] = round(v * 100 / s.bars[x - 1].v, 4) if v and s.bars[x - 1].v else None
    return out


def seals(gid, L):
    """最近收盘那天，这几只几点封的板。"""
    g = load(gid)
    if g['stage'] != 'plan':
        return {}
    I = {who(g, n): n for n in L[:24]}
    d = g['ds'][g['t']]
    s, n = wind.seals(list(I), d), wind.nets(list(I), d)
    e = hope.many(I, d, True)
    return {x: dict(s=s[i], n=n[i] if i in n else 0, g=gene.gene(i, d), e=e[i]) for i, x in I.items()}


def funds(gid, L):
    """最近收盘那天，这几只的封单和涨停价成交量。"""
    g = load(gid)
    if g['stage'] != 'plan':
        return {}
    I = {who(g, n): n for n in L[:12]}
    r = seal.many(list(I), g['ds'][g['t']])
    return {n: r[i] for i, n in I.items()}


def now():
    """最近一局没过完的 → {k 第几天, n 一共几天, gain}；没有是空的。"""
    for r in db.q("select data from items where kind='game' order by t desc limit 50"):
        g = json.loads(r['data'])
        if not g['done']:
            return dict(k=g['t'], n=N, gain=Book(g['b']).total() - 1)
    return {}


def lists():
    ok = tide.ready()
    R = [(r['id'], r['t'], json.loads(r['data'])) for r in db.q("select * from items where kind='game' order by t desc")]
    D1 = [g for _, _, g in R if g['done'] and g['r']['n'] >= 5][:10]
    ab = {}
    for k in ('周期', '仓位', '方向', '选股', '纪律'):
        L = [g['r']['score'][k] for g in D1 if g['r']['score'][k] is not None]
        ab[k] = [round(S.mean(L)) if len(L) >= 3 else None, len(L)]
    W = {}
    for g in D1:
        for k, v in g['r']['wrong'].items():
            q = W.setdefault(k, [0, 0.0])
            q[0] += v[0]
            q[1] += v[1]
    lv = ok and pan.ready()
    return dict(ok=ok, lv=lv, lrun=pan.st['run'], lp=pan.st['p'], lerr=pan.st['err'], run=tide.st['run'], p=tide.st['p'], err=tide.st['err'], ab=ab, wrong=W, games=len(D1),
                rows=[dict(id=i, t=t, live=g.get('live', 0), done=g['done'], k=g['t'], n=N, gain=g['r']['gain'] if g['done'] else Book(g['b']).total() - 1, d0=g['ds'][0], score=g['r']['score'] if g['done'] else None) for i, t, g in R[:50]])
