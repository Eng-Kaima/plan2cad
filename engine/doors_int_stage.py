"""Stage 3 / interior doors (A-DOOR-INTR): openings cut in the partitions + door symbols; room-access check.
Doors are defined in the centre unit (left apartment; the right one by mirror) and copied with the module transform.
usage: python doors_int_stage.py <outline.json> <report.json> <stage3_dir> [instances, default M]"""
import json, math, sys
from pathlib import Path
import numpy as np
import ezdxf
from shapely.geometry import Polygon, LineString, box, Point
from shapely.ops import unary_union
import assemble
from openings_stage import INST
from doors_stage import hinged

# (id, wall axis 'h' (along x) or 'v' (along y), wall coord, jamb a, jamb b, wall thickness, hinge jamb 'a'|'b', swing sign (+1 = +y / +x), kind, source)
DOORS_LEFT = [
    ("bed-242",   "h", 367, -595, -515, 10, "b", -1, "hinged", "chain y≈400: 80 (positions measured on the straightened image)"),
    ("half-room", "h", 367, -500, -420, 10, "a", -1, "hinged", "chain y≈400: 80"),
    ("bed-280",   "h", 367, -287, -207, 10, "a", -1, "hinged", "chain y≈400: 80"),
    ("wc",        "h", 470, -540, -470, 10, "a", +1, "hinged", "measured 70"),
    ("bath",      "v", -610, 380, 440, 20, "a", -1, "hinged", "measured 60"),
    ("pantry",    "v", -420, 650, 720, 10, "b", -1, "hinged", "measured 70"),
    ("kitchen",   "v", -333.5, 909, 993, 7, None, 0, "passage", "written 90 (chain x=-333: 90 | 20)"),
]


def door_local(d, mirror):
    did, ax, c, a, b, t, hj, sw, kind, src = d
    m = -1 if mirror else 1
    if ax == "h":
        A, B = np.array([m * a, c]), np.array([m * b, c]); along = np.array([1.0, 0]) * m; across = np.array([0, 1.0])
    else:
        A, B = np.array([m * c, a]), np.array([m * c, b]); along = np.array([0, 1.0]); across = np.array([1.0, 0]) * m
    cut = Polygon([A - across * (t / 2 + 2), B - across * (t / 2 + 2), B + across * (t / 2 + 2), A + across * (t / 2 + 2)])
    rec = {"id": f"{did}-{'R' if mirror else 'L'}", "kind": kind, "src": src, "cut": cut, "width": abs(b - a)}
    if kind == "hinged":
        H_, O = (A, B) if hj == "a" else (B, A)
        face = across * sw * (t / 2)
        rec.update(hinged(H_ + face, (O - H_) / np.linalg.norm(O - H_), across * sw, abs(b - a)))
        rec["leaf"] = (H_ + face, H_ + face + across * sw * abs(b - a))
    return rec


def run(outline, report, od, insts=("M",)):
    doc = ezdxf.readfile(od / "work.dxf"); msp = doc.modelspace()
    walls = [Polygon([p[:2] for p in e.get_points()]) for e in msp.query('LWPOLYLINE[layer=="A-WALL-INTR"]')]
    shp = [Polygon(w.exterior) for w in walls]
    outers = [w for i, w in enumerate(shp) if not any(j != i and shp[j].contains(w) for j in range(len(shp)))]
    holes = [w for w in shp if w not in outers]
    band = unary_union(outers).difference(unary_union(holes)) if holes else unary_union(outers)
    cuts, recs = [], []
    for iid in insts:
        rot, pf, pt = INST[iid]
        P = lambda pts, rot=rot, pf=pf, pt=pt: assemble.place(np.array(pts, float), rot, pf, pt)  # bind now (late-binding bug)
        for mirror in (False, True):
            for d in DOORS_LEFT:
                r = door_local(d, mirror)
                cuts.append(Polygon(P(np.array(r["cut"].exterior.coords))))
                r["inst"] = iid; r["P"] = P; r["rot"] = rot; recs.append(r)
    new = band.difference(unary_union(cuts))
    new = unary_union([g.buffer(0.2, join_style=2).buffer(-0.2, join_style=2) for g in getattr(new, "geoms", [new])]).simplify(1.5)
    for e in msp.query("*[layer=='A-WALL-INTR' | layer=='A-DOOR-INTR']"):
        msp.delete_entity(e)
    for part in getattr(new, "geoms", [new]):
        if part.area < 20:
            continue
        msp.add_lwpolyline(list(part.exterior.coords)[:-1], close=True, dxfattribs={"layer": "A-WALL-INTR"})
        for h in part.interiors:
            msp.add_lwpolyline(list(h.coords)[:-1], close=True, dxfattribs={"layer": "A-WALL-INTR"})
    out = []
    for r in recs:
        hs = []
        if r["kind"] == "hinged":
            P, rot = r["P"], r["rot"]
            h, tip = P([r["leaf"][0], r["leaf"][1]])
            hs.append(msp.add_line(tuple(h), tuple(tip), dxfattribs={"layer": "A-DOOR-INTR"}).dxf.handle)
            c, rad, a0, a1 = r["arc"]
            s, e_ = (a0 + rot, a1 + rot) if round((a1 - a0) % 360) == 90 else (a1 + rot, a0 + rot)
            hs.append(msp.add_arc(tuple(P([c])[0]), rad, s, e_, dxfattribs={"layer": "A-DOOR-INTR"}).dxf.handle)
        out.append({"id": f"{r['inst']}-{r['id']}", "kind": r["kind"], "width": r["width"], "src": r["src"], "handles": hs})
    doc.saveas(od / "work.dxf")
    # room access: free space = contour - every solid; each component must touch a door / passage / entrance / window wall
    V = Polygon(json.load(open(od.parent / "stage2" / "outline.json", encoding="utf-8"))["vertices"])
    solids = unary_union([Polygon([p[:2] for p in e.get_points()]) for e in msp.query(
        'LWPOLYLINE[layer=="A-WALL-EXTR" | layer=="A-COLS" | layer=="A-WALL-PRHT"]')] + [new])
    free = V.difference(solids.buffer(0.5))
    opens = unary_union(cuts + [Polygon([p[:2] for p in e.get_points()]).buffer(15) for e in msp.query('LWPOLYLINE[layer=="A-WALL-EXTR"]')][:0])
    ext_doors = [LineString([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]).buffer(15) for e in msp.query('LINE[layer=="A-DOOR-EXTR"]')]
    access = unary_union([c.buffer(3) for c in cuts] + ext_doors)
    rooms = [g for g in getattr(free, "geoms", [free]) if g.area > 10000]  # > 1 m²
    closed = [{"area_m2": round(g.area / 1e4, 1), "at": [round(v) for v in g.representative_point().coords[0]]} for g in rooms if not g.intersects(access)]
    model = json.load(open(od / "model.json", encoding="utf-8"))
    model["categories"]["door_int"] = {"status": "ready", "instances": list(insts), "doors": out}
    model["categories"]["wall_int"].setdefault("revisions", []).append({"by": "tool", "stage": "door_int", "what": "door openings cut"})
    model["rooms_without_access"] = closed
    json.dump(model, open(od / "model.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out, rooms, closed


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    o = json.load(open(sys.argv[1], encoding="utf-8")); r = json.load(open(sys.argv[2], encoding="utf-8"))
    insts = tuple(sys.argv[4].split(",")) if len(sys.argv) > 4 else ("M",)
    out, rooms, closed = run(o, r, Path(sys.argv[3]), insts)
    print(len(out), "doors;", len(rooms), "free areas >1 m²; without access:", closed)
