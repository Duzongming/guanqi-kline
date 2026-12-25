"""每天的集合竞价：9:25 以后把全部 A 股的一次取下来，存成一个文件（data/cache/auc_日期.bin）；到点自动取，收盘后自动补日线。
9:25 到 9:30 之间取，分两步：先用批量报价把全部股票的价和量存下来（十来秒），再逐只补撮合明细。报价里有了量就是竞价成交量，是准的；报价还没给量，先用撮合明细的。错过了再取，只有撮合明细和开盘价：高开低开多的、成交额大的逐只补准，其余的量是最后一次撮合的估算。"""
import concurrent.futures as cf
import datetime as dt
import json, os, struct, threading, time, zlib
from . import data as D, lhb, seat, tdx, upd

ON = True                                                # 手机的定时任务自己来调，见 android 的 app.py
KEEP = 10 if os.environ.get('GQ_APP') else 20            # 留几天；更早的用到时再单只取
MK = {'sz': 0, 'sh': 1, 'bj': 2}
OPEN, SOON, BELL, CLOSE, FIX = 9 * 3600 + 25 * 60 + 15, 9 * 3600 + 26 * 60, 9 * 3600 + 30 * 60, 15 * 3600 + 120, 15 * 3600 + 36 * 60
st = dict(run=False, p=0.0, err='', date=0, want=0, t=0.0)
_l, _ix, _have, _off, _seen = threading.Lock(), {}, [None], set(), [0]


def bj():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))


def _num(n):
    return int(n.strftime('%Y%m%d'))


def _sec(n):
    return n.hour * 3600 + n.minute * 60 + n.second


# ---------- 存取 ----------
def _path(d):
    return os.path.join(D.CACHE, 'auc_%d.bin' % d)


def dates():
    """存了哪几天，新的在前。"""
    if _have[0] is None:
        try:
            _have[0] = sorted((int(f[4:12]) for f in os.listdir(D.CACHE) if f.startswith('auc_') and f.endswith('.bin') and f[4:12].isdigit()), reverse=True)
        except OSError:
            return []
    return _have[0]


def write(d, R, live, part=False):
    """R: {品种: ([价, 量(股), 未匹配(股), 昨收, 昨天的量(股), 量准不准], 明细)}"""
    b, ix = [], {}
    n = 0
    for i, (s, a) in R.items():
        z = zlib.compress(json.dumps(a, separators=(',', ':')).encode(), 6)
        ix[i] = [n, len(z)] + s
        b.append(z)
        n += len(z)
    h = zlib.compress(json.dumps(dict(live=live, part=part, t=time.time(), ix=ix), separators=(',', ':')).encode(), 6)
    p = _path(d)
    with open(p + '.tmp', 'wb') as f:
        f.write(b'AUC1' + struct.pack('<I', len(h)) + h + b''.join(b))
    os.replace(p + '.tmp', p)
    _have[0] = None
    _ix.clear()
    for x in dates()[KEEP:]:
        try:
            os.remove(_path(x))
        except OSError:
            pass
    _have[0] = None


def index(d):
    """{live, t, ix: {品种: [位置, 长度, 价, 量, 未匹配, 昨收, 昨量, 准不准]}, base}；没有就 None。"""
    if d not in dates():
        return None
    if d not in _ix:
        try:
            with open(_path(d), 'rb') as f:
                k = f.read(8)
                n = struct.unpack('<I', k[4:])[0]
                v = json.loads(zlib.decompress(f.read(n)))
        except (OSError, ValueError, struct.error, zlib.error):
            return None
        v['base'] = 8 + n
        while len(_ix) > 1:
            _ix.pop(next(iter(_ix)), None)
        _ix[d] = v
    return _ix[d]


def part(d):
    """这天只存了价和量，逐笔明细还没补上。"""
    return bool((index(d) or {}).get('part'))


def get(i, d):
    """→ (明细, 量准不准)；没存过这只是 None。"""
    v = index(d)
    r = v and v['ix'].get(i)
    if not r:
        return None
    try:
        with open(_path(d), 'rb') as f:
            f.seek(v['base'] + r[0])
            return json.loads(zlib.decompress(f.read(r[1]))), bool(r[7])
    except (OSError, ValueError, zlib.error):
        return None


