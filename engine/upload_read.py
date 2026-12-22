"""A drawing file the client edited in AutoCAD and handed back through the tool ("העלה קובץ מתוקן").

The tool uploads the picked file as an asset of text: the bytes in base64 (AutoCAD saves a 2000-format DXF in the machine's
code page — Hebrew in ANSI_1255 — and the platform stores text as UTF-8 only), or the DXF's own text when it is UTF-8.
`Artifact read` with the asset's id saves it as a local file; this script turns that file back into the DXF and checks whose
it is, by the line every file of the tool carries (store/stamp.py).

usage:
  python engine/upload_read.py check <asset file> <out.dxf> <job.json> <kind>
      job.json = a read-back of plan2cad/job; kind = the floor's work kind (work_2). Writes the DXF to <out.dxf> and prints
      {"ok", "why", "stamp", "latest"}. Exit 1 when the file is not the newest version of this floor's file; "why" is then a
      line for the client, in Hebrew.
  python engine/upload_read.py diff <before.dxf> <after.dxf>
      what the client changed, by entity handle -> {"layers": {<layer>: {"modified", "added", "deleted", "moved"}},
      "handles": {"modified": [...], "added": [...], "deleted": [...], "moved": [...]}}. "moved" = the layer changed.
      A justified text is compared by its alignment point: AutoCAD recomputes its first point from its own font on every
      save, so the first point of a text nobody touched changes (seen on a real file: 12 of 12 texts).
  python engine/upload_read.py summary <before.dxf> <after.dxf>
      the same diff as ONE Hebrew line for the client and the stage's note: "הוזזה מחיצה אחת (+50 ס״מ)",
      "נוספו 2 קווים בשכבת חלונות", "לא נמצא שינוי". An entity whose geometry is the same, shifted, is told as moved,
      with the shift in cm (one axis: signed, +50 = right / up; both: the length)."""
import base64
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import store                      # noqa: E402
from store import stamp          # noqa: E402

_DXF = re.compile(rb"(?:\s*999\s*\r?\n[^\n]*\n)*\s*0\s*\r?\n\s*SECTION\b")   # a 999 comment may come first (LibreDWG writes one)
NOT_DXF = "הקובץ שהועלה אינו קובץ DXF."
BINARY = "הקובץ נשמר כ-DXF בינארי. שמור אותו כ-DXF רגיל והעלה שוב."
NO_STAMP = "הקובץ לא נוצר בכלי הזה. הורד את הקובץ מהכלי וערוך אותו."
OTHER_JOB = "הקובץ שייך לעבודה אחרת."
FINAL = "זה הקובץ הסופי. לעריכה משתמשים בקובץ העבודה שמורידים מהכלי."
OTHER_FLOOR = "זה קובץ של קומה אחרת."


def older(v, latest):
    return f"זה קובץ של גרסה {v}. הגרסה האחרונה היא {latest}: הורד אותה מהכלי וערוך אותה."


def decode(src):
    """the asset as saved by `Artifact read` -> the DXF's bytes, or None when it is no DXF"""
    raw = open(src, "rb").read()
    if _DXF.match(raw[:200]) or raw.startswith(b"AutoCAD Binary DXF"):
        return raw
    try:
        b = base64.b64decode(b"".join(raw.split()), validate=True)
    except Exception:
        return None
    return b if _DXF.match(b[:200]) or b.startswith(b"AutoCAD Binary DXF") else None


def verdict(data, job, kind):
    """-> (why, stamp): why is "" when the bytes are the newest version of this job's `kind` file"""
    if data is None:
        return NOT_DXF, None
    if data.startswith(b"AutoCAD Binary DXF"):
        return BINARY, None
    s = stamp.read_stamp(data)
    if not s:
        return NO_STAMP, None
    if s["job"] != str(job.get("id")):
        return OTHER_JOB, s
    if s["kind"] != kind:
        return (FINAL if s["kind"].startswith("final") else OTHER_FLOOR), s
    last = store.latest(job, kind)
    if last and s["v"] != last["v"]:
        return older(s["v"], last["v"]), s
    return "", s


def check(src, out, job, kind):
    data = decode(src)
    why, s = verdict(data, job, kind)
    last = store.latest(job, kind)
    if not why:
        with open(out, "wb") as f:
            f.write(data)
        try:
            import ezdxf
            ezdxf.readfile(out)
        except Exception as e:      # a file that carries the line and still cannot be read
            why = f"הקובץ לא נקרא ({type(e).__name__}). שמור אותו שוב באוטוקד כ-DXF והעלה."
    return {"ok": not why, "why": why, "stamp": s, "latest": last["v"] if last else None}


def _r(p, n=3):
    return tuple(round(float(v), n) for v in p)


def _a(v):
    """an angle as AutoCAD may write it back (-90 comes back as 270)"""
    return round(float(v) % 360, 3) % 360


