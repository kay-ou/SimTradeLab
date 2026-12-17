# 📈 SimTradeLab

[English](README.md) | 简体中文 | [繁體中文（台灣）](README.zh-TW.md) | [繁體中文（香港）](README.zh-HK.md) | [Deutsch](README.de.md)

**轻量级量化回测框架 - PTrade API本地实现**

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)
[![License: Commercial](https://img.shields.io/badge/License-Commercial--Available-red)](licenses/LICENSE-COMMERCIAL.md)
[![Version](https://img.shields.io/badge/Version-2.13.11-orange.svg)](#)
[![PyPI](https://img.shields.io/pypi/v/simtradelab.svg)](https://pypi.org/project/simtradelab/)
[![PyPI - Downloads](https://img.shields.io/pypi/dm/simtradelab.svg)](https://pypi.org/project/simtradelab/)

> 本地兼容经过测试的一部分 PTrade 回测 API。策略能否迁移取决于所用 API 和券商行为，请先查看[支持矩阵](docs/PTrade_Backtest_API_Support_Matrix.md)。详情参考：[ptradeAPI](https://github.com/kay-ou/ptradeAPI)

---

## 🎯 为什么选择 SimTradeLab？

| | SimTradeLab | PTrade |
|---|---|---|
| 速度 | **快100–160倍** | 基准 |
| 启动 | 亚秒级（数据常驻内存） | 分钟级 |
| API覆盖 | 查看经过测试的[支持矩阵](docs/PTrade_Backtest_API_Support_Matrix.md) | 全平台 |
| 策略迁移 | 取决于经过测试的 API 子集 | 原生平台 |
| 运行环境 | 本地、免费、开源 | 云端、授权 |

**核心能力：**

- ✅ **经过测试的 API 分类** — 当前完整、部分、待确认和不支持行为记录在[支持矩阵](docs/PTrade_Backtest_API_Support_Matrix.md)
- ⚡ **100-160倍性能提升** — 本地回测比PTrade平台快100-160倍
- 🚀 **数据常驻内存** — 单例模式，首次加载后常驻，二次运行秒级启动
- 💾 **多级智能缓存** — LRU缓存（MA/VWAP/复权/历史数据），命中率>95%
- 🧠 **智能数据加载** — AST静态分析策略代码，按需加载数据，节省内存
- 🔧 **生命周期控制** — 7个生命周期阶段，严格模拟PTrade的API调用限制
- 📊 **完整统计报告** — 收益、风险（夏普/索提诺/卡玛）、交易明细、FIFO分红税、CSV导出
- 🔌 **多市场支持** — CN 日线/分钟线和 US/DE/TW/HK 日线；非 CN 分钟回测明确拒绝
- 🌐 **国际化** — 回测输出支持简体中文、台湾／香港繁体中文、英文和德文

功能、行为约束、回归入口和每次修改的检查方式见[功能与回归矩阵](docs/FEATURES.md)。

语言选项为 `zh`、`en`、`de`、`zh-TW`、`zh-HK`。省略 `locale` 或设为 `'auto'` 时，CN→`zh`、US→`en`、DE→`de`、TW→`zh-TW`、HK→`zh-HK`；显式语言优先，也接受 `zh_TW`、`zh_HK` 等系统语言名。语言选择不改变市场规则或币种。

DE/TW/HK 按 EUR/TWD/HKD 本币回测，不做汇率转换。港股须在 `hk/metadata/stock_metadata.parquet` 中为每个 `symbol` 提供正整数 `board_lot`，普通整手模拟不清仓零股。台股默认 1000 股整手；`taiwan_odd_lot=True` 启用单笔 1–999 股的独立日线模拟。普通股票执行报价档位和 10% 涨跌停规则，除权除息后的竞价参考价可通过日线 `reference_price` 提供。历史费率、特殊上市规则和日内竞价尚未建模，详见[市场规则与来源](docs/FEATURES.md)。

性能数字来自此前部分策略对比的估计值，实际表现随机器配置和策略变化。另提供[本地基准](docs/PERFORMANCE.md)作为补充参考。

---

## 🚀 想要更强大的体验？试试 SimTradeDesk

> **[SimTradeDesk](https://github.com/kay-ou/SimTradeDesk)** 是基于 SimTradeLab 打造的专业桌面应用 — 无需编程。

| 功能 | SimTradeLab（本仓库） | SimTradeDesk |
|---|---|---|
| 目标用户 | 开发者 & 量化工程师 | 所有交易者 |
| 操作界面 | Python API | 桌面 GUI |
| 策略编辑 | 代码编辑器 | 内置语法高亮编辑器 |
| 可视化 | PNG 图表 | 交互式实时图表 |
| 数据管理 | 手动配置 | 一键下载与更新 |
| 参数调优 | 编写代码 | 可视化优化器 |

**[👉 获取 SimTradeDesk →](https://github.com/kay-ou/SimTradeDesk)**

---

## 📦 快速开始

```bash
pip install simtradelab

# 可选：技术指标（需要系统级 ta-lib）
pip install simtradelab[indicators]

# 可选：参数优化器
pip install simtradelab[optimizer]
```

验证安装后的命令行入口：

```bash
simtradelab --help
simtradelab --version
```

**数据获取：** 使用 [SimTradeData](https://github.com/kay-ou/SimTradeData) 获取A股和美股历史数据。

**策略运行环境：** 在策略代码中使用文件、外部数据集或网络库之前，请阅读[策略运行边界](docs/STRATEGY_RUNTIME_BOUNDARIES.md)。

**运行回测：**

```python
from simtradelab.backtest.runner import BacktestRunner
from simtradelab.backtest.config import BacktestConfig

config = BacktestConfig(
    # --- 必填 ---
    strategy_name='my_strategy',       # 策略文件夹名（strategies/ 下的目录名）
    start_date='2024-01-01',           # 回测开始日期
    end_date='2024-12-31',             # 回测结束日期

    # --- 资金与市场 ---
    initial_capital=100000.0,          # 初始资金（必须 > 0）
    market='CN',                       # 市场: 'CN' | 'US' | 'DE' | 'TW' | 'HK'
    taiwan_odd_lot=False,               # 仅TW：零股日线模拟，单笔1–999股
    broker_profile='auto',             # 券商API口径: 'auto' | 'guosheng' | 'dongguan' | 'shanxi'
    t_plus_1=None,                     # T+1覆盖: None=市场默认(CN=True, US=False)
    benchmark_code='',                 # 基准代码，空串=市场默认基准

    # --- 频率 ---
    frequency='1d',                    # K线频率: '1d'(日线) | '1m'(分钟线，仅CN)

    # --- 路径 ---
    data_path='~/.simtradelab/data',   # 行情数据目录
    strategies_path='./strategies',    # 策略根目录

    # --- 性能 ---
    enable_multiprocessing=True,       # 启用多进程数据加载
    num_workers=None,                  # 进程数（None=自动, 必须 >= 1）
    use_data_server=True,              # 使用内存数据服务（单例模式）

    # --- 输出 ---
    enable_charts=True,                # 生成PNG图表
    enable_logging=True,               # 写入日志文件
    enable_export=False,               # 导出交易明细CSV

    # --- 国际化 ---
    locale='auto',                     # 语言: 'zh' | 'en' | 'de' | 'zh-TW' | 'zh-HK'；自动按市场选择
    optimization_mode=False,           # 优化模式: 跳过策略校验/日志配置（由优化器管理）

    # --- 入口文件 ---
    strategy_file='backtest.py',       # 入口文件: 'backtest.py' | 'live.py'
)
runner = BacktestRunner()
report = runner.run(config=config)
```

---

## 📚 API 概览

当前分类和行为测试依据请查看 [PTrade 回测 API 支持矩阵](docs/PTrade_Backtest_API_Support_Matrix.md)。

| 类别 | API |
|------|-----|
| 交易 | order, order_target, order_value, order_target_value, cancel_order, get_positions, get_trades |
| 数据 | get_price, get_history, get_fundamentals, get_stock_info |
| 板块 | get_index_stocks, get_industry_stocks, get_stock_blocks |
| 指标 | get_MACD, get_KDJ, get_RSI, get_CCI |
| 配置 | set_benchmark, set_commission, set_slippage, set_universe, set_parameters |
| 生命周期 | initialize, before_trading_start, handle_data, after_trading_end |

---

## 📄 许可证

**双许可证** 模式：

- **AGPL-3.0** — 免费用于开源项目和个人研究。查看 [LICENSE](LICENSE) | [中文说明](licenses/LICENSE.zh-CN)
- **商业许可证** — 用于闭源/商业产品。查看 [LICENSE-COMMERCIAL.md](licenses/LICENSE-COMMERCIAL.md) | [中文说明](licenses/LICENSE-COMMERCIAL.zh-CN.md) 或联系 [kayou@duck.com](mailto:kayou@duck.com)

---

## 🤝 贡献

- 🐛 [报告问题](https://github.com/kay-ou/SimTradeLab/issues)
- 💻 实现缺失的API功能
- 📚 完善文档

详见 [CONTRIBUTING.md](docs/CONTRIBUTING.md)。

---

## ⚖️ 免责声明

SimTradeLab 是社区独立开发的开源回测框架，灵感来源于 PTrade 的事件驱动设计。不包含 PTrade 的源代码、商标或受保护内容，不隶属于 PTrade。用户需自行确保合规。

---

<div align="center">

**⭐ 如果这个项目对您有帮助，请给我们一个星标！**

[🐛 报告问题](https://github.com/kay-ou/SimTradeLab/issues) | [💡 功能请求](https://github.com/kay-ou/SimTradeLab/issues) | [🖥️ SimTradeDesk](https://github.com/kay-ou/SimTradeDesk)

---

## 💖 赞助支持

如果这个项目对您有帮助，欢迎赞助支持开发！

<img src="docs/sponsor/WechatPay.png?raw=true" alt="微信赞助" width="200">
<img src="docs/sponsor/AliPay.png?raw=true" alt="支付宝赞助" width="200">

**您的支持是我们持续改进的动力！**

</div>
