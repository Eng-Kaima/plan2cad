"""Stage 3 / kitchen counter (A-FLOR-CASE): depth 75 from the kitchen top wall's inner face (Yaakov), runs under the window.
usage: python kitchen_stage.py <report.json> <stage3_dir>"""
import json, math, sys
from pathlib import Path
import numpy as np
import ezdxf
from shapely.geometry import Polygon, box, Point, LineString
from shapely.ops import unary_union, linemerge
import assemble
from openings_stage import INST

DEPTH = 75


def run(report, od):
    U = report["fit"]["unknowns"]; yf = U["Yk"] - 20  # inner face of the kitchen top wall
    doc = ezdxf.readfile(od / "work.dxf"); msp = doc.modelspace()
    for e in msp.query("*[layer=='A-FLOR-CASE']"):
        msp.delete_entity(e)
    solid = unary_union([Polygon([p[:2] for p in e.get_points()]) for e in msp.query(
        'LWPOLYLINE[layer=="A-WALL-EXTR" | layer=="A-WALL-INTR" | layer=="A-COLS"]')])
    glaz = unary_union([LineString([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]).buffer(15) for e in msp.query('LINE[layer=="A-GLAZ"]')])
    backs = unary_union([solid, glaz])  # a counter edge on a wall or under a window is its back: not drawn
    sinks = [Point(i.dxf.insert.x, i.dxf.insert.y) for i in msp.query('INSERT[name=="SINK"]')]
    out, issues = [], []
    for iid, (rot, pf, pt) in INST.items():
        for side in (-1, 1):
            x0, x1 = sorted((side * 337, side * 900))
            rect = Polygon(assemble.place(np.array(box(x0, yf - DEPTH, x1, yf + 1).exterior.coords), rot, pf, pt))
            free = rect.difference(solid.buffer(0.3))
            # the piece that holds this kitchen's sink
            parts = list(getattr(free, "geoms", [free]))
            sink = next((s for s in sinks if any(p.buffer(1).contains(s) for p in parts)), None)
            piece = next((p for p in parts if sink is not None and p.buffer(1).contains(sink)), max(parts, key=lambda g: g.area))
            piece = piece.simplify(0.5)
            # keep only edges that are not on a wall face -> the counter's front and ends
            ring = list(piece.exterior.coords)
            segs = [LineString([a, b]) for a, b in zip(ring[:-1], ring[1:]) if LineString([a, b]).centroid.distance(backs) > 1.5]
            lines = linemerge(segs) if segs else None
            hs = []
            for ln in getattr(lines, "geoms", [lines]) if lines else []:
                hs.append(msp.add_lwpolyline(list(ln.coords), dxfattribs={"layer": "A-FLOR-CASE"}).dxf.handle)
            rec = {"id": f"{iid}-{'L' if side < 0 else 'R'}", "handles": hs, "area_m2": round(piece.area / 1e4, 2),
                   "sink_inside": sink is not None}
            if sink is None:
                issues.append({"id": rec["id"], "issue": "no sink inside the counter"})
            out.append(rec)
    doc.saveas(od / "work.dxf")
    model = json.load(open(od / "model.json", encoding="utf-8"))
    model["categories"]["kitchen"] = {"status": "ready", "counters": out, "issues": issues, "depth": DEPTH}
    model["categories"]["furniture"] = {"status": "ready", "items": [], "note": "no furniture drawn on the source plan"}
    json.dump(model, open(od / "model.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out, issues


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    out, issues = run(json.load(open(sys.argv[1], encoding="utf-8")), Path(sys.argv[2]))
    print([(o["id"], o["area_m2"], len(o["handles"])) for o in out], "issues:", issues)
