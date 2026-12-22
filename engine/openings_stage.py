"""Stage 3 / openings + windows (A-GLAZ), and the laundry niche on the wing end walls (tool revision of A-WALL-EXTR).
usage: python openings_stage.py <outline.json> <report.json> <stage3_dir>"""
import json, math, sys
from pathlib import Path
import numpy as np
import ezdxf
from shapely.geometry import Polygon, LineString, MultiPolygon
from shapely.ops import unary_union
import assemble

THETA = 27.0; A = math.radians(THETA / 2)
INST = {"M": (0, [0, 0], [0, 0]), "L": (-THETA, [843, 0], [-843, 0]), "R": (THETA, [-843, 0], [843, 0])}
BOTTOM_CHAIN = [53, 112, 181, 82, 30, 82, 206, 82, 30, 82, 206, 82, 30, 82, 181, 112, 53]  # wings written; centre the same (approved)


def bottom_openings():
    x, out = -843, []
    for i, seg in enumerate(BOTTOM_CHAIN):
        if i % 2 == 1:
            out.append((x, x + seg))
        x += seg
    return out  # 8 intervals


def module_openings(U, iid):
    Ytop, Yk = U["Ytop"], U["Yk"]
    ops = []
    door_bottom = (415, 497) if iid == "M" else (-497, -415)  # balcony door: 229 in the centre, 218 / 238 in the wings
    for a, b in bottom_openings():
        kind = "door" if (a, b) == door_bottom else "window"
        ops.append({"edge": "bottom", "a": a, "b": b, "t": 25, "kind": kind, "src": "written (chain)",
                    "rect": [(a, -5), (b, -5), (b, 30), (a, 30)], "face_out": 0, "face_in": 25, "axis": "x"})
    for a, b in ((-204, -40), (40, 204)):
        ops.append({"edge": "top", "a": a, "b": b, "t": 35, "kind": "door", "src": "written (X-T 15,145,164)",
                    "rect": [(a, Ytop + 5), (b, Ytop + 5), (b, Ytop - 40), (a, Ytop - 40)], "face_out": Ytop, "face_in": Ytop - 35, "axis": "x"})
    for a, b in ((-512, -400), (400, 512)):
        ops.append({"edge": "kitchen", "a": a, "b": b, "t": 20, "kind": "window", "src": "written (M-LIV 112)",
                    "rect": [(a, Yk + 5), (b, Yk + 5), (b, Yk - 25), (a, Yk - 25)], "face_out": Yk, "face_in": Yk - 20, "axis": "x"})
    return ops


def end_wall_frame(U, side):
    """outer slanted wall of a wing, in module coords: B (bottom corner), d (along, up), n (inward)."""
    Yk = U["Yk"]; xK = 843 - Yk * math.tan(A)
    B = np.array([side * 843, 0.0]); K = np.array([side * xK, Yk])
    d = (K - B) / np.linalg.norm(K - B); n = np.array([-d[1], d[0]])
    if (np.array([0, Yk / 2]) - B) @ n < 0:
        n = -n
    return B, d, n


def strip_rect(B, d, n, s0, s1, w0, w1):
    return [B + d * s0 + n * w0, B + d * s1 + n * w0, B + d * s1 + n * w1, B + d * s0 + n * w1]


END_WINDOWS = [(130, 240), (970, 1080)]  # measured on the straightened left end wall (~110 each), copied to the right by mirror
def niche_geom(U, side):
    """open niche polygon + its walls, module coords; side = -1 (left end) / +1 (right end)."""
    Yk = U["Yk"]; xK = 843 - Yk * math.tan(A); sl = (843 - xK) / Yk
    fx = lambda y: side * (843 - y * sl)                      # facade (module boundary) x at height y
    # kitchen bottom line (from partitions): (680,845) -> (460,812), mirrored by side
    k0, k1 = np.array([side * 680, 845.0]), np.array([side * 460, 812.0])
    u = k1 - k0
    # intersect the kitchen line with the facade line
    t = next(t for t in np.linspace(-1, 1, 20001) if abs((k0 + u * t)[0] - fx((k0 + u * t)[1])) < 0.2)
    D = k0 + u * t; Apt = np.array([fx(476), 476.0])
    Bp, Cp = np.array([side * 610, 476.0]), np.array([side * 610, D[1] - (D[1] - 812) * (abs(D[0]) - 610) / (abs(D[0]) - 460)])
    B0 = np.array([side * 843, 0.0]); dd = (np.array([side * xK, Yk]) - B0) / np.linalg.norm(np.array([side * xK, Yk]) - B0)
    s0, s1 = float((Apt - B0) @ dd), float((D - B0) @ dd)
    walls = [([Apt + (Apt - Bp) / np.linalg.norm(Apt - Bp) * 15, Bp, Cp], 20), ([Cp, D + (D - Cp) / np.linalg.norm(D - Cp) * 15], 10)]
    return {"s0": s0, "s1": s1, "open": [Apt, Bp, Cp, D], "walls": walls}


