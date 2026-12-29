"""准备安装包里的程序：python -X utf8 android/pack.py
默认只放程序，行情由手机第一次打开时自己取。加 --full 会把本机通达信的日线和自己的公式也放进去，装好就能用；这种包只给自己用，不要发布。"""
import os, sys, json, lzma, io, zipfile, struct, sqlite3, time, shutil
import concurrent.futures as cf
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(H); sys.path.insert(0, R)
from gq import data as D, node, tdxind, spots
OUT = os.path.join(H, 'app', 'src', 'main', 'assets', 'pack')


def xz(b):
    return lzma.compress(b, preset=9)


def put(n, b):
    with open(os.path.join(OUT, n), 'wb') as f:
        f.write(b)
    return len(b)


def block(k, L):
    return k, xz(b''.join(b''.join(d[j::32] for j in range(32)) for _, d in L)), [[r, len(d) // 32] for r, d in L]


def main():
    shutil.rmtree(OUT, True); os.makedirs(OUT)
    # 程序
    z = io.BytesIO()
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as f:
        for b in ('gq', 'web'):
            for p, ds, fs in os.walk(os.path.join(R, b)):
                for n in fs:
                    if '__pycache__' not in p and not n.endswith('.pyc'):
                        a = os.path.join(p, n); f.write(a, os.path.relpath(a, R).replace('\\', '/'))
    print('code', put('code.zip', z.getvalue()))
    ver = time.strftime('%Y%m%d%H%M%S')
    if '--full' not in sys.argv:
        put('index.json', json.dumps(dict(ver=ver)).encode())
        return
    T = D.TDX; HQ = os.path.join(T, 'T0002', 'hq_cache')
    # 日线
    fs = []
    for i, m in D.universe().items():
        if m['kind'] in 'AIEC':
            fs.append((i[:2], i[:2] + ('999999' if i == 'sh000001' else i[2:])))
    fs += [('sh', f[:8]) for f in os.listdir(os.path.join(T, 'vipdoc', 'sh', 'lday')) if f.startswith('sh881')]
    L = []
    for mk, n in sorted(set(fs)):
        r = 'vipdoc/%s/lday/%s.day' % (mk, n); p = os.path.join(T, r)
        if os.path.exists(p):
            d = open(p, 'rb').read(); L.append((r, d[:len(d) // 32 * 32]))
    B = [L[k:k + 300] for k in range(0, len(L), 300)]; idx = {}; tot = 0
    with cf.ProcessPoolExecutor(6) as ex:
        for k, b, q in ex.map(block, range(len(B)), B):
            tot += put('d%02d.xz' % k, b); idx[k] = q
    print('days', len(L), tot)
    # 名称和行业：名称表只留有日线的
    keep = {r[-10:-4] for r, _ in L}; small = {}
    for mk in ('sh', 'sz', 'bj'):
        d = open(os.path.join(HQ, mk + 's.tnf'), 'rb').read()
        small['T0002/hq_cache/%ss.tnf' % mk] = d[:50] + b''.join(d[i:i + 360] for i in range(50, len(d) - 359, 360) if d[i:i + 6].decode('ascii', 'ignore') in keep)
    for n in ('tdxhy.cfg', 'tdxzs.cfg', 'tdxzs3.cfg'):
        small['T0002/hq_cache/' + n] = open(os.path.join(HQ, n), 'rb').read()
    t = open(os.path.join(T, 'incon.dat'), 'rb').read(); a = t.index(b'#TDXNHY'); small['incon.dat'] = t[a:t.index(b'######', a) + 6]
    # 算好的结果：指标表、公司资料、自由流通股本、短线候选表、形态选股、节点选股
    node.get(); [time.sleep(1) for _ in iter(lambda: node._st['run'], False)]; tdxind.load(); D.profile('sh600000'); D.free_shares('sh600000'); spots.table()
    for n in ('tdxind', 'profiles', 'freeshares', spots.KEY, 'signals2', node.KEY):
        p = D._cpath(n)
        if os.path.exists(p):
            small['cache/' + os.path.basename(p)] = open(p, 'rb').read()
        else:
            print('缺', n)
    ids = [i for i, m in D.universe().items() if m['kind'] in 'AE']
    with cf.ThreadPoolExecutor(12) as ex:
        ev = dict(zip(ids, ex.map(D.events, ids)))
    print('除权', len(ev), sum(map(bool, ev.values())))
    small['cache/xall.json.gz'] = __import__('gzip').compress(json.dumps(ev, separators=(',', ':')).encode(), 9)
    z = io.BytesIO()
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as f:
        for n, b in small.items():
            f.writestr(n, b)
    print('small', put('small.zip', z.getvalue()))
    ku = os.path.join(R, 'data', 'gsku.db')
    if os.path.exists(ku):
        with open(ku, 'rb') as f:
            print('ku', put('ku.xz', xz(f.read())))
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(R, 'data', 'guanqi.db').replace('\\', '/'), uri=True)
    fm = c.execute("select kind,t,sid,data from items where kind='formula' order by id").fetchall(); c.close()
    print('公式', len(fm), put('formulas.json', json.dumps(fm, ensure_ascii=False).encode()))
    put('index.json', json.dumps(dict(ver=ver, full=1, days=idx, last=spots.table()['last'])).encode())


if __name__ == '__main__':
    main()
