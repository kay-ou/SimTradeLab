from datetime import datetime
from types import SimpleNamespace
from typing import ClassVar

import numpy as np
import pandas as pd
import pytest

from simtradelab.backtest.backtest_stats import BacktestStats, StatsCollector
from simtradelab.backtest.optimizer_framework import (
    ParameterSpace,
    ScoringStrategy,
    StrategyOptimizer,
)
from simtradelab.backtest.stats import (
    _plot_nav_curve,
    calculate_benchmark_metrics,
    generate_backtest_report,
)
from simtradelab.ptrade.strategy_engine import StrategyExecutionError


class _SingleParameterSpace(ParameterSpace):
    period: ClassVar = [5]


class _DefaultScoring(ScoringStrategy):
    pass


class _AlternateScoring(ScoringStrategy):
    @staticmethod
    def calculate_score(metrics):
        return metrics.get("total_return", 0.0)


def _make_optimizer(strategy_path, **overrides):
    kwargs = {
        "strategy_path": str(strategy_path),
        "parameter_space": _SingleParameterSpace(),
        "scoring_strategy": _DefaultScoring(),
        "start_date": "2024-01-01",
        "end_date": "2024-12-31",
        "use_walk_forward": False,
    }
    kwargs.update(overrides)
    return StrategyOptimizer(**kwargs)


def test_stats_collector_reports_single_day_post_trading_return():
    portfolio = SimpleNamespace(
        portfolio_value=100_000.0,
        positions_value=0.0,
        positions={},
    )
    context = SimpleNamespace(portfolio=portfolio)
    collector = StatsCollector()
    trade_date = pd.Timestamp("2024-01-02")

    collector.collect_pre_trading(context, trade_date)
    portfolio.portfolio_value = 99_000.0
    collector.collect_post_trading(context, 100_000.0)

    benchmark = pd.DataFrame({"close": [100.0]}, index=[trade_date])
    report = generate_backtest_report(
        collector.stats,
        trade_date,
        trade_date,
        benchmark,
    )

    assert collector.stats.portfolio_values == [99_000.0]
    assert report["initial_value"] == 100_000.0
    assert report["final_value"] == 99_000.0
    assert report["total_return"] == -0.01
    assert report["max_drawdown"] == -0.01


def test_stats_collector_preserves_seeded_holdings_in_initial_value():
    portfolio = SimpleNamespace(
        portfolio_value=110_000.0,
        positions_value=10_000.0,
        positions={
            "000001.SZ": SimpleNamespace(
                stock="000001.SZ",
                amount=1_000,
                market_value=10_000.0,
                cost_basis=10.0,
            )
        },
    )
    context = SimpleNamespace(portfolio=portfolio)
    collector = StatsCollector()
    trade_date = pd.Timestamp("2024-01-02")

    collector.collect_pre_trading(context, trade_date)
    collector.collect_post_trading(context, 100_000.0)

    benchmark = pd.DataFrame({"close": [100.0]}, index=[trade_date])
    report = generate_backtest_report(
        collector.stats,
        trade_date,
        trade_date,
        benchmark,
    )

    assert report["initial_value"] == 110_000.0
    assert report["total_return"] == 0.0


def test_beta_uses_matching_sample_normalization():
    returns = np.array([0.01, -0.02, 0.03])

    metrics = calculate_benchmark_metrics(returns, returns, 0.2, 0.2)

    assert metrics["beta"] == pytest.approx(1.0)
    assert metrics["alpha"] == pytest.approx(0.0)


def test_report_aligns_first_strategy_day_with_previous_benchmark_close():
    trade_dates = pd.date_range("2024-01-02", periods=3, freq="D")
    portfolio_values = [101_000.0, 103_020.0, 106_110.6]
    stats = BacktestStats(
        portfolio_values=portfolio_values,
        daily_pnl=[1_000.0, 2_020.0, 3_090.6],
        trade_dates=list(trade_dates),
    )
    benchmark = pd.DataFrame(
        {"close": [100.0, 101.0, 103.02, 106.1106]},
        index=pd.date_range("2024-01-01", periods=4, freq="D"),
    )

    report = generate_backtest_report(
        stats,
        trade_dates[0],
        trade_dates[-1],
        benchmark,
    )

    assert report["benchmark_return"] == pytest.approx(0.061106)
    assert report["beta"] == pytest.approx(1.0)
    assert report["alpha"] == pytest.approx(0.0)