def signature(e):
    """what makes an entity "the same" after a save: its geometry and text, not how AutoCAD wrote it"""
    t, d = e.dxftype(), e.dxf
    if t == "LINE":
        return (t, _r(d.start), _r(d.end))
    if t == "LWPOLYLINE":
        return (t, tuple(_r(p) for p in e.get_points("xyb")), bool(e.closed))
    if t == "TEXT":
        just = d.get("halign", 0) or d.get("valign", 0)
        at = d.align_point if just and d.hasattr("align_point") else d.insert
        return (t, _r(at), d.text, round(d.get("height", 0), 3), _a(d.get("rotation", 0)))
    if t == "MTEXT":
        return (t, _r(d.insert), e.text, round(d.get("char_height", 0), 3))
    if t == "CIRCLE":
        return (t, _r(d.center), round(d.radius, 3))
    if t == "ARC":
        return (t, _r(d.center), round(d.radius, 3), _a(d.start_angle), _a(d.end_angle))
    if t == "INSERT":
        return (t, d.name, _r(d.insert), _a(d.get("rotation", 0)), _r((d.get("xscale", 1), d.get("yscale", 1))))
    if t == "DIMENSION":
        return (t, _r(d.defpoint), _r(d.get("defpoint2", (0, 0, 0))), _r(d.get("defpoint3", (0, 0, 0))), d.get("text", ""))
    if t == "POINT":
        return (t, _r(d.location))
    return (t,)      # other kinds: told only when they appear, disappear or change layer


def diff(before, after):
    import ezdxf
    a = {e.dxf.handle: e for e in ezdxf.readfile(before).modelspace()}
    b = {e.dxf.handle: e for e in ezdxf.readfile(after).modelspace()}
    layers, handles = {}, {"modified": [], "added": [], "deleted": [], "moved": []}

    def count(layer, what, h):
        layers.setdefault(layer, {"modified": 0, "added": 0, "deleted": 0, "moved": 0})[what] += 1
        handles[what].append(h)
    for h in sorted(a.keys() - b.keys()):
        count(a[h].dxf.layer, "deleted", h)
    for h in sorted(b.keys() - a.keys()):
        count(b[h].dxf.layer, "added", h)
    for h in sorted(a.keys() & b.keys()):
        if a[h].dxf.layer != b[h].dxf.layer:
            count(b[h].dxf.layer, "moved", h)
        if signature(a[h]) != signature(b[h]):
            count(b[h].dxf.layer, "modified", h)
    return {"layers": layers, "handles": handles}


# the tool's layers -> what the client calls them (layers_stage.DEFAULTS); an element noun for the layers whose entity IS one
# element (singular, plural, gender) — anything else is told by entity kind and layer
ELEM = {"A-WALL-INTR": ("מחיצה", "מחיצות", "f"), "A-WALL-EXTR": ("קיר חוץ", "קירות חוץ", "m"), "A-GLAZ": ("חלון", "חלונות", "m"),
        "A-DOOR-EXTR": ("דלת חוץ", "דלתות חוץ", "f"), "A-DOOR-INTR": ("דלת פנים", "דלתות פנים", "f"), "A-COLS": ("עמוד", "עמודים", "m"),
        "A-FLOR-PFIX": ("כלי סניטרי", "כלים סניטריים", "m")}
KIND = {"LINE": ("קו", "קווים", "m"), "LWPOLYLINE": ("קו", "קווים", "m"), "TEXT": ("טקסט", "טקסטים", "m"),
        "MTEXT": ("טקסט", "טקסטים", "m"), "DIMENSION": ("מידה", "מידות", "f"), "INSERT": ("בלוק", "בלוקים", "m"),
        "ARC": ("קשת", "קשתות", "f"), "CIRCLE": ("עיגול", "עיגולים", "m"), "HATCH": ("מילוי", "מילויים", "m")}
VERB = {"moved": ("הוזז", "הוזזה", "הוזזו"), "modified": ("שונה", "שונתה", "שונו"), "added": ("נוסף", "נוספה", "נוספו"),
        "deleted": ("נמחק", "נמחקה", "נמחקו"), "relayer": ("הועבר", "הועברה", "הועברו")}
NO_CHANGE = "לא נמצא שינוי"
CM = "ס״מ"


def layer_label(layer):
    import layers_stage
    return layers_stage.DEFAULTS[layer][0] if layer in layers_stage.DEFAULTS else layer


