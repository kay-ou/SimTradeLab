"""Observable local contracts; partial/pending APIs retain their support classifications."""

import csv
import json
from collections import OrderedDict
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from simtradelab.ptrade.lifecycle_controller import LifecyclePhase


@pytest.fixture
def query_api(ptrade_api):
    api = ptrade_api
    api.context.current_dt = pd.Timestamp("2024-01-05")
    api.context._lifecycle_controller.set_phase(LifecyclePhase.INITIALIZE)
    api.set_slippage(0.0)
    api.context._lifecycle_controller.set_phase(LifecyclePhase.HANDLE_DATA)
    symbols = ["600000.SS", "000001.SZ", "600002.SS"]
    dates = pd.date_range("2024-01-01", periods=20)
    api.data_context.stock_data_dict = {
        symbol: pd.DataFrame(
            {"open": 10.0, "high": 10.0, "low": 10.0, "close": 10.0, "volume": 100_000.0, "amount": 1_000_000.0},
            index=dates,
        )
        for symbol in symbols
    }
    api.data_context.stock_metadata = pd.DataFrame(
        {
            "stock_name": ["银行A", "银行B", "工业C"],
            "listed_date": ["2000-01-01", "2000-01-01", "2024-01-04"],
            "de_listed_date": ["2900-01-01", "2900-01-01", "2024-01-10"],
            "blocks": [
                json.dumps({"HY": [["I01", "银行"]]}),
                json.dumps({"HY": [["I01", "银行"]]}),
                json.dumps({"HY": [["I02", "工业"]]}),
            ],
        },
        index=symbols,
    )
    return api


@pytest.mark.parametrize(("market", "expected"), [("XSHG", ["600000.SS", "600002.SS"]), ("XSHE", ["000001.SZ"])])
def test_market_detail_filters_exchange_and_returns_names(query_api, market, expected):
    result = query_api.get_market_detail(market)
    assert list(result.columns) == ["hq_type_code", "prod_code", "prod_name", "trade_time_rule"]
    assert result["prod_code"].tolist() == expected
    assert result["prod_name"].tolist() == query_api.data_context.stock_metadata.loc[expected, "stock_name"].tolist()
    assert result["hq_type_code"].tolist() == ["EQUITY"] * len(expected)


def test_stock_info_returns_requested_metadata_and_defaults(query_api):
    result = query_api.get_stock_info(["600000.SS", "MISSING"], field=["stock_name", "listed_date", "de_listed_date"])
    assert result == {
        "600000.SS": {"stock_name": "银行A", "listed_date": "2000-01-01", "de_listed_date": "2900-01-01"},
        "MISSING": {"stock_name": "MISSING", "de_listed_date": "2900-01-01"},
    }
    assert query_api.get_stock_info("600000.SS", field="listed_date") == {"600000.SS": {"listed_date": "2000-01-01"}}


def test_stock_name_preserves_requested_codes(query_api):
    assert query_api.get_stock_name(["000001.SZ", "MISSING", "600000.SS"]) == {
        "000001.SZ": "银行B",
        "MISSING": None,
        "600000.SS": "银行A",
    }
    assert query_api.get_stock_name("600000.SS") == {"600000.SS": "银行A"}


def test_stock_status_uses_asof_snapshot(query_api):
    query_api.data_context.stock_status_history = {
        "20240103": {"ST": {"600000.SS": True}},
        "20240106": {"ST": {"000001.SZ": True}},
    }
    assert query_api.get_stock_status(["600000.SS", "000001.SZ", "MISSING"], query_date="2024-01-05") == {
        "600000.SS": True,
        "000001.SZ": False,
        "MISSING": None,
    }
    assert query_api.get_stock_status("000001.SZ", query_date="2024-01-06") == {"000001.SZ": True}


def test_stock_blocks_decodes_metadata(query_api):
    assert query_api.get_stock_blocks("600000.SS") == {"HY": [["I01", "银行"]]}
    assert query_api.get_stock_blocks("MISSING") is None
    query_api.data_context.stock_metadata.loc["600000.SS", "blocks"] = "invalid-json"
    assert query_api.get_stock_blocks("600000.SS") is None


def test_industry_stocks_groups_metadata(query_api):
    assert query_api.get_industry_stocks("I01") == ["600000.SS", "000001.SZ"]
    assert query_api.get_industry_stocks() == {
        "I01": {"name": "银行", "stocks": ["600000.SS", "000001.SZ"]},
        "I02": {"name": "工业", "stocks": ["600002.SS"]},
    }
    assert query_api.get_industry_stocks("MISSING") == []