NICHE = {"s0": 490, "s1": 865}  # kept for reference; the niche is built by niche_geom()


def run(outline, report, od):
    U = report["fit"]["unknowns"]
    V = np.array(outline["vertices"], float)
    walls = json.load(open(od / "walls.json", encoding="utf-8"))
    inner = np.array(walls["inner"], float)
    band = Polygon(V).difference(Polygon(inner))
    cuts, adds, niches, ops_all = [], [], [], []
    for iid, (rot, pf, pt) in INST.items():
        P = lambda pts: assemble.place(np.array(pts, float), rot, pf, pt)
        for o in module_openings(U, iid):
            g = P(o["rect"]); cuts.append(Polygon(g))
            ops_all.append({**o, "id": f"{iid}-{o['edge']}-{o['a']}", "inst": iid, "poly": g})
        side = {"L": -1, "R": 1}.get(iid)
        if side:
            B, d, n = end_wall_frame(U, side)
            for s0, s1 in END_WINDOWS:
                r = strip_rect(B, d, n, s0, s1, -5, 25)
                g = P(r); cuts.append(Polygon(g))
                ops_all.append({"edge": "end", "a": s0, "b": s1, "t": 20, "kind": "window", "src": "measured (left end wall), mirrored",
                                "id": f"{iid}-end-{s0}", "inst": iid, "poly": g, "end_frame": True})
            # laundry niche = the outer half of the patio (same layout as the patio between units, see partitions_stage):
            # pantry wall x=±610 (20), bottom wall y=476 (20), kitchen bottom wall on top (10)
            nz = niche_geom(U, side)
            cuts.append(Polygon(P(strip_rect(B, d, n, nz["s0"], nz["s1"], -5, 25))))
            for line, t in nz["walls"]:
                adds.append(Polygon(P(np.array(LineString(line).buffer(t / 2, cap_style=2, join_style=2, mitre_limit=5).exterior.coords))))
            niches.append(Polygon(P(np.array(nz["open"]))))
    contour = Polygon(V)
    new_band = unary_union([band.difference(unary_union(cuts))] + adds)
    new_band = new_band.intersection(contour).difference(unary_union(niches))
    new_band = unary_union([g.buffer(0.2, join_style=2).buffer(-0.2, join_style=2) for g in getattr(new_band, "geoms", [new_band])])
    new_band = new_band.simplify(0.3)
    pieces = list(new_band.geoms) if isinstance(new_band, MultiPolygon) else [new_band]

    doc = ezdxf.readfile(od / "work.dxf"); msp = doc.modelspace()
    for e in msp.query("*[layer=='A-WALL-EXTR' | layer=='A-GLAZ']"):
        msp.delete_entity(e)
    wall_ents = [msp.add_lwpolyline(list(p.exterior.coords)[:-1], close=True, dxfattribs={"layer": "A-WALL-EXTR"}).dxf.handle for p in pieces]
    glaz = []
    for o in ops_all:
        if o["kind"] != "window":
            continue
        q = np.array(o["poly"])  # rect corners: [a,out],[b,out],[b,in],[a,in] with 5 cm overcut on each face
        a_out, b_out, b_in, a_in = q
        u_out, u_in = (a_in - a_out), (b_in - b_out)
        L = np.linalg.norm(u_out); t = o["t"]
        f0 = 5 / L; f1 = (5 + t) / L
        lines = []
        for frac in (f0, f1, (5 + t / 2 - 2.5) / L, (5 + t / 2 + 2.5) / L):
            lines.append((a_out + u_out * frac, b_out + u_in * frac))
        for p, q2 in lines:
            glaz.append(msp.add_line(tuple(p), tuple(q2), dxfattribs={"layer": "A-GLAZ"}).dxf.handle)
    doc.saveas(od / "work.dxf")
    model = json.load(open(od / "model.json", encoding="utf-8"))
    model["categories"]["wall_ext"]["entities"] = [{"handle": h, "kind": "wall_piece"} for h in wall_ents]
    model["categories"]["wall_ext"]["revisions"] = model["categories"]["wall_ext"].get("revisions", []) + [
        {"by": "tool", "stage": "window", "what": "openings cut + laundry niche on the wing end walls"}]
    model["categories"]["window"] = {"status": "ready", "lines": glaz,
                                     "openings": [{k: (np.round(v, 1).tolist() if k == "poly" else v) for k, v in o.items()} for o in ops_all]}
    json.dump(model, open(od / "model.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return ops_all, pieces


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    o = json.load(open(sys.argv[1], encoding="utf-8")); r = json.load(open(sys.argv[2], encoding="utf-8"))
    ops, pieces = run(o, r, Path(sys.argv[3]))
    from collections import Counter
    print("openings", Counter(x["kind"] for x in ops), "wall pieces", len(pieces))
