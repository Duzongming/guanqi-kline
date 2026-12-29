"""电脑窗口版入口（Windows / macOS 安装包用）：后台启动本机服务，用系统自带的网页组件开一个窗口，关窗就退出。"""
import json, os, sys, threading, time, urllib.request

from gq import VERSION


def home():
    """训练记录和行情放在用户目录，升级程序不会丢。"""
    if sys.platform == 'darwin':
        b = os.path.expanduser('~/Library/Application Support')
    elif os.name == 'nt':
        b = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    else:
        b = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    return os.path.join(b, 'guanqi-kline')


def alive(port):
    """这个端口上是不是短线道场。"""
    try:
        o = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return json.loads(o.open('http://127.0.0.1:%d/ping' % port, timeout=2).read()).get('app') == 'guanqi'
    except (OSError, ValueError):
        return False


def main():
    h = os.environ.setdefault('GQ_HOME', home())
    os.makedirs(os.path.join(h, 'data'), exist_ok=True)
    os.environ['GQ_DESK'] = '1'
    job = '--job' in sys.argv                                         # 计划任务叫起来的：不开窗口，取完就退出
    if sys.stdout is None or getattr(sys, 'frozen', False):           # 窗口程序没有控制台，日志写文件，每次启动重写
        sys.stdout = sys.stderr = open(os.path.join(h, '自动下载日志.txt' if job else '运行日志.txt'), 'a' if job else 'w', encoding='utf-8', buffering=1)
    print('短线道场', VERSION, sys.platform, time.strftime('%Y-%m-%d %H:%M:%S') if job else '')
    if job:
        from gq import server
        return server.job()
    port = int(os.environ.get('GQ_PORT') or 8720)
    if not alive(port):                                               # 已经开着一个就只再开个窗口
        from gq import server
        t = threading.Thread(target=server.main, daemon=True)
        t.start()
        for _ in range(150):
            if alive(port) or not t.is_alive():
                break
            time.sleep(.1)
    url, ok = 'http://127.0.0.1:%d/' % port, alive(port)
    if '--check' in sys.argv:                                         # 自动构建后的自检：不开窗口
        from gq import brain, hope, node
        try:                                                          # 三份随程序带的表，漏打进包里就算没通过
            ok = ok and all((brain._model(), hope.model(), node.model()))
        except OSError as e:
            print('缺文件', e)
            ok = False
        print('自检', ok)
        return 0 if ok else 1
    import webview
    webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True
    kw = dict(url=url) if ok else dict(html='<meta charset="utf-8"><p style="font:16px sans-serif;padding:40px">启动没有成功：端口 %d 被别的程序占用。关掉那个程序后重新打开。</p>' % port)
    webview.create_window('短线道场', width=1360, height=860, min_size=(420, 600), text_select=True, **kw)
    webview.start(private_mode=False, storage_path=os.path.join(h, 'webview'))
    return 0


if __name__ == '__main__':
    r = main()
    if getattr(sys, 'frozen', False):
        sys.stdout.flush()
        os._exit(r)                                                   # 后台还在补行情时也立刻退出；数据都是写完再改名，不会坏
    sys.exit(r)
