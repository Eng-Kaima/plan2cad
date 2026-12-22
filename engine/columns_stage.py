"""Stage 3 / columns (A-COLS). usage: python columns_stage.py <outline.json> <report.json> <source.jpg> <stage3_dir>
Templates measured on the image (±3 cm/px) and snapped to 5 cm; positions in module coords, copied by the module transform."""
import json, math, sys
from pathlib import Path
import numpy as np
import ezdxf
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from shapely import affinity
import geom, assemble

THETA = 27.0
A = THETA / 2
INST = {"M": (0, [0, 0], [0, 0]), "L": (-THETA, [843, 0], [-843, 0]), "R": (THETA, [-843, 0], [843, 0])}


def _unit(v):
    v = np.asarray(v, float); return v / np.linalg.norm(v)


def _rot(v, deg):
    a = math.radians(deg); c, s_ = math.cos(a), math.sin(a)
    return np.array([v[0] * c - v[1] * s_, v[0] * s_ + v[1] * c])


# Shapes in a frame where v = 0 is the wall's outer face, +v points out of the building, u runs along the face.
# Sizes measured on the image (±3 cm/px), snapped to 5 cm; protrusion = the part with v > 0.
SHAPES = {
    "top-party": ("T", [(-35, 35, -35, 0), (-15, 15, 0, 15)]),     # bar in the 35 wall + nub 15 out (measured ~13)
    "kitchen":   ("T", [(-35, 35, -20, 0), (-15, 15, 0, 20)]),     # bar in the 20 wall + nub 20 out (measured ~20, centre module)
    "corner":    ("square", [(-17.5, 17.5, -15, 15)]),             # 35 x 30, 15 out (measured ~16)
    "bottom-party": ("rect", [(-12.5, 12.5, -25, 25)]),            # 25 x 50, 25 out (measured ~27)
    "pier":      ("rect", [(-15, 15, -35, 0)]),                    # 30 x 35, flush
}


def _place_shape(name, A, n):
    kind, rects = SHAPES[name]
    n = _unit(n); t = np.array([n[1], -n[0]])
    polys = [Polygon([A + u * t + v * n for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]) for u0, u1, v0, v1 in rects]
    g = unary_union(polys)
    return kind, np.array(g.exterior.coords[:-1])


def module_columns(U, shared_left, shared_right):
    Yk, Ytop = U["Yk"], U["Ytop"]
    xK = 843 - Yk * math.tan(math.radians(A))
    up, down = np.array([0, 1.0]), np.array([0, -1.0])
    slant_out_L = np.array([-math.cos(math.radians(A)), math.sin(math.radians(A))])  # outward normal of the left slanted wall
    slant_out_R = np.array([math.cos(math.radians(A)), math.sin(math.radians(A))])
    nK_L = _rot(up, -A) if shared_left else _unit(up + slant_out_L)
    nK_R = _rot(up, A) if shared_right else _unit(up + slant_out_R)
    nB_L = _rot(down, -A) if shared_left else _unit(down + slant_out_L)
    nB_R = _rot(down, A) if shared_right else _unit(down + slant_out_R)
    spec = [("top-party", "top-party", (0, Ytop), up),
            ("kitchen-L", "kitchen", (-xK, Yk), nK_L), ("kitchen-R", "kitchen", (xK, Yk), nK_R),
            ("corner-L", "corner", (-843, 0), nB_L), ("corner-R", "corner", (843, 0), nB_R),
            ("bottom-party", "bottom-party", (0, 0), down),
            ("pier-L", "pier", (-400, 0), down), ("pier-R", "pier", (400, 0), down)]
    out = []
    for cid, shape, A_, n in spec:
        kind, P = _place_shape(shape, np.array(A_, float), n)
        out.append({"cid": cid, "kind": kind, "shape": shape, "poly": P})
    return out


def dark_share(img, Hinv, poly):
    P = [tuple(p) for p in geom.apply_h(Hinv, poly).tolist()]
    m = Image.new("L", img.size, 0); ImageDraw.Draw(m).polygon(P, fill=255)
    a = np.asarray(img, float); mk = np.asarray(m) > 0
    return float((a[mk] < np.percentile(a, 60) - 40).mean()) if mk.any() else 0.0


