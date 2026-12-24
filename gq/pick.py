"""选题：从本机清单随机抽一只，再在它的全部历史里找符合场景的起点。没有统一标准的数字写在 RULES，可在设置里改。"""
import random, time, bisect, itertools, datetime as dt
from . import data as D, spots

RULES = dict(leg=0.20, first=10, hot_high=60, hot_ups=2, hot_days=20, demon=4, demon_days=10, fish=0.20, fish_days=20,
             easy=0.75, normal=0.50, hard=0.30, hell=0.10, touchp=0.8, idle=10000)
R = random.SystemRandom()
AUC = ('qiang', 'rzq')           # 起点是信号当天的开盘：x 是前一天，条件只看到 x+1 的 9:25
MARKET = ('fanbao', 'dragon', 'daban') + AUC


OPEN = AUC + ('erban', 'fanhe')   # 停在信号当天开盘的
STOCK = MARKET + ('ultra', 'erban', 'fanhe', 'zhaban', 'hui', 'tupo', 'cai', 'di', 'chaodi', 'gao', 'heng', 'xin', 'zuot', 'yao')      # 只有A股，只走日线或分时


class NoPick(Exception):
    pass


def ups(s, x):
    """截至 x 的连续涨停天数。"""
    k = 0
    while x - k > 0 and D.is_up(s, x - k):
        k += 1
    return k


def downs(s, x):
    k = 0
    while x - k > 0 and D.is_down(s, x - k):
        k += 1
    return k


def adj(s):
    return [b.c * f for b, f in zip(s.bars, s.factor)]


def leg(p, a, b, sign):
    """区间 (a,b] 内是否有 ≥leg 的单边（sign=1 上涨，-1 下跌）。"""
    m = p[a]
    for x in range(a + 1, b + 1):
        if sign > 0:
            m = min(m, p[x])
            if p[x] / m - 1 >= RULES['leg']:
                return True
        else:
            m = max(m, p[x])
            if p[x] / m - 1 <= -RULES['leg']:
                return True
    return False


def vol(s, a, b):
    return sum(z.v for z in s.bars[a:b]) / (b - a)


def shou(s, x):
    """首板：涨停，前 10 天没有涨停。"""
    return D.is_up(s, x) and not any(D.is_up(s, y) for y in range(max(1, x - 10), x))


def zhaban(s, x):
    l = s.limit[x]
    return bool(l) and s.bars[x].h >= l[0] - 1e-6 and not D.is_up(s, x)


def tupo(s, p, x):
    """放量创 60 日新高，前 10 天没有新高。"""
    if x < 61 or p[x] < p[x - 1] * 1.03:
        return False
    h = max(p[x - 60:x])
    return p[x] > h and max(p[x - 10:x]) < h and s.bars[x].v >= 1.8 * vol(s, x - 5, x)


def hui(s, p, x):
    """龙回头：10 天涨过 40%，见顶 3 天以上，回落 15%～35%，量缩到一半以下。"""
    if x < 24:
        return False
    h = max(p[x - 12:x + 1])
    if not .65 <= p[x] / h <= .85:
        return False
    k = p.index(h, x - 12)
    return x - k >= 3 and h >= 1.4 * min(p[k - 10:k]) and s.bars[x].v <= .5 * max(z.v for z in s.bars[k - 1:k + 2])


def cai(s, p, x):
    """上升趋势里缩量回踩 20 日线。"""
    if x < 25:
        return False
    m = sum(p[x - 19:x + 1]) / 20
    return .98 <= p[x] / m <= 1.02 and p[x] < p[x - 1] and m >= 1.02 * sum(p[x - 24:x - 4]) / 20 and max(p[x - 15:x]) >= 1.08 * p[x] and s.bars[x].v <= .6 * vol(s, x - 20, x)


def gao(s, p, x):
    """高位放量长阴。"""
    b = s.bars[x]
    if x < 21 or p[x] > p[x - 1] * .94 or b.c >= b.o:
        return False
    return p[x - 1] >= 1.3 * min(p[x - 20:x]) and p[x - 1] >= .93 * max(p[x - 20:x]) and b.v >= 1.5 * vol(s, x - 6, x - 1)


def di(s, p, x):
    """低位突然放量上涨。"""
    if x < 121 or p[x] < p[x - 1] * 1.04 or s.bars[x].v < 3 * vol(s, x - 20, x):
        return False
    q = p[x - 120:x]
    return p[x] <= 1.25 * min(q) and p[x] <= .7 * max(q)


