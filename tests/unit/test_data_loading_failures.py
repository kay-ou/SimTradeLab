import logging

import pandas as pd
import pytest

from simtradelab.ptrade import object as object_module


def test_chunk_reports_bad_data_and_keeps_successful_stocks(monkeypatch, caplog):
    good = pd.DataFrame({"close": [10.0]})

    def load(data_dir, key):
        if key == "BAD":
            raise ValueError("invalid parquet schema")
        return good

    monkeypatch.setattr(object_module, "_get_load_map", lambda: {"stock": load})
    with caplog.at_level(logging.WARNING):
        result = object_module._load_data_chunk("/market-data", "stock", ["BAD", "GOOD"])

    assert result == {"GOOD": good}
    assert "BAD" in caplog.text
    assert "/market-data" in caplog.text
    assert "invalid parquet schema" in caplog.text


def test_chunk_does_not_hide_programming_errors(monkeypatch):
    def load(data_dir, key):
        raise AttributeError("broken loader")

    monkeypatch.setattr(object_module, "_get_load_map", lambda: {"stock": load})
    with pytest.raises(AttributeError, match="broken loader"):
        object_module._load_data_chunk("/market-data", "stock", ["BAD"])


def test_serial_preload_reports_missing_stock(monkeypatch, caplog):
    def load(data_dir, key):
        raise KeyError(key)

    monkeypatch.setattr(object_module, "_get_load_map", lambda: {"stock": load})
    with caplog.at_level(logging.WARNING):
        data = object_module.LazyDataDict("/market-data", "stock", ["MISSING"], preload=True, use_multiprocessing=False)

    assert data.get("MISSING") is None
    assert "MISSING" in caplog.text