def run(outline, report, src, od):
    U = report["fit"]["unknowns"]; Hinv = np.linalg.inv(np.array(report["fit"]["H"]))
    img = Image.open(src).convert("L")
    cols = []
    SHARED = {"M": (True, True), "L": (False, True), "R": (True, False)}
    for iid, (rot, pf, pt) in INST.items():
        for c in module_columns(U, *SHARED[iid]):
            P = assemble.place(c["poly"], rot, pf, pt)
            cols.append({"id": f"{iid}-{c['cid']}", "kind": c["kind"], "shape": c["shape"], "poly": P})
    # merge columns shared by two modules
    merged = []
    for c in cols:
        ctr = c["poly"].mean(0)
        dup = next((m for m in merged if np.linalg.norm(m["poly"].mean(0) - ctr) < 30), None)
        if dup:
            dup["also"] = dup.get("also", []) + [c["id"]]
        else:
            merged.append(c)
    # reviewed by eye on zoomed tiles (the dark-pixel share alone does not separate columns from wall lines)
    NOTES = {"L-corner-L": "cut off by the photo edge — assumed by mirror of R-corner-R",
             "L-kitchen-L": "outer corner: nub size copied from the centre module (not measured here)",
             "R-kitchen-R": "outer corner: nub size copied from the centre module (not measured here)",
             }
    for c in merged:
        c["dark"] = round(dark_share(img, Hinv, c["poly"]), 3)
        c["present"] = True
        if c["id"] in NOTES:
            c["note"] = NOTES[c["id"]]
    doc = ezdxf.readfile(od / "work.dxf"); msp = doc.modelspace()
    for e in msp.query("*[layer=='A-COLS']"):
        msp.delete_entity(e)
    ents = []
    for c in merged:
        if not c["present"]:
            continue
        pts = [tuple(map(float, p)) for p in c["poly"]]
        pl = msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-COLS"})
        h = msp.add_hatch(color=256, dxfattribs={"layer": "A-COLS"}); h.set_solid_fill(color=256); h.paths.add_polyline_path(pts, is_closed=True)
        ents.append({"handle": pl.dxf.handle, "hatch": h.dxf.handle, "id": c["id"], "kind": c["kind"]})
    doc.saveas(od / "work.dxf")
    model = json.load(open(od / "model.json", encoding="utf-8"))
    model["categories"]["column"] = {"status": "ready", "entities": ents,
                                     "candidates": [{k: (v.round(1).tolist() if k == "poly" else v) for k, v in c.items()} for c in merged]}
    json.dump(model, open(od / "model.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    preview(merged, outline, Hinv, src, od)
    return merged


def preview(cols, outline, Hinv, src, od):
    b = Image.open(src).convert("RGB"); d = ImageDraw.Draw(b)
    V = np.array(outline["vertices"]); P = [tuple(p) for p in geom.apply_h(Hinv, V).tolist()]
    d.line(P + [P[0]], fill=(150, 150, 150), width=1)
    for c in cols:
        Q = [tuple(p) for p in geom.apply_h(Hinv, c["poly"]).tolist()]
        d.polygon(Q, fill=(220, 0, 0) if c["present"] else None, outline=(220, 0, 0) if c["present"] else (255, 140, 0))
    b.save(od / "columns_overlay.jpg", quality=88)
    # zoomed crops around each column for review
    tiles = []
    for c in cols:
        q = geom.apply_h(Hinv, c["poly"]).mean(0); x, y = int(q[0]), int(q[1])
        t = b.crop((x - 30, y - 30, x + 30, y + 30)).resize((180, 180), Image.LANCZOS)
        ImageDraw.Draw(t).text((4, 2), c["id"], fill=(0, 0, 160))
        tiles.append(t)
    cols_n = 6; rows = math.ceil(len(tiles) / cols_n)
    sheet = Image.new("RGB", (cols_n * 182, rows * 182), "white")
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols_n) * 182, (i // cols_n) * 182))
    sheet.save(od / "columns_tiles.jpg", quality=88)


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    o = json.load(open(sys.argv[1], encoding="utf-8")); r = json.load(open(sys.argv[2], encoding="utf-8"))
    for c in run(o, r, sys.argv[3], Path(sys.argv[4])):
        print(c["id"], c["kind"], c["dark"], c["present"], c.get("also", ""))
