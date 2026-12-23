"""短线训练的起点：扫一遍本机全市场日线，记下断板反包、弱转强、抢筹、触板的候选日和每天的最高连板股；抽题时再用准确的涨跌停价逐条复核。"""
import threading, time
from . import data as D

KEY = 'spots2'
_lock, _mem, _st = threading.Lock(), [None, 0], dict(run=False)
SKIP = 60            # 每只股票文件里的前 60 根不用：新股连续一字板不算龙头


def _scan():
    lead, c = {}, dict(fb=[], db=[], qc=[], rzq=[], touch=[])
    last = 0
    U = D.universe()
    for n, (i, m) in enumerate(U.items()):
        _st['p'] = n / len(U)
        if m['kind'] != 'A' or m['board'] == '北交所' or D.is_st(m):
            continue
        if D.EASE:
            time.sleep(.005)
        b = D.local_day(i)
        if len(b) < SKIP + 20:
            continue
        last = max(last, b[-1].date)
        p = D.limit_pct(m, 20250102, 999, True)
        k, ks, hit = 0, [0], [False]
        for x in range(1, len(b)):
            a, pc = b[x], b[x - 1].c
            u = D.rnd(D.rnd(pc) * (1 + p)) - 1e-6
            k = k + 1 if a.c >= u else 0
            ks.append(k)
            hit.append(a.h >= u)
            if x < SKIP:
                continue
            d = a.date
            if k >= 2:
                z = lead.get(d)
                if not z or z[0] < k:
                    lead[d] = [k, [i]]
                elif z[0] == k:
                    z[1].append(i)
            if not k and ks[x - 1]:
                c['db'].append((i, d, ks[x - 1]))
            for g in (1, 2):                             # 断板后一两天内收盘越过断板日最高
                if ks[x - g] == 0 and ks[x - g - 1] and a.c > b[x - g].h and a.c / pc >= 1.04 and (g == 1 or not ks[x - 1] and b[x - 1].c <= b[x - 2].h):
                    c['fb'].append((i, d, ks[x - g - 1]))
                    break
            if hit[x] and a.o < u:
                c['touch'].append((i, d, ks[x - 1] + 1))
            if a.o < u and a.o / pc >= 1.015:
                if a.o / pc >= 1.02:
                    c['qc'].append((i, d, round(b[x - 1].v), round(a.o / pc - 1, 4)))
                if ks[x - 1] == 0 and (hit[x - 1] or ks[x - 2]):
                    c['rzq'].append((i, d, round(b[x - 1].v), round(a.o / pc - 1, 4)))
    return dict(last=last, t=time.time(), lead={str(d): v for d, v in lead.items()}, c=c)


def _slim(t):
    """几十万行里代码和日期大量重复：相同的共用一份，内存少一大半。"""
    if t:
        one = {}
        for k, L in t['c'].items():
            t['c'][k] = [tuple([one.setdefault(x, x) for x in r]) for r in L]
        for z in t['lead'].values():
            z[1] = [one.setdefault(x, x) for x in z[1]]
    return t


def _build():
    try:
        r = _scan()
        if r['last']:
            _mem[0] = _slim(D.cput(KEY, r))
    finally:
        _st['run'] = False


def table():
    """候选表；没有就现算（约半分钟，只有第一次），本机日线新了一周以上就在后台更新。"""
    with _lock:
        if not _mem[0]:
            _mem[0] = _slim(D.cget(KEY))
        if not _mem[0]:
            _build()
        elif not _st['run'] and time.time() - _mem[1] > 3600:
            _mem[1] = time.time()
            z = D.local_day('sh000001')
            if z and z[-1].date - _mem[0]['last'] > 7:
                _st['run'] = True
                threading.Thread(target=_build, daemon=True).start()
        return _mem[0]


def top(date, i):
    """那天全市场连板最高的是不是它。"""
    z = (table() or {}).get('lead', {}).get(str(date))
    return bool(z) and i in z[1]


def cands(entry, cfg):
    """[(品种, 日期)]：日期是起点（最后可见的那根）；竞价两种给的是信号当天，抽题时往前退一根。"""
    t = table()
    if not t:
        return []
    if entry == 'dragon':
        k = int(cfg.get('dk') or 3)
        if cfg.get('dst') == 'back':
            L = t['lead']
            ds = sorted(int(d) for d in L)
            nx = dict(zip(ds, ds[1:]))
            nxt = {(i, d) for i, d, n in t['c']['db'] if n >= k}
            return [(i, nx[d]) for d in ds if d in nx and L[str(d)][0] >= k for i in L[str(d)][1] if (i, nx[d]) in nxt]
        return [(i, int(d)) for d, (h, ids) in t['lead'].items() if h >= k for i in ids]
    if entry == 'fanbao':
        k = int(cfg.get('fk') or 2)
        return [(i, d) for i, d, n in t['c']['db' if cfg.get('fst') == 'break' else 'fb'] if n >= k]
    if entry == 'daban':
        k = int(cfg.get('dbk') or 0)
        return [(i, d) for i, d, n in t['c']['touch'] if not k or (n >= 3 if k == 3 else n == k)]
    g = float(cfg.get('gap') or 2) / 100 - .003             # 除权日昨收会变，留一点余量，准确的在复核时算
    return [(i, d, v) for i, d, v, o in t['c']['qc' if entry == 'qiang' else 'rzq'] if o >= g]
