"""练习册：用本机日线自动出题。图停在「信号当天」，四幅里只有一幅之后真的走出来。标准为自定，见 pick.RULES。"""
import time, json
from . import data as D, lhb, pick as P, db
from .engine import Reject

R = P.R
BOOKS = {'demon': ('妖股', '四只都刚出首个涨停，哪一只之后 10 天内连出 4 板以上？'), 'zt': ('涨停', '哪一只下一个交易日涨停？'),
         'dragon': ('龙头', '同一行业的四只股票，哪一只在之后 20 天领涨全组？'), 'st': ('ST', '四只都是 ST 股，哪一只之后 20 天涨幅超过 20%？'),
         'bottom': ('抄底', '四只都创 20 日新低，哪一只之后 20 天反弹超过 20%？'), 'top': ('逃顶', '四只都创 20 日新高，哪一只之后 20 天下跌超过 20%？'),
         'au_qiang': ('抢筹诱多', '四只竞价都在抢筹高开，哪一只是诱多，开盘后高开低走？'),
         'au_rzq': ('弱转强诱多', '四只昨天都走弱、今天低开，竞价后段都在往上抬，哪一只是诱多，开盘后低开低走？'),
         'au_xi': ('诱空吸筹', '四只竞价都被压低、低开 2% 以上，哪一只是诱空吸筹，开盘后一路走高？'),
         'lian2': ('一进二', '四只今天都是首板，哪一只明天晋级二板？'), 'lian3': ('高位接力', '四只都已经二连板以上，哪一只明天继续涨停？'),
         'he': ('核按钮', '四只今天都封住涨停，哪一只明天大跌 7% 以上？'), 'zha': ('炸板反包', '四只今天都炸板没封住，哪一只明天直接反包涨停？'),
         'duan': ('断板反包', '四只都是连板后今天断板，哪一只 3 天内反包涨停？'),
         'jia': ('假突破', '四只都放量突破 60 日新高，哪一只是假突破，10 天内跌超 12%？'), 'hui': ('龙回头', '四只都是大涨后缩量回调，哪一只 10 天内再涨 20% 以上？'),
         'cai': ('缩量回踩', '四只都在上升趋势里缩量回踩 20 日线，哪一只 10 天内涨超 15%？'), 'xi': ('洗盘还是出货', '四只都在高位放量长阴，哪一只是洗盘，10 天内再创新高？'),
         'di': ('底部放量', '四只都在低位突然放量上涨，哪一只之后 20 天涨超 30%？'),
         'au_feng': ('弱转强封板', '四只昨天都走弱、今天竞价抢筹高开，哪一只是真转强，当天封住涨停？'),
         'au_jj': ('竞价定二板', '四只昨天都是首板、今天都高开，哪一只当天封住二板？'),
         'au_fan': ('低开翻身', '四只昨天都涨停、今天却低开 2% 以上，哪一只当天拉起来，收涨 5% 以上？')}
GROUPS = (('打板接力', ('lian2', 'lian3', 'zt', 'he', 'zha', 'duan')), ('集合竞价', ('au_qiang', 'au_rzq', 'au_xi', 'au_feng', 'au_jj', 'au_fan')),
          ('选强势股', ('demon', 'dragon', 'st', 'hui')), ('形态真假', ('jia', 'xi', 'cai', 'di', 'bottom', 'top')))
NEXT = ('lian2', 'lian3', 'zt', 'he', 'zha')                       # 看第二天的题，揭晓时标出次日涨跌
AUQ, AUFROM = GROUPS[1][1], 20250801            # 竞价题停在信号当天 9:25；逐笔的竞价明细 2025 年 8 月才有
SHOW, AFT = 500, 21


def _ser(i):
    s = D.series(i, False)
    return s if len(s.bars) > SHOW // 2 + AFT + 5 else None


