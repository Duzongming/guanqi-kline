"""本机网页服务，只监听 127.0.0.1。"""
import os, re, sys, json, time, base64, random, threading, traceback, mimetypes, bisect
import concurrent.futures as cf
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs
from . import web, auc, lhb, seat, follow, wave, game, gene, hope, live, pan, seal, wind, tide, node, gate, data as D, net, tdx, db, rounds, stats, quiz, signals, guess, pk, hpk, pick, upd, fetch
from .engine import Reject

PORT = int(os.environ.get('GQ_PORT') or 8720)
WEB = os.path.join(D.ROOT, 'web')
API = {}


def api(name):
    def f(fn):
        API[name] = fn
        return fn
    return f


def I(a, k, d=0):
    try:
        return int(a.get(k, d))
    except (TypeError, ValueError):
        return d


def rnd(a):
    return rounds.Round.load(str(a.get('id')))


def acc_of(mode, i=None):
    r = db.one('select * from accounts where id=? and mode=?', i, mode) if i else None
    return r or db.one('select * from accounts where mode=? order by id limit 1', mode)


@api('boot')
def boot(a):
    return dict(app=upd.ON, desk=bool(os.environ.get('GQ_DESK')), web=web.ON, accounts=db.q('select * from accounts order by id'), settings=db.kv('settings', {}), rules=pick.RULES, live=actives(a)['list'],
                idx=dict(D.INDEXES), tdx=os.path.isdir(os.path.join(D.TDX, 'vipdoc')), A={k: v[:2] for k, v in rounds.A_ENTRY.items()}, B={k: [v[0], v[2]] for k, v in rounds.B_ENTRY.items()},
                formulas=[dict(json.loads(r['data']), id=r['id']) for r in db.q("select * from items where kind='formula' order by id")])


@api('gate')
def gate_(a):
    t = a.get('act')
    if t == 'qr':
        return dict(qr=gate.qr())
    if t == 'login':
        r = gate.login(a.get('code'))
        if web.ON and r.get('user'):                     # 网页版：换到这个登录名自己的记录
            web.NOW.get().login(r['user'], dict(name=r['user'], at=int(time.time())))
            r = gate.state()
        return r
    if t == 'used':
        return gate.used()
    if t == 'logout':
        r = gate.logout()
        if web.ON:                                       # 网页版：这个浏览器换回临时身份，登录名下的记录留着
            web.NOW.get().logout()
            r = gate.state()
        return r
    if t in ('check', 'force'):
        gate.refresh(every=5 if t == 'force' else 600)
    return dict(gate.state(), got=time.time() - gate._ck[0] < 600)


@api('setup')
def setup(a):
    return fetch.status(a.get('act'))


@api('save')
def save(a):
    """窗口版没有浏览器的下载功能，导出的文件由程序存到「下载」目录。"""
    if not os.environ.get('GQ_DESK'):
        raise Reject('请用浏览器的下载')
    n = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', os.path.basename(str(a['name'])))[:120].lstrip('.') or '导出'
    b, x = os.path.splitext(n)
    d = os.path.join(os.path.expanduser('~'), 'Downloads')
    os.makedirs(d, exist_ok=True)
    p, k = os.path.join(d, n), 1
    while os.path.exists(p):
        p, k = os.path.join(d, '%s(%d)%s' % (b, k, x)), k + 1
    with open(p, 'xb') as f:
        f.write(base64.b64decode(a['b64']))
    return dict(msg='已存到 ' + p)


@api('nettest')
def nettest(a):
    """网络检测：普通网站和行情服务器各试一遍，告诉用户是哪一头不通。"""
    def web():
        try:
            return len(D.http('https://qt.gtimg.cn/q=sh000001', timeout=5, tries=1)) > 20
        except Exception:
            return False

    def one(s):
        try:
            return [s[0], s[1], round(tdx.ping(s), 2)]
        except Exception as e:
            return [s[0], s[1], str(e)[:60] or type(e).__name__]
    with cf.ThreadPoolExecutor(13) as ex:
        w = ex.submit(web)
        r = list(ex.map(one, random.sample(tdx.SERVERS, 10) + tdx.P80[:2]))
    n = sum(not isinstance(z[2], str) for z in r)
    if n:
        tdx.reset()
    return dict(web=w.result(), ok=n, all=len(r), rows=r, tun=net._fake(net._default()))


@api('upd')
def updd(a):
    return dict(upd.go(a.get('act')), auc=dict(_aucst(), last=(auc.dates() or [0])[0]))


@api('settings')
def settings(a):
    db.setkv('settings', a['v'])
    r = a.get('rules')
    if r:
        for k in pick.RULES:
            if k in r:
                pick.RULES[k] = float(r[k])
        db.setkv('rules', pick.RULES)
    return dict(ok=1)


@api('new')
def new(a):
    m = 'B' if a.get('mode') == 'B' else 'A'
    ent = a.get('entry')
    if ent not in (rounds.B_ENTRY if m == 'B' else rounds.A_ENTRY):
        raise Reject('没有这个训练')
    acc = acc_of(m, a.get('acc'))
    cfg = dict(a.get('cfg') or {})
    cfg.pop('mult', None)
    if m == 'B' and ent in ('spec', 'signal', 'pred', 'quiz'):
        cfg['bal'] = 10000
    elif acc['bal'] < 10:
        raise Reject('账户余额不足，请先重置余额')
    return rounds.Round.new(m, ent, cfg, acc).view()


@api('get')
def get(a):
    r = rnd(a)
    with r.lock:
        return r.view(I(a, 'have'), bool(a.get('full')))


def _after(r, a, **k):
    # 把上一根也带上：它可能刚从「走了一半」变成走完
    return dict(r.view(max(0, I(a, 'have') - 2)), **k)


@api('step')
def step(a):
    r = rnd(a)
    with r.lock:
        n, i0 = len(r.book.fills), r.i
        u, k = str(a.get('unit') or 'bar'), min(5000, max(0, I(a, 'k', 1)))
        liq = r.step(u, k)
        if u == 'day' and r.tf == 'm':                 # 分时推进时一次走几天
            for _ in range(k - 1):
                if liq or r.over or r.call:
                    break
                liq = r.step(u, 1)
        o = _after(r, a, liqnow=liq, newfills=r.book.fills[n:])
    if r.i != i0:
        _ahead(r)
    return o


