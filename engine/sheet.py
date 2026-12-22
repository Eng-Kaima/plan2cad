"""The uploaded file as a sheet: its pages, what is drawn on each of them, and the crop of every plan.

A client's file is one image, or a PDF of one or more pages. A sheet may hold several floor plans next to sections and
elevations. Claude finds them on the page images this module makes (prompts/read-sheet.md) and writes sheet/sheet.json;
this module checks that reading, numbers the plans and writes the update of job.sheet as a file. The tool opens its
confirmation screen by job.sheet, so status and rev are written HERE and never typed by hand: send the file to the store
as it is: upload it as an asset and write {patch:{asset}} on plan2cad/job — the tool page writes it (SKILL.md, "עדכון דרך נכס").

usage: python sheet.py prep  <file> <job> [--rot=0|90|180|270]
       python sheet.py zoom  <job> <page> <x0> <y0> <x1> <y1> [--k=N]
       python sheet.py write <job> [--prev=<job.json>] [--out=<job>/out/<cmd_id>.json] [--result=TEXT]
       python sheet.py crop  <job> <plan id> [--no-deskew]

prep  -> <job>/sheet/page_<n>.jpg      the page at full resolution (a PDF page is rendered at 200 dpi; a page is kept at up to
                                       50 megapixels — a permit sheet is a long strip, so the limit is on the area, not on a side)
         <job>/sheet/view_<n>.jpg      the same page, long side <= 2400 px: the image the tool shows; every px below is in it
         <job>/sheet/overview_<n>.jpg  the view with a labelled grid (the image Claude reads)
         <job>/sheet/tile_<n>_<i>.jpg  only for a long, narrow page or a small one: enlarged, overlapping pieces of the page
                                       (TILE lines), their grid labelled in the same view pixels — the drawings are read on them
         <job>/sheet/pages.json
zoom  -> an enlarged crop of the full-resolution page, grid labelled in view pixels: to read a title, and to see whether
         the written dimensions of a plan can be read. Without --k the crop is at the file's own resolution (or larger,
         for a small crop); the ZOOM line says which — what is seen there is all that stage 0 will have
write -> reads <job>/sheet/sheet.json, checks it, draws <job>/sheet/check_<n>.jpg (CHECK lines), and writes the update of
         plan2cad/job: {"sheet": {"status": "ready", "rev", "pages", "items", "note", "selected": null, "confirmedAt": null}}
         as <job>/sheet/sheet_update.json and, with --out, as <job>/out/<cmd_id>.job.json, named in the result file as
         "job_file"; the result file also lists "sheet_views" — the images the session uploads (job.sheetViews = their asset ids)
crop  -> <job>/<plan id>/src.jpg (the plan with its dimension chains, at full resolution): the input of read_plan.py prep
         for that floor. A scan that is a little skewed (the walls DESKEW_MIN..DESKEW_MAX degrees off the axes) is
         straightened here, so the background image and every reading of the floor share one square image (a permit sheet
         scanned 0.9° off drifted 11 cm at the corners); the angle is in floor.json ("deskew_deg") and on the FLOOR line; <job>/<plan id> is the floor's own job folder from here on. And floor.json: id, n, name, and the
         kinds of the floor's files in the drive (store.plan_put) — "work_kind" / "final_kind": "work_2" -> work_2_v1.dxf;
         a file with ONE plan keeps the plain names ("work" -> work_v1.dxf)

sheet.json (the reading, pixels of view_<n>.jpg):
  {"items": [{"kind": "plan" | "section" | "elevation" | "other", "name": "<as written on the sheet>",
              "page": 1, "px": [x0, y0, x1, y1], "dims": "ok" | "unreadable"   <- plans only, after a zoom into the plan}, ...]}
  "dims": "unreadable" — no written dimension of the plan can be read (or it has none). The engine takes the scale and the
  outline from the written dimensions alone, so such a plan cannot be drawn: the tool shows it and does not let it be marked.
  plans in the order they are drawn, lowest floor first. "other" (title block, details, legends) is dropped."""
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

