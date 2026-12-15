"""Behavioral contracts taken from four original PTrade documents, not implementation snapshots."""

import ast
import csv
import inspect
from collections import OrderedDict
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from simtradelab.ptrade.api import PtradeAPI
from simtradelab.ptrade.lifecycle_config import API_ALLOWED_PHASES_LOOKUP
from simtradelab.ptrade.lifecycle_controller import LifecyclePhase, PTradeLifecycleError
from simtradelab.ptrade.strategy_engine import StrategyExecutionEngine
from tests.ptrade_api_test_inventory import PTRADE_API_BEHAVIOR_TESTS, PTRADE_UNSUPPORTED_CALLS
from tests.ptrade_version_contracts import UNIMPLEMENTED_DOCUMENTED_APIS, VERSION_DOCUMENTS
from tests.unit.test_api_behavior_gaps import query_api as query_api
from tests.unit.test_api_test_inventory import _set_phase
from tests.unit.test_trade_flow_regressions import _build_daily_engine


@pytest.fixture(params=tuple(VERSION_DOCUMENTS), ids=str)
def version(request):
    return request.param


@pytest.fixture
def doc_api(query_api, version):
    query_api.broker_profile = version
    query_api.context.broker_profile = version
    query_api.context.g.broker_profile = version
    query_api.data_context.trade_days = pd.date_range("2024-01-02", "2024-01-05")
    return query_api


@pytest.fixture
def market_api(doc_api):
    dates = pd.to_datetime(
        ["2017-04-10", "2017-04-11", "2017-04-12", "2017-04-13", "2017-04-14", "2017-04-17", "2017-04-18"]
    )
    values = np.array([41.0, 40.30, 40.08, 40.03, 40.04, 39.90, 99.0])
    doc_api.context.current_dt = dates[-1]
    doc_api.data_context.trade_days = dates
    doc_api.data_context.stock_data_dict = {
        stock: pd.DataFrame(
            {
                "open": values + offset,
                "high": values + offset + 1,
                "low": values + offset - 1,
                "close": values + offset,
                "volume": 1000.0,
                "money": 10000.0,
                "price": values + offset,
                "unlimited": 0.0,
                "is_open": 1,
            },
            index=dates,
        )
        for stock, offset in [("600570.SS", 0), ("600571.SS", 10)]
    }
    return doc_api


def test_documented_history_example(market_api):
    result = market_api.get_history(5, "1d", "open", "600570.SS", fq=None, include=False)
    assert result.index.tolist() == list(
        pd.to_datetime(["2017-04-11", "2017-04-12", "2017-04-13", "2017-04-14", "2017-04-17"])
    )
    assert list(result.columns) == ["open"]
    np.testing.assert_allclose(result["open"], [40.30, 40.08, 40.03, 40.04, 39.90])


@pytest.mark.parametrize("fields", ["open", ["open", "close"]])
@pytest.mark.parametrize("stocks", [["600570.SS"], ["600570.SS", "600571.SS"]])
def test_documented_history_containers(market_api, version, fields, stocks):
    result = market_api.get_history(2, field=fields, security_list=stocks)
    if version in {"community", "shanxi"}:
        assert isinstance(result, pd.DataFrame)
        expected_fields = [fields] if isinstance(fields, str) else fields
        assert list(result.columns) == ["code", *expected_fields]
        assert result["code"].tolist() == [stock for stock in stocks for _ in range(2)]
        np.testing.assert_allclose(result.query('code == "600570.SS"')["open"], [40.04, 39.90])
    elif isinstance(fields, str):
        assert list(result.columns) == stocks
        np.testing.assert_allclose(result[stocks[0]], [40.04, 39.90])
    else:
        assert list(result) == fields
        assert list(result["open"].columns) == stocks
        np.testing.assert_allclose(result["open"][stocks[0]], [40.04, 39.90])


def test_documented_history_dictionary(market_api, version):
    if version == "guosheng":
        with pytest.raises(ValueError, match="is_dict"):
            market_api.get_history(2, field="open", security_list="600570.SS", is_dict=True)
        return
    result = market_api.get_history(2, field=["open", "unlimited"], security_list="600570.SS", is_dict=True)
    assert isinstance(result, OrderedDict)
    values = result["600570.SS"]
    assert isinstance(values, np.ndarray)
    np.testing.assert_allclose(values["open"], [40.04, 39.90])
    if version in {"community", "shanxi"}:
        assert values["datetime"].tolist() == [20170414, 20170417]
    assert values["unlimited"].dtype == np.dtype("int64" if version == "shanxi" else "float64")


