"""Stage 3 / stairs (A-FLOR-STRS). Centre unit read on the straightened image, copied to the wings.
usage: python stairs_stage.py <stage3_dir>"""
import json, sys
from pathlib import Path
import numpy as np
import ezdxf
import assemble
from openings_stage import INST

XI, YTOP = 132.5, 897.5          # inner faces of the stair core (approved walls ±140 / 905, thickness 15)
Y0, STEP, N = 595.0, 24.5, 8     # treads: measured on the straightened image
YL = 790.0                       # landing edge


def module_lines():
    L = []  # (points, kind)
    for side in (-1, 1):
        x0, x1 = (-XI, -3) if side < 0 else (3, XI)
        for k in range(N):
            y = Y0 + STEP * k
            L.append(([(x0, y), (x1, y)], "tread"))
        L.append(([(x0, YL), (x1, YL)], "landing"))
    L.append(([(0, Y0), (0, YTOP)], "divider"))   # flights divider + the line that splits the landing in two (per Yaakov)
    L.append(([(63, 600), (63, 830), (-63, 830), (-63, 600)], "walk"))
    L.append(([(-73, 620), (-63, 600), (-53, 620)], "arrow"))
    return L


def run(od):
    doc = ezdxf.readfile(od / "work.dxf"); msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        doc.linetypes.add("DASHED", pattern=[15.0, 10.0, -5.0], description="Dashed __ __ __")
    for e in msp.query("*[layer=='A-FLOR-STRS']"):
        msp.delete_entity(e)
    hs = []
    for iid, (rot, pf, pt) in INST.items():
        for pts, kind in module_lines():
            P = assemble.place(np.array(pts, float), rot, pf, pt)
            att = {"layer": "A-FLOR-STRS"}
            if kind == "tread":
                att["linetype"] = "DASHED"
            e = msp.add_lwpolyline([tuple(p) for p in P], dxfattribs=att)
            hs.append({"inst": iid, "kind": kind, "handle": e.dxf.handle})
    doc.saveas(od / "work.dxf")
    model = json.load(open(od / "model.json", encoding="utf-8"))
    model["categories"]["stairs"] = {"status": "ready", "entities": hs,
                                     "src": "treads 8 × 24.5 from y=595 measured; landing edge y=790; divider x=0 through the landing (Yaakov)"}
    json.dump(model, open(od / "model.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return hs


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    print(len(run(Path(sys.argv[1]))), "lines")
