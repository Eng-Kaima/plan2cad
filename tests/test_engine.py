"""Synthetic tests with known answers. run: python test_engine.py"""
import sys as _s
for _o in (_s.stdout, _s.stderr):
    _o.reconfigure(encoding="utf-8")   # Hebrew on any console (1.2.4)
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))
import numpy as np
import geom, closure, angle, assemble
from outline import run

TRUE = {"Ytop": 1490.0, "Yk": 1235.0, "dB": -120.0}
MOD = {"id": "T", "vertices": [{"xy": [x, y]} for x, y in [
    ("-843", "0"), ("843", "0"), ("512", "Yk"), ("365", "Yk"), ("365", "Ytop"),
    ("-365", "Ytop"), ("-365", "Yk"), ("-512", "Yk")]],
       "edges": [{"src": "written", "conf": "ok"}] * 8}


def job_file(name):
    """a file of the drawn floor: PLAN2CAD_JOB is the floor folder F (its drawing is in F/draw) or F/draw itself; None when
    there is none yet (stage 0 writes work.dxf before any category is drawn)"""
    j = os.environ.get("PLAN2CAD_JOB", os.path.join(os.path.dirname(__file__), "..", "job"))
    for d in (os.path.join(j, "draw"), j):
        if os.path.exists(os.path.join(d, name)):
            return os.path.join(d, name)
    return None


def warp():
    # plan cm -> px: scale, rotate, perspective (synthetic camera)
    Hp = np.array([[0.33, 0.02, 800], [0.01, -0.30, 830], [0.0, 0.00012, 1.0]])
    return Hp


def px_of(Hp, xy):
    return geom.apply_h(Hp, [xy])[0].tolist()


def test_closure():
    segs = [{"v": 53, "conf": "ok"}, {"v": 20, "conf": "likely", "alt": [30]}, {"v": 87, "conf": "likely", "alt": [82]}]
    r = closure.close_chain(segs, 165)
    assert r["status"] == "proposal" and r["values"] == [53, 30, 82], r
    r = closure.close_chain([{"v": 100, "conf": "ok"}, {"v": 52, "conf": "likely"}], 150)
    assert r["status"] == "adjusted" and abs(sum(r["values"]) - 150) < 0.2, r
    r = closure.close_chain([{"v": 100, "conf": "ok"}, {"v": 40, "conf": "ok"}], 150)
    assert r["status"] == "gap", r


def test_angle():
    t, s = angle.derived_fan(331, 1235.3)
    assert abs(t - 30) < 0.01, t
    assert angle.snap(29.2) == 30 and angle.snap(27) is None
    d = angle.decide(derived=(30.4, 0.6), measured=(29.5, 0.8))
    assert d["deg"] == 30 and d["status"] == "ok", d
    d = angle.decide(derived=(30.4, 0.3), measured=(24.0, 0.5))
    assert d["status"] == "ask", d


def test_rectangle_and_L():
    rect = np.array([[0, 0], [1000, 0], [1000, 600], [0, 600]], float)
    V, m, h = assemble.outline([{"id": "a", "P": rect, "edges": [{}] * 4}])
    assert len(V) == 4 and h == 0
    sq = np.array([[1000, 0], [1400, 0], [1400, 300], [1000, 300]], float)
    V, m, h = assemble.outline([{"id": "a", "P": rect, "edges": [{}] * 4}, {"id": "b", "P": sq, "edges": [{}] * 4}])
    assert len(V) == 6, V


def test_fan_end_to_end():
    theta = 2 * math.degrees(math.atan2(331, TRUE["Yk"]))
    Hp = warp()
    # plan points (centre frame), incl. dimension line at dB and wing lines
    pts = []
    for x in [-843, -790, -678, -497, 0, 497, 678, 790, 843]:
        pts.append({"id": f"B{x}", "px": px_of(Hp, (x, TRUE["dB"])), "plan": [x, "dB"]})
    for x in [-843, 843]:
        pts.append({"id": f"F{x}", "px": px_of(Hp, (x, 0)), "plan": [x, 0]})
    for x in [-512, -365, 365, 512]:
        pts.append({"id": f"K{x}", "px": px_of(Hp, (x, TRUE["Yk"])), "plan": [x, "Yk"]})
    for x in [-365, 0, 365]:
        pts.append({"id": f"T{x}", "px": px_of(Hp, (x, TRUE["Ytop"])), "plan": [x, "Ytop"]})
    for off in [35, 485, 575, 595, 841]:
        pts.append({"id": f"V{off}", "px": px_of(Hp, (120, TRUE["Ytop"] - off)), "plan": ["xV", f"Ytop-{off}"]})
    # wing bottom facade in plan
    wing = assemble.place(np.array([[-843, 0], [843, 0]], float), -theta, (843, 0), (-843, 0))
    spec = {
        "unknowns": {"Ytop": 1400, "Yk": 1100, "dB": -100, "xV": 100},
        "points": pts,
        "measure": [{"name": "L-bottom", "ref_px": [px_of(Hp, (-843, 0)), px_of(Hp, (843, 0))],
                     "px": [px_of(Hp, wing[0]), px_of(Hp, wing[1])], "sign": -1}],
        "derive": {"dx": 331, "y": "Yk"},
        "modules": [MOD],
        "instances": [{"id": "M", "module": "T"},
                      {"id": "L", "module": "T", "rot": "-theta", "pivot_from": [843, 0], "pivot_to": [-843, 0]},
                      {"id": "R", "module": "T", "rot": "theta", "pivot_from": [-843, 0], "pivot_to": [843, 0]}],
        "sections": [{"label": "A", "px": [px_of(Hp, (0, 1700)), px_of(Hp, (0, -300))]}],
    }
    out, rep = run(spec, {"chains": []})
    U = rep["fit"]["unknowns"]
    assert abs(U["Yk"] - TRUE["Yk"]) < 1 and abs(U["Ytop"] - TRUE["Ytop"]) < 1, U
    assert rep["angle"]["deg"] == 30 and rep["angle"]["status"] == "ok", rep["angle"]
    assert rep["holes"] == 0
    ys = [v[1] for v in out["vertices"]]
    assert out["sections"][0]["pts"] == [[0, round(max(ys) + 140)], [0, round(min(ys) - 140)]], out["sections"]
    # outer contour: 3 trapezoids sharing walls -> no internal edges
    # 4 bottom corners + 6 top vertices per module - 2 shared kitchen corners
    assert len(out["vertices"]) == 4 + 3 * 6 - 2, len(out["vertices"])


def test_walls_inner_face_and_dxf():
    import walls, cad, ezdxf, tempfile, os
    V = np.array([[0, 0], [1000, 0], [1000, 600], [0, 600]], float)  # CCW
    inner = walls.inner_face(V, [25, 35, 20, 30])
    exp = np.array([[30, 25], [965, 25], [965, 580], [30, 580]], float)
    assert np.allclose(inner, exp), inner
    assert walls.snap_t(26.5) == 25 and walls.snap_t(27.6) is None and walls.snap_t(22) == 20
    doc = cad.new_doc("t")
    cad.add_closed(doc.modelspace(), V, "A-WALL-EXTR"); cad.add_closed(doc.modelspace(), inner, "A-WALL-EXTR")
    p = os.path.join(tempfile.mkdtemp(), "w.dxf"); doc.saveas(p)
    d2 = ezdxf.readfile(p); aud = d2.audit()
    assert not aud.has_errors and d2.encoding == "cp1255" and d2.header["$INSUNITS"] == 5
    assert "KAIMA" in d2.rootdict and len(d2.modelspace().query("LWPOLYLINE[layer=='A-WALL-EXTR']")) == 2



def test_work_dxf_wall_corners_clean():
    """every wall piece: no edge shorter than 3 cm (slivers / unfilleted corners) and no overlap between pieces"""
    import ezdxf, os
    from shapely.geometry import Polygon
    p = job_file("work.dxf")
    if not p:
        return
    polys = []
    for e in ezdxf.readfile(p).modelspace().query('LWPOLYLINE[layer=="A-WALL-EXTR"]'):
        P = np.array([q[:2] for q in e.get_points()]); n = len(P)
        assert min(np.linalg.norm(P[(i + 1) % n] - P[i]) for i in range(n)) >= 3, e.dxf.handle
        polys.append(Polygon(P))
    for i in range(len(polys)):
        for j in range(i + 1, len(polys)):
            assert polys[i].intersection(polys[j]).area < 1, (i, j)



def test_no_dangling_partitions():
    import json, os
    p = job_file("model.json")
    if p:
        assert json.load(open(p, encoding="utf-8")).get("dangling_wall_int", []) == []



def test_layers_suggest_and_apply():
    """synthetic client layer table: mapping by name, apply keeps every entity, block contents stay on 0"""
    import os, tempfile, ezdxf, layers_stage as L
    client = [{"name": n, "aci": c, "linetype": "Continuous", "lineweight": -3} for n, c in
              [("0", 7), ("WALL-EXT", 1), ("WALL-INT", 8), ("DOOR", 3), ("קירות חוץ ישן", 2), ("DIM", 2), ("Defpoints", 7)]]
    m = L.suggest(client)
    assert m["A-WALL-EXTR"] == "WALL-EXT" and m["A-WALL-INTR"] == "WALL-INT" and m["A-DOOR-EXTR"] == "DOOR"
    assert m["A-ANNO-DIMS"] == "DIM" and m["A-FURN"] is None
    p = job_file("work.dxf")
    if not p:
        return
    out = os.path.join(tempfile.mkdtemp(), "final.dxf")
    b, a = L.apply(p, client, m, out)
    assert sum(b.values()) == sum(a.values())
    d = ezdxf.readfile(out)
    for b in d.blocks:   # fixture blocks, when the floor has them (after stage 0 it has none)
        if not b.name.startswith("*"):
            assert all(e.dxf.layer == "0" for e in b), b.name
    assert "A-WALL-EXTR" not in d.layers and "WALL-EXT" in d.layers


def test_layers_office_names():
    """layer names of a real office DXF (2504 background, 15.12.2026): a wall in cut is not a section mark; a light wall is a partition."""
    import layers_stage as L
    names = ["0", "DEFPOINTS", "04_קיר_בחתך", "26_סניטרי", "22_ריהוט", "20_דלתות_וחלונות", "05_מבט_קרוב", "47_קיר_קל", "1.1-sec_wall"]
    m = L.suggest([{"name": n} for n in names])
    assert m["A-ANNO-SYMB"] is None, m
    assert m["A-WALL-INTR"] == "47_קיר_קל" and m["A-WALL-EXTR"] == "04_קיר_בחתך", m
    assert "DEFPOINTS" not in m.values()


def test_upload_from_dwg():
    """a DXF that LibreDWG wrote from the client's DWG (15.12.2026): it opens with a 999 comment, and AutoCAD wrote a
    rotation of -90 back as 270 — neither is "not a DXF" or a change"""
    import upload_read as U
    assert U._DXF.match(b"999\r\nLibreDWG 0.14\r\n  0\r\nSECTION\r\n")
    assert U._a(-90) == U._a(270) and U._a(360) == U._a(0)


def test_layers_from_the_tool():
    """the tags the client arranged on the layers screen decide where each role's content goes; the client's own DXF gives the
    screen its layers, each with the roles its name suggests"""
    import os, tempfile, ezdxf, layers_stage as L
    row = lambda name, roles, new=True: {"name": name, "aci": 7, "linetype": "Continuous", "roles": roles, "sugRoles": [], "on": True, **({"isNew": True} if new else {})}
    rows = [row(L.ROLE_LAYER[r], [r]) for r in L.ROLE_LAYER if r not in ("wall_ext", "dims", "kitchen", "text")]
    rows += [row("A-WALL-EXTR", []), row("A-ANNO-DIMS", []), row("A-FLOR-CASE", []), row("A-ANNO-TEXT", ["text", "kitchen"]),
             row("קירות", ["wall_ext"], new=False), row("מידות", ["dims"], new=False), row("לא בשימוש", [], new=False)]
    client, m = L.from_job({"layers": rows})
    assert m == {"A-WALL-EXTR": "קירות", "A-ANNO-DIMS": "מידות", "A-FLOR-CASE": "A-ANNO-TEXT"}, m
    assert [c["name"] for c in client] == ["A-ANNO-TEXT", "קירות", "מידות", "לא בשימוש"]
    assert L.from_job({}) == ([], {}) and L.from_job({"layers": [row(v, [k]) for k, v in L.ROLE_LAYER.items()]}) == ([], {})   # nothing arranged: nothing moves
    tmp = tempfile.mkdtemp(); doc = ezdxf.new(); msp = doc.modelspace()
    for name in ("A-WALL-EXTR", "A-FLOR-CASE", "A-ANNO-TEXT", "A-GLAZ", "A-FURN"):
        doc.layers.add(name)
    for name in ("A-WALL-EXTR", "A-WALL-EXTR", "A-FLOR-CASE", "A-ANNO-TEXT", "A-GLAZ"):
        msp.add_line((0, 0), (10, 0), dxfattribs={"layer": name})
    w, f = os.path.join(tmp, "work.dxf"), os.path.join(tmp, "final.dxf"); doc.saveas(w)
    b, a = L.apply(w, client, m, f)
    assert dict(a) == {"קירות": 2, "A-ANNO-TEXT": 2, "A-GLAZ": 1}, dict(a)
    d = ezdxf.readfile(f)
    assert "A-WALL-EXTR" not in d.layers and "A-FURN" not in d.layers and "A-ANNO-TEXT" in d.layers and "קירות" in d.layers
    cd = ezdxf.new()
    for name, col in (("WALL-EXT", 1), ("WALL-INT", 8), ("DIM", 2), ("סתם", 5)):
        cd.layers.add(name, color=col)
    cp = os.path.join(tmp, "office.dxf"); cd.saveas(cp)
    cl = L.read_layers(cp)
    assert [(c["name"], c["aci"]) for c in cl] == [("WALL-EXT", 1), ("WALL-INT", 8), ("DIM", 2), ("סתם", 5)]   # 0 and Defpoints are nobody's
    j = L.job_layers(cl, "office.dxf")
    R = {r["name"]: r for r in j["layers"]}
    assert R["WALL-EXT"]["roles"] == ["wall_ext"] and R["WALL-INT"]["roles"] == ["wall_int"] and R["DIM"]["roles"] == ["dims"]
    assert R["סתם"]["roles"] == [] and not R["סתם"]["on"]
    assert j["layersSource"] == "office.dxf" and j["layersStatus"] is None
    assert L.from_job({"layers": j["layers"]})[1] == {"A-WALL-EXTR": "WALL-EXT", "A-WALL-INTR": "WALL-INT", "A-ANNO-DIMS": "DIM"}   # what the screen shows is what is applied


def _autocad_like(path):
    """a small drawing the way AutoCAD saves a 2000-format DXF here: Hebrew text in the ANSI_1255 code page (not UTF-8)"""
    import ezdxf
    doc = ezdxf.new("R2000"); doc.encoding = "cp1255"; doc.header["$DWGCODEPAGE"] = "ANSI_1255"
    for name in ("A-WALL-EXTR", "A-ANNO-TEXT", "A-COLS"):
        doc.layers.add(name)
    m = doc.modelspace()
    m.add_line((0, 0), (500, 0), dxfattribs={"layer": "A-WALL-EXTR"})
    m.add_lwpolyline([(0, 0), (0, 300), (500, 300)], dxfattribs={"layer": "A-WALL-EXTR"})
    m.add_circle((100, 100), 15, dxfattribs={"layer": "A-COLS"})
    t = m.add_text("חדר", dxfattribs={"layer": "A-ANNO-TEXT", "height": 20})
    t.dxf.halign = 1; t.dxf.insert = (230, 140); t.dxf.align_point = (250, 150)      # a centred text: placed by its alignment point
    doc.saveas(path)
    return doc


