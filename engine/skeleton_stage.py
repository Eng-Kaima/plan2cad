"""Phase A: the drawing skeleton from stage 0 alone (any plan) — exterior walls, partitions, slab, dimensions, room names, sections.

Rule: the written dimension is the source. Every wall face comes from the solved lines (rooms.json), so a wall is exactly
as thick as the written chain says; lines no chain reaches are reported (warnings), not hidden.

Walls:  outline − rooms = wall mass. Rooms closed over gaps <= GAP_MAX form the "core"; wall mass outside the core touches
        the outline -> exterior walls (A-WALL-EXTR); wall mass inside the core -> partitions (A-WALL-INTR).
usage: python skeleton_stage.py <rooms.json> <out_dir> [job_id] [sections.json] [--heb=unicode|miryl] [--openings=openings_cm.json] [--partitions=partitions_cm.json] [--doors-int=doors_int_cm.json] [--stairs=stairs_cm.json] [--fixtures=fixtures_cm.json] [--columns=…] [--wall-view=…] [--furniture=…] [--kitchen=…] [--balconies=…]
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
    W = unary_union(list(E) + list(I)); added = []; lines = []; issues = []; fe = []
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
        fe.append((not hit0, not hit1))
        W = W.union(poly)
        issues.append(f"מחיצה {k + 1} ({s1 - s0:.0f} ס״מ, עובי {t:g}): אין לה מידה כתובה — מיקום מהתמונה")
    # corners: a free end that stops near another partition at right angles runs on to the crossing of the centre
    # lines and past it by half the other's thickness -> flush with the other's outer face (no step at L / T corners)
    for i in range(len(lines)):
        for j in range(len(lines)):
            if i == j:
                continue
            (li, ti), (lj, tj) = lines[i], lines[j]
            ci, cj = list(li.coords), list(lj.coords)
            ui = _unit(ci[0], ci[1]); uj = _unit(cj[0], cj[1])
            if abs(ui[0] * uj[0] + ui[1] * uj[1]) > 0.1:
                continue
            X = _cross_pt(ci[0], ui, cj[0], uj)
            if X is None:
                continue
            ei = min((0, 1), key=lambda k: math.dist(ci[k], X))
            sx = (X[0] - cj[0][0]) * uj[0] + (X[1] - cj[0][1]) * uj[1]
            if not fe[i][ei] or math.dist(ci[ei], X) > ti + tj or not (-tj <= sx <= lj.length + tj):
                continue
            sg = 1 if ei == 1 else -1
            ci[ei] = (X[0] + ui[0] * sg * tj / 2, X[1] + ui[1] * sg * tj / 2)
            lines[i] = (LineString(ci), ti); added[i] = LineString(ci).buffer(ti / 2, cap_style=2, join_style=2)
            fe[i] = tuple(False if k == ei else fe[i][k] for k in (0, 1))
    return added, lines, issues


def _unit(p, q):
    L = math.dist(p, q) or 1
    return ((q[0] - p[0]) / L, (q[1] - p[1]) / L)


def _cross_pt(p, u, q, v):
    det = u[0] * (-v[1]) - u[1] * (-v[0])
    if abs(det) < 1e-9:
        return None
    t = ((q[0] - p[0]) * (-v[1]) - (q[1] - p[1]) * (-v[0])) / det
    return (p[0] + u[0] * t, p[1] + u[1] * t)


def partition_dims(msp, lines, W):
    """Measured dimensions for partitions with no written dimension: from each face to the nearest parallel wall face,
    at the partition's middle (Yaakov, round 3: every partition gets its dimensions, measured ones flagged)."""
    from shapely.geometry import LineString
    hs = []; seen = []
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
            key = (round(d), round(min(f[0], q.x) if abs(n[0]) > .5 else min(f[1], q.y)))  # the same gap from two partitions
            if any(k[0] == key[0] and abs(k[1] - key[1]) < 3 for k in seen):
                continue
            seen.append(key)
            ang = math.degrees(math.atan2(n[1], n[0]))
            dim = msp.add_linear_dim(base=(m[0] + u[0] * min(40, L / 3), m[1] + u[1] * min(40, L / 3)), p1=f, p2=(q.x, q.y),
                                     angle=ang, dimstyle="KAIMA-100", dxfattribs={"layer": "A-ANNO-DIMS-MEAS"})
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


def slide_panels(p0, p1, n, t):
    """a sliding door: two panels inside the wall thickness, at 1/3 and 2/3 of it, each 55% of the opening, overlapping"""
    w = math.hypot(p1[0] - p0[0], p1[1] - p0[1]); u = ((p1[0] - p0[0]) / w, (p1[1] - p0[1]) / w)
    return [[(p0[0] + u[0] * w * f + n[0] * o, p0[1] + u[1] * w * f + n[1] * o),
             (p0[0] + u[0] * w * (f + .55) + n[0] * o, p0[1] + u[1] * w * (f + .55) + n[1] * o)]
            for f, o in ((0.0, t / 3), (0.45, 2 * t / 3))]