@api('order')
def order(a):
    r = rnd(a)
    with r.lock:
        n = len(r.book.fills)
        r.order(a)
        return _after(r, a, newfills=r.book.fills[n:])


@api('idx')
def idx(a):
    """换叠加指数。训练中只给归一化后的值；已经公开的图按日期给。"""
    i = a.get('idx') if a.get('idx') in dict(D.INDEXES) else 'sh000001'
    if a.get('from'):
        f, t = I(a, 'from'), I(a, 'to', 99999999)
        return dict(idx=i, map={b.date: b.c for b in D.daily_safe(i) if f <= b.date <= t})
    r = rnd(a)
    with r.lock:
        r.setidx(i)
        return r.view(0)


@api('tdxind')
def tdxind_(a):
    from . import tdxind
    return dict(rows=tdxind.load())


@api('ku')
def ku_(a):
    from . import ku
    return dict(rows=ku.texts(a['ids']) if a.get('ids') else ku.rows())


@api('xidx')
def xidx(a):
    """大势类、对比类指标要的大盘 / 行业数据。训练中按局给，只到已经走完的K线；公开的图按日期给。"""
    from . import tdxind
    if a.get('from'):
        i = a.get('idx') if a.get('idx') in dict(D.INDEXES) else 'sh000001'
        f, t = I(a, 'from'), I(a, 'to', 99999999)
        return dict(map={d: x for d, x in tdxind.rows(i, a.get('sid'), a.get('lite')).items() if f <= d <= t})
    r = rnd(a)
    with r.lock:
        k = max(0, I(a, 'have'))
        return dict(a=k, rows=tdxind.of_round(r, k, a.get('lite')))


@api('aucvol')
def aucvol(a):
    """每天 9:25 的开盘竞价成交量(手)。训练中按局、按第几根给，只到已经开盘的那根；公开的图按日期给。"""
    if a.get('dates'):
        return dict(v=list(D.auction_vols(a['sid'], [int(d) for d in a['dates'][:120]]).values()))
    r = rnd(a)
    ys = [int(y) for y in (a.get('ys') or [])[:120]]
    with r.lock:
        if r.tf in ('5', '60'):
            return dict(v=[None] * len(ys))
        ds, sid = [r.dates[y] if 0 <= y <= r.i else None for y in ys], r.sid
    m = D.auction_vols(sid, [d for d in ds if d])
    return dict(v=[m.get(d) for d in ds])


@api('lhb')
def lhbs(a):
    """龙虎榜。训练中按局给，只给已经走完的日子：没走完的那天，榜还没公布。公开的图按日期给。"""
    if a.get('sid'):
        f, t = I(a, 'from'), I(a, 'to')
        P = lhb.Prof(True)
        return dict(d={d: lhb.view(L, False, d, P) for d, L in lhb.of(a['sid'], t).items() if f <= d <= t} if D.universe().get(a['sid'], {}).get('kind') in ('A', 'C') else {}, p=P.L)
    r = rnd(a)
    with r.lock:
        n, ds = r.shut(I(a, 'have'))
        i, hid = r.sid, bool(r.entry == 'naked' or r.cfg.get('mult')) and not r.done
    m = lhb.of(i, max(ds)) if ds and r.kind in 'AC' else {}
    P = lhb.Prof()
    r2 = dict(n=n, v={ds[d]: lhb.view(m[d], hid, d, P) for d in sorted(m) if d in ds}, p=P.L)
    if r.entry == 'yao':
        with r.lock:
            ys = [y for y in ds.values() if y >= r.s - 12]
            hit = [y for y in ys if r.rows[y]['l'] and r.rows[y]['p'][1] >= r.rows[y]['l'][0] - 1e-6 and y >= r.s - 3]
            for y in hit:                                # 封板时间要看分时，取不到就不说
                r._fetch(y, y + 1)
            r2['e'] = {y: wave.today(r, y) for y in ys}
        S = wave.scene(i, [d for d, y in ds.items() if y in r2['e']])
        for d, m in S.items():
            r2['e'][ds[d]]['m'] = m
    return r2


@api('wind')
def winds(a):
    """最强风口：某天的涨停股按题材分组。"""
    if a.get('act') == 'seal':
        L = [i for i in (a.get('L') or [])[:24] if i in D.universe()]
        s, n = wind.seals(L, I(a, 'd')), wind.nets(L, I(a, 'd'))
        e = hope.many(L, I(a, 'd'))
        d1 = wind.after(I(a, 'd')) if tide.ready() else 0
        q = wind.opened(d1) if d1 else None
        return {i: dict(s=s[i], n=n[i] if i in n else 0, g=gene.gene(i, I(a, 'd')), e=e[i], r=q and wind.verdict(i, e[i], *q)) for i in L}
    if a.get('act') == 'live':                           # 盘中回放
        return pan.replay(I(a, 'd'), I(a, 'm'), I(a, 'frm', -1), a.get('i'))
    if a.get('act') == 'fund':                           # 封单和涨停价成交量，比封板时间慢，单独要
        return seal.many([i for i in (a.get('L') or [])[:12] if i in D.universe()], I(a, 'd'))
    if a.get('act') == 'check':                          # 这天的预期第二天准不准，一天天要，界面好显示进度
        return dict(r=hope.check(I(a, 'd')) if tide.ready() else None)
    if a.get('act') == 'score':                          # 提示卡说得准不准
        return dict(L=tide.score(), n0=[w and w[2] for w in tide._facts()[6]['all']], rule=tide.RULE) if tide.ready() else dict(L=[])
    if a.get('act') == 'open':                           # 9:25 一页看完
        return dict(wind.morning(I(a, 'd') if a.get('d') else 0, [json.loads(r['data']) for r in db.q("select data from items where kind='plan' order by id desc")]), st=_aucst())
    if a.get('act') == 'gene':
        i = a.get('i')
        if i not in D.universe():
            raise Reject('没有这只股票')
        return dict(g=gene.gene(i, int(a.get('d') or time.strftime('%Y%m%d'))), ok=tide.ready())
    return wind.page(a.get('d'))


