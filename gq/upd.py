"""更新日线：向行情服务器要最近几天的，接到自己取的日线文件后面。用本机通达信的日线时，它还没下载的日子另存一份（见 data.raw_day），通达信目录始终只读。"""
import os, struct, threading, time, datetime as dt
import concurrent.futures as cf
from . import data as D, tdx

ON = not D.OVER
MK = {'sz': 0, 'sh': 1, 'bj': 2}
EARLY = 15 * 60 + 35                                    # 创业板、科创板的盘后交易到 15:30，这之前取的当天日线，量还会变
_st = dict(run=False, p=0.0, n=0, err='', last=0)
_l = threading.Lock()


def _req(market, code, count, start):
    return struct.pack('<HIHHHH6sHHHHIIH', 0x10c, 0x01016408, 0x1c, 0x1c, 0x52d, market, code.encode(), 9, 1, start, count, 0, 0, 0)


def bars(market, code, count, index=False, start=0):
    """从最新往回数第 start 根起的 count 根日线 [(日期, 开, 高, 低, 收, 额, 量, 尾4字节)]，价格是整数，单位和 .day 文件一致。"""
    b = tdx.call(_req(market, code, count, start), 1)
    n, p, pre, out = struct.unpack('<H', b[:2])[0], 2, 0, []
    for _ in range(n):
        d = struct.unpack('<I', b[p:p + 4])[0]
        o, p = tdx._vint(b, p + 4)
        c, p = tdx._vint(b, p)
        h, p = tdx._vint(b, p)
        l, p = tdx._vint(b, p)
        v, a = struct.unpack('<II', b[p:p + 8])
        p += 8
        t = b'\0\0\1\0'
        if index:
            t = b[p:p + 4]
            p += 4
        o += pre
        out.append((d, o, o + h, o + l, o + c, tdx._vol(a), tdx._vol(v), t))
        pre = o + c
    return out


def _path(i):
    c = '999999' if i == 'sh000001' else i[2:]
    return os.path.join(D.TDX, 'vipdoc', i[:2], 'lday', i[:2] + c + '.day')


def pack(i, kind, r):
    """一行行情 → .day 的 32 字节。"""
    d, o, h, l, c, a, v, t = r
    if kind != 'E' and kind != 'C':                      # 服务器价格是千分之一元，个股和指数文件是百分之一元
        o, h, l, c = [int(x / 10 + .5) for x in (o, h, l, c)]
    elif kind == 'C':
        o, h, l, c = [x * 10 for x in (o, h, l, c)]
    v *= 100
    v = int(v + .5)
    if v > 4294967295:                                   # 装不下时通达信记成 100 份一单位，余数和标记放在尾巴
        v, t = v // 100, struct.pack('<HH', v % 100, 0xc364)
    return struct.pack('<IIIIIfI', d, o, h, l, c, a, v) + t


