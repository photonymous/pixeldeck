"""The font picker: each font's name drawn in that font, smallest first.
The list is longer than the screen, so it has pages; a font keeps its key on
every page."""

from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from ...doc.objects.text import scale_label
from ...edit.ops import scaled
from ...pixels import font as fonts
from ...pixels.events import Key
from ...pixels.geom import clamp
from ...ui import theme as T
from ...ui.boxtext import BODY, OK_LINE, PAD, box_foot, box_panel, fit_moved, font, foot_h, text_w
from ...ui.listview import ListView
from .base import Picker

KEYS = [[("↑↓", "font"), ("PgUp/PgDn", "page")], OK_LINE]
FONT_PICKER = (210, 166)      # wide enough for every font's name (NAME_MAX), and its note beside it
NAME_MAX = 126                # a name wider than this in its own letters (Display 19x16) shows its words
                              # in them, and its size after them in the box's letters
LIST_TOP = BODY               # the list, down from the top
LIST_BOTTOM = FONT_PICKER[1] - foot_h(KEYS)      # the rule above the hints
FONT_LIST_H = LIST_BOTTOM - LIST_TOP     # pixels of list between heading and hints


def font_pages() -> List[int]:
    """The first row of each page (PgDn steps through them). As in every
    list, a page is the rows shown less one: each page starts with the last
    font of the page before, which stays in view. The last page stops at
    the end of the list, so it may repeat a row or two more."""
    heights = [f.line_h + 3 for f in fonts.infos()]
    last = len(heights)
    while last > 0 and sum(heights[last - 1:]) <= FONT_LIST_H:
        last -= 1
    pages, first = [], 0
    while first < last:
        pages.append(first)
        used, n = 0, first
        while n < len(heights) and used + heights[n] <= FONT_LIST_H:
            used += heights[n]
            n += 1
        first = max(first + 1, n - 1)            # the last row shown is the next page's first
    return pages + [last]


def cell_note(key: str) -> Tuple[str, str]:
    """What the picker says at the right of a font's row, as (name, value):
    ("cell", "4x6"), or ("height", "13") for a proportional font."""
    adv, line_h = fonts.cell(key)
    return ("cell", f"{adv}x{line_h}") if adv is not None else ("height", str(line_h))


def name_parts(f) -> Tuple[str, str]:
    """A font's name as its row shows it: (in its own letters, after them
    in the box's). Whole in its own letters, unless that is wider than
    NAME_MAX: then its words, and its size ("19x16") small after them."""
    if f.measure(f.label)[0] <= NAME_MAX or " " not in f.label:
        return f.label, ""
    words, size = f.label.rsplit(" ", 1)
    return words, size


def note_columns() -> Tuple[int, int]:
    """(widest name, widest value) of every font's note, so that the colons
    of all of them line up, on every page."""
    notes = [cell_note(k) for k in fonts.keys()]
    return (max(text_w(n + ":", T.tiny()) for n, _v in notes), max(text_w(v, T.tiny()) for _n, v in notes))


