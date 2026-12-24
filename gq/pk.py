"""PK：与电脑对手同走一段行情。计分、金币、段位、道具按公开的常见规则。"""
import math, time, uuid
from . import data as D, pick as P, db, rounds, brain
from .engine import Book, Reject, r2
from .stats import season

R = P.R
NAMES = ['追板老李', '低吸小王', '趋势阿强', '均线大叔', '打野少年', '佛系二姐', '满仓张', '空仓陈', '波段周', '龙头吴', '量化小机', '网格郑', '半仓刘', '尾盘孙', '早盘赵']
TIERS = [(-1e9, '绿林勇士·末', 1.5), (-500, '绿林勇士', 1.2), (-100, '闲散侠客', 1.0), (100, '绝世高手', 0.9), (400, '股林盟主', 0.8), (1000, '顶级宗师', 0.7)]
BASES = [1000, 5000, 10000, 50000, 100000]
SECS, OPS, EXTRA = 180, 150, 50
ROOMS = {}
LEVELS = {'easy': ('普通', 1.0, None, 0), 'hard': ('高手', 1.2, .012, 0), 'top': ('大师', 1.5, 0.0, 0),
          'gm': ('宗师', 2.0, 0.0, .1), 'god': ('股神', 3.0, 0.0, .25)}      # 名称, 赢了的积分倍数, 判断里掺多少杂音, 多少天能偷看到第二天（页面上写明了）
# 大师之间也各有脾气：(一天看几分, 五天看几分, 估计涨多少才买, 估计跌多少才卖)
TEMPER = [(1, 1, .002, -.0015), (0, 1, .002, -.002), (2, 1, .002, -.002), (1, 1, .006, -.001), (1, 1, .001, -.006)]


def tier(s):
    r = TIERS[0]
    for t in TIERS:
        if s >= t[0]:
            r = t
    return r


def inherit(s):
    if s < 100:
        return 0
    if s < 400:
        return (s - 100) * .3
    if s < 1000:
        return (s - 400) * .5 + 100
    return (s - 1000) * .8 + 400


def me():
    m = db.kv('pk', None) or dict(season=season('B'), score=0.0, coins=10000, win=0, lose=0, draw=0, log=[], bots={}, items=dict(time=5, line=5, freeze=5))
    if m['season'] != season('B'):
        m.setdefault('old', []).append(dict(season=m['season'], score=m['score'], win=m['win'], lose=m['lose']))
        m['score'] = round(inherit(m['score']), 1)
        m['season'], m['win'], m['lose'], m['draw'] = season('B'), 0, 0, 0
    m.setdefault('bots', {})
    return m


def info():
    m = me()
    t = tier(m['score'])
    tab = [dict(name='我', score=round(m['score'], 1), me=True)] + [dict(name=k, score=round(v, 1)) for k, v in m['bots'].items()]
    return dict(m, tier=t[1], k=t[2], bases=BASES, tiers=[(max(-1000, a), n) for a, n, _ in TIERS], table=sorted(tab, key=lambda x: -x['score']), log=m['log'][-50:][::-1])


def _bot(rows, s, end, style, wish=None):
    """电脑只看已经走出来的K线做决定，和真人一样（宗师、股神除外，见 _peek）。wish 是高手每根的 (想买, 想卖)。返回每根后的收益率。"""
    b = Book(10000, dict(frac=True, ban=True, t1=True))
    c = [r['p'][3] for r in rows]
    n1, n2 = R.choice([(5, 20), (5, 10), (10, 30), (3, 12)])
    out = [0.0]
    b.price = c[s]
    hold = 0
    for x in range(s, end):
        ma1, ma2 = sum(c[x - n1 + 1:x + 1]) / n1, sum(c[x - n2 + 1:x + 1]) / n2
        hi, lo = max(c[x - 20:x]), min(c[x - 10:x])
        want = None
        if wish:
            want = wish[x - s][0] if not b.q else not wish[x - s][1]
        elif style == 0:
            want = c[x] > ma1 > ma2 if not b.q else c[x] > ma2
        elif style == 1:
            want = c[x] > hi if not b.q else c[x] > lo
        elif style == 2:
            want = c[x] < ma2 * .92 if not b.q else c[x] < ma2 * 1.03
        else:
            want = R.random() < .12 if not b.q else R.random() > .15
        try:
            if want and not b.q:
                b.open(1, b.maxopen())
            elif not want and b.q:
                b.close()
        except Reject:
            pass
        b.t = x + 1
        b.newday()
        l = rows[x + 1]['l'] or [None, None]
        b.feed(*rows[x + 1]['p'], up=l[0], down=l[1])
        out.append(round(b.equity / 10000 - 1, 4))
    return out


