"""Protect source-derived API denominators and distinguish refusal from compatibility evidence."""

import xml.etree.ElementTree as ET

from script.check_ptrade_api_coverage import build_report, signature_errors

from simtradelab.ptrade.api import PtradeAPI
from tests.ptrade_version_contracts import VERSION_DOCUMENTS


def test_original_version_api_keywords_bind_to_local_entrypoints():
    errors = []
    for version, document in VERSION_DOCUMENTS.items():
        for api, contract in document["apis"].items():
            if api != "log" and hasattr(PtradeAPI, api):
                errors.extend((version, api, error) for error in signature_errors(api, contract))
    assert errors == []


def test_refusal_and_placeholder_tests_do_not_count_as_documented_behavior(tmp_path):
    suite = ET.Element("testsuite")
    for name in [
        "test_documented_unsupported_call_forms_raise_explicit_error",
        "test_option_queries_keep_local_placeholders",
    ]:
        ET.SubElement(suite, "testcase", name=name + "[shanxi]", classname="tests.unit.test_ptrade_documented_versions")
    junit = tmp_path / "results.xml"
    ET.ElementTree(suite).write(junit)
    report = build_report(junit)
    assert {version: data["documented_backtest_apis"] for version, data in report["versions"].items()} == {
        "community": 61,
        "guosheng": 56,
        "dongguan": 57,
        "shanxi": 64,
    }
    for version in report["versions"].values():
        assert version["backtest_counts"]["documented_scenarios_passed"] == 0
    assert report["versions"]["shanxi"]["apis"]["get_all_positions"]["status"] == "missing_entrypoint"
    assert report["versions"]["shanxi"]["apis"]["get_reits_list"]["status"] == "data_or_model_gap"
    assert report["versions"]["shanxi"]["apis"]["set_parameters"]["status"] == "data_or_model_gap"


def test_failed_or_skipped_contract_scenario_does_not_count_as_api_coverage(tmp_path):
    suite = ET.Element("testsuite")
    for tag in ["failure", "skipped"]:
        case = ET.SubElement(
            suite,
            "testcase",
            name="test_documented_market_queries[guosheng-" + tag + "]",
            classname="tests.unit.test_ptrade_documented_versions",
        )
        ET.SubElement(case, tag)
    junit = tmp_path / "results.xml"
    ET.ElementTree(suite).write(junit)
    report = build_report(junit)
    assert report["versions"]["guosheng"]["apis"]["get_market_list"]["status"] == "no_complete_version_test_evidence"
