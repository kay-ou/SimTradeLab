from types import SimpleNamespace

import pandas as pd
import pytest

from simtradelab.backtest.backtest_stats import StatsCollector
from simtradelab.backtest.config import BacktestConfig
from simtradelab.backtest.runner import BacktestRunner
from simtradelab.i18n import get_locale, set_locale
from simtradelab.ptrade.config_manager import config
from simtradelab.ptrade.lifecycle_controller import LifecyclePhase
from simtradelab.ptrade.market_profile import get_market_profile
from simtradelab.ptrade.order_processor import OrderProcessor
from simtradelab.ptrade.storage import resolve_market_data_path
from simtradelab.ptrade.strategy_engine import StrategyExecutionEngine
from simtradelab.service.data_server import DataServer


@pytest.fixture(autouse=True)
def reset_server():
    DataServer._instance = None
    DataServer._initialized = False
    yield
    DataServer._instance = None
    DataServer._initialized = False


@pytest.mark.parametrize("market,symbol,currency,expected_locale", [
    ("DE", "SAP.DE", "EUR", "de"), ("TW", "2330.TW", "TWD", "zh-TW"), ("HK", "0700.HK", "HKD", "zh-HK"),
])
def test_daily_market_loads_local_stock_and_benchmark(tmp_path, market, symbol, currency, expected_locale, capsys):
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
    if market == "HK":
        pd.DataFrame({"symbol": [symbol], "board_lot": [100]}).to_parquet(
            root / "metadata" / "stock_metadata.parquet", index=False,
        )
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
    assert result["market"] == market
    assert result["currency"] == currency
    assert result["timezone"] == profile.timezone
    assert get_locale() == expected_locale
    report_title = "Backtest-Bericht" if market == "DE" else "回測報告"
    assert report_title in capsys.readouterr().out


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
        expected_buy += 8.5
    expected_sell = broker + value * (profile.transfer_fee_rate + profile.stamp_tax_rate)
    if market == "TW":
        expected_buy, expected_sell = 143., 443.
    if market == "HK":
        expected_sell += 8.5
    processor.context = SimpleNamespace(market=market)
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


def _regional_api(simple_log, market, symbol, prices=(10., 10.), board_lot=None, odd_lot=False):
    runner = BacktestRunner()
    runner._profile = get_market_profile(market)
    dates = pd.to_datetime(["2025-01-02", "2025-01-06"])
    runner.stock_data_dict = {symbol: pd.DataFrame({
        "open": prices, "high": prices, "low": prices, "close": prices,
        "volume": [100000, 100000],
    }, index=dates)}
    runner.stock_metadata = (pd.DataFrame({"board_lot": [board_lot]}, index=[symbol])
                             if board_lot is not None else pd.DataFrame())
    runner.valuation_dict = runner.fundamentals_dict = runner.exrights_dict = {}
    runner.benchmark_data = runner.index_constituents = runner.stock_status_history = {}
    runner.adj_pre_cache = runner.adj_post_cache = runner.dividend_cache = {}
    runner.trade_days = dates
    context, api = runner._initialize_context(BacktestConfig(
        strategy_name="regional", market=market, taiwan_odd_lot=odd_lot,
        start_date=dates[0], end_date=dates[-1], initial_capital=1000000.,
    ), dates[-1], simple_log)
    context._lifecycle_controller.set_phase(LifecyclePhase.INITIALIZE)
    api.set_slippage(0.)
    api.set_limit_mode("UNLIMITED")
    context._lifecycle_controller.set_phase(LifecyclePhase.HANDLE_DATA)
    return api


@pytest.mark.parametrize("method", ["order", "order_target", "order_value", "order_target_value"])
def test_hk_board_lot_controls_all_order_entry_points(simple_log, method):
    api = _regional_api(simple_log, "HK", "0700.HK", board_lot=500)
    requested = 1200 if method in ("order", "order_target") else 12000.
    assert getattr(api, method)("0700.HK", requested)
    assert api.context.portfolio.positions["0700.HK"].amount == 1000
    assert api.context.blotter.filled_orders[-1].filled == 1000
    assert api.context.portfolio.cash == pytest.approx(989979.14)


