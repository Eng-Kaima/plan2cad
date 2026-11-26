"""Angle hypotheses: written > derived > measured(snap) > estimated."""
import math

NICE = (15.0, 22.5, 30.0, 45.0, 60.0, 90.0)


def snap(deg, tol=1.5, nice=NICE):
    a = abs(deg)
    best = min(nice, key=lambda n: abs(n - a))
    return math.copysign(best, deg) if abs(best - a) <= tol else None


def derived_fan(dx, y, sdx=0.0, sy=0.0):
    """Repeated trapezoid modules sharing the slanted wall: theta = 2*atan(dx/y).
    dx = half bottom - half top (cm), y = height of the top end of the slanted wall."""
    t = 2 * math.degrees(math.atan2(dx, y))
    # error propagation
    k = 2 * 180 / math.pi / (1 + (dx / y) ** 2)
    s = k * math.hypot(sdx / y, dx * sy / y ** 2)
    return t, s


def decide(written=None, derived=None, measured=None, tol=1.5):
    """derived / measured: (deg, sigma) or None. Returns {deg, src, alt, status}."""
    if written is not None:
        return {"deg": written, "src": "written", "alt": [], "status": "ok"}
    m_snap = snap(measured[0], tol) if measured else None
    if derived and measured:
        agree = abs(derived[0] - measured[0]) <= max(tol, 2 * math.hypot(derived[1], measured[1]))
        d_snap = snap(derived[0], max(tol, derived[1]))
        val = d_snap if d_snap is not None else derived[0]
        alt = sorted({round(derived[0], 1), round(measured[0], 1)} - {round(val, 1)})
        return {"deg": val, "src": "derived", "alt": alt, "status": "ok" if agree else "ask",
                "derived": derived, "measured": measured}
    if derived:
        d_snap = snap(derived[0], max(tol, derived[1]))
        return {"deg": d_snap if d_snap is not None else derived[0], "src": "derived", "alt": [],
                "status": "ok", "derived": derived}
    if measured:
        if m_snap is not None:
            return {"deg": m_snap, "src": "measured", "alt": [round(measured[0], 1)], "status": "ok",
                    "measured": measured}
        return {"deg": measured[0], "src": "estimated", "alt": [], "status": "ask", "measured": measured}
    return {"deg": None, "src": None, "alt": [], "status": "missing"}