def draw_opening(msp, o, p0, p1, n, t, layer="A-DOOR-EXTR"):
    """window: frame rectangle across the wall + glass line (A-GLAZ). door: leaf + swing arc that fills the opening
    exactly — the leaf starts at a jamb on the inner face, the arc ends on the other jamb (A-DOOR-EXTR).
    slide (an exterior sliding door): the two jamb lines across the wall + two overlapping panels in it (A-DOOR-EXTR)."""
    import math
    h = []
    if o["type"] == "slide":
        for q in (p0, p1):
            h.append(msp.add_line(q, (q[0] + n[0] * t, q[1] + n[1] * t), dxfattribs={"layer": layer}).dxf.handle)
        for a, b in slide_panels(p0, p1, n, t):
            h.append(msp.add_line(a, b, dxfattribs={"layer": layer}).dxf.handle)
        return h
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
    h.append(msp.add_line(hp, leaf, dxfattribs={"layer": layer}).dxf.handle)
    a1 = math.degrees(math.atan2(leaf[1] - hp[1], leaf[0] - hp[0])); a2 = math.degrees(math.atan2(op[1] - hp[1], op[0] - hp[0]))
    cross = (leaf[0] - hp[0]) * (op[1] - hp[1]) - (leaf[1] - hp[1]) * (op[0] - hp[0])
    st, en = (a1, a2) if cross > 0 else (a2, a1)
    h.append(msp.add_arc(hp, w, st % 360, en % 360, dxfattribs={"layer": layer}).dxf.handle)
    return h


HINGE_MAX = 100  # cm: a hinged door is not wider (Yaakov, round 3)


def place_doors_int(E, I, doors):
    """Interior doors (doors_int_cm.json: jambs a, b in cm, kind hinge|slide|pass, hinge 'a'|'b', `into` = a point in
    the room the leaf opens into, written width or null). Each is snapped to the wall it sits in: the wall's two faces
    are found across the opening's middle, the cut spans the full thickness, the written width wins (centred on the
    jambs read). -> (E, I after the cuts, [(door, p0, p1, n_to_swing_side, t)], issues)"""
    from shapely.geometry import LineString, Polygon as Pg
    W = unary_union(list(E) + list(I)); placed = []; issues = []
    for k, d in enumerate(doors):
        a, b = d["a"], d["b"]; L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 20:
            issues.append(f"דלת פנים {k + 1}: לחיים קרובות מדי ({L:.0f}) — לא שורטטה"); continue
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        ang = math.degrees(math.atan2(u[1], u[0])) % 180  # square to the axis
        if min(ang, 180 - ang) < 6:
            u = (1.0 if u[0] > 0 else -1.0, 0.0)
        elif abs(ang - 90) < 6:
            u = (0.0, 1.0 if u[1] > 0 else -1.0)
        n = (-u[1], u[0]); m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        probe = LineString([(m[0] - n[0] * 60, m[1] - n[1] * 60), (m[0] + n[0] * 60, m[1] + n[1] * 60)])
        # the wall is broken at the door: look for it beside the opening (both jambs' sides) and keep the faces there
        side = []
        for off in (-(L / 2 + 8), L / 2 + 8):
            pr = LineString([(m[0] + u[0] * off - n[0] * 60, m[1] + u[1] * off - n[1] * 60), (m[0] + u[0] * off + n[0] * 60, m[1] + u[1] * off + n[1] * 60)])
            x = pr.intersection(W)
            segs = [g for g in getattr(x, "geoms", [x]) if not g.is_empty and g.length > 3]
            if segs:
                g = min(segs, key=lambda g: g.distance(Point(m[0] + u[0] * off, m[1] + u[1] * off)))
                ts = sorted((q[0] - m[0]) * n[0] + (q[1] - m[1]) * n[1] for q in g.coords)
                side.append((ts[0], ts[-1]))
        if not side:
            issues.append(f"דלת פנים {k + 1}: אין קיר משני צדי הפתח — לא שורטטה"); continue
        lo = sum(t[0] for t in side) / len(side); hi = sum(t[1] for t in side) / len(side); t = hi - lo
        c = (m[0] + n[0] * (lo + hi) / 2, m[1] + n[1] * (lo + hi) / 2)
        sa = (a[0] - c[0]) * u[0] + (a[1] - c[1]) * u[1]; sb = (b[0] - c[0]) * u[0] + (b[1] - c[1]) * u[1]
        mid = (sa + sb) / 2; w = float(d.get("width") or abs(sb - sa))
        kind = d.get("kind", "hinge")
        if kind == "hinge" and w > HINGE_MAX:
            kind = "pass"; issues.append(f"דלת פנים {k + 1}: {w:.0f} ס״מ — רחבה מדלת ציר, שורטטה כמעבר")
        s0, s1 = mid - w / 2, mid + w / 2
        cut = Pg([(c[0] + u[0] * s + n[0] * q, c[1] + u[1] * s + n[1] * q) for s, q in ((s0, -t / 2 - 0.5), (s1, -t / 2 - 0.5), (s1, t / 2 + 0.5), (s0, t / 2 + 0.5))])
        E = [g for p in E for g in _polys(p.difference(cut))]; I = [g for p in I for g in _polys(p.difference(cut))]
        into = d.get("into") or (c[0] + n[0] * 50, c[1] + n[1] * 50)
        sg = 1 if (into[0] - c[0]) * n[0] + (into[1] - c[1]) * n[1] >= 0 else -1
        ns = (n[0] * sg, n[1] * sg)
        p0 = (c[0] + u[0] * s0 - ns[0] * t / 2, c[1] + u[1] * s0 - ns[1] * t / 2)  # on the face away from the swing
        p1 = (c[0] + u[0] * s1 - ns[0] * t / 2, c[1] + u[1] * s1 - ns[1] * t / 2)
        hinge_start = (d.get("hinge", "a") == "a") == (sa < sb)
        placed.append(({**d, "kind": kind, "hinge": "start" if hinge_start else "end", "width": round(w, 1)}, p0, p1, ns, t))
        if d.get("width") is None and kind != "pass":
            issues.append(f"דלת פנים {k + 1}: רוחב לא כתוב — נמדד מהתמונה ({w:.0f})")
    return [p for p in E if p.area > 1], [p for p in I if p.area > 1], placed, issues


