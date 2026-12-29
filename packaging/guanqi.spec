# pyinstaller packaging/guanqi.spec → dist/（在哪个系统上跑就打哪个系统的包）
import os, re, sys
R = os.path.dirname(SPECPATH)
V = re.search(r"VERSION = '(.+?)'", open(os.path.join(R, 'gq', '__init__.py'), encoding='utf-8').read())[1]
ICON = os.path.join(R, 'packaging', 'icon.png')
a = Analysis([os.path.join(R, 'desktop.py')], pathex=[R], datas=[(os.path.join(R, 'web'), 'web'), (os.path.join(R, 'gq', '*.json'), 'gq'), (os.path.join(R, 'LICENSE'), '.')],
             excludes=['tkinter', 'PIL', 'numpy', 'test', 'unittest'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='DuanxianDaochang' if sys.platform == 'darwin' else '短线道场', console=False, icon=ICON, upx=False)
col = COLLECT(exe, a.binaries, a.datas, name='短线道场', upx=False)
if sys.platform == 'darwin':
    app = BUNDLE(col, name='短线道场.app', icon=ICON, bundle_identifier='io.github.duzongming.guanqi-kline', version=V,
                 info_plist=dict(CFBundleDisplayName='短线道场', NSHighResolutionCapable=True, LSMinimumSystemVersion='11.0', NSAppTransportSecurity=dict(NSAllowsLocalNetworking=True)))
