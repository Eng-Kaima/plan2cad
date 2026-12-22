"""Stage 3 / exterior walls. usage: python walls_stage.py <approved_outline.json> <report.json> <source.jpg> <out_dir>"""
import json, sys
import fonts
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import geom, walls, cad

MIRROR = {1: 7, 7: 1, 2: 6, 6: 2, 3: 5, 5: 3}  # module edges mirrored about the party wall
WRITTEN = {"living side": 35, "M-LIV": 35}  # 35 = 10+25 (row M-LIV); top wall 35 (first segment of the Y chain)


def run(outline, report, src, od):
    V = np.array(outline["vertices"], float)
    H = np.array(report["fit"]["H"]); Hinv = np.linalg.inv(H)
    img = walls.load_grey(src)
    th = walls.thicknesses(V, outline["seg"], WRITTEN, img, Hinv)
    th = walls.unify_by_module(V, outline["seg"], th, MIRROR)
    ts = [x["t"] for x in th]
    inner = walls.inner_face(V, ts)

    doc = cad.new_doc("job-5.80")
    msp = doc.modelspace()
    e_out = cad.add_closed(msp, V, "A-WALL-EXTR")
    e_in = cad.add_closed(msp, inner, "A-WALL-EXTR")
    model = {"units": "cm", "outline_rev": outline.get("rev"),
             "categories": {"wall_ext": {"status": "ready", "entities": [
                 {"handle": e_out.dxf.handle, "kind": "outer_face", "n": len(V)},
                 {"handle": e_in.dxf.handle, "kind": "inner_face", "n": len(inner)}],
                 "thickness": th}}}
    od.mkdir(parents=True, exist_ok=True)
    cad.save(doc, od / "work.dxf", model, od / "model.json")
    json.dump({"thickness": th, "inner": np.round(inner, 1).tolist()}, open(od / "walls.json", "w", encoding="utf-8"), indent=1)
    preview(V, inner, th, img, Hinv, src, od)
    return th


def preview(V, inner, th, img, Hinv, src, od):
    f = fonts.font(22)
    # (a) clean drawing
    W = 1800; pad = 90
    allp = np.vstack([V, inner]); mn, mx = allp.min(0), allp.max(0)
    sc = (W - 2 * pad) / (mx - mn)[0]; Hh = int((mx - mn)[1] * sc + 2 * pad)
    S = lambda p: (pad + (p[0] - mn[0]) * sc, pad + (mx[1] - p[1]) * sc)
    a = Image.new("RGB", (W, Hh), "white"); d = ImageDraw.Draw(a)
    ring = [S(p) for p in V]; ringi = [S(p) for p in inner]
    d.polygon(ring, fill=(150, 150, 150)); d.polygon(ringi, fill="white")
    d.line(ring + [ring[0]], fill="black", width=2); d.line(ringi + [ringi[0]], fill="black", width=2)
    col = {"written": (31, 95, 168), "measured": (183, 121, 31), "module": (183, 121, 31), "estimated": (210, 66, 31)}
    n = len(V)
    for i in range(n):
        p, q = V[i], V[(i + 1) % n]; m = (p + q) / 2
        nrm = walls.inward_normals(V)[i]
        x, y = S(m - nrm * 60)
        d.text((x, y), f"{th[i]['t']}", fill=col[th[i]["src"]], font=f, anchor="mm")
    for k, (txt, c) in enumerate([("written thickness", col["written"]), ("measured / same module", col["measured"]),
                                  ("default 25 (estimated)", col["estimated"])]):
        d.rectangle([20, 20 + k * 30, 40, 40 + k * 30], fill=c); d.text((50, 18 + k * 30), txt, fill=c, font=f)
    a.save(od / "walls_plan.png")
    # (b) over the source image
    b = Image.open(src).convert("RGB"); d2 = ImageDraw.Draw(b)
    for R, c in ((V, (220, 0, 0)), (inner, (0, 90, 220))):
        P = [tuple(p) for p in geom.apply_h(Hinv, R).tolist()]
        d2.line(P + [P[0]], fill=c, width=2)
    b.save(od / "walls_overlay.png")


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    o = json.load(open(sys.argv[1], encoding="utf-8")); r = json.load(open(sys.argv[2], encoding="utf-8"))
    th = run(o, r, sys.argv[3], Path(sys.argv[4]))
    for i, x in enumerate(th):
        print(i, o["seg"][i].get("inst"), o["seg"][i].get("edge"), x)