KINDS = ("plan", "section", "elevation", "other")
DEFAULT_NAME = {"plan": "תוכנית", "section": "חתך", "elevation": "חזית"}
VIEW_SIDE, PDF_DPI, MAX_PAGES = 2400, 200, 12
FULL_PIXELS, FULL_SIDE = 50_000_000, 30000   # the full-resolution page: by area — a strip of 25000 x 2000 px keeps its detail
Image.MAX_IMAGE_PIXELS = 400_000_000         # a scanned strip is larger than PIL's default guard; it is reduced right after loading
TILE_FROM, SMALL_SIDE, TILE_ASPECT, TILE_SIDE = 2.6, 1500, 1.8, 2000   # when a page is read on enlarged tiles, and their shape
LOW_RES = 600      # px across a plan in the file: below it the written dimensions cannot be read
MIN_SIDE = 0.02    # of the page's long side: anything smaller is not a drawing
OUTSIDE = 0.05     # a frame may leave the page by this share of its own size (a hand-drawn frame is not exact)
MARGIN = 0.04      # added around a plan's frame when it is cropped
DESKEW_MIN, DESKEW_MAX = 0.2, 5.0   # degrees: below — nothing to fix; above — not a skewed scan (a slanted wall, or a 90° turn)


def _sd(job):
    d = os.path.join(job, "sheet")
    os.makedirs(d, exist_ok=True)
    return d


def _dump(obj, path):
    """write next to the file and replace it only after the dump succeeded"""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _is_pdf(path):
    with open(path, "rb") as f:
        return f.read(5) == b"%PDF-"


def _full_scale(w, h, base=1.0):
    """how much a page of w x h (points for a PDF with base = dpi/72, pixels for an image) is scaled to its full-resolution
    image: never above `base`, and within the limits on the area and on the long side"""
    return min(base, FULL_SIDE / max(w, h), math.sqrt(FULL_PIXELS / (w * h)))


def _pages(path):
    """the pages of the file as RGB images at full resolution, and how many pages were left out"""
    if _is_pdf(path):
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(path)
        out = []
        for i in range(min(len(pdf), MAX_PAGES)):
            page = pdf[i]
            w, h = page.get_size()  # points
            out.append(page.render(scale=_full_scale(w, h, PDF_DPI / 72)).to_pil().convert("RGB"))
        return out, max(0, len(pdf) - MAX_PAGES)
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    s = _full_scale(*im.size)
    if s < 1:
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    return [im], 0


def _tiles(job, n, full, v, s):
    """A long, narrow page (a permit strip) or a small one cannot be read on one overview: enlarged, overlapping pieces of it,
    cut from the full-resolution page, with the grid labelled in view pixels. -> [{"i", "px": view box, "file"}]"""
    import read_plan as rp
    W, H = v.size
    wide = W >= H
    L, S = (W, H) if wide else (H, W)
    if L / S <= TILE_FROM and L >= SMALL_SIDE:
        return []
    tl = L if L / S <= TILE_FROM else min(L, round(S * TILE_ASPECT))   # a tile's length along the long side, view px
    cnt = 1 if tl >= L else math.ceil((L - tl) / (tl * 0.85)) + 1      # neighbours share at least 15%: a drawing cut by one is whole in the next
    step = (L - tl) / (cnt - 1) if cnt > 1 else 0
    out = []
    for i in range(cnt):
        a = round(i * step); b = min(L, a + tl)
        box = [a, 0, b, S] if wide else [0, a, S, b]
        k = min(6.0, TILE_SIDE / max(b - a, S))
        k = int(k) if k >= 2 else round(k, 2)   # a whole factor only from 2 up: 1.98 cut to 1 left a real permit strip (2400 x 560 in the view) with tiles that enlarged nothing
        c = full.crop(tuple(round(x / s) for x in box)).resize((round((box[2] - box[0]) * k), round((box[3] - box[1]) * k)), Image.LANCZOS)
        g = 10 if k >= 4 else 25 if k >= 2 else 50
        c = rp.grid(c, step=g, label_every=50 if g == 10 else 100, scale=k, x0=box[0], y0=box[1])
        f = os.path.join(_sd(job), f"tile_{n}_{i + 1}.jpg")
        c.save(f, quality=88)
        out.append({"i": i + 1, "px": box, "file": f})
    return out


