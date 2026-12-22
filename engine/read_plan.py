"""Stage 0 reading helpers: the session (Claude) reads, this module prepares images, checks and solves.

The reading itself is done by Claude on the images this module makes, following prompts/read-overview.md and
prompts/read-chain.md; the result is a chains.json (schema: CHAINS_DOC below). Everything numeric after that is here.

usage:
  python read_plan.py prep  <image> <job_dir> [--rot 0|90|180|270]   -> job_dir/work.jpg, job_dir/overview.jpg
  python read_plan.py crop  <job_dir> <name> <x0> <y0> <x1> <y1> [--k 3] -> job_dir/crops/<name>.png
  python read_plan.py extras <job>                                  -> columns/wall_view/furniture/kitchen _cm.json + extras_check.jpg
  python read_plan.py fixtures <job>                                -> fixtures_cm.json + fixtures_check.jpg
  python read_plan.py stairs <job>                                  -> stairs_cm.json + stairs_check.jpg
  python read_plan.py doors-int <job>                               -> doors_int_cm.json + doors_check.jpg
  python read_plan.py partitions <job>                              -> partitions_cm.json + partitions_check.jpg
  python read_plan.py openings-check <job>                          -> crops/open_<edge>.png (openings + the model's wall, red) + warnings
  python read_plan.py check <chains.json>                            -> errors / warnings (exit 1 on errors)
  python read_plan.py solve <job_dir> [--prev=<floor.json>]          -> job_dir/corr.json, job_dir/rooms.json
        --prev: the floor's document from the tool's store — the dimensions the client typed over and the options they picked
        for a dimension question are solved with (and written to job_dir/answers.json)
  python read_plan.py overlay <job_dir>                               -> job_dir/overlay.jpg (the solve drawn over work.jpg)
  python read_plan.py edges <job_dir> [--pad-cm=130]                  -> job_dir/edges.json + crops/edge_<i>.png (one per exterior wall,
        reaching pad-cm past it: a whole door leaf and arc)
  python read_plan.py openings <job_dir>                              -> job_dir/openings_cm.json from openings.json (px) + edges.json
"""
import json, os, sys, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rooms  # noqa: E402
import winio  # noqa: E402

CHAINS_DOC = ("lines: {x:{name:[px_x, at_px_y]}, y:{name:[px_y, at_px_x]}} wall-face lines in work.jpg pixels; "
              "chains: [{id, axis:x|y, at_px, segs:[{from, to, v (cm), conf ok|likely|x, alt:[cm], note, derived}]}] written dimension chains between lines "
              "(derived: true = not written on the plan — symmetry, a wall thickness from the image, a split; never drawn as a dimension, "
              "never in place of a written one); rooms: [{id, name, written, x:[l,l], y:[l,l]}] (name only as written on the plan; "
              "written: false = the name was taken from a symbol — shown in the tool, never in the DXF); outline: [[xline, yline], ...] building corners in order; "
              "anchors: [[axis, line, cm]] (default: first outline x line = 0, last outline y line = 0); open: [notes]")

GRID_FONT = None


def _font(size):
    import fonts
    return fonts.font(size)


def prep(image, job, rot=0, max_side=2400):
    """Rotate (counter-clockwise degrees, so text reads upright), cap the size, write work.jpg and a labelled overview."""
    os.makedirs(job, exist_ok=True)
    im = ImageOps.exif_transpose(Image.open(image)).convert("RGB")
    if rot:
        im = im.rotate(rot, expand=True)
    s = min(1.0, max_side / max(im.size))
    if s < 1:
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    im.save(os.path.join(job, "work.jpg"), quality=92)
    ov = grid(im, step=50, label_every=100, scale=1.0)
    ov.save(os.path.join(job, "overview.jpg"), quality=88)
    return {"w": im.width, "h": im.height, "rot": rot, "scale": round(s, 4)}


