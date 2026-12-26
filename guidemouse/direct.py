"""Resolve a named control against a fresh local scan. No coordinates or model calls."""

import re
import time
from pathlib import Path

from .outline import controls

# Only a simple location question qualifies. A task, a request to verify a
# change, or an explanation always follows the normal model path.
_NAME = r"[\u3400-\u9fffA-Za-z][\u3400-\u9fffA-Za-z0-9 +_-]{0,31}"


def location_question(text):
    match = re.fullmatch(
        rf'(?:请问[，, ]*)?(?:“({_NAME})”|「({_NAME})」|"({_NAME})"|({_NAME}?))'
        r"\s*(?:按钮|选项卡)?在(?:哪里|哪儿|哪)[？?]?",
        text.strip(),
    )
    if not match:
        return None
    name = next(s for s in match.groups() if s).strip()
    return name if 1 <= len(name) <= 32 else None


def lookup(view, name):
    if not re.fullmatch(_NAME, name):
        return None
    matches = [
        item
        for item in controls(view)
        if item["name"].casefold() == name.casefold() and item["source"] == "uia"
    ]
    if len(matches) != 1 or not matches[0]["enabled"]:
        return None
    return matches[0]


def scan(request, name):
    view = request("ui_probe", value="outline", cue="auto", shape="names", capture=False)["interface"]
    return view, lookup(view, name)


def named_point(request, foreground, application, label, text, wait_seconds=0):
    """Use a virtual dock only. Do not switch windows or return another app's controls."""
    app = application.lower().removesuffix(".exe")
    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            owner = foreground(embedded=True)
        except (ValueError, OSError, RuntimeError):
            owner = None
        if owner and Path(owner["app"]).stem.lower() == app:
            break
        if time.monotonic() >= deadline:
            return {"state": "switch_required", "shown": False}
        time.sleep(0.08)
    status = request("status")
    if not status.get("active") or status.get("paused") or status.get("pointer") != "virtual":
        return {"state": "inactive_or_paused", "shown": False}
    if foreground(embedded=True) != owner:
        return {"state": "window_changed", "shown": False}
    view, item = scan(request, label)
    if foreground(embedded=True) != owner or view.get("application", "").lower() != app:
        return {"state": "unverified", "shown": False}
    if item is None:
        from .outline import compact

        return {"state": "no_exact_match", "shown": False, "outline": compact(view)}
    result = request("ui_show", target=item["reference"], text=text or f"“{label}”在这里。")["interface"]
    if result.get("shown"):
        result.update(name=item["name"], role=item["role"], location=item.get("location", ""))
    return result
