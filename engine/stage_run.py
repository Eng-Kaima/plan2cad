"""One command per category step, so the worker does not chain 5-10 tool calls:
reading JSON (px) -> cm + check image, skeleton with every reading that exists, previews, out/<cmd_id>.json.
Idempotent: fix the reading JSON and run it again.
usage: python stage_run.py <job> <category> <cmd_id> [--job-id=ID] [--heb=unicode|miryl] [--result=TEXT] [--no-draw]
                           [--clarify=TEXT] [--chat-summary=TEXT] [--chat-begin]
<job> is the floor's own folder (<job folder>/<plan id>) — every floor is drawn in its own folder.
prints the check image(s), WARN lines and coverage CANDIDATEs (ink nothing drawn covers) to look at, then the path of out/<cmd_id>.json.

The status of the category is written HERE and never typed by hand:
  (default)            "ready" — the tool opens "מאשר"
  --clarify=TEXT       the reading cannot be decided from the image and the answer changes the drawing: what is certain is
                       drawn, the status is "clarify" and TEXT is the one-line question the tool shows ("הבהרה: …");
                       the full question is asked in the chat
  --chat-begin         the client and Claude agreed in the chat and the fix starts now: nothing is read or drawn, the status is
                       "comments" with a new eta — the tool shows work on the stage and locks "מאשר" (needs --chat-summary)
  --chat-summary=TEXT  what was agreed in the chat, one line; with a normal run the stage is "ready" and the tool shows "סוכם בשיחה: …"
"chat" is written on every run — an object with all its fields, or null — because the store merges nested objects."""
import datetime
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import read_plan as rp  # noqa: E402

# category (ui key) -> reading step of read_plan
READ = {"window": "openings", "door_ext": "openings", "wall_int": "partitions", "door_int": "doors-int",
        "stairs": "stairs", "sanitary": "fixtures", "column": "extras", "wall_view": "extras",
        "furniture": "extras", "kitchen": "extras", "slab": "extras"}
EXTRAS = ("columns", "wall_view", "furniture", "kitchen", "balconies")
# skeleton_stage.run keyword -> cm file in the job folder
SK = {"openings": "openings_cm.json", "partitions": "partitions_cm.json", "doors_int": "doors_int_cm.json",
      "stairs": "stairs_cm.json", "fixtures": "fixtures_cm.json", "columns": "columns_cm.json",
      "wall_view": "wall_view_cm.json", "furniture": "furniture_cm.json", "kitchen": "kitchen_cm.json",
      "balconies": "balconies_cm.json"}


def _has(job, name):
    return os.path.exists(os.path.join(job, name))


def read_step(job, cat):
    """-> (check images, warnings). Nothing to do when the category has no reading or its JSON is missing."""
    step, imgs, warns = READ.get(cat), [], []
    if step == "openings" and _has(job, "openings.json"):
        rp.openings_cm(job); warns = rp.openings_check(job)
        imgs = sorted(glob.glob(os.path.join(job, "crops", "open_*.png")))
    elif step == "partitions" and _has(job, "partitions.json"):
        rp.partitions_cm(job); imgs = [rp.partitions_check(job)]
    elif step == "doors-int" and _has(job, "doors_int.json"):
        rp.doors_int_cm(job); warns = rp.doors_check(job); imgs = [os.path.join(job, "doors_check.jpg")]
    elif step == "stairs" and _has(job, "stairs.json"):
        rp.stairs_cm(job); imgs = [rp.stairs_check(job)]
    elif step == "fixtures" and _has(job, "fixtures.json"):
        rp.fixtures_cm(job); warns = rp.fixtures_check(job); imgs = [os.path.join(job, "fixtures_check.jpg")]
    elif step == "extras" and any(_has(job, n + ".json") for n in EXTRAS):
        for n in EXTRAS:
            if _has(job, n + ".json"):
                rp.extras_cm(job, n)
        imgs = [rp.extras_check(job)]
    return imgs, list(warns or [])


def draw(job, job_id, heb):
    import skeleton_stage
    import previews
    L = lambda n: json.load(open(os.path.join(job, n), encoding="utf-8")) if _has(job, n) else None
    kw = {k: L(f) for k, f in SK.items()}
    rooms = L("rooms.json")
    od = os.path.join(job, "draw")
    m = skeleton_stage.run(rooms, od, job_id, L("sections_cm.json"), heb, **kw)
    pv = {}
    if _has(job, "frame.json"):
        pv = previews.main(os.path.join(od, "work.dxf"), os.path.join(job, "pv"), os.path.join(job, "frame.json"))
    return m, pv, os.path.join(od, "work.dxf")


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def chat(status, text=None, summary=None):
    """the stage's chat state as the tool reads it — always every field, so a merge in the store leaves nothing of an earlier one"""
    return {"status": status, "text": text, "summary": summary, "at": _now()}


NOTE_MAX = 100   # a stage note is shown to the client in the tool: what they must check on the drawing, never a work log


def short_note(items, limit=NOTE_MAX):
    """the items that fit in `limit` characters, and how many were left out (all of them stay in "warnings" / "issues")"""
    out = []
    for i, it in enumerate(items):
        cand = "; ".join(out + [it])
        left = len(items) - i - 1
        if len(cand) + (len(f" · ועוד {left}") if left else 0) > limit:
            if not out:
                return it[:limit - 1] + "…" if left == 0 else it[:limit - 10] + f"… · ועוד {left}"
            return "; ".join(out) + f" · ועוד {len(items) - i}"
        out.append(it)
    return "; ".join(out)


