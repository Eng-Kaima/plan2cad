"""Chain closure: sum of segments vs written total.

segment: {"v": number|None, "conf": "ok"|"likely"|"x", "alt": [..]}
"""
import itertools

VAR = {"ok": 1.0, "likely": 4.0}


def close_chain(segs, total, tol=3.0, max_combos=4096):
    vals = [s.get("v") for s in segs]
    known = [v for v in vals if v is not None]
    out = {"total": total, "tol": tol}
    if None not in vals:
        diff = sum(vals) - total
        out["diff"] = diff
        if diff == 0:
            return {**out, "status": "ok", "values": vals}
        if abs(diff) <= tol:
            var = [VAR.get(s.get("conf"), 4.0) for s in segs]
            k = diff / sum(var)
            adj = [round(v - k * w, 1) for v, w in zip(vals, var)]
            return {**out, "status": "adjusted", "values": adj}
    # proposals: alternatives (and unknowns) that close the chain
    choices = []
    for s in segs:
        opts = ([s["v"]] if s.get("v") is not None else []) + list(s.get("alt", []))
        choices.append(opts or [None])
    props = []
    n = 0
    for combo in itertools.product(*choices):
        n += 1
        if n > max_combos:
            break
        if None in combo:
            continue
        d = sum(combo) - total
        if abs(d) <= tol:
            changes = [i for i, (a, b) in enumerate(zip(combo, vals)) if a != b]
            props.append({"values": list(combo), "diff": d, "changed": changes})
    props.sort(key=lambda p: (len(p["changed"]), abs(p["diff"])))
    if props:
        return {**out, "status": "proposal", "values": props[0]["values"], "proposals": props[:5],
                "diff": (sum(known) - total) if None not in vals else None}
    return {**out, "status": "gap", "values": vals,
            "diff": (sum(known) - total) if None not in vals else None}
