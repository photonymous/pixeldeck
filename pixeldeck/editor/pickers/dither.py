"""Sixteen two-color fill patterns, each with its own key. G and H open the
color chooser for the two colors; X swaps them."""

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


def cell_spot(x: int, y: int, n: int):
    """The top-left corner of pattern `n`, in a chooser at (x, y)."""
    return x + 5 + (n % COLS) * STEP_X, y + TOP + (n // COLS) * STEP_Y


def key_box(x: int, y: int, n: int):
    """Where the key of color n (0: G, 1: H) is clicked, in the heading of
    a chooser at (x, y)."""
    return x + KEYS_X + n * KEY_STEP, y + 1, KEY_STEP - 2, HEAD_H


def size():
    bottom = TOP + 2 * STEP_Y
    return COLS * STEP_X + 8, bottom + foot_h([()])


class DitherPicker(Picker):
    help_name = "picker.dither"
    help_title = "DITHER FILL"

    def __init__(self, ed, a, b, pattern, at, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None):
        super().__init__(ed, at, apply, done, cancel)
        self.a, self.b, self.pattern = a, b, pattern
        self.box = (0, 0) + size()

    def chosen(self) -> tuple:
        return (self.a, self.b, self.pattern)

    def key(self, ev: Key) -> None:
        k = ev.key
        if ev.letter in ("G", "H") and not ev.ctrl:
            self.choose_color(ev.letter)
        elif ev.letter == "X" and not ev.ctrl:
            self.a, self.b = (self.b or (0, 0, 0, 0)), self.a
            self.changed()
        elif k in ("Left", "Right", "Up", "Down"):
            n = PATTERNS.index(self.pattern) if self.pattern in PATTERNS else 0
            n += {"Left": -1, "Right": 1, "Up": -COLS, "Down": COLS}[k]
            self.pattern = PATTERNS[n % len(PATTERNS)]
            self.changed()
        elif len(k) == 1 and k.upper() in PATTERN_KEYS and not ev.ctrl:
            self.pattern = PATTERNS[PATTERN_KEYS.index(k.upper())]
            self.changed()

    def mouse(self, ev) -> None:
        if isinstance(ev, MouseDown) and inside(self.box, ev.x, ev.y):
            x, y = self.box[:2]
            for n, pat in enumerate(PATTERNS):
                cx, cy = cell_spot(x, y, n)
                if cx - 1 <= ev.x < cx + CELL + 1 and cy - 1 <= ev.y < cy + CELL + 1:
                    self.pattern = pat
                    self.changed()
            for n, key in enumerate("GH"):
                if inside(key_box(x, y, n), ev.x, ev.y):
                    self.choose_color(key)

    def choose_color(self, key: str) -> None:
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
            c.text(kx, y + TITLE_Y, key, f, T.HOT)
            c.text(kx + 4, y + TITLE_Y, ":", f, T.DIM)
            if col is None:
                checker(c, kx + 9, y + 2, 5, 5)
                c.frame(kx + 8, y + 1, 7, 7, T.BACK)
            else:
                swatch(c, kx + 9, y + 2, col, 5)
        hints(c, key_box(x, y, 2)[0] + 2, y + TITLE_Y, [("X", "swap")])
        see_through = b is None or (len(b) == 4 and b[3] < 255)
        for n, pat in enumerate(PATTERNS):
            cx, cy = cell_spot(x, y, n)
            if see_through:
                checker(c, cx, cy, CELL, CELL)
            c.fill_rect(cx, cy, CELL, CELL, Paint(a, b, pat))
            # The pattern there is now is what its keys change: yellow, as every ring in a box.
            c.frame(cx - 1, cy - 1, CELL + 2, CELL + 2, T.HOT if pat == current else T.BACK)
            c.text(cx + (CELL - 3) // 2, cy + CELL + 2, PATTERN_KEYS[n], f, T.HOT)
        box_foot(c, x, y, w, h, [OK_LINE])
        return (x, y, w, h)