def test_file_handed_back_by_the_client():
    """a DXF the client edited comes back as an asset of text; it is turned back into the file, and told from a wrong one"""
    import base64, json, os, subprocess, tempfile
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import store, upload_read
    from store import gdrive, stamp
    d = tempfile.mkdtemp(); work = os.path.join(d, "work.dxf"); _autocad_like(work)
    job = {"id": "20261209-1200", "provider": "gdrive", "folder_id": "F"}
    plan = store.plan_put(job, "work_2"); _, sha = gdrive.create_file_args(work, plan); store.record_put(job, "work_2", 1, "id1", plan["title"], sha)
    raw = open(work, "rb").read()
    try:
        raw.decode("utf-8"); assert False, "the file must not be UTF-8, like the one AutoCAD saved"
    except UnicodeDecodeError:
        pass
    asset, out = os.path.join(d, "asset.txt"), os.path.join(d, "in.dxf")
    open(asset, "wb").write(base64.b64encode(raw))                      # what the tool uploads
    r = upload_read.check(asset, out, job, "work_2")
    assert r == {"ok": True, "why": "", "stamp": {"job": job["id"], "kind": "work_2", "v": 1}, "latest": 1} and open(out, "rb").read() == raw
    open(asset, "wb").write(raw)                                        # the DXF's own text is taken as it is
    assert upload_read.check(asset, out, job, "work_2")["ok"]
    jf = os.path.join(d, "job.json"); json.dump(job, open(jf, "w", encoding="utf-8"), ensure_ascii=False)
    run = lambda kind: subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(upload_read.__file__)), "upload_read.py"), "check", asset, out, jf, kind], capture_output=True, text=True, encoding="utf-8")
    ok = run("work_2"); assert ok.returncode == 0 and json.loads(ok.stdout)["ok"]
    bad = run("work_1"); assert bad.returncode == 1 and json.loads(bad.stdout)["why"] == upload_read.OTHER_FLOOR
    # a newer version exists: the file in hand is an older one
    store.record_put(job, "work_2", 2, "id2", "work_2_v2.dxf", "s")
    r = upload_read.check(asset, out, job, "work_2")
    assert not r["ok"] and r["why"] == upload_read.older(1, 2) and r["latest"] == 2
    assert upload_read.verdict(raw, {**job, "id": "other"}, "work_2")[0] == upload_read.OTHER_JOB
    fin = os.path.join(d, "final.dxf"); _autocad_like(fin); stamp.stamp_dxf(fin, job["id"], "final_2", 1)
    assert upload_read.verdict(open(fin, "rb").read(), job, "work_2")[0] == upload_read.FINAL
    plain = os.path.join(d, "plain.dxf"); _autocad_like(plain)
    assert upload_read.verdict(open(plain, "rb").read(), job, "work_2")[0] == upload_read.NO_STAMP
    open(asset, "wb").write(b"not a drawing")
    assert upload_read.check(asset, out, job, "work_2")["why"] == upload_read.NOT_DXF
    assert upload_read.verdict(b"AutoCAD Binary DXF\r\n\x1a\x00", job, "work_2")[0] == upload_read.BINARY


def test_what_the_client_changed():
    """the edits are found by entity handle; a text nobody touched is not one of them, though AutoCAD rewrote its first point"""
    import os, tempfile, ezdxf, upload_read
    d = tempfile.mkdtemp(); before, after = os.path.join(d, "a.dxf"), os.path.join(d, "b.dxf")
    _autocad_like(before)
    doc = ezdxf.readfile(before); m = doc.modelspace()
    line = m.query("LINE").first; poly = m.query("LWPOLYLINE").first; text = m.query("TEXT").first; circ = m.query("CIRCLE").first
    handles = {k: e.dxf.handle for k, e in (("line", line), ("poly", poly), ("text", text), ("circ", circ))}
    line.dxf.end = (500, 40)                              # the client moved an end of a wall line
    text.dxf.insert = (212.5, 131.2)                      # AutoCAD's own rewrite of a centred text's first point
    poly.dxf.layer = "A-COLS"                             # moved to another layer
    m.delete_entity(circ)
    new = m.add_line((0, 300), (0, 600), dxfattribs={"layer": "A-WALL-EXTR"})
    doc.saveas(after)
    r = upload_read.diff(before, after)
    assert r["handles"] == {"modified": [handles["line"]], "added": [new.dxf.handle], "deleted": [handles["circ"]], "moved": [handles["poly"]]}, r["handles"]
    assert r["layers"] == {"A-COLS": {"modified": 0, "added": 0, "deleted": 1, "moved": 1}, "A-WALL-EXTR": {"modified": 1, "added": 1, "deleted": 0, "moved": 0}}, r["layers"]
    doc = ezdxf.readfile(after); doc.modelspace().query("TEXT").first.dxf.align_point = (300, 150); doc.saveas(after)   # now the text itself was moved
    assert handles["text"] in upload_read.diff(before, after)["handles"]["modified"]


def test_timings_from_the_store():
    """the measurements for docs/timings.md: minutes from the client's press to the end of each finished command"""
    import json, os, tempfile, timings
    d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, "cmds"))
    t0 = 1797018612200
    docs = {"1": {"cmd": "plans:confirmed", "floor": "p1", "t0": t0, "local": {"status": "done", "t_done": t0 + 49.2 * 60000}},
            "2": {"cmd": "source", "t0": t0, "local": {"status": "error", "t_done": t0 + 60000}},      # an error is not a measurement of the stage
            "3": {"cmd": "stage:window:approved", "floor": "p1", "t0": t0, "local": {"status": "working"}}}
    for k, v in docs.items():
        json.dump(v, open(os.path.join(d, "cmds", k + ".json"), "w", encoding="utf-8"))
    assert timings.rows(d) == [{"date": "2026-12-11", "cmd": "plans:confirmed", "floor": "p1", "min": 49.2}]


def test_rooms_solver():
    """two rooms 300|10|270 inside 20-walls, total 620 written; one chain misread (290) -> question offers the alt that closes"""
    import json, os, tempfile, rooms
    tmp = tempfile.mkdtemp()
    corr = {"pairs": [[[0, 0], [0, 100]], [[100, 0], [50, 100]], [[100, 100], [50, 50]], [[0, 100], [0, 50]]]}  # 2 cm / px, y up
    px = lambda x: x / 2; py = lambda y: 100 - y / 2
    X = {"o0": 0, "i0": 20, "a": 320, "b": 330, "i1": 600, "o1": 620}
    Y = {"bot_o": 0, "bot_i": 20, "top_i": 380, "top_o": 400}
    d = {"lines": {"x": {k: [px(v), 50] for k, v in X.items()}, "y": {k: [py(v), 50] for k, v in Y.items()}},
         "chains": [{"id": "H", "axis": "x", "at_px": 0, "segs": [
             {"from": "o0", "to": "i0", "v": 20}, {"from": "i0", "to": "a", "v": 290, "conf": "likely", "alt": [300]},
             {"from": "a", "to": "b", "v": 10}, {"from": "b", "to": "i1", "v": 270}, {"from": "i1", "to": "o1", "v": 20}]},
             {"id": "T", "axis": "x", "at_px": 0, "segs": [{"from": "o0", "to": "o1", "v": 620}]},
             {"id": "V", "axis": "y", "at_px": 0, "segs": [{"from": "bot_o", "to": "top_o", "v": 400}]}],
         "rooms": [{"id": "A", "name": "a", "x": ["i0", "a"], "y": ["bot_i", "top_i"]}, {"id": "B", "name": "b", "x": ["b", "i1"], "y": ["bot_i", "top_i"]}],
         "outline": [["o0", "bot_o"], ["o1", "bot_o"], ["o1", "top_o"], ["o0", "top_o"]], "anchors": [["x", "o0", 0], ["y", "bot_o", 0]]}
    cp, kp = os.path.join(tmp, "c.json"), os.path.join(tmp, "k.json")
    json.dump(d, open(cp, "w", encoding="utf-8")); json.dump(corr, open(kp, "w", encoding="utf-8"))
    out = rooms.run(cp, kp)
    assert out["questions"] and out["questions"][0]["options"][0]["v"] == "H:1=300"
    ok = rooms.run(cp, kp, {"vals": {"H:1": 300}})
    assert ok["maxres"] < 0.5 and not ok["questions"]
    r = {x["id"]: x for x in ok["rooms"]}
    assert r["A"]["w"] == 300 and r["B"]["w"] == 270 and ok["gaps"][0]["t"] == 10 and ok["gaps"][0]["status"] == "ok"
    assert abs(ok["vertices"][1][0] - 620) < 0.5
    sg = ok["chains"][0]["segs"][1]
    assert sg["v"] == 290 and sg["chosen"] == 300 and "chosen" not in ok["chains"][0]["segs"][0]   # what the plan says, and what the client chose
    import read_plan
    fl = {"outline": {"choice": {"H": "H:1=300", "space:1": "room"}, "answers": {"old": "V:0=400"}, "chainEdits": {"T:0": 620}}}
    assert read_plan.answers_from(fl) == {"vals": {"T:0": 620.0, "V:0": 400.0, "H:1": 300.0}} and read_plan.answers_from({}) == {"vals": {}}


def test_chosen_dimension_is_shown_with_its_source():
    """the client answered that a written dimension is wrong (1264 -> 1242): the DXF dimension shows what the line measures
    and what the source says; a model that differs from the written value with no answer still shows the written one"""
    import json, tempfile, ezdxf, skeleton_stage as K
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    out = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8"))
    sg = next(s for c in out["chains"] for s in c["segs"] if not s.get("excluded") and abs(abs(s["b"] - s["a"]) - s["v"]) <= 0.5)
    L = abs(sg["b"] - sg["a"]); sg["v"] = round(L) + 22; sg["chosen"] = round(L)
    od = tempfile.mkdtemp(); m = K.run(out, od, "t")
    T = [e.dxf.text for e in ezdxf.readfile(os.path.join(od, "work.dxf")).modelspace().query("DIMENSION") if e.dxf.get("text")]
    assert any(t.startswith("<> (") and t.endswith(f" {round(L) + 22})") for t in T), T
    assert not any("שרשרת" in i and f"נכתב {round(L) + 22}" in i for i in m["issues"])
    del sg["chosen"]; od = tempfile.mkdtemp(); m = K.run(out, od, "t")
    T = [e.dxf.text for e in ezdxf.readfile(os.path.join(od, "work.dxf")).modelspace().query("DIMENSION") if e.dxf.get("text")]
    assert f"{round(L) + 22}" in T and any(f"נכתב {round(L) + 22}" in i for i in m["issues"])


def test_run3_rooms():
    """acceptance: run3 chains -> rooms identical to the approved result (examples/run3/rooms.json)"""
    import json, rooms
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    a = rooms.run(os.path.join(ex, "chains.json"), os.path.join(ex, "corr.json"), {})
    b = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8"))
    assert len(a["rooms"]) == len(b["rooms"]) == 8
    assert max(abs(a["lines"][k] - b["lines"][k]) for k in b["lines"]) <= 1
    assert [g["t"] for g in a["gaps"]] == [g["t"] for g in b["gaps"]]


def test_read_solve_from_chains():
    """read_plan.solve on the examples' chains alone (no approved corr): dimensioned lines land where the approved solve put them"""
    import json, shutil, tempfile, read_plan
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples")
    for run, tol in (("run3", 1.0), ("run2", 5.0)):  # run2 has an open question (a chain that does not close)
        j = tempfile.mkdtemp(); shutil.copy(os.path.join(ex, run, "chains.json"), j)
        d = json.load(open(os.path.join(j, "chains.json"), encoding="utf-8"))
        assert read_plan.check(d)[0] == []
        a = read_plan.solve(j); b = json.load(open(os.path.join(ex, run, "rooms.json"), encoding="utf-8"))
        used = {s[e] for c in d["chains"] for s in c["segs"] for e in ("from", "to")}
        assert len(a["rooms"]) == len(b["rooms"])
        assert max(abs(a["lines"][k] - b["lines"][k]) for k in used) <= tol, run
    # overlay on a synthetic work.jpg (the examples keep only the source image)
    from PIL import Image
    Image.new("RGB", (1400, 1100), "white").save(os.path.join(j, "work.jpg"))
    assert os.path.getsize(read_plan.overlay(j)) > 0


def test_read_check_catches_errors():
    import read_plan
    d = {"lines": {"x": {"a": [0, 0], "b": [10, 0]}, "y": {"c": [0, 0]}}, "chains": [{"id": "h", "axis": "x", "at_px": 5, "segs": [{"from": "a", "to": "c", "v": 10}]}],
         "rooms": [], "outline": [["a", "c"]]}
    E, _ = read_plan.check(d)
    assert any("y line in an x chain" in e for e in E) and any("at least 4" in e for e in E)


def test_skeleton_run3_run2():
    """phase A: walls stay inside the outline, never overlap a room; unmarked space is reported, not drawn as wall"""
    import json, tempfile, ezdxf, skeleton_stage as K
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples")
    for run in ("run3", "run2"):
        out = json.load(open(os.path.join(ex, run, "rooms.json"), encoding="utf-8"))
        E, I, issues, U = K.walls(out)
        V = Polygon(out["vertices"]).buffer(0.5); R = unary_union([Polygon(r["poly"]) for r in out["rooms"]])
        for p in E + I:
            assert p.difference(V).area < 1 and p.intersection(R).area < 1, run
        if run == "run3":
            assert U and any("לא סומן כחלל" in i for i in issues)  # the two halls the pilot did not mark
        m = K.run(out, tempfile.mkdtemp(), run)
        assert m["counts"]["dims"] == sum(1 for c in out["chains"] for sg in c["segs"] if not sg.get("excluded"))


def test_heb_miryl():
    """MIRYL: keyboard keys of SI-1452, normal order (pilot: ס=x ל=k ו=u ן=i); every letter maps and round-trips"""
    import heb, json, tempfile, ezdxf, skeleton_stage as K
    assert heb.encode("סלון", "miryl") == "xkui"
    abc = "אבגדהוזחטיךכלםמןנסעףפץצקרשת"
    assert heb.decode_miryl(heb.encode(abc, "miryl")) == abc and len(set(heb.encode(abc, "miryl"))) == len(abc)
    assert heb.encode("280×437  12.24 מ״ר", "miryl") == '280*437  12.24 n"r'
    assert heb.encode("חדר", "unicode") == "חדר"
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3", "rooms.json")
    d = tempfile.mkdtemp(); K.run(json.load(open(ex, encoding="utf-8")), d, "t", hebmode="miryl")
    doc = ezdxf.readfile(os.path.join(d, "work.dxf"))
    assert doc.styles.get("KAIMA-HEB").dxf.font == "miryl.shx" and heb.detect(doc) == "miryl"
    assert all(not any("\u0590" <= ch <= "\u05ff" for ch in t.dxf.text) for t in doc.modelspace().query("TEXT"))
    for t in doc.modelspace().query("TEXT"):  # digits never in the Hebrew (SHX) style
        assert not (t.dxf.style == "KAIMA-HEB" and any(ch.isdigit() for ch in t.dxf.text)), t.dxf.text
    assert doc.dimstyles.get("KAIMA-100").dxf.dimtxsty == "Standard"


def test_openings_run3_reference():
    """the pilot's approved run3 openings (examples/run3/openings_ref.json), given along the edges: 6 windows + 2 doors
    cut and drawn; every door leaf starts on a jamb and its arc ends on the other jamb (fills the opening exactly)"""
    import json, math, tempfile, ezdxf, skeleton_stage as K
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    out = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8"))
    ops = [{"edge": 3, "type": "window", "s": 1150.6, "e": 1286.6}, {"edge": 3, "type": "window", "s": 819.6, "e": 959.6},
           {"edge": 3, "type": "window", "s": 512.6, "e": 656.6}, {"edge": 3, "type": "window", "s": 176.6, "e": 326.6},
           {"edge": 4, "type": "window", "s": 360, "e": 444}, {"edge": 1, "type": "window", "s": 235.9, "e": 345.9},
           {"edge": 0, "type": "door", "s": 255, "e": 342, "hinge": "start"}, {"edge": 0, "type": "door", "s": 1310, "e": 1384, "hinge": "end"}]
    d = tempfile.mkdtemp(); m = K.run(out, d, "t", openings=ops)
    assert m["counts"]["windows"] == 6 and m["counts"]["doors_ext"] == 2
    msp = ezdxf.readfile(os.path.join(d, "work.dxf")).modelspace()
    ref = json.load(open(os.path.join(ex, "openings_ref.json"), encoding="utf-8"))
    for dr in ref["doors"]:
        arc = min(msp.query('ARC[layer=="A-DOOR-EXTR"]'), key=lambda a: math.dist((a.dxf.center.x, a.dxf.center.y), dr["hinge"]))
        assert math.dist((arc.dxf.center.x, arc.dxf.center.y), dr["hinge"]) < 2 and abs(arc.dxf.radius - dr["width"]) < 1.5


def test_previews_cumulative_transparent():
    """every category gets a transparent preview in job.frame; later categories never appear in earlier previews"""
    import json, tempfile, numpy as np, skeleton_stage as K, previews
    from PIL import Image
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples")
    out = json.load(open(os.path.join(ex, "run3", "rooms.json"), encoding="utf-8"))
    d = tempfile.mkdtemp(); K.run(out, d, "t")
    fr = os.path.join(d, "frame.json")
    json.dump({"H": 1947, "W": 2200, "mn": [-120, -770], "mx": [1782.3, 896.9], "pad": 80, "sc": 1.0723860589812333}, open(fr, "w", encoding="utf-8"))
    res = previews.main(os.path.join(d, "work.dxf"), os.path.join(d, "pv"), fr)
    assert set(res) == {k for k, _ in previews.CATS}
    ink = {k: (np.asarray(Image.open(f))[..., 3] > 0).sum() for k, f in res.items()}
    im = Image.open(res["wall_ext"]); assert im.mode == "RGBA" and im.size == (2200, 1947)
    assert np.asarray(im)[0, 0, 3] == 0  # transparent background
    assert ink["wall_ext"] <= ink["wall_int"] < ink["dims"] < ink["text"]  # cumulative


