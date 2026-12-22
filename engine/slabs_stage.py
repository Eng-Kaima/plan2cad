"""Stage 3 / floor slab + balconies (A-FLOR-OTLN). usage: python slabs_stage.py <outline.json> <report.json> <source.jpg> <stage3_dir>"""
import json, sys
import fonts
from pathlib import Path
import numpy as np
import ezdxf
from PIL import Image, ImageDraw, ImageFont
import geom, assemble

THETA = 27.0
INST = {"M": (0, [0, 0], [0, 0]), "L": (-THETA, [843, 0], [-843, 0]), "R": (THETA, [-843, 0], [843, 0])}
TOP_DEPTH = 190          # measured 192-195 on the centre balcony; a partly readable "190" on the right wing (likely)
BOT = {"x": (157, 632), "depth": 295}  # measured: M 157..632 x 295-304; wings mirror (-632..-157), 285-295


def balconies(Ytop):
    out = []
    for iid in ("L", "M", "R"):
        for side, (x0, x1) in (("left", (-364, 0)), ("right", (0, 364))):
            out.append({"id": f"{iid}-top-{side}", "inst": iid, "rect": [[x0, Ytop], [x1, Ytop], [x1, Ytop + TOP_DEPTH], [x0, Ytop + TOP_DEPTH]],
                        "src": {"width": "written (X-T 364+364)", "depth": f"measured {TOP_DEPTH} (192-195 px-based; '190' partly readable)"}})
        x0, x1 = BOT["x"]
        if iid != "M":
            x0, x1 = -x1, -x0  # wings: under the left apartment (218, 238); centre: under 229
        d = BOT["depth"]
        out.append({"id": f"{iid}-bottom", "inst": iid, "rect": [[x0, 0], [x0, -d], [x1, -d], [x1, 0]],
                    "src": {"width": "measured 475", "depth": f"measured {d} (written 265/245 likely = tiled area, not the slab edge)"}})
    for b in out:
        rot, pf, pt = INST[b["inst"]]
        b["poly"] = np.round(assemble.place(np.array(b["rect"], float), rot, pf, pt), 1).tolist()
    return out


def hatch_share(img, Hinv, poly):
    """share of dark pixels inside the polygon on the image (tiles -> high)."""
    P = [tuple(p) for p in geom.apply_h(Hinv, poly).tolist()]
    m = Image.new("L", (img.width, img.height), 0); ImageDraw.Draw(m).polygon(P, fill=255)
    a = np.asarray(img, float); mk = np.asarray(m) > 0
    if mk.sum() == 0:
        return 0.0
    v = a[mk]; return float((v < np.percentile(a, 60) - 40).mean())


def run(outline, report, src, od):
    U = report["fit"]["unknowns"]; Hinv = np.linalg.inv(np.array(report["fit"]["H"]))
    V = np.array(outline["vertices"], float)
    bs = balconies(U["Ytop"])
    img = Image.open(src).convert("L")
    for b in bs:
        b["hatch"] = round(hatch_share(img, Hinv, b["poly"]), 3)
    doc = ezdxf.readfile(od / "work.dxf"); msp = doc.modelspace()
    for e in msp.query("*[layer=='A-FLOR-OTLN']"):
        msp.delete_entity(e)
    ents = [{"handle": msp.add_lwpolyline([tuple(p) for p in V], close=True, dxfattribs={"layer": "A-FLOR-OTLN"}).dxf.handle, "kind": "slab"}]
    for b in bs:
        ents.append({"handle": msp.add_lwpolyline([tuple(p) for p in b["poly"]], close=True, dxfattribs={"layer": "A-FLOR-OTLN"}).dxf.handle,
                     "kind": "balcony", "id": b["id"]})
    doc.saveas(od / "work.dxf")
    model = json.load(open(od / "model.json", encoding="utf-8"))
    model["categories"]["slab"] = {"status": "ready", "entities": ents, "balconies": bs}
    json.dump(model, open(od / "model.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    preview(V, json.load(open(od / "walls.json", encoding="utf-8"))["inner"], bs, Hinv, src, od)
    return bs


def preview(V, inner, bs, Hinv, src, od):
    f = fonts.font(20)
    allp = np.vstack([V] + [np.array(b["poly"]) for b in bs]); mn, mx = allp.min(0), allp.max(0)
    W, pad = 1800, 70; sc = (W - 2 * pad) / (mx - mn)[0]; Hh = int((mx - mn)[1] * sc + 2 * pad)
    S = lambda p: (pad + (p[0] - mn[0]) * sc, pad + (mx[1] - p[1]) * sc)
    a = Image.new("RGB", (W, Hh), "white"); d = ImageDraw.Draw(a)
    ring = [S(p) for p in V]; d.polygon(ring, fill=(235, 238, 242), outline=(84, 84, 84))
    d.polygon([S(p) for p in inner], outline=(190, 190, 190))
    for b in bs:
        P = [S(p) for p in b["poly"]]; d.polygon(P, fill=(214, 230, 245), outline=(31, 95, 168))
        c = np.mean(P, 0); d.text(tuple(c), b["id"], fill=(31, 95, 168), font=f, anchor="mm")
    d.line(ring + [ring[0]], fill=(84, 84, 84), width=3)
    a.save(od / "slab_plan.jpg", quality=85)
    b2 = Image.open(src).convert("RGB"); d2 = ImageDraw.Draw(b2)
    P = [tuple(p) for p in geom.apply_h(Hinv, V).tolist()]; d2.line(P + [P[0]], fill=(120, 120, 120), width=2)
    for b in bs:
        Q = [tuple(p) for p in geom.apply_h(Hinv, b["poly"]).tolist()]; d2.line(Q + [Q[0]], fill=(0, 90, 220), width=3)
    b2.save(od / "slab_overlay.jpg", quality=85)


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    o = json.load(open(sys.argv[1], encoding="utf-8")); r = json.load(open(sys.argv[2], encoding="utf-8"))
    for b in run(o, r, sys.argv[3], Path(sys.argv[4])):
        print(b["id"], b["hatch"])
