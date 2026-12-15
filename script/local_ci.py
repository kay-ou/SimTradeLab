#!/usr/bin/env python3
"""Run the release CI checks locally without Git operations or publication."""

import argparse
import ast
import os
import re
import subprocess
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*command, env=None):
    print("+ " + " ".join(map(str, command)), flush=True)
    subprocess.run(list(map(str, command)), cwd=ROOT, env=env, check=True)


def read_matrix():
    """Read the two matrices directly from the checked-in GitHub workflow."""
    workflow = (ROOT / ".github/workflows/test.yml").read_text()
    versions = ast.literal_eval(re.search(r"^        python-version: (\[.+\])$", workflow, re.M)[1])
    profiles = []
    for block in re.findall(r"(?ms)^          - name: (.*?)(?=^          - name:|^    steps:)", workflow):
        lines = block.splitlines()
        profile = {"name": lines[0].strip()}
        for line in lines[1:]:
            key, value = line.strip().split(":", 1)
            profile[key] = ast.literal_eval(value.strip())
        profiles.append(profile)
    return versions, profiles


def main():
    versions, profiles = read_matrix()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", choices=versions, help="Run only one Python job; omit for the full seven-job matrix")
    args = parser.parse_args()
    run("actionlint", ".github/workflows/test.yml", ".github/workflows/publish.yml")
    run("uv", "lock", "--check")
    # Execute the same release-note validator used by the publishing workflow.
    publish = (ROOT / ".github/workflows/publish.yml").read_text()
    validator = re.search(r"(?ms)^          python - <<'PY'\n(.*?)^          PY$", publish)[1]
    version = re.search(r'^version = "([^"]+)"$', (ROOT / "pyproject.toml").read_text(), re.M)[1]
    run("uv", "run", "--no-sync", "python", "-c", textwrap.dedent(validator), env={**os.environ, "RELEASE_VERSION": version})
    with tempfile.TemporaryDirectory(prefix="simtradelab-ci-") as directory:
        work = Path(directory)
        for python in ([args.python] if args.python else versions):
            environment = work / ("py" + python)
            env = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(environment), "UV_NO_SYNC": "1", "UV_PYTHON": python}
            env.pop("VIRTUAL_ENV", None)
            run("uv", "sync", "--locked", "--all-extras", "--python", python, env=env)
            run("uv", "run", "--no-sync", "python", "-c", "import simtradelab; print(simtradelab.__version__)", env=env)
            run("uv", "run", "--no-sync", "ruff", "check", "src", "tests", "--select", "E9,F63,F7,F82", env=env)
            run("uv", "run", "--no-sync", "python", "script/check_ruff_baseline.py", env=env)
            coverage = ["--cov=simtradelab", "--cov-report=xml:" + str(work / "coverage.xml")] if python == "3.11" else []
            run("uv", "run", "--no-sync", "pytest", "tests/", "-q", "--tb=short", *coverage,
                env={**env, "COVERAGE_FILE": str(work / ".coverage")})
            dist = work / ("dist-" + python)
            run("uv", "build", "--out-dir", dist, env=env)
            wheel = next(dist.glob("*.whl"))
            installed = work / ("installed-" + python)
            run("uv", "venv", "--python", python, installed)
            executable = installed / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            run("uv", "pip", "install", "--python", executable, wheel)
            # Run outside the repository so imports can only resolve the installed wheel.
            installed_env = dict(os.environ)
            installed_env.pop("PYTHONPATH", None)
            installed_env.pop("PYTHONHOME", None)
            subprocess.run([str(executable), "-I", "-c", "import simtradelab; print(simtradelab.__version__)"], cwd=work, env=installed_env, check=True)
            cli = installed / ("Scripts/simtradelab.exe" if os.name == "nt" else "bin/simtradelab")
            subprocess.run([str(cli), "--help"], cwd=work, env=installed_env, check=True)
            run("uv", "tool", "run", "--from", "twine", "twine", "check", "--strict", wheel, *sorted(dist.glob("*.tar.gz")))
        if not args.python:
            for profile in profiles:
                environment = work / profile["name"]
                run("uv", "venv", "--python", profile["python"], environment)
                executable = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
                run("uv", "pip", "install", "--python", executable, "-e", ".[all]", profile["pandas"],
                    profile["numpy"], profile["talib"], "pytest>=8,<9", "pytest-cov>=5,<6")
                run(executable, "-m", "pytest", "tests/", "-q", "--tb=short")
    print("Local CI passed (" + ("Python " + args.python if args.python else "full matrix") + ").", flush=True)


if __name__ == "__main__":
    main()
