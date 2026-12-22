"""Local QA entry only. This build refuses real input, screenshots and desktop windows."""

import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from guidemouse import bridge

bridge.renderer._arg = "--offline"
bridge.renderer.path = root / "runtime/Preview.Host.exe"
if "--frames" in sys.argv:
    bridge.renderer._fixture = Path(sys.argv[sys.argv.index("--frames") + 1]).resolve()

from server import mcp

mcp.run(transport="stdio")
