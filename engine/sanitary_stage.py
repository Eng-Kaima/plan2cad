"""Stage 3 / sanitary fixtures (A-FLOR-PFIX) as blocks. Centre unit (left apartment; right by mirror), copied to the wings.
usage: python sanitary_stage.py <outline.json> <report.json> <stage3_dir> [instances, default M]"""
import json, math, sys
from pathlib import Path
import numpy as np
import ezdxf
from shapely.geometry import Polygon, Point, box
from shapely.ops import unary_union
from shapely import affinity
import assemble
from openings_stage import INST

Yk_FACE = None  # set in run()

# block geometry in the block frame: back edge on y=0 (against the wall), fixture extends to +y
BB = {"layer": "0", "color": 0, "linetype": "BYBLOCK", "lineweight": -2}  # BYBLOCK: the INSERT's layer/colour rule


def make_blocks(doc):
    for name in ("WC", "WC-S", "BATH", "BASIN", "SINK"):  # rebuild so the attributes are always right
        if name in doc.blocks:
            doc.blocks.delete_block(name, safe=False)
    b = doc.blocks.new("WC")
    b.add_lwpolyline([(-20, 0), (20, 0), (20, 18), (-20, 18)], close=True, dxfattribs=BB)
    b.add_ellipse(center=(0, 40), major_axis=(0, 25), ratio=0.72, dxfattribs=BB)
    b = doc.blocks.new("WC-S")  # very short WC (Yaakov): 50 deep, 36 wide
    b.add_lwpolyline([(-18, 0), (18, 0), (18, 14), (-18, 14)], close=True, dxfattribs=BB)
    b.add_ellipse(center=(0, 32), major_axis=(0, 18), ratio=0.8, dxfattribs=BB)
    b = doc.blocks.new("BATH")  # 60 wide (x), 150 long (y)
    b.add_lwpolyline([(-30, 0), (30, 0), (30, 150), (-30, 150)], close=True, dxfattribs=BB)
    b.add_lwpolyline([(-24, 6), (24, 6), (24, 144), (-24, 144)], close=True, dxfattribs=BB)
    b.add_circle((0, 20), 3, dxfattribs=BB)
    b = doc.blocks.new("BASIN")  # 35 × 30
    b.add_lwpolyline([(-17.5, 0), (17.5, 0), (17.5, 30), (-17.5, 30)], close=True, dxfattribs=BB)
    b.add_ellipse(center=(0, 16), major_axis=(12, 0), ratio=0.7, dxfattribs=BB)
    b = doc.blocks.new("SINK")  # 60 × 55
    b.add_lwpolyline([(-30, 0), (30, 0), (30, 55), (-30, 55)], close=True, dxfattribs=BB)
    b.add_lwpolyline([(-24, 8), (24, 8), (24, 48), (-24, 48)], close=True, dxfattribs=BB)
    b.add_circle((0, 18), 2.5, dxfattribs=BB)


FOOT = {"WC": box(-20, 0, 20, 65), "WC-S": box(-18, 0, 18, 50), "BATH": box(-30, 0, 30, 150), "BASIN": box(-17.5, 0, 17.5, 30), "SINK": box(-30, 0, 30, 55)}


def wc2_back(U, inset=10):
    """point on the inner face of the slanted wall at y≈410: shared wall (centred on the boundary) inset 10,
    exterior end wall of a wing (outer face on the contour, 20 thick) inset 20."""
    xK = 843 - U["Yk"] * math.tan(math.radians(13.5)); sl = (843 - xK) / U["Yk"]
    x = -843 + 410 * sl; n = (math.cos(math.radians(-13.5)), math.sin(math.radians(-13.5)))
    return (x + inset * n[0], 410 + inset * n[1])


WC2_FACE = -13.5  # perpendicular to the shared wall, towards the door


def module_fixtures(U):
    yk = U["Yk"] - 20  # kitchen top wall inner face
    # (id, block, back-centre point, facing direction (deg, block +y), source)
    return [
        ("wc",        "WC",    (-600, 608), 0,   "WC: tank on the left wall, bowl to +x (measured)"),
        ("bath",      "BATH",  (-404, 475), 90,  "bath 60×150 along the right wall of the WC, end on the bottom wall (measured)"),
        ("basin",     "BASIN", (-600, 500), 0,   "basin on the left wall (measured, ⚠ small)"),
        ("wc-2",      "WC-S",  wc2_back(U), WC2_FACE, "second WC in the room by the patio: very short (50), facing the door; door opens inward (Yaakov)"),
        ("kitchen",   "SINK",  (-434, 1172), 180,  "kitchen sink, position measured on the straightened image (x -464..-403, y 1117..1172)"),
    ]


