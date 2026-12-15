import pandas as pd
import pytest

from simtradelab.utils.pandas_compat import to_datetime_mixed


def test_mixed_date_strings_keep_dates_and_missing_values():
    source = pd.Series(["20240103", "2024-01-04", "2024/01/05", None], name="dates")
    expected = pd.Series([pd.Timestamp("2024-01-03"), pd.Timestamp("2024-01-04"), pd.Timestamp("2024-01-05"), pd.NaT], name="dates")
    pd.testing.assert_series_equal(to_datetime_mixed(source), expected)


def test_invalid_date_can_be_coerced_without_losing_valid_dates():
    source = pd.Series(["invalid", "20240103", None])
    expected = pd.Series([pd.NaT, pd.Timestamp("2024-01-03"), pd.NaT])
    pd.testing.assert_series_equal(to_datetime_mixed(source, errors="coerce"), expected)


def test_invalid_date_raises_by_default():
    with pytest.raises(ValueError):
        to_datetime_mixed(pd.Series(["invalid"]))