@pytest.mark.parametrize(
    ("date", "expected"),
    [
        ("2024-01-03", ["600000.SS", "000001.SZ"]),
        ("2024-01-05", ["600000.SS", "000001.SZ", "600002.SS"]),
        ("2024-01-10", ["600000.SS", "000001.SZ"]),
    ],
)
def test_ashares_respects_listing_and_delisting_dates(query_api, date, expected):
    assert query_api.get_Ashares(date=date) == expected


def test_reits_local_filter_respects_historical_universe(query_api):
    """Local metadata filtering, not evidence against a live broker REITs catalogue."""
    metadata = query_api.data_context.stock_metadata
    metadata.index = ["508001.SS", "180001.SZ", "600002.SS"]
    metadata.loc["600002.SS", "stock_name"] = "示例REIT"
    assert query_api.get_reits_list(date="2024-01-03") == ["180001.SZ", "508001.SS"]
    assert query_api.get_reits_list(date="2024-01-05") == ["180001.SZ", "508001.SS", "600002.SS"]
    assert query_api.get_reits_list(date="2024-01-10") == ["180001.SZ", "508001.SS"]


def test_reits_local_prefix_fallback_without_metadata(query_api):
    query_api.data_context.stock_metadata = pd.DataFrame()
    query_api.data_context.stock_data_dict = {
        "508001.SS": pd.DataFrame(),
        "180001.SZ": pd.DataFrame(),
        "600000.SS": pd.DataFrame(),
    }
    assert query_api.get_reits_list() == ["180001.SZ", "508001.SS"]


def test_trend_local_minute_selection_is_date_bounded_and_copied(query_api):
    """Protect the local minute-data approximation; auction semantics remain pending."""
    dates = pd.to_datetime(["2024-01-04 09:25", "2024-01-05 09:25", "2024-01-05 09:31", "2024-01-06 09:25"])
    source = pd.DataFrame({"close": [9.0, 10.0, 11.0, 12.0], "volume": [100, 200, 300, 400]}, index=dates)
    query_api.data_context.stock_data_dict_1m = {"600000.SS": source}
    result = query_api.get_trend_data(date="2024-01-05", stocks=["600000.SS", "MISSING"])
    assert isinstance(result, OrderedDict)
    assert list(result) == ["600000.SS"]
    pd.testing.assert_frame_equal(result["600000.SS"], source.iloc[1:3])
    result["600000.SS"].iloc[0, 0] = -1.0
    assert source.iloc[1, 0] == 10.0


def test_trend_local_daily_fallback_and_market_selection(query_api):
    query_api.data_context.stock_data_dict_1m = None
    result = query_api.get_trend_data(date="2024-01-03", market="XSHE")
    assert list(result) == ["000001.SZ"]
    assert result["000001.SZ"].index.tolist() == [pd.Timestamp("2024-01-03")]
    assert query_api.get_trend_data(date="2023-12-31", stocks="000001.SZ") == OrderedDict()


@pytest.mark.parametrize(
    ("types", "expected"),
    [(None, []), (["ST"], ["600002.SS", "000001.SZ"]), ([], ["600002.SS", "600000.SS", "000001.SZ"])],
)
def test_filter_stock_by_status_preserves_order_and_historical_date(query_api, types, expected):
    controller = query_api.context._lifecycle_controller
    controller.reset()
    controller.set_phase(LifecyclePhase.INITIALIZE)
    controller.set_phase(LifecyclePhase.BEFORE_TRADING_START)
    query_api.data_context.stock_status_history = {
        "20240103": {"ST": {"600000.SS": True}, "HALT": {"000001.SZ": True}, "DELISTING": {"600002.SS": True}},
        "20240106": {"ST": {}, "HALT": {}, "DELISTING": {}},
    }
    stocks = ["600002.SS", "600000.SS", "000001.SZ"]
    assert query_api.filter_stock_by_status(stocks, filter_type=types, query_date="2024-01-05") == expected
    assert stocks == ["600002.SS", "600000.SS", "000001.SZ"]
    assert query_api.filter_stock_by_status("000001.SZ", filter_type=["ST"], query_date="2024-01-05") == ["000001.SZ"]


@pytest.mark.parametrize(
    ("time", "expected"),
    [
        ("09:30", 0),
        ("09:31", 1),
        ("10:00", 30),
        ("11:30", 120),
        ("12:00", 120),
        ("13:00", 120),
        ("13:01", 121),
        ("14:00", 180),
        ("15:00", 240),
        ("15:30", 240),
    ],
)
def test_current_kline_count_session_boundaries(query_api, time, expected):
    query_api.context.current_dt = pd.Timestamp("2024-01-05 " + time)
    assert query_api.get_current_kline_count() == expected


@pytest.mark.parametrize("frequency", ["1d", "1m"])
def test_frequency_matches_backtest_context(query_api, frequency):
    query_api.context.frequency = frequency
    assert query_api.get_frequency() == frequency


