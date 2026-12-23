"""手机版入口：把安装包里的程序解开，第一次打开时取行情，然后在手机里启动本机服务。"""
import os, sys, json, zipfile, lzma, threading, time, traceback
st = dict(p=0.0, t='正在启动', ok=0, err='')
P = 'assets/pack/'
PORT = 8720


def _w(p, b):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + '.tmp', 'wb') as f:
        f.write(b)
    os.replace(p + '.tmp', p)


def _unpack(z, root):
    x = json.loads(z.read(P + 'index.json'))
    mark = os.path.join(root, 'ver.txt')
    if os.path.exists(mark) and open(mark).read() == x['ver']:
        return
    app, tdx = os.path.join(root, 'app'), os.path.join(root, 'tdx')
    import io
    with zipfile.ZipFile(io.BytesIO(z.read(P + 'code.zip'))) as c:
        for n in c.namelist():
            _w(os.path.join(app, n), c.read(n))
    _w(os.path.join(app, 'data', '通达信目录.txt'), tdx.encode())
    if x.get('full'):                                    # 自己打的完整包：行情和公式都在包里，见 android/pack.py
        _full(z, root, x, app, tdx)
    _w(mark, x['ver'].encode())


def _full(z, root, x, app, tdx):
    import io
    st['t'] = '第一次打开，正在准备行情数据'
    with zipfile.ZipFile(io.BytesIO(z.read(P + 'small.zip'))) as c:
        for n in c.namelist():
            if n.startswith('cache/'):
                _w(os.path.join(app, 'data', n), c.read(n))
            else:
                _w(os.path.join(tdx, n), c.read(n))
    if P + 'ku.xz' in z.namelist():
        _w(os.path.join(app, 'data', 'gsku.db'), lzma.decompress(z.read(P + 'ku.xz')))
    D = x['days']
    for q, (k, L) in enumerate(D.items()):
        b, p = lzma.decompress(z.read(P + 'd%02d.xz' % int(k))), 0
        for r, n in L:
            f = os.path.join(tdx, r)
            if not (os.path.exists(f) and os.path.getsize(f) >= n * 32):        # 手机上已经更新到更后面的不动
                o = bytearray(n * 32)
                for j in range(32):
                    o[j::32] = b[p + j * n:p + j * n + n]
                _w(f, o)
            p += n * 32
        st['p'] = (q + 1) / len(D)
    if not os.path.exists(os.path.join(root, 'seeded')):
        sys.path.insert(0, app)
        from gq import db
        for r in json.loads(z.read(P + 'formulas.json')):
            db.run('insert into items(kind,t,sid,data) values(?,?,?,?)', *r)
        _w(os.path.join(root, 'seeded'), b'1')


def _go(apk, root):
    try:
        os.environ['GQ_APP'] = '1'
        f = os.statvfs(root)
        if not os.path.exists(os.path.join(root, 'tdx')) and f.f_bavail * f.f_frsize < 600e6:
            raise IOError('手机剩余空间不够，至少要 600MB')
        with zipfile.ZipFile(apk) as z:
            _unpack(z, root)
        app = os.path.join(root, 'app')
        if app not in sys.path:
            sys.path.insert(0, app)
        os.environ['GQ_PORT'] = str(PORT)
        from gq import server, fetch
        fetch.start()
        while not fetch.st['ok']:
            st.update(t=fetch.st['t'], p=fetch.st['p'])
            if fetch.st['err']:
                raise IOError(fetch.st['err'])
            time.sleep(.3)
        # 先把行情更新到最新再进去；网络不好可以点「先进去」
        from gq import upd, spots, data
        while fetch.st.get('bg') and not st.get('skip'):
            if upd._st['run']:
                p = upd._st['p']
                st.update(t='正在更新行情' if p else '正在检查行情更新', p=p, can=1)
            elif not fetch.st['run'] or fetch.st['ok']:
                st.update(t='正在整理候选股票', p=spots._st.get('p', 0), can=1)
            time.sleep(.2)
        data.EASE = True
        st.update(t='更新没有成功，先用已有的行情' if upd._st['err'] else '正在启动', p=0, can=0)
        t = threading.Thread(target=server.main, daemon=True)
        t.start()
        import socket
        for _ in range(100):
            try:
                socket.create_connection(('127.0.0.1', PORT), 1).close()
                break
            except OSError:
                if not t.is_alive():
                    raise IOError('端口 %d 被别的程序占用' % PORT)
                time.sleep(.1)
        st['ok'] = 1
    except Exception as e:
        traceback.print_exc()
        st['err'] = str(e) or repr(e)


_t = None


def start(apk, root):
    global _t
    if _t is None or st['err'] and not _t.is_alive():
        st.update(err='', ok=0)
        _t = threading.Thread(target=_go, args=(apk, root), daemon=True)
        _t.start()


def skip():
    st['skip'] = 1


def resume():
    """切回来时看一眼有没有该取的（当天竞价、收盘后的日线），有就在后台补上。"""
    if st['ok']:
        from gq import auc
        auc.tick()


def job(apk, root):
    """系统闹钟到点叫起来的：把当天的竞价或日线取完再返回。界面没开也能跑。"""
    start(apk, root)
    end = time.time() + 300
    while not st['ok'] and not st['err'] and time.time() < end:
        time.sleep(.5)
    if st['ok']:
        from gq import auc
        auc.once()


def status():
    return json.dumps(st, ensure_ascii=False)