# ---------- 取一天的 ----------
def _quotes(L, d, bell):
    """批量报价 → {品种: (昨收, 开盘, 9:25 的价和量；开盘以后取的后两项是 None)}，只要 d 那天的。"""
    out = {}

    def one(b):
        try:
            q = upd._qt(b)
        except D.DataError:
            return
        ok = bell and _sec(bj()) < BELL - 3              # 回来的时候还没开盘，量才是竞价的量
        for i, v in q.items():
            try:
                if len(v) < 40 or v[30][:8] != str(d):
                    continue
                c, vol, amt = float(v[3]), *[float(z) for z in v[35].split('/')[1:3]]
                if vol and amt / vol > c * 10:           # 多数按手给，科创板等按股给
                    vol *= 100
                ok1 = ok and vol > 0                     # 9:25 刚过有时报价里量还是 0：不能当成准的，改用撮合明细
                out[i] = (float(v[4]), float(v[5]), c if ok1 else None, int(vol) if ok1 else None)
            except (ValueError, IndexError):
                pass
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [L[k:k + 200] for k in range(0, len(L), 200)]))
    return out


def _book(i, d, q):
    """一只的撮合明细。当天的按日期要不到时，用「最近一天」的再和报价对一下，免得拿成前一天的。"""
    r = D.book(i, d)
    if not r and q and d == _num(bj()):
        r = D.book(i, 0)
        if r and abs(r[-1][2] - (q[2] or q[1])) > max(.02, r[-1][2] * .02):
            r = []
    return r


def _pv(i, r=None):
    """日线最后一根的成交量（股）。"""
    r = r or upd._row(i)
    return struct.unpack('<I', r[24:28])[0] * (100 if r[30:32] == b'\x64\xc3' else 1) if r else 0


def grab(d):
    """取 d 这天全部 A 股的竞价，返回取到几只；0 是那天没有竞价（休市），-1 是有报价但明细还没给全。"""
    n = bj()
    live = d == _num(n) and OPEN <= _sec(n) < BELL
    L = [i for i, m in D.universe().items() if m['kind'] == 'A']
    Q = _quotes(L, d, live)
    if d == _num(n) and len(Q) < len(L) // 3:            # 报价还停在前一天：今天休市或者还没开始
        return 0
    if live and sum(1 for q in Q.values() if q[2] is None) > len(Q) // 2:
        if _sec(n) < SOON or d in dates():
            return -1                                    # 报价里多数还没有竞价量：9:25 的结果还没出来，过一会再取
        live = False                                     # 等了一会还没有：先用撮合明细的，标成估算，报价有了量再换
    ix = (index(d) or {}).get('ix', {})
    keep = {i: r for i, r in ix.items() if r[7] and r[3]}    # 9:25 就存准了的，后来重取也用它的价和量
    if live and not ix:
        first = {i: ([q[2], q[3], 0, q[0], _pv(i), 1], [[10, q[2], q[3]]]) for i, q in Q.items() if q[2] and q[3]}
        if first:
            write(d, first, True, True)
            st.update(date=d)
            keep = {}
    R, bad, done = {}, [0], [0]

    def one(i):
        try:
            if bad[0] > 200:
                return
            q, r = Q.get(i), upd._row(i)
            row = struct.unpack('<IIIIIfI', r[:28]) if r else None
            pre = None
            if row and row[0] >= d:                      # 过去的日子：从日线里找那天和前一天
                b = D.local_day(i)
                k = next((x for x in range(len(b) - 1, 0, -1) if b[x].date == d), 0)
                if not k:
                    return
                pre, o, pv = b[k - 1].c, b[k].o, b[k - 1].v
            else:
                o, pv = 0, _pv(i, r)
            if not q and not pre:
                return
            ref = q[0] if q else pre
            bk = _book(i, d, q)
            if q and q[2] is not None:
                p, v, ex = q[2], q[3], 1
            elif i in keep:
                p, v, ex = keep[i][2], keep[i][3], 1
            else:
                p, v, ex = (q[1] if q else o) or (bk[-1][2] if bk else 0), bk[-1][3] * 100 if bk else 0, 0
            if not bk and not v:
                return
            R[i] = [p, v, bk[-1][4] * 100 if bk else 0, ref, pv, ex], bk
        except (OSError, struct.error):
            bad[0] += 1
        finally:
            done[0] += 1
            st['p'] = done[0] / len(L) * .9
    with cf.ThreadPoolExecutor(4 if D.EASE else 8) as ex:  # 行情服务器一共 12 个位子，留几个给正在用的页面
        list(ex.map(one, L))
    if bad[0] > 200:
        raise IOError('有很多只没取到，请检查网络')
    if len(R) < len(L) // 3:
        return -1 if Q else 0
    if not live and not OPEN <= _sec(bj()) < BELL or d != _num(n):   # 开盘前逐只的还没有，不去问
        A = [i for i, (s, _) in R.items() if s[3] and abs(s[0] / s[3] - 1) >= .0195]      # 抢筹从高开 2% 算起
        A += sorted(R, key=lambda i: -R[i][0][0] * R[i][0][1])[:100]

        def fix(i):
            try:
                v = D.auc_final(i, d)
                if v:
                    R[i][0][0], R[i][0][1], R[i][0][5] = v[0], v[1], 1
            except (OSError, struct.error):
                pass
        with cf.ThreadPoolExecutor(4 if D.EASE else 8) as ex:
            list(ex.map(fix, list(dict.fromkeys(A))[:900]))
    write(d, {i: (s, D.auc_join(b, (s[0], s[1]) if s[1] else None)) for i, (s, b) in R.items()}, live)
    for k in [k for k in list(D._mem) if isinstance(k[1], str) and k[1].startswith('aw_')]:
        D._mem.pop(k, None)
    return len(R)


