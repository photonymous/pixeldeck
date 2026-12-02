"""Bitmap fonts, and the registry of the fonts Pixel Deck ships.

Every font is reduced to one simple form: for each character, an advance
width and the list of lit pixels inside the line cell. Text is drawn by
copying those pixels, each blown up to an (sx, sy) block for the whole-number
X and Y scale. Nothing here ever anti-aliases.

The fonts live in `pixeldeck/data/fonts/`, one small file each
(public-domain fixed-width fonts, fonts under the notices in `NOTICES.txt`
beside them, and fonts drawn for Pixel Deck), and are loaded lazily, one at
a time, the first time each is used. `index.json` lists them with what is needed to sort them, so the
font picker's order and keys are derived and never typed in.
"""

from __future__ import annotations

import gzip
import json
import os
from typing import Dict, Iterable, List, Optional, Tuple

from .geom import mask_box

Pixel = Tuple[int, int]
Glyph = Tuple[int, Tuple[Pixel, ...]]  # (advance, lit pixels relative to the cell)

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "fonts")

# Keys of the font picker, in order. A font keeps its key on every page.
FONT_KEYS = "1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def mended(text: str) -> str:
    """Text with its surrogates mended: a pair (half and half of a
    character beyond the first 65536, as Windows can send an emoji) joined
    into that character, a half on its own dropped. Such a half cannot be
    written to a file, so none is ever kept in a deck."""
    if not any(0xD800 <= ord(ch) <= 0xDFFF for ch in text):
        return text
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore")


