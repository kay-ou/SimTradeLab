"""Keep the real-platform probe read-only and compatible with older Ptrade Python."""

import ast
import json
import runpy
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from simtradelab.ptrade.strategy_engine import _BLOCKED_MODULES
from simtradelab.ptrade.strategy_validator import StrategyValidator
from simtradelab.utils.py35_compat_checker import check_python35_compatibility


def test_probe_obeys_dongguan_syntax_and_import_restrictions():
    path = Path(__file__).resolve().parents[2] / "script/ptrade_contract_probe.py"
    source = path.read_text()
    validator = StrategyValidator(source, broker_profile="dongguan")
    assert validator.validate(), validator.get_errors()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            assert all(alias.name.split('.')[0] not in _BLOCKED_MODULES for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert (node.module or '').split('.')[0] not in _BLOCKED_MODULES


@pytest.mark.parametrize("source", ["import os", "import os.path", "from os.path import join", "import sys"])
def test_dongguan_checker_rejects_blocked_imports(source):
    valid, errors = check_python35_compatibility(source)
    assert not valid and errors


def test_py35_checker_distinguishes_format_strings_from_fstrings():
    assert check_python35_compatibility('fmt = "%f"')[0]
    assert not check_python35_compatibility('value = f"{1}"')[0]

def test_probe_records_failures_and_query_data_without_submitting_orders(tmp_path):
    path = Path(__file__).resolve().parents[2] / "script/ptrade_contract_probe.py"
    ast.parse(path.read_text(), feature_version=(3, 5))
    calls, messages = [], []

    def record(name):
        def query(*args, **kwargs):
            calls.append(name)
            if name == "get_fundamentals":
                raise ValueError("unsupported financial query")
            return {"date": datetime(2024, 1, 2), "value": 10.0}
        return query

    names = {"get_price", "get_history", "get_fundamentals", "get_open_orders", "get_orders"}
    injected = {name: record(name) for name in names}
    injected.update(g=SimpleNamespace(), log=SimpleNamespace(info=messages.append), get_research_path=lambda: str(tmp_path))
    probe = runpy.run_path(str(path), init_globals=injected)
    context = SimpleNamespace(current_dt=datetime(2024, 1, 3))
    probe["initialize"](context)
    probe["handle_data"](context, None)
    probe["handle_data"](context, None)
    assert len(calls) == 9 and set(calls) == names
    files = list(tmp_path.glob("ptrade_contract_probe_*.json"))
    assert len(files) == 1
    report = json.loads(files[0].read_text())
    assert report["queries"]["price_string"]["observation"]["result"]["value"] == 10.0
    assert report["queries"]["financial_today"]["observation"] == {
        "error": "ValueError", "message": "unsupported financial query"
    }
    observations = [json.loads(message.split("=", 1)[1]) for message in messages if message.startswith("PTRADE_CONTRACT_PROBE_RESULT=")]
    assert {item["label"] for item in observations} == set(report["queries"])
    assert len(observations) == 9
    assert messages[-1] == "PTRADE_CONTRACT_PROBE_FILE=" + str(files[0])