@api('game')
def games(a):
    """短线实战：连着过 20 天。"""
    act = a.get('act')
    if act == 'list':
        return game.lists()
    if act == 'now':                                     # 首页上那行：没过完的练到第几天
        return game.now()
    if act == 'new':
        return game.new(bool(a.get('live')), a.get('cap') or 100000)
    i = I(a, 'id')
    if act == 'live':
        return game.live(i, a)
    if act == 'show':
        return game.show(i)
    if act == 'chart':
        return game.chart(i, a.get('n'))
    if act == 'lhb':
        return game.lhbs(i, a.get('n'))
    if act == 'auc':
        return game.auc(i)
    if act == 'seal':
        return game.seals(i, a.get('L') or [])
    if act == 'fund':
        return game.funds(i, a.get('L') or [])
    if act == 'del':
        game.load(i)
        db.run("delete from items where id=? and kind='game'", i)
        return {}
    return game.step(i, dict(a, act='end' if act == 'end' else ''))


@api('wave')
def waves(a):
    """妖股、龙头名录；结算以后按成绩号看那一局的股票是哪种、走到哪了。"""
    act = a.get('act')
    if act == 'of':
        if a.get('id'):                                  # 没买进过的局不留成绩，按局查；没结算不给
            r = rnd(a)
            w = wave.of(r.sid, r.dates[r.s]) if r.done else None
            return dict(w=w, days=wave.story(r.sid, w) if w else [])
        x = db.one('select sid,data from rounds where id=?', I(a, 'rid'))
        w = wave.of(x['sid'], json.loads(x['data'])['d0']) if x else None
        return dict(w=w, days=wave.story(x['sid'], w) if w else [])
    if act == 'deep':
        wave.build(True)
    return wave.lists(a)


@api('seat')
def seats(a):
    """席位：起外号；看自己在哪类席位买过之后进场是赚是亏。"""
    if a.get('act') == 'nick':
        try:
            seat.setnick(str(a.get('n') or ''), a.get('k'))
        except ValueError as e:
            raise Reject(str(e))
        return dict(ok=True)
    return follow.stat(I(a, 'acc'), I(a, 'rid'))


@api('sides')
def sides(a):
    """到眼前这一刻为止当天的外盘、内盘(手)。训练中按局给，只加到已经走完的那一分钟。"""
    if a.get('sid'):
        m = D.sides(a['sid'], I(a, 'date'))
        return dict(v=[sum(z[0] for z in m), sum(z[1] for z in m)] if m else None)
    r = rnd(a)
    with r.lock:
        return dict(v=r.sides(I(a, 'i')))


@api('ticks')
def ticks(a):
    """分笔成交，只给到已经走完的那一分钟。"""
    r = rnd(a)
    with r.lock:
        return dict(v=r.ticks(I(a, 'i')))


@api('sealof')
def sealof(a):
    """某天的最大封单、收盘封单、涨停价成交。训练里只给已经走完的那天。"""
    if a.get('sid'):
        return dict(v=seal.one(a['sid'], I(a, 'date')))
    r = rnd(a)
    with r.lock:
        k = r.sealday(I(a, 'i'))
    return dict(v=seal.one(*k) if k else None)


@api('closeof')
def closeof(a):
    """某天的收盘集合竞价。训练里只给已经走完的那天。"""
    if a.get('sid'):
        return dict(v=D.closing(a['sid'], I(a, 'date')) if a['sid'] in D.universe() else [])
    return dict(v=rnd(a).closing(I(a, 'i')))


@api('topup')
def topup(a):
    r = rnd(a)
    with r.lock:
        r.topup(a.get('pct') or 0)
        return _after(r, a)


@api('back')
def back(a):
    r = rnd(a)
    with r.lock:
        r.back()
        return r.view(max(0, r.i - 1))


@api('finish')
def finish(a):
    r = rnd(a)
    with r.lock:
        r.finish('drop' if a.get('how') == 'drop' and r.mode == 'A' else 'close')
        return r.view(0, True)


def _warm(r, ys, au=False):
    """先在锁外面把数据取进缓存：等网络的时候，买卖、走下一根不受影响。"""
    if r.kind in 'HU' or r.tf in ('5', '60'):
        return
    ds = [r.dates[y] for y in ys if y not in r.mins]
    if ds:
        D.minutes_many(r.sid, ds)
    for y in ys if au else ():
        if y not in r.au:
            try:
                D.auction(r.sid, r.dates[y])
            except Exception:
                pass


def _ahead(r):
    """播分时的时候，趁空把后两天的先取好；只进后台缓存，不发给界面。"""
    if (r.play or r.tf == 'm') and not r.over and r.i + 1 < len(r.dates):
        D._pool.submit(_warm, r, range(r.i + 1, min(len(r.dates), r.i + 3)), True)


@api('mins')
def mins(a):
    r = rnd(a)
    y = I(a, 'i')
    if 0 <= y <= r.i:
        _warm(r, [y], True)
    with r.lock:
        return r.day_mins(I(a, 'i')) or dict(i=I(a, 'i'), m=[])


@api('pastmins')
def pastmins(a):
    """已经走过的最近若干天分时，用于切换 1/5/15/30/60/120 分周期。"""
    r = rnd(a)
    k = min(40, max(1, I(a, 'n', 20)))
    _warm(r, range(max(0, r.i - k + 1), r.i + 1))
    with r.lock:
        r._fetch(r.i - k + 1, r.i + 1)
        return dict(days=[r.day_mins(y, False) if y in r.mins else None for y in range(max(0, r.i - k + 1), r.i + 1)])


@api('actives')
def actives(a):
    out = []
    for r in db.q('select id,acc,updated,info from active order by updated desc'):
        i = json.loads(r['info'])
        if not i['done']:
            out.append(dict(i, id=r['id'], t=r['updated'], acc=r['acc']))
    return dict(list=out[:20])


@api('drop')
def drop(a):
    db.run('delete from active where id=?', str(a.get('id')))
    rounds.LIVE.pop(str(a.get('id')), None)
    return actives(a)


# ---- 账户、统计、历史 ----
@api('stats')
def st(a):
    return stats.summary(I(a, 'acc'), era=float(a.get('era') or 0) or None)


