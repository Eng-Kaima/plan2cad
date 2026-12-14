"""Who a DXF is. Every drawing file the tool hands out carries one line of text: the job, the kind of file (work_2, final_2)
and its version. A file that comes back from the client is told by that line — a file of another job or floor, or an older
version, is not taken for the newest one. The name cannot tell: a browser saves a second download as "work_2_v1 (1).dxf".

The line sits in a dictionary variable, the way ezdxf keeps its own marks. AutoCAD keeps such a variable when it saves the
file (checked 14.12.2026 on a file AutoCAD saved in the 2000 DXF format, its text in the ANSI_1255 code page). The tool page
looks for the same line in the bytes of the file the client picks, before anything is uploaded."""
import re
from urllib.parse import quote, unquote

DICT, KEY = "PLAN2CAD", "FILE"
_SAFE = "-_.!~*'()"   # what JavaScript's encodeURIComponent leaves as it is: the page builds the same text
_LINE = re.compile(rb"(?:^|\n)[ \t]*plan2cad\|([^|\r\n]*)\|([^|\r\n]*)\|(\d+)[ \t]*\r?(?:\n|$)")


def value(job_id, kind, v):
    """the line itself: plan2cad|<job id, percent-encoded>|<kind>|<version>"""
    return f"plan2cad|{quote(str(job_id), safe=_SAFE)}|{kind}|{int(v)}"


def stamp_dxf(path, job_id, kind, v):
    """writes the line into the DXF at `path`, in place; a line that is there is replaced. Handles do not change."""
    import ezdxf
    doc = ezdxf.readfile(path)
    d = doc.rootdict.get_required_dict(DICT, hard_owned=True)
    if KEY in d:
        d[KEY].dxf.value = value(job_id, kind, v)
    else:
        d.add_dict_var(KEY, value(job_id, kind, v))
    doc.saveas(path)


def read_stamp(data):
    """the bytes of a DXF -> {"job", "kind", "v"}, or None when the file carries no line"""
    m = None
    for m in _LINE.finditer(data):
        pass
    if not m:
        return None
    return {"job": unquote(m.group(1).decode("ascii", "replace")), "kind": m.group(2).decode("ascii", "replace"), "v": int(m.group(3))}
