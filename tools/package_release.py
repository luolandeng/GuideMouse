"""Build portable and source archives with an allow-list. Do not bundle local profiles or logs."""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sources(pattern: str) -> dict[str, Path]:
    return {p.relative_to(ROOT).as_posix(): p for p in ROOT.glob(pattern) if p.is_file()}


def archive(path: Path, prefix: str, entries: dict[str, Path]):
    if not entries:
        raise ValueError("Empty package")
    path.parent.mkdir(parents=True, exist_ok=True)
    member_data = {}
    for label, item in sorted(entries.items()):
        if not item.is_file() or not item.stat().st_size:
            raise FileNotFoundError(item)
        if Path(label).is_absolute() or ".." in Path(label).parts or item.is_symlink():
            raise ValueError(label)
        member_data[prefix + "/" + label] = item.read_bytes()
    if "docs/demo.gif" not in entries:
        for name in ("README.md", "README.en.md"):
            key = prefix + "/" + name
            if key in member_data:
                member_data[key] = b"".join(
                    line
                    for line in member_data[key].splitlines(keepends=True)
                    if not any(item in line for item in (b"](docs/demo.gif)", b"](docs/wps.gif)"))
                )
    checks = {key: hashlib.sha256(value).hexdigest() for key, value in member_data.items()}
    tmp = path.with_suffix(".building")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in member_data.items():
            entry = zipfile.ZipInfo(name, (2026, 12, 22, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data)
    with zipfile.ZipFile(tmp) as z:
        if z.testzip() or set(z.namelist()) != set(checks):
            raise ValueError("Archive inventory error")
        for name, digest in checks.items():
            if hashlib.sha256(z.read(name)).hexdigest() != digest:
                raise ValueError("Member differs from source: " + name)
    tmp.replace(path)
    print(
        path.name,
        len(entries),
        "files",
        path.stat().st_size,
        "bytes",
        hashlib.sha256(path.read_bytes()).hexdigest(),
    )


def build(out: Path, media: Path, covers: Path, include_media: bool = False):
    common = {
        name: ROOT / name
        for name in [
            "README.md",
            "README.en.md",
            "ADAPTERS.md",
            "LICENSE",
            "THIRD_PARTY.md",
            "docs/validation.md",
            "setup.ps1",
            "setup_guide.py",
            "Install-GuideMouse.cmd",
            "接口.md",
            "server.py",
            "ask_here.py",
            "Ask-GuideMouse.cmd",
            "teach_here.py",
            "Teach-GuideMouse.cmd",
            "check_mcp.py",
            "install_antigravity.py",
            "mcp-example.json",
            "requirements.txt",
            "windows-py312.json",
        ]
    }
    common.update(sources("guidemouse/*.py"))
    skill = sources("skills/guidemouse/SKILL.md") | sources("skills/guidemouse/agents/openai.yaml")
    if len(skill) != 2:
        raise FileNotFoundError("Missing GuideMouse skill")
    common.update(skill)
    # Keep the animated preview and optional browser runtime out of the Windows ZIP.
    web = sources("web/*.js") | sources("web/*.html") | sources("web/*.py") | sources("web/*.txt")
    common.update(sources("adapters/*.py"))
    package = common | {"runtime/GuideMouse.Host.exe": ROOT / "runtime/GuideMouse.Host.exe"}
    code = (
        common
        | web
        | sources("docs/demo.gif")
        | sources("docs/wps.gif")
        | {
            name: ROOT / name
            for name in [
                "开发说明.md",
                "CONTRIBUTING.md",
                "build.ps1",
                ".clang-format",
                "pyproject.toml",
                "tests/requirements.txt",
                "ui/GuideMouse.ico",
            ]
        }
    )
    for mask in (
        "ui/*.cs",
        "ui/*.xaml",
        "tools/*.py",
        "tools/*.cs",
        "tests/*.py",
        "tests/*.mjs",
        "replay/*.html",
        "replay/*.js",
        "replay/*.css",
        "replay/*.json",
    ):
        code.update(sources(mask))
    lesson_list = json.loads((ROOT / "replay/lessons.json").read_text(encoding="utf-8"))
    for row in lesson_list if include_media else ():
        for key, folder in [("file", media), ("cover", covers)]:
            name = row[key]
            if Path(name).name != name:
                raise ValueError(name)
            code["replay/media/" + name] = folder / name
    archive(
        out / "GuideMouse-Web-v4.13.0.zip",
        "GuideMouse-Web",
        web
        | sources("ADAPTERS.md")
        | sources("LICENSE")
        | sources("THIRD_PARTY.md")
        | sources("adapters/*.py"),
    )
    archive(out / "GuideMouse-MCP-v4.13.0.zip", "GuideMouse-MCP", package)
    label = "源码含实录" if include_media else "源码"
    archive(out / f"GuideMouse-v4.13.0-{label}.zip", "GuideMouse-source", code)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", type=Path, default=ROOT / "replay/media")
    parser.add_argument("--covers", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--with-media", action="store_true")
    a = parser.parse_args()
    build(a.out, a.media, a.covers or a.media, a.with_media)
