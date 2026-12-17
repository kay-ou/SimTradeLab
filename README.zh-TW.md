# 📈 SimTradeLab

[English](README.md) | [简体中文](README.zh-CN.md) | 繁體中文（台灣） | [繁體中文（香港）](README.zh-HK.md) | [Deutsch](README.de.md)

**輕量化量化回測框架 — PTrade API 本地模擬**

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)](https://www.python.org/)
[![Version](https://img.shields.io/badge/Version-2.13.11-orange.svg)](#)
[![PyPI](https://img.shields.io/pypi/v/simtradelab.svg)](https://pypi.org/project/simtradelab/)
[![License](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)

SimTradeLab 在本地執行策略回測，提供經過測試的部分 PTrade API。策略是否能直接移植，取決於使用的 API 與券商行為；請參閱[支援矩陣](docs/PTrade_Backtest_API_Support_Matrix.md)。

支援 CN 日線與分鐘線，以及 US、DE、TW、HK 日線回測；提供資料常駐記憶體、按需載入、參數最佳化、績效報告與 CSV 匯出。功能、限制與回歸測試列於[功能矩陣](docs/FEATURES.md)。

## 安裝與回測

```bash
pip install simtradelab
simtradelab --version

# 可選：參數最佳化
pip install 'simtradelab[optimizer]'
```

將策略放在 `strategies/my_strategy/backtest.py`，並準備本地行情資料：

```python
from simtradelab.backtest.config import BacktestConfig
from simtradelab.backtest.runner import BacktestRunner

config = BacktestConfig(
    strategy_name='my_strategy',
    start_date='2025-01-01',
    end_date='2025-12-31',
    initial_capital=1000000.0,
    market='TW',
    data_path='~/.simtradelab/data',
    strategies_path='./strategies',
    locale='zh-TW',
    taiwan_odd_lot=False,
)
report = BacktestRunner().run(config)
```

台股資料位於 `tw/` 子目錄，金額以 TWD 計算，不換算匯率。一般交易以 1000 股為單位；`taiwan_odd_lot=True` 啟用單筆 1–999 股的獨立零股日線模擬。普通股票套用報價級距與 10% 漲跌幅限制；歷史稅率、特殊上市規則及零股獨立競價行情尚未建模。

## 語言選擇

支援 `zh`、`en`、`de`、`zh-TW`、`zh-HK`。`zh-TW` 使用台灣繁體中文與「委託、持股、報酬、股利」等用語；`zh-HK` 使用香港繁體中文與「落盤、持倉、回報、股息」等用語。

省略 `locale` 或設定為 `'auto'` 時，CN→`zh`、US→`en`、DE→`de`、TW→`zh-TW`、HK→`zh-HK`。明確指定的語言優先於市場預設，也接受 `zh_TW`、`zh_HK` 等系統語言名稱。語言選擇不改變市場規則或金額幣別。

## 文件與授權

- [策略執行環境與限制](docs/STRATEGY_RUNTIME_BOUNDARIES.md)
- [PTrade API 支援矩陣](docs/PTrade_Backtest_API_Support_Matrix.md)
- [市場規則與驗證來源](docs/FEATURES.md)
- [版本更新紀錄](CHANGELOG.md)
- [SimTradeDesk 桌面應用程式](https://github.com/kay-ou/SimTradeDesk)

本專案採 AGPL-3.0 與商業授權雙軌模式；詳見 [LICENSE](LICENSE) 與[商業授權說明](licenses/LICENSE-COMMERCIAL.zh-CN.md)。
