#!/usr/bin/env python3
"""Measure a fixed synthetic daily backtest with fresh and resident data."""

import io
import json
import math
import platform
import statistics
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from simtradelab import __version__
from simtradelab.backtest.config import BacktestConfig
from simtradelab.backtest.runner import BacktestRunner


def main():
    dates = pd.bdate_range("2023-01-02", periods=504)
    symbols = [f"{600000 + index}.SH" for index in range(32)]
    samples = {"fresh_data_server": [], "resident_data_server": []}
    reference = None
    with tempfile.TemporaryDirectory(prefix="simtradelab-benchmark-") as directory:
        root = Path(directory)
        stocks = root / "data/cn/stocks"
        stocks.mkdir(parents=True)
        for index, symbol in enumerate(["000300.SS", *symbols]):
            close = 10.0 + index + np.arange(len(dates)) * 0.01
            pd.DataFrame({
                "date": dates, "open": close, "high": close, "low": close, "close": close,
                "volume": 1_000_000, "amount": close * 1_000_000,
            }).to_parquet(stocks / f"{symbol}.parquet", index=False)
        strategy = root / "strategies/benchmark"
        strategy.mkdir(parents=True)
        (strategy / "backtest.py").write_text(
            "def initialize(context):\n    set_universe(" + repr(symbols) + ")\n"
            "def handle_data(context, data):\n"
            "    get_history(20, frequency='1d', field='close')\n"
            "    if '600000.SH' not in context.portfolio.positions:\n        order('600000.SH', 100)\n",
            encoding="utf-8",
        )
        config = BacktestConfig(
            strategy_name="benchmark", start_date=dates[20], end_date=dates[-1],
            data_path=str(root / "data"), strategies_path=str(root / "strategies"),
            enable_multiprocessing=False, enable_charts=False, enable_logging=False,
            optimization_mode=True, locale="en",
        )
        runner = BacktestRunner()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            # Prepare derived files before timing either mode.
            runner.run(config.model_copy(update={"use_data_server": False}))
            for _ in range(3):
                for mode in samples:
                    started = perf_counter()
                    report = runner.run(config.model_copy(update={"use_data_server": mode == "resident_data_server"}))
                    samples[mode].append(perf_counter() - started)
                    if not report:
                        raise RuntimeError("Benchmark returned no report")
                    value = report["final_value"]
                    if reference is not None and not math.isclose(value, reference, abs_tol=1e-8):
                        raise RuntimeError("Fresh and resident data produced different results")
                    reference = value
    print(json.dumps({
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "machine": platform.machine(), "simtradelab": __version__,
                        "numpy": np.__version__, "pandas": pd.__version__},
        "workload": {"market": "CN", "frequency": "1d", "symbols": 32, "benchmark_symbols": 1,
                     "data_bars_per_symbol": 504, "backtest_days": 484, "history_count": 20,
                     "multiprocessing": False, "charts": False, "repetitions": 3},
        "seconds": {mode: {"samples": values, "median": statistics.median(values)} for mode, values in samples.items()},
        "final_value": reference,
    }, indent=2))


if __name__ == "__main__":
    main()
