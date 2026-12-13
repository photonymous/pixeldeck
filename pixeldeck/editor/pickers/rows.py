"""What the boxes of rows share (Outline, Text style, Playback, Replace
color): one row for each value, the row that has the keys blue. Up and
Down (or Tab) choose a row, Left and Right step along it, Home and End go
to the first and last row, a row's hot letter jumps to it, and a click on
a choice chooses it. On a color row, Left and Right step through the
deck's swatch colors (`stepped_color`). A click on a
color's swatch opens the color chooser, and a click on its hex code opens
the chooser with the hex code being typed. Only what was changed is set,
and the keys the box takes are listed at its foot.
"""

from __future__ import annotations

from typing import Callable, Dict, Optional

from ...pixels.events import Key, MouseDown
from ...pixels.geom import inside
from ...ui import theme as T
from ...ui.boxtext import BODY, FIELD_H, PAD, TEXT_DY, box_foot, box_panel, font, foot_h, label, swatch, text_w
from ...ui.widgets import index_by_hot_letter
from .base import Picker
from .color import type_hex_over

TOP = BODY                    # the first row's top, down from the box's
ROW_STEP = 11                 # from one row to the next
CELL_H = FIELD_H              # a row's cells, and its name's blue
HEX = "hex"                   # the choice that is a color row's hex code


def hex_of(color) -> str:
    return "#%02X%02X%02X" % tuple(color[:3]) + ("" if color[3] == 255 else " %02X" % color[3])