@api('acc')
def acc(a):
    act = a.get('act')
    if act == 'new':
        m = 'B' if a.get('mode') == 'B' else 'A'
        if len(db.q('select 1 from accounts where mode=?', m)) >= 10:
            raise Reject('最多 10 个账户')
        v = float(a.get('init') or 10000)
        if not 1000 <= v <= 1e8:
            raise Reject('初始资金要在 1000 到 1 亿之间')
        db.run('insert into accounts(mode,name,init,bal,created,peak) values(?,?,?,?,?,?)', m, str(a.get('name') or '新账户')[:20], v, v, time.time(), v)
    elif act == 'set':
        r = db.one('select * from accounts where id=?', I(a, 'id'))
        d = json.loads(r['data'])
        d.update({k: a[k] for k in ('goal', 'plan') if k in a})
        db.run('update accounts set name=?,data=? where id=?', str(a.get('name') or r['name'])[:20], db.J(d), r['id'])
    elif act == 'reset':
        r = db.one('select * from accounts where id=?', I(a, 'id'))
        v = float(a.get('init') or r['init'])
        if not 1000 <= v <= 1e8:
            raise Reject('初始资金要在 1000 到 1 亿之间')
        db.run('update accounts set init=?,bal=?,peak=? where id=?', v, v, v, r['id'])
        if a.get('name'):
            d = json.loads(r['data'])
            d['plan'] = str(a['name'])[:20]
            db.run('update accounts set data=? where id=?', db.J(d), r['id'])
        if a.get('all'):
            db.run('update rounds set reset=1 where acc=?', r['id'])
            db.run('update cycles set reset=1 where acc=?', r['id'])
            db.run('update accounts set up=0,down=0 where id=?', r['id'])
    elif act == 'del':
        r = db.one('select * from accounts where id=?', I(a, 'id'))
        if r and len(db.q('select 1 from accounts where mode=?', r['mode'])) < 2:
            raise Reject('至少保留一个账户')
        with db.tx():
            for t, c in (('rounds', 'acc'), ('cycles', 'acc'), ('active', 'acc'), ('accounts', 'id')):
                db.run('delete from %s where %s=?' % (t, c), I(a, 'id'))
    return dict(accounts=db.q('select * from accounts order by id'))


@api('history')
def history(a):
    w, p = ['acc=?'], [I(a, 'acc')]
    cyc = a.get('view') == 'cycles'
    for k in ('entry', 'plan'):
        if a.get(k):
            w.append('rid in (select id from rounds where %s=?)' % k if cyc else k + '=?')
            p.append(a[k])
    if a.get('fav'):
        w.append('fav>0' if a['fav'] in (1, True, '1') and not a.get('folder') else 'fav=%d' % I(a, 'folder', 1))
    if a.get('noted'):
        w.append("note<>''")
    if a.get('res') in ('win', 'loss'):
        w.append('pnl>0' if a['res'] == 'win' else 'pnl<0')
    if a.get('since'):
        w.append('t>=?')
        p.append(float(a['since']))
    if a.get('q'):
        s = '%' + str(a['q']) + '%'
        w.append(('rid in (select id from rounds where name like ? or sid like ?)' if cyc else '(name like ? or sid like ?)') + '')
        p += [s, s]
    o = dict(rate='rate desc', loss='rate', t='t desc', fav='favt desc').get(a.get('sort'), 't desc')
    n, off = min(200, I(a, 'n', 50)), I(a, 'off')
    ws = ' and '.join(w)
    if cyc:
        rs = db.q('select c.*,r.title,r.name,r.sid,r.entry,r.plan from cycles c join rounds r on r.id=c.rid where %s order by c.%s,c.id desc limit ? offset ?' % (
            ws.replace('acc=', 'c.acc=').replace('fav=', 'c.fav=').replace('fav>', 'c.fav>').replace('note<>', 'c.note<>').replace('pnl', 'c.pnl').replace('t>=', 'c.t>='), o), *p, n, off)
        tot = db.one('select count(*) n from cycles where ' + ws, *p)['n']
    else:
        rs = db.q('select id,acc,mode,entry,title,sid,name,t,secs,eq0,pnl,rate,section,n,opens,closes,wins,fees,hold,plan,fav,favt,note,counted,data from rounds where %s order by %s,id desc limit ? offset ?' % (ws, o), *p, n, off)
        tot = db.one('select count(*) n from rounds where ' + ws, *p)['n']
    for r in rs:
        d = json.loads(r['data'])
        for k in ('fills', 'curve'):
            d.pop(k, None)
        r['data'] = d
    return dict(rows=rs, total=tot, plans=[x['plan'] for x in db.q('select distinct plan from rounds where acc=?', I(a, 'acc'))])


@api('mark')
def mark(a):
    t = 'cycles' if a.get('view') == 'cycles' else 'rounds'
    if 'fav' in a:
        f = int(a['fav'] or 0)
        for i in a.get('ids') or [I(a, 'rid')]:
            db.run('update %s set fav=?,favt=case when ?=0 then 0 when fav=0 then ? else favt end where id=?' % t, f, f, time.time(), int(i))
    if 'note' in a:
        db.run('update %s set note=? where id=?' % t, str(a['note'])[:2000], I(a, 'rid'))
    return dict(ok=1)


@api('folders')
def folders(a):
    """收藏夹：1 是默认收藏夹，其余自建。"""
    L = db.kv('folders', [])
    act, i = a.get('act'), I(a, 'fid')
    nm = str(a.get('name') or '').strip()[:12]
    if act in ('new', 'name'):
        if not nm or nm in [x['name'] for x in L if x['id'] != i] + ['默认收藏夹']:
            raise Reject('名称是空的或已经有了')
    if act == 'new':
        if len(L) >= 50:
            raise Reject('最多 50 个收藏夹')
        L.append(dict(id=max([x['id'] for x in L] + [1]) + 1, name=nm))
    elif act == 'name':
        for x in L:
            if x['id'] == i:
                x['name'] = nm
    elif act == 'del' and i > 1:                       # 里面的收藏退回默认收藏夹
        L = [x for x in L if x['id'] != i]
        for t in ('rounds', 'cycles'):
            db.run('update %s set fav=1 where fav=?' % t, i)
    if act:
        db.setkv('folders', L)
    out = [dict(id=1, name='默认收藏夹')] + L
    t = 'cycles' if a.get('view') == 'cycles' else 'rounds'
    c = {r['fav']: r['n'] for r in db.q('select fav,count(*) n from %s where acc=? and fav>0 group by fav' % t, I(a, 'acc'))}
    return dict(rows=[dict(x, n=c.get(x['id'], 0)) for x in out])


