"""The PICTURE box: the size a picture comes in at, and its colors, chosen
while it is on the slide.

A picture brought in (pasted, or imported: a PNG, a GIF of one frame, a
JPEG) that is larger than the slide or has many colors is put on the slide
at once, and this box opens beside it (pixels/incoming.py says what the
picture is). It opens again for a photo already on the slide, and for a
JPEG chosen as a slide's background. A line at its top says what came in
(`pasted 1920x1080, 23 colors`). Its rows, each gray where it does not
apply to the picture:

* **Size**: `fit` (the largest that fits), `1/N` (its own size divided by
  the smallest whole number that fits) and `fill` (covering the slide, the
  rest trimmed), for a picture larger than the slide.
* **Blend**: for a picture of few colors, ticked to average it as it is
  made smaller (for a dithered picture), which makes new colors: the
  colors rows then apply.
* **Colors**: the number of bits, 1 to 16 (2 to 65536 colors) and, past
  16, `full` (every color kept), with a box beside them to tick for `auto`
  (the palette the picture was drawn in, found from its pixels:
  pixels/autopal.py).
* **B&W**: black and white instead of color.
* **Dither**: Floyd-Steinberg dithering, gray at `auto` and at `full`:
  nothing is dithered there.

Under them, one line: what `fill` trims, or how many colors that is, grays
counted in. But for `auto` the palette is made from the bits alone
(pixels/palette.py), and each change is seen on the slide at once, pixel
for pixel. Enter keeps it as one step; Esc takes the picture away again.
Nothing is remembered for the next picture: each starts from what it is.

For an animated GIF larger than the slide, `GifSizeBox` is this box with
the Size row alone: whole fractions of the GIF's size.

Digits type the bits from any row (`1` then `2` is 12); `+` and `-` step
them; `A` ticks `auto` from any row; Space ticks the row's box. With
`auto` ticked the bits stay as they were, shown gray, and any key that
sets them unticks it.
"""

from __future__ import annotations

from typing import Callable, Optional, Sequence

from ...pixels import fewcolors
from ...pixels import palette as pal
from ...pixels.events import Key
from ...pixels.geom import clamp
from ...pixels.incoming import Size
from ...ui import theme as T
from ...pixels.surface import Image
from ...ui.boxtext import HELP, PAD, ROW_H, TEXT_DY, font, label, shortened, text_w
from ...ui.parts import step_marks, tick_box
from .rows import CELL_H, TOP, RowsBox

ROWS = ["size", "blend", "bits", "gray", "dither"]
COLORS = ROWS.index("bits")
COLOR_ROWS = ("bits", "gray", "dither")
AUTO_X = 48                  # auto's box on the Colors row, across from where the bits start
SIZE_W = 60                  # from the Size row's - to its +
BITS = list(range(pal.MIN_BITS, pal.FULL + 1))
FACTS_H = ROW_H + 2          # the line at the top saying what came in


# What the box says of a palette.
def count_text(bits: int) -> str:
    """The setting as it reads: `8 bit`, `full` or `auto`."""
    return "auto" if bits >= pal.AUTO else "full" if bits >= pal.FULL else f"{bits} bit"


def colors_text(bits: int, gray: bool) -> str:
    """How many colors, grays counted in, as the line under the rows reads:
    `black and white`, `4 gray levels`, `black, white and 6 colors`,
    `249 colors`, `all colors`."""
    p = pal.palette(bits, gray)
    if p.full:
        return "256 gray levels" if gray else "all colors"
    if len(p) == 2:
        return "black and white"
    if not p.axes:
        return f"{len(p)} gray levels"
    if not p.ramp and len(p.axes[0]) == 2:      # 3 bits: the eight pure colors
        return f"black, white and {len(p) - 2} colors"
    return f"{len(p)} colors"


def auto_text(own: Optional[Image], gray: bool) -> str:
    """The line under the rows at AUTO, for a picture that is `own` in the
    palette it was drawn in: `auto: 16 colors`, in gray `auto: 12 gray
    levels`; with no palette found (None), what 16 bits has."""
    if own is None:
        return "auto: " + colors_text(pal.MAX_BITS, gray)
    got = fewcolors.colors_of(fewcolors.grays(own) if gray else own)
    n = len(got[0]) if got else 0
    return f"auto: {n} gray levels" if gray else f"auto: {n} colors"


def starting(own: Optional[Image]) -> dict:
    """Where a picture of many colors starts: at `auto` if a palette was
    found in it, else in every color. Nothing is remembered from the last
    picture: every picture is different."""
    return {"bits": pal.AUTO if own is not None else pal.FULL, "gray": False, "dither": True}


