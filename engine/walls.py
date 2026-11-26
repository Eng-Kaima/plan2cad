"""Exterior walls: thickness per contour edge (written > measured on the image > default) and the inner face."""
import math
import numpy as np
from PIL import Image
import geom

SNAP = (20, 25, 30, 35, 40)
DEFAULT = 25


def snap_t(t, tol=2.0):
    best = min(SNAP, key=lambda s: abs(s - t))
    return best if abs(best - t) <= tol else None


def inward_normals(V):
    """V is CCW -> interior on the left of each edge."""
    n = len(V)
    N = []
    for i in range(n):
        a, b = V[i], V[(i + 1) % n]
        d = (b - a) / np.linalg.norm(b - a)
        N.append(np.array([-d[1], d[0]]))
    return N


def _sample(img, px):
    """bilinear grey value at pixel coords (N x 2)."""
    h, w = img.shape
    x, y = px[:, 0], px[:, 1]
    x0, y0 = np.clip(np.floor(x).astype(int), 0, w - 2), np.clip(np.floor(y).astype(int), 0, h - 2)
    fx, fy = x - x0, y - y0
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy)
            + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)


def measure_thickness(img, Hinv, a, b, nrm, n_samples=7, span=(-20, 70), step=1.0):
    """Profiles across the wall; the two darkest lines near the outer face -> distance (cm). Returns (t, spread, n_ok)."""
    ts = []
    offs = np.arange(span[0], span[1] + step, step)
    for k in np.linspace(0.15, 0.85, n_samples):
        p = a + (b - a) * k
        pts = p[None, :] + offs[:, None] * nrm[None, :]
        prof = _sample(img, geom.apply_h(Hinv, pts))
        prof = np.convolve(prof, np.ones(3) / 3, mode="same")
        base = np.percentile(prof, 80)
        dark = prof < base - 35
        # runs of dark samples -> line centres
        runs, cur = [], []
        for o, d in zip(offs, dark):
            if d:
                cur.append(o)
            elif cur:
                runs.append(np.mean(cur)); cur = []
        if cur:
            runs.append(np.mean(cur))
        outer = [r for r in runs if -12 <= r <= 12]
        if not outer:
            continue
        o0 = min(outer, key=abs)
        inner = [r for r in runs if 12 <= r - o0 <= 55]
        if inner:
            ts.append(inner[0] - o0)
    if len(ts) < 3:
        return None, None, len(ts)
    return float(np.median(ts)), float(np.std(ts)), len(ts)


def thicknesses(V, seg_meta, written, img=None, Hinv=None):
    """written: {ref-substring: thickness}. Returns [{t, src, measured, spread, n}] per edge."""
    N = inward_normals(V)
    out = []
    for i, m in enumerate(seg_meta):
        ref = m.get("ref", "")
        w = next((t for key, t in written.items() if key in ref), None)
        if w is not None:
            out.append({"t": w, "src": "written"})
            continue
        if img is not None:
            t, sd, n = measure_thickness(img, Hinv, V[i], V[(i + 1) % len(V)], N[i])
            if t is not None:
                s = snap_t(t)
                if s is not None:
                    out.append({"t": s, "src": "measured", "measured": round(t, 1), "spread": round(sd, 1), "n": n})
                    continue
                out.append({"t": DEFAULT, "src": "estimated", "measured": round(t, 1), "spread": round(sd, 1), "n": n})
                continue
        out.append({"t": DEFAULT, "src": "estimated"})
    return out


def unify_by_module(V, seg_meta, th, mirror=None):
    """Same module edge in every instance (and its mirror edge) gets the same thickness: majority of measured values."""
    mirror = mirror or {}
    groups = {}
    for i, m in enumerate(seg_meta):
        if m.get("edge") is not None:
            e = m["edge"]
            groups.setdefault(min(e, mirror.get(e, e)), []).append(i)
    for e, idx in groups.items():
        vals = [th[i]["t"] for i in idx if th[i]["src"] in ("written", "measured")]
        if not vals:
            continue
        best = max(set(vals), key=vals.count)
        for i in idx:
            if th[i]["src"] == "estimated" or (th[i]["src"] == "measured" and th[i]["t"] != best):
                keep = th[i]["src"] == "measured" and th[i]["t"] == best
                th[i] = {**th[i], "t": best, "src": "measured" if keep else "module", "note": f"by module edge {e}"}
    return th


def inner_face(V, ts):
    """Offset each edge inward by its thickness; corners = intersection of adjacent offset lines."""
    n = len(V)
    N = inward_normals(V)
    L = [(V[i] + N[i] * ts[i], V[(i + 1) % n] + N[i] * ts[i]) for i in range(n)]

    def X(l1, l2):
        (p, q), (r, s) = l1, l2
        d1, d2 = q - p, s - r
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 1e-9:
            return q
        t = ((r[0] - p[0]) * d2[1] - (r[1] - p[1]) * d2[0]) / den
        return p + t * d1
    return np.array([X(L[i - 1], L[i]) for i in range(n)])


def load_grey(path):
    return np.asarray(Image.open(path).convert("L"), float)


def measure_fill(img, Hinv, a, b, nrm, n_samples=9, span=(-15, 60), step=1.0, thr=60):
    """Solid (filled / coloured) walls: dark run that starts at the outer face -> its width (cm). Returns (t, spread, n)."""
    ts = []
    offs = np.arange(span[0], span[1] + step, step)
    for k in np.linspace(0.1, 0.9, n_samples):
        p = a + (b - a) * k
        prof = _sample(img, geom.apply_h(Hinv, p[None, :] + offs[:, None] * nrm[None, :]))
        base = np.percentile(prof, 90)
        dark = prof < base - thr
        i0 = np.argmin(np.abs(offs))
        if not dark[max(0, i0 - 6):i0 + 7].any():
            continue  # opening / window here
        j = max(0, i0 - 6) + int(np.argmax(dark[max(0, i0 - 6):i0 + 7]))
        e = j
        while e + 1 < len(dark) and dark[e + 1]:
            e += 1
        ts.append(offs[e] - offs[j] + step)
    if len(ts) < 3:
        return None, None, len(ts)
    return float(np.median(ts)), float(np.std(ts)), len(ts)
