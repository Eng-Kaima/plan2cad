"""Stage 7 / layers: suggest a mapping category -> client layer, apply it to work.dxf, write final.dxf.
usage: python layers_stage.py apply-job  <job.json> <work.dxf> <final.dxf>
           job.json = plan2cad/job as the tool's store holds it: the tags the client arranged on the layers screen (job.layers)
           decide where the content of each role goes. One command per floor; the same result in every run.
       python layers_stage.py job-layers <client.dxf> <out.json> [--source=<file name>]
           the layer table of the client's own DXF -> the fields of plan2cad/job that put those layers on the layers screen,
           each with the roles suggested for it by its name (out.json is sent to the store as it is)
       python layers_stage.py suggest <client_layers.json> <out_mapping.json>
       python layers_stage.py apply   <work.dxf> <client_layers.json> <mapping.json> <final.dxf>
mapping.json: {"A-WALL-EXTR": "<client layer>" | null (stay on the default layer), ...}"""
import json, re, sys
from collections import Counter
import ezdxf

DEFAULTS = {  # our AIA layer -> (category label, keywords that identify the same role in a client's names)
    "A-WALL-EXTR": ("קירות חוץ", ["קיר_בחתך", "קירות_בחתך", "WALL-EXT", "EXT-WALL", "קיר חוץ", "קירות חוץ", "WALL_EXT", "EXTWALL"]),
    "A-WALL-PRHT": ("קיר במבט", ["מעקות", "מעקה", "PRHT", "PARTIAL", "PARAPET", "מעקה", "במבט"]),
    "A-FLOR-OTLN": ("רצפות / תקרות", ["מבט_קרוב", "FLOR-OTLN", "SLAB", "תקרה", "רצפה", "OUTLINE"]),
    "A-COLS":      ("עמודים", ["שלד", "COL", "עמוד"]),
    "A-GLAZ":      ("חלונות", ["חלונות", "GLAZ", "WIND", "חלון"]),
    "A-DOOR-EXTR": ("דלתות חוץ", ["דלתות", "DOOR-EXT", "דלת חוץ", "DOOR"]),
    "A-WALL-INTR": ("מחיצות פנים", ["קיר_קל", "קירות_קלים", "קיר_בחתך", "WALL-INT", "PART", "מחיצ", "WALL"]),
    "A-DOOR-INTR": ("דלתות פנים", ["דלתות", "DOOR-INT", "דלת פנים", "DOOR"]),
    "A-FLOR-STRS": ("מדרגות", ["קו_מעל", "STR", "STAIR", "מדרג"]),
    "A-FLOR-PFIX": ("כלים סניטריים", ["סניטרי", "PFIX", "PLUMB", "SANR", "FIXT", "סניטר", "כלים"]),
    "A-FURN":      ("ריהוט", ["FURN", "ריהוט"]),
    "A-FLOR-CASE": ("מטבח", ["ריהוט", "CASE", "KITCH", "מטבח"]),
    "A-ANNO-DIMS": ("מידות", ["מידות_מפורטות", "DIM", "מידות", "מידה"]),
    "A-ANNO-TEXT": ("טקסטים", ["טקסט_בניין", "TEXT", "TXT", "טקסט", "כיתוב"]),
    "A-ANNO-SYMB": ("סימון חתכים", ["סימון_חתכים", "SECT", "SYMB", "חתך", "CUT"]),
}

# a keyword hit is ignored when the name also holds one of these ("קיר_בחתך" is a wall in cut, not a section mark)
NOT = {"A-ANNO-SYMB": ["בחתך", "SEC-WALL", "SEC_WALL"]}


# the tool's roles (ROLES in ui/plan2cad.html) and the layer each is drawn on
ROLE_LAYER = {"wall_ext": "A-WALL-EXTR", "slab": "A-FLOR-OTLN", "column": "A-COLS", "window": "A-GLAZ", "door_ext": "A-DOOR-EXTR",
              "wall_view": "A-WALL-PRHT", "wall_int": "A-WALL-INTR", "door_int": "A-DOOR-INTR", "stairs": "A-FLOR-STRS",
              "sanitary": "A-FLOR-PFIX", "furniture": "A-FURN", "kitchen": "A-FLOR-CASE", "dims": "A-ANNO-DIMS",
              "text": "A-ANNO-TEXT", "sections": "A-ANNO-SYMB"}


def norm(s):
    return re.sub(r"[\s_]+", "-", s.upper())


def suggest(client):
    names = [c["name"] for c in client]
    out = {}
    for ours, (_, kws) in DEFAULTS.items():
        if ours in names:
            out[ours] = ours; continue
        hit = None
        for kw in kws:  # keywords are ordered from specific to generic
            cand = [n for n in names if norm(kw) in norm(n) and n.upper() not in ("0", "DEFPOINTS")
                    and not any(norm(x) in norm(n) for x in NOT.get(ours, []))]
            if cand:
                hit = min(cand, key=len); break
        out[ours] = hit
    return out


