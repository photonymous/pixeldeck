"""Sixteen two-color fill patterns, each with its own key. G and H open the
color chooser for the two colors; X swaps them.

Tab moves the keys from the patterns to color 1, then to color 2, and back
to the patterns (Shift+Tab goes the other way). On the patterns, the
arrows choose a pattern, and Home and End choose the first and the last.
On a color, Left and Right step it through the deck's swatch colors, and
Space opens the color chooser for it. The line of hints above Enter, Esc
and `?` shows the keys of the part that has them."""

from __future__ import annotations

from typing import Callable, Optional

from ...pixels.events import Key, MouseDown
from ...pixels.patterns import PATTERN_KEYS, PATTERNS, Paint
from ...pixels.geom import inside
from ...ui import theme as T
from ...ui.boxtext import (BODY, HEAD_H, OK_LINE, TITLE_Y, box_foot, box_panel, checker, fit_moved, font, foot_h, hints,
                           swatch)
from .base import Picker
from .color import sub_color

CELL, COLS = 14, 8
TOP = BODY + 1                  # the first row of patterns, down from the top
STEP_X, STEP_Y = CELL + 2, CELL + 9    # one pattern to the next, across and down (its key below it)
KEYS_X, KEY_STEP = 34, 20       # the two colors' keys in the heading, across
PATTERN_HINTS = [("Arrows", "pattern"), ("Tab", "next")]
COLOR_HINTS = [("←→", "color"), ("Space", "open"), ("Tab", "next")]


def cell_spot(x: int, y: int, n: int):
    """The top-left corner of pattern `n`, in a chooser at (x, y)."""
    return x + 5 + (n % COLS) * STEP_X, y + TOP + (n // COLS) * STEP_Y


def key_box(x: int, y: int, n: int):
    """Where the key of color n (0: G, 1: H) is clicked, in the heading of
    a chooser at (x, y)."""
    return x + KEYS_X + n * KEY_STEP, y + 1, KEY_STEP - 2, HEAD_H


def size():
    bottom = TOP + 2 * STEP_Y
    return COLS * STEP_X + 8, bottom + foot_h([(), ()])


class DitherPicker(Picker):
    help_name = "picker.dither"
    help_title = "DITHER FILL"

    def __init__(self, ed, a, b, pattern, at, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None):
        super().__init__(ed, at, apply, done, cancel)
        self.a, self.b, self.pattern = a, b, pattern
        self.focus = 0                   # what has the keys: 0 the patterns, 1 color 1, 2 color 2
        self.box = (0, 0) + size()

    def chosen(self) -> tuple:
        return (self.a, self.b, self.pattern)

    def key(self, ev: Key) -> None:
        k = ev.key
        if ev.ctrl:
            return
        if k == "Tab":
            self.focus = (self.focus + (-1 if ev.shift else 1)) % 3
        elif ev.letter in ("G", "H"):
            self.choose_color(ev.letter)
        elif ev.letter == "X":
            self.a, self.b = (self.b or (0, 0, 0, 0)), self.a
            self.changed()
        elif self.focus and k in ("Left", "Right"):
            self.step_color(1 if k == "Right" else -1)
        elif self.focus and k == "Space":
            self.choose_color("GH"[self.focus - 1])
        elif not self.focus and k in ("Left", "Right", "Up", "Down", "Home", "End"):
            n = PATTERNS.index(self.pattern) if self.pattern in PATTERNS else 0
            if k in ("Home", "End"):
                n = 0 if k == "Home" else len(PATTERNS) - 1
            else:
                n += {"Left": -1, "Right": 1, "Up": -COLS, "Down": COLS}[k]
            self.pattern = PATTERNS[n % len(PATTERNS)]
            self.changed()
        elif len(k) == 1 and k.upper() in PATTERN_KEYS:
            self.pattern = PATTERNS[PATTERN_KEYS.index(k.upper())]
            self.changed()

    def mouse(self, ev) -> None:
        if isinstance(ev, MouseDown) and inside(self.box, ev.x, ev.y):
            x, y = self.box[:2]
            for n, pat in enumerate(PATTERNS):
                cx, cy = cell_spot(x, y, n)
                if cx - 1 <= ev.x < cx + CELL + 1 and cy - 1 <= ev.y < cy + CELL + 1:
                    self.focus = 0
                    self.pattern = pat
                    self.changed()
            for n, key in enumerate("GH"):
                if inside(key_box(x, y, n), ev.x, ev.y):
                    self.choose_color(key)

    def step_color(self, by: int) -> None:
        """Left or Right on a color: the next or previous swatch color."""
        now = self.a if self.focus == 1 else self.b
        color = self.stepped_color(now, by)
        if color is not None:
            if self.focus == 1:
                self.a = color
            else:
                self.b = color
            self.changed()

    def choose_color(self, key: str) -> None:
        self.focus = 1 if key == "G" else 2

        def put(col):
            if key == "G":
                self.a = col
            else:
                self.b = col

        sub_color(self, "COLOR 1" if key == "G" else "COLOR 2", self.a if key == "G" else self.b, put)

    def grabs(self, x: int, y: int) -> bool:
        """Its heading drags it, but for the two colors' keys, which are clicked."""
        bx, by = self.box[:2]
        return super().grabs(x, y) and not key_box(bx, by, 0)[0] <= x < sum(key_box(bx, by, 1)[0::2])

    def size(self):
        return size()

    def paint(self, c, x: int, y: int):
        f = font()
        a, b, current = self.a, self.b, self.pattern
        w, h = size()
        x, y = fit_moved(x, y, w, h)
        box_panel(c, x, y, w, h, "DITHER")
        for n, (key, col) in enumerate((("G", a), ("H", b))):
            kx = key_box(x, y, n)[0]
            if self.focus == n + 1:              # the color that has the keys: blue, as a row that has them
                c.fill_rect(kx - 2, y + 1, KEY_STEP - 3, HEAD_H - 1, T.SEL)
            c.text(kx, y + TITLE_Y, key, f, T.HOT)
            c.text(kx + 4, y + TITLE_Y, ":", f, T.DIM)
            if col is None:
                checker(c, kx + 9, y + 2, 5, 5)
                c.frame(kx + 8, y + 1, 7, 7, T.BACK)
            else:
                swatch(c, kx + 9, y + 2, col, 5)
        hints(c, key_box(x, y, 2)[0] + 2, y + TITLE_Y, [("X", "swap")])
        clear = b is None or (len(b) == 4 and b[3] < 255)
        for n, pat in enumerate(PATTERNS):
            cx, cy = cell_spot(x, y, n)
            if clear:
                checker(c, cx, cy, CELL, CELL)
            c.fill_rect(cx, cy, CELL, CELL, Paint(a, b, pat))
            # The chosen pattern is ringed: yellow while the arrows choose
            # patterns, as every ring in a box, and white while a color has the keys.
            ring = (T.HOT if not self.focus else T.FRONT) if pat == current else T.BACK
            c.frame(cx - 1, cy - 1, CELL + 2, CELL + 2, ring)
            c.text(cx + (CELL - 3) // 2, cy + CELL + 2, PATTERN_KEYS[n], f, T.HOT)
        box_foot(c, x, y, w, h, [COLOR_HINTS if self.focus else PATTERN_HINTS, OK_LINE])
        return (x, y, w, h)
