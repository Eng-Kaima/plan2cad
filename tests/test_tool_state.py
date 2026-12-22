"""engine/tool_state.py — an update left as an asset (patch.asset) keeps the check from saying "ממתין לאישורך"."""
import sys as _s
for _o in (_s.stdout, _s.stderr):
    _o.reconfigure(encoding="utf-8")   # Hebrew on any console (1.2.4)
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TS = os.path.join(ROOT, "engine", "tool_state.py")
JOB = {"step": "upload", "dwgReader": {"checkedAt": "2026-12-14T09:59:00Z"}, "source": {"assetId": "a0", "name": "s.pdf", "sentAt": "2026-12-14T10:00:00Z"},
       "sheet": {"status": "ready", "rev": 1, "items": [{"id": "p1", "kind": "plan", "name": "קרקע", "page": 1, "px": [0, 0, 9, 9]}]}}


def run(job, floors=None):
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "state.json")
        json.dump({"job": job, "floors": floors or {}, "stages": {}}, open(f, "w", encoding="utf-8"), ensure_ascii=False)
        p = subprocess.run([sys.executable, TS, f, "--json"], capture_output=True, text=True, encoding="utf-8")
        return p.returncode, json.loads(p.stdout)


def test_no_patch_waits_for_approval():
    code, r = run(JOB)
    assert code == 0 and r["approve_open"] and r["verdict"] == "waiting_approval"


def test_pending_patch_is_busy():
    code, r = run({**JOB, "patch": {"asset": "j1", "at": "x"}})
    assert code == 1 and r["verdict"] == "busy" and not r["approve_open"] and "j1" in r["fix"]


def test_patch_error_is_inconsistent():
    code, r = run({**JOB, "patch": {"asset": "j1"}, "patchError": {"asset": "j1", "message": "HTTP 404"}})
    assert code == 1 and r["verdict"] == "inconsistent" and "HTTP 404" in r["fix"]


def test_error_of_an_older_asset_is_not_this_one():
    code, r = run({**JOB, "patch": {"asset": "j2"}, "patchError": {"asset": "j1", "message": "HTTP 404"}})
    assert r["verdict"] == "busy"


def test_pending_patch_on_a_floor():
    code, r = run(JOB, {"p1": {"n": 1, "patch": {"asset": "j3"}}})
    assert code == 1 and r["verdict"] == "busy" and "floors/p1" in r["fix"]


# ---- 1.2.0: the autopilot run and the notes step ----
KEYS = ["wall_ext", "slab", "column", "window", "door_ext", "wall_view", "wall_int", "door_int", "stairs", "sanitary", "furniture",
        "kitchen", "dims", "text", "sections"]
