"""work.dxf writer (R2000, cp1255, cm) + model.json state."""
import json
import ezdxf

LAYERS = {"A-WALL-EXTR": 7, "A-WALL-PRHT": 8, "A-FLOR-OTLN": 252, "A-COLS": 1, "A-GLAZ": 4, "A-DOOR-EXTR": 3,
          "A-WALL-INTR": 8, "A-DOOR-INTR": 3, "A-FLOR-STRS": 2, "A-FLOR-PFIX": 5, "A-FURN": 30, "A-FLOR-CASE": 6,
          "A-ANNO-DIMS": 2, "A-ANNO-TEXT": 2, "A-ANNO-SYMB": 1}


def new_doc(job_id):
    doc = ezdxf.new("R2000", setup=True)
    doc.encoding = "cp1255"
    doc.header["$INSUNITS"] = 5  # cm
    doc.header["$MEASUREMENT"] = 1
    for name, aci in LAYERS.items():
        if name not in doc.layers:
            doc.layers.add(name, color=aci)
    xr = doc.rootdict.add_xrecord("KAIMA")
    xr.extend([(1, "plan2cad"), (1, job_id)])
    return doc


def add_closed(msp, pts, layer):
    return msp.add_lwpolyline([tuple(map(float, p)) for p in pts], close=True, dxfattribs={"layer": layer})


def save(doc, path, model, model_path):
    doc.saveas(path)
    json.dump(model, open(model_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
