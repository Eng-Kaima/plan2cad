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
      save, so the first point of a text nobody touched changes (seen on a real file: 12 of 12 texts)."""
import base64
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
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


if __name__ == "__main__":
    if sys.argv[1] == "check":
        r = check(sys.argv[2], sys.argv[3], json.load(open(sys.argv[4], encoding="utf-8")), sys.argv[5])
        print(json.dumps(r, ensure_ascii=False))
        sys.exit(0 if r["ok"] else 1)
    elif sys.argv[1] == "diff":
        print(json.dumps(diff(sys.argv[2], sys.argv[3]), ensure_ascii=False))
    else:
        sys.exit(__doc__)
