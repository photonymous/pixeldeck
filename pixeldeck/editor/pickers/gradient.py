"""The Gradient box (Slide > Background > Gradient..., and Object >
Interior > Gradient...): a gradient's colors, spaced evenly, its bands,
its angle, and whether it is dithered and smooth, each change shown on the
slide at once.

A row for each color, the first color first, then Bands, Angle, and a row
with the Dither and Smooth check boxes. Up and Down (or Tab) choose a row,
which is blue, and Home and End go to the first and last row. Left and
Right choose along the row:

* on a color, they step it through the deck's swatch colors;
* on Bands, they set the bands from one color to the next, 1 to 16 (`+`
  and `-` do that from any row);
* on Angle, they rotate the gradient in steps of 15 degrees, wrapping
  around from 345 to 0. An angle between the steps goes to the nearest
  step that way. 0 points right, 90 up, 180 left and 270 down;
* on the check boxes' row, they choose Dither or Smooth, and Space checks
  or unchecks it. D and S go to their check box.

Dithered, the gradient uses only its own colors: in bands of ordered
dither, or, smooth too, with Floyd-Steinberg error diffusion. Not
dithered, it blends its colors: in flat bands, or, smooth too, pixel by
pixel. With Smooth checked, the Bands row is gray (patterns.Ramp).

C, Space on a color, or a click on its swatch opens the color chooser for
that color; a click on its hex code opens the chooser with the hex code
being typed. A adds a color after the color that has the keys, in the same
color, and R or Del removes that color, unless it is the only one. A click
on Color, Add or Remove does what its key does.

The slide shows the gradient as soon as the box opens. A background saved
with a gradient of the old form, whose colors are at heights of their own,
is shown as it was saved until the first change, which spaces its colors
evenly (doc/background.py)."""

from __future__ import annotations

from typing import Callable, Optional

from ...pixels.events import Key, MouseDown
from ...pixels.geom import clamp, inside
from ...pixels.patterns import MAX_BANDS, Ramp
from ...ui import theme as T
from ...ui.boxtext import OK_LINE, PAD, ROW_H, TEXT_DY, font, label, text_w
from ...ui.parts import step_marks, tick_box
from .color import color_over
from .rows import CELL_H, RowsBox

MAX_STOPS = 9
STEP_W = 7                      # the - and + of Bands and Angle
ANGLE_STEP = 15                 # degrees, one press of Left or Right
CHECKS = (("dither", "&Dither"), ("smooth", "&Smooth"))     # the check boxes' row, left to right
BUTTONS = ("&Color", "&Add", "&Remove")
DIAL = 7                        # the square that shows which way the gradient points


def stop_row(n: int) -> str:
    return f"stop{n}"


