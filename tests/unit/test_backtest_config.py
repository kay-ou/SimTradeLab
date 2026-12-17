import pytest
from pydantic import ValidationError

from simtradelab.backtest.config import BacktestConfig


@pytest.mark.parametrize("frequency", ["5m", "1h", "", "daily"])
def test_unsupported_frequency_is_rejected(frequency):
    with pytest.raises(ValidationError, match="frequency"):
        BacktestConfig(strategy_name="test", start_date="2024-01-01", end_date="2024-02-01", frequency=frequency)


def test_us_minute_backtest_is_explicitly_rejected():
    with pytest.raises(ValidationError, match="US minute backtests"):
        BacktestConfig(strategy_name="test", start_date="2024-01-01", end_date="2024-02-01", market="us", frequency="1m")


@pytest.mark.parametrize("market,frequency", [("CN", "1d"), ("CN", "1m"), ("us", "1d")])
def test_supported_market_frequency_combinations(market, frequency):
    config = BacktestConfig(strategy_name="test", start_date="2024-01-01", end_date="2024-02-01", market=market, frequency=frequency)
    assert config.market == market.upper()


def test_unknown_market_is_rejected_at_configuration_boundary():
    with pytest.raises(ValidationError, match="market"):
        BacktestConfig(strategy_name="test", start_date="2024-01-01", end_date="2024-02-01", market="EU")