def test_ui_script_parses():
    """the tool page's script must parse (a stray // once commented out the end of a line and the page hung on 'טוען…')"""
    import re, shutil, subprocess, tempfile
    if not shutil.which("node"):
        return
    html = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui", "plan2cad.html"), encoding="utf-8").read()
    for i, js in enumerate(re.findall(r"<script>(.*?)</script>", html, re.S)):
        f = os.path.join(tempfile.mkdtemp(), f"s{i}.js"); open(f, "w", encoding="utf-8").write(js)
        r = subprocess.run(["node", "--check", f], capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr


def test_stage0_unassigned_space_is_a_question():
    """run3 as the pilot read it (8 rooms, halls missing): solve-level check flags both halls as spaces with no room and
    asks; a point marked solid turns that area into wall (no question, no P2C-CHECK)"""
    import json, read_plan, skeleton_stage as K
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    out = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8")); out["questions"] = []
    U = read_plan.spaces(out)
    assert len(U) == 2 and all(4 < u["area"] < 5 for u in U)
    assert [q["kind"] for q in out["questions"]] == ["space", "space"]
    out2 = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8")); out2["questions"] = []
    out2["solid"] = [U[0]["at"]]
    assert len(read_plan.spaces(out2, out2["solid"])) == 1
    _, _, issues, U2 = K.walls(out2)
    assert len(U2) == 1 and sum("לא סומן כחלל" in i for i in issues) == 1


def test_openings_check_flags_corner():
    """openings drawn back on the wall crops; an opening with no wall on one side is flagged"""
    import json, shutil, tempfile, read_plan as R
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    j = tempfile.mkdtemp(); R.prep(os.path.join(ex, "source_rot.jpg"), j, 0)
    for f in ("corr.json", "rooms.json"):
        shutil.copy(os.path.join(ex, f), j)
    R.edges(j)
    ops = [{"edge": 4, "type": "window", "s": 360, "e": 444}, {"edge": 0, "type": "window", "s": 0, "e": 80}]
    json.dump(ops, open(os.path.join(j, "openings_cm.json"), "w", encoding="utf-8"))
    W = R.openings_check(j)
    assert len(W) == 1 and W[0].startswith("חלון 1 בקיר 0") and os.path.exists(os.path.join(j, "crops", "open_4.png"))
    import re
    assert not re.search(r"[A-Za-z]{3,}", W[0]), W[0]            # the warning reaches the client as the stage's note: Hebrew only


def test_partitions_snap_and_dims():
    """round 3: a partition read from the image is trimmed back where it overshoots into a wall, extended to a wall
    face ≤ 40 cm away, joined to another partition at a clean 90°, and gets measured dimensions on both sides"""
    import json, tempfile, ezdxf, skeleton_stage as K
    from shapely.geometry import Polygon
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    out = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8"))
    d = tempfile.mkdtemp()
    m = K.run(out, d, "t", partitions=[{"a": [680, 10], "b": [680, 440], "t": 10}, {"a": [700, 200], "b": [760, 200], "t": 10}])
    msp = ezdxf.readfile(os.path.join(d, "work.dxf")).modelspace()
    P = [Polygon([p[:2] for p in e.get_points()]) for e in msp.query('LWPOLYLINE[layer=="A-WALL-INTR"]')]
    b = [p.bounds for p in P if 600 < p.bounds[0] < 800]
    assert len(b) == 1, b  # the two read partitions are one clean polygon
    x0, y0, x1, y1 = b[0]
    assert abs(x0 - 675) < 1 and abs(x1 - 760) < 1 and 18 < y0 <= 20 and 457 <= y1 < 459
    got = sorted(round(dm.get_measurement()) for dm in msp.query("DIMENSION") if 600 < dm.dxf.defpoint2[0] < 800 and 25 < dm.dxf.defpoint2[1] < 450)
    for v in (134, 136, 175, 252):
        assert v in got, (v, got)
    assert sum("מחיצה" in i for i in m["issues"]) == 2


def test_sections_never_along_a_wall():
    """round 3: the automatic sections move off any wall they would run along (run3: x=831 is inside the party wall)"""
    import json, skeleton_stage as K
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    out = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8"))
    E, I, _, _ = K.walls(out); W = unary_union(list(E) + list(I))
    for s in K.auto_sections(out["vertices"], W):
        ln = LineString(s["pts"])
        x = ln.intersection(W); pieces = [g.length for g in getattr(x, "geoms", [x]) if not g.is_empty]
        assert pieces and max(pieces) <= 70, (s, max(pieces or [0]))  # every crossing is across a wall, none along one


def test_wide_door_becomes_window():
    """round 3: a hinged door is not wider than 100 — a wider exterior 'door' is drawn as glazing and flagged"""
    import json, shutil, tempfile, read_plan as R
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    j = tempfile.mkdtemp()
    for f in ("corr.json", "rooms.json"):
        shutil.copy(os.path.join(ex, f), j)
    V = json.load(open(os.path.join(j, "rooms.json"), encoding="utf-8"))["vertices"]; H = R._H(j)
    a, b = V[3], V[4]  # bottom edge, a -> b along -x
    L = abs(a[0] - b[0])
    json.dump([{"edge": 3, "a": a, "b": b, "len": L, "inward": [0, 1]}], open(os.path.join(j, "edges.json"), "w", encoding="utf-8"))
    px = lambda s: R._tf(H, [[a[0] - s, a[1]]])[0]
    json.dump([{"edge": 3, "type": "door", "a_px": px(200), "b_px": px(470)}, {"edge": 3, "type": "door", "a_px": px(600), "b_px": px(690), "swing": "out"},
               {"edge": 3, "type": "door", "a_px": px(800), "b_px": px(890)}], open(os.path.join(j, "openings.json"), "w", encoding="utf-8"))
    res = R.openings_cm(j)
    assert [o["type"] for o in res] == ["window", "door", "door"] and "רחב מדלת ציר" in res[0]["note"]
    assert [o["swing"] for o in res[1:]] == ["out", "in"]          # the side a door opens to, as read; inward when nothing was read


def test_door_swing_is_drawn_on_its_side():
    """a door that opens outward has its leaf outside the wall, one that opens inward — inside"""
    import ezdxf, skeleton_stage as S
    doc = ezdxf.new(); msp = doc.modelspace()
    # the wall runs along +x between y = 0 (outer face) and y = 20; the opening is 100..190; n points inward
    leaf = lambda sw: doc.entitydb[S.draw_opening(msp, {"type": "door", "hinge": "start", "swing": sw}, (100, 0), (190, 0), (0, 1), 20)[0]].dxf.end.y
    assert leaf("in") > 20 and leaf("out") < 0


def test_written_wall_thickness_is_not_flagged():
    """a wall as thick as a dimension written on the plan (22, 12) is what the plan says; a thickness nobody wrote is flagged"""
    import json, os, tempfile, rooms
    tmp = tempfile.mkdtemp()
    corr = {"pairs": [[[0, 0], [0, 100]], [[100, 0], [50, 100]], [[100, 100], [50, 50]], [[0, 100], [0, 50]]]}
    px = lambda x: x / 2; py = lambda y: 100 - y / 2
    def solve(X, segs, total):
        Y = {"bot_o": 0, "bot_i": 20, "top_i": 380, "top_o": 400}
        d = {"lines": {"x": {k: [px(v), 50] for k, v in X.items()}, "y": {k: [py(v), 50] for k, v in Y.items()}},
             "chains": [{"id": "H", "axis": "x", "at_px": 0, "segs": segs}, {"id": "T", "axis": "x", "at_px": 0, "segs": [{"from": "o0", "to": "o1", "v": total}]},
                        {"id": "V", "axis": "y", "at_px": 0, "segs": [{"from": "bot_o", "to": "top_o", "v": 400}]}],
             "rooms": [{"id": "A", "name": "a", "x": ["i0", "a"], "y": ["bot_i", "top_i"]}, {"id": "B", "name": "b", "x": ["b", "i1"], "y": ["bot_i", "top_i"]}],
             "outline": [["o0", "bot_o"], ["o1", "bot_o"], ["o1", "top_o"], ["o0", "top_o"]], "anchors": [["x", "o0", 0], ["y", "bot_o", 0]]}
        cp, kp = os.path.join(tmp, "c.json"), os.path.join(tmp, "k.json")
        json.dump(d, open(cp, "w", encoding="utf-8")); json.dump(corr, open(kp, "w", encoding="utf-8"))
        return rooms.run(cp, kp)["gaps"][0]
    S = lambda *v: [{"from": a, "to": b, "v": x} for (a, b), x in zip([("o0", "i0"), ("i0", "a"), ("a", "b"), ("b", "i1"), ("i1", "o1")], v)]
    g = solve({"o0": 0, "i0": 20, "a": 320, "b": 342, "i1": 612, "o1": 632}, S(20, 300, 22, 270, 20), 632)
    assert (g["t"], g["status"]) == (22, "ok"), g                 # 22 is written between the rooms
    segs = [x for x in S(20, 300, 0, 263, 20) if x["v"]]          # the wall between the rooms has no dimension of its own
    g = solve({"o0": 0, "i0": 20, "a": 320, "b": 337, "i1": 600, "o1": 620}, segs, 620)
    assert (g["t"], g["status"]) == (17, "bad"), g


def test_notes_are_hebrew_and_go_to_their_category():
    """what the client is told about a stage: Hebrew, under the category it is about; no exterior door at all is said"""
    import json, re, shutil, tempfile, stage_run as SR, read_plan as R
    assert [SR.issue_cat(t) for t in ("דלת פנים 2: רוחב לא כתוב", "דלת 1 בקיר 3: חופף לפתח 1", "חלון 2 בקיר 6: בפינת הקיר", "מחיצה 1: כולה בתוך קיר",
                                      "אסלה 1: אין קיר מאחוריו", "שרשרת H: נכתב 1264, במודל 1242.0", "לאורך ~100 ס״מ מהקונטור אין קיר חוץ")] == \
        ["door_int", "door_ext", "window", "wall_int", "sanitary", "dims", "wall_ext"]
    n = SR.notes_for("window", ["חלון 2 בקיר 6: בפינת הקיר", "דלת 1 בקיר 3: חופף לפתח 1"], ["מחיצה 1: כולה בתוך קיר", "חלון 2 בקיר 6: בפינת הקיר"])
    assert n == {"window": "חלון 2 בקיר 6: בפינת הקיר", "door_ext": "דלת 1 בקיר 3: חופף לפתח 1"}, n   # each under its own; said once; partitions are not this run's
    assert SR.notes_for("stairs", ["משהו שהבדיקה מצאה"], [])["stairs"] == "משהו שהבדיקה מצאה"      # a warning of the run's own check is never lost
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    j = tempfile.mkdtemp(); R.prep(os.path.join(ex, "source_rot.jpg"), j, 0)
    for f in ("corr.json", "rooms.json"):
        shutil.copy(os.path.join(ex, f), j)
    R.edges(j); E = json.load(open(os.path.join(j, "edges.json"), encoding="utf-8")); H = R._H(j)
    e = E[0]; a, b = e["a"], e["b"]; u = [(b[0] - a[0]) / e["len"], (b[1] - a[1]) / e["len"]]
    px = lambda s: R._tf(H, [[a[0] + u[0] * s, a[1] + u[1] * s]])[0]
    json.dump([{"edge": e["edge"], "type": "window", "a_px": px(2), "b_px": px(82)}], open(os.path.join(j, "openings.json"), "w", encoding="utf-8"))   # a window at the corner, no door
    r = SR.main([j, "window", "c1", "--job-id=t"])
    w, d = r["stages"]["window"]["note"], r["stages"]["door_ext"]["note"]
    assert "בפינת הקיר" in w and w.startswith("חלון") and SR.NO_DOOR in d, (w, d)
    assert not re.search(r"[A-Za-z]{3,}", w + d), (w, d)


def test_doors_int_cut_and_drawn():
    """phase B: an interior door is snapped to the wall it sits in and cut through its full thickness; hinged = leaf on
    the swing face from the hinge jamb + arc to the other jamb; sliding = 2 panels; wider than 100 = a passage"""
    import json, tempfile, ezdxf, skeleton_stage as K
    from shapely.geometry import Polygon, box
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    out = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8")); d = tempfile.mkdtemp()
    m = K.run(out, d, "t", doors_int=[{"a": [831, 200], "b": [831, 285], "kind": "hinge", "hinge": "a", "into": [900, 240], "width": 80},
                                      {"a": [537, 100], "b": [537, 180], "kind": "slide", "width": None},
                                      {"a": [831, 330], "b": [831, 450], "kind": "hinge", "hinge": "b", "into": [700, 400], "width": None}])
    assert m["counts"]["doors_int"] == 3 and any("שורטטה כמעבר" in i for i in m["issues"])
    msp = ezdxf.readfile(os.path.join(d, "work.dxf")).modelspace()
    W = [Polygon([p[:2] for p in e.get_points()]) for e in msp.query("LWPOLYLINE") if e.dxf.layer in ("A-WALL-INTR", "A-WALL-EXTR")]
    for bx in [(821, 205, 841, 280), (534, 105, 541, 175), (821, 335, 841, 445)]:
        assert sum(w.intersection(box(*bx)).area for w in W) < 1, bx
    assert sum(w.intersection(box(821, 100, 841, 190)).area for w in W) > 1700  # the wall stays beside the doors
    arc = msp.query('ARC[layer=="A-DOOR-INTR"]')[0]
    assert abs(arc.dxf.center.x - 841.2) < 1 and abs(arc.dxf.center.y - 202.5) < 1 and abs(arc.dxf.radius - 80) < 0.5
    assert len(msp.query('LINE[layer=="A-DOOR-INTR"]')) == 3  # leaf + 2 sliding panels; the passage draws nothing


def test_stairs_equal_treads():
    """phase B: a flight = first/last tread edges + the riser count -> treads equally spaced, outline, walking arrow"""
    import skeleton_stage as K
    G = K.stairs_geom({"flights": [{"start": [[20, 21], [120, 19]], "end": [[120, 268], [20, 268]], "n": 10}], "lines": [[[120, 268], [150, 240]]]})
    assert G[0] == [[20, 20.0], [120, 20.0], [120, 268.0], [20, 268.0], [20, 20.0]]
    ys = [g[0][1] for g in G[1:10]]
    assert len(ys) == 9 and all(abs((b - a) - 24.8) < 0.01 for a, b in zip(ys, ys[1:]))
    assert len(G) == 13  # + walking line, arrow head, one extra line


def test_fixtures_snap_and_standard():
    """phase B: fixtures are blocks of standard footprints, back side on the wall face, rotated to face the room;
    a non-standard size is kept (scaled) and flagged"""
    import json, tempfile, ezdxf, skeleton_stage as K
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    out = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8")); d = tempfile.mkdtemp()
    m = K.run(out, d, "t", fixtures=[{"type": "wc", "p": [60, 380], "q": [100, 450], "back": [80, 470]},
                                     {"type": "basin", "p": [25, 300], "q": [63, 350], "back": [5, 325]},
                                     {"type": "shower", "p": [100, 290], "q": [160, 340], "back": [130, 270]}])
    I = {e.dxf.name: e for e in ezdxf.readfile(os.path.join(d, "work.dxf")).modelspace().query("INSERT")}
    wc, bs = I["P2C-WC-40x70"], I["P2C-BASIN-50x40"]
    assert abs(wc.dxf.insert.y - 457) < 0.5 and wc.dxf.rotation == 180 and wc.dxf.layer == "A-FLOR-PFIX"
    assert abs(bs.dxf.insert.x - 19.4) < 0.5 and bs.dxf.rotation == -90
    assert sum("כפי שמצויר" in i for i in m["issues"]) == 1  # the shower keeps its drawn 60×50


def test_partitions_l_corner_and_measured_layer():
    """round 4 prep: two partitions read as an L (free ends near each other) join flush — one polygon, 6 corners, no
    step; measured dimensions go to their own layer A-ANNO-DIMS-MEAS (Yaakov: option ג)"""
    import json, tempfile, ezdxf, skeleton_stage as K
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    out = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8"))
    E, I, _, _ = K.walls(out)
    P, L, _ = K.add_partitions(E, I, [{"a": [650, 100], "b": [650, 297], "t": 10}, {"a": [656, 302], "b": [750, 302], "t": 10}])
    U = unary_union(P).simplify(0.01)
    assert U.geom_type == "Polygon" and len(U.exterior.coords) - 1 == 6, list(U.exterior.coords)
    d = tempfile.mkdtemp(); K.run(out, d, "t", partitions=[{"a": [680, 10], "b": [680, 440], "t": 10}])
    msp = ezdxf.readfile(os.path.join(d, "work.dxf")).modelspace()
    meas = msp.query('DIMENSION[layer=="A-ANNO-DIMS-MEAS"]')
    assert len(meas) == 2 and all(dm.dxf.layer == "A-ANNO-DIMS-MEAS" for dm in meas)


def test_columns_view_furniture_kitchen():
    """the last 4 categories: a column snaps to a standard size, is filled and cuts the wall under it; a dashed line in
    view; furniture moved onto a wall face ≤ 15 cm; a kitchen counter at depth 60 with its back on the walls"""
    import json, tempfile, ezdxf, skeleton_stage as K
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    out = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8")); d = tempfile.mkdtemp()
    K.run(out, d, "t", columns=[{"p": [818, 100], "q": [843, 122]}], wall_view=[{"pts": [[600, 300], [700, 302]], "dashed": True}, {"pts": [[600, 350], [700, 350]]}],
          furniture=[{"type": "bed", "shape": "rect", "p": [560, 30], "q": [720, 230]}],
          kitchen={"counters": [{"p": [850, 25], "q": [1110, 88]}], "items": [{"type": "stove", "p": [1000, 30], "q": [1060, 80]}]})
    msp = ezdxf.readfile(os.path.join(d, "work.dxf")).modelspace()
    pts = lambda lay: [[tuple(round(c) for c in p[:2]) for p in e.get_points()] for e in msp.query("LWPOLYLINE") if e.dxf.layer == lay]
    assert pts("A-COLS") == [[(818, 101), (843, 101), (843, 121), (818, 121)]] and len(msp.query('HATCH[layer=="A-COLS"]')) == 1
    assert pts("A-FURN")[0][0] == (560, 20)                       # moved 10 down onto the wall face
    assert pts("A-FLOR-CASE")[0] == [(841, 20), (1101, 20), (1101, 80), (841, 80)]
    wv = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "A-WALL-PRHT"]
    assert [e.dxf.linetype for e in wv] == ["HIDDEN", "BYLAYER"] and len(msp.query('CIRCLE[layer=="A-FLOR-CASE"]')) == 4  # above: dashed; seen below: solid


