"""The files the tool page needs beside it, ready for the Artifact publish: the DWG reader (ui/vendor/libredwg-web) is
loaded only from the page's own origin, so it is published WITH the page, in the same call. A source of `files` must sit in
the working directory or the scratchpad, so the vendor folder is copied there first.

usage: python engine/publish_prep.py <scratchpad dir>
  copies ui/vendor -> <scratchpad dir>/p2c-ui/vendor and prints ONE JSON line: {"root": "<dir>/p2c-ui", "files": {...}} —
  exactly the `root` and `files` arguments of the publish (`file_path` stays the page, ui/plan2cad.html).
  The .wasm goes with contentType application/wasm, LICENSE with text/plain (the extension does not tell them).
  The publish result is then checked: `Artifact` action "list", scope "files" on the new url must list WASM below."""
import json
import os
import shutil
import sys

UI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui")
WASM = "vendor/libredwg-web/wasm/libredwg-web.wasm"
TYPES = {".wasm": "application/wasm", "LICENSE": "text/plain"}


def prep(scratch, ui=UI):
    root = os.path.join(os.path.abspath(scratch), "p2c-ui")
    dst = os.path.join(root, "vendor")
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(os.path.join(ui, "vendor"), dst)
    files = {}
    for d, _, names in os.walk(dst):
        for n in sorted(names):
            rel = os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/")
            ct = TYPES.get(n) or TYPES.get(os.path.splitext(n)[1])
            files[rel] = {"from": rel, "contentType": ct} if ct else rel
    if WASM not in files:
        raise SystemExit(f"{WASM} is missing in {ui}/vendor — the plugin is incomplete")
    return {"root": root, "files": dict(sorted(files.items()))}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(json.dumps(prep(sys.argv[1]), ensure_ascii=False))