class PhotoBox(RowsBox):
    ROWS = ROWS
    help_name = "picker.photo"
    help_title = title = "PICTURE"
    width = 150
    cells_x = 32
    above = FACTS_H          # a line of facts over the rows
    below = ROW_H + 1
    labels = {"size": "&Size", "blend": "B&lend", "bits": "&Colors", "gray": "&B&W", "dither": "&Dither"}
    keys = [[("↑↓", "row"), ("←→", "choose")], [("0-9", "bits"), ("A", "auto"), ("Space", "check")],
            [("Enter", "ok"), ("Esc", "cancel"), HELP]]

    def __init__(self, ed, start: dict, at, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None,
                 avoid=None, own: Optional[Callable] = None, facts: str = "",
                 sizes: Sequence[Size] = (), blend: Optional[bool] = None, colors: bool = True,
                 note: str = "", trims: str = "", size: int = 0, size_notes: Optional[dict] = None):
        """`start`: the `bits` (`pal.AUTO`: `auto` ticked), `gray` and
        `dither` it starts at. What is chosen is given as (bits, gray,
        dither, size, blend): `size` the index of the size chosen in
        `sizes` (one, or none: the Size row is gray), `blend` whether Blend
        is ticked (None: the row is gray). `colors`: do the colors rows
        apply, Blend unticked (False for a picture that comes in as a
        bitmap)? `note`: the line under the rows while they do not.
        `trims`: what `fill` trims, for that line. `avoid`: the picture's
        box on the screen, which it opens clear of if it can. `own()`: the
        picture in the palette it was drawn in (None: it has none), for
        the line under the rows at `auto`. `facts`: the line at its top.
        `size`: the index of the size it starts at. `size_notes`: by the
        index of a size, the line under the rows while that size is chosen
        and the colors rows are gray, in place of `note`."""
        auto = start["bits"] >= pal.AUTO
        values = dict(start, bits=8 if auto else start["bits"], auto=auto, size=size, blend=bool(blend))
        self.sizes = list(sizes)
        self.has_blend = blend is not None
        self.colors_alone = colors
        self.size_notes = size_notes or {}
        super().__init__(ed, at, self.ROWS, values, 0, apply, done, cancel)
        self.row = next(i for i, r in enumerate(self.rows) if not self.is_gray(r))
        self.typed = ""              # digits typed so far, while more may follow
        self.avoid = avoid
        self.own = own or (lambda: None)
        self.facts, self.note, self.trims = facts, note, trims

    @property
    def auto(self) -> bool:
        return self.values["auto"]

    @property
    def colors_apply(self) -> bool:
        """Do the colors rows apply now: to a picture that comes in as a
        photo (`colors`, or Blend ticked)?"""
        return self.colors_alone or (self.has_blend and self.values["blend"])

    def auto_text(self, gray: bool) -> str:
        """The line under the rows at `auto`, in color or in gray."""
        return auto_text(self.own(), gray)

    def is_gray(self, row: str) -> bool:
        """Rows that do not apply to the picture; and nothing is dithered at
        `auto` or at `full`, where every color is kept and there is nothing
        to mix."""
        if row == "size":
            return len(self.sizes) < 2
        if row == "blend":
            return not self.has_blend
        if row in COLOR_ROWS and not self.colors_apply:
            return True
        return row == "dither" and (self.auto or self.values["bits"] >= pal.FULL)

    def chosen(self) -> tuple:
        v = self.values
        return (pal.AUTO if v["auto"] else v["bits"], v["gray"], v["dither"], v["size"], v["blend"])

    def avoids(self):
        """The picture, besides what every picker opens clear of."""
        return [self.avoid] if self.avoid else []

    # -- keys and clicks ---------------------------------------------------------------------
    def step(self, by: int) -> None:
        row = self.rows[self.row]
        if row == "size":
            self.set(size=clamp(self.values["size"] + by, 0, len(self.sizes) - 1))
        elif row == "bits":                  # from the bits shown, ticked for auto or not
            n = clamp(BITS.index(self.values["bits"]) + by, 0, len(BITS) - 1)
            self.set(bits=BITS[n], auto=False)
        else:
            self.set(**{row: not self.values[row]})

    def type_digit(self, ch: str) -> None:
        """A digit: with a 1 typed before it, the second digit of 10 to 16."""
        both = self.typed + ch
        if self.typed and int(both) <= pal.MAX_BITS:
            bits, self.typed = int(both), ""
        elif ch == "0":
            self.typed = ""
            return
        else:
            bits = int(ch)
            self.typed = ch if ch == "1" else ""
        self.row = COLORS
        self.set(bits=bits, auto=False)

    def own_key(self, ev: Key) -> bool:
        ch = ev.char
        colors = self.colors_apply
        if len(ch) == 1 and ch.isdigit():
            if colors:
                self.type_digit(ch)
            return True
        self.typed = ""
        if ev.key in ("+", "=", "-"):
            if colors:
                self.row = COLORS
                self.step(-1 if ev.key == "-" else 1)
            return True
        if ch in ("a", "A"):
            if colors:
                self.row = COLORS
                self.set(auto=not self.auto)
            return True
        if ch == " ":                        # the row's box: on Colors, auto's
            row = self.rows[self.row]
            if row == "bits":
                self.set(auto=not self.auto)
            elif row != "size":
                self.step(1)
            return True
        return False

    def click(self, row: str, value) -> None:
        if row == "bits" and value == "auto":
            self.set(auto=not self.auto)
        elif row in ("bits", "size"):
            self.step(value)
        else:
            self.set(**{row: not self.values[row]})

    # -- drawing -----------------------------------------------------------------------------
    def paint_row(self, c, row: str, cx: int, ry: int, lit: bool) -> None:
        f = font()
        v = self.values
        gray = self.is_gray(row)
        if row == "size":
            minus, plus = (cx, ry, 7, CELL_H), (cx + SIZE_W, ry, 7, CELL_H)
            n = v["size"]
            shown = self.sizes[n].text() if self.sizes else ""
            step_marks(c, minus, plus, ry + TEXT_DY, shown, not gray and n > 0, not gray and n < len(self.sizes) - 1,
                       T.TEXT, T.DIM if gray else T.HOT if lit else T.FRONT)
            if not gray:
                self.cells[(row, -1)], self.cells[(row, 1)] = minus, plus
            return
        if row == "bits":
            bits, auto = v["bits"], v["auto"]
            minus, plus = (cx, ry, 7, CELL_H), (cx + 36, ry, 7, CELL_H)
            ax = cx + AUTO_X                             # auto's box, beside them
            if gray:
                step_marks(c, minus, plus, ry + TEXT_DY, count_text(bits), False, False, T.DIM, T.DIM)
                tick_box(c, ax, ry + 1, auto, T.DIM, T.DIM)
                c.text(ax + 10, ry + TEXT_DY, "auto", f, T.DIM)
                return
            step_marks(c, minus, plus, ry + TEXT_DY, count_text(bits), bits > pal.MIN_BITS, bits < pal.FULL,
                       T.TEXT, T.DIM if auto else T.HOT if lit else T.FRONT)    # the bits: gray while auto is ticked
            self.cells[(row, -1)], self.cells[(row, 1)] = minus, plus
            tick_box(c, ax, ry + 1, auto, T.HOT if lit else T.TEXT, T.HOT if lit else T.FRONT)
            label(c, ax + 10, ry + TEXT_DY, "&auto", T.TEXT if auto else T.DIM)
            self.cells[(row, "auto")] = (ax - 1, ry, 10 + text_w("auto"), CELL_H)
            return
        on = v[row]
        words = {"blend": "blend when shrinking", "gray": "instead of color", "dither": "Floyd-Steinberg"}[row]
        if gray:                             # nothing to tick: gray, and no click takes it
            tick_box(c, cx, ry + 1, on and row != "dither", T.DIM, T.DIM)
            c.text(cx + 10, ry + TEXT_DY, words, f, T.DIM)
            return
        tick_box(c, cx, ry + 1, on, T.HOT if lit else T.TEXT, T.HOT if lit else T.FRONT)
        c.text(cx + 10, ry + TEXT_DY, words, f, T.TEXT if on else T.DIM)
        self.cells[(row, 0)] = (cx - 1, ry, 10 + text_w(words), CELL_H)

    def below_text(self) -> str:
        """The line under the rows."""
        bits, gray = self.values["bits"], self.values["gray"]
        if self.sizes and self.sizes[self.values["size"]].kind == "fill" and self.trims:
            return "fill: " + self.trims
        if not self.colors_apply:
            return self.size_notes.get(self.values["size"], self.note)
        return self.auto_text(gray) if self.auto else colors_text(bits, gray)

    def paint(self, c, x: int, y: int, w: int, h: int) -> None:
        super().paint(c, x, y, w, h)
        if self.facts:
            c.text(x + PAD, y + TOP + TEXT_DY - 1, shortened(self.facts, self.width - 2 * PAD), font(), T.DIM)

    def paint_below(self, c, x: int, y: int) -> None:
        c.text(x + PAD, y + self.row_y(len(self.rows)), self.below_text(), font(), T.TEXT)


class GifSizeBox(PhotoBox):
    """The PICTURE box for an animated GIF larger than the slide: the Size
    row alone, with whole fractions of the GIF's size (pixels/incoming.py,
    `IncomingGif`). The line under the row says what was found."""
    ROWS = ["size"]
    help_name = "picker.gif_size"
    keys = [[("←→", "choose")], [("Enter", "ok"), ("Esc", "cancel"), HELP]]
