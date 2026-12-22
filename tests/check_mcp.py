"""Development compatibility entry for the same check included in the release."""

import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "check_mcp.py"), run_name="__main__")
