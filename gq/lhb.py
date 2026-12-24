"""龙虎榜：每只股票上过榜的日子、原因、买卖前五席位和金额，2004-06-25 起。
一只一条压缩存在 data/lhb.db。有全市场底子的（meta 里的 all）每天晚上补一次；没有的，用到哪只联网取哪只。
只存当天公布的内容。数据源里带的「上榜后几天涨跌」「席位成功率」是后来才知道的，不取，免得训练时漏出答案。"""
import datetime as dt
import json, os, re, sqlite3, threading, time, zlib
from urllib.parse import urlencode
from . import data as D

PATH = os.path.join(D.HOME, 'data', 'lhb.db')
FIRST, OUT = 20040625, 18 * 60 + 30                      # 最早一天；当天的榜晚上六点半以后取，才齐
URL = 'https://datacenter-web.eastmoney.com/api/data/v1/get?'
REP = (('RPT_DAILYBILLBOARD_DETAILSNEW', 'TRADE_ID,CHANGE_TYPE,SECUCODE', 'TRADE_ID,TRADE_DATE,SECUCODE,EXPLANATION,ACCUM_AMOUNT,BILLBOARD_BUY_AMT,BILLBOARD_SELL_AMT'),
       ('RPT_BILLBOARD_DAILYDETAILSBUY', 'TRADE_ID,OPERATEDEPT_CODE,BUY,SELL', 'TRADE_ID,TRADE_DATE,SECUCODE,OPERATEDEPT_NAME,BUY,SELL'),
       ('RPT_BILLBOARD_DAILYDETAILSSELL', 'TRADE_ID,OPERATEDEPT_CODE,BUY,SELL', 'TRADE_ID,TRADE_DATE,SECUCODE,OPERATEDEPT_NAME,BUY,SELL'))
_l, _c, _mem, _at = threading.RLock(), [None], {}, [0.0]


def con():
    if _c[0] is None:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        c = _c[0] = sqlite3.connect(PATH, check_same_thread=False, isolation_level=None)
        c.executescript('pragma journal_mode=wal; pragma synchronous=normal; create table if not exists s(sid text primary key, upto integer, z blob); create table if not exists meta(k text primary key, v integer);')
    return _c[0]


def whole():
    """全市场的底子补到了哪天，没有底子是 0。"""
    with _l:
        r = con().execute("select v from meta where k='all'").fetchone()
    return r[0] if r else 0


def _bj():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))


def out():
    """榜已经出齐的最近一天。"""
    n = _bj()
    return int((n if n.hour * 60 + n.minute >= OUT else n - dt.timedelta(days=1)).strftime('%Y%m%d'))


# ---------- 整理 ----------
def why(t):
    """上榜原因写短 → (几个字, 是几天合计的：1 当天，3 多天，0 异常期间)。"""
    t = t.replace('％', '%').replace('＊', '*')
    k = 0 if '严重异常' in t else 3 if re.search('连续|累计|最近|异常期间', t) else 1
    m = re.search(r'(\d+)(?:\.\d+)?%', t)
    p = m[1] + '%' if m else ''
    n = re.search(r'(?:连续|最近)([\d一二三四五十]+)个', t)
    n = {'三': '3', '十': '10'}.get(n[1], n[1]) if n else '3'
    dn = '跌幅' in t and '涨幅' not in t.replace('涨跌幅限制', '')
    if '融资买入' in t or '融券卖出' in t:
        s = '融资买入占比高' if '融资' in t else '融券卖出占比高'
    elif '次出现同' in t:
        s = '多次异动'
    elif '退市整理' in t:
        s, k = '退市整理期', 1
    elif '严重异常' in t:
        s = '严重异动'
    elif '换手' in t:
        s = '3天换手异常' if k == 3 else '换手' + p
    elif '振幅' in t:
        s = '振幅' + p
    elif re.search('涨跌幅偏离', t):
        s = n + '天涨跌异常'
    elif '涨幅' in t.replace('涨跌幅限制', '') or '跌幅' in t.replace('涨跌幅限制', ''):
        s = (n + '天累计' if k == 3 else '') + ('跌' if dn else '涨') + (('幅偏离' if '偏离' in t else '') + p or '停')
    elif '上市首日' in t:
        s = '上市首日'
    elif '无价格' in t:
        s = '无涨跌幅限制'
    else:
        s = '交易异常'
    return s, k


def kind(n):
    """席位名里官方直接写明的身份：j 机构 h 沪股通 s 深股通；营业部是空。"""
    return 'j' if n.startswith('机构') or '机构专用' in n else 'h' if n.startswith('沪股通') else 's' if n.startswith('深股通') else ''


def typ(n):
    """显示用的身份：官方写明的，加上外资券商 w（看券商名）。"""
    return kind(n) or ('w' if re.match('高盛|瑞银|摩根|瑞信|野村|大和证券|星展|汇丰前海|法巴|渣打', n) else '')


def sid(code):
    return code[-2:].lower() + code[:6]


def pack(bang, buy, sell):
    """三张表的行 → {品种: {日期: [一条榜]}}。同一天几个原因、席位完全一样的并成一条。
    榜：w 原因 d 几天合计 b 买入合计 s 卖出合计 a 总成交额 B 买方 [[席位, 买, 卖]] S 卖方"""
    side = ({}, {})
    for T, L in zip(side, (buy, sell)):
        for t, _, _, n, x, y in L:
            T.setdefault(str(t), []).append([n or '', round(x or 0), round(y or 0)])
    for T, k in zip(side, (1, 2)):
        for L in T.values():
            L.sort(key=lambda r: -r[k])
    O = {}
    for t, d, code, e, amt, b, s in bang:
        w, k = why(e or '')
        B, S = side[0].get(str(t), []), side[1].get(str(t), [])
        L = O.setdefault(sid(code), {}).setdefault(int(d), [])
        q = next((q for q in L if q['d'] == k and q['B'] == B and q['S'] == S), None)
        if q:
            if w not in q['w']:
                q['w'].append(w)
        else:
            L.append(dict(w=[w], d=k, b=round(b or 0), s=round(s or 0), a=round(amt or 0), B=B, S=S))
    for m in O.values():
        for L in m.values():
            L.sort(key=lambda q: q['d'] != 1)                # 当天的排在几天合计的前面
    return O


