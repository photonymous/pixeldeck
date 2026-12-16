"""The rasterizer and the fonts, held to what they drew when they were
pinned.

`raster_pinned.json` holds a digest of every case below, pixels that were
looked at and approved: shapes of
every kind, widths 1 to 6, every dash, arrow ends, every pattern, odd, zero
and one pixel sizes, partly off canvas; every font, every character, at
several scales; resizing; gradients and dimming; the pointers.

A change that is meant: look at what it draws, then
`python3 tests/unit/test_raster_pinned.py --accept`.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import sys
from typing import Dict, Iterator, Tuple

import pytest

from pixeldeck.doc.background import GradientBg
from pixeldeck.doc.objects import Ellipse, Line, Polygon, Rect, Text
from pixeldeck.doc.style import Style
from pixeldeck.pixels import font, shapes
from pixeldeck.pixels.patterns import PATTERNS
from pixeldeck.pixels.surface import Image, Surface
from pixeldeck.ui import pointers

PINNED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raster_pinned.json")
COLORS = [(255, 255, 255), (214, 72, 104), (20, 16, 36), (80, 170, 230, 200), (255, 214, 64, 90)]
DASHES = [None, (1, 2), (4, 3), (8, 4), (3, 3), (1, 7)]


def digest(data) -> str:
    if not isinstance(data, (bytes, bytearray)):
        data = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha1(bytes(data)).hexdigest()[:16]


def corpus(n: int, seed: int):
    """Shapes of every kind with every sort of style, the same every time."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        st = Style(ink=rng.choice(COLORS + [None]), width=rng.randint(1, 6),
                   fill=rng.choice(COLORS + [None, None]), fill2=rng.choice(COLORS + [None]),
                   pattern=rng.choice(PATTERNS), dash=rng.choice(DASHES),
                   arrow_start=rng.random() < .3, arrow_end=rng.random() < .4)
        x, y = rng.randint(-30, 300), rng.randint(-30, 170)
        w, h = rng.choice([0, 1, 2, 3, rng.randint(4, 120)]), rng.choice([0, 1, 2, rng.randint(3, 90)])
        kind = i % 4
        if kind == 0:
            out.append(Line(x, y, x + rng.randint(-90, 90), y + rng.randint(-60, 60), st))
        elif kind == 1:
            out.append(Rect(x, y, max(w, 1), max(h, 1), st))
        elif kind == 2:
            out.append(Ellipse(x, y, w, h, st))
        else:
            k = rng.randint(3, 8)
            pts = [(x + rng.randint(-50, 50), y + rng.randint(-40, 40)) for _ in range(k)]
            out.append(Polygon(tuple(pts), st, closed=rng.random() < .8))
    return out


def drawn(obj, back=(0, 0, 0)) -> bytes:
    s = Surface(color=back)
    obj.raster().apply(s)
    return s.to_bytes()


def resize_source() -> Tuple[int, int, bytes]:
    rng = random.Random(3)
    px = [(rng.randrange(256), rng.randrange(256), rng.randrange(256), rng.choice([0, 128, 255]))
          for _ in range(35)]
    return 7, 5, bytes(v for p in px for v in p)