class BitmapFont:
    """A 1-bit bitmap font."""

    def __init__(self, key: str, label: str, line_h: int, glyphs: Dict[str, Glyph],
                 note: str = "", fallback: Optional[str] = None, caps_only: bool = False):
        self.key = key
        self.label = label
        self.note = note
        self.line_h = line_h          # the cell's height: lines are this far apart, as the font sets them
        self.glyphs = glyphs
        self.fallback = fallback      # key of a same-size font to borrow missing glyphs from
        self.caps_only = caps_only
        # line_width's and ink_box's answers, kept: they are asked for again and again
        self.widths: Dict[str, int] = {}
        self.boxes: Dict[Tuple[str, str], Tuple[int, int, int, int]] = {}

    def glyph(self, ch: str) -> Glyph:
        g = self.glyphs.get(ch)
        if g is None and self.caps_only:
            g = self.glyphs.get(ch.upper())
        if g is None and self.fallback is not None:
            return font(self.fallback).glyph(ch)
        if g is None:
            g = self.glyphs.get("?") or next(iter(self.glyphs.values()))
        return g

    def has(self, ch: str) -> bool:
        if ch in self.glyphs or (self.caps_only and ch.upper() in self.glyphs):
            return True
        return self.fallback is not None and font(self.fallback).has(ch)

    def characters(self) -> List[str]:
        """Every character this font draws (its own, not borrowed), sorted."""
        return sorted(ch for ch in self.glyphs if ch != " ")

    def line_width(self, line: str) -> int:
        w = self.widths.get(line)
        if w is None:
            if len(self.widths) > 4096:          # typing makes new lines without end
                self.widths.clear()
            w = self.widths[line] = sum(self.glyph(ch)[0] for ch in line)
        return w

    def line_offsets(self, text: str, align: str = "left") -> List[int]:
        """How far each line of the text starts from the left edge of its
        block, which is as wide as the longest line: 0 for "left"; for
        "right" what the line is short by; for "center" half of that, an odd
        pixel left over going to the right."""
        lines = text.split("\n")
        if align == "left":
            return [0] * len(lines)          # nothing to measure: every text the interface draws
        widths = [self.line_width(line) for line in lines]
        full = max(widths)
        return [(full - w) if align == "right" else (full - w) // 2 for w in widths]

    def measure(self, text: str, sx: int = 1, sy: int = 1) -> Tuple[int, int]:
        """Size of the cell box of (possibly multi-line) text, in canvas px:
        n lines are n cells tall. (A text on a slide adds the space between
        its lines that it is given: doc/objects/text.py, `line_gap`.)"""
        lines = text.split("\n")
        return max(self.line_width(l) for l in lines) * sx, len(lines) * self.line_h * sy

    def pixels(self, text: str, align: str = "left") -> Iterable[Pixel]:
        """Unscaled lit pixels of the text, origin at the top-left of its
        block (of line 1, for left-aligned text), its lines a cell apart:
        the pixel at row y is on line y // line_h."""
        step = self.line_h
        y = 0
        for line, x in zip(text.split("\n"), self.line_offsets(text, align)):
            for ch in line:
                adv, pts = self.glyph(ch)
                for px, py in pts:
                    yield x + px, y + py
                x += adv
            y += step

    def ink_box(self, text: str, sx: int = 1, sy: int = 1, align: str = "left") -> Tuple[int, int, int, int]:
        """Tight (x, y, w, h) box around the lit pixels, in canvas px."""
        box = self.boxes.get((text, align))
        if box is None:
            if len(self.boxes) > 4096:           # typing makes new texts without end
                self.boxes.clear()
            pts = list(self.pixels(text, align))
            box = mask_box(pts)
            self.boxes[(text, align)] = box
        x, y, w, h = box
        return (x * sx, y * sy, w * sx, h * sy)


# ---------------------------------------------------------------------------
# The registry
# ---------------------------------------------------------------------------
class FontInfo:
    """What is known about a font without loading its glyphs."""

    def __init__(self, key: str, label: str, note: str, line_h: int, m_width: int):
        self.key, self.label, self.note = key, label, note
        self.line_h, self.m_width = line_h, m_width


_index: Optional[List[FontInfo]] = None
_loaded: Dict[str, BitmapFont] = {}


def infos() -> List[FontInfo]:
    """Every font, smallest first: by cell height, then the width of an M."""
    global _index
    if _index is None:
        with open(os.path.join(DATA, "index.json"), encoding="utf-8") as fp:
            raw = json.load(fp)
        items = [FontInfo(r["key"], r["label"], r["note"], r["line_h"], r["m_width"]) for r in raw]
        items.sort(key=lambda f: (f.line_h, f.m_width, f.label))
        _index = items
    return _index


def cell(key: str) -> Tuple[Optional[int], int]:
    """(advance, line height) of a font's cell: the grid its letters sit on,
    the blank column and rows between them included. The advance is None
    for a proportional font, whose letters each have their own width.
    (A font is named by its capitals' ink: Tiny 3x5 has a 4x6 cell.)"""
    f = font(key)
    advances = {f.glyph(ch)[0] for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz" if f.has(ch)}
    return (advances.pop() if len(advances) == 1 else None), f.line_h


def keys() -> List[str]:
    return [f.key for f in infos()]


def info(key: str) -> FontInfo:
    for f in infos():
        if f.key == key:
            return f
    raise KeyError(key)


def picker_key(key: str) -> str:
    """The key that picks this font in the font picker (how the tests
    press it; the picker reads FONT_KEYS)."""
    return FONT_KEYS[keys().index(key)]


def font(key: str) -> BitmapFont:
    f = _loaded.get(key)
    if f is None:
        f = _loaded[key] = _load(key)
    return f


def _load(key: str) -> BitmapFont:
    with gzip.open(os.path.join(DATA, key + ".json.gz"), "rt", encoding="utf-8") as fp:
        raw = json.load(fp)
    glyphs: Dict[str, Glyph] = {}
    for code, adv, flat in raw["glyphs"]:
        it = iter(flat)
        glyphs[chr(code)] = (adv, tuple(zip(it, it)))
    return BitmapFont(raw["key"], raw["label"], raw["line_h"], glyphs, raw.get("note", ""),
                      raw.get("fallback"), raw.get("caps_only", False))


def ui_font() -> BitmapFont:
    """The program's menus, hint line and readout are drawn in Calculator
    5x7 (its source is fonts/calculator.bdf), and new texts start in it;
    its boxes are in Nano 3x5 (ui/boxtext.py)."""
    return font("calculator")
