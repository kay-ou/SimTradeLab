"""Indicator values from analytic price sequences, using real optional TA-Lib."""

import sys

import numpy as np
import pytest


@pytest.fixture
def indicator_api(ptrade_api):
    pytest.importorskip("talib", reason="numeric indicator tests require the indicators extra")
    return ptrade_api


@pytest.mark.parametrize(("short", "long", "signal"), [(12, 26, 9), (3, 5, 2)])
@pytest.mark.parametrize("as_list", [False, True])
def test_macd_linear_prices(indicator_api, short, long, signal, as_list):
    close = np.arange(1.0, 81.0)
    dif, dea, histogram = indicator_api.get_MACD(close.tolist() if as_list else close, short, long, signal)
    warmup = long + signal - 2
    for values in (dif, dea, histogram):
        assert isinstance(values, np.ndarray)
        assert values.shape == close.shape
        assert np.isnan(values[:warmup]).all()
    np.testing.assert_allclose(dif[warmup:], (long - short) / 2)
    np.testing.assert_allclose(dea[warmup:], (long - short) / 2)
    np.testing.assert_allclose(histogram[warmup:], 0.0, atol=1e-12)


@pytest.mark.parametrize(("n", "m1", "m2"), [(9, 3, 3), (3, 2, 2)])
@pytest.mark.parametrize("as_list", [False, True])
def test_kdj_linear_prices(indicator_api, n, m1, m2, as_list):
    close = np.arange(1.0, 41.0)
    prices = [close + 2, close - 1, close]
    if as_list:
        prices = [values.tolist() for values in prices]
    k, d, j = indicator_api.get_KDJ(*prices, n=n, m1=m1, m2=m2)
    warmup = n + m1 + m2 - 3
    for values in (k, d, j):
        assert isinstance(values, np.ndarray)
        assert values.shape == close.shape
        assert np.isnan(values[:warmup]).all()
        np.testing.assert_allclose(values[warmup:], 100 * n / (n + 2))


@pytest.mark.parametrize("n", [3, 6])
@pytest.mark.parametrize(("direction", "expected"), [(1, 100.0), (-1, 0.0)])
@pytest.mark.parametrize("as_list", [False, True])
def test_rsi_monotonic_prices(indicator_api, n, direction, expected, as_list):
    close = direction * np.arange(1.0, 21.0)
    result = indicator_api.get_RSI(close.tolist() if as_list else close, n=n)
    assert isinstance(result, np.ndarray)
    assert result.shape == close.shape
    assert np.isnan(result[:n]).all()
    np.testing.assert_allclose(result[n:], expected)


@pytest.mark.parametrize("as_list", [False, True])
def test_cci_linear_typical_prices(indicator_api, as_list):
    close = np.arange(1.0, 21.0)
    high, low = close + 1, close - 1
    if as_list:
        high, low, close = high.tolist(), low.tolist(), close.tolist()
    result = indicator_api.get_CCI(high, low, close, n=5)
    assert isinstance(result, np.ndarray)
    assert result.shape == (20,)
    assert np.isnan(result[:4]).all()
    # Each five-price window has last-minus-mean=2 and mean absolute deviation=1.2.
    np.testing.assert_allclose(result[4:], 2 / (0.015 * 1.2))


def test_cci_close_only_documented_call_forms(indicator_api):
    close = np.arange(1.0, 21.0)
    positional = indicator_api.get_CCI(close, 3)
    keyword = indicator_api.get_CCI(close.tolist(), n=3)
    explicit = indicator_api.get_CCI(close, close, close, n=3)
    np.testing.assert_allclose(positional, keyword, equal_nan=True)
    np.testing.assert_allclose(positional, explicit, equal_nan=True)
    assert np.isnan(positional[:2]).all()
    np.testing.assert_allclose(positional[2:], 100.0)


@pytest.mark.parametrize("positional_count", [0, 1, 2])
@pytest.mark.parametrize("as_list", [False, True])
def test_cci_three_prices_with_keyword_close(indicator_api, positional_count, as_list):
    close = np.arange(1.0, 21.0)
    prices = [close + 1, close - 1, close]
    if as_list:
        prices = [values.tolist() for values in prices]
    keywords = dict(zip(("high", "low", "close")[positional_count:], prices[positional_count:]))
    result = indicator_api.get_CCI(*prices[:positional_count], **keywords, n=5)
    assert np.isnan(result[:4]).all()
    np.testing.assert_allclose(result[4:], 2 / (0.015 * 1.2))


@pytest.mark.parametrize("api_name", ["get_MACD", "get_KDJ", "get_RSI", "get_CCI"])
@pytest.mark.parametrize("length", [0, 3])
def test_indicators_preserve_empty_and_warmup_only_series(indicator_api, api_name, length):
    close = np.arange(1.0, length + 1.0)
    args = (close, close, close) if api_name in {"get_KDJ", "get_CCI"} else (close,)
    result = getattr(indicator_api, api_name)(*args)
    arrays = result if isinstance(result, tuple) else (result,)
    for values in arrays:
        assert isinstance(values, np.ndarray)
        assert values.shape == (length,)
        assert np.isnan(values).all()


@pytest.mark.parametrize("api_name", ["get_MACD", "get_KDJ", "get_RSI", "get_CCI"])
def test_indicators_report_missing_optional_dependency(ptrade_api, monkeypatch, api_name):
    monkeypatch.setitem(sys.modules, "talib", None)
    close = [1.0, 2.0, 3.0]
    args = (close, close, close) if api_name in {"get_KDJ", "get_CCI"} else (close,)
    with pytest.raises(ImportError, match=api_name + ".*ta-lib"):
        getattr(ptrade_api, api_name)(*args)
