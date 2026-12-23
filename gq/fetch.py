"""没装通达信时的行情来源：第一次启动从公开行情服务器取证券列表、行业概念和日线，按通达信的文件格式存到自己的数据目录。
装了通达信就不用它。中途断了，下次打开接着取。"""
import io, json, os, struct, threading, time, zipfile
import concurrent.futures as cf
from . import data as D, net, tdx, upd

PAGES = 2                                                # 每只取最近 2 页，约 1600 根；更早的看到时再联网补
HQ = os.path.join('T0002', 'hq_cache')
st = dict(run=False, ok=False, p=0.0, t='正在准备', err='')
_l = threading.Lock()


def _w(rel, b):
    p = os.path.join(D.TDX, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + '.tmp', 'wb') as f:
        f.write(b)
    os.replace(p + '.tmp', p)


def _state(**k):
    p = os.path.join(D.TDX, 'fetch.json')
    try:
        with open(p, encoding='utf-8') as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    if k:
        s.update(k)
        _w('fetch.json', json.dumps(s).encode())
    return s


def _day(i):
    return os.path.join('vipdoc', i[:2], 'lday', i[:2] + ('999999' if i == 'sh000001' else i[2:]) + '.day')


def phase():
    """0 还没取完股票，1 股票取完能用了，2 全部取完。"""
    s = _state()
    if 'phase' not in s:                                 # 老版本安卓包自带的数据
        try:
            old = os.path.exists(os.path.join(D.TDX, _day('sh000001'))) and len(os.listdir(os.path.join(D.TDX, 'vipdoc', 'sh', 'lday'))) > 1000
        except OSError:
            old = False
        s = _state(phase=2 if old else 0)
    return s['phase']


# ---------- 配置文件 ----------
_sk = threading.local()


