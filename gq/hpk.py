"""历史数据PK：和一场走过的训练比——同一品种、同一起点、同样根数，自己重走一遍。
对手是自己以前的成绩，或朋友导出的训练记录。对手的收益只给到我走到的那一根。"""
import json, random, time, uuid
from . import db, rounds
from .engine import Reject

ROOMS = {}
DROP = ('from', 'to', 'diff', 'until', 'known', 'mult', 'board', 'era', 'quick', 'autoback')


def stat():
    return db.kv('hpk', None) or dict(n=0, win=0, ahead=0, behind=0, log=[])


def friends():
    return [dict(id=r['id'], t=r['t'], name=json.loads(r['data'])['name'], n=len(json.loads(r['data'])['rounds'])) for r in db.q("select * from items where kind='rival' order by id desc")]


def _slim(r):
    d = json.loads(r['data']) if isinstance(r['data'], str) else r['data']
    if not isinstance(d.get('curve'), list) or not d.get('d0') or 's' not in d or int(r['n'] or 0) < 2:
        return None
    return dict(mode=r['mode'], entry=r['entry'], title=r['title'], sid=r['sid'], name=r['name'], t=r['t'], n=int(r['n']), rate=float(r['rate']), eq0=float(r['eq0']), opens=r['opens'], closes=r['closes'], wins=r['wins'],
                data={k: d.get(k) for k in ('curve', 's', 'd0', 'd1', 'tf', 'cfg', 'kind')})


def add(name, x):
    if x.get('app') not in ('短线道场', '观棋K线') or not isinstance(x.get('rounds'), list):
        raise Reject('不是短线道场导出的文件')
    out = []
    for r in x['rounds']:
        try:
            z = _slim(r)
        except (KeyError, TypeError, ValueError):
            z = None
        if z and z['entry'] in (rounds.B_ENTRY if z['mode'] == 'B' else rounds.A_ENTRY):
            out.append(z)
    if not out:
        raise Reject('这个文件里没有可以PK的训练')
    return dict(id=db.run('insert into items(kind,t,sid,data) values(?,?,?,?)', 'rival', time.time(), '', db.J(dict(name=(str(name or '').strip() or '朋友')[:20], rounds=out))), n=len(out))


def rivals(fid):
    r = db.one("select * from items where kind='rival' and id=?", fid)
    if not r:
        raise Reject('没有这个对手')
    return json.loads(r['data'])


def listing(fid):
    """朋友的场次：不给股票名和日期，免得还没走就知道答案。"""
    d = rivals(fid)
    return dict(name=d['name'], rows=[dict(k=k, title=r['title'], n=r['n'], rate=r['rate'], opens=r['opens'], t=r['t']) for k, r in enumerate(d['rounds'])])


def new(rid=0, fid=0, k=None, acc=None):
    """rid 指定自己的某一场；fid+k 指定朋友的某一场；都不给就从自己的记录里随机挑。"""
    if fid:
        d = rivals(fid)
        k = random.randrange(len(d['rounds'])) if k is None else int(k)
        if not 0 <= k < len(d['rounds']):
            raise Reject('没有这一场')
        r, who = d['rounds'][k], d['name']
    else:
        if not rid:
            rs = db.q('select id from rounds where acc=? and n>=5 and opens>0 order by id desc limit 300', acc)
            if not rs:
                raise Reject('还没有可以比的训练记录，先去走几局')
            rid = random.choice(rs)['id']
        x = db.one('select * from rounds where id=?', rid)
        r = _slim(x) if x else None
        if not r:
            raise Reject('这一场太短或记录不全，不能PK')
        who = '以前的我'
    d = r['data']
    cfg = {a: b for a, b in (d.get('cfg') or {}).items() if a not in DROP}
    tf = d.get('tf') or 'd'
    cfg.update(sid=r['sid'], date=str(d['d0']), n=r['n'], tf=tf, bal=r['eq0'], hide=True)
    if d.get('kind'):
        cfg['kind'] = d['kind']
    R = rounds.Round.new(r['mode'], r['entry'], cfg, None)
    if R.dates[R.s] != d['d0']:
        rounds.LIVE.pop(R.id, None)
        raise Reject('这段行情现在取不到了，换一场')
    R.title = '历史PK'
    c0 = d['curve'][0][1] or 1
    cv, last, m = [0.0], 0.0, {}
    for t, e in d['curve']:
        m[t - d['s']] = e / c0 - 1
    for j in range(1, R.n + 1):
        last = m.get(j, last)
        cv.append(round(last, 5))
    cv[-1] = round(r['rate'], 5) if R.n >= r['n'] else cv[-1]
    p = dict(id=uuid.uuid4().hex[:10], round=R, who=who, curve=cv, rec=r, done=None, t0=time.time())
    for a in [a for a, v in ROOMS.items() if time.time() - v['t0'] > 86400]:
        rounds.LIVE.pop(ROOMS.pop(a)['round'].id, None)
    ROOMS[p['id']] = p
    return view(p)


def get(i):
    if i not in ROOMS:
        raise Reject('这场PK已经不在了，请重新开始')
    return ROOMS[i]


def view(p):
    R = p['round']
    j = R.n if p['done'] else max(0, R.i - R.s - (1 if R.sub != rounds.FULL and R.i > R.s else 0))
    return dict(id=p['id'], rid=R.id, who=p['who'], at=j, n=R.n, rate=p['curve'][min(j, len(p['curve']) - 1)], curve=p['curve'][:j + 1], done=p['done'])


def end(p):
    if p['done']:
        return p['done']
    R, r = p['round'], p['rec']
    j = min(R.i - R.s, R.n)
    early = not R.over
    x = R.finish()
    his = p['curve'][-1]                      # 提前交卷也按对手走完整段的收益比
    mine = x['rate']
    b = R.book.curve
    c0 = b[0][1] or 1
    win = 1 if mine > his + 1e-9 else -1 if mine < his - 1e-9 else 0
    s = stat()
    s['n'] += 1
    s['win'] += mine > 0
    s['ahead'] += win > 0
    s['behind'] += win < 0
    p['done'] = dict(win=win, mine=mine, his=his, name=R.name, code=R.code, sid=R.sid, d0=x['d0'], d1=x['d1'], section=x['section'], opens=x['opens'], wins=x['wins'], closes=x['closes'], ropens=r['opens'], rwins=r['wins'], rcloses=r['closes'],
                     early=early, at=j, curve=[round(e / c0 - 1, 5) for _, e in b], stat={k: s[k] for k in ('n', 'win', 'ahead', 'behind')})
    s['log'] = (s['log'] + [dict(t=time.time(), who=p['who'], name=R.name, sid=R.sid, n=R.n, mine=mine, his=his, win=win)])[-300:]
    db.setkv('hpk', s)
    return p['done']
