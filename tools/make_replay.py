"""Compile three locally recorded videos and their metadata to a self-contained file."""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
REPLAY = BASE / "replay"


def encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def compile_page(directory: Path, output: Path, covers: Path | None = None):
    clips = json.loads((REPLAY / "lessons.json").read_text(encoding="utf-8"))
    for clip in clips:
        mp4 = directory / clip["file"]
        if not mp4.is_file():
            raise FileNotFoundError(mp4)
        png = covers / clip["cover"] if covers else None
        if png and png.exists():
            poster = png.read_bytes()
        else:
            poster = subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-ss",
                    str(clip["posterAt"]),
                    "-i",
                    str(mp4),
                    "-frames:v",
                    "1",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "png",
                    "pipe:1",
                ],
                capture_output=True,
                check=True,
                timeout=30,
            ).stdout
        if not poster.startswith(b"\x89PNG\r\n"):
            raise ValueError("Invalid poster " + clip["cover"])
        times = [step[0] for step in clip["steps"]]
        if not times or times[0] != 0 or sorted(set(times)) != times or times[-1] >= clip["duration"]:
            raise ValueError("Check chapter starts for " + clip["title"])
        clip["mp4"] = encode(mp4.read_bytes())
        clip["png"] = encode(poster)
    parts = {
        "SCRIPT": (REPLAY / "player.js").read_text(encoding="utf-8"),
        "STYLE": (REPLAY / "player.css").read_text(encoding="utf-8"),
        "ICON": encode((BASE / "ui" / "GuideMouse.ico").read_bytes()),
        "MEDIA": json.dumps(clips, separators=(",", ":"), ensure_ascii=False).replace("<", r"\u003c"),
    }
    source = (REPLAY / "index.html").read_text(encoding="utf-8")
    if sorted(re.findall(r"@@([A-Z]+)@@", source)) != sorted(parts):
        raise ValueError("Unexpected page template")
    content = re.sub(r"@@([A-Z]+)@@", lambda m: parts[m[1]], source)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8", newline="\n")
    print(output, output.stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", type=Path, default=REPLAY / "media")
    parser.add_argument("--covers", type=Path)
    parser.add_argument("--output", type=Path, default=BASE / "dist" / "教学回放.html")
    args = parser.parse_args()
    compile_page(args.media, args.output, args.covers)
