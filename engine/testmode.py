"""Test mode (job.test): a short run of the whole loop for an acceptance check — the tool, the wakes, the store, the session and
the checks are the real ones; only the readings are canned, so every stage takes seconds and no image is read. The plan is a
small synthetic one (two rooms) whose overall dimension does not agree with its chain: stage 0 asks a question.
In test mode the session runs these commands in place of the worker (SKILL.md, "מצב בדיקה"):

usage: python testmode.py sheet   <J> <cmd_id>                       the sheet: one plan, whatever file was uploaded
       python testmode.py outline <F> <cmd_id> [outline_stage write options: --prev= --answer= --chat-summary= --approve ...]
       python testmode.py stage   <F> <category> <cmd_id> [stage_run options: --chat-summary= --from-note --result= ...]
       python testmode.py run     <F> <cmd_id> [--cat=<category>] [stage_run options]   one wake of the draw step: the stage, then
                                  with the switch on every open category (one upload: the last work_dxf)
Each prints the OUT line of the script it runs; the result file is the usual one and is written to the store the usual way.

The canned run carries what the 1.2.3 acceptance needed and did not get: a question on stage 0 (T:0), a question on door_int
(--clarify; with the switch on it is an assumption) and a note to check on stairs ("לבדיקה") — with the switch on none of
them may stop the run."""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

STAIRS_NOTE = "מדרגות: מספר השלחים נספר מהתמונה (לא כתוב)"
DOOR_Q = "האם המעבר בין שני החדרים הוא דלת?"
PLAN = "תוכנית בדיקה"


def sheet(J, cmd_id):
    import sheet as SH
    from PIL import Image, ImageDraw
    os.makedirs(J, exist_ok=True)
    im = Image.new("RGB", (2400, 1600), "white"); d = ImageDraw.Draw(im)
    d.rectangle((300, 300, 2100, 1300), outline="black", width=8); d.line((1200, 300, 1200, 1300), fill="black", width=6)
    src = os.path.join(J, "test_sheet.png"); im.save(src)
    P = SH.prep(src, J)["pages"]; s = P[0]["scale"]
    items = [{"kind": "plan", "name": PLAN, "page": 1, "px": [round(v * s) for v in (200, 200, 2200, 1400)], "dims": "ok"}]
    json.dump({"items": items}, open(os.path.join(J, "sheet", "sheet.json"), "w", encoding="utf-8"), ensure_ascii=False)
    out = os.path.join(J, "out", f"{cmd_id}.json")
    SH.write(J, out=out, result="מצב בדיקה: נמצאה תוכנית אחת")
    print("OUT", out)
    return out


