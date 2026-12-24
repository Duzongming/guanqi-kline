"""快速练手：给一段不告诉名字的真实K线，猜几天后涨还是跌，马上揭晓。题目只用本机日线。"""
import time, json, bisect
from . import data as D, pick as P, db, quiz, brain, rounds
from .engine import Reject

DAYS = (1, 3, 5, 10, 20)
POOLS = {'any': '随机', 'zt': '涨停后', 'zhaban': '炸板后', 'tupo': '放量突破', 'hot': '强势股', 'cai': '缩量回踩', 'chaodi': '超跌', 'gao': '高位长阴'}
SHOW, AFT, FLAT = 250, 20, .003


def _at(q):
    s = D.series(q['sid'], False)
    x = bisect.bisect_left([b.date for b in s.bars], q['date'])
    if x >= len(s.bars) or s.bars[x].date != q['date']:
        raise Reject('这道题的行情找不到了，请换一题')
    return s, x


def _ret(s, x, n):
    return s.bars[x + n].c * s.factor[x + n] / (s.bars[x].c * s.factor[x]) - 1


def new(days, pool):
    days = int(days)
    if days not in DAYS or pool not in POOLS:
        raise Reject('没有这种练法')
    for _ in range(12):                                  # 几乎没动的不出：猜哪边都没意思
        try:
            s, x = P.pick('A', pool, AFT, {'from': '202112', 'nost': True})
        except P.NoPick as e:
            raise Reject(str(e))
        i, d = s.meta['id'], s.bars[x].date
        s, x = _at(dict(sid=i, date=d))
        if x + AFT < len(s.bars) and abs(_ret(s, x, days)) >= FLAT:
            break
    else:
        raise Reject('这次没抽到，请再点一次')
    db.run("delete from items where kind='guess' and data not like '%\"ok\":%'")          # 没答的那题不留
    q = dict(sid=i, date=d, days=days, pool=pool)
    return dict(id=db.run('insert into items(kind,t,sid,data) values(?,?,?,?)', 'guess', time.time(), i, db.J(q)), days=days, pool=pool, bars=quiz.bars(i, x - SHOW + 1, x))


def _master(q):
    """大师电脑对同一题的看法：只练过一天和五天的。返回估计的涨幅，没有就是 None。"""
    if q['days'] not in (1, 5):
        return None
    try:
        r = rounds.Round.new('A', 'spec', dict(sid=q['sid'], date=str(q['date']), n=1, pre=500, kind='A'), None)
        rounds.LIVE.pop(r.id, None)
        return brain.guess(r.rows, r.s, r.s, q['date'])[0][q['days'] == 5]
    except Exception:
        return None


def answer(qid, way, conf):
    r = db.one("select * from items where id=? and kind='guess'", qid)
    if not r:
        raise Reject('这道题已经换掉了，请点下一题')
    q = json.loads(r['data'])
    if 'ok' in q:
        raise Reject('这道题已经答过了')
    if way not in ('up', 'down'):
        raise Reject('请选看涨或看跌')
    s, x = _at(q)
    v, g = _ret(s, x, q['days']), _master(q)
    q.update(dir=way, conf=min(3, max(1, int(conf or 1))), r=round(v, 5), ok=(v > 0) == (way == 'up'))
    if g is not None:
        q['ai'] = 'up' if g > 0 else 'down'
    db.run('update items set data=?,t=? where id=?', db.J(q), time.time(), qid)
    a = max(0, x - SHOW + 1)
    return dict(q, name=s.meta['name'], code=s.meta['code'], after=quiz.bars(q['sid'], a, x + AFT, x)[x - a + 1:], stats=stats())


def lhbs(qid):
    """题目图上的龙虎榜；没答之前只到最后一根。"""
    r = db.one("select * from items where id=? and kind='guess'", qid)
    if not r:
        return dict(v={}, p=[])
    q = json.loads(r['data'])
    s, x = _at(q)
    return quiz.onbars(q['sid'], max(0, x - SHOW + 1), x + AFT if 'ok' in q else x)


def _sum(L):
    n = len(L)
    return dict(n=n, win=sum(q['ok'] for q in L) / n, avg=sum(q['r'] * (1 if q['dir'] == 'up' else -1) for q in L) / n) if n else dict(n=0, win=None, avg=None)


def stats():
    L = [q for q in (json.loads(r['data']) for r in db.q("select data from items where kind='guess' order by t desc,id desc limit 5000")) if 'ok' in q]
    ai = [q for q in L if 'ai' in q]
    run = next((k for k, q in enumerate(L) if not q['ok']), len(L))
    by = lambda k, T: [dict(n0=t, **_sum([q for q in L if q[k] == v])) for v, t in T if any(q[k] == v for q in L)]
    return dict(_sum(L), run=run, last=[q['ok'] for q in L[:20]][::-1], allup=sum(q['r'] > 0 for q in L) / len(L) if L else None,
                ai=dict(n=len(ai), win=sum((q['r'] > 0) == (q['ai'] == 'up') for q in ai) / len(ai), me=sum(q['ok'] for q in ai) / len(ai)) if ai else None,
                by=[['方向', by('dir', (('up', '看涨'), ('down', '看跌')))], ['把握', by('conf', ((1, '一般'), (2, '较有把握'), (3, '很有把握')))],
                    ['天数', by('days', [(d, '%d 天后' % d) for d in DAYS])], ['行情', by('pool', POOLS.items())]])


def clear():
    db.run("delete from items where kind='guess'")
    return stats()