def test_business_type_uses_context_and_uppercases(query_api):
    assert query_api.get_business_type() == "STOCK"
    query_api.context.g.business_type = "future"
    assert query_api.get_business_type() == "FUTURE"


def test_is_trade_is_false_in_local_backtest(query_api):
    assert query_api.is_trade() is False


def test_user_name_is_explicitly_simulated(query_api):
    assert query_api.get_user_name() == "backtest_user"


def test_research_path_uses_configured_strategy_root(query_api, monkeypatch, tmp_path):
    monkeypatch.setenv("SIMTRADELAB_STRATEGIES_PATH", str(tmp_path / "strategies"))
    result = query_api.get_research_path()
    assert result == str(tmp_path / "research") + "/"
    assert Path(result).is_dir()


def test_trades_file_exports_actual_current_day_fills(query_api, monkeypatch, tmp_path):
    monkeypatch.setenv("SIMTRADELAB_STRATEGIES_PATH", str(tmp_path / "strategies"))
    query_api.context.current_dt = pd.Timestamp("2024-01-04")
    old_id = query_api.order("600000.SS", 100, limit_price=10.0)
    assert old_id is not None
    query_api.context.current_dt = pd.Timestamp("2024-01-05")
    query_api.context.portfolio.positions["600000.SS"].enable_amount = 100
    buy_id = query_api.order("000001.SZ", 200, limit_price=10.0)
    sell_id = query_api.order("600000.SS", -100, limit_price=10.0)
    assert buy_id is not None and sell_id is not None
    query_api.context._lifecycle_controller.set_phase(LifecyclePhase.AFTER_TRADING_END)

    path = query_api.get_trades_file(save_path="exports")

    assert Path(path) == tmp_path / "research" / "exports" / "trades_20240105.csv"
    with Path(path).open(encoding="utf-8", newline="") as file:
        rows = {row["order_id"]: row for row in csv.DictReader(file)}
    assert set(rows) == {buy_id, sell_id}
    assert old_id not in rows
    assert rows[buy_id]["order_type"] == "buy"
    assert rows[sell_id]["order_type"] == "sell"
    assert rows[buy_id]["security_code"] == "000001.SZ"
    assert rows[sell_id]["security_code"] == "600000.SS"
    assert float(rows[buy_id]["volume"]) == 200
    assert float(rows[sell_id]["volume"]) == 100
    np.testing.assert_allclose([float(row["price"]) for row in rows.values()], 10.0)
    assert float(rows[buy_id]["total_money"]) == 2000.0
    assert float(rows[sell_id]["total_money"]) == 1000.0


def test_set_benchmark_selects_and_registers_available_data(ptrade_api):
    ptrade_api.context._lifecycle_controller.set_phase(LifecyclePhase.INITIALIZE)
    source = ptrade_api.data_context.stock_data_dict["600000.SH"]
    ptrade_api.set_benchmark("600000.SH")
    assert ptrade_api.context.benchmark == "600000.SH"
    assert ptrade_api.data_context.benchmark_data["600000.SH"] is source
    ptrade_api.data_context.benchmark_data["000300.SS"] = source
    ptrade_api.set_benchmark("000300.XSHG")
    assert ptrade_api.context.benchmark == "000300.SS"


def test_set_parameters_merges_values_and_preserves_broker_profile(query_api):
    assert query_api.set_parameters(alpha=1, window=5) is None
    query_api.set_parameters(alpha=2)
    assert query_api.context.params == {"alpha": 2, "window": 5}
    with pytest.raises(ValueError, match="broker_profile"):
        query_api.set_parameters(broker_profile="shanxi")
    assert query_api.broker_profile == "auto"
    assert query_api.context.params == {"alpha": 2, "window": 5}


def test_run_interval_remains_inactive_in_backtest(ptrade_api):
    """The documented live-only scheduler must not register daily backtest callbacks."""
    ptrade_api.context._lifecycle_controller.set_phase(LifecyclePhase.INITIALIZE)
    calls = []
    assert ptrade_api.run_interval(ptrade_api.context, lambda context: calls.append(context), seconds=10) is None
    assert calls == []
    assert ptrade_api._daily_tasks == []


def test_option_queries_keep_local_placeholders(query_api):
    """These assertions cover local placeholders, not live option-data compatibility."""
    assert query_api.get_opt_objects(date="2024-01-05") == []
    assert query_api.get_opt_last_dates(security="510300.SS", date="2024-01-05", underlying="510300.SS") == []
    assert (
        query_api.get_opt_contracts(
            security="510300.SS", date="2024-01-05", underlying="510300.SS", last_date="2024-01-24"
        )
        == []
    )
    assert query_api.get_contract_info("10000001.XSHO") == {"contract": "10000001.XSHO"}