def test_balcony_group_and_stairs_clip():
    """round 4: a balcony outside the outline is drawn (edge on A-FLOR-OTLN, parapet on A-WALL-EXTR); an L room of two
    rectangles in one group gets one name; stair lines are clipped at the walls"""
    import json, tempfile, ezdxf, skeleton_stage as K
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    out = json.load(open(os.path.join(ex, "rooms.json"), encoding="utf-8")); d = tempfile.mkdtemp()
    out["rooms"][2]["group"] = out["rooms"][3]["group"] = "g1"; out["rooms"][3]["name"] = out["rooms"][2]["name"]
    K.run(out, d, "t", balconies=[{"outline": [[0, 477], [400, 477], [400, 600], [0, 600]],
                                   "parapets": [{"a": [5, 600], "b": [395, 600], "t": 10}, {"a": [10, 477], "b": [10, 600], "t": 20, "cut": True}]}],
          stairs={"flights": [], "lines": [[[100, 100], [100, 700]]]})
    msp = ezdxf.readfile(os.path.join(d, "work.dxf")).modelspace()
    otl = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "A-FLOR-OTLN"]
    assert len(otl) == 2
    lay = lambda L: [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == L]
    assert any(abs(min(p[1] for p in e.get_points()) - 595) < 1 for e in lay("A-WALL-PRHT"))   # the railing: seen, not cut
    assert any(abs(min(p[0] for p in e.get_points())) < 1 and max(p[1] for p in e.get_points()) > 590 for e in lay("A-WALL-EXTR"))  # the filled side wall: cut
    names = [t.dxf.text for t in msp.query("TEXT") if t.dxf.layer == "A-ANNO-TEXT"]
    assert len(names) == len(out["rooms"]) - 1
    st = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "A-FLOR-STRS"]
    assert st and all(20 - 1 <= p[1] <= 457 + 1 for e in st for p in e.get_points())  # inside the free space only


def test_stage_run_one_command():
    # one command: reading (px) -> cm + check, skeleton with every reading present, out/<cmd_id>.json
    import json, shutil, tempfile, stage_run
    R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    d = tempfile.mkdtemp()
    shutil.copy(os.path.join(R, "rooms.json"), d)
    json.dump(json.load(open(os.path.join(R, "openings_truth.json"), encoding="utf-8"))["openings"], open(os.path.join(d, "openings_cm.json"), "w", encoding="utf-8"))
    r = stage_run.main([d, "window", "c1", "--job-id=t"])
    assert r["work_dxf"] and os.path.exists(r["work_dxf"]) and r["stages"]["window"]["status"] == "ready"
    assert r["counts"]["windows"] >= 7, r["counts"]
    assert json.load(open(os.path.join(d, "out", "c1.json"), encoding="utf-8"))["counts"] == r["counts"]


def test_coverage_flags_missing_partition():
    # drawn model without a partition the image has -> one candidate on it; with it -> none there
    import json, tempfile, cv2, numpy as np, read_plan, skeleton_stage
    d = tempfile.mkdtemp()
    out = {"vertices": [[0, 0], [600, 0], [600, 400], [0, 400]], "rooms": [], "chains": []}
    im = np.full((420, 620), 255, np.uint8)
    cv2.rectangle(im, (10, 10), (610, 410), 0, 3)          # exterior wall (1 px = 1 cm, origin +10)
    cv2.line(im, (310, 10), (310, 410), 0, 3)              # a partition at x=300 cm
    cv2.imwrite(os.path.join(d, "work.jpg"), im[::-1].copy())  # y up in cm -> flip rows
    json.dump({"pairs": [[[0, 0], [10, 410]], [[600, 0], [610, 410]], [[600, 400], [610, 10]], [[0, 400], [10, 10]]]},
              open(os.path.join(d, "corr.json"), "w", encoding="utf-8"))
    json.dump(out, open(os.path.join(d, "rooms.json"), "w", encoding="utf-8"))
    import ezdxf
    for name, part in (("a.dxf", False), ("b.dxf", True)):
        doc = ezdxf.new(); m = doc.modelspace()
        m.add_lwpolyline([(0, 0), (600, 0), (600, 400), (0, 400)], close=True, dxfattribs={"layer": "A-WALL-EXTR"})
        m.add_lwpolyline([(5, 5), (595, 5), (595, 395), (5, 395)], close=True, dxfattribs={"layer": "A-WALL-EXTR"})  # inner ring
        if part:
            m.add_line((300, 0), (300, 400), dxfattribs={"layer": "A-WALL-INTR"})
        doc.saveas(os.path.join(d, name))
    C, _ = read_plan.coverage(d, os.path.join(d, "a.dxf"))
    assert any(abs((c["bbox_px"][0] + c["bbox_px"][2]) / 2 - 310) < 6 for c in C), C
    C, _ = read_plan.coverage(d, os.path.join(d, "b.dxf"))
    assert not C, C


def test_outline_status_written_by_script():
    """stage 0: outline_stage.py gives the complete job.outline — status and rev come from the script, never from a hand
    (the tool opens "מאשר" by outline.status; a client run stuck on "מנתח את התמונה…" because it was never written)"""
    import json, tempfile, outline_stage as OS
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3", "rooms.json")
    d = tempfile.mkdtemp(); dr = os.path.join(d, "draw"); out = os.path.join(d, "out", "c1.json")
    p = OS.write(ex, dr, "J", out=out, result="r")
    o = p["outline"]
    assert o["status"] == "updated" and o["rev"] == 1 and len(o["vertices"]) == 5 and "step" not in p
    res = json.load(open(out, encoding="utf-8"))
    assert res["work_dxf"].endswith("work.dxf") and res["result"] == "r" and res["job_file"].endswith("c1.job.json")
    # the file the session sends to the store as it is. The store merges nested objects, so consumed fields are removed explicitly
    sent = json.load(open(res["job_file"], encoding="utf-8")); D = {"__delete__": True}
    assert list(sent) == ["outline"] and {k: v for k, v in sent["outline"].items() if v != D} == o
    assert all(sent["outline"][k] == D for k in ("dirty", "request", "lengths"))
    # the client answered, edited and sent comments; Claude solved again: the client's fields stay, what the new geometry consumed goes
    prev = os.path.join(d, "job.json")
    json.dump({"step": "trace", "outline": {**o, "status": "comments", "dirty": True, "lengths": [1, 2, 3, 4, 5], "request": {"at": "t"},
                                             "choice": {"space:s0": "room"}, "chainEdits": {"H:0": 21}, "feedback": {"at": "t", "text": "x"},
                                             "sections": [{"label": "A", "pts": [[0, 100], [500, 100]]}]}}, open(prev, "w", encoding="utf-8"))
    o2 = OS.write(ex, dr, "J", prev=prev)["outline"]
    assert o2["status"] == "updated" and o2["rev"] == 2
    assert o2["choice"] == {"space:s0": "room"} and o2["chainEdits"] == {"H:0": 21} and o2["sections"][0]["label"] == "A" and "feedback" in o2
    assert not any(k in o2 for k in ("dirty", "lengths", "request"))
    # approve with changes: closed and answered -> final, and the step moves in the same write; an open question keeps it "updated"
    p3 = OS.write(ex, dr, "J", prev=prev, approve=True)
    assert p3["outline"]["status"] == "final" and p3["step"] == "draw" and p3["traceFinalAt"]
    q = json.load(open(ex, encoding="utf-8")); q["questions"] = [{"key": "space:s9", "kind": "space"}]
    qp = os.path.join(d, "rooms_q.json"); json.dump(q, open(qp, "w", encoding="utf-8"))
    p4 = OS.write(qp, dr, "J", prev=prev, approve=True)
    assert p4["outline"]["status"] == "updated" and "step" not in p4
    # "ערכתי באוטוקד": the outline read back from the client's file is final
    out3 = os.path.join(d, "out", "c3.json")
    OS.write(ex, dr, "J", prev=prev)
    OS.read(os.path.join(dr, "work.dxf"), os.path.join(dr, "model.json"), prev=prev, out=out3)
    r3 = json.load(open(json.load(open(out3, encoding="utf-8"))["job_file"], encoding="utf-8"))
    assert r3["outline"]["status"] == "final" and r3["step"] == "draw" and len(r3["outline"]["vertices"]) == 5 and r3["outline"]["rev"] == 2
    assert r3["outline"]["dirty"] == D


