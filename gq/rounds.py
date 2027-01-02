"""一局训练：开局、推进、下单、结算。未来的K线只留在这里，推进一根才发一根。"""
import os, time, uuid, random, threading, bisect, datetime as dt
from . import data as D, pick as P, db, stats
from .engine import Book, Reject, r2

FULL = 9999          # sub 等于它表示这一根已经走完
AUFROM = '202508'     # 2025-07-22 起每天有完整的集合竞价明细
DAY = 240            # 股票一天 240 分钟；期货按品种，另算
LIVE = {}


KEEP = 3 if D.SMALL else 300 if os.environ.get('GQ_WEB') else 0   # 内存里最多留几局：手机 3 局，网页版大家合起来 300 局，电脑不限


def _keep(r):
    """超过 KEEP 就把最早的放掉，存档里都有，用到再读。"""
    r.owner = db.who()
    LIVE.pop(r.id, None)
    LIVE[r.id] = r
    if KEEP:
        for k in [k for k, z in list(LIVE.items()) if z.acc and k != r.id][:-(KEEP - 1)]:
            LIVE.pop(k, None)
_lock = threading.RLock()

A_ENTRY = {   # 名称, 根数, 选题条件
    'spec': ('指定训练', 150, 'spec'), 'blind': ('双盲训练', 150, 'any'), 'random': ('随机训练', 150, 'any'), 'naked': ('裸K训练', 150, 'any'),
    'zt': ('涨停训练', 150, 'zt'), 'first': ('首板训练', 100, 'first'), 'lian': ('连板训练', 150, 'lian'), 'up': ('上涨趋势', 100, 'up'),
    'dn': ('下跌趋势', 100, 'dn'), 'dt': ('跌停训练', 150, 'dt'), 'ldt': ('连续跌停训练', 150, 'ldt'), 'vp': ('量价训练', 150, 'vp'),
    'fs': ('分时训练', 1, 'any'), 'hot': ('强势训练', 150, 'hot'),
    'fanbao': ('断板反包训练', 60, 'fanbao'), 'qiang': ('集合竞价抢筹训练', 20, 'qiang'), 'rzq': ('集合竞价弱转强训练', 20, 'rzq'),
    'dragon': ('龙头战法训练', 60, 'dragon'), 'ultra': ('超短线训练', 10, 'ultra'), 'daban': ('打板训练', 20, 'daban'),
    'erban': ('一进二训练', 10, 'erban'), 'fanhe': ('反核训练', 10, 'fanhe'), 'zhaban': ('炸板次日训练', 20, 'zhaban'), 'hui': ('龙回头训练', 30, 'hui'),
    'tupo': ('放量突破训练', 60, 'tupo'), 'cai': ('缩量回踩训练', 60, 'cai'), 'di': ('底部放量训练', 60, 'di'), 'chaodi': ('超跌抄底训练', 60, 'chaodi'),
    'gao': ('高位长阴训练', 60, 'gao'), 'heng': ('横盘变盘训练', 100, 'heng'), 'xin': ('次新股训练', 60, 'xin'), 'zuot': ('做T训练', 5, 'zuot'),
    'yao': ('妖股龙头训练', 40, 'yao')}
B_ENTRY = {'blind': ('双盲训练', 'A', 150), 'zt': ('涨停训练', 'A', 50), 'index': ('指数训练', 'I', 150), 'fut': ('期货训练', 'F', 50),
           'hk': ('港股训练', 'H', 150), 'us': ('美股训练', 'U', 150), 'cb': ('可转债训练', 'C', 50), 'etf': ('ETF训练', 'E', 150),
           'spec': ('指定训练', None, 150), 'signal': ('K线回测', 'A', 50), 'pred': ('随机选股', 'A', 50), 'quiz': ('去练习', 'A', 150)}


