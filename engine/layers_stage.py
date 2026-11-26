"""Stage 7 / layers: suggest a mapping category -> client layer, apply it to work.dxf, write final.dxf.
usage: python layers_stage.py suggest <client_layers.json> <out_mapping.json>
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
    "A-WALL-INTR": ("מחיצות פנים", ["קיר_בחתך", "WALL-INT", "PART", "מחיצ", "WALL"]),
    "A-DOOR-INTR": ("דלתות פנים", ["דלתות", "DOOR-INT", "דלת פנים", "DOOR"]),
    "A-FLOR-STRS": ("מדרגות", ["קו_מעל", "STR", "STAIR", "מדרג"]),
    "A-FLOR-PFIX": ("כלים סניטריים", ["סניטרי", "PFIX", "PLUMB", "SANR", "FIXT", "סניטר", "כלים"]),
    "A-FURN":      ("ריהוט", ["FURN", "ריהוט"]),
    "A-FLOR-CASE": ("מטבח", ["ריהוט", "CASE", "KITCH", "מטבח"]),
    "A-ANNO-DIMS": ("מידות", ["מידות_מפורטות", "DIM", "מידות", "מידה"]),
    "A-ANNO-TEXT": ("טקסטים", ["טקסט_בניין", "TEXT", "TXT", "טקסט", "כיתוב"]),
    "A-ANNO-SYMB": ("סימון חתכים", ["סימון_חתכים", "SECT", "SYMB", "חתך", "CUT"]),
}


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
            cand = [n for n in names if norm(kw) in norm(n) and n not in ("0", "Defpoints")]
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


if __name__ == "__main__":
    if sys.argv[1] == "suggest":
        m = suggest(json.load(open(sys.argv[2], encoding="utf-8")))
        json.dump(m, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=1); print(m)
    else:
        b, a = apply(sys.argv[2], json.load(open(sys.argv[3], encoding="utf-8")), json.load(open(sys.argv[4], encoding="utf-8")), sys.argv[5])
        print("before", dict(b)); print("after", dict(a))