def listed(s):
    """第一根是不是上市那天：本机日线只有后面几年，老股票的第一根不算。"""
    d, y = s.bars[0].date, D.profile(s.meta['id']).get('ss') or 0
    return abs(d - y) < 8 if y > 19000000 else d > 20211001


def fanbao(s, x, k):
    """x 当天收盘反包：前一两天断板（之前 ≥k 连板），x 收盘越过断板日最高价、涨 5% 以上。"""
    f = s.factor
    if not s.ref[x] or s.bars[x].c / s.ref[x] < 1.05 - 1e-9:
        return False
    for g in (1, 2):
        b = x - g
        if b > 1 and not D.is_up(s, b) and ups(s, b - 1) >= k:
            hi = s.bars[b].h * f[b]
            return s.bars[x].c * f[x] > hi and (g == 1 or s.bars[x - 1].c * f[x - 1] <= hi)
    return False


def weak(s, x):
    """弱：摸到涨停没封住；或昨天还涨停，今天断板且涨幅不到 3%。"""
    l = s.limit[x]
    if not l or D.is_up(s, x):
        return False
    return s.bars[x].h >= l[0] - 1e-6 or ups(s, x - 1) >= 1 and s.bars[x].c / s.ref[x] < 1.03


def auct_ok(entry, s, y, cfg):
    """第 y 根的集合竞价够不够强。只用 9:25 之前的数据。"""
    l, b = s.limit[y], s.bars[y]
    g = b.o / s.ref[y] - 1 if s.ref[y] else 0
    if not l or b.o >= l[0] - 1e-6 or g < float(cfg.get('gap') or 2) / 100 - 1e-9:
        return False
    return book_ok(entry, s.meta['id'], b.date, s.bars[y - 1].v, cfg)


def book_ok(entry, i, date, prev, cfg):
    r = float(cfg.get('aur') or (5 if entry == 'qiang' else 3)) / 100
    try:
        a = D.auction(i, date)
    except Exception:
        return False
    v = a[-1][2] if a else 0
    if not v or v < prev * r:
        return False
    if entry == 'rzq' or len(a[-1]) < 5:
        return True
    m = [z for z in a if 5 <= z[0] < 10 and len(z) > 4]      # 9:20 以后不能撤单：价格抬高、匹配量变大、最后剩的是买单
    return bool(m) and a[-1][1] > m[0][1] and a[-1][3] > m[0][3] and a[-1][4] >= 0


SHAPE = dict(hui=hui, tupo=tupo, cai=cai, di=di, gao=gao)


