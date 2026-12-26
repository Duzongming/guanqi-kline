"""撮合账本。A、B 两套规则共用，差别全部由 cfg 决定。价格都是「展示价」。"""
import math

DEF = dict(lev=1, fee=0.0003, levfee=0.0003, mm=0.5, frac=False, t1=False, ban=False, short=False,
           call=False, tp=0, sl=0, trail='', autosell=0, dp=2, ratio=1.0, step=1, real=False, tax=.0005, least=0)
# step：数量最小一档，期货和指数本金不够时用 0.01，真实规则下是 100 股一手；real：按真实 A 股收费；tax：印花税；least：一次最少买多少股
EPS = 1e-7


class Reject(Exception):
    """下单被拒，文字直接给用户看。"""


def r2(x):
    return math.floor(x * 100 + 0.5 + 1e-6) / 100 if x >= 0 else -r2(-x)


class Book:
    see = None                  # 下单时最近一天已经收盘的是第几根；空着就是上一根

    def __init__(self, bal, cfg=None):
        self.cfg = dict(DEF, **(cfg or {}))
        self.start = self.bal = float(bal)
        self.q = 0.0            # 正为多，负为空
        self.avg = 0.0
        self.frozen = 0.0       # T+1 冻结
        self.price = 0.0
        self.up = self.down = None
        self.t = 0              # 第几根
        self.day = 0            # 第几个交易日（T+1、持有天数用）
        self.oid = 0
        self.orders = []        # {id,type,side,price,qty,...}
        self.fills = []         # 明细
        self.cycles = []        # 开仓到清仓算一笔
        self.cur = None
        self.curve = []
        self.fees = self.buyamt = self.sellamt = 0.0
        self.opens = 0
        self.hold = self.bars = 0
        self.liq = False        # 本步发生过强平
        self.lock = self.ofee = 0.0   # B 规则：占用本金、开仓手续费
        self.layer = 0          # B 规则：已用几层仓
        self.added = 0.0        # B 规则：中途补充的保证金

    # ---- 存取 ----
    def dump(self):
        return dict(self.__dict__)

    @classmethod
    def load(cls, d):
        b = cls(0)
        b.__dict__.update(d)
        return b

    # ---- 派生数 ----
    @property
    def fee(self):
        return self.cfg['levfee'] if self.cfg['lev'] > 1 else self.cfg['fee']

    def _fee(self, amt, sell=False):
        if self.cfg.get('real'):                         # 佣金万 2.5 最低 5 元，过户费十万分之一，卖出另收印花税
            return max(5.0, amt * .00025) + amt * .00001 + (amt * self.cfg.get('tax', .0005) if sell else 0)
        return amt * self.fee

    @property
    def equity(self):
        return self.bal + (self.price - self.avg) * self.q

    @property
    def margin(self):
        return abs(self.q) * self.price / self.cfg['lev']

    @property
    def held(self):
        """限价单冻结：保证金 + 手续费 + 1 元（A 规则实测）。"""
        x = 5 if self.cfg.get('real') else 1
        return sum(o['qty'] * o['price'] * (1 / self.cfg['lev'] + self.fee) + x for o in self.orders if o['type'] == 'limit' and o['open'])

    @property
    def avail(self):
        if self.cfg['frac']:
            return max(0.0, self.bal + self.ofee - self.lock)
        return self.equity - self.margin - self.held

    @property
    def closable(self):
        return max(0.0, abs(self.q) - self.frozen)

    def maxopen(self, price=None):
        p = price or self.price
        if p <= 0:
            return 0
        if self.cfg['frac']:                             # B 规则实测：数量 = 本金×杠杆 /（价×(1+费率)）
            return self.avail * self.cfg['lev'] / (p * (1 + self.fee))
        x = max(0.0, self.avail - (5 if self.cfg.get('real') else 0)) * self.cfg['ratio'] / (p * (1 / self.cfg['lev'] + self.fee))
        x = self.floor(x)
        return x if x >= self.cfg.get('least', 0) else 0

    def floor(self, x):
        s = self.cfg.get('step', 1)
        return math.floor(x + 1e-6) if s == 1 else round(math.floor(x / s + 1e-6) * s, 6)

    def liqprice(self):
        L = self.cfg['lev']
        if L <= 1 or not self.q or self.cfg['call']:
            return None
        n, k, s = abs(self.q), self.cfg['mm'] / L, 10 ** self.cfg['dp']
        if self.q > 0:
            p = (self.avg * n - self.bal) / (n * (1 - k))
            return max(0.0, math.ceil(p * s - 1e-6) / s)
        return math.floor((self.bal + self.avg * n) / (n * (1 + k)) * s + 1e-6) / s

    # ---- 成交 ----
    def _open(self, side, qty, price, kind, why, how='市价'):
        fee = self._fee(qty * price, side < 0)
        if self.cfg['frac']:
            self.lock += qty * price * (1 + self.fee) / self.cfg['lev']
            self.ofee += fee
        else:
            fee = r2(fee)
        if not self.q:
            self.cur = dict(side=side, t0=self.t, d0=self.day, eq0=self.equity, fee=0.0, maxq=0.0, inq=0.0, inamt=0.0,
                            outq=0.0, outamt=0.0, no=0, nc=0, pnl=0.0, v=self.t - 1 if self.see is None else self.see)
            self.opens += 1
        self.avg = (self.avg * abs(self.q) + price * qty) / (abs(self.q) + qty)
        self.q += qty * side
        self.bal -= fee
        self.fees += fee
        if self.cfg['t1']:
            self.frozen += qty
        c = self.cur
        c['fee'] += fee
        c['inq'] += qty
        c['inamt'] += qty * price
        c['no'] += 1
        c['maxq'] = max(c['maxq'], abs(self.q))
        if side > 0:
            self.buyamt += qty * price
        else:
            self.sellamt += qty * price
        self._log(kind, price, qty, why, how, side=side, open=True)
        # 单向持仓：反方向的开仓挂单自动取消
        for o in [o for o in self.orders if o['open'] and o['side'] != side]:
            self._drop(o, '已有反方向仓位，系统拒绝挂单', '系统自动取消')
        if self.cfg['frac']:                             # B 规则：按成本价（含手续费）算，加仓后重算
            self.orders = [o for o in self.orders if not o.get('auto')]
            self._auto(self.cost)
        elif c['no'] == 1:
            self._auto(price)

    @property
    def cost(self):
        return self.avg + (self.ofee / self.q if self.q and self.cfg['frac'] else 0)

    def _auto(self, price):
        c = self.cfg
        if c['frac']:
            c = dict(c, dp=8)
        s = 1 if self.q > 0 else -1
        if c['tp']:
            self.protect('tp', round(price * (1 + s * c['tp']), c['dp']), None, True)
        if c['sl']:
            self.protect('sl', round(price * (1 - s * abs(c['sl'])), c['dp']), None, True)

    def _close(self, qty, price, kind, why, how='市价'):
        s = 1 if self.q > 0 else -1
        qty = min(qty, abs(self.q))
        gross = (price - self.avg) * qty * s
        if self.cfg['frac']:                             # B 规则实测：平仓费按仓位净值收，不乘杠杆
            k = qty / abs(self.q)
            fee = max(0.0, (self.lock - self.ofee) * k + gross) * self.fee
            self.lock *= 1 - k
            self.ofee *= 1 - k
        else:
            fee = r2(self._fee(qty * price, s > 0))
        base = self.avg * qty / self.cfg['lev']
        self.bal += gross - fee
        self.fees += fee
        self.q -= qty * s
        c = self.cur
        c['fee'] += fee
        c['outq'] += qty
        c['outamt'] += qty * price
        c['nc'] += 1
        c['pnl'] += gross
        if s > 0:
            self.sellamt += qty * price
        else:
            self.buyamt += qty * price
        self._log(kind, price, qty, why, how, side=-s, open=False, pnl=r2(gross - fee), rate=gross / base if base else 0)
        if abs(self.q) < 1e-6:
            self.q = self.frozen = self.lock = self.ofee = 0.0
            self.layer = 0
            self.cycles.append(dict(side=c['side'], t0=c['t0'], t1=self.t, v=c.get('v', c['t0'] - 1), eq0=r2(c['eq0']), fee=r2(c['fee']), maxq=c['maxq'],
                                    avgin=c['inamt'] / c['inq'], avgout=c['outamt'] / c['outq'], no=c['no'], nc=c['nc'], inq=c['inq'],
                                    pnl=r2(c['pnl'] - c['fee']), rate=(c['pnl'] - c['fee']) / c['eq0'] if c['eq0'] else 0,
                                    pos=min(1, c['inamt'] / self.cfg['lev'] / c['eq0']) if c['eq0'] else 0, lev=self.cfg['lev'], days=self.day - c['d0']))
            self.avg = 0.0
            self.cur = None
            for o in [o for o in self.orders if not o['open']]:
                self._drop(o, '当前仓位已平仓，保护单自动撤销')
        else:
            for o in self.orders:
                if not o['open']:
                    o['qty'] = min(o['qty'], abs(self.q))

    def _log(self, kind, price, qty, why, how='--', status='已成交', **k):
        self.fills.append(dict(t=self.t, kind=kind, price=price, qty=qty, why=why, how=how, status=status, **k))

    NAMES = {'tp': '止盈', 'sl': '止损', 'limit': '限价', 'up': '突破', 'down': '跌破'}

    def _drop(self, o, why, status='已撤销'):
        if o in self.orders:
            self.orders.remove(o)
            nm = self.NAMES[o['type']]
            if o['open']:
                nm += '做多' if o['side'] > 0 else '做空'
            self._log(nm, o['price'], o['qty'], why, status=status)

    # ---- 用户操作 ----
    def _checkban(self, side):
        if self.cfg['ban']:
            if side > 0 and self.up and self.price >= self.up - EPS:
                raise Reject('已封涨停，买不进')
            if side < 0 and self.down and self.price <= self.down + EPS:
                raise Reject('已封跌停，卖不出')

    def _qty(self, qty, mx, what='买入'):
        q = float(qty)
        if not self.cfg['frac']:
            if q < mx or q % self.cfg.get('step', 1):       # 剩下的零股可以一次卖完
                q = mx if abs(q - mx) < 1e-6 else self.floor(q)
        if q <= 0 and self.cfg.get('real'):
            raise Reject('不够一手：%s要是 100 股的整数倍' % what)
        if 0 < q < self.cfg.get('least', 0) and what in ('买入', '挂单') and not (what == '挂单' and self.q):
            raise Reject('科创板一次最少买 %d 股' % self.cfg['least'])
        if q <= 0:
            raise Reject('%s数量必须大于0' % what)
        if q > mx * (1 + 1e-9) + 1e-6:
            raise Reject('最多只能%s %g 股' % (what, mx))
        return min(q, mx)

    def open(self, side, qty):
        if side < 0 and not self.cfg['short']:
            raise Reject('没有开多空杠杆，不能做空')
        if self.q * side < 0:
            raise Reject('已有反方向仓位，先平仓')
        self._checkban(side)
        qty = self._qty(qty, self.maxopen(), '买入' if side > 0 else '卖空')
        add = bool(self.q)
        n = '市价' + ('加' if add else '做') + ('多' if side > 0 else '空')
        self._open(side, qty, self.price, n, '主动' + n[2:])

    def close(self, qty=None):
        if not self.q:
            raise Reject('当前没有仓位')
        if self.closable <= 0:
            raise Reject('T+1：今天买的明天才能卖')
        side = -1 if self.q > 0 else 1
        self._checkban(side)
        qty = self.closable if qty is None else self._qty(qty, self.closable, '卖出')
        n = '平多' if side < 0 else '平空'
        self._close(qty, self.price, '市价' + n, '主动' + n)

    def topup(self, x):
        self.bal += x
        self.added += x

    def target(self, k, n, side=0):
        """分仓：调到 k/n 仓。"""
        h = self.layer
        if k > h:
            s = side or (1 if self.q >= 0 else -1)
            self.open(s, self.maxopen() * (k - h) / (n - h))
            self.layer = k
        elif k < h:
            q = abs(self.q) * (h - k) / h
            if q > self.closable * (1 + 1e-9):
                raise Reject('T+1：今天买的明天才能卖')
            self.close(q)
            self.layer = k

    def place(self, typ, side, price, qty, close=False):
        price = float(price)
        if price <= 0:
            raise Reject('请输入有效的价格')
        n = self.NAMES[typ]
        if close:
            if not self.q:
                raise Reject('当前没有仓位')
            s = 1 if self.q > 0 else -1
            if (price - self.price) * s <= 0:
                raise Reject('限价平仓失败：委托价格必须%s最新价，最新价: %g，委托价格: %g' % ('高于' if s > 0 else '低于', self.price, price))
            return self.protect('tp', price, qty)
        if side < 0 and not self.cfg['short']:
            raise Reject('没有开多空杠杆，不能做空')
        if self.q * side < 0:
            raise Reject('已有反方向仓位，系统拒绝挂单')
        nm = n + ('做多' if side > 0 else '做空')
        if typ == 'limit' and (self.price - price) * side <= 0:
            raise Reject('%s失败：委托价格必须%s最新价，最新价: %g，委托价格: %g' % (nm, '低于' if side > 0 else '高于', self.price, price))
        if typ == 'up' and price <= self.price or typ == 'down' and price >= self.price:
            raise Reject('%s失败：触发价格必须%s最新价，最新价: %g' % (nm, '高于' if typ == 'up' else '低于', self.price))
        qty = self._qty(qty, self.maxopen(price), '挂单')
        self.oid += 1
        self.orders.append(dict(id=self.oid, type=typ, side=side, price=price, qty=qty, open=True, t=self.t))

    def protect(self, typ, price, qty=None, auto=False):
        if not self.q:
            raise Reject('当前没有仓位')
        price = float(price)
        s = 1 if self.q > 0 else -1
        good = (price - self.price) * s > 0 if typ == 'tp' else (self.price - price) * s > 0
        if price <= 0 or not good:
            raise Reject('请输入有效的触发价格或幅度')
        qty = abs(self.q) if not qty else self._qty(qty, abs(self.q), '挂单')
        self.oid += 1
        o = dict(id=self.oid, type=typ, side=-s, price=price, qty=qty, open=False, t=self.t, auto=auto)
        if typ == 'sl' and self.cfg['trail']:
            o['gap'] = abs(self.price - price) if self.cfg['trail'] == 'diff' else abs(self.price - price) / self.price
        self.orders.append(o)

    def move(self, oid, price):
        """改价：在图上拖动挂单线。规则和重新挂一张一样，改不成时原来的单子不动。"""
        o = next((o for o in self.orders if o['id'] == oid), None)
        if not o:
            raise Reject('这张单子已经成交或撤掉了')
        p = round(float(price), self.cfg['dp'])
        if not p > 0:
            raise Reject('请输入有效的价格')
        if o['open']:
            hi = o['type'] == 'up' or o['type'] == 'limit' and o['side'] < 0
            if (p <= self.price) if hi else (p >= self.price):
                raise Reject('%s价格必须%s最新价 %g' % (self.NAMES[o['type']], '高于' if hi else '低于', self.price))
            i = self.orders.index(o)
            self.orders.pop(i)                           # 先放开自己冻结的钱再算能挂多少
            q = min(o['qty'], self.maxopen(p))
            self.orders.insert(i, o)
            if q <= 0:
                raise Reject('可用资金不够挂到这个价')
            o['qty'] = q
        else:
            s = 1 if self.q > 0 else -1
            if (p - self.price) * s <= 0 if o['type'] == 'tp' else (self.price - p) * s <= 0:
                raise Reject('%s价格必须%s最新价 %g' % (self.NAMES[o['type']], '高于' if (o['type'] == 'tp') == (s > 0) else '低于', self.price))
            if o.get('gap'):
                o['gap'] = abs(self.price - p) if self.cfg['trail'] == 'diff' else abs(self.price - p) / self.price
        o['price'] = p

    def cancel(self, oid=None, typ=None):
        for o in [o for o in self.orders if (oid is None or o['id'] == oid) and (typ is None or o['type'] == typ)]:
            self._drop(o, '全部撤销' if oid is None else '主动撤销')

    # ---- 行情推进 ----
    def newday(self):
        self.day += 1
        self.frozen = 0.0

    def feed(self, o, h, l, c, up=None, down=None, count=True, trail=True):
        """走过一段行情（一根日K，或一分钟）。挂单从这里开始生效。"""
        self.up, self.down = up, down
        self.liq = False
        if self.q:
            p = self.liqprice()
            if p and (l <= p + EPS if self.q > 0 else h >= p - EPS):
                f = min(o, p) if self.q > 0 else max(o, p)
                self.price = f
                self._close(abs(self.q), f, '市价平多' if self.q > 0 else '市价平空', '自动强平')
                self.cancel()
                self.liq = True
        nobuy = self.cfg['ban'] and up and l >= up - EPS
        nosell = self.cfg['ban'] and down and h <= down + EPS
        for od in list(self.orders):                      # 止盈止损：先挂的先成交
            if od['open'] or od not in self.orders or not self.q or self.closable <= 0:
                continue
            p, s = od['price'], od['side']
            if nosell and s < 0 or nobuy and s > 0:
                continue
            hi = (od['type'] == 'tp') == (self.q > 0)     # 需要向上碰到
            if (h >= p - EPS) if hi else (l <= p + EPS):
                f = (max(o, p) if hi else min(o, p))
                self.price = f
                n = '止盈' if od['type'] == 'tp' else '止损'
                q = min(od['qty'], self.closable)
                self.orders.remove(od)
                self._close(q, f, ('全仓' if q >= abs(self.q) - 1e-6 else '部分') + n, n + '条件触发')
        for typs in (('limit',), ('up', 'down')):
            for od in list(self.orders):
                if od not in self.orders or not od['open'] or od['type'] not in typs:
                    continue
                p, s = od['price'], od['side']
                if nobuy and s > 0 or nosell and s < 0:
                    continue
                hi = od['type'] == 'up' or od['type'] == 'limit' and s < 0
                if not ((h >= p - EPS) if hi else (l <= p + EPS)):
                    continue
                gap = o > p if hi else o < p
                f = o if gap else p
                self.orders.remove(od)
                self.price = f
                q = min(od['qty'], self.maxopen(f))
                n = self.NAMES[od['type']] + ('加' if self.q else '做') + ('多' if s > 0 else '空')
                if q <= 0:
                    self._log(n, f, od['qty'], '可用资金不足', status='系统自动取消')
                    continue
                w = self.NAMES[od['type']] + ('做多' if s > 0 else '做空')
                self._open(s, q, f, n, w + ('成交' if od['type'] == 'limit' else '条件触发'), '限价' if od['type'] == 'limit' and not gap else '市价')
        self.price = c
        if self.q and trail:                              # 追踪止损：收完这段再上移，下一段才生效
            for od in self.orders:
                if od.get('gap'):
                    m = self.cfg['trail'] == 'diff'
                    if self.q > 0:
                        od['price'] = round(max(od['price'], h - od['gap'] if m else h * (1 - od['gap'])), self.cfg['dp'])
                    else:
                        od['price'] = round(min(od['price'], l + od['gap'] if m else l * (1 + od['gap'])), self.cfg['dp'])
        if count:
            self.bars += 1
            if self.q:
                self.hold += 1
            n = self.cfg['autosell']
            if n and self.q and self.cur and self.day - self.cur['d0'] >= n - 1 and self.closable:
                if not (self.cfg['ban'] and down and c <= down + EPS and self.q > 0):
                    self._close(self.closable, c, '自动卖出', '持有满%d天' % n)
            self.curve.append([self.t, r2(self.equity)])

    def view(self):
        L = self.liqprice()
        q = abs(self.q)
        net = (self.price - self.avg) * self.q - (self.cur['fee'] if self.cur else 0)
        w = [c for c in self.cycles if c['pnl'] > 0]
        pay = self.margin
        if self.cfg['frac']:
            pay = self.lock
            net = (self.price - self.avg) * self.q - self.ofee
        return dict(equity=r2(self.equity), avail=r2(self.avail), q=self.q, avg=self.avg, price=self.price, value=r2(q * self.price), pnl=r2(net),
                    pnlrate=net / pay if pay else 0, realized=r2(-(self.cur['fee'] if self.cur else 0)), margin=r2(pay), keep=self.equity / pay if pay else 0,
                    liq=L, closable=self.closable, hold=self.hold, frozen=self.frozen, held=r2(self.held), maxopen=self.maxopen(), step=self.cfg.get('step', 1), least=self.cfg.get('least', 0), ban=self.cfg['ban'], winrate=len(w) / len(self.cycles) if self.cycles else 0,
                    profit=r2(self.equity - self.start - self.added), rate=self.equity / (self.start + self.added) - 1 if self.start else 0, cost=self.cost, layer=self.layer, added=r2(self.added), orders=self.orders,
                    fills=self.fills[::-1][:200], cycles=self.cycles, curve=self.curve, start=self.start, lev=self.cfg['lev'], short=self.cfg['short'],
                    t0=self.cur['t0'] if self.cur else None, liqd=self.liq)
