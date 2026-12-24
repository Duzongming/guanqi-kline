"""涨停股第二天开盘的预期，跟着当天的条件变。
先看同板数、同换手的涨停股历史上怎么开，再按大盘情绪、题材、地位、龙虎榜、压力位、量能、板型、封板早晚各加减多少。
每一项加减多少是用 2019 年以来的涨停股算出来的（hope.json），互相重复的部分已经扣掉。只用到当天收盘为止的数据。"""
import bisect
import json
import os
import statistics as S

from . import data as D, gene, tide, wind

_m, _ex, _gp = [None], {}, [None]
# 界面上的一条 = 几个条件合起来
PART = [('mood', '大盘和情绪', ('周期', '上证', '昨涨停')), ('hot', '题材强度', ('题材只数', '题材昨涨停')), ('turn', '题材轮动', ('题材热',)), ('rank', '龙头和辨识度', ('领头', '辨识度')),
        ('seal', '封板和开板', ('时间', '开板')), ('kind', '板型', ('板型', '20cm')), ('vol', '量能', ('比昨量', '天量')), ('press', '前高和均线', ('60高', '均线')), ('run', '10 天涨幅', ('10天',)), ('lhb', '龙虎榜', ('龙虎榜',))]


# 9:25 竞价量占前一天全天成交量的多少算小、算大：2021 年以来抽了 1440 个涨停股的次日竞价，取最小、最大的四分之一为界。
# 前一天缩量的，这个比例天然就高，所以按换手分五档，一字板单独一档；连板的再乘一个倍数
AUV = ((.023, .113), (.021, .074), (.022, .060), (.017, .043), (.020, .036))
AUY, MUL, MUY = (.16, .66), 1.45, 1.55


def vol(r):
    a, m = (AUY, MUY) if r['yz'] else (AUV[tide.turn(r['t'])], MUL)
    return [round(x * (m if r['n'] > 1 else 1), 3) for x in a]


def model():
    if _m[0] is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hope.json'), encoding='utf-8') as f:
            _m[0] = json.load(f)
    return _m[0]


def cut(v, *q):
    return None if v is None else sum(v >= a for a in q)


pc = lambda v, n=1: '%+.*f%%' % (n, v * 100)


def shape(i, d):
    """日线上看得到的：离 60 日前高、上方最近的均线、比昨天放量几倍、是不是 60 天最大量、从哪儿开的。"""
    s = D.series(i)
    x = next((x for x in range(len(s.bars) - 1, -1, -1) if s.bars[x].date <= d), -1)
    if x < 0 or s.bars[x].date != d or not s.limit[x] or not s.ref[x]:
        return {}
    b, o = s.bars[x], {}
    o['lim'] = s.limit[x][0] / s.ref[x] - 1
    o['o'], o['T'] = b.o / s.ref[x] - 1, b.o >= s.limit[x][0] - 1e-6
    if x < 60:
        return o
    c = lambda y: s.bars[y].c * s.factor[y]
    o['hi'] = c(x) / max(s.bars[y].h * s.factor[y] for y in range(x - 60, x)) - 1
    M = [(m, sum(c(y) for y in range(x + 1 - m, x + 1)) / m) for m in (60, 120, 250) if x + 1 >= m]
    o['ma'] = min(((v / c(x) - 1, m) for m, v in M if v > c(x)), default=None)
    t = [s.bars[y].v / s.shares[y] if s.shares[y] else 0 for y in range(x - 60, x + 1)]
    if t[-2] and t[-1]:
        o['q'], o['top'] = round(t[-1] / t[-2], 2), t[-1] >= max(t[:-1])
    return o


def line(r, k):
    """它在哪条线上 → (那条线涨停几只, 之前连着热几天, 那条线昨天涨停的今天平均, 是不是领头)"""
    ds = tide.market()[0]
    c = _gp[0]                                           # 整个换掉，几个请求同时来也不会拿错天
    if c is None or c[0] != k:
        c = _gp[0] = k, wind.group(tide.day(ds[k])['L'], ds[k])
    for key, _, v in c[1]:
        if any(x['i'] == r['i'] for x in v):
            if not key:
                return 0, 0, None, 0
            e = wind.extra(key, k)
            return len(v), max(0, e['hot'] - 1) if e['n5'][-1] >= 3 else 0, e['ret'], int(v[0]['i'] == r['i'])
    return 0, 0, None, 0