@pytest.mark.parametrize("stocks", ["600570.SS", ["600570.SS"], ["600570.SS", "600571.SS"]])
@pytest.mark.parametrize("fields", [["open"], ["open", "close"]])
def test_documented_price_containers_and_current_day_cutoff(market_api, version, stocks, fields):
    result = market_api.get_price(stocks, count=2, fields=fields)
    frame = result
    if isinstance(stocks, str):
        assert list(result.columns) == fields
        np.testing.assert_allclose(result["open"], [40.04, 39.90])
    elif version in {"community", "shanxi"}:
        assert list(result.columns) == ["code", *fields]
        assert result["code"].tolist() == [stock for stock in stocks for _ in range(2)]
        np.testing.assert_allclose(result.query('code == "600570.SS"')["open"], [40.04, 39.90])
    elif len(fields) > 1:
        assert isinstance(result, PtradeAPI.PanelLike)
        for field in fields:
            assert list(result[field].columns) == stocks
        frame = result["open"]
        np.testing.assert_allclose(frame[stocks[0]], [40.04, 39.90])
    else:
        assert list(result.columns) == stocks
        np.testing.assert_allclose(result[stocks[0]], [40.04, 39.90])
    assert frame.index.max() == pd.Timestamp("2017-04-17")
    explicit = market_api.get_price("600570.SS", end_date="2017-04-14", count=2, fields="open")
    np.testing.assert_allclose(explicit["open"], [40.03, 40.04])


def test_documented_price_dictionary(market_api, version):
    if version in {"guosheng", "dongguan"}:
        with pytest.raises(ValueError, match="is_dict"):
            market_api.get_price("600570.SS", count=2, is_dict=True)
        return
    result = market_api.get_price("600570.SS", count=2, fields=["open", "unlimited"], is_dict=True)
    values = result["600570.SS"]
    assert values.dtype.names == ("datetime", "open", "unlimited")
    assert values["datetime"].tolist() == [20170414, 20170417]
    np.testing.assert_allclose(values["open"], [40.04, 39.90])
    assert values["unlimited"].dtype == np.dtype("int64" if version == "shanxi" else "float64")


def test_documented_price_period_and_count_constraints(market_api):
    for frequency in ["1w", "weekly", "mo", "monthly", "1q", "quarter", "1y", "yearly"]:
        with pytest.raises(ValueError, match="count"):
            market_api.get_price("600570.SS", start_date="2017-04-10", end_date="2017-04-17", frequency=frequency)
    for count in [0, -1, True]:
        with pytest.raises(ValueError, match="count"):
            market_api.get_price("600570.SS", count=count)


def test_documented_metadata_and_calendar_queries(doc_api, version):
    assert doc_api.get_stock_info("600000.SS", field="stock_name") == {"600000.SS": {"stock_name": "银行A"}}
    assert doc_api.get_stock_name(["600000.SS", "MISSING"]) == {"600000.SS": "银行A", "MISSING": None}
    assert doc_api.get_stock_blocks("600000.SS") == {"HY": [["I01", "银行"]]}
    assert doc_api.get_industry_stocks("I01") == ["600000.SS", "000001.SZ"]
    doc_api.data_context.index_constituents = {"20240103": {"000300.SS": ["600000.SS", "000001.SZ"]}}
    assert doc_api.get_index_stocks("000300.XSHG", "20240105") == ["600000.SS", "000001.SZ"]
    assert doc_api.get_Ashares("20240103") == ["600000.SS", "000001.SZ"]
    doc_api.data_context.stock_status_history = {"20240103": {"ST": {"600000.SS": True}}}
    assert doc_api.get_stock_status(["600000.SS", "000001.SZ"], query_type="ST", query_date="20240105") == {
        "600000.SS": True,
        "000001.SZ": False,
    }
    source = pd.DataFrame({"bonus_ps": [0.25]}, index=pd.Index([20240104], name="date"))
    doc_api.data_context.exrights_dict["600000.SS"] = source
    pd.testing.assert_frame_equal(doc_api.get_stock_exrights("600000.SS", date=20240104), source)
    assert doc_api.get_trade_days(count=2).tolist() == ["2024-01-04", "2024-01-05"]
    assert doc_api.get_all_trades_days("20240103").tolist() == ["2024-01-02", "2024-01-03"]
    assert doc_api.get_trading_day(-1) == date(2024, 1, 4)
    if version == "shanxi":
        assert doc_api.get_trading_day_by_date("20240105", -1) == date(2024, 1, 4)
    else:
        with pytest.raises(NotImplementedError, match="get_trading_day_by_date"):
            doc_api.get_trading_day_by_date("20240105", -1)


