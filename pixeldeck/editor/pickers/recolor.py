"""The Replace color box (Object > Image > Replace color...): every pixel of
one color in the selected bitmaps, and in every frame of the selected GIFs,
made another color, shown on the slide at once.

Two rows, From and To, each a color. Up and Down (or Tab) choose a row,
which is blue, and Left and Right step its color through the deck's
swatch colors. C, Space or a click on its color opens the color chooser
over the box for it, and F and T do that for their own row at once. From
starts as the left button's drawing color, which Ctrl+click with the
Pencil takes from the picture, and To as the right button's. A line under
them says how many pixels change. Enter keeps the change as one step; Esc
puts everything back.
"""

from __future__ import annotations

from typing import Callable, Optional

from ...pixels.events import Key
from ...ui import theme as T
from ...ui.boxtext import OK_LINE, PAD, font
from .color import color_over
from .rows import RowsBox

ROWS = ("from", "to")
TITLES = {"from": "REPLACE THIS COLOR", "to": "WITH THIS COLOR"}


class ReplaceColorBox(RowsBox):
    help_name = "picker.recolor"
    help_title = title = "REPLACE COLOR"
    width = 118               # wide enough for its line of hints
    cells_x = 26
    below = 8                 # the line that says how many pixels change
    labels = {"from": "&From", "to": "&To"}
    keys = [[("↑↓", "row"), ("←→", "color"), ("Space", "open")], OK_LINE]

    def __init__(self, ed, old, new, at, count: Callable, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None):
        """`old`, `new`: the colors it starts with. `count(old, new)`: how
        many pixels the change would change."""
        self.count = count
        super().__init__(ed, at, ROWS, {"from": tuple(old), "to": tuple(new)}, 0, apply, done, cancel)

    def chosen(self) -> tuple:
        return (self.values["from"], self.values["to"])

    def pick(self, row: str) -> None:
        """The color chooser, over the box, for this row's color; Esc there
        puts back the color there was."""
        self.row = ROWS.index(row)
        before = self.values[row]
        color_over(self, TITLES[row], before, lambda col: self.set(**{row: tuple(col)}),
                        lambda: self.set(**{row: before}))

    def step(self, by: int) -> None:
        self.step_color(ROWS[self.row], by)

    def own_key(self, ev: Key) -> bool:
        k = ev.key.upper() if len(ev.key) == 1 else ev.key
        if k in ("Space", "C"):
            self.pick(ROWS[self.row])
        elif k in ("F", "T"):
            self.pick("from" if k == "F" else "to")
        else:
            return False
        return True

    def click(self, row: str, n) -> None:
        self.pick(row)

    def name_reach(self) -> int:
        return self.width                    # anywhere along a row gives it the keys

    def paint_row(self, c, row: str, cx: int, ry: int, lit: bool) -> None:
        self.color_cell(c, row, cx, ry, self.values[row])

    def paint_below(self, c, x: int, y: int) -> None:
        n = self.count(*self.chosen())
        said = "no pixels" if n == 0 else "1 pixel" if n == 1 else f"{n} pixels"
        c.text(x + PAD, y + self.row_y(len(ROWS)), said, font(), T.DIM)