def clock(m):
    m = int(m)
    m = 570 + m if m < 120 else 660 + m
    return '%d:%02d' % (m // 60, m % 60)


def look(r, k, blind=False):
    """→ (各条件落在哪一档, {条: 说明})。blind：训练里用，不说出按规则算的情绪周期。"""
    ds, X = tide.market()
    d, f, w = ds[k], {}, {}
    c, ix, mk = tide.cycle(k), tide.index(d), X[k]
    if c:
        f['周期'] = c[0]
    if ix:
        f['上证'] = cut(ix['c'], -.01, -.003, .003, .01)
    f['昨涨停'] = cut(mk['ret'], 0, .015, .03, .045)
    w['mood'] = '，'.join(([c[0]] if c and not blind else []) + (['上证 ' + pc(ix['c'], 2)] if ix else []) + ['昨天涨停的今天平均 ' + pc(mk['ret'])])
    n, hot, ret, lead = line(r, k)
    f['题材只数'], f['题材热'], f['领头'] = cut(n, 1, 5, 9, 16), 0 if not n else 1 + cut(hot, 1, 3, 5), lead
    if ret is not None:
        f['题材昨涨停'] = cut(ret, 0, .03, .06)
    w['hot'] = '同题材涨停 %d 只' % n + ('，昨天涨停的今天平均 ' + pc(ret) if ret is not None else '') if n else '没有成片的题材'
    w['turn'] = '没有成片的题材' if not n else '今天刚热' if not hot else '前面已经连着热了 %d 天%s' % (hot, '以上' if hot > 8 else '')
    g = gene.gene(r['i'], d)
    if g:
        f['辨识度'] = {'高': 2, '中': 1, '低': 0}[g['rec']]
    w['rank'] = ('这条线里领头' if lead else '不是领头') + ('，辨识度' + g['rec'] if g else '')
    s = shape(r['i'], d)
    if 'o' in s:
        f['20cm'] = int(r['i'][2:4] in ('30', '68'))
        if r['yz']:
            w['kind'] = '一字板'
        else:
            f['板型'] = 'T' if s['T'] else cut(s['o'], -.02, .02, .05)
            w['kind'] = 'T 字板，开盘涨停中途打开过' if s['T'] else '换手板，开盘 ' + pc(s['o'])
        w['kind'] += '，20% 涨跌幅' if f['20cm'] else ''
    if 'hi' in s:
        f['60高'], f['均线'] = cut(s['hi'], -.2, -.1, -.03, 0, .05), 9 if s['ma'] is None else cut(s['ma'][0], .03, .08, .15)
        w['press'] = ('突破 60 日前高 %.1f%%' % (s['hi'] * 100) if s['hi'] >= 0 else '离 60 日前高还差 %.1f%%' % ((1 / (1 + s['hi']) - 1) * 100)) + ('，%d 日线压在上方 %.1f%%' % (s['ma'][1], s['ma'][0] * 100) if s['ma'] else '，上方没有长期均线压着')
    if 'q' in s:
        f['比昨量'], f['天量'] = cut(s['q'], .6, 1, 1.6, 3), int(s['top'])
        w['vol'] = '量是昨天的 %.1f 倍' % s['q'] + ('，60 天最大量' if s['top'] else '') + '，换手 %.1f%%' % r['t']
    f['10天'] = cut(r['g10'], .1, .2, .35, .6)
    w['run'] = pc(r['g10'])
    b = wind.nets([r['i']], d)
    if r['i'] in b:
        v = b[r['i']]
        q = v[0] / 1e8 / r['amt'] if v and r['amt'] else None
        f['龙虎榜'] = 'n' if q is None else cut(q, -.03, .03, .1)
        w['lhb'] = '没上榜' if q is None else '净%s占成交 %.1f%%' % ('买' if q >= 0 else '卖', abs(q) * 100)
    if not r['yz']:
        z = wind.seals([r['i']], d).get(r['i'])
        if z and z[0] is not None:
            f['时间'], f['开板'] = cut(z[0], 5, 30, 120, 210), cut(z[1], 1, 2, 5)
            w['seal'] = clock(z[0]) + ' 首次封板，' + ('没开过' if not z[1] else '开过 %d 次又封回' % z[1])
    return f, w, s


def many(ids, d, blind=False):
    """那天这几只各自的三档 → {id: 三档}；那天没封住涨停的是 None。"""
    ds = tide.market()[0] if tide.ready() else []
    k = bisect.bisect_left(ds, d)
    if k >= len(ds) or ds[k] != d:
        return {i: None for i in ids}
    R = {r['i']: r for r in tide.day(d)['L'] if r['i'] in ids}
    return {i: expect(R.get(i), k, blind) for i in ids}


def check(d):
    """那天的预期，第二天准不准 → {d, n [落在三档各几只], up [各几只又涨停], o [不加减时落在三档各几只], e [加减后、不加减时离界线的误差]}；第二天还没收盘是 None。"""
    ds = tide.market()[0]
    k = bisect.bisect_left(ds, d)
    if k + 1 >= len(ds) or ds[k] != d:
        return None
    key = 'hope1_%d' % d
    out = D.cget(key)
    if out:
        return out
    L = [r for r in tide.day(d)['L'] if r['n']]
    S = wind.seals([r['i'] for r in L], d)
    Y = {r['i']: r for r in tide.day(ds[k + 1])['L']}
    n, up, o, e = [0] * 3, [0] * 3, [0] * 3, [0.0, 0.0]
    pin = lambda y, lo, hi: max(.25 * (y - lo), -.75 * (y - lo)) + max(.75 * (y - hi), -.25 * (y - hi))
    for r in L:
        x, y = expect(r, k), Y.get(r['i'])
        if not x or not y:
            continue
        t = tide.tier(x, y['gap'])
        n[t] += 1
        up[t] += y['n'] > 0
        o[tide.tier(dict(lo=x['l0'], hi=x['h0']), y['gap'])] += 1
        e[0] += pin(y['gap'], x['lo'], x['hi'])
        e[1] += pin(y['gap'], x['l0'], x['h0'])
    out = dict(d=d, n=n, up=up, o=o, e=[round(v, 5) for v in e])
    if lhb_ok(d) and all(S.get(r['i']) or r['yz'] for r in L):    # 数据取全了才存
        D.cput(key, out)
    return out


def lhb_ok(d):
    from . import lhb
    return lhb.whole() >= d


def expect(r, k, blind=False):
    """→ {lo, hi 三档的两条界线, l0, h0 不看条件时的界线, s 一共调了多少, v 竞价量界线, T 每档历史结果, why [[名字, 说明, 调多少(没有数据是 None)]]}"""
    if not r or not r['n']:
        return None
    q = (r['i'], k, blind)
    if q in _ex:
        return _ex[q]
    M = model()
    a = '%s|%s' % (min(r['n'], 4), 'yz' if r['yz'] else tide.turn(r['t']))
    if a not in M['L']:
        return None
    try:
        f, w, s = look(r, k, blind)
    except D.DataError:
        return None
    g = 'yz' if r['yz'] else '1' if r['n'] == 1 else '2'
    e = {n: M['E'].get(n, {}).get(g, {}).get(str(v), 0) for n, v in f.items() if v is not None}
    d, top = sum(e.values()), s.get('lim', .1) - .002      # 高开最多到涨停价
    lo, hi = M['L'][a]
    fit = lambda x: round(max(-top, min(x, top)), 4)
    why = [[n, w[c] if c in w else '没有数据', round(sum(e.get(x, 0) for x in P), 4) if c in w else None] for c, n, P in PART if not (c == 'seal' and r['yz'])]
    out = dict(lo=fit(min(lo + d, top - .01)), hi=fit(hi + d), l0=fit(min(lo, top - .01)), h0=fit(hi), s=round(d, 4), v=vol(r), T=M['T'][a], why=why)
    if 'lhb' in w and ('seal' in w or r['yz']):             # 还没取全的不记，下回再算
        if len(_ex) > 4000:
            _ex.clear()
        _ex[q] = out
    return out
