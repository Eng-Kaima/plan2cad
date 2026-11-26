"""Perspective correction (image px -> plan cm) with unknowns in the plan coordinates.

A point: {"id", "px": [u, v], "plan": [ex, ey], "w": 1}
ex / ey: a number or an expression over the unknowns, e.g. "Ytop-35".
The fit solves the 8 homography terms and the unknowns together (least squares on plan-space error).
"""
import math
import numpy as np
from scipy.optimize import least_squares

_SAFE = {"__builtins__": {}, "tan": math.tan, "sin": math.sin, "cos": math.cos,
         "atan": math.atan, "radians": math.radians, "degrees": math.degrees, "sqrt": math.sqrt}


def _ev(e, U):
    return float(e) if isinstance(e, (int, float)) else float(eval(str(e), _SAFE, dict(U)))


def apply_h(H, px):
    p = np.atleast_2d(np.asarray(px, float))
    q = np.c_[p, np.ones(len(p))] @ np.asarray(H).T
    return q[:, :2] / q[:, 2:3]


def dlt(px, plan):
    A = []
    for (u, v), (x, y) in zip(px, plan):
        A.append([u, v, 1, 0, 0, 0, -x * u, -x * v, -x])
        A.append([0, 0, 0, u, v, 1, -y * u, -y * v, -y])
    _, _, vt = np.linalg.svd(np.asarray(A, float))
    H = vt[-1].reshape(3, 3)
    return H / H[2, 2]


def fit(points, unknowns):
    """unknowns: {name: initial}. Returns dict with H, unknowns (+sigma), residuals per point (cm)."""
    names = list(unknowns)
    px = np.array([p["px"] for p in points], float)
    w = np.array([p.get("w", 1.0) for p in points], float)
    # normalise pixels for conditioning
    c, s = px.mean(0), px.std() or 1.0
    T = np.array([[1 / s, 0, -c[0] / s], [0, 1 / s, -c[1] / s], [0, 0, 1]])
    pxn = apply_h(T, px)
    U0 = dict(unknowns)
    H0 = dlt(pxn, [[_ev(p["plan"][0], U0), _ev(p["plan"][1], U0)] for p in points])

    def unpack(z):
        H = np.append(z[:8], 1).reshape(3, 3)
        return H, dict(zip(names, z[8:]))

    def res(z):
        H, U = unpack(z)
        got = apply_h(H, pxn)
        want = np.array([[_ev(p["plan"][0], U), _ev(p["plan"][1], U)] for p in points])
        return ((got - want) * w[:, None]).ravel()

    z0 = np.r_[H0.ravel()[:8], [unknowns[n] for n in names]]
    sol = least_squares(res, z0, x_scale="jac")
    H, U = unpack(sol.x)
    r = res(sol.x).reshape(-1, 2) / w[:, None]
    dof = max(1, 2 * len(points) - len(sol.x))
    s2 = float((res(sol.x) ** 2).sum() / dof)
    sig = {}
    try:
        cov = np.linalg.inv(sol.jac.T @ sol.jac) * s2
        for i, n in enumerate(names):
            sig[n] = float(math.sqrt(max(cov[8 + i, 8 + i], 0)))
        cond = float(np.linalg.cond(sol.jac))
    except np.linalg.LinAlgError:
        cond = float("inf")
    Hfull = H @ T
    return {
        "H": (Hfull / Hfull[2, 2]).tolist(),
        "unknowns": {n: float(U[n]) for n in names},
        "sigma": sig,
        "rms_cm": float(math.sqrt(s2)),
        "cond": cond,
        "residuals": {p["id"]: [round(float(a), 1), round(float(b), 1)] for p, (a, b) in zip(points, r)},
    }


def line_angle_deg(pts):
    """Direction (deg, -90..90] of the best-fit line through plan points (total least squares)."""
    P = np.asarray(pts, float)
    P = P - P.mean(0)
    _, _, vt = np.linalg.svd(P)
    d = vt[0]
    a = math.degrees(math.atan2(d[1], d[0]))
    if a <= -90:
        a += 180
    if a > 90:
        a -= 180
    return a
