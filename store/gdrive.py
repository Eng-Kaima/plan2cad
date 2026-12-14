"""Google Drive connector arguments. The session calls the tools with these dicts.

Upload: the file must sit in the session's scratchpad directory (a file reference elsewhere was refused),
and is sent by reference: base64Content = "sha256:<hex>:<absolute path>".
Download: download_file_content(fileId) saves the bytes to a local file; the tool result names it.
The client downloads a file with the drive's own link: https://drive.google.com/uc?export=download&id=<file_id>."""
import hashlib


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def create_folder_args(title, parent_id=None):
    a = {"title": title, "mimeType": "application/vnd.google-apps.folder"}
    if parent_id:
        a["parentId"] = parent_id
    return a


def create_file_args(local_path, plan):
    """plan = store.plan_put(...). -> args for create_file, and the sha to record.
    A DXF is stamped first with the job, the kind and the version of the plan (store/stamp.py), in place: the file that is
    uploaded, and the working copy the next stage starts from, both carry the line."""
    if plan.get("kind") and plan["title"].lower().endswith(".dxf"):
        from .stamp import stamp_dxf
        stamp_dxf(local_path, plan.get("job"), plan["kind"], plan["v"])
    sha = sha256(local_path)
    return {"title": plan["title"], "parentId": plan["folder_id"], "contentMimeType": plan["mime"],
            "disableConversionToGoogleType": True, "base64Content": f"sha256:{sha}:{local_path}"}, sha
