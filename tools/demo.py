"""造一份假行情，没有通达信、连不上行情服务器时也能打开每个页面：python tools/demo.py [目录]
股票名称、代码、涨跌都是随机造的，只用来看界面和测流程，不能拿来验证选股成绩。默认放 .demo/，不进仓库。
打开：GQ_HOME=.demo GQ_NOFIND=1 GQ_NOAUTO=1 GQ_NOGATE=1 GQ_DESK=1 python main.py"""
import datetime as dt, json, os, random, struct, sys, time
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
HOME = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(R, '.demo'))
if os.path.exists(os.path.join(HOME, 'data')) and not os.path.exists(os.path.join(HOME, 'demo.txt')):
    sys.exit('%s 里已经有别的数据，换个目录' % HOME)            # 绝不写进真的数据目录
os.makedirs(HOME, exist_ok=True)
open(os.path.join(HOME, 'demo.txt'), 'w', encoding='utf-8').write('这里全是造出来的假行情，可以整个删掉\n')
os.environ.update(GQ_HOME=HOME, GQ_NOFIND='1')
from gq import data as D, fetch

N, BIG, IND = 300, 60, 12


def days():
    d, o = dt.date.today(), []
    if dt.datetime.now().hour < 16:
        d -= dt.timedelta(1)
    while d > dt.date(2021, 6, 1):
        if d.weekday() < 5:
            o.append(int(d.strftime('%Y%m%d')))
        d -= dt.timedelta(1)
    return o[::-1]


def stock(g, ds, mood, big, st):
    """一只的日线：平时小幅波动，偶尔涨停，涨停后有机会连板。"""
    p, r, out = g.uniform(4, 30), 0, []
    lim, base = .2 if big else .1, g.uniform(2e5, 3e6)
    for d, m in zip(ds, mood):
        a, z = D.rnd(p * (1 + lim)), D.rnd(p * (1 - lim))
        if g.random() < (min(.55, .22 + .06 * r) if r else .006) * (1 + m * 12):
            r, c = r + 1, a
        else:
            c = D.rnd(p * (1 + max(-lim + .002, min(lim - .01, g.gauss(m - (.02 if r else 0) - (p > 60) * .01 + (p < 4) * .01, .022)))))
            r = 0
        o = D.rnd(min(a, max(z, p + (c - p) * g.random() * 1.1)))
        h, l = min(a, D.rnd(max(o, c) * (1 + g.random() * .012))), max(z, D.rnd(min(o, c) * (1 - g.random() * .012)))
        v = base * (1 + g.random() + r)
        out.append((d, o, h, l, c, v))
        p = c
    return out


def save(i, B):
    f = os.path.join(D.TDX, 'vipdoc', i[:2], 'lday', i[:2] + ('999999' if i == 'sh000001' else i[2:]) + '.day')
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, 'wb') as h:
        h.write(b''.join(struct.pack('<IIIIIfII', d, *[int(x * 100 + .5) for x in (o, a, l, c)], v * c, int(v), 0) for d, o, a, l, c, v in B))


def main():
    g, ds = random.Random(7), days()
    mood, m = [], 0.0
    for _ in ds:
        m = m * .8 + g.gauss(0, .006)
        mood.append(m)
    ids = ['sh%d' % (600001 + k) for k in range(N // 2)] + ['sz%06d' % (2001 + k) for k in range(N - N // 2)] + ['sz%d' % (300001 + k) for k in range(BIG)]
    ev = {}
    for k, i in enumerate(ids):
        B = stock(g, ds, mood, i[2:5] == '300', k)
        save(i, B)
        q = round(g.uniform(8e3, 6e4), 2)                       # 流通股本，单位万股
        ev[i] = [dict(date=20200101, cat=5, liutong=q, zong=q)]
    for n, (i, _) in enumerate(D.INDEXES):
        p, B = 3000.0, []
        for d, m in zip(ds, mood):
            c = p * (1 + m * .6 + g.gauss(0, .004))
            B.append((d, p, max(p, c) * 1.003, min(p, c) * .997, c, 2e8))
            p = c
        save(i, B)
    names = {i: '示例%03d' % (k + 1) for k, i in enumerate(ids)}
    names.update(D.INDEXES)
    for mk in ('sh', 'sz', 'bj'):
        fetch._w(os.path.join(fetch.HQ, mk + 's.tnf'), fetch.tnf([(i[2:], n) for i, n in names.items() if i[:2] == mk]))
    fetch._w(os.path.join(fetch.HQ, 'tdxzs.cfg'), ''.join('示例行业%d|88%04d|2|1|0|T%04d\n' % (k + 1, 1 + k, 101 + k) for k in range(IND)).encode('gbk'))
    fetch._w(os.path.join(fetch.HQ, 'tdxhy.cfg'), ''.join('%d|%s|T%04d\n' % (i[:2] == 'sh', i[2:], 101 + k % IND) for k, i in enumerate(ids)).encode('gbk'))
    D.cput('xall', ev)
    fetch._w('fetch.json', json.dumps(dict(phase=2, last=ds[-1], listed=time.time())).encode())
    print('假行情造好了：%d 只，%d ～ %d，在 %s' % (len(ids), ds[0], ds[-1], HOME))


if __name__ == '__main__':
    main()
