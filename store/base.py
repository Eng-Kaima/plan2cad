"""Provider-neutral file plan for a plan2cad job.

job (dict, kept in the tool db as plan2cad/job):
  {"id": "<job id>", "provider": "gdrive"|"dropbox"|"onedrive", "folder_id": "<provider folder id>",
   "files": {"work": [{"v": 1, "file_id": "...", "title": "work_v1.dxf", "sha": "...", "t": 1795...}, ...]}}

Every write is a NEW file (work_v{N}.dxf): the Drive connector cannot overwrite content, and a new
name never collides with a copy that is open in AutoCAD. Reads take the newest version, which may be
the same file AutoCAD saved over (same file_id, newer modified time)."""
import time

PROVIDERS = {
    "gdrive": {"label": "Google Drive", "write": True, "local_root": r"G:\My Drive"},
    "dropbox": {"label": "Dropbox", "write": False, "local_root": r"%USERPROFILE%\Dropbox"},  # connector: inline UTF-8 text only, no file upload (tested)
    "onedrive": {"label": "OneDrive", "write": False, "local_root": r"%USERPROFILE%\OneDrive"},  # connector: no upload seen
}
MIME = {"dxf": "application/dxf", "json": "application/json", "jpg": "image/jpeg", "png": "image/png"}


def _versions(job, kind):
    return job.setdefault("files", {}).setdefault(kind, [])


def plan_put(job, kind, ext="dxf"):
    """-> {"folder_id", "title", "mime", "v"} for the next version of `kind`."""
    if not PROVIDERS.get(job.get("provider"), {}).get("write"):
        raise ValueError(f"provider {job.get('provider')!r} cannot write files from the session")
    v = 1 + max([e["v"] for e in _versions(job, kind)] or [0])
    return {"folder_id": job["folder_id"], "title": f"{kind}_v{v}.{ext}", "mime": MIME.get(ext, "application/octet-stream"), "v": v}


def record_put(job, kind, v, file_id, title, sha, t=None):
    _versions(job, kind).append({"v": v, "file_id": file_id, "title": title, "sha": sha, "t": t or int(time.time() * 1000)})
    return job


def latest(job, kind):
    vs = _versions(job, kind)
    return max(vs, key=lambda e: e["v"]) if vs else None


def local_hint(job, root=None):
    """Path the user opens in AutoCAD (shown in the tool). `root` overrides the provider default."""
    r = root or PROVIDERS[job["provider"]]["local_root"]
    e = latest(job, "work")
    return "\\".join([r, "plan2cad", job["id"]] + ([e["title"]] if e else []))
