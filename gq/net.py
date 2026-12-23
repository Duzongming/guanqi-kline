"""联网：代理软件开了虚拟网卡（TUN）时会接管全部流量，通达信行情会断。
这里只让本程序自己的连接从真实网卡出去，不改系统和代理软件的任何设置。没开 TUN 时和普通连接一样。"""
import json, re, socket, subprocess, threading, time, http.client, urllib.request

_lock = threading.Lock()
_src = [0, None]
_dns = {}
_REAL = socket.create_connection


def _fake(ip):
    return ip.startswith(('198.18.', '198.19.'))


def _default():
    """系统现在往外发包用的本机地址。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('223.5.5.5', 53))
        return s.getsockname()[0]
    except OSError:
        return ''
    finally:
        s.close()


def routes(text):
    """route print 的默认路由 → [(跃点, 本机地址)]，去掉虚拟网卡。"""
    r = re.findall(r'^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)\s+(\d+\.\d+\.\d+\.\d+)\s+(\d+)', text, re.M)
    return sorted((int(m), ip) for gw, ip, m in r if not _fake(ip) and not _fake(gw))


def source():
    """被虚拟网卡接管时返回真实网卡的地址，否则 None。30 秒查一次。"""
    with _lock:
        if time.time() - _src[0] < 30:
            return _src[1]
        ip = None
        try:
            if _fake(_default()):
                t = subprocess.run(['route', 'print', '-4'], capture_output=True, timeout=5, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout.decode('gbk', 'ignore')
                r = routes(t)
                ip = r[0][1] if r else None
        except Exception:
            ip = None
        _src[:] = [time.time(), ip]
        return ip


def answer(text):
    """DNS 查询结果（JSON）里的第一个 A 记录。"""
    for a in json.loads(text).get('Answer') or []:
        if a.get('type') == 1 and not _fake(a['data']):
            return a['data']
    return None


def _resolve(host, src):
    """真实网卡上的 53 端口也会被虚拟网卡拦，所以用 HTTPS 查域名。"""
    if re.fullmatch(r'[\d.]+', host):
        return host
    c = _dns.get(host)
    if c and time.time() - c[0] < (600 if c[1] else 60):
        if c[1]:
            return c[1]
        raise OSError('域名解析失败：' + host)
    ip = None
    for d in ('223.5.5.5', '223.6.6.6'):
        h = http.client.HTTPSConnection(d, timeout=2, source_address=(src, 0))
        try:
            h.request('GET', '/resolve?name=%s&type=1' % host)
            ip = answer(h.getresponse().read())
            if ip:
                break
        except (OSError, ValueError, http.client.HTTPException):
            pass
        finally:
            h.close()
    _dns[host] = (time.time(), ip)
    if not ip:
        raise OSError('域名解析失败：' + host)
    return ip


def connect(addr, timeout=5, source_address=None):
    src = source()
    if src:
        try:
            return _REAL((_resolve(addr[0], src), addr[1]), timeout, (src, 0))
        except OSError:
            pass
    return _REAL(addr, timeout)


class _S(http.client.HTTPSConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = connect


class _P(http.client.HTTPConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = connect


class _HS(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_S, req)


class _HP(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_P, req)


opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _HS(), _HP())   # 国内行情直连，不走代理