def grid(im, step, label_every, scale, x0=0, y0=0):
    """Faint grid in SOURCE pixel coordinates (so the reader reports work.jpg pixels), labels on the edges."""
    out = im.copy()
    d = ImageDraw.Draw(out, "RGBA")
    f = _font(max(10, int(11 * max(1.0, scale / 2))))
    W, H = out.size
    gx = (x0 // step + 1) * step
    while (gx - x0) * scale < W:
        X = (gx - x0) * scale
        major = gx % label_every == 0
        d.line([(X, 0), (X, H)], fill=(0, 110, 255, 90 if major else 45), width=1)
        if major:
            d.text((X + 2, 2), str(gx), fill=(0, 70, 200, 255), font=f)
        gx += step
    gy = (y0 // step + 1) * step
    while (gy - y0) * scale < H:
        Y = (gy - y0) * scale
        major = gy % label_every == 0
        d.line([(0, Y), (W, Y)], fill=(0, 110, 255, 90 if major else 45), width=1)
        if major:
            d.text((2, Y + 2), str(gy), fill=(0, 70, 200, 255), font=f)
        gy += step
    return out


def crop(job, name, x0, y0, x1, y1, k=3):
    """Enlarged crop of work.jpg with a 10 px grid labelled every 50 px (labels = work.jpg pixels)."""
    im = Image.open(os.path.join(job, "work.jpg"))
    x0, y0 = max(0, int(x0)), max(0, int(y0)); x1, y1 = min(im.width, int(x1)), min(im.height, int(y1))
    c = im.crop((x0, y0, x1, y1)).resize(((x1 - x0) * k, (y1 - y0) * k), Image.LANCZOS)
    c = grid(c, step=10, label_every=50, scale=k, x0=x0, y0=y0)
    os.makedirs(os.path.join(job, "crops"), exist_ok=True)
    p = os.path.join(job, "crops", name + ".png")
    c.save(p)
    return p


def check(d):
    """-> (errors, warnings). Errors make the solve meaningless; warnings become questions or notes."""
    E, Wn = [], []
    L = {ax: d.get("lines", {}).get(ax, {}) for ax in ("x", "y")}
    for ax in ("x", "y"):
        for ex in (d.get("extra_lines") or {}).get(ax, {}) or {}:
            L[ax][ex] = d["extra_lines"][ax][ex]
    allL = {k: ax for ax in L for k in L[ax]}
    for ax in ("x", "y"):
        for k, v in L[ax].items():
            if not (isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(t, (int, float)) for t in v)):
                E.append(f"line {k}: expected [px, at_px]")
    ids = set()
    for c in d.get("chains", []):
        cid = c.get("id", "?")
        if cid in ids:
            E.append(f"chain {cid}: duplicate id")
        ids.add(cid)
        if c.get("axis") not in ("x", "y"):
            E.append(f"chain {cid}: axis must be x or y")
            continue
        if not isinstance(c.get("at_px"), (int, float)):
            E.append(f"chain {cid}: at_px missing")
        for i, s in enumerate(c.get("segs", [])):
            for end in ("from", "to"):
                ln = s.get(end)
                if ln not in allL:
                    E.append(f"chain {cid}:{i}: line {ln!r} not in lines")
                elif allL[ln] != c["axis"]:
                    E.append(f"chain {cid}:{i}: line {ln} is a {allL[ln]} line in an {c['axis']} chain")
            if not isinstance(s.get("v"), (int, float)) or s.get("v", 0) <= 0:
                E.append(f"chain {cid}:{i}: value must be a positive number (cm)")
            if s.get("conf", "ok") not in ("ok", "likely", "x"):
                E.append(f"chain {cid}:{i}: conf must be ok|likely|x")
            if s.get("derived") and not str(s.get("note") or "").strip():
                E.append(f"chain {cid}:{i}: a derived value needs a note — where it comes from (symmetry, the image, a split of …)")
            elif not s.get("derived") and any(w in str(s.get("note") or "") for w in ("לא כתוב", "נגזר", "מהתמונה")):
                Wn.append(f"chain {cid}:{i}: the note says the value is not written — mark it \"derived\": true (never a DIMENSION, the written values win)")
            if allL.get(s.get("from")) == c["axis"] and allL.get(s.get("to")) == c["axis"]:
                a, b = L[c["axis"]][s["from"]][0], L[c["axis"]][s["to"]][0]
                if (b - a) * (1 if c["axis"] == "x" else -1) <= 0:
                    Wn.append(f"chain {cid}:{i}: 'to' line is not after 'from' (x: left→right, y: bottom→top)")
    for r in d.get("rooms", []):
        for ax in ("x", "y"):
            for ln in r.get(ax, []):
                if allL.get(ln) != ax:
                    E.append(f"room {r.get('id')}: {ax} line {ln!r} missing or wrong axis")
    for i, (a, b) in enumerate(d.get("outline", [])):
        if allL.get(a) != "x" or allL.get(b) != "y":
            E.append(f"outline vertex {i}: needs [x line, y line], got [{a}, {b}]")
    if len(d.get("outline", [])) < 4:
        E.append("outline: at least 4 vertices")
    # every line should be reached by some chain (else only its pixel prior places it)
    used = {s[e] for c in d.get("chains", []) for s in c.get("segs", []) for e in ("from", "to")}
    loose = sorted(k for k in allL if k not in used)
    if loose:
        Wn.append("lines with no written dimension (placed from the image only): " + ", ".join(loose))
    return E, Wn


def _scale_cm_per_px(d):
    """Median cm/px over all segments, from line pixel positions: the bootstrap scale."""
    L = {**d["lines"].get("x", {}), **d["lines"].get("y", {})}
    r = []
    for c in d["chains"]:
        for s in c["segs"]:
            if s.get("conf", "ok") == "x":
                continue
            px = abs(L[s["to"]][0] - L[s["from"]][0])
            if px >= 8:
                r.append(s["v"] / px)
    if not r:
        raise ValueError("no usable segment to estimate the scale")
    return float(np.median(r))


def corr0(d):
    """Bootstrap px<->cm pairs (similarity: y up in cm, down in px) from the median scale and the outline extent."""
    s = _scale_cm_per_px(d)
    L = {**d["lines"]["x"], **d["lines"]["y"]}
    xs = [L[a][0] for a, _ in d["outline"]]; ys = [L[b][0] for _, b in d["outline"]]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    pts = [(x0, y1), (x1, y1), (x1, y0), (x0, y0)]
    return {"_doc": f"bootstrap: similarity, {s:.4f} cm/px from the median segment", "pairs": [[[(px - x0) * s, (y1 - py) * s], [px, py]] for px, py in pts]}


def corr_from_solution(d, out):
    """Refined pairs: every outline vertex and room corner, solved cm <-> picked px."""
    L = {**d["lines"]["x"], **d["lines"]["y"], **(d.get("extra_lines") or {}).get("x", {}), **(d.get("extra_lines") or {}).get("y", {})}
    pos = out["lines"]
    pairs, seen = [], set()
    corners = [tuple(v) for v in d["outline"]] + [(r["x"][i], r["y"][j]) for r in d["rooms"] for i in (0, 1) for j in (0, 1)]
    for a, b in corners:
        if (a, b) in seen:
            continue
        seen.add((a, b))
        pairs.append([[pos[a], pos[b]], [L[a][0], L[b][0]]])
    return {"_doc": "solved line positions (cm) <-> picked px, outline + room corners", "pairs": pairs}


def answers_from(floor):
    """the floor's document from the tool's store -> the solver's answers: the dimensions the client typed over
    (outline.chainEdits) and the options they picked for a dimension question ("<chain>:<i>=<cm>" in outline.choice / answers)"""
    o = (floor or {}).get("outline") or {}
    vals = {k: float(v) for k, v in (o.get("chainEdits") or {}).items()}
    for v in {**(o.get("answers") or {}), **(o.get("choice") or {})}.values():
        if isinstance(v, str) and "=" in v and ":" in v.split("=")[0]:
            k, cm = v.rsplit("=", 1); vals[k] = float(cm)
    return {"vals": vals}


def solve(job, answers=None):
    """chains.json -> corr.json + rooms.json in two rounds (bootstrap similarity, then a homography from the solution)."""
    cp = os.path.join(job, "chains.json")
    d = json.load(open(cp, encoding="utf-8"))
    E, Wn = check(d)
    if E:
        raise ValueError("chains.json: " + "; ".join(E))
    k0 = os.path.join(job, "corr0.json")
    json.dump(corr0(d), open(k0, "w", encoding="utf-8"), indent=1)
    out = rooms.run(cp, k0, answers)
    for _ in range(2):
        k = os.path.join(job, "corr.json")
        json.dump(corr_from_solution(d, out), open(k, "w", encoding="utf-8"), indent=1)
        out = rooms.run(cp, k, answers)
    out["warnings"] = Wn
    out["solid"] = d.get("solid", [])
    spaces(out, out["solid"])
    json.dump(out, open(os.path.join(job, "rooms.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


def spaces(out, solid=()):
    """Space inside the outline that is neither a room nor wall-thin (skeleton_stage.walls 'unassigned') -> out["unassigned"]
    and one question each: stage 0 is not ready while a dimensioned bay has no room. `solid` (chains.json): points the
    client marked as wall / shaft — those areas are wall, not a question."""
    import skeleton_stage
    from shapely.geometry import Point
    _, _, _, U = skeleton_stage.walls(out)
    U = [p for p in U if not any(p.buffer(1).contains(Point(q)) for q in solid)]
    out["unassigned"] = []
    for i, p in enumerate(U):
        c = [round(v, 1) for v in p.representative_point().coords[0]]
        a = round(p.area / 1e4, 2)
        out["unassigned"].append({"id": f"s{i}", "poly": [[round(x, 1), round(y, 1)] for x, y in p.exterior.coords[:-1]], "area": a, "at": c})
        out["questions"].append({"key": f"space:s{i}", "kind": "space", "at": c,
                                 "text": f"?s{i}: שטח {a} מ״ר (מסומן באדום) — אין לו חלל ואינו קיר. מה יש שם?",
                                 "options": [{"v": "room", "label": "חלל — יוגדר לפי המידות"},
                                             {"v": "solid", "label": "קיר / פיר / מילוי"}],
                                 "default": "room"})   # a dimensioned bay is almost always a space the reading missed (read-assemble.md)
    return out["unassigned"]


def overlay(job):
    """The solve drawn over the photo, for Claude's visual self-check: outline red, rooms green (id), wall lines that no
    written dimension reaches dashed orange. Geometry goes cm -> px through corr.json, so what is drawn is the SOLUTION."""
    import cv2
    d = json.load(open(os.path.join(job, "chains.json"), encoding="utf-8"))
    out = json.load(open(os.path.join(job, "rooms.json"), encoding="utf-8"))
    pairs = json.load(open(os.path.join(job, "corr.json"), encoding="utf-8"))["pairs"]
    H, _ = cv2.findHomography(np.array([p[0] for p in pairs], float), np.array([p[1] for p in pairs], float), 0)  # cm -> px
    px = lambda P: [tuple(v) for v in cv2.perspectiveTransform(np.array([P], float), H)[0].tolist()]
    im = Image.open(os.path.join(job, "work.jpg")).convert("RGB")
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(lay)
    f = _font(max(12, im.width // 90))
    used = {s[e] for c in d["chains"] for s in c["segs"] for e in ("from", "to")}
    Lx = {**d["lines"].get("x", {}), **(d.get("extra_lines") or {}).get("x", {})}
    Ly = {**d["lines"].get("y", {}), **(d.get("extra_lines") or {}).get("y", {})}
    for k, (p, at) in Lx.items():
        if k not in used:
            for y in range(0, im.height, 14):
                dr.line([(p, y), (p, y + 7)], fill=(255, 140, 0, 200), width=2)
            dr.text((p + 3, at), k, fill=(220, 110, 0, 255), font=f)
    for k, (p, at) in Ly.items():
        if k not in used:
            for x in range(0, im.width, 14):
                dr.line([(x, p), (x + 7, p)], fill=(255, 140, 0, 200), width=2)
            dr.text((at, p + 3), k, fill=(220, 110, 0, 255), font=f)
    for r in out["rooms"]:
        P = px(r["poly"])
        dr.polygon(P, fill=(0, 200, 80, 45), outline=(0, 160, 60, 255))
        cx = sum(p[0] for p in P) / 4; cy = sum(p[1] for p in P) / 4
        dr.text((cx - 10, cy - 8), r["id"], fill=(0, 110, 40, 255), font=f)
    for u in out.get("unassigned", []):  # space with no room: magenta, hatched
        P = px(u["poly"]); dr.polygon(P, fill=(230, 0, 160, 70), outline=(200, 0, 140, 255))
        c = px([u["at"]])[0]; dr.text((c[0] - 10, c[1] - 8), "?" + u["id"], fill=(160, 0, 110, 255), font=f)
    V = px(out["vertices"])
    dr.line(V + [V[0]], fill=(230, 0, 0, 255), width=3)
    for i, v in enumerate(V):
        dr.ellipse([v[0] - 5, v[1] - 5, v[0] + 5, v[1] + 5], outline=(230, 0, 0, 255), width=2)
        dr.text((v[0] + 6, v[1] + 2), str(i), fill=(200, 0, 0, 255), font=f)
    p = os.path.join(job, "overlay.jpg")
    Image.alpha_composite(im.convert("RGBA"), lay).convert("RGB").save(p, quality=90)
    return p


def _H(job):
    import cv2
    pairs = json.load(open(os.path.join(job, "corr.json"), encoding="utf-8"))["pairs"]
    H, _ = cv2.findHomography(np.array([p[0] for p in pairs], float), np.array([p[1] for p in pairs], float), 0)  # cm -> px
    return H


def _tf(H, pts):
    import cv2
    return cv2.perspectiveTransform(np.array([pts], float), H)[0].tolist()


EDGE_PAD_CM = 130   # around an exterior wall's crop: a whole door leaf and its arc (a door is up to DOOR_MAX wide) — 45 px cut them


def edge_pad_px(job, pad_cm=EDGE_PAD_CM, least=45):
    """pad_cm in work.jpg pixels (the plan's scale at its middle, through corr.json), never less than `least`"""
    out = json.load(open(os.path.join(job, "rooms.json"), encoding="utf-8"))
    V = np.array(out["vertices"], float); c = V.mean(axis=0)
    p = _tf(_H(job), [c.tolist(), (c + [100, 0]).tolist(), (c + [0, 100]).tolist()])
    s = (math.dist(p[0], p[1]) + math.dist(p[0], p[2])) / 200   # px per cm
    return max(least, round(pad_cm * s))


def edges(job, pad_px=None, k=3, pad_cm=EDGE_PAD_CM):
    """One gridded crop per exterior wall (outline edge), for reading its openings (prompts/read-openings.md).
    The crop reaches pad_cm past the wall on every side (pad_px overrides it), so a door's leaf and arc are whole in it."""
    pad_px = pad_px if pad_px is not None else edge_pad_px(job, pad_cm)
    from shapely.geometry import Polygon, Point
    out = json.load(open(os.path.join(job, "rooms.json"), encoding="utf-8"))
    V = out["vertices"]; P = Polygon(V); H = _H(job); E = []
    for i in range(len(V)):
        a, b = V[i], V[(i + 1) % len(V)]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 40:
            continue
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L); n = (-u[1], u[0])
        mid = ((a[0] + b[0]) / 2 + n[0] * 5, (a[1] + b[1]) / 2 + n[1] * 5)
        if not P.contains(Point(mid)):
            n = (u[1], -u[0])  # inward normal
        pa, pb = _tf(H, [a, b])
        x0, x1 = sorted((pa[0], pb[0])); y0, y1 = sorted((pa[1], pb[1]))
        crop(job, f"edge_{i}", x0 - pad_px, y0 - pad_px, x1 + pad_px, y1 + pad_px, k=k)
        E.append({"edge": i, "a": a, "b": b, "len": round(L, 1), "inward": [round(n[0], 4), round(n[1], 4)], "a_px": [round(v) for v in pa], "b_px": [round(v) for v in pb]})
    json.dump(E, open(os.path.join(job, "edges.json"), "w", encoding="utf-8"), indent=1)
    return E


DOOR_MAX = 100  # cm


def openings_cm(job):
    """openings.json (read in px: jambs) -> positions along each edge in cm. The written width wins: the measured jambs
    give the centre, a written width (if any) sets the size."""
    import cv2
    E = {e["edge"]: e for e in json.load(open(os.path.join(job, "edges.json"), encoding="utf-8"))}
    O = json.load(open(os.path.join(job, "openings.json"), encoding="utf-8"))
    Hi = np.linalg.inv(_H(job)); res = []
    for o in O:
        e = E[o["edge"]]; a = np.array(e["a"]); b = np.array(e["b"]); u = (b - a) / e["len"]
        j = [np.array(p) for p in _tf(Hi, [o["a_px"], o["b_px"]])]
        s = sorted(float(np.dot(p - a, u)) for p in j)
        w_meas = s[1] - s[0]; c = (s[0] + s[1]) / 2
        w = float(o.get("width_cm") or w_meas)
        s0 = max(0.0, c - w / 2); s1 = min(e["len"], s0 + w)
        typ, note = o["type"], o.get("note", "")
        if typ == "door" and s1 - s0 > DOOR_MAX:  # a hinged door is not wider than 100 (Yaakov, round 3): glazing / sliding
            # (a sliding exterior door is read as "slide" — prompts/read-openings.md)
            typ, note = "window", (note + "; " if note else "") + f"פתח {s1 - s0:.0f} — רחב מדלת ציר, שורטט כחלון/ויטרינה"
        res.append({"edge": o["edge"], "type": typ, "s": round(s0, 1), "e": round(s1, 1), "width": round(s1 - s0, 1),
                    "measured": round(w_meas, 1), "written": o.get("width_cm"), "hinge": o.get("hinge", "start"),
                    "swing": o.get("swing", "in"), "conf": o.get("conf", "ok"), "note": note})
    json.dump(res, open(os.path.join(job, "openings_cm.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return res


OPEN_NAME = {"window": "חלון", "door": "דלת", "slide": "דלת הזזה"}   # a warning opens with what it is about: stage_run sends it to that category's note


def openings_check(job, pad_px=None, k=3, pad_cm=EDGE_PAD_CM):
    """openings_cm.json drawn back on each exterior-wall crop (crops/open_<edge>.png): window cyan, door / sliding door green,
    numbered; and the MODEL's exterior wall (as skeleton_stage draws it, the openings cut) as a red line — an opening can sit
    right on the photo's symbol while the model's wall is off it (a skewed scan: 4–12 cm), and only the red line shows that.
    Claude compares each crop with the photo: every drawn opening sits on a symbol, every symbol has one, the red line on the wall.
    -> warnings, in Hebrew (they reach the client as the stage's note): an opening at a corner (no wall on one side), overlapping openings."""
    from PIL import ImageDraw as _D
    E = {e["edge"]: e for e in json.load(open(os.path.join(job, "edges.json"), encoding="utf-8"))}
    O = json.load(open(os.path.join(job, "openings_cm.json"), encoding="utf-8"))
    H = _H(job); im0 = Image.open(os.path.join(job, "work.jpg")).convert("RGB"); W = []
    pad_px = pad_px if pad_px is not None else edge_pad_px(job, pad_cm)
    import skeleton_stage as K
    out, Ew, _ = _model_walls(job)
    Ew, _ = K.cut_openings(Ew, out, O)
    model = [_tf(H, list(r.coords)) for p in Ew for r in [p.exterior, *p.interiors]]
    for i, e in E.items():
        a = np.array(e["a"], float); b = np.array(e["b"], float); u = (b - a) / e["len"]; n = np.array(e["inward"], float)
        im = im0.copy(); dr = _D.Draw(im, "RGBA")
        for P in model:   # the model's wall, under the openings
            dr.line([tuple(p) for p in P], fill=(230, 0, 0, 220), width=2)
        mine = sorted([o for o in O if o["edge"] == i], key=lambda o: o["s"])
        for j, o in enumerate(mine):
            P = _tf(H, [a + u * o["s"], a + u * o["e"], a + u * o["e"] + n * 25, a + u * o["s"] + n * 25])
            col = (0, 170, 220) if o["type"] == "window" else (0, 170, 60)
            dr.polygon([tuple(p) for p in P], fill=col + (70,), outline=col + (255,))
            c = np.mean(P, axis=0); dr.text((c[0] + 4, c[1] - 14), f"{j + 1}", fill=col + (255,), font=_font(14))
            if o["s"] < 10 or e["len"] - o["e"] < 10:
                W.append(f"{OPEN_NAME[o['type']]} {j + 1} בקיר {i}: בפינת הקיר, בלי קיר מצד אחד — בדוק מול התוכנית")
            if j and o["s"] < mine[j - 1]["e"]:
                W.append(f"{OPEN_NAME[o['type']]} {j + 1} בקיר {i}: חופף לפתח {j}")
        x0, x1 = sorted((e["a_px"][0], e["b_px"][0])); y0, y1 = sorted((e["a_px"][1], e["b_px"][1]))
        x0, y0, x1, y1 = max(0, x0 - pad_px), max(0, y0 - pad_px), min(im.width, x1 + pad_px), min(im.height, y1 + pad_px)
        c = im.crop((int(x0), int(y0), int(x1), int(y1))); c = c.resize((c.width * k, c.height * k))
        os.makedirs(os.path.join(job, "crops"), exist_ok=True); c.save(os.path.join(job, "crops", f"open_{i}.png"))
    return W


def partitions_cm(job):
    """partitions.json (read in px: centre line a_px -> b_px, written thickness or null) -> partitions_cm.json (cm).
    No written thickness -> 10 (a block partition), flagged; skeleton_stage snaps the ends to the wall faces."""
    Hi = np.linalg.inv(_H(job)); res = []
    for q in json.load(open(os.path.join(job, "partitions.json"), encoding="utf-8")):
        a, b = _tf(Hi, [q["a_px"], q["b_px"]])
        res.append({"a": [round(a[0], 1), round(a[1], 1)], "b": [round(b[0], 1), round(b[1], 1)], "t": float(q.get("t_cm") or 10),
                    "written_t": q.get("t_cm"), "conf": q.get("conf", "ok"), "note": q.get("note", "")})
    json.dump(res, open(os.path.join(job, "partitions_cm.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return res


def doors_int_cm(job):
    """doors_int.json (px: jambs a_px/b_px, kind, hinge a|b, into_px = a point in the room the door opens into,
    width_cm written or null) -> doors_int_cm.json (cm)."""
    Hi = np.linalg.inv(_H(job)); res = []
    for q in json.load(open(os.path.join(job, "doors_int.json"), encoding="utf-8")):
        pts = _tf(Hi, [q["a_px"], q["b_px"]] + ([q["into_px"]] if q.get("into_px") else []))
        res.append({"a": [round(v, 1) for v in pts[0]], "b": [round(v, 1) for v in pts[1]], "kind": q.get("kind", "hinge"),
                    "hinge": q.get("hinge", "a"), "into": [round(v, 1) for v in pts[2]] if len(pts) > 2 else None,
                    "width": q.get("width_cm"), "conf": q.get("conf", "ok"), "note": q.get("note", "")})
    json.dump(res, open(os.path.join(job, "doors_int_cm.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return res


def stairs_cm(job):
    """stairs.json (px) -> stairs_cm.json: flights {start_px:[p,q], end_px:[p,q], n, n_written, arrow} + lines [[p,q],...]."""
    Hi = np.linalg.inv(_H(job)); S = json.load(open(os.path.join(job, "stairs.json"), encoding="utf-8"))
    cm = lambda P: [[round(v, 1) for v in q] for q in _tf(Hi, P)]
    fl = []
    for f in S.get("flights", []):
        n = int(f["n_written"]) if f.get("n_written") else (int(f["n_lines"]) - 1 if f.get("n_lines") else int(f["n"]))
        fl.append({"start": cm(f["start_px"]), "end": cm(f["end_px"]), "n": n, "n_written": f.get("n_written"),
                   "arrow": bool(f.get("arrow", True)), "dashed": bool(f.get("dashed")), "note": f.get("note", "")})
    res = {"flights": fl, "lines": [{"pts": cm(ln["pts"]), "dashed": bool(ln.get("dashed"))} if isinstance(ln, dict) else cm(ln) for ln in S.get("lines", [])],
           "walk": cm(S["walk_px"]) if S.get("walk_px") else None}
    json.dump(res, open(os.path.join(job, "stairs_cm.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return res


def _overlay(job, polys_blue, lines_green, name):
    H = _H(job); im = Image.open(os.path.join(job, "work.jpg")).convert("RGBA")
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(lay)
    for g in polys_blue:
        mk = Image.new("L", im.size, 0); md = ImageDraw.Draw(mk)
        md.polygon([tuple(p) for p in _tf(H, list(g.exterior.coords))], fill=80)
        for h in g.interiors:
            md.polygon([tuple(p) for p in _tf(H, list(h.coords))], fill=0)
        lay.paste(Image.new("RGBA", im.size, (40, 90, 230, 255)), (0, 0), mk)
    for pl in lines_green:
        dr.line([tuple(p) for p in _tf(H, [list(map(float, q)) for q in pl])], fill=(0, 170, 60, 255), width=2)
    p = os.path.join(job, name); Image.alpha_composite(im, lay).convert("RGB").save(p, quality=90)
    return p


def stairs_check(job):
    import skeleton_stage as K
    _, E, I = _model_walls(job)
    return _overlay(job, list(E) + list(I), K.stairs_geom(json.load(open(os.path.join(job, "stairs_cm.json"), encoding="utf-8"))), "stairs_check.jpg")


def fixtures_cm(job):
    """fixtures.json (px: type, p_px/q_px = two opposite corners of the footprint, back_px = a point on the wall behind)
    -> fixtures_cm.json (cm)."""
    Hi = np.linalg.inv(_H(job)); res = []
    for f in json.load(open(os.path.join(job, "fixtures.json"), encoding="utf-8")):
        p, q, b = _tf(Hi, [f["p_px"], f["q_px"], f["back_px"]])
        res.append({"type": f["type"], "p": [round(v, 1) for v in p], "q": [round(v, 1) for v in q], "back": [round(v, 1) for v in b],
                    "conf": f.get("conf", "ok"), "note": f.get("note", "")})
    json.dump(res, open(os.path.join(job, "fixtures_cm.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return res


def fixtures_check(job):
    """the placed footprints (green, back side thick) over the photo -> fixtures_check.jpg; returns the engine's issues."""
    import skeleton_stage as K
    _, E, I = _model_walls(job)
    fx, issues = K.place_fixtures(json.load(open(os.path.join(job, "fixtures_cm.json"), encoding="utf-8")), K.unary_union(list(E) + list(I)))
    G = []
    for typ, (w, d), (ox, oy), rot, std in fx:
        r = math.radians(rot); c, s_ = math.cos(r), math.sin(r)
        T = lambda x, y: (ox + x * c - y * s_, oy + x * s_ + y * c)
        G.append([T(-w / 2, 0), T(w / 2, 0), T(w / 2, d), T(-w / 2, d), T(-w / 2, 0)]); G.append([T(-w / 2, 2), T(w / 2, 2)])
    _overlay(job, list(E) + list(I), G, "fixtures_check.jpg")
    return issues


def _px_to_cm(o, Hi):
    """any key ending in _px (a point or a list of points) -> the same key without _px, in cm."""
    if isinstance(o, list):
        return [_px_to_cm(v, Hi) for v in o]
    if not isinstance(o, dict):
        return o
    r = {}
    for k, v in o.items():
        if k.endswith("_px"):
            pts = v if v and isinstance(v[0], (list, tuple)) else [v]
            cm = [[round(c, 1) for c in q] for q in _tf(Hi, pts)]
            r[k[:-3]] = cm if v and isinstance(v[0], (list, tuple)) else cm[0]
        else:
            r[k] = _px_to_cm(v, Hi)
    return r


def extras_cm(job, name):
    """<name>.json (columns / wall_view / furniture / kitchen, read in px) -> <name>_cm.json."""
    Hi = np.linalg.inv(_H(job)); res = _px_to_cm(json.load(open(os.path.join(job, name + ".json"), encoding="utf-8")), Hi)
    json.dump(res, open(os.path.join(job, name + "_cm.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return res


def extras_check(job):
    """columns, wall in view, furniture, kitchen as the engine places them (green) over the photo -> extras_check.jpg."""
    import skeleton_stage as K
    _, E, I = _model_walls(job); G = []
    ld = lambda n: json.load(open(os.path.join(job, n + "_cm.json"), encoding="utf-8")) if os.path.exists(os.path.join(job, n + "_cm.json")) else None
    rect = lambda b: [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]), (b[0], b[1])]
    if ld("columns"):
        E, I, cb, _ = K.place_columns(ld("columns"), E, I); G += [rect(b) for b in cb]
    W = K.unary_union(list(E) + list(I))
    G += [ln["pts"] for ln in (ld("wall_view") or [])]
    G += [rect(b) for _, _, b in K.place_furniture(ld("furniture") or [], W)]
    if ld("kitchen"):
        C, it, _ = K.place_kitchen(ld("kitchen"), W); G += [rect(b) for b in C] + [rect(b) for _, b in it]
    for bal in (ld("balconies") or []):
        G.append(list(bal["outline"]) + [bal["outline"][0]]); G += [[pw["a"], pw["b"]] for pw in bal.get("parapets", [])]
    return _overlay(job, list(E) + list(I), G, "extras_check.jpg")


def drawing_check(job, dxf=None, name="drawing_check.jpg"):
    """the whole work.dxf over the photo (walls blue, everything else green, dimensions left out) -> drawing_check.jpg:
    one look tells whether the drawing sits on the plan."""
    import ezdxf
    from shapely.geometry import Polygon
    doc = ezdxf.readfile(dxf or os.path.join(job, "draw", "work.dxf")); msp = doc.modelspace()
    walls, G = [], []
    def add(e):
        t = e.dxftype()
        if t == "LWPOLYLINE":
            P = [tuple(p[:2]) for p in e.get_points()]
            if e.dxf.layer in ("A-WALL-EXTR", "A-WALL-INTR") and len(P) > 2:
                walls.append(Polygon(P)); return
            G.append(P + ([P[0]] if e.closed else []))
        elif t == "LINE":
            G.append([tuple(e.dxf.start)[:2], tuple(e.dxf.end)[:2]])
        elif t in ("ARC", "CIRCLE", "ELLIPSE"):
            try:
                G.append([tuple(v)[:2] for v in e.flattening(2)])
            except Exception:
                pass
    for e in msp:
        if e.dxftype() == "INSERT":
            for v in e.virtual_entities():
                add(v)
        elif e.dxftype() not in ("DIMENSION", "TEXT", "HATCH"):
            add(e)
    from shapely.ops import unary_union
    W = unary_union([w.buffer(0) for w in walls])  # rings: outer + inner polylines -> the wall mass
    walls = [g for g in getattr(W, "geoms", [W])]
    ext = [w for w in walls]
    return _overlay(job, ext, G, name)


def _model_walls(job):
    """the walls as skeleton_stage builds them: from the rooms, plus partitions_cm.json if it exists."""
    import skeleton_stage
    out = json.load(open(os.path.join(job, "rooms.json"), encoding="utf-8"))
    E, I, _, _ = skeleton_stage.walls(out)
    pp = os.path.join(job, "partitions_cm.json")
    if os.path.exists(pp):
        P, _, _ = skeleton_stage.add_partitions(E, I, json.load(open(pp, encoding="utf-8")))
        I = skeleton_stage._polys(skeleton_stage.unary_union(list(I) + P))
    return out, E, I


def doors_check(job):
    """walls (blue) with the interior doors cut and drawn (green leaf + arc / sliding panels, numbered) over work.jpg
    -> doors_check.jpg; returns the engine's issues."""
    import skeleton_stage as K
    out, E, I = _model_walls(job)
    D = json.load(open(os.path.join(job, "doors_int_cm.json"), encoding="utf-8"))
    E, I, placed, issues = K.place_doors_int(E, I, D)
    H = _H(job); im = Image.open(os.path.join(job, "work.jpg")).convert("RGBA")
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(lay); f = _font(max(12, im.width // 90))
    for g in list(E) + list(I):
        mk = Image.new("L", im.size, 0); md = ImageDraw.Draw(mk)
        md.polygon([tuple(p) for p in _tf(H, list(g.exterior.coords))], fill=80)
        for h in g.interiors:
            md.polygon([tuple(p) for p in _tf(H, list(h.coords))], fill=0)
        lay.paste(Image.new("RGBA", im.size, (40, 90, 230, 255)), (0, 0), mk)
    for k, (d, p0, p1, n, t) in enumerate(placed):
        for pl in K.door_geom(d, p0, p1, n, t):
            dr.line([tuple(p) for p in _tf(H, pl)], fill=(0, 170, 60, 255), width=3)
        c = _tf(H, [((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)])[0]; dr.text((c[0] + 4, c[1] + 4), f"{k + 1}", fill=(0, 130, 40, 255), font=f)
    Image.alpha_composite(im, lay).convert("RGB").save(os.path.join(job, "doors_check.jpg"), quality=90)
    return issues


def partitions_check(job):
    """The walls the model already has (from the rooms: blue) and the partitions read from the image (magenta, numbered),
    over work.jpg -> partitions_check.jpg, for the visual check in prompts/read-partitions.md."""
    import skeleton_stage
    out = json.load(open(os.path.join(job, "rooms.json"), encoding="utf-8"))
    E, I, _, _ = skeleton_stage.walls(out)
    P = json.load(open(os.path.join(job, "partitions_cm.json"), encoding="utf-8")) if os.path.exists(os.path.join(job, "partitions_cm.json")) else []
    if P:
        add, _, _ = skeleton_stage.add_partitions(E, I, P)
    else:
        add = []
    H = _H(job); im = Image.open(os.path.join(job, "work.jpg")).convert("RGBA")
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(lay); f = _font(max(12, im.width // 90))
    def fill(g, rgb, a_fill, a_line):  # a polygon with its holes (an exterior wall ring is one polygon with a hole)
        mk = Image.new("L", im.size, 0); md = ImageDraw.Draw(mk)
        md.polygon([tuple(p) for p in _tf(H, list(g.exterior.coords))], fill=a_fill)
        for h in g.interiors:
            md.polygon([tuple(p) for p in _tf(H, list(h.coords))], fill=0)
        lay.paste(Image.new("RGBA", im.size, rgb + (255,)), (0, 0), mk)
        for ring in [g.exterior] + list(g.interiors):
            dr.line([tuple(p) for p in _tf(H, list(ring.coords))], fill=rgb + (a_line,), width=2)
    for g in list(E) + list(I):
        fill(g, (40, 90, 230), 80, 200)
    for k, g in enumerate(add):
        fill(g, (230, 0, 160), 130, 255); Q = _tf(H, list(g.exterior.coords))
        c = np.mean(Q, axis=0); dr.text((c[0] + 4, c[1] - 14), str(k + 1), fill=(160, 0, 110, 255), font=f)
    p = os.path.join(job, "partitions_check.jpg")
    Image.alpha_composite(im, lay).convert("RGB").save(p, quality=90)
    return p


def _model_mask(dxf, shape, H, tol_px):
    import cv2, ezdxf
    m = np.zeros(shape, np.uint8); fm = np.zeros(shape, np.uint8)
    msp = ezdxf.readfile(dxf).modelspace()
    def seg(P, closed=False, fill=False):
        Q = np.round(_tf(H, [[float(p[0]), float(p[1])] for p in P])).astype(np.int32)
        if fill and len(Q) > 2:  # even-odd: an outer wall ring and its inner ring leave the rooms empty
            t = np.zeros(shape, np.uint8); cv2.fillPoly(t, [Q], 255); fm[:] ^= t
        cv2.polylines(m, [Q], closed, 255, 2)
    def add(e):
        t = e.dxftype()
        if t == "LWPOLYLINE":
            seg([p[:2] for p in e.get_points()], e.closed, e.dxf.layer.startswith("A-WALL") or e.dxf.layer == "A-COLS")
        elif t == "LINE":
            seg([e.dxf.start, e.dxf.end])
        elif t in ("ARC", "CIRCLE", "ELLIPSE"):
            seg([tuple(v) for v in e.flattening(2)])
        elif t == "HATCH":
            for p in e.paths:
                try:
                    seg([v[:2] for v in p.vertices], True, True)
                except Exception:
                    pass
    for e in msp:
        if e.dxftype() == "INSERT":
            for v in e.virtual_entities():
                add(v)
        elif e.dxftype() not in ("DIMENSION", "TEXT", "MTEXT") and not e.dxf.layer.startswith("A-ANNO"):
            add(e)
    k = 2 * tol_px + 1
    return cv2.dilate(m | fm, np.ones((k, k), np.uint8))


def coverage(job, dxf=None, min_cm=40, tol_cm=12):
    """Ink the drawing does not cover: long straight lines (>= min_cm) inside the outline that are farther than tol_cm
    from anything drawn, dimension chains left out. -> coverage_check.jpg (drawn = blue, uncovered = red, numbered)
    + coverage.json [{n, bbox_px, len_cm}]. The script only points; the reader decides from a crop (SKILL)."""
    import cv2
    from shapely.geometry import Polygon
    dxf = dxf or os.path.join(job, "draw", "work.dxf")
    H = _H(job)
    g = winio.imread(os.path.join(job, "work.jpg"), cv2.IMREAD_GRAYSCALE)
    out = json.load(open(os.path.join(job, "rooms.json"), encoding="utf-8"))
    # px per cm from the homography (mean of two unit steps)
    o, x, y = _tf(H, [[0, 0], [100, 0], [0, 100]])
    s = (np.hypot(x[0] - o[0], x[1] - o[1]) + np.hypot(y[0] - o[0], y[1] - o[1])) / 200
    L, tol = max(8, int(min_cm * s)), max(2, int(tol_cm * s))
    _, ink = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    lines = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, L), np.uint8)) | cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((L, 1), np.uint8))
    # inside the outline (+ the exterior wall band); dimension chains outside it are not drawing content
    V = [v["xy"] if isinstance(v, dict) else v for v in out.get("vertices", [])] or None
    inside = np.zeros_like(g)
    poly = Polygon(V).buffer(5, join_style=2) if V else None
    if poly is not None:
        cv2.fillPoly(inside, [np.round(_tf(H, list(poly.exterior.coords))).astype(np.int32)], 255)
    mm = _model_mask(dxf, g.shape, H, tol)
    # dimension chains (read in stage 0) are not drawing content: mask a band around each chain line
    cp = os.path.join(job, "chains.json")
    if os.path.exists(cp):
        for c in json.load(open(cp, encoding="utf-8")).get("chains", []):
            a = c.get("at_px")
            if a is None: continue
            if c.get("axis") == "x": mm[max(0, a - tol - 2):a + tol + 3, :] = 255
            else: mm[:, max(0, a - tol - 2):a + tol + 3] = 255
    un = lines & ~mm & inside
    n, lab, st, _ = cv2.connectedComponentsWithStats(un, 8)
    C = []
    for i in range(1, n):
        x0, y0, w, h, a = st[i]
        if max(w, h) >= L:
            C.append({"n": len(C) + 1, "bbox_px": [int(x0), int(y0), int(x0 + w), int(y0 + h)], "len_cm": round(max(w, h) / s)})
    im = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
    im[mm > 0] = (0.6 * im[mm > 0] + 0.4 * np.array([230, 90, 40])).astype(np.uint8)
    im[un > 0] = (0, 0, 255)
    for c in C:
        x0, y0, x1, y1 = c["bbox_px"]
        cv2.rectangle(im, (x0 - 3, y0 - 3), (x1 + 3, y1 + 3), (0, 0, 255), 1)
        cv2.putText(im, str(c["n"]), (x1 + 4, y0 + 8), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 200), 1)
    p = os.path.join(job, "coverage_check.jpg"); winio.imwrite(p, im)
    with open(os.path.join(job, "coverage.json"), "w", encoding="utf-8") as f:
        json.dump(C, f, ensure_ascii=False)
    return C, p



if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    a = sys.argv[1:]
    if a[0] == "prep":
        rot = int(a[a.index("--rot") + 1]) if "--rot" in a else 0
        print(json.dumps(prep(a[1], a[2], rot)))
    elif a[0] == "crop":
        k = int(a[a.index("--k") + 1]) if "--k" in a else 3
        print(crop(a[1], a[2], *map(float, a[3:7]), k=k))
    elif a[0] == "check":
        E, Wn = check(json.load(open(a[1], encoding="utf-8")))
        for e in E: print("ERROR", e)
        for w in Wn: print("WARN", w)
        sys.exit(1 if E else 0)
    elif a[0] == "solve":
        prev = next((x.split("=", 1)[1] for x in a[2:] if x.startswith("--prev=")), None)
        ans = answers_from(json.load(open(prev, encoding="utf-8"))) if prev else None
        if ans:   # what the client typed and picked in the tool, kept beside the model it was solved with
            json.dump(ans, open(os.path.join(a[1], "answers.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("answers", ans["vals"])
        o = solve(a[1], ans)
        print("rooms", len(o["rooms"]), "maxres", o["maxres"], "questions", len(o["questions"]))
        for r in o["rooms"]: print(r["id"], r["name"], r["w"], "x", r["h"], r["area"])
        print(overlay(a[1]))
    elif a[0] == "coverage":
        C, p = coverage(a[1]); [print("CANDIDATE", c["n"], c["bbox_px"], c["len_cm"], "cm") for c in C]; print(p)
    elif a[0] == "drawing-check":
        print(drawing_check(a[1]))
    elif a[0] == "extras":
        for n in ("columns", "wall_view", "furniture", "kitchen", "balconies"):
            if os.path.exists(os.path.join(a[1], n + ".json")):
                extras_cm(a[1], n)
        print(extras_check(a[1]))
    elif a[0] == "fixtures":
        fixtures_cm(a[1]); [print("WARN", w) for w in fixtures_check(a[1])]; print(os.path.join(a[1], "fixtures_check.jpg"))
    elif a[0] == "stairs":
        stairs_cm(a[1]); print(stairs_check(a[1]))
    elif a[0] == "doors-int":
        print(len(doors_int_cm(a[1])), "doors"); [print("WARN", w) for w in doors_check(a[1])]; print(os.path.join(a[1], "doors_check.jpg"))
    elif a[0] == "partitions":
        print(len(partitions_cm(a[1])), "partitions"); print(partitions_check(a[1]))
    elif a[0] == "partitions-check":
        print(partitions_check(a[1]))
    elif a[0] == "openings-check":
        for w in openings_check(a[1]): print("WARN", w)
    elif a[0] == "overlay":
        print(overlay(a[1]))
    elif a[0] == "edges":
        pc = next((float(x.split("=", 1)[1]) for x in a[2:] if x.startswith("--pad-cm=")), EDGE_PAD_CM)
        for e in edges(a[1], pad_cm=pc): print("edge", e["edge"], e["len"], "cm", e["a_px"], "->", e["b_px"])
    elif a[0] == "openings":
        for o in openings_cm(a[1]): print(o)