@pytest.mark.parametrize("board_lot", [None, 0, -1, 1.5, float("nan"), float("inf"), True, "100"])
def test_hk_missing_or_invalid_board_lot_cannot_trade(simple_log, board_lot):
    api = _regional_api(simple_log, "HK", "0700.HK", board_lot=board_lot)
    with pytest.raises(ValueError, match="board_lot"):
        api.order("0700.HK", 1000)
    assert api.context.portfolio.cash == 1000000.
    assert not api.context.blotter.all_orders


def test_hk_volume_cap_and_partial_sell_use_symbol_board_lot(simple_log):
    api = _regional_api(simple_log, "HK", "0700.HK", board_lot=500)
    config.update_trading_config(limit_mode="LIMIT", volume_ratio=.012)
    assert api.order("0700.HK", 2000)
    assert api.context.portfolio.positions["0700.HK"].amount == 1000
    assert api.order("0700.HK", -750)
    assert api.context.portfolio.positions["0700.HK"].amount == 500


def test_hk_different_board_lots_are_independent(simple_log):
    api = _regional_api(simple_log, "HK", "0700.HK", board_lot=500)
    api.data_context.stock_data_dict["0005.HK"] = api.data_context.stock_data_dict["0700.HK"].copy()
    api.data_context.stock_metadata.loc["0005.HK", "board_lot"] = 100
    assert api.order("0700.HK", 1200)
    assert api.order("0005.HK", 1200)
    assert api.context.portfolio.positions["0700.HK"].amount == 1000
    assert api.context.portfolio.positions["0005.HK"].amount == 1200


@pytest.mark.parametrize("previous,limit_up,limit_down", [(49.95, 54.9, 45.), (100., 110., 90.)])
def test_tw_tick_rounded_limits_block_unfillable_orders(simple_log, previous, limit_up, limit_down):
    api = _regional_api(simple_log, "TW", "2330.TW", prices=(previous, limit_up))
    assert api.check_limit("2330.TW") == {"2330.TW": 1}
    assert api.order("2330.TW", 1000) is None
    assert api.context.portfolio.cash == 1000000.
    frame = api.data_context.stock_data_dict["2330.TW"]
    frame.loc[frame.index[-1], ["open", "high", "low", "close"]] = limit_down
    api.context.portfolio.add_position("2330.TW", 1000, previous, frame.index[0])
    assert api.check_limit("2330.TW") == {"2330.TW": -1}
    assert api.order("2330.TW", -1000) is None
    assert api.context.portfolio.positions["2330.TW"].amount == 1000


@pytest.mark.parametrize("price,tick", [(9.99,.01), (10.,.05), (49.95,.05), (50.,.1),
                                      (100.,.5), (500.,1.), (1000.,5.)])
def test_tw_market_slippage_uses_valid_tick_and_limit(simple_log, price, tick):
    api = _regional_api(simple_log, "TW", "2330.TW", prices=(price, price))
    config.update_trading_config(fixed_slippage=tick * .8)
    assert api.order_processor.get_execution_price("2330.TW", is_buy=True) == pytest.approx(price + tick)
    assert api.order_processor.get_execution_price("2330.TW", is_buy=False) <= price
    assert api.order_processor.get_execution_price("2330.TW", limit_price=price, is_buy=True) == price
    with pytest.raises(ValueError, match="tick"):
        api.order("2330.TW", 1000, limit_price=price + tick / 2)


def test_tw_odd_lot_mode_is_explicit_and_limits_each_order(simple_log):
    regular = _regional_api(simple_log, "TW", "2330.TW")
    assert regular.order("2330.TW", 99) is None
    odd = _regional_api(simple_log, "TW", "2330.TW", odd_lot=True)
    assert odd.order("2330.TW", 99)
    assert odd.context.portfolio.positions["2330.TW"].amount == 99
    assert odd.order_target("2330.TW", 0)
    assert not odd.context.portfolio.positions
    assert odd.order("2330.TW", 1000) is None
    with pytest.raises(ValueError, match="taiwan_odd_lot"):
        BacktestConfig(strategy_name="bad", market="HK", taiwan_odd_lot=True,
                       start_date="2025-01-02", end_date="2025-01-06")


