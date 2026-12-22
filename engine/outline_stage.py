"""Stage 0: outline + section lines into work.dxf, so the client can edit them in AutoCAD ("ערכתי באוטוקד"),
and the complete update of the floor's outline as a file. The tool opens "מאשר" by outline.status, so status and rev are written
HERE and never typed by hand: send the file to the store as it is: upload it as an asset and write {patch:{asset}} on the floor document — the tool page writes it (SKILL.md, "עדכון דרך נכס").

usage: python outline_stage.py write <rooms.json | outline.json> <out_dir> [job_id]
                                     [--prev=<floor.json | outline.json>] [--approve] [--assume] [--note=TEXT] [--chat-summary=TEXT]
                                     [--answer=<question key>=<option value> ...]
                                     [--out=<floor folder>/out/<cmd_id>.json] [--result=TEXT]
       python outline_stage.py read  <work.dxf> <model.json> [--prev=...] [--out=...] [--result=TEXT] [--note=TEXT]
       python outline_stage.py chat-begin --chat-summary=TEXT --out=<floor folder>/out/<cmd_id>.json

The outline belongs to a FLOOR: the update is sent to the floor's document, plan2cad/job/floors/<plan id>
(every floor is drawn in its own folder, <job folder>/<plan id>).

write -> work.dxf + model.json + the update of the floor document: {"outline": {...}} — the solve's fields, the client's
         own fields from --prev (choice, answers, chainEdits, sections, feedback), rev = previous + 1, status "updated".
         --approve (the client asked to approve with changes): status "final" and step "draw" when the outline closes
         and every question is answered — the page's own rule; otherwise "updated" and the tool shows what is missing.
         --chat-summary: what was agreed in the chat, one line — the tool shows "סוכם בשיחה: …" on this outline.
         --assume (autopilot): a question does not stop the work. Every question the client has not answered gets its
         default (q.default, else its first option) — a dimension answer is solved with at once (read_plan.solve in the
         floor folder, when rooms.json sits there beside chains.json and work.jpg) — and stays in outline.questions with
         "assumed": true and "answer": <the option>; the answer is in outline.answers, so the outline is ready for approval
         (status "updated"; with --approve, "final") and the notes screen shows each assumption.
         --answer=<key>=<v> (repeatable): the client answered a question of stage 0 — in the chat, or in the note box
         ("הבהרה כאן", outline:comments with outline.feedback) — the tool asks it as a clarification, like a category's, not
         as buttons. <v> is the option's value (q.options[].v; a dimension answer "<chain>:<i>=<cm>" is solved with at once,
         as with --assume). The question stays in outline.questions with "answer"; outline.answers carries it. A key with no
         open question stops the script. With --chat-summary the tool shows "סוכם בשיחה: …".
         outline.note: what the client must check on stage 0, in Hebrew (the reader's warnings that concern the client);
         --note replaces it.
         The update is saved as <out_dir>/outline_update.json and, with --out, as <out>/<cmd_id>.job.json, named in
         the result file as "job_file".
read  -> prints the closed A-FLOR-OTLN polyline + section lines (cm) of the file the client saved;
         with --out: the update after "ערכתי באוטוקד" (status "final", step "draw"), as "job_file" too;
         --note: outline.note — what the client changed, one line (upload_read.py summary).
chat-begin -> the client and Claude agreed in the chat and the fix of the outline starts now: a job_file that sets only
         status "comments", the agreed line as feedback and chat — the tool shows work on stage 0 and locks "מאשר".
The store MERGES nested objects on update — it does not replace them — so the update carries {"__delete__": true} for the
fields the new outline consumed (dirty, request, lengths); typed by hand, they would stay in the store. "chat" is written
on every update, as an object with all its fields or null (null replaces a field).
--prev  the floor document as read from the store (ArtifactData get ... out_dir=<job>/db/<cmd_id> ->
        .../plan2cad/job/floors/<plan id>.json), or an outline
--out   the command's result file: the update is merged into its "job" (the file is created when missing)"""
import datetime
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tool_state  # noqa: E402

