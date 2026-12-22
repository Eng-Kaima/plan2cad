"""One preview per drawing category, cumulative (everything drawn up to it, the category itself in colour),
transparent PNG in the floor's frame (frame.json) so the tool lays it over the background image.
usage: python previews.py <work.dxf> <out_dir> <frame.json>   -> <out_dir>/preview_<key>.png + previews.json"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render  # noqa: E402

# tool order (ui ROLES) -> DXF layer of the category
CATS = [("wall_ext", "A-WALL-EXTR"), ("slab", "A-FLOR-OTLN"), ("column", "A-COLS"), ("window", "A-GLAZ"),
        ("door_ext", "A-DOOR-EXTR"), ("wall_view", "A-WALL-PRHT"), ("wall_int", "A-WALL-INTR"),
        ("door_int", "A-DOOR-INTR"), ("stairs", "A-FLOR-STRS"), ("sanitary", "A-FLOR-PFIX"), ("furniture", "A-FURN"),
        ("kitchen", "A-FLOR-CASE"), ("dims", "A-ANNO-DIMS"), ("text", "A-ANNO-TEXT"), ("sections", "A-ANNO-SYMB")]
ALWAYS = {"P2C-CHECK"}  # areas to check stay visible in every preview


def main(dxf, out_dir, frame_json):
    os.environ["PLAN2CAD_FRAME"] = frame_json
    od = Path(out_dir); od.mkdir(parents=True, exist_ok=True)
    shown, res = set(ALWAYS), {}
    for key, layer in CATS:
        shown.add(layer)
        if key == "dims":
            shown.add("A-ANNO-DIMS-MEAS")
        f = od / f"preview_{key}.png"
        render.render(dxf, str(f), layer, layers=set(shown))
        res[key] = str(f)
    (od / "previews.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    return res


if __name__ == "__main__":
    import winio; winio.utf8()  # noqa: E401,E702
    main(*sys.argv[1:4])