def test_nav_curve_uses_initial_capital_as_baseline():
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots()
    dates = np.array([pd.Timestamp("2024-01-02")])
    values = np.array([99_000.0])
    zeros = np.zeros(1)

    _plot_nav_curve(
        axis,
        dates,
        values,
        zeros,
        zeros,
        {},
        dates[0],
        dates[0],
        initial_value=100_000.0,
    )

    assert axis.lines[0].get_ydata()[0] == pytest.approx(0.99)
    plt.close(figure)


def test_walk_forward_windows_use_non_overlapping_closed_intervals(tmp_path):
    strategy_path = tmp_path / "backtest.py"
    strategy_path.write_text("VALUE = 1\n", encoding="utf-8")

    optimizer = StrategyOptimizer(
        strategy_path=str(strategy_path),
        parameter_space=_SingleParameterSpace(),
        scoring_strategy=_DefaultScoring(),
        start_date="2024-01-01",
        end_date="2024-06-30",
        use_walk_forward=True,
        train_months=2,
        test_months=1,
        step_months=1,
    )

    first = optimizer._cached_time_windows[0]
    train_end = datetime.strptime(first[1], "%Y-%m-%d")
    test_start = datetime.strptime(first[2], "%Y-%m-%d")

    assert first == ("2024-01-01", "2024-02-29", "2024-03-01", "2024-03-31")
    assert test_start > train_end


def test_optimizer_cache_key_includes_strategy_and_backtest_configuration(tmp_path):
    strategy_path = tmp_path / "backtest.py"
    strategy_path.write_text("VALUE = 1\n", encoding="utf-8")
    params = {"period": 5}

    optimizer = _make_optimizer(strategy_path, initial_capital=100_000.0)
    optimizer._run_backtest_impl = lambda *args: (1.0, {"marker": "first"})
    assert optimizer.run_backtest_with_params(params)[1]["marker"] == "first"

    strategy_path.write_text("VALUE = 2\n", encoding="utf-8")
    changed_strategy = _make_optimizer(strategy_path, initial_capital=100_000.0)
    changed_strategy._run_backtest_impl = lambda *args: (2.0, {"marker": "strategy"})
    assert changed_strategy.run_backtest_with_params(params)[1]["marker"] == "strategy"

    changed_capital = _make_optimizer(strategy_path, initial_capital=200_000.0)
    changed_capital._run_backtest_impl = lambda *args: (3.0, {"marker": "capital"})
    assert changed_capital.run_backtest_with_params(params)[1]["marker"] == "capital"

    changed_period = _make_optimizer(
        strategy_path,
        initial_capital=200_000.0,
        start_date="2024-02-01",
    )
    changed_period._run_backtest_impl = lambda *args: (3.5, {"marker": "period"})
    assert changed_period.run_backtest_with_params(params)[1]["marker"] == "period"

    changed_scoring = _make_optimizer(
        strategy_path,
        initial_capital=200_000.0,
        start_date="2024-02-01",
        scoring_strategy=_AlternateScoring(),
    )
    changed_scoring._run_backtest_impl = lambda *args: (4.0, {"marker": "scoring"})
    assert changed_scoring.run_backtest_with_params(params)[1]["marker"] == "scoring"


def test_optimizer_cache_invalidates_when_data_or_engine_changes(tmp_path, monkeypatch):
    from simtradelab.backtest import optimizer_framework

    data = tmp_path / "data"
    stocks = data / "cn" / "stocks"
    stocks.mkdir(parents=True)
    stock = stocks / "600000.SH.parquet"
    pd.DataFrame({"close": [10.0]}).to_parquet(stock)
    monkeypatch.setenv("SIMTRADELAB_DATA_PATH", str(data))
    strategy = tmp_path / "backtest.py"
    strategy.write_text("VALUE = 1\n", encoding="utf-8")
    optimizer = _make_optimizer(strategy)
    calls = []

    def run(*_args):
        calls.append(len(calls) + 1)
        return float(calls[-1]), {"marker": calls[-1]}

    optimizer._run_backtest_impl = run
    assert optimizer.run_backtest_with_params({})[0] == 1.0
    assert optimizer.run_backtest_with_params({})[0] == 1.0
    pd.DataFrame({"close": [20.0]}).to_parquet(stock)
    assert optimizer.run_backtest_with_params({})[0] == 2.0
    stock.unlink()
    assert optimizer.run_backtest_with_params({})[0] == 3.0
    monkeypatch.setattr(optimizer_framework, "_engine_fingerprint", lambda: "new engine")
    assert optimizer.run_backtest_with_params({})[0] == 4.0
    monkeypatch.setenv("SIMTRADELAB_DATA_PATH", str(tmp_path / "other-data"))
    assert optimizer.run_backtest_with_params({})[0] == 5.0