def place(fx, mirror):
    fid, blk, (x, y), face, src = fx
    # block +y must point along 'face' measured from +y... use: rotation so that block +y -> direction (cos,sin) of angle
    # face: 0 => +x, 90 => +y, 180 => -y (into the room from the top wall); we map to an insert rotation
    dirs = {0: (1, 0), 90: (0, 1), 180: (0, -1), 270: (-1, 0)}
    dx, dy = dirs[face] if face in dirs else (math.cos(math.radians(face)), math.sin(math.radians(face)))
    if mirror:
        x, dx = -x, -dx
    rot = math.degrees(math.atan2(dy, dx)) - 90  # block +y -> (dx,dy)
    return {"id": f"{fid}-{'R' if mirror else 'L'}", "block": blk, "ins": (x, y), "rot": rot, "src": src}


def run(outline, report, od, insts=("M",)):
    U = report["fit"]["unknowns"]
    doc = ezdxf.readfile(od / "work.dxf"); msp = doc.modelspace()
    for e in msp.query("*[layer=='A-FLOR-PFIX']"):
        msp.delete_entity(e)
    make_blocks(doc)
    walls = unary_union([Polygon([p[:2] for p in e.get_points()]) for e in msp.query(
        'LWPOLYLINE[layer=="A-WALL-EXTR" | layer=="A-WALL-INTR" | layer=="A-COLS"]')])
    swings = []
    for e in msp.query('ARC[layer=="A-DOOR-INTR" | layer=="A-DOOR-EXTR"]'):
        c, r, a0, a1 = e.dxf.center, e.dxf.radius, e.dxf.start_angle, e.dxf.end_angle
        if a1 < a0:
            a1 += 360
        pts = [(c.x, c.y)] + [(c.x + r * math.cos(math.radians(t)), c.y + r * math.sin(math.radians(t))) for t in np.linspace(a0, a1, 16)]
        swings.append(Polygon(pts))
    swing = unary_union(swings)
    out, foots, clashes = [], [], []
    for iid in insts:
        rot, pf, pt = INST[iid]
        for mirror in (False, True):
            for fx in module_fixtures(U):
                outer_end = (iid == "L" and not mirror) or (iid == "R" and mirror)
                if fx[0] == "wc-2" and outer_end:
                    fx = (fx[0], fx[1], wc2_back(U, 20), fx[3], fx[4] + "; wing end: against the exterior wall (inner face 20 in)")
                f = place(fx, mirror)
                ins = assemble.place(np.array([f["ins"]], float), rot, pf, pt)[0]
                r = f["rot"] + rot
                fp = affinity.translate(affinity.rotate(FOOT[f["block"]], r, origin=(0, 0)), *ins)
                e = msp.add_blockref(f["block"], tuple(ins), dxfattribs={"layer": "A-FLOR-PFIX", "rotation": r})
                rec = {"id": f"{iid}-{f['id']}", "block": f["block"], "handle": e.dxf.handle, "src": f["src"]}
                core = fp.buffer(-1)
                hit = [n for n, g in (("wall", walls), ("door swing", swing)) if core.intersection(g).area > 5]
                hit += [o["id"] for o, g in zip(out, foots) if core.intersection(g).area > 5]
                if hit:
                    clashes.append({"id": rec["id"], "with": hit})
                out.append(rec); foots.append(fp)
    doc.saveas(od / "work.dxf")
    model = json.load(open(od / "model.json", encoding="utf-8"))
    model["categories"]["sanitary"] = {"status": "ready", "instances": list(insts), "fixtures": out, "clashes": clashes}
    json.dump(model, open(od / "model.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out, clashes


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    o = json.load(open(sys.argv[1], encoding="utf-8")); r = json.load(open(sys.argv[2], encoding="utf-8"))
    insts = tuple(sys.argv[4].split(",")) if len(sys.argv) > 4 else ("M",)
    out, cl = run(o, r, Path(sys.argv[3]), insts)
    print(len(out), "fixtures; clashes:", cl)
