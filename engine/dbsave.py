"""The store's re-read as files (1.2.4). ArtifactData get / list with as_file=true saves the documents to one file, a JSON
object per line ({"data": ..., "id": ... for a list}); the engine reads one JSON file per document, as a read with out_dir
saved them. This script turns the first into the second, and with --check runs the end-of-turn check on the folder.

usage: python dbsave.py <J/db/<cmd_id>> <path>=<file> [<path>=<file> ...] [--check]
  <path>  for a get: the document's path (plan2cad/job); for a list: the collection (plan2cad/job/floors,
          plan2cad/job/floors/<id>/stages, cmds)  ->  <J/db/<cmd_id>>/<path>.json or <J/db/<cmd_id>>/<collection>/<id>.json
  --check run tool_state.py on the folder and print its verdict and SAY line (its exit code)
A new folder for every command; the folder is emptied first, so a document deleted in the store does not stay."""
import json
import os
import shutil
import sys


def save(D, path, blob):
    """the lines of one as_file answer -> files; returns the files written"""
    out = []
    for line in open(blob, encoding="utf-8"):
        line = line.strip()
        if not line.startswith("{"):
            continue
        o = json.loads(line)
        if "data" not in o:
            continue                                   # a summary line
        f = os.path.join(D, *path.split("/"), o["id"] + ".json") if o.get("id") and path.count("/") % 2 == 0 \
            else os.path.join(D, *path.split("/")) + ".json"
        os.makedirs(os.path.dirname(f), exist_ok=True)
        json.dump(o["data"], open(f, "w", encoding="utf-8"), ensure_ascii=False)
        out.append(f)
    return out


def main(argv):
    pos = [a for a in argv if not a.startswith("--")]
    if len(pos) < 2 or not all("=" in a for a in pos[1:]):
        print(__doc__); return 64
    D = pos[0]
    shutil.rmtree(D, ignore_errors=True); os.makedirs(D)
    n = 0
    for a in pos[1:]:
        path, blob = a.split("=", 1)
        n += len(save(D, path.strip("/"), blob))
    print(f"SAVED {n} -> {D}")
    if "--check" in argv:
        import tool_state
        return tool_state.main([D])
    return 0


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    sys.exit(main(sys.argv[1:]))