@api('delround')
def delround(a):
    with db.tx():
        if a.get('all'):
            db.run('delete from cycles where acc=?', I(a, 'acc'))
            db.run('delete from rounds where acc=?', I(a, 'acc'))
        else:
            db.run('delete from cycles where rid=?', I(a, 'rid'))
            db.run('delete from rounds where id=?', I(a, 'rid'))
    return dict(ok=1)


@api('review')
def review(a):
    """历史复盘：重新取这段行情，配上当时的买卖点。"""
    r = db.one('select * from rounds where id=?', I(a, 'rid'))
    if not r:
        raise Reject('没有这条记录')
    d = json.loads(r['data'])
    s = D.series(r['sid'])
    ds = [b.date for b in s.bars]
    x0 = bisect.bisect_left(ds, d['d0'])
    cfg = dict(known=True, sid=r['sid'], date=str(d['d0']), n=max(1, min(r['n'] + 60, len(ds) - 2 - x0)) if d.get('tf') not in ('5', '60') else max(r['n'], 1), adj=d['cfg'].get('adj'), tf=d.get('tf') if d.get('tf') in ('5', '60') else 'd', pre=300, kind=d.get('kind'))
    R = rounds.Round.new(r['mode'], 'spec', cfg, None)
    R.i, R.done = len(R.rows) - 1, True
    R.title = r['title']
    v = R.view(0, True)
    rounds.LIVE.pop(R.id, None)
    off = R.s - d['s']
    k = 1.0
    if r['entry'] == 'naked' or d['cfg'].get('mult'):
        k = 1 / d['k']
    v['book']['fills'] = [dict(f, t=f['t'] + off, price=f['price'] * k) for f in d['fills']][::-1]
    v['book']['cycles'] = [dict(json.loads(c['data'])) for c in db.q('select * from cycles where rid=? order by id', r['id'])]
    v['book']['curve'] = d['curve']
    r['data'] = {k: d[k] for k in d if k not in ('fills', 'curve')}
    v['rec'] = r
    v['res'] = dict(name=r['name'], code=d.get('code'), sid=r['sid'], d0=d['d0'], d1=d['d1'], secs=r['secs'], eq0=r['eq0'], pnl=r['pnl'], rate=r['rate'], section=r['section'], opens=r['opens'], wins=r['wins'], closes=r['closes'], fees=r['fees'], buy=d['buy'], sell=d['sell'], rid=r['id'], cycles=v['book']['cycles'], lev=d['lev'])
    return v


@api('rank')
def rank(a):
    m = 'B' if a.get('mode') == 'B' else 'A'
    d = db.kv('rank_' + m, {})
    rows = [dict(season=k, bal=v['bal'], up=v['up'], down=v['down'], n=v['n'], win=v['win'], secs=v['secs'], odds=v['gain'] / v['loss'] if v['loss'] else None, log=v['log'][-200:]) for k, v in d.items()]
    rows.sort(key=lambda x: (-(x['up'] - x['down']) if m == 'B' else -x['up'], -x['bal']))
    since = {'day': 1, 'week': 7, 'month': 31}
    per = {}
    for k, n in since.items():
        g = [z['rate'] for z in db.q('select rate from rounds where mode=? and counted=1 and t>?', m, time.time() - n * 86400)]
        x = 1.0
        for z in g:
            x *= 1 + z
        per[k] = dict(n=len(g), rate=x - 1)
    return dict(rows=rows, now=stats.season(m), per=per)


@api('rankreset')
def rankreset(a):
    m = 'B' if a.get('mode') == 'B' else 'A'
    d = db.kv('rank_' + m, {})
    d.pop(stats.season(m), None)
    db.setkv('rank_' + m, d)
    return rank(a)


@api('export')
def export(a):
    i = I(a, 'acc')
    return dict(app='短线道场', v=1, rounds=db.q('select * from rounds where acc=?', i), cycles=db.q('select * from cycles where acc=?', i))


@api('import')
def imp(a):
    d, i = a.get('data') or {}, I(a, 'acc')
    if d.get('app') not in ('短线道场', '观棋K线'):
        raise Reject('不是短线道场导出的文件')
    mp = {}
    cr = [c for c in ('mode,entry,title,sid,name,t,secs,eq0,pnl,rate,section,n,opens,closes,wins,fees,hold,plan,fav,note,counted,data'.split(','))]
    cc = 't,pnl,fee,rate,side,days,fav,note,data'.split(',')
    with db.tx():
        for r in d['rounds']:
            if db.one('select 1 from rounds where acc=? and t=? and sid=?', i, r['t'], r['sid']):
                continue
            mp[r['id']] = db.run('insert into rounds(acc,reset,%s) values(?,1,%s)' % (','.join(cr), ','.join('?' * len(cr))), i, *[r.get(c) for c in cr])
        for r in d['cycles']:
            if r['rid'] in mp:
                db.run('insert into cycles(rid,acc,reset,%s) values(?,?,1,%s)' % (','.join(cc), ','.join('?' * len(cc))), mp[r['rid']], i, *[r.get(c) for c in cc])
    return dict(n=len(mp))


# ---- 品种 ----
@api('search')
def search(a):
    return dict(rows=[{k: m[k] for k in ('id', 'code', 'name', 'kind', 'board')} for m in D.search(str(a.get('q') or ''), a.get('kind') or None)])


@api('stock')
def stock(a):
    m = D.universe().get(a.get('sid'))
    if not m:
        raise Reject('没有这个品种')
    D.LIVE.s = live.series(m['id'])                      # 盘中接上当天的，只管这一个请求
    try:
        return _stock(a, m)
    finally:
        D.LIVE.s = None


def _stock(a, m):
    s = D.series(m['id'])
    n = len(s.bars)
    r = rounds.Round.new('A', 'spec', dict(known=True, sid=m['id'], date=str(s.bars[max(1, n - 2)].date), n='max', pre=min(I(a, 'n', 1500), 5000), kind=m['kind']), None)
    r.i, r.done = len(r.rows) - 1, True
    rounds.LIVE.pop(r.id, None)
    return dict(r.view(0, True), live=live.tag(m['id'], s.bars[-1].date))


@api('live')
def livev(a):
    return live.now(a['sid'], bool(a.get('m')))


