#!/usr/bin/env python3
"""BDF fonts into Pixel Deck's font files.

    python3 devtools/bdf.py fonts/calculator.bdf calculator "calculator display"

A font kept here as a BDF (the standard plain-text bitmap font format, read
and written by FontForge, Bits'N'Picas, X11's tools and a text editor) is
the font's source. This writes `pixeldeck/data/fonts/<key>.json.gz` from it
and puts the font's entry in `index.json`. Its label follows the naming rule
(SPECIFICATION.md, section 7.1): the family name, then its capitals' ink.
`tests/unit/test_bdf.py` fails while the two differ, so an edited BDF is
never forgotten.
"""

from __future__ import annotations

import gzip
import json
import os
import sys
from collections import Counter
from typing import Dict, List, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, "pixeldeck", "data", "fonts")
Pixels = List[Tuple[int, int]]


def parse(text: str) -> Tuple[Dict[str, str], Dict[int, Tuple[int, Pixels]]]:
    """(properties, {code point: (advance, lit pixels in the cell)}). Pixels
    are (x, y) from the cell's top-left corner: y 0 is the row FONT_ASCENT
    above the baseline."""
    props: Dict[str, str] = {}
    glyphs: Dict[int, Tuple[int, Pixels]] = {}
    lines = iter(text.splitlines())
    ascent = None
    for line in lines:
        key, _, rest = line.partition(" ")
        if key == "STARTPROPERTIES":
            for prop in lines:
                if prop == "ENDPROPERTIES":
                    break
                name, _, value = prop.partition(" ")
                props[name] = value.strip().strip('"')
            ascent = int(props["FONT_ASCENT"])
        elif key == "STARTCHAR":
            code, advance, bbx, rows = None, 0, (0, 0, 0, 0), []
            for part in lines:
                k, _, v = part.partition(" ")
                if k == "ENCODING":
                    code = int(v.split()[0])
                elif k == "DWIDTH":
                    advance = int(v.split()[0])
                elif k == "BBX":
                    bbx = tuple(int(n) for n in v.split())
                elif k == "BITMAP":
                    for row in lines:
                        if row == "ENDCHAR":
                            break
                        rows.append(row.strip())
                    break
            w, h, xoff, yoff = bbx
            top = ascent - (yoff + h)                 # the bitmap's first row, from the cell's top
            pixels = [(xoff + x, top + y) for y, row in enumerate(rows) for x in range(w)
                      if int(row, 16) >> (len(row) * 4 - 1 - x) & 1]
            if code is not None and code >= 0:
                glyphs[code] = (advance, sorted(pixels))
    return props, glyphs


def ink_size(glyphs: Dict[int, Tuple[int, Pixels]]) -> str:
    """The naming rule's size: the widest capital by the capitals' height
    (the height most capitals have, so a Q's tail does not count)."""
    widths, heights = [], Counter()
    for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        px = glyphs[ord(ch)][1]
        xs, ys = [p[0] for p in px], [p[1] for p in px]
        widths.append(max(xs) - min(xs) + 1)
        heights[max(ys) - min(ys) + 1] += 1
    return f"{max(widths)}x{heights.most_common(1)[0][0]}"


def to_font(text: str, key: str, note: str) -> dict:
    """The font file's contents, as Pixel Deck's loader reads them."""
    props, glyphs = parse(text)
    line_h = int(props["FONT_ASCENT"]) + int(props["FONT_DESCENT"])
    return {"key": key, "label": f"{props['FAMILY_NAME']} {ink_size(glyphs)}", "note": note,
            "line_h": line_h, "caps_only": False, "fallback": None,
            "glyphs": [[code, adv, [v for p in px for v in p]] for code, (adv, px) in sorted(glyphs.items())]}


def index_entry(font: dict) -> dict:
    m = next(g for g in font["glyphs"] if g[0] == ord("M"))
    return {"key": font["key"], "label": font["label"], "note": font["note"], "line_h": font["line_h"],
            "m_width": m[1]}


def write(font: dict) -> None:
    raw = json.dumps(font, separators=(",", ":"), ensure_ascii=False).encode()
    with gzip.GzipFile(os.path.join(FONTS, font["key"] + ".json.gz"), "wb", mtime=0) as fp:
        fp.write(raw)
    path = os.path.join(FONTS, "index.json")
    with open(path, encoding="utf-8") as fp:
        index = json.load(fp)
    index = [e for e in index if e["key"] != font["key"]] + [index_entry(font)]
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(json.dumps(index, indent=1, ensure_ascii=False) + "\n")


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__)
        return 1
    path, key, note = sys.argv[1:]
    with open(path, encoding="ascii") as fp:
        font = to_font(fp.read(), key, note)
    write(font)
    print(f"wrote {key}.json.gz: {font['label']}, {len(font['glyphs'])} glyphs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
