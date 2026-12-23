"""通达信行情协议：历史分时、除权与股本变动。只用标准库。"""
import socket, struct, zlib, threading, time
from . import net
SERVERS = [('110.41.147.114', 7709), ('180.153.18.170', 7709), ('124.71.187.122', 7709), ('115.238.56.198', 7709),
           ('115.238.90.165', 7709), ('218.75.126.9', 7709), ('60.191.117.167', 7709)]
_SETUP = [bytes.fromhex(x) for x in ('0c0218930001030003000d0001', '0c0218940001030003000d0002',
          '0c031899000120002000db0fd5d0c9ccd6a4a8af0000008fc22540130000d500c9ccbdf0d7ea00000002')]
NOAU = {'110.41.147.114', '124.71.187.122'}               # 这两台没有历史竞价过程，排在后面备用
_local = threading.local()
_bad = {}
_down = [0]                                              # 上次全部连不上的时间，15 秒内不再逐台试


class Down(IOError):
    pass


def _rx(s, n):
    b = bytearray()
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise IOError('连接被关闭')
        b += c
    return bytes(b)


def _raw(s, pkt):
    s.sendall(pkt)
    h = _rx(s, 16)
    z, u = struct.unpack('<HH', h[12:16])
    b = _rx(s, z)
    return zlib.decompress(b) if z != u else b


def _connect():
    now = time.time()
    if _down[0] > now - 15:
        raise Down('通达信服务器暂时都连不上')
    order = sorted(SERVERS, key=lambda a: (_bad.get(a, 0) > now - 120, a[0] in NOAU, hash((a, threading.get_ident()))))
    err = None
    for a in order:
        try:
            s = net.connect(a, 3)
            s.settimeout(6)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            for p in _SETUP:
                _raw(s, p)
            _local.addr = a
            return s
        except Exception as e:
            _bad[a] = now
            err = e
    _down[0] = time.time()
    raise Down('通达信服务器都连不上: %r' % err)


def call(pkt):
    for k in range(3):
        try:
            s = getattr(_local, 'sock', None)
            if s is None:
                s = _local.sock = _connect()
            return _raw(s, pkt)
        except Down:
            raise
        except Exception as e:
            try:
                _local.sock.close()
            except Exception:
                pass
            _local.sock = None
            if getattr(_local, 'addr', None):
                _bad[_local.addr] = time.time()
            err = e
    raise IOError(str(err))


def _vint(b, p):
    x = b[p]; p += 1
    neg = x & 0x40
    v = x & 0x3f
    sh = 6
    while x & 0x80:
        x = b[p]; p += 1
        v |= (x & 0x7f) << sh
        sh += 7
    return (-v if neg else v), p


def minutes(market, code, date):
    """返回 [(价格整数, 量)]，价格单位由调用方换算。"""
    b = call(bytes.fromhex('0c01300001010d000d00b40f') + struct.pack('<IB6s', date, market, code.encode()))
    if len(b) < 6:
        return []
    n = struct.unpack('<H', b[:2])[0]
    p = 6
    out = []
    last = 0
    for _ in range(n):
        if p >= len(b):
            break
        d, p = _vint(b, p)
        _, p = _vint(b, p)
        v, p = _vint(b, p)
        last += d
        out.append((last, v))
    return out


def auction(market, code, date):
    """当天 9:30 之前的逐笔 [(时刻分钟, 价格整数, 量, 类型)]：类型 8 是竞价过程中的虚拟价，最后一笔是 9:25 成交。"""
    st, out = 0, []
    while st < 20000:                                    # 逐笔从尾往头给，要翻到最早一页
        b = call(bytes.fromhex('0c013001000112001200b50f') + struct.pack('<IH6sHH', date, market, code.encode(), st, 2000))
        n = struct.unpack('<H', b[:2])[0] if len(b) > 6 else 0
        p, last, pg = 6, 0, []
        for _ in range(n):
            t = struct.unpack('<H', b[p:p + 2])[0]
            d, p = _vint(b, p + 2)
            v, p = _vint(b, p)
            k, p = _vint(b, p)
            _, p = _vint(b, p)
            last += d
            pg.append((t, last, v, k))
        out = [z for z in pg if z[0] < 570] + out
        st += n
        if n < 1000 or pg[0][0] < 555:
            break
    return out


def auction_vol(market, code, date):
    """9:25 那笔的成交量(手)；当天有逐笔但没有竞价成交是 0，整天没有逐笔是 None。"""
    r = auction(market, code, date)
    v = next((z[2] for z in reversed(r) if 555 <= z[0] <= 565 and z[2] > 0), None)
    if v is None and date >= 20190101:
        b = call(bytes.fromhex('0c013001000112001200b50f') + struct.pack('<IH6sHH', date, market, code.encode(), 0, 10))
        v = 0 if len(b) > 6 and struct.unpack('<H', b[:2])[0] else None
    return v


def sides(market, code, date):
    """每分钟外盘、内盘(手) [[外, 内] × 240]；竞价和中性成交不分方向，和通达信一样两边各记一半。没有逐笔就是 []。"""
    out, st = [[0, 0] for _ in range(240)], 0
    while st < 60000:
        b = call(bytes.fromhex('0c013001000112001200b50f') + struct.pack('<IH6sHH', date, market, code.encode(), st, 2000))
        n = struct.unpack('<H', b[:2])[0] if len(b) > 6 else 0
        p = 6
        for _ in range(n):
            t = struct.unpack('<H', b[p:p + 2])[0]
            _, p = _vint(b, p + 2)
            v, p = _vint(b, p)
            k, p = _vint(b, p)
            _, p = _vint(b, p)
            if k in (0, 1, 2) and t >= 565:
                m = out[max(0, t - 570) if t < 690 else max(120, min(239, t - 660))]
                if k < 2:
                    m[k] += v
                else:
                    m[0] += v / 2
                    m[1] += v / 2
        st += n
        if n < 1000:
            break
    return out if st else []


