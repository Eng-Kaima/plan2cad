"""Stage 0 solver: written dimension chains -> wall-face lines (least squares) -> rooms, wall gaps and the outline.
Every chain segment is a constraint between two lines; the pixel position of each line (through the plan homography)
is a weak prior, so lines no chain reaches still land where the drawing puts them.
usage: python rooms.py <chains.json> <corr.json> <out.json> [answers.json]
answers.json: {"vals": {"<chain>:<i>": cm}, "excluded": {"<chain>:<i>": true|false}}"""
import json, sys, itertools
import numpy as np, cv2

SIG = {"ok": 1.0, "likely": 3.0, "x": 10.0}
DERIVED = 5.0         # cm, a value that is not written (symmetry, a wall thickness from the image, a split): the written values win
ANSWERED = 0.2        # cm, a value the client typed or picked (outline.chainEdits / a question's answer): it holds
PRIOR = 12.0          # cm, pixel-picked face position
FLAG = 3.0            # cm residual on a written value that makes a question
WALLS = (7, 10, 15, 20, 25, 30, 40)  # 7 = thin block partition, common in old plans


def _hinv(corr):
    pairs = json.load(open(corr, encoding="utf-8"))["pairs"]
    H, _ = cv2.findHomography(np.array([p[1] for p in pairs], float), np.array([p[0] for p in pairs], float), 0)  # px -> cm
    return lambda u, v: cv2.perspectiveTransform(np.array([[[u, v]]], float), H)[0, 0]


def load(chains_path, corr):
    d = json.load(open(chains_path, encoding="utf-8")); to_cm = _hinv(corr)
    L = {}
    for ax in ("x", "y"):
        for src in (d["lines"].get(ax, {}), d.get("extra_lines", {}).get(ax, {})):
            for k, (p, at) in src.items():
                c = to_cm(p, at) if ax == "x" else to_cm(at, p)
                L[k] = (ax, float(c[0] if ax == "x" else c[1]))
    return d, L, to_cm


def solve(d, L, answers=None):
    answers = answers or {}
    anchors = [tuple(a) for a in d.get("anchors", [])] or [("x", d["outline"][0][0], 0.0), ("y", d["outline"][-1][1], 0.0)]
    vals, exc = answers.get("vals", {}), answers.get("excluded", {})
    names = list(L); idx = {k: i for i, k in enumerate(names)}
    rows, rhs, w, tags = [], [], [], []
    for c in d["chains"]:
        for i, s in enumerate(c["segs"]):
            key = f"{c['id']}:{i}"
            if exc.get(key, s.get("excluded", False)):
                continue
            r = np.zeros(len(names)); r[idx[s["to"]]] = 1; r[idx[s["from"]]] = -1
            v = float(vals.get(key, s["v"]))
            sg = ANSWERED if key in vals else DERIVED if s.get("derived") else SIG[s.get("conf", "ok")]
            rows.append(r); rhs.append(v); w.append(1 / sg); tags.append(key)
    for k in names:  # pixel priors
        r = np.zeros(len(names)); r[idx[k]] = 1; rows.append(r); rhs.append(L[k][1]); w.append(1 / PRIOR); tags.append("prior:" + k)
    for ax, k, v in anchors:  # gauge: fixed origin
        r = np.zeros(len(names)); r[idx[k]] = 1; rows.append(r); rhs.append(v); w.append(1e3); tags.append("anchor:" + k)
    A = np.array(rows) * np.array(w)[:, None]; b = np.array(rhs) * np.array(w)
    x = np.linalg.lstsq(A, b, rcond=None)[0]
    pos = {k: float(x[idx[k]]) for k in names}
    return pos, cost(d, pos, vals, exc)


def cost(d, pos, vals, exc):
    out = {}
    for c in d["chains"]:
        for i, s in enumerate(c["segs"]):
            key = f"{c['id']}:{i}"
            v = float(vals.get(key, s["v"])); got = pos[s["to"]] - pos[s["from"]]
            out[key] = {"v": v, "got": round(got, 1), "res": round(got - v, 1), "excluded": bool(exc.get(key, s.get("excluded", False)))}
    return out


def total_conflicts(d, answers):
    """a written dimension that spans two or more segments of another chain on the same axis (an overall dimension and the
    chain under it) and differs from their written sum by more than FLAG -> [(chain, i, other chain, i0, i1, sum)].
    Nothing for a value the client already answered, or when a derived / excluded segment is in the span."""
    vals, out = (answers or {}).get("vals", {}), []
    for c in d["chains"]:
        for i, s in enumerate(c["segs"]):
            k = f"{c['id']}:{i}"
            if k in vals or s.get("excluded") or s.get("derived"):
                continue
            for cc in d["chains"]:
                if cc is c or cc["axis"] != c["axis"]:
                    continue
                S = cc["segs"]
                for i0, a in enumerate(S):
                    if a["from"] != s["from"]:
                        continue
                    tot, j = 0.0, i0
                    while j < len(S):
                        if S[j].get("excluded") or S[j].get("derived") or (j > i0 and S[j]["from"] != S[j - 1]["to"]):
                            break
                        tot += float(vals.get(f"{cc['id']}:{j}", S[j]["v"]))
                        if S[j]["to"] == s["to"]:
                            if j > i0 and abs(tot - float(s["v"])) > FLAG:
                                out.append((c, i, cc, i0, j, round(tot, 1)))
                            break
                        j += 1
    return out


