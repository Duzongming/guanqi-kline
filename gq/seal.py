"""涨停股的封单和涨停价成交量。
最大封单、收盘封单（元）：开盘啦公开的历史涨停列表，2018 年起（最早几个月没有收盘封单），当天的要过后才有，取到就一直存着；没有时收盘封单用通达信的收盘竞价明细（2025-07-22 起）。
涨停价成交量：通达信逐笔里价格等于涨停价的加起来，和日线总量对得上才给。"""
import datetime as dt
import json, struct, threading, time
import concurrent.futures as cf
from urllib.parse import urlencode
from . import data as D, tdx

URL = 'https://apphis.longhuvip.com/w1/api/index.php?'
MK = {'sz': 0, 'sh': 1, 'bj': 2}
_l, _day, _hit, _bad = threading.Lock(), {}, {}, {}


def _bj():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))


def sid(c):
    return ('sh' if c[0] == '6' else 'bj' if c[0] in '48' or c[:2] == '92' else 'sz') + c


def parse(R):
    """列表 → {品种: [最大封单, 收盘封单]}。对方没有字段说明，第 9、24 列是和东方财富、通达信核对出来的；对不上样子的不要。"""
    out = {}
    for r in R:
        try:
            c, a, z = str(r[0]), float(r[23]), float(r[8])
        except (IndexError, TypeError, ValueError):
            continue
        if len(c) == 6 and c.isdigit() and a >= z >= 0 and a:
            out[sid(c)] = [round(a), round(z) or None]
    return out


def day(d):
    """那天全部涨停股的封单；还没有或没取到是 {}。"""
    with _l:
        if d in _day:
            return _day[d]
        k = 'seal_%d' % d
        v = D.cget(k)
        if v is None:
            if time.time() < _bad.get(d, 0):
                return {}
            v, seen = {}, 0
            try:
                for p in range(0, 1000, 20):
                    j = json.loads(D.http(URL + urlencode(dict(a='HisDaBanList', c='HisHomeDingPan', Day='%d-%02d-%02d' % (d // 10000, d // 100 % 100, d % 100), PidType=1, Type=9, Order=1, Index=p, st=20,
                                                               Is_st=1, Filter=0, FilterMotherboard=0, FilterTIB=0, FilterGem=0, PhoneOSNew=1, apiv='w42', VerSion='5.21.0.2')), ua=False))
                    L = j.get('list') or []
                    v.update(parse(L))
                    seen += len(L)
                    if len(L) < 20:
                        break
            except (OSError, ValueError, AttributeError, D.DataError):
                v = {}
            if not v:                                    # 当天的还没有，或者断网：过一会再问
                _bad[d] = time.time() + 600
                return {}
            D.cput(k, v)
        if len(_day) > 60:
            _day.clear()
        _day[d] = v
        return v


def ticks(m, c, d, now=False):
    """全天逐笔成交 [(价格整数, 手)]；now 是取最近一个交易日的那条命令。"""
    st, out = 0, []
    while st < 60000:
        b = tdx.call(bytes.fromhex('0c17080101010e000e00c50f') + struct.pack('<H6sHH', m, c.encode(), st, 1800) if now else
                     bytes.fromhex('0c013001000112001200b50f') + struct.pack('<IH6sHH', d, m, c.encode(), st, 2000))
        n, p, last = struct.unpack('<H', b[:2])[0] if len(b) > 6 else 0, 2 if now else 6, 0
        for _ in range(n):
            x, p = tdx._vint(b, p + 2)
            v, p = tdx._vint(b, p)
            if now:
                _, p = tdx._vint(b, p)
            k, p = tdx._vint(b, p)
            _, p = tdx._vint(b, p)
            last += x
            if k != 8:                                   # 8 是竞价过程中的，没有真成交
                out.append((last, v))
        st += n
        if n < 1000:
            break
    return out


def share(T, lim, vol):
    """逐笔、涨停价、日线总量（股）→ 涨停价上成交了多少股；逐笔不全（和日线差 3% 以上）是 None。"""
    t = sum(v for _, v in T)
    if not t or not vol or not any(abs(t * u / vol - 1) < .03 for u in (100, 1)):
        return None
    return round(sum(v for p, v in T if abs(p - lim * 100) < .5) / t * vol)


def hit(i, d):
    """[涨停价成交股数, 占全天, 金额]；算不出是 None。"""
    if (i, d) in _hit:
        return _hit[i, d]
    s = D.series(i)
    x = next((x for x in range(len(s.bars) - 1, -1, -1) if s.bars[x].date <= d), -1)
    if x < 0 or s.bars[x].date != d or not s.limit[x]:
        return None
    lim, vol, m, c = s.limit[x][0], s.bars[x].v, MK[i[:2]], i[2:]
    v = share(ticks(m, c, d), lim, vol)
    if v is None and x == len(s.bars) - 1:
        v = share(ticks(m, c, d, True), lim, vol)
    r = None if v is None else [v, round(v / vol, 4), round(v * lim)]
    if r:
        if len(_hit) > 20000:
            _hit.clear()
        _hit[i, d] = r
    return r


def many(L, d):
    """{品种: dict(m 最大封单, z 收盘封单, h 涨停价成交)}，没有的是 None。要联网，一次别太多。"""
    S = day(d)

    def one(i):
        m, z = S.get(i) or (None, None)
        h = None
        try:
            h = hit(i, d)
            if z is None and d >= 20250722 and (d < int(_bj().strftime('%Y%m%d')) or _bj().hour >= 15):
                b = tdx.auction_book(MK[i[:2]], i[2:], d)
                if b and b[-1][0] >= 897 and b[-1][4] > 0:
                    z = round(b[-1][2] * b[-1][4] * 100)
        except (OSError, struct.error, IndexError, D.DataError):
            pass
        return i, dict(m=m, z=z, h=h)
    with cf.ThreadPoolExecutor(3 if D.EASE else 5) as ex:
        return dict(ex.map(one, L))


def one(i, d):
    """分时图上用：那天碰过涨停价才有 dict(m 最大封单, z 收盘封单, h 涨停价成交, up 收盘封没封住)，没碰过、还没收盘是 None。"""
    now = _bj()
    if i not in D.universe() or d == int(now.strftime('%Y%m%d')) and now.hour < 15:
        return None
    s = D.series(i)
    x = next((x for x in range(len(s.bars) - 1, -1, -1) if s.bars[x].date <= d), -1)
    if x < 0 or s.meta['kind'] != 'A' or s.bars[x].date != d or not s.limit[x] or s.bars[x].h < s.limit[x][0] - .001:
        return None
    return dict(many([i], d)[i], up=s.bars[x].c > s.limit[x][0] - .001)
