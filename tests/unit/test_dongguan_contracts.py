"""Regressions from the Dongguan test_codex backtest on 2026-12-15."""

import pandas as pd
import pytest

from simtradelab.ptrade.context import PTradeMode
from simtradelab.ptrade.lifecycle_controller import LifecyclePhase
from simtradelab.ptrade.object import Order


@pytest.fixture
def dongguan_api(ptrade_api, data_context):
    ptrade_api.broker_profile = "dongguan"
    ptrade_api.context.broker_profile = "dongguan"
    ptrade_api.context.current_dt = pd.Timestamp("2026-12-11 09:31")
    data_context.valuation_dict["600570.SS"] = pd.DataFrame({
        "date": pd.to_datetime(["2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"]),
        "total_value": [44551989176.94, 44855451001.90, 44779585545.66, 999.0],
        "float_value": [44551989176.94, 44855451001.90, 44779585545.66, 999.0],
        "secu_abbr": ["恒生电子"] * 4,
    })
    return ptrade_api


@pytest.mark.parametrize("indexed", [False, True])
@pytest.mark.parametrize("date, day, value", [
    (None, "2026-12-10", 44779585545.66),
    ("20261211", "2026-12-10", 44779585545.66),
    ("20261210", "2026-12-10", 44779585545.66),
    ("20261209", "2026-12-09", 44855451001.90),
    ("20261208", "2026-12-08", 44551989176.94),
])
def test_valuation_matches_observed_dates_and_columns(dongguan_api, data_context, indexed, date, day, value):
    if indexed:
        data_context.valuation_dict["600570.SS"] = data_context.valuation_dict["600570.SS"].set_index("date")
    fields = ["total_value", "float_value"]
    result = dongguan_api.get_fundamentals("600570.SS", "valuation", fields=fields, date=date)
    expected = pd.DataFrame({
        "float_value": [value], "total_value": [value],
        "secu_abbr": ["恒生电子"], "trading_day": [day],
    }, index=["600570.SS"])
    pd.testing.assert_frame_equal(result, expected)
    assert fields == ["total_value", "float_value"]


@pytest.mark.parametrize("profile", ["community", "guosheng", "shanxi", "auto"])
def test_dongguan_valuation_rule_does_not_change_other_profiles(dongguan_api, profile):
    dongguan_api.broker_profile = profile
    result = dongguan_api.get_fundamentals("600570.SS", "valuation", fields=["total_value"])
    assert list(result.columns) == ["total_value"]
    assert result.loc["600570.SS", "total_value"] == 999.0


@pytest.mark.parametrize("mode", [PTradeMode.RESEARCH, PTradeMode.TRADING])
def test_dongguan_valuation_cutoff_is_limited_to_backtests(dongguan_api, mode):
    dongguan_api.context.mode = mode
    result = dongguan_api.get_fundamentals("600570.SS", "valuation", fields=["total_value"])
    assert result.loc["600570.SS", "total_value"] == 999.0


def test_valuation_keeps_each_stocks_actual_snapshot_date(dongguan_api, data_context):
    data_context.valuation_dict["600571.SS"] = pd.DataFrame({
        "date": [pd.Timestamp("2026-12-09")], "total_value": [1000.0], "secu_abbr": ["其他股票"],
    })
    result = dongguan_api.get_fundamentals(["600570.SS", "600571.SS"], "valuation", fields=["total_value"])
    assert result["trading_day"].to_dict() == {"600570.SS": "2026-12-10", "600571.SS": "2026-12-09"}
    assert result["secu_abbr"].to_dict() == {"600570.SS": "恒生电子", "600571.SS": "其他股票"}


@pytest.fixture
def minute_api(dongguan_api, data_context):
    dongguan_api.context.frequency = "1m"
    data_context.stock_data_dict_1m = {
        "600570.SS": pd.DataFrame({
            "close": [23.61, 23.61, 22.0], "volume": [10000] * 3,
        }, index=pd.date_range("2026-12-11 09:31", periods=3, freq="min"))
    }
    controller = dongguan_api.context._lifecycle_controller
    controller.set_phase(LifecyclePhase.INITIALIZE)
    dongguan_api.set_slippage(0.0)
    controller.set_phase(LifecyclePhase.HANDLE_DATA)
    return dongguan_api


@pytest.mark.parametrize("method", ["order", "order_target", "order_value", "order_target_value"])
def test_non_marketable_limit_is_reported_without_a_fill(minute_api, method):
    cash = minute_api.context.portfolio.cash
    amount = 2243.0 if method.endswith("value") else 100
    order_id = getattr(minute_api, method)("600570.SS", amount, limit_price=22.43)
    assert isinstance(order_id, str)
    orders = minute_api.get_order(order_id)
    assert len(orders) == 1
    assert orders[0].status == "2" and orders[0].filled == 0
    assert orders[0].amount == 100 and orders[0].limit == 22.43
    assert minute_api.get_open_orders("600570.SS") == orders
    assert minute_api.get_orders("600570.SS") == orders
    assert minute_api.context.portfolio.cash == cash
    assert "600570.SS" not in minute_api.context.portfolio.positions
    assert minute_api.context.blotter.filled_orders == []
    assert minute_api.flush_trade_callbacks() == []