def apply(work, client, mapping, final):
    doc = ezdxf.readfile(work); msp = doc.modelspace()
    cl = {c["name"]: c for c in client}
    before = Counter(e.dxf.layer for e in msp)
    for ours, target in mapping.items():
        if not target or target == ours:
            continue
        if target not in doc.layers:
            c = cl.get(target, {})
            att = {"color": c.get("aci", 7)}
            lt = c.get("linetype", "Continuous")
            if lt in doc.linetypes:
                att["linetype"] = lt
            doc.layers.add(target, **att)
            if c.get("lineweight", -3) >= 0:
                doc.layers.get(target).dxf.lineweight = c["lineweight"]
        for e in msp.query(f'*[layer=="{ours}"]'):
            e.dxf.layer = target
    after = Counter(e.dxf.layer for e in msp)
    # checks: nothing lost, nothing left on a mapped default layer
    assert sum(before.values()) == sum(after.values()), "entity count changed"
    for ours, target in mapping.items():
        if target and target != ours:
            assert after.get(ours, 0) == 0, f"{ours} still has entities"
            assert after.get(target, 0) >= before.get(ours, 0)
    # remove default layers left empty (never 0 / Defpoints / a layer in use)
    used = set(after)
    for ours in DEFAULTS:
        if ours not in used and ours in doc.layers and ours not in cl:
            doc.layers.remove(ours)
    aud = doc.audit(); assert not aud.has_errors, aud.errors
    doc.saveas(final)
    return before, after


def from_job(job):
    """plan2cad/job -> (client layers, mapping). Every row of job.layers is a layer and holds the tags of the roles that go to it:
    a role whose tag sits on another layer than the one it was drawn on is moved there. Rows marked isNew are layers of ours (the
    client's file does not have them); one of them that a role was moved to is kept like a layer of the client's."""
    rows = job.get("layers") or []
    mapping = {}
    for r in rows:
        for role in r.get("roles") or []:
            ours = ROLE_LAYER.get(role)
            if ours and r.get("name") and r["name"] != ours:
                mapping[ours] = r["name"]
    keep = set(mapping.values())
    client = [{k: r[k] for k in ("name", "aci", "linetype", "lineweight") if r.get(k) is not None}
              for r in rows if r.get("name") and (not r.get("isNew") or r["name"] in keep)]
    return client, mapping


def read_layers(path):
    """the layer table of the client's own DXF -> [{"name", "aci", "linetype", "lineweight"}]; 0 and Defpoints are nobody's"""
    doc = ezdxf.readfile(path)
    return [{"name": l.dxf.name, "aci": abs(l.dxf.get("color", 7)), "linetype": l.dxf.get("linetype", "Continuous"),
             "lineweight": l.dxf.get("lineweight", -3)} for l in doc.layers if l.dxf.name not in ("0", "Defpoints")]


def job_layers(client, source=""):
    """the client's layers as the layers screen shows them: each with the roles suggested for it by its name (the tool adds a
    default row for every role that found no layer). -> the fields of plan2cad/job to write; the screen opens for a new mapping"""
    m = suggest(client); role_of = {v: k for k, v in ROLE_LAYER.items()}
    rows = []
    for c in client:
        roles = [role_of[ours] for ours, target in m.items() if target == c["name"] and ours in role_of]
        rows.append({"name": c["name"], "aci": c.get("aci", 7), "linetype": c.get("linetype", "Continuous"),
                     "lineweight": c.get("lineweight", -3), "roles": roles, "sugRoles": list(roles), "suggested": bool(roles), "on": bool(roles)})
    return {"layers": rows, "layersSource": source or "DXF", "layersError": None, "layersStatus": None}


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    if sys.argv[1] == "apply-job":
        client, mapping = from_job(json.load(open(sys.argv[2], encoding="utf-8")))
        b, a = apply(sys.argv[3], client, mapping, sys.argv[4])
        print("mapping", mapping); print("before", dict(b)); print("after", dict(a))
    elif sys.argv[1] == "job-layers":
        src = next((x.split("=", 1)[1] for x in sys.argv[4:] if x.startswith("--source=")), "")
        out = job_layers(read_layers(sys.argv[2]), src)
        json.dump(out, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("layers", len(out["layers"]), "with a role", sum(1 for r in out["layers"] if r["roles"]))
    elif sys.argv[1] == "suggest":
        m = suggest(json.load(open(sys.argv[2], encoding="utf-8")))
        json.dump(m, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=1); print(m)
    else:
        b, a = apply(sys.argv[2], json.load(open(sys.argv[3], encoding="utf-8")), json.load(open(sys.argv[4], encoding="utf-8")), sys.argv[5])
        print("before", dict(b)); print("after", dict(a))
