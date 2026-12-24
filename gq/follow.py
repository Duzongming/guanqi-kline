"""跟榜复盘：开仓前三天内最近一张龙虎榜上，是哪类席位在净买；分类看自己跟着做赚不赚钱。"""
import bisect, json, time
from . import db, lhb, seat

NAME = {'j': '机构', 'h': '北向', 's': '北向', 'w': '外资券商'}
ORDER = ('机构', '北向', '外资券商', '点火王', '接力王', '一日游', '格局王', '砸盘王', '疑似量化', '疑似散户', '其他营业部')


def who(sid, d, days=4):
    """d 这天收盘后能看到的、days 个自然日内最近一张当天榜上净买的几类席位 → (榜的日期, [类])；没上榜是 (0, [])。"""
    m = lhb.of(sid, d)
    L = sorted(m)
    k = bisect.bisect_right(L, d) - 1
    if k < 0 or _gap(L[k], d) > days:
        return 0, []
    q = m[L[k]][0]
    o = set()
    for n, b, s in q['B']:
        if b <= s:
            continue
        t = NAME.get(lhb.typ(n))
        if t:
            o.add(t)
        if lhb.kind(n):
            continue
        p = seat.prof(n, L[k]) or {}
        o.update(p.get('t') or ())
        if p.get('k'):
            o.add('@' + p['k'])
        if not t and not p.get('t') and not p.get('k'):
            o.add('其他营业部')
    return L[k], sorted(o, key=lambda x: (ORDER.index(x) if x in ORDER else 99, x))


def _gap(a, b):
    f = lambda d: lhb.dt.date(d // 10000, d // 100 % 100, d % 100)
    return (f(b) - f(a)).days


def stat(acc, rid=0):
    """acc 的全部做多记录按类合计；给了 rid 就只列那一局的每一笔。"""
    R = db.q('select c.rate,c.pnl,c.data,r.sid,r.data rd from cycles c join rounds r on r.id=c.rid where c.side>0 and %s order by c.id' % ('c.rid=?' if rid else 'c.acc=? and c.reset=0'), rid or acc)[-3000:]
    G, no, miss, one, end = {}, [], 0, [], time.time() + 6
    for c in reversed(R):                                # 从最近的算起；没有整套榜要逐只联网，到点就先给出已有的，下次接着补
        if time.time() > end:
            miss += 1
            break
        if (json.loads(c['rd']).get('kind') or 'A') not in 'AC':
            continue
        d = json.loads(c['data'])
        v = d.get('dv') or 0
        if not v:                                        # 以前的记录没记看到哪天：按开仓前一天算
            v = d.get('d0') and int((lhb.dt.datetime.strptime(str(d['d0']), '%Y%m%d') - lhb.dt.timedelta(days=1)).strftime('%Y%m%d'))
        if not v:
            continue
        try:
            at, T = who(c['sid'], v)
        except Exception:                                # 没联网取到：不算进去，也说明白
            miss += 1
            if miss > 3:
                break
            continue
        if rid:
            one.append(dict(rate=c['rate'], at=at, t=T))
        if not at:
            no.append(c['rate'])
        for t in T:
            G.setdefault(t, []).append(c['rate'])
    f = lambda k, L: dict(k=k, n=len(L), win=sum(x > 0 for x in L) / len(L), avg=sum(L) / len(L))
    return dict(rows=[f(k, G[k]) for k in sorted(G, key=lambda x: (ORDER.index(x) if x in ORDER else 99, -len(G[x])))], no=f('没上榜', no) if no else None, miss=miss, one=one[::-1])
