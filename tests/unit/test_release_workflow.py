"""Prevent release mutations from bypassing the tested Python matrix."""

import ast
import re
from pathlib import Path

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
        'uv run pytest tests/unit/',
        'uv run pytest tests/integration/',
    ):
        assert command in workflow