def ok(entry, s, x, n, cfg, p):
    """entry 的条件在第 x 根是否成立（x 就是开局时最后可见的一根）。"""
    if entry == 'zt':
        k = int(cfg.get('lian') or 0)
        u = ups(s, x)
        return u == k if k else u >= 1
    if entry == 'touch':
        l = s.limit[x]
        b = s.bars[x]
        return bool(l) and b.h >= l[0] - 1e-6 and b.o < l[0] - 1e-6
    if entry == 'first':
        return D.is_up(s, x) and not any(D.is_up(s, y) for y in range(max(1, x - int(RULES['first'])), x))
    if entry == 'lian':
        return ups(s, x) == 2
    if entry == 'dt':
        return D.is_down(s, x)
    if entry == 'ldt':
        return downs(s, x) == 2
    if entry == 'up':
        return leg(p, x, min(x + n, len(p) - 1), 1)
    if entry == 'dn':
        return leg(p, x, min(x + n, len(p) - 1), -1)
    if entry == 'vp':
        k = max(1, int(cfg.get('vk') or 1))
        if x <= k:
            return False
        v = sum(s.bars[y].v for y in range(x - k, x)) / k
        r = s.bars[x].c / s.ref[x] - 1 if s.ref[x] else 0
        a = float(cfg.get('vamp') or 5) / 100
        return v > 0 and s.bars[x].v >= v * float(cfg.get('vmul') or 2) and (r <= -a if cfg.get('vdir') == 'dn' else r >= a)
    if entry == 'fanbao':
        k = int(cfg.get('fk') or 2)
        return x > k and (not D.is_up(s, x) and ups(s, x - 1) >= k if cfg.get('fst') == 'break' else fanbao(s, x, k))
    if entry == 'dragon':
        k, i = int(cfg.get('dk') or 3), s.meta['id']
        if cfg.get('dst') == 'back':
            return not D.is_up(s, x) and ups(s, x - 1) >= k and spots.top(s.bars[x - 1].date, i)
        return ups(s, x) >= k and spots.top(s.bars[x].date, i)
    if entry == 'daban':
        k = int(cfg.get('dbk') or 0)
        u = ups(s, x - 1) + 1
        return ok('touch', s, x, n, cfg, p) and (not k or (u >= 3 if k == 3 else u == k))
    if entry in AUC:
        return (entry == 'qiang' or weak(s, x)) and auct_ok(entry, s, x + 1, cfg)
    if entry in ('erban', 'fanhe'):                      # 停在第二天开盘：昨天涨停，今天没有开在涨跌停上
        l, o = s.limit[x + 1], s.bars[x + 1].o
        if not l or not l[1] + 1e-6 < o < l[0] - 1e-6:
            return False
        return shou(s, x) if entry == 'erban' else D.is_up(s, x) and o / s.ref[x + 1] - 1 <= -float(cfg.get('low') or 2) / 100 + 1e-9
    if entry == 'zhaban':
        return zhaban(s, x)
    if entry in SHAPE:
        return SHAPE[entry](s, p, x)
    if entry == 'chaodi':
        return x > 20 and p[x] <= min(p[x - 20:x]) and p[x] <= .75 * max(p[x - 20:x])
    if entry == 'heng':
        return x > 40 and max(p[x - 40:x + 1]) <= 1.15 * min(p[x - 40:x + 1]) and vol(s, x - 9, x + 1) <= .8 * vol(s, x - 40, x - 9)
    if entry == 'xin':
        return x <= 150 and listed(s)
    if entry == 'zuot':                                  # 近 10 天平均振幅 4% 以上，当天没封涨跌停
        return x > 10 and not D.is_up(s, x) and not D.is_down(s, x) and all(s.ref[x - 9:x + 1]) and sum((s.bars[y].h - s.bars[y].l) / s.ref[y] for y in range(x - 9, x + 1)) >= .4
    if entry == 'ultra':                                 # 近 10 天有过涨停、5 日均换手 5% 以上
        return x > 10 and any(D.is_up(s, y) for y in range(x - 9, x + 1)) and all(s.shares[x - 4:x + 1]) and sum(s.bars[y].v / s.shares[y] for y in range(x - 4, x + 1)) / 5 >= .05
    if entry == 'hot':
        h = int(RULES['hot_high'])
        return x > h and (p[x] >= max(p[x - h:x + 1]) or sum(D.is_up(s, y) for y in range(x - int(RULES['hot_days']) + 1, x + 1)) >= RULES['hot_ups'])
    return True


def span(cfg):
    """(起, 止) 日期范围，含。"""
    y = dt.date.today()
    a, b = 0, 99999999
    t = cfg.get('era')
    if t == '5':
        a = (y.year - 5) * 10000 + y.month * 100 + y.day
    elif t == '10':
        a = (y.year - 10) * 10000 + y.month * 100 + y.day
    elif t == 'old':
        b = (y.year - 10) * 10000 + y.month * 100 + y.day
    if cfg.get('from'):
        a = max(a, int(str(cfg['from']).replace('-', '')[:6]) * 100)
    if cfg.get('to'):
        b = min(b, int(str(cfg['to']).replace('-', '')[:6]) * 100 + 31)
    if b < 20000201:
        raise NoPick('行情从 2000 年开始，请把结束时间选晚一些')
    if a > b:
        raise NoPick('起始时间晚于结束时间')
    return a, b


def pool(kind, cfg):
    r = []
    for m in D.universe().values():
        if m['kind'] != kind:
            continue
        if kind == 'A':
            bd = cfg.get('board')
            if bd and m['board'] != bd or not bd and m['board'] == '北交所':
                continue
            if cfg.get('nost', True) and D.is_st(m):
                continue
        r.append(m['id'])
    if not r:
        raise NoPick('本机没有这个品种的数据，请检查通达信目录')
    return r