def _wish(g, noise, t):
    w1, w5, a, z = t
    e = [p * w1 + q * w5 + (R.gauss(0, noise) if noise else 0) for p, q in g]
    return [(y > a, y < z) for y in e]


def _peek(w, rows, s, p):
    """宗师、股神：随机有 p 这么多天知道第二天收盘涨还是跌，照着做；其余的天和大师一样。"""
    out = list(w)
    for k in range(min(len(w), len(rows) - 1 - s)):
        if p and R.random() < p:
            r = rows[s + k + 1]['p'][3] / rows[s + k]['p'][3] - 1
            if abs(r) > .001:
                out[k] = (r > 0, r < 0)
    return out


def new(typ, players=2, base=1000, parts=1, level='top'):
    level = level if level in LEVELS else 'top'
    players = max(2, min(5, int(players)))
    parts = max(1, min(10, int(parts)))
    m = me()
    stake = int(base) * parts
    if typ == 'coin':
        if int(base) not in BASES:
            raise Reject('底分不对')
        if m['coins'] < stake * (players - 1) + max(1, math.ceil(stake * .005)):
            raise Reject('金币不够这个底分和份数')
    r = rounds.Round.new('B', 'blind', dict(pre=500, n=OPS + EXTRA, mult=round(R.uniform(1, 10), 4), t1=True, ban=True, nost=True), None)
    r.end = r.s + min(OPS, r.n)
    r.n = r.end - r.s
    r.title = '金币PK' if typ == 'coin' else '排名PK'
    bots, z = [], len(r.rows) - 1
    g = brain.guess(r.rows, r.s, z, r.dates[r.s]) if level != 'easy' else None
    ts = R.sample(TEMPER, len(TEMPER))
    for k, nm in enumerate(R.sample(NAMES, players - 1)):
        cv = _bot(r.rows, r.s, z, R.randrange(4), g and _peek(_wish(g, LEVELS[level][2], ts[k]), r.rows, r.s, LEVELS[level][3]))
        bots.append(dict(name=nm, curve=cv, speed=R.uniform(.75, 1.25), frozen=0.0, at=0))
    p = dict(id=uuid.uuid4().hex[:10], typ=typ, level=level, round=r, bots=bots, t0=time.time(), secs=SECS, base=int(base), parts=parts, stake=stake, used=dict(time=0, line=0, freeze=0), done=None, msg='', lastbot=time.time())
    for k in [k for k, v in ROOMS.items() if time.time() - v['t0'] > 7200]:
        rounds.LIVE.pop(ROOMS.pop(k)['round'].id, None)
    ROOMS[p['id']] = p
    return view(p)


def _tick(p):
    now = time.time()
    dtm = now - p['lastbot']
    p['lastbot'] = now
    n = p['round'].n
    for b in p['bots']:
        fz = min(dtm, max(0, b['frozen'] - (now - dtm)))
        b['at'] = min(n, b['at'] + max(0, dtm - fz) * n / p['secs'] * b['speed'])


def left(p):
    return max(0, p['secs'] - (time.time() - p['t0']))


