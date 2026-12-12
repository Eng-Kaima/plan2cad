"""Clean render of work.dxf (all categories so far); the current category in colour. usage: python render.py <work.dxf> <out.jpg> <current_layer>"""
import sys
import numpy as np
import ezdxf
from PIL import Image, ImageDraw

STYLE = {"A-WALL-EXTR": ("ring", (90, 90, 90)), "A-FLOR-OTLN": ("line", (150, 150, 150)), "A-COLS": ("fill", (30, 30, 30))}
HI = (31, 95, 168)


def e_closed(p):
    return len(p) == 3  # the section-view triangles are the only 3-point closed polylines on A-ANNO-SYMB


def frame(doc, W=2200, pad=80):
    """fixed frame for every preview of a job: the slab + balconies outline (A-FLOR-OTLN), so all layers line up."""
    import os, json as _j
    fj = os.environ.get("PLAN2CAD_FRAME")  # job.frame (set at stage 0) keeps every preview in the frame of the background
    if fj and os.path.exists(fj):
        f = _j.load(open(fj)); return np.array(f["mn"], float), np.array(f["mx"], float), f["sc"], f["H"]
    P = np.vstack([np.array([p[:2] for p in e.get_points()]) for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer in ("A-FLOR-OTLN", "A-WALL-PRHT", "A-WALL-EXTR")])
    mn, mx = P.min(0) - 120, P.max(0) + 120
    mn[1] -= 650; mx[1] += 300  # room for dimension chains and the title
    sc = (W - 2 * pad) / (mx - mn)[0]
    return mn, mx, sc, int((mx - mn)[1] * sc + 2 * pad)


def background(path, report, source, out, W=2200, pad=80):
    """the source image warped into the same frame as the previews (plan cm -> image px through H^-1)."""
    import json, geom
    doc = ezdxf.readfile(path); mn, mx, sc, H = frame(doc, W, pad)
    Hinv = np.linalg.inv(np.array(json.load(open(report))["fit"]["H"]))
    u, v = np.meshgrid(np.arange(W), np.arange(H))
    X = mn[0] + (u - pad) / sc; Y = mx[1] - (v - pad) / sc
    px = geom.apply_h(Hinv, np.c_[X.ravel(), Y.ravel()]).reshape(H, W, 2)
    src = np.asarray(Image.open(source).convert("L"))
    xi = np.clip(px[..., 0], 0, src.shape[1] - 1).astype(int); yi = np.clip(px[..., 1], 0, src.shape[0] - 1).astype(int)
    a = src[yi, xi]; outside = (px[..., 0] < 0) | (px[..., 0] >= src.shape[1]) | (px[..., 1] < 0) | (px[..., 1] >= src.shape[0])
    a = np.where(outside, 255, a).astype("uint8")
    Image.fromarray(a).save(out, quality=85)