PLAN = {"id": "p1", "kind": "plan", "name": "קרקע", "page": 1, "px": [0, 0, 9, 9]}
DRAW = {"step": "draw", "source": JOB["source"], "sheet": {"status": "confirmed", "rev": 1, "items": [PLAN], "selected": ["p1"]}}
FINAL = {"n": 1, "step": "draw", "outline": {"status": "final", "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]}}


def auto(n, **more):
    s = {k: {"status": "auto_done"} for k in KEYS[:n]}
    s.update(more)
    return s


def run3(job, floors, stages):
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "state.json")
        json.dump({"job": job, "floors": floors, "stages": stages}, open(f, "w", encoding="utf-8"), ensure_ascii=False)
        p = subprocess.run([sys.executable, TS, f, "--json"], capture_output=True, text=True, encoding="utf-8")
        return p.returncode, json.loads(p.stdout)


def test_autopilot_working_is_busy():
    code, r = run3(DRAW, {"p1": FINAL}, {"p1": auto(3, window={"status": "working"})})
    assert code == 1 and r["verdict"] == "busy" and r["shows"] == "משרטט" and r["stage"] == "window"


ON = "2026-12-18T18:02:34Z"                                         # job.autopilotAt: when the switch went on (1.2.4)


def test_autopilot_ready_stage_waits_for_the_client():
    # a stage drawn BEFORE the switch went on waits for the client — the switch alone moves nothing (1.2.2)
    code, r = run3({**DRAW, "autopilotAt": ON}, {"p1": FINAL}, {"p1": auto(3, window={"status": "ready", "doneAt": "2026-12-18T17:59:00Z"})})
    assert code == 0 and r["verdict"] == "waiting_approval" and r["approve_open"] and r["shows"] == "מחכה לאישורך" and not r["fix"]


def test_autopilot_ok_comment_left_ready_is_inconsistent():
    """1.2.3 acceptance (failure 1): the switch on at 18:02:34, the note "בסדר" on door_int at 18:02:51; the session wrote
    "ready" + "לאישור: לחץ מאשר" by hand and the run stood 14 minutes. A stage done during the run is the run's: auto_done."""
    st = {"status": "ready", "note": "ההערה \"בסדר\" התקבלה — לא התבקש שינוי. לאישור: לחץ \"מאשר\"",
          "history": [{"at": "2026-12-18T18:02:51Z", "action": "comments", "text": "בסדר"}]}
    code, r = run3({**DRAW, "autopilot": True, "autopilotAt": ON}, {"p1": FINAL},
                   {"p1": auto(7, door_int=st)})
    assert code == 1 and r["verdict"] == "inconsistent" and r["stage"] == "door_int" and "auto_done" in r["fix"]
    code, r = run3({**DRAW, "autopilot": True}, {"p1": FINAL}, {"p1": auto(7, door_int=st)})   # no autopilotAt (on from the start)
    assert code == 1 and r["verdict"] == "inconsistent"


def test_autopilot_review_note_left_ready_is_inconsistent():
    """1.2.3 acceptance (failure 2): stairs written "ready" with a note to check, during the run — the run stood"""
    st = {"status": "ready", "note": "מדרגות: מספר השלחים נספר מהתמונה (לא כתוב)", "doneAt": "2026-12-18T18:20:58Z"}
    code, r = run3({**DRAW, "autopilot": True, "autopilotAt": ON}, {"p1": FINAL},
                   {"p1": auto(8, stairs=st)})
    assert code == 1 and r["verdict"] == "inconsistent" and r["stage"] == "stairs" and "auto_done" in r["fix"]


def test_autopilot_read_upload_left_self_fixed_is_inconsistent():
    """1.2.3 acceptance (failure 4): wall_int stayed self_fixed after Claude read the DWG. Yaakov (19.12): a corrected file
    read during the run -> auto_done (reviewed in the notes step), and the run goes on"""
    fx = {"assetId": "a9", "name": "work_1_v5.dwg", "from": "dwg", "at": "2026-12-18T17:50:05Z", "sentAt": "2026-12-18T17:50:05Z"}
    code, r = run3({**DRAW, "autopilot": True, "autopilotAt": "2026-12-18T17:40:00Z"}, {"p1": FINAL},
                   {"p1": auto(6, wall_int={"status": "self_fixed", "fixed": fx}, door_int={"status": "working"})})
    assert code == 1 and r["verdict"] == "inconsistent" and r["stage"] == "wall_int" and "auto_done" in r["fix"]
    # the switch off: the client's own file is their approval
    code, r = run3({**DRAW, "autopilot": False}, {"p1": FINAL},
                   {"p1": auto(6, wall_int={"status": "self_fixed", "fixed": fx}, door_int={"status": "ready", "doneAt": "x"})})
    assert r["verdict"] == "waiting_approval" and r["stage"] == "door_int"
    # uploaded before the switch went on: the client's
    code, r = run3({**DRAW, "autopilot": True, "autopilotAt": "2026-12-18T18:00:00Z"}, {"p1": FINAL},
                   {"p1": auto(6, wall_int={"status": "self_fixed", "fixed": fx}, door_int={"status": "working"})})
    assert r["verdict"] == "busy" and r["stage"] == "door_int"


def test_autopilot_after_the_approval_claude_goes_on():
    # the client approved (the page wrote "approved", the next stage "working" and the drawn ones "auto_done"): Claude's
    code, r = run3(DRAW, {"p1": FINAL}, {"p1": auto(3, window={"status": "approved"}, door_ext={"status": "auto_done"},
                                                     wall_view={"status": "working"})})
    assert code == 1 and r["verdict"] == "busy" and r["stage"] == "wall_view" and "'auto_done'" in r["fix"]


def test_autopilot_clarify_waits_for_the_client():
    # asked before the switch went on: waits; asked during the run: a question never stops the run (taken as an assumption)
    st = {"status": "clarify", "chat": {"status": "asked", "text": "?"}}
    code, r = run3({**DRAW, "autopilotAt": ON}, {"p1": FINAL}, {"p1": auto(3, window={**st, "doneAt": "2026-12-18T17:00:00Z"})})
    assert code == 0 and r["verdict"] == "waiting_client" and r["shows"] == "מחכה לך בשיחה" and not r["approve_open"]
    code, r = run3({**DRAW, "autopilotAt": ON}, {"p1": FINAL}, {"p1": auto(3, window={**st, "doneAt": "2026-12-18T18:10:00Z"})})
    assert code == 1 and r["verdict"] == "inconsistent" and "auto_done" in r["fix"] and r["shows"] == "מחכה לך בשיחה"


def test_answer_from_the_note_box_is_claudes():
    # the client answered Claude's question in the tool's note box: comments, the question kept (chat "asked")
    code, r = run3({**DRAW, "autopilot": False}, {"p1": FINAL},
                   {"p1": auto(3, window={"status": "comments", "chat": {"status": "asked", "text": "?"}, "feedback": {"text": "x"}})})
    assert code == 1 and r["verdict"] == "busy" and r["shows"] == "מתקן לפי ההערות…"


def test_autopilot_off_ready_waits_for_approval():
    code, r = run3({**DRAW, "autopilot": False}, {"p1": FINAL}, {"p1": auto(3, window={"status": "ready"})})
    assert code == 0 and r["verdict"] == "waiting_approval" and r["shows"] == "מחכה לאישורך"


def test_autopilot_outline_ready_waits_for_the_client():
    o = {"status": "updated", "vertices": FINAL["outline"]["vertices"], "doneAt": "2026-12-18T17:00:00Z"}   # before the switch went on
    code, r = run3({**DRAW, "autopilotAt": ON}, {"p1": {"n": 1, "step": "trace", "outline": o}}, {})
    assert code == 0 and r["verdict"] == "waiting_approval" and r["approve_open"] and r["shows"] == "מחכה לאישורך"
    code, r = run3({**DRAW, "autopilotAt": ON}, {"p1": {"n": 1, "step": "trace", "outline": {**o, "doneAt": "2026-12-18T18:30:00Z"}}}, {})
    assert code == 1 and r["verdict"] == "inconsistent" and "--assume --approve" in r["fix"]   # written during the run


def test_outline_chat_fix_and_back():
    # the client wrote in the chat on stage 0 by their own choice: outline_stage.py chat-begin, then write --chat-summary
    o = {"vertices": FINAL["outline"]["vertices"], "status": "comments", "feedback": {"text": "x"}, "chat": {"status": "fixing", "summary": "x"}}
    code, r = run3({**DRAW, "autopilot": False}, {"p1": {"n": 1, "step": "trace", "outline": o}}, {})
    assert code == 1 and r["verdict"] == "busy" and r["shows"] == "מתקן לפי מה שסוכם בשיחה…"
    o = {**o, "status": "updated", "chat": {"status": "summarized", "summary": "x"}}
    code, r = run3({**DRAW, "autopilot": False}, {"p1": {"n": 1, "step": "trace", "outline": o}}, {})
    assert code == 0 and r["verdict"] == "waiting_approval" and r["approve_open"]


def test_autopilot_all_drawn_moves_to_notes():
    code, r = run3(DRAW, {"p1": FINAL}, {"p1": auto(15)})
    assert code == 1 and r["verdict"] == "busy" and "step='notes'" in r["fix"]


def test_notes_none_waits_for_approval():
    code, r = run3({**DRAW, "step": "notes"}, {"p1": FINAL}, {"p1": auto(15)})
    assert code == 0 and r["verdict"] == "waiting_approval" and r["approve_open"] and r["shows"] == "מחכה לאישורך"


def test_notes_with_a_note_waits_for_the_client():
    code, r = run3({**DRAW, "step": "notes"}, {"p1": FINAL}, {"p1": auto(15, dims={"status": "auto_done", "clientNote": {"text": "x"}})})
    assert code == 0 and r["verdict"] == "waiting_client" and r["shows"] == "מחכה להערותיך" and r["stage"] == "dims" and not r["approve_open"]


def test_notes_outline_note():
    fl = {**FINAL, "outline": {**FINAL["outline"], "clientNote": {"text": "x"}}}
    code, r = run3({**DRAW, "step": "notes"}, {"p1": fl}, {"p1": auto(15)})
    assert r["verdict"] == "waiting_client" and r["stage"] == "outline"


def test_notes_fixing_is_busy():
    code, r = run3({**DRAW, "step": "notes"}, {"p1": FINAL}, {"p1": auto(15, window={"status": "fixing", "clientNote": {"text": "x"}})})
    assert code == 1 and r["verdict"] == "busy" and r["shows"] == "מתקן" and "fixedAt" in r["fix"] and "fixResult" in r["fix"] and "p1/window" in r["fix"]


# ---- 1.2.3 ----
def test_dwg_reader_not_checked_is_inconsistent():
    """before the plans are confirmed, a job with no job.dwgReader: the session has not checked that the DWG reader went out
    with the tool (1.2.1 and 1.2.2 acceptance: index.html only) — not "ממתין לאישורך" until it is checked"""
    job = {k: v for k, v in JOB.items() if k != "dwgReader"}
    code, r = run(job)
    assert code == 1 and r["verdict"] == "inconsistent" and "libredwg-web.wasm" in r["fix"] and "dwgReader" in r["fix"]
    code, r = run({**DRAW})                                         # after the confirmation the check is not repeated
    assert r["verdict"] != "inconsistent" or "dwgReader" not in (r["fix"] or "")


def test_every_check_says_the_language():
    """the chat line's language comes with every check (1.2.2 acceptance: English to a client who wrote Hebrew)"""
    code, r = run(JOB)
    assert "עברית" in r["say"]
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "state.json")
        json.dump({"job": JOB, "floors": {}, "stages": {}}, open(f, "w", encoding="utf-8"), ensure_ascii=False)
        out = subprocess.run([sys.executable, TS, f], capture_output=True, text=True, encoding="utf-8").stdout
    assert out.splitlines()[-1].startswith("SAY: ")