# ---------- 到点自动取 ----------
_redo = {}


def bad(d):
    """存下来的这天量几乎全是 0（报价还没给竞价量就存了），要重取。"""
    v = index(d)
    if not v or not v['ix']:
        return False
    ix = v['ix'].values()
    return sum(1 for r in ix if not r[3]) > len(ix) // 2


def rough(d):
    """存下来的几乎全是估算的量，没有准的。"""
    v = index(d)
    return bool(v and v['ix']) and sum(1 for r in v['ix'].values() if r[7]) <= len(v['ix']) // 100


def _has(d, n):
    """这天存好了；存坏了的开盘以后重取，每天最多 3 次。全是估算的，开盘前等报价有了量就换，收盘后再补一遍准的。"""
    if d not in dates():
        return False
    if part(d) and _redo.get('p%d' % d, 0) < 4:          # 明细没补完就断了
        return False
    s = _sec(n)
    if rough(d) and (OPEN <= s < BELL if d == _num(n) and s < CLOSE else _redo.get(-d, 0) < 3):
        return False
    return not ((d != _num(n) or _sec(n) >= BELL) and _redo.get(d, 0) < 3 and bad(d))


def want(n=None):
    """现在该取哪天的竞价；不用取是 0。9:25 前和周末看上一个交易日。"""
    n = n or bj()
    d = _num(n)
    if n.weekday() < 5 and _sec(n) >= OPEN and d not in _off:
        return 0 if _has(d, n) else d
    e = upd.ends()
    return e if e and e < d and not _has(e, n) and e not in _off else 0


def _run(d):
    try:
        k = grab(d)
        n = bj()
        if k > 0:
            st.update(date=d, err='')
        elif k == 0 and (d != _num(n) or _sec(n) > BELL + 120):      # 开盘两分钟了还没有，今天休市
            _off.add(d)
    except Exception as e:
        st['err'] = str(e) or repr(e)
    finally:
        if d in dates() and bad(d):
            _redo[d] = _redo.get(d, 0) + 1
        if part(d):
            _redo['p%d' % d] = _redo.get('p%d' % d, 0) + 1
        if d in dates() and rough(d) and (d != _num(bj()) or _sec(bj()) >= CLOSE):
            _redo[-d] = _redo.get(-d, 0) + 1
        st.update(run=False, t=time.time())


