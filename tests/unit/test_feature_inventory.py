"""Keep the LAB feature inventory synchronized with configuration and tests."""

import ast
import re
import subprocess
import sys
from pathlib import Path

from simtradelab.backtest.batch import BatchConfig
from simtradelab.backtest.config import BacktestConfig
from simtradelab.ptrade.config_manager import CacheConfig, PerformanceConfig, TradingConfig

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "docs/FEATURES.md"


def test_feature_inventory_ids_and_links_are_valid():
    text = INVENTORY.read_text(encoding="utf-8")
    rows = re.findall(r"^\| (LAB-\d+) \| (.+) \|$", text, re.MULTILINE)
    ids = [feature for feature, _ in rows]
    assert ids and len(ids) == len(set(ids)), "Feature IDs must be unique"
    for feature, row in rows:
        assert len(row.split(" | ")) == 5, feature
        assert "::test_" in row or "手动：" in row or "待补充" in row, feature
    for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", text):
        if target.startswith("https://"):
            continue
        assert (INVENTORY.parent / target.split("#", 1)[0]).exists(), target
    assert "docs/FEATURES.md" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/FEATURES.md" in (ROOT / "README.zh-CN.md").read_text(encoding="utf-8")
    assert "docs/FEATURES.md" in (ROOT / "README.de.md").read_text(encoding="utf-8")


def test_feature_inventory_covers_configuration_and_cli():
    text = INVENTORY.read_text(encoding="utf-8")
    ids = set(re.findall(r"^\| (LAB-\d+) \|", text, re.MULTILINE))
    mappings = re.findall(r"^\| `(?:(\w+)\.)?([a-z_]\w*)` \| (LAB-\d+) \|$", text, re.MULTILINE)
    fields = [(schema or "BacktestConfig", field) for schema, field, _feature in mappings]
    assert len(fields) == len(set(fields)), "Duplicate configuration field mappings"
    models = (BacktestConfig, BatchConfig, TradingConfig, CacheConfig, PerformanceConfig)
    actual = {(model.__name__, field) for model in models for field in model.model_fields}
    assert set(fields) == actual
    assert {feature for _schema, _field, feature in mappings} <= ids
    schemas = set()
    for path in {ROOT / "src" / (model.__module__.replace(".", "/") + ".py") for model in models}:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        schemas.update(node.name for node in tree.body if isinstance(node, ast.ClassDef)
                       and any(isinstance(base, ast.Name) and base.id == "BaseModel" for base in node.bases))
    assert schemas == {model.__name__ for model in models}, "New configuration schema needs an inventory mapping"
    tree = ast.parse((ROOT / "src/simtradelab/cli.py").read_text(encoding="utf-8"))
    options = {
        argument.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument"
        for argument in node.args
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str) and argument.value.startswith("--")
    }
    cli_row = next(line for line in text.splitlines() if line.startswith("| LAB-13 |"))
    assert options | {"--help"} == set(re.findall(r"`(--[^`]+)`", cli_row)), "Missing or stale CLI option"


def test_feature_inventory_covers_all_source_modules():
    text = INVENTORY.read_text(encoding="utf-8")
    ids = set(re.findall(r"^\| (LAB-\d+) \|", text, re.MULTILINE))
    mappings = re.findall(r"^\| `((?:src/simtradelab|script)/[^`]+\.py)` \| (LAB-\d+) \|$", text, re.MULTILINE)
    documented = [path for path, _feature in mappings]
    assert len(documented) == len(set(documented)), "Duplicate source module ownership"
    actual = {str(path.relative_to(ROOT).as_posix()) for directory in (ROOT / "src/simtradelab", ROOT / "script")
              for path in directory.rglob("*.py")}
    assert set(documented) == actual, "Source module inventory differs: " + str(sorted(set(documented) ^ actual))
    assert {feature for _path, feature in mappings} <= ids


def test_feature_inventory_covers_public_package_exports():
    text = INVENTORY.read_text(encoding="utf-8")
    ids = set(re.findall(r"^\| (LAB-\d+) \|", text, re.MULTILINE))
    mappings = re.findall(r"^\| `(simtradelab[\w.]*::\w+)` \| (LAB-\d+) \|$", text, re.MULTILINE)
    documented = [name for name, _feature in mappings]
    assert len(documented) == len(set(documented)), "Duplicate public export ownership"
    actual = set()
    for path in (ROOT / "src/simtradelab").rglob("__init__.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module = ".".join(path.parent.relative_to(ROOT / "src").parts)
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets):
                actual.update(f"{module}::{name}" for name in ast.literal_eval(node.value))
    assert set(documented) == actual, "Public export inventory differs: " + str(sorted(set(documented) ^ actual))
    assert {feature for _name, feature in mappings} <= ids


def test_feature_inventory_regression_entries_are_collectible():
    text = INVENTORY.read_text(encoding="utf-8")
    references = set(re.findall(r"`(tests/[^`]+::test_[^`]+)`", text))
    assert references
    paths = sorted({reference.split("::", 1)[0] for reference in references})
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *paths],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    collected = {line.split("[", 1)[0].strip() for line in result.stdout.splitlines() if "::" in line}
    assert references <= collected, "Missing regression entries: " + str(sorted(references - collected))