def auction_book(market, code, date):
    """竞价明细 [(时刻分钟, 秒, 价, 匹配量, 未匹配量)]，量是手，未匹配正数在买方、负数在卖方。2025-07-22 起有。"""
    q = struct.pack('<H6s5I', market, code.encode(), date, 3, 0, 0, 500)
    b = call(bytes.fromhex('0c0000000001') + struct.pack('<HHH', len(q) + 2, len(q) + 2, 0x56a) + q)
    n = struct.unpack('<H', b[:2])[0] if len(b) > 2 else 0
    r = [struct.unpack('<HfIiBB', b[2 + 16 * i:18 + 16 * i]) for i in range(min(n, (len(b) - 2) // 16))]
    return [(t, s, round(p, 4), m, u) for t, p, m, u, _, s in r]


def full_auction():
    return getattr(_local, 'addr', ('',))[0] not in NOAU


def _vol(i):
    e = i >> 24
    h, m, l = (i >> 16) & 0xff, (i >> 8) & 0xff, i & 0xff
    x = 2.0 ** (e * 2 - 0x7f)
    if h > 0x80:
        y = 2.0 ** (e * 2 - 0x86) * 128 + (h & 0x7f) * 2.0 ** (e * 2 - 0x85)
    else:
        y = 2.0 ** (e * 2 - 0x86) * h
    z = 2.0 ** (e * 2 - 0x8e) * m
    w = 2.0 ** (e * 2 - 0x96) * l
    if h & 0x80:
        z *= 2; w *= 2
    return x + y + z + w


def xdxr(market, code):
    b = call(bytes.fromhex('0c1f187600010b000b000f000100') + bytes([market]) + code.encode())
    if len(b) < 11:
        return []
    n = struct.unpack('<H', b[9:11])[0]
    p = 11
    out = []
    for _ in range(n):
        date, cat = struct.unpack('<IB', b[p + 8:p + 13])
        body = b[p + 13:p + 29]
        if cat == 1:
            fh, pgj, szg, pg = struct.unpack('<ffff', body)
            out.append(dict(date=date, cat=1, fenhong=round(fh, 4), peigujia=round(pgj, 4), songzhuan=round(szg, 4), peigu=round(pg, 4)))
        elif cat in (11, 12):
            out.append(dict(date=date, cat=cat, suogu=struct.unpack('<IIfI', body)[2]))
        elif cat in (13, 14):
            pass
        else:
            v = struct.unpack('<IIII', body)
            out.append(dict(date=date, cat=cat, liutong=round(_vol(v[2]), 2) if v[2] else 0, zong=round(_vol(v[3]), 2) if v[3] else 0))
        p += 29
    return out


# ---------- 扩展行情（期货加权合约） ----------
EXT = [('116.205.143.214', 7727)]
_XSET = bytes.fromhex('0101486500015200520054241f32c6e5d53dfb411f32c6e5d53dfb411f32c6e5d53dfb411f32c6e5d53dfb411f32c6e5d53dfb411f32c6e5d53dfb411f32c6e5d53dfb411f32c6e5d53dfb41cce16dffd5ba3fb8cbc57a054f7748ea')
_xbad = [0.0]


def xcall(pkt):
    """扩展行情服务器的一次请求；连不上就 60 秒内不再试，让调用方改用别的来源。"""
    if _xbad[0] > time.time():
        raise IOError('期货行情服务器暂时连不上')
    err = None
    for k in range(2):
        try:
            s = getattr(_local, 'xsock', None)
            if s is None:
                s = net.connect(EXT[k % len(EXT)], 4)
                s.settimeout(8)
                _raw(s, _XSET)
                _local.xsock = s
            return _raw(s, pkt)
        except Exception as e:
            err = e
            try:
                _local.xsock.close()
            except Exception:
                pass
            _local.xsock = None
    _xbad[0] = time.time() + 60
    raise IOError(str(err))


def xdays(market, code, start, count=700):
    """[(日期, 开, 高, 低, 收, 持仓, 量)]，start 从最新往回数。"""
    b = xcall(bytes.fromhex('0101086a010116001600ff23') + struct.pack('<B9sHHIH', market, code.encode(), 4, 1, start, count))
    n = struct.unpack('<H', b[18:20])[0]
    out = []
    for k in range(n):
        d, o, h, l, c, p, v, _ = struct.unpack('<I4fIIf', b[20 + k * 32:52 + k * 32])
        out.append((d, o, h, l, c, p, v))
    return out


def xminutes(market, code, date):
    """[(钟点分钟数, 价, 量)]，含夜盘。"""
    b = xcall(bytes.fromhex('01013000010110001000' + '0c24') + struct.pack('<IB9s', date, market, code.encode()))
    n = struct.unpack('<H', b[18:20])[0]
    out = []
    for k in range(n):
        t, p, _, v, _ = struct.unpack('<HffII', b[20 + k * 18:38 + k * 18])
        out.append((t, p, v))
    return out
