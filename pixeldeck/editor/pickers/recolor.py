"""The Replace color box (Object > Image > Replace color...): every pixel of
one color in the selected bitmaps, and in every frame of the selected GIFs,
made another color.

Two rows, From and To, each a color. Up and Down (or Tab) choose a row,
which is blue, F and T go to their own row, and Left and Right step its
color through the deck's swatch colors. C, Space or a click on its color
opens the color chooser over the box for it. From starts as the left
button's drawing color, and To as the right button's. A line under them
says how many pixels change.

The eyedropper is active whenever the pointer is over the slide, outside
the box. A click there sets the color of the blue row (`color_at`).

Preview (P) shows the change on the slide. The app remembers whether it is
checked until the program quits. Enter keeps the change as one step,
whether or not Preview is checked; Esc puts everything back.
"""

from __future__ import annotations

from typing import Callable, Optional, Tuple

from ...doc.render import render_slide
from ...edit import ops
from ...pixels.events import LEFT, Key, MouseDown
from ...pixels.geom import inside
from ...ui import theme as T
from ...ui.boxtext import OK_LINE, PAD, font, label, text_w
from ...ui.parts import tick_box
from .color import color_over
from .rows import CELL_H, RowsBox
from .screen import color_tag, tag_spot, tag_w

ROWS = ("from", "to")
TITLES = {"from": "REPLACE THIS COLOR", "to": "WITH THIS COLOR"}
PREVIEW = "&Preview"
PREVIEW_AT = 11            # the word, from the left edge of its check box


class ReplaceColorBox(RowsBox):
    help_name = "picker.recolor"
    help_title = title = "REPLACE COLOR"
    width = 118               # wide enough for its line of hints
    cells_x = 26
    below = 10                # the line with the number of pixels that change, and Preview
    needs_pointer = True      # the eyedropper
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

    def changed(self) -> None:
        """The slide shows the change while Preview is checked, and is shown
        as it was otherwise."""
        if self.ed.app.previews_recolor:
            super().changed()
        else:
            self._cancel()

    def toggle_preview(self) -> None:
        self.ed.app.previews_recolor = not self.ed.app.previews_recolor
        self.changed()

    # -- the eyedropper ----------------------------------------------------------------------
    def color_at(self, cx: int, cy: int) -> Optional[tuple]:
        """The color that a click at canvas pixel (cx, cy) takes for the blue
        row, read from the slide without the preview. From takes the exact
        color of the selected picture's own pixel, fully transparent
        included, so that the color is always found in the picture. Anywhere
        else, and for To, it is the color that shows on the slide. None in
        the box and where there is no pixel to take."""
        if inside(self.box, cx, cy):
            return None
        s, elapsed = self.ed.session, self.ed.elapsed()
        x, y = self.ed.view.to_slide(cx, cy)
        if ROWS[self.row] == "from":
            color = ops.recolorable_pixel(s.current, s.selection, x, y, elapsed)
            if color is not None:
                return color
        seen = render_slide(s.current, elapsed)
        return tuple(seen.get(x, y)[:3]) + (255,) if 0 <= x < seen.w and 0 <= y < seen.h else None

    def aimed(self) -> Optional[Tuple[int, int, tuple]]:
        """The pointer's canvas pixel and the color that a click there takes,
        while the eyedropper is active."""
        app = self.ed.app
        if not app.pointer_shows() or self.grab is not None or app.stack.top is not self:
            return None
        color = self.color_at(*app.pointer_pos)
        return app.pointer_pos + (color,) if color is not None else None

    @property
    def pointer(self) -> Optional[str]:
        return "dropper" if self.aimed() is not None else super().pointer

    # -- keys and the mouse ------------------------------------------------------------------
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
        elif k == "P":
            self.toggle_preview()
        else:
            return False
        return True

    def mouse(self, ev) -> None:
        if not (isinstance(ev, MouseDown) and ev.button == LEFT):
            super().mouse(ev)
        elif inside(self.preview_box(), ev.x, ev.y):
            self.toggle_preview()
        else:
            color = self.color_at(ev.x, ev.y)
            if color is not None:
                self.set(**{ROWS[self.row]: color})
            else:
                super().mouse(ev)

    def click(self, row: str, n) -> None:
        self.pick(row)

    def name_reach(self) -> int:
        return self.width                    # anywhere along a row gives it the keys

    # -- drawing -----------------------------------------------------------------------------
    def preview_box(self) -> Tuple[int, int, int, int]:
        """The Preview check box and its word, at the right of the line under
        the rows."""
        x, y, w, _h = self.box
        wide = PREVIEW_AT + text_w(PREVIEW.replace("&", ""))
        return x + w - PAD - wide, y + self.row_y(len(ROWS)), wide, CELL_H

    def paint_row(self, c, row: str, cx: int, ry: int, lit: bool) -> None:
        self.color_cell(c, row, cx, ry, self.values[row])

    def paint_below(self, c, x: int, y: int) -> None:
        n = self.count(*self.chosen())
        said = "no pixels" if n == 0 else "1 pixel" if n == 1 else f"{n} pixels"
        px, py, _w, _h = self.preview_box()
        c.text(x + PAD, py + 2, said, font(), T.DIM)
        tick_box(c, px, py + 1, self.ed.app.previews_recolor, T.TEXT, T.FRONT)
        label(c, px + PREVIEW_AT, py + 2, PREVIEW, T.TEXT)

    def draw(self, c, ctx=None) -> None:
        """The box, and the tag with the color that a click takes."""
        super().draw(c, ctx)
        aimed = self.aimed()
        if aimed is not None:
            x, y, color = aimed
            color_tag(c, *tag_spot(x, y, tag_w(color)), color)
