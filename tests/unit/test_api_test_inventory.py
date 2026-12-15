"""Require executable test evidence for every PTrade entrypoint."""

import inspect
from pathlib import Path

import pytest

from simtradelab.ptrade.api import PtradeAPI
from simtradelab.ptrade.broker_profile import BROKER_STRICT_UNSUPPORTED_APIS
from simtradelab.ptrade.lifecycle_config import API_ALLOWED_PHASES_LOOKUP
from simtradelab.ptrade.lifecycle_controller import LifecyclePhase, PTradeLifecycleError
from tests.ptrade_api_test_inventory import PTRADE_API_BEHAVIOR_TESTS, PTRADE_UNSUPPORTED_CALLS
from tests.unit.test_ptrade_support_contracts import _collect_behavior_nodes, _test_node_references_api


def test_every_public_api_requires_test_evidence():
    helpers = {"prebuild_date_index", "get_stock_date_index", "flush_order_callbacks", "flush_trade_callbacks"}
    public_methods = {
        name for name, value in PtradeAPI.__dict__.items() if inspect.isfunction(value) and not name.startswith("_")
    } - helpers
    configured = set(API_ALLOWED_PHASES_LOOKUP) - {"log"}
    assert public_methods == configured
    assert set(PTRADE_API_BEHAVIOR_TESTS).isdisjoint(PTRADE_UNSUPPORTED_CALLS)
    assert set(PTRADE_API_BEHAVIOR_TESTS) | set(PTRADE_UNSUPPORTED_CALLS) == configured


def test_behavior_evidence_is_collected_and_calls_the_named_api():
    nodes = [node for tests in PTRADE_API_BEHAVIOR_TESTS.values() for node in tests]
    collected = _collect_behavior_nodes(nodes)
    for api_name, tests in PTRADE_API_BEHAVIOR_TESTS.items():
        assert tests, api_name
        for node_id in tests:
            assert any(node == node_id or node.startswith(node_id + "[") for node in collected), node_id
            assert _test_node_references_api(node_id, api_name), (api_name, node_id)


def test_documentation_workflow_runs_inventory_guard():
    root = Path(__file__).resolve().parents[2]
    workflow = (root / ".github/workflows/documentation-contracts.yml").read_text()
    for path in (
        "tests/ptrade_api_test_inventory.py",
        "tests/unit/test_api_test_inventory.py",
        "tests/unit/test_api_behavior_gaps.py",
        "tests/unit/test_api_indicators.py",
    ):
        assert workflow.count("- '" + path + "'") == 2, path
    assert (
        "uv run pytest tests/unit/test_ptrade_support_contracts.py tests/unit/test_api_test_inventory.py tests/unit/test_ptrade_documented_versions.py tests/unit/test_ptrade_version_coverage_report.py -q" in workflow
    )


def _set_phase(api, phase):
    controller = api.context._lifecycle_controller
    controller.reset()
    controller.set_phase(LifecyclePhase.INITIALIZE)
    if phase == LifecyclePhase.INITIALIZE:
        return
    if phase == LifecyclePhase.BEFORE_TRADING_START:
        controller.set_phase(phase)
        return
    controller.set_phase(LifecyclePhase.HANDLE_DATA)
    if phase != LifecyclePhase.HANDLE_DATA:
        controller.set_phase(phase)


@pytest.mark.parametrize("api_name", sorted(PTRADE_UNSUPPORTED_CALLS))
@pytest.mark.parametrize("phase", list(LifecyclePhase), ids=lambda phase: phase.value)
def test_unsupported_apis_enforce_local_contract_in_every_phase(ptrade_api, api_name, phase):
    _set_phase(ptrade_api, phase)
    method = getattr(ptrade_api, api_name)
    args = PTRADE_UNSUPPORTED_CALLS[api_name]
    inspect.signature(method).bind(*args)
    if phase.value in API_ALLOWED_PHASES_LOOKUP[api_name]:
        # The historical spelling delegates to the canonical transaction API.
        error_name = "get_individual_transaction" if api_name == "get_individual_transcation" else api_name
        with pytest.raises(NotImplementedError, match=error_name):
            method(*args)
    else:
        with pytest.raises(PTradeLifecycleError, match=api_name):
            method(*args)


_BROKER_CALLS = {
    **PTRADE_UNSUPPORTED_CALLS,
    "filter_stock_by_status": ("600000.SS",),
    "get_business_type": (),
    "get_current_kline_count": (),
    "get_frequency": (),
    "get_reits_list": (),
    "get_trading_day_by_date": ("2024-01-05",),
    "get_trend_data": (),
    "get_contract_info": ("10000001.XSHO",),
    "get_opt_contracts": ("510300.SS",),
    "get_opt_last_dates": ("510300.SS",),
    "get_opt_objects": (),
}


@pytest.mark.parametrize(
    ("broker", "api_name"),
    [(broker, api) for broker, names in sorted(BROKER_STRICT_UNSUPPORTED_APIS.items()) for api in sorted(names)],
)
def test_broker_strict_unavailability_is_enforced(ptrade_api, broker, api_name):
    _set_phase(ptrade_api, LifecyclePhase.HANDLE_DATA)
    ptrade_api.broker_profile = broker
    with pytest.raises(NotImplementedError, match=api_name):
        getattr(ptrade_api, api_name)(*_BROKER_CALLS[api_name])