def _plan(F):
    """two rooms in 20-walls, 2 cm / px; the overall dimension (T, 1264) does not agree with the chain (H, 1242): a question"""
    from PIL import Image
    X = {"o0": 0, "i0": 20, "a": 620, "b": 630, "i1": 1222, "o1": 1242}
    Y = {"bot_o": 0, "bot_i": 20, "top_i": 380, "top_o": 400}
    px = lambda x: x / 2; py = lambda y: 300 - y / 2
    segs = [{"from": "o0", "to": "i0", "v": 20}, {"from": "i0", "to": "a", "v": 600}, {"from": "a", "to": "b", "v": 10},
            {"from": "b", "to": "i1", "v": 592}, {"from": "i1", "to": "o1", "v": 20}]
    d = {"lines": {"x": {k: [px(v), 150] for k, v in X.items()}, "y": {k: [py(v), 150] for k, v in Y.items()}},
         "chains": [{"id": "H", "axis": "x", "at_px": 0, "segs": segs}, {"id": "T", "axis": "x", "at_px": 0, "segs": [{"from": "o0", "to": "o1", "v": 1264}]},
                    {"id": "V", "axis": "y", "at_px": 0, "segs": [{"from": "bot_o", "to": "top_o", "v": 400}]}],
         "rooms": [{"id": "A", "name": "חדר א", "x": ["i0", "a"], "y": ["bot_i", "top_i"]}, {"id": "B", "name": "חדר ב", "x": ["b", "i1"], "y": ["bot_i", "top_i"]}],
         "outline": [["o0", "bot_o"], ["o1", "bot_o"], ["o1", "top_o"], ["o0", "top_o"]], "anchors": [["x", "o0", 0], ["y", "bot_o", 0]]}
    corr = {"pairs": [[[0, 0], [0, 300]], [[1242, 0], [621, 300]], [[1242, 400], [621, 100]], [[0, 400], [0, 100]]]}
    json.dump(d, open(os.path.join(F, "chains.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(corr, open(os.path.join(F, "corr.json"), "w", encoding="utf-8"))
    if not os.path.exists(os.path.join(F, "work.jpg")):
        Image.new("RGB", (700, 400), "white").save(os.path.join(F, "work.jpg"))


def outline(F, cmd_id, opts):
    import read_plan as R, outline_stage as OS
    os.makedirs(F, exist_ok=True)
    if not os.path.exists(os.path.join(F, "chains.json")):
        _plan(F)
    R.solve(F)
    out = os.path.join(F, "out", f"{cmd_id}.json")
    job_id = next((o.split("=", 1)[1] for o in opts if o.startswith("--job-id=")), "plan2cad")
    rest = [o for o in opts if not o.startswith("--job-id=") and not o.startswith("--out=")]
    if not any(o.startswith("--result=") for o in rest):
        rest.append("--result=מצב בדיקה: שלב 0 שורטט")
    OS.main(["write", os.path.join(F, "rooms.json"), os.path.join(F, "draw"), job_id, "--out=" + out] + rest)
    print("OUT", out)
    return out


def stage(F, cat, cmd_id, opts):
    import stage_run
    args = [F, cat, cmd_id] + opts
    if cat == "door_int" and not any(o.startswith(("--clarify", "--from-note", "--chat-summary")) for o in opts):
        args.append("--clarify=" + DOOR_Q)
    res = stage_run.main(args)
    st = res.get("stages", {}).get("stairs")
    if st and "status" in st and not any(o == "--from-note" for o in opts):   # a note to check, as in the 1.2.3 acceptance
        st["note"] = STAIRS_NOTE
        p = os.path.join(F, "out", f"{cmd_id}.json")
        json.dump(res, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return res


def run(F, cmd_id, opts):
    """the round of one wake in the draw step: the stage the command is about (its category from --cat=, else the first open
    one) with the command's options, then — when the switch is on in the store — every category still open, each with its
    own command id <cmd_id>-<category>. All the stages in <F>/out/<cmd_id>.json, with the last work_dxf (one upload)."""
    import tool_state
    order = [k for k, _ in tool_state.ROLES]
    cat = next((o.split("=", 1)[1] for o in opts if o.startswith("--cat=")), None)
    opts = [o for o in opts if not o.startswith("--cat=")]
    done = {}
    for p in sorted(glob.glob(os.path.join(F, "out", "*.json")), key=os.path.getmtime):
        try:
            done.update({k: v for k, v in (json.load(open(p, encoding="utf-8")).get("stages") or {}).items() if v.get("status")})
        except (ValueError, AttributeError):
            pass
    cat = cat or next(k for k in order if done.get(k, {}).get("status") in (None, "pending", "ready", "clarify"))
    res = stage(F, cat, cmd_id, opts); stages = dict(res.get("stages") or {}); last = res
    if tool_state.store_autopilot(F):
        jid = [o for o in opts if o.startswith("--job-id=")]
        for k in order:
            if k in stages or done.get(k, {}).get("status") in ("approved", "auto_done", "self_fixed", "skip"):
                continue
            last = stage(F, k, f"{cmd_id}-{k}", jid); stages.update(last.get("stages") or {})
    out = {**res, "stages": stages, "work_dxf": last.get("work_dxf") or res.get("work_dxf"),
           "result": f"מצב בדיקה: {len(stages)} שלבים" + (" (טייס)" if len(stages) > 1 else "")}
    json.dump(out, open(os.path.join(F, "out", f"{cmd_id}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("OUT " + os.path.join(F, "out", f"{cmd_id}.json"))
    return out


def main(argv):
    if len(argv) >= 3 and argv[0] == "run":
        run(argv[1], argv[2], argv[3:]); return 0
    if len(argv) < 3 or argv[0] not in ("sheet", "outline", "stage"):
        print(__doc__); return 64
    if argv[0] == "sheet":
        sheet(argv[1], argv[2])
    elif argv[0] == "outline":
        outline(argv[1], argv[2], argv[3:])
    else:
        stage(argv[1], argv[2], argv[3], argv[4:])
    return 0


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    sys.exit(main(sys.argv[1:]))
