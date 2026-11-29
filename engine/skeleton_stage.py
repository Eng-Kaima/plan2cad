"""Phase A: the drawing skeleton from stage 0 alone (any plan) — exterior walls, partitions, slab, dimensions, room names, sections.

Rule: the written dimension is the source. Every wall face comes from the solved lines (rooms.json), so a wall is exactly
as thick as the written chain says; lines no chain reaches are reported (warnings), not hidden.

Walls:  outline − rooms = wall mass. Rooms closed over gaps <= GAP_MAX form the "core"; wall mass outside the core touches
        the outline -> exterior walls (A-WALL-EXTR); wall mass inside the core -> partitions (A-WALL-INTR).
usage: python skeleton_stage.py <rooms.json> <out_dir> [job_id] [sections.json] [--heb=unicode|miryl] [--openings=openings_cm.json] [--partitions=partitions_cm.json]
"""
import json, math, os, sys
import ezdxf
from ezdxf.enums import TextEntityAlignment
from shapely.geometry import Point, Polygon, MultiPolygon, box
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cad, heb  # noqa: E402

GAP_MAX = 40      # cm: gaps between rooms up to this are partitions
THICK_MAX = 60    # cm: wall mass wider than this is a space nobody marked as a room — reported, not drawn as wall
TXT_H = 15        # cm = 1.5 mm at 1:100 (room sub-text); names TXT_H*1.3
DIM_TXT = 18      # cm = 1.8 mm at 1:100
TIER0, TIER = 70, 55  # cm: first dimension line off the outline, then one tier per chain
MITRE = {"join_style": 2, "mitre_limit": 10}


def _polys(g):
    if g.is_empty:
        return []
    return [g] if isinstance(g, Polygon) else [p for p in getattr(g, "geoms", []) if isinstance(p, Polygon)]


