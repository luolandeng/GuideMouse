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
        target = config.parent / "skills/guidemouse/SKILL.md"
        original = target.read_bytes()
        upgrade = [*cmd, "--ask-only", "--upgrade"]
        subprocess.run([*upgrade, "--check"], check=True, env=env, timeout=60)
        assert config.read_bytes() == installed and not list(config.parent.glob("guidemouse-*"))
        target.write_bytes(b"user edits")
        assert subprocess.run(upgrade, capture_output=True, env=env, timeout=60).returncode != 0
        assert target.read_bytes() == b"user edits" and config.read_bytes() == installed
        target.write_bytes(original)
        disabled = json.loads(installed)
        disabled["mcpServers"]["guidemouse"]["disabled"] = True
        config.write_text(json.dumps(disabled), encoding="utf8")
        assert subprocess.run(upgrade, capture_output=True, env=env, timeout=60).returncode != 0
        assert json.loads(config.read_bytes()) == disabled
        config.write_bytes(installed)
        subprocess.run(upgrade, check=True, env=env, timeout=60)
        updated = json.loads(config.read_bytes())["mcpServers"]
        assert updated["gm-preserve-test"] == other
        assert updated["guidemouse"]["args"][-1] == "--ask-only"
        (backup,) = config.parent.glob("guidemouse-*")
        assert json.loads((backup / "entry.json").read_bytes()) == rows["guidemouse"]
        assert (backup / "SKILL.md").read_bytes() == original
        print("PASS Antigravity: preview, install, repeat, conflict, disabled, edits, upgrade, backup")


if __name__ == "__main__":
    main()
