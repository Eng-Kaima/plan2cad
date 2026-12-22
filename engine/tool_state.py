"""What the tool page shows for a state of its database — the check that runs before the chat line of every command.
The page alone decides what is open: "מאשר" opens only for what is ready for the client's approval. This script applies the
page's own rules (ui/plan2cad.html: uploadState, heldFix, outlineState, outlineBlock, activeFloorId, currentStage) to the documents
as they are in the store, so the chat never says "ממתין לאישורך" while the tool shows something else. Standard library only.

The work is a job (the uploaded file, the plans found in it, the layers) and its floors: every plan the client marked on the
confirmation screen is a floor with its own outline (stage 0), 15 categories and DXF. The floor on screen is the first one
whose categories are not all approved (or finished by the autopilot: "auto_done").
With the autopilot on (job.autopilot, on when missing) Claude draws without stopping and writes every stage it finished during
the run "auto_done" (stage 0: approved, "final"). So a stage "ready" (stage 0: "updated") always waits for the client, whatever the
switch says — it is a stage drawn before the switch went on; the client's "מאשר" goes on with the run (the page marks the other
ready stages of the floor "auto_done" and wakes Claude). Only every floor drawn with the step still "draw" is Claude's (busy:
write job.step "notes"). The notes step (job.step "notes") waits for the client's notes (clientNote per stage), or for
"מאשר" when there is none; a stage in "fixing" is Claude's.

usage: python tool_state.py <db_dir> [--expect=approve] [--json]
  <db_dir> = the out_dir of the read-back after the command's writes — a NEW directory for every command (<job>/db/<cmd_id>):
      ArtifactData get  collection=plan2cad doc_id=job                    -> <db_dir>/plan2cad/job.json
      ArtifactData list collection=plan2cad/job/floors                    -> <db_dir>/plan2cad/job/floors/<plan id>.json
      ArtifactData list collection=plan2cad/job/floors/<plan id>/stages   -> <db_dir>/plan2cad/job/floors/<plan id>/stages/<key>.json
                                                                             (one list for every marked plan)
  A read with out_dir saves each document's fields as they are; it never removes the file of a document that was deleted
  since — hence the new directory. (A single JSON file {"job": {...}, "floors": {...}, "stages": {"<plan id>": {...}}} is accepted too.)
prints:  TOOL floor=<..> stage=<..> | shows="<text in the tool>" | approve=open|closed | verdict=<..> [| fix: <what to write>]
         SAY: <the language of the chat line> ("say" with --json)
         Before the plans are confirmed (job.step "upload") a job with no job.dwgReader is "inconsistent": the session has not
         checked that the DWG reader went out with the tool (SKILL.md, "הפעלה" 4).
exit 0  the tool waits for the client or is finished (verdict waiting_approval / waiting_client / done)
exit 1  the tool still shows work in progress, or a state the client cannot leave (verdict busy / inconsistent):
        write what is missing and run again, or report an error — never "ממתין לאישורך"
exit 2  --expect=approve was given and "מאשר" is not open"""
import glob
import json
import math
import os
import sys

# drawing categories in the tool's order (ui ROLES) with the label the tool shows
ROLES = [("wall_ext", "קירות חוץ"), ("slab", "רצפות / תקרות"), ("column", "עמודים"), ("window", "חלונות"),
         ("door_ext", "דלתות חוץ"), ("wall_view", "קיר במבט"), ("wall_int", "מחיצות פנים"), ("door_int", "דלתות פנים"),
         ("stairs", "מדרגות"), ("sanitary", "כלים סניטריים"), ("furniture", "ריהוט"), ("kitchen", "מטבח"),
         ("dims", "מידות"), ("text", "טקסטים"), ("sections", "סימון חתכים")]
