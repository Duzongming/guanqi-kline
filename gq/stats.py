"""入账与统计口径。A 按「一次开仓到清仓」计局，B 按整场计局。"""
import time, json, datetime as dt
from . import db

A_TOP, A_LOW, B_TOP, B_LOW = 1e8, 2000, 1e9, 1000


def season(mode, t=None):
    d = dt.date.fromtimestamp(t or time.time())
    return '%d年第%d季' % (d.year, (d.month - 1) // 3 + 1)


def record(r, s):
    """把一局写进历史和账户，返回 (记录号, 事件文字)。"""
    acc = db.one('select * from accounts where id=?', r.acc)
    if not acc:
        return 0, ''
    counted = not (r.mode == 'B' and r.entry in ('spec', 'signal', 'pred', 'quiz'))
    if r.mode == 'A' and not s['closes']:
        return 0, ''                       # A 规则：没平过仓的局不留记录
    t = time.time()
    ev = ''
    with db.tx():
        d = {k: s[k] for k in ('d0', 'd1', 'buy', 'sell', 'fills', 'curve', 'left', 'lev', 'hold', 'bars', 'code', 'k', 'used', 'trate')}
        cfg = {k: v for k, v in r.cfg.items() if v not in (None, '', False)}
        d.update(cfg=cfg, s=r.s, first=r.dates[0], last=r.dates[-1], kind=r.kind, tf=r.tf)
        rid = db.run('insert into rounds(acc,mode,entry,title,sid,name,t,secs,eq0,pnl,rate,section,n,opens,closes,wins,fees,hold,plan,counted,data) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                     r.acc, r.mode, r.entry, r.title, r.sid, r.name, t, s['secs'], s['eq0'], s['pnl'], s['rate'], s['section'], s['bars'], s['opens'], s['closes'], s['wins'], s['fees'],
                     s['hold'], json.loads(acc['data']).get('plan') or acc['name'], int(counted), db.J(d))
        for c in s['cycles']:
            c = dict(c, d0=r.dates[c['t0']], d1=r.dates[c['t1']], dv=r.dates[max(0, c['v'])] if 'v' in c else 0)
            db.run('insert into cycles(rid,acc,t,pnl,fee,rate,side,days,data) values(?,?,?,?,?,?,?,?,?)', rid, r.acc, t, c['pnl'], c['fee'], c['rate'], c['side'], c['days'], db.J(c))
        if counted:
            bal = round(acc['bal'] + s['pnl'], 2)
            up = down = 0
            data = json.loads(acc['data'])
            if r.mode == 'B':
                if bal > B_TOP:
                    up, ev = 1, '暴富'
                elif bal < B_LOW:
                    down, ev = 1, '破产'
            else:
                goal = float(data.get('goal') or 0)
                if goal and bal >= acc['init'] * goal:
                    ev = '达成目标'
                    up = 1
            newbal = acc['init'] if ev else bal
            db.run('update accounts set bal=?,up=up+?,down=down+?,peak=max(peak,?) where id=?', newbal, up, down, bal, r.acc)
            if ev == '达成目标':
                db.run('update rounds set reset=1 where acc=?', r.acc)
                db.run('update cycles set reset=1 where acc=?', r.acc)
            if r.mode == 'B' or r.entry in ('blind', 'naked') and r.kind == 'A':
                _rank(r.mode, s)
    return rid, ev


def _rank(mode, s):
    k = 'rank_' + mode
    a = db.kv(k, {})
    se = season(mode)
    x = a.setdefault(se, dict(bal=10000.0, up=0, down=0, n=0, win=0, secs=0, gain=0.0, loss=0.0, log=[]))
    r = s.get('trate', s['rate'])
    pnl = x['bal'] * r
    x['bal'] = round(x['bal'] + pnl, 2)
    x['n'] += 1
    x['win'] += s['pnl'] > 0
    x['secs'] += s['secs']
    x['gain' if pnl > 0 else 'loss'] += abs(pnl)
    if x['bal'] > (A_TOP if mode == 'A' else B_TOP):
        x['up'] += 1
        x['bal'] = 10000.0
    elif x['bal'] <= (A_LOW if mode == 'A' else B_LOW):
        x['down'] += 1
        x['bal'] = 10000.0
    x['log'] = (x['log'] + [[round(time.time()), x['bal'], round(r, 4)]])[-500:]
    db.setkv(k, a)


def _dd(vals):
    m, d = 0, 0
    for v in vals:
        m = max(m, v)
        if m > 0:
            d = max(d, (m - v) / m)
    return d


def summary(acc, plan=None, era=None):
    a = db.one('select * from accounts where id=?', acc)
    rs = db.q('select id,entry,t,secs,eq0,pnl,rate,section,n,opens,closes,wins,fees,hold,counted,data from rounds where acc=? and reset=0 order by t,id', acc)
    if era:
        rs = [r for r in rs if r['t'] >= era]
    ids = {r['id'] for r in rs}
    cy = [c for c in db.q('select * from cycles where acc=? and reset=0 order by id', acc) if c['rid'] in ids]
    by = {}
    for r in rs:
        x = by.setdefault(r['entry'], dict(entry=r['entry'], n=0, win=0, avg=0.0))
        x['n'] += 1
        x['win'] += r['pnl'] > 0
        x['avg'] += r['rate']
    for x in by.values():
        x['avg'] /= x['n']
    out = dict(acc=a, rounds=len(rs), all=db.one('select count(*) n from rounds where acc=?', acc)['n'], by=list(by.values()))
    unit = cy if a['mode'] == 'A' else [r for r in rs if r['counted']]
    P = [u['pnl'] for u in unit]
    g = [x for x in P if x > 0]
    l = [-x for x in P if x < 0]
    act = len(P) if a['mode'] == 'A' else sum(1 for r in unit if r['opens'])
    wr = len(g) / act if act else 0
    odds = (sum(g) / len(g)) / (sum(l) / len(l)) if g and l else None
    odds2 = sum(g) / sum(l) if l and sum(l) else None
    eq = [a['init']]
    for x in P:
        eq.append(eq[-1] + x)
    days = sum(c['days'] or 1 for c in cy)
    bars = sum(r['n'] for r in rs)
    yrs = bars / 250
    ret = (a['bal'] / a['init'] - 1) if a['init'] else 0
    dd = _dd(eq)
    ann = ((1 + ret) ** (1 / yrs) - 1) if yrs > 0.05 and ret > -1 else None
    if ann is not None and abs(ann) > 1e6:
        ann = None
    out.update(n=len(P), bal=a['bal'], pnl=round(a['bal'] - a['init'], 2), rate=ret, winrate=wr, odds=odds2, oddsavg=odds, maxwin=max(g, default=0), maxloss=-max(l, default=0), wins=len(g), losses=len(l),
               gain=round(sum(g), 2), loss=round(sum(l), 2), fees=round(sum(r['fees'] for r in rs), 2), dd=dd,
               exp1=odds2 * wr - (1 - wr) if odds2 is not None else None, exp2=sum(P) / len(P) if P else None, calmar=ann / dd if ann is not None and dd else None,
               days=days, holdbars=sum(r['hold'] for r in rs), bars=bars, holdrate=sum(r['hold'] for r in rs) / bars if bars else 0,
               openrate=sum(1 for r in rs if r['opens']) / len(rs) if rs else 0, secs=sum(r['secs'] for r in rs), beat=sum(1 for r in unit if a['mode'] == 'B' and r['rate'] > r['section']) / len(unit) if unit and a['mode'] == 'B' else 0,
               opens=sum(r['opens'] for r in rs), openwin=sum(1 for c in cy if c['pnl'] > 0) / len(cy) if cy else 0, heavy=sum(1 for c in cy if json.loads(c['data'])['pos'] >= .8) / len(cy) if cy else 0,
               curve=[round(x, 2) for x in eq[-2000:]])
    return out
