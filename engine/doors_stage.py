"""Stage 3 / exterior doors (A-DOOR-EXTR): symbols in the 9 approved openings + 6 apartment entrances.
usage: python doors_stage.py <outline.json> <report.json> <stage3_dir>"""
import json, math, sys
from pathlib import Path
import numpy as np
import ezdxf
import assemble

THETA = 27.0
INST = {"M": (0, [0, 0], [0, 0]), "L": (-THETA, [843, 0], [-843, 0]), "R": (THETA, [-843, 0], [843, 0])}
# apartment entrances: in the stair-core side wall (x = ±140), opening y 473..548 (75), hinge at the bottom, opens into the apartment
# (read on the straightened image in the partitions stage; replaces the first estimate x = ±218)
ENTRANCE = {"x": 140, "y0": 473, "y1": 548, "width": 75}


def hinged(hinge, closed_dir, open_dir, w):
    """leaf drawn open (hinge -> hinge + open_dir*w) + 90° arc from the leaf tip to the closed tip."""
    hinge = np.asarray(hinge, float)
    tip_open = hinge + np.asarray(open_dir) * w
    a0 = math.degrees(math.atan2(*np.asarray(open_dir)[::-1])); a1 = math.degrees(math.atan2(*np.asarray(closed_dir)[::-1]))
    return {"leaf": (hinge, tip_open), "arc": (hinge, w, a0, a1)}


def module_doors(U, iid):
    Ytop = U["Ytop"]; out = []
    # bottom balcony door (opening approved: 415..497 in M, -497..-415 in the wings), wall 25, inner face y=25
    if iid == "M":
        out.append({"id": "bottom-balcony", "kind": "hinged", "src": "arc on the image (229): hinge at x=497, swings in",
                    **hinged((497, 25), (-1, 0), (0, 1), 82)})
    else:
        out.append({"id": "bottom-balcony", "kind": "hinged", "src": "mirror of 229 — not checked on the image",
                    **hinged((-497, 25), (1, 0), (0, 1), 82)})
    # living -> balcony: sliding, two panels in the 35 wall
    for a, b in ((-204, -40), (40, 204)):
        w = b - a; half = w / 2 + 5; yc = Ytop - 17.5
        p1 = [(a, yc), (a + half, yc), (a + half, yc + 5), (a, yc + 5)]
        p2 = [(b - half, yc - 5), (b, yc - 5), (b, yc), (b - half, yc)]
        out.append({"id": f"top-{a}", "kind": "sliding", "src": "image: panels, no arc", "panels": [p1, p2]})
    # apartment entrances
    for sx in (-1, 1):
        x = sx * ENTRANCE["x"]
        out.append({"id": f"entrance-{'L' if sx < 0 else 'R'}", "kind": "hinged", "src": "straightened image (centre): arc centre at the bottom jamb",
                    **hinged((x, ENTRANCE["y0"]), (0, 1), (sx, 0), ENTRANCE["width"])})
    return out


def run(outline, report, od):
    U = report["fit"]["unknowns"]
    doc = ezdxf.readfile(od / "work.dxf"); msp = doc.modelspace()
    for e in msp.query("*[layer=='A-DOOR-EXTR']"):
        msp.delete_entity(e)
    ents, doors = [], []
    for iid, (rot, pf, pt) in INST.items():
        P = lambda pts: assemble.place(np.array(pts, float), rot, pf, pt)
        for dd in module_doors(U, iid):
            rec = {"id": f"{iid}-{dd['id']}", "kind": dd["kind"], "src": dd["src"], "handles": []}
            if dd["kind"] == "hinged":
                h, tip = P([dd["leaf"][0], dd["leaf"][1]])
                rec["handles"].append(msp.add_line(tuple(h), tuple(tip), dxfattribs={"layer": "A-DOOR-EXTR"}).dxf.handle)
                c, r, a0, a1 = dd["arc"]
                s, e_ = (a0 + rot, a1 + rot) if round((a1 - a0) % 360) == 90 else (a1 + rot, a0 + rot)  # CCW sweep of 90°
                rec["handles"].append(msp.add_arc(tuple(P([c])[0]), r, s, e_, dxfattribs={"layer": "A-DOOR-EXTR"}).dxf.handle)
                rec["geom"] = {"hinge": np.round(h, 1).tolist(), "tip": np.round(tip, 1).tolist(), "r": r}
            else:
                for pan in dd["panels"]:
                    rec["handles"].append(msp.add_lwpolyline([tuple(p) for p in P(pan)], close=True, dxfattribs={"layer": "A-DOOR-EXTR"}).dxf.handle)
            doors.append(rec)
    doc.saveas(od / "work.dxf")
    model = json.load(open(od / "model.json", encoding="utf-8"))
    model["categories"]["door_ext"] = {"status": "ready", "doors": doors,
                                       "note": "entrance doors: the stair-core walls are built in the partitions stage with these gaps"}
    json.dump(model, open(od / "model.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return doors


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    o = json.load(open(sys.argv[1], encoding="utf-8")); r = json.load(open(sys.argv[2], encoding="utf-8"))
    from collections import Counter
    ds = run(o, r, Path(sys.argv[3])); print(len(ds), Counter(d["kind"] for d in ds))