@pytest.mark.parametrize("market,expected_buy,expected_sell", [
    ("HK", 9.96, 9.96), ("TW", 20., 33.), ("DE", 4.57, 4.57),
])
def test_regional_fees_round_components_before_charging(simple_log, market, expected_buy, expected_sell):
    api = _regional_api(simple_log, market, "stock", board_lot=100 if market == "HK" else None)
    assert api.order_processor.calculate_commission(1, 4567.89) == expected_buy
    assert api.order_processor.calculate_commission(1, 4567.89, is_sell=True) == expected_sell



@pytest.mark.parametrize("market,symbol", [("DE", "SAP.DE"), ("TW", "2330.TW"), ("HK", "0700.HK")])
def test_regional_dividends_do_not_inherit_cn_withholding(simple_log, market, symbol):
    api = _regional_api(simple_log, market, symbol, board_lot=100 if market == "HK" else None)
    context = api.context
    context.portfolio.add_position(symbol, 1000, 10., pd.Timestamp("2025-01-02"))
    api.data_context.dividend_cache = {symbol: {"20250106": .5}}
    engine = StrategyExecutionEngine(context=context, api=api, stats_collector=StatsCollector(), log=simple_log)
    engine._process_dividend_events(context.current_dt)
    assert context.portfolio.cash == 1000500.
    assert context.portfolio.positions[symbol].amount == 1000


@pytest.mark.parametrize("market,board_lot", [("DE", None), ("TW", None), ("HK", 100)])
def test_regional_cash_adjustment_includes_fees(simple_log, market, board_lot):
    api = _regional_api(simple_log, market, "stock", board_lot=board_lot)
    api.context.portfolio._cash = 10000.
    order_id = api.order("stock", 1000)
    if market == "TW":
        assert order_id is None
        assert api.context.portfolio.cash == 10000.
    else:
        assert order_id
        assert api.context.portfolio.cash >= 0.
        assert api.context.portfolio.positions["stock"].amount < 1000


@pytest.mark.parametrize("market,symbol,amount,expected_fee,final_value", [
    ("DE", "SAP.DE", 10, [1., 1.02], 200017.98),
    ("TW", "2330.TW", 1000, [143., 451.], 201406.),
    ("HK", "0700.HK", 100, [20.86, 22.08], 200157.06),
])
def test_regional_daily_round_trip_matches_fixed_cash_baseline(tmp_path, market, symbol, amount, expected_fee, final_value):
    root = tmp_path / market.lower()
    (root / "stocks").mkdir(parents=True)
    (root / "metadata").mkdir()
    dates = pd.to_datetime(["2025-01-02", "2025-01-06"])
    frame = pd.DataFrame({"date": dates, "open": [100.,102.], "high": [100.,102.],
                          "low": [100.,102.], "close": [100.,102.], "volume": [100000.,100000.]})
    frame.to_parquet(root / "stocks" / (symbol + ".parquet"), index=False)
    frame.to_parquet(root / "metadata" / "benchmark.parquet", index=False)
    frame[["date"]].to_parquet(root / "metadata" / "trade_days.parquet", index=False)
    if market == "HK":
        pd.DataFrame({"symbol": [symbol], "board_lot": [100]}).to_parquet(root / "metadata" / "stock_metadata.parquet", index=False)
    strategy = tmp_path / "strategies" / "regional"
    strategy.mkdir(parents=True)
    (strategy / "backtest.py").write_text(
        "def initialize(context):\n"
        "    set_universe([%r])\n"
        "    set_slippage(0.)\n"
        "    set_limit_mode('UNLIMITED')\n"
        "\ndef handle_data(context, data):\n"
        "    if context.current_dt.day == 2:\n"
        "        order(%r, %d)\n"
        "    else:\n"
        "        order_target(%r, 0)\n" % (symbol, symbol, amount, symbol), encoding="utf-8",
    )
    runner = BacktestRunner()
    result = runner.run(BacktestConfig(
        strategy_name="regional", market=market, data_path=str(tmp_path),
        strategies_path=str(tmp_path / "strategies"), initial_capital=200000.,
        start_date=dates[0], end_date=dates[-1], enable_charts=False,
        enable_logging=False, enable_export=True, enable_multiprocessing=False,
    ))
    assert result["_stats"].trade_dates == list(dates)
    assert [trade[3] for trade in result["_stats"].trades] == ["buy", "sell"]
    assert [trade[4] for trade in result["_stats"].trades] == [amount, amount]
    assert [trade[5] for trade in result["_stats"].trades] == [100., 102.]
    assert [trade[7] for trade in result["_stats"].trades] == expected_fee
    assert not runner.context.portfolio.positions
    assert runner.context.portfolio.cash == pytest.approx(final_value)
    assert result["final_value"] == pytest.approx(final_value)
    assert result["_benchmark_nav"] == [1., 1.02]
    exports = list(strategy.joinpath("stats").glob("*.csv"))
    assert len(exports) == 2
    for csv in exports:
        exported = pd.read_csv(csv)
        assert "currency" in exported.columns
        if not exported.empty:
            assert set(exported["market"]) == {market}
            assert set(exported["currency"]) == {get_market_profile(market).currency}