@api('pulse')
def pulse(a):
    return live.pulse(a.get('act'))


@api('stockmins')
def stockmins(a):
    if a['sid'] in D.universe() and (t := live.mins(a['sid'], I(a, 'date'), a.get('au'))):
        return t
    s = D.series(a['sid'])
    x = next((k for k, b in enumerate(s.bars) if b.date == I(a, 'date')), None)
    if x is None or s.meta['kind'] in 'HU':
        return dict(m=[])
    m = D.minute(a['sid'], I(a, 'date'))
    au = None                                            # 没要，或者没取到
    if a.get('au'):
        try:
            au = D.auction(a['sid'], I(a, 'date')) if m else []
        except Exception:
            pass
    return dict(m=[z[:2] for z in m], tt=[z[2] for z in m] if s.meta['kind'] == 'F' else None, n=len(m), au=au, pre=s.ref[x], open=s.bars[x].o, l=s.limit[x])


# ---- 笔记类 ----
KINDS = ('note', 'plan', 'diary', 'tactic', 'pred', 'stocknote', 'formula', 'watch', 'folder', 'draw', 'tpl')


@api('items')
def items(a):
    k = a.get('kind')
    if k not in KINDS:
        raise Reject('类型不对')
    act = a.get('act')
    if act == 'save':
        d = a.get('data') or {}
        d.pop('chk', None)
        d.pop('mk', None)
        d.pop('last', None)                              # 读的时候附上的现价，不存
        if k == 'pred' and not a.get('iid'):
            s = D.series(d['sid'], False)
            if not s.bars:
                raise Reject('本机没有这只股票的日线')
            if d.get('dir') not in ('up', 'down') or not 1 <= I(d, 'days') <= 250:
                raise Reject('请选好方向和周期')
            d['why'] = str(d.get('why') or '').strip()[:140]
            for r in db.q("select data from items where kind='pred' and sid=?", d['sid']):
                z = json.loads(r['data'])
                if z['date'] == s.bars[-1].date and z['dir'] == d['dir'] and I(z, 'days') == I(d, 'days'):
                    raise Reject('这只股票今天已经记过一样的预测')
            d.update(date=s.bars[-1].date, price=s.bars[-1].c, name=s.meta['name'])
        if len(db.J(d)) > 12_000_000:
            raise Reject('图片太大，请缩小后再存')
        if k == 'tactic' and d.get('main') and sum(json.loads(r['data']).get('main', False) for r in db.q("select data from items where kind='tactic' and id<>?", I(a, 'iid'))) >= 3:
            raise Reject('主力战法最多 3 个')
        if a.get('iid'):
            db.run('update items set data=?,sid=? where id=? and kind=?', db.J(d), str(d.get('sid') or a.get('sid') or ''), I(a, 'iid'), k)
            i = I(a, 'iid')
        else:
            i = db.run('insert into items(kind,t,sid,data) values(?,?,?,?)', k, time.time(), str(d.get('sid') or a.get('sid') or ''), db.J(d))
        return dict(iid=i)
    if act == 'del':
        db.run('delete from items where id=? and kind=?', I(a, 'iid'), k)
        return dict(ok=1)
    rs = db.q('select * from items where kind=?' + (' and sid=?' if a.get('sid') else '') + ' order by id desc limit ' + ('100000' if k in ('formula', 'diary') else '500'), *([k, a['sid']] if a.get('sid') else [k]))
    out = [dict(json.loads(r['data']), iid=r['id'], t=r['t']) for r in rs]
    if k == 'pred':
        out = [signals.check(p) for p in out]
        f = [p for p in out if p['state'] == '到期']
        return dict(rows=out, sum=dict(n=len(out), done=len(f), win=sum(p['win'] for p in f) / len(f) if f else None, avg=sum(p['r'] for p in f) / len(f) if f else None, days=sum(int(p['days']) for p in out) / len(out) if out else None))
    if k in ('plan', 'diary'):
        now = {i: signals.last(i) for i in {p.get('sid') for p in out} if i}
        out = [dict(p, last=now.get(p.get('sid')), **(dict(chk=game.follow(p)) if p.get('sp') else dict(chk=wind.compare(p, out)) if p.get('sheet') and tide.ready() else {})) for p in out]
        if k == 'diary' and tide.ready():
            for p in out:                                # 买的时候是什么盘面、什么打法
                w = str(p.get('when') or time.strftime('%Y-%m-%d', time.localtime(p['t'])))[:10].replace('-', '')
                if p.get('side') == '买入' and p.get('sid') and p.get('price') and w.isdigit():
                    p['mk'] = tide.entry(p['sid'], int(w), float(p['price']))
    return dict(rows=out)


def _aucst():
    w = auc.want()
    return dict(run=auc.st['run'], p=auc.st['p'], err=auc.st['err'], want=auc.st['want'] if auc.st['run'] else w)


@api('aucday')
def aucday(a):
    """某一天的集合竞价，按分类给；不给日期是最近一天。"""
    if a.get('act') == 'go':
        auc.go()
    ds = auc.dates()
    d = I(a, 'date') if a.get('date') else 0
    d = d if d in ds else ds[0] if ds else 0
    v = auc.index(d) if d else None
    if not v:
        return dict(dates=ds, date=d, rows=[], st=_aucst(), t=0, live=False)
    ups = signals.ups(d)
    mine = {json.loads(r['data']).get('sid') for r in db.q("select data from items where kind='watch'")}
    U, G = D.universe(), dict(zt=[], qiang=[], up=[], dn=[], watch=[])
    for i, (_, _, p, vol, u, ref, pv, ex) in v['ix'].items():
        if i not in U or not ref or not p:
            continue
        g, r = (p / ref - 1) * 100, vol / pv * 100 if pv else None
        x = [i, U[i]['name'], p, round(g, 2), None if r is None else round(r, 2), round(p * vol), round(u / vol * 100, 1) if vol else None, ex, ups.get(i, 0)]
        if x[8]:
            G['zt'].append(x)
        if g >= 2 and r and r >= 5 and u >= 0:
            G['qiang'].append(x)
        if g >= 3:
            G['up'].append(x)
        if g <= -3:
            G['dn'].append(x)
        if i in mine:
            G['watch'].append(x)
    k = a.get('k') if a.get('k') in G else 'zt'
    L = sorted(G[k], key=dict(zt=lambda x: (-x[8], -x[3]), qiang=lambda x: -x[4], dn=lambda x: x[3]).get(k, lambda x: -x[3]))
    return dict(dates=ds, date=d, rows=[x + [D.industry(x[0])] for x in L[:200]], more=len(L) if len(L) > 200 else 0, n={k: len(z) for k, z in G.items()}, st=_aucst(), t=v['t'], live=v['live'], part=bool(v.get('part')), zw=not ups and signals._st['run'])