def render(path, out, current, W=2200, pad=80, layers=None):
    """layers: the layers to show (None = all) — previews are cumulative up to the current category."""
    doc = ezdxf.readfile(path); msp = doc.modelspace()
    if layers is not None:
        for e in list(msp):
            if e.dxf.layer not in layers:
                msp.delete_entity(e)
    polys = [(e.dxf.layer, np.array([p[:2] for p in e.get_points()])) for e in msp.query("LWPOLYLINE")]
    mn, mx, sc, H = frame(doc, W, pad)
    S = lambda P: [(pad + (x - mn[0]) * sc, pad + (mx[1] - y) * sc) for x, y in P]
    transparent = out.lower().endswith(".png")
    im = Image.new("RGBA" if transparent else "RGB", (W, H), (0, 0, 0, 0) if transparent else "white"); d = ImageDraw.Draw(im)
    WHITE = (0, 0, 0, 0) if transparent else "white"
    walls = [p for l, p in polys if l == "A-WALL-EXTR"]
    wc = HI if current in ("A-WALL-EXTR", "A-WALL-EXTR-RINGS") else (170, 170, 170)
    from shapely.geometry import Polygon as _Pg
    def _in(a, b):   # is piece a inside piece b
        try:
            return _Pg(b).contains(_Pg(a))
        except Exception:
            return False
    if len(walls) == 2 and (current == "A-WALL-EXTR-RINGS" or _in(walls[1], walls[0])):  # ring (before openings)
        d.polygon(S(walls[0]), fill=wc); d.polygon(S(walls[1]), fill=WHITE)
    else:
        # Wall pieces, each closed piece filled. A piece inside another is the inner face of a ring that is still whole
        # (yard walls were added before the openings cut it): a hole, not a second fill — the building's interior stays open.
        hole = [any(j != i and _in(walls[i], walls[j]) for j in range(len(walls))) for i in range(len(walls))]
        for i, p in enumerate(walls):
            if not hole[i]:
                d.polygon(S(p), fill=wc, outline=(40, 40, 40))
        for i, p in enumerate(walls):
            if hole[i]:
                d.polygon(S(p), fill=WHITE, outline=(40, 40, 40))
    from shapely.geometry import Polygon as _P
    intr = [p for l, p in polys if l == "A-WALL-INTR"]
    ic = HI if current == "A-WALL-INTR" else (170, 170, 170)
    shp = [_P(p) for p in intr]
    for i, p in enumerate(intr):  # a ring inside another ring = hole
        hole = any(j != i and shp[j].contains(shp[i]) for j in range(len(shp)))
        d.polygon(S(p), fill=WHITE if hole else ic, outline=(40, 40, 40))
    for l, p in polys:
        hi = l == current
        if l == "A-COLS":
            d.polygon(S(p), fill=HI if hi else (30, 30, 30))
        elif l == "A-WALL-PRHT":  # seen / above: a thin line, never a filled wall
            d.line(S(p), fill=HI if hi else (120, 120, 120), width=2)
        elif l in ("A-DOOR-EXTR", "A-DOOR-INTR"):
            q = S(p); d.line(q + [q[0]], fill=HI if hi else (60, 60, 60), width=2)
        elif l == "A-ANNO-SYMB":
            q = S(p); d.line(q + ([q[0]] if e_closed(p) else []), fill=HI if hi else (122, 63, 176), width=3)
        elif l in ("A-FLOR-STRS", "A-FLOR-CASE"):
            d.line(S(p), fill=HI if hi else (90, 90, 90), width=2)
        elif l == "A-FLOR-OTLN":
            q = S(p); d.line(q + [q[0]], fill=HI if hi else (150, 150, 150), width=4 if hi else 2)
    for e in msp.query("LINE"):
        hi = e.dxf.layer == current
        q = S([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]); d.line(q, fill=HI if hi else (60, 60, 60), width=2)
    for e in msp.query("ARC"):
        hi = e.dxf.layer == current
        c, r = e.dxf.center, e.dxf.radius; a0, a1 = e.dxf.start_angle, e.dxf.end_angle
        if a1 < a0:
            a1 += 360
        pts = [(c.x + r * np.cos(np.radians(t)), c.y + r * np.sin(np.radians(t))) for t in np.linspace(a0, a1, 24)]
        d.line(S(pts), fill=HI if hi else (60, 60, 60), width=2)
    for ins in msp.query('INSERT'):
        hi = ins.dxf.layer == current
        for v in ins.virtual_entities():
            if v.dxftype() == "LWPOLYLINE":
                pts = [tuple(q[:2]) for q in v.get_points()]; pts.append(pts[0])
            else:
                try:
                    pts = [(p.x, p.y) for p in v.flattening(1)]
                except Exception:
                    continue
            if len(pts) > 1:
                d.line(S(pts), fill=HI if hi else (90, 90, 90), width=2)
    # dimensions: draw their rendered geometry (lines, ticks, text)
    from PIL import ImageFont
    def draw_text(txt, x, y, h, rot, col):
        px = max(8, int(h * sc * 1.25))
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", px, layout_engine=ImageFont.Layout.RAQM)
        w = int(d.textlength(txt, font=f, direction="rtl" if any("\u0590" <= ch <= "\u05ff" for ch in txt) else None)) + 8
        tile = Image.new("RGBA", (w, px + 8), (0, 0, 0, 0)); td = ImageDraw.Draw(tile)
        td.text((4, 2), txt, font=f, fill=col, direction="rtl" if any("\u0590" <= ch <= "\u05ff" for ch in txt) else None)
        tile = tile.rotate(rot, expand=True, resample=Image.BICUBIC)
        X, Y = S([(x, y)])[0]
        im.paste(tile, (int(X - tile.width / 2), int(Y - tile.height / 2)), tile)
    for dim in msp.query("DIMENSION"):
        hi = dim.dxf.layer == current; col = HI if hi else (110, 110, 110)
        for v in dim.virtual_entities():
            t = v.dxftype()
            if t == "LINE":
                d.line(S([(v.dxf.start.x, v.dxf.start.y), (v.dxf.end.x, v.dxf.end.y)]), fill=col, width=1)
            elif t == "MTEXT":
                draw_text(v.plain_text(), v.dxf.insert.x, v.dxf.insert.y, v.dxf.char_height, v.dxf.get("rotation", 0), col)
    for t in msp.query("TEXT"):
        hi = t.dxf.layer == current; col = HI if hi else (40, 40, 40)
        p = t.dxf.align_point if t.dxf.hasattr("align_point") else t.dxf.insert
        draw_text(t.dxf.text, p.x, p.y, t.dxf.height, t.dxf.rotation, col)
    for c in msp.query("CIRCLE"):
        hi = c.dxf.layer == current; col = HI if hi else (60, 60, 60)
        X, Y = S([(c.dxf.center.x, c.dxf.center.y)])[0]; r = c.dxf.radius * sc
        d.ellipse([X - r, Y - r, X + r, Y + r], outline=col, width=2)
    im.save(out) if transparent else im.save(out, quality=88)


if __name__ == "__main__":
    if sys.argv[1] == "--bg":
        background(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
    else:
        lay = next((a.split("=", 1)[1].split(",") for a in sys.argv[4:] if a.startswith("--layers=")), None)
        render(sys.argv[1], sys.argv[2], sys.argv[3], layers=lay)
