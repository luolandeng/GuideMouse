"""One explicit learner question, one decision, no system mouse or replay authority."""

import re
import threading
import time

from guidemouse.outline import visual_hint

_WATCHABLE = {
    "on": "off",
    "off": "on",
    "collapsed": "expanded",
    "expanded": "collapsed",
    "not_selected": "selected",
    "selected": "not_selected",
}
_VALID_TITLE = re.compile(r"^[^<>@/\\\x00-\x1f\u202a-\u202e\u2066-\u2069]{2,32}$")


def explicit_result(question):
    """Retain a learner's one explicit quoted postcondition, never choose a target."""
    if not re.search(r"核对|确认|检查|验证|看[看下]", question):
        return None
    matches = list(
        re.finditer(
            r"(?:新出现|出现|显示|[能可]看到|看见)(?:了|的|出|有|一个|这几个字|\s){0,4}"
            r"[“「『\"]([^”」』\"\r\n]{2,32})[”」』\"]",
            question,
        )
    )
    if len(matches) != 1:
        return None
    match = matches[0]
    before = re.split(r"[，。！；,;!?]", question[: match.start()])[-1][-22:]
    if re.search(r"不|没|无须|无需|别|避免", before):
        return None
    sides = re.findall("左上|右上|上方|顶部|下方|底部|附近|左侧|右侧", before)
    scope = {
        "左上": "left",
        "右上": "right",
        "左侧": "left",
        "右侧": "right",
        "上方": "top",
        "顶部": "top",
        "下方": "bottom",
        "底部": "bottom",
        "附近": "near",
    }.get(sides[-1] if sides else "", "")
    return match.group(1), scope


class Step:
    def __init__(self, choices, request, owner, notify=None, *, question=""):
        self.choices = choices
        self.request = request
        self.owner = owner
        self.notify = notify or (lambda *_: None)
        self.begun = time.monotonic()
        self.used = threading.Event()
        self.done = threading.Event()
        self.cancelled = threading.Event()
        self.lock = threading.Lock()
        self.hold_until = 0.0
        self.result = None
        self.explicit = explicit_result(question)

    def review(self, item, data):
        state = item.get("state", "")
        goal = data.get("expect", "auto")
        scope = data.get("scope", "near")
        seconds = data.get("seconds", 18)
        label = data.get("label", "") or ""
        if self.explicit:
            label, area = self.explicit
            scope = area or scope
            if item.get("auto_goal") == "selected" and goal == "appears":
                goal = "selected"
        if not label:
            scope = "near"
        elif scope in ("top_left", "top_right"):
            scope = scope[4:]
        if (
            type(seconds) is not int
            or not 1 <= seconds <= 35
            or not isinstance(label, str)
            or scope not in ("near", "left", "right", "top", "bottom")
            or (
                label
                and (
                    not _VALID_TITLE.fullmatch(label)
                    or not label.isprintable()
                    or re.search(r"\d{6}|token=|密钥|密码|验证码", label, re.I)
                )
            )
        ):
            return None
        if goal == "auto":
            goal = item.get("auto_goal") or ("appears" if label else "")
        if goal == "appears":
            if not label:
                return None
        elif goal not in (state, _WATCHABLE.get(state)) or not goal:
            return None
        return dict(value=goal, seconds=seconds, label=label, shape=scope)

    def execute(self, data):
        from ask_here import plain_tip

        with self.lock:
            if self.used.is_set() or self.cancelled.is_set() or time.monotonic() - self.begun > 40:
                return {"state": "expired"}
            if not isinstance(data, dict) or set(data) - {
                "id",
                "text",
                "practice",
                "expect",
                "label",
                "scope",
                "seconds",
            }:
                return {"state": "rejected"}
            ident = data.get("id")
            if (
                type(ident) is not int
                or not 1 <= ident <= len(self.choices)
                or not plain_tip(data.get("text"))
            ):
                return {"state": "rejected"}
            practice = data.get("practice", False)
            if not isinstance(practice, bool):
                return {"state": "rejected"}
            item = self.choices[ident - 1]
            # An id is only an index into this locally retained, sanitized snapshot.
            tentative = visual_hint(item)
            if not (tentative or item.get("source") == "uia") or not self.owner():
                return {"state": "stale"}
            active = self.request("status")
            while active.get("active") and active.get("paused") and active.get("pointer") == "virtual":
                if self.cancelled.wait(0.08):
                    return {"state": "stopped"}
                if time.monotonic() - self.begun > 40:
                    return {"state": "expired"}
                active = self.request("status")
            if (
                not active.get("active")
                or active.get("paused")
                or active.get("pointer") != "virtual"
                or self.cancelled.is_set()
            ):
                return {"state": "stopped"}
            check = self.review(item, data) if practice and not tentative and item["enabled"] else None
            self.used.set()
        try:
            op = "ui_teach" if check else "ui_show"
            text = data["text"]
            if tentative:
                if re.search(r"点击|单击|双击|按下|点它|再点|直接点|点开|已完成|已成功", text):
                    text = (
                        f"这里看起来写着“{item['name']}”。请先悬停核对。"
                        if item["source"] == "ocr"
                        else f"图案是{item['name']}。请先悬停，看看软件显示的名称。"
                    )
                elif not re.search("可能|看起来|像是|猜测|待确认|悬停|停上去|停在|核对提示", text):
                    text = (
                        ("按画面文字推测，" if item["source"] == "ocr" else "按图案推测，")
                        + text[:54].rstrip(" ，。！？、.!?")
                        + "。请悬停核对。"
                    )
            elif not item["enabled"]:
                if re.search("点击|单击|双击|按下|点它|点开", text):
                    text = "这个控件现在是灰色的，暂时不能用。请先检查当前选择或编辑状态。"
                elif not re.search("灰|不可用|不能|禁用|点不了", text):
                    text = "这个控件现在是灰色的，暂时不能用。" + text[:46]
            self.notify("dispatch", dict(item=item, op=op, tip=text, check=check))
            args = dict(target=item["reference"], text=text, cue="quick")
            if check:
                args["check"] = check
            if self.cancelled.is_set() or not self.owner():
                self.result = {"state": "stale"}
            else:
                self.result = self.request(op, **args)["interface"]
            if self.result.get("shown"):
                self.hold_until = time.monotonic() + min(
                    4.8, max(2.9, self.result.get("hold_ms", 3500) / 1000)
                )
            elif self.result.get("passed") is not None:
                self.hold_until = time.monotonic() + (1.7 if self.result.get("passed") else 1.2)
            if practice and not check and self.result.get("shown"):
                self.result["notice"] = "Hint only. No reliable action to verify."
            if tentative and self.result.get("shown"):
                self.result["notice"] = "Visual hint only. Name and action unverified. Hover to check."
        except (RuntimeError, ValueError, KeyError, OSError):
            self.result = {"state": "stale", "passed": False}
        finally:
            self.done.set()
        self.notify("finish", dict(result=self.result))
        return self.result