DONE = ("approved", "self_fixed", "skip", "auto_done")   # auto_done: drawn by the autopilot, reviewed in the notes step
# the upload step: what the tool says while no plan is being drawn yet
U_TXT = {"none": "העלה תמונה או PDF של התוכנית", "held": "הקובץ הועלה", "detecting": "מזהה את התוכניות בקובץ…",
         "unreadable": "המידות בקובץ לא קריאות — העלה סריקה איכותית יותר",
         "empty": "לא נמצאה תוכנית בקובץ — העלה קובץ אחר", "confirmed": "ממשיך לשרטוט…"}
# stage 0 of a floor: a request the page opened and Claude has not answered yet
O_BUSY = ("analyzing", "update_requested", "comments", "approve_requested", "self_fixed")
O_TXT = {"analyzing": "מנתח את התמונה…", "updated": "מחכה לאישורך", "update_requested": "מעדכן…", "comments": "מתקן לפי ההערות…",
         "approve_requested": "מעדכן לפי השינויים שלך וממשיך…", "self_fixed": "קורא את הקונטור מהקובץ שערכת…",
         "final": "אושר — ממשיך לשרטוט…"}
CHAT_FIX = "מתקן לפי מה שסוכם בשיחה…"   # the fix that was agreed in the chat is running (chat.status "fixing")
# an edited file was uploaded and Claude was not told (the send that follows a file pick is refused): the tool shows no work,
# and offers "שלח ל-Claude" until the file carries sentAt
HELD_FIX = "הקובץ הועלה"
# the autopilot (job.autopilot, on when missing): Claude draws every stage of every floor without stopping; a stage it finished in
# the run is "auto_done". Every floor drawn and the step not moved to the notes yet is Claude's (ui: renderDraw "run")
RUN = "משרטט"
# the notes step (job.step "notes"): a note per stage (clientNote; stage 0: outline.clientNote), fixed on the client's press
N_KEYS = ["outline"] + [k for k, _ in ROLES]
N_TXT = {"fixing": "מתקן", "notes": "מחכה להערותיך", "none": "מחכה לאישורך"}
CLOSE_TOL = 0.5  # cm


def load_doc(path):
    """The fields of a document, from the JSON file a read with out_dir saved (the file holds the fields as they are)."""
    return json.load(open(path, encoding="utf-8"))


def load_state(src):
    """-> (job fields, {plan id: floor fields}, {plan id: {category: stage fields}}) from a read-back directory or one combined JSON file"""
    if os.path.isfile(src):
        d = json.load(open(src, encoding="utf-8"))
        return d.get("job") or {}, d.get("floors") or {}, d.get("stages") or {}
    jp = os.path.join(src, "plan2cad", "job.json")
    job = load_doc(jp) if os.path.exists(jp) else {}
    fd = os.path.join(src, "plan2cad", "job", "floors")
    floors, stages = {}, {}
    for f in glob.glob(os.path.join(fd, "*.json")):
        floors[os.path.splitext(os.path.basename(f))[0]] = load_doc(f)
    for f in glob.glob(os.path.join(fd, "*", "stages", "*.json")):
        fid = os.path.basename(os.path.dirname(os.path.dirname(f)))
        stages.setdefault(fid, {})[os.path.splitext(os.path.basename(f))[0]] = load_doc(f)
    return job, floors, stages


