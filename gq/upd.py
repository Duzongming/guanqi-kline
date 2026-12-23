"""更新自己取的日线：向行情服务器要最近几天的，接到日线文件后面。用本机通达信的日线时不用它，通达信目录始终只读。"""
import os, struct, threading, time, datetime as dt
import concurrent.futures as cf
from . import data as D, net, tdx

ON = bool(os.environ.get('GQ_APP')) or D.TDX == D.OWN
MK = {'sz': 0, 'sh': 1, 'bj': 2}
_st = dict(run=False, p=0.0, n=0, err='', last=0)
_l = threading.Lock()


_sk = threading.local()
_order = [0, tdx.SERVERS]


def _ping(a):
    try:
        t = time.time()
        s = net.connect(a, 3)
        try:
            s.settimeout(3)
            tdx._raw(s, tdx._SETUP[0])
            tdx._raw(s, _req(1, '999999', 800, 0))
        finally:
            s.close()
        return time.time() - t, a
    except Exception:
        return 99, a


def servers():
    """各台快慢能差二十倍：测一遍，留下快的（至少两台），10 分钟内不再测。"""
    with _l:
        if time.time() - _order[0] > 600:
            r = sorted(cf.ThreadPoolExecutor(8).map(_ping, tdx.SERVERS))
            _order[:] = [time.time(), [a for k, (t, a) in enumerate(r) if k < 2 or t < r[0][0] * 4][:4]]
        return _order[1]


def _req(market, code, count, start):
    return struct.pack('<HIHHHH6sHHHHIIH', 0x10c, 0x01016408, 0x1c, 0x1c, 0x52d, market, code.encode(), 9, 1, start, count, 0, 0, 0)


def _call(pkt):
    """单独的连接：只发第一个握手包，服务器才按旧格式给日线。"""
    err, L = None, servers()
    for k in range(4):
        try:
            if getattr(_sk, 's', None) is None:
                a = L[(threading.get_ident() // 64 + k) % len(L)]
                _sk.s = net.connect(a, 4)
                _sk.s.settimeout(6)
                tdx._raw(_sk.s, tdx._SETUP[0])
            return tdx._raw(_sk.s, pkt)
        except Exception as e:
            err = e
            if getattr(_sk, 's', None) is not None:
                _sk.s.close()
            _sk.s = None
    raise IOError('行情服务器没有响应：%s' % err)


def bars(market, code, count, index=False, start=0):
    """从最新往回数第 start 根起的 count 根日线 [(日期, 开, 高, 低, 收, 额, 量, 尾4字节)]，价格是整数，单位和 .day 文件一致。"""
    b = _call(_req(market, code, count, start))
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
    p = _path(i)
    if not os.path.exists(p):
        return 0
    with open(p, 'r+b') as f:
        f.seek(0, 2)
        n = f.tell() // 32
        f.seek((n - 1) * 32)
        d = struct.unpack('<I', f.read(4))[0]
        if d >= last:
            return 0
        g = (dt.date(now // 10000, now // 100 % 100, now % 100) - dt.date(d // 10000, d // 100 % 100, d % 100)).days
        r = bars(MK[i[:2]], '999999' if i == 'sh000001' else i[2:], min(800, g * 5 // 7 + 4), kind in 'IZ')
        new = [x for x in r if d < x[0] <= last and x[4] > 0 and x[6] > 0]
        if new and r[0][0] > d and len(r) >= 800:        # 隔得太久，中间接不上
            return 0
        f.seek(n * 32)
        f.write(b''.join(pack(i, kind, x) for x in new))
        return len(new)


def _today():
    """最近一个已经收完盘的日子（北京时间）。"""
    n = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    return int((n if n.hour * 60 + n.minute >= 960 else n - dt.timedelta(days=1)).strftime('%Y%m%d'))


def ends():
    try:
        with open(_path('sh000001'), 'rb') as f:
            f.seek(-32, 2)
            return struct.unpack('<I', f.read(4))[0]
    except OSError:
        return 0


def _run():
    try:
        now = _today()
        r = bars(1, '999999', 3, True)
        last = max(x[0] for x in r if x[0] <= now)       # 上证指数最近收完盘的交易日
        L = [(i, m['kind']) for i, m in D.universe().items() if m['kind'] in 'AIEC' and i != 'sh000001']
        L += [('sh' + f[2:8], 'Z') for f in os.listdir(os.path.join(D.TDX, 'vipdoc', 'sh', 'lday')) if f.startswith('sh881')]
        if ends() < last:
            bad, done = 0, [0]

            def go(z):
                try:
                    return one(z[0], z[1], now, last)
                except OSError:
                    return -1
                finally:
                    done[0] += 1
                    _st['p'] = done[0] / len(L)
            for k in D._pool.map(go, L):
                bad += k < 0
                _st['n'] += k > 0
            if bad > len(L) // 20:
                raise IOError('有 %d 个品种没取到，请换个网络再点一次' % bad)
            one('sh000001', 'I', now, last)              # 上证最后写：中途断了，下次还会接着补
            for c in (D._mem, D._ser):
                c.clear()
            D._cal = None
            from . import tdxind
            tdxind._c.clear()
        from . import fetch
        fetch.relist()
        _st['last'] = ends()
    except Exception as e:
        _st['err'] = str(e)
    finally:
        _st['run'] = False


def go(act=None):
    with _l:
        if act == 'start' and ON and not _st['run']:
            _st.update(run=True, p=0.0, n=0, err='')
            threading.Thread(target=_run, daemon=True).start()
    return dict(_st, on=ON, last=ends() if ON else 0)