def _call(pkt):
    err, L = None, upd.servers()
    for k in range(4):
        try:
            if getattr(_sk, 's', None) is None:
                _sk.s = net.connect(L[(threading.get_ident() // 64 + k) % len(L)], 4)
                _sk.s.settimeout(5)
                for p in tdx._SETUP:
                    tdx._raw(_sk.s, p)
            return tdx._raw(_sk.s, pkt)
        except Exception as e:
            err = e
            if getattr(_sk, 's', None) is not None:
                _sk.s.close()
            _sk.s = None
    raise IOError('行情服务器没有响应：%s' % err)


def _part(name, off):
    q = struct.pack('<H2I100s', 0x6b9, off, 30000, name.encode())
    b = _call(bytes.fromhex('0c1234000000') + struct.pack('<HH', len(q), len(q)) + q)
    return b[4:4 + struct.unpack('<I', b[:4])[0]]


def file(ex, name, most=12 << 20):
    """整个取下来：一次并行取 8 段，取到不满的一段为止。"""
    out, k = [], 0
    while k * 30000 < most:
        for x in ex.map(lambda j: _part(name, j * 30000), range(k, k + 8)):
            out.append(x)
            if len(x) < 30000:
                return b''.join(out)
        k += 8
    raise IOError(name + ' 太大')


def _up(p):
    """列表阶段的进度：第一次才显示。"""
    if not st['ok']:
        st['p'] = p


def configs(ex):
    """行业、概念、股本。证券列表靠 tdxhy.cfg 补北交所代码，它取不到就算失败；别的缺了只是少些资料。"""
    b = file(ex, 'tdxhy.cfg')
    if len(b) < 10000:
        raise IOError('行业表没有取到')
    _w(os.path.join(HQ, 'tdxhy.cfg'), b)
    _up(.01)
    try:
        with zipfile.ZipFile(io.BytesIO(file(ex, 'zhb.zip'))) as z:
            for n in ('tdxzs.cfg', 'tdxzs3.cfg', 'tdxstat.cfg'):
                _w(os.path.join(HQ, n), z.read(n))
            _w('incon.dat', z.read('incon.dat'))
    except (OSError, KeyError, zipfile.BadZipFile) as e:
        print('板块表没有取到：', e)
    for q, n in ((.03, 'infoharbor_block.dat'), (.05, 'base.dbf')):
        _up(q)
        try:
            b = file(ex, n)
            if len(b) > 10000:
                _w(os.path.join(HQ, n), b)
        except OSError as e:
            print(n, '没有取到：', e)


# ---------- 证券列表 ----------
_PY = [(0xb0a1, 'A'), (0xb0c5, 'B'), (0xb2c1, 'C'), (0xb4ee, 'D'), (0xb6ea, 'E'), (0xb7a2, 'F'), (0xb8c1, 'G'), (0xb9fe, 'H'), (0xbbf7, 'J'), (0xbfa6, 'K'), (0xc0ac, 'L'), (0xc2e8, 'M'),
       (0xc4c3, 'N'), (0xc5b6, 'O'), (0xc5be, 'P'), (0xc6da, 'Q'), (0xc8bb, 'R'), (0xc8f6, 'S'), (0xcbfa, 'T'), (0xcdda, 'W'), (0xcef4, 'X'), (0xd1b9, 'Y'), (0xd4d1, 'Z')]


def initials(name):
    """拼音首字母：常用字在 GBK 里按拼音排，查区间就行；生僻字跳过。"""
    r = ''
    for c in name.replace('银行', 'YH').replace('重庆', 'CQ'):         # 常见的多音字
        if ord(c) < 128:
            r += c.upper() if c.isalnum() else ''
            continue
        b = c.encode('gbk', 'ignore')
        v = b[0] << 8 | b[1] if len(b) == 2 else 0
        if 0xb0a1 <= v <= 0xd7f9:
            r += [k for a, k in _PY if a <= v][-1]
    return r


def tnf(rows):
    """[(代码, 名称)] → 通达信 .tnf 的记录格式，读的那一头不用分两种写。"""
    o = bytearray(50)
    for code, name in rows:
        r = bytearray(360)
        r[:6] = code.encode()
        n = name.encode('gbk', 'ignore')[:18]
        n = n.decode('gbk', 'ignore').encode('gbk')      # 别把一个字切成半个
        r[31:31 + len(n)] = n
        p = initials(name)[:15].encode()
        r[329:329 + len(p)] = p
        o += r
    return bytes(o)


def kind(i):
    """要不要取：A 股、ETF、可转债、常用指数；其他是空。"""
    c = i[2:]
    if i in dict(D.INDEXES):
        return 'I'
    if i[:2] == 'sh':
        return 'A' if c[:3] in ('600', '601', '603', '605', '688', '689') else 'E' if c[:2] in ('51', '52', '56', '58') else 'C' if c[:2] == '11' else ''
    if i[:2] == 'sz':
        return 'A' if c[:3] in ('000', '001', '002', '003', '300', '301', '302') else 'E' if c[:3] == '159' else 'C' if c[:3] in ('123', '127', '128') else ''
    return 'A' if c[:1] in '489' else ''


def _list(m):
    out, k = {}, 0
    while k < 60000:
        b = _call(bytes.fromhex('0c0118640101060006005004') + struct.pack('<HH', m, k))
        n = struct.unpack('<H', b[:2])[0]
        for x in range(2, 2 + n * 29, 29):
            out[b[x:x + 6].decode('ascii', 'ignore')] = b[x + 8:x + 16].split(b'\0')[0].decode('gbk', 'ignore').strip()
        k += n
        if n < 1000:
            break
    return out


def _names(ids):
    """全称：证券列表里的名称最多 4 个汉字，ETF 会重名；北交所也只能从这里取。"""
    r = {}
    for k in range(0, len(ids), 60):
        _up(.12 + .08 * k / len(ids))
        try:
            for l in D.http('https://qt.gtimg.cn/q=' + ','.join(ids[k:k + 60])).decode('gbk', 'ignore').split(';'):
                a, _, v = l.strip().partition('=')
                v = v.strip('"').split('~')
                if len(v) > 2 and v[1]:
                    r[a[2:]] = v[1].strip()
        except D.DataError as e:
            print('名称没有取全：', e)
            break
    return r


def lists(ex):
    """{id: 类别}，并写好三个市场的名称表。"""
    _up(.1)
    sh, sz = ex.map(_list, (1, 0))
    if len(sh) < 1000 or len(sz) < 1000:
        raise IOError('证券列表没有取全')
    with open(os.path.join(D.TDX, HQ, 'tdxhy.cfg'), 'rb') as f:
        bj = {c[1]: '' for c in (l.split('|') for l in f.read().decode('gbk', 'ignore').splitlines()) if len(c) > 1 and c[0] == '2'}
    n = {'sh' + c: v for c, v in sh.items()}
    n.update(('sz' + c, v) for c, v in sz.items())
    n.update(('bj' + c, v) for c, v in bj.items())
    n = {i: v for i, v in n.items() if kind(i)}
    n.update(_names([i for i in n if kind(i) in 'EC' or i[:2] == 'bj']))
    for m in ('sh', 'sz', 'bj'):
        _w(os.path.join(HQ, m + 's.tnf'), tnf([(i[2:], v) for i, v in n.items() if i[:2] == m and v]))
    out = {i: kind(i) for i, v in n.items() if v}
    out.update((i, 'I') for i, _ in D.INDEXES)
    try:                                                 # 行业指数
        with open(os.path.join(D.TDX, HQ, 'tdxzs3.cfg'), 'rb') as f:
            out.update(('sh' + c[1], 'Z') for c in (l.split('|') for l in f.read().decode('gbk', 'ignore').splitlines()) if len(c) > 1 and c[1].startswith('881'))
    except OSError:
        pass
    return out


# ---------- 日线 ----------
def day(i, k, last):
    """一只的日线文件内容；没有数据是空。"""
    L = []
    for p in range(PAGES):
        r = upd.bars(upd.MK[i[:2]], '999999' if i == 'sh000001' else i[2:], 800, k in 'IZ', p * 800)
        L = r + L
        if len(r) < 800:
            break
    return b''.join(upd.pack(i, k, x) for x in L if x[0] <= last and x[4] > 0 and x[6] > 0)


def _days(ex, ids, last, a, b):
    """已经有的跳过；进度从 a 走到 b。返回失败的个数。"""
    n, bad = [0], [0]

    def go(z):
        try:
            if not os.path.exists(os.path.join(D.TDX, _day(z[0]))):
                d = day(z[0], z[1], last)
                if d:
                    _w(_day(z[0]), d)
        except (OSError, struct.error, IndexError):
            bad[0] += 1
        n[0] += 1
        st['p'] = a + (b - a) * n[0] / len(ids)
    list(ex.map(go, ids))
    return bad[0]


def _clear():
    from . import tdxind
    for c in (D._mem, D._ser, tdxind._c):
        c.clear()
    D._cal = D._uni = D._ind = None


def _run():
    try:
        with cf.ThreadPoolExecutor(16) as ex:
            s = _state()
            now = upd._today()
            last = max(x[0] for x in upd.bars(1, '999999', 5, True) if x[0] <= now)
            if s.get('last') != last and s.get('phase') == 0:       # 隔天才接着取：旧的重取，免得有的新有的旧
                for m in ('sh', 'sz', 'bj'):
                    p = os.path.join(D.TDX, 'vipdoc', m, 'lday')
                    for f in os.listdir(p) if os.path.isdir(p) else []:
                        os.remove(os.path.join(p, f))
                _state(last=last)
            last = _state().get('last') or last
            if s.get('phase') == 0:
                st['t'] = '正在取证券列表'
                configs(ex)
            ids = lists(ex)
            if s.get('phase') == 0:
                st['t'] = '正在下载日线'
                one = [(i, k) for i, k in ids.items() if k in 'AIZ' and i != 'sh000001']
                bad = _days(ex, one, last, .2, 1)
                if bad > len(one) // 20:
                    raise IOError('有 %d 只股票没有取到，请换个网络再试' % bad)
                _days(ex, [('sh000001', 'I')], last, 1, 1)
                _clear()
                _state(phase=1, listed=time.time())
            st['ok'] = True
            if _days(ex, [(i, k) for i, k in ids.items() if k in 'EC'], last, 0, 1) < 50:
                _state(phase=2)
            _clear()
    except Exception as e:
        print('取行情没有成功：', repr(e))
        st['err'] = str(e) or repr(e)
    finally:
        st['run'] = False
    if st['ok']:
        after()


def after():
    """能用以后在后台做：补最新日线，算好短线训练的候选表（要扫全市场，先算好免得用时等）。"""
    from . import spots
    upd.go('start')
    while upd._st['run']:
        time.sleep(1)
    try:
        spots.table()
    except Exception as e:
        print('候选表没有算好：', repr(e))


def relist():
    """每周补一次新上市的品种。"""
    if time.time() - _state().get('listed', 0) < 7 * 86400:
        return
    with cf.ThreadPoolExecutor(8) as ex:
        configs(ex)
        _days(ex, list(lists(ex).items()), upd.ends(), 0, 1)
    _state(listed=time.time())
    _clear()


def start():
    """程序启动时调用。装了通达信就什么也不做。"""
    if not upd.ON:
        st['ok'] = True
        return
    with _l:
        if st['run']:
            return
        n = phase()
        st.update(ok=n > 0, err='', p=0.0, run=n < 2)
        threading.Thread(target=_run if n < 2 else after, daemon=True).start()


def status(act=None):
    if act == 'retry' and not st['run'] and not st['ok']:
        start()
    return dict(st)
