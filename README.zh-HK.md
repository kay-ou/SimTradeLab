# 📈 SimTradeLab

[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文（台灣）](README.zh-TW.md) | 繁體中文（香港） | [Deutsch](README.de.md)

**輕量量化回測框架 — PTrade API 本地模擬**

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)](https://www.python.org/)
[![Version](https://img.shields.io/badge/Version-2.13.11-orange.svg)](#)
[![PyPI](https://img.shields.io/pypi/v/simtradelab.svg)](https://pypi.org/project/simtradelab/)
[![License](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)

SimTradeLab 在本地執行策略回測，提供經過測試的部分 PTrade API。策略能否直接移植，取決於所用 API 及券商行為；請參閱[支援矩陣](docs/PTrade_Backtest_API_Support_Matrix.md)。

支援 CN 日線及分鐘線，以及 US、DE、TW、HK 日線回測；提供數據常駐記憶體、按需載入、參數優化、表現報告及 CSV 匯出。功能、限制及回歸測試列於[功能矩陣](docs/FEATURES.md)。

## 安裝及回測

```bash
pip install simtradelab
simtradelab --version

# 可選：參數優化
pip install 'simtradelab[optimizer]'
```

將策略放在 `strategies/my_strategy/backtest.py`，並準備本地行情數據：

```python
from simtradelab.backtest.config import BacktestConfig
from simtradelab.backtest.runner import BacktestRunner

config = BacktestConfig(
    strategy_name='my_strategy',
    start_date='2025-01-01',
    end_date='2025-12-31',
    initial_capital=1000000.0,
    market='HK',
    data_path='~/.simtradelab/data',
    strategies_path='./strategies',
    locale='zh-HK',
)
report = BacktestRunner().run(config)
```

港股數據位於 `hk/` 子目錄，金額以 HKD 計算，不換算匯率。`hk/metadata/stock_metadata.parquet` 須為每個 `symbol` 提供正整數 `board_lot`，用作每手股數；缺少有效資料時不會預設以 1 股落盤。普通整手市場不模擬碎股清倉，剩餘碎股會保留。

港股普通股票的印花稅在買賣兩邊收取，向上取整至港元；交易費及 SFC／AFRC 徵費按分項四捨五入至仙。歷史稅率、豁免證券及券商清算收費尚未精確建模；詳見[市場規則](docs/FEATURES.md)。

## 語言選擇

支援 `zh`、`en`、`de`、`zh-TW`、`zh-HK`。`zh-HK` 使用香港繁體中文及「落盤、沽出、持倉、回報、股息」等用語；`zh-TW` 使用台灣繁體中文及「委託、賣出、持股、報酬、股利」等用語。

省略 `locale` 或設為 `'auto'` 時，CN→`zh`、US→`en`、DE→`de`、TW→`zh-TW`、HK→`zh-HK`。明確指定的語言優先於市場預設，亦接受 `zh_HK`、`zh_TW` 等系統語言名稱。語言選擇不改變市場規則或金額貨幣。

## 文件及授權

- [策略執行環境及限制](docs/STRATEGY_RUNTIME_BOUNDARIES.md)
- [PTrade API 支援矩陣](docs/PTrade_Backtest_API_Support_Matrix.md)
- [市場規則及驗證來源](docs/FEATURES.md)
- [版本更新紀錄](CHANGELOG.md)
- [SimTradeDesk 桌面應用程式](https://github.com/kay-ou/SimTradeDesk)

本專案採用 AGPL-3.0 及商業授權雙軌模式；詳見 [LICENSE](LICENSE) 及[商業授權說明](licenses/LICENSE-COMMERCIAL.zh-CN.md)。