def stepped_angle(angle: int, by: int) -> int:
    """The next multiple of ANGLE_STEP from `angle` that way (`by` 1 or -1),
    wrapping around."""
    if by > 0:
        return (angle // ANGLE_STEP + 1) * ANGLE_STEP % 360
    return (angle - 1) // ANGLE_STEP * ANGLE_STEP % 360


class GradientPicker(RowsBox):
    help_name = "picker.gradient"
    help_title = title = "GRADIENT"
    width = 124
    cells_x = 30
    below = ROW_H + 3          # Color, Add and Remove
    keys = [[("↑↓", "row"), ("←→", "choose"), ("Space", "open")], OK_LINE]

    def __init__(self, ed, ramp: Ramp, kept, at, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None):
        """`ramp`: the gradient it starts with. `kept`: what it chooses until
        the first change (a background of the old form, as it was saved),
        or None to choose `ramp` from the start."""
        self.colors = list(ramp.colors)
        self.kept = kept
        self.edited = False
        self.labels = {}
        self.check = 0                  # the check box that the keys check on its row: 0 Dither, 1 Smooth
        super().__init__(ed, at, self.row_names(),
                         {"bands": ramp.bands, "angle": ramp.angle, "smooth": ramp.smooth,
                          "dither": ramp.dither}, 0, apply, done, cancel)
        self.last_stop = 0              # the color whose row had the keys last: C, A and R act on it
        # The slide shows the gradient as soon as the box opens, before any
        # change. A gradient of the old form is shown as it was saved.
        self._apply(*self.chosen())

    def row_names(self) -> list:
        rows = [stop_row(n) for n in range(len(self.colors))] + ["bands", "angle", "checks"]
        self.labels = {stop_row(n): str(n + 1) for n in range(len(self.colors))}
        self.labels.update(bands="&Bands", angle="A&ngle", checks="")     # the check boxes name themselves
        return rows

    def restock(self, row: int) -> None:
        """The rows again, after a color was added or removed; row `row`
        has the keys."""
        self.rows = self.row_names()
        self.row = self.last_stop = row
        self.box = self.box[:2] + self.size()

    # -- what is chosen ----------------------------------------------------------------------
    def ramp(self) -> Ramp:
        v = self.values
        return Ramp(tuple(self.colors), v["bands"], v["angle"], v["smooth"], v["dither"])

    def chosen(self) -> tuple:
        """(the gradient, what is kept): what is kept is None once anything
        was changed, so the gradient is what is chosen."""
        return (self.ramp(), self.kept if not self.edited else None)

    def changed(self) -> None:
        self.edited = True
        super().changed()

    def restorer(self) -> Callable[[], None]:
        """A chooser opened over the box cancels with this: it puts back
        what there is now, unchanged if nothing was changed yet."""
        colors, values, touched, edited = list(self.colors), dict(self.values), set(self.touched), self.edited

        def cancel():
            self.colors, self.values, self.touched, self.edited = colors, values, touched, edited
            self._apply(*self.chosen())
        return cancel

    def stop(self) -> Optional[int]:
        """The color whose row has the keys, if a color's row has them."""
        row = self.rows[self.row]
        return int(row[4:]) if row.startswith("stop") else None

    def acted_on(self) -> int:
        """The color that C, A and R act on: the color whose row has the
        keys, or else the color whose row had them last."""
        n = self.stop()
        if n is not None:
            self.last_stop = n
        return self.last_stop

    # -- changing it -------------------------------------------------------------------------
    def step(self, by: int) -> None:
        row, n = self.rows[self.row], self.stop()
        if n is not None:
            color = self.stepped_color(self.colors[n], by)
            if color is not None and color != self.colors[n]:
                self.colors[n] = color
                self.changed()
        elif row == "bands":
            self.set(bands=clamp(self.values["bands"] + by, 1, MAX_BANDS))
        elif row == "angle":
            self.set(angle=stepped_angle(self.values["angle"], by))
        elif row == "checks":
            self.check = clamp(self.check + by, 0, len(CHECKS) - 1)

    def toggle(self, n: int) -> None:
        """Check or uncheck check box n (0 Dither, 1 Smooth)."""
        self.row, self.check = self.rows.index("checks"), n
        name = CHECKS[n][0]
        self.set(**{name: not self.values[name]})

    def pick_color(self) -> None:
        """The color chooser, over the box, for the color that C acts on;
        Esc there puts back the color there was."""
        n = self.acted_on()
        self.row = n
        cancel = self.restorer()

        def put(col):
            self.colors[n] = tuple(col)
            self.changed()
        color_over(self, f"COLOR {n + 1}", self.colors[n], put, cancel)

    def add_stop(self) -> None:
        """A new color after the color that C acts on, in the same color."""
        n = self.acted_on()
        if len(self.colors) < MAX_STOPS:
            self.colors.insert(n + 1, self.colors[n])
            self.restock(n + 1)
            self.changed()

    def remove_stop(self) -> None:
        """The color that C acts on is removed, unless it is the only one."""
        n = self.acted_on()
        if len(self.colors) > 1:
            del self.colors[n]
            self.restock(min(n, len(self.colors) - 1))
            self.changed()

    def is_gray(self, row: str) -> bool:
        return row == "bands" and self.values["smooth"]

    # -- keys and the mouse ------------------------------------------------------------------
    def own_key(self, ev: Key) -> bool:
        k = ev.key
        if ev.letter == "C" or (k == "Space" and self.stop() is not None):
            self.pick_color()
        elif ev.letter == "A":
            self.add_stop()
        elif ev.letter == "R" or k == "Del":
            self.remove_stop()
        elif k in ("+", "=", "-"):
            if not self.values["smooth"]:
                self.set(bands=clamp(self.values["bands"] + (-1 if k == "-" else 1), 1, MAX_BANDS))
        elif k == "Space" and self.rows[self.row] == "checks":
            self.toggle(self.check)
        elif ev.letter in ("D", "S"):
            self.row, self.check = self.rows.index("checks"), "DS".index(ev.letter)
        else:
            return False
        return True

    def click(self, row: str, n) -> None:
        if row.startswith("stop"):
            self.pick_color()
        elif row in ("bands", "angle"):
            self.step(n)
        elif row == "checks":
            self.toggle(n)

    def buttons(self, x: int, y: int) -> list:
        """Where Color, Add and Remove are, in a box at (x, y)."""
        by = y + self.bottom() - self.below + 2
        out, bx = [], x + PAD
        for part in BUTTONS:
            w = text_w(part.replace("&", ""))
            out.append((bx - 1, by - 1, w + 2, ROW_H + 1))
            bx += w + 6
        return out

    def mouse(self, ev) -> None:
        if isinstance(ev, MouseDown) and inside(self.box, ev.x, ev.y):
            for name, box in zip(BUTTONS, self.buttons(*self.box[:2])):
                if inside(box, ev.x, ev.y):
                    {"&Color": self.pick_color, "&Add": self.add_stop, "&Remove": self.remove_stop}[name]()
                    return
        super().mouse(ev)

    # -- drawing -----------------------------------------------------------------------------
    def paint_row(self, c, row: str, cx: int, ry: int, lit: bool) -> None:
        f = font()
        v = self.values
        if row.startswith("stop"):
            self.color_cell(c, row, cx, ry, self.colors[int(row[4:])])
        elif row == "bands":
            bands, gray = v["bands"], v["smooth"]
            minus, plus = (cx, ry, STEP_W, CELL_H), (cx + 28, ry, STEP_W, CELL_H)
            step_marks(c, minus, plus, ry + TEXT_DY, str(bands), bands > 1 and not gray,
                       bands < MAX_BANDS and not gray, T.HOT, T.DIM if gray else T.FRONT)
            self.cells[(row, -1)], self.cells[(row, 1)] = minus, plus
        elif row == "angle":
            angle = v["angle"]
            minus, plus = (cx, ry, STEP_W, CELL_H), (cx + 28, ry, STEP_W, CELL_H)
            step_marks(c, minus, plus, ry + TEXT_DY, f"{angle}°", True, True, T.HOT, T.FRONT)
            self.cells[(row, -1)], self.cells[(row, 1)] = minus, plus
            self.paint_dial(c, cx + 40, ry + 1)
        else:
            bx = cx - self.cells_x + PAD               # the check boxes start where the rows' names do
            for n, (name, text) in enumerate(CHECKS):
                keys = lit and n == self.check
                w = text_w(text.replace("&", ""))
                if keys:                             # the check box that has the keys: its name blue
                    c.fill_rect(bx + 9, ry, w + 4, CELL_H, T.SEL)
                tick_box(c, bx, ry + 1, v[name], T.HOT if keys else T.TEXT, T.HOT if keys else T.FRONT)
                label(c, bx + 11, ry + TEXT_DY, text, T.SEL_TEXT if keys else T.TEXT)
                self.cells[(row, n)] = (bx - 1, ry, w + 14, CELL_H)
                bx += w + 22

    def paint_dial(self, c, x: int, y: int) -> None:
        """A small square with a line from its middle the way the gradient
        points."""
        c.frame(x, y, DIAL, DIAL, T.EDGE)
        dx, dy = self.ramp().direction()
        mid = DIAL // 2
        for t in range(mid):
            c.put(x + mid + round(dx * t), y + mid + round(dy * t), T.TEXT)

    def paint_below(self, c, x: int, y: int) -> None:
        top = y + self.bottom() - self.below
        c.hline(x + 1, top, self.width - 2, T.EDGE)
        for part, (bx, by, _bw, _bh) in zip(BUTTONS, self.buttons(x, y)):
            label(c, bx + 1, by + 1, part, T.DIM)
