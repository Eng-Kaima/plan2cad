"""Stage 3 / partial-height walls (A-WALL-PRHT): balcony parapets + dividers, laundry screens.
usage: python wall_view_stage.py <report.json> <stage3_dir>"""
import json, sys
from pathlib import Path
import numpy as np
import ezdxf
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
import assemble
from openings_stage import INST, end_wall_frame, strip_rect, niche_geom

PARAPET = 15        # top: written (X-T 15 … 15); bottom: assumed the same
DIVIDER = 20        # written (X-T …20…)
SCREEN = 10         # laundry screen: default (blocks on the image, not measured)


def run(report, od):
    U = report["fit"]["unknowns"]; Ytop = U["Ytop"]
    model = json.load(open(od / "model.json", encoding="utf-8"))
    bal = {b["id"]: b for b in model["categories"]["slab"]["balconies"]}
    doc = ezdxf.readfile(od / "work.dxf"); msp = doc.modelspace()
    solids = unary_union([Polygon([p[:2] for p in e.get_points()]) for e in msp.query('LWPOLYLINE[layer=="A-WALL-EXTR" | layer=="A-COLS"]')])
    items = []
    for iid, (rot, pf, pt) in INST.items():
        P = lambda g: Polygon(assemble.place(np.array(g.exterior.coords), rot, pf, pt))
        # top pair: outline [-364,364] x [Ytop, Ytop+depth]; parapet on 3 sides + divider on the axis
        tl = np.array(bal[f"{iid}-top-left"]["rect"]); depth = tl[2][1] - Ytop
        outer = box(-364, Ytop, 364, Ytop + depth)
        band = outer.difference(box(-364 + PARAPET, Ytop - 1, 364 - PARAPET, Ytop + depth - PARAPET))
        div = box(-DIVIDER / 2, Ytop, DIVIDER / 2, Ytop + depth)
        items.append({"id": f"{iid}-top-parapet", "src": "written 15 / 20", "g": P(unary_union([band, div]))})
        # bottom balcony: parapet on 3 sides
        r = np.array(bal[f"{iid}-bottom"]["rect"]); x0, x1 = sorted((r[0][0], r[2][0])); d = -r[1][1]
        outer = box(x0, -d, x1, 0)
        band = outer.difference(box(x0 + PARAPET, -d + PARAPET, x1 - PARAPET, 1))
        items.append({"id": f"{iid}-bottom-parapet", "src": "15 assumed (as the top balconies)", "g": P(band)})
        # laundry screen across the niche opening on the facade line
        side = {"L": -1, "R": 1}.get(iid)
        if side:
            B, dvec, n = end_wall_frame(U, side)
            nz = niche_geom(U, side); g = Polygon(strip_rect(B, dvec, n, nz["s0"], nz["s1"], 0, SCREEN))
            items.append({"id": f"{iid}-laundry-screen", "src": "screen 10 default" + (" — right wing by mirror (dashed on the image)" if side > 0 else ""), "g": P(g)})
    for e in msp.query("*[layer=='A-WALL-PRHT']"):
        msp.delete_entity(e)
    ents = []
    for it in items:
        g = it["g"].difference(solids)
        g = g.buffer(0.2, join_style=2).buffer(-0.2, join_style=2).simplify(0.3)
        for part in getattr(g, "geoms", [g]):
            if part.area < 10:
                continue
            ents.append({"id": it["id"], "src": it["src"],
                         "handle": msp.add_lwpolyline(list(part.exterior.coords)[:-1], close=True, dxfattribs={"layer": "A-WALL-PRHT"}).dxf.handle})
    doc.saveas(od / "work.dxf")
    model["categories"]["wall_view"] = {"status": "ready", "entities": ents}
    json.dump(model, open(od / "model.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return ents


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    r = json.load(open(sys.argv[1], encoding="utf-8"))
    ents = run(r, Path(sys.argv[2])); print(len(ents), "pieces")