# ---------- 存取 ----------
def _load(i):
    with _l:
        r = con().execute('select upto,z from s where sid=?', (i,)).fetchone()
    return (r[0], {int(k): v for k, v in json.loads(zlib.decompress(r[1])).items()}) if r else (0, {})


def _store(i, m, upto):
    z = zlib.compress(json.dumps(m, ensure_ascii=False, separators=(',', ':')).encode(), 6)
    with _l:
        con().execute('insert or replace into s values(?,?,?)', (i, upto, z))
        _mem.pop(i, None)


def _rows(k, flt, cols=None):
    rep, srt, c0 = REP[k]
    cols = cols or c0
    C, R, p = cols.split(','), [], 1
    while True:
        j = json.loads(D.http(URL + urlencode(dict(reportName=rep, columns=cols, filter=flt, sortColumns=srt, sortTypes=','.join('1' * len(srt.split(','))), pageSize=500, pageNumber=p, source='WEB', client='WEB')), 'https://data.eastmoney.com/', timeout=20, tries=3))
        r = j.get('result')
        if not r:
            if j.get('code') == 9201:                        # 这段时间没有上榜
                return R
            raise D.DataError('龙虎榜没有取到：%s' % (j.get('message') or '没有响应'))
        for x in r['data'] or []:
            x['TRADE_DATE'] = int(x['TRADE_DATE'][:10].replace('-', ''))
            R.append([x.get(c) for c in C])
        if p >= (r.get('pages') or 0):
            return R
        p += 1


def _day(d):
    return '%d-%02d-%02d' % (d // 10000, d // 100 % 100, d % 100)


def _code(i):
    return i[2:] + '.' + i[:2].upper()


def of(i, need=0):
    """一只股票的全部榜 {日期: [榜]}；need 是要用到哪天，手上没有就联网补。取不到抛 DataError。"""
    need = min(need, out())
    with _l:
        if i in _mem and _mem[i][0] >= need:
            return _mem[i][1]
    upto, m = _load(i)
    upto = max(upto, whole())
    if upto < need:
        n = out()
        f = '(SECUCODE="%s")(TRADE_DATE>=\'%s\')(TRADE_DATE<=\'%s\')' % (_code(i), _day(max(upto, FIRST)), _day(n))      # 最后一天重取一遍，免得当时没出齐
        new = pack(*[_rows(k, f) for k in range(3)]).get(i, {})
        m = {**m, **new}
        upto = n
        _store(i, m, n)
    with _l:
        while len(_mem) > (8 if D.SMALL else 60):
            _mem.pop(next(iter(_mem)), None)
        _mem[i] = (upto, m)
    return m


def put(bang, buy, sell, upto):
    """并进全市场的底子，补到 upto 这天。"""
    for i, new in pack(bang, buy, sell).items():
        _store(i, {**_load(i)[1], **new}, upto)
    with _l:
        con().execute("insert or replace into meta values('all',?)", (upto,))
        _mem.clear()


def sync():
    """有全市场底子的：补到最近一天。返回补了没有。"""
    a, n = whole(), out()
    if not a or a >= n:
        return False
    if _day(a) < str(_bj().date() - dt.timedelta(days=400)):
        return False                                         # 隔得太久就不整批补了，用到哪只取哪只
    f = "(TRADE_DATE>='%s')(TRADE_DATE<='%s')" % (_day(a), _day(n))
    put(*[_rows(k, f) for k in range(3)], n)
    return True


def due():
    """有底子，并且该有的最近一天还没补上。"""
    return os.path.exists(PATH) and 0 < whole() < out()


def tick():
    """定时看一眼；没补成半小时后再试。"""
    if time.time() - _at[0] < 1800 or not due():
        return
    _at[0] = time.time()
    threading.Thread(target=_try, daemon=True).start()


def _try():
    try:
        sync()
    except Exception as e:
        print('龙虎榜：', e)


# ---------- 给训练 ----------
class Prof:
    """一次回复里用到的席位脾气，同一份只发一次；榜上每行带第几份。open：公开行情才给外号出处，训练里给了会露出年份。"""
    def __init__(self, open=False):
        self.L, self.at, self.open = [], {}, open

    def __call__(self, n, d):
        if kind(n):
            return []
        k = (n, d // 100)
        if k not in self.at:
            from . import seat
            p = seat.prof(n, d)
            if p and not self.open and p.get('src') not in (None, '自己填的'):
                p = dict(p, src='')
            self.at[k] = [len(self.L)] if p else []
            if p:
                self.L.append(p)
        return self.at[k]


def view(L, hid=False, d=0, P=None):
    """发给页面的样子。hid：价格换过基准的局，不给占成交额的比例，免得倒推出真实股价。d 上榜那天，P 收集席位脾气，按那天能知道的算。"""
    f = lambda S: [[n, a, b, typ(n)] + (P(n, d) if P else []) for n, a, b in S]
    return [dict(w=q['w'], d=q['d'], b=q['b'], s=q['s'], r=None if hid or not q['a'] else round((q['b'] - q['s']) / q['a'] * 100, 2), B=f(q['B']), S=f(q['S'])) for q in L]