def test_stage0_question_is_a_clarification():
    """a question of stage 0 waits in the chat or in the note box, like a category's clarify; the fix names --answer"""
    o = {"status": "updated", "vertices": FINAL["outline"]["vertices"],
         "questions": [{"key": "VR:2", "text": "שרשרת VR לא נסגרת", "options": [{"v": "VR:2=255", "label": "255"}]}]}
    code, r = run3({**DRAW, "autopilot": False}, {"p1": {"n": 1, "step": "trace", "outline": o}}, {})
    assert code == 0 and r["verdict"] == "waiting_client" and r["shows"] == "מחכה לך בשיחה" and not r["approve_open"]
    assert "--answer=VR:2=" in r["fix"] and r["question"] == "שרשרת VR לא נסגרת"
    code, r = run3({**DRAW, "autopilot": False}, {"p1": {"n": 1, "step": "trace", "outline": {**o, "answers": {"VR:2": "VR:2=255"}}}}, {})
    assert r["approve_open"] and r["verdict"] == "waiting_approval"
    code, r = run3({**DRAW, "autopilotAt": ON}, {"p1": {"n": 1, "step": "trace", "outline": {**o, "doneAt": "2026-12-18T18:30:00Z"}}}, {})
    assert r["verdict"] == "inconsistent" and r["shows"] == "מחכה לך בשיחה"   # the switch on: a question of the run is an assumption