def test_optimizer_failed_backtest_is_not_scored_or_cached(tmp_path, monkeypatch):
    import optuna

    strategy = tmp_path / "backtest.py"
    strategy.write_text("VALUE = 1\n", encoding="utf-8")
    optimizer = _make_optimizer(strategy)
    optimizer._runner = SimpleNamespace(run=lambda **kwargs: {})
    monkeypatch.setenv("SIMTRADELAB_STRATEGIES_PATH", str(tmp_path / "strategies"))
    study = optuna.create_study(direction="maximize")
    study.optimize(optimizer.objective, n_trials=1, catch=(StrategyExecutionError,))
    assert study.trials[0].state == optuna.trial.TrialState.FAIL
    assert "error" in study.trials[0].user_attrs
    assert list(optimizer.cache_dir.glob("*.pkl")) == []
    optimizer._cleanup_temp_strategy()


def test_optimizer_preserves_backtest_exception_reason(tmp_path, monkeypatch):
    strategy = tmp_path / "backtest.py"
    strategy.write_text("VALUE = 1\n", encoding="utf-8")
    optimizer = _make_optimizer(strategy)

    def fail(**_kwargs):
        raise RuntimeError("invalid price dataset")

    optimizer._runner = SimpleNamespace(run=fail)
    monkeypatch.setenv("SIMTRADELAB_STRATEGIES_PATH", str(tmp_path / "strategies"))
    with pytest.raises(StrategyExecutionError, match="invalid price dataset"):
        optimizer.run_backtest_with_params({})
    assert list(optimizer.cache_dir.glob("*.pkl")) == []
    optimizer._cleanup_temp_strategy()


def test_optimizer_resume_is_scoped_to_current_environment(tmp_path, monkeypatch):
    strategy = tmp_path / "backtest.py"
    strategy.write_text("VALUE = 1\n", encoding="utf-8")
    optimizer = _make_optimizer(strategy)
    environment = {"engine": "v1", "data": "v1"}
    monkeypatch.setattr(optimizer, "_cache_environment", lambda: dict(environment))
    monkeypatch.setattr(optimizer, "save_optimization_results", lambda study: None)
    calls = []

    def run(*_args):
        calls.append(1)
        return float(len(calls)), {"marker": len(calls)}

    optimizer._run_backtest_impl = run
    first = optimizer.optimize()
    resumed = optimizer.optimize()
    assert first.study_name == resumed.study_name
    assert len(calls) == 1
    environment["data"] = "v2"
    optimizer._best_score = 100.0
    optimizer._no_improvement_count = 99
    changed = optimizer.optimize()
    assert changed.study_name != first.study_name
    assert changed.best_value == 2.0
    assert len(changed.trials) == 1
    assert optimizer._best_score == 2.0


def test_optimizer_all_failed_trials_raise_and_clean_temporary_strategy(tmp_path, monkeypatch):
    strategy = tmp_path / "backtest.py"
    strategy.write_text("VALUE = 1\n", encoding="utf-8")
    optimizer = _make_optimizer(strategy)
    monkeypatch.setattr(optimizer, "_cache_environment", lambda: {"engine": "v1", "data": "v1"})
    optimizer._runner = SimpleNamespace(run=lambda **kwargs: {})
    monkeypatch.setenv("SIMTRADELAB_STRATEGIES_PATH", str(tmp_path / "strategies"))
    with pytest.raises(StrategyExecutionError, match="no successful trials"):
        optimizer.optimize()
    assert optimizer._temp_strategy_dir is None
    assert list(optimizer.cache_dir.glob("*.pkl")) == []


def test_optimizer_does_not_cache_when_environment_changes_during_execution(tmp_path, monkeypatch):
    strategy = tmp_path / "backtest.py"
    strategy.write_text("VALUE = 1\n", encoding="utf-8")
    optimizer = _make_optimizer(strategy)
    environment = {"engine": "v1", "data": "v1"}
    monkeypatch.setattr(optimizer, "_cache_environment", lambda: dict(environment))

    def run(*_args):
        environment["data"] = "v2"
        return 1.0, {"marker": 1}

    optimizer._run_backtest_impl = run
    assert optimizer.run_backtest_with_params({}) == (1.0, {"marker": 1})
    assert list(optimizer.cache_dir.glob("*.pkl")) == []