def prep(path, job, rot=0):
    import read_plan as rp
    sd = _sd(job)
    ims, skipped = _pages(path)
    P = []
    for n, im in enumerate(ims, 1):
        if rot:
            im = im.rotate(rot, expand=True)
        im.save(os.path.join(sd, f"page_{n}.jpg"), quality=95)
        s = min(1.0, VIEW_SIDE / max(im.size))
        v = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS) if s < 1 else im
        v.save(os.path.join(sd, f"view_{n}.jpg"), quality=88)
        rp.grid(v, step=50, label_every=100, scale=1.0).save(os.path.join(sd, f"overview_{n}.jpg"), quality=88)
        sc = v.width / im.width
        P.append({"n": n, "w": v.width, "h": v.height, "full_w": im.width, "full_h": im.height, "scale": round(sc, 6), "tiles": _tiles(job, n, im, v, sc)})
    doc = {"file": os.path.abspath(path), "rot": rot, "pages": P, "skipped_pages": skipped}
    _dump(doc, os.path.join(sd, "pages.json"))
    return doc


def _load_pages(job):
    return json.load(open(os.path.join(job, "sheet", "pages.json"), encoding="utf-8"))["pages"]


def zoom(job, page, x0, y0, x1, y1, k=None, info=None):
    """an enlarged crop taken from the full-resolution page; the grid labels are view pixels. Without k: the file's own
    resolution, at least 3x the view and large enough to look at, within 2400 px. info (a dict) gets k and "real" —
    whether the crop shows the file's own pixels or is enlarged beyond them"""
    import read_plan as rp
    p = next(q for q in _load_pages(job) if q["n"] == int(page))
    x0, y0 = max(0, int(x0)), max(0, int(y0)); x1, y1 = min(p["w"], int(x1)), min(p["h"], int(y1))
    full = Image.open(os.path.join(job, "sheet", f"page_{p['n']}.jpg"))
    s = p["scale"]; side = max(x1 - x0, y1 - y0, 1)
    if not k:
        k = min(max(1 / s, 3, 1200 / side), 2400 / side, 12)
        k = int(k) if k >= 2 else max(1.0, round(k, 2))
    c = full.crop((round(x0 / s), round(y0 / s), round(x1 / s), round(y1 / s))).resize((round((x1 - x0) * k), round((y1 - y0) * k)), Image.LANCZOS)
    g = 10 if k >= 3 else 25 if k >= 1.5 else 50
    c = rp.grid(c, step=g, label_every=50 if g == 10 else 100, scale=k, x0=x0, y0=y0)
    zd = os.path.join(job, "sheet", "zoom"); os.makedirs(zd, exist_ok=True)
    out = os.path.join(zd, f"p{p['n']}_{x0}_{y0}.jpg")
    c.save(out, quality=90)
    if info is not None:
        info.update(k=k, real=k <= 1.05 / s)
    return out


