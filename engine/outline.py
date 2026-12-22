"""Stage 2 engine: spec.json (+ readings.json) -> outline.json (job.outline) + report.

usage: python outline.py <spec.json> <readings.json> <out_dir>
"""
import json
import math
import sys
from pathlib import Path
import numpy as np
import geom
import closure
import angle
import assemble


def run(spec, readings):
    rep = {}
    f = geom.fit(spec["points"], spec["unknowns"])
    rep["fit"] = f
    H, U = np.array(f["H"]), dict(f["unknowns"])

    # angle: measured from image lines, derived from the module pattern
    meas = []
    for m in spec.get("measure", []):
        ref = geom.line_angle_deg(geom.apply_h(H, m["ref_px"]))
        ln = geom.line_angle_deg(geom.apply_h(H, m["px"]))
        d = ln - ref
        meas.append({"name": m["name"], "deg": round(d * m.get("sign", 1), 2)})
    rep["measured"] = meas
    measured = None
    if meas:
        vals = [x["deg"] for x in meas]
        sd = float(np.std(vals)) if len(vals) > 1 else 1.0
        measured = (float(np.mean(vals)), max(sd, 0.5))
    derived = None
    dv = spec.get("derive")
    if dv:
        y = U[dv["y"]]
        derived = angle.derived_fan(dv["dx"], y, dv.get("sdx", 0), f["sigma"].get(dv["y"], 0))
    rep["derived"] = derived
    ang = angle.decide(spec.get("written_angle"), derived, measured, spec.get("snap_tol", 1.5))
    questions = []
    if ang["status"] == "ask":
        opts = [{"v": ang["deg"], "label": f"{ang['deg']:g}° — נגזרת מהמידות הכתובות"}]
        if measured:
            opts.append({"v": round(measured[0]), "label": f"{round(measured[0])}° — נמדדת בתמונה"})
        questions.append({"key": "theta", "text": "זווית האגפים ביחס למרכז — המקורות לא מסכימים", "options": opts})
    ans = spec.get("answers", {})
    if "theta" in ans:
        ang = {**ang, "deg": float(ans["theta"]), "src": "client", "alt": [], "status": "ok"}
    rep["angle"] = ang
    U["theta"] = ang["deg"]

    # closures of chains with totals
    rep["closures"] = {}
    for c in readings.get("chains", []):
        if c.get("segments") and c.get("totals"):
            rep["closures"][c["id"]] = closure.close_chain(c["segments"], sum(c["totals"]), spec.get("close_tol", 3))

    # modules -> instances -> contour
    mods = {m["id"]: m for m in spec["modules"]}
    placed = []
    for inst in spec["instances"]:
        m = mods[inst["module"]]
        P = assemble.module_polygon(m, U)
        P = assemble.place(P, geom._ev(inst.get("rot", 0), U), inst.get("pivot_from", [0, 0]), inst.get("pivot_to", [0, 0]))
        edges = [{k: v for k, v in e.items()} for e in m["edges"]]
        placed.append({"id": inst["id"], "P": P, "edges": edges})
    V, metas, holes = assemble.outline(placed, spec.get("union_tol", 1.0))
    rep["holes"] = holes
    rep["instances"] = {x["id"]: np.round(x["P"], 1).tolist() for x in placed}

    secs = []
    inst = {i["id"]: i for i in spec["instances"]}

    def to_local(iid, q):
        i = inst[iid]
        return assemble.place([q], -geom._ev(i.get("rot", 0), U), i.get("pivot_to", [0, 0]), i.get("pivot_from", [0, 0]))[0]

    def to_global(iid, q):
        i = inst[iid]
        return assemble.place([q], geom._ev(i.get("rot", 0), U), i.get("pivot_from", [0, 0]), i.get("pivot_to", [0, 0]))[0]

    for s in spec.get("sections", []):
        ends = geom.apply_h(H, s["px"])
        if s.get("kind") == "fan":
            # a section that follows the modules: constant local Y, bends on the shared walls
            a, b = s["instances"]
            la, lb = to_local(a, ends[0]), to_local(b, ends[1])
            y = (la[1] + lb[1]) / 2
            t = math.tan(math.radians(U["theta"] / 2))
            xs = 843 - y * t
            pts = [to_global(a, [la[0], y]), to_global(a, [xs, y]), [-xs, y], [xs, y],
                   to_global(b, [-xs, y]), to_global(b, [lb[0], y])]
            # drop duplicates (shared-wall points coincide)
            P = []
            for q in pts:
                if not P or math.dist(P[-1], q) > 1:
                    P.append(q)
            secs.append({"label": s["label"], "pts": np.round(P).astype(int).tolist(), "src": "measured",
                         "check": {"local_y": [round(float(la[1])), round(float(lb[1]))]}})
        else:
            # straight section: snap to the module axis when within 2 deg, trim to the contour +140 cm
            (x0, y0), (x1, y1) = ends
            ang_s = math.degrees(math.atan2(y1 - y0, x1 - x0)) % 180
            xs_, ys_ = V[:, 0], V[:, 1]
            if abs(ang_s - 90) < 2:
                x = round((x0 + x1) / 2)
                P = [[x, ys_.max() + 140], [x, ys_.min() - 140]]
            elif min(ang_s, 180 - ang_s) < 2:
                y = round((y0 + y1) / 2)
                P = [[xs_.min() - 140, y], [xs_.max() + 140, y]]
            else:
                P = ends.round().astype(int).tolist()
            secs.append({"label": s["label"], "pts": np.round(P).astype(int).tolist(), "src": "measured"})

    angs = []
    n = len(V)
    for i in range(n):
        a, b, c = V[i - 1], V[i], V[(i + 1) % n]
        t = math.degrees(math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]))
        t = (t + 540) % 360 - 180
        inner = 180 - t
        nice = abs(inner / 90 - round(inner / 90)) < 0.0006  # orthogonal corner (±0.05°)
        angs.append({"deg": round(inner, 2), "src": "written" if nice else ang["src"],
                     "alt": [] if nice else ang["alt"], "status": "ok" if nice else ang["status"]})

    out = {
        "vertices": np.round(V, 1).tolist(),
        "sections": secs,
        "rev": spec.get("rev", 2),
        "status": "updated",
        "note": spec.get("note", ""),
        "seg": [{"conf": m.get("conf", "likely"), "src": m.get("src", "estimated"), "alt": m.get("alt", []),
                 "ref": m.get("ref", ""), "inst": m.get("module"), "edge": m.get("edge")} for m in metas],
        "ang": angs,
        "questions": questions,
        "answers": ans,
        "modules": [{"id": x["id"], "module": i["module"], "rot": round(geom._ev(i.get("rot", 0), U), 2)}
                    for x, i in zip(placed, spec["instances"])],
    }
    return out, rep


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    readings = json.load(open(sys.argv[2], encoding="utf-8"))
    od = Path(sys.argv[3])
    od.mkdir(parents=True, exist_ok=True)
    out, rep = run(spec, readings)
    json.dump(out, open(od / "outline.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(rep, open(od / "report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
    print(json.dumps({"angle": rep["angle"], "unknowns": rep["fit"]["unknowns"], "sigma": rep["fit"]["sigma"],
                      "rms_cm": rep["fit"]["rms_cm"], "n_vertices": len(out["vertices"]), "holes": rep["holes"]},
                     ensure_ascii=False, indent=1, default=float))
