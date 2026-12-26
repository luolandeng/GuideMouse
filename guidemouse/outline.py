"""Compact, transient UI summaries. Only the host knows the window, handles and geometry."""

import json
import re

# Existing UIA guards reject text/value/password/document data before it reaches this module.
# The preflight is automatic after an explicit hotkey; omit links, field labels and account controls.
_ROLES = frozenset("button split_button tab checkbox radio menu_item combo_box".split())
_PRIVATE = re.compile(
    r"账户|账号|帐户|帐号|个人资料|用户头像|登录|密钥|密码|验证码|[\x00-\x1f<>@/\\]"
    r"|(?:sign\s*in|signed\s*in|account|password|secret|authorization|profile|token=)",
    re.I,
)
_UNSAFE = re.compile(r"[\u202a-\u202e\u2066-\u2069]|\d{6}|\.[a-z0-9]{2,6}$", re.I)
REF = re.compile(r"[a-f0-9]{12}-[1-9]\d?\Z")


def visual_hint(item):
    """Only stable geometry or a short OCR caption, never action authority."""
    return (
        item.get("enabled") is None
        and item.get("state") == "unknown"
        and (
            (
                item.get("source") == "pixels"
                and item.get("role") == "icon"
                and bool(item.get("visual"))
                and item.get("name") == item.get("shape_hint")
            )
            or (
                item.get("source") == "ocr"
                and item.get("role") == "label"
                and isinstance(item.get("name"), str)
                and bool(re.fullmatch(r"[\u3400-\u9fffA-Za-z ]{2,12}", item["name"]))
            )
        )
    )


def controls(view):
    if view.get("state") != "overview":
        return []
    seen = set()
    result = []
    for row in view.get("controls", []):
        name = row.get("name")
        key = row.get("reference", "")
        if (
            not isinstance(name, str)
            or not 1 <= len(name) <= 42
            or not name.isprintable()
            or _PRIVATE.search(name)
            or _UNSAFE.search(name)
            or not (
                visual_hint(row)
                or (
                    row.get("role") in _ROLES
                    and row.get("source") == "uia"
                    and isinstance(row.get("enabled"), bool)
                )
            )
            or not isinstance(key, str)
            or not REF.fullmatch(key)
            or key in seen
        ):
            continue
        result.append(row)
        seen.add(key)
        if len(result) == 80:
            break
    return result


def tokens(c):
    if visual_hint(c):
        return [c["name"], c["role"], "unconfirmed", c.get("location", ""), "", ""]
    state = c.get("state") or "-"
    if not c["enabled"]:
        state = "disabled"
    return [
        c["name"],
        c["role"],
        state,
        c.get("location", ""),
        c.get("shape_hint") or "",
        c.get("shortcut") or "",
    ]


def bounded_rows(rows, reference=True):
    result = []
    size = 0
    for i, item in enumerate(rows, 1):
        line = [item["reference"] if reference else i, *tokens(item)]
        width = len(json.dumps(line, ensure_ascii=False, separators=(",", ":")).encode("utf8")) + 1
        if size + width > 7460:
            break
        size += width
        result.append(line)
    return result


def compact(view):
    choices = controls(view)
    data = bounded_rows(choices)
    return dict(
        state="outline",
        application=view.get("application", ""),
        fields=["reference", "name", "role", "state", "location", "shape", "shortcut"],
        controls=data,
        partial=bool(view.get("partial") or len(choices) > len(data)),
    )


def model_input(question, view):
    choices = controls(view)
    data = bounded_rows(choices, False)
    content = dict(
        question=question,
        app=view.get("application", ""),
        fields=["id", "name", "role", "state", "location", "shape", "shortcut"],
        controls=data,
        partial=bool(view.get("partial") or len(choices) > len(data)),
    )
    return choices[: len(data)], json.dumps(content, ensure_ascii=False, separators=(",", ":"))
