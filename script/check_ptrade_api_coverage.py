"""Report PTrade API coverage by original document version and passed contract scenarios."""

import argparse
import ast
import inspect
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.ptrade_api_test_inventory import PTRADE_UNSUPPORTED_CALLS  # noqa: E402
from tests.ptrade_version_contracts import (  # noqa: E402
    DATA_OR_MODEL_GAPS,
    KNOWN_CONTRACT_LIMITS,
    VERSION_BEHAVIOR_CASES,
    VERSION_DOCUMENTS,
)

from simtradelab.ptrade.api import PtradeAPI  # noqa: E402

DOCUMENTED_KEYWORD_ALIASES = {
    "set_universe": {"stocks": "security_list"},
    "set_benchmark": {"benchmark": "sids"},
    "get_CCI": {"close": "high"},
    "buy_open": {"security": "contract"},
    "buy_close": {"security": "contract"},
    "sell_open": {"security": "contract"},
    "sell_close": {"security": "contract"},
}


def signature_errors(api_name, contract):
    """Check that documented keyword calls bind; this does not certify positional/default semantics."""
    signatures = [contract["signature"], *[v["signature"] for v in contract.get("variants", [])]]
    errors = []
    for signature in signatures:
        call = ast.parse(signature, mode="eval").body
        names = [arg.id for arg in call.args if isinstance(arg, ast.Name)]
        names.extend(kw.arg for kw in call.keywords if kw.arg is not None)
        aliases = DOCUMENTED_KEYWORD_ALIASES.get(api_name, {})
        kwargs = {aliases.get(name, name): object() for name in names}
        try:
            inspect.signature(getattr(PtradeAPI, api_name)).bind(None, **kwargs)
        except TypeError as exc:
            errors.append(f"{signature}: {exc}")
    return errors


def collect_results(junit):
    results = defaultdict(lambda: defaultdict(list))
    for case in ET.parse(junit).iter("testcase"):
        if not case.get("classname", "").endswith("test_ptrade_documented_versions"):
            continue
        name = case.get("name", "")
        version = re.search(r"\[(community|guosheng|dongguan|shanxi)(?:-|\])", name)
        if version is None:
            continue
        function = name.split("[", 1)[0]
        passed = all(case.find(tag) is None for tag in ("failure", "error", "skipped"))
        results[version.group(1)][function].append(passed)
    return results


def build_report(junit):
    results = collect_results(junit)
    report = {
        "metric": "API with passed original-document scenarios / documented backtest APIs; not complete compatibility",
        "versions": {},
    }
    for version, document in VERSION_DOCUMENTS.items():
        records = {}
        for api, contract in document["apis"].items():
            if api == "log":
                continue
            required = [name for name, apis in VERSION_BEHAVIOR_CASES.items() if api in apis]
            passed = [name for name in required if results[version].get(name) and all(results[version][name])]
            errors = signature_errors(api, contract) if hasattr(PtradeAPI, api) else []
            if not hasattr(PtradeAPI, api):
                status = "missing_entrypoint"
            elif api in PTRADE_UNSUPPORTED_CALLS:
                status = "local_unsupported"
            elif api in DATA_OR_MODEL_GAPS:
                status = "data_or_model_gap"
            elif errors:
                status = "signature_gap"
            elif required and len(passed) == len(required):
                status = "documented_scenarios_passed"
            else:
                status = "no_complete_version_test_evidence"
            records[api] = {
                "backtest": "回测" in contract["mode"],
                "signature": contract["signature"],
                "source_line": contract["line"],
                "status": status,
                "passed_scenarios": passed,
                "signature_errors": errors,
                "limitations": DATA_OR_MODEL_GAPS.get(api) or KNOWN_CONTRACT_LIMITS.get(api, ""),
            }
        backtest = [record for record in records.values() if record["backtest"]]
        counts = {
            status: sum(record["status"] == status for record in backtest)
            for status in {
                "missing_entrypoint",
                "local_unsupported",
                "data_or_model_gap",
                "signature_gap",
                "documented_scenarios_passed",
                "no_complete_version_test_evidence",
            }
        }
        report["versions"][version] = {
            "document_version": document["version"],
            "source_id": document["source_id"],
            "source_sha256": document["sha256"],
            "documented_apis": len(records),
            "documented_backtest_apis": len(backtest),
            "backtest_counts": counts,
            "apis": records,
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", type=Path, required=True)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    report = build_report(args.junit)
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, version in report["versions"].items():
        print(name, version["backtest_counts"], "denominator:", version["documented_backtest_apis"])


if __name__ == "__main__":
    main()
