"""Stage 3 / interior partitions (A-WALL-INTR) — centre module first.
Centrelines in module coords, read on the straightened image (engine/straighten.py) or from written chains.
usage: python partitions_stage.py <report.json> <stage3_dir> [instances, default M]"""
import json, math, sys
from pathlib import Path
import numpy as np
import ezdxf
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union
import assemble
from openings_stage import INST


def walls_left(U):
    Yk = U["Yk"]; Ytop = U["Ytop"]
    xK = 843 - Yk * math.tan(math.radians(13.5)); sl = (843 - xK) / Yk
    W = [  # (points, thickness, source)
        # shared slanted wall, interrupted by the patio (light well) between the kitchen and the pantry, y 525..840
        ([(-843, 0), (-843 + 476 * sl, 476)], 20, "module boundary (approved contour), below the patio"),
        ([(-843 + 840 * sl, 840), (-xK, Yk)], 20, "module boundary (approved contour), above the patio"),
        ([(-610, 476), (-780, 476)], 20, "patio bottom wall, measured y≈476 (the line at 525 is a dimension line) — fixed per Yaakov"),
        ([(-680, 845), (-460, 812), (-420, 800)], 10, "kitchen bottom wall / patio top, measured; kitchen-pantry opening cut in the doors stage"),
        ([(-293.5, 25), (-293.5, 367)], 7, "written M-BED 280|7"),
        ([(-506.5, 25), (-506.5, 367)], 7, "written M-BED 206|7"),
        ([(-800, 367), (-213, 367)], 10, "default 10; top of the six bedrooms at y=367 (per Yaakov); stops at x=-213 — niche"),
        ([(-213, 367), (-213, 453), (-140, 453)], 10, "measured, default 10"),
        ([(-140, 436), (-140, 905), (0, 905)], 15, "measured 17 -> 15 (stair core)"),
        ([(-140, 436), (0, 436)], 15, "measured (landing)"),
        ([(-610, 367), (-610, 830)], 20, "measured ~23 -> 20; pantry/WC side of the patio (window to the patio in it)"),
        ([(-610, 641), (-369, 641), (-369, 470), (-610, 470)], 10, "measured, default 10 (WC)"),
        ([(-333.5, Yk - 20), (-333.5, 880), (-420, 790), (-420, 641)], 10, "M-KIT 185|7 + measured; the 90 opening at y 909..993 is cut in the interior-doors stage"),
    ]
    return W


def module_zone(U):
    Yk, Ytop = U["Yk"], U["Ytop"]; xK = 843 - Yk * math.tan(math.radians(13.5))
    return Polygon([(-843, 0), (843, 0), (xK, Yk), (xK, Ytop), (-xK, Ytop), (-xK, Yk)]).buffer(10, join_style=2)


def module_walls(U):
    out = []
    for pts, t, src in walls_left(U):
        out.append({"pts": pts, "t": t, "src": src, "side": "L"})
        out.append({"pts": [(-x, y) for x, y in pts], "t": t, "src": src, "side": "R"})
    out.append({"pts": [(0, 25), (0, 436)], "t": 20, "src": "written 20 (party wall)", "side": "C"})
    out.append({"pts": [(0, 905), (0, U["Ytop"] - 35)], "t": 20, "src": "written 20 (party wall)", "side": "C"})
    return out


DOOR_GAPS = [((-140, 473), (-140, 548)), ((140, 473), (140, 548))]  # approved entrance doors (revised position)


def run(report, od, insts=("M",)):
    U = report["fit"]["unknowns"]
    doc = ezdxf.readfile(od / "work.dxf"); msp = doc.modelspace()
    V = np.array(json.load(open(od.parent / "stage2" / "outline.json", encoding="utf-8"))["vertices"])
    taken = unary_union([Polygon([p[:2] for p in e.get_points()]) for e in msp.query('LWPOLYLINE[layer=="A-WALL-EXTR" | layer=="A-COLS"]')])
    shapes, recs = [], []
    for iid in insts:
        rot, pf, pt = INST[iid]
        for w in module_walls(U):
            outer = {"L": "L", "R": "R"}.get(iid)  # a wing's outer side is the end facade: no shared wall there
            if outer and w["side"] == outer and "module boundary" in w["src"]:
                continue
            g = LineString(w["pts"]).buffer(w["t"] / 2, cap_style=2, join_style=2, mitre_limit=5)
            g = g.intersection(module_zone(U))  # no wall of this module pokes past the shared slanted walls
            g = Polygon(assemble.place(np.array(g.exterior.coords), rot, pf, pt))
            if g.is_empty:
                continue
            shapes.append(g); recs.append({**w, "inst": iid})
        for a, b in DOOR_GAPS:
            gap = LineString([a, b]).buffer(12, cap_style=2)
            shapes = [s.difference(Polygon(assemble.place(np.array(gap.exterior.coords), rot, pf, pt))) for s in shapes]
    U_ = unary_union(shapes).intersection(Polygon(V)).difference(taken)
    U_ = unary_union([g.buffer(0.2, join_style=2).buffer(-0.2, join_style=2) for g in getattr(U_, "geoms", [U_])]).simplify(1.5)
    for e in msp.query("*[layer=='A-WALL-INTR']"):
        msp.delete_entity(e)
    hs = []
    for part in getattr(U_, "geoms", [U_]):
        if part.area < 20:
            continue
        hs.append(msp.add_lwpolyline(list(part.exterior.coords)[:-1], close=True, dxfattribs={"layer": "A-WALL-INTR"}).dxf.handle)
        for hole in part.interiors:
            hs.append(msp.add_lwpolyline(list(hole.coords)[:-1], close=True, dxfattribs={"layer": "A-WALL-INTR"}).dxf.handle)
    # every centreline end must touch another wall, a column or an exterior wall (door gaps excepted)
    solid = unary_union([taken, U_])
    dangling = []
    for r, g in zip(recs, shapes):
        rot, pf, pt = INST[r["inst"]]
        if "module boundary" in r["src"]:
            cl = LineString(r["pts"])  # lies on the boundary: check its raw ends
        else:
            cl = LineString(r["pts"]).intersection(module_zone(U).buffer(-10, join_style=2))  # the centreline as clipped
            cl = max(getattr(cl, "geoms", [cl]), key=lambda x: x.length)
        if cl.is_empty or cl.length < 1:
            continue
        P = assemble.place(np.array(cl.coords, float), rot, pf, pt)
        for end, nxt in ((P[0], P[1]), (P[-1], P[-2])):
            u = (end - nxt) / np.linalg.norm(end - nxt)
            probe = LineString([end - u * 1, end + u * 3]).buffer(1)
            others = unary_union([taken] + [h for h in shapes if h is not g])
            if not probe.intersects(others):
                dangling.append({"inst": r["inst"], "end": np.round(end, 1).tolist(), "src": r["src"]})
    doc.saveas(od / "work.dxf")
    model = json.load(open(od / "model.json", encoding="utf-8"))
    model["dangling_wall_int"] = dangling
    print("dangling ends:", dangling)
    model["categories"]["wall_int"] = {"status": "ready", "instances": list(insts), "handles": hs,
                                       "walls": [{k: v for k, v in r.items()} for r in recs]}
    json.dump(model, open(od / "model.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return hs, recs


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    r = json.load(open(sys.argv[1], encoding="utf-8")); insts = tuple(sys.argv[3].split(",")) if len(sys.argv) > 3 else ("M",)
    hs, recs = run(r, Path(sys.argv[2]), insts); print(len(recs), "walls ->", len(hs), "outlines")
