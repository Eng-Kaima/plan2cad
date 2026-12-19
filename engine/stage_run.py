"""One command per category step, so the worker does not chain 5-10 tool calls:
reading JSON (px) -> cm + check image, skeleton with every reading that exists, previews, out/<cmd_id>.json.
Idempotent: fix the reading JSON and run it again.
usage: python stage_run.py <job> <category> <cmd_id> [--job-id=ID] [--heb=unicode|miryl] [--result=TEXT] [--no-draw]
                           [--clarify=TEXT [--assume]] [--chat-summary=TEXT] [--chat-begin] [--approved=<key,key,...>]
                           [--from-note] [--auto]
<job> is the floor's own folder (<job folder>/<plan id>) — every floor is drawn in its own folder.
prints the check image(s), WARN lines and coverage CANDIDATEs (ink nothing drawn covers) to look at, then the path of out/<cmd_id>.json.

The status of the category is written HERE and never typed by hand:
  (default)            "ready" — the tool opens "מאשר"
  --clarify=TEXT       the reading cannot be decided from the image and the answer changes the drawing: what is certain is
                       drawn, the status is "clarify" and TEXT is the one-line question the tool shows ("הבהרה: …");
                       the full question is asked in the chat
  --chat-begin         the client and Claude agreed in the chat and the fix starts now: nothing is read or drawn, the status is
                       "comments" and the time it began — the tool shows work on the stage and locks "מאשר" (needs --chat-summary)
  --chat-summary=TEXT  what was agreed in the chat, one line; with a normal run the stage is "ready" and the tool shows "סוכם בשיחה: …"
  --assume             (autopilot, with --clarify) the question is not asked: the most likely reading is drawn (the reading JSON
                       holds it), the status is "ready", and the note opens with "הנחה: <TEXT>"; also in "assumptions" of the result
  --auto               (autopilot on, job.autopilot — read by the script itself from the newest J/db/<cmd>/plan2cad/job.json,
                       so it is on without the option too) the run is the autopilot's: every stage it writes is "auto_done", never
                       "ready" — nothing waits for the client, the stage is reviewed in the notes step. A --clarify is not asked:
                       it is taken as --assume. Also after an answer in the note box and after a fix by a client's note. A note
                       ("לבדיקה: …") does not stop the run either: it stays on the stage for the notes step.
  --from-note          the run fixes the category by the client's note (the notes step): the category's geometry is compared
                       before / after and the stage entry carries "fixResult" — one Hebrew line the tool shows on the fixed
                       stage: --result when given (say what was checked: "נספרו שוב: 3 כיורים, ללא שינוי"), else
                       "נבדק שוב — ללא שינוי" when nothing changed / "תוקן לפי ההערה" when it did; "fixChanged" says which.
                       A fix that changed nothing is reported, never dropped silently.
"chat" is written on every run — an object with all its fields, or null — because the store merges nested objects.

touched: a run that changes the geometry of a category already approved (default: the categories before this one in the
tool's order — the tool approves them in order; --approved=<keys> names them instead) lists it in the result file,
"touched": {"<key>": "<one Hebrew line>"}, and gives it that line as its note: "stages": {"<key>": {"note": …}} WITHOUT a
status — the stage stays as the client left it; the note tells them to look again."""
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
NO_READ = ("wall_ext", "dims", "text", "sections")   # drawn by the skeleton alone: a run on one writes the ones after it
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


def _xy(p):
    return (round(float(p[0])), round(float(p[1])))


def _sig(e):
    """an entity's geometry, rounded to the cm"""
    t = e.dxftype()
    try:
        if t == "LWPOLYLINE":
            return (t, tuple(_xy(p) for p in e.get_points()))
        if t == "LINE":
            return (t, tuple(sorted((_xy(e.dxf.start), _xy(e.dxf.end)))))
        if t in ("ARC", "CIRCLE"):
            return (t, _xy(e.dxf.center), round(e.dxf.radius))
        if t == "INSERT":
            return (t, e.dxf.name, _xy(e.dxf.insert), round(e.dxf.get("rotation", 0)), round(e.dxf.get("xscale", 1), 2), round(e.dxf.get("yscale", 1), 2))
        if t == "TEXT":
            return (t, e.dxf.text, _xy(e.dxf.get("align_point") or e.dxf.insert))
        if t == "DIMENSION":
            return (t, _xy(e.dxf.defpoint2), _xy(e.dxf.defpoint3), e.dxf.get("text", ""))
        if t == "ELLIPSE":
            return (t, _xy(e.dxf.center), _xy(e.dxf.major_axis), round(e.dxf.ratio, 2))
        if t == "HATCH":
            return (t, tuple(_xy(v) for pth in e.paths for v in getattr(pth, "vertices", [])))
    except (AttributeError, TypeError):
        pass
    return (t,)