def test_tw_reference_price_handles_ex_dividend_limits(simple_log):
    api = _regional_api(simple_log, "TW", "2330.TW", prices=(100., 108.5))
    frame = api.data_context.stock_data_dict["2330.TW"]
    frame["reference_price"] = [100., 99.]
    assert api.check_limit("2330.TW") == {"2330.TW": 1}
    assert api.order("2330.TW", 1000) is None


@pytest.mark.parametrize("missing_reference", [float("nan"), None, pd.NA])
def test_tw_missing_reference_uses_previous_close_and_blocks_limit_buy(simple_log, missing_reference):
    api = _regional_api(simple_log, "TW", "2330.TW", prices=(10., 11.))
    frame = api.data_context.stock_data_dict["2330.TW"]
    frame["reference_price"] = [9., missing_reference]
    assert api.check_limit("2330.TW") == {"2330.TW": 1}
    assert api.order("2330.TW", 1000) is None
    assert api.context.portfolio.cash == 1000000.
    assert not api.context.portfolio.positions
    assert not api.context.blotter.all_orders


@pytest.mark.parametrize("method,requested", [("order", 1000), ("order_value", 10000.)])
def test_tw_odd_lot_rejects_original_oversized_buy_before_cash_adjustment(simple_log, method, requested):
    api = _regional_api(simple_log, "TW", "2330.TW", odd_lot=True)
    api.context.portfolio._cash = 1000.
    assert getattr(api, method)("2330.TW", requested) is None
    assert api.context.portfolio.cash == 1000.
    assert not api.context.portfolio.positions
    assert not api.context.blotter.all_orders
    assert not api._pending_trade_callbacks


@pytest.mark.parametrize("method,requested", [("order", 999), ("order_value", 9990.)])
def test_tw_valid_odd_lot_buy_still_adjusts_for_cash(simple_log, method, requested):
    api = _regional_api(simple_log, "TW", "2330.TW", odd_lot=True)
    api.context.portfolio._cash = 1000.
    assert getattr(api, method)("2330.TW", requested)
    assert api.context.portfolio.positions["2330.TW"].amount == 98
    assert api.context.portfolio.cash == 0.


def test_tw_odd_lot_rejects_oversized_sell_value_before_position_adjustment(simple_log):
    api = _regional_api(simple_log, "TW", "2330.TW", odd_lot=True)
    api.context.portfolio.add_position("2330.TW", 100, 10., api.context.current_dt)
    assert api.order_value("2330.TW", -10000.) is None
    assert api.context.portfolio.positions["2330.TW"].amount == 100
    assert api.context.portfolio.cash == 1000000.
    assert not api.context.blotter.all_orders


@pytest.mark.parametrize("market,board_lot", [("HK", 500), ("TW", None)])
@pytest.mark.parametrize("entry", ["order", "execute_sell"])
def test_regional_t1_cannot_turn_board_lot_sell_into_odd_lot(simple_log, market, board_lot, entry):
    api = _regional_api(simple_log, market, "stock", board_lot=board_lot)
    api.context.t_plus_1 = True
    api.context.portfolio.add_position("stock", 1250, 10., api.context.current_dt)
    api.context.portfolio.positions["stock"].enable_amount = 250
    if entry == "order":
        assert api.order("stock", -1000) is None
    else:
        assert api.order_processor.execute_sell("stock", 1000, 10.) is False
    assert api.context.portfolio.positions["stock"].amount == 1250
    assert api.context.portfolio.positions["stock"].enable_amount == 250
    assert api.context.portfolio.cash == 1000000.
    assert not api.context.blotter.all_orders
    assert not api._pending_trade_callbacks


