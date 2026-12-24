"""把程序补下来的日线写回本机通达信（vipdoc\\*\\lday\\*.day），这样打开通达信也是最新的。
默认不写：data 文件夹里有「同步到通达信.txt」才写（设置自动下载.ps1 会建）。
只接通达信还没有的日子；收盘后核对过、和通达信最后一根同一天但不一样的，改掉那一根。别的字节不动。"""
import os, re, struct, threading, time
from . import data as D

_l = threading.Lock()
_done = [None]                                           # 上次同步时补日线文件的 (大小, 修改时间)
st = dict(n=0, err='', t=0.0)


def flag():
    return os.path.join(D.HOME, 'data', '同步到通达信.txt')


def on():
    return D.OVER and os.path.exists(flag())


_CODE = re.compile(r'(sh|sz|bj)[0-9a-z]{6}')


def _good(r):
    """像样的一根日线：日期在 1990 年到明天之间，开高低收都大于 0，高 >= 低。"""
    d, o, h, l, c = struct.unpack('<IIIII', r[:20])
    return 19900101 <= d <= int(time.strftime('%Y%m%d', time.localtime(time.time() + 86400))) and min(o, h, l, c) > 0 and h >= l


def _path(i):
    c = '999999' if i == 'sh000001' else i[2:]
    return os.path.join(D.TDX, 'vipdoc', i[:2], 'lday', i[:2] + c + '.day')


def _stamp():
    try:
        s = os.stat(D._mpath())
        return s.st_size, s.st_mtime
    except OSError:
        return None


def need():
    return on() and _stamp() is not None and _stamp() != _done[0]


def one(i, b):
    """把补的日线 b（若干个 32 字节）接到通达信的文件后面，返回改了几根。"""
    if not _CODE.fullmatch(i):                           # 代码不像样就不碰，免得路径跑到通达信目录外面
        return 0
    p = _path(i)
    if not os.path.isdir(os.path.dirname(p)):
        return 0
    if not os.path.exists(p):                            # 新上市的，通达信还没有这个文件
        open(p, 'wb').close()
    with open(p, 'r+b') as f:                            # 不能用 a+b：追加模式下改最后一根也会写到末尾
        f.seek(0, 2)
        n = f.tell() // 32
        f.truncate(n * 32)                               # 半截的尾巴丢掉
        last = b''
        if n:
            f.seek((n - 1) * 32)
            last = f.read(32)
        d0 = struct.unpack('<I', last[:4])[0] if last else 0
        rows = sorted((r for r in (b[k:k + 32] for k in range(0, len(b) - 31, 32)) if _good(r)), key=lambda r: r[:4][::-1])
        k = 0
        same = next((r for r in rows if r[:4] == last[:4]), None) if last else None
        if same and same[:28] != last[:28]:              # 同一天但核对后变了
            f.seek((n - 1) * 32)
            f.write(same)
            k += 1
        new = [r for r in rows if struct.unpack('<I', r[:4])[0] > d0]
        if new:
            f.seek(n * 32)
            f.write(b''.join(new))
        return k + len(new)


def run():
    """同步全部，返回改了几只。"""
    import time
    with _l:
        s = _stamp()
        n = 0
        try:
            with D._mlock:
                m = dict(D._mget())
            for i, b in m.items():
                try:
                    n += bool(one(i, b))
                except OSError as e:
                    st['err'] = '%s：%s' % (i, e)
            _done[0] = s
            st.update(n=n, t=time.time())
            if n:
                print('写回通达信：%d 只' % n)
        except Exception as e:
            st['err'] = str(e) or repr(e)
            print('写回通达信没有成功：', st['err'])
        return n
