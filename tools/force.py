"""把 release.json 改成最新发布的版本：python tools/force.py 发布信息.json（gh release view --json tagName,assets 的结果）"""
import json, os, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from gq.gate import policy, ver
PACK = ('android.apk', 'windows-x64.zip', 'macos-arm64.dmg', 'macos-x64.dmg')


def bump(old, rel):
    """→ 新的内容；不用改返回 None。安装包不齐就报错，不能逼人更新到一个下载不了的版本。"""
    v, have = rel['tagName'].lstrip('v'), [a['name'] for a in rel['assets']]
    miss = [p for p in PACK if not any(n.endswith('-%s-%s' % (v, p)) for n in have)]
    if not ver(v) or miss:
        raise SystemExit('%s 不能用，缺安装包：%s' % (v, miss))
    return dict(old, n=old['n'] + 1, latest=v) if ver(v) > ver(old['latest']) else None


if __name__ == '__main__':
    f = os.path.join(R, 'release.json')
    new = bump(json.load(open(f, encoding='utf-8')), json.load(open(sys.argv[1], encoding='utf-8')))
    if new:
        assert policy(new)
        with open(f, 'w', encoding='utf-8', newline='\n') as h:
            h.write(json.dumps(new, ensure_ascii=False, indent=2) + '\n')
    print(new or '已经是最新，不用改')
