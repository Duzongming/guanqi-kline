# 参与开发

## 提问题

写清楚系统、版本、怎么操作、看到什么。窗口版的日志在数据目录里的 `运行日志.txt`（位置见使用说明），贴之前先看一眼有没有不想公开的内容。

## 改代码

1. 后端只用 Python 标准库（3.9 能跑），前端是原生 JS，没有构建步骤。新增依赖请先开 Issue 商量。
2. 训练没走完时，不能把后面的 K 线、名称、代码、日期发给界面。`tests/test_rounds.py` 会检查。
3. 改完跑自检：

```bash
python -W ignore -m unittest tests.test_engine tests.test_net tests.test_auc tests.test_http tests.test_auction tests.test_decay tests.test_fetch tests.test_tdx tests.test_upd tests.test_brain tests.test_tdxsync
node tests/test_ind.js && node tests/test_myfx.js && node tests/test_peri.js && node tests/test_date.js && node tests/test_mine.js
```

下面这些要有行情（先启动一次程序取好），要联网，约两分钟：

```bash
python -W ignore -m unittest tests.test_rounds tests.test_vip
```

`tests.test_tdxind` 还要本机装有通达信。

## 请不要提交

行情数据文件、别人写的公式或指标源码、签名密钥、自己的 `guanqi.db`。