def test_tool_state_is_what_the_page_shows():
    """engine/tool_state.py — the check before every chat line: "ממתין לאישורך" only when "מאשר" is open in the tool.
    The work is a job and a floor per plan the client marked; the floor on screen is the first one that is not finished."""
    import json, re, subprocess, tempfile, tool_state as T, previews
    _view = T.view   # this test covers the step-by-step tool (autopilot off); autopilot has its own tests in test_tool_state.py
    view0 = lambda j, *a, **k: _view({"autopilot": False, **j}, *a, **k)
    V = [[0, 0], [1240, 0], [1240, 520], [0, 520]]
    plan = lambda n: {"id": f"p{n}", "kind": "plan", "name": f"קומה {n}", "page": 1, "px": [0, 0, 10, 10], "n": n}
    SEC = {"id": "s1", "kind": "section", "name": "חתך A-A", "page": 1, "px": [0, 0, 10, 10]}
    sheet = lambda items, **kw: {"status": "ready", "rev": 1, "pages": [{"n": 1, "w": 100, "h": 100}], "items": items, "selected": None, **kw}
    SRC = {"assetId": "a", "name": "sheet.pdf", "sentAt": "2026-12-09T12:00:00Z"}
    # step 1 — the file, then the plans found in it
    r = view0({"step": "upload"}); assert r["verdict"] == "waiting_client" and not r["approve_open"]          # no file: the tool waits for one
    r = view0({"step": "upload", "source": SRC}); assert r["verdict"] == "busy" and r["stage"] == "sheet"      # a file, not read yet
    r = view0({"step": "upload", "source": {**SRC, "sentAt": None}})
    assert r["verdict"] == "waiting_client" and r["shows"] == "הקובץ הועלה" and not r["approve_open"] and "sentAt" in r["fix"]   # Claude was never told: the tool waits for "שלח ל-Claude"
    r = view0({"source": SRC, "sheet": sheet([plan(1), plan(2), SEC])})
    assert r["approve_open"] and r["verdict"] == "waiting_approval" and r["shows"] == "בגיליון נמצאו 2 תוכניות. מה לשרטט?"   # the client marks what to draw
    r = view0({"source": SRC, "sheet": sheet([plan(1)])}); assert r["approve_open"] and r["shows"] == "בקובץ נמצאה תוכנית אחת"
    r = view0({"source": SRC, "sheet": sheet([SEC])}); assert not r["approve_open"] and r["verdict"] == "waiting_client"   # a section only: another file
    bad = lambda n: {**plan(n), "unreadable": True}   # no written dimension can be read: shown, never a floor
    r = view0({"source": SRC, "sheet": sheet([plan(1), bad(2)])}); assert r["approve_open"] and r["shows"] == "בגיליון נמצאו 2 תוכניות. מה לשרטט?"
    r = view0({"source": SRC, "sheet": sheet([bad(1), bad(2), SEC])})
    assert not r["approve_open"] and r["verdict"] == "waiting_client" and r["shows"] == "המידות בקובץ לא קריאות — העלה סריקה איכותית יותר"
    r = view0({"step": "draw", "source": SRC, "sheet": sheet([plan(1), bad(2), plan(3)], status="confirmed", selected=["p1", "p2", "p3"])}, {"p1": {"step": "draw", "outline": {"vertices": V, "status": "final"}}},
               {"p1": {k: {"status": "approved"} for k, _ in T.ROLES}})
    assert r["floor"] == "p3", r                                                                               # an unreadable plan is skipped even if it was marked by hand
    r = view0({"step": "upload", "source": SRC, "sheet": sheet([plan(1)], status="confirmed", selected=["p1"])})
    assert r["verdict"] == "inconsistent" and "job.step" in r["fix"]                                            # confirmed, the step never moved
    assert view0({"step": "trace", "source": SRC})["step"] == "upload"                                         # a step this version does not know
    # step 2 — stage 0 of the floor on screen
    job = {"step": "draw", "source": SRC, "sheet": sheet([plan(1), plan(2), plan(3)], status="confirmed", selected=["p1", "p3"])}
    view = lambda floor=None, stages=None: view0(job, {} if floor is None else {"p1": floor}, {"p1": stages or {}})
    r = view(); assert r["verdict"] == "busy" and (r["floor"], r["stage"]) == ("p1", "outline") and "floors/p1" in r["fix"]   # no document of the floor yet
    r = view({"step": "trace"}); assert r["verdict"] == "busy" and r["shows"] == "מנתח את התמונה…"
    r = view({"step": "trace", "outline": {"vertices": V, "status": "updated"}}); assert r["approve_open"] and r["verdict"] == "waiting_approval"
    r = view({"step": "trace", "outline": {"vertices": V}}); assert r["approve_open"] and r["fix"]            # no status: shown as ready, and flagged
    r = view({"step": "trace", "outline": {"vertices": V, "status": "updated", "questions": [{"key": "q"}]}})
    assert not r["approve_open"] and r["verdict"] == "waiting_client"                                           # waits for the client's answer, not for approval
    r = view({"step": "trace", "outline": {"vertices": V, "status": "updated", "questions": [{"key": "q"}], "choice": {"q": "room"}}}); assert r["approve_open"]
    r = view({"step": "trace", "outline": {"vertices": V, "status": "updated", "lengths": [1300, 520, 1240, 520]}})
    assert not r["approve_open"] and "לא נסגר" in r["shows"]
    r = view({"step": "trace", "outline": {"vertices": V, "status": "comments"}}); assert r["verdict"] == "busy" and r["shows"] == "מתקן לפי ההערות…"
    r = view({"step": "trace", "outline": {"vertices": V, "status": "comments", "chat": {"status": "fixing", "summary": "x"}}})
    assert r["verdict"] == "busy" and r["shows"] == T.CHAT_FIX                                                  # the fix agreed in the chat is running
    r = view({"step": "trace", "outline": {"vertices": V, "status": "final"}}); assert r["verdict"] == "inconsistent"   # approved, the floor never moved
    # the categories of the floor
    FIN = {"step": "draw", "outline": {"vertices": V, "status": "final"}}
    r = view(FIN, {"wall_ext": {"status": "ready"}}); assert r["approve_open"] and r["stage"] == "wall_ext"
    r = view(FIN, {"wall_ext": {"status": "working"}}); assert r["verdict"] == "busy"
    r = view(FIN); assert r["verdict"] == "inconsistent"                                                        # current category pending: nothing to press
    r = view(FIN, {"wall_ext": {"status": "clarify", "chat": {"status": "asked", "text": "?"}}})
    assert not r["approve_open"] and r["verdict"] == "waiting_client" and r["shows"] == "מחכה לך בשיחה"         # the client answers in the chat
    r = view(FIN, {"wall_ext": {"status": "comments", "chat": {"status": "fixing", "summary": "x"}}}); assert r["verdict"] == "busy" and r["shows"] == T.CHAT_FIX
    r = view({**FIN, "changes": {"items": [{"cat": "wall_ext"}]}}, {"wall_ext": {"status": "approved"}, "slab": {"status": "ready"}})
    assert not r["approve_open"] and r["verdict"] == "waiting_client"
    # floors one after the other; a plan the client did not mark (p2) is not a floor
    ALL = {k: {"status": "approved"} for k, _ in T.ROLES}
    # an edited file the client uploaded and Claude was never told about (the send that follows a file pick is refused): the tool
    # shows no work and waits for "שלח ל-Claude", whatever the next category says; once the file carries sentAt the work goes on
    UP = {"assetId": "a1", "name": "work_v2.dxf", "v": 2, "enc": "base64"}
    r = view(FIN, {"wall_ext": {"status": "self_fixed", "fixed": UP}, "slab": {"status": "working"}})
    assert (r["stage"], r["verdict"], r["shows"]) == ("wall_ext", "waiting_client", T.HELD_FIX) and not r["approve_open"], r
    assert "floors/p1/stages/wall_ext.fixed.sentAt" in r["fix"], r["fix"]
    r = view(FIN, {"wall_ext": {"status": "self_fixed", "fixed": {**UP, "sentAt": "2026-12-14T13:16:48Z"}}, "slab": {"status": "working"}})
    assert (r["stage"], r["verdict"]) == ("slab", "busy"), r
    r = view(FIN, {"wall_ext": {"status": "self_fixed"}, "slab": {"status": "ready"}}); assert r["approve_open"] and r["stage"] == "slab"   # closed with no file (a job of an earlier version)
    r = view({"step": "trace", "outline": {"vertices": V, "status": "self_fixed", "fixed": UP}})
    assert (r["stage"], r["verdict"], r["shows"]) == ("outline", "waiting_client", T.HELD_FIX) and "floors/p1.outline.fixed.sentAt" in r["fix"], r
    r = view({"step": "trace", "outline": {"vertices": V, "status": "self_fixed", "fixed": {**UP, "sentAt": "x"}}})
    assert r["verdict"] == "busy" and r["shows"] == "קורא את הקונטור מהקובץ שערכת…", r
    r = view0(job, {"p1": FIN, "p3": {"step": "trace"}}, {"p1": {**ALL, "sections": {"status": "self_fixed", "fixed": UP}}})
    assert (r["floor"], r["stage"], r["verdict"]) == ("p1", "sections", "waiting_client"), r                    # the file that closed a floor waits while the next floor already shows
    r = view0(job, {"p1": FIN}, {"p1": ALL}); assert (r["floor"], r["stage"], r["verdict"]) == ("p3", "outline", "busy")
    r = view0(job, {"p1": FIN, "p3": FIN}, {"p1": ALL, "p3": {"wall_ext": {"status": "ready"}}}); assert r["floor"] == "p3" and r["approve_open"]
    r = view0(job, {"p1": FIN, "p3": FIN}, {"p1": ALL, "p3": ALL})
    assert r["stage"] == "all_approved" and r["approve_open"] and r["verdict"] == "waiting_approval"            # "מאשר" moves on to the layers
    r = view0({**job, "step": "layers", "layersStatus": "applied"}); assert r["verdict"] == "done" and r["shows"] == "העבודה הסתיימה — הקבצים מוכנים"
    r = view0({"step": "layers", "layersStatus": "applied", "sheet": sheet([plan(1)], status="confirmed", selected=["p1"])}); assert r["shows"] == "העבודה הסתיימה — הקובץ מוכן"
    r = view0({**job, "step": "draw", "sheet": None}); assert r["verdict"] == "inconsistent"                   # the drawing step with no marked plan
    # the same categories, labels, order and texts as the page and the previews
    html = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui", "plan2cad.html"), encoding="utf-8").read()
    assert re.findall(r'\{key:"(\w+)",label:"([^"]+)",stage:"s\d"', html) == T.ROLES
    assert [k for k, _ in previews.CATS] == [k for k, _ in T.ROLES]
    for t in [*T.U_TXT.values(), *T.O_TXT.values(), T.CHAT_FIX, T.HELD_FIX, "מחכה לך בשיחה", "בקובץ נמצאה תוכנית אחת", "העבודה הסתיימה — הקבצים מוכנים"]:
        assert t in html, t
    # the read-back directory as the session saves it (a document per file, a folder per floor), and the exit codes
    d = tempfile.mkdtemp(); fd = os.path.join(d, "plan2cad", "job", "floors"); sd = os.path.join(fd, "p1", "stages"); os.makedirs(sd)
    put = lambda path, doc: json.dump(doc, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    put(os.path.join(d, "plan2cad", "job.json"), {**job, "id": "J", "autopilot": False}); put(os.path.join(fd, "p1.json"), FIN)
    put(os.path.join(sd, "wall_ext.json"), {"status": "approved"}); put(os.path.join(sd, "slab.json"), {"status": "working"})
    script = os.path.join(os.path.dirname(os.path.abspath(T.__file__)), "tool_state.py")
    run = lambda *a, src=d: subprocess.run([sys.executable, script, src, *a], capture_output=True, text=True, encoding="utf-8")
    r = run(); assert r.returncode == 1 and "floor=p1 stage=slab" in r.stdout and "approve=closed" in r.stdout, r.stdout
    put(os.path.join(sd, "slab.json"), {"status": "ready"})
    r = run("--expect=approve"); assert r.returncode == 0 and "approve=open" in r.stdout and "verdict=waiting_approval" in r.stdout, r.stdout
    put(os.path.join(sd, "slab.json"), {"status": "clarify", "chat": {"status": "asked", "text": "?"}})
    r = run(); assert r.returncode == 0 and 'shows="מחכה לך בשיחה"' in r.stdout, r.stdout                      # waits for the client, not for approval
    assert run("--expect=approve").returncode == 2
    for k, _ in T.ROLES:
        put(os.path.join(sd, k + ".json"), {"status": "approved"})
    r = run(); assert r.returncode == 1 and "floor=p3 stage=outline" in r.stdout, r.stdout                      # the next floor has not started
    one = os.path.join(d, "state.json"); put(one, {"job": {**job, "autopilot": False}, "floors": {"p1": FIN}, "stages": {"p1": {"wall_ext": {"status": "ready"}}}})
    r = run("--json", src=one); assert json.loads(r.stdout)["approve_open"] and r.returncode == 0, r.stdout     # the one-file form
    r = run(src=tempfile.mkdtemp()); assert r.returncode == 1 and "אין plan2cad/job" in r.stdout, r.stdout      # an empty read-back is not a state


def test_sheet_pages_reading_and_crop():
    """engine/sheet.py: the uploaded file as pages (an image or a PDF), the checked reading as the update of job.sheet
    (status and rev come from the script), and the crop of a plan as the source image of its floor"""
    import json, tempfile, sheet as SH, read_plan
    from PIL import Image
    R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples")
    a = Image.open(os.path.join(R, "run2", "source.png")).convert("RGB"); b = Image.open(os.path.join(R, "run3", "source_rot.jpg")).convert("RGB")
    W, H = 6000, 4200
    page = Image.new("RGB", (W, H), "white")
    a2 = a.resize((2200, round(a.height * 2200 / a.width))); b2 = b.resize((2200, round(b.height * 2200 / b.width)))
    page.paste(a2, (400, 300)); page.paste(b2, (3200, 300))
    d = tempfile.mkdtemp(); png = os.path.join(d, "sheet.png"); pdf = os.path.join(d, "sheet.pdf")
    page.save(png); small = page.resize((3000, 2100)); small.save(pdf, "PDF", resolution=100.0, save_all=True, append_images=[small])
    # an image: one page; the view (what the tool shows, and what every px refers to) is capped at 2400 px
    J = os.path.join(d, "job"); P = SH.prep(png, J)["pages"]
    assert len(P) == 1 and (P[0]["w"], P[0]["h"]) == (2400, 1680) and P[0]["full_w"] == W, P
    assert all(os.path.exists(os.path.join(J, "sheet", f)) for f in ("page_1.jpg", "view_1.jpg", "overview_1.jpg", "pages.json"))
    # a PDF: every page is rendered, at more than the view's resolution
    P2 = SH.prep(pdf, os.path.join(d, "job2"))["pages"]
    assert len(P2) == 2 and P2[0]["w"] == 2400 and P2[0]["full_w"] >= 5900, P2
    s = P[0]["scale"]; fa = [round(v * s) for v in (400, 300, 400 + a2.width, 300 + a2.height)]; fb = [round(v * s) for v in (3200, 300, 3200 + b2.width, 300 + b2.height)]
    sec = [200, 1300, 900, 1600]
    put = lambda items: json.dump({"items": items}, open(os.path.join(J, "sheet", "sheet.json"), "w", encoding="utf-8"), ensure_ascii=False)
    put([{"kind": "plan", "name": "קומת קרקע", "page": 1, "px": fa, "dims": "ok"}, {"kind": "plan", "name": "", "page": 1, "px": fb, "dims": "ok"},
         {"kind": "section", "name": "חתך A-A", "page": 1, "px": sec}, {"kind": "other", "name": "כותרת", "page": 1, "px": [2000, 1500, 2390, 1670]}])
    out = os.path.join(J, "out", "c1.json")
    u = SH.write(J, out=out, result="r")["sheet"]
    assert u["status"] == "ready" and u["rev"] == 1 and u["selected"] is None and u["confirmedAt"] is None
    assert [(i["id"], i["kind"], i["name"], i.get("n")) for i in u["items"]] == [("p1", "plan", "קומת קרקע", 1), ("p2", "plan", "תוכנית 2", 2), ("s1", "section", "חתך A-A", None)]
    assert u["pages"] == [{"n": 1, "w": 2400, "h": 1680}] and "items[1]" in u["note"]
    res = json.load(open(out, encoding="utf-8"))
    assert res["result"] == "r" and json.load(open(res["job_file"], encoding="utf-8")) == {"sheet": u}   # the file the session sends as it is
    assert res["sheet_views"] == [os.path.join(J, "sheet", "view_1.jpg")] and os.path.exists(res["check"][0])
    # the crop of a plan: full resolution with a margin — the floor's own folder, ready for read_plan.py prep
    src = SH.crop(J, "p2"); im = Image.open(src)
    assert src == os.path.join(J, "p2", "src.jpg") and abs(im.width - b2.width * (1 + 2 * SH.MARGIN)) < 12, im.size
    fl = json.load(open(os.path.join(J, "p2", "floor.json"), encoding="utf-8")); assert fl["n"] == 2 and fl["name"] == "תוכנית 2"
    assert (fl["work_kind"], fl["final_kind"]) == ("work_2", "final_2")                                  # several plans: the floor's number is in its file names
    read_plan.prep(src, os.path.join(J, "p2")); assert os.path.exists(os.path.join(J, "p2", "overview.jpg"))
    assert Image.open(SH.zoom(J, 1, fa[0], fa[1], fa[0] + 200, fa[1] + 100, k=3)).size == (600, 300)
    try: SH.crop(J, "s1"); assert False, "a section is not cropped"
    except SystemExit: pass
    # a second detection (the client wrote in the chat): rev advances and an earlier selection is replaced
    prev = os.path.join(d, "job.json"); json.dump({"step": "upload", "sheet": {**u, "status": "confirmed", "selected": ["p1"]}}, open(prev, "w", encoding="utf-8"))
    u2 = SH.write(J, prev=prev)["sheet"]; assert u2["rev"] == 2 and u2["status"] == "ready" and u2["selected"] is None
    # readings that must be fixed: nothing is written
    def bad(items):
        put(items)
        try: SH.write(J); return False
        except SystemExit as e: return "ERROR" in str(e)
    assert bad([{"kind": "plan", "name": "a", "px": fa, "dims": "ok"}, {"kind": "plan", "name": "b", "px": [fa[0] + 20, fa[1] + 10, fa[2] + 20, fa[3] + 10], "dims": "ok"}])  # one plan framed twice
    assert bad([{"kind": "plan", "name": "a", "px": [2300, 100, 3300, 900], "dims": "ok"}])   # leaves the page
    assert bad([{"kind": "plan", "name": "a", "px": [100, 100, 120, 130], "dims": "ok"}])     # too small to be a drawing
    assert bad([{"kind": "floor", "name": "a", "px": fa}])                      # a kind the tool does not know
    assert bad([{"kind": "plan", "name": "a", "page": 3, "px": fa, "dims": "ok"}])            # a page the file does not have
    assert bad([{"kind": "plan", "name": "a", "px": fa}])                       # nobody looked whether the dimensions can be read
    assert json.load(open(os.path.join(J, "sheet", "sheet_update.json"), encoding="utf-8"))["sheet"]["rev"] == 2
    # a file with no plan is not an error — the tool tells the client
    put([{"kind": "section", "name": "חתך", "px": sec}])
    u3 = SH.write(J)["sheet"]; assert [i["kind"] for i in u3["items"]] == ["section"] and "no floor plan" in u3["note"]
    # a permit sheet is a long strip: it is read on enlarged, overlapping tiles whose grid is in view pixels,
    # and the full-resolution page is limited by its area, not by its long side
    strip = Image.new("RGB", (6000, 1000), "white"); strip.paste(a2.resize((800, 780)), (2600, 100)); sp = os.path.join(d, "strip.png"); strip.save(sp)
    J3 = os.path.join(d, "job3"); PS = SH.prep(sp, J3)["pages"][0]; T = PS["tiles"]
    assert (PS["w"], PS["h"], PS["full_w"]) == (2400, 400, 6000) and len(T) >= 3 and T[0]["px"] == [0, 0, 720, 400] and T[-1]["px"][2] == 2400, T
    assert all(T[i]["px"][2] - T[i + 1]["px"][0] >= 100 for i in range(len(T) - 1))                    # neighbours overlap: a drawing cut by one is whole in the next
    assert all(os.path.exists(t["file"]) for t in T) and Image.open(T[0]["file"]).size == (1440, 800)   # enlarged from the full-resolution page
    assert P[0]["tiles"] == [] and P2[0]["tiles"] == []                                                 # an ordinary sheet is read on its overview
    # a real permit strip is taller in the view (2400 x 560): its tiles are enlarged as well — a factor of 1.98 was once cut to 1,
    # and a 15360 x 3583 scan was read six times smaller than the file
    strip2 = Image.new("RGB", (4800, 1120), "white"); sp2 = os.path.join(d, "strip2.png"); strip2.save(sp2)
    PS2 = SH.prep(sp2, os.path.join(d, "job4"))["pages"][0]; T2 = PS2["tiles"]
    assert (PS2["w"], PS2["h"]) == (2400, 560) and len(T2) == 3, PS2
    assert all(Image.open(t["file"]).width >= 1.9 * (t["px"][2] - t["px"][0]) for t in T2), [(t["px"], Image.open(t["file"]).size) for t in T2]
    assert abs(SH._full_scale(11339, 850, 200 / 72) - 2.278) < 0.01 and SH._full_scale(2384, 1684, 200 / 72) == 200 / 72   # a strip PDF keeps ~164 dpi; A1 the full 200
    assert SH._full_scale(14000, 2400) == 1.0 and SH._full_scale(47244, 3543) < 0.56                    # a scanned strip stays whole up to 50 megapixels
    # a plan too small in the file for its written dimensions to be read is flagged for the client
    # The engine takes the scale and the outline from the written dimensions alone. The script points at a plan that is small
    # in the file ("lowres"); whoever read the sheet zoomed in and decided whether its dimensions can be read. A plan that
    # cannot be read is kept, marked "unreadable" — the tool shows it and does not let it be marked — and is never cropped.
    put3 = lambda items: json.dump({"items": items}, open(os.path.join(J3, "sheet", "sheet.json"), "w", encoding="utf-8"), ensure_ascii=False)
    put3([{"kind": "plan", "name": "א", "page": 1, "px": [1040, 40, 1360, 352], "dims": "ok"}, {"kind": "plan", "name": "ב", "page": 1, "px": [1500, 40, 1700, 240], "dims": "unreadable"},
          {"kind": "plan", "name": "ג", "page": 1, "px": [1800, 40, 2000, 240], "dims": "ok"}])
    u4 = SH.write(J3)["sheet"]
    assert [(i["id"], i.get("lowres", False), i.get("unreadable", False)) for i in u4["items"]] == [("p1", False, False), ("p2", True, True), ("p3", True, False)], u4["items"]
    assert "items[1]" in u4["note"] and "higher resolution" in u4["note"], u4["note"]
    try: SH.crop(J3, "p2"); assert False, "an unreadable plan is not cropped"
    except SystemExit: pass
    put3([{"kind": "plan", "name": "ב", "page": 1, "px": [1500, 40, 1700, 240], "dims": "unreadable"}])
    assert "no plan in the file can be read" in SH.write(J3)["sheet"]["note"]
    inf = {}; z = SH.zoom(J3, 1, 1500, 40, 1700, 240, info=inf); assert inf["k"] == 6 and not inf["real"] and Image.open(z).size == (1200, 1200), inf   # 200 view px = 500 file px, shown at 1200
    # a file with one plan keeps the plain file names of the drive (work_v1.dxf), as before there were floors
    put([{"kind": "plan", "name": "", "px": fa, "dims": "ok"}]); SH.write(J); SH.crop(J, "p1")
    fl = json.load(open(os.path.join(J, "p1", "floor.json"), encoding="utf-8")); assert (fl["n"], fl["work_kind"], fl["final_kind"]) == (1, "work", "final"), fl


def test_preview_keeps_the_ring_open_beside_other_wall_pieces():
    """render.py: the exterior wall is still a whole ring (no opening cut yet) and free-standing walls of the same layer were
    added (yard walls) — the inner face of the ring is a hole, and the building's interior stays see-through in the preview"""
    import tempfile, ezdxf, render
    from PIL import Image
    d = tempfile.mkdtemp(); doc = ezdxf.new(); msp = doc.modelspace(); sq = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for pts, layer in ((sq(0, 0, 1000, 800), "A-WALL-EXTR"), (sq(20, 20, 980, 780), "A-WALL-EXTR"), (sq(1100, 0, 1120, 300), "A-WALL-EXTR"), (sq(0, 0, 1000, 800), "A-FLOR-OTLN")):
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})
    f = os.path.join(d, "w.dxf"); doc.saveas(f); out = os.path.join(d, "p.png"); render.render(f, out, "A-WALL-EXTR")
    im = Image.open(out).convert("RGBA"); mn, mx, sc, H = render.frame(ezdxf.readfile(f)); px = lambda x, y: im.getpixel((round(80 + (x - mn[0]) * sc), round(80 + (mx[1] - y) * sc)))
    assert px(500, 400)[3] == 0, px(500, 400)          # inside the building: nothing drawn
    assert px(10, 400)[3] == 255 and px(1110, 150)[3] == 255   # the wall itself, and the yard wall, are filled


