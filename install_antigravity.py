"""Register the installed local build with Antigravity CLI. Never grant tool permissions."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def registration(config):
    if not config.exists():
        return None
    data = json.loads(config.read_text(encoding="utf-8-sig"))
    rows = data.get("mcpServers", {})
    if not isinstance(rows, dict):
        raise ValueError("Invalid mcpServers configuration")
    return rows.get("guidemouse")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agy", help="Path to agy.exe if it is not on PATH")
    parser.add_argument("--lite", action="store_true", help="Register 15 tools instead of 38")
    parser.add_argument("--check", action="store_true", help="Test local build and preview changes only")
    args = parser.parse_args()
    agy = shutil.which(args.agy or "agy")
    if not agy:
        parser.error("Antigravity CLI not found. Specify --agy with its full path.")
    if not (ROOT / "runtime/GuideMouse.Host.exe").is_file():
        parser.error("Build with build.ps1 first or use the portable package.")
    flags = ["--lite"] if args.lite else []
    python = sys.executable
    subprocess.run([python, "-X", "utf8", str(ROOT / "check_mcp.py"), *flags], check=True)
    base = Path.home() / ".gemini" / "config"
    config = base / "mcp_config.json"
    target = base / "skills" / "guidemouse" / "SKILL.md"
    source = ROOT / "skills" / "guidemouse" / "SKILL.md"
    content = source.read_bytes()
    cmd = ["-X", "utf8", str(ROOT / "server.py"), *flags]

    def matches(row):
        return (
            isinstance(row, dict)
            and row.get("command") == python
            and row.get("args") == cmd
            and not row.get("disabled", False)
        )

    old = registration(config)
    if old is not None and not matches(old):
        parser.error("Existing guidemouse entry differs or is disabled. Left it unchanged.")
    if target.exists() and target.read_bytes() != content:
        parser.error("Existing guidemouse skill differs. Left it unchanged.")
    print("MCP:", "already configured" if old is not None else "add", ROOT / "server.py")
    print("Skill:", "already present" if target.exists() else "install", target)
    if args.check:
        return
    if old is None:
        # Do not overwrite another registration if CLI configuration discovery changes.
        listing = subprocess.check_output([agy, "mcp", "list"], timeout=20)
        if any(line.split()[:1] == [b"guidemouse"] for line in listing.splitlines()):
            parser.error("CLI already lists guidemouse. Verify its configuration before installing.")
        subprocess.run([agy, "mcp", "add", "--", "guidemouse", python, *cmd], check=True, timeout=20)
        if not matches(registration(config)):
            parser.error("Cannot verify registration. Check agy mcp list before retrying.")
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as out:
            out.write(content)
    print("Ready. Reconnect Antigravity and try a virtual demonstration.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc)) from exc