def one(i, kind, now, last):
    """补一只，返回新加的根数。"""
    d = _tail(i)
    if not d or d >= last:
        return 0
    g = (dt.date(now // 10000, now // 100 % 100, now % 100) - dt.date(d // 10000, d // 100 % 100, d % 100)).days
    r = bars(MK[i[:2]], '999999' if i == 'sh000001' else i[2:], min(800, g * 5 // 7 + 4), kind in 'IZ')
    new = [x for x in r if d < x[0] <= last and x[4] > 0 and x[6] >= 1]
    if new and r[0][0] > d and len(r) >= 800:            # 隔得太久，中间接不上
        return 0
    if new:
        _add([(i, b''.join(pack(i, kind, x) for x in new))])
    return len(new)


def _add(L):
    """把 [(品种, 日线字节)] 接到各自后面。"""
    if D.OVER:
        return D.more_add(L)
    for i, b in L:
        with open(_path(i), 'r+b') as f:
            f.seek(0, 2)
            f.seek(f.tell() // 32 * 32)
            f.write(b)


def _row(i):
    """最后一根日线的 32 字节，没有是空。"""
    try:
        with open(_path(i), 'rb') as f:
            n = f.seek(0, 2) // 32
            f.seek(max(0, n - 1) * 32)
            b = f.read(32)
    except OSError:
        return b''
    if D.OVER and len(b) == 32:
        with D._mlock:
            a = D._mget().get(i, b'')[-32:]
        if a and struct.unpack('<I', a[:4]) > struct.unpack('<I', b[:4]):
            return a
    return b if len(b) == 32 else b''


def _today():
    """最近一个已经收完盘的日子（北京时间）。"""
    n = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    return int((n if n.hour * 60 + n.minute >= 902 else n - dt.timedelta(days=1)).strftime('%Y%m%d'))


def ends():
    return _tail('sh000001')


def _qt(ids):
    """网页批量报价 → {id: 字段}。"""
    t = D.http('https://qt.gtimg.cn/q=' + ','.join(ids), tries=2).decode('gbk', 'ignore')
    out = {}
    for x in t.split(';'):
        a, _, v = x.strip().partition('=')
        out[a[2:]] = v.strip('"').split('~')
    return out


def _days(now):
    """最近两个收完盘的交易日 (前一天, 最后一天)。行情服务器连不上，就拿报价里的昨收和手上最后一天对。"""
    try:
        d = [x[0] for x in bars(1, '999999', 5, True) if x[0] <= now]
        return d[-2], d[-1]
    except OSError:
        v, e = _qt(['sh000001']).get('sh000001') or [], ends()
        if len(v) < 40:
            raise
        q = int(v[30][:8])
        c = struct.unpack('<IIIII', _row('sh000001')[:20])[4]
        if q <= e or q > now and abs(float(v[4]) * 100 - c) < 2:
            return 0, e                                  # 已经是最新
        if q > now or abs(float(v[4]) * 100 - c) >= 2:   # 差了不止一天，报价补不了
            raise
        return e, q


def _tail(i):
    """日线文件最后一根的日期，没有是 0。"""
    b = _row(i)
    return struct.unpack('<I', b[:4])[0] if b else 0


def quote(i, kind, v, last):
    """网页报价的一行 → 那天的日线（.day 的 32 字节）；停牌是空的，不是那天的报价是 None。"""
    if len(v) < 40 or v[30][:8] != str(last):
        return None
    m = {'E': 1000, 'C': 10000}.get(kind, 100)
    o, h, l, c = [round(float(v[z]) * m) for z in (5, 33, 34, 3)]
    vol, amt = [float(z) for z in v[35].split('/')[1:3]]
    if not (o and vol and amt):
        return b''
    if v[30][8:12] < '1500' and len(v[30]) >= 12:         # 收盘价还没出来
        return None
    if kind in 'AE' and amt / vol > c / m * 10:          # 多数按手给，科创板等按股给：拿成交额除一下就知道
        vol *= 100
    vol, t = int(vol), b'\0\0\1\0' if kind != 'I' else b'\0' * 4
    if vol > 4294967295:
        vol, t = vol // 100, struct.pack('<HH', vol % 100, 0xc364)
    return struct.pack('<IIIIIfI', last, o, h, l, c, amt, vol) + t


def _quick(L, prev, last):
    """只差一天时，用批量报价一次补 200 只，全市场约 10 秒。返回没补上、要一只只补的。"""
    now = [z for z in L if _tail(z[0]) == prev]
    done, B, K = {i for i, _ in L if _tail(i) >= last}, [now[k:k + 200] for k in range(0, len(now), 200)], dict(now)

    def get(b):
        try:
            q = _qt([i for i, _ in b])
        except D.DataError:
            return
        w = []
        for i, v in q.items():
            try:
                r = quote(i, K[i], v, last) if i in K else None
            except (ValueError, IndexError, ZeroDivisionError):
                r = None
            if r is not None:
                if r:
                    w.append((i, r))
                    _st['n'] += 1
                done.add(i)
        if w:
            _add(w)
        _st['p'] = min(.9, _st['p'] + .9 / len(B))
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(get, B))
    return [z for z in L if z[0] not in done]


def _each(L, now, last, fast):
    """一只只补。返回没取到的个数。"""
    bad, done, p0 = 0, [0], _st['p']

    def f(z):
        try:
            return one(z[0], z[1], now, last)
        except OSError:
            return -1
        finally:
            done[0] += 1
            _st['p'] = p0 + (1 - p0) * done[0] / len(L)
    with cf.ThreadPoolExecutor(12 if fast else 5) as ex:  # 正在用的时候少开几个，别让看分时的排在几千只后面
        for k in ex.map(f, L):
            bad += k < 0
            _st['n'] += k > 0
            if bad > 300:                                # 网断了，不用一只只试到底
                ex.shutdown(wait=False, cancel_futures=True)
                break
    return bad


def _run(fast=False):
    try:
        now = _today()
        prev, last = _days(now)
        if ends() < last:
            sh = 'sh000001'
            from . import fetch
            L = []                                       # 按文件来：刚上市、还进不了列表的也要接着补
            for m in MK:
                p = os.path.join(D.TDX, 'vipdoc', m, 'lday')
                for f in os.listdir(p) if os.path.isdir(p) else []:
                    i = f[:8]
                    k = 'Z' if i.startswith('sh881') else fetch.kind(i)
                    if k and i != sh and f == i + '.day':
                        L.append((i, k))
            S, X = [z for z in L if z[1] in 'AEC'], [z for z in L if z[1] in 'IZ']      # 指数要涨跌家数，报价里没有
            if ends() == prev:
                S = _quick(S, prev, last)
            down, bad = False, 0
            try:
                bars(1, '999999', 1, True)
            except OSError:
                down = True
            if down:                                     # 行情服务器全不通：股票靠报价补上了，指数也先用报价，行业指数以后再补
                I = [z for z in X if z[1] == 'I'] + [(sh, 'I')]
                if len(S) > 500 or [z for z in _quick(I, prev, last) if z[0] == sh]:
                    raise IOError('连不上行情服务器，请在设置里点「检测网络」看看')
            else:
                bad = _each(X + S, now, last, fast)
                if bad > len(L) // 20:
                    raise IOError('有 %d 个品种没取到，请换个网络再点一次' % bad)
                one(sh, 'I', now, last)                  # 上证最后写：中途断了，下次还会接着补
            for c in (D._mem, D._ser):
                c.clear()
            D._cal = D._uni = None
            from . import tdxind
            tdxind._c.clear()
        _st['last'] = ends()
        n = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
        if ends() == int(n.strftime('%Y%m%d')) and _st['n'] and n.hour * 60 + n.minute < EARLY:
            D.cput('early', ends())
    except Exception as e:
        _st['err'] = str(e)
    finally:
        _st['run'] = False


def early():
    """哪一天的日线是刚收盘时取的，还要再对一遍；没有是 0。"""
    d = D.cget('early') or 0
    return d if d and d == ends() else 0


def _fix():
    """把刚收盘时取的那根日线，用最后的报价再对一遍，不一样就改掉。"""
    try:
        d = early()
        L = [(i, m['kind']) for i, m in D.universe().items() if m['kind'] in 'AEC'] if d else []
        K, got = dict(L), [0]

        def get(b):
            w = []
            for i, v in _qt(b).items():
                try:
                    r = quote(i, K[i], v, d) if i in K else None
                except (ValueError, IndexError, ZeroDivisionError):
                    r = None
                got[0] += bool(r)
                o = _row(i) if r else b''
                if o[:4] == struct.pack('<I', d) and o[:28] != r[:28]:
                    w.append((i, r))
            _st['p'] = min(.99, _st['p'] + 200 / max(1, len(L)))
            return w
        with cf.ThreadPoolExecutor(4) as ex:
            W = [z for w in ex.map(get, [[i for i, _ in L[k:k + 200]] for k in range(0, len(L), 200)]) for z in w]
            if d and not got[0]:                         # 报价已经翻到下一天：有盘后交易的那些向行情服务器要
                def ask(i):
                    r = next((x for x in bars(MK[i[:2]], i[2:], 8) if x[0] == d), None)
                    r, o = r and pack(i, K[i], r), _row(i)
                    return (i, r) if r and o[:4] == r[:4] and o[:28] != r[:28] else None
                W += [z for z in ex.map(ask, [i for i, k in L if k == 'A' and i[:4] in ('sz30', 'sh68')]) if z]
        if D.OVER:
            if W:
                D.more_set(W)
        else:
            for i, r in W:
                with open(_path(i), 'r+b') as f:
                    f.seek((f.seek(0, 2) // 32 - 1) * 32)
                    f.write(r)
        _st['n'] = len(W)
        D.cput('early', 0)
        if W:
            for c in (D._mem, D._ser):
                c.clear()
    except Exception as e:
        _st['err'] = str(e)
    finally:
        _st['run'] = False


def go(act=None, fast=False):
    with _l:
        if act == 'fix' and not _st['run']:
            _st.update(run=True, p=0.0, n=0, err='')
            threading.Thread(target=_fix, daemon=True).start()
        if act == 'start' and not _st['run']:
            _st.update(run=True, p=0.0, n=0, err='')
            threading.Thread(target=_run, args=(fast,), daemon=True).start()
    return dict(_st, on=ON, last=ends())


_at = [0.0]


def auto():
    """用本机通达信时：它还没有最近一天的日线，就在后台自己补。十分钟内只试一次。"""
    if D.OVER and time.time() - _at[0] > 600 and 0 < ends() < _today():
        _at[0] = time.time()
        go('start')
