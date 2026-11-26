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


if __name__ == "__main__":
    for t in [test_versions_and_hint, test_onedrive_cannot_write, test_gdrive_args]:
        t(); print("ok", t.__name__)
