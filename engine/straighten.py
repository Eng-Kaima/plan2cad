"""Straightened image of one module: source resampled into module coords (1 px = k cm), cm grid, approved geometry on top.
usage: python straighten.py <inst M|L|R> <out.png> [x0 x1 y0 y1] [px_per_cm]"""
import json, sys
import fonts
import numpy as np
import ezdxf
from PIL import Image, ImageDraw, ImageFont, ImageOps
import geom, assemble
from openings_stage import INST


def straighten(iid, out, x0=-880, x1=880, y0=-80, y1=1560, k=1.0, base="."):
    H = np.array(json.load(open(f"{base}/stage2/report.json", encoding="utf-8"))["fit"]["H"]); Hinv = np.linalg.inv(H)
    rot, pf, pt = INST[iid]
    W, Hh = int((x1 - x0) * k), int((y1 - y0) * k)
    xs = x0 + np.arange(W) / k; ys = y1 - np.arange(Hh) / k
    X, Y = np.meshgrid(xs, ys)
    G = assemble.place(np.c_[X.ravel(), Y.ravel()], rot, pf, pt)
    px = geom.apply_h(Hinv, G).reshape(Hh, W, 2)
    src = np.asarray(Image.open(f"{base}/stage1/source.jpg").convert("L"), float)
    xi = np.clip(px[..., 0], 0, src.shape[1] - 2); yi = np.clip(px[..., 1], 0, src.shape[0] - 2)
    x0i, y0i = np.floor(xi).astype(int), np.floor(yi).astype(int); fx, fy = xi - x0i, yi - y0i
    v = (src[y0i, x0i] * (1 - fx) * (1 - fy) + src[y0i, x0i + 1] * fx * (1 - fy) + src[y0i + 1, x0i] * (1 - fx) * fy + src[y0i + 1, x0i + 1] * fx * fy)
    im = ImageOps.autocontrast(Image.fromarray(v.astype("uint8")), cutoff=1).convert("RGB")
    d = ImageDraw.Draw(im); f = fonts.font(int(14 * max(k, 1)))
    S = lambda x, y: ((x - x0) * k, (y1 - y) * k)
    for gx in range(int(np.ceil(x0 / 50) * 50), int(x1), 50):
        c = (255, 120, 120) if gx % 100 == 0 else (255, 200, 200)
        d.line([S(gx, y0), S(gx, y1)], fill=c, width=1)
        if gx % 100 == 0:
            d.text(S(gx + 2, y1 - 2), str(gx), fill=(200, 0, 0), font=f)
    for gy in range(int(np.ceil(y0 / 50) * 50), int(y1), 50):
        c = (120, 120, 255) if gy % 100 == 0 else (200, 200, 255)
        d.line([S(x0, gy), S(x1, gy)], fill=c, width=1)
        if gy % 100 == 0:
            d.text(S(x0 + 2, gy + 16), str(gy), fill=(0, 0, 200), font=f)
    # approved geometry (global) -> module coords
    doc = ezdxf.readfile(f"{base}/stage3/work.dxf")
    for e in doc.modelspace().query('LWPOLYLINE[layer=="A-WALL-EXTR" | layer=="A-COLS" | layer=="A-WALL-INTR"]'):
        P = assemble.place(np.array([p[:2] for p in e.get_points()]), -rot, pt, pf)
        col = (0, 160, 0) if e.dxf.layer == "A-WALL-INTR" else (230, 0, 0)
        q = [S(*p) for p in P]; d.line(q + [q[0]], fill=col, width=2)
    for ins in doc.modelspace().query('INSERT[layer=="A-FLOR-PFIX"]'):
        for v in ins.virtual_entities():
            if v.dxftype() == "LWPOLYLINE":
                pts = np.array([q[:2] for q in v.get_points()] + [v.get_points()[0][:2]])
            else:
                try:
                    pts = np.array([(p.x, p.y) for p in v.flattening(1)])
                except Exception:
                    continue
            if len(pts) > 1:
                P = assemble.place(pts, -rot, pt, pf); d.line([S(*p) for p in P], fill=(0, 90, 220), width=2)
    for e in doc.modelspace().query('LWPOLYLINE[layer=="A-FLOR-STRS" | layer=="A-FLOR-CASE"]'):
        P = assemble.place(np.array([p[:2] for p in e.get_points()]), -rot, pt, pf)
        d.line([S(*p) for p in P], fill=(0, 90, 220), width=2)
    for e in doc.modelspace().query('LINE[layer=="A-DOOR-INTR"]'):
        P = assemble.place(np.array([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]), -rot, pt, pf)
        d.line([S(*p) for p in P], fill=(0, 90, 220), width=2)
    for e in doc.modelspace().query('ARC[layer=="A-DOOR-INTR"]'):
        c, r, a0, a1 = e.dxf.center, e.dxf.radius, e.dxf.start_angle, e.dxf.end_angle
        if a1 < a0:
            a1 += 360
        pts = np.array([(c.x + r * np.cos(np.radians(t)), c.y + r * np.sin(np.radians(t))) for t in np.linspace(a0, a1, 20)])
        P = assemble.place(pts, -rot, pt, pf); d.line([S(*p) for p in P], fill=(0, 90, 220), width=2)
    im.save(out)


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    a = sys.argv
    lim = list(map(float, a[3:7])) if len(a) >= 7 else [-880, 880, -80, 1560]
    straighten(a[1], a[2], *lim, k=float(a[7]) if len(a) > 7 else 1.0)
