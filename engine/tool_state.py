"""What the tool page shows for a state of its database — the check that runs before the chat line of every command.
The page alone decides what is open: "מאשר" opens only for a stage that is ready for review. This script applies the page's
own rules (ui/plan2cad.html: outlineState, outlineBlock, currentStage) to the documents as they are in the store, so the
chat never says "ממתין לאישורך" while the tool shows something else. Standard library only.

usage: python tool_state.py <db_dir> [--expect=approve] [--json]
  <db_dir> = the out_dir of the read-back after the command's writes — a NEW directory for every command (<job>/db/<cmd_id>):
      ArtifactData get  collection=plan2cad doc_id=job        out_dir=<db_dir>   -> <db_dir>/plan2cad/job.json
      ArtifactData list collection=plan2cad/job/stages        out_dir=<db_dir>   -> <db_dir>/plan2cad/job/stages/<key>.json
  A read with out_dir saves each document's fields as they are; it never removes the file of a document that was deleted
  since — hence the new directory. (A single JSON file {"job": {...}, "stages": {...}} is accepted too.)
prints:  TOOL stage=<..> | shows="<text in the tool>" | approve=open|closed | verdict=<..> [| fix: <what to write>]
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
DONE = ("approved", "self_fixed", "skip")
# stage 0: a request the page (or the upload) opened and Claude has not answered yet
O_BUSY = ("analyzing", "update_requested", "comments", "approve_requested", "self_fixed")
O_TXT = {"none": "העלה תמונה או PDF של התוכנית", "analyzing": "מנתח את התמונה…", "updated": "מוכן לבדיקה שלך",
         "update_requested": "מעדכן…", "comments": "מתקן לפי ההערות…",
         "approve_requested": "מעדכן לפי השינויים שלך וממשיך…", "self_fixed": "קורא את הקונטור מהקובץ שערכת…",
         "final": "אושר — ממשיך לשרטוט…"}
CLOSE_TOL = 0.5  # cm


def load_doc(path):
    """The fields of a document, from the JSON file a read with out_dir saved (the file holds the fields as they are)."""
    return json.load(open(path, encoding="utf-8"))


def load_state(src):
    """-> (job fields, {category: stage fields}) from a read-back directory or one combined JSON file"""
    if os.path.isfile(src):
        d = json.load(open(src, encoding="utf-8"))
        return d.get("job") or {}, d.get("stages") or {}
    jp = os.path.join(src, "plan2cad", "job.json")
    job = load_doc(jp) if os.path.exists(jp) else {}
    stages = {}
    for f in glob.glob(os.path.join(src, "plan2cad", "job", "stages", "*.json")):
        stages[os.path.splitext(os.path.basename(f))[0]] = load_doc(f)
    return job, stages


def _pos(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0


def outline_state(job):
    """stage 0 as the page shows it (ui: outlineState). An outline that is there with no status — or with one the page
    does not know — is ready for review; without an outline the page analyses once a file was uploaded."""
    o = job.get("outline") or {}
    s = o.get("status")
    if s in O_BUSY:
        return s
    if o.get("vertices"):
        return "final" if s == "final" else "updated"
    return "analyzing" if job.get("source") else "none"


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
            return "בחר תשובה בשאלות"
    return ""


def current_stage(stages):
    for k, label in ROLES:
        if (stages.get(k) or {}).get("status", "pending") not in DONE:
            return k, label
    return None, None


def open_changes(job):
    dec = job.get("changeDecisions") or {}
    return [it for it in (job.get("changes") or {}).get("items") or [] if not dec.get(it.get("cat"))]


def view(job, stages):
    """-> {stage, status, shows, approve_open, verdict, fix}"""
    step = job.get("step") or "trace"
    r = {"step": step, "stage": "", "status": "", "shows": "", "approve_open": False, "verdict": "", "fix": ""}
    if step == "layers":
        ls = job.get("layersStatus")
        r.update(stage="layers", status=ls or "")
        if ls == "apply_requested":
            r.update(shows="מעביר את התוכן לשכבות שלך…", verdict="busy",
                     fix="layers_stage.py apply → final.dxf לדרייב → job.layersStatus='applied'")
        elif ls == "applied":
            r.update(shows="הועבר — הקובץ מוכן", verdict="done")
        else:
            r.update(shows="שכבות — ממתין ללחיצה על \"העבר לשכבות וסיים\"", verdict="waiting_client")
        return r
    if step == "trace":
        o = job.get("outline") or {}
        st = outline_state(job)
        r.update(stage="outline", status=st, shows=O_TXT[st])
        if st == "updated":
            why = outline_blockers(o)
            if why:
                r.update(shows=O_TXT[st] + " · " + why, verdict="waiting_client")
            else:
                r.update(approve_open=True, verdict="waiting_approval")
            if o.get("status") != "updated":
                r["fix"] = "job.outline.status חסר או לא מוכר — הכלי מציג \"מוכן לבדיקה\"; כתוב את הקונטור מה-job_file של outline_stage.py write"
        elif st == "none":
            r["verdict"] = "waiting_client"
        elif st == "final":
            r.update(verdict="inconsistent", fix="הקונטור אושר אבל job.step עדיין 'trace' — כתוב job.step='draw' והמשך לשלד")
        elif st == "analyzing":
            r.update(verdict="busy", fix="אין job.outline — הרץ outline_stage.py write ושלח את ה-job_file שלו למסד (update, file_path), או דווח שגיאה")
        else:
            r.update(verdict="busy", fix=f"הבקשה '{st}' לא נענתה — outline_stage.py write --prev=… (self_fixed: read) ושלח את ה-job_file למסד, או דווח שגיאה")
        return r
    # step == "draw" (anything else the page does not know shows the drawing screen too)
    k, label = current_stage(stages)
    if not k:
        r.update(stage="all_approved", shows="כל הקטגוריות אושרו — ממתין ללחיצה על \"המשך לשכבות\"", verdict="waiting_client")
        return r
    s = (stages.get(k) or {}).get("status", "pending")
    txt = {"pending": "ממתין", "working": f"משרטט {label}…", "ready": "מוכן לבדיקה שלך", "comments": "מתקן לפי ההערות…"}
    r.update(stage=k, status=s, shows=txt.get(s, "ממתין"))
    if s == "ready":
        if open_changes(job):
            r.update(shows="קודם החלט מה לעשות עם השינויים בשלבים שאושרו", verdict="waiting_client")
        else:
            r.update(approve_open=True, verdict="waiting_approval")
    elif s in ("working", "comments"):
        r.update(verdict="busy", fix=f"שרטט את הקטגוריה וכתוב stages/{k}.status='ready' (stage_run.py), או דווח שגיאה")
    else:
        r.update(verdict="inconsistent",
                 fix=f"הקטגוריה הנוכחית stages/{k} במצב '{s}' — ללקוח אין מה ללחוץ: שרטט וכתוב 'ready', או 'skip' לקטגוריה שהמנוע לא משרטט")
    return r


def line(r):
    s = f'TOOL stage={r["stage"]} | shows="{r["shows"]}" | approve={"open" if r["approve_open"] else "closed"} | verdict={r["verdict"]}'
    return s + (f' | fix: {r["fix"]}' if r["fix"] else "")


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    opt = {a[2:].split("=", 1)[0]: (a.split("=", 1)[1] if "=" in a else True) for a in argv if a.startswith("--")}
    if not args:
        print(__doc__); return 64
    job, stages = load_state(args[0])
    if not job:
        print('TOOL stage= | shows="מתחבר…" | approve=closed | verdict=inconsistent | fix: אין plan2cad/job בקריאה החוזרת — '
              'כתוב את המסמך (הפעלה, שלב 5) או בדוק את נתיב ה-out_dir')
        return 1
    r = view(job, stages)
    print(json.dumps(r, ensure_ascii=False) if opt.get("json") else line(r))
    if r["verdict"] in ("busy", "inconsistent"):
        return 1
    if opt.get("expect") == "approve" and not r["approve_open"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
