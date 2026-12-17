import pandas as pd
import pytest

from simtradelab.backtest.runner import BacktestRunner
from simtradelab.service.data_server import DataServer


@pytest.fixture(autouse=True)
def reset_data_server():
    DataServer._instance = None
    DataServer._initialized = False
    yield
    DataServer._instance = None
    DataServer._initialized = False


def write_price(root, symbol, close):
    stocks = root / "stocks"
    stocks.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-02", "2024-01-03"]),
            "open": [close, close],
            "high": [close, close],
            "low": [close, close],
            "close": [close, close],
            "volume": [1000, 1000],
            "amount": [close * 1000, close * 1000],
        }
    ).to_parquet(stocks / f"{symbol}.parquet", index=False)


def test_runner_reloads_changed_data_path_and_discards_date_index(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    write_price(first / "cn", "000300.SS", 10.0)
    write_price(second / "cn", "000300.SS", 20.0)
    runner = BacktestRunner()
    runner._load_data({"price"}, data_path=str(first), enable_multiprocessing=False)
    runner._shared_date_index = {"000300.SS": object()}

    benchmark = runner._load_data({"price"}, data_path=str(second), enable_multiprocessing=False)

    assert benchmark["close"].iloc[0] == 20.0
    assert runner.stock_data_dict["000300.SS"]["close"].iloc[0] == 20.0
    assert runner._shared_date_index is None


@pytest.mark.parametrize("nested", [False, True])
def test_runner_switches_market_and_default_benchmark(tmp_path, nested):
    write_price(tmp_path / "cn" if nested else tmp_path, "000300.SS", 10.0)
    write_price(tmp_path / "us" if nested else tmp_path, "SPX.US", 30.0)
    runner = BacktestRunner()
    runner._load_data({"price"}, data_path=str(tmp_path), enable_multiprocessing=False)

    benchmark = runner._load_data({"price"}, data_path=str(tmp_path), market="US", enable_multiprocessing=False)

    assert benchmark["close"].iloc[0] == 30.0
    assert runner._data_server._default_benchmark == "SPX.US"


@pytest.mark.parametrize("required_data", [{"price"}, None])
def test_runner_supplements_new_data_requirements(tmp_path, required_data):
    write_price(tmp_path / "cn", "000300.SS", 10.0)
    runner = BacktestRunner()
    runner._load_data(set(), data_path=str(tmp_path), enable_multiprocessing=False)
    assert "000300.SS" not in runner.stock_data_dict
    runner._shared_date_index = {"000300.SS": object()}

    runner._load_data(required_data, data_path=str(tmp_path), enable_multiprocessing=False)

    assert "000300.SS" in runner.stock_data_dict
    assert runner.stock_data_dict["000300.SS"]["close"].iloc[0] == 10.0
    assert runner._shared_date_index is None


def test_runner_reuses_unchanged_data_and_date_index(tmp_path):
    write_price(tmp_path / "cn", "000300.SS", 10.0)
    runner = BacktestRunner()
    benchmark = runner._load_data({"price"}, data_path=str(tmp_path), enable_multiprocessing=False)
    stock_data = runner.stock_data_dict
    date_index = {"000300.SS": object()}
    runner._shared_date_index = date_index

    repeated = runner._load_data({"price"}, data_path=str(tmp_path), enable_multiprocessing=False)

    assert repeated is benchmark
    assert runner.stock_data_dict is stock_data
    assert runner._shared_date_index is date_index


def test_runner_supplements_minute_data(tmp_path):
    write_price(tmp_path / "cn", "000300.SS", 10.0)
    minutes = tmp_path / "cn" / "stocks_1m"
    minutes.mkdir()
    pd.DataFrame({"date": pd.to_datetime(["2024-01-02 09:31"]), "close": [11.0], "volume": [1000]}).to_parquet(
        minutes / "000300.SS.parquet", index=False
    )
    runner = BacktestRunner()
    runner._load_data({"price"}, data_path=str(tmp_path), enable_multiprocessing=False)
    assert not runner.stock_data_dict_1m._cache

    runner._load_data({"price"}, frequency="1m", data_path=str(tmp_path), enable_multiprocessing=False)

    assert "000300.SS" in runner.stock_data_dict_1m._cache
    assert runner.stock_data_dict_1m["000300.SS"]["close"].iloc[0] == 11.0


def test_loading_flat_data_through_symlink_preserves_files(tmp_path):
    original = tmp_path / "original"
    write_price(original, "000300.SS", 10.0)
    source = original / "stocks" / "000300.SS.parquet"
    before = source.read_bytes()
    link = tmp_path / "data"
    link.symlink_to(original, target_is_directory=True)

    server = DataServer(required_data={"price"}, data_path=str(link))

    assert source.exists()
    assert source.read_bytes() == before
    assert not (original / "cn").exists()
    assert server.get_benchmark_data()["close"].iloc[0] == 10.0


def test_runner_reloads_updated_files_and_discards_date_index(tmp_path):
    market = tmp_path / "cn"
    write_price(market, "000300.SS", 10.0)
    runner = BacktestRunner()
    runner._load_data({"price"}, data_path=str(tmp_path), enable_multiprocessing=False)
    runner._shared_date_index = {"000300.SS": object()}
    write_price(market, "000300.SS", 20.0)

    benchmark = runner._load_data({"price"}, data_path=str(tmp_path), enable_multiprocessing=False)

    assert benchmark["close"].iloc[0] == 20.0
    assert runner.stock_data_dict["000300.SS"]["close"].iloc[0] == 20.0
    assert runner._shared_date_index is None
