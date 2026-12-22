"""Map a PC, browser or emulator preview to checked GuideMouse steps. Sends no input."""

from math import isfinite


def preview_point(point, preview, content):
    """content is the actual pixel rectangle of the image, excluding bars, toolbar and border."""
    x, y = point
    width, height = preview
    left, top, right, bottom = content
    if not all(isinstance(n, int) and n >= 0 for n in (*preview, *content)):
        raise ValueError("Expected integer pixel bounds")
    if not (isfinite(x) and isfinite(y) and 0 <= x < width and 0 <= y < height):
        raise ValueError("Outside preview")
    w, h = right - left, bottom - top
    if min(w, h) <= 0 or abs((w * height) / (h * width) - 1) > 0.01:
        raise ValueError("Check rotation, scaling and letterboxing")
    return left + int(x * w / width), top + int(y * h / height)


def hint(point, preview, content, text):
    x, y = preview_point(point, preview, content)
    return {"op": "move", "x": x, "y": y, "text": text}