def test_stage_status_for_chat_written_by_script():
    """a stage that waits for the client in the chat, is fixed after it, or carries what was agreed: the status and the
    chat state are written by stage_run.py / outline_stage.py — complete, because the store merges nested objects"""
    import json, shutil, tempfile, stage_run, outline_stage as OS
    R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    d = tempfile.mkdtemp()
    shutil.copy(os.path.join(R, "rooms.json"), d)
    json.dump(json.load(open(os.path.join(R, "openings_truth.json"), encoding="utf-8"))["openings"], open(os.path.join(d, "openings_cm.json"), "w", encoding="utf-8"))
    st = stage_run.main([d, "window", "c1", "--job-id=t"])["stages"]["window"]
    assert st["status"] == "ready" and st["chat"] is None                       # every run writes chat: null replaces an earlier one
    # a stage note is shown to the client: never more than 100 characters, and what was left out is counted
    assert stage_run.short_note([]) == "" and stage_run.short_note(["קצר"]) == "קצר"
    n = stage_run.short_note(["א" * 60, "ב" * 60, "ג" * 10]); assert len(n) <= 100 and n.endswith("ועוד 2"), n
    assert len(stage_run.short_note(["א" * 150, "ב"])) <= 100 and len(stage_run.short_note(["א" * 150])) <= 100
    # approve -> the skeleton at once: the outline update the same command wrote stays named in the result file
    out = os.path.join(d, "out", "c1.json"); r = json.load(open(out, encoding="utf-8")); r["job_file"] = "x.job.json"; json.dump(r, open(out, "w", encoding="utf-8"))
    stage_run.main([d, "window", "c1", "--job-id=t"]); assert json.load(open(out, encoding="utf-8"))["job_file"] == "x.job.json"
    r = stage_run.main([d, "window", "c2", "--job-id=t", "--clarify=שני חלונות לא ברורים בסריקה"]); st = r["stages"]["window"]
    assert st["status"] == "clarify" and st["chat"]["status"] == "asked" and st["chat"]["text"].startswith("שני") and st["chat"]["summary"] is None and r["work_dxf"]
    r = stage_run.main([d, "window", "c3", "--chat-begin", "--chat-summary=החלון בחדר השינה ברוחב 120"]); st = r["stages"]["window"]
    assert st["status"] == "comments" and st["chat"]["status"] == "fixing" and st["eta"]["startedAt"] and "estSec" not in st["eta"] and r["work_dxf"] is None
    assert json.load(open(os.path.join(d, "out", "c3.json"), encoding="utf-8"))["stages"]["window"]["chat"]["summary"].endswith("120")
    try: stage_run.main([d, "window", "c4", "--chat-begin"]); assert False, "the fix needs what was agreed"
    except SystemExit: pass
    r = stage_run.main([d, "window", "c5", "--job-id=t", "--chat-summary=החלון בחדר השינה ברוחב 120"]); st = r["stages"]["window"]
    assert st["status"] == "ready" and st["chat"]["status"] == "summarized" and st["chat"]["text"] is None and set(st["chat"]) == {"status", "text", "summary", "at"}
    assert "chat" not in r["stages"]["door_ext"]                                # another category of the same reading keeps its own
    # stage 0: the fix agreed in the chat starts (only status, feedback and chat are sent), then the new outline carries the line
    out = os.path.join(d, "out", "o1.json"); p = OS.chat_begin("המידה 420 היא 402", out)
    assert set(p["outline"]) == {"status", "feedback", "chat"} and p["outline"]["status"] == "comments" and p["outline"]["chat"]["status"] == "fixing"
    assert p["outline"]["feedback"]["text"] == "המידה 420 היא 402" and p["outline"]["feedback"]["images"] == []
    assert json.load(open(json.load(open(out, encoding="utf-8"))["job_file"], encoding="utf-8")) == p
    ex = os.path.join(R, "rooms.json"); dr = os.path.join(d, "draw0")
    o = OS.write(ex, dr, "J")["outline"]; assert o["chat"] is None
    prev = os.path.join(d, "floor.json"); json.dump({"step": "trace", "outline": {**o, **p["outline"]}}, open(prev, "w", encoding="utf-8"))
    o2 = OS.write(ex, dr, "J", prev=prev, chat_summary="המידה 420 היא 402")["outline"]
    assert o2["status"] == "updated" and o2["rev"] == 2 and o2["chat"]["status"] == "summarized" and o2["chat"]["summary"].endswith("402")
    json.dump({"step": "trace", "outline": o2}, open(prev, "w", encoding="utf-8"))
    assert OS.write(ex, dr, "J", prev=prev)["outline"]["chat"] is None          # a later revision does not keep the chat line


def _two_rooms(tmp, segs, total=620, rooms_=None, X=None):
    """two rooms inside 20-walls, 2 cm / px, y up; H = the chain under the rooms, T = the overall dimension"""
    import json, rooms
    corr = {"pairs": [[[0, 0], [0, 100]], [[100, 0], [50, 100]], [[100, 100], [50, 50]], [[0, 100], [0, 50]]]}
    px = lambda x: x / 2; py = lambda y: 100 - y / 2
    X = X or {"o0": 0, "i0": 20, "a": 320, "b": 330, "i1": 600, "o1": 620}
    Y = {"bot_o": 0, "bot_i": 20, "top_i": 380, "top_o": 400}
    d = {"lines": {"x": {k: [px(v), 50] for k, v in X.items()}, "y": {k: [py(v), 50] for k, v in Y.items()}},
         "chains": [{"id": "H", "axis": "x", "at_px": 0, "segs": segs}, {"id": "T", "axis": "x", "at_px": 0, "segs": [{"from": "o0", "to": "o1", "v": total}]},
                    {"id": "V", "axis": "y", "at_px": 0, "segs": [{"from": "bot_o", "to": "top_o", "v": 400}]}],
         "rooms": rooms_ or [{"id": "A", "name": "a", "x": ["i0", "a"], "y": ["bot_i", "top_i"]}, {"id": "B", "name": "b", "x": ["b", "i1"], "y": ["bot_i", "top_i"]}],
         "outline": [["o0", "bot_o"], ["o1", "bot_o"], ["o1", "top_o"], ["o0", "top_o"]], "anchors": [["x", "o0", 0], ["y", "bot_o", 0]]}
    cp, kp = os.path.join(tmp, "chains.json"), os.path.join(tmp, "corr.json")
    json.dump(d, open(cp, "w", encoding="utf-8"), ensure_ascii=False); json.dump(corr, open(kp, "w", encoding="utf-8"))
    return cp, kp


def test_deskew_straightens_a_skewed_scan():
    """a permit sheet scanned 0.9° off: the floor's crop is turned straight (background and drawing agree); a straight scan
    and a 90° plan are left as they are"""
    from PIL import Image, ImageDraw
    import sheet
    im = Image.new("RGB", (2400, 1600), "white"); d = ImageDraw.Draw(im)
    for r in [(200, 200, 2200, 1400), (230, 230, 2170, 1370)]:
        d.rectangle(r, outline="black", width=6)
    d.line([(1000, 230), (1000, 1370)], fill="black", width=5); d.line([(230, 800), (1000, 800)], fill="black", width=5)
    for deg in (0.9, -1.5):
        r = im.rotate(deg, expand=True, fillcolor="white", resample=Image.BICUBIC)
        out, t = sheet.deskew(r)
        assert abs(t + deg) < 0.15 and abs(sheet.skew_angle(out)) < 0.15, (deg, t)
    assert sheet.deskew(im)[1] == 0 and sheet.deskew(im.rotate(90, expand=True))[1] == 0


def test_opening_crops_show_the_model_wall_and_a_whole_door():
    """the crop of an exterior wall reaches a whole door leaf + arc past the wall (not 45 px); the check image draws the
    MODEL's exterior wall (red) under the openings, so a model wall off the photo's wall shows"""
    import json, shutil, tempfile, numpy as np, read_plan as R
    from PIL import Image
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    j = tempfile.mkdtemp(); R.prep(os.path.join(ex, "source_rot.jpg"), j, 0)
    for f in ("corr.json", "rooms.json"):
        shutil.copy(os.path.join(ex, f), j)
    H = R._H(j); p = R._tf(H, [[0, 0], [100, 0]]); door_px = math.dist(*p)   # a 100 cm door, in work.jpg px
    assert R.edge_pad_px(j) >= door_px and R.edge_pad_px(j, 10) >= 45
    R.edges(j)
    json.dump([{"edge": 4, "type": "window", "s": 360, "e": 444}], open(os.path.join(j, "openings_cm.json"), "w", encoding="utf-8"))
    R.openings_check(j)
    a = np.asarray(Image.open(os.path.join(j, "crops", "open_4.png")).convert("RGB")).astype(int)
    red = (a[..., 0] > 200) & (a[..., 1] < 60) & (a[..., 2] < 60)
    assert red.sum() > 200, red.sum()


def test_exterior_sliding_door():
    """an exterior sliding door has its own symbol (jambs + two panels in the wall, A-DOOR-EXTR, category door_ext);
    it is not turned into a window however wide it is"""
    import json, shutil, tempfile, ezdxf, read_plan as R, skeleton_stage as K
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    j = tempfile.mkdtemp()
    for f in ("corr.json", "rooms.json"):
        shutil.copy(os.path.join(ex, f), j)
    V = json.load(open(os.path.join(j, "rooms.json"), encoding="utf-8"))["vertices"]; H = R._H(j)
    a, b = V[3], V[4]
    json.dump([{"edge": 3, "a": a, "b": b, "len": abs(a[0] - b[0]), "inward": [0, 1]}], open(os.path.join(j, "edges.json"), "w", encoding="utf-8"))
    px = lambda s: R._tf(H, [[a[0] - s, a[1]]])[0]
    json.dump([{"edge": 3, "type": "slide", "a_px": px(200), "b_px": px(440), "width_cm": 240}], open(os.path.join(j, "openings.json"), "w", encoding="utf-8"))
    res = R.openings_cm(j)
    assert res[0]["type"] == "slide" and res[0]["width"] == 240
    out = json.load(open(os.path.join(j, "rooms.json"), encoding="utf-8")); d = tempfile.mkdtemp()
    m = K.run(out, d, "t", openings=res)
    assert m["counts"]["doors_ext"] == 1 and m["counts"]["windows"] == 0 and len(m["categories"]["door_ext"]) == 4
    msp = ezdxf.readfile(os.path.join(d, "work.dxf")).modelspace()
    assert len(msp.query('LINE[layer=="A-DOOR-EXTR"]')) == 4 and not msp.query('ARC[layer=="A-DOOR-EXTR"]') and not msp.query('*[layer=="A-GLAZ"]')


def test_touched_approved_category_is_told():
    """a run that changes the geometry of a category already approved lists it ("touched") and writes its note — never its
    status; the walls a reading cuts into are its own drawing"""
    import json, shutil, tempfile, stage_run
    R_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    d = tempfile.mkdtemp(); shutil.copy(os.path.join(R_, "rooms.json"), d)
    ops = json.load(open(os.path.join(R_, "openings_truth.json"), encoding="utf-8"))["openings"]
    json.dump(ops, open(os.path.join(d, "openings_cm.json"), "w", encoding="utf-8"))
    r = stage_run.main([d, "window", "c1", "--job-id=t"])
    assert r["touched"] == {}                                              # first drawing of the openings: the wall cuts are its own
    r = stage_run.main([d, "door_ext", "c2", "--job-id=t"]); assert r["touched"] == {}   # nothing changed
    w = next(i for i, o in enumerate(ops) if o["type"] == "window"); ops[w] = {**ops[w], "s": ops[w]["s"] + 15, "e": ops[w]["e"] + 15}
    json.dump(ops, open(os.path.join(d, "openings_cm.json"), "w", encoding="utf-8"))
    r = stage_run.main([d, "door_ext", "c3", "--job-id=t"])            # the door fix moved a window (approved before it)
    assert list(r["touched"]) == ["window"] and "status" not in r["stages"]["window"], r["stages"]["window"]
    assert r["stages"]["window"]["note"] == r["touched"]["window"] and "דלתות חוץ" in r["touched"]["window"]
    r = stage_run.main([d, "door_ext", "c4", "--job-id=t", "--approved=wall_ext"]); assert r["touched"] == {}


def test_derived_value_is_never_a_dimension():
    """a value that is not written (a wall thickness from the image, a split of a written value) is never drawn as a
    DIMENSION and never wins over a written one: 288 is written, the split 146 | 7 | 137 (290) is derived"""
    import json, tempfile, ezdxf, rooms, skeleton_stage as K, read_plan as R
    tmp = tempfile.mkdtemp()
    X = {"o0": 0, "i0": 20, "a": 166, "b": 173, "i1": 308, "o1": 328}
    segs = [{"from": "o0", "to": "i0", "v": 20}, {"from": "i0", "to": "i1", "v": 288},
            {"from": "i0", "to": "a", "v": 146, "derived": True, "note": "פיצול של 288"},
            {"from": "a", "to": "b", "v": 7, "derived": True, "note": "עובי מהתמונה"},
            {"from": "b", "to": "i1", "v": 137, "derived": True, "note": "פיצול של 288"}, {"from": "i1", "to": "o1", "v": 20}]
    cp, kp = _two_rooms(tmp, segs, 328, X=X)
    out = rooms.run(cp, kp)
    assert abs(out["lines"]["i1"] - out["lines"]["i0"] - 288) < 1, out["lines"]       # the written value holds
    assert not out["questions"], out["questions"]                                       # a derived value is never asked about
    assert sum(1 for c in out["chains"] for s in c["segs"] if s.get("derived")) == 3
    d = tempfile.mkdtemp(); m = K.run(out, d, "t")
    dims = ezdxf.readfile(os.path.join(d, "work.dxf")).modelspace().query('DIMENSION[layer=="A-ANNO-DIMS"]')
    assert len(dims) == 5                                                               # 20, 288, 20, T 328, V 400
    assert round(min(abs(e.get_measurement()) for e in dims)) == 20 and not any(round(abs(e.get_measurement())) in (7, 146, 137) for e in dims)
    E, _ = R.check({**json.load(open(cp, encoding="utf-8")), "chains": [{"id": "Q", "axis": "x", "at_px": 0, "segs": [{"from": "o0", "to": "i0", "v": 20, "derived": True}]}]})
    assert any("derived value needs a note" in e for e in E)


def test_only_written_text_goes_into_the_dxf():
    """a room name taken from a symbol (רחצה by the bath) is not written on the plan: shown in the tool, never in the DXF"""
    import tempfile, ezdxf, rooms, skeleton_stage as K
    tmp = tempfile.mkdtemp()
    segs = [{"from": "o0", "to": "i0", "v": 20}, {"from": "i0", "to": "a", "v": 300}, {"from": "a", "to": "b", "v": 10},
            {"from": "b", "to": "i1", "v": 270}, {"from": "i1", "to": "o1", "v": 20}]
    rm = [{"id": "A", "name": "סלון", "x": ["i0", "a"], "y": ["bot_i", "top_i"]},
          {"id": "B", "name": "רחצה", "written": False, "x": ["b", "i1"], "y": ["bot_i", "top_i"]}]
    out = rooms.run(*_two_rooms(tmp, segs, rooms_=rm))
    assert next(r for r in out["rooms"] if r["id"] == "B")["written"] is False
    d = tempfile.mkdtemp(); K.run(out, d, "t", hebmode="unicode")
    T = [e.dxf.text for e in ezdxf.readfile(os.path.join(d, "work.dxf")).modelspace().query('TEXT[layer=="A-ANNO-TEXT"]')]
    assert len(T) == 1 and "רחצה" not in "".join(T), T


def test_total_against_chain_question_says_which():
    """a written overall dimension that differs from the sum of the chain under it (1264 against 1242): the question names
    both chains and values and has two options — the written value / the chain's sum; each answer closes it"""
    import tempfile, rooms
    tmp = tempfile.mkdtemp()
    X = {"o0": 0, "i0": 20, "a": 620, "b": 630, "i1": 1222, "o1": 1242}
    segs = [{"from": "o0", "to": "i0", "v": 20}, {"from": "i0", "to": "a", "v": 600}, {"from": "a", "to": "b", "v": 10},
            {"from": "b", "to": "i1", "v": 592}, {"from": "i1", "to": "o1", "v": 20}]
    cp, kp = _two_rooms(tmp, segs, 1264, X=X)
    q = rooms.run(cp, kp)["questions"]
    assert len(q) == 1 and q[0]["kind"] == "total" and q[0]["key"] == "T:0", q
    assert "1264" in q[0]["text"] and "1242" in q[0]["text"] and "H" in q[0]["text"] and "T" in q[0]["text"]
    assert [o["v"] for o in q[0]["options"]] == ["T:0=1264", "T:0=1242"] and q[0]["default"] == "T:0=1264"
    for v, L in ((1264, 1264), (1242, 1242)):
        o = rooms.run(cp, kp, {"vals": {"T:0": v}})
        assert not [x for x in o["questions"] if x["kind"] == "total"] and abs(o["vertices"][1][0] - L) < 1, (v, o["vertices"])


