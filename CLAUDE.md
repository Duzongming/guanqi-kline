# 短线道场（原名 观棋K线）

A 股短线训练和选股软件。后端只用 Python 标准库（要兼容 3.9），前端原生 JS，没有构建步骤。结构见 `docs/架构.md`，打包见 `docs/打包.md`，口径和用法见 `使用说明.md`。

用户是做短线的，不写程序：用简体中文、大白话回答，先说结果。

## 接着开发

开工先 `git pull`，收工提交并推送，电脑和云端就能接着做。没做完的事写进 `docs/进度.md`，做完就删掉那条。**没推送的改动，另一边看不到。**

- **云端**：会话开始时 `tools/cloud.sh` 自动造好一份假行情放在 `.demo/`。云端连不上行情服务器（7709 端口），分时、竞价、封单、龙虎榜是空的，属正常。
- **打开软件**（假行情）：`GQ_HOME=.demo GQ_NOFIND=1 GQ_NOAUTO=1 GQ_NOGATE=1 GQ_DESK=1 PYTHONUTF8=1 python3 main.py`，地址 http://127.0.0.1:8720/ ，用 `GQ_PORT` 换端口。没有 `.demo/` 就先跑 `python3 tools/demo.py`。
- **自检**：`bash tools/check.sh`，几秒钟，不联网。推到 `main` 或开 PR 后，GitHub 会在三种系统上再跑一遍。
- **假行情只能看界面和流程**。选股条件、打分表（`gq/node.json`）、`REC` 等成绩数字，要在有真实日线的电脑上算，云端不要改这些数字；要改就在 `docs/进度.md` 写明「回电脑上重算」。

## 不能做的

- 仓库是公开的。不提交：`data/`、`private/`、行情文件、`guanqi.db`、签名（`android/guanqi.jks`、`key.properties`）、`--full` 打的安装包、别人的公式或指标源码。
- 训练没走完时，不能把后面的 K 线、名称、代码、日期发给界面。
- 跑测试用 `python -m unittest tests.test_x`，不要用 `discover`：它会跳过 `tests/__init__.py`，写坏用户真的记录。
- 测试里要写日线时，先把 `D.TDX` 换成临时目录；用户电脑上它指向真的通达信。
- 显示名是「短线道场」，但仓库名、`com.guanqi.kline`、`guanqi.db` 保持旧名，改了旧版就不能覆盖升级。

## 习惯

- 界面改动要在电脑宽度和手机宽度（375）各看一遍，深色、浅色主题都看。
- 新功能写进 `CHANGELOG.md` 最上面的「未发布」；新测试文件加进 `tools/check.sh` 和 `.github/workflows/test.yml`。
- 提交说明用中文，一句话说清改了什么。
- 打标签、发布新版要用户同意。
