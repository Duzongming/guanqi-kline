<div align="center">

<img src="packaging/icon.png" width="96" alt="观棋K线">

# 观棋K线

**用真实历史行情练盘感的 K 线训练软件。免费、开源、数据只存在自己设备上。**

[![自检](https://github.com/Duzongming/guanqi-kline/actions/workflows/test.yml/badge.svg)](https://github.com/Duzongming/guanqi-kline/actions/workflows/test.yml)
[![最新版本](https://img.shields.io/github/v/release/Duzongming/guanqi-kline?label=%E4%B8%8B%E8%BD%BD)](https://github.com/Duzongming/guanqi-kline/releases/latest)
[![许可证](https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-MIT-blue)](LICENSE)
![平台](https://img.shields.io/badge/%E5%B9%B3%E5%8F%B0-Windows%20%7C%20macOS%20%7C%20Android-1f3b57)

[下载安装](#下载安装) · [功能](#功能) · [从源码运行](#从源码运行) · [使用说明](使用说明.md) · [常见问题](#常见问题)

</div>

![训练界面](docs/images/train.png)

随机抽一只股票、一段历史，名称和日期都藏起来，一根一根往后走，你来决定买卖。走完揭晓答案，记下成绩，再复盘。

## 功能

- **三十多种训练**：双盲、裸 K、涨停、首板、连板、一进二、炸板、断板反包、竞价抢筹、弱转强、反核、龙头、龙回头、打板、突破、回踩、抄底、次新、做 T、趋势、量价等，也可以指定股票和日期。
- **多个市场**：沪深京 A 股、指数、ETF、可转债、期货加权、部分港股和美股。
- **两套交易规则**：按股数下单（限价、条件单、止盈止损、杠杆），或按仓位下单（T+1、涨跌停、分仓）。
- **妖股龙头训练**：从历史上的妖股、行业龙头和中途失败的股票里抽，跟着每天的龙虎榜走。
- **龙虎榜**：上过榜的日子标在图上，点开看买卖席位，机构和北向单独标出；训练里收盘后才公布。
- **分时和集合竞价回放**：一分钟一分钟播放，竞价逐笔的撮合价、匹配量、未匹配量都能看。
- **图表**：32 个常用指标、画线、筹码分布、多周期、多图布局；可以写或批量导入通达信写法的公式。
- **复盘工具**：历史战绩、资金曲线、收藏、笔记、交易计划、实盘日记、涨跌预测、形态选股、练习册、电脑 PK 和历史 PK。
- **不泄露未来**：没走到的 K 线只留在后台，不发给界面。

| 首页 | 个股 | 手机 |
|---|---|---|
| ![首页](docs/images/home.png) | ![个股](docs/images/stock.png) | ![手机](docs/images/phone.png) |

## 下载安装

到 [Releases](https://github.com/Duzongming/guanqi-kline/releases/latest) 下载：

| 系统 | 文件 | 安装 |
|---|---|---|
| Windows 10 / 11 | `GuanqiKline-版本-windows-x64.zip` | **先解压**，再双击里面的 `观棋K线.exe` |
| Mac（M 系列芯片） | `GuanqiKline-版本-macos-arm64.dmg` | 打开后拖进「应用程序」 |
| Mac（Intel 芯片） | `GuanqiKline-版本-macos-x64.dmg` | 同上 |
| 安卓 8 以上 | `GuanqiKline-版本-android.apk` | 点开安装，提示「未知来源」时选允许 |

第一次打开要联网下载约 150 MB 日线，一般几分钟，之后每天自动补新的。中途关掉，下次接着取。Windows 上如果在常见位置找到装好的通达信并且下载过日线，会直接读它，不再下载。

**系统拦截怎么办**：安装包没有购买代码签名证书，所以第一次打开会有提示。

- Windows：点「更多信息」→「仍要运行」。
- Mac：先双击一次，再到「系统设置 → 隐私与安全性」点「仍要打开」。

不放心可以核对发布页上的 SHA-256，或者从源码运行。

## 从源码运行

只要 Python 3.9 以上，不用装任何第三方包：

```bash
git clone https://github.com/Duzongming/guanqi-kline.git
cd guanqi-kline
python main.py --open
```

浏览器会打开 `http://127.0.0.1:8720/`。服务只监听本机，别的设备访问不到。自己打包见 [docs/打包.md](docs/打包.md)，代码结构见 [docs/架构.md](docs/架构.md)。

## 常见问题

**行情从哪来？** 日线、分时和竞价由你的设备直接向公开行情服务器请求（通达信行情协议，以及腾讯、新浪、搜狐、东方财富的公开网页接口）。仓库和安装包里都不带行情数据。这些接口不属于本项目，可能变动或失效；请只用于个人学习，并遵守数据提供方的规定。

**会上传我的数据吗？** 不会。没有账号和统计，训练记录存在本机的 `guanqi.db` 里。位置见[使用说明](使用说明.md#数据和备份)。

**下载卡住或失败？** 换个网络再点「重试」。开着代理软件的，把行情服务器设为直连。

**通达信自带的指标在哪？** 软件自己实现了常用的 32 个。装有通达信时，还会从你本机的通达信里读出它自带的指标；仓库里不附带。

## 参与

欢迎提 [Issue](https://github.com/Duzongming/guanqi-kline/issues) 和 PR，先看 [CONTRIBUTING.md](CONTRIBUTING.md)。版本变化见 [CHANGELOG.md](CHANGELOG.md)。

## 声明

- 本软件是历史行情模拟训练工具，不提供投资建议，不预测涨跌，也不能用来真实交易。模拟成绩不代表实际收益。
- 不保证行情完整、准确。
- 本项目与通达信及文中提到的其他公司没有关系，名称和商标归各自所有。

代码以 [MIT 许可证](LICENSE) 发布。
