"""The Text style box (Object > Text style...): a text's color, font, scale,
the space between its lines, pixels (Soft or Hard) and alignment in one
place, each change shown on the slide at once (as the Outline box does for
a line's or a shape's outline).

One row for each, the rows the selection does not have left out (a group
of texts has a color, not a font). Up and Down (or Tab) choose a row,
which is blue; Left and Right choose along it. On the Color row, Left and
Right step through the deck's most recent colors and then its custom
colors, the color chooser's two rows of swatches; on the Font row, they
step through the fonts, smallest first. C (or a click on the color)
opens the color chooser over the box, and F (or a click on the font) the
font picker; so does Space on the Color or Font row. Esc there puts back
what there was. W, H, S, P and
J go to their rows, and `Ctrl+Shift`+arrows change the scale from any row, as
they do while typing. Only what was changed is set: on several texts,
changing the scale leaves each one's font as it was. Enter keeps it all as
one step; Esc puts it all back.
"""

from __future__ import annotations

from typing import Callable, Dict, Optional

from ...doc.objects.text import GAP_MAX, GAP_MIN, MAX_SCALE, MIN_SCALE, scale_label
from ...doc.style import NO_COLOR
from ...edit.ops import scaled
from ...pixels import font as fonts
from ...pixels.events import Key
from ...pixels.geom import clamp
from ...ui import theme as T
from ...ui.boxtext import OK_LINE, TEXT_DY, font, text_w
from .font import FontPicker
from ...ui.parts import step_marks
from .color import color_over
from .rows import CELL_H, RowsBox

STEP_W = 7                    # the - and + of the scale rows
UNIT_X = 40                   # the unit of Width, Height and Spacing (x, px), right of their +
ALIGN_CELL = 22
ALIGNS = ("left", "center", "right")
PIXELS = ("Soft", "Hard")      # `smooth` true, false
SCALE_KEYS = {"Right": (1, 0), "Left": (-1, 0), "Up": (0, 1), "Down": (0, -1)}


