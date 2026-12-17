# 📈 SimTradeLab

English | [简体中文](README.zh-CN.md) | [繁體中文（台灣）](README.zh-TW.md) | [繁體中文（香港）](README.zh-HK.md) | [Deutsch](README.de.md)

**Lightweight Quantitative Backtesting Framework — Local PTrade API Simulation**

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)
[![License: Commercial](https://img.shields.io/badge/License-Commercial--Available-red)](licenses/LICENSE-COMMERCIAL.md)
[![Version](https://img.shields.io/badge/Version-2.13.11-orange.svg)](#)
[![PyPI](https://img.shields.io/pypi/v/simtradelab.svg)](https://pypi.org/project/simtradelab/)
[![PyPI - Downloads](https://img.shields.io/pypi/dm/simtradelab.svg)](https://pypi.org/project/simtradelab/)

> Local compatibility for a tested subset of PTrade backtest APIs. Portability depends on the APIs and broker behavior a strategy uses; review the [support matrix](docs/PTrade_Backtest_API_Support_Matrix.md). See also: [ptradeAPI](https://github.com/kay-ou/ptradeAPI)

---

## 🎯 Why SimTradeLab?

| | SimTradeLab | PTrade |
|---|---|---|
| Speed | **100–160x faster** | Baseline |
| Startup | Sub-second (data persists in memory) | Minutes |
| API Coverage | See the tested [support matrix](docs/PTrade_Backtest_API_Support_Matrix.md) | Full platform |
| Strategy Porting | Depends on the tested API subset | Native platform |
| Environment | Local, free, open-source | Cloud, licensed |

**Core capabilities:**

- ✅ **Tested API classifications** — current full, partial, pending, and unsupported behavior is tracked in the [support matrix](docs/PTrade_Backtest_API_Support_Matrix.md)
- ⚡ **100–160x faster** than PTrade platform
- 🚀 **In-memory data persistence** — singleton pattern, sub-second startup after first load
- 💾 **Multi-level caching** — LRU caches for MA/VWAP/adjustment factors/history, >95% hit rate
- 🧠 **Smart data loading** — AST analysis of strategy code, loads only required data
- 🔧 **Lifecycle control** — 7 lifecycle phases, strict simulation of PTrade's API restrictions
- 📊 **Full stats reporting** — returns, risk metrics (Sharpe/Sortino/Calmar), trade details, FIFO dividend tax, CSV export
- 🔌 **Multi-market** — CN daily/minute and US/DE/TW/HK daily backtests; non-CN minute backtests are explicitly rejected
- 🌐 **i18n** — Backtest output in Simplified Chinese, Traditional Chinese (Taiwan/Hong Kong), English, or German

Features, regression entry points, and maintenance checks are tracked in the [feature matrix](docs/FEATURES.md).

Language choices are `zh`, `en`, `de`, `zh-TW` and `zh-HK`. With `locale='auto'` or omitted, CN→`zh`, US→`en`, DE→`de`, TW→`zh-TW` and HK→`zh-HK`. An explicit locale takes precedence; OS names such as `zh_TW` and `zh_HK` are accepted. Language changes do not alter market rules or currency.

DE/TW/HK backtests use local currency (EUR/TWD/HKD) without FX conversion. HK orders require a positive integer `board_lot` for each symbol in `hk/metadata/stock_metadata.parquet`; odd-lot liquidation is not simulated. TW defaults to 1,000-share lots; set `taiwan_odd_lot=True` for 1–999 shares per order in a separate daily simulation. Ordinary-share ticks and 10% price bands are applied; supply `reference_price` in daily bars for adjusted auction references. Historical fee schedules, special listing rules and intraday auctions remain outside this simulation. See [market rules and sources](docs/FEATURES.md#多市场日线回测lab-01lab-05lab-07lab-20).

Performance figures are estimates from previous comparisons of selected strategies and vary with the machine and strategy. A supplementary [local benchmark](docs/PERFORMANCE.md) is also available.

---

## 🚀 Need More? Try SimTradeDesk

> **[SimTradeDesk](https://github.com/kay-ou/SimTradeDesk)** is a professional desktop application built on SimTradeLab — no coding required.

| Feature | SimTradeLab (this repo) | SimTradeDesk |
|---|---|---|
| Target users | Developers & quant engineers | All traders |
| Interface | Python API | Desktop GUI |
| Strategy editing | Code editor | Built-in editor with syntax highlighting |
| Visualization | PNG charts | Interactive real-time charts |
| Data management | Manual setup | One-click download & update |
| Parameter tuning | Write code | Visual optimizer |

**[👉 Get SimTradeDesk →](https://github.com/kay-ou/SimTradeDesk)**

---

## 📦 Quick Start

```bash
pip install simtradelab

# Optional: technical indicators (requires system ta-lib)
pip install simtradelab[indicators]

# Optional: parameter optimizer
pip install simtradelab[optimizer]
```

Verify the installed command-line entry point:

```bash
simtradelab --help
simtradelab --version
```

**Data:** Use [SimTradeData](https://github.com/kay-ou/SimTradeData) to download China A-share and US stock historical data.

**Strategy environment:** Read the [strategy runtime boundaries](docs/STRATEGY_RUNTIME_BOUNDARIES.md) before using files, external datasets, or network libraries in strategy code.

**Run a backtest:**

```python
from simtradelab.backtest.runner import BacktestRunner
from simtradelab.backtest.config import BacktestConfig

config = BacktestConfig(
    # --- Required ---
    strategy_name='my_strategy',       # Strategy folder name under strategies/
    start_date='2024-01-01',           # Backtest start date
    end_date='2024-12-31',             # Backtest end date

    # --- Capital & Market ---
    initial_capital=100000.0,          # Starting capital (must be > 0)
    market='CN',                       # Market: 'CN' | 'US' | 'DE' | 'TW' | 'HK'
    taiwan_odd_lot=False,               # TW only: daily odd-lot simulation, 1–999 shares per order
    broker_profile='auto',             # Broker API profile: 'auto' | 'guosheng' | 'dongguan' | 'shanxi'
    t_plus_1=None,                     # T+1 override: None=market default (CN=True, US=False)
    benchmark_code='',                 # Benchmark code, empty=market default

    # --- Frequency ---
    frequency='1d',                    # Bar frequency: '1d' (daily) | '1m' (minute, CN only)

    # --- Paths ---
    data_path='~/.simtradelab/data',   # Market data directory
    strategies_path='./strategies',    # Strategies root directory

    # --- Performance ---
    enable_multiprocessing=True,       # Enable parallel data loading
    num_workers=None,                  # Worker count (None=auto, must be >= 1)
    use_data_server=True,              # Use in-memory data server (singleton)

    # --- Output ---
    enable_charts=True,                # Generate PNG chart
    enable_logging=True,               # Write log file
    enable_export=False,               # Export trade details to CSV

    # --- i18n ---
    locale='auto',                     # Language: 'zh' | 'en' | 'de' | 'zh-TW' | 'zh-HK'; auto follows market
    optimization_mode=False,           # Optimization mode: skip validation/logging (managed by optimizer)

    # --- Entry file ---
    strategy_file='backtest.py',       # Entry file: 'backtest.py' | 'live.py'
)
runner = BacktestRunner()
report = runner.run(config=config)
```

---

## 📚 API Overview

See the tested [PTrade backtest API support matrix](docs/PTrade_Backtest_API_Support_Matrix.md) for the current classifications and behavioral evidence.

| Category | APIs |
|----------|------|
| Trading | order, order_target, order_value, order_target_value, cancel_order, get_positions, get_trades |
| Data | get_price, get_history, get_fundamentals, get_stock_info |
| Sector | get_index_stocks, get_industry_stocks, get_stock_blocks |
| Indicators | get_MACD, get_KDJ, get_RSI, get_CCI |
| Config | set_benchmark, set_commission, set_slippage, set_universe, set_parameters |
| Lifecycle | initialize, before_trading_start, handle_data, after_trading_end |

---

## 📄 License

**Dual license** model:

- **AGPL-3.0** — Free for open-source projects and personal research. See [LICENSE](LICENSE)
- **Commercial License** — For closed-source / commercial use. See [LICENSE-COMMERCIAL.md](licenses/LICENSE-COMMERCIAL.md) or contact [kayou@duck.com](mailto:kayou@duck.com)

---

## 🤝 Contributing

- 🐛 [Report issues](https://github.com/kay-ou/SimTradeLab/issues)
- 💻 Implement missing API features
- 📚 Improve documentation

See [CONTRIBUTING.md](docs/CONTRIBUTING.md) for CLA details.

---

## ⚖️ Disclaimer

SimTradeLab is a community-developed, open-source backtesting framework inspired by PTrade's event-driven design. It does not contain PTrade's source code, trademarks, or any protected content. This project is not affiliated with or endorsed by PTrade. Users are responsible for compliance with local regulations and platform terms.

---

<div align="center">

**⭐ Star this project if you find it useful!**

[🐛 Report Issue](https://github.com/kay-ou/SimTradeLab/issues) | [💡 Feature Request](https://github.com/kay-ou/SimTradeLab/issues) | [🖥️ SimTradeDesk](https://github.com/kay-ou/SimTradeDesk)

---

## 💖 Sponsor

If this project helps you, consider sponsoring!

<img src="docs/sponsor/WechatPay.png?raw=true" alt="WeChat Pay" width="200">
<img src="docs/sponsor/AliPay.png?raw=true" alt="Alipay" width="200">

</div>