def test_autopilot_assumes_instead_of_asking():
    """--assume: a stage-0 question gets its default answer, is solved with, and stays as an assumption (the outline is
    ready, not waiting for an answer); a category's --clarify is drawn as the most likely reading and said as "הנחה: …" """
    import json, shutil, tempfile, outline_stage as OS, read_plan as R, stage_run, tool_state as T
    from PIL import Image
    j = tempfile.mkdtemp()
    X = {"o0": 0, "i0": 20, "a": 620, "b": 630, "i1": 1222, "o1": 1242}
    segs = [{"from": "o0", "to": "i0", "v": 20}, {"from": "i0", "to": "a", "v": 600}, {"from": "a", "to": "b", "v": 10},
            {"from": "b", "to": "i1", "v": 592}, {"from": "i1", "to": "o1", "v": 20}]
    _two_rooms(j, segs, 1264, X=X); Image.new("RGB", (700, 300), "white").save(os.path.join(j, "work.jpg"))
    R.solve(j)
    assert json.load(open(os.path.join(j, "rooms.json"), encoding="utf-8"))["questions"]
    o = OS.write(os.path.join(j, "rooms.json"), os.path.join(j, "draw"), "J")["outline"]
    assert T.outline_blockers(o).startswith("ענה על ההבהרה")                # without --assume: waits for the client
    p = OS.write(os.path.join(j, "rooms.json"), os.path.join(j, "draw"), "J", assumed=True)
    o = p["outline"]
    q = [x for x in o["questions"] if x.get("assumed")]
    assert q and q[0]["answer"] == "T:0=1264" and o["answers"]["T:0"] == "T:0=1264" and not T.outline_blockers(o)
    assert o["status"] == "updated" and abs(o["vertices"][1][0] - 1264) < 1          # drawn by the assumption
    assert OS.write(os.path.join(j, "rooms.json"), os.path.join(j, "draw"), "J", assumed=True, approve=True)["outline"]["status"] == "final"
    # a category: the question becomes an assumption, the stage is ready
    R_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    d = tempfile.mkdtemp(); shutil.copy(os.path.join(R_, "rooms.json"), d)
    json.dump(json.load(open(os.path.join(R_, "openings_truth.json"), encoding="utf-8"))["openings"], open(os.path.join(d, "openings_cm.json"), "w", encoding="utf-8"))
    r = stage_run.main([d, "window", "c1", "--job-id=t", "--clarify=החלון בחדר השינה שורטט ברוחב 120", "--assume"])
    st = r["stages"]["window"]
    assert st["status"] == "ready" and st["note"].startswith("הנחה: החלון") and st["chat"] is None and r["assumptions"]


def test_stage0_question_answered_like_a_clarification():
    """a stage-0 question is a clarification (1.2.2 acceptance, Yaakov): the client answers in the chat or in the note box, and
    --answer=<key>=<v> writes it — solved with at once, kept with "answer" (not "assumed"), "מאשר" opens; a key with no open
    question stops the script"""
    import json, tempfile, outline_stage as OS, read_plan as R, tool_state as T
    from PIL import Image
    j = tempfile.mkdtemp()
    X = {"o0": 0, "i0": 20, "a": 620, "b": 630, "i1": 1222, "o1": 1242}
    segs = [{"from": "o0", "to": "i0", "v": 20}, {"from": "i0", "to": "a", "v": 600}, {"from": "a", "to": "b", "v": 10},
            {"from": "b", "to": "i1", "v": 592}, {"from": "i1", "to": "o1", "v": 20}]
    _two_rooms(j, segs, 1264, X=X); Image.new("RGB", (700, 300), "white").save(os.path.join(j, "work.jpg"))
    R.solve(j)
    rooms, out = os.path.join(j, "rooms.json"), os.path.join(j, "out", "c1.json")
    assert OS.main(["write", rooms, os.path.join(j, "draw"), "J", "--answer=T:0=T:0=1242", "--chat-summary=לפי סכום השרשרת 1242",
                    f"--out={out}"]) == 0
    o = json.load(open(json.load(open(out, encoding="utf-8"))["job_file"], encoding="utf-8"))["outline"]
    q = next(x for x in o["questions"] if x["key"] == "T:0")
    assert q["answer"] == "T:0=1242" and "assumed" not in q and o["answers"]["T:0"] == "T:0=1242" and not T.outline_blockers(o)
    assert abs(o["vertices"][1][0] - 1242) < 1 and o["chat"]["summary"] == "לפי סכום השרשרת 1242"
    try:
        OS.main(["write", rooms, os.path.join(j, "draw"), "J", "--answer=X:9=1"]); assert False
    except SystemExit as e:
        assert "no open question" in str(e)


def test_stage0_note_is_for_the_client():
    """outline.note (shown on stage 0) is Hebrew and only what the client checks: the reader's own warnings stay out"""
    import outline_stage as OS
    n = OS.client_note(["lines with no written dimension (placed from the image only): oL, iR", "chain H:1: 'to' line is not after 'from'"])
    assert n.startswith("2 קווי קיר") and not any("a" <= c.lower() <= "z" for c in n), n
    assert OS.client_note([]) == ""


def test_publish_prep_names_the_dwg_reader():
    """the page is published WITH the DWG reader: one JSON line with the publish's root and files (the wasm typed)"""
    import json, os, subprocess, tempfile
    d = tempfile.mkdtemp()
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine", "publish_prep.py"), d],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and len(r.stdout.strip().splitlines()) == 1, r.stderr
    o = json.loads(r.stdout); assert set(o) == {"root", "files", "publish_files"} and o["root"] == os.path.join(d, "p2c-ui")
    pf = o["publish_files"]                                               # the same files for publish_files (1.2.2 acceptance)
    assert pf[0]["as"] == "index.html" and {x["as"] for x in pf[1:]} == set(o["files"]) and all(os.path.isfile(x["path"]) for x in pf)
    f = o["files"]; W = "vendor/libredwg-web/wasm/libredwg-web.wasm"
    assert f[W] == {"from": W, "contentType": "application/wasm"}
    assert f["vendor/libredwg-web/LICENSE"] == {"from": "vendor/libredwg-web/LICENSE", "contentType": "text/plain"}
    assert f["vendor/libredwg-web/dist/libredwg-web.js"] == "vendor/libredwg-web/dist/libredwg-web.js"
    for k, v in f.items():                                                # every source is there, under root
        assert os.path.isfile(os.path.join(o["root"], v["from"] if isinstance(v, dict) else v)), k
    assert os.path.getsize(os.path.join(o["root"], W)) == os.path.getsize(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui", W))
    r2 = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine", "publish_prep.py"), d],
                        capture_output=True, text=True, encoding="utf-8")
    assert json.loads(r2.stdout) == o                                     # run again: the same


def test_client_started_chat_on_stage0():
    """the client opened the chat about stage 0 on their own (no question pending, chat null): chat-begin and write with
    --chat-summary put outline.chat in the job file — also when the agreed reply changes nothing in the drawing"""
    import json, os, subprocess, tempfile, outline_stage as OS
    R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    E = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine", "outline_stage.py")
    d = tempfile.mkdtemp(); ex = os.path.join(R, "rooms.json"); dr = os.path.join(d, "draw")
    o = OS.write(ex, dr, "J")["outline"]; assert o["chat"] is None
    prev = os.path.join(d, "floor.json"); json.dump({"step": "trace", "outline": o}, open(prev, "w", encoding="utf-8"), ensure_ascii=False)
    run = lambda *a: subprocess.run([sys.executable, E, *a], capture_output=True, text=True, encoding="utf-8")
    out = os.path.join(d, "out", "c1.json")
    r = run("chat-begin", "--chat-summary=הקיר הצפוני ישר", f"--out={out}"); assert r.returncode == 0, r.stderr
    jf = json.load(open(json.load(open(out, encoding="utf-8"))["job_file"], encoding="utf-8"))
    assert jf["outline"]["status"] == "comments" and jf["outline"]["chat"]["status"] == "fixing" and jf["outline"]["chat"]["summary"] == "הקיר הצפוני ישר"
    import ezdxf                                # the drawing, not the bytes: the header's save time changes the file's length
    ents = lambda: sorted((e.dxftype(), e.dxf.layer) for e in ezdxf.readfile(os.path.join(dr, "work.dxf")).modelspace())
    before = ents()
    out2 = os.path.join(d, "out", "c2.json")                              # the reply changes nothing: write runs all the same
    r = run("write", ex, dr, "J", f"--prev={prev}", "--chat-summary=הקיר הצפוני ישר", f"--out={out2}", "--result=אין שינוי בשרטוט")
    assert r.returncode == 0, r.stderr
    jf = json.load(open(json.load(open(out2, encoding="utf-8"))["job_file"], encoding="utf-8"))["outline"]
    assert jf["chat"]["status"] == "summarized" and jf["chat"]["summary"] == "הקיר הצפוני ישר" and jf["status"] == "updated" and jf["rev"] == 2
    assert jf["vertices"] == o["vertices"] and ents() == before


def test_summary_of_the_client_change():
    """the uploaded fix in one Hebrew line: a moved element with its shift, added lines by layer, or no change"""
    import os, tempfile, ezdxf, upload_read as U
    d = tempfile.mkdtemp(); a, b = os.path.join(d, "a.dxf"), os.path.join(d, "b.dxf")
    doc = ezdxf.new("R2010"); m = doc.modelspace()
    p = m.add_lwpolyline([(0, 0), (300, 0), (300, 10), (0, 10)], close=True, dxfattribs={"layer": "A-WALL-INTR"})
    m.add_line((0, 0), (0, 500), dxfattribs={"layer": "A-WALL-EXTR"})
    m.add_text("סלון", dxfattribs={"layer": "A-ANNO-TEXT", "insert": (100, 100)})
    doc.saveas(a)
    assert U.summary(a, a) == U.NO_CHANGE
    doc = ezdxf.readfile(a); m = doc.modelspace(); m.query("LWPOLYLINE").first.translate(0, 50, 0)
    doc.saveas(b); assert U.summary(a, b) == "הוזזה מחיצה אחת (+50 ס״מ)"
    m.add_line((0, 0), (100, 0), dxfattribs={"layer": "A-GLAZ"}); m.add_line((0, 5), (100, 5), dxfattribs={"layer": "A-GLAZ"})
    doc.saveas(b); assert U.summary(a, b) == "הוזזה מחיצה אחת (+50 ס״מ); נוספו 2 קווים בשכבת חלונות", U.summary(a, b)
    doc = ezdxf.readfile(a); m = doc.modelspace(); l = m.query("LINE").first; l.dxf.end = (0, 600); l.translate(-20, 0, 0)
    doc.saveas(b); assert U.summary(a, b) == "שונה קיר חוץ אחד"                  # stretched, not only moved
    doc = ezdxf.readfile(a); m = doc.modelspace(); m.query("TEXT").first.translate(30, 40, 0); m.delete_entity(m.query("LWPOLYLINE").first)
    doc.saveas(b); assert U.summary(a, b) == "הוזז טקסט אחד בשכבת טקסטים (50 ס״מ); נמחק קו אחד בשכבת מחיצות פנים", U.summary(a, b)
    S = "/tmp/claude-0/s/186237213941/scratchpad/layers"                    # the 1.2.1 acceptance run (16.12.2026), when at hand
    if os.path.exists(os.path.join(S, "in.dxf")) and os.path.exists(os.path.join(S, "work_2_v8.dxf")):
        assert U.summary(os.path.join(S, "work_2_v8.dxf"), os.path.join(S, "in.dxf")) == "הוזזה מחיצה אחת (+50 ס״מ)"


def test_fix_by_note_reports_the_result():
    """a fix by the client's note (--from-note) says what came of it: the line given, or "no change" when the category's
    geometry did not change — never dropped silently"""
    import json, shutil, tempfile, stage_run
    R_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    d = tempfile.mkdtemp(); shutil.copy(os.path.join(R_, "rooms.json"), d)
    ops = json.load(open(os.path.join(R_, "openings_truth.json"), encoding="utf-8"))["openings"]
    json.dump(ops, open(os.path.join(d, "openings_cm.json"), "w", encoding="utf-8"))
    assert "fixResult" not in stage_run.main([d, "window", "c1", "--job-id=t"])["stages"]["window"]
    st = stage_run.main([d, "window", "c2", "--job-id=t", "--from-note"])["stages"]["window"]
    assert st["fixResult"] == stage_run.FIX_SAME and st["fixChanged"] is False and st["status"] == "auto_done"   # the notes step: nothing waits
    st = stage_run.main([d, "window", "c3", "--job-id=t", "--from-note", "--result=נספרו שוב: 6 חלונות, ללא שינוי"])["stages"]["window"]
    assert st["fixResult"] == "נספרו שוב: 6 חלונות, ללא שינוי" and not st["fixChanged"]
    w = next(i for i, o in enumerate(ops) if o["type"] == "window"); ops[w] = {**ops[w], "s": ops[w]["s"] + 15, "e": ops[w]["e"] + 15}
    json.dump(ops, open(os.path.join(d, "openings_cm.json"), "w", encoding="utf-8"))
    st = stage_run.main([d, "window", "c4", "--job-id=t", "--from-note"])["stages"]["window"]
    assert st["fixResult"] == stage_run.FIX_DONE and st["fixChanged"] is True
    assert json.load(open(os.path.join(d, "out", "c4.json"), encoding="utf-8"))["stages"]["window"]["fixResult"] == stage_run.FIX_DONE


def test_autopilot_run_never_waits():
    """--auto (the autopilot's run): every stage the script writes is "auto_done" — also a note to check, a question (taken as an
    assumption) and the categories with no reading drawn with wall_ext; without it they are "ready" (1.2.2 acceptance: the
    run stopped 27 minutes on wall_ext "לבדיקה", and asked for "מאשר" after an answer in the note box)"""
    import json, shutil, tempfile, stage_run
    R_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    d = tempfile.mkdtemp(); shutil.copy(os.path.join(R_, "rooms.json"), d)
    S = stage_run.main([d, "wall_ext", "a0", "--job-id=t"])["stages"]
    assert {k: v["status"] for k, v in S.items()} == {"wall_ext": "ready", "dims": "ready", "text": "ready", "sections": "ready"}
    S = stage_run.main([d, "wall_ext", "a1", "--job-id=t", "--auto"])["stages"]
    assert all(v["status"] == "auto_done" for v in S.values()) and set(S) == {"wall_ext", "dims", "text", "sections"}
    S = stage_run.main([d, "dims", "a2", "--job-id=t", "--approved=text"])["stages"]
    assert set(S) == {"dims", "sections"}                           # wall_ext comes before, text is approved: left alone
    json.dump(json.load(open(os.path.join(R_, "openings_truth.json"), encoding="utf-8"))["openings"], open(os.path.join(d, "openings_cm.json"), "w", encoding="utf-8"))
    S = stage_run.main([d, "window", "a3", "--job-id=t", "--auto", "--clarify=האם הפתח בסלון הוא דלת?"])
    assert S["stages"]["window"]["status"] == "auto_done" and S["stages"]["door_ext"]["status"] == "auto_done"
    assert S["stages"]["window"]["note"].startswith("הנחה:") and S["stages"]["window"]["chat"] is None and S["assumptions"]
    S = stage_run.main([d, "window", "a4", "--job-id=t", "--clarify=האם הפתח בסלון הוא דלת?"])["stages"]
    assert S["window"]["status"] == "clarify"


def test_fonts_on_any_computer():
    """the previews open a font that exists on this computer (1.2.4: /usr/share/fonts was hard-coded and every preview
    failed on Windows); without libraqm Hebrew is drawn in visual order"""
    import fonts, glob
    for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine", "*.py")):
        if not f.endswith("fonts.py"):
            assert "/usr/share/fonts" not in open(f, encoding="utf-8").read(), f
    assert fonts.font(12) is not None
    assert fonts.visual("קיר 20 ס\"מ") == "מ\"ס 20 ריק"
    assert fonts.visual("abc") == "abc" and fonts.text_args("12")[1] == {}