def test_documented_market_queries(doc_api):
    assert {"XSHG", "XSHE"} <= set(doc_api.get_market_list()["finance_mic"])
    detail = doc_api.get_market_detail("XSHE")
    assert detail["prod_code"].tolist() == ["000001.SZ"]
    assert detail["prod_name"].tolist() == ["银行B"]


def test_documented_configuration_orders_and_queries(doc_api, version):
    controller = doc_api.context._lifecycle_controller
    controller.reset()
    controller.set_phase(LifecyclePhase.INITIALIZE)
    doc_api.set_universe(stocks=["600000.SS", "000001.SZ"])
    doc_api.set_benchmark(benchmark="600000.SS")
    doc_api.set_commission(commission_ratio=0.001, min_commission=1.0)
    doc_api.set_fixed_slippage(0.0)
    doc_api.set_slippage(0.0)
    doc_api.set_volume_ratio(1.0)
    doc_api.set_limit_mode("UNLIMITED")
    assert doc_api.context.benchmark == "600000.SS"
    cash = doc_api.context.portfolio.cash
    controller.set_phase(LifecyclePhase.HANDLE_DATA)
    ids = [
        doc_api.order("600000.SS", 100),
        doc_api.order_target("600000.SS", 200),
        doc_api.order_value("000001.SZ", 1000.0),
        doc_api.order_target_value("000001.SZ", 2000.0),
    ]
    assert all(isinstance(order_id, str) for order_id in ids)
    assert doc_api.get_position("600000.XSHG").amount == 200
    positions = doc_api.get_positions(["600000.XSHG", "000001.SZ"])
    assert {s: p.amount for s, p in positions.items()} == {"600000.XSHG": 200, "000001.SZ": 200}
    assert doc_api.context.portfolio.cash == pytest.approx(cash - 4004.0)
    assert doc_api.get_order(ids[0])[0].id == ids[0]
    assert {order.id for order in doc_api.get_orders()} == set(ids)
    trades = doc_api.get_trades()
    assert set(trades) == set(ids)
    for entries in trades.values():
        row = entries[0]
        assert row[2] in {"600000.XSHG", "000001.XSHE"}
        assert row[3:7] == ["买", 100.0, 10.0, 1000.0]
        assert isinstance(row[0], int if version == "community" else str)
        assert isinstance(row[1], int if version in {"community", "guosheng"} else str)
        assert isinstance(row[7], datetime if version == "community" else str)
    assert doc_api.get_open_orders() == []
    assert doc_api.cancel_order("MISSING") is None
    assert doc_api.get_open_orders() == []
    assert doc_api.is_trade() is False


def test_documented_seed_positions_and_csv(doc_api, tmp_path):
    controller = doc_api.context._lifecycle_controller
    controller.reset()
    controller.set_phase(LifecyclePhase.INITIALIZE)
    path = tmp_path / "positions.csv"
    path.write_text("sid,amount,enable_amount,cost_basis\n600000.SS,200,100,10.5\n", encoding="utf-8")
    positions = doc_api.convert_position_from_csv(path=str(path))
    assert positions == [{"sid": "600000.SS", "amount": 200, "enable_amount": 100, "cost_basis": 10.5}]
    doc_api.set_yesterday_position(positions)
    controller.set_phase(LifecyclePhase.HANDLE_DATA)
    position = doc_api.get_position("600000.SS")
    assert (position.amount, position.enable_amount, position.cost_basis) == (200, 100, 10.5)


def test_documented_directory_returns(doc_api, version, tmp_path, monkeypatch):
    monkeypatch.setenv("SIMTRADELAB_STRATEGIES_PATH", str(tmp_path / "strategies"))
    result = doc_api.create_dir(user_path="output")
    assert result is (True if version == "shanxi" else None)
    assert Path(doc_api.get_research_path()) == tmp_path / "research"
    assert (tmp_path / "research/output").is_dir()


