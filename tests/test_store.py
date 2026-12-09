"""store/ planning logic (no connector calls). run: python tests/test_store.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import store
from store import gdrive


def test_versions_and_hint():
    job = {"id": "J1", "provider": "gdrive", "folder_id": "F"}
    p = store.plan_put(job, "work")
    assert p["title"] == "work_v1.dxf" and p["mime"] == "application/dxf"
    store.record_put(job, "work", p["v"], "id1", p["title"], "s1")
    assert store.plan_put(job, "work")["title"] == "work_v2.dxf"
    assert store.latest(job, "work")["file_id"] == "id1"
    assert store.local_hint(job).endswith(r"plan2cad\J1\work_v1.dxf")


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
    assert store.local_hint(job, kind=k2).endswith(r"plan2cad\J1\work_2_v1.dxf") and store.local_hint(job, kind=k1).endswith(r"plan2cad\J1")
    assert store.plan_put(job, store.floor_kind("final", 2))["title"] == "final_2_v1.dxf" and store.floor_kind("work") == "work"


if __name__ == "__main__":
    for t in [test_versions_and_hint, test_onedrive_cannot_write, test_gdrive_args, test_floor_files]:
        t(); print("ok", t.__name__)