def draw_door_int(msp, d, p0, p1, n, t):
    """hinge: the exterior-door drawing (leaf from the hinge jamb on the swing face + arc to the other jamb);
    slide: two offset panels in the wall; pass: nothing (the cut alone)."""
    if d["kind"] == "hinge":
        return draw_opening(msp, {"type": "door", "hinge": d["hinge"], "swing": "in"}, p0, p1, n, t, layer="A-DOOR-INTR")
    if d["kind"] == "slide":
        return [msp.add_line(a, b, dxfattribs={"layer": "A-DOOR-INTR"}).dxf.handle for a, b in slide_panels(p0, p1, n, t)]
    return []


def door_geom(d, p0, p1, n, t):
    """the drawn symbol as point lists (for the overlay on the photo): leaf + arc, or the two sliding panels."""
    w = math.hypot(p1[0] - p0[0], p1[1] - p0[1]); u = ((p1[0] - p0[0]) / w, (p1[1] - p0[1]) / w)
    if d["kind"] == "hinge":
        hinge, other = (p0, p1) if d["hinge"] == "start" else (p1, p0)
        hp = (hinge[0] + n[0] * t, hinge[1] + n[1] * t); op = (other[0] + n[0] * t, other[1] + n[1] * t)
        leaf = (hp[0] + n[0] * w, hp[1] + n[1] * w)
        a1 = math.atan2(leaf[1] - hp[1], leaf[0] - hp[0]); a2 = math.atan2(op[1] - hp[1], op[0] - hp[0])
        da = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
        return [[hp, leaf], [(hp[0] + w * math.cos(a1 + da * i / 12), hp[1] + w * math.sin(a1 + da * i / 12)) for i in range(13)]]
    if d["kind"] == "slide":
        return slide_panels(p0, p1, n, t)
    return []


def _sq(p, q, tol=6):
    """square a segment to the axis when it is within `tol` degrees of it (about its middle)."""
    ang = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180
    if min(ang, 180 - ang) < tol:
        y = (p[1] + q[1]) / 2; return [p[0], y], [q[0], y]
    if abs(ang - 90) < tol:
        x = (p[0] + q[0]) / 2; return [x, p[1]], [x, q[1]]
    return list(p), list(q)


