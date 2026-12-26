"""One local environment. No machine policy, PATH or tool permission changes."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import venv
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / "Scripts/python.exe"
STAMP = ENV / ".guidemouse-dependencies"
CHECK = ROOT / "check_mcp.py"
LOCK = ROOT / "windows-py312.json"


def run(*args, **kw):
    subprocess.run(args, cwd=ROOT, check=True, **kw)


def download(folder, url, digest):
    if not re.fullmatch(r"https://files\.pythonhosted\.org/packages/[a-f0-9/]+/[a-zA-Z0-9._+-]+\.whl", url):
        raise ValueError("Unexpected dependency URL")
    name = url.rsplit("/", 1)[1]
    with urlopen(url, timeout=10) as response:
        data = response.read(32 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"依赖校验失败，已停止安装。{name}")
    (folder / name).write_bytes(data)


def fast_install(pip, install):
    # Do not bypass a custom package index, offline setup or pip configuration.
    if sys.version_info[:2] != (3, 12) or sysconfig.get_platform() != "win-amd64":
        return False
    if any(name.startswith("PIP_") for name in os.environ):
        return False
    config = subprocess.run([*pip, "config", "list"], capture_output=True, cwd=ROOT)
    if config.returncode or config.stdout.strip():
        return False
    files = json.loads(LOCK.read_bytes())
    with tempfile.TemporaryDirectory(prefix="gm-wheels-") as temp:
        folder = Path(temp)
        with ThreadPoolExecutor(max_workers=6) as pool:
            jobs = [pool.submit(download, folder, url, digest) for url, digest in files.items()]
            try:
                for i, done in enumerate(as_completed(jobs), 1):
                    done.result()
                    if i % 5 == 0 or i == len(files):
                        print(f"已校验 {i}/{len(files)} 个依赖", flush=True)
            except OSError:
                for job in jobs:
                    job.cancel()
                # A content mismatch must never turn into an unpinned retry.
                for job in jobs:
                    if not job.cancelled() and isinstance(job.exception(), ValueError):
                        raise job.exception() from None
                print("并行下载未完成，正在用 pip 重试。", flush=True)
                return False
        run(*install, "--no-index", "--find-links", folder)
    return True


def prepare():
    if not (ROOT / "runtime/GuideMouse.Host.exe").is_file():
        if not (ROOT / "build.ps1").is_file():
            raise ValueError("运行包不完整。请完整解压 Windows ZIP 后再试。")
        print("正在从源码编译 Windows 主机…", flush=True)
        run("powershell.exe", "-NoProfile", "-ExecutionPolicy", "RemoteSigned", "-File", ROOT / "build.ps1")
    if not PYTHON.is_file():
        if ENV.exists() and any(ENV.iterdir()):
            raise ValueError("现有 .venv 不完整。请解压到新目录，不要覆盖旧环境。")
        venv.EnvBuilder(with_pip=False).create(ENV)
    deps = ROOT / "requirements.txt"
    key = hashlib.sha256(
        deps.read_bytes() + LOCK.read_bytes() + str(sys.version_info[:2]).encode()
    ).hexdigest()
    if STAMP.is_file() and STAMP.read_text("ascii") == key:
        probe = (
            "import sys,importlib.metadata as m;"
            "assert sys.prefix!=sys.base_prefix;"
            "assert all(m.version(n)==v for n,v in (s.split('==') for s in "
            "open('requirements.txt',encoding='utf8').read().splitlines() if s))"
        )
        if subprocess.run([PYTHON, "-I", "-c", probe], cwd=ROOT, stderr=subprocess.DEVNULL).returncode == 0:
            print("已核对依赖版本，跳过下载。", flush=True)
            return
    print("首次安装 Python 依赖，可观察下载进度…", flush=True)
    # Target the isolated venv directly. Older bootstrap interpreters need ensurepip.
    pip = [sys.executable, "-I", "-m", "pip"]
    probe = subprocess.run([*pip, "--python", PYTHON, "--version"], capture_output=True, cwd=ROOT)
    if probe.returncode == 0:
        pip += ["--python", PYTHON]
    else:
        run(PYTHON, "-I", "-m", "ensurepip")
        pip = [PYTHON, "-I", "-m", "pip"]
    install = [
        *pip,
        "install",
        "--disable-pip-version-check",
        "--only-binary=:all:",
        "--no-input",
        "--retries",
        "2",
        "-r",
        deps,
    ]
    if not fast_install(pip, install):
        run(*install)
    STAMP.write_text(key, encoding="ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--client", type=str.lower, choices=["antigravity", "json", "toml"], default="antigravity"
    )
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--upgrade", action="store_true")
    parser.add_argument("--agy", default="agy")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--lite", action="store_true")
    modes.add_argument("--full", action="store_true")
    args = parser.parse_args()
    if sys.platform != "win32" or sys.maxsize < 2**32 or sys.version_info[:2] not in ((3, 11), (3, 12)):
        parser.error(
            "请安装 64 位 Python 3.12 或 3.11，再运行此文件。https://www.python.org/downloads/windows/"
        )
    ag = args.client == "antigravity"
    if args.upgrade and not ag:
        parser.error("--upgrade 仅用于 Antigravity。")
    if ag and not shutil.which(args.agy):
        parser.error('找不到反重力 CLI。用 --agy "完整路径\\agy.exe" 或用 --client json 生成通用配置。')
    print("1/2  准备 GuideMouse 独立环境", flush=True)
    prepare()
    print("2/2  验证 MCP 连接和工具", flush=True)
    profile = ["--lite"] if args.lite else [] if args.full else ["--ask-only"]
    cmd = [PYTHON, "-X", "utf8"]
    if ag:
        flags = (["--check"] if args.check else []) + (["--upgrade"] if args.upgrade else [])
        run(*cmd, ROOT / "install_antigravity.py", "--agy", args.agy, *profile, *flags)
    else:
        run(*cmd, CHECK, *profile)
        if not args.check:
            opt = "--" + args.client
            data = subprocess.check_output([*cmd, CHECK, *profile, opt], cwd=ROOT, encoding="utf-8")
            if args.client == "json":
                json.loads(data)
            config = ENV / ("guidemouse." + args.client)
            config.write_text(data, encoding="utf8")
            print(f"请合并配置并重新连接客户端。配置文件在 {config}\n{data}")
    if args.check:
        print("检查通过，未更改客户端配置。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"安装没有完成。请检查上方错误并重试。{exc}") from exc