def _fix_keys(q):
    return {o["v"].split("=")[0] for o in q["options"]}


def questions(d, L, answers, res):
    """a chain with a written value off by more than FLAG -> options: each alt of that chain, scored by the global fit.
    An overall dimension that differs from the sum of the chain under it, with no misread alt that closes them, is asked as
    it is: which chain, which values, and two options — keep the written value / use the chain's sum."""
    vals = (answers or {}).get("vals", {})
    qs = []
    for c in d["chains"]:
        keys = [f"{c['id']}:{i}" for i in range(len(c["segs"])) if not c["segs"][i].get("derived")]
        bad = [k for k in keys if not res[k]["excluded"] and abs(res[k]["res"]) > FLAG]
        if not bad:
            continue
        # the chain's alts, plus alts of chains that share its end lines
        cands = []
        for cc in d["chains"]:
            for i, s in enumerate(cc["segs"]):
                if s.get("derived"):
                    continue
                for a in s.get("alt", []):
                    cands.append((f"{cc['id']}:{i}", a, s["v"]))
        opts = []
        for key, a, v0 in cands:
            ans = {"vals": {**answers.get("vals", {}), key: a}, "excluded": dict(answers.get("excluded", {}))}
            if ans["excluded"].get(key):
                ans["excluded"][key] = False
            _, r2 = solve(d, L, ans)
            worst = max(abs(r2[k]["res"]) for k in r2 if not r2[k]["excluded"] and k not in ans["vals"])
            opts.append({"v": f"{key}={a}", "label": f"{v0} → {a}", "worst": round(worst, 1)})
        opts.sort(key=lambda o: o["worst"])
        good = [o for o in opts if o["worst"] <= FLAG][:3]
        if good:
            cur = max(abs(res[k]["res"]) for k in bad)
            cid = c["id"]
            vs = " + ".join(format(float(vals.get(f"{cid}:{i}", s["v"])), "g") for i, s in enumerate(c["segs"]) if not s.get("excluded") and not s.get("derived"))
            qs.append({"key": c["id"], "chain": c["id"], "kind": "chain",
                       "text": f"שרשרת {c['id']} ({vs}) לא מתאימה לשאר המידות — סטייה {cur:g} ס״מ. איזו מידה נקראה לא נכון?",
                       "options": [{"v": o["v"], "label": o["label"] + (f" (נשאר {o['worst']:g})" if o["worst"] > 0.5 else "")} for o in good],
                       "default": good[0]["v"]})
    for c, i, cc, i0, i1, tot in total_conflicts(d, answers):
        k = f"{c['id']}:{i}"; v = float(c["segs"][i]["v"])
        span = {f"{cc['id']}:{j}" for j in range(i0, i1 + 1)}
        if any(_fix_keys(q) & span for q in qs):
            continue   # a misread value of the chain under it closes both: that question is the one to ask
        qs = [q for q in qs if q.get("chain") not in (c["id"], cc["id"])]
        cid = cc["id"]
        parts = " + ".join(format(float(vals.get(f"{cid}:{j}", cc["segs"][j]["v"])), "g") for j in range(i0, i1 + 1))
        qs.append({"key": k, "chain": c["id"], "kind": "total", "of": cc["id"],
                   "text": f"המידה הכתובה {v:g} (שרשרת {c['id']}) שונה מסכום שרשרת {cc['id']} באותו קטע: {parts} = {tot:g} "
                           f"(הפרש {abs(tot - v):g} ס״מ). לפי איזו לשרטט?",
                   "options": [{"v": f"{k}={v:g}", "label": f"המידה הכתובה {v:g}"},
                               {"v": f"{k}={tot:g}", "label": f"סכום השרשרת {tot:g}"}],
                   "default": f"{k}={v:g}"})
    seen, uniq = set(), []
    for q in qs:
        sig = tuple(o["v"] for o in q["options"])
        if sig not in seen:
            seen.add(sig); uniq.append(q)
    return uniq