def commit_cases() -> Iterator[Tuple[str, str]]:
    for n, o in enumerate(corpus(420, 5)):
        yield f"shape {n:03d} {type(o).__name__}", digest(drawn(o, (30, 40, 50)))
    # Rotated rectangles and circles: drawn as the polygon of their outline.
    for n, o in enumerate(corpus(48, 11)):
        if isinstance(o, (Rect, Ellipse)) and o.w > 0 and o.h > 0:
            for angle in (30, 45, 100, 251):
                t = o.rotated(angle, *o.pivot())
                yield f"rotated {n:02d} {type(o).__name__} {angle}", digest([digest(drawn(t, (30, 40, 50))), list(t.box())])
    for width in range(1, 7):
        heads = []
        for angle in range(0, 360, 15):
            tip = (100 + round(60 * math.cos(math.radians(angle))), 100 + round(60 * math.sin(math.radians(angle))))
            heads.append(sorted(shapes.arrow_head(tip, (100, 100), width)))
        yield f"arrowheads width {width}", digest(heads)
    for key in font.keys():
        f = font.font(key)
        glyphs = [[ord(ch), g[0], [list(p) for p in g[1]]] for ch, g in sorted(f.glyphs.items())]
        yield f"font {key}", digest([f.line_h, f.label, glyphs])
    # What a font draws without a glyph of its own for the character: a
    # glyph borrowed from another font (Arcade), or a capital for a
    # lowercase letter (Arcade, Tiny Caps). A deck depends on these too
    # (SPECIFICATION.md, section 5). Only a character drawn as `?` may change.
    every = {c for key in font.keys() for ch in font.font(key).glyphs for c in (ch, ch.lower())}
    for key in font.keys():
        f = font.font(key)
        borrowed = [[ord(ch), f.glyph(ch)[0], [list(p) for p in f.glyph(ch)[1]]]
                    for ch in sorted(every) if f.has(ch) and ch not in f.glyphs]
        if borrowed:
            yield f"font {key} borrowed", digest(borrowed)
        for sx, sy in ((1, 1), (2, 3), (4, 1)):
            t = Text(-3, 20, "Ag?█ ╔ é", key, sx, sy, Style(ink=(255, 241, 214)))
            yield f"text {key} {sx}x{sy}", digest(drawn(t))
            yield f"text box {key} {sx}x{sy}", digest(list(t.box()))
    yield "font order", digest(font.keys())
    w, h, data = resize_source()
    for size in ((7, 5), (14, 10), (3, 2), (50, 9), (1, 1), (23, 31)):
        yield f"resize to {size[0]}x{size[1]}", digest(Image(w, h, data).resize(*size).data)
    stops = ((0, (38, 43, 80)), (58, (92, 50, 110)), (104, (214, 72, 104)), (136, (255, 124, 92)))
    s = Surface()
    GradientBg(stops).raster().apply(s)
    yield "gradient", digest(s.to_bytes())
    s.dim(0.18)
    yield "gradient dimmed", digest(s.to_bytes())
    for kind in ("arrow", "cross", "line", "rect", "circle", "polygon", "text", "move", "rotate",
                 "dropper", "bucket", "help"):
        s = Surface()
        pointers.draw(s, 100, 100, kind)
        yield f"pointer {kind}", digest(s.to_bytes())
    for r in range(5):                     # the odd sizes, 1x1 to 9x9, by their radius
        for color in ((255, 255, 255), (20, 30, 200), (230, 180, 60)):
            s = Surface()
            pointers.tip_ring(s, 50, 50, 2 * r + 1, 1, color)
            yield f"pencil tip {r} {color}", digest(s.to_bytes())


def full_cases() -> Iterator[Tuple[str, str]]:
    shapes_ = corpus(3000, 99)
    for start in range(0, len(shapes_), 100):
        yield f"large corpus {start:04d}-{start + 99:04d}", digest([digest(drawn(o)) for o in shapes_[start:start + 100]])


def pinned() -> Dict[str, Dict[str, str]]:
    with open(PINNED, encoding="utf-8") as fp:
        return json.load(fp)


def differences(tier: str, cases) -> list:
    want = pinned()[tier]
    got = dict(cases)
    return sorted(n for n in set(want) | set(got) if want.get(n) != got.get(n))


@pytest.mark.commit
def test_the_rasterizer_and_the_fonts_draw_what_they_drew():
    assert differences("commit", commit_cases()) == []


@pytest.mark.full
def test_a_large_corpus_of_shapes_draws_what_it_drew():
    assert differences("full", full_cases()) == []


if __name__ == "__main__":
    if sys.argv[1:] != ["--accept"]:
        sys.exit(__doc__)
    with open(PINNED, "w", encoding="utf-8") as fp:
        json.dump({"commit": dict(commit_cases()), "full": dict(full_cases())}, fp, indent=0, sort_keys=True)
        fp.write("\n")
    print("pinned", PINNED)
