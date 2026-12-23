"""通达信自带指标：从本机 TCalc64.dll 里读出名称、分类、参数和公式（只读，不改动通达信）。
读到的内容缓存到 data/cache，通达信文件变了会自动重读；没装通达信或版本对不上就用上次的缓存。"""
import os, re, struct
from . import data as D

STEP = 5088            # 7.73 里每个指标记录的长度
P_TXT, P_PAR, P_OUT, P_LVL = 5049, 70, 2183, 4989
CATS = ['大势型', '超买超卖型', '趋势型', '能量型', '成交量型', '均线型', '图表型', '路径型', '停损型', '交易型', '神系', '龙系', '鬼系', '其他系', '特色型']
VER = 2


def _parse(b):
    pe = struct.unpack_from('<I', b, 60)[0]
    n, sz = struct.unpack_from('<H', b, pe + 6)[0], struct.unpack_from('<H', b, pe + 20)[0]
    base = struct.unpack_from('<Q', b, pe + 48)[0]
    sec = [struct.unpack_from('<IIII', b, pe + 24 + sz + 40 * k + 8) for k in range(n)]

    def text(p):
        return b[p:b.find(b'\0', p)].decode('gbk', 'replace')

    def at(va):
        for vs, v, rs, ro in sec:
            if v <= va - base < v + rs:
                return text(ro + va - base - v)

    def ok(p):
        return 0 < p < len(b) - STEP and re.fullmatch(r'[\w\-\u4e00-\u9fa5]{1,14}', text(p)) and b[p + 64] < len(CATS)

    a = b.find(b'KDJ\0' + b'\0' * 10 + '随机指标'.encode('gbk') + b'\0')
    if a < 0:
        return []
    while ok(a - STEP):
        a -= STEP
    out = []
    while ok(a):
        ptr = struct.unpack_from('<Q', b, a + P_TXT)[0]
        par = []
        for k in range(min(b[a + 69], 16)):
            q = a + P_PAR + 132 * k
            lo, hi, _, dv = struct.unpack_from('<4f', b, q + 16)
            par.append([text(q), round(lo, 4), round(hi, 4), round(dv, 4)])
        lv = [round(x, 3) for x in struct.unpack_from('<8f', b, a + P_LVL)]
        out.append(dict(n=text(a), d=text(a + 14), cat=CATS[b[a + 64]], main=b[a + 65] != 2, p=par, t=at(ptr) if ptr else None,
                        g=sorted({x for x in lv if x and abs(x) < 1e6})))
        a += STEP
    return out


def _help():
    try:
        with open(os.path.join(D.TDX, 'index.dat'), 'rb') as f:
            t = f.read().decode('gbk', 'replace')
    except OSError:
        return {}
    r = {}
    for k, v in re.findall(r'(?ms)^#ZB_(\S+)\s*\n(.*?)(?=^#|\Z)', t.replace('\r', '')):
        r.setdefault(k, v.strip())
    return r


def load():
    p = os.path.join(D.TDX, 'TCalc64.dll')
    old = D.cget('tdxind') or {}
    try:
        s = os.stat(p)
        key = [VER, p, s.st_size, int(s.st_mtime)]
        if old.get('key') == key:
            return old['rows']
        with open(p, 'rb') as f:
            rows = _parse(f.read())
        if len(rows) < 50 or not any(r['n'] == 'MACD' and r['t'] and 'EMA(' in r['t'] for r in rows):
            raise ValueError('没有认出指标表')
        h = _help()
        for r in rows:
            r['h'] = h.get(r['n']) or h.get(r['n'].split('-')[0], '')
        D.cput('tdxind', dict(key=key, rows=rows))
        return rows
    except (OSError, ValueError, struct.error, IndexError):
        return old.get('rows') or []


# ---------- 大盘、行业数据 ----------
AMO = ('sh000001', 'sz399001', 'sh000688', 'sz399006')
_c = {}


def _memo(k, f):
    if k not in _c:
        _c[k] = f()
    return _c[k]


def _breadth(i):
    """本机指数日线最后 4 个字节是当天的上涨、下跌家数。"""
    mk, code = i[:2], '999999' if i == 'sh000001' else i[2:]
    try:
        with open(os.path.join(D.TDX, 'vipdoc', mk, 'lday', mk + code + '.day'), 'rb') as f:
            b = f.read()
    except OSError:
        return {}
    return {x[0]: (x[7], x[8]) for x in struct.iter_unpack('<IIIIIfIHH', b[:len(b) // 32 * 32]) if x[7] + x[8]}


def _hymap():
    r, x = {}, {}
    try:
        with open(os.path.join(D.TDX, 'T0002', 'hq_cache', 'tdxzs3.cfg'), 'rb') as f:
            for s in f.read().decode('gbk', 'replace').splitlines():
                c = s.split('|')
                if len(c) > 5 and c[5].startswith('X') and c[1].startswith('881'):
                    x[c[5]] = c[1]
        with open(os.path.join(D.TDX, 'T0002', 'hq_cache', 'tdxhy.cfg'), 'rb') as f:
            for s in f.read().decode('gbk', 'replace').splitlines():
                c = s.split('|')
                if len(c) > 5:
                    q = next((x[c[5][:k]] for k in (7, 5, 3) if c[5][:k] in x), None)
                    if q:
                        r[{'0': 'sz', '1': 'sh', '2': 'bj'}.get(c[0], '') + c[1]] = 'sh' + q
    except OSError:
        pass
    return r


def rows(idx, sid=None):
    """{日期: [开高低收 量(手) 额 涨家数 跌家数 上证额 深证额 科创50额 创业板额 行业开高低收]}"""
    def build():
        am = [{b.date: b.amt for b in _memo('d' + i, lambda i=i: D.daily_safe(i))} for i in AMO]
        br = _breadth(idx)
        hy = {b.date: b for b in D.local_day(_memo('hy', _hymap).get(sid, 'sh000000'))} if sid else {}
        r = {}
        for b in _memo('d' + idx, lambda: D.daily_safe(idx)):
            u, w = br.get(b.date, (None, None))
            h = hy.get(b.date)
            r[b.date] = [round(b.o, 2), round(b.h, 2), round(b.l, 2), round(b.c, 2), round(b.v / 100), round(b.amt), u, w,
                         *[round(m[b.date]) if b.date in m else None for m in am], *([h.o, h.h, h.l, h.c] if h else [None] * 4)]
        return r
    k = 'r%s/%s' % (idx, sid)
    if len(_c) > 40:
        for z in [z for z in _c if z.startswith('r')]:
            del _c[z]
    return _memo(k, build)


def of_round(r, have):
    """训练中：只给已经走完的K线；没公开名称时指数点位归一化，行业不给。"""
    kn = r.known
    m = rows(r.cfg.get('idx') if r.cfg.get('idx') in dict(D.INDEXES) else 'sh000001', r.sid if kn else None)
    k = 1
    if not kn:
        q = m.get(r.dates[r.s]) or next((m[d] for d in r.dates if d in m), None)
        k = 1000 / q[3] if q else 1
    out = []
    from .rounds import FULL
    for y in range(max(0, have), r.i + 1):
        x = m.get(r.dates[y])
        if x and y == r.i and r.sub != FULL and not r.done:
            x = None
        out.append([*[round(z * k, 3) for z in x[:4]], *x[4:]] if x and k != 1 else x)
    return out