def go(d=None):
    """在后台取；正在取就不重复。"""
    d = d or want()
    with _l:
        if st['run'] or not d:
            return
        st.update(run=True, p=0.0, err='', want=d)
    threading.Thread(target=_run, args=(d,), daemon=True).start()


_day, _chk = [0.0], [0]


def tick(n=None):
    """看一眼有没有到点要做的事，有就在后台做。"""
    from . import fetch
    if not fetch.st['ok'] or fetch.st['run'] or not upd.ends():
        return
    n = n or bj()
    s, wd = _sec(n), n.weekday() < 5
    if want(n) and time.time() - st['t'] > (20 if OPEN <= s < BELL else 180 if not st['err'] else 600):
        go(want(n))
    if upd._st['run']:
        return
    from . import tide
    if tide.meta('ver') and tide.ready():                # 日线一补上就接着算涨停档案，不等打开页面
        warm()
    from . import tdxsync
    if tdxsync.need():                                   # 补完的日线写回本机通达信（打开了这个选项才写）
        tdxsync.run()
    late = wd and CLOSE <= s < CLOSE + 1800              # 刚收盘这阵子服务器可能还没给，要多看几次；别的时候查过一次没有新的就不再查
    if _day[0] and not upd._st['err'] and not late:
        _chk[0] = _seen[0]
    if upd.ends() < upd._today() != _chk[0] and time.time() - _day[0] > (120 if late else 900):
        _day[0], _seen[0] = time.time(), upd._today()
        upd.go('start')
    elif upd.early() and (s >= FIX or upd.early() != _num(n)):  # 创业板、科创板 15:30 才停止交易，三点出头取的那根再对一遍
        if time.time() - _day[0] > 300:
            _day[0] = time.time()
            upd.go('fix')


_warm = [None]


def warm():
    """有了新的一天，先把「最强风口」算一遍，打开时不用等。手机上只算盯盘表，一天一次，算过的存着。"""
    from . import hope, tide, wind
    k = tide.meta('last'), (dates() or [0])[0], hope.lhb_ok(tide.meta('last'))    # 龙虎榜晚上才出，出来了再算一遍
    if tide.st['run'] or k == _warm[0] or tide.meta('ver') != tide.VER:
        return
    _warm[0] = k

    def run():
        try:
            if D.SMALL:
                time.sleep(5)                            # 刚进界面，先让页面画完
                wind.start(len(tide.market()[0]) - 1, False)
                return
            wind.page()
            hope.many([r['i'] for r in tide.day(k[0])['L'] if r['n']], k[0])
        except Exception as e:
            print('提前算没有成功：', e)
    threading.Thread(target=run, daemon=True).start()


def loop():
    while True:
        try:
            tick()
            lhb.tick()                                   # 晚上六点半以后补当天的龙虎榜
            seat.tick()                                  # 每月一次：席位统计补上个月
        except Exception as e:
            print('自动下载：', e)
        time.sleep(10)


def start():
    if ON and not os.environ.get('GQ_NOAUTO'):
        threading.Thread(target=loop, daemon=True).start()


def once(limit=480):
    """手机的定时任务用：把到点的事做完再返回。"""
    from . import tide
    end, bad = time.time() + limit, 0
    _day[0] = st['t'] = 0
    while time.time() < end:
        tick()
        time.sleep(1)
        if not st['run'] and not upd._st['run']:
            n = bj()
            if want(n) and OPEN <= _sec(n) < BELL + 180:
                time.sleep(5)
                continue
            late = n.weekday() < 5 and CLOSE <= _sec(n) < CLOSE + 1800 and upd.ends() < upd._today()      # 刚收盘，服务器可能还没给
            if (late or st['err'] or upd._st['err']) and bad < 4:            # 没取成的过一会再试，不等下一次闹钟
                bad += 1
                time.sleep(40)
                _day[0] = st['t'] = 0
                continue
            break
    if tide.meta('ver'):                                 # 涨停档案接上新的一天
        tide.ready()
        while tide.st['run'] and time.time() < end:
            time.sleep(.5)
    if lhb.due():
        lhb._try()