def test_no_instruction_writes_english_to_the_client():
    """1.2.3 acceptance (failure 3): interim chat lines in English. No text the session follows tells it to write English, the
    language rule opens the skill and names the interim lines, and every check repeats it"""
    import glob, re
    files = [os.path.join(ROOT, "skills", "plan2cad", "SKILL.md")] + glob.glob(os.path.join(ROOT, "prompts", "*.md"))
    bad = re.compile(r"(write|answer|reply|respond|say|tell)[^.\n]{0,40}\bin english|(כתוב|השב|תענה)\s+באנגלית", re.I)
    for f in files:
        for n, line in enumerate(open(f, encoding="utf-8"), 1):
            assert not bad.search(line), f"{f}:{n}: {line.strip()[:120]}"
    body = open(files[0], encoding="utf-8").read().split("---", 2)[2].strip().splitlines()
    first = next(l for l in body if l.strip() and not l.startswith("#"))
    assert first.startswith("**Language") and "no interim messages" in first and "between tool calls" in first and "Hebrew" in first, first
    assert "subagent runs in the background" in first and "NO text" in first, first   # 1.2.4 full run: 9 English lines while waiting
    code, r = run(JOB)
    assert "בלי הודעות ביניים" in r["say"] and "עברית" in r["say"] and "סוכן משנה ברקע" in r["say"]


if __name__ == "__main__":
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    bad = 0
    for k, t in tests:
        try:
            t(); print("ok  ", k)
        except AssertionError as e:
            bad += 1; print("FAIL", k, e)
    print(f"{len(tests) - bad} of {len(tests)} passed")
    sys.exit(1 if bad else 0)