@api('aucone')
def aucone(a):
    """竞价图要的数据。"""
    d, i = I(a, 'date'), a['sid']
    r = (auc.index(d) or {}).get('ix', {}).get(i)
    if not r:
        raise Reject('这一天没有它的竞价')
    return dict(ref=r[5], prev=r[6] or 1, au=D.auction(i, d))


@api('hub')
def hub(a):
    """工具页每个模块上的那行小字。"""
    upd.auto()
    n = {r['kind']: r['n'] for r in db.q('select kind,count(*) n from items group by kind')}
    day = time.strftime('%Y-%m-%d')
    plans = [json.loads(r['data']) for r in db.q("select data from items where kind='plan'")]
    t = db.q("select max(t) t from items where kind='note'")[0]['t']
    k, h, b = pk.me(), hpk.stat(), quiz.books()
    return dict(n=n, due=sum(1 for p in plans if not p.get('done') and p.get('when') and str(p['when'])[:10] <= day), note=bool(t and time.strftime('%Y-%m-%d', time.localtime(t)) == day),
                pk=dict(tier=pk.tier(k['score'])[1], win=k['win'], lose=k['lose']), hpk=dict(n=h['n'], ahead=h['ahead']), quiz=dict(done=sum(x['n'] for x in b['books']), left=b['left']),
                fav=sum(db.q('select count(*) n from %s where fav>0' % x)[0]['n'] for x in ('rounds', 'cycles')))


@api('guess')
def guess_(a):
    act = a.get('act')
    if act == 'new':
        return guess.new(I(a, 'days'), a.get('pool'))
    if act == 'answer':
        return guess.answer(I(a, 'qid'), a.get('dir'), I(a, 'conf'))
    if act == 'lhb':
        return guess.lhbs(I(a, 'qid'))
    return dict(stats=guess.clear() if act == 'clear' else guess.stats(), days=guess.DAYS, pools=list(guess.POOLS.items()))


@api('watch')
def watch(a):
    """自选行情表；act=group 把一个分组整体改名或并走。"""
    if a.get('act') == 'group':
        f, t = str(a.get('from') or ''), str(a.get('to') or '').strip()[:12]
        with db.tx():
            for r in db.q("select id,data from items where kind='watch'"):
                d = json.loads(r['data'])
                if (d.get('g') or '默认') == f:
                    d['g'] = '' if t == '默认' else t
                    db.run('update items set data=? where id=?', db.J(d), r['id'])
    mood = {}
    for r in db.q("select sid,data from items where kind='stocknote' order by id"):
        mood[r['sid']] = json.loads(r['data']).get('mood')
    rows = [dict(json.loads(r['data']), iid=r['id'], t=r['t']) for r in db.q("select * from items where kind='watch' order by id desc")]
    return dict(rows=[dict(x, mood=mood.get(x.get('sid')), **signals.quote(x)) for x in rows])


@api('stocksig')
def stocksig(a):
    return dict(rows=signals.of(a.get('sid')))


@api('signals')
def sig(a):
    upd.auto()
    u = upd.go()
    return dict(signals.get(a.get('date')), upd={k: u[k] for k in ('run', 'p', 'err', 'last')})


@api('node')
def nodes(a):
    if a.get('act') == 'retry':
        node.retry()
    upd.auto()
    u = upd.go()
    return dict(node.get(a.get('date')), upd={k: u[k] for k in ('run', 'p', 'err', 'last')})


# ---- 练习册 ----
@api('books')
def books(a):
    return quiz.books()


@api('quiz')
def qz(a):
    act = a.get('act')
    if act == 'new':
        if a.get('kind') not in quiz.BOOKS:
            raise Reject('没有这本练习册')
        return quiz.new(a['kind'])
    if act == 'answer':
        return quiz.answer(I(a, 'qid'), I(a, 'k'), a.get('think') or '')
    if act == 'gate':
        return quiz.gate(I(a, 'qid'), a.get('do'))
    if act == 'fav':
        q = quiz.get(I(a, 'qid'))
        q['fav'] = bool(a.get('fav'))
        quiz.put(I(a, 'qid'), q)
        return dict(ok=1)
    if act == 'lhb':
        return quiz.lhbs(I(a, 'qid'), I(a, 'k'))
    if act == 'aucvol':
        return dict(v=quiz.aucvol(I(a, 'qid'), I(a, 'k'), [int(y) for y in (a.get('ys') or [])[:120]]))
    if act == 'list':
        return dict(rows=[dict(id=r['id'], t=r['t'], kind=r['sid'], **{k: json.loads(r['data']).get(k) for k in ('done', 'tries', 'think', 'fav')}) for r in db.q("select * from items where kind='quiz' order by id desc limit 200")])
    return quiz.show(I(a, 'qid'))


# ---- PK ----
@api('pk')
def pkk(a):
    act = a.get('act')
    if act == 'new':
        return pk.new('coin' if a.get('typ') == 'coin' else 'rank', a.get('players') or 2, a.get('base') or 1000, a.get('parts') or 1, a.get('level') or 'top')
    if act == 'info':
        return pk.info()
    if act == 'refill':
        return pk.refill()
    p = pk.get(a.get('pid'))
    with p['round'].lock:
        if act == 'item':
            return pk.item(p, a.get('k'))
        if act == 'end':
            pk.end(p, bool(a.get('surrender')))
        return pk.view(p)