def _next(s, x):
    """第二天的 (涨跌幅, 是否涨停)；停过牌或一字板（买不进）返回 None。"""
    b = s.bars[x + 1]
    return None if s.halt[x + 1] or not s.ref[x + 1] or b.h == b.l else (b.c / s.ref[x + 1] - 1, D.is_up(s, x + 1))


def _promo(s, x, weak):
    n = _next(s, x)
    return None if not n else True if n[1] else False if n[0] < weak else None


def _lian2(s, p, x):
    return _promo(s, x, .03) if P.shou(s, x) else None


def _lian3(s, p, x):
    return _promo(s, x, .03) if D.is_up(s, x) and D.is_up(s, x - 1) else None


def _he(s, p, x):
    n = _next(s, x) if D.is_up(s, x) else None
    return None if not n else True if n[0] <= -.07 else False if n[0] >= 0 else None


def _zha(s, p, x):
    return _promo(s, x, 0) if P.zhaban(s, x) else None


def _duan(s, p, x):
    if D.is_up(s, x) or not D.is_up(s, x - 1) or not D.is_up(s, x - 2):
        return None
    hi = s.bars[x].h * s.factor[x]
    if any(D.is_up(s, y) and p[y] > hi for y in range(x + 1, x + 4)):
        return True
    return False if max(p[x + 1:x + 6]) < p[x] * 1.03 and not any(D.is_up(s, y) for y in range(x + 1, x + 6)) else None


def _jia(s, p, x):
    if not P.tupo(s, p, x):
        return None
    f = p[x + 1:x + 11]
    if min(f) <= p[x] * .88:
        return True if max(f) <= p[x] * 1.03 else None
    return False if max(p[x + 1:x + AFT]) >= p[x] * 1.15 and min(p[x + 1:x + AFT]) > p[x] * .95 else None


def _hui(s, p, x):
    if not P.hui(s, p, x):
        return None
    g = max(p[x + 1:x + 11]) / p[x]
    return True if g >= 1.2 else False if g < 1.05 else None


def _cai(s, p, x):
    if not P.cai(s, p, x):
        return None
    f = p[x + 1:x + 11]
    return True if max(f) >= p[x] * 1.15 and min(f) > p[x] * .96 else False if max(f) < p[x] * 1.05 else None


def _xi(s, p, x):
    if not P.gao(s, p, x):
        return None
    g = max(p[x + 1:x + 11])
    return True if g > max(p[x - 20:x]) * 1.03 else False if g < p[x] * 1.05 else None


def _di(s, p, x):
    if not P.di(s, p, x):
        return None
    g = max(p[x + 1:x + AFT]) / p[x]
    return True if g >= 1.3 else False if g < 1.08 else None


SIG = dict(lian2=_lian2, lian3=_lian3, he=_he, zha=_zha, duan=_duan, jia=_jia, hui=_hui, cai=_cai, xi=_xi, di=_di)


def _cls(kind, s, p, x):
    """该位置是正例 True / 反例 False / 不能用 None。"""
    if kind in SIG:
        return SIG[kind](s, p, x)
    f = p[x + 1:x + AFT]
    g, w = max(f) / p[x] - 1, min(f) / p[x] - 1
    if kind == 'demon':
        if not D.is_up(s, x) or any(D.is_up(s, y) for y in range(x - 10, x)):
            return None
        m = max(P.ups(s, y) for y in range(x, x + int(P.RULES['demon_days']) + 1))
        return True if m >= P.RULES['demon'] else False if m <= 2 else None
    if kind == 'zt':
        if D.is_up(s, x):
            return None
        return True if D.is_up(s, x + 1) else None if any(D.is_up(s, y) for y in range(x + 1, x + 6)) else False
    if kind == 'st':
        return True if p[min(x + 20, len(p) - 1)] / p[x] - 1 >= P.RULES['fish'] else False if g < .08 else None
    if kind == 'bottom':
        if p[x] > min(p[x - 20:x + 1]):
            return None
        return True if g >= P.RULES['fish'] and w > -.03 else False if g < .06 else None
    if kind == 'top':
        if p[x] < max(p[x - 20:x + 1]):
            return None
        return True if w <= -P.RULES['fish'] and g < .03 else False if w > -.08 else None


