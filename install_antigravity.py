"""Register the installed local build with Antigravity CLI. Never grant tool permissions."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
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


def replace(path, expected, content):
    if path.is_symlink() or (path.read_bytes() if path.exists() else None) != expected:
        raise ValueError(f"File changed during setup. Left untouched: {path}")
    if expected is None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(content)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(content)
    try:
        if path.read_bytes() != expected:
            raise ValueError(f"Concurrent edit: {path}")
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def upgrade(config, old, target, content, python, cmd, preview):
    """Replace only a recognisable, enabled local installation after explicit opt-in."""
    args = old.get("args") if isinstance(old, dict) else None
    if (
        not isinstance(args, list)
        or len(args) not in (3, 4)
        or args[:2] != ["-X", "utf8"]
        or not isinstance(args[2], str)
        or args[3:] not in ([], ["--lite"], ["--ask-only"])
        or old.get("disabled", False)
        or set(old) - {"command", "args", "disabled"}
        or Path(old.get("command") or "").name.lower() not in ("python.exe", "python")
    ):
        raise ValueError("Custom or disabled entry. Left unchanged. Use --client json for manual review.")
    script = Path(args[2])
    folder = script.parent
    skill = folder / "skills/guidemouse/SKILL.md"
    if (
        not script.is_absolute()
        or script.name != "server.py"
        or not script.is_file()
        or not (folder / "guidemouse/bridge.py").is_file()
        or not skill.is_file()
    ):
        raise ValueError("Cannot identify previous GuideMouse installation. Left unchanged.")
    previous = target.read_bytes() if target.exists() else None
    if previous is not None and previous not in (content, skill.read_bytes()):
        raise ValueError("Existing guidemouse skill differs. Preserve your edits and merge it manually.")
    initial = config.read_bytes()
    data = json.loads(initial.decode("utf-8-sig"))
    if data["mcpServers"].get("guidemouse") != old:
        raise ValueError("Configuration changed during setup. Retry after reviewing it.")
    print("Upgrade:", script, "->", cmd[2], *cmd[3:])
    if preview:
        return
    backup = Path(tempfile.mkdtemp(prefix="guidemouse-", dir=config.parent))
    (backup / "entry.json").write_text(json.dumps(old, ensure_ascii=False, indent=2), encoding="utf8")
    if previous is not None:
        (backup / "SKILL.md").write_bytes(previous)
    print("Previous GuideMouse entry and Skill backup:", backup)
    data["mcpServers"]["guidemouse"].update(command=python, args=cmd)
    updated = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf8")
    replace(config, initial, updated)
    try:
        if previous != content:
            replace(target, previous, content)
    except Exception:
        replace(config, updated, initial)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agy", help="Path to agy.exe if it is not on PATH")
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument("--lite", action="store_true", help="Register 15 tools instead of 38")
    profiles.add_argument("--ask-only", action="store_true", help="Read-only teaching")
    parser.add_argument(
        "--upgrade", action="store_true", help="Back up and replace an existing local install"
    )
    parser.add_argument("--check", action="store_true", help="Test local build and preview changes only")
    args = parser.parse_args()
    agy = shutil.which(args.agy or "agy")
    if not agy:
        parser.error("Antigravity CLI not found. Specify --agy with its full path.")
    if not (ROOT / "runtime/GuideMouse.Host.exe").is_file():
        parser.error("Build with build.ps1 first or use the portable package.")
    flags = ["--ask-only"] if args.ask_only else ["--lite"] if args.lite else []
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
        if not args.upgrade:
            parser.error(
                "Existing guidemouse entry differs or is disabled. Left it unchanged.\n"
                "要更新旧版，请核对后运行 Install-GuideMouse.cmd --upgrade（先备份，再改为只读版）。"
            )
        upgrade(config, old, target, content, python, cmd, args.check)
        if args.check:
            return
        old = registration(config)
        if not matches(old):
            parser.error("Update could not be verified. Review the backup before continuing.")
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
    print("安装完成。请在反重力中重新连接 GuideMouse，开启新对话。请保留当前文件夹。")
    if args.ask_only:
        print("已选只读跟练。可以说「用 GuideMouse 指给我看“插入”在哪里，我自己点」。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc)) from exc