@pytest.mark.parametrize("use_object", [False, True])
def test_pending_order_survives_a_minute_then_cancel_removes_it(minute_api, use_object):
    order_id = minute_api.order("600570.SS", 100, limit_price=22.43)
    order = minute_api.get_order(order_id)[0]
    minute_api.context.current_dt = pd.Timestamp("2026-12-11 09:32")
    minute_api._process_open_orders()
    assert minute_api.get_open_orders() == [order]
    assert order.status == "2" and order.filled == 0
    assert minute_api.cancel_order(order if use_object else order_id) is None
    assert order.status == "6"
    assert minute_api.get_open_orders() == []
    assert minute_api.get_orders() == [order]
    minute_api.context.current_dt = pd.Timestamp("2026-12-11 09:33")
    minute_api._process_open_orders()
    assert order.status == "6" and order.filled == 0
    assert minute_api.context.blotter.filled_orders == []


def test_pending_order_can_fill_on_a_later_bar_without_changing_id(minute_api):
    order_id = minute_api.order("600570.SS", 100, limit_price=22.43)
    order = minute_api.get_order(order_id)[0]
    cash = minute_api.context.portfolio.cash
    minute_api.context.current_dt = pd.Timestamp("2026-12-11 09:33")
    minute_api._process_open_orders()
    assert minute_api.get_order(order_id) == [order]
    assert order.status == "8" and order.filled == 100
    assert order.created == pd.Timestamp("2026-12-11 09:31")
    assert order.limit == 22.43
    assert minute_api.get_open_orders() == []
    assert minute_api.context.blotter.filled_orders == [order]
    assert minute_api.context.portfolio.positions["600570.SS"].amount == 100
    assert cash - minute_api.context.portfolio.cash == pytest.approx(2200.0 + order._trading_fee)
    assert minute_api.flush_trade_callbacks()[0]["order_id"] == order_id
    minute_api._process_open_orders()
    assert len(minute_api.context.blotter.filled_orders) == 1
    assert minute_api.flush_trade_callbacks() == []


@pytest.mark.parametrize("sell", [False, True])
def test_resting_trade_queries_and_export_use_fill_details(minute_api, data_context, monkeypatch, tmp_path, sell):
    context = minute_api.context
    if sell:
        context.portfolio.add_position("600570.SS", 100, 20.0, pd.Timestamp("2026-12-10"))
        context.portfolio.positions["600570.SS"].enable_amount = 100
    amount, limit, fill_price = (-100, 24.0, 25.0) if sell else (100, 22.43, 22.0)
    cash = context.portfolio.cash
    order_id = minute_api.order("600570.SS", amount, limit_price=limit)
    order = minute_api.get_order(order_id)[0]
    assert order.status == "2"
    context.current_dt = pd.Timestamp("2026-12-11 09:33")
    data_context.stock_data_dict_1m["600570.SS"].loc[context.current_dt, "close"] = fill_price
    minute_api._process_open_orders()
    assert order.status == "8"
    assert order.limit == limit and order.created == pd.Timestamp("2026-12-11 09:31")
    assert set(order.model_dump()) == {"id", "dt", "symbol", "amount", "limit", "filled", "entrust_no", "priceGear", "status"}
    callback = minute_api.flush_trade_callbacks()[0]
    order_callback = minute_api.flush_order_callbacks()[0]
    assert order_callback["order_time"] == "2026-12-11 09:31:00"
    assert order_callback["price"] == limit
    trade = minute_api.get_trades()[order_id][0]
    assert trade[4:8] == [100.0, fill_price, 100.0 * fill_price, callback["business_time"]]
    assert callback["business_price"] == fill_price
    assert callback["business_time"] == "2026-12-11 09:33:00"
    context._lifecycle_controller.set_phase(LifecyclePhase.AFTER_TRADING_END)
    monkeypatch.setattr(minute_api, "get_research_path", lambda: str(tmp_path))
    exported = pd.read_csv(minute_api.get_trades_file(), dtype={"order_id": str})
    assert exported["order_id"].tolist() == [order_id]
    row = exported.iloc[0]
    assert row["price"] == fill_price
    assert row["trade_time"] == callback["business_time"]
    assert row["total_money"] == callback["business_balance"] == 100.0 * fill_price
    change = context.portfolio.cash - cash if sell else cash - context.portfolio.cash
    expected = row["total_money"] - row["trading_fee"] if sell else row["total_money"] + row["trading_fee"]
    assert change == pytest.approx(expected)