def test_documented_current_day_trade_export(doc_api, tmp_path, monkeypatch):
    monkeypatch.setenv("SIMTRADELAB_STRATEGIES_PATH", str(tmp_path / "strategies"))
    cash_before = doc_api.context.portfolio.cash
    order_id = doc_api.order("600000.SS", 100, limit_price=10.0)
    assert order_id is not None
    charged_fee = cash_before - doc_api.context.portfolio.cash - 1000.0
    doc_api.context._lifecycle_controller.set_phase(LifecyclePhase.AFTER_TRADING_END)
    path = doc_api.get_trades_file(save_path="output")
    with Path(path).open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 1
    assert rows[0]["order_id"] == order_id
    assert float(rows[0]["volume"]) == 100.0
    assert float(rows[0]["total_money"]) == 1000.0
    assert float(rows[0]["trading_fee"]) == pytest.approx(charged_fee)


def test_documented_indicator_call_forms(doc_api):
    pytest.importorskip("talib")
    close = np.arange(1.0, 41.0)
    dif, dea, histogram = doc_api.get_MACD(close=close, short=3, long=5, m=2)
    np.testing.assert_allclose(dif[5:], 1.0)
    np.testing.assert_allclose(dea[5:], 1.0)
    np.testing.assert_allclose(histogram[5:], 0.0, atol=1e-12)
    k, d, j = doc_api.get_KDJ(high=close + 2, low=close - 1, close=close, n=3, m1=2, m2=2)
    for values in (k, d, j):
        np.testing.assert_allclose(values[4:], 60.0)
    np.testing.assert_allclose(doc_api.get_RSI(close=close, n=6)[6:], 100.0)
    np.testing.assert_allclose(doc_api.get_CCI(close=close, n=3)[2:], 100.0)


def test_documented_frequency_business_type_and_bar_count(doc_api, version):
    if version in {"guosheng", "dongguan"}:
        for api_name in ("get_frequency", "get_business_type", "get_current_kline_count"):
            with pytest.raises(NotImplementedError, match=api_name):
                getattr(doc_api, api_name)()
        return
    assert doc_api.get_frequency() == "daily"
    doc_api.context.frequency = "1m"
    assert doc_api.get_frequency() == "minute"
    assert doc_api.get_business_type() == "stock"
    doc_api.context.g.business_type = "future"
    assert doc_api.get_business_type() == "future"
    doc_api.context.current_dt = pd.Timestamp("2024-01-05 13:01")
    assert doc_api.get_current_kline_count() == 121


def test_documented_status_filter(doc_api, version):
    if version in {"guosheng", "dongguan"}:
        with pytest.raises(NotImplementedError, match="filter_stock_by_status"):
            doc_api.filter_stock_by_status(["600000.SS"])
        return
    _set_phase(doc_api, LifecyclePhase.BEFORE_TRADING_START)
    doc_api.data_context.stock_status_history = {"20240103": {"ST": {"600000.SS": True}}}
    assert doc_api.filter_stock_by_status(["600000.SS", "000001.SZ"], filter_type=["ST"], query_date="20240105") == [
        "000001.SZ"
    ]
    _set_phase(doc_api, LifecyclePhase.HANDLE_DATA)
    with pytest.raises(PTradeLifecycleError, match="filter_stock_by_status"):
        doc_api.filter_stock_by_status(["600000.SS"])


def test_documented_fundamental_query(doc_api, version):
    doc_api.data_context.fundamentals_dict["600000.SS"] = pd.DataFrame(
        {
            "publ_date": pd.to_datetime(["2024-01-03", "2024-01-06"]),
            "end_date": pd.to_datetime(["2023-09-30", "2023-12-31"]),
            "roe": [0.1, 0.9],
        }
    )
    result = doc_api.get_fundamentals(security="600000.SS", table="profit_ability", fields="roe", date="20240105")
    assert isinstance(result, pd.DataFrame)
    assert result.loc["600000.SS", "roe"] == 0.1


def test_documented_daily_scheduler(version, simple_log):
    dates = pd.to_datetime(["2024-01-02", "2024-01-03"])
    _context, api, _collector, engine, _ = _build_daily_engine(simple_log, dates, ["600000.SS"])
    api.broker_profile = version
    calls = []
    engine.register_initialize(
        lambda ctx: api.run_daily(ctx, lambda c: calls.append(c.current_dt.date()), time="09:31")
    )
    engine.register_handle_data(lambda ctx, data: None)
    assert isinstance(engine, StrategyExecutionEngine)
    assert engine.run_backtest(dates)
    assert calls == [date(2024, 1, 2), date(2024, 1, 3)]