def view(p):
    if not p['done']:
        _tick(p)
        if left(p) <= 0:
            end(p)
    n = p['round'].n
    return dict(id=p['id'], typ=p['typ'], level=LEVELS[p['level']][0], rid=p['round'].id, left=round(left(p), 1), secs=p['secs'], stake=p['stake'], used=p['used'], done=p['done'], items=me()['items'], n=n,
                bots=[dict(name=b['name'], at=n if p['done'] else int(b['at']), rate=b['curve'][min(n if p['done'] else int(b['at']), len(b['curve']) - 1)], frozen=b['frozen'] > time.time()) for b in p['bots']])


def get(i):
    if i not in ROOMS:
        raise Reject('这场 PK 已经结束')
    return ROOMS[i]


def item(p, k):
    m = me()
    if p['done']:
        raise Reject('已经结束')
    mx = dict(time=2, line=5, freeze=3)
    if k not in mx:
        raise Reject('没有这个道具')
    if p['used'][k] >= mx[k]:
        raise Reject('这一场用到上限了')
    if m['items'].get(k, 0) <= 0:
        raise Reject('道具用完了，赢一场会补一个')
    if k == 'time':
        p['secs'] += 30
    elif k == 'line':
        r = p['round']
        if r.end + 10 > len(r.rows) - 1:
            raise Reject('后面没有更多K线了')
        r.end += 10
        r.n += 10
    else:
        _tick(p)
        for b in p['bots']:
            b['frozen'] = time.time() + 10
    p['used'][k] += 1
    m['items'][k] -= 1
    db.setkv('pk', m)
    return view(p)


def end(p, surrender=False):
    if p['done']:
        return p['done']
    r = p['round']
    r.finish()
    n = r.n
    mine = r.book.equity / r.book.start - 1
    m = me()
    ps = [dict(name='我', rate=mine, me=True)] + [dict(name=b['name'], rate=b['curve'][min(n, len(b['curve']) - 1)]) for b in p['bots']]
    res = dict(surrender=surrender, name=r.name, code=r.code, d0=r.dates[r.s], d1=r.dates[r.end], coins=0, fee=0, delta=0)
    if p['typ'] == 'coin':
        X = p['stake']
        for a in ps:
            a['coin'] = 0
        for i in range(len(ps)):
            for j in range(i + 1, len(ps)):
                pay = min(X, math.floor(abs(ps[i]['rate'] - ps[j]['rate']) * X / 2))
                w, l = (i, j) if ps[i]['rate'] > ps[j]['rate'] else (j, i)
                ps[w]['coin'] += pay
                ps[l]['coin'] -= pay
        res['fee'] = max(1, math.ceil(X * .005))
        if surrender:
            ps[0]['coin'] = -math.ceil(X * .05)
        res['coins'] = ps[0]['coin'] - res['fee']
        m['coins'] = max(0, m['coins'] + res['coins'])
    ps.sort(key=lambda a: -a['rate'])
    k = next(i for i, a in enumerate(ps) if a.get('me'))
    win = not surrender and k < len(ps) / 2 and (k == 0 or len(ps) > 2)
    if p['typ'] == 'rank':
        res['delta'] = round(tier(m['score'])[2] * LEVELS[p['level']][1], 2) if win else -1
        m['score'] = round(m['score'] + res['delta'], 1)
        for b in p['bots']:
            m['bots'][b['name']] = round(m['bots'].get(b['name'], 0) + (-1 if win else 1), 1)
    m['win' if win else 'lose'] += 1
    if win:
        g = R.choice(['time', 'line', 'freeze'])
        m['items'][g] = m['items'].get(g, 0) + 1
        res['gift'] = g
    res.update(win=win, place=k + 1, players=ps, score=m['score'], tier=tier(m['score'])[1], total=m['coins'])
    m['log'] = (m['log'] + [dict(t=time.time(), typ=p['typ'], level=LEVELS[p['level']][0], win=win, place=k + 1, n=len(ps), rate=mine, delta=res['delta'], coins=res['coins'], name=r.name)])[-300:]
    db.setkv('pk', m)
    p['done'] = res
    return res


def refill():
    m = me()
    if m['coins'] >= 1000:
        raise Reject('金币低于 1000 才能重新领')
    m['coins'] = 10000
    db.setkv('pk', m)
    return info()
