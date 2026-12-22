"""Stage 3 / group 5: dimensions (A-ANNO-DIMS), texts (A-ANNO-TEXT), section marks (A-ANNO-SYMB).
Dimensions are real DIMENSION entities measuring the model; each chain is checked against the written values.
usage: python annotate_stage.py <outline.json> <report.json> <stage3_dir>"""
import json, math, sys
from pathlib import Path
import numpy as np
import ezdxf
from ezdxf.enums import TextEntityAlignment
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
import assemble
from openings_stage import INST, BOTTOM_CHAIN

TXT_H, NUM_H = 25, 40


def setup(doc):
    if "KAIMA-HEB" not in doc.styles:
        doc.styles.new("KAIMA-HEB", dxfattribs={"font": "arial.ttf"})
    if "DASHDOT" not in doc.linetypes:
        doc.linetypes.add("DASHDOT", pattern=[40.0, 25.0, -6.0, 3.0, -6.0], description="Dash dot __ . __ .")
    if "KAIMA-100" not in doc.dimstyles:
        doc.dimstyles.new("KAIMA-100", dxfattribs={
            "dimtxt": TXT_H, "dimtsz": 8, "dimasz": 8, "dimexo": 10, "dimexe": 8, "dimgap": 5, "dimdec": 0,
            "dimlunit": 2, "dimtad": 1, "dimtih": 0, "dimtoh": 0, "dimrnd": 1, "dimtxsty": "KAIMA-HEB", "dimscale": 1})


def inner_slant_x(U, y, side):
    """x of the inner face of the shared slanted wall (20, centred on the module boundary) at height y."""
    sl = U["Yk"] * math.tan(math.radians(13.5)) / U["Yk"]
    xb = side * (843 - y * sl)
    return xb - side * 10 / math.cos(math.radians(13.5))


def chains(U):
    Ytop, Yk = U["Ytop"], U["Yk"]
    xs = [float(v) for v in np.cumsum([-843] + BOTTOM_CHAIN)]
    C = [
        {"id": "bottom", "y": -420, "pts_y": 0, "xs": xs, "written": BOTTOM_CHAIN, "all": True},
        {"id": "bottom-total", "y": -500, "pts_y": 0, "xs": [-843, 0, 843], "written": [843, 843], "all": True},
        {"id": "top", "y": Ytop + 270, "pts_y": Ytop, "xs": [-364, -349, -204, -40, -10, 10, 40, 204, 349, 364],
         "written": [15, 145, 164, None, None, None, 164, 145, 15], "all": True},
        {"id": "top-total", "y": Ytop + 340, "pts_y": Ytop, "xs": [-364, 0, 364], "written": [364, 364], "all": True},
        {"id": "M-LIV", "y": Yk + 70, "pts_y": Yk, "xs": [-512, -400, -365, -330, -10, 10, 330, 340, 365, 400, 512],
         "written": [112, 35, 35, 320, 20, 320, 10, 25, 35, 112], "all": False},
        {"id": "M-KIT", "y": 1175, "pts_y": 1175,
         "xs": [inner_slant_x(U, 1175, -1), -337, -330, -147.5, -10, 10, 147.5, 330, 337, inner_slant_x(U, 1175, 1)],
         "written": [213, 7, 185, 135, None, 135, 185, 7, 213], "all": False},
        {"id": "M-BED", "y": 330, "pts_y": 330,
         "xs": [inner_slant_x(U, 360, -1), -510, -503, -297, -290, -10, 10, 290, 297, 503, 510, inner_slant_x(U, 360, 1)],
         "written": [242, 7, 206, 7, 280, 20, 280, 7, 206, 7, 242], "all": False},
    ]
    return C


ROOMS_LEFT = [  # (text, seed point in the left apartment of the centre unit, height)
    ("שינה", (-650, 150), TXT_H), ("½ חדר", (-400, 120), TXT_H), ("שינה", (-150, 150), TXT_H),
    ("מטבח", (-450, 1030), TXT_H), ("סלון", (-170, 1390), TXT_H), ("שרותים", (-500, 560), TXT_H), ("מחוה", (-515, 740), TXT_H),
]
APTS = {"M": ("228", "229"), "L": ("218", "219"), "R": ("238", "239")}


