"""Check the shipped stdio server. No keystrokes, mouse motion or screenshots."""

from __future__ import annotations

import argparse
import asyncio
import importlib.metadata
import json
import sys
from pathlib import Path

EXPECTED = frozenset(
    """
start status focus_app screenshot find_text sequence demonstrate move hover scroll explain
highlight click drag type hotkey wait pause resume set_mode review answer lesson_result
hide clear_annotations practice stop autocad_native_circles solidworks_native_circles
autocad_concentric autocad_shaft course locate_controls cad_draft inspect_ui explain_ui teach_ui click_and_verify
""".split()
)


def entry():
    here = Path(__file__).resolve().parent
    if here.name == "tests":
        here = here.parent
    return here / "server.py"


async def check(script, panel, lite=False, ask_only=False):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    flags = ["--ask-only"] if ask_only else ["--lite"] if lite else []
    params = StdioServerParameters(command=sys.executable, args=["-X", "utf8", str(script), *flags])
    async with stdio_client(params) as (r, w), ClientSession(r, w) as c:
        await c.initialize()
        schemas = (await c.list_tools()).tools
        tools = [t.name for t in schemas]
        expected = (
            set(
                "start screenshot run control lesson hotkey lesson_result stop course locate_controls cad_draft inspect_ui explain_ui teach_ui click_and_verify".split()
            )
            if lite
            else EXPECTED
        )
        if ask_only:
            expected = {"start", "point_here", "inspect_ui", "explain_ui", "teach_ui", "lesson_result", "stop"}
        missing = expected - set(tools)
        if missing or len(tools) != len(expected):
            raise RuntimeError(f"工具清单不匹配，缺少 {sorted(missing)}")

        async def call(name, **kw):
            if lite and name in ("status", "pause", "resume", "set_mode"):
                name, kw = "control", dict(action="mode" if name == "set_mode" else name, **kw)
            result = await asyncio.wait_for(c.call_tool(name, kw), 10)
            if result.isError:
                raise RuntimeError(result.content[0].text)
            return json.loads(result.content[0].text)

        if ask_only:
            if next(t.inputSchema for t in schemas if t.name == "start").get("properties"):
                raise RuntimeError("只读入口不应允许切换指针模式。")
            if panel:
                try:
                    s = await call("start")
                    if s.get("version") != "4.13.0" or s.get("pointer") != "virtual" or not s.get("active"):
                        raise RuntimeError("只读入口版本或状态错误。")
                finally:
                    await call("stop")
            print(f"只读跟练通过，已核对 {len(tools)} 项工具和启动参数。")
            return

        s = await call("status")
        if s.get("version") != "4.13.0" or s["active"]:
            raise RuntimeError("服务版本或初始状态不正确。")
        print(f"GuideMouse {s['version']}   ·   stdio MCP   ·   {len(tools)} 项工具")
        print(f"主屏 {s['width']} × {s['height']}   ·   Python {sys.version.split()[0]}")
        if panel:
            try:
                s = await call("start", pointer="virtual")
                if s["pointer"] != "virtual":
                    raise RuntimeError("模式不正确")
                await call("pause")
                if not (await call("status"))["paused"]:
                    raise RuntimeError("暂停失败")
                await call("set_mode", mode="fast", compact=True)
                await call("resume")
                await asyncio.sleep(0.2)
                print("控制台通过，暂停键", s["pause_key"], "停止键", s["stop_key"])
            finally:
                await call("stop")
        print("本机服务自检通过。")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("server", nargs="?", type=Path, default=entry())
    profiles = p.add_mutually_exclusive_group()
    profiles.add_argument("--lite", action="store_true", help="Use the compact 15-tool profile")
    profiles.add_argument("--ask-only", action="store_true", help="Use the read-only 7-tool profile")
    options = p.add_mutually_exclusive_group()
    options.add_argument(
        "--panel", action="store_true", help="Show the virtual dock briefly and verify its controls"
    )
    options.add_argument("--json", action="store_true", help="Print a client config with absolute paths")
    options.add_argument("--toml", action="store_true", help="Print a Codex client config")
    args = p.parse_args()
    script = args.server.resolve()
    if not script.is_file():
        p.error(f"找不到 {script}")
    launch = {"command": sys.executable, "args": ["-X", "utf8", str(script)]}
    if args.lite:
        launch["args"].append("--lite")
    if args.ask_only:
        launch["args"].append("--ask-only")
    if args.json:
        print(json.dumps({"mcpServers": {"guidemouse": launch}}, ensure_ascii=False, indent=2))
        return
    if args.toml:
        print("[mcp_servers.guidemouse]")
        for name, value in launch.items():
            print(name, "=", json.dumps(value, ensure_ascii=False))
        return
    if sys.platform != "win32" or sys.version_info < (3, 11):
        p.error("请在 Windows 10/11 的 Python 3.11 或更高版本中运行。")
    for name in ("mcp", "pywin32"):
        try:
            importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            p.error(f"缺少 {name}，请使用同一 Python 安装 requirements.txt。")
    try:
        asyncio.run(asyncio.wait_for(check(script, args.panel, args.lite, args.ask_only), timeout=35))
    except Exception as exc:
        while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
            exc = exc.exceptions[0]
        p.error(str(exc))


if __name__ == "__main__":
    main()
