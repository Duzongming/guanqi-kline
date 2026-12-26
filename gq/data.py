"""行情数据：本机通达信日线（只读）+ 腾讯/新浪历史 + 通达信分时。全部缓存到 data/cache。"""
import os, re, struct, json, gzip, time, zlib, threading, urllib.request, urllib.error, datetime as dt
import concurrent.futures as cf
from collections import namedtuple
from . import net, tdx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.environ.get('GQ_HOME') or ROOT                # 数据放哪：打包成安装版后程序目录不能写，另外指定
CACHE = os.path.join(HOME, 'data', 'cache')
os.makedirs(CACHE, exist_ok=True)


OWN = os.path.join(HOME, 'data', 'tdx')                  # 没装通达信时，自己取的行情放这里


def _find():
    """在 Windows 常见位置找下载过日线的通达信。"""
    if os.name != 'nt':
        return None
    for d in 'CDEFG':
        for b in (d + ':\\', d + ':\\Program Files', d + ':\\Program Files (x86)'):
            for n in ('new_tdx64', 'new_tdx', 'tdx', 'TdxW', '通达信', 'zd_zsone'):
                p = os.path.join(b, n, 'vipdoc', 'sh', 'lday')
                try:
                    if len(os.listdir(p)) > 1000:
                        return os.path.join(b, n)
                except OSError:
                    pass
    return None


def _tdx_root():
    p = os.path.join(HOME, 'data', '通达信目录.txt')
    if os.path.exists(p):
        s = open(p, encoding='utf-8-sig').read().strip()
        if s:
            return s
    if os.path.exists(os.path.join(OWN, 'fetch.json')):   # 已经用自己取的，就不中途换
        return OWN
    return os.environ.get('GQ_NOFIND') and OWN or _find() or OWN


TDX = _tdx_root()
OVER = not os.environ.get('GQ_APP') and TDX != OWN         # 用的是本机通达信：它的文件只读，它还没下载的日子另存一份
_op = net.opener   # 国内行情直连，不走代理
_pool = cf.ThreadPoolExecutor(12)
Bar = namedtuple('Bar', 'date o h l c v amt')
SMALL = bool(os.environ.get('GQ_APP'))                   # 手机内存小，少留几只在内存里，免得被系统强行关掉
EASE = False                                             # 手机上进了界面以后是真：后台扫全市场时让一让，别把界面拖卡
KINDS = {'A': 'A股', 'I': '指数', 'E': 'ETF', 'C': '可转债', 'F': '期货', 'H': '港股', 'U': '美股'}


class DataError(Exception):
    pass


_gate, _glock = {}, threading.Lock()
GAP = {'web.ifzq.gtimg.cn': 0.25, 'q.stock.sohu.com': 0.2, 'stock2.finance.sina.com.cn': 0.05}


