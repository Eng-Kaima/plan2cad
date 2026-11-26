"""Stage 0: outline + section lines into work.dxf, so the client can edit them in AutoCAD ("ערכתי באוטוקד").
usage: python outline_stage.py write <outline.json> <out_dir> [job_id]
       python outline_stage.py read  <work.dxf> <outline.json>   -> prints the closed A-FLOR-OTLN polyline + section lines (cm)"""
import json, sys
from pathlib import Path
import ezdxf
import cad


def write(outline_path, od, job_id="plan2cad"):
    o = json.load(open(outline_path, encoding="utf-8")); od = Path(od); od.mkdir(parents=True, exist_ok=True)
    doc = cad.new_doc(job_id); msp = doc.modelspace()
    e = cad.add_closed(msp, o["vertices"], "A-FLOR-OTLN")
    secs = []
    for s in o.get("sections", []):
        pl = msp.add_lwpolyline([tuple(map(float, p)) for p in s["pts"]], dxfattribs={"layer": "A-ANNO-SYMB", "linetype": "DASHDOT"})
        secs.append({"label": s["label"], "handle": pl.dxf.handle})
    model = {"units": "cm", "outline_rev": o.get("rev"),
             "categories": {"outline": {"status": "ready", "entities": [{"handle": e.dxf.handle, "kind": "outline", "n": len(o["vertices"])}],
                                        "sections": secs}}}
    cad.save(doc, od / "work.dxf", model, od / "model.json")
    print("work.dxf", e.dxf.handle, len(secs), "sections")


def read(dxf_path, model_path):
    doc = ezdxf.readfile(dxf_path); msp = doc.modelspace(); m = json.load(open(model_path, encoding="utf-8"))
    oc = m["categories"]["outline"]
    by = {e.dxf.handle: e for e in msp}
    h = oc["entities"][0]["handle"]
    e = by.get(h)
    if e is None:  # handle lost (redrawn): take the largest closed polyline on the layer
        cands = [x for x in msp.query('LWPOLYLINE[layer=="A-FLOR-OTLN"]') if x.closed]
        e = max(cands, key=lambda x: abs(ezdxf.math.area([p[:2] for p in x.get_points()]))) if cands else None
    V = [[round(p[0], 1), round(p[1], 1)] for p in e.get_points()] if e is not None else None
    secs = [{"label": s["label"], "pts": [[round(p[0]), round(p[1])] for p in by[s["handle"]].get_points()]} for s in oc["sections"] if s["handle"] in by]
    print(json.dumps({"vertices": V, "sections": secs}))


if __name__ == "__main__":
    {"write": write, "read": read}[sys.argv[1]](*sys.argv[2:])