def _d(n):
    return dt.date(n // 10000, n // 100 % 100, n % 100)


class Round:
    # ---------- 开局 ----------
    @classmethod
    def new(cls, mode, entry, cfg, acc):
        self = cls()
        self.id = uuid.uuid4().hex[:12]
        self.mode, self.entry, self.cfg, self.acc = mode, entry, cfg, acc['id'] if acc else 0
        self.t0 = time.time()
        self.lock = threading.RLock()
        kind = cfg.get('kind') or 'A'
        if mode == 'A':
            title, n, cond = A_ENTRY[entry]
            if kind == 'F':
                n = 100
            title = {'A': 'A股', 'I': '沪深指数', 'F': '期货加权'}.get(kind, D.KINDS.get(kind, '')) + '-' + title
        else:
            title, k2, n = B_ENTRY[entry]
            kind = k2 or kind
            cond = 'touch' if entry == 'zt' and cfg.get('touch') else 'zt' if entry == 'zt' else 'any'
        if str(cfg.get('n') or '').lower() == 'max':
            cfg['n'] = 'max'
        elif cfg.get('n'):
            n = max(1, min(int(cfg['n']), 5000))
        if cond in P.STOCK:
            if kind != 'A':
                raise P.NoPick('这个训练只有沪深A股')
            if cond == 'daban':                          # 每次触板都停下来，下一步再揭晓
                cfg['touch'], cfg['tf'] = True, 'd'
            elif cfg.get('tf') not in ('d', 'm'):
                cfg['tf'] = 'd'
            if cond in P.OPEN:
                cfg['openstep'] = False
            if cond == 'zuot':                           # 手里先有底仓，按分钟走，T+1
                cfg['tf'], cfg['t1'] = 'm', True
        self.title, self.kind = title, kind
        self.tf = cfg.get('tf') or 'd'
        if entry == 'fs':
            self.tf, n = 'm', 1
        has = any(cfg.get(q) for q in ('from', 'to', 'era', 'date'))
        if kind in 'HUC' or kind == 'F' and self.tf != 'm':
            self.tf = 'd'
        if kind in 'HUFI':
            cfg['ban'] = cfg['t1'] = False
        if kind == 'F' and self.tf == 'm':
            f0 = D.fmin_from()
            cfg = dict(cfg)
            cfg['from'] = str(max(f0, int(str(cfg.get('from') or '0').replace('-', '')[:8].ljust(8, '0'))))
            if cfg.get('date') and int(str(cfg['date']).replace('-', '')) < f0:
                raise P.NoPick('期货分时最早只到 %s，开始日期请选在这之后' % _d(f0))
        elif self.tf != 'd' and not cfg.get('from') and not cfg.get('sid'):
            cfg = dict(cfg)
            cfg['from'] = '20120101'
        real = bool(cfg.get('real')) and kind == 'A' and mode == 'A' and not cfg.get('levon') and entry != 'naked'
        if real:                                         # 真实交易规则：T+1、涨跌停、整手、真实税费
            cfg['t1'] = cfg['ban'] = True
        rich = float(cfg.get('bal') or (acc['bal'] if acc else 10000)) * min(1, max(.01, float(cfg.get('ratio') or 100) / 100))

        def poor(s, x):                                  # 连一手都买不起
            p = s.bars[x].c * (s.factor[x] if cfg.get('adj') == 'hfq' else 1)
            return real and p * (200 if s.meta['id'][:5] == 'sh688' else 100) * 1.12 + 5 > rich

        def pick(c):
            for _ in range(15):
                s, x = P.pick(kind, cond, need, c)
                if not poor(s, x):
                    return s, x
            raise P.NoPick('账户的钱连一手都买不起，请先重置资金，或者关掉「真实交易规则」')
        auf = kind in 'AE' and cfg.get('auf') and not has       # 优先抽有完整集合竞价的日子
        need = {'5': max(2, (n + 47) // 48 + 1), '60': max(2, (n + 3) // 4 + 1)}.get(self.tf, n)
        if cfg.get('date'):                              # 指定股票 + 起点
            m = D.universe().get(cfg.get('sid'))
            if not m:
                raise P.NoPick('请先选一只股票')
            self.kind = kind = m['kind']
            s = D.series(m['id'])
            x = bisect.bisect_left([b.date for b in s.bars], int(str(cfg['date']).replace('-', '')))
            x = min(max(x, 1), len(s.bars) - 2)
            if cfg.get('until'):
                e = bisect.bisect_right([b.date for b in s.bars], int(str(cfg['until']).replace('-', ''))) - 1
                need = n = max(1, e - x)
            if cfg.get('n') in ('max', 'MAX') or x + need >= len(s.bars):
                need = len(s.bars) - 1 - x
                n = need if self.tf in 'dm' else n
        else:
            for k in range(6):
                try:
                    s, x = pick(dict(cfg, **{'from': AUFROM}) if auf else cfg)
                except P.NoPick:
                    if not auf:
                        raise
                    auf = False
                    s, x = pick(cfg)
                if self.tf == 'd' and cond not in P.OPEN:
                    break
                if len(D.minutes_many(s.meta['id'], [s.bars[x + 1].date])[s.bars[x + 1].date] or []):
                    break
            else:
                raise P.NoPick('这几次抽到的品种都没有历史分时，请再试一次')
            if cfg.get('n') == 'max' and self.tf in 'dm':          # 不限根数：一直走到最新
                n = need = len(s.bars) - 1 - x
        self._build(s, x, n, need)
        lev = float(cfg.get('lev') or 1)
        on = bool(cfg.get('levon')) or mode == 'B' and kind == 'F'
        lim = (5, 20) if mode == 'B' and kind == 'F' else (1, 25)
        if on and not lim[0] <= lev <= lim[1]:
            raise Reject('杠杆倍数要在 %d 到 %d 之间' % lim)
        fee = float(cfg.get('fee', 0.03)) / 100
        bal = float(cfg.get('bal') or (acc['bal'] if acc else 10000))
        ratio = min(1, max(.01, float(cfg.get('ratio') or 100) / 100))
        self.total, self.idle, self.call = bal, 0.0, False
        if mode == 'B':                                  # B 规则：只拿出一部分进场，其余不动
            self.idle = bal * (1 - ratio)
            bal, ratio = bal * ratio, 1
        self.book = Book(bal, dict(call=mode == 'B', lev=lev if on else 1, short=on and (mode == 'A' or kind == 'F'), fee=fee, levfee=float(cfg.get('levfee', cfg.get('fee', 0.03))) / 100,
                                   mm=float(cfg.get('mm') or 50) / 100, frac=mode == 'B', t1=bool(cfg.get('t1')) and kind in 'A', ban=bool(cfg.get('ban')),
                                   tp=float(cfg.get('tp') or 0) / 100, sl=abs(float(cfg.get('sl') or 0)) / 100, trail=cfg.get('trail') or '',
                                   autosell=int(cfg.get('autosell') or 0), dp=3 if kind in 'EC' or entry == 'naked' else 2, ratio=ratio, **(dict(real=True, step=100, least=200 if self.sid[:5] == 'sh688' else 0) if real else {})))
        self.i, self.sub, self.done, self.res, self.note = self.s, FULL, False, None, ''
        if cond in ('touch', 'daban'):
            self.sub = 'touch'
        self.book.price = self._bar(self.i)[0][3]
        if real and self.book.maxopen() < 1:
            raise P.NoPick('账户的钱连一手都买不起，请换一只便宜的，或者关掉「真实交易规则」')
        if mode == 'A' and kind in 'FI' and bal * self.book.cfg['lev'] < self.book.price * 10:
            self.book.cfg['step'] = .01                  # 点位上万的指数、期货，本金连一份都买不起，改成可以买零点几份
        self._lim()
        if cond == 'zuot':
            self.book.t = self.i
            q = self.book.floor(self.book.maxopen() * min(.9, max(.1, float(cfg.get('pos') or 50) / 100)))
            if q < max(1, self.book.cfg['least']):
                raise P.NoPick('账户的钱不够买这只股票的底仓，请再点一次')
            self.book.open(1, q)
            self.book.fills[-1]['why'] = '开局底仓'
        self.book.curve.append([self.i, r2(self.book.equity)])
        if self.tf == 'm':
            self._fetch(self.i - 1, self.i + 3)
            if entry == 'fs':
                self.step('min', 0)
        if cond in P.OPEN:                               # 停在信号当天开盘：只看得到竞价和开盘价
            self.step('min', 0)
        self.save(True)
        _keep(self)
        return self

    def _build(self, s, x, n, need):
        c, sid = self.cfg, s.meta['id']
        if self.kind == 'A':
            D.top10(sid, 0)                                  # 先在后台取，算筹码衰减系数用
        pre = max(60, min(int(c.get('pre') or (800 if self.mode == 'A' else 500 if self.kind == 'F' else 750)), 5000))
        a = 0 if c.get('allpre') else max(0, x - pre)
        z = min(len(s.bars) - 1, x + need)
        base = 1.0 if c.get('adj') == 'hfq' else s.factor[x]      # 前复权以开局日为基准，不受未来分红影响
        k = c.get('mult') or 1.0
        if self.entry == 'naked':
            k = 100.0 / (s.bars[x].c * s.factor[x] / base)
        dp = 3 if self.kind in 'EC' or self.entry == 'naked' else 2
        if self.kind in 'FIHU' and s.bars[x].c > 1000 and self.entry != 'naked':
            dp = 2
        if self.kind == 'F' and s.bars[x].c < 200:
            dp = 3                                       # 国债期货跳动到 0.005
        self.dp, self.sid, self.name, self.code, self.k = dp, sid, s.meta['name'], s.meta['code'], k
        idx = {}
        if self.kind in 'AEC':
            try:
                idx = self._idx(c.get('idx'))
            except Exception:
                pass
        i0 = idx.get(s.bars[x].date) or next((idx[b.date] for b in s.bars[a:z + 1] if b.date in idx), 1)
        rows, dates = [], []
        for y in range(a, z + 1):
            b = s.bars[y]
            f = s.factor[y] / base * k
            l = s.limit[y]
            lf = [D.rnd(l[0] * f, dp), D.rnd(l[1] * f, dp)] if l else None
            fl = 1 if D.is_up(s, y) else 2 if D.is_down(s, y) else 0
            hid = self.entry == 'naked' or c.get('mult')
            rows.append(dict(p=[D.rnd(b.o * f, dp), D.rnd(b.h * f, dp), D.rnd(b.l * f, dp), D.rnd(b.c * f, dp)], v=round(b.v), a=0 if hid else round(b.amt),
                             t=round(b.v / s.shares[y] * 100, 2) if s.shares[y] else 0, m=0 if hid else round(b.c * s.shares[y]), l=lf, f=fl,
                             x=s.label[y] if not hid else ('除权' if s.label[y] else ''), h=s.halt[y], i=round(idx.get(b.date, 0) / i0 * 1000, 2), r=D.rnd(s.ref[y] * f, dp), k=f))
            dates.append(b.date)
        self.s = x - a
        if self.tf in ('5', '60'):
            rows, dates = self._intrabars(rows, dates, self.s, 5 if self.tf == '5' else 60, pre)
        self.rows, self.dates = rows, dates
        self.n = min(n, len(rows) - 1 - self.s)
        self.end = self.s + self.n
        self._keys()
        self.mins, self.tt, self.au = {}, {}, {}

    @staticmethod
    def _idx(i):
        i = i if i in dict(D.INDEXES) else 'sh000001'
        return {b.date: b.c for b in D.daily_safe(i)}

    def setidx(self, i):
        """换一个叠加的指数；以开局那天为 1000 点，不给出真实点位。"""
        self.cfg['idx'] = i if i in dict(D.INDEXES) else 'sh000001'
        if self.kind not in 'AEC':
            return
        idx = self._idx(i)
        i0 = idx.get(self.dates[self.s]) or next((idx[d] for d in self.dates if d in idx), 1)
        w, last, day = {'5': 5, '60': 60}.get(self.tf), 0, None
        for y, d in enumerate(self.dates):
            v = round(idx.get(d, 0) / i0 * 1000, 2)
            if w and self.rows[y].get('tm') != DAY:      # 当天没收盘：只给前一天的
                v = last
            self.rows[y] = dict(self.rows[y], i=v)
            if not w or self.rows[y].get('tm') == DAY:
                last = v
        if self.acc:
            db.run('update active set fixed=? where id=?', db.J({k: getattr(self, k) for k in self.FX}), self.id)

    def _intrabars(self, rows, dates, s, w, pre):
        """用每分钟价格合成 5 分钟 / 1 小时K线。"""
        per = DAY // w
        lo = max(0, s - min(pre, 1000) // per - 1)
        ms = D.minutes_many(self.sid, dates[lo:])
        R, T, ns = [], [], 0
        for y in range(lo, len(rows)):
            m = ms.get(dates[y])
            r = rows[y]
            if m is None and y >= s:
                raise P.NoPick('分时没有取到：连不上行情服务器，请检查网络后再试')
            if not m:
                if y > s:
                    break
                continue
            ps = [z[0] * r['k'] for z in m]
            ps[-1] = r['p'][3]
            last = r['p'][0]
            for j in range(per):
                seg = [last] + ps[j * w:j * w + w]
                o = seg[0] if j == 0 else ps[j * w - 1]
                R.append(dict(r, p=[D.rnd(z, self.dp) for z in (o, max(seg), min(seg), seg[-1])], v=sum(z[1] for z in m[j * w:j * w + w]), a=0, t=0, m=round(r['m'] * seg[-1] / r['p'][3]) if r['p'][3] else 0,
                              i=r['i'] if j == per - 1 else rows[y - 1]['i'] if y else 0, x=r['x'] if j == 0 else '', h=r['h'] if j == 0 else 0, f=0, tm=(j + 1) * w))
                T.append(dates[y])
                last = seg[-1]
            if y == s:
                ns = len(R) - 1
        if not ns or ns >= len(R) - 2:
            raise P.NoPick('这段行情没有历史分时，请换一段')
        self.s = ns
        return R, T

    def _keys(self):
        """周期分组编号：前端合成周/月/季/年K线用，只给编号不给日期。"""
        K, d0, last, day = [], _d(self.dates[0]), None, -1
        w0 = d0 - dt.timedelta(days=d0.weekday())
        for n in self.dates:
            if n != last:
                day += 1
                last = n
            x = _d(n)
            m = (x.year - d0.year) * 12 + x.month - d0.month
            K.append([day, (x - w0).days // 7, m, (x.year * 4 + (x.month - 1) // 3) - (d0.year * 4 + (d0.month - 1) // 3), x.year - d0.year, x.day])
        self.keys = K

    # ---------- 分时 ----------
    def _fetch(self, a, b):
        ys = [y for y in range(max(0, a), min(len(self.rows), b)) if y not in self.mins]
        if ys:
            r = D.minutes_many(self.sid, [self.dates[y] for y in ys])
            for y in ys:
                m = r.get(self.dates[y])
                if m is None:                            # 网络不通，不能当成这天没有
                    continue
                if m:
                    q = self.rows[y]
                    self.tt[y] = [z[2] for z in m] if self.kind == 'F' else None
                    m = [[D.rnd(z[0] * q['k'], self.dp + (1 if self.kind == 'I' else 0)), z[1]] for z in m]
                    m[-1][0] = q['p'][3]
                self.mins[y] = m

    def _auct(self, y):
        if y not in self.au:
            try:
                a = D.auction(self.sid, self.dates[y])
            except Exception:
                return None
            q = self.rows[y]
            self.au[y] = [[x, D.rnd(p * q['k'], self.dp + (1 if self.kind == 'I' else 0)), *v] for x, p, *v in a]
        return self.au[y]

    def closing(self, y):
        """收盘竞价：只给已经走完的那天。"""
        if self.tf in ('5', '60') or not 0 <= y <= self.i or y == self.i and self.sub != FULL:
            return None
        q = self.rows[y]
        return [[t, D.rnd(p * q['k'], self.dp), *v] for t, p, *v in D.closing(self.sid, self.dates[y])]

    def sides(self, y):
        if self.kind not in 'AEC' or self.tf in ('5', '60') or not 0 <= y <= self.i:
            return None
        k = 240 if y < self.i or self.sub == FULL else self._tk(y) if self.sub == 'touch' else self.sub
        m = D.sides(self.sid, self.dates[y]) if k is not None else []
        return [sum(z[0] for z in m[:k]), sum(z[1] for z in m[:k])] if m else None

    def ticks(self, y):
        """分笔成交：到眼前这一分钟为止最近的 40 笔 [[时分, 展示价, 手, 0 主动买 1 主动卖 2 不明]]；没有是 None。"""
        if self.kind not in 'AEC' or self.tf in ('5', '60') or not 0 <= y <= self.i:
            return None
        k = 240 if y < self.i or self.sub == FULL else self._tk(y) if self.sub == 'touch' else self.sub
        if not k:
            return [] if k == 0 else None
        f, out = self.rows[y]['k'], []
        for m, p, v, a in reversed(D.ticks(self.sid, self.dates[y])):
            if m < k:
                out.append([m, D.rnd(p * f, self.dp), v, a])
                if len(out) == 40:
                    break
        return out[::-1] or None

    def sealday(self, y):
        """能不能看第 y 根那天的封单：是全天的数，只给已经收盘的日子。能看是 (品种, 日期)。"""
        if self.kind != 'A' or self.tf in ('5', '60') or not 0 <= y <= self.i or y == self.i and self.sub != FULL:
            return None
        return self.sid, self.dates[y]

    def _decay(self, t):
        """筹码的历史换手衰减系数 = 1 / (1 - 十大流通股东占流通股比例)；从公告那天起才用。[[第几根, 系数, 合计持股, 流通A股]]"""
        if t is None:
            return None
        r, y, s = [], 0, D.series(self.sid)
        ds, sh = [b.date for b in s.bars], s.shares
        for a, e, h, q in t:
            y = bisect.bisect_left(self.dates, a)
            if y >= len(self.dates):
                break
            j = bisect.bisect_right(ds, e) - 1
            fl = h / q * 100 if q else sh[j] if j >= 0 else 0
            if fl <= 0:
                continue
            x = [y, round(1 / (1 - min(.98, h / fl)), 4), h, round(fl)]
            if r and r[-1][0] == y:
                r.pop()
            r.append(x)
        return r

    def _facts(self, last):
        """公式要的公司资料：上市天数算到眼前这根，总股本只给已经发生的变动；带得出是哪只股票的文字只在名称公开时给。"""
        if self.kind != 'A':
            return {}
        p = D.profile(self.sid)
        if getattr(self, 'zg', None) is None:
            self.zg, ev = [], sorted((e['date'], e['zong']) for e in D.events(self.sid) if e.get('zong'))
            j, z = 0, 0
            for y, d in enumerate(self.dates):
                while j < len(ev) and ev[j][0] <= d:
                    z = ev[j][1]
                    j += 1
                if z and (not self.zg or self.zg[-1][1] != z * 1e4):
                    self.zg.append([y, z * 1e4])
        if getattr(self, 'ck', None) is None:
            self.ck, self.ckw = self._decay(D.top10(self.sid, 0 if getattr(self, 'ckw', 0) else .2)), 1
        r = dict(ck=[z for z in self.ck or [] if z[0] <= last], ff=D.free_shares(self.sid), lt=p.get('lt', 0), zg=[z for z in self.zg if z[0] <= last])
        if p.get('ss', 0) > 19000000:
            r['age'] = max(0, (_d(self.dates[last]) - _d(p['ss'])).days)
        if self.known:
            r.update(dy=p.get('dy', ''), gn=' '.join(p.get('gn', [])), zy=p.get('zy', ''), dw=p.get('dw', ''))
        return r

    def _need(self, y):
        """要用第 y 根的分时；网络不通就停在原地，不能把这天当成没有分时直接走完。"""
        self._fetch(y, y + 4)
        if y not in self.mins and y < len(self.rows):
            self._fetch(y, y + 1)
            if y not in self.mins:
                raise Reject('分时没有取到：连不上行情服务器，请检查网络后再点一次')

    def _tk(self, y):
        """首次触板时走过了几分钟；没有分时或分钟里看不出来就是 None。"""
        if y not in self.mins:
            self._fetch(y, y + 1)
        m, r = self.mins.get(y) or [], self.rows[y]
        u = r['l'][0]
        k = next((j + 1 for j, z in enumerate(m) if z[0] >= u - 1e-6), None)
        if k is None and m and r['p'][1] >= u - 1e-6:    # 只在一分钟里面碰了一下，每分钟的收盘看不出来：算最接近的那一分钟
            k = max(range(len(m)), key=lambda j: m[j][0]) + 1
        return k

    def day_mins(self, y, auct=True):
        if self.kind in 'HU' or self.kind == 'F' and self.tf != 'm' or self.tf in ('5', '60') or not 0 <= y <= self.i:
            return None
        self._fetch(y, y + 1)
        if y not in self.mins:
            raise Reject('分时没有取到：连不上行情服务器')
        m = self.mins.get(y) or []
        n = len(m)
        if y == self.i and self.sub != FULL:
            k = self._tk(y) if self.sub == 'touch' else self.sub
            if k is None:
                return None
            m = m[:k]
        return dict(i=y, pre=self.rows[y]['r'], open=self.rows[y]['p'][0], m=m, l=self.rows[y]['l'], n=n, tt=self.tt.get(y), au=self._auct(y) if auct else None)

    def _bar(self, y):
        """当前可见的那一根：没走完就只给已经走过的部分。"""
        r = self.rows[y]
        p, v = r['p'], r['v']
        if y == self.i and self.sub != FULL:
            if self.sub == 0:
                return [p[0]] * 4, 0
            if self.sub == 'touch':
                u, k = r['l'][0], self._tk(y)
                m = (self.mins.get(y) or [])[:k]
                lo = min([p[0]] + [z[0] for z in m]) if k is not None else p[0]           # 分钟里看不出何时触板：只用已知的开盘价，不编一个没成交过的最低
                return [p[0], u, lo, u], round(sum(z[1] for z in m)) if k is not None else self.rows[y - 1]['v'] // 3 if y else 0
            m = (self.mins.get(y) or [])[:self.sub]
            ps = [z[0] for z in m] or [self.book.price or p[0]]
            return [p[0], max([p[0]] + ps), min([p[0]] + ps), ps[-1]], sum(z[1] for z in m)
        return p, v

    def _amt(self, y, price, v):
        got, a = 0, 0.0
        for z in self.mins.get(y) or []:
            if got >= v:
                break
            got += z[1]
            a += z[0] * z[1]
        return a if got else price * v

    def _lim(self):
        l = self.rows[self.i]['l'] or [None, None]
        self.book.up, self.book.down = l
        self.book.cfg['tax'] = .0005 if self.dates[self.i] >= 20230828 else .001

    # ---------- 推进 ----------
    @property
    def left(self):
        return self.end - self.i

    @property
    def over(self):
        return self.i >= self.end and self.sub == FULL

    def _feed(self, p, count, trail=True):
        l = self.rows[self.i]['l'] or [None, None]
        self.book.t = self.i
        self.book.feed(*p, up=l[0], down=l[1], count=count, trail=trail)

    def _enter(self):
        """进入下一根。"""
        self.i += 1
        if self.keys[self.i][0] != self.keys[self.i - 1][0]:
            self.book.newday()

    play = False                                         # 日线局切到分时后按分钟走过

    @property
    def part(self):
        return isinstance(self.sub, int) and self.sub != FULL

    def bymin(self, unit):
        """这一步是不是按分钟走：日线(分时)局总是；日线局在分时图上播放，或把播到一半的那天走完。"""
        if self.tf == 'm':
            return True
        if self.tf != 'd':
            return False
        if unit in ('min', 'day'):
            if self.kind not in 'AIEC':
                raise Reject('这个品种没有分时，不能按分钟播放')
            self.play = True
            return True
        return self.play and self.part

    def step(self, unit='bar', k=1):
        """bar 一根；min k 分钟；day 走完今天；w/m/q/y 走完所选周期。返回是否发生强平。"""
        if self.done:
            raise Reject('这一局已经结算')
        if self.over:
            raise Reject('没有更多数据了，请结算')
        self.book.see = None
        if self.call:
            raise Reject('保证金不够，请先补充或结束')
        liq = False
        if self.sub == 'touch' and unit in ('min', 'day') and self._tk(self.i):
            self.sub, self.play = self._tk(self.i), True     # 从触板那一分钟接着播
            if self.sub >= len(self.mins[self.i]):
                self.sub = 'touch'
        if self.sub == 'touch':
            p = self._rest()
            self.sub = FULL
            self._feed(p, self.i > self.s)
            self._chk()
            self.save()
            return self.book.liq
        if unit in 'wmqy' and unit != 'min' and len(unit) == 1:
            j = dict(w=1, m=2, q=3, y=4)[unit]
            key = self.keys[self.i + 1][j] if self.i < self.end and self.sub == FULL else self.keys[self.i][j]
            while not self.over and (self.sub != FULL or self.i < self.end and self.keys[self.i + 1][j] == key):
                self._one()
                liq |= self.book.liq
                if liq or self._chk():
                    break
        elif self.bymin(unit):
            if self.sub != FULL:                         # 日线局：开盘价停过，或重开程序后接着播
                self._need(self.i)
                if not self.mins.get(self.i):
                    self.sub = FULL
                    self._feed(self.rows[self.i]['p'], True)
                    self._chk()
                    self.save()
                    return self.book.liq
            if self.sub == FULL:
                self._need(self.i + 1)
                self._enter()
                self.sub = 0
                p = self.rows[self.i]['p'][0]
                if self.mins.get(self.i):
                    self._feed([p] * 4, False, False)
                    liq = self.book.liq
                    k -= 1
                else:                                    # 这天没有分时：直接走完
                    self.sub = FULL
                    self._feed(self.rows[self.i]['p'], True)
                    self.save()
                    return self.book.liq
            k = FULL if unit in ('day', 'bar') else max(0, int(k))
            while k > 0 and self.sub < FULL:
                x = self.mins[self.i][self.sub][0]
                self.sub += 1
                k -= 1
                if self.sub >= len(self.mins[self.i]):
                    self.sub = FULL
                y = self.book.price
                self._feed([y, max(x, y), min(x, y), x], self.sub == FULL and self.i > self.s, True)
                if self._chk():
                    break
                if self.book.liq:
                    liq = True
                    break
        else:
            for _ in range(max(1, int(k))):
                if self.over:
                    break
                self._one()
                liq |= self.book.liq
                if liq or self._chk() or self.sub == 'touch':
                    break
        self._chk()
        self.save()
        return liq

    def _chk(self):
        """B 规则实测：没有强平线，按收盘价算，保证金亏成负数就要求补充。"""
        if self.mode == 'B' and self.book.q and self.book.equity <= 0:
            self.call = True
        return self.call

    def topup(self, pct):
        if not self.call:
            raise Reject('现在不需要补充保证金')
        x = r2(self.total * float(pct) / 100)
        if x > self.idle + .01:
            raise Reject('未用资金不够')
        if self.book.equity + x <= 0:
            raise Reject('补充太少，保证金还是负的')
        self.idle -= min(x, self.idle)
        self.book.topup(x)
        self.call = False
        self.save()

    @property
    def canbuy(self):
        """B 规则：涨停时能不能买进。触板当时可以；封板后触板模式买不进，普通模式按概率。"""
        l = self.rows[self.i]['l']
        if not l or not self.cfg.get('ban') or self.book.price < l[0] - 1e-6 or self.sub == 'touch':
            return True
        if self.mode != 'B' or self.cfg.get('touch') or self.tf != 'd' or self.play and self.part:
            return False
        r = self.rows[self.i]['p']
        return r[2] < l[0] - 1e-6 and random.Random('%s-%d' % (self.id, self.i)).random() < P.RULES['touchp']

    def _rest(self):
        """当天剩下那段的开高低收：已经走过的高低点不能再拿来成交。"""
        p, u = self.rows[self.i]['p'], self.sub
        if u in (0, FULL):
            return p
        k, m, o = self._tk(self.i) if u == 'touch' else u, self.mins.get(self.i) or [], self.book.price
        if k is None or not m:                           # 分不清先后：只用眼前价和收盘价
            return [o, max(o, p[3]), min(o, p[3]), p[3]]
        a, b = [z[0] for z in m[:k]] + [p[0]], [z[0] for z in m[k:]] + [o, p[3]]
        # 每分钟只有收盘价：全天最高最低出现在后半段才用准确值
        return [o, p[1] if max(b) >= max(a) else max(b), p[2] if min(b) < min(a) else min(b), p[3]]

    def _one(self):
        if self.tf == 'm':
            if self.sub == FULL:
                self._enter()
                self._fetch(self.i, self.i + 4)
            p = self._rest()
            self.sub = FULL
            return self._feed(p, True)
        if self.cfg.get('openstep') and self.sub == FULL:
            self._enter()
            self.sub = 0
            return self._feed([self.rows[self.i]['p'][0]] * 4, False, False)
        if self.sub == FULL:
            self._enter()
            if self.cfg.get('touch') and self.kind == 'A' and self.tf == 'd':
                r = self.rows[self.i]
                if r['l'] and r['p'][1] >= r['l'][0] - 1e-6 > r['p'][0]:
                    self.sub = 'touch'
                    return self._feed(self._bar(self.i)[0], False, False)
        p = self._rest()
        self.sub = FULL
        self._feed(p, True)

    def back(self):
        if not self.cfg.get('back'):
            raise Reject('没有打开「回退K线」')
        if self.book.q:
            raise Reject('有持仓时不能回退')
        if self.i <= self.s and self.sub == FULL or self.sub == 'touch':
            raise Reject('已经是起点')
        if self.sub == FULL and self.cfg.get('openstep') and self.tf != 'm':
            self.sub = 0
        else:
            self.sub = FULL
            self.i -= 1
        b = self.book
        while len(b.curve) > 1 and b.curve[-1][0] > self.i:
            b.curve.pop()
        b.bars = max(0, self.i - self.s)
        b.day = self.keys[self.i][0] - self.keys[self.s][0]
        b.t = self.i
        b.price = self._bar(self.i)[0][3]
        self._lim()
        self.save()

    # ---------- 下单 ----------
    def order(self, a):
        if self.done:
            raise Reject('这一局已经结算')
        b, act = self.book, a.get('act')
        self._lim()
        b.t = self.i
        b.see = self.i if self.sub == FULL else self.i - 1       # 下单时最近一天已经收盘的是第几根
        if self.call:
            raise Reject('保证金不够，请先补充或结束')
        if (self.mode == 'B' or self.sub == 'touch') and self.canbuy:
            b.up = None
        n = len(b.fills)
        if act == 'open':
            b.open(int(a.get('side', 1)), a.get('qty') or b.maxopen())
        elif act == 'full':
            b.open(int(a.get('side', 1)), b.maxopen())
            b.layer = max(1, int(self.cfg.get('layers') or 1))
        elif act == 'target':
            n1 = max(1, int(self.cfg.get('layers') or 1))
            b.target(max(0, min(n1, int(a['k']))), n1, int(a.get('side') or 0))
        elif act == 'close':
            b.close(a.get('qty'))
        elif act == 'place':
            b.place(a['type'], int(a.get('side', 1)), a['price'], a.get('qty') or 0, bool(a.get('close')))
        elif act == 'protect':
            done = 0
            for t in ('tp', 'sl'):
                if a.get(t):
                    b.protect(t, a[t], a.get(t + 'q'))
                    done += 1
            if not done:
                raise Reject('请输入有效的触发价格或幅度')
        elif act == 'move':
            b.move(int(a['oid']), a['price'])
        elif act == 'cancel':
            b.cancel(a.get('oid'), a.get('type'))
        else:
            raise Reject('不认识的操作')
        self.save()
        return len(b.fills) - n

    # ---------- 结算 ----------
    def finish(self, how='close'):
        """how: close 平掉剩余仓位；drop 取消仓位（A 规则，开仓费也不计）。"""
        if self.done:
            return self.res
        b = self.book
        self._lim()
        if b.q:
            if how == 'drop':
                c = b.cur
                b.bal += c['fee'] - c['pnl']
                b.fees -= c['fee']
                b.q = b.avg = b.frozen = 0.0
                b.cur = None
                b.cancel()
            else:
                b.cancel()
                b._close(abs(b.q), b.price, '结算平仓', '本局结束')
        b.cancel()
        self.done = True
        c0 = self.rows[self.s]['p'][3]
        endc = self.rows[self.end]['p'][3] if self.mode == 'B' else b.price
        cy = b.cycles
        pnl = r2(sum(c['pnl'] for c in cy)) if self.mode == 'A' else r2(max(b.equity - b.start - b.added, -self.total))
        self.call = False
        inn = b.start + b.added
        self.res = dict(name=self.name, code=self.code, sid=self.sid, d0=self.dates[self.s], d1=self.dates[self.i if self.mode == 'A' else self.end], secs=round(time.time() - self.t0),
                        eq0=self.total, pnl=pnl, rate=pnl / inn if inn else 0, trate=pnl / self.total if self.total else 0, used=inn / self.total if self.total else 1, section=endc / c0 - 1, opens=len(cy) if self.mode == 'A' else b.opens,
                        wins=sum(c['pnl'] > 0 for c in cy), closes=len(cy), buy=r2(b.buyamt), sell=r2(b.sellamt), fees=r2(b.fees), left=self.left,
                        hold=b.hold, bars=b.bars, cycles=cy, lev=b.cfg['lev'], fills=b.fills, curve=b.curve, k=self.k)
        self.res['rid'], self.res['event'] = stats.record(self, self.res) if self.acc else (0, '')
        self.save()
        return self.res

    # ---------- 存档 ----------
    ST = ('i', 'sub', 'done', 'res', 'note', 'idle', 'call')
    FX = ('id', 'total', 'mode', 'entry', 'cfg', 'acc', 't0', 'title', 'kind', 'tf', 'dp', 'sid', 'name', 'code', 'k', 'rows', 'dates', 's', 'n', 'end')

    def save(self, first=False):
        if not self.acc:
            return
        st = db.J(dict({k: getattr(self, k) for k in self.ST}, book=self.book.dump()))
        info = db.J(dict(title=self.title, mode=self.mode, left=self.left, n=self.n, equity=r2(self.book.equity + self.idle), done=self.done, entry=self.entry))
        if first:
            db.run('insert or replace into active values(?,?,?,?,?,?)', self.id, self.acc, time.time(), info, db.J({k: getattr(self, k) for k in self.FX}), st)
            for r in db.q("select id from active order by updated desc limit -1 offset 30"):
                db.run('delete from active where id=?', r['id'])
                LIVE.pop(r['id'], None)
        else:
            db.run('update active set updated=?,info=?,state=? where id=?', time.time(), info, st, self.id)

    @classmethod
    def load(cls, rid):
        import json
        with _lock:
            z = LIVE.get(rid)
            if z is not None and getattr(z, 'owner', None) == db.who():     # 网页版：别人的局不给
                return z
            r = db.one('select * from active where id=?', rid)
            if not r:
                raise Reject('这一局已经不在了，请重新开局')
            self = cls()
            self.__dict__.update(json.loads(r['fixed']))
            st = json.loads(r['state'])
            self.book = Book.load(st.pop('book'))
            self.__dict__.update(st)
            self.lock = threading.RLock()
            self.mins, self.tt, self.au = {}, {}, {}
            if self.sub == DAY and self.kind != 'F':     # 旧存档
                self.sub = FULL
            self._keys()
            if self.tf == 'm' or self.part and self.sub:
                self.play = self.tf != 'm'
                self._fetch(self.i, self.i + 3)
            _keep(self)
            return self

    # ---------- 给前端 ----------
    @property
    def known(self):
        return self.done or not self.cfg.get('hide') and (self.entry == 'spec' and self.mode == 'A' or bool(self.cfg.get('known')))

    def bar(self, y, d):
        r = self.rows[y]
        p, v = self._bar(y)
        part = y == self.i and self.sub != FULL and not self.done
        f = r['v'] and v / r['v']
        w = self.keys[y]
        # 没走完的那天：市值按现价算，成交额按已走的分钟算，不能带出收盘价和全天均价
        cap = round(r['m'] * p[3] / r['p'][3]) if part and r['p'][3] else r['m']
        amt = r['a'] if not part else round(self._amt(y, p[3], v) / r['k']) if r['a'] else 0
        return [*p, v, amt, round(r['t'] * f, 2), cap, (1 if p[3] >= r['l'][0] - 1e-6 else 2 if p[3] <= r['l'][1] + 1e-6 else 0) if r['l'] and self.tf not in ('5', '60') else 0,
                r['x'], r['h'], w[0], w[1], w[2], w[3], w[4], w[5] if self.mode == 'B' or self.known else 0, 0 if part else r['i'], self.dates[y] if d else 0, r.get('tm', 0), r['r'], round((r.get('k') or 1) / (self.k or 1), 6)]

    def shut(self, have=0):
        """已经收盘的日子 → (收盘的有几根, {日期: 那天最后一根是第几根})，从第 have 根起。龙虎榜收盘后才公布，只给这些天。"""
        n = self.i + 1 if self.done or self.sub == FULL else self.i
        end = len(self.dates)
        return n, {self.dates[y]: y for y in range(max(0, have), n) if y + 1 >= end or self.dates[y + 1] != self.dates[y]}

    def view(self, have=0, full=False):
        kn = self.known
        last = len(self.rows) - 1 if self.done and full else self.i
        a = max(0, min(int(have), last))
        v = dict(idx=self.cfg.get('idx') or 'sh000001', id=self.id, mode=self.mode, entry=self.entry, title=self.title, kind=self.kind, tf=self.tf, dp=self.dp, s=self.s, i=self.i, n=self.n, left=self.left, sub=self.sub, over=self.over,
                 a=a, bars=[self.bar(y, kn) for y in range(a, last + 1)], rows=last + 1, book=self.book.view(), secs=round(time.time() - self.t0), done=self.done,
                 naked=self.entry == 'naked' and not self.done, idle=r2(self.idle), total=r2(self.total), call=self.call, canbuy=self.canbuy, lim=self.rows[self.i]['l'],
                 cfg={k: self.cfg.get(k) for k in ('back', 'skip', 'simple', 'samekey', 'openstep', 't1', 'ban', 'layers', 'autoback', 'thought', 'autoflat', 'quick', 'pushmode', 'speed', 'autojump', 'bydays', 'touch', 'levon', 'levels', 'trail', 'lev', 'tp', 'sl', 'pflat', 'phold', 'fee', 'real')})
        try:
            v['co'] = self._facts(last)
        except Exception:                                # 资料读不出来不能影响训练
            v['co'] = {}
        if self.tf == 'm' or self.play:
            try:
                v['day'] = self.day_mins(self.i)
            except Reject:                               # 网络不通：别的照常给，分时由界面再来取
                v['day'] = None
        if kn:
            v['name'], v['code'], v['sid'] = self.name, self.code, self.sid
            v['hy'] = D.industry(self.sid) if self.kind == 'A' else ''
        if self.done:
            v['res'] = self.res
        return v
