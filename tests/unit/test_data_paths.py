from simtradelab.backtest.config import BacktestConfig
from simtradelab.service.data_server import DataServer
from simtradelab.utils.config import config
from simtradelab.utils.paths import get_data_path


def test_default_data_paths_share_environment_override(monkeypatch, tmp_path):
    monkeypatch.setenv("SIMTRADELAB_DATA_PATH", str(tmp_path))
    assert config.data_path == str(get_data_path()) == str(tmp_path)
    backtest = BacktestConfig(strategy_name="test", start_date="2024-01-01", end_date="2024-01-03")
    assert backtest.data_path == config.data_path


def test_data_server_default_path_expands_environment_override(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SIMTRADELAB_DATA_PATH", "~/market-data")
    monkeypatch.setattr(DataServer, "_instance", None)
    monkeypatch.setattr(DataServer, "_initialized", False)
    monkeypatch.setattr(DataServer, "_load_data", lambda self, required_data, frequency: None)

    server = DataServer()

    assert server.data_path == str(tmp_path / "market-data")