def market(entry, n, cfg, a, b, minpre, want, secs=20):
    """从全市场候选表里抽，再逐条复核。候选表从 2021 年 11 月左右开始。"""
    ids = {cfg['sid']} if cfg.get('sid') else set(pool('A', cfg))
    if entry in AUC:
        a = max(a, 20180101)
    C = [z for z in spots.cands(entry, cfg) if z[0] in ids and a <= z[1] <= b]
    R.shuffle(C)
    t0, err = time.time(), None

    def room(z):                                         # 选了难度：先用本机日线看后面有没有那段行情，免得白查竞价
        s = D.series(z[0], False)
        x = bisect.bisect_left([b.date for b in s.bars], z[1]) - 1
        return x >= 0 and x + n < len(s.bars) and leg(adj(s), x, x + n, want)

    def good():                                          # 竞价要联网取：一批一批并行查，够强的才去读日线
        if entry not in AUC:
            yield from C[:3000]
            return
        it = C if want is None else (z for z in C if room(z))
        it = iter(it)
        while time.time() - t0 < secs:
            q = list(itertools.islice(it, 16))
            if not q:
                return
            for z, w in zip(q, D._pool.map(lambda z: book_ok(entry, *z, cfg), q)):
                if w:
                    yield z
    for i, d, *_ in good():
        if time.time() - t0 > secs:
            break
        try:
            s = quick(i, a, minpre)
            x = bisect.bisect_left([z.date for z in s.bars], d)
            if x >= len(s.bars) or s.bars[x].date != d:
                continue
            x -= entry in AUC
            if x < minpre or x + n >= len(s.bars):
                continue
            p = adj(s)
            if want is not None and not leg(p, x, min(x + n, len(p) - 1), want):
                continue
            if ok(entry, s, x, n, cfg, p):
                return whole(s, x)
        except Exception as e:
            err = e
    if err:
        raise NoPick('抽题失败：%s' % err)
    raise NoPick('按现在的条件没抽到合适的行情，请放宽时间或条件' + ('' if C else '（这个训练只有 2021 年 11 月以后的题）'))


LOCAL = 20210901                 # 本机日线从 2021-08 开始


def quick(i, a, minpre):
    """要的日子都在本机日线范围里时，先只用本机日线筛，不必每只都联网取更早的历史。"""
    if a < LOCAL or D.universe()[i]['kind'] not in 'AE':
        return D.series(i)
    s = D.series(i, False)
    return s if len(s.bars) > minpre + 20 and s.bars[0].date < a else D.series(i)


def whole(s, x):
    """选定后换成带全部历史的同一只、同一天。"""
    f = D.series(s.meta['id'])
    if f is s:
        return s, x
    y = bisect.bisect_left([b.date for b in f.bars], s.bars[x].date)
    return (f, y) if y < len(f.bars) and f.bars[y].date == s.bars[x].date else (s, x)


def pick(kind, entry, n, cfg, tries=100):
    """返回 (Series, x)。x 之后至少还有 n 根，之前至少 60 根。"""
    a, b = span(cfg)
    ids = [cfg['sid']] if cfg.get('sid') else pool(kind, cfg)
    want = None
    df = cfg.get('diff')
    if df in ('easy', 'normal', 'hard', 'hell') and entry not in ('up', 'dn'):
        want = 1 if R.random() < RULES[df] else -1
    minpre = int(cfg.get('minpre') or 60)
    if entry == 'yao':
        from . import wave
        return wave.draw(n, cfg, a, b, minpre)
    if entry in MARKET:
        return market(entry, n, cfg, a, b, minpre, want)
    if entry == 'xin' and not cfg.get('sid'):            # 先按上市日期挑，免得大多抽到老股票
        lo = a - 10000
        ids = [i for i in ids if lo <= (D.profile(i).get('ss') or 0) <= b] or ids
    if entry in OPEN:
        a = max(a, 20180101)                             # 更早的没有竞价
    err, t0 = None, time.time()
    if a >= LOCAL and kind in 'AE':                      # 只读本机文件，可以多试几只
        tries = 200
    for k in range(tries):
        if k >= 25 and time.time() - t0 > 12:
            break
        i = R.choice(ids)
        try:
            s = quick(i, a, minpre)
        except Exception as e:
            err = e
            continue
        L = len(s.bars)
        xs = [x for x in range(minpre, L - n) if a <= s.bars[x].date <= b]
        if kind == 'F' and cfg.get('noidle', True):      # 过滤不活跃：开局前 20 天平均成交量太少的不要
            xs = [x for x in xs if sum(z.v for z in s.bars[x - 19:x + 1]) / 20 >= RULES['idle']]
        if not xs:
            continue
        if entry in ('any', 'spec') and want is None:
            return whole(s, R.choice(xs))
        p = adj(s)
        R.shuffle(xs)
        for x in xs[:4000]:
            if ok(entry, s, x, n, cfg, p) and (want is None or leg(p, x, min(x + n, L - 1), want)):
                return whole(s, x)
    if err:
        raise NoPick('抽题失败：%s' % err)
    raise NoPick('按现在的条件没抽到合适的行情，请放宽时间或条件')