def _pos(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0


def all_plans(job):
    return [i for i in (job.get("sheet") or {}).get("items") or [] if i.get("kind") == "plan"]


def plans(job):
    """the plans that can be drawn (ui: plans). A plan whose written dimensions cannot be read is shown and cannot be marked:
    the engine takes the scale and the outline from the written dimensions alone."""
    return [i for i in all_plans(job) if not i.get("unreadable")]


def picked(job):
    """the floors of the work, in drawing order: the plans the client marked (ui: floorList). Before the confirmation — all of them."""
    sel = (job.get("sheet") or {}).get("selected")
    return [p for p in plans(job) if sel is None or p.get("id") in sel]


def sheet_state(job):
    """the upload step as the page shows it (ui: uploadState)"""
    sh = job.get("sheet") or {}
    if sh.get("status") == "confirmed":
        return "confirmed"
    if sh.get("items"):
        return "confirm" if plans(job) else "unreadable" if all_plans(job) else "empty"
    src = job.get("source")
    if not src:
        return "none"
    return "detecting" if src.get("sentAt") else "held"   # held: the file is in and Claude was never told (the platform refused the page's comment)


def confirm_question(job):
    n = len(all_plans(job))
    return "בקובץ נמצאה תוכנית אחת" if n == 1 else f"בגיליון נמצאו {n} תוכניות. מה לשרטט?"


def outline_state(floor):
    """stage 0 of a floor as the page shows it (ui: outlineState). An outline that is there with no status — or with one the page
    does not know — is ready for review; a floor on the drawing screen with no outline is being read."""
    o = floor.get("outline") or {}
    s = o.get("status")
    if s in O_BUSY:
        return s
    if o.get("vertices"):
        return "final" if s == "final" else "updated"
    return "analyzing"


def outline_blockers(o):
    """why "מאשר" stays closed on an outline that is ready for review (ui: outlineBlock) — the client's own input is missing"""
    V = o.get("vertices") or []
    n, L = len(V), o.get("lengths") or []
    if n:
        x, y = float(V[0][0]), float(V[0][1])
        for i in range(n):
            a, b = V[i], V[(i + 1) % n]
            v = L.get(str(i)) if isinstance(L, dict) else (L[i] if i < len(L) else None)
            ln = v if _pos(v) else math.hypot(b[0] - a[0], b[1] - a[1])
            d = math.atan2(b[1] - a[1], b[0] - a[0])
            x += ln * math.cos(d); y += ln * math.sin(d)
        if math.hypot(x - V[0][0], y - V[0][1]) >= CLOSE_TOL:
            return "הפוליגון לא נסגר — תקן מידה"
    choice, answers = o.get("choice") or {}, o.get("answers") or {}
    for q in o.get("questions") or []:
        k = q.get("key")
        if choice.get(k) is None and k not in answers:
            return "ענה על ההבהרה — בשיחה או בתיבה \"הבהרה כאן\""
    return ""


def open_question(o):
    """the first question of stage 0 the client has not answered (ui: openQ) — the tool shows it as a clarification"""
    choice, answers = o.get("choice") or {}, o.get("answers") or {}
    return next((q for q in o.get("questions") or [] if choice.get(q.get("key")) is None and q.get("key") not in answers), None)


def current_stage(stages):
    for k, label in ROLES:
        if (stages.get(k) or {}).get("status", "pending") not in DONE:
            return k, label
    return None, None


def floor_done(stages):
    return current_stage(stages)[0] is None


def open_changes(floor):
    dec = floor.get("changeDecisions") or {}
    return [it for it in (floor.get("changes") or {}).get("items") or [] if not dec.get(it.get("cat"))]


def held_fix(plans_, floors, stages):
    """the page's heldFix -> (plan id, "outline" | category key) of an uploaded file that was never announced, or None"""
    for p in plans_:
        fid = p.get("id")
        fl = floors.get(fid) or {}
        if not fl:
            continue
        if fl.get("step") != "draw":
            o = fl.get("outline") or {}
            if o.get("status") == "self_fixed" and o.get("fixed") and not o["fixed"].get("sentAt"):
                return fid, "outline"
            continue
        S = stages.get(fid) or {}
        for k, _ in ROLES:
            st = S.get(k) or {}
            if st.get("status") == "self_fixed" and st.get("fixed") and not st["fixed"].get("sentAt"):
                return fid, k
    return None


def autopilot(job):
    return job.get("autopilot") is not False


def store_autopilot(floor_dir):
    """job.autopilot from the newest re-read of the store (J/db/<cmd>/plan2cad/job.json, J = the floor folder's parent), or None
    when there is none. 1.2.3: the session forgot --auto and the run stood — the script no longer depends on being told."""
    J = os.path.dirname(os.path.abspath(floor_dir))
    snaps = glob.glob(os.path.join(J, "db", "*", "plan2cad", "job.json"))
    for f in sorted(snaps, key=os.path.getmtime, reverse=True):
        try:
            job = json.load(open(f, encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if "autopilot" in job:   # the page writes the switch with the plans' confirmation; a re-read from before it
            return job["autopilot"] is not False   # (no key) is not the run's (1.2.4 test run: stage 0 assumed "on" from it)
    return None


def in_run(job, at):
    """the switch is on and the thing written at time `at` was written during the run (job.autopilotAt: when the page turned the
    switch on; missing = on from the start). No time = written by hand, not by the script (1.2.3: "ready" typed during a run)."""
    on = job.get("autopilotAt")
    return autopilot(job) and (not on or not at or str(at) >= str(on))


RUN_FIX = ("טייס אוטומטי דלוק: {w} — בריצה שלב שהסתיים הוא של הריצה. כתוב floors/{f}/stages/{k}.status='auto_done' "
           "(stage_run.py כותב אותו לבד כשהטייס דלוק — לא מקלידים 'ready'), והמשך את הריצה מהשלב הבא באותו תור, עד שלב ההערות")


def _has_note(n):
    return isinstance(n, dict) and (bool(str(n.get("text") or "").strip()) or bool(n.get("images")))


def notes_view(job, floors, stages, r):
    """the notes step as the page shows it (ui: renderNotes)"""
    fixing, noted = [], []
    for p in picked(job):
        fid = p.get("id")
        for k in N_KEYS:
            d = ((floors.get(fid) or {}).get("outline") or {}) if k == "outline" else ((stages.get(fid) or {}).get(k) or {})
            if d.get("status") == "fixing":
                fixing.append((fid, k))
            if _has_note(d.get("clientNote")):
                noted.append((fid, k))
    if fixing:
        fid, k = fixing[0]
        r.update(floor=fid, stage=k, status="fixing", shows=N_TXT["fixing"], verdict="busy",
                 fix="תקן לפי ה-clientNote של כל שלב ב-'fixing' (" + ", ".join(f"{a}/{b}" for a, b in fixing) + ") ואז לכל אחד: "
                     "status='auto_done' (קונטור: outline.status='final'), fixedAt=<עכשיו>, fixResult=<מה התיקון עשה, שורה אחת>, clientNote=null, eta=null — או דווח שגיאה")
    elif noted:
        fid, k = noted[0]
        r.update(floor=fid, stage=k, status="notes", shows=N_TXT["notes"], verdict="waiting_client")
    else:
        L = picked(job)
        r.update(floor=L[0]["id"] if L else "", stage="notes", status="none", shows=N_TXT["none"], approve_open=True, verdict="waiting_approval")
    return r


def view(job, floors=None, stages=None):
    """-> {step, floor, stage, status, shows, approve_open, verdict, fix}"""
    floors, stages = floors or {}, stages or {}
    step = job.get("step") if job.get("step") in ("draw", "notes", "layers") else "upload"   # a step the page does not know shows the upload
    r = {"step": step, "floor": "", "stage": "", "status": "", "shows": "", "approve_open": False, "verdict": "", "fix": ""}
    if step == "layers":
        ls = job.get("layersStatus")
        r.update(stage="layers", status=ls or "")
        if ls == "apply_requested":
            r.update(shows="מעביר את התוכן לשכבות שלך…", verdict="busy",
                     fix="layers_stage.py apply לכל קומה → final_<n>_vN.dxf לדרייב → job.layersStatus='applied'")
        elif ls == "applied":
            r.update(shows="העבודה הסתיימה — הקבצים מוכנים" if len(picked(job)) > 1 else "העבודה הסתיימה — הקובץ מוכן", verdict="done")
        else:
            r.update(shows="שכבות — ממתין ללחיצה על \"העבר לשכבות וסיים\"", verdict="waiting_client")
        return r
    if step == "notes":
        return notes_view(job, floors, stages, r)
    if step == "upload":
        st = sheet_state(job)
        r.update(stage="sheet", status=st)
        if st == "confirm":
            r.update(shows=confirm_question(job), approve_open=True, verdict="waiting_approval")
        elif st in ("none", "empty", "unreadable"):
            r.update(shows=U_TXT[st], verdict="waiting_client")
        elif st == "held":   # the tool waits for the client's "שלח ל-Claude"; a session that reads the file anyway marks it first
            r.update(shows=U_TXT[st], verdict="waiting_client",
                     fix="אם הסשן קורא את הקובץ בלי הלחיצה (עבודה שהתחילה בשיחה) — כתוב קודם job.source.sentAt=<עכשיו>, אחרת הכלי ממשיך להציג \"שלח ל-Claude\"")
        elif st == "detecting":
            r.update(shows=U_TXT[st], verdict="busy",
                     fix="אין job.sheet — הרץ sheet.py write ושלח את ה-job_file שלו למסד (נכס + patch.asset ב-plan2cad/job), או דווח שגיאה")
        else:
            r.update(shows=U_TXT[st], verdict="inconsistent",
                     fix="התוכניות אושרו אבל job.step עדיין 'upload' — כתוב job.step='draw' והתחל את שלב 0 של הקומה הראשונה")
        return r
    # step == "draw": the floor on screen is the first marked plan that is not finished
    L = picked(job)
    held = held_fix(L, floors, stages)
    if held:   # the tool waits for the client's "שלח ל-Claude"; a session that reads the file anyway marks it first
        where = f"floors/{held[0]}.outline.fixed" if held[1] == "outline" else f"floors/{held[0]}/stages/{held[1]}.fixed"
        r.update(floor=held[0], stage=held[1], status="self_fixed", shows=HELD_FIX, verdict="waiting_client",
                 fix=f"הקובץ שהלקוח העלה לא נשלח ל-Claude. אם הסשן קורא אותו בלי הלחיצה (\"בדוק מצב\", או עבודה שהתחילה בשיחה) — "
                     f"כתוב קודם {where}.sentAt=<עכשיו>, אחרת הכלי ממשיך להציג \"שלח ל-Claude\"; ואז טפל בו כמו בפקודת self_fixed")
        return r
    for p in L:   # a corrected file Claude read during the run is the run's (Yaakov, 19.12.2026): auto_done, the run goes on
        for k, _ in ROLES:
            st = (stages.get(p.get("id")) or {}).get(k) or {}
            fx = st.get("fixed") or {}
            if st.get("status") == "self_fixed" and fx.get("sentAt") and in_run(job, fx.get("at") or fx.get("sentAt")):
                r.update(floor=p.get("id"), stage=k, status="self_fixed", shows="", verdict="inconsistent",
                         fix=RUN_FIX.format(w=f"הקובץ המתוקן של {k} נקרא והשלב נשאר 'self_fixed'", f=p.get("id"), k=k))
                return r
    act = next((p for p in L if not floor_done(stages.get(p.get("id")) or {})), None)
    if L and act is None:   # every floor is drawn and approved: the main button moves on to the notes step
        if autopilot(job):
            r.update(floor=L[-1]["id"], stage="all_approved", shows=RUN, verdict="busy",
                     fix="טייס אוטומטי: כל הקומות שורטטו — כתוב job.step='notes' (שלב ההערות)")
        else:
            r.update(floor=L[-1]["id"], stage="all_approved", shows="מחכה לאישורך", approve_open=True, verdict="waiting_approval")
        return r
    fid = act["id"] if act else ""
    fl, S = floors.get(fid) or {}, stages.get(fid) or {}
    r["floor"] = fid
    if fl.get("step") != "draw":
        o = fl.get("outline") or {}
        st = outline_state(fl)
        r.update(stage="outline", status=st, shows=O_TXT[st])
        if not L:
            r.update(verdict="inconsistent", fix="job.step='draw' בלי תוכניות מסומנות ב-job.sheet — כתוב את job.sheet (sheet.py write) או החזר job.step='upload'")
        elif st == "updated":   # waits for the client with the switch on too: in a run Claude approves the outline itself (--approve)
            why, q = outline_blockers(o), open_question(o)
            if q:   # a question of stage 0 is a clarification, as on a category: the client answers in the chat or in the note box
                r.update(shows="מחכה לך בשיחה", verdict="waiting_client", question=q.get("text"),
                         fix="הלקוח עונה בשיחה או בתיבה 'הבהרה כאן' (outline:comments): outline_stage.py write --prev=… "
                             f"--answer={q.get('key')}=<ערך האפשרות> --chat-summary=\"<מה סוכם>\"")
            elif why:
                r.update(shows=why, verdict="waiting_client")
            else:
                r.update(approve_open=True, verdict="waiting_approval")
            if o.get("status") != "updated":
                r["fix"] = "outline.status חסר או לא מוכר — הכלי מציג \"מחכה לאישורך\"; כתוב את הקונטור מה-job_file של outline_stage.py write"
            elif in_run(job, o.get("doneAt")):   # written during the run: a question is an assumption, the outline is approved by Claude
                r.update(verdict="inconsistent", fix=f"טייס אוטומטי דלוק: שלב 0 של {fid} נכתב 'updated' בזמן הריצה — "
                         "outline_stage.py write --prev=… --assume --approve (הסקריפט עושה זאת לבד כשהטייס דלוק) ושלח את ה-job_file, והמשך לשלד")
        elif st == "final":
            r.update(verdict="inconsistent", fix=f"הקונטור אושר אבל floors/{fid}.step עדיין 'trace' — כתוב step='draw' והמשך לשלד")
        elif st == "analyzing":
            r.update(verdict="busy", fix=f"אין outline ב-floors/{fid} — sheet.py crop, שלב 0, outline_stage.py write ושלח את ה-job_file למסמך הקומה (נכס + patch.asset), או דווח שגיאה")
        else:
            if st == "comments" and (o.get("chat") or {}).get("status") == "fixing":
                r["shows"] = CHAT_FIX
            r.update(verdict="busy", fix=f"הבקשה '{st}' לא נענתה — outline_stage.py write --prev=… (self_fixed: read) ושלח את ה-job_file למסמך הקומה (נכס + patch.asset), או דווח שגיאה")
        return r
    k, label = current_stage(S)
    st = S.get(k) or {}
    s = st.get("status", "pending")
    txt = {"pending": "ממתין", "working": "משרטט", "ready": "מחכה לאישורך", "clarify": "מחכה לך בשיחה",
           "comments": CHAT_FIX if (st.get("chat") or {}).get("status") == "fixing" else "מתקן לפי ההערות…"}
    r.update(stage=k, status=s, shows=txt.get(s, "ממתין"))
    if s == "ready":   # waits for the client with the switch on too: in a run Claude writes "auto_done", never "ready"
        if open_changes(fl):
            r.update(shows="קודם החלט מה לעשות עם השינויים בשלבים שאושרו", verdict="waiting_client")
        else:
            r.update(approve_open=True, verdict="waiting_approval")
    elif s == "clarify":
        r.update(verdict="waiting_client")   # the client answers in the chat or in the tool's note box (stage:<key>:comments); the question is the chat line
    elif s in ("working", "comments"):
        done = "auto_done" if autopilot(job) else "ready"   # in a run the stage Claude finished is the run's: reviewed in the notes step
        r.update(verdict="busy", fix=f"שרטט את הקטגוריה וכתוב floors/{fid}/stages/{k}.status='{done}' (stage_run.py), או דווח שגיאה")
    else:
        r.update(verdict="inconsistent",
                 fix=f"הקטגוריה הנוכחית floors/{fid}/stages/{k} במצב '{s}' — ללקוח אין מה ללחוץ: שרטט וכתוב 'ready', או 'skip' לקטגוריה שהמנוע לא משרטט")
    if s in ("ready", "clarify") and in_run(job, st.get("doneAt")):   # written during the run: the page shows it, but the run stood (1.2.3)
        r.update(verdict="inconsistent", fix=RUN_FIX.format(w=f"השלב נכתב '{s}' בזמן הריצה", f=fid, k=k))
    return r


def pending_patch(job, floors):
    """An update the session left as an asset (patch.asset) that the page has not written yet, or could not (patchError).
    -> None, or {"doc", "asset", "error"}"""
    docs = [("plan2cad/job", job)] + [(f"plan2cad/job/floors/{k}", v) for k, v in sorted((floors or {}).items())]
    for path, d in docs:
        p = (d or {}).get("patch")
        if isinstance(p, dict) and p.get("asset"):
            e = (d.get("patchError") or {})
            return {"doc": path, "asset": p["asset"], "error": e.get("message", "") if e.get("asset") == p["asset"] else ""}
    return None


# the language of every chat line — the rule at the top of SKILL.md was not enough (1.2.1 and 1.2.2 acceptance: English to a client
# who wrote Hebrew); this check runs before every chat line, so the rule comes with it
SAY = "בלי הודעות ביניים בין קריאות כלים, וגם לא בתור שמחכה לסוכן משנה ברקע (תור כזה נגמר בלי טקסט); הודעה אחת בסוף הסבב, בשפה שבה הלקוח כתב (עברית → עברית, גם בשאלות ובהסברים בהמשך השיחה); לא כתב עדיין → עברית"
DWG_FIX = ("job.dwgReader חסר: לא אומת שקורא ה-DWG פורסם עם הכלי — Artifact list/files (או list_files) על הכלי; "
           "vendor/libredwg-web/wasm/libredwg-web.wasm חסר → פרסום נוסף עם הקבצים (SKILL.md, 'הפעלה' 4); "
           "קיים → update של plan2cad/job: {dwgReader:{checkedAt:<עכשיו>}}")


def line(r):
    s = (f'TOOL floor={r["floor"] or "-"} stage={r["stage"]} | shows="{r["shows"]}" | approve={"open" if r["approve_open"] else "closed"}'
         f' | verdict={r["verdict"]}')
    return s + (f' | fix: {r["fix"]}' if r["fix"] else "")


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    opt = {a[2:].split("=", 1)[0]: (a.split("=", 1)[1] if "=" in a else True) for a in argv if a.startswith("--")}
    if not args:
        print(__doc__); return 64
    job, floors, stages = load_state(args[0])
    if not job:
        print('TOOL floor=- stage= | shows="מתחבר…" | approve=closed | verdict=inconsistent | fix: אין plan2cad/job בקריאה החוזרת — '
              'כתוב את המסמך (הפעלה, שלב 5) או בדוק את נתיב ה-out_dir')
        return 1
    r = view(job, floors, stages)
    pp = pending_patch(job, floors)
    if pp and pp["error"]:
        r.update(approve_open=False, verdict="inconsistent",
                 fix=f'הכלי לא הצליח לכתוב את העדכון {pp["asset"]} ל-{pp["doc"]}: {pp["error"]} — העלה שוב את ה-job_file כנכס וכתוב patch.asset חדש, או דווח שגיאה')
    elif pp:
        r.update(approve_open=False, verdict="busy",
                 fix=f'העדכון {pp["asset"]} עוד לא נכתב ל-{pp["doc"]} (הכלי כותב אותו כשהוא פתוח) — קרא שוב בעוד 10 שניות, עד 2 דקות; '
                     'עדיין לא נכתב → שורה בצ\'אט: "פתח את הכלי כדי שהעדכון ייכנס" עם הקישור')
    if job.get("step") in (None, "upload") and not job.get("dwgReader") and r["verdict"] not in ("busy", "inconsistent"):
        # 1.2.1 and 1.2.2 acceptance: the tool went out without the DWG reader, and nothing said so until the client sent a DWG
        r.update(verdict="inconsistent", fix=DWG_FIX)
    r["say"] = SAY
    print(json.dumps(r, ensure_ascii=False) if opt.get("json") else line(r) + "\n" + "SAY: " + SAY)
    if r["verdict"] in ("busy", "inconsistent"):
        return 1
    if opt.get("expect") == "approve" and not r["approve_open"]:
        return 2
    return 0


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    sys.exit(main(sys.argv[1:]))
