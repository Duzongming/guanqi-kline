"""通达信行情协议：历史分时、除权与股本变动。只用标准库。"""
import queue, random, socket, struct, threading, time, zlib
from . import net
# 各家宽带都有，还有走 80 端口的：手机换了网络，总有几台能通。2026-12-23 逐台测过，都有完整的日线、分时和竞价。
SERVERS = [(a, 7709) for a in (
    '45.116.35.251 139.9.90.169 109.244.73.85 139.9.43.104 139.9.43.31 139.9.50.246 109.244.73.82 117.149.2.70 103.251.85.200 103.251.85.201 103.221.142.65 '
    '114.141.177.44 120.199.2.122 182.118.8.4 183.201.231.84 27.151.2.37 103.221.142.72 103.221.142.67 123.125.108.103 103.221.142.66 103.221.142.70 117.34.114.15 '
    '60.12.136.250 120.199.2.123 117.149.2.68 111.15.15.43 103.221.142.68 103.221.142.71 117.34.114.16 180.153.18.170 42.177.92.37 115.238.56.198 115.238.90.165 '
    '117.34.114.13 117.34.114.14 117.34.114.17 117.34.114.20 202.108.254.67 221.0.195.48 210.21.65.136 117.34.114.18 60.191.117.167 218.75.126.9 183.131.224.21 '
    '121.33.228.164 183.131.224.27 219.146.254.27').split()]
P80 = [(a, 80) for a in ('202.108.253.139', '180.153.18.172', '202.108.253.158')]
_SETUP = [bytes.fromhex(x) for x in ('0c0218930001030003000d0001', '0c0218940001030003000d0002',
          '0c031899000120002000db0fd5d0c9ccd6a4a8af0000008fc22540130000d500c9ccbdf0d7ea00000002')]
_PROBE = bytes.fromhex('0c01086401011c001c002d050100') + b'000001' + bytes.fromhex('09000100000002000000000000000000')+ b'\0\0'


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


# ---------- 连接 ----------
# 连接用完放回来给下一次用。每次都新开，短时间开得太多，服务器会直接断开。
WAIT = 10                                                # 一次请求最多等这么多秒，不能让训练台一直卡着
_pl, _race_l, _slots = threading.Lock(), threading.Lock(), threading.BoundedSemaphore(12)
_idle = {}                                               # 握手次数 → [(连接, 服务器, 放回来的时间)]
_good, _down, _n = [], [0.0], [0]


def _open(a, hs, wait=4):
    s = net.connect(a, wait)
    try:
        s.settimeout(5)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        for p in _SETUP[:hs]:
            _raw(s, p)
        return s
    except BaseException:
        s.close()
        raise


def ping(a, wait=3):
    """连上并真的取两根日线，返回用了几秒；不通就抛错。"""
    t = time.time()
    s = _open(a, 1, wait)
    try:
        s.settimeout(wait)
        if len(_raw(s, _PROBE)) < 20:
            raise IOError('没有给数据')
    finally:
        s.close()
    return time.time() - t


def _race():
    """一次试 12 台，够 4 台能用就停，按快慢排。全都不通，20 秒内不再试。"""
    if _down[0] > time.time() - 20:
        raise Down('连不上行情服务器，请检查网络')
    L = SERVERS[:]
    random.shuffle(L)
    L[8:8] = P80[:2]                                     # 7709 端口被挡的网络，第一批里就有别的端口
    L += P80[2:]
    ok = []
    for k in range(0, len(L), 12):
        q, B = queue.Queue(), L[k:k + 12]

        def go(a):
            try:
                q.put((ping(a), a))
            except Exception:
                q.put(None)
        for a in B:
            threading.Thread(target=go, args=(a,), daemon=True).start()
        end = time.time() + 4
        for _ in B:
            try:
                r = q.get(timeout=max(.01, end - time.time()))
            except queue.Empty:
                break
            if r:
                ok.append(r)
                if len(ok) >= 4:
                    break
        if ok:
            break
    if not ok:
        _down[0] = time.time()
        raise Down('连不上行情服务器，请检查网络')
    return [a for _, a in sorted(ok)]


def servers():
    with _race_l:
        if not _good:
            _good[:] = _race()
        return _good[:]


def reset():
    """网络换过了：下次重新挑服务器。"""
    _down[0] = 0.0
    with _pl:
        _good.clear()


def _drop(a):
    """这台不行了：不再用它，它的空闲连接也扔掉。"""
    with _pl:
        if a in _good:
            _good.remove(a)
        for L in _idle.values():
            for z in [z for z in L if z[1] == a]:
                L.remove(z)
                z[0].close()