def geometry(od):
    """{category: sorted geometry of its entities} of the work.dxf in od, by model.json — {} when there is none yet"""
    m, f = os.path.join(od, "model.json"), os.path.join(od, "work.dxf")
    if not (os.path.exists(m) and os.path.exists(f)):
        return {}
    import ezdxf
    try:
        cats = json.load(open(m, encoding="utf-8"))["categories"]
        db = ezdxf.readfile(f).entitydb
    except (OSError, ValueError, KeyError, ezdxf.DXFError):
        return {}
    out = {}
    for k, hs in cats.items():
        if not isinstance(hs, list):
            continue
        hs = [h.get("handle") if isinstance(h, dict) else h for h in hs]
        out[k] = sorted(map(repr, (_sig(db[h]) for h in hs if h in db)))
    return out


# the walls a reading cuts its own elements into: their pieces change with every opening / door / column, which is the
# category's own drawing, not a change to tell about. Another category of the same reading (a door fix that moved a window)
# IS told about.
HOSTS = {"openings": {"wall_ext"}, "doors-int": {"wall_ext", "wall_int"}, "extras": {"wall_ext", "wall_int"}}


def touched(cat, before, after, approved=None):
    """-> {category: Hebrew line} for the categories already approved whose geometry this run changed"""
    import tool_state
    keys = [k for k, _ in tool_state.ROLES]
    label = dict(tool_state.ROLES)
    mine = {cat} | HOSTS.get(READ.get(cat), set())
    if approved is None:
        approved = keys[:keys.index(cat)] if cat in keys else []
    out = {}
    for k in approved:
        if k in mine or k not in before or before.get(k) == after.get(k, []):
            continue
        a, b = len(before[k]), len(after.get(k, []))
        out[k] = f"השתנה בעקבות {label.get(cat, cat)}" + (f" ({a} → {b} פריטים)" if a != b else "") + " — בדוק שוב"
    return out


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def chat(status, text=None, summary=None):
    """the stage's chat state as the tool reads it — always every field, so a merge in the store leaves nothing of an earlier one"""
    return {"status": status, "text": text, "summary": summary, "at": _now()}


FIX_SAME = "נבדק שוב — ללא שינוי"
FIX_DONE = "תוקן לפי ההערה"


def fix_result(cat, before, after, result=None):
    """-> (the line for fixResult, changed): the category's own geometry before / after a fix by the client's note"""
    changed = before.get(cat, []) != after.get(cat, [])
    line = (result or "").strip() or (FIX_DONE if changed else FIX_SAME)
    return line, changed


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


def store_autopilot(floor_dir):
    """job.autopilot from the newest re-read of the store (J/db/<cmd>/plan2cad/job.json, J = the floor folder's parent), or None
    when there is none. 1.2.3: the session forgot --auto and the run stood — the script no longer depends on being told."""
    J = os.path.dirname(os.path.abspath(floor_dir))
    snaps = glob.glob(os.path.join(J, "db", "*", "plan2cad", "job.json"))
    for f in sorted(snaps, key=os.path.getmtime, reverse=True):
        try:
            return json.load(open(f, encoding="utf-8")).get("autopilot") is not False
        except (ValueError, OSError):
            continue
    return None


