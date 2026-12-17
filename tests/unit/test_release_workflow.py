"""Prevent release mutations from bypassing the tested Python matrix."""

import ast
import importlib.util
import re
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_release_mutations_depend_on_passing_tests():
    workflow = (ROOT / '.github/workflows/publish.yml').read_text()
    jobs = dict(re.findall(r'(?ms)^  ([\w-]+):\n(.*?)(?=^  [\w-]+:\n|\Z)', workflow.split('jobs:\n', 1)[1]))
    assert jobs['tests'].strip().endswith('uses: ./.github/workflows/test.yml')
    dependencies = {}
    for name, job in jobs.items():
        match = re.search(r'^    needs: (.+)$', job, re.MULTILINE)
        dependencies[name] = set(match[1].strip('[]').replace(' ', '').split(',')) if match else set()
    for name in ('create-tag', 'create-release', 'publish'):
        reachable, pending = set(), [name]
        while pending:
            dependency = pending.pop()
            if dependency not in reachable:
                reachable.add(dependency)
                pending.extend(dependencies[dependency])
        assert 'tests' in reachable, name


def test_reusable_test_workflow_keeps_release_checks():
    workflow = (ROOT / '.github/workflows/test.yml').read_text()
    assert re.search(r'^  workflow_call:\s*$', workflow, re.MULTILINE)
    matrix = re.search(r'^        python-version: (\[.+\])$', workflow, re.MULTILINE)
    pyproject = (ROOT / 'pyproject.toml').read_text()
    declared = set(re.findall(r'Programming Language :: Python :: (\d+\.\d+)', pyproject))
    assert set(ast.literal_eval(matrix[1])) == declared
    for command in (
        'uv run ruff check src tests --select E9,F63,F7,F82',
        'uv run python script/check_ruff_baseline.py',
        'uv run pytest tests/',
    ):
        assert command in workflow


@pytest.mark.parametrize("version, changelog, error", [
    ("2.13.10", "# Changelog\n## [2.13.10] - 2026-12-15\nCurrent fix.\n## [2.13.9]\nOld fix.\n", None),
    ("2.13.10", "## [2.13.9]\nOld fix.\n", "Missing or empty changelog"),
    ("2.13.10", "## [2.13.10]\n\n## [2.13.9]\nOld fix.\n", "Missing or empty changelog"),
    ("invalid", "", "Invalid release version"),
])
def test_release_note_validation_rejects_missing_or_empty_sections(tmp_path, monkeypatch, version, changelog, error):
    workflow = (ROOT / '.github/workflows/publish.yml').read_text()
    script = re.search(r"(?ms)^          python - <<'PY'\n(.*?)^          PY$", workflow)[1]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('RELEASE_VERSION', version)
    Path('CHANGELOG.md').write_text(changelog)
    namespace = {}
    if error:
        with pytest.raises(SystemExit, match=error):
            exec(textwrap.dedent(script), namespace)
    else:
        exec(textwrap.dedent(script), namespace)
        assert 'Current fix.' in namespace['match'][1]
        assert 'Old fix.' not in namespace['match'][1]


def test_version_update_includes_regional_chinese_readmes(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("release_script", ROOT / "script/release.py")
    release = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(release)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(release, "run_command", lambda command: None if command == "uv lock" else pytest.fail(command))
    Path("pyproject.toml").write_text('[project]\nname = "simtradelab"\nversion = "2.13.11"\n')
    readmes = ("README.md", "README.zh-CN.md", "README.de.md", "README.zh-TW.md", "README.zh-HK.md")
    for name in readmes:
        Path(name).write_text('[![Version](https://img.shields.io/badge/Version-2.13.11-orange.svg)](#)\n')
    release.update_version_in_files("2.13.12")
    assert all("Version-2.13.12-orange.svg" in Path(name).read_text() for name in readmes)
