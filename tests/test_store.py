"""store/ planning logic (no connector calls). run: python tests/test_store.py"""
import sys as _s
for _o in (_s.stdout, _s.stderr):
    _o.reconfigure(encoding="utf-8")   # Hebrew on any console (1.2.4)
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import store
from store import gdrive


def test_versions():
    job = {"id": "J1", "provider": "gdrive", "folder_id": "F"}
    p = store.plan_put(job, "work")
    assert p["title"] == "work_v1.dxf" and p["mime"] == "application/dxf"
    store.record_put(job, "work", p["v"], "id1", p["title"], "s1")
    assert store.plan_put(job, "work")["title"] == "work_v2.dxf"
    assert store.latest(job, "work")["file_id"] == "id1"
    assert p["kind"] == "work" and p["job"] == "J1"


def test_onedrive_cannot_write():
    try:
        store.plan_put({"id": "J", "provider": "onedrive", "folder_id": "F"}, "work")
        assert False
    except ValueError:
        pass


def test_gdrive_args():
    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as f:
        f.write(b"0\nEOF\n")
    a, sha = gdrive.create_file_args(f.name, {"title": "work_v1.dxf", "folder_id": "F", "mime": "application/dxf"})
    assert a["base64Content"] == f"sha256:{sha}:{f.name}" and a["disableConversionToGoogleType"]
    os.unlink(f.name)


def test_floor_files():
    """every floor has its own DXF: the file kind carries the floor's number"""
    job = {"id": "J1", "provider": "gdrive", "folder_id": "F"}
    k1, k2 = store.floor_kind("work", 1), store.floor_kind("work", 2)
    p = store.plan_put(job, k2)
    assert p["title"] == "work_2_v1.dxf"
    store.record_put(job, k2, p["v"], "id2", p["title"], "s")
    assert store.plan_put(job, k2)["title"] == "work_2_v2.dxf" and store.plan_put(job, k1)["title"] == "work_1_v1.dxf"
    assert store.plan_put(job, store.floor_kind("final", 2))["title"] == "final_2_v1.dxf" and store.floor_kind("work") == "work"


def test_every_uploaded_dxf_says_who_it_is():
    """the line a file carries: job, kind, version — written when the file is prepared for the drive, read from its bytes"""
    import ezdxf
    from store import stamp
    d = tempfile.mkdtemp(); p = os.path.join(d, "work.dxf")
    doc = ezdxf.new("R2000"); doc.modelspace().add_line((0, 0), (100, 0)); doc.saveas(p)
    h0 = [e.dxf.handle for e in ezdxf.readfile(p).modelspace()]
    job = {"id": "20261209-בדיקה", "provider": "gdrive", "folder_id": "F"}      # a job id may hold any text: the line is ASCII
    plan = store.plan_put(job, "work_2")
    args, sha = gdrive.create_file_args(p, plan)
    raw = open(p, "rb").read()
    assert stamp.read_stamp(raw) == {"job": job["id"], "kind": "work_2", "v": 1} and sha == gdrive.sha256(p)
    assert all(c < 128 for c in stamp.value(job["id"], "work_2", 1).encode()) and b"plan2cad|20261209-%D7%91" in raw
    assert [e.dxf.handle for e in ezdxf.readfile(p).modelspace()] == h0          # the drawing's own handles are as they were
    store.record_put(job, "work_2", 1, "id", plan["title"], sha)
    gdrive.create_file_args(p, store.plan_put(job, "work_2"))                    # the next version: the same line, replaced
    raw = open(p, "rb").read()
    assert stamp.read_stamp(raw)["v"] == 2 and raw.count(b"plan2cad|") == 1
    assert stamp.read_stamp(raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")) == {"job": job["id"], "kind": "work_2", "v": 2}   # as AutoCAD writes lines
    assert stamp.read_stamp(b"0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n") is None


if __name__ == "__main__":
    for t in [test_versions, test_onedrive_cannot_write, test_gdrive_args, test_floor_files, test_every_uploaded_dxf_says_who_it_is]:
        t(); print("ok", t.__name__)
