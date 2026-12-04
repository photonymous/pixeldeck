"""The Outline box (Line, for a line): a line's or a shape's outline in one
place, its color, width, dashes and arrow ends, each change shown on the
slide at once.

One row for each, the rows a line or shape does not have left out. Up and
Down (or Tab) choose a row, which is blue; Left and Right choose along it.
A row's hot letter jumps to it, 1 to 6 set the width, and C (or a click
on the color, or Space on the Color row) opens the color chooser over the
box: for a rectangle, circle or closed polygon, the chooser shows the
outline and the interior, so the two colors stay one chooser. Only what was changed
is set: on several objects, changing the width leaves each one's dashes as
they were. Enter keeps it all as one step; Esc puts it all back.
"""

from __future__ import annotations

from typing import Callable, Optional

from ...doc.objects import Line
from ...doc.style import DASHES, NO_COLOR, Style
from ...pixels.events import Key
from ...pixels.geom import clamp
from ...ui import theme as T
from ...ui.boxtext import OK_LINE, TEXT_DY, font
from .color import ColorPicker, color_over, shape_colors
from .rows import CELL_H, RowsBox

WIDTH_CELL, LINE_CELL = 16, 24
WIDTHS = range(1, 7)
DASH_NAMES = ("solid", "dotted", "dashed", "long")
ENDS = ((False, False), (False, True), (True, False), (True, True))   # none, end, start, both
COUNTS = {"width": len(WIDTHS), "dashes": len(DASH_NAMES), "arrows": len(ENDS)}


def sample(c, x: int, y: int, w: int, color, **style) -> None:
    """A short level line of this style, w pixels long, its middle at row y."""
    pad = 4
    Line(x + (pad if style.get("arrow_start") else 0), y, x + w - 1 - (pad if style.get("arrow_end") else 0), y,
         Style(ink=color, **style)).raster().apply(c)


class OutlineBox(RowsBox):
    help_name = "picker.outline"
    labels = {"color": "&Color", "width": "&Width", "dashes": "&Dashes", "arrows": "&Arrows"}
    keys = [[("↑↓", "row"), ("←→", "choose"), ("1-6", "width")], OK_LINE]

    def __init__(self, ed, title: str, style: Style, rows, at, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None,
                 color_title: str = "OUTLINE COLOR", kind: Optional[str] = None):
        """`style`: where it starts. `rows`: which of "color", "width",
        "dashes" and "arrows" the outline has. `kind`:
        "rect", "circle" or "polygon" where the outline is a shape's, whose
        color is chosen with its fill."""
        values = {"ink": style.ink, "width": style.width, "dash": style.dash,
                  "arrow_start": style.arrow_start, "arrow_end": style.arrow_end, "fill": style.fill}
        rows = list(rows)
        super().__init__(ed, at, rows, values, rows.index("width") if "width" in rows else 0,
                         apply, done, cancel)
        self.title = self.help_title = title
        self.kind = kind
        self.color_title = color_title

    # -- what is chosen ----------------------------------------------------------------------
    def choice(self, row: str) -> Optional[int]:
        """Which of a row's choices is the one there is now, if any is."""
        v = self.values
        if row == "width":
            return v["width"] - 1 if v["width"] in WIDTHS else None
        if row == "dashes":
            for n, name in enumerate(DASH_NAMES):
                if DASHES[name] == v["dash"]:
                    return n
            return None
        if row == "arrows":
            return ENDS.index((v["arrow_start"], v["arrow_end"]))
        return None

    def choose(self, row: str, n: int) -> None:
        if row == "width":
            self.set(width=WIDTHS[n])
        elif row == "dashes":
            self.set(dash=DASHES[DASH_NAMES[n]])
        elif row == "arrows":
            self.set(arrow_start=ENDS[n][0], arrow_end=ENDS[n][1])

    def step(self, by: int) -> None:
        row = self.rows[self.row]
        count = COUNTS.get(row)
        if count is None:
            return
        now = self.choice(row)
        n = 0 if now is None else now + by
        if row == "width":
            n = clamp(n, 0, count - 1)         # thinnest and thickest are ends, not a loop
        self.choose(row, n % count)

    def pick_color(self) -> None:
        """The color chooser, over the box, for the outline's color; Esc
        there puts back the color there was."""
        if "color" in self.rows:
            self.row = self.rows.index("color")
        cancel = self.restorer()
        ink = self.values["ink"]
        if self.kind is not None:
            def apply_both(outline, fill, touched):
                self.set(**{k: v for k, v, n in (("ink", outline, 0), ("fill", fill, 1)) if n in touched})

            self.ed.app.stack.push(ColorPicker(self.ed, shape_colors(self.kind, ink, self.values["fill"], 0,
                                                                     apply_both, cancel=cancel), self.over()))
            return
        color_over(self, self.color_title, ink, lambda col: self.set(ink=col), cancel)

    # -- keys and the mouse ------------------------------------------------------------------
    def own_key(self, ev: Key) -> bool:
        k = ev.key
        if k.isdigit() and int(k) in WIDTHS and "width" in self.rows:
            self.row = self.rows.index("width")
            self.choose("width", int(k) - 1)
        elif ev.letter == "C" or (k == "Space" and self.rows[self.row] == "color"):
            self.pick_color()
        else:
            return False
        return True

    def click(self, row: str, n) -> None:
        if row == "color":
            self.pick_color()
        else:
            self.choose(row, n)

    # -- drawing -----------------------------------------------------------------------------
    def paint_row(self, c, row: str, cx: int, ry: int, lit: bool) -> None:
        if row == "color":
            ink = self.values["ink"]
            self.color_cell(c, row, cx, ry, ink if ink is not None else NO_COLOR)    # none: see-through
            return
        f = font()
        now = self.choice(row)
        step = WIDTH_CELL if row == "width" else LINE_CELL
        for n in range(COUNTS[row]):
            bx = cx + n * step
            if row == "width":
                c.text(bx + 2, ry + TEXT_DY, str(n + 1), f, T.HOT)
                wide = n + 1
                c.fill_rect(bx + 7, ry + 4 - (wide - 1) // 2, step - 10, wide, T.TEXT)
            elif row == "dashes":
                sample(c, bx + 2, ry + 4, step - 6, T.TEXT, dash=DASHES[DASH_NAMES[n]])
            else:
                sample(c, bx + 2, ry + 4, step - 6, T.TEXT, arrow_start=ENDS[n][0], arrow_end=ENDS[n][1])
            self.choice_cell(c, (row, n), (bx, ry, step - 2, CELL_H), n == now, lit)