def _iou(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    i = w * h
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def check_reading(doc, pages):
    """-> (items as the tool takes them, errors, warnings). An error means the reading must be fixed; nothing is written."""
    E, W, items = [], [], []
    by = {p["n"]: p for p in pages}
    counts = {"plan": 0, "section": 0, "elevation": 0}
    for i, it in enumerate(doc.get("items") or []):
        kind, tag = it.get("kind"), f"items[{i}]"
        if kind not in KINDS:
            E.append(f"{tag}: kind {kind!r} — one of {', '.join(KINDS)}"); continue
        if kind == "other":
            continue
        pg = by.get(int(it.get("page") or 1))
        if not pg:
            E.append(f"{tag}: page {it.get('page')!r} is not in the file ({len(pages)} pages)"); continue
        px = it.get("px")
        if not (isinstance(px, (list, tuple)) and len(px) == 4 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in px)):
            E.append(f"{tag}: px must be [x0, y0, x1, y1]"); continue
        x0, x1 = sorted((float(px[0]), float(px[2]))); y0, y1 = sorted((float(px[1]), float(px[3])))
        w, h = x1 - x0, y1 - y0
        if min(w, h) < MIN_SIDE * max(pg["w"], pg["h"]):
            E.append(f"{tag}: the frame is {round(w)}x{round(h)} px — too small to be a drawing on a {pg['w']}x{pg['h']} page"); continue
        if x0 < -OUTSIDE * w or y0 < -OUTSIDE * h or x1 > pg["w"] + OUTSIDE * w or y1 > pg["h"] + OUTSIDE * h:
            E.append(f"{tag}: the frame leaves the page ({pg['w']}x{pg['h']} px) — px are pixels of view_{pg['n']}.jpg"); continue
        box = [round(max(0, x0)), round(max(0, y0)), round(min(pg["w"], x1)), round(min(pg["h"], y1))]
        across = max(box[2] - box[0], box[3] - box[1]) / (pg.get("scale") or 1)   # in the file's own pixels
        if kind == "plan" and it.get("dims") not in ("ok", "unreadable"):   # the script only points (lowres); whoever sees the image decides
            E.append(f"{tag}: \"dims\" is missing — zoom into the plan (sheet.py zoom {pg['n']} {' '.join(map(str, box))}) and write \"ok\" when written "
                     f"dimension values can be read there, \"unreadable\" when none can"
                     + (f". The plan is only {round(across)} px across in the file" if across < LOW_RES else "")); continue
        counts[kind] += 1
        name = str(it.get("name") or "").strip()
        if not name:
            name = DEFAULT_NAME[kind] + (f" {counts[kind]}" if kind == "plan" else "")
            W.append(f"{tag}: no name written on the sheet — shown as \"{name}\"")
        rec = {"id": f"{kind[0]}{counts[kind]}", "kind": kind, "name": name, "page": pg["n"], "px": box}
        if kind == "plan":
            rec["n"] = counts["plan"]
            if across < LOW_RES:
                rec["lowres"] = True
            if it["dims"] == "unreadable":
                rec["unreadable"] = True
                W.append(f"{tag}: no written dimension can be read — the tool shows the plan and does not let the client mark it; "
                         f"a scan at a higher resolution is needed")
        items.append(rec)
    P = [x for x in items if x["kind"] == "plan"]
    for a in range(len(P)):
        for b in range(a + 1, len(P)):
            if P[a]["page"] == P[b]["page"] and _iou(P[a]["px"], P[b]["px"]) > 0.3:
                E.append(f"plans {P[a]['id']} and {P[b]['id']} cover the same area — one plan was framed twice, or two frames must be separated")
    if not P and not E:
        W.append("no floor plan was found in the file")
    elif P and all(x.get("unreadable") for x in P) and not E:
        W.append("no plan in the file can be read — the tool asks the client for a better scan")
    return items, E, W


def check_images(job, pages, items):
    out = []
    for p in pages:
        im = Image.open(os.path.join(job, "sheet", f"view_{p['n']}.jpg")).convert("RGB")
        d = ImageDraw.Draw(im)
        for it in (x for x in items if x["page"] == p["n"]):
            plan = it["kind"] == "plan"
            col = (14, 165, 233) if plan else (120, 120, 120)
            d.rectangle(it["px"], outline=col, width=4 if plan else 2)
            d.text((it["px"][0] + 6, it["px"][1] + 6), it["id"], fill=col)
        f = os.path.join(job, "sheet", f"check_{p['n']}.jpg")
        im.save(f, quality=85); out.append(f)
    return out


def _prev_rev(path):
    if not path or not os.path.exists(path):
        return 0
    d = json.load(open(path, encoding="utf-8"))
    return int(((d.get("sheet") if "sheet" in d else d) or {}).get("rev") or 0)