def walls(out):
    """-> (exterior polygons, partition polygons, issues, unassigned polygons)"""
    V = Polygon(out["vertices"]).buffer(0)
    R = unary_union([Polygon(r["poly"]).buffer(0) for r in out["rooms"]])
    mass = V.difference(R)
    # typical exterior thickness = median distance from the outline to the rooms (written chains set both faces)
    import statistics
    L = V.exterior.length
    ds = [R.distance(V.exterior.interpolate(i * 10)) for i in range(int(L // 10))]
    t_ext = min(50.0, max(10.0, statistics.median([d for d in ds if d < 60] or [20.0])))
    band = V.difference(V.buffer(-t_ext, **MITRE))  # the exterior wall strip is wall even beside an unmarked space
    unassigned = mass.buffer(-THICK_MAX / 2, **MITRE).buffer(THICK_MAX / 2, **MITRE).intersection(mass).difference(band)
    mass = mass.difference(unassigned)
    core = R.buffer(GAP_MAX / 2, **MITRE).buffer(-GAP_MAX / 2, **MITRE).intersection(V)
    ext = mass.difference(core)
    inn = mass.intersection(core)
    issues = []
    if R.difference(V).area > 1:
        issues.append(f"חללים חורגים מהקונטור ב-{R.difference(V).area / 1e4:.2f} מ״ר")
    U = [p for p in _polys(unassigned) if p.area > 2000]  # > 0.2 m2
    from shapely.geometry import Point as _Pt
    sol = [p for p in U if any(p.buffer(1).contains(_Pt(q)) for q in out.get("solid", []))]  # client: wall / shaft
    if sol:
        U = [p for p in U if p not in sol]; ext = ext.union(unary_union(sol))
    for p in U:
        c = p.representative_point().coords[0]
        issues.append(f"שטח {p.area / 1e4:.2f} מ״ר ליד ({c[0]:.0f}, {c[1]:.0f}) לא סומן כחלל ולא כקיר — חלל חסר? (שכבת P2C-CHECK)")
    # exterior wall thinner than 5 cm (or none): sample the outline every 10 cm
    from shapely.geometry import Point
    L = V.exterior.length; thin = sum(10 for i in range(int(L // 10)) if R.distance(V.exterior.interpolate(i * 10)) < 5)
    if thin > 20:
        issues.append(f"לאורך ~{thin} ס״מ מהקונטור אין קיר חוץ (חלל צמוד לקו החוץ) — קו פני חוץ חסר או קו חלל שגוי")
    return [p for p in _polys(ext) if p.area > 1], [p for p in _polys(inn) if p.area > 1], issues, U


SNAP = 40  # cm: a partition end this close to a wall face is extended / trimmed to it


def add_partitions(E, I, parts):
    """Partitions read from the image (partitions_cm.json: centre line a->b in cm, thickness t). Each one is squared to the
    axis (≤4°), and each end is snapped to the nearest wall face along it (≤ SNAP: extended to it, or trimmed back when it
    overshoots into / through a wall); a free end stays where it was read. The result is unioned with the partitions, so
    joins are clean 90° corners with nothing sticking out. -> (new partition polygons, [(piece line, t)], issues)"""
    import math
    from shapely.geometry import LineString
    W = unary_union(list(E) + list(I)); added = []; lines = []; issues = []
    for k, q in enumerate(parts):
        a, b, t = list(map(float, q["a"])), list(map(float, q["b"])), float(q.get("t", 10))
        dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy)
        if L < 5:
            continue
        ang = math.degrees(math.atan2(dy, dx)) % 180
        if min(ang, 180 - ang) < 4:
            a[1] = b[1] = (a[1] + b[1]) / 2
        elif abs(ang - 90) < 4:
            a[0] = b[0] = (a[0] + b[0]) / 2
        L = math.hypot(b[0] - a[0], b[1] - a[1]); u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        ext = LineString([(a[0] - u[0] * SNAP, a[1] - u[1] * SNAP), (b[0] + u[0] * SNAP, b[1] + u[1] * SNAP)])
        free = ext.difference(W.buffer(-0.01))
        pieces = [g for g in getattr(free, "geoms", [free]) if not g.is_empty and g.length > 1]
        orig = LineString([a, b])
        if not pieces:
            issues.append(f"מחיצה {k + 1}: כולה בתוך קיר קיים — לא נוספה"); continue
        pc = max(pieces, key=lambda g: g.intersection(orig.buffer(0.5)).length)
        (x0, y0), (x1, y1) = pc.coords[0], pc.coords[-1]
        s0 = (x0 - a[0]) * u[0] + (y0 - a[1]) * u[1]; s1 = (x1 - a[0]) * u[0] + (y1 - a[1]) * u[1]
        if s0 > s1:
            s0, s1 = s1, s0
        hit0 = W.distance(Point(a[0] + u[0] * s0, a[1] + u[1] * s0)) < 0.5  # the piece ends on a wall face
        hit1 = W.distance(Point(a[0] + u[0] * s1, a[1] + u[1] * s1)) < 0.5
        s0 = s0 if hit0 else max(s0, 0.0); s1 = s1 if hit1 else min(s1, L)
        seg = LineString([(a[0] + u[0] * (s0 - (1 if hit0 else 0)), a[1] + u[1] * (s0 - (1 if hit0 else 0))),
                          (a[0] + u[0] * (s1 + (1 if hit1 else 0)), a[1] + u[1] * (s1 + (1 if hit1 else 0)))])
        poly = seg.buffer(t / 2, cap_style=2, join_style=2)
        added.append(poly); lines.append((LineString([(a[0] + u[0] * s0, a[1] + u[1] * s0), (a[0] + u[0] * s1, a[1] + u[1] * s1)]), t))
        W = W.union(poly)
        issues.append(f"מחיצה {k + 1} ({s1 - s0:.0f} ס״מ, עובי {t:g}): אין לה מידה כתובה — מיקום מהתמונה")
    return added, lines, issues


def partition_dims(msp, lines, W):
    """Measured dimensions for partitions with no written dimension: from each face to the nearest parallel wall face,
    at the partition's middle (Yaakov, round 3: every partition gets its dimensions, measured ones flagged)."""
    from shapely.geometry import LineString
    hs = []
    for ln, t in lines:
        (x0, y0), (x1, y1) = ln.coords[0], ln.coords[-1]; L = ln.length
        if L < 1:
            continue
        u = ((x1 - x0) / L, (y1 - y0) / L); n = (-u[1], u[0]); m = ((x0 + x1) / 2, (y0 + y1) / 2)
        for sg in (1, -1):
            f = (m[0] + n[0] * sg * t / 2, m[1] + n[1] * sg * t / 2)
            ray = LineString([(f[0] + n[0] * sg * 0.5, f[1] + n[1] * sg * 0.5), (f[0] + n[0] * sg * 1500, f[1] + n[1] * sg * 1500)])
            hit = ray.intersection(W.boundary)
            pts = [g for g in getattr(hit, "geoms", [hit]) if not g.is_empty and g.geom_type == "Point"]
            if not pts:
                continue
            q = min(pts, key=lambda g: Point(f).distance(g)); d = Point(f).distance(q)
            if d < 20:
                continue
            ang = math.degrees(math.atan2(n[1], n[0]))
            dim = msp.add_linear_dim(base=(m[0] + u[0] * min(40, L / 3), m[1] + u[1] * min(40, L / 3)), p1=f, p2=(q.x, q.y),
                                     angle=ang, dimstyle="KAIMA-100", dxfattribs={"layer": "A-ANNO-DIMS"})
            dim.render(); hs.append(dim.dimension.dxf.handle)
    return hs


def cut_openings(E, out, openings):
    """Openings (cm along an outline edge, from read_plan.openings_cm) cut out of the exterior walls.
    -> (walls after the cuts, [(opening, cut polygon, p0, p1, inward normal, depth)])"""
    import math
    from shapely.geometry import Polygon as Pg
    V = out["vertices"]; W = unary_union(E); res = []
    for o in openings:
        a = V[o["edge"]]; b = V[(o["edge"] + 1) % len(V)]
        L = math.hypot(b[0] - a[0], b[1] - a[1]); u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        n = (-u[1], u[0])
        if not Pg(V).contains(Pg([(a[0] + u[0] * L / 2 + n[0] * 3 - 1, a[1] + u[1] * L / 2 + n[1] * 3 - 1),
                                   (a[0] + u[0] * L / 2 + n[0] * 3 + 1, a[1] + u[1] * L / 2 + n[1] * 3 - 1),
                                   (a[0] + u[0] * L / 2 + n[0] * 3, a[1] + u[1] * L / 2 + n[1] * 3 + 1)])):
            n = (u[1], -u[0])
        p0 = (a[0] + u[0] * o["s"], a[1] + u[1] * o["s"]); p1 = (a[0] + u[0] * o["e"], a[1] + u[1] * o["e"])
        probe = Pg([p0, p1, (p1[0] + n[0] * 90, p1[1] + n[1] * 90), (p0[0] + n[0] * 90, p0[1] + n[1] * 90)])
        chunk = probe.intersection(W)
        if chunk.is_empty:
            res.append((o, None, p0, p1, n, 0))  # nothing to cut: reported by run()
            continue
        # depth = the wall's thickness here: farthest point of the chunk along the inward normal
        pts = [c for g in _polys(chunk) for c in g.exterior.coords]
        t = max((x - p0[0]) * n[0] + (y - p0[1]) * n[1] for x, y in pts)
        cut = Pg([p0, p1, (p1[0] + n[0] * t, p1[1] + n[1] * t), (p0[0] + n[0] * t, p0[1] + n[1] * t)])
        W = W.difference(cut.buffer(0.01, join_style=2))
        res.append((o, cut, p0, p1, n, t))
    return [p for p in _polys(W) if p.area > 1], res


def draw_opening(msp, o, p0, p1, n, t):
    """window: frame rectangle across the wall + glass line (A-GLAZ). door: leaf + swing arc that fills the opening
    exactly — the leaf starts at a jamb on the inner face, the arc ends on the other jamb (A-DOOR-EXTR)."""
    import math
    h = []
    if o["type"] == "window":
        q = [p0, p1, (p1[0] + n[0] * t, p1[1] + n[1] * t), (p0[0] + n[0] * t, p0[1] + n[1] * t)]
        h.append(cad.add_closed(msp, q, "A-GLAZ").dxf.handle)
        m0 = (p0[0] + n[0] * t / 2, p0[1] + n[1] * t / 2); m1 = (p1[0] + n[0] * t / 2, p1[1] + n[1] * t / 2)
        h.append(msp.add_line(m0, m1, dxfattribs={"layer": "A-GLAZ"}).dxf.handle)
        return h
    w = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    hinge, other = (p0, p1) if o.get("hinge", "start") == "start" else (p1, p0)
    sw = -1 if o.get("swing") == "out" else 1               # inward by default; outward = from the outer face
    base = t if sw == 1 else 0
    hp = (hinge[0] + n[0] * base, hinge[1] + n[1] * base); op = (other[0] + n[0] * base, other[1] + n[1] * base)
    leaf = (hp[0] + n[0] * sw * w, hp[1] + n[1] * sw * w)
    h.append(msp.add_line(hp, leaf, dxfattribs={"layer": "A-DOOR-EXTR"}).dxf.handle)
    a1 = math.degrees(math.atan2(leaf[1] - hp[1], leaf[0] - hp[0])); a2 = math.degrees(math.atan2(op[1] - hp[1], op[0] - hp[0]))
    cross = (leaf[0] - hp[0]) * (op[1] - hp[1]) - (leaf[1] - hp[1]) * (op[0] - hp[0])
    st, en = (a1, a2) if cross > 0 else (a2, a1)
    h.append(msp.add_arc(hp, w, st % 360, en % 360, dxfattribs={"layer": "A-DOOR-EXTR"}).dxf.handle)
    return h


def setup(doc, hebmode="unicode"):
    heb.style(doc, hebmode)
    if "DASHDOT" not in doc.linetypes:
        doc.linetypes.add("DASHDOT", pattern=[40.0, 25.0, -6.0, 3.0, -6.0], description="Dash dot __ . __ .")
    if "KAIMA-100" not in doc.dimstyles:
        doc.dimstyles.new("KAIMA-100", dxfattribs={
            "dimtxt": DIM_TXT, "dimtsz": 6, "dimasz": 6, "dimexo": 8, "dimexe": 6, "dimgap": 4, "dimdec": 0,
            "dimlunit": 2, "dimtad": 1, "dimtih": 0, "dimtoh": 0, "dimrnd": 1, "dimtxsty": "Standard", "dimscale": 1})  # numbers: never the Hebrew (SHX) style


def dim_places(out):
    """Each chain gets its own line outside the outline, on the side nearer to where it was read (the same rule as the tool)."""
    xs = [v[0] for v in out["vertices"]]; ys = [v[1] for v in out["vertices"]]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    sides = {}
    for c in out.get("chains", []):
        if c["axis"] == "x":
            side = "b" if c["at"] < (y0 + y1) / 2 else "t"
        else:
            side = "l" if c["at"] < (x0 + x1) / 2 else "r"
        edge = {"b": y0, "t": y1, "l": x0, "r": x1}[side]
        sides.setdefault(side, []).append((abs(c["at"] - edge), c))
    place = {}
    for side, arr in sides.items():
        for i, (_, c) in enumerate(sorted(arr, key=lambda t: t[0])):
            off = TIER0 + TIER * i
            place[c["id"]] = {"b": y0 - off, "t": y1 + off, "l": x0 - off, "r": x1 + off}[side]
    return place


def auto_sections(V, W=None, clear=40, cross_max=70):
    """A horizontal and a vertical section through the middle, moved (5 cm steps, nearest first) until the line never
    runs along a wall: within `clear` cm of the line, no wall piece is longer than `cross_max` along it (Yaakov, round 3)."""
    from shapely.geometry import LineString, box
    xs = [v[0] for v in V]; ys = [v[1] for v in V]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys); mx, my = round((x0 + x1) / 2), round((y0 + y1) / 2)
    m = TIER0 + TIER * 4  # past the dimension tiers

    def ok(horiz, c):
        if W is None:
            return True
        strip = box(x0 - 1, c - clear, x1 + 1, c + clear) if horiz else box(c - clear, y0 - 1, c + clear, y1 + 1)
        for g in _polys(W.intersection(strip)):
            bx = g.bounds
            if (bx[2] - bx[0] if horiz else bx[3] - bx[1]) > cross_max:
                return False
        return True

    def best(horiz, c0, lo, hi):
        for d in range(0, int(hi - lo), 5):
            for c in (c0 + d, c0 - d):
                if lo + clear < c < hi - clear and ok(horiz, c):
                    return c
        return c0
    my = best(True, my, y0, y1); mx = best(False, mx, x0, x1)
    return [{"label": "A", "pts": [[x0 - m, my], [x1 + m, my]]}, {"label": "B", "pts": [[mx, y0 - m], [mx, y1 + m]]}]


def run(out, od, job_id="plan2cad", sections=None, hebmode="unicode", openings=None, partitions=None):
    os.makedirs(od, exist_ok=True)
    doc = cad.new_doc(job_id); setup(doc, hebmode); msp = doc.modelspace()
    cat = {}
    E, I, issues, U = walls(out)
    plines = []
    if partitions:
        P, plines, pis = add_partitions(E, I, partitions); issues += pis
        I = _polys(unary_union(list(I) + P))
    cuts = []
    if openings:
        E, cuts = cut_openings(E, out, openings)
    if "P2C-CHECK" not in doc.layers:
        doc.layers.add("P2C-CHECK", color=1)
    cat["check"] = [cad.add_closed(msp, list(p.exterior.coords)[:-1], "P2C-CHECK").dxf.handle for p in U]
    cat["wall_ext"] = [cad.add_closed(msp, list(p.exterior.coords)[:-1], "A-WALL-EXTR").dxf.handle for p in E]
    for p in E:  # the inner face of the exterior ring (and any courtyard) as its own closed polyline
        for h in p.interiors:
            cat["wall_ext"].append(cad.add_closed(msp, list(h.coords)[:-1], "A-WALL-EXTR").dxf.handle)
    cat["window"], cat["door_ext"] = [], []
    for o, cut, p0, p1, n, t in cuts:
        if cut is None:
            issues.append(f"{'חלון' if o['type'] == 'window' else 'דלת'} בקיר {o['edge']} ({o['s']:.0f}–{o['e']:.0f}) לא שורטט — אין שם קיר חוץ (חלל חסר או קונטור שגוי)")
            continue
        cat["window" if o["type"] == "window" else "door_ext"] += draw_opening(msp, o, p0, p1, n, t)
        if o.get("conf", "ok") != "ok" or (o.get("written") is None and o["type"] == "window"):
            issues.append(f"{'חלון' if o['type'] == 'window' else 'דלת'} בקיר {o['edge']} ({o['s']:.0f}–{o['e']:.0f}): "
                          + ("רוחב לא כתוב — נמדד מהתמונה" if o.get("written") is None else "קריאה לא ודאית"))
    cat["wall_int"] = [cad.add_closed(msp, list(p.exterior.coords)[:-1], "A-WALL-INTR").dxf.handle for p in I]
    cat["slab"] = [cad.add_closed(msp, out["vertices"], "A-FLOR-OTLN").dxf.handle]
    place = dim_places(out); dims = []
    for c in out.get("chains", []):
        at = place[c["id"]]
        for s in c["segs"]:
            if s.get("excluded"):
                continue
            a, b = s["a"], s["b"]
            if c["axis"] == "x":
                d = msp.add_linear_dim(base=(a, at), p1=(a, c["at"]), p2=(b, c["at"]), angle=0, dimstyle="KAIMA-100", dxfattribs={"layer": "A-ANNO-DIMS"})
            else:
                d = msp.add_linear_dim(base=(at, a), p1=(c["at"], a), p2=(c["at"], b), angle=90, dimstyle="KAIMA-100", dxfattribs={"layer": "A-ANNO-DIMS"})
            if abs(abs(b - a) - s["v"]) > 0.5:  # the model differs from the written value: show the written one, flag it
                d.dimension.dxf.text = f"{s['v']:g}"
                issues.append(f"שרשרת {c['id']}: נכתב {s['v']:g}, במודל {abs(b - a):.1f}")
            d.render(); dims.append(d.dimension.dxf.handle)
    dims += partition_dims(msp, plines, unary_union(list(E) + list(I)))
    cat["dims"] = dims
    texts = []
    for r in out["rooms"]:
        P = Polygon(r["poly"]); c = P.representative_point().coords[0]
        t = msp.add_text(heb.encode(r["name"], hebmode), height=TXT_H * 1.3, dxfattribs={"layer": "A-ANNO-TEXT", "style": "KAIMA-HEB"})
        t.set_placement(c, align=TextEntityAlignment.MIDDLE_CENTER); texts.append(t.dxf.handle)
        # room names only, as written in the plan — no sizes / areas (nothing the source does not show)
    cat["text"] = texts
    secs = sections or auto_sections(out["vertices"], unary_union(list(E) + list(I))); sh = []
    for s in secs:
        pl = msp.add_lwpolyline([tuple(map(float, p)) for p in s["pts"]], dxfattribs={"layer": "A-ANNO-SYMB", "linetype": "DASHDOT"})
        for p in (s["pts"][0], s["pts"][-1]):
            t = msp.add_text(s["label"], height=30, dxfattribs={"layer": "A-ANNO-SYMB", "style": "Standard"})  # Latin: never the Hebrew style
            t.set_placement(tuple(map(float, p)), align=TextEntityAlignment.MIDDLE_CENTER)
        sh.append({"label": s["label"], "handle": pl.dxf.handle})
    cat["sections"] = sh
    issues += [f"קו בלי מידה כתובה (מהתמונה בלבד): {w.split(': ', 1)[-1]}" for w in out.get("warnings", []) if "no written dimension" in w]
    model = {"units": "cm", "categories": cat, "issues": issues,
             "counts": {"wall_ext": len(E), "wall_int": len(I), "dims": len(dims), "rooms": len(out["rooms"]), "unassigned": len(U),
                        "windows": sum(1 for c in cuts if c[1] is not None and c[0]["type"] == "window"), "doors_ext": sum(1 for c in cuts if c[1] is not None and c[0]["type"] != "window")}}
    cad.save(doc, os.path.join(od, "work.dxf"), model, os.path.join(od, "model.json"))
    return model


if __name__ == "__main__":
    out = json.load(open(sys.argv[1], encoding="utf-8"))
    secs = json.load(open(sys.argv[4], encoding="utf-8")) if len(sys.argv) > 4 and not sys.argv[4].startswith("--") else None
    hm = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--heb=")), "unicode")
    op = next((json.load(open(a.split("=", 1)[1], encoding="utf-8")) for a in sys.argv if a.startswith("--openings=")), None)
    pt = next((json.load(open(a.split("=", 1)[1], encoding="utf-8")) for a in sys.argv if a.startswith("--partitions=")), None)
    m = run(out, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "plan2cad", secs, hm, op, pt)
    print(json.dumps(m["counts"], ensure_ascii=False)); [print("!", i) for i in m["issues"]]
