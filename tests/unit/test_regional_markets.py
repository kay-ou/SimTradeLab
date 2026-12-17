import pandas as pd
import pytest

from simtradelab.backtest.config import BacktestConfig
from simtradelab.backtest.runner import BacktestRunner
from simtradelab.ptrade.config_manager import config
from simtradelab.ptrade.market_profile import get_market_profile
from simtradelab.ptrade.order_processor import OrderProcessor
from simtradelab.ptrade.storage import resolve_market_data_path
from simtradelab.service.data_server import DataServer


@pytest.fixture(autouse=True)
def reset_server():
    DataServer._instance = None
    DataServer._initialized = False
    yield
    DataServer._instance = None
    DataServer._initialized = False


@pytest.mark.parametrize("market,symbol,currency", [
    ("DE", "SAP.DE", "EUR"), ("TW", "2330.TW", "TWD"), ("HK", "0700.HK", "HKD"),
])
def test_daily_market_loads_local_stock_and_benchmark(tmp_path, market, symbol, currency):
    profile = get_market_profile(market)
    assert profile.currency == currency
    assert BacktestConfig(strategy_name="example", market=market.lower(),
                          start_date="2025-01-01", end_date="2025-01-03").market == market
    root = tmp_path / profile.data_dir_name
    (root / "stocks").mkdir(parents=True)
    (root / "metadata").mkdir()
    frame = pd.DataFrame({"date": pd.to_datetime(["2025-01-02", "2025-01-03"]),
                          "open": [100., 101.], "high": [102., 103.], "low": [99., 100.],
                          "close": [101., 102.], "volume": [10000., 10000.]})
    frame.to_parquet(root / "stocks" / (symbol + ".parquet"), index=False)
    frame.to_parquet(root / "metadata" / "benchmark.parquet", index=False)
    frame[["date"]].to_parquet(root / "metadata" / "trade_days.parquet", index=False)
    runner = BacktestRunner()
    benchmark = runner._load_data({"price"}, data_path=str(tmp_path),
                                  market=market, enable_multiprocessing=False)
    assert benchmark["close"].iloc[0] == 101.
    assert runner.stock_data_dict[symbol]["close"].iloc[1] == 102.
    assert runner._data_server._default_benchmark == profile.default_benchmark
    assert resolve_market_data_path(str(tmp_path / "us"), market) == root
    strategy = tmp_path / "strategies" / "example"
    strategy.mkdir(parents=True)
    (strategy / "backtest.py").write_text(
        "def initialize(context):\n"
        "    g.security = %r\n"
        "    set_universe([g.security])\n"
        "    set_benchmark(%r)\n"
        "\ndef handle_data(context, data):\n"
        "    if g.security not in context.portfolio.positions:\n"
        "        order_target_value(g.security, context.portfolio.total_value * 0.9)\n" % (symbol, profile.default_benchmark),
        encoding="utf-8",
    )
    DataServer._instance = None
    DataServer._initialized = False
    runner = BacktestRunner()
    result = runner.run(BacktestConfig(
        strategy_name="example", market=market, data_path=str(tmp_path),
        strategies_path=str(tmp_path / "strategies"), initial_capital=1000000.,
        start_date="2025-01-02", end_date="2025-01-03",
        enable_charts=False, enable_logging=False, enable_multiprocessing=False,
    ))
    assert result["_benchmark_nav"] == pytest.approx([1., 102. / 101.])
    assert result["_stats"].trades
    assert any(symbol in trade for trade in result["_stats"].trades)


@pytest.mark.parametrize("market", ["DE", "TW", "HK"])
def test_missing_local_market_does_not_read_flat_or_foreign_data(tmp_path, market):
    (tmp_path / "stocks").mkdir()
    assert resolve_market_data_path(str(tmp_path), market) == tmp_path / market.lower()
    with pytest.raises(ValueError, match="minute backtests are not supported"):
        BacktestConfig(strategy_name="example", market=market, frequency="1m",
                       start_date="2025-01-01", end_date="2025-01-03")


@pytest.mark.parametrize("market", ["CN", "US", "DE", "TW", "HK"])
def test_market_fee_defaults_cover_hong_kong_buy_tax(monkeypatch, market):
    monkeypatch.setattr(config, "trading", config.trading)
    profile = get_market_profile(market)
    config.apply_market_defaults(profile)
    processor = OrderProcessor.__new__(OrderProcessor)
    value = 100000.
    broker = max(value * profile.commission_ratio, profile.min_commission)
    expected_buy = broker + value * profile.transfer_fee_rate
    if market == "HK":
        expected_buy += value * profile.stamp_tax_rate
    expected_sell = broker + value * (profile.transfer_fee_rate + profile.stamp_tax_rate)
    assert processor.calculate_commission(1000, 100.) == pytest.approx(expected_buy)
    assert processor.calculate_commission(1000, 100., is_sell=True) == pytest.approx(expected_sell)


def test_market_switch_discards_previous_market_cache(tmp_path):
    for market in ("DE", "HK"):
        profile = get_market_profile(market)
        directory = tmp_path / profile.data_dir_name / "stocks"
        directory.mkdir(parents=True)
        frame = pd.DataFrame({"date": pd.to_datetime(["2025-01-02", "2025-01-03"]),
                              "open": [100., 101.], "high": [102., 103.], "low": [99., 100.],
                              "close": [101., 102.], "volume": [10000., 10000.]})
        frame.to_parquet(directory / (profile.default_benchmark + ".parquet"), index=False)
    runner = BacktestRunner()
    runner._load_data({"price"}, data_path=str(tmp_path), market="DE", enable_multiprocessing=False)
    runner._load_data({"price"}, data_path=str(tmp_path), market="HK", enable_multiprocessing=False)
    assert runner._data_server._default_benchmark == "^HSI"
    assert "^GDAXI" not in runner.stock_data_dict