def call(pkt, hs=3):
    """hs 是握手次数：日线要只握一次手，服务器才按旧格式给。"""
    end, err = time.time() + WAIT, None
    if not _slots.acquire(timeout=WAIT):
        raise IOError('行情服务器太忙')
    try:
        for k in range(4):
            if k and time.time() > end:
                break
            s = a = None
            with _pl:
                L = _idle.setdefault(hs, [])
                while L and not s:
                    s, a, t = L.pop()
                    if time.time() - t > 20:             # 放久了，对方多半已经断开
                        s.close()
                        s = None
            old = s is not None
            try:
                if not s:
                    G = servers()
                    _n[0] += 1
                    a = G[_n[0] % min(len(G), 3)]
                    s = _open(a, hs)
                r = _raw(s, pkt)
                with _pl:
                    if len(_idle[hs]) < 8:
                        _idle[hs].append((s, a, time.time()))
                        s = None
                if s:
                    s.close()
                return r
            except Down:
                raise
            except Exception as e:
                err = e
                if s:
                    s.close()
                if not old:                              # 旧连接断了很正常，换新的再试；新连接也不行才算这台有问题
                    _drop(a)
    finally:
        _slots.release()
    raise IOError('行情服务器没有响应：%s' % err)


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
    return _mins(call(bytes.fromhex('0c01300001010d000d00b40f') + struct.pack('<IB6s', date, market, code.encode())))


def _mins(b):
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


def minutes_now(market, code):
    """最近一个交易日的分时，格式同 minutes。"""
    b = call(bytes.fromhex('0c1b080001010e000e001d05') + struct.pack('<H6sI', market, code.encode(), 0))
    n, p, L = struct.unpack('<H', b[:2])[0] if len(b) > 11 else 0, 11, []
    while p < len(b):                                    # 前面是一段报价，个数不固定；最后 n 组才是分时
        try:
            v, p = _vint(b, p)
        except IndexError:
            break
        L.append(v)
    if not n or len(L) < n * 3:
        return []
    L, last, out = L[-n * 3:], 0, []
    for k in range(0, n * 3, 3):
        last += L[k]
        out.append((last, L[k + 2]))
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


def auction_now(market, code):
    """和 auction 一样，取最近一个交易日的：当天的逐笔在这条命令里，按日期的那条要到晚上才有。"""
    st, out = 0, []
    while st < 20000:
        b = call(bytes.fromhex('0c17080101010e000e00c50f') + struct.pack('<H6sHH', market, code.encode(), st, 1800))
        n = struct.unpack('<H', b[:2])[0] if len(b) > 2 else 0
        p, last, pg = 2, 0, []
        for _ in range(n):
            t = struct.unpack('<H', b[p:p + 2])[0]
            d, p = _vint(b, p + 2)
            v, p = _vint(b, p)
            _, p = _vint(b, p)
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


def trades(market, code, date):
    """9:30 到 15:00 的逐笔 [(第几分钟 0～239, 价格整数, 手, 0 主动买 1 主动卖 2 说不清)]，从早到晚。没有就是 []。"""
    out, st = [], 0
    while st < 60000:
        b = call(bytes.fromhex('0c013001000112001200b50f') + struct.pack('<IH6sHH', date, market, code.encode(), st, 2000))
        n, p, last, pg = struct.unpack('<H', b[:2])[0] if len(b) > 6 else 0, 6, 0, []
        for _ in range(n):
            t = struct.unpack('<H', b[p:p + 2])[0]
            x, p = _vint(b, p + 2)
            v, p = _vint(b, p)
            k, p = _vint(b, p)
            _, p = _vint(b, p)
            last += x
            if k in (0, 1, 2) and 570 <= t <= 900 and v > 0:
                pg.append((min(119, t - 570) if t < 780 else min(239, t - 660), last, v, k))
        out = pg + out
        st += n
        if n < 1000:
            break
    return out


def auction_book(market, code, date):
    """竞价明细 [(时刻分钟, 秒, 价, 匹配量, 未匹配量)]，量是手，未匹配正数在买方、负数在卖方。2025-07-22 起有。"""
    q = struct.pack('<H6s5I', market, code.encode(), date, 3, 0, 0, 500)
    b = call(bytes.fromhex('0c0000000001') + struct.pack('<HHH', len(q) + 2, len(q) + 2, 0x56a) + q)
    n = struct.unpack('<H', b[:2])[0] if len(b) > 2 else 0
    r = [struct.unpack('<HfIiBB', b[2 + 16 * i:18 + 16 * i]) for i in range(min(n, (len(b) - 2) // 16))]
    return [(t, s, round(p, 4), m, u) for t, p, m, u, _, s in r]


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
_local = threading.local()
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
