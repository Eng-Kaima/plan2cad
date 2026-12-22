"""How long each command of a run took, read from the tool's store — the measurements kept in docs/timings.md.
The tool shows the client no time estimate; the estimates come back when enough runs are measured.

usage: python engine/timings.py <dir>
  <dir> holds a read-back of the store's commands: ArtifactData list of "cmds" with out_dir=<dir>  ->  <dir>/cmds/<id>.json
Every command document holds when the client pressed (t0, ms) and when the session finished it (local.t_done, ms).
-> one table row per finished command: date, command, floor, minutes from the press to the end. The plan, the model and the
   tokens are added by hand from the run's notes."""
import datetime
import glob
import json
import os
import sys


def rows(d):
    out = []
    for p in sorted(glob.glob(os.path.join(d, "cmds", "*.json"))):
        c = json.load(open(p, encoding="utf-8"))
        c = c.get("data", c)
        loc = c.get("local") or {}
        if not c.get("t0") or not loc.get("t_done") or loc.get("status") != "done":
            continue   # still at work, or ended with an error: not a measurement of the stage
        day = datetime.datetime.fromtimestamp(c["t0"] / 1000, datetime.timezone.utc).strftime("%Y-%m-%d")
        out.append({"date": day, "cmd": c.get("cmd", ""), "floor": c.get("floor", ""), "min": round((loc["t_done"] - c["t0"]) / 60000, 1)})
    return out


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    for r in rows(sys.argv[1]):
        print(f"| {r['date']} | `{r['cmd']}` | {r['floor']} | {r['min']} |")
