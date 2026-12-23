"""形态选股：当日涨停（几连板）/ 新高（60、120、250 日），附后续涨幅和 RPS；涨跌预测的核对。只用本机日线。"""
import threading, time
from . import data as D, db

_st = dict(run=False, p=0.0)
KEEP = 250


def _build():
    try:
        u = [(i, m) for i, m in D.universe().items() if m['kind'] == 'A' and m['board'] != '北交所']
        days, sig = {}, {}
        for n, (i, m) in enumerate(u):
            _st['p'] = n / len(u)
            if D.EASE:
                time.sleep(.005)
            b = D.local_day(i)[-(KEEP + 260):]
            if len(b) < 70:
                continue
            p, f, up, ban = [], 1.0, [False] * len(b), []
            for x, a in enumerate(b):                    # 除权用昨收跳空近似：超过涨跌幅限制的缺口视为除权
                if x:
                    lim = D.limit_pct(m, a.date, 999, True)
                    r = a.o / b[x - 1].c
                    if r < 1 - lim - .015:
                        f *= 1 / r
                    up[x] = a.c >= D.rnd(D.rnd(b[x - 1].c) * (1 + lim)) - 1e-6 and a.c == a.h
                p.append(a.c * f)
                ban.append(ban[-1] + 1 if up[x] and ban else 1 if up[x] else 0)
            z = len(p) - 1
            for x in range(max(61, len(p) - KEEP), len(p)):
                r120 = p[x] / p[max(0, x - 120)] - 1
                days.setdefault(b[x].date, []).append((r120, i))
                hi = p[x] >= max(p[x - 60:x + 1]) and p[x - 1] < max(p[max(0, x - 61):x])
                if up[x] or hi:
                    pc = b[x - 1].c
                    sig.setdefault(b[x].date, []).append([i, m['name'], 1 if up[x] else 0, 1 if hi else 0, b[x].c, round((b[x].c / pc - 1) * 100, 2) if p[x] / p[x - 1] == b[x].c / pc else round((p[x] / p[x - 1] - 1) * 100, 2)]
                                                          + [round((p[x + k] / p[x] - 1) * 100, 2) if x + k <= z else None for k in (5, 10, 20)] + [round((p[z] / p[x] - 1) * 100, 2), ban[x], (250 if x >= 250 and p[x] >= max(p[x - 250:x]) else 120 if x >= 120 and p[x] >= max(p[x - 120:x]) else 60) if hi else 0])
        out = {}
        for d in sorted(days)[-KEEP:]:
            rk = {i: round((k + 1) / len(days[d]) * 100, 1) for k, (_, i) in enumerate(sorted(days[d]))}
            out[str(d)] = [r[:10] + [rk.get(r[0])] + r[10:] for r in sig.get(d, [])]
        _mem[1] = dict(last=max(days) if days else 0, days=out)
        D.cput('signals2', _mem[1])
    finally:
        _st['run'] = False


_mem = [0, None]


def get(date=None):
    last = D.local_day('sh000001')
    last = last[-1].date if last else 0
    busy = _st['run']                                    # 要在取结果之前看：不然刚好算完时拿着旧的，会再算一遍
    c = _mem[1]
    if not c:
        c = D.cget('signals2')
        _mem[1] = _mem[1] or c
    if not c or c['last'] < last:
        if not busy and not _st['run']:
            _st['run'] = True
            _st['p'] = 0
            threading.Thread(target=_build, daemon=True).start()
        if not c:
            return dict(building=True, p=_st['p'])
    ds = sorted(c['days'], reverse=True)
    d = str(date) if date and str(date) in c['days'] else ds[0]
    return dict(dates=ds, date=d, rows=[r + [D.industry(r[0])] for r in c['days'][d]], building=_st['run'], p=_st['p'])


def ups(d):
    """d 的前一个交易日涨停的 {品种: 连板数}。还没算过就在后台开始算，先给空。"""
    get()
    c = (_mem[1] or {}).get('days', {})
    p = max((k for k in c if int(k) < d), default=None)
    return {r[0]: r[11] for r in c[p] if r[11]} if p else {}


def of(sid):
    """这只股票近一年出现过的信号 [[日期, 文字]]；还没算过就在后台开始算，这次先给空。"""
    get()
    c = _mem[1] or D.cget('signals2')
    out = []
    for d, rs in (c or {}).get('days', {}).items():
        for r in rs:
            if r[0] == sid:
                out.append([int(d), '、'.join(t for t in ('涨停' if r[11] == 1 else '%d连板' % r[11] if r[11] else '', '%d日新高' % r[12] if r[12] else '') if t)])
    return sorted(out)


def quote(x):
    """自选一行的行情：最后一根日线，和加入那天比。"""
    try:
        s = D.series(x['sid'], False)
        n = len(s.bars) - 1
        if n < 1:
            return {}
    except Exception:
        return {}
    d = int(time.strftime('%Y%m%d', time.localtime(x['t'])))
    k = max((j for j in range(max(0, n - 3000), n + 1) if s.bars[j].date <= d), default=0)
    a = s.bars[n].c * s.factor[n]
    return dict(price=s.bars[n].c, date=s.bars[n].date, chg=s.bars[n].c / (s.ref[n] or s.bars[n - 1].c) - 1, since=a / (s.bars[k].c * s.factor[k]) - 1, ind=D.industry(x['sid']))


def last(sid):
    """本机最后一根日线：{price, date}；没有就 None。"""
    try:
        b = D.series(sid, False).bars[-1]
        return dict(price=b.c, date=b.date)
    except Exception:
        return None


def check(p):
    """预测到期核对。p: {sid, dir, days, date, price}"""
    try:
        s = D.series(p['sid'], False)
    except Exception:
        return dict(p, state='无数据')
    k = next((x for x, b in enumerate(s.bars) if b.date >= p['date']), None)
    if k is None:
        return dict(p, state='等待')
    e = min(k + int(p['days']), len(s.bars) - 1)
    r = s.bars[e].c * s.factor[e] / (s.bars[k].c * s.factor[k]) - 1
    d = 1 if p['dir'] == 'up' else -1
    z = {b.date: b.c for b in D.local_day('sh000001')} if e > k else {}
    a, c = z.get(s.bars[k].date), z.get(s.bars[e].date)
    w = [(s.bars[y].c * s.factor[y] / (s.bars[k].c * s.factor[k]) - 1) * d for y in range(k + 1, e + 1)]
    fin = k + int(p['days']) <= len(s.bars) - 1
    return dict(p, now=s.bars[e].c, r=r * d, raw=r, idx=c / a - 1 if a and c else None, best=max(w, default=0), worst=min(w, default=0), gone=e - k, left=max(0, k + int(p['days']) - len(s.bars) + 1), state='到期' if fin else '进行中', win=r * d > 0)