def stairs_geom(st):
    """stairs_cm.json -> point lists. A flight: its first and last tread edges (`start`, `end`: 2 points each, in the
    walking direction) and `n` risers -> outline + n-1 treads equally spaced between them (the written / counted
    number, not the image's spacing) + walking line with an arrow (only if the plan shows one). `lines`: anything else
    the plan draws (winders, landing edges, break line) — as read, squared."""
    G = []
    for f in st.get("flights", []):
        s0, s1 = _sq(*f["start"]); e0, e1 = _sq(*f["end"])
        if (s0[0] - e0[0]) ** 2 + (s0[1] - e0[1]) ** 2 > (s0[0] - e1[0]) ** 2 + (s0[1] - e1[1]) ** 2:
            e0, e1 = e1, e0  # same side first
        G.append([s0, s1, e1, e0, s0])
        n = max(1, int(f["n_lines"]) - 1 if f.get("n_lines") else int(f.get("n", 1)))  # lines drawn incl. first+last -> spaces
        for i in range(1, n):
            k = i / n
            G.append([(s0[0] + (e0[0] - s0[0]) * k, s0[1] + (e0[1] - s0[1]) * k), (s1[0] + (e1[0] - s1[0]) * k, s1[1] + (e1[1] - s1[1]) * k)])
        if f.get("arrow", True):
            a = ((s0[0] + s1[0]) / 2, (s0[1] + s1[1]) / 2); b = ((e0[0] + e1[0]) / 2, (e0[1] + e1[1]) / 2)
            L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1; u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L); h = min(15, L / 4)
            G.append([a, b]); G.append([(b[0] - u[0] * h - u[1] * h / 2, b[1] - u[1] * h + u[0] * h / 2), b,
                                        (b[0] - u[0] * h + u[1] * h / 2, b[1] - u[1] * h - u[0] * h / 2)])
    for ln in st.get("lines", []):
        pts = ln["pts"] if isinstance(ln, dict) else ln
        G.append(list(_sq(pts[0], pts[-1])) if len(pts) == 2 else pts)
    w = st.get("walk")
    if w and len(w) >= 2:  # a walking line that bends (U / L stairs): as read, arrow head at its end
        G.append(w); a, b = w[-2], w[-1]
        L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1; u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L); h = min(15, L / 2)
        G.append([(b[0] - u[0] * h - u[1] * h / 2, b[1] - u[1] * h + u[0] * h / 2), b, (b[0] - u[0] * h + u[1] * h / 2, b[1] - u[1] * h - u[0] * h / 2)])
    return G


def stairs_dashed(st):
    """same order as stairs_geom: True for the polylines of a dashed flight / dashed line (above the cut plane)."""
    D = []
    for f in st.get("flights", []):
        n = max(1, int(f["n_lines"]) - 1 if f.get("n_lines") else int(f.get("n", 1)))
        D += [bool(f.get("dashed"))] * (1 + (n - 1) + (2 if f.get("arrow", True) else 0))
    D += [bool(ln.get("dashed")) if isinstance(ln, dict) else False for ln in st.get("lines", [])]
    if st.get("walk") and len(st["walk"]) >= 2:
        D += [False, False]
    return D


# sanitary fixtures: standard footprints (width along the back wall x depth into the room), cm
FIXTURES = {"wc": [(40, 70), (36, 60)], "basin": [(50, 40), (60, 45), (40, 30)], "shower": [(80, 80), (90, 90), (70, 70), (100, 80)],
            "bath": [(170, 70), (160, 70), (180, 80), (150, 70)], "bidet": [(38, 55)]}
FIX_NAME = {"wc": "אסלה", "basin": "כיור", "shower": "מקלחת", "bath": "אמבטיה", "bidet": "בידה"}


def fixture_blocks(doc):
    """one block per (type, size): drawn in layer 0 / BYBLOCK, origin = middle of the back side, +y into the room."""
    names = {}
    for typ, sizes in FIXTURES.items():
        for w, d in sizes:
            nm = f"P2C-{typ.upper()}-{w}x{d}"; names[(typ, w, d)] = nm
            if nm in doc.blocks:
                continue
            b = doc.blocks.new(nm); A = {"layer": "0", "color": 0}
            if typ == "wc":
                b.add_lwpolyline([(-w / 2, 0), (w / 2, 0), (w / 2, d * .25), (-w / 2, d * .25)], close=True, dxfattribs=A)
                b.add_ellipse((0, d * .25 + (d * .75) / 2), major_axis=(0, d * .75 / 2), ratio=(w * .9 / 2) / (d * .75 / 2), dxfattribs=A)
            elif typ == "basin":
                b.add_lwpolyline([(-w / 2, 0), (w / 2, 0), (w / 2, d), (-w / 2, d)], close=True, dxfattribs=A)
                b.add_ellipse((0, d / 2), major_axis=(w * .38, 0), ratio=(d * .35) / (w * .38), dxfattribs=A)
            elif typ == "shower":
                b.add_lwpolyline([(-w / 2, 0), (w / 2, 0), (w / 2, d), (-w / 2, d)], close=True, dxfattribs=A)
                b.add_line((-w / 2, 0), (w / 2, d), dxfattribs=A); b.add_line((w / 2, 0), (-w / 2, d), dxfattribs=A)
                b.add_circle((0, d / 2), 4, dxfattribs=A)
            elif typ == "bath":
                b.add_lwpolyline([(-w / 2, 0), (w / 2, 0), (w / 2, d), (-w / 2, d)], close=True, dxfattribs=A)
                b.add_lwpolyline([(-w / 2 + 6, 6), (w / 2 - 6, 6), (w / 2 - 6, d - 6), (-w / 2 + 6, d - 6)], close=True, dxfattribs=A)
                b.add_circle((-w / 2 + 18, d / 2), 3, dxfattribs=A)
            else:  # bidet
                b.add_ellipse((0, d / 2), major_axis=(0, d / 2), ratio=(w / 2) / (d / 2), dxfattribs=A)
    return names