def http(url, ref='https://gu.qq.com/', timeout=8, tries=2, ua=True):
    """限速访问；对方提示过于频繁就停用该站 10 分钟，不硬闯。ua=False 是用 Python 自己的标识。"""
    host = url.split('/')[2]
    err = None
    for k in range(tries):
        with _glock:
            g = _gate.setdefault(host, [0.0, 0.0])
            now = time.time()
            if g[1] > now:
                raise DataError('%s 暂时限制访问，约 %d 分钟后再试' % (host, (g[1] - now) // 60 + 1))
            at = max(now, g[0])
            g[0] = at + GAP.get(host, 0.1)
        if at > now:
            time.sleep(at - now)
        try:
            r = urllib.request.Request(url, headers={'Referer': ref, 'User-Agent': 'Mozilla/5.0'} if ua else {})
            return _op.open(r, timeout=timeout).read()
        except urllib.error.HTTPError as e:
            err = e
            if e.code in (403, 429, 456, 501):
                g[1] = time.time() + 600
                break
        except Exception as e:
            err = e
            time.sleep(0.2)
    raise DataError('行情服务器没有响应：%s' % err)


# ---------- 缓存 ----------
def _cpath(k):
    return os.path.join(CACHE, re.sub(r'[^\w.-]', '_', k) + '.json.gz')


def cget(k, maxage=None):
    p = _cpath(k)
    try:
        if maxage is not None and time.time() - os.path.getmtime(p) > maxage:
            return None
        with gzip.open(p, 'rt', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def cput(k, v):
    p = _cpath(k)
    t = p + '.%d.tmp' % threading.get_ident()
    with gzip.open(t, 'wt', encoding='utf-8', compresslevel=3) as f:
        json.dump(v, f, separators=(',', ':'))
    for n in range(20):
        try:
            os.replace(t, p)
            break
        except PermissionError:                          # Windows 上正好有人在读，等一下
            if n == 19:
                raise
            time.sleep(.05)
    return v


# ---------- 品种清单 ----------
def _tnf(mk):
    out = {}
    try:
        d = open(os.path.join(TDX, 'T0002', 'hq_cache', mk + 's.tnf'), 'rb').read()
    except OSError:
        return out
    for i in range(50, len(d) - 359, 360):
        r = d[i:i + 360]
        code = r[:6].decode('ascii', 'ignore').strip('\0')
        name = r[31:49].split(b'\0')[0].decode('gbk', 'ignore').strip()
        py = r[329:345].split(b'\0')[0].decode('ascii', 'ignore')
        out[code] = (name, py)
    return out


INDEXES = [('sh000001', '上证指数'), ('sz399001', '深证成指'), ('sz399006', '创业板指'), ('sh000300', '沪深300'),
           ('sh000905', '中证500'), ('sh000852', '中证1000'), ('sh000016', '上证50'), ('sh000688', '科创50'),
           ('sz399005', '中小100'), ('sh000010', '上证180'), ('sz399330', '深证100'), ('sh000906', '中证800'),
           ('sh000922', '中证红利'), ('sz399673', '创业板50')]
FUTURES = [('RB', '螺纹钢'), ('HC', '热卷'), ('I', '铁矿石'), ('J', '焦炭'), ('JM', '焦煤'), ('M', '豆粕'), ('Y', '豆油'), ('P', '棕榈油'),
           ('C', '玉米'), ('CS', '玉米淀粉'), ('A', '豆一'), ('L', '塑料'), ('V', 'PVC'), ('PP', '聚丙烯'), ('EG', '乙二醇'), ('EB', '苯乙烯'),
           ('JD', '鸡蛋'), ('LH', '生猪'), ('CU', '沪铜'), ('AL', '沪铝'), ('ZN', '沪锌'), ('PB', '沪铅'), ('NI', '沪镍'), ('SN', '沪锡'),
           ('AU', '沪金'), ('AG', '沪银'), ('BU', '沥青'), ('RU', '橡胶'), ('FU', '燃油'), ('SP', '纸浆'), ('SS', '不锈钢'), ('SC', '原油'),
           ('SR', '白糖'), ('CF', '棉花'), ('TA', 'PTA'), ('MA', '甲醇'), ('FG', '玻璃'), ('SA', '纯碱'), ('OI', '菜油'), ('RM', '菜粕'),
           ('AP', '苹果'), ('UR', '尿素'), ('SF', '硅铁'), ('SM', '锰硅'), ('PF', '短纤'), ('PK', '花生'),
           ('IF', '沪深300股指'), ('IC', '中证500股指'), ('IH', '上证50股指'), ('IM', '中证1000股指'), ('T', '10年国债'), ('TF', '5年国债'), ('TS', '2年国债'), ('TL', '30年国债'),
           ('SI', '工业硅'), ('LC', '碳酸锂'), ('PS', '多晶硅'), ('AO', '氧化铝'), ('BR', '丁二烯橡胶'), ('NR', '20号胶'), ('LU', '低硫燃料油'), ('BC', '国际铜'), ('EC', '集运欧线'),
           ('PX', '对二甲苯'), ('SH', '烧碱'), ('PR', '瓶片'), ('CJ', '红枣'), ('CY', '棉纱'), ('B', '豆二'), ('LG', '原木'), ('RR', '粳米'), ('FB', '纤维板')]
# 扩展行情里的交易所编号：28 郑州 29 大连 30 上海 47 中金 66 广州
FMK = {k: m for m, s in ((28, 'SR CF TA MA FG SA OI RM AP UR SF SM PF PK PX SH PR CJ CY'), (29, 'I J JM M Y P C CS A L V PP EG EB JD LH B LG RR FB'), (47, 'IF IC IH IM T TF TS TL'), (66, 'SI LC PS'))
       for k in s.split()}
HK_MAIN = {'00700': '腾讯控股', '09988': '阿里巴巴', '03690': '美团', '01810': '小米集团', '00005': '汇丰控股', '01299': '友邦保险', '00388': '香港交易所',
           '00941': '中国移动', '00883': '中国海洋石油', '02318': '中国平安', '01211': '比亚迪股份', '02020': '安踏体育', '00939': '建设银行', '01398': '工商银行',
           '09618': '京东集团', '09999': '网易', '01024': '快手', '09888': '百度集团', '00001': '长和', '00016': '新鸿基地产', '00027': '银河娱乐', '00175': '吉利汽车',
           '00267': '中信股份', '00291': '华润啤酒', '00386': '中国石油化工', '00688': '中国海外发展', '00762': '中国联通', '00857': '中国石油股份', '00981': '中芯国际',
           '00992': '联想集团', '01093': '石药集团', '01109': '华润置地', '01177': '中国生物制药', '01928': '金沙中国', '02269': '药明生物', '02313': '申洲国际',
           '02319': '蒙牛乳业', '02331': '李宁', '02382': '舜宇光学', '02628': '中国人寿', '02688': '新奥能源', '02899': '紫金矿业', '03968': '招商银行', '03988': '中国银行',
           '06618': '京东健康', '06862': '海底捞', '00002': '中电控股', '00003': '香港中华煤气', '00006': '电能实业', '00011': '恒生银行', '00066': '港铁公司', '00012': '恒基地产'}
US_MAIN = {'AAPL.OQ': '苹果', 'MSFT.OQ': '微软', 'NVDA.OQ': '英伟达', 'AMZN.OQ': '亚马逊', 'GOOGL.OQ': '谷歌', 'META.OQ': 'Meta', 'TSLA.OQ': '特斯拉', 'AMD.OQ': 'AMD',
           'INTC.OQ': '英特尔', 'NFLX.OQ': '奈飞', 'AVGO.OQ': '博通', 'QCOM.OQ': '高通', 'MU.OQ': '美光', 'ADBE.OQ': 'Adobe', 'CSCO.OQ': '思科', 'PEP.OQ': '百事',
           'COST.OQ': '好市多', 'SBUX.OQ': '星巴克', 'PDD.OQ': '拼多多', 'JD.OQ': '京东', 'BIDU.OQ': '百度', 'NTES.OQ': '网易', 'BABA.N': '阿里巴巴', 'BAC.N': '美国银行',
           'JPM.N': '摩根大通', 'GS.N': '高盛', 'C.N': '花旗', 'V.N': 'Visa', 'MA.N': '万事达', 'KO.N': '可口可乐', 'MCD.N': '麦当劳', 'DIS.N': '迪士尼', 'NKE.N': '耐克',
           'BA.N': '波音', 'CAT.N': '卡特彼勒', 'GE.N': '通用电气', 'XOM.N': '埃克森美孚', 'CVX.N': '雪佛龙', 'WMT.N': '沃尔玛', 'PG.N': '宝洁', 'JNJ.N': '强生', 'PFE.N': '辉瑞',
           'MRK.N': '默沙东', 'T.N': 'AT&T', 'VZ.N': 'Verizon', 'IBM.N': 'IBM', 'ORCL.N': '甲骨文', 'CRM.N': 'Salesforce', 'NIO.N': '蔚来', 'UBER.N': '优步', 'F.N': '福特'}

_uni = None
_ulock = threading.Lock()


def universe():
    """{id: {id,code,name,py,kind,board}}"""
    global _uni
    with _ulock:
        if _uni is not None:
            return _uni
        u = {}

        def add(i, code, name, py, kind, board=''):
            u[i] = dict(id=i, code=code, name=name, py=py, kind=kind, board=board)
        names = {m: _tnf(m) for m in ('sh', 'sz', 'bj')}
        for mk in ('sh', 'sz', 'bj'):
            p = os.path.join(TDX, 'vipdoc', mk, 'lday')
            if not os.path.isdir(p):
                continue
            for f in os.scandir(p):
                code = f.name[2:8]
                nb = f.stat().st_size // 32
                if not f.name.endswith('.day') or nb < 60:
                    continue
                nm, py = names[mk].get(code, ('', ''))
                if not nm:
                    continue
                kind = board = None
                if mk == 'sh':
                    if code[:3] in ('600', '601', '603', '605'):
                        kind, board = 'A', '主板'
                    elif code[:3] in ('688', '689'):
                        kind, board = 'A', '科创板'
                    elif code[:2] in ('51', '56', '58', '52'):
                        kind = 'E'
                    elif code[:2] == '11':
                        kind = 'C'
                elif mk == 'sz':
                    if code[:3] in ('000', '001', '002', '003'):
                        kind, board = 'A', '主板'
                    elif code[:3] in ('300', '301', '302'):
                        kind, board = 'A', '创业板'
                    elif code[:3] == '159':
                        kind = 'E'
                    elif code[:2] == '12' and code[:3] in ('123', '127', '128'):
                        kind = 'C'
                elif mk == 'bj' and code[:1] in '489':
                    kind, board = 'A', '北交所'
                if kind:
                    add(mk + code, code, nm, py, kind, board or '')
        for i, n in INDEXES:
            py = names[i[:2]].get(i[2:], ('', ''))[1]
            add(i, i[2:], n, py, 'I')
        for s, n in FUTURES:
            add('F' + s, s, n + '加权', '', 'F')
        for c, n in HK_MAIN.items():
            add('hk' + c, c, n, '', 'H')
        for c, n in US_MAIN.items():
            add('us' + c, c.split('.')[0], n, '', 'U')
        _uni = u
        return u


_ind = None


def free_shares(i):
    """自由流通股本(股)，取自本机通达信的统计文件，只有最新值；没有就是 0。"""
    global _free
    p = os.path.join(TDX, 'T0002', 'hq_cache', 'tdxstat.cfg')
    try:
        mt = os.stat(p).st_mtime
        if _free[0] != mt:
            r = {}
            with open(p, 'rb') as f:
                for x in f.read().decode('gbk', 'replace').splitlines():
                    c = x.split('|')
                    try:
                        r[{'0': 'sz', '1': 'sh', '2': 'bj'}.get(c[0], '') + c[1]] = float(c[11]) * 1e4
                    except (IndexError, ValueError):
                        pass
            _free = (mt, r)
            if r:
                cput('freeshares', r)
    except OSError:
        if _free[0] is None:                             # 通达信不在了就用上次存的
            _free = (0, cget('freeshares') or {})
    return _free[1].get(i, 0)


_free = (None, {})


_t10, _t10l = {}, threading.Lock()


def _top10(i, y=None):
    """历次十大流通股东合计（只算A股）[[公告日, 期末日, 持股数, 占流通股比例%]]，按公告日排好；同一天公告两期的只留新的一期。"""
    k, rows, p = 't11_' + i, [], 1
    old = cget(k)
    c = cget(k, 86400 * 3)
    if c is not None:
        return c
    try:
        while True:
            u = ('https://datacenter.eastmoney.com/securities/api/data/v1/get?reportName=RPT_F10_EH_FREEHOLDERS&columns=END_DATE,UPDATE_DATE,HOLDER_RANK,HOLD_NUM,FREE_HOLDNUM_RATIO,SHARES_TYPE'
                 '&filter=(SECUCODE%%3D%%22%s.%s%%22)&pageSize=500&pageNumber=%d&sortColumns=END_DATE,HOLDER_RANK&sortTypes=-1,1' % (i[2:], i[:2].upper(), p))
            r = json.loads(http(u, 'https://emweb.securities.eastmoney.com/', timeout=6)).get('result') or {}
            rows += r.get('data') or []
            if p >= min(r.get('pages') or 1, 8):
                break
            p += 1
    except (DataError, ValueError):
        return old
    if not rows and old:
        return old
    return cput(k, top10_rows(rows))


def top10_rows(rows):
    g = {}
    for x in rows:
        if x.get('END_DATE') and x.get('HOLD_NUM'):
            g.setdefault(int(x['END_DATE'][:10].replace('-', '')), []).append(x)
    out = []
    for e, L in g.items():
        # 没有公告日或早得不合理时，按法定披露期限算，宁可晚不可早
        lim = {331: e // 10000 * 10000 + 430, 630: e // 10000 * 10000 + 831, 930: e // 10000 * 10000 + 1031}.get(e % 10000, (e // 10000 + 1) * 10000 + 430)
        ds = [int(x['UPDATE_DATE'][:10].replace('-', '')) for x in L if x.get('UPDATE_DATE')]
        a = max(ds) if ds and max(ds) > e else lim
        A = [x for x in L if 'A股' in (x.get('SHARES_TYPE') or 'A股')]      # 同时持有A、H股的分不开，整笔算
        pure = all((x.get('SHARES_TYPE') or 'A股') == 'A股' for x in L)
        if A:
            out.append([a, e, sum(x['HOLD_NUM'] for x in A), round(sum(x.get('FREE_HOLDNUM_RATIO') or 0 for x in A), 4) if pure else None])
    r = []
    for x in sorted(out):
        if r and x[1] < r[-1][1]:                       # 补发的旧报告不盖掉新的
            continue
        if r and r[-1][0] == x[0]:
            r.pop()
        r.append(x)
    return r


def top10(i, wait=4):
    """后台去取，最多等 wait 秒；还没取到就是 None，下一次再给。"""
    with _t10l:
        f = _t10.get(i)
        if f is None or f[1].is_set() and (f[2] is None and time.time() - f[0] > 60 or time.time() - f[0] > 86400):
            f = _t10[i] = [time.time(), threading.Event(), None]

            def go(f=f):
                try:
                    f[2] = _top10(i)
                except Exception:
                    pass
                f[1].set()
            threading.Thread(target=go, daemon=True).start()
    f[1].wait(wait)
    return f[2]


def _hq(f, own=None):
    """读本机通达信 hq_cache 里的文件；own 是换成别的相对目录。"""
    with open(os.path.join(TDX, *(own or ('T0002', 'hq_cache')), f), 'rb') as h:
        return h.read()


_MK = {'0': 'sz', '1': 'sh', '2': 'bj'}
_prof = [None, {}]


def _profiles():
    """每只股票的上市日期、流通A股、地区、概念、主营、行业地位，全部来自本机通达信的文件。"""
    b = _hq('base.dbf')
    h, rl = struct.unpack('<HH', b[8:12])
    pos, fs = 1, {}
    for x in range(32, h - 1, 32):
        fs[b[x:x + 11].split(b'\0')[0].decode()] = (pos, pos + b[x + 16])
        pos += b[x + 16]
    r, rk = {}, {}
    for x in range(h, len(b) - rl + 1, rl):
        g = lambda n: b[x + fs[n][0]:x + fs[n][1]].decode('gbk', 'replace').strip()
        s = _MK.get(g('SC'), '') + g('GPDM')
        try:
            r[s] = dict(ss=int(g('SSDATE') or 0), lt=float(g('LTAG') or 0) * 1e4, dy=g('DY'), gn=[], zy='', dw='')
            ic = industry(s)
            if ic and float(g('ZYSY') or 0) > 0 and universe().get(s, {}).get('kind') == 'A':
                rk.setdefault(ic, []).append((-float(g('ZYSY')), s))
        except ValueError:
            pass
    dy = {c[5]: re.sub('板块$', '', c[0]) for c in (l.split('|') for l in _hq('tdxzs.cfg').decode('gbk', 'replace').splitlines()) if len(c) > 5 and c[2] == '3'}
    for v in r.values():
        v['dy'] = dy.get(v['dy'], '')
    for t in re.split(r'(?m)^#', _hq('infoharbor_block.dat').decode('gbk', 'replace')):
        n = t.split(',')[0]
        if n[:3] == 'GN_' or n == 'FG_行业龙头':
            for m, c in re.findall(r'(\d)#(\d{6})', t):
                v = r.get(_MK.get(m, '') + c)
                if v and n[:3] == 'GN_':
                    v['gn'].append(n[3:])
                elif v:
                    v['dw'] = '行业龙头'
    try:
        ext = _hq('specgpext.txt').decode('gbk', 'replace')
    except OSError:                                      # 自己取的行情里没有主营
        ext = ''
    for l in ext.splitlines():
        c = l.split('|')
        if len(c) > 2 and _MK.get(c[0], '') + c[1] in r:
            r[_MK[c[0]] + c[1]]['zy'] = c[2]
    for ic, q in rk.items():
        for n, (_, s) in enumerate(sorted(q), 1):
            r[s]['dw'] = ('%s  %s营收第%d/%d' % (r[s]['dw'], ic, n, len(q))).strip()
    return r


def profile(i):
    try:
        mt = os.stat(os.path.join(TDX, 'T0002', 'hq_cache', 'base.dbf')).st_mtime
        if _prof[0] != mt:
            r = _profiles()
            _prof[:] = [mt, r]
            cput('profiles', r)
    except (OSError, KeyError, struct.error):
        if _prof[0] is None:                             # 通达信不在了就用上次存的
            _prof[:] = [0, cget('profiles') or {}]
    return _prof[1].get(i) or {}


def sides(i, date):
    """每分钟的外盘、内盘(手)；没有就是 []。"""
    if universe()[i]['kind'] not in 'AEC' or date >= int(dt.date.today().strftime('%Y%m%d')):
        return []
    k = 'wq_%s_%s' % (i, str(date)[:6])
    mo = _mem.get(('m', k))
    if mo is None:
        mo = _remember(('m', k), cget(k) or {})
    if str(date) in mo:
        return mo[str(date)]
    r = tdx.sides({'sz': 0, 'sh': 1, 'bj': 2}[i[:2]], i[2:], date)
    if r:
        with _mlock:
            mo[str(date)] = r
            cput(k, dict(mo))
    return r


_tks = {}


def ticks(i, date):
    """一天的逐笔 [(第几分钟, 价, 手, 方向)]；没有就是 []。只留最近看的几天在内存里。"""
    k = (i, date)
    if k not in _tks:
        u = 1000 if universe()[i]['kind'] in 'EC' else 100
        L = [(m, p / u, v, a) for m, p, v, a in tdx.trades({'sz': 0, 'sh': 1, 'bj': 2}[i[:2]], i[2:], date)]
        while len(_tks) > 7:
            _tks.pop(next(iter(_tks)), None)
        _tks[k] = L
    return _tks[k]


def industry(i):
    """通达信行业（最细一级），只读本机文件；没有就是空。"""
    global _ind
    if _ind is None:
        r = {}
        try:
            t = open(os.path.join(TDX, 'incon.dat'), 'rb').read().decode('gbk', 'replace')
            nm = dict(x.strip().split('|')[:2] for x in t.split('#TDXNHY')[1].split('######')[0].splitlines() if '|' in x)
            with open(os.path.join(TDX, 'T0002', 'hq_cache', 'tdxhy.cfg'), 'rb') as f:
                for x in f.read().decode('gbk', 'replace').splitlines():
                    c = x.split('|')
                    if len(c) > 2 and c[2]:
                        r[{'0': 'sz', '1': 'sh', '2': 'bj'}.get(c[0], '') + c[1]] = nm.get(c[2]) or nm.get(c[2][:5]) or ''
        except (OSError, IndexError, ValueError):
            pass
        _ind = r
    return _ind.get(i, '')


def is_st(m):
    return m['kind'] == 'A' and ('ST' in m['name'].upper() or '退' in m['name'])


def search(q, kind=None, n=30):
    q = q.strip().upper()
    r = []
    for m in universe().values():
        if kind and m['kind'] not in kind:
            continue
        if not q or m['code'].upper().startswith(q) or q in m['name'].upper() or m['py'].upper().startswith(q):
            r.append(m)
            if len(r) >= n:
                break
    return r


# ---------- 日线 ----------
_more, _mlock = {}, threading.Lock()


def _mpath():
    """通达信没下载的日子存在这里，每条是 8 字节品种加 32 字节日线。换了通达信目录就另起一份，免得接不上。"""
    return os.path.join(CACHE, 'more_%08x.bin' % zlib.crc32(os.path.normcase(TDX).encode()))


def _mget():
    p = _mpath()
    if p not in _more:
        r = {}
        try:
            with open(p, 'rb') as f:
                b = f.read()
        except OSError:
            b = b''
        for k in range(0, len(b) - 39, 40):
            r[b[k:k + 8].decode('ascii', 'replace')] = r.get(b[k:k + 8].decode('ascii', 'replace'), b'') + b[k + 8:k + 40]
        _more[p] = r
    return _more[p]


def more_add(L):
    """L: [(品种, 几根日线的字节)]"""
    with _mlock:
        m, b = _mget(), b''
        for i, r in L:
            m[i] = m.get(i, b'') + r
            b += b''.join(i.encode() + r[k:k + 32] for k in range(0, len(r), 32))
        with open(_mpath(), 'ab') as f:
            f.seek(0, 2)
            f.truncate(f.tell() // 40 * 40)              # 上次写到一半断电，丢掉不完整的那条
            f.write(b)


def more_set(L):
    """改掉另外补的最后一根：[(品种, 32 字节)]，日期要一样。"""
    with _mlock:
        m = _mget()
        for i, r in L:
            if m.get(i, b'')[-32:-28] == r[:4]:
                m[i] = m[i][:-32] + r
        p = _mpath()
        with open(p + '.tmp', 'wb') as f:
            f.write(b''.join(i.encode() + b[k:k + 32] for i, b in m.items() for k in range(0, len(b), 32)))
        os.replace(p + '.tmp', p)


def raw_day(i):
    """本机日线文件的原始字节，后面接上另外补的。通达信自己下载过的日子以它的为准。"""
    mk = i[:2]
    p = os.path.join(TDX, 'vipdoc', mk, 'lday', mk + (i[2:] if i != 'sh000001' else '999999') + '.day')
    if not os.path.exists(p):
        p = os.path.join(TDX, 'vipdoc', mk, 'lday', i + '.day')
    try:
        with open(p, 'rb') as f:
            d = f.read()
    except OSError:
        return b''
    d = d[:len(d) // 32 * 32]
    if OVER and d:
        with _mlock:
            a = _mget().get(i, b'')
        t = d[-32:-28]
        d += b''.join(a[k:k + 32] for k in range(0, len(a), 32) if struct.unpack('<I', a[k:k + 4]) > struct.unpack('<I', t))
    return d


def local_day(i):
    d = raw_day(i)
    if not d:
        return []
    k = universe().get(i, {}).get('kind')
    dv = 1000.0 if k in ('E', 'C') else 100.0
    r = []
    for a in struct.iter_unpack('<IIIIIfII', d):
        if a[1] and a[4]:
            v = a[6] if a[7] >> 16 != 0xc364 else a[6] * 100 + (a[7] & 0xffff)      # 量太大时按 100 份一单位存
            r.append(Bar(a[0], a[1] / dv, a[2] / dv, a[3] / dv, a[4] / dv, v, a[5]))
    if k == 'C' and r:                       # 可转债小数位沪深不同，用成交额/成交量定标；量单位是手(10张)
        q = next((b for b in reversed(r) if b.v and b.amt), None)
        f = 1.0
        if q:
            while q.c * f > q.amt / q.v / 10 * 3:
                f /= 10
            while q.c * f < q.amt / q.v / 10 / 3:
                f *= 10
        r = [Bar(b.date, b.o * f, b.h * f, b.l * f, b.c * f, b.v * 10, b.amt) for b in r]
    return r


def _tx(i, a, b, path='fqkline', fq=''):
    s = http('https://web.ifzq.gtimg.cn/appstock/app/%s/get?param=%s,day,%s,%s,640,%s' % (path, i, a, b, fq))
    j = json.loads(s.decode('utf-8', 'replace'))
    d = j.get('data')
    d = d.get(i) if isinstance(d, dict) else None
    if not isinstance(d, dict):
        return []
    rows = d.get(fq + 'day') or d.get('day') or []
    out = []
    for r in rows:
        try:
            o, c, h, l = map(float, r[1:5])
            v = float(r[5])
        except Exception:
            continue
        if min(o, c, h, l) <= 0:
            continue
        out.append(Bar(int(r[0].replace('-', '')), o, max(h, o, c), min(l, o, c), c, v, 0))
    return out


def _older(i, k, n):
    """本机文件（n 根）之前的老日线，从行情服务器一次几页并行取，比网页接口快；取不到是空。"""
    from . import upd
    c, L = '999999' if i == 'sh000001' else i[2:], []

    def f(s):
        return upd.bars(upd.MK[i[:2]], c, 800, k == 'I', s)
    try:
        s = max(0, n - 5)
        while s < 16000:
            r = list(_pool.map(f, range(s, s + 3200, 800)))
            L += r
            if len(r[-1]) < 800:
                break
            s += 3200
    except (OSError, struct.error, IndexError):
        return []
    dv, out = 1000.0 if k == 'E' else 100.0, []
    for r in reversed(L):
        for x in r:
            if x[0] >= 20000101 and x[4] > 0 and x[6] >= 1:
                a = struct.unpack('<IIIIIfII', upd.pack(i, k, x))
                v = a[6] if a[7] >> 16 != 0xc364 else a[6] * 100 + (a[7] & 0xffff)
                out.append([a[0], a[1] / dv, a[2] / dv, a[3] / dv, a[4] / dv, v * (100 if k == 'I' else 1), round(a[5], 2)])
    return out


def _sohu(i, end):
    """一次取完上市以来的不复权日线：[日期,开,高,低,收,量(手),额(元)]。"""
    k = universe()[i]['kind']
    s = http('https://q.stock.sohu.com/hisHq?code=%s_%s&start=20000101&end=%s&stat=0&order=A&period=d' % ('zs' if k == 'I' else 'cn', i[2:], end.strftime('%Y%m%d')),
             'https://q.stock.sohu.com/', 15).decode('gbk', 'ignore')
    j = json.loads(s) if s.strip() else []
    if not isinstance(j, list) or not j or not j[0].get('hq'):
        return []
    out = []
    for r in j[0]['hq']:
        try:
            o, c, l, h, v, a = (float(r[x]) for x in (1, 2, 5, 6, 7, 8))
        except ValueError:
            continue
        if min(o, c, l, h) > 0 and v > 0:
            out.append([int(r[0].replace('-', '')), o, max(o, h, c), min(o, l, c), c, v, a * 1e4])
    return out


def _spans(y0, end):
    r = []
    a = dt.date(y0, 1, 1)
    while a <= end:
        b = min(a + dt.timedelta(days=880), end)
        r.append((a.isoformat(), b.isoformat()))
        a = b + dt.timedelta(days=1)
    return r


def _merge(parts):
    d = {}
    for p in parts:
        for b in p:
            d[b[0]] = b
    return [Bar(*d[k]) for k in sorted(d)]


def _fetch_tx(i, y0, end, **kw):
    return _merge(_pool.map(lambda s: _tx(i, s[0], s[1], **kw), _spans(y0, end)))


_mem = {}
_mlock = threading.Lock()


def _remember(k, v):
    with _mlock:
        if len(_mem) > (24 if SMALL else 60):
            _mem.pop(next(iter(_mem)))
        _mem[k] = v
    return v


def _unit(c):
    """早年日线的量是手还是股：行情服务器来的已经是股，网页来的是手，拿成交额对一下就知道。→ 换成股要乘几。"""
    r = sorted(b[6] / b[5] / b[4] for b in c if b[5] > 0 and b[6] > 0 and b[4] > 0)
    return 1 if r and r[len(r) // 2] < 10 else 100


def daily(i, net=True):
    """不复权日线（港股按最新价等比复权，美股前复权）。net=False 只用本机文件。"""
    k = (i, net)
    if k in _mem:
        return _mem[k]
    m = universe().get(i)
    if not m:
        raise DataError('没有这个品种')
    kind = m['kind']
    if kind == 'F':
        return _remember(k, futures(m['code']))
    if kind in 'HU':
        c = cget('d_' + i, 86400 * 30)
        if c is None and _gate.get('web.ifzq.gtimg.cn', [0, 0])[1] > time.time():
            c = cget('d_' + i)               # 被限流时先用旧缓存
        if c is None:
            end = dt.date.today()
            if kind == 'H':
                r = _fetch_tx(i, 2010, end, path='hkfqkline', fq='hfq')
                if r:
                    try:
                        q = http('https://qt.gtimg.cn/q=' + i).decode('gbk', 'ignore').split('~')
                        f = float(q[4]) / r[-1].c if abs(r[-1].date - int(re.sub(r'\D', '', q[30])[:8])) else float(q[3]) / r[-1].c
                    except Exception:
                        f = 1
                    r = [Bar(b.date, b.o * f, b.h * f, b.l * f, b.c * f, b.v, 0) for b in r]
            else:
                r = _fetch_tx(i, 2010, end, path='usfqkline', fq='qfq')
            for x in range(len(r) - 1, 0, -1):    # 早年个别坏数据：丢掉异常跳变之前的部分
                if not 0.4 < r[x].o / r[x - 1].c < 2.5:
                    r = r[x:]
                    break
            if not r:
                raise DataError('%s 取不到日线' % m['name'])
            r = [Bar(b.date, *[round(z, 3) for z in b[1:5]], b.v, 0) for b in r]
            c = cput('d_' + i, [list(b) for b in r])
        return _remember(k, [Bar(*b) for b in c])
    loc = local_day(i)
    if not net:
        return _remember(k, loc)
    first = loc[0].date if loc else 99999999
    old = []
    if first <= 20210810 or not loc:      # 本机文件从 2021-08 开始，更早的用腾讯补
        c = cget('old_' + i)
        if c is None:
            end = dt.date(first // 10000, first // 100 % 100, first % 100) - dt.timedelta(days=1) if loc else dt.date.today()
            c = _older(i, kind, len(loc)) if kind in 'AEI' and i[:2] in ('sh', 'sz') else []
            if not c:
                c = _sohu(i, end)
            if not c and kind != 'I':
                c = [[*b[:6], b.v * (b.o + b.h + b.l + b.c) * (2.5 if kind == 'C' else 25)] for b in _fetch_tx(i, 2017 if kind == 'C' else 2005, end)]
            cput('old_' + i, c)
        u = 10 if kind == 'C' else _unit(c) if kind in 'AE' else 100
        for b in c:
            old.append(Bar(b[0], b[1], b[2], b[3], b[4], b[5] * u, b[6]))
    old = [b for b in old if b.date < first]
    if kind == 'I' and loc:                  # 本机指数量单位是手；新旧来源口径不同的按接缝处比例对齐
        loc = [b._replace(v=b.v * 100) for b in loc]
        if len(old) > 20 and len(loc) > 20:
            for fld in ('v', 'amt'):
                a, z = sum(getattr(b, fld) for b in old[-20:]), sum(getattr(b, fld) for b in loc[:20])
                if a and z and not 0.6 < z / a < 1.7:
                    old = [b._replace(**{fld: getattr(b, fld) * z / a}) for b in old]
    return _remember(k, old + loc)


def daily_safe(i):
    try:
        return daily(i)
    except Exception:
        r = daily(i, False) if universe()[i]['kind'] not in 'FHU' else []
        if not r:
            raise DataError('现在连不上行情服务器，本机也没有这个品种的数据')
        return r


# ---------- 期货加权 ----------
def _sina(sym):
    s = http('https://stock2.finance.sina.com.cn/futures/api/jsonp.php/x=/InnerFuturesNewService.getDailyKLine?symbol=' + sym,
             'https://finance.sina.com.cn').decode('gbk', 'ignore')
    a, b = s.find('(['), s.rfind('])')
    if a < 0:
        return []
    r = []
    for x in json.loads(s[a + 1:b + 1]):
        try:
            o, h, l, c = float(x['o']), float(x['h']), float(x['l']), float(x['c'])
            if min(o, h, l, c) > 0:
                r.append([int(x['d'].replace('-', '')), o, max(o, h, c), min(o, l, c), c, float(x['v']), float(x.get('p') or 0)])
        except Exception:
            pass
    return r


def futures(sym):
    """加权合约日线：先用通达信扩展行情（上市以来全部）；连不上就用旧缓存，再不行才自己合成。"""
    k = 'fx_' + sym
    c = cget(k, 86400)
    if c is None:
        try:
            r, st = [], 0
            while True:
                x = tdx.xdays(FMK.get(sym, 30), sym + 'L9', st, 700)
                r = x + r
                st += len(x)
                if len(x) < 700:
                    break
            td = int(dt.date.today().strftime('%Y%m%d'))
            c = [[d, *[round(z, 3) for z in (o, max(o, h, l_, z4), min(o, h, l_, z4), z4)], v, p] for d, o, h, l_, z4, p, v in r if min(o, h, l_, z4) > 0 and v > 0 and d < td]
            c = cput(k, c) if len(c) > 200 else None
        except Exception:
            c = None
        c = c or cget(k)
    return [Bar(*x) for x in c] if c else _fut_sina(sym)


def fmin_from():
    """期货分时最早到哪一天（服务器只留最近几个月，拿螺纹钢试出来）。"""
    c = cget('fmin', 86400)
    if c is None:
        ds = [b.date for b in daily('FRB')][-260:]
        a, z = 0, len(ds) - 1
        while a < z:
            m = (a + z) // 2
            if any(x[1] > 0 for x in tdx.xminutes(30, 'RBL9', ds[m])):
                z = m
            else:
                a = m + 1
        c = cput('fmin', ds[a])
    old = cget('fmin0') or 99999999          # 以前存下来的分时仍然能用
    if c < old:
        cput('fmin0', c)
    return c


def _fmin(sym, date):
    r = tdx.xminutes(FMK.get(sym, 30), sym + 'L9', date)
    if not r or sum(1 for x in r if x[1] > 0) < len(r) * .5:
        return []
    last = next(x[1] for x in r if x[1] > 0)
    out = []
    for t, p, v in r:
        last = p if p > 0 else last
        out.append([round(last, 3), v, t])
    return out


def _fut_sina(sym):
    """备用：各合约按持仓量加权合成（新浪单合约约从 2019 年起）；合成不了就退回主力连续。"""
    c = cget('fw_' + sym, 86400 * 5)
    if c is None:
        now = dt.date.today()
        ms = []
        y, mo = 2019, 1
        while (y, mo) <= (now.year + 1, 12):
            ms.append('%02d%02d' % (y % 100, mo))
            mo += 1
            if mo > 12:
                y, mo = y + 1, 1
        cur = now.strftime('%y%m')

        def one(x):
            k = 'fc_%s%s' % (sym, x)
            r = cget(k, None if x < cur else 86400 * 5)
            if r is None:
                r = cput(k, _sina(sym + x))
            return r
        days = {}
        for rows in _pool.map(one, ms):
            for r in rows:
                days.setdefault(r[0], []).append(r)
        out = []
        for d in sorted(days):
            rs = [r for r in days[d] if r[6] > 0]
            w = sum(r[6] for r in rs)
            if w:
                out.append([d] + [round(sum(r[j] * r[6] for r in rs) / w, 2) for j in range(1, 5)] + [sum(r[5] for r in rs), w])
        # 前几个月合约不全，去掉持仓量明显不足的开头
        if out:
            pk = sorted(x[6] for x in out)[len(out) // 2]
            while out and out[0][6] < pk * 0.3:
                out.pop(0)
        if len(out) < 400:
            out = _sina(sym + '0')
            if not out:
                raise DataError('期货 %s 取不到数据' % sym)
        c = cput('fw_' + sym, out)
    return [Bar(*x) for x in c]          # 期货的 amt 字段存持仓量


# ---------- 除权、股本、涨跌停 ----------
_evs = [False, {}]


def _allev():
    """手机版安装包里带的全部除权资料，30 天内直接用，过期再逐只联网。"""
    if not _evs[0]:
        _evs[:] = [True, cget('xall', 86400 * 30) or {}]
    return _evs[1]


def events(i):
    k = 'x_' + i
    c = cget(k, 86400 * 7)
    if c is None and i in _allev():
        return _evs[1][i]
    if c is None:
        try:
            c = cput(k, tdx.xdxr({'sz': 0, 'sh': 1, 'bj': 2}[i[:2]], i[2:]))
        except Exception:
            c = cget(k) or (cget('xall') or {}).get(i) or []
    return c


Series = namedtuple('Series', 'meta bars factor ref limit label shares halt')


def limit_pct(m, date, idx, listed_full):
    """涨跌幅限制；None 表示当天不设限。ST 只能按现在的名称判断。"""
    if m['kind'] == 'C':
        return 0.20 if date >= 20220801 and (idx > 0 or not listed_full) else None
    if m['kind'] == 'E':
        return 0.20 if m['code'][:3] in ('588', '589') or m['name'].find('创业板') >= 0 and date >= 20200824 else 0.10
    if m['kind'] != 'A':
        return None
    b = m['board']
    free = None
    if b == '科创板':
        p, free = 0.20, 5
    elif b == '创业板':
        p = 0.20 if date >= 20200824 else 0.10
        free = 5 if date >= 20200824 else 1
    elif b == '北交所':
        p, free = 0.30, 1
    else:
        p = 0.05 if is_st(m) and date < 20260706 else 0.10       # 2026-07-06 起主板 ST 也是 10%
        free = 5 if date >= 20230410 else 1
    return None if listed_full and idx < free else p


def rnd(x, n=2):
    return int(x * 10 ** n + 0.5 + 1e-7) / 10 ** n


_ser = {}


LIVE = threading.local()                                 # 盘中的个股页：这一个请求里用接上当天行情的日线，见 live.py


def series(i, net=True):
    """日线 + 每根的后复权因子、除权参考昨收、涨跌停价、除权文字、流通股本、停牌天数。"""
    v = getattr(LIVE, 's', None)
    if v and v.meta['id'] == i:
        return v
    k = (i, net)
    if k in _ser:
        return _ser[k]
    m = universe()[i]
    s = build(m, daily_safe(i) if net else daily(i, False), net)
    while len(_ser) > (6 if SMALL else 60):
        try:
            _ser.pop(next(iter(_ser)))
        except Exception:                                # 别的线程同时在删
            break
    _ser[k] = s
    return s


def build(m, bars, net=True):
    i = m['id']
    n = len(bars)
    A = m['kind'] == 'A'
    ev = events(i) if m['kind'] in 'AE' and n else []
    fac, ref, lim, lab, shr, halt = [1.0] * n, [0.0] * n, [None] * n, [''] * n, [0.0] * n, [0] * n
    evd = sorted((e for e in ev if e['cat'] in (1, 11, 12)), key=lambda e: e['date'])
    cap = sorted((e for e in ev if e.get('zong')), key=lambda e: e['date'])
    ei = ci = 0
    f = 1.0
    nowcap = 0.0
    cal = calendar() if m['kind'] in 'AEC' else None
    full = n and (bars[0].date > 20000110 and not (bars[0].date <= 20210810 and not net))
    dp = 3 if m['kind'] in 'EC' else 2
    for x in range(n):
        b = bars[x]
        while ci < len(cap) and cap[ci]['date'] <= b.date:
            nowcap = cap[ci]['liutong'] or nowcap
            ci += 1
        shr[x] = nowcap * 1e4
        pc = bars[x - 1].c if x else b.o
        r = pc
        while ei < len(evd) and evd[ei]['date'] <= b.date:
            e = evd[ei]
            ei += 1
            if not x:
                continue
            if e['cat'] == 1:
                r2 = (r - e['fenhong'] / 10 + e['peigujia'] * e['peigu'] / 10) / (1 + e['songzhuan'] / 10 + e['peigu'] / 10)
                t = []
                if e['songzhuan']:
                    t.append('转送%g' % round(e['songzhuan'], 2))
                if e['fenhong']:
                    t.append('派%g元' % round(e['fenhong'], 2))
                if e['peigu']:
                    t.append('配%g' % round(e['peigu'], 2))
                if t:
                    lab[x] = '10' + ''.join(t)
            else:
                r2 = r / e['suogu'] if e.get('suogu') else r
                lab[x] = '拆分'
            if 0 < r2 < r * 1.5 or e['cat'] != 1 and r2 > 0:
                f *= r / r2
                r = r2
        fac[x] = f
        ref[x] = r
        p = limit_pct(m, b.date, x, full)
        if p and x:
            rr = rnd(r, dp)
            lim[x] = (rnd(rr * (1 + p), dp), rnd(rr * (1 - p), dp))
            if not lim[x][1] - 10 ** -dp * 1.5 <= b.c <= lim[x][0] + 10 ** -dp * 1.5:
                lim[x] = None                # 复牌首日等不设限，或数据缺一天
        if cal and x:
            a, z = cal.get(bars[x - 1].date), cal.get(b.date)
            if a is not None and z is not None and z - a > 1:
                halt[x] = z - a - 1
    return Series(m, bars, fac, ref, lim, lab, shr, halt)


_cal = None


def calendar():
    global _cal
    if _cal is None:
        try:
            _cal = {b.date: k for k, b in enumerate(daily_safe('sh000001'))}
        except Exception:
            _cal = {}
    return _cal


def is_up(s, x):
    l = s.limit[x]
    return bool(l) and s.bars[x].c >= l[0] - 1e-6


def is_down(s, x):
    l = s.limit[x]
    return bool(l) and s.bars[x].c <= l[1] + 1e-6


# ---------- 分时 ----------
def minute(i, date):
    """返回 240 个 [价, 量(股)]；期货是 [价, 量(手), 钟点分钟]，根数按品种。没有就返回 []。"""
    k = 'm_%s_%s' % (i, str(date)[:6])
    mo = _mem.get(('m', k))
    if mo is None:
        mo = _remember(('m', k), cget(k) or {})
    d = mo.get(str(date))
    if d:
        return d
    m = universe()[i]
    dv = 1000.0 if m['kind'] in 'EC' else 100.0
    if m['kind'] == 'C':
        dv = 10000.0
    if m['kind'] == 'F':
        d = _fmin(m['code'], date)
        if not d:
            return []
    else:
        mk = {'sz': 0, 'sh': 1, 'bj': 2}[i[:2]]
        r = tdx.minutes(mk, i[2:], date) or (tdx.minutes_now(mk, i[2:]) if date == _bj() and dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).hour >= 15 else [])
        d = [[a / dv, v * (10 if m['kind'] == 'C' else 100)] for a, v in r]
        if len(d) != 240 or min(x[0] for x in d) <= 0:
            return []
    with _mlock:
        mo[str(date)] = d
        cput(k, dict(mo))
    return d


def _bj():
    return int(dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime('%Y%m%d'))


def _auready(date):
    """这天的竞价出来了没有：过去的都有，当天的要过了 9:25。"""
    n = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    d = int(n.strftime('%Y%m%d'))
    return date < d or date == d and n.hour * 60 + n.minute >= 565 and n.weekday() < 5


def _auticks(i, date):
    """9:15 到 9:25 的逐笔。当天的按日期可能还要不到，就用当天专用的那条命令。"""
    mk = {'sz': 0, 'sh': 1, 'bj': 2}[i[:2]]
    r = tdx.auction(mk, i[2:], date) or (tdx.auction_now(mk, i[2:]) if date == _bj() else [])
    return [z for z in r if 555 <= z[0] <= 565 and z[1] > 0]


def book(i, date):
    """竞价撮合明细 [(时刻分钟, 秒, 价, 匹配量(手), 未匹配量(手))]；date 是 0 时给最近一天的。"""
    return [z for z in tdx.auction_book({'sz': 0, 'sh': 1, 'bj': 2}[i[:2]], i[2:], date) if 555 <= z[0] <= 565 and z[2] > 0]


def closing(i, date):
    """收盘集合竞价 [[从 14:57 起第几分钟, 价, 匹配量(股), 未匹配量(股)]]，2025-07-22 以后才有；没有是 []，断网抛 OSError。"""
    if universe()[i]['kind'] not in 'AE' or not 20250722 <= date < _bj():
        return []
    k = 'cw_%s_%s' % (i, str(date)[:6])
    mo = _mem.get(('m', k))
    if mo is None:
        mo = _remember(('m', k), cget(k) or {})
    if str(date) not in mo:
        try:
            bk = tdx.auction_book({'sz': 0, 'sh': 1, 'bj': 2}[i[:2]], i[2:], date)
        except struct.error:
            return []
        r = [[round(z[0] - 897 + z[1] / 60, 3), z[2], z[3] * 100, z[4] * 100] for z in bk if 897 <= z[0] <= 900 and z[2] > 0]
        with _mlock:
            mo[str(date)] = r
            cput(k, dict(mo))
    return mo[str(date)]


def auc_final(i, date):
    """A 股 9:25 那笔成交 (价, 量(股))，没有是 None。"""
    return next(((z[1] / 100, z[2] * 100) for z in reversed(_auticks(i, date)) if z[2] > 0), None)


def auc_join(bk, fin):
    """A 股撮合明细加上 9:25 成交 (价, 量(股)) → auction() 的格式。"""
    out = [[round(min(10, z[0] - 555 + z[1] / 60), 3), z[2], 0, z[3] * 100, z[4] * 100] for z in bk] if len(bk) > 2 else []
    if fin:
        while out and out[-1][0] >= 10:
            out.pop()
        out.append([10, fin[0], fin[1]] + ([fin[1], bk[-1][4] * 100] if len(bk) > 2 else []))
    return out


def auction(i, date):
    """集合竞价 [[从 9:15 起第几分钟, 价, 成交量(股), 匹配量, 未匹配量]]：过程中成交量为 0，9:25 那笔有量。
    未匹配量正数在买方、负数在卖方；后两项只有 2025-07-22 以后的才有。没有就返回 []。"""
    m = universe()[i]
    if m['kind'] in 'FHU' or not _auready(date):
        return []
    from . import auc
    day = auc.get(i, date) if m['kind'] == 'A' else None     # 每天自动下载的整天竞价
    if day and day[1] and not auc.part(date):
        return day[0]
    k = ('ax' if m['kind'] == 'C' else 'aw') + '_%s_%s' % (i, str(date)[:6])
    mo = _mem.get(('m', k))
    if mo is None:
        mo = _remember(('m', k), cget(k) or {})
    if str(date) in mo:
        return mo[str(date)]
    dv, u = 1000.0 if m['kind'] in 'EC' else 100.0, 1 if m['kind'] == 'I' else 100
    if m['kind'] == 'C':
        dv, u = 1000.0, 10
    try:
        r = _auticks(i, date)
    except OSError:
        if day:
            return day[0]
        raise
    fin = next((z for z in reversed(r) if z[2] > 0), None)
    way = [z for z in r if z[2] == 0]
    cnt, seen, out = {}, {}, []
    for z in way:
        cnt[z[0]] = cnt.get(z[0], 0) + 1
    for z in way:                                        # 只给到分钟，同一分钟内的按先后均匀排开
        s = seen.get(z[0], 0)
        seen[z[0]] = s + 1
        out.append([round(min(10, z[0] - 555 + s / cnt[z[0]]), 2), z[1] / dv, 0])
    try:                                                 # 断网就整个算失败，不能把缺明细的存下来
        bk = book(i, date) if m['kind'] in 'AE' and date >= 20250400 else []
    except struct.error:
        bk = []
    if len(bk) > 2:
        out = [[round(min(10, z[0] - 555 + z[1] / 60), 3), z[2], 0, z[3] * u, z[4] * u] for z in bk]
    if fin:
        while out and out[-1][0] >= 10:
            out.pop()
        out.append([10, fin[1] / dv, fin[2] * u] + ([fin[2] * u, bk[-1][4] * u] if len(bk) > 2 else []))
    if date >= _bj() and not fin:                        # 当天的可能还没给全，先不存
        return day[0] if day else out
    with _mlock:
        mo[str(date)] = out
        cput(k, dict(mo))
    return out


def auction_vols(i, dates):
    """{日期: 9:25 开盘竞价成交量(手)}：没有竞价成交是 0，行情服务器没有那天的数据是 None。"""
    if universe()[i]['kind'] not in 'AEC':
        return {}
    from . import auc
    mk, out, need = {'sz': 0, 'sh': 1, 'bj': 2}[i[:2]], {}, []

    def box(d):
        k = 'av_%s_%s' % (i, str(d)[:4])
        mo = _mem.get(('m', k))
        return k, _remember(('m', k), cget(k) or {}) if mo is None else mo
    for d in dates:
        if d < 20180101:                                 # 那时的逐笔把竞价并在 9:30 第一笔里，拆不出来
            out[d] = None
            continue
        v = box(d)[1].get(str(d))
        r = (auc.index(d) or {}).get('ix', {}).get(i) if v is None else None
        if r and r[7]:
            v = r[3] // 100
        if v is None and _auready(d):
            need.append(d)
        out[d] = v

    def one(d):
        try:
            v = tdx.auction_vol(mk, i[2:], d)
            if v is None and d == _bj():
                v = next((z[2] for z in reversed(_auticks(i, d)) if z[2] > 0), None)
            return d, v
        except Exception:
            return d, None
    new = {}
    for d, v in _pool.map(one, need):
        out[d] = v
        if v is not None:
            new.setdefault(str(d)[:4], {})[str(d)] = v
    for v in new.values():
        k, mo = box(next(iter(v)))
        with _mlock:
            mo.update(v)
            cput(k, dict(mo))
    return out


def minutes_many(i, dates):
    """{日期: 分时}；那天没有是 []，没取到（网络不通）是 None，以后还要再取。"""
    return dict(zip(dates, _pool.map(lambda d: _quiet(i, d), dates)))


def _quiet(i, d):
    try:
        return minute(i, d)
    except Exception:
        return None


# ---------- 板块 ----------
def industries():
    """{行业代码: (名称, [id])}，用于龙头题。"""
    r = {}
    b = os.path.join(TDX, 'T0002', 'hq_cache')
    nm = {}
    try:
        for l in open(os.path.join(b, 'tdxzs.cfg'), encoding='gbk', errors='ignore'):
            p = l.strip().split('|')
            if len(p) > 5 and p[5].startswith('T'):
                nm[p[5]] = p[0]
        for l in open(os.path.join(b, 'tdxhy.cfg'), encoding='gbk', errors='ignore'):
            p = l.strip().split('|')
            if len(p) > 2 and len(p[2]) >= 5:
                r.setdefault(p[2][:5], []).append({'0': 'sz', '1': 'sh', '2': 'bj'}.get(p[0], '') + p[1])
    except OSError:
        pass
    return {k: (nm.get(k, k), v) for k, v in r.items()}
