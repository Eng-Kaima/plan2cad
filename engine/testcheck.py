"""The automatic check after a test-mode run (job.test, SKILL.md "מצב בדיקה"): reads the store as the session re-reads it and
prints one row per item of the 1.2.3 acceptance that the run goes through, ✓ or ✕, with what was seen.

usage: python testcheck.py <J/db/<cmd_id>> [--transcript=<file>]
  <J/db/<cmd_id>>  a re-read of the store after the run (plan2cad/job.json, plan2cad/job/floors/*.json,
                   plan2cad/job/floors/<id>/stages/*.json) — the same folder tool_state.py reads
  --transcript     the session's assistant messages, one per line (UTF-8): every one must be in Hebrew
exit 0 = every row ✓"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tool_state  # noqa: E402

HEB = re.compile(r"[\u0590-\u05ff]")


def hebrew(line):
    """a message is Hebrew when most of its letters are (paths, code and numbers aside)"""
    t = re.sub(r"`[^`]*`|https?://\S+|\S+\.(py|json|dxf|dwg|html|jpg|png)\b", " ", line)
    he = len(HEB.findall(t)); en = len(re.findall(r"[A-Za-z]", t))
    return he > 0 and he >= en


def rows(job, floors, stages, transcript=None):
    R = []
    add = lambda item, ok, seen: R.append((item, bool(ok), seen))
    fid = next(iter(sorted(floors)), None)
    S = stages.get(fid) or {}
    o = ((floors.get(fid) or {}).get("outline")) or {}
    q = [x for x in o.get("questions") or [] if x.get("key") == "T:0"]
    add("8 שאלה בשלב 0 כהבהרה, נענתה מהתיבה", q and (o.get("answers") or {}).get("T:0") and o.get("status") == "final"
        and ((o.get("chat") or {}).get("status") == "summarized" or q[0].get("answer")),
        f"status={o.get('status')} answers={o.get('answers')} chat={(o.get('chat') or {}).get('status')}")
    w = S.get("wall_ext") or {}
    said = [h for h in w.get("history") or [] if h.get("action") == "comments" and "בסדר" in str(h.get("text"))]
    add("1 טייס + \"בסדר\" → auto_done והריצה ממשיכה", said and w.get("status") == "auto_done",
        f"wall_ext status={w.get('status')} comments={len(said)} note={w.get('note')!r}")
    st = S.get("stairs") or {}
    add("2 \"לבדיקה\" לא עוצר את הטייס", st.get("status") == "auto_done" and "לא כתוב" in str(st.get("note")),
        f"stairs status={st.get('status')} note={st.get('note')!r}")
    di = S.get("door_int") or {}
    add("2א שאלה בקטגוריה בטייס = הנחה", di.get("status") == "auto_done" and str(di.get("note") or "").startswith("הנחה"),
        f"door_int status={di.get('status')} note={di.get('note')!r}")
    sa = S.get("sanitary") or {}
    nh = [h for h in sa.get("history") or [] if h.get("action") == "note" and "כיור" in str(h.get("text"))]
    add("5 ההערה לשלב נשמרת ב-history", nh and sa.get("fixResult"), f"sanitary history note={len(nh)} fixResult={sa.get('fixResult')!r}")
    left = {k: v.get("status") for k, v in S.items() if v.get("status") not in ("approved", "auto_done", "self_fixed", "skip")}
    add("אף שלב לא נשאר ready / clarify", not left, f"{left or 'הכול סגור'}")
    v = tool_state.view(job, floors, stages)
    add("סיום: שכבות הועברו", job.get("step") == "layers" and job.get("layersStatus") == "applied" and v["verdict"] == "done",
        f"step={job.get('step')} layersStatus={job.get('layersStatus')} verdict={v['verdict']}")
    if transcript is not None:
        en = [x for x in transcript if x.strip() and not hebrew(x)]
        add("3 כל הודעות ה-assistant בעברית", not en, f"{len(transcript)} הודעות" + (f"; באנגלית: {en[:3]}" if en else ""))
    return R


def times(job, stages):
    """the run's moments, from the store: when the file came, when the switch went on, the end"""
    at = [("העלאה", (job.get("source") or {}).get("at")), ("טייס דלוק", job.get("autopilotAt")),
          ("שכבות", job.get("layersConfirmedAt"))]
    return [(k, v) for k, v in at if v]


def main(argv):
    pos = [a for a in argv if not a.startswith("--")]
    opt = {a[2:].split("=", 1)[0]: (a.split("=", 1)[1] if "=" in a else True) for a in argv if a.startswith("--")}
    if not pos:
        print(__doc__); return 64
    job, floors, stages = tool_state.load_state(pos[0])
    tr = open(opt["transcript"], encoding="utf-8").read().splitlines() if isinstance(opt.get("transcript"), str) else None
    R = rows(job, floors, stages, tr)
    print("| סעיף | תוצאה | מה נראה |\n|---|---|---|")
    for item, ok, seen in R:
        print(f"| {item} | {'✓' if ok else '✕'} | {seen} |")
    for k, v in times(job, stages):
        print(f"TIME {k} {v}")
    return 0 if all(ok for _, ok, _ in R) else 1


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    sys.exit(main(sys.argv[1:]))