def patch(items, pages, warnings, rev):
    """fields of plan2cad/job to set. The store merges nested objects, so what an earlier confirmation left
    (selected, confirmedAt) is replaced explicitly — null replaces a field, arrays are replaced whole."""
    return {"sheet": {"status": "ready", "rev": rev, "pages": [{"n": p["n"], "w": p["w"], "h": p["h"]} for p in pages],
                      "items": items, "note": "; ".join(warnings), "selected": None, "confirmedAt": None}}


def write(job, prev=None, out=None, result=None):
    pages = _load_pages(job)
    doc = json.load(open(os.path.join(job, "sheet", "sheet.json"), encoding="utf-8"))
    items, E, W = check_reading(doc, pages)
    if E:
        raise SystemExit("sheet.json — fix and run again:\n" + "\n".join("ERROR " + e for e in E))
    upd = patch(items, pages, W, _prev_rev(prev) + 1)
    _dump(upd, os.path.join(job, "sheet", "sheet_update.json"))
    checks = check_images(job, pages, items)
    jf = os.path.join(job, "sheet", "sheet_update.json")
    if out:
        res = {"result": "", "job": {}, "stages": {}, "previews": {}, "work_dxf": None, "bg": None}
        if os.path.exists(out):
            res.update(json.load(open(out, encoding="utf-8")))
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        jf = os.path.splitext(out)[0] + ".job.json"
        _dump(upd, jf)
        res.update(job_file=jf, sheet_views=[os.path.join(job, "sheet", f"view_{p['n']}.jpg") for p in pages], check=checks, warnings=W)
        if result is not None:
            res["result"] = result
        _dump(res, out)
    for c in checks:
        print("CHECK", c)
    for w in W:
        print("WARN", w)
    n = sum(1 for x in items if x["kind"] == "plan")
    print("SHEET", "status=ready", f"rev={upd['sheet']['rev']}", f"plans={n}", f"sections_elevations={len(items) - n}", "job_file", jf)   # "other" items are not part of job.sheet
    if out:
        print("OUT", out)   # the result file that names the job_file: both were written
    return upd


def skew_angle(im, side=2000):
    """the scan's skew in degrees (PIL's rotate() by it straightens the image): the length-weighted median deviation from the
    nearest axis of the long straight lines (walls, dimension lines) — Hough on the edges. None when too few lines."""
    import cv2
    import numpy as np
    g = im.convert("L")
    s = min(1.0, side / max(g.size))
    if s < 1:
        g = g.resize((round(g.width * s), round(g.height * s)), Image.LANCZOS)
    a = np.asarray(g)
    e = cv2.Canny(a, 50, 150)
    L = cv2.HoughLinesP(e, 1, np.pi / 1800, threshold=80, minLineLength=max(60, int(0.08 * min(a.shape))), maxLineGap=4)
    if L is None:
        return None
    dev, w = [], []
    for x0, y0, x1, y1 in L.reshape(-1, 4).tolist():
        ang = math.degrees(math.atan2(y1 - y0, x1 - x0))
        d = (ang + 45) % 90 - 45            # off the nearest axis, image coordinates (y down)
        if abs(d) <= DESKEW_MAX + 1:
            dev.append(d); w.append(math.hypot(x1 - x0, y1 - y0))
    if len(dev) < 8:
        return None
    o = np.argsort(dev); c = np.cumsum(np.asarray(w)[o])
    return float(np.asarray(dev)[o][np.searchsorted(c, c[-1] / 2)])


def deskew(im):
    """-> (image, degrees it was turned by; 0 when it was left as it is)"""
    a = skew_angle(im)
    if a is None or not DESKEW_MIN <= abs(a) <= DESKEW_MAX:
        return im, 0.0
    return im.rotate(a, resample=Image.BICUBIC, expand=True, fillcolor=(255, 255, 255)), round(a, 3)


