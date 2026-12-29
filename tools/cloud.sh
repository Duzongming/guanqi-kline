#!/bin/bash
# Claude Code 云端会话开始时自动跑（见 .claude/settings.json）；在自己电脑上什么也不做
[ "$CLAUDE_CODE_REMOTE" = true ] || exit 0
cd "$(dirname "$0")/.." || exit 0
export PYTHONUTF8=1
P=$(command -v python3.12 || command -v python3)
"$P" tools/demo.py || echo '假行情没有造好，看上面的报错'
echo "云端环境好了。自检：bash tools/check.sh；打开软件：GQ_HOME=.demo GQ_NOFIND=1 GQ_NOAUTO=1 GQ_NOGATE=1 GQ_DESK=1 PYTHONUTF8=1 $P main.py，地址 http://127.0.0.1:8720/"
exit 0
