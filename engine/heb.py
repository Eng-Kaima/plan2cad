"""Hebrew text in the DXF: Unicode (TTF, new AutoCAD) or MIRYL (SHX, old AutoCAD).

MIRYL (verified in the pilot): each Hebrew letter is written as the Latin key it sits on in the Israeli keyboard
(SI-1452: ס=x, ל=k, ו=u, ן=i ...), in normal (logical) order. Latin letters cannot be shown in this font, so they are
avoided in generated text; symbols the font lacks are replaced. Digits do NOT render in MIRYL: numbers always go in a
separate text with the Standard style (and dimension text uses Standard).
"""

MODES = ("unicode", "miryl")
FONT = {"unicode": "arial.ttf", "miryl": "miryl.shx"}

# Hebrew letter -> key on the SI-1452 keyboard
_KEY = {"א": "t", "ב": "c", "ג": "d", "ד": "s", "ה": "v", "ו": "u", "ז": "z", "ח": "j", "ט": "y", "י": "h",
        "ך": "l", "כ": "f", "ל": "k", "ם": "o", "מ": "n", "ן": "i", "נ": "b", "ס": "x", "ע": "g", "ף": ";",
        "פ": "p", "ץ": ".", "צ": "m", "ק": "e", "ר": "r", "ש": "a", "ת": ","}
# symbols with no MIRYL glyph (and Latin letters, which MIRYL draws as Hebrew)
_SUB = {"״": '"', "׳": "'", "×": "*", "–": "-", "—": "-", "½": "1/2", "²": "2", "³": "3"}


def encode(text, mode="unicode"):
    if mode == "unicode":
        return text
    if mode != "miryl":
        raise ValueError(f"hebrew mode {mode!r} (use one of {MODES})")
    out = []
    for ch in text:
        if ch in _KEY:
            out.append(_KEY[ch])
        elif ch in _SUB:
            out.append(_SUB[ch])
        elif ch.isascii() and ch.isalpha():
            out.append("?")  # a Latin letter would print as a Hebrew one
        else:
            out.append(ch)
    return "".join(out)


def decode_miryl(text):
    inv = {v: k for k, v in _KEY.items()}
    return "".join(inv.get(c, c) for c in text)


def style(doc, mode="unicode", name="KAIMA-HEB"):
    """Create (or retarget) the text style the engine writes with."""
    font = FONT[mode]
    if name in doc.styles:
        doc.styles.get(name).dxf.font = font
    else:
        doc.styles.new(name, dxfattribs={"font": font})
    return name


def detect(doc):
    """Client sample DXF -> 'miryl' if any of its text styles uses a MIRYL font, else 'unicode'."""
    for st in doc.styles:
        f = (st.dxf.get("font", "") or "").lower()
        if "miryl" in f:
            return "miryl"
    return "unicode"