class RowsBox(Picker):
    width = 134
    cells_x = 34              # where the choices of a row start, across
    labels: Dict[str, str] = {}
    keys: list = []           # the key hints at its foot, a list per line
    title = ""
    above = 0                 # pixels over the rows, under the heading
    below = 0                 # pixels under the rows, above the key hints

    def __init__(self, ed, at, rows, values, row: int = 0, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None):
        super().__init__(ed, at, apply, done, cancel)
        self.rows = list(rows)
        self.row = row
        self.values: Dict[str, object] = dict(values)
        self.touched = set()
        self.cells = {}               # (row, choice) -> its box, where it was drawn
        self.box = (0, 0, self.width, self.height())

    def bottom(self) -> int:
        """The rule above the key hints, down from the box's top."""
        return TOP + self.above + len(self.rows) * ROW_STEP - 1 + self.below

    def height(self) -> int:
        return self.bottom() + foot_h(self.keys)

    def size(self):
        return self.width, self.height()

    def row_y(self, i: int) -> int:
        """Row i's top, down from the box's."""
        return TOP + self.above + i * ROW_STEP

    def row_at(self, y: int) -> int:
        """The row at canvas row y (a number off the rows, past either end)."""
        return (y - self.box[1] - TOP - self.above) // ROW_STEP

    # -- what is chosen ----------------------------------------------------------------------
    def chosen(self) -> tuple:
        """The values changed so far, by name."""
        return ({k: v for k, v in self.values.items() if k in self.touched},)

    def set(self, **kw) -> None:
        if any(self.values[k] != v for k, v in kw.items()):
            self.values.update(kw)
            self.touched.update(kw)
            self.changed()

    def restorer(self) -> Callable[[], None]:
        """A chooser opened over the box cancels with this: it puts back
        what there is now."""
        before, had = dict(self.values), set(self.touched)

        def cancel():
            self.values, self.touched = before, had
            self.changed()
        return cancel

    def step_color(self, name: str, by: int) -> None:
        """Left or Right on a color row: the value `name` becomes the next
        or previous swatch color (`stepped_color`)."""
        color = self.stepped_color(self.values[name], by)
        if color is not None:
            self.set(**{name: color})

    # -- what each box says about its rows ------------------------------------------------------
    def step(self, by: int) -> None:
        """Left or Right along the row that has the keys."""

    def own_key(self, ev: Key) -> bool:
        """A key of the box's own, before the rows' keys; True if it took it."""
        return False

    def click(self, row: str, n) -> None:
        """A click on choice `n` of `row` (the row has the keys by then)."""

    def name_reach(self) -> int:
        """How far across a click on a row's name gives it the keys."""
        return self.cells_x

    def paint_row(self, c, row: str, cx: int, ry: int, lit: bool) -> None:
        raise NotImplementedError

    def is_gray(self, row: str) -> bool:
        """Does the row have nothing to choose just now? Its name is gray,
        and the keys and the mouse pass it over (`move_row`, `mouse`)."""
        return False

    def paint_below(self, c, x: int, y: int) -> None:
        """What goes under the rows (`below` pixels of it)."""

    # -- keys and the mouse ------------------------------------------------------------------
    def key(self, ev: Key) -> None:
        k = ev.key
        if ev.ctrl or self.own_key(ev):
            return
        if k in ("Up", "Down"):
            self.move_row(1 if k == "Down" else -1)
        elif k == "Tab":
            self.move_row(-1 if ev.shift else 1)
        elif k in ("Left", "Right"):
            self.step(1 if k == "Right" else -1)
        elif k in ("Home", "End"):
            self.row = len(self.rows) - 1 if k == "Home" else 0
            self.move_row(1 if k == "Home" else -1)
        elif len(k) == 1:
            n = index_by_hot_letter(["" if self.is_gray(r) else self.labels[r] for r in self.rows], k)
            if n is not None:
                self.row = n

    def move_row(self, by: int) -> None:
        """Up, Down and Tab: the keys go to the next row that way, round
        the ends, passing over a gray one."""
        for _ in self.rows:
            self.row = (self.row + by) % len(self.rows)
            if not self.is_gray(self.rows[self.row]):
                return

    def mouse(self, ev) -> None:
        if not (isinstance(ev, MouseDown) and inside(self.box, ev.x, ev.y)):
            return
        for (row, n), box in self.cells.items():
            if inside(box, ev.x, ev.y) and not self.is_gray(row):
                self.row = self.rows.index(row)
                self.click(row, 0 if n == HEX else n)
                if n == HEX:
                    type_hex_over(self)
                return
        n = self.row_at(ev.y)
        if 0 <= n < len(self.rows) and ev.x < self.box[0] + self.name_reach() and not self.is_gray(self.rows[n]):
            self.row = n                                 # a row's name gives it the keys

    # -- drawing -----------------------------------------------------------------------------
    def choice_cell(self, c, key, cell, chosen: bool, lit: bool) -> None:
        """A choice's cell, already drawn: framed if it is the one chosen."""
        if chosen:
            c.frame(*cell, T.HOT if lit else T.FRONT)
        self.cells[key] = cell

    def color_cell(self, c, row: str, cx: int, ry: int, color) -> None:
        """A row whose choice is a color: its swatch, choice 0, and its hex
        value, choice `HEX`."""
        swatch(c, cx + 1, ry + 1, color, CELL_H - 2)
        text = hex_of(color)
        c.text(cx + 12, ry + TEXT_DY, text, font(), T.TEXT)
        self.cells[(row, 0)] = (cx, ry, 11, CELL_H)
        self.cells[(row, HEX)] = (cx + 11, ry, 1 + text_w(text), CELL_H)

    def paint(self, c, x: int, y: int, w: int, h: int) -> None:
        box_panel(c, x, y, w, h, self.title, frosted=True)
        self.cells = {}
        for i, row in enumerate(self.rows):
            ry = y + self.row_y(i)
            lit = i == self.row
            name = self.labels[row]
            if name:                                 # a row with no name: its choices name themselves (check boxes)
                if lit:                              # the row that has the keys: blue
                    c.fill_rect(x + 2, ry, text_w(name.replace("&", "")) + 5, CELL_H, T.SEL)
                if self.is_gray(row):
                    label(c, x + PAD, ry + TEXT_DY, name, T.DIM, T.DIM)
                else:
                    label(c, x + PAD, ry + TEXT_DY, name, T.SEL_TEXT if lit else T.TEXT)
            self.paint_row(c, row, x + self.cells_x, ry, lit)
        self.paint_below(c, x, y)
        box_foot(c, x, y, w, h, self.keys)