@api('hpk')
def hp(a):
    act = a.get('act')
    if act == 'info':
        s = hpk.stat()
        return dict(s, log=s['log'][-50:][::-1], friends=hpk.friends())
    if act == 'add':
        return hpk.add(a.get('name'), a.get('data') or {})
    if act == 'del':
        db.run("delete from items where kind='rival' and id=?", I(a, 'fid'))
        return dict(ok=1)
    if act == 'list':
        return hpk.listing(I(a, 'fid'))
    if act == 'new':
        return hpk.new(I(a, 'rid'), I(a, 'fid'), a.get('k'), I(a, 'acc'))
    p = hpk.get(a.get('pid'))
    with p['round'].lock:
        if act == 'end':
            hpk.end(p)
        return hpk.view(p)


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'guanqi'

    def log_message(self, *a):
        pass

    def _ok(self):
        h = (self.headers.get('Host') or '').rsplit(':', 1)[0]
        o = self.headers.get('Origin')
        if web.ON:
            return web.host_ok(h, urlsplit(o).hostname or '' if o else None)
        return h in ('127.0.0.1', 'localhost') and (not o or urlsplit(o).hostname in ('127.0.0.1', 'localhost'))

    def _ip(self):
        """网页版在 nginx 后面：真实 IP 在 X-Real-IP 里，只有从本机转过来的才信。"""
        ip = self.client_address[0]
        if ip in ('127.0.0.1', '::1'):
            ip = (self.headers.get('X-Real-IP') or (self.headers.get('X-Forwarded-For') or '').split(',')[-1]).strip() or ip
        return ip

    def _send(self, code, body, ct='application/json; charset=utf-8', cache=False, head=None):
        gz = len(body) > 1500 and 'gzip' in (self.headers.get('Accept-Encoding') or '') and not ct.startswith('image')
        if gz:
            import gzip
            body = gzip.compress(body, 2)
        self.send_response(code)
        self.send_header('Content-Type', ct)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for k, v in (head or {}).items():
            self.send_header(k, v)
        if gz:
            self.send_header('Content-Encoding', 'gzip')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def do_GET(self):
        if not self._ok():
            return self._send(403, b'{}')
        p = urlsplit(self.path).path
        if p == '/ping':
            return self._send(200, b'{"app":"guanqi"}')
        f = os.path.normpath(os.path.join(WEB, p.lstrip('/') or 'index.html'))
        if not f.startswith(WEB + os.sep) or not os.path.isfile(f):
            return self._send(404, '没有这个页面'.encode())
        ct = mimetypes.guess_type(f)[0] or 'application/octet-stream'
        if f.endswith('.js'):
            ct = 'text/javascript'
        if ct.startswith('text') or ct.endswith('json'):
            ct += '; charset=utf-8'
        with open(f, 'rb') as x:
            self._send(200, x.read(), ct)

    def do_POST(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            n = -1
        if n < 0 or n > (web.BODY if web.ON else 60_000_000) or not self._ok():
            self.close_connection = True
            if 0 < n < 1_000_000:                        # 不读完就断开，Windows 上对方可能收不到这个 403
                self.rfile.read(n)
            return self._send(403, b'{}')
        body = self.rfile.read(n)
        if not web.ON:
            return self._post(body)
        ip = self._ip()
        if web.slow(ip) or b'"login"' in body and web.slow(ip + '|login', 600, 10):     # 验证码十分钟最多试 10 次
            return self._send(429, '{"error":"点得太快了，歇一会儿再试"}'.encode())
        s = web.Session(self.headers.get('Cookie'))
        s.enter()
        try:
            self._post(body, s)
        finally:
            s.leave()

    def _post(self, body, s=None):
        head = {'Set-Cookie': s.cookie()} if s and s.cookie() else None
        try:
            name = urlsplit(self.path).path.rsplit('/', 1)[-1]
            fn = API[name]
            a = json.loads(body or b'{}')
            if not isinstance(a, dict):
                raise Reject('参数不对')
            no = web.allowed(name, a) if s else None
            if no:
                raise Reject(no)
            r = fn(a)
        except (Reject, pick.NoPick, D.DataError) as e:
            r = dict(error=str(e))
        except KeyError as e:
            traceback.print_exc()
            r = dict(error='缺少参数 %s' % e)
        except Exception as e:
            traceback.print_exc()
            r = dict(error='出错了：%s' % e if not s else '出错了，请刷新再试')   # 网页版不把程序内部的报错给外人看
        self._send(200, json.dumps(r, ensure_ascii=False, separators=(',', ':')).encode(), head=head)


class S(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64                              # 默认只排 5 个，电脑忙时同时要十几个文件会有被拒的
    allow_reuse_address = os.name != 'nt'                # 安卓上重开程序时端口还没完全释放也能用


def _open():
    if '--open' in sys.argv:
        import webbrowser
        webbrowser.open('http://127.0.0.1:%d/' % PORT)


def job(limit=900):
    """电脑上的计划任务用（main.py --job）：不开界面，把到点的竞价、日线取完就退出。
    程序已经开着就什么也不做，它自己会到点取。"""
    import socket
    with socket.socket() as k:
        if k.connect_ex(('127.0.0.1', PORT)) == 0:
            print('短线道场开着，它自己会到点下载')
            return 0
    db.con()
    fetch.start()
    end = time.time() + 300
    while not fetch.st['ok'] and fetch.st.get('run') and time.time() < end:
        time.sleep(.5)
    if not fetch.st['ok']:
        print('行情还没准备好：', fetch.st.get('err') or fetch.st.get('t'))
        return 1
    auc.once(limit)
    from . import tdxsync
    if tdxsync.need():
        tdxsync.run()
    print('竞价到', (auc.dates() or ['-'])[0], '日线到', upd.ends(), auc.st['err'] or upd._st['err'] or '')
    return 0


def main():
    if '--job' in sys.argv:
        return job()
    if web.ON:
        web.start()
    else:
        db.con()
        pick.RULES.update(db.kv('rules', {}))
    try:
        s = S(('127.0.0.1', PORT), H)
    except OSError:
        _open()
        print('端口 %d 已被占用，短线道场可能已经在运行：http://127.0.0.1:%d/' % (PORT, PORT))
        return 1
    fetch.start()
    if fetch.st['ok']:
        threading.Thread(target=D.universe, daemon=True).start()
    auc.start()
    _open()
    if web.ON:
        print('短线道场网页版已启动：本机 127.0.0.1:%d，对外域名 %s（前面要有 nginx 转发）' % (PORT, ', '.join(sorted(web.HOSTS))))
    else:
        print('短线道场已启动：http://127.0.0.1:%d/  （关闭这个窗口就会停止）' % PORT)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
