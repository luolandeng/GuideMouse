"""Run focused Windows checks without a renderer, model session or desktop application."""

import os
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ("installer", "quick_step", "point_questions", "visual_review", "course", "cad_draft", "shaft_progress")


def main():
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    pinned = (ROOT / "requirements.txt").read_text("utf-8").splitlines()
    if sorted(metadata["dependencies"]) != sorted(pinned):
        raise ValueError("Keep project dependencies in sync with requirements.txt")
    version = (ROOT / "guidemouse/__init__.py").read_text("utf-8")
    if f'__version__ = "{metadata["version"]}"' not in version:
        raise ValueError("Project metadata and GuideMouse version differ")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
    subprocess.run([sys.executable, "-m", "ruff", "check", "."], cwd=ROOT, env=env, check=True)
    for name in TESTS:
        print(f"Running {name}", flush=True)
        subprocess.run(
            [sys.executable, "-B", "-X", "utf8", f"tests/{name}.py"], cwd=ROOT, env=env, check=True
        )
    print(f"Passed {len(TESTS)} offline suites")


if __name__ == "__main__":
    main()