def _find(kind, want, used):
    ids = [i for i, m in _pool(kind)]
    for _ in range(300 if kind in SIG else 120 if want else 60):
        i = R.choice(ids)
        if i in used:
            continue
        s = _ser(i)
        if not s:
            continue
        p = P.adj(s)
        xs = list(range(min(SHOW, len(p) // 2), len(p) - AFT - 1))
        R.shuffle(xs)
        for x in xs if kind in SIG else xs[:900]:
            if _cls(kind, s, p, x) is want:
                return i, x
    raise Reject('这次没凑齐题目，请再点一次')


_pl = {}


def _pool(kind):
    k = kind == 'st'
    if k not in _pl:
        _pl[k] = [(i, m) for i, m in D.universe().items() if m['kind'] == 'A' and m['board'] != '北交所' and D.is_st(m) == k]
    return _pl[k]


def _dragon():
    u = D.universe()
    inds = [v for v in D.industries().values()]
    for _ in range(40):
        nm, ids = R.choice(inds)
        ids = [i for i in ids if i in u and u[i]['kind'] == 'A' and not D.is_st(u[i])]
        if len(ids) < 8:
            continue
        ids = R.sample(ids, min(len(ids), 14))
        ss = [(i, s) for i, s in ((i, _ser(i)) for i in ids) if s and len(s.bars) > SHOW + AFT + 10]
        if len(ss) < 5:
            continue
        ds = [{b.date: k for k, b in enumerate(s.bars)} for _, s in ss]
        for _ in range(12):
            d = R.choice(ss[0][1].bars[SHOW:-AFT]).date
            g = []
            for (i, s), m in zip(ss, ds):
                x = m.get(d)
                if x is not None and x > 250 and x + AFT < len(s.bars):
                    p = [s.bars[y].c * s.factor[y] for y in range(x, x + AFT)]
                    g.append((max(p[1:]) / p[0] - 1, i, x))
            g.sort(reverse=True)
            rest = [z for z in g[1:] if z[0] < g[0][0] / 2] if g else []
            if g and g[0][0] >= .25 and len(rest) >= 3:
                return [(g[0][1], g[0][2])] + [(z[1], z[2]) for z in R.sample(rest, 3)], nm
    raise Reject('这次没凑齐题目，请再点一次')


def _auday(kind, s, x):
    """只看日线：第 x 天的昨天和开盘合不合这类题，合的话开盘后是不是答案那种走法。True / False / 不能用 None。"""
    b, l, y = s.bars[x], s.limit[x], x - 1
    if not l or s.label[x] or s.halt[x] or l[1] + 1e-6 >= b.o or b.o >= l[0] - 1e-6:
        return None
    g, c = b.o / s.ref[x] - 1, b.c / b.o - 1
    if kind == 'au_qiang':
        return None if g < .02 else True if c <= -.04 else False if c >= .015 else None
    day = b.c / s.ref[x] - 1
    if kind == 'au_jj':
        return None if g < .01 or not D.is_up(s, y) or any(D.is_up(s, k) for k in range(max(0, y - 10), y)) else True if D.is_up(s, x) else False if day < .03 else None
    if kind == 'au_fan':
        return None if g > -.02 or not D.is_up(s, y) else True if day >= .05 else False if day <= -.03 else None
    if kind in ('au_rzq', 'au_feng'):
        q = s.limit[y]
        weak = q and not D.is_up(s, y) and s.bars[y].c / s.ref[y] < 1.03 and (s.bars[y].h >= q[0] - 1e-6 or D.is_up(s, y - 1))
        if kind == 'au_feng':
            return None if not weak or g < .02 else True if D.is_up(s, x) else False if day < .03 else None
        return None if not weak or not -.05 <= g <= -.002 else True if c <= -.03 else False if c >= .015 else None
    return None if g > -.02 else True if c >= .04 and b.c > s.ref[x] else False if c <= -.01 else None


def _aubook(kind, a, prev):
    """竞价过程合不合：四只都要合，光看竞价分不出谁是答案。"""
    if len(a) < 12 or len(a[-1]) < 5 or a[-1][2] < prev * {'au_qiang': .05, 'au_feng': .02}.get(kind, .015):
        return False
    m, e = [z for z in a if 5 <= z[0] < 10], a[-1]       # 9:20 以后不能撤单
    if len(m) < 4:
        return False
    if kind in ('au_jj', 'au_fan'):                      # 昨天涨停的，竞价怎么走都算，只要明细完整
        return True
    if kind in ('au_qiang', 'au_feng'):
        return e[1] > m[0][1] and e[3] > m[0][3]
    if kind == 'au_rzq':
        return e[1] >= min(z[1] for z in m) * 1.005 and e[1] > m[0][1]
    return e[1] <= max(z[1] for z in a[:-1]) * .985


def _auction(kind):
    got, t0, seen = {True: [], False: []}, time.time(), set()
    ids = [i for i, _ in _pool(kind)]

    def cand():
        while True:
            i = R.choice(ids)
            s = None if i in seen else _ser(i)
            if not s:
                continue
            n = len(s.bars)
            xs = [x for x in range(max(SHOW // 2, n - 400), n - AFT) if s.bars[x].date >= AUFROM]
            R.shuffle(xs)
            k = {}
            for x in xs:
                w = _auday(kind, s, x)
                if w is not None and w not in k:
                    k[w] = x
            w = True if True in k and not got[True] else False if False in k else None      # 答案那种少见，先紧着找
            if w is not None and (w or len(got[False]) < 3):
                seen.add(i)
                yield w, i, k[w], s.bars[k[w]].date, s.bars[k[w] - 1].v

    def look(z):
        try:
            return _aubook(kind, D.auction(z[1], z[3]), z[4])
        except Exception:
            return None
    it, bad = cand(), 0
    while time.time() - t0 < 25:
        q = [next(it) for _ in range(12)]
        r = list(D._pool.map(look, q))
        bad += r.count(None)
        if bad > 20:
            raise Reject('竞价数据没有取到，请检查网络后再点一次')
        for z, k in zip(q, r):
            if k:
                got[z[0]].append((z[1], z[2]))
        if got[True] and len(got[False]) >= 3:
            return got[True][:1] + got[False][:3]
    raise Reject('这次没凑齐题目，请再点一次')


def _aufig(i, x, full):
    """竞价图要的数据；full 是已经答对，带上当天的分时。"""
    s = D.series(i, False)
    b = s.bars[x]
    o = dict(ref=round(s.ref[x], 3), prev=s.bars[x - 1].v)
    try:
        o['au'] = D.auction(i, b.date)
    except Exception:
        o['au'] = None
    if full:
        o.update(open=b.o, close=b.c, gap=b.o / s.ref[x] - 1, body=b.c / b.o - 1, day=b.c / s.ref[x] - 1)
        try:
            o['m'] = [z[0] for z in D.minute(i, b.date)]
        except Exception:
            o['m'] = []
    return o


def bars(i, a, z, base=None, s=None):
    """第 a～z 根，价格按第 base 根复权（默认最后一根）。揭晓时接在后面的，要和前面用同一个 base，不然分红送股处会假跳空。"""
    s = s or D.series(i, False)
    f0 = s.factor[min(z if base is None else base, len(s.bars) - 1)]
    out = []
    w0 = None
    for y in range(max(0, a), z + 1):
        b = s.bars[y]
        f = s.factor[y] / f0
        d = D.dt.date(b.date // 10000, b.date // 100 % 100, b.date % 100)
        if w0 is None:
            w0, d0 = d - D.dt.timedelta(days=d.weekday()), d
        out.append([D.rnd(b.o * f), D.rnd(b.h * f), D.rnd(b.l * f), D.rnd(b.c * f), b.v, round(b.amt), round(b.v / s.shares[y] * 100, 2) if s.shares[y] else 0, 0,
                    1 if D.is_up(s, y) else 2 if D.is_down(s, y) else 0, '', 0, y - a, (d - w0).days // 7, (d.year - d0.year) * 12 + d.month - d0.month,
                    (d.year * 4 + (d.month - 1) // 3) - (d0.year * 4 + (d0.month - 1) // 3), d.year - d0.year, 0, 0, 0, 0, D.rnd(s.ref[y] * f)])
    return out


def today():
    return time.strftime('%Y-%m-%d')


def state():
    st = db.kv('quiz', {})
    if st.get('day') != today():
        st['day'], st['used'] = today(), 0
    return st


def new(kind):
    lim = int(db.kv('settings', {}).get('quizlimit', 30) or 0)
    st = state()
    if lim and st['used'] >= lim:
        raise Reject('今天的 %d 题已经做完了（可在设置里改每日题数）' % lim)
    extra = ''
    if kind == 'dragon':
        items, extra = _dragon()
    elif kind in AUQ:
        items = _auction(kind)
    else:
        used = set()
        items = []
        for w in (True, False, False, False):
            i, x = _find(kind, w, used)
            used.add(i)
            items.append((i, x))
    order = [0, 1, 2, 3]
    R.shuffle(order)
    q = dict(kind=kind, items=[items[k] for k in order], ans=order.index(0), tries=0, done=False, t=time.time(), think='', gate=None, ind=extra)
    qid = db.run('insert into items(kind,t,sid,data) values(?,?,?,?)', 'quiz', time.time(), kind, db.J(q))
    return show(qid, q)


def get(qid):
    r = db.one('select * from items where id=? and kind=?', qid, 'quiz')
    if not r:
        raise Reject('题目不存在')
    return json.loads(r['data'])


def put(qid, q):
    db.run('update items set data=? where id=?', db.J(q), qid)


def show(qid, q=None):
    q = q or get(qid)
    au = q['kind'] in AUQ                                # 竞价题：K线只给到前一天
    lim = int(db.kv('settings', {}).get('quizlimit', 30) or 0)
    o = dict(id=qid, kind=q['kind'], title=BOOKS[q['kind']][0], ask=BOOKS[q['kind']][1], done=q['done'], tries=q['tries'], think=q['think'], fav=bool(q.get('fav')),
             left=max(0, lim - state()['used']) if lim else None, charts=[bars(i, x - au - SHOW + 1, x - au) for i, x in q['items']])
    if au:
        o['aus'] = [_aufig(i, x, q['done']) for i, x in q['items']]
    if q['kind'] == 'dragon':
        o['ask'] = '【%s】' % q.get('ind', '') + o['ask'] if q['done'] else o['ask']
    if q['done']:
        o['ans'], o['reveal'] = q['ans'], []
        for i, x in q['items']:
            s = D.series(i, False)
            p = P.adj(s)
            o['reveal'].append(dict(sid=i, name=s.meta['name'], code=s.meta['code'], date=s.bars[x].date, up=max(p[x + 1:x + AFT]) / p[x] - 1, down=min(p[x + 1:x + AFT]) / p[x] - 1,
                                    next=s.bars[x + 1].c / s.ref[x + 1] - 1 if q['kind'] in NEXT and s.ref[x + 1] else None,
                                    after=bars(i, x - SHOW + 1, x + AFT - 1, x - au)[-(AFT - 1 + au):]))
    return o


def aucvol(qid, k, ys):
    """第 k 幅图第 y 根那天 9:25 的竞价成交量(手)，给「竞价金额」指标用。按题取，不透露是哪只、哪天；没揭晓只给到图上有的那根。"""
    q = get(qid)
    i, x = q['items'][int(k)]
    au = q['kind'] in AUQ
    s, a = D.series(i, False), max(0, x - au - SHOW + 1)
    end = x + AFT - 1 if q['done'] else x - au
    ds = [s.bars[a + y].date if 0 <= y and a + y <= min(end, len(s.bars) - 1) else None for y in ys]
    m = D.auction_vols(i, [d for d in ds if d])
    return [m.get(d) for d in ds]


def lhbs(qid, k):
    """第 k 幅图上的龙虎榜 v {第几根: 榜}、p 席位脾气。没揭晓只给到图上有的那根。"""
    q = get(qid)
    i, x = q['items'][int(k)]
    au = q['kind'] in AUQ
    a = max(0, x - au - SHOW + 1)
    return onbars(i, a, x + AFT - 1 if q['done'] else x - au)


def onbars(i, a, z, s=None):
    s = s or D.series(i, False)
    at = {s.bars[y].date: y - a for y in range(a, min(z, len(s.bars) - 1) + 1)}
    P = lhb.Prof()
    return dict(v={at[d]: lhb.view(L, False, d, P) for d, L in lhb.of(i, max(at)).items() if d in at}, p=P.L)


def answer(qid, k, think=''):
    q = get(qid)
    if q['done']:
        return dict(ok=True, **show(qid, q))
    q['tries'] += 1
    q['think'] = str(think)[:300]
    good = int(k) == q['ans']
    if good:
        q['done'] = True
        st = state()
        st['used'] += 1
        b = st.setdefault('books', {}).setdefault(q['kind'], dict(n=0, first=0, gate=0, stars=0))
        b['n'] += 1
        b['first'] += q['tries'] == 1
        db.setkv('quiz', st)
    put(qid, q)
    return dict(show(qid, q) if good else {}, ok=good, tries=q['tries'])


def gate(qid, act):
    """闯关：从信号前若干根开始逐根推进，自己判断信号出现在哪一根。"""
    q = get(qid)
    if not q['done']:
        raise Reject('先答对这道题才能闯关')
    if q['kind'] in AUQ:
        raise Reject('竞价题没有闯关')
    i, x = q['items'][q['ans']]
    g = q['gate']
    if act == 'start' or not g:
        g = q['gate'] = dict(at=x - R.randint(6, 25), end=None, star=None)
    elif g['star'] is not None:
        raise Reject('这一关已经结束，可以重新开始')
    elif act == 'next':
        g['at'] += 1
        if g['at'] > x:
            g['star'], g['end'] = 0, 'late'
    elif act == 'mark':
        d = x - g['at']
        g['star'] = max(0, 5 - d)
        g['end'] = 'pass' if g['star'] else 'early'
        if g['star']:
            st = state()
            b = st.setdefault('books', {}).setdefault(q['kind'], dict(n=0, first=0, gate=0, stars=0))
            b['gate'] += 1
            b['stars'] += g['star']
            db.setkv('quiz', st)
    put(qid, q)
    fin = g['star'] is not None
    z = x + AFT - 1 if fin else g['at']
    return dict(at=g['at'], star=g['star'], end=g['end'], sig=x if fin else None, bars=bars(i, x - SHOW + 1, z, x), sigpos=SHOW - 1 if fin else None, markpos=g['at'] - x + SHOW - 1)


def books():
    st = state()
    lim = int(db.kv('settings', {}).get('quizlimit', 30) or 0)
    return dict(books=[dict(k=k, name=BOOKS[k][0], ask=BOOKS[k][1], au=k in AUQ, group=g, **st.get('books', {}).get(k, dict(n=0, first=0, gate=0, stars=0))) for g, ks in GROUPS for k in ks],
                left=max(0, lim - st['used']) if lim else None, used=st['used'])