@pytest.mark.parametrize("market,board_lot", [("HK", 500), ("TW", None)])
def test_regional_t1_truncation_keeps_whole_lots_and_execution_records(simple_log, market, board_lot):
    api = _regional_api(simple_log, market, "stock", board_lot=board_lot)
    api.context.t_plus_1 = True
    api.context.portfolio.add_position("stock", 2250, 10., api.context.current_dt)
    api.context.portfolio.positions["stock"].enable_amount = 1250
    assert api.order("stock", -2000)
    assert api.context.blotter.filled_orders[-1].filled == -1000
    assert api._pending_trade_callbacks[-1]["business_amount"] == 1000
    assert api.context.portfolio.positions["stock"].amount == 1250
    assert api.context.portfolio.positions["stock"].enable_amount == 250


@pytest.mark.parametrize("market,odd_lot,available", [("CN", False, 50), ("TW", True, 250)])
def test_t1_keeps_supported_odd_lot_sell_behavior(simple_log, market, odd_lot, available):
    api = _regional_api(simple_log, market, "stock", odd_lot=odd_lot)
    api.context.t_plus_1 = True
    api.context.portfolio.add_position("stock", 1250, 10., api.context.current_dt)
    api.context.portfolio.positions["stock"].enable_amount = available
    assert api.order("stock", -500)
    assert api.context.blotter.filled_orders[-1].filled == -available
    assert api.context.portfolio.positions["stock"].amount == 1250 - available


def test_tw_first_bar_uses_explicit_reference_without_future_prices(simple_log):
    api = _regional_api(simple_log, "TW", "2330.TW", prices=(11., float("nan")))
    frame = api.data_context.stock_data_dict["2330.TW"]
    frame["reference_price"] = [10., 10.]
    api.context.current_dt = frame.index[0]
    assert api.check_limit("2330.TW") == {"2330.TW": 1}
    assert api.order("2330.TW", 1000) is None


def test_tw_sub_tick_price_limit_moves_at_least_one_tick(simple_log):
    api = _regional_api(simple_log, "TW", "2330.TW", prices=(.02, .03))
    assert api.check_limit("2330.TW") == {"2330.TW": 1}
    assert api.order("2330.TW", 1000) is None


@pytest.mark.parametrize("locale,currency,pnl_label", [("de", "EUR", "Gewinn/Verlust (EUR)"),
                                                    ("zh", "HKD", "盈亏（HKD）"), ("en", "TWD", "P&L (TWD)"),
                                                    ("zh-TW", "TWD", "損益（TWD）"), ("zh-HK", "HKD", "盈虧（HKD）")])
def test_monetary_charts_identify_currency_independently_of_locale(tmp_path, locale, currency, pnl_label):
    import matplotlib.pyplot as plt

    from simtradelab.backtest.stats import _plot_daily_pnl, _plot_positions_value, _plot_trade_amounts

    previous = get_locale()
    fig, axes = plt.subplots(3)
    try:
        set_locale(locale)
        dates = pd.to_datetime(["2025-01-02", "2025-01-06"])
        amounts = pd.Series([10., 20.]).to_numpy()
        _plot_daily_pnl(axes[0], dates, amounts, currency)
        _plot_trade_amounts(axes[1], dates, amounts, amounts, currency)
        _plot_positions_value(axes[2], dates, amounts, currency)
        assert axes[0].get_ylabel() == pnl_label
        if locale in {"zh-TW", "zh-HK"}:
            assert axes[0].get_title() == ("每日損益" if locale == "zh-TW" else "每日盈虧")
            assert axes[1].get_legend_handles_labels()[1] == ["買入金額", "賣出金額" if locale == "zh-TW" else "沽出金額"]
        assert all(currency in ax.get_ylabel() for ax in axes)
        output = tmp_path / "currency.png"
        fig.savefig(output)
        assert output.stat().st_size > 0
    finally:
        set_locale(previous)
        plt.close(fig)