# what a solve (read_plan.solve -> rooms.json) or the outline engine gives; each replaces the previous value
SOLVED = ("chains", "rooms", "gaps", "vertices", "questions", "unassigned", "maxres", "seg", "ang", "sections")
# fields of the previous outline that a new one consumes: the page's request flags, and edge lengths typed over the old geometry
CONSUMED = ("dirty", "request", "lengths", "status", "rev", "note", "chat")


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def chat(status, text=None, summary=None):
    """the outline's chat state as the tool reads it — always every field, so a merge in the store leaves nothing of an earlier one"""
    return {"status": status, "text": text, "summary": summary, "at": _now()}


def prev_outline(path):
    """the outline as it is in the store: from the floor's document, or from an outline file"""
    if not path or not os.path.exists(path):
        return {}
    d = tool_state.load_doc(path)
    if "vertices" in d:
        return d
    return d.get("outline") or {}


NOTE_MAX = 100


def client_note(warnings):
    """outline.note — shown to the client on stage 0: only what they must check on the drawing, in Hebrew, at most NOTE_MAX
    characters. The reader's own warnings (a line drawn the wrong way, a note to mark as derived) are not the client's."""
    items = []
    for w in warnings or []:
        if "no written dimension" in w:
            n = len([x for x in w.split(":", 1)[-1].split(",") if x.strip()])
            items.append(f"{n} קווי קיר בלי מידה כתובה — מוקמו לפי התמונה, בדוק אותם" if n > 1 else "קו קיר בלי מידה כתובה — מוקם לפי התמונה, בדוק אותו")
        elif not any("a" <= ch.lower() <= "z" for ch in w):
            items.append(w)   # already said in Hebrew
    import stage_run
    return stage_run.short_note(items, NOTE_MAX)


def update(solved, prev=None, status="updated", note=None, chat_summary=None):
    """the complete outline after Claude computed it again"""
    prev = prev or {}
    o = {k: v for k, v in prev.items() if k not in CONSUMED}
    for k in SOLVED:
        if k in solved:
            o[k] = solved[k]
    o["note"] = note if note is not None else client_note(solved.get("warnings"))
    o["rev"] = int(prev.get("rev") or 0) + 1
    o["status"] = status
    o["chat"] = chat("summarized", summary=chat_summary) if chat_summary else None
    return o


def job_patch(o, approve=False):
    """fields of plan2cad/job to set. Approval moves the job to the drawing step in the same write —
    an approved outline with the step still on stage 0 leaves the client nothing to press."""
    if approve and not tool_state.outline_blockers(o):
        o["status"] = "final"
        now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        return {"outline": o, "step": "draw", "traceFinalAt": now}
    return {"outline": o}


def store_update(patch):
    """the patch as the store takes it: an update merges into the outline that is there, so what the new outline
    consumed is removed explicitly (removing a field that is not there changes nothing)"""
    o = dict(patch["outline"])
    for k in ("dirty", "request", "lengths"):
        o.setdefault(k, {"__delete__": True})
    return {**patch, "outline": o}


def _dump(obj, path):
    """write next to the file and replace it only after the dump succeeded (a failed dump once left model.json cut)"""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def merge_out(out_path, patch, work_dxf=None, result=None):
    """the command's result file: the outline update goes to a file of its own ("job_file") — the session sends that file
    to the store as it is; "job" and "floor" in the result file stay for the few small fields the worker adds
    (job: hebFont; floor: outlineEta, frame)"""
    res = {"result": "", "job": {}, "floor": {}, "stages": {}, "previews": {}, "work_dxf": None, "bg": None}
    if os.path.exists(out_path):
        res.update(json.load(open(out_path, encoding="utf-8")))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    res["job_file"] = os.path.splitext(out_path)[0] + ".job.json"
    _dump(store_update(patch), res["job_file"])
    if work_dxf:
        res["work_dxf"] = str(work_dxf)
    if result is not None:
        res["result"] = result
    _dump(res, out_path)
    return res


