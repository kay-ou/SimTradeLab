from types import SimpleNamespace

import pandas as pd

from simtradelab.ptrade.api import PtradeAPI


def api():
    obj = object.__new__(PtradeAPI)
    obj.context = SimpleNamespace(current_dt=pd.Timestamp("2022-06-20"))
    obj._sorted_index_dates = None
    obj.data_context = SimpleNamespace(
        index_constituents={
            "20220531": {"399101.SZ": ["OLD"], "000852.SS": ["OLD"]},
            "20220613": {"399101.SZ": ["KNOWN"], "000852.SS": ["KNOWN"]},
            "20220630": {"399101.SZ": ["FUTURE"], "000852.SS": ["FUTURE"]},
        }
    )
    return obj


def test_explicit_historical_date_never_reads_later_snapshot():
    obj = api()
    assert obj.get_index_stocks("399101.SZ", date="20220620") == ["KNOWN"]
    assert obj.get_index_stocks("000852.SS", date="2022-06-20") == ["KNOWN"]


def test_explicit_date_before_first_snapshot_returns_empty():
    assert api().get_index_stocks("399101.SZ", date="20220530") == []


def test_default_query_keeps_legacy_csi_proxy_for_reference_reproduction():
    assert api().get_index_stocks("000852.SS") == ["FUTURE"]
