"""Preview frame + background image for a job, before any DXF exists (stage 0 = outline).
Same frame formula as render.frame(), but from the outline vertices; the page reads the floor's frame and draws
the outline in these pixel coordinates, so the background and every later preview line up.
usage: python frame_bg.py <outline.json> <corr.json> <source image> <out.jpg> <frame.json>
corr.json: {"pairs": [[[x_cm, y_cm], [u_px, v_px]], ...]}  (>=4 points picked on wall corners)"""
import json, sys
import numpy as np, cv2
from PIL import Image


def frame_from_pts(P, W=2200, pad=80):
    P = np.asarray(P, float)
    mn, mx = P.min(0) - 120, P.max(0) + 120
    mn[1] -= 650; mx[1] += 300
    sc = (W - 2 * pad) / (mx - mn)[0]
    return mn, mx, sc, int((mx - mn)[1] * sc + 2 * pad)


def main(outline, corr, source, out, fout, W=2200, pad=80):
    o = json.load(open(outline, encoding="utf-8")); pairs = json.load(open(corr, encoding="utf-8"))["pairs"]
    mn, mx, sc, H = frame_from_pts(o["vertices"], W, pad)
    cm = np.array([p[0] for p in pairs], float); px = np.array([p[1] for p in pairs], float)
    Hm, _ = cv2.findHomography(cm, px, 0)  # plan cm -> image px
    res = cv2.perspectiveTransform(cm[None], Hm)[0] - px
    u, v = np.meshgrid(np.arange(W), np.arange(H))
    X = mn[0] + (u - pad) / sc; Y = mx[1] - (v - pad) / sc
    q = cv2.perspectiveTransform(np.c_[X.ravel(), Y.ravel()][None].astype(np.float64), Hm)[0].reshape(H, W, 2)
    src = np.asarray(Image.open(source).convert("L"))
    a = cv2.remap(src, q[..., 0].astype(np.float32), q[..., 1].astype(np.float32), cv2.INTER_LINEAR,
                  borderMode=cv2.BORDER_CONSTANT, borderValue=255)
    Image.fromarray(a).save(out, quality=85)
    fr = {"mn": [round(float(x), 3) for x in mn], "mx": [round(float(x), 3) for x in mx], "sc": float(sc), "W": W, "H": H, "pad": pad}
    json.dump(fr, open(fout, "w", encoding="utf-8"))
    print("frame", fr, "corr residual px max", round(float(np.abs(res).max()), 2))


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    main(*sys.argv[1:6])
