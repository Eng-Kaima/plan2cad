"""One file to the drive, as SKILL.md "תוצאה של פקודה" step 5 says, in two commands around the connector's create_file (1.2.4):

  python drive_put.py plan   <job.json> <kind> <local file>   -> CREATE <json of create_file's arguments>
  python drive_put.py record <job.json> <local file> <file_id> -> FILES <json of job.files, for the update of plan2cad/job>

<job.json> = plan2cad/job as re-read (dbsave.py). plan stamps the DXF (store.gdrive.create_file_args) and keeps what record
needs in <local file>.put.json."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import store  # noqa: E402
from store import gdrive  # noqa: E402


def plan(job, kind, local):
    p = store.plan_put(job, kind, os.path.splitext(local)[1].lstrip(".").lower() or "dxf")
    args, sha = gdrive.create_file_args(local, p)
    json.dump({"kind": kind, "v": p["v"], "title": p["title"], "sha": sha}, open(local + ".put.json", "w", encoding="utf-8"))
    return args


def record(job, local, file_id):
    p = json.load(open(local + ".put.json", encoding="utf-8"))
    store.record_put(job, p["kind"], p["v"], file_id, p["title"], p["sha"])
    os.remove(local + ".put.json")
    return job["files"]


def main(argv):
    if len(argv) != 4 or argv[0] not in ("plan", "record"):
        print(__doc__); return 64
    job = json.load(open(argv[1], encoding="utf-8"))
    if argv[0] == "plan":
        print("CREATE " + json.dumps(plan(job, argv[2], argv[3]), ensure_ascii=False))
    else:
        print("FILES " + json.dumps(record(job, argv[2], argv[3]), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    sys.exit(main(sys.argv[1:]))
