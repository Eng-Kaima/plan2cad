"""Files and console on any computer (1.2.4). Windows: OpenCV opens no path with non-ASCII letters (a user folder named in
Hebrew), and the console's code page prints no Hebrew — so images pass through memory, and the scripts write UTF-8."""
import sys

import numpy as np


def utf8():
    """stdout / stderr in UTF-8, whatever the console's code page (called first thing by every script)"""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def imread(path, flags=None):
    """cv2.imread that opens any path: the bytes are read by Python, OpenCV decodes them. None if there is no file."""
    import cv2
    try:
        buf = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    return cv2.imdecode(buf, cv2.IMREAD_COLOR if flags is None else flags)


def imwrite(path, img):
    """cv2.imwrite that writes to any path (the extension picks the format)"""
    import cv2, os
    ok, buf = cv2.imencode(os.path.splitext(path)[1] or ".png", img)
    if ok:
        buf.tofile(path)
    return ok
