"""Integration test with a disposable Windows profile and an installed agy CLI."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agy", default="agy")
    path = shutil.which(parser.parse_args().agy)
    if not path:
        parser.error("Antigravity CLI not found")
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="GuideMouse 安装 ") as folder:
        home = Path(folder)
        env = dict(
            os.environ,
            USERPROFILE=folder,
            HOME=folder,
            APPDATA=str(home / "AppData/Roaming"),
            LOCALAPPDATA=str(home / "AppData/Local"),
        )
        config = home / ".gemini/config/mcp_config.json"
        config.parent.mkdir(parents=True)
        other = {"command": sys.executable, "args": ["--version"], "disabled": False}
        config.write_text(json.dumps({"mcpServers": {"gm-preserve-test": other}}), encoding="utf-8")
        listing = subprocess.check_output([path, "mcp", "list"], env=env, timeout=15)
        if b"gm-preserve-test" not in listing or b"guidemouse" in listing:
            raise RuntimeError("Could not confirm isolated profile. No installation attempted.")
        cmd = [sys.executable, "-X", "utf8", str(root / "install_antigravity.py"), "--agy", path]
        before = config.read_bytes()
        subprocess.run([*cmd, "--check", "--lite"], check=True, env=env, timeout=60)
        assert config.read_bytes() == before
        subprocess.run([*cmd, "--lite"], check=True, env=env, timeout=60)
        installed = config.read_bytes()
        rows = json.loads(installed)["mcpServers"]
        assert rows["gm-preserve-test"] == other
        assert rows["guidemouse"]["args"][-1] == "--lite"
        assert (config.parent / "skills/guidemouse/SKILL.md").read_bytes() == (
            root / "skills/guidemouse/SKILL.md"
        ).read_bytes()
        subprocess.run([*cmd, "--lite"], check=True, env=env, timeout=60)
        assert config.read_bytes() == installed
        result = subprocess.run(cmd, capture_output=True, env=env, timeout=60)
        assert result.returncode != 0 and b"entry differs" in result.stderr
        assert config.read_bytes() == installed
        print("PASS Antigravity: preview, registration, Skill, repeat, conflict protection")


if __name__ == "__main__":
    main()