def place_fixtures(fixtures, W):
    """fixtures_cm.json (type, footprint corners p/q, back = a point on the wall behind it) -> placed fixtures:
    squared to the axis, back side against the nearest wall face (≤ 20 cm), size = nearest standard footprint
    (within 25%; else the measured one, flagged). -> ([(type, (w, d), origin, rotation°, std)], issues)"""
    res, issues = [], []
    for k, f in enumerate(fixtures):
        typ = f["type"]
        if typ not in FIXTURES:
            issues.append(f"כלי {k + 1}: סוג לא מוכר ({typ}) — לא שורטט"); continue
        (x0, y0), (x1, y1) = f["p"], f["q"]; xa, xb = sorted((x0, x1)); ya, yb = sorted((y0, y1))
        cx, cy = (xa + xb) / 2, (ya + yb) / 2; bx, by = f["back"]
        # which side is the back: the one the back point is beyond
        dx, dy = bx - cx, by - cy
        if abs(dx) / max(xb - xa, 1) > abs(dy) / max(yb - ya, 1):
            wm, dm = yb - ya, xb - xa; nrm = (-1 if dx > 0 else 1, 0)   # +y of the block points away from the wall
        else:
            wm, dm = xb - xa, yb - ya; nrm = (0, -1 if dy > 0 else 1)
        cand = min(FIXTURES[typ], key=lambda s: abs(s[0] - wm) + abs(s[1] - dm))
        std = abs(cand[0] - wm) <= 6 and abs(cand[1] - dm) <= 6  # the drawn size wins; a standard only cleans reading noise
        w, d = cand if std else (int(5 * round(wm / 5)), int(5 * round(dm / 5)))
        back = (cx - nrm[0] * dm / 2, cy - nrm[1] * dm / 2)  # middle of the back side as read
        ray_end = (back[0] - nrm[0] * 20, back[1] - nrm[1] * 20)
        from shapely.geometry import LineString
        hit = LineString([(back[0] + nrm[0] * 5, back[1] + nrm[1] * 5), ray_end]).intersection(W)
        if not hit.is_empty:  # slide onto the wall face
            pts = [c for g in getattr(hit, "geoms", [hit]) for c in g.coords]
            near = min(pts, key=lambda c: (c[0] - back[0] - nrm[0] * 5) ** 2 + (c[1] - back[1] - nrm[1] * 5) ** 2)
            back = (near[0], near[1]) if nrm[0] == 0 else (near[0], back[1]); back = (back[0], near[1]) if nrm[1] != 0 else back
        else:
            issues.append(f"{FIX_NAME[typ]} {k + 1}: אין קיר מאחוריו בטווח 20 ס״מ — במקום שנקרא")
        rot = {(0, 1): 0, (0, -1): 180, (1, 0): -90, (-1, 0): 90}[nrm]
        res.append((typ, (w, d), back, rot, std))
        if not std:
            issues.append(f"{FIX_NAME[typ]} {k + 1}: {w}×{d} כפי שמצויר (לא גודל סטנדרטי)")
    return res, issues


COL_SIZES = [20, 25, 30, 35, 40, 50]   # cm, a column side snaps to the nearest within COL_TOL
COL_TOL = 5
COUNTER_D = 60                         # kitchen counter depth, snapped when within 10


def _box(p, q):
    (x0, y0), (x1, y1) = p, q
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def snap_to_walls(b, W, tol):
    """move (not stretch) an axis box so each side that has a wall face within `tol` outside it touches that face."""
    from shapely.geometry import LineString
    xa, ya, xb, yb = b; dx = dy = 0.0
    mx, my = (xa + xb) / 2, (ya + yb) / 2
    for side, (p0, dirv) in {"l": ((xa, my), (-1, 0)), "r": ((xb, my), (1, 0)), "b": ((mx, ya), (0, -1)), "t": ((mx, yb), (0, 1))}.items():
        ray = LineString([(p0[0] + dirv[0] * 0.5, p0[1] + dirv[1] * 0.5), (p0[0] + dirv[0] * tol, p0[1] + dirv[1] * tol)])
        hit = ray.intersection(W)
        if hit.is_empty:
            continue
        d = min(math.dist(p0, c) for g in getattr(hit, "geoms", [hit]) for c in g.coords)
        if side in "lr" and dx == 0:
            dx = dirv[0] * d
        if side in "bt" and dy == 0:
            dy = dirv[1] * d
    return xa + dx, ya + dy, xb + dx, yb + dy


def place_columns(cols, E, I):
    """columns.json (cm corners p, q): squared, each side the nearest standard (≤ COL_TOL; else as read, flagged),
    centred where read; the wall under a column is removed. -> (E, I, [box], issues)"""
    out, issues = [], []
    for k, c in enumerate(cols):
        xa, ya, xb, yb = _box(c["p"], c["q"]); cx, cy = (xa + xb) / 2, (ya + yb) / 2; sz = []
        for v in (xb - xa, yb - ya):
            st = min(COL_SIZES, key=lambda s_: abs(s_ - v))
            sz.append(st if abs(st - v) <= COL_TOL else round(v))
        if any(v not in COL_SIZES for v in sz):
            issues.append(f"עמוד {k + 1}: גודל לא סטנדרטי ({sz[0]}×{sz[1]}) — מהתמונה")
        b = (cx - sz[0] / 2, cy - sz[1] / 2, cx + sz[0] / 2, cy + sz[1] / 2); out.append(b)
        cut = box(*b)
        E = [g for p_ in E for g in _polys(p_.difference(cut))]; I = [g for p_ in I for g in _polys(p_.difference(cut))]
    return [p_ for p_ in E if p_.area > 1], [p_ for p_ in I if p_.area > 1], out, issues