# What the client is told about a stage is said in Hebrew and opens with what it is about (the drawing's issues, the warnings
# of the check images). The opening words name the category whose note shows it; anything else is about the outline, the rooms
# and the exterior walls.
ISSUE_OF = (("דלת פנים", "door_int"), ("מחיצה", "wall_int"), ("חלון", "window"), ("דלת", "door_ext"), ("מדרגות", "stairs"),
            ("עמוד", "column"), ("שרשרת", "dims"), ("קו בלי מידה", "dims"), ("כלי", "sanitary"), ("אסלה", "sanitary"),
            ("כיור", "sanitary"), ("מקלחת", "sanitary"), ("אמבטיה", "sanitary"), ("בידה", "sanitary"))
NO_DOOR = "לא זוהו דלתות חוץ — בדוק מול התוכנית"


def issue_cat(text):
    return next((c for pre, c in ISSUE_OF if text.startswith(pre)), "wall_ext")


def notes_for(cat, warns, issues):
    """-> {category: note} for the categories this run writes (the category and the ones drawn by the same reading): each gets
    what is about it. A warning of this run's own check that names no category of the run stays with the category asked for."""
    mine = [cat] + [k for k, rd in READ.items() if k != cat and READ.get(cat) and rd == READ.get(cat)]
    by = {k: [] for k in mine}
    for t in warns:
        by[issue_cat(t) if issue_cat(t) in by else cat].append(t)
    for t in issues:
        if issue_cat(t) in by:
            by[issue_cat(t)].append(t)
    return {k: short_note(list(dict.fromkeys(v))) for k, v in by.items()}


def main(argv):
    job, cat, cmd_id = argv[:3]
    opt = {a[2:].split("=", 1)[0]: (a.split("=", 1)[1] if "=" in a else True) for a in argv[3:] if a.startswith("--")}
    s = lambda k: opt[k] if isinstance(opt.get(k), str) and opt[k].strip() else None  # an option given without "=value" carries nothing
    if opt.get("chat-begin"):
        if not s("chat-summary"):
            raise SystemExit("--chat-begin needs --chat-summary=<what was agreed, one line>")
        res = {"result": opt.get("result", ""), "job": {}, "floor": {}, "previews": {}, "work_dxf": None, "bg": None, "check": [], "warnings": [],
               "stages": {cat: {"status": "comments", "eta": {"startedAt": _now(), "estSec": 150, "steps": 0, "step": 0},
                                "chat": chat("fixing", summary=s("chat-summary"))}}}
        os.makedirs(os.path.join(job, "out"), exist_ok=True)
        p = os.path.join(job, "out", f"{cmd_id}.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
        print("OUT", p)
        return res
    imgs, warns = read_step(job, cat)
    res = {"result": opt.get("result", ""), "job": {}, "floor": {}, "stages": {}, "previews": {}, "work_dxf": None, "bg": None,
           "check": imgs, "warnings": warns}   # "job" / "floor": fields of plan2cad/job and of the floor's document that the worker adds
    if not opt.get("no-draw"):
        m, pv, dxf = draw(job, opt.get("job-id", "plan2cad"), opt.get("heb", "unicode"))
        res.update(previews=pv, work_dxf=dxf, counts=m["counts"], issues=m["issues"])
        if READ.get(cat) == "openings" and _has(job, "openings_cm.json") and not any(
                o["type"] == "door" for o in json.load(open(os.path.join(job, "openings_cm.json"), encoding="utf-8"))):
            warns = warns + ["דלת: " + NO_DOOR]   # a house with no exterior door: more likely a door that was not read
        notes = notes_for(cat, warns, m["issues"])
        st = {"status": "ready", "note": notes[cat], "chat": None}
        if s("clarify"):
            st.update(status="clarify", chat=chat("asked", text=s("clarify")))
        elif s("chat-summary"):
            st["chat"] = chat("summarized", summary=s("chat-summary"))
        res["stages"][cat] = st
        if _has(job, "work.jpg") and _has(job, "corr.json"):
            C, cp = rp.coverage(job, dxf)
            res["coverage"] = C; imgs = imgs + [cp]; res["check"] = imgs
        # one reading covers several categories (openings -> window + door_ext; extras -> slab, column, wall_view,
        # furniture, kitchen): all of them are drawn now, so the page approves them without waking Claude
        for k, rd in READ.items():
            if k != cat and rd == READ.get(cat):
                res["stages"][k] = {"status": "ready", "note": notes.get(k, "")}
    os.makedirs(os.path.join(job, "out"), exist_ok=True)
    p = os.path.join(job, "out", f"{cmd_id}.json")
    if os.path.exists(p):   # the same command already wrote the outline (approve -> the skeleton at once): its job_file stays in the result
        try:
            jf = json.load(open(p, encoding="utf-8")).get("job_file")
        except ValueError:
            jf = None
        if jf:
            res["job_file"] = jf
    with open(p, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    for i in imgs:
        print("CHECK", i)
    for w in warns:
        print("WARN", w)
    for c in res.get("coverage", []):
        print("CANDIDATE", c["n"], c["bbox_px"], c["len_cm"], "cm")
    print("OUT", p)
    return res


if __name__ == "__main__":
    main(sys.argv[1:])