def test_documented_strategy_parameters(doc_api):
    assert doc_api.set_parameters(holiday_not_do_before="1", tick_data_no_l2="1") is None
    assert doc_api.context.params == {"holiday_not_do_before": "1", "tick_data_no_l2": "1"}


def test_documented_price_limit_states(doc_api, version):
    stocks = ["600000.SS", "000001.SZ", "600002.SS", "MISSING"]
    if version == "guosheng":
        assert doc_api.check_limit(stocks) == {}
        return
    for stock, price in [("600000.SS", 11.0), ("600002.SS", 9.0)]:
        doc_api.data_context.stock_data_dict[stock].loc[
            pd.Timestamp("2024-01-03"), ["open", "high", "low", "close"]
        ] = price
    assert doc_api.check_limit(stocks, query_date="20240103") == {
        "600000.SS": 1,
        "000001.SZ": 0,
        "600002.SS": -1,
        "MISSING": 0,
    }


def test_documented_api_inventory_is_independent_of_implementation(version):
    document = VERSION_DOCUMENTS[version]
    assert len(document["sha256"]) == 64
    assert document["version"].startswith("PBOXQT")
    missing = {name for name in document["apis"] if name != "log" and not hasattr(PtradeAPI, name)}
    assert missing == UNIMPLEMENTED_DOCUMENTED_APIS[version], (version, missing)
    for name, contract in document["apis"].items():
        assert contract["line"] > 0
        call = ast.parse(contract["signature"], mode="eval").body
        assert isinstance(call, ast.Call) and call.func.id == name
        assert isinstance(contract["mode"], str)


_ABSENT_BEHAVIOR_APIS = [
    (version, api)
    for version, doc in VERSION_DOCUMENTS.items()
    for api in sorted(set(PTRADE_API_BEHAVIOR_TESTS) - set(doc["apis"]))
]


@pytest.mark.parametrize(("doc_version", "api_name"), _ABSENT_BEHAVIOR_APIS)
def test_api_absent_from_version_document_is_not_silently_enabled(ptrade_api, doc_version, api_name):
    ptrade_api.broker_profile = doc_version
    _set_phase(ptrade_api, LifecyclePhase.HANDLE_DATA)
    kwargs = {
        p.name: "600000.SS"
        for p in inspect.signature(getattr(ptrade_api, api_name)).parameters.values()
        if p.default is inspect.Parameter.empty and p.kind == inspect.Parameter.POSITIONAL_OR_KEYWORD
    }
    with pytest.raises(NotImplementedError, match=api_name):
        getattr(ptrade_api, api_name)(**kwargs)


def _documented_kwargs(signature):
    call = ast.parse(signature, mode="eval").body
    assert isinstance(call, ast.Call)
    values = {
        "security": "600000.SS",
        "contract": "IF88",
        "transaction_code": "IF",
        "amount": 100,
        "etf_code": "510300.SS",
        "sids": "600000.SS",
        "order_param": {},
        "value": 1000.0,
        "code": "10000001.XSHO",
        "start_date": "20240102",
        "end_date": "20240105",
    }
    kwargs = {arg.id: values.get(arg.id, "600000.SS") for arg in call.args if isinstance(arg, ast.Name)}
    kwargs.update({kw.arg: ast.literal_eval(kw.value) for kw in call.keywords if kw.arg is not None})
    return kwargs


_DOCUMENTED_UNSUPPORTED = [
    (version, api, signature)
    for version, doc in VERSION_DOCUMENTS.items()
    for api in sorted(set(doc["apis"]) & set(PTRADE_UNSUPPORTED_CALLS))
    for signature in dict.fromkeys(
        [doc["apis"][api]["signature"], *[v["signature"] for v in doc["apis"][api].get("variants", [])]]
    )
]


@pytest.mark.parametrize(("doc_version", "api_name", "signature"), _DOCUMENTED_UNSUPPORTED)
def test_documented_unsupported_call_forms_raise_explicit_error(ptrade_api, doc_version, api_name, signature):
    ptrade_api.broker_profile = doc_version
    phase = LifecyclePhase(sorted(API_ALLOWED_PHASES_LOOKUP[api_name])[0])
    _set_phase(ptrade_api, phase)
    expected = "get_individual_transaction" if api_name == "get_individual_transcation" else api_name
    with pytest.raises(NotImplementedError, match=expected):
        getattr(ptrade_api, api_name)(**_documented_kwargs(signature))