def main(argv):
    job, cat, cmd_id = argv[:3]
    opt = {a[2:].split("=", 1)[0]: (a.split("=", 1)[1] if "=" in a else True) for a in argv[3:] if a.startswith("--")}
    if not opt.get("auto") and store_autopilot(job):   # the switch is on in the store: the run is the autopilot's
        opt["auto"] = True
    s = lambda k: opt[k] if isinstance(opt.get(k), str) and opt[k].strip() else None  # an option given without "=value" carries nothing
    if opt.get("chat-begin"):
        if not s("chat-summary"):
            raise SystemExit("--chat-begin needs --chat-summary=<what was agreed, one line>")
        res = {"result": opt.get("result", ""), "job": {}, "floor": {}, "previews": {}, "work_dxf": None, "bg": None, "check": [], "warnings": [],
               "stages": {cat: {"status": "comments", "eta": {"startedAt": _now(), "steps": 0, "step": 0},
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
        before = geometry(os.path.join(job, "draw"))
        m, pv, dxf = draw(job, opt.get("job-id", "plan2cad"), opt.get("heb", "unicode"))
        after = geometry(os.path.join(job, "draw"))
        T = touched(cat, before, after,
                    [k.strip() for k in s("approved").split(",") if k.strip()] if s("approved") else None)
        res.update(previews=pv, work_dxf=dxf, counts=m["counts"], issues=m["issues"])
        if READ.get(cat) == "openings" and _has(job, "openings_cm.json") and not any(
                o["type"] == "door" for o in json.load(open(os.path.join(job, "openings_cm.json"), encoding="utf-8"))):
            warns = warns + ["דלת: " + NO_DOOR]   # a house with no exterior door: more likely a door that was not read
        notes = notes_for(cat, warns, m["issues"])
        done = "auto_done" if opt.get("auto") or opt.get("from-note") else "ready"   # the autopilot's run / the notes step: nothing waits
        at = _now()   # doneAt: when the script wrote the status — tool_state tells a stage of the run from one drawn before the switch
        st = {"status": done, "note": notes[cat], "chat": None, "doneAt": at}
        if s("clarify") and (opt.get("assume") or opt.get("auto")):   # autopilot: the most likely reading is drawn and said, nothing waits
            st["note"] = short_note([f"הנחה: {s('clarify')}"] + ([notes[cat]] if notes[cat] else []))
            res["assumptions"] = [s("clarify")]
        elif s("clarify"):
            st.update(status="clarify", chat=chat("asked", text=s("clarify")))
        elif s("chat-summary"):
            st["chat"] = chat("summarized", summary=s("chat-summary"))
        if opt.get("from-note"):   # a fix by the client's note: what came of it is told, also when nothing changed
            st["fixResult"], st["fixChanged"] = fix_result(cat, before, after, s("result"))
        res["stages"][cat] = st
        if _has(job, "work.jpg") and _has(job, "corr.json"):
            C, cp = rp.coverage(job, dxf)
            res["coverage"] = C; imgs = imgs + [cp]; res["check"] = imgs
        # one reading covers several categories (openings -> window + door_ext; extras -> slab, column, wall_view,
        # furniture, kitchen): all of them are drawn now, so the page approves them without waking Claude
        for k, rd in READ.items():
            if k != cat and rd == READ.get(cat):
                res["stages"][k] = {"status": done, "note": notes.get(k, ""), "doneAt": at}
        if cat in NO_READ and not opt.get("from-note") and not s("chat-summary"):
            # the categories with no reading are drawn now too: their status comes from here, never typed — only the ones
            # after this category in the tool's order that are not approved (a fix of one of them leaves the others alone)
            appr = set(k.strip() for k in s("approved").split(",")) if s("approved") else set()
            for k in NO_READ[NO_READ.index(cat) + 1:]:
                if k not in appr and k not in res["stages"]:
                    res["stages"][k] = {"status": done, "note": "", "doneAt": at}
        # an approved category this run changed: said in its note, its status is the client's (no "status" here)
        res["touched"] = T
        for k, line in T.items():
            res["stages"][k] = {"note": line}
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
    for k, line in res.get("touched", {}).items():
        print("TOUCHED", k, line)
    if "fixResult" in res["stages"].get(cat, {}):
        print("FIX", "changed" if res["stages"][cat]["fixChanged"] else "same", res["stages"][cat]["fixResult"])
    for c in res.get("coverage", []):
        print("CANDIDATE", c["n"], c["bbox_px"], c["len_cm"], "cm")
    print("OUT", p)
    return res


if __name__ == "__main__":
    main(sys.argv[1:])