@pytest.mark.parametrize("profile", ["community", "guosheng", "dongguan", "shanxi"])
@pytest.mark.parametrize("has_execution", [False, True])
def test_trade_queries_filter_execution_day_and_support_legacy_orders(minute_api, profile, has_execution):
    minute_api.broker_profile = profile
    executed_dt = pd.Timestamp("2026-12-11 09:33")
    legacy_dt = pd.Timestamp("2026-12-11 09:31")
    order = Order(
        id="abcdef0123456789", symbol="600570.SS", amount=100, filled=100,
        dt=pd.Timestamp("2026-12-10 09:31") if has_execution else legacy_dt,
        limit=22.43, status="8",
    )
    if has_execution:
        order._execution_price = 22.0
        order._execution_dt = executed_dt
    minute_api.context.blotter.filled_orders.append(order)
    trade = minute_api.get_trades()[order.id][0]
    assert trade[5] == (22.0 if has_execution else 22.43)
    expected_dt = executed_dt if has_execution else legacy_dt
    assert trade[7] == (expected_dt if profile == "community" else str(expected_dt))
    minute_api.context.current_dt = pd.Timestamp("2026-12-12 09:33")
    assert minute_api.get_trades() == {}


def test_pending_sell_waits_for_its_limit_and_keeps_t_plus_one_rules(minute_api, data_context):
    context = minute_api.context
    context.portfolio.add_position("600570.SS", 100, 20.0, pd.Timestamp("2026-12-10"))
    position = context.portfolio.positions["600570.SS"]
    position.enable_amount = 0
    assert minute_api.order("600570.SS", -100, limit_price=24.0) is None
    assert context.blotter.all_orders == []
    position.enable_amount = 100
    order_id = minute_api.order("600570.SS", -100, limit_price=24.0)
    order = minute_api.get_order(order_id)[0]
    assert order.status == "2" and order.filled == 0
    cash = context.portfolio.cash
    context.current_dt = pd.Timestamp("2026-12-11 09:33")
    data_context.stock_data_dict_1m["600570.SS"].loc[context.current_dt, "close"] = 25.0
    minute_api._process_open_orders()
    assert order.status == "8" and order.filled == -100
    assert order.limit == 24.0 and order.amount == -100
    assert "600570.SS" not in context.portfolio.positions
    assert context.portfolio.cash - cash == pytest.approx(2500.0 - order._trading_fee)


def test_pending_sell_truncates_sellable_quantity_to_lots(minute_api):
    context = minute_api.context
    context.portfolio.add_position("600570.SS", 300, 20.0, pd.Timestamp("2026-12-10"))
    context.portfolio.positions["600570.SS"].enable_amount = 150
    order_id = minute_api.order("600570.SS", -200, limit_price=24.0)
    order = minute_api.get_order(order_id)[0]
    assert order.status == "2" and order.amount == -100
    assert order.filled == 0


def test_pending_order_does_not_fill_on_a_zero_volume_bar(minute_api, data_context):
    order_id = minute_api.order("600570.SS", 100, limit_price=22.43)
    order = minute_api.get_order(order_id)[0]
    minute_api.context.current_dt = pd.Timestamp("2026-12-11 09:33")
    data_context.stock_data_dict_1m["600570.SS"].loc[minute_api.context.current_dt, "volume"] = 0
    minute_api._process_open_orders()
    assert order.status == "2" and order.filled == 0
    assert minute_api.get_open_orders() == [order]
    assert minute_api.context.blotter.filled_orders == []
    assert minute_api.flush_trade_callbacks() == []


def test_pending_fill_reuses_volume_cap_without_leaving_residual_order(minute_api, data_context):
    order_id = minute_api.order("600570.SS", 1000, limit_price=22.43)
    order = minute_api.get_order(order_id)[0]
    assert order.status == "2" and order.amount == 1000
    minute_api.context.current_dt = pd.Timestamp("2026-12-11 09:33")
    data_context.stock_data_dict_1m["600570.SS"].loc[minute_api.context.current_dt, "volume"] = 800
    minute_api._process_open_orders()
    assert order.status == "8" and order.amount == order.filled == 200
    assert minute_api.get_open_orders() == []
    assert minute_api.context.portfolio.positions["600570.SS"].amount == 200


def test_pending_fill_cannot_spend_cash_that_is_no_longer_available(minute_api):
    order_id = minute_api.order("600570.SS", 100, limit_price=22.43)
    order = minute_api.get_order(order_id)[0]
    minute_api.context.portfolio._cash = 100.0
    minute_api.context.current_dt = pd.Timestamp("2026-12-11 09:33")
    minute_api._process_open_orders()
    assert order.status == "9" and order.filled == 0
    assert minute_api.context.portfolio.cash == 100.0
    assert minute_api.get_open_orders() == []
    assert minute_api.context.blotter.filled_orders == []
    assert minute_api.flush_trade_callbacks() == []


@pytest.mark.parametrize("profile", ["community", "guosheng", "shanxi", "auto"])
def test_resting_limits_do_not_change_other_brokers(minute_api, profile):
    minute_api.broker_profile = profile
    order_id = minute_api.order("600570.SS", 100, limit_price=22.43)
    order = minute_api.get_order(order_id)[0]
    assert order.status == "8" and order.filled == 100
    assert minute_api.get_open_orders() == []
