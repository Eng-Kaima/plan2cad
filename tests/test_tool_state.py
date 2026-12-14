"""engine/tool_state.py — an update left as an asset (patch.asset) keeps the check from saying "ממתין לאישורך"."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TS = os.path.join(ROOT, "engine", "tool_state.py")
JOB = {"step": "upload", "source": {"assetId": "a0", "name": "s.pdf", "sentAt": "2026-12-14T10:00:00Z"},
       "sheet": {"status": "ready", "rev": 1, "items": [{"id": "p1", "kind": "plan", "name": "קרקע", "page": 1, "px": [0, 0, 9, 9]}]}}


def run(job, floors=None):
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "state.json")
        json.dump({"job": job, "floors": floors or {}, "stages": {}}, open(f, "w", encoding="utf-8"), ensure_ascii=False)
        p = subprocess.run([sys.executable, TS, f, "--json"], capture_output=True, text=True, encoding="utf-8")
        return p.returncode, json.loads(p.stdout)


def test_no_patch_waits_for_approval():
    code, r = run(JOB)
    assert code == 0 and r["approve_open"] and r["verdict"] == "waiting_approval"


def test_pending_patch_is_busy():
    code, r = run({**JOB, "patch": {"asset": "j1", "at": "x"}})
    assert code == 1 and r["verdict"] == "busy" and not r["approve_open"] and "j1" in r["fix"]


def test_patch_error_is_inconsistent():
    code, r = run({**JOB, "patch": {"asset": "j1"}, "patchError": {"asset": "j1", "message": "HTTP 404"}})
    assert code == 1 and r["verdict"] == "inconsistent" and "HTTP 404" in r["fix"]


def test_error_of_an_older_asset_is_not_this_one():
    code, r = run({**JOB, "patch": {"asset": "j2"}, "patchError": {"asset": "j1", "message": "HTTP 404"}})
    assert r["verdict"] == "busy"


def test_pending_patch_on_a_floor():
    code, r = run(JOB, {"p1": {"n": 1, "patch": {"asset": "j3"}}})
    assert code == 1 and r["verdict"] == "busy" and "floors/p1" in r["fix"]
