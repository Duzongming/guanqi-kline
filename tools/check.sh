#!/bin/bash
# 全部离线自检，和 GitHub 上跑的一样，几组同时跑：bash tools/check.sh
cd "$(dirname "$0")/.." || exit 1
export PYTHONUTF8=1 GQ_NOFIND=1
P=$(command -v python3.12 || command -v python || command -v python3); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
go() { local n=$1; shift; if "$@" > "$T/$n" 2>&1; then echo "通过 $n"; else echo "没通过 $n"; cat "$T/$n"; touch "$T/bad"; fi; }
go 后端一 "$P" -W ignore -m unittest tests.test_engine tests.test_net tests.test_auc tests.test_http tests.test_gate tests.test_auction tests.test_decay &
go 后端二 "$P" -W ignore -m unittest tests.test_fetch tests.test_tdx tests.test_upd tests.test_brain tests.test_tdxsync tests.test_wave tests.test_node tests.test_game &
go 网页版 "$P" -W ignore -m unittest tests.test_web &            # 它会设 GQ_WEB，单独一个进程
for t in ind myfx peri date mine; do go "前端_$t" node "tests/test_$t.js" & done
wait
[ ! -e "$T/bad" ]