def place_furniture(items, W):
    """furniture.json (type, shape rect|ellipse, corners p, q): squared, moved onto a wall face ≤ 15 cm away. Only
    what the plan draws (no added furniture). -> [(type, shape, box)]"""
    return [(f.get("type", ""), f.get("shape", "rect"), snap_to_walls(_box(f["p"], f["q"]), W, 15)) for f in items]


def place_kitchen(k, W):
    """kitchen.json: counters (corners p, q; the back = the side on a wall) — depth snapped to COUNTER_D (≤ 10),
    back moved onto the wall face (≤ 20); sink / stove items (corners) inside. -> ([counter box], [(type, box)], issues)"""
    C, items, issues = [], [], []
    for c in k.get("counters", []):
        xa, ya, xb, yb = snap_to_walls(_box(c["p"], c["q"]), W, 20)
        w, h = xb - xa, yb - ya
        if min(w, h) and abs(min(w, h) - COUNTER_D) <= 10:  # the short side is the depth: keep the wall side fixed
            from shapely.geometry import LineString
            if w < h:
                left_wall = not LineString([(xa - 1, (ya + yb) / 2), (xa - 3, (ya + yb) / 2)]).intersection(W).is_empty
                xa, xb = (xa, xa + COUNTER_D) if left_wall else (xb - COUNTER_D, xb)
            else:
                bot_wall = not LineString([((xa + xb) / 2, ya - 1), ((xa + xb) / 2, ya - 3)]).intersection(W).is_empty
                ya, yb = (ya, ya + COUNTER_D) if bot_wall else (yb - COUNTER_D, yb)
        C.append((xa, ya, xb, yb))
    for it in k.get("items", []):
        items.append((it["type"], _box(it["p"], it["q"])))
    return C, items, issues


def setup(doc, hebmode="unicode"):
    heb.style(doc, hebmode)
    if "HIDDEN" not in doc.linetypes:
        doc.linetypes.add("HIDDEN", pattern=[15.0, 10.0, -5.0], description="Hidden __ __ __")
    if "DASHDOT" not in doc.linetypes:
        doc.linetypes.add("DASHDOT", pattern=[40.0, 25.0, -6.0, 3.0, -6.0], description="Dash dot __ . __ .")
    if "KAIMA-100" not in doc.dimstyles:
        doc.dimstyles.new("KAIMA-100", dxfattribs={
            "dimtxt": DIM_TXT, "dimtsz": 6, "dimasz": 6, "dimexo": 8, "dimexe": 6, "dimgap": 4, "dimdec": 0,
            "dimlunit": 2, "dimtad": 1, "dimtih": 0, "dimtoh": 0, "dimrnd": 1, "dimtxsty": "Standard", "dimscale": 1})  # numbers: never the Hebrew (SHX) style


def dim_places(out, extra=()):
    """Each chain gets its own line outside the outline, on the side nearer to where it was read (the same rule as the
    tool); `extra` point lists (balconies) push the tiers out past them, so no chain crosses a balcony."""
    xs = [v[0] for v in out["vertices"]]; ys = [v[1] for v in out["vertices"]]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    ex = [q for P in extra for q in P]
    X0, X1 = min([x0] + [q[0] for q in ex]), max([x1] + [q[0] for q in ex]); Y0, Y1 = min([y0] + [q[1] for q in ex]), max([y1] + [q[1] for q in ex])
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
            place[c["id"]] = {"b": Y0 - off, "t": Y1 + off, "l": X0 - off, "r": X1 + off}[side]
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