def align_sample(c, x: int, y: int, align: str, color) -> None:
    """Three lines of different lengths placed as `align` places them, in a
    cell 18 pixels wide."""
    for n, length in enumerate((14, 8, 11)):
        lx = {"left": x, "center": x + (14 - length) // 2 + 2, "right": x + 18 - length}[align]
        c.fill_rect(lx, y + 2 * n, length, 1, color)


class TextBox(RowsBox):
    help_name = "picker.text"
    help_title = title = "TEXT STYLE"
    cells_x = 40              # clear of Spacing, the longest name
    labels = {"color": "&Color", "font": "&Font", "wide": "&Width", "tall": "&Height", "spacing": "&Spacing",
              "pixels": "&Pixels", "justify": "&Justify"}
    keys = [[("↑↓", "row"), ("←→", "choose")], [("C", "color"), ("F", "font"), ("Space", "open")], OK_LINE]

    def __init__(self, ed, values: Dict[str, object], rows, at, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None):
        """`values`: where it starts, by name: ink, font, sx, sy, line_gap,
        smooth, align. `rows`: which of "color", "font", "wide" (Width),
        "tall" (Height), "spacing", "pixels" and "justify" the selection has."""
        super().__init__(ed, at, rows, values, 0, apply, done, cancel)

    def scale(self, dx: int, dy: int) -> None:
        if "wide" in self.rows:
            sx, sy = scaled(self.values["sx"], self.values["sy"], dx, dy)
            self.set(**{k: v for k, v, d in (("sx", sx, dx), ("sy", sy, dy)) if d})

    def step(self, by: int) -> None:
        row = self.rows[self.row]
        if row == "color":
            self.step_color("ink", by)
        elif row == "font":
            keys = fonts.keys()
            self.set(font=keys[clamp(keys.index(self.values["font"]) + by, 0, len(keys) - 1)])
        elif row == "wide":
            self.scale(by, 0)
        elif row == "tall":
            self.scale(0, by)
        elif row == "spacing":
            self.set(line_gap=clamp(self.values["line_gap"] + by, GAP_MIN, GAP_MAX))
        elif row == "pixels":
            self.set(smooth=by < 0)
        elif row == "justify":
            n = ALIGNS.index(self.values["align"]) + by
            self.set(align=ALIGNS[clamp(n, 0, len(ALIGNS) - 1)])

    def pick_color(self) -> None:
        """The color chooser, over the box; Esc there puts back the color
        there was."""
        self.row = self.rows.index("color")
        color_over(self, "TEXT COLOR", self.values["ink"], lambda col: self.set(ink=col), self.restorer())

    def pick_font(self) -> None:
        """The font picker, over the box: its font and scale; Esc there puts
        back what there was."""
        if "font" not in self.rows:
            return
        self.row = self.rows.index("font")
        v = self.values
        picker = FontPicker(self.ed, v["font"], v["sx"], v["sy"], self.over(),
                            lambda font, sx, sy: self.set(font=font, sx=sx, sy=sy), cancel=self.restorer())
        picker.show_current()
        self.ed.app.stack.push(picker)

    # -- keys and the mouse ------------------------------------------------------------------
    def key(self, ev: Key) -> None:
        if ev.ctrl and ev.shift and ev.key in SCALE_KEYS:
            self.scale(*SCALE_KEYS[ev.key])
        else:
            super().key(ev)

    def own_key(self, ev: Key) -> bool:
        k = ev.key.upper() if len(ev.key) == 1 else ""
        row = self.rows[self.row]
        if k == "C" or (ev.key == "Space" and row == "color"):
            self.pick_color()
        elif k == "F" or (ev.key == "Space" and row == "font"):
            self.pick_font()
        else:
            return False
        return True

    def click(self, row: str, n) -> None:
        if row == "color":
            self.pick_color()
        elif row == "font":
            self.pick_font()
        elif row in ("wide", "tall", "spacing"):
            self.step(n)
        elif row == "pixels":
            self.set(smooth=n == 0)
        else:
            self.set(align=ALIGNS[n])

    # -- drawing -----------------------------------------------------------------------------
    def paint_row(self, c, row: str, cx: int, ry: int, lit: bool) -> None:
        f = font()
        v = self.values
        if row == "color":
            self.color_cell(c, row, cx, ry, v["ink"] if v["ink"] is not None else NO_COLOR)
        elif row == "font":
            name = fonts.info(v["font"]).label
            c.text(cx + 2, ry + TEXT_DY, name, f, T.TEXT)
            cell = (cx, ry, text_w(name) + 3, CELL_H)
            c.frame(*cell, T.HOT if lit else T.EDGE)
            self.cells[(row, 0)] = cell
        elif row in ("wide", "tall"):
            value = v["sx"] if row == "wide" else v["sy"]
            minus, plus = (cx, ry, STEP_W, CELL_H), (cx + 28, ry, STEP_W, CELL_H)
            step_marks(c, minus, plus, ry + TEXT_DY, scale_label(value), value > MIN_SCALE + 1e-9,
                       value < MAX_SCALE, T.HOT, T.FRONT)
            c.text(cx + UNIT_X, ry + TEXT_DY, "x", f, T.DIM)         # the unit, in a column of its own
            self.cells[(row, -1)], self.cells[(row, 1)] = minus, plus
        elif row == "spacing":                   # the space between lines, in slide pixels
            gap = v["line_gap"]
            minus, plus = (cx, ry, STEP_W, CELL_H), (cx + 28, ry, STEP_W, CELL_H)
            step_marks(c, minus, plus, ry + TEXT_DY, str(gap), gap > GAP_MIN, gap < GAP_MAX, T.HOT, T.FRONT)
            c.text(cx + UNIT_X, ry + TEXT_DY, "px", f, T.DIM)
            self.cells[(row, -1)], self.cells[(row, 1)] = minus, plus
        elif row == "pixels":
            bx = cx
            for n, name in enumerate(PIXELS):
                cell = (bx, ry, text_w(name) + 4, CELL_H)
                c.text(bx + 2, ry + TEXT_DY, name, f, T.TEXT)
                self.choice_cell(c, (row, n), cell, n == int(not v["smooth"]), lit)
                bx += cell[2] + 2
        else:
            for n, align in enumerate(ALIGNS):
                cell = (cx + n * ALIGN_CELL, ry, ALIGN_CELL - 2, CELL_H)
                align_sample(c, cell[0] + 1, ry + TEXT_DY, align, T.TEXT)
                self.choice_cell(c, (row, n), cell, align == v["align"], lit)
