"""Fonts for the check and preview images, on Linux (the cloud) and on Windows / macOS (a client's own computer).
The engine used to open /usr/share/fonts/... directly: on a computer without it every preview failed. Hebrew is shaped
right-to-left by libraqm when Pillow has it; without it the text is put in visual order here (a preview only)."""
import os
from PIL import ImageFont, features

CANDIDATES = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "C:/Windows/Fonts/arial.ttf",
              "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf")
RAQM = features.check("raqm")
_path = None


def path():
    """the first font that exists, else None (Pillow's built-in font)"""
    global _path
    if _path is None:
        _path = next((p for p in CANDIDATES if os.path.exists(p)), "")
        if not _path:
            try:
                import matplotlib
                p = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf", "DejaVuSans.ttf")
                _path = p if os.path.exists(p) else ""
            except ImportError:
                pass
    return _path or None


def font(size):
    p = path()
    if not p:
        return ImageFont.load_default()
    return ImageFont.truetype(p, size, layout_engine=ImageFont.Layout.RAQM if RAQM else ImageFont.Layout.BASIC)


def is_rtl(txt):
    return any("\u0590" <= ch <= "\u05ff" for ch in txt)


def visual(txt):
    """logical Hebrew -> the order to draw it in without libraqm: the line reversed, runs of digits / Latin kept as written"""
    out, run = [], ""
    for ch in reversed(txt):
        if ch.isascii() and (ch.isalnum() or ch in ".,:/+-%"):
            run = ch + run
        else:
            if run:
                out.append(run); run = ""
            out.append({"(": ")", ")": "("}.get(ch, ch))
    if run:
        out.append(run)
    return "".join(out)


def text_args(txt):
    """-> (text, kwargs) for ImageDraw.text / textlength"""
    if not is_rtl(txt):
        return txt, {}
    return (txt, {"direction": "rtl"}) if RAQM else (visual(txt), {})