def crop(job, pid, straighten=True):
    """the plan at full resolution, with a margin, as the source image of its floor"""
    items = json.load(open(os.path.join(job, "sheet", "sheet_update.json"), encoding="utf-8"))["sheet"]["items"]
    it = next((x for x in items if x["id"] == pid and x["kind"] == "plan"), None)
    if not it:
        raise SystemExit(f"no plan {pid!r} in sheet/sheet_update.json — plans: {[x['id'] for x in items if x['kind'] == 'plan']}")
    if it.get("unreadable"):
        raise SystemExit(f"plan {pid!r} is marked unreadable (no written dimension can be read) — it is not drawn")
    p = next(q for q in _load_pages(job) if q["n"] == it["page"])
    x0, y0, x1, y1 = it["px"]; s = p["scale"]
    mx, my = MARGIN * (x1 - x0), MARGIN * (y1 - y0)
    box = [max(0, round((x0 - mx) / s)), max(0, round((y0 - my) / s)), min(p["full_w"], round((x1 + mx) / s)), min(p["full_h"], round((y1 + my) / s))]
    fd = os.path.join(job, pid); os.makedirs(fd, exist_ok=True)
    src = os.path.join(fd, "src.jpg")
    im = Image.open(os.path.join(job, "sheet", f"page_{p['n']}.jpg")).convert("RGB").crop(box)
    im, skew = deskew(im) if straighten else (im, 0.0)
    im.save(src, quality=95)
    many = sum(1 for x in items if x["kind"] == "plan") > 1
    kind = lambda base: f"{base}_{it['n']}" if many else base   # as store.floor_kind; the number is the one the client sees on the sheet
    _dump({"id": pid, "n": it["n"], "name": it["name"], "page": it["page"], "px_view": it["px"], "px_full": box, "deskew_deg": skew,
           "work_kind": kind("work"), "final_kind": kind("final")}, os.path.join(fd, "floor.json"))
    return src


def main(argv):
    pos = [a for a in argv if not a.startswith("--")]
    opt = {a[2:].split("=", 1)[0]: (a.split("=", 1)[1] if "=" in a else True) for a in argv if a.startswith("--")}
    s = lambda k: opt[k] if isinstance(opt.get(k), str) else None  # an option given without "=value" carries nothing
    cmd = pos[0] if pos else ""
    if cmd == "prep" and len(pos) == 3:
        d = prep(pos[1], pos[2], int(s("rot") or 0))
        for p in d["pages"]:
            print("PAGE", p["n"], f"view {p['w']}x{p['h']}", f"full {p['full_w']}x{p['full_h']}", os.path.join(pos[2], "sheet", f"overview_{p['n']}.jpg"))
            for t in p["tiles"]:
                print("TILE", p["n"], t["i"], f"view x {t['px'][0]}-{t['px'][2]} y {t['px'][1]}-{t['px'][3]}", t["file"])
        if d["skipped_pages"]:
            print("WARN", f"{d['skipped_pages']} pages after page {MAX_PAGES} were left out")
    elif cmd == "zoom" and len(pos) == 7:
        inf = {}; f = zoom(pos[1], pos[2], *map(float, pos[3:7]), k=float(s("k")) if s("k") else None, info=inf)
        print("ZOOM", f"k={inf['k']}", "the file's own resolution" if inf["real"] else "ENLARGED beyond the file's resolution — there is no more detail than this", f)
    elif cmd == "write" and len(pos) == 2:
        write(pos[1], prev=s("prev"), out=s("out"), result=s("result"))
    elif cmd == "crop" and len(pos) == 3:
        src = crop(pos[1], pos[2], straighten=not opt.get("no-deskew")); fl = json.load(open(os.path.join(os.path.dirname(src), "floor.json"), encoding="utf-8"))
        print("FLOOR", fl["id"], f"n={fl['n']}", f"work_kind={fl['work_kind']}", f"final_kind={fl['final_kind']}", f"deskew={fl['deskew_deg']}", "src", src)
    else:
        print(__doc__); return 64
    return 0


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    sys.exit(main(sys.argv[1:]))