def test_autopilot_comes_from_the_store():
    """1.2.3 acceptance (failures 1, 2): the session did not pass --auto (a "בסדר" note, a stage with a note to check) and the
    run stood. The script reads job.autopilot itself from the newest re-read of the store (J/db/<cmd>/plan2cad/job.json),
    so --auto cannot be forgotten; every status it writes carries doneAt (tool_state tells a stage of the run from one before)"""
    import json, shutil, tempfile, time, stage_run
    R_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "run3")
    J = tempfile.mkdtemp(); F = os.path.join(J, "p1"); os.makedirs(F); shutil.copy(os.path.join(R_, "rooms.json"), F)
    def snap(cmd, job):
        p = os.path.join(J, "db", cmd, "plan2cad"); os.makedirs(p, exist_ok=True)
        json.dump(job, open(os.path.join(p, "job.json"), "w", encoding="utf-8")); time.sleep(0.05)
    S = stage_run.main([F, "wall_ext", "b0", "--job-id=t"])["stages"]          # no re-read yet: the switch is unknown -> "ready"
    assert S["wall_ext"]["status"] == "ready" and S["wall_ext"]["doneAt"]
    snap("c1", {"step": "draw", "autopilot": False})
    assert stage_run.main([F, "wall_ext", "b1", "--job-id=t"])["stages"]["wall_ext"]["status"] == "ready"
    snap("c2", {"step": "draw"})          # no key: a re-read from before the confirmation, not the run's -> the one before counts
    assert stage_run.main([F, "wall_ext", "b1a", "--job-id=t"])["stages"]["wall_ext"]["status"] == "ready"
    snap("c2b", {"step": "draw", "autopilot": True})
    S = stage_run.main([F, "wall_ext", "b2", "--job-id=t"])["stages"]
    assert all(v["status"] == "auto_done" and v["doneAt"] for v in S.values()), S
    S = stage_run.main([F, "wall_ext", "b3", "--job-id=t", "--clarify=כמה שלחים?"])["stages"]   # a question is an assumption
    assert S["wall_ext"]["status"] == "auto_done" and S["wall_ext"]["note"].startswith("הנחה:")
    snap("c3", {"step": "draw", "autopilot": False})                            # the client turned it off: the newest re-read wins
    assert stage_run.main([F, "wall_ext", "b4", "--job-id=t"])["stages"]["wall_ext"]["status"] == "ready"
    assert stage_run.main([F, "wall_ext", "b5", "--job-id=t", "--auto"])["stages"]["wall_ext"]["status"] == "auto_done"


def test_stage0_autopilot_comes_from_the_store():
    """stage 0 the same way: with the switch on in the store, outline_stage.py write assumes the question and approves by
    itself (no --assume --approve to forget), and the outline carries doneAt"""
    import json, tempfile, time, outline_stage as OS, read_plan as R
    from PIL import Image
    J = tempfile.mkdtemp(); j = os.path.join(J, "p1"); os.makedirs(j)
    X = {"o0": 0, "i0": 20, "a": 620, "b": 630, "i1": 1222, "o1": 1242}
    segs = [{"from": "o0", "to": "i0", "v": 20}, {"from": "i0", "to": "a", "v": 600}, {"from": "a", "to": "b", "v": 10},
            {"from": "b", "to": "i1", "v": 592}, {"from": "i1", "to": "o1", "v": 20}]
    _two_rooms(j, segs, 1264, X=X); Image.new("RGB", (700, 300), "white").save(os.path.join(j, "work.jpg")); R.solve(j)
    def go(cmd):
        out = os.path.join(j, "out", cmd + ".json")
        OS.main(["write", os.path.join(j, "rooms.json"), os.path.join(j, "draw"), "J", "--out=" + out])
        return json.load(open(json.load(open(out, encoding="utf-8"))["job_file"], encoding="utf-8"))["outline"]
    o = go("w0")
    assert o["status"] == "updated" and not any(q.get("assumed") for q in o.get("questions") or []) and o["doneAt"]
    # 1.2.4 test run: the only re-read was from before the plans' confirmation (no "autopilot" in it) and stage 0 took the
    # switch as on — approved 1264 by itself with the switch off. Such a re-read says nothing: the question is asked.
    p = os.path.join(J, "db", "c0", "plan2cad"); os.makedirs(p); json.dump({"step": "plans", "sheet": {"status": "ready"}}, open(os.path.join(p, "job.json"), "w", encoding="utf-8"))
    time.sleep(0.05)
    o = go("w0b")
    assert o["status"] == "updated" and not any(q.get("assumed") for q in o.get("questions") or []), o.get("status")
    p = os.path.join(J, "db", "c1", "plan2cad"); os.makedirs(p); json.dump({"step": "draw", "autopilot": True}, open(os.path.join(p, "job.json"), "w", encoding="utf-8"))
    time.sleep(0.05)
    o = go("w1")
    assert o["status"] == "final" and any(q.get("assumed") for q in o["questions"]), o.get("status")


def test_published_page_is_the_small_copy_of_the_source():
    """1.2.3 acceptance (failure 7): the session read the whole page (~92K tokens) before publishing — the publishing tools
    require that read, so the published copy is small: ui/plan2cad.min.html, built from ui/plan2cad.html by tools/build_min.js
    (its first line holds the source's sha256 — run the build again after every change of the page). The browser checks run on
    it too (node tests/ui/run.js --page=ui/plan2cad.min.html)"""
    import hashlib, json, re, tempfile, publish_prep
    U = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui")
    src, mn = open(os.path.join(U, "plan2cad.html"), "rb").read(), open(os.path.join(U, "plan2cad.min.html"), encoding="utf-8").read()
    m = re.match(r"<!-- plan2cad\.min\.html from plan2cad\.html sha256:([0-9a-f]{64}) ", mn)
    assert m and m.group(1) == hashlib.sha256(src).hexdigest(), "ui/plan2cad.min.html is older than the page: node tools/build_min.js"
    assert len(mn.encode()) < 0.75 * len(src) and "<script" in mn
    o = publish_prep.prep(tempfile.mkdtemp())
    assert open(o["publish_files"][0]["path"], encoding="utf-8").read() == mn


def test_test_mode_run_and_its_check():
    """test mode (job.test): the canned run goes from the sheet to every category in seconds — a question on stage 0, a
    question on door_int and a note to check on stairs; with the switch on in the store none of them stops it. testcheck.py
    passes a finished run and fails the 1.2.3 acceptance's state"""
    import json, tempfile, time, testmode, testcheck, sheet as SH
    J = tempfile.mkdtemp(); F = os.path.join(J, "p1")
    testmode.sheet(J, "c1"); SH.crop(J, "p1") if hasattr(SH, "crop") else SH.main(["crop", J, "p1"])
    t0 = time.time()
    o = json.load(open(json.load(open(testmode.outline(F, "c2", ["--job-id=T"]), encoding="utf-8"))["job_file"], encoding="utf-8"))["outline"]
    assert o["status"] == "updated" and [q["key"] for q in o["questions"]] == ["T:0"]
    o = json.load(open(json.load(open(testmode.outline(F, "c3", ["--job-id=T", "--answer=T:0=T:0=1242", "--chat-summary=1242", "--approve"]),
                                     encoding="utf-8"))["job_file"], encoding="utf-8"))["outline"]
    assert o["status"] == "final"
    p = os.path.join(J, "db", "c3", "plan2cad"); os.makedirs(p); json.dump({"step": "draw", "autopilot": True}, open(os.path.join(p, "job.json"), "w", encoding="utf-8"))
    time.sleep(0.05)
    S = {}
    for cat in ("wall_ext", "window", "wall_int", "door_int", "stairs", "sanitary", "column"):
        S.update(testmode.stage(F, cat, "s_" + cat, ["--job-id=T"])["stages"])
    assert all(v["status"] == "auto_done" for v in S.values()) and len(S) == 15, {k: v["status"] for k, v in S.items()}
    assert S["door_int"]["note"].startswith("הנחה:") and "לא כתוב" in S["stairs"]["note"] and time.time() - t0 < 120
    # the check: a finished run passes, the 1.2.3 acceptance's state does not
    job = {"step": "layers", "layersStatus": "applied", "autopilot": True, "source": {"at": "x"}, "sheet": {"status": "confirmed", "selected": ["p1"],
           "items": [{"id": "p1", "kind": "plan", "name": "t", "page": 1, "px": [0, 0, 1, 1]}]}}
    fl = {"p1": {"n": 1, "step": "draw", "outline": {**o, "chat": {"status": "summarized"}}}}
    st = {k: {**v} for k, v in S.items()}
    st["wall_ext"]["history"] = [{"action": "comments", "text": "בסדר"}]
    st["sanitary"].update(history=[{"action": "note", "text": "לספור שוב את הכיורים"}], fixResult="נספרו שוב")
    R = testcheck.rows(job, fl, {"p1": st}, ["השרטוט מוכן", "Tests pass. Now Google Drive folder."])
    bad = [r for r in R if not r[1]]
    assert len(bad) == 1 and bad[0][0].startswith("3 "), bad                      # only the English line fails
    st["wall_ext"]["status"] = "ready"; st["stairs"]["status"] = "ready"
    assert {r[0][:2] for r in testcheck.rows(job, fl, {"p1": st}) if not r[1]} >= {"1 ", "2 "}


def test_hebrew_folder_and_console():
    """1.2.4 test run: a Windows user folder named in Hebrew — OpenCV opened no image there (read_plan coverage) and the
    console printed no Hebrew. winio reads and writes images through memory; every script sets UTF-8 first."""
    import glob, tempfile, numpy as np, winio, cv2
    d = os.path.join(tempfile.mkdtemp(), "קיימא תיקייה"); os.makedirs(d)
    im = np.zeros((20, 30, 3), np.uint8); im[5:10, 5:20] = 255
    p = os.path.join(d, "work.jpg")
    assert winio.imwrite(p, im) and os.path.exists(p)
    g = winio.imread(p, cv2.IMREAD_GRAYSCALE)
    assert g is not None and g.shape == (20, 30) and g[7, 10] > 200
    assert winio.imread(os.path.join(d, "none.jpg")) is None
    eng = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine")
    for f in glob.glob(os.path.join(eng, "*.py")):
        src = open(f, encoding="utf-8").read()
        assert "cv2.imread(" not in src and "cv2.imwrite(" not in src or f.endswith("winio.py"), f
        if 'if __name__ == "__main__":' in src:
            assert "winio.utf8()" in src.split('if __name__ == "__main__":', 1)[1].splitlines()[1], f
    import re                                                                   # every text file opened as UTF-8, whatever the code page
    for f in glob.glob(os.path.join(eng, "*.py")) + glob.glob(os.path.join(eng, "..", "store", "*.py")):
        for n, line in enumerate(open(f, encoding="utf-8"), 1):
            for m in re.finditer(r"(?<![\w.])open\(([^()]|\([^()]*\))*\)", line):
                assert "encoding=" in m.group(0) or re.search(r"[\"'][rwax+]*b", m.group(0)), f"{f}:{n} {m.group(0)}"


def test_session_tools_dbsave_and_drive_put():
    """1.2.4 test run: the session wrote its own converter of as_file reads, its own drive script and its own autopilot loop.
    dbsave.py, drive_put.py and testmode.py run do it, and SKILL.md sends the session to them."""
    import json, tempfile, subprocess, dbsave, drive_put
    T = tempfile.mkdtemp()
    job_blob = os.path.join(T, "job.txt"); fl_blob = os.path.join(T, "fl.txt"); st_blob = os.path.join(T, "st.txt")
    N = '{"notice":"data"}'
    open(job_blob, "w", encoding="utf-8").write(json.dumps({"notice": "x", "data": {"step": "draw", "provider": "gdrive", "folder_id": "F1", "id": "J1"}}) + "\n")
    open(fl_blob, "w", encoding="utf-8").write(N + "\n" + json.dumps({"notice": "x", "data": {"n": 1}, "id": "p1", "version": 2}) + "\n")
    open(st_blob, "w", encoding="utf-8").write(json.dumps({"data": {"status": "auto_done"}, "id": "wall_ext"}) + "\n")
    D = os.path.join(T, "db", "c9"); os.makedirs(os.path.join(D, "old")); open(os.path.join(D, "old", "x.json"), "w", encoding="utf-8").write("{}")
    assert dbsave.main([D, "plan2cad/job=" + job_blob, "plan2cad/job/floors=" + fl_blob, "plan2cad/job/floors/p1/stages=" + st_blob]) == 0
    assert json.load(open(os.path.join(D, "plan2cad", "job.json"), encoding="utf-8"))["step"] == "draw"
    assert json.load(open(os.path.join(D, "plan2cad", "job", "floors", "p1.json"), encoding="utf-8")) == {"n": 1}
    assert json.load(open(os.path.join(D, "plan2cad", "job", "floors", "p1", "stages", "wall_ext.json"), encoding="utf-8"))["status"] == "auto_done"
    assert not os.path.exists(os.path.join(D, "old"))                                   # a new folder: nothing stale stays
    jf = os.path.join(D, "plan2cad", "job.json"); dxf = os.path.join(T, "w.dxf")
    import ezdxf; ezdxf.new().saveas(dxf)
    eng = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine")
    env = dict(os.environ, PYTHONIOENCODING="cp1255")                                  # a Hebrew-Windows console
    r = subprocess.run([sys.executable, os.path.join(eng, "drive_put.py"), "plan", jf, "work", dxf], capture_output=True, env=env)
    assert r.returncode == 0, r.stderr
    args = json.loads(r.stdout.decode("utf-8").split("CREATE ", 1)[1])
    assert args["title"] == "work_v1.dxf" and args["parentId"] == "F1" and args["base64Content"].endswith(dxf)
    files = drive_put.record(json.load(open(jf, encoding="utf-8")), dxf, "FID")
    assert files["work"][0]["file_id"] == "FID" and files["work"][0]["v"] == 1 and not os.path.exists(dxf + ".put.json")
    sk = open(os.path.join(eng, "..", "skills", "plan2cad", "SKILL.md"), encoding="utf-8").read()
    assert "engine/dbsave.py" in sk and "engine/drive_put.py" in sk and "testmode.py run" in sk


def test_test_mode_one_round_with_the_switch():
    """testmode.py run: one wake of the draw step — the command's stage, then with the switch on in the store every open
    category, in one result file with one work_dxf"""
    import json, tempfile, testmode, sheet as SH
    J = tempfile.mkdtemp(); F = os.path.join(J, "p1")
    testmode.sheet(J, "c1"); SH.crop(J, "p1")
    testmode.outline(F, "c2", ["--job-id=T", "--answer=T:0=T:0=1242", "--chat-summary=1242", "--approve"])
    p = os.path.join(J, "db", "c2", "plan2cad"); os.makedirs(p); json.dump({"step": "draw", "autopilot": False}, open(os.path.join(p, "job.json"), "w", encoding="utf-8"))
    r = testmode.run(F, "c3", ["--job-id=T"])
    assert "wall_ext" in r["stages"] and len(r["stages"]) < 15, r["stages"].keys()      # switch off: the stage (and what it draws with it)
    p = os.path.join(J, "db", "c3", "plan2cad"); os.makedirs(p); json.dump({"step": "draw", "autopilot": True}, open(os.path.join(p, "job.json"), "w", encoding="utf-8"))
    r = testmode.run(F, "c4", ["--job-id=T", "--cat=wall_ext", "--chat-summary=בסדר"])
    assert len(r["stages"]) == 15 and all(v["status"] == "auto_done" for v in r["stages"].values()) and os.path.exists(r["work_dxf"])
    assert json.load(open(os.path.join(F, "out", "c4.json"), encoding="utf-8"))["result"].startswith("מצב בדיקה")


if __name__ == "__main__":
    for t in [test_closure, test_angle, test_rectangle_and_L, test_fan_end_to_end, test_walls_inner_face_and_dxf, test_work_dxf_wall_corners_clean, test_no_dangling_partitions, test_layers_suggest_and_apply, test_layers_from_the_tool, test_file_handed_back_by_the_client, test_what_the_client_changed, test_timings_from_the_store, test_rooms_solver, test_chosen_dimension_is_shown_with_its_source, test_run3_rooms, test_read_solve_from_chains, test_read_check_catches_errors, test_skeleton_run3_run2, test_heb_miryl, test_openings_run3_reference, test_previews_cumulative_transparent, test_ui_script_parses, test_stage0_unassigned_space_is_a_question, test_openings_check_flags_corner, test_partitions_snap_and_dims, test_sections_never_along_a_wall, test_wide_door_becomes_window, test_door_swing_is_drawn_on_its_side, test_written_wall_thickness_is_not_flagged, test_notes_are_hebrew_and_go_to_their_category, test_doors_int_cut_and_drawn, test_stairs_equal_treads, test_fixtures_snap_and_standard, test_partitions_l_corner_and_measured_layer, test_columns_view_furniture_kitchen, test_balcony_group_and_stairs_clip, test_stage_run_one_command, test_coverage_flags_missing_partition,
              test_outline_status_written_by_script, test_tool_state_is_what_the_page_shows,
              test_sheet_pages_reading_and_crop, test_preview_keeps_the_ring_open_beside_other_wall_pieces,
              test_stage_status_for_chat_written_by_script, test_deskew_straightens_a_skewed_scan,
              test_opening_crops_show_the_model_wall_and_a_whole_door, test_exterior_sliding_door, test_touched_approved_category_is_told,
              test_derived_value_is_never_a_dimension, test_only_written_text_goes_into_the_dxf, test_total_against_chain_question_says_which,
              test_autopilot_assumes_instead_of_asking, test_stage0_note_is_for_the_client,
              test_publish_prep_names_the_dwg_reader, test_client_started_chat_on_stage0, test_summary_of_the_client_change,
              test_fix_by_note_reports_the_result, test_autopilot_run_never_waits,
              test_stage0_question_answered_like_a_clarification, test_fonts_on_any_computer, test_autopilot_comes_from_the_store, test_stage0_autopilot_comes_from_the_store, test_published_page_is_the_small_copy_of_the_source, test_test_mode_run_and_its_check, test_hebrew_folder_and_console, test_session_tools_dbsave_and_drive_put, test_test_mode_one_round_with_the_switch]:
        t()
        print("ok", t.__name__)