def chat_begin(summary, out, result=None):
    """the fix agreed in the chat starts: only status, feedback and chat change — the store merges them into the outline that is there"""
    if not summary or not out:
        raise SystemExit("chat-begin needs --chat-summary=<what was agreed, one line> and --out=<result file>")
    patch = {"outline": {"status": "comments", "feedback": {"at": _now(), "text": summary, "images": []}, "chat": chat("fixing", summary=summary)}}
    res = {"result": "", "job": {}, "floor": {}, "stages": {}, "previews": {}, "work_dxf": None, "bg": None}
    if os.path.exists(out):
        res.update(json.load(open(out, encoding="utf-8")))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    res["job_file"] = os.path.splitext(out)[0] + ".job.json"
    _dump(patch, res["job_file"])
    if result is not None:
        res["result"] = result
    _dump(res, out)
    print("OUTLINE", "status=comments", "chat=fixing", "job_file", res["job_file"])
    return patch


def default_answer(q):
    return q.get("default") or ((q.get("options") or [{}])[0].get("v"))


def assume(o, outline_path, prev=None, rounds=3, given=None):
    """autopilot: every question the client has not answered gets its default answer. A dimension answer ("<chain>:<i>=<cm>")
    is solved with at once when the outline is a floor's rooms.json (chains.json and work.jpg beside it), so the drawing
    follows the assumption. -> (the outline with every question marked "assumed": true and "answer", {key: answer})
    given={key: answer}: the client's own answers (in the chat or in the note box, --answer): only those questions are
    answered, marked "answer" without "assumed"; the others stay open."""
    import read_plan
    po = prev_outline(prev)
    done = {**(po.get("answers") or {}), **{k: v for k, v in (po.get("choice") or {}).items() if v is not None}}
    job = Path(outline_path).parent
    can_solve = (job / "chains.json").exists() and (job / "work.jpg").exists() and Path(outline_path).name == "rooms.json"
    got, asked = {}, {}
    for _ in range(rounds):
        pick = (lambda q: given.get(q.get("key"))) if given is not None else default_answer
        new = [q for q in o.get("questions") or [] if (given is not None or q.get("key") not in done) and q.get("key") not in got
               and pick(q) is not None]
        if not new:
            break
        for q in new:
            got[q["key"]] = pick(q); asked[q["key"]] = q
        dims = [v for v in got.values() if isinstance(v, str) and "=" in v and ":" in v.split("=")[0]]
        if not (dims and can_solve):
            break
        ans = read_plan.answers_from({"outline": {**po, "answers": {**(po.get("answers") or {}), **got}}})
        json.dump(ans, open(job / "answers.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        o = read_plan.solve(str(job), ans)
    keep = [q for q in o.get("questions") or [] if q.get("key") not in got]
    o = dict(o)
    o["questions"] = keep + [{**q, **({} if given is not None else {"assumed": True}), "answer": got[k]} for k, q in asked.items()]
    return o, got


def write(outline_path, od, job_id="plan2cad", prev=None, approve=False, note=None, out=None, result=None, chat_summary=None, assumed=False,
          answers=None):
    import cad
    o = json.load(open(outline_path, encoding="utf-8")); od = Path(od); od.mkdir(parents=True, exist_ok=True)
    got = {}
    if answers:   # the client answered a question of stage 0 in the chat or in the note box — the same way as a category's
        o, got = assume(o, outline_path, prev, given=answers)
        missing = sorted(set(answers) - set(got))
        if missing:
            raise SystemExit(f"--answer: no open question {missing} in this outline — keys: {[q.get('key') for q in o.get('questions') or []]}")
    if assumed:
        o, more = assume(o, outline_path, prev)
        got = {**got, **more}
    upd = update(o, prev_outline(prev), note=note, chat_summary=chat_summary)
    upd["doneAt"] = _now()   # when the script wrote it — tool_state tells an outline of the run from one written before the switch
    if got:
        upd["answers"] = {**(upd.get("answers") or {}), **got}
    patch = job_patch(upd, approve)
    doc = cad.new_doc(job_id); msp = doc.modelspace()
    e = cad.add_closed(msp, upd["vertices"], "A-FLOR-OTLN")
    secs = []
    for s in upd.get("sections") or []:
        pl = msp.add_lwpolyline([tuple(map(float, p)) for p in s["pts"]], dxfattribs={"layer": "A-ANNO-SYMB", "linetype": "DASHDOT"})
        secs.append({"label": s["label"], "handle": pl.dxf.handle})
    model = {"units": "cm", "outline_rev": upd["rev"],
             "categories": {"outline": {"status": "ready", "entities": [{"handle": e.dxf.handle, "kind": "outline", "n": len(upd["vertices"])}],
                                        "sections": secs}}}
    cad.save(doc, od / "work.dxf", model, od / "model.json")
    _dump(store_update(patch), od / "outline_update.json")
    jf = merge_out(out, patch, od / "work.dxf", result)["job_file"] if out else od / "outline_update.json"
    print("work.dxf", e.dxf.handle, len(secs), "sections")
    print("OUTLINE", f"status={upd['status']}", f"rev={upd['rev']}", f"step={patch.get('step', '-')}", "job_file", jf)
    for k, v in got.items():
        print("ANSWERED" if answers and k in answers else "ASSUMED", k, v)
    return patch


def read(dxf_path, model_path, prev=None, out=None, result=None, note=None):
    import ezdxf
    doc = ezdxf.readfile(dxf_path); msp = doc.modelspace(); m = json.load(open(model_path, encoding="utf-8"))
    oc = m["categories"]["outline"]
    by = {e.dxf.handle: e for e in msp}
    h = oc["entities"][0]["handle"]
    e = by.get(h)
    if e is None:  # handle lost (redrawn): take the largest closed polyline on the layer
        cands = [x for x in msp.query('LWPOLYLINE[layer=="A-FLOR-OTLN"]') if x.closed]
        e = max(cands, key=lambda x: abs(ezdxf.math.area([p[:2] for p in x.get_points()]))) if cands else None
    V = [[round(p[0], 1), round(p[1], 1)] for p in e.get_points()] if e is not None else None
    secs = [{"label": s["label"], "pts": [[round(p[0]), round(p[1])] for p in by[s["handle"]].get_points()]} for s in oc["sections"] if s["handle"] in by]
    got = {"vertices": V, "sections": secs}
    print(json.dumps(got))
    if out:
        if not V:
            raise SystemExit("no closed A-FLOR-OTLN polyline in the file — nothing to approve; report the error to the client")
        upd = update(got, prev_outline(prev), status="final", note=note)
        now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        jf = merge_out(out, {"outline": upd, "step": "draw", "traceFinalAt": now}, None, result)["job_file"]
        print("OUTLINE", "status=final", f"rev={upd['rev']}", "step=draw", "job_file", jf)
    return got


def main(argv):
    pos = [a for a in argv if not a.startswith("--")]
    opt = {a[2:].split("=", 1)[0]: (a.split("=", 1)[1] if "=" in a else True) for a in argv if a.startswith("--")}
    s = lambda k: opt[k] if isinstance(opt.get(k), str) else None  # an option given without "=value" carries nothing
    if pos[:1] == ["chat-begin"]:
        chat_begin(s("chat-summary"), s("out"), result=s("result"))
        return 0
    if len(pos) < 3 or pos[0] not in ("write", "read"):
        print(__doc__); return 64
    if pos[0] == "write":
        if tool_state.store_autopilot(os.path.dirname(os.path.abspath(pos[1]))):   # the switch on in the store: the run's (1.2.4)
            opt["assume"] = opt["approve"] = True
        write(pos[1], pos[2], pos[3] if len(pos) > 3 else "plan2cad", prev=s("prev"), approve=bool(opt.get("approve")),
              note=s("note"), out=s("out"), result=s("result"), chat_summary=s("chat-summary"), assumed=bool(opt.get("assume")),
              answers=dict(a[len("--answer="):].split("=", 1) for a in argv if a.startswith("--answer=")) or None)   # a dimension answer keeps its own "="
    else:
        read(pos[1], pos[2], prev=s("prev"), out=s("out"), result=s("result"), note=s("note"))
    return 0


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    sys.exit(main(sys.argv[1:]))
