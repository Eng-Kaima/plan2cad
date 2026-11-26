"""Phase A: the drawing skeleton from stage 0 alone (any plan) — exterior walls, partitions, slab, dimensions, room texts, sections.

Rule: the written dimension is the source. Every wall face comes from the solved lines (rooms.json), so a wall is exactly
as thick as the written chain says; lines no chain reaches are reported (warnings), not hidden.

Walls:  outline − rooms = wall mass. Rooms closed over gaps <= GAP_MAX form the "core"; wall mass outside the core touches
        the outline -> exterior walls (A-WALL-EXTR); wall mass inside the core -> partitions (A-WALL-INTR).
usage: python skeleton_stage.py <rooms.json> <out_dir> [job_id] [sections.json] [--heb=unicode|miryl]
"""
import json, os, sys
import ezdxf
from ezdxf.enums import TextEntityAlignment
from shapely.geometry import Polygon, MultiPolygon, box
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
    unassigned = mass.buffer(-THICK_MAX / 2, **MITRE).buffer(THICK_MAX / 2, **MITRE).intersection(mass)
    mass = mass.difference(unassigned)
    core = R.buffer(GAP_MAX / 2, **MITRE).buffer(-GAP_MAX / 2, **MITRE).intersection(V)
    ext = mass.difference(core)
    inn = mass.intersection(core)
    issues = []
    if R.difference(V).area > 1:
        issues.append(f"חללים חורגים מהקונטור ב-{R.difference(V).area / 1e4:.2f} מ״ר")
    U = [p for p in _polys(unassigned) if p.area > 2000]  # > 0.2 m2
    for p in U:
        c = p.representative_point().coords[0]
        issues.append(f"שטח {p.area / 1e4:.2f} מ״ר ליד ({c[0]:.0f}, {c[1]:.0f}) לא סומן כחלל ולא כקיר — חלל חסר? (שכבת P2C-CHECK)")
    # exterior wall thinner than 5 cm (or none): sample the outline every 10 cm
    from shapely.geometry import Point
    L = V.exterior.length; thin = sum(10 for i in range(int(L // 10)) if R.distance(V.exterior.interpolate(i * 10)) < 5)
    if thin > 20:
        issues.append(f"לאורך ~{thin} ס״מ מהקונטור אין קיר חוץ (חלל צמוד לקו החוץ) — קו פני חוץ חסר או קו חלל שגוי")
    return [p for p in _polys(ext) if p.area > 1], [p for p in _polys(inn) if p.area > 1], issues, U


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


def auto_sections(V):
    xs = [v[0] for v in V]; ys = [v[1] for v in V]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys); mx, my = round((x0 + x1) / 2), round((y0 + y1) / 2)
    m = TIER0 + TIER * 4  # past the dimension tiers
    return [{"label": "A", "pts": [[x0 - m, my], [x1 + m, my]]}, {"label": "B", "pts": [[mx, y0 - m], [mx, y1 + m]]}]


def run(out, od, job_id="plan2cad", sections=None, hebmode="unicode"):
    os.makedirs(od, exist_ok=True)
    doc = cad.new_doc(job_id); setup(doc, hebmode); msp = doc.modelspace()
    cat = {}
    E, I, issues, U = walls(out)
    if "P2C-CHECK" not in doc.layers:
        doc.layers.add("P2C-CHECK", color=1)
    cat["check"] = [cad.add_closed(msp, list(p.exterior.coords)[:-1], "P2C-CHECK").dxf.handle for p in U]
    cat["wall_ext"] = [cad.add_closed(msp, list(p.exterior.coords)[:-1], "A-WALL-EXTR").dxf.handle for p in E]
    for p in E:  # the inner face of the exterior ring (and any courtyard) as its own closed polyline
        for h in p.interiors:
            cat["wall_ext"].append(cad.add_closed(msp, list(h.coords)[:-1], "A-WALL-EXTR").dxf.handle)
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
    cat["dims"] = dims
    texts = []
    for r in out["rooms"]:
        P = Polygon(r["poly"]); c = P.representative_point().coords[0]
        t = msp.add_text(heb.encode(r["name"], hebmode), height=TXT_H * 1.3, dxfattribs={"layer": "A-ANNO-TEXT", "style": "KAIMA-HEB"})
        t.set_placement((c[0], c[1] + 10), align=TextEntityAlignment.MIDDLE_CENTER); texts.append(t.dxf.handle)
        # sizes: digits in Standard, the unit (Hebrew) as its own text. No width guessing: both are anchored at one
        # point with a fixed gap — the numbers start right of it (left-aligned), the unit ends left of it (right-aligned),
        # so it reads right-to-left as "271x340  9.22 מ״ר" whatever the fonts' widths.
        gap = TXT_H * 0.5; y = c[1] - 14
        t = msp.add_text(f"{r['w']}x{r['h']}  {r['area']}", height=TXT_H, dxfattribs={"layer": "A-ANNO-TEXT", "style": "Standard"})
        t.set_placement((c[0] - TXT_H * 2 + gap, y), align=TextEntityAlignment.MIDDLE_LEFT); texts.append(t.dxf.handle)
        t = msp.add_text(heb.encode("מ״ר", hebmode), height=TXT_H, dxfattribs={"layer": "A-ANNO-TEXT", "style": "KAIMA-HEB"})
        t.set_placement((c[0] - TXT_H * 2 - gap, y), align=TextEntityAlignment.MIDDLE_RIGHT); texts.append(t.dxf.handle)
    cat["text"] = texts
    secs = sections or auto_sections(out["vertices"]); sh = []
    for s in secs:
        pl = msp.add_lwpolyline([tuple(map(float, p)) for p in s["pts"]], dxfattribs={"layer": "A-ANNO-SYMB", "linetype": "DASHDOT"})
        for p in (s["pts"][0], s["pts"][-1]):
            t = msp.add_text(s["label"], height=30, dxfattribs={"layer": "A-ANNO-SYMB", "style": "Standard"})  # Latin: never the Hebrew style
            t.set_placement(tuple(map(float, p)), align=TextEntityAlignment.MIDDLE_CENTER)
        sh.append({"label": s["label"], "handle": pl.dxf.handle})
    cat["sections"] = sh
    issues += [f"קו בלי מידה כתובה (מהתמונה בלבד): {w.split(': ', 1)[-1]}" for w in out.get("warnings", []) if "no written dimension" in w]
    model = {"units": "cm", "categories": cat, "issues": issues,
             "counts": {"wall_ext": len(E), "wall_int": len(I), "dims": len(dims), "rooms": len(out["rooms"]), "unassigned": len(U)}}
    cad.save(doc, os.path.join(od, "work.dxf"), model, os.path.join(od, "model.json"))
    return model


if __name__ == "__main__":
    out = json.load(open(sys.argv[1], encoding="utf-8"))
    secs = json.load(open(sys.argv[4], encoding="utf-8")) if len(sys.argv) > 4 and not sys.argv[4].startswith("--") else None
    hm = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--heb=")), "unicode")
    m = run(out, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "plan2cad", secs, hm)
    print(json.dumps(m["counts"], ensure_ascii=False)); [print("!", i) for i in m["issues"]]