def run(outline, report, od):
    U = report["fit"]["unknowns"]
    doc = ezdxf.readfile(od / "work.dxf"); msp = doc.modelspace(); setup(doc)
    for e in msp.query("*[layer=='A-ANNO-DIMS' | layer=='A-ANNO-TEXT' | layer=='A-ANNO-SYMB']"):
        msp.delete_entity(e)
    rep = {"chains": [], "texts": 0, "sections": 0}
    # ---- dimensions
    for iid, (rot, pf, pt) in INST.items():
        G = lambda p, rot=rot, pf=pf, pt=pt: tuple(assemble.place(np.array([p], float), rot, pf, pt)[0])
        for c in chains(U):
            if not c["all"] and iid != "M":
                continue
            model = []
            for a, b in zip(c["xs"][:-1], c["xs"][1:]):
                dim = msp.add_linear_dim(base=G((a, c["y"])), p1=G((a, c["pts_y"])), p2=G((b, c["pts_y"])), angle=rot,
                                         dimstyle="KAIMA-100", dxfattribs={"layer": "A-ANNO-DIMS"})
                dim.render()
                model.append(round(float(b - a), 1))
            dev = [None if w is None else round(m - w, 1) for m, w in zip(model, c["written"])]
            rep["chains"].append({"inst": iid, "id": c["id"], "model": model, "written": c["written"], "dev": dev,
                                  "max_dev": max([abs(d) for d in dev if d is not None] or [0])})
    # ---- texts
    V = Polygon(outline["vertices"])
    solids = unary_union([Polygon([p[:2] for p in e.get_points()]) for e in msp.query(
        'LWPOLYLINE[layer=="A-WALL-EXTR" | layer=="A-WALL-INTR" | layer=="A-COLS" | layer=="A-WALL-PRHT"]')])
    free = V.difference(solids.buffer(0.5)); spaces = list(getattr(free, "geoms", [free]))

    def put(txt, p, h, r):
        t = msp.add_text(txt, height=h, rotation=r, dxfattribs={"layer": "A-ANNO-TEXT", "style": "KAIMA-HEB"})
        t.set_placement(p, align=TextEntityAlignment.MIDDLE_CENTER); rep["texts"] += 1

    for iid, (rot, pf, pt) in INST.items():
        G = lambda p, rot=rot, pf=pf, pt=pt: tuple(assemble.place(np.array([p], float), rot, pf, pt)[0])
        for side, num in zip((-1, 1), APTS[iid]):
            put(num, G((side * 400, 300)), NUM_H, rot)
            put("דירה 3½ ח'", G((side * 400, 235)), TXT_H, rot)
            if iid == "M":  # room names exist only in the centre unit of the source
                for txt, (x, y), h in ROOMS_LEFT:
                    # the apartment's free space is one connected area (through the door openings),
                    # so its centroid is useless: the label goes at the room's seed point, checked to be free
                    seed = Point(G((side * x, y)))
                    if not any(sp.contains(seed) for sp in spaces):
                        rep.setdefault("label_issues", []).append(txt)
                    put(txt, (seed.x, seed.y), h, rot)
    for b in json.load(open(od / "model.json", encoding="utf-8"))["categories"]["slab"]["balconies"]:
        c = Polygon(b["poly"]).centroid; r = INST[b["inst"]][0]
        put("מרפסת", (c.x, c.y), TXT_H, r)
    ys = np.array(outline["vertices"])[:, 1]
    put('קנ"מ 1:100', (0, ys.min() - 650), 35, 0); put("מפלס +5.80", (0, ys.min() - 720), 35, 0)
    # ---- section marks
    for s in outline["sections"]:
        P = np.array(s["pts"], float)
        msp.add_lwpolyline([tuple(p) for p in P], dxfattribs={"layer": "A-ANNO-SYMB", "linetype": "DASHDOT"})
        for end, nxt, seg in ((P[0], P[1], P[1] - P[0]), (P[-1], P[-2], P[-1] - P[-2])):
            u = (end - nxt) / np.linalg.norm(end - nxt)
            t_ = seg / np.linalg.norm(seg); v = np.array([t_[1], -t_[0]])  # one view side for the whole section line
            c = end + u * 40
            msp.add_circle(tuple(c), 40, dxfattribs={"layer": "A-ANNO-SYMB"})
            tri = [c + v * 40 + u * 25, c + v * 75, c + v * 40 - u * 25]
            msp.add_lwpolyline([tuple(p) for p in tri], close=True, dxfattribs={"layer": "A-ANNO-SYMB"})
            t = msp.add_text(s["label"], height=35, dxfattribs={"layer": "A-ANNO-SYMB", "style": "KAIMA-HEB"})
            t.set_placement(tuple(c), align=TextEntityAlignment.MIDDLE_CENTER)
        rep["sections"] += 1
    doc.saveas(od / "work.dxf")
    model = json.load(open(od / "model.json", encoding="utf-8"))
    model["categories"]["dims"] = {"status": "ready", "report": rep["chains"]}
    model["categories"]["text"] = {"status": "ready", "count": rep["texts"]}
    model["categories"]["sections"] = {"status": "ready", "count": rep["sections"], "view": "to the right of each line's start (estimated)"}
    json.dump(model, open(od / "model.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return rep


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    rep = run(json.load(open(sys.argv[1], encoding="utf-8")), json.load(open(sys.argv[2], encoding="utf-8")), Path(sys.argv[3]))
    print("texts", rep["texts"], "sections", rep["sections"], "label issues", rep.get("label_issues"))
    for c in rep["chains"]:
        if c["inst"] == "M" or c["max_dev"] > 1:
            print(c["inst"], c["id"], "max dev", c["max_dev"], "| dev", c["dev"])