def written_thicknesses(d, answers=None):
    """thicknesses that the plan itself states: every written chain segment up to 60 cm, with the client's answer where one
    was given. A wall as thick as one of them is what the plan says — the written dimension is the source — so it is not flagged."""
    vals = (answers or {}).get("vals", {})
    W = set()
    for c in d["chains"]:
        for i, s in enumerate(c["segs"]):
            if s.get("derived"):
                continue   # a thickness taken from the image is not one the plan states
            v = float(vals.get(f"{c['id']}:{i}", s["v"]))
            if 1 < v < 60:
                W.add(round(v))
    return W


def rooms_and_gaps(d, pos, answers=None):
    known = set(WALLS) | written_thicknesses(d, answers)
    R = []
    for r in d["rooms"]:
        x0, x1 = sorted((pos[r["x"][0]], pos[r["x"][1]])); y0, y1 = sorted((pos[r["y"][0]], pos[r["y"][1]]))
        R.append({"id": r["id"], "name": r["name"], "poly": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
                  "w": round(x1 - x0), "h": round(y1 - y0), "area": round((x1 - x0) * (y1 - y0) / 1e4, 2), "open": r.get("open", []),
                  **({"group": r["group"]} if r.get("group") else {}), **({"written": False} if r.get("written") is False else {})})
    G = []
    for a, b in itertools.combinations(R, 2):
        (ax0, ay0), (ax1, ay1) = a["poly"][0], a["poly"][2]; (bx0, by0), (bx1, by1) = b["poly"][0], b["poly"][2]
        ox = min(ax1, bx1) - max(ax0, bx0); oy = min(ay1, by1) - max(ay0, by0)
        for k, (gap, ov) in enumerate(((max(bx0 - ax1, ax0 - bx1), oy), (max(by0 - ay1, ay0 - by1), ox))):
            if ov > 30 and -1 < gap < 60:
                t = round(gap)
                st = "open" if t <= 1 else ("ok" if any(abs(t - s) <= 1 for s in known) else "bad")
                if k == 0:
                    at = [(ax1 + bx0) / 2 if bx0 >= ax1 else (bx1 + ax0) / 2, (max(ay0, by0) + min(ay1, by1)) / 2]
                else:
                    at = [(max(ax0, bx0) + min(ax1, bx1)) / 2, (ay1 + by0) / 2 if by0 >= ay1 else (by1 + ay0) / 2]
                G.append({"a": a["id"], "b": b["id"], "t": t, "status": st, "at": [round(at[0], 1), round(at[1], 1)]})
    return R, G


def run(chains_path, corr, answers=None):
    d, L, to_cm = load(chains_path, corr)
    answers = answers or {}
    pos, res = solve(d, L, answers)  # answers: {"vals": {"<chain>:<i>": cm}} — from the page: outline.chainEdits + chosen question options
    qs = questions(d, L, answers, res)
    R, G = rooms_and_gaps(d, pos, answers)
    V = [[round(pos[a], 1), round(pos[b], 1)] for a, b in d["outline"]]
    chains = []
    for c in d["chains"]:
        at = to_cm(c["at_px"], 400)[1 - (c["axis"] == "y")] if c["axis"] == "x" else to_cm(c["at_px"], 400)[0]
        if c["axis"] == "x":
            at = float(to_cm(300, c["at_px"])[1])
        segs = []
        for i, s in enumerate(c["segs"]):
            k = f"{c['id']}:{i}"
            segs.append({"v": s["v"], "conf": s.get("conf", "ok"), "alt": s.get("alt", []), "note": s.get("note", ""),
                         "a": round(pos[s["from"]], 1), "b": round(pos[s["to"]], 1), "res": res[k]["res"], "excluded": res[k]["excluded"],
                         "pergola": s.get("pergola", False), **({"derived": True} if s.get("derived") else {})})
            if k in answers.get("vals", {}) and float(answers["vals"][k]) != float(s["v"]):
                segs[-1]["chosen"] = float(answers["vals"][k])   # the client said the written value is wrong: drawn and shown as chosen
        chains.append({"id": c["id"], "axis": c["axis"], "at": round(float(at), 1), "segs": segs})
    return {"lines": {k: round(v, 1) for k, v in pos.items()}, "chains": chains, "rooms": R, "gaps": G, "vertices": V, "questions": qs,
            "maxres": max((abs(r["res"]) for r in res.values() if not r["excluded"]), default=0)}


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    ans = json.load(open(sys.argv[4], encoding="utf-8")) if len(sys.argv) > 4 else {}
    out = run(sys.argv[1], sys.argv[2], ans)
    json.dump(out, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("maxres", out["maxres"], "questions", [(q["key"], [o["label"] for o in q["options"]]) for q in out["questions"]])
    for r in out["rooms"]:
        print(r["id"], r["name"], r["w"], "x", r["h"], r["area"])
    print("gaps", [(g["a"], g["b"], g["t"], g["status"]) for g in out["gaps"]])
    print("outline", out["vertices"])