def run(out, od, job_id="plan2cad", sections=None, hebmode="unicode", openings=None, partitions=None, doors_int=None, stairs=None, fixtures=None, columns=None, wall_view=None, furniture=None, kitchen=None, balconies=None):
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
    cboxes = []
    if columns:
        E, I, cboxes, cis = place_columns(columns, E, I); issues += cis
    dplaced = []
    if doors_int:
        E, I, dplaced, dis = place_doors_int(E, I, doors_int); issues += dis
    if "A-ANNO-DIMS-MEAS" not in doc.layers:  # dimensions measured from the image (no written value): their own layer, can be turned off
        doc.layers.add("A-ANNO-DIMS-MEAS", color=8)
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
    cat["door_int"] = [h for d, p0, p1, n, t in dplaced for h in draw_door_int(msp, d, p0, p1, n, t)]
    cat["stairs"] = []
    if stairs:  # clipped to the free space inside the outline (no tread / winder line through a wall)
        from shapely.geometry import LineString as _LS
        free = Polygon(out["vertices"]).buffer(0).difference(unary_union(list(E) + list(I)))
        for pl, dsh in zip(stairs_geom(stairs), stairs_dashed(stairs)):
            x = _LS([tuple(map(float, p_)) for p_ in pl]).intersection(free.buffer(0.5))
            for g in getattr(x, "geoms", [x]):
                if g.geom_type == "LineString" and g.length > 1:
                    cat["stairs"].append(msp.add_lwpolyline(list(g.coords), dxfattribs={"layer": "A-FLOR-STRS", **({"linetype": "HIDDEN"} if dsh else {})}).dxf.handle)
    if stairs and any(f.get("n_written") is None for f in stairs.get("flights", [])):
        issues.append("מדרגות: מספר השלחים נספר מהתמונה (לא כתוב)")
    cat["sanitary"] = []
    if fixtures:
        bn = fixture_blocks(doc); fx, fis = place_fixtures(fixtures, unary_union(list(E) + list(I))); issues += fis
        for typ, (w, d), org, rot, std in fx:
            nm = bn.get((typ, w, d))
            if nm is None:  # non-standard size: scale the nearest standard block
                (w0, d0) = min(FIXTURES[typ], key=lambda s: abs(s[0] - w) + abs(s[1] - d)); nm = bn[(typ, w0, d0)]
                ins = msp.add_blockref(nm, org, dxfattribs={"layer": "A-FLOR-PFIX", "rotation": rot, "xscale": w / w0, "yscale": d / d0})
            else:
                ins = msp.add_blockref(nm, org, dxfattribs={"layer": "A-FLOR-PFIX", "rotation": rot})
            cat["sanitary"].append(ins.dxf.handle)
    cat["column"] = []
    for b in cboxes:
        q = [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]
        cat["column"].append(cad.add_closed(msp, q, "A-COLS").dxf.handle)
        hh = msp.add_hatch(color=256, dxfattribs={"layer": "A-COLS"}); hh.set_solid_fill(color=256); hh.paths.add_polyline_path(q, is_closed=True)
        cat["column"].append(hh.dxf.handle)
    cat["wall_view"] = [msp.add_lwpolyline([tuple(map(float, p_)) for p_ in (_sq(*ln["pts"]) if len(ln["pts"]) == 2 else ln["pts"])],
                                           dxfattribs={"layer": "A-WALL-PRHT", **({"linetype": "HIDDEN"} if ln.get("dashed") else {})}).dxf.handle
                        for ln in (wall_view or [])]  # seen below the cut = thin solid; above it = dashed
    Wall = unary_union(list(E) + list(I))
    cat["furniture"] = []
    for typ, shape, b in place_furniture(furniture or [], Wall):
        if shape == "ellipse":
            rx, ry = (b[2] - b[0]) / 2, (b[3] - b[1]) / 2; c = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            e = msp.add_ellipse(c, major_axis=(rx, 0) if rx >= ry else (0, ry), ratio=min(rx, ry) / max(rx, ry), dxfattribs={"layer": "A-FURN"})
        else:
            e = cad.add_closed(msp, [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])], "A-FURN")
        cat["furniture"].append(e.dxf.handle)
    cat["kitchen"] = []
    if kitchen:
        C, items, kis = place_kitchen(kitchen, Wall); issues += kis
        for b in C:
            cat["kitchen"].append(cad.add_closed(msp, [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])], "A-FLOR-CASE").dxf.handle)
        for typ, b in items:
            q = [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]
            cat["kitchen"].append(cad.add_closed(msp, q, "A-FLOR-CASE").dxf.handle)
            c = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2); w, h = b[2] - b[0], b[3] - b[1]
            if typ == "stove":
                r = min(w, h) / 6
                for fx_, fy_ in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    cat["kitchen"].append(msp.add_circle((c[0] + fx_ * w / 4, c[1] + fy_ * h / 4), r, dxfattribs={"layer": "A-FLOR-CASE"}).dxf.handle)
            elif typ == "sink":
                m = min(w, h) * 0.12
                cat["kitchen"].append(cad.add_closed(msp, [(b[0] + m, b[1] + m), (b[2] - m, b[1] + m), (b[2] - m, b[3] - m), (b[0] + m, b[3] - m)], "A-FLOR-CASE").dxf.handle)
    cat["wall_int"] = [cad.add_closed(msp, list(p.exterior.coords)[:-1], "A-WALL-INTR").dxf.handle for p in I]
    cat["slab"] = [cad.add_closed(msp, out["vertices"], "A-FLOR-OTLN").dxf.handle]
    for bal in (balconies or []):  # open-air slabs outside the outline: their edge + parapets / side walls as drawn
        P = [tuple(map(float, q)) for q in bal["outline"]]
        cat["slab"].append(cad.add_closed(msp, P, "A-FLOR-OTLN").dxf.handle)
        for pw in bal.get("parapets", []):
            a_, b_ = _sq(pw["a"], pw["b"]); t_ = float(pw.get("t") or pw.get("t_cm") or 10)
            from shapely.geometry import LineString as _LS
            g = _LS([a_, b_]).buffer(t_ / 2, cap_style=2, join_style=2).difference(Polygon(out["vertices"]).buffer(0))
            for q in _polys(g):
                if q.area <= 1:
                    continue
                if pw.get("cut"):  # filled in the plan: a full-height wall, cut
                    cat["wall_ext"].append(cad.add_closed(msp, list(q.exterior.coords)[:-1], "A-WALL-EXTR").dxf.handle)
                else:  # a railing / parapet below the cut plane: seen — its two faces as thin lines (Yaakov, round 4)
                    cat["wall_view"].append(cad.add_closed(msp, list(q.exterior.coords)[:-1], "A-WALL-PRHT").dxf.handle)
    place = dim_places(out, [b["outline"] for b in (balconies or [])]); dims = []
    for c in out.get("chains", []):
        at = place[c["id"]]
        for s in c["segs"]:
            if s.get("excluded") or s.get("derived"):
                continue   # a derived value (symmetry, a wall thickness from the image, a split) is not on the plan: never a DIMENSION
            a, b = s["a"], s["b"]
            if c["axis"] == "x":
                d = msp.add_linear_dim(base=(a, at), p1=(a, c["at"]), p2=(b, c["at"]), angle=0, dimstyle="KAIMA-100", dxfattribs={"layer": "A-ANNO-DIMS"})
            else:
                d = msp.add_linear_dim(base=(at, a), p1=(c["at"], a), p2=(c["at"], b), angle=90, dimstyle="KAIMA-100", dxfattribs={"layer": "A-ANNO-DIMS"})
            if s.get("chosen") is not None and abs(abs(b - a) - s["chosen"]) <= 0.5:
                # the client chose another value for this dimension: the text is what the line measures, and what the source says
                d.dimension.dxf.text = "<> (" + heb.encode("במקור", hebmode) + f" {s['v']:g})"
            elif abs(abs(b - a) - s["v"]) > 0.5:  # the model differs from the written value: show the written one, flag it
                d.dimension.dxf.text = f"{s['v']:g}"
                issues.append(f"שרשרת {c['id']}: נכתב {s['v']:g}, במודל {abs(b - a):.1f}")
            d.render(); dims.append(d.dimension.dxf.handle)
    dims += partition_dims(msp, plines, unary_union(list(E) + list(I)))
    cat["dims"] = dims
    texts = []
    named = set()
    for r in sorted(out["rooms"], key=lambda r: -Polygon(r["poly"]).area):  # an L room = rectangles of one group: one name, in the largest
        if r.get("group") and r["group"] in named:
            continue
        if not str(r.get("name") or "").strip() or r.get("written") is False:
            continue   # only text written on the plan goes into the DXF: a name taken from a symbol (רחצה by the bath) is not
        named.add(r.get("group"))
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
                        "windows": sum(1 for c in cuts if c[1] is not None and c[0]["type"] == "window"), "doors_ext": sum(1 for c in cuts if c[1] is not None and c[0]["type"] != "window"),
                        "doors_int": len(dplaced)}}
    cad.save(doc, os.path.join(od, "work.dxf"), model, os.path.join(od, "model.json"))
    return model


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    out = json.load(open(sys.argv[1], encoding="utf-8"))
    secs = json.load(open(sys.argv[4], encoding="utf-8")) if len(sys.argv) > 4 and not sys.argv[4].startswith("--") else None
    hm = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--heb=")), "unicode")
    op = next((json.load(open(a.split("=", 1)[1], encoding="utf-8")) for a in sys.argv if a.startswith("--openings=")), None)
    pt = next((json.load(open(a.split("=", 1)[1], encoding="utf-8")) for a in sys.argv if a.startswith("--partitions=")), None)
    di = next((json.load(open(a.split("=", 1)[1], encoding="utf-8")) for a in sys.argv if a.startswith("--doors-int=")), None)
    sr = next((json.load(open(a.split("=", 1)[1], encoding="utf-8")) for a in sys.argv if a.startswith("--stairs=")), None)
    fx = next((json.load(open(a.split("=", 1)[1], encoding="utf-8")) for a in sys.argv if a.startswith("--fixtures=")), None)
    ld = lambda k: next((json.load(open(a.split("=", 1)[1], encoding="utf-8")) for a in sys.argv if a.startswith(f"--{k}=")), None)
    m = run(out, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "plan2cad", secs, hm, op, pt, di, sr, fx,
            ld("columns"), ld("wall-view"), ld("furniture"), ld("kitchen"), ld("balconies"))
    print(json.dumps(m["counts"], ensure_ascii=False)); [print("!", i) for i in m["issues"]]
