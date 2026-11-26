"""Module outline -> placed instances -> one outer contour with per-edge metadata."""
import math
import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union
from geom import _ev


def module_polygon(mod, U):
    return np.array([[_ev(v["xy"][0], U), _ev(v["xy"][1], U)] for v in mod["vertices"]], float)


def place(P, rot_deg=0.0, pivot_from=(0, 0), pivot_to=(0, 0)):
    a = math.radians(rot_deg)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    return (np.asarray(P) - pivot_from) @ R.T + pivot_to


def _on_segment(p, a, b, tol):
    ab, ap = b - a, p - a
    L2 = ab @ ab
    t = 0 if L2 == 0 else max(0, min(1, (ap @ ab) / L2))
    return np.linalg.norm(a + t * ab - p) <= tol


def outline(placed, tol=1.0):
    """placed: [{"id", "P": Nx2, "edges": [meta per edge]}]. Returns vertices (CCW) + edge meta."""
    polys = [Polygon(x["P"]).buffer(0) for x in placed]
    U = unary_union([p.buffer(tol / 2, join_style=2) for p in polys]).buffer(-tol / 2, join_style=2)
    if U.geom_type != "Polygon":
        U = max(U.geoms, key=lambda g: g.area)
    ring = U.exterior.simplify(tol / 2)
    V = np.array(ring.coords[:-1])
    if Polygon(V).exterior.is_ccw is False:
        V = V[::-1]
    metas = []
    n = len(V)
    for i in range(n):
        a, b = V[i], V[(i + 1) % n]
        found = None
        for x in placed:
            P = x["P"]
            for j in range(len(P)):
                c, d = P[j], P[(j + 1) % len(P)]
                if _on_segment(a, c, d, tol * 2) and _on_segment(b, c, d, tol * 2):
                    found = {**x["edges"][j], "module": x["id"], "edge": j}
                    break
            if found:
                break
        metas.append(found or {"src": "estimated", "conf": "likely"})
    holes = len(U.interiors)
    return V, metas, holes