class FontPicker(Picker):
    help_name = "picker.font"
    help_title = "FONT"

    def __init__(self, ed, font: str, sx: int, sy: int, at, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None):
        super().__init__(ed, at, apply, done, cancel)
        self.font, self.sx, self.sy = font, sx, sy
        self.list = ListView(lambda: len(fonts.keys()), buttons=None, centered=False)    # its fonts
        self.box = (0, 0) + FONT_PICKER

    bar = property(lambda self: self.list.bar, doc="Its scroll bar.")

    @property
    def rows(self) -> dict:
        """{font: its row}, where they were drawn."""
        keys = fonts.keys()
        return {keys[n]: box for n, box in self.list.rows.items()}

    def chosen(self) -> tuple:
        return (self.font, self.sx, self.sy)

    def show_current(self) -> None:
        """Go to a page that shows the chosen font, if it is not in view."""
        heights = [f.line_h + 3 for f in fonts.infos()]
        n = fonts.keys().index(self.font)
        if self.first <= n and sum(heights[self.first:n + 1]) <= FONT_LIST_H:
            return
        for first in font_pages():
            if first <= n and sum(heights[first:n + 1]) <= FONT_LIST_H:
                self.bar.first = first
                return

    def key(self, ev: Key) -> None:
        keys = fonts.keys()
        k = ev.key
        if ev.ctrl and ev.shift and k in ("Left", "Right", "Up", "Down"):
            dx, dy = {"Right": (1, 0), "Left": (-1, 0), "Up": (0, 1), "Down": (0, -1)}[k]
            self.sx, self.sy = scaled(self.sx, self.sy, dx, dy)
            self.changed()
        elif k in ("Up", "Down") and not ev.mods:
            n = keys.index(self.font) + (1 if k == "Down" else -1)
            self.font = keys[clamp(n, 0, len(keys) - 1)]
            self.show_current()
            self.changed()
        elif k in ("PgDn", "PgUp"):
            self.turn_page(1 if k == "PgDn" else -1)
        elif k in ("Home", "End"):
            self.font = keys[0 if k == "Home" else -1]
            self.show_current()
            self.changed()
        elif len(k) == 1 and k.upper() in fonts.FONT_KEYS[:len(keys)] and not ev.ctrl:
            self.font = keys[fonts.FONT_KEYS.index(k.upper())]
            self.show_current()
            self.changed()

    def turn_page(self, step: int) -> None:
        pages = font_pages()
        here = max(n for n, first in enumerate(pages) if first <= self.first)   # the wheel may be between pages
        self.bar.first = pages[clamp(here + step, 0, len(pages) - 1)]

    @property
    def first(self) -> int:
        """The first font shown."""
        return self.bar.first

    def mouse(self, ev) -> None:
        """A click chooses a font, a double-click is OK (as Enter is); the
        wheel and the bar scroll the list."""
        hit = self.list.mouse(ev, self.ed.app.now)
        if hit is not None:
            self.font = fonts.keys()[hit[0]]
            self.changed()
            if hit[1]:
                self.ok()

    def size(self):
        return FONT_PICKER

    def paint(self, c, x: int, y: int):
        """Each font's name in that font, its key before it and its cell
        after it, from the first the list is scrolled to."""
        current, sx, sy, bar = self.font, self.sx, self.sy, self.bar
        first = bar.first = min(bar.first, font_pages()[-1])     # never past where the last page starts
        w, h = self.size()
        x, y = fit_moved(x, y, w, h)
        box_panel(c, x, y, w, h, "FONT", head=[("Ctrl+Shift+arrows", f"scale {scale_label(sx)}x{scale_label(sy)}")])
        list_top, list_bottom = y + LIST_TOP, y + LIST_BOTTOM
        keys = fonts.keys()
        saved = c.clip
        # The list's box, kept within the clip box already in effect. A box
        # dragged partly off the screen would otherwise reach past the frame
        # buffer's edge, and a row's pixels past that edge would appear at
        # the other side of the screen.
        c.clip = (max(x + 1, saved[0]), max(list_top, saved[1]),
                  min(x + w - 7, saved[2]), min(list_bottom, saved[3]))
        cy = list_top
        shown = 0
        self.list.rows = rows = {}
        _name_w, value_w = note_columns()
        colon_end = x + w - 10 - value_w - 1           # where every note's colon ends
        for n, key in enumerate(keys[first:], start=first):
            f = fonts.font(key)
            row_h = f.line_h + 3
            if cy + row_h > list_bottom:
                break
            if key == current:
                c.fill_rect(x + 1, cy, w - 2, row_h, T.SEL)
            ky = cy + (row_h - 5) // 2
            c.text(x + PAD, ky, fonts.FONT_KEYS[n], font(), T.HOT)
            ink = T.SEL_TEXT if key == current else T.TEXT
            words, size = name_parts(f)
            c.text(x + 11, cy + 2, words, f, ink)
            if size:
                c.text(x + 11 + f.measure(words)[0] + 4, ky, size, font(), ink)
            name, value = cell_note(key)
            ny, ink = cy + (row_h - 6) // 2, T.SEL_DIM if key == current else T.DIM
            c.text(colon_end - text_w(name + ":", T.tiny()), ny, name + ":", T.tiny(), ink)
            c.text(colon_end + 1, ny, value, T.tiny(), ink)
            rows[n] = (x + 1, cy, w - 2, row_h)
            cy += row_h
            shown += 1
        c.clip = saved
        bar.fit(shown, len(keys))
        bar.draw(c, x + w - 5, list_top, list_bottom - list_top)
        box_foot(c, x, y, w, h, KEYS)
        return (x, y, w, h)