def _pts(e):
    """-> (points, the rest of its geometry) — a move changes only the points, by one shift"""
    t, d = e.dxftype(), e.dxf
    try:
        if t == "LINE":
            return [d.start, d.end], ()
        if t == "LWPOLYLINE":
            return [p[:2] for p in e.get_points("xy")], (bool(e.closed), tuple(round(b, 3) for *_, b in e.get_points("xyb")))
        if t == "TEXT":
            just = d.get("halign", 0) or d.get("valign", 0)
            return [d.align_point if just and d.hasattr("align_point") else d.insert], (d.text, round(d.get("height", 0), 3), _a(d.get("rotation", 0)))
        if t == "MTEXT":
            return [d.insert], (e.text, round(d.get("char_height", 0), 3))
        if t == "CIRCLE":
            return [d.center], (round(d.radius, 3),)
        if t == "ARC":
            return [d.center], (round(d.radius, 3), _a(d.start_angle), _a(d.end_angle))
        if t == "INSERT":
            return [d.insert], (d.name, _a(d.get("rotation", 0)), _r((d.get("xscale", 1), d.get("yscale", 1))))
        if t == "DIMENSION":
            return [d.defpoint, d.get("defpoint2", (0, 0, 0)), d.get("defpoint3", (0, 0, 0))], (d.get("text", ""),)
        if t == "POINT":
            return [d.location], ()
    except (AttributeError, TypeError):
        pass
    return None, None


def shift(a, b, tol=0.5):
    """the shift (dx, dy) in cm, rounded, when b is a moved a; None when it is changed otherwise"""
    pa, ra = _pts(a)
    pb, rb = _pts(b)
    if pa is None or pb is None or ra != rb or len(pa) != len(pb) or not pa:
        return None
    dx, dy = pb[0][0] - pa[0][0], pb[0][1] - pa[0][1]
    if any(abs(q[0] - p[0] - dx) > tol or abs(q[1] - p[1] - dy) > tol for p, q in zip(pa, pb)):
        return None
    return (round(dx), round(dy))


def _len(d):
    dx, dy = d
    if dy == 0:
        return f"{dx:+d} {CM}"
    if dx == 0:
        return f"{dy:+d} {CM}"
    return f"{round((dx * dx + dy * dy) ** 0.5)} {CM}"


def _phrase(what, n, noun, layer=None, by=None):
    one, many, g = noun
    v = VERB[what]
    if n == 1:
        s = f"{v[1] if g == 'f' else v[0]} {one} {'אחת' if g == 'f' else 'אחד'}"
    else:
        s = f"{v[2]} {n} {many}"
    if layer is not None:
        s += f" {'לשכבת' if what == 'relayer' else 'בשכבת'} {layer_label(layer)}"
    if by:
        s += f" ({_len(by)})"
    return s


def summary(before, after, limit=100):
    """what the client changed, in one Hebrew line (for the stage's note and the chat line)"""
    import ezdxf
    from collections import Counter
    a = {e.dxf.handle: e for e in ezdxf.readfile(before).modelspace()}
    b = {e.dxf.handle: e for e in ezdxf.readfile(after).modelspace()}
    c = Counter()          # (what, layer, kind or None, shift or None) -> n
    for h in a.keys() - b.keys():
        c[("deleted", a[h].dxf.layer, a[h].dxftype(), None)] += 1
    for h in b.keys() - a.keys():
        c[("added", b[h].dxf.layer, b[h].dxftype(), None)] += 1
    for h in a.keys() & b.keys():
        ea, eb = a[h], b[h]
        if ea.dxf.layer != eb.dxf.layer:
            c[("relayer", eb.dxf.layer, eb.dxftype(), None)] += 1
        if signature(ea) == signature(eb):
            continue
        d = shift(ea, eb)
        c[("moved" if d and d != (0, 0) else "modified", eb.dxf.layer, eb.dxftype(), d if d and d != (0, 0) else None)] += 1
    # an element layer is told by its element, whatever entity draws it; kinds of the same layer and shift are one count
    merged = Counter()
    for (what, layer, kind, d), n in c.items():
        if what in ("moved", "modified") and layer in ELEM:
            merged[(what, layer, None, d)] += n
        else:
            merged[(what, layer, KIND.get(kind, ("פריט", "פריטים", "m")), d)] += n
    order = {"moved": 0, "modified": 1, "added": 2, "deleted": 3, "relayer": 4}
    items = []
    for (what, layer, noun, d), n in sorted(merged.items(), key=lambda kv: (order[kv[0][0]], -kv[1], kv[0][1])):
        items.append(_phrase(what, n, ELEM[layer], None, d) if noun is None else _phrase(what, n, noun, layer, d))
    if not items:
        return NO_CHANGE
    import stage_run
    return stage_run.short_note(items, limit)


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    if sys.argv[1] == "check":
        r = check(sys.argv[2], sys.argv[3], json.load(open(sys.argv[4], encoding="utf-8")), sys.argv[5])
        print(json.dumps(r, ensure_ascii=False))
        sys.exit(0 if r["ok"] else 1)
    elif sys.argv[1] == "diff":
        print(json.dumps(diff(sys.argv[2], sys.argv[3]), ensure_ascii=False))
    elif sys.argv[1] == "summary":
        print(summary(sys.argv[2], sys.argv[3]))
    else:
        sys.exit(__doc__)
