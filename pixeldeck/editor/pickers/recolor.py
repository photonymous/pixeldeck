"""The Replace color box (Object > Image > Replace color...): every pixel of
one color in the selected bitmaps, and in every frame of the selected GIFs,
made another color.

Two rows, From and To, each a color. Up and Down (or Tab) choose a row,
which is blue, F and T go to their own row, and Left and Right step its
color through the deck's swatch colors. C, Space or a click on its color
opens the color chooser over the box for it. From starts as the left
button's drawing color, and To as the right button's. A line under them
says how many pixels change.

Apply (A) makes the change one undo step, and the box stays open for the
next change. Apply is gray while there is nothing to change (`can_apply`).
Ctrl+Z undoes the last Apply.

The eyedropper and Preview (P) are the ones that the Draw outline box has
too (slidecolors.py). Enter applies the change, whether or not
Preview is checked, and closes the box. Esc closes the box without applying
the change. Changes that were already applied stay.
"""

from __future__ import annotations

from typing import Callable, Optional, Tuple

from ...edit import ops
from ...pixels.events import LEFT, Key, MouseDown
from ...pixels.geom import inside
from ...ui import theme as T
from ...ui.boxtext import CLOSE, HELP, OK_LINE, PAD, TEXT_DY, font, label, text_w
from .slidecolors import SlideColorsBox

ROWS = ("from", "to")
APPLY = "&Apply"
APPLIED_LINE = [OK_LINE[0], CLOSE, HELP]     # the last line of keys once a change was applied


class ReplaceColorBox(SlideColorsBox):
    help_name = "picker.recolor"
    help_title = title = "REPLACE COLOR"
    width = 128               # wide enough for a hex code with its alpha, and Preview beside it
    cells_x = 26
    below = 8                 # the line with the number of pixels that change
    labels = {"from": "&From", "to": "&To"}
    titles = {"from": "REPLACE THIS COLOR", "to": "WITH THIS COLOR"}
    keys = [[("↑↓", "row"), ("←→", "color"), ("Space", "open")], OK_LINE]

    def __init__(self, ed, old, new, at, count: Callable, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None):
        """`old`, `new`: the colors it starts with. `count(old)`: how many
        pixels have the color `old`."""
        self.count = count
        self.counted = {}         # the counts so far, by color, until the picture changes
        self.applied = []         # the colors (From, To) of each Apply that was not undone
        self.replaced = 0         # how many pixels the last Apply changed, until a color changes
        super().__init__(ed, at, ROWS, {"from": tuple(old), "to": tuple(new)}, 0, apply, done, cancel)

    def chosen(self) -> tuple:
        return (self.values["from"], self.values["to"])

    def set(self, **kw) -> None:
        before = self.chosen()
        super().set(**kw)
        if self.chosen() != before:
            self.replaced = 0

    # -- applying the change -----------------------------------------------------------------
    def pixels(self) -> int:
        """How many pixels have the From color."""
        old = self.values["from"]
        if old not in self.counted:
            self.counted[old] = self.count(old)
        return self.counted[old]

    def can_apply(self) -> bool:
        """Is there anything to change? From is in the picture, and To is
        another color. Transparent counts as one color."""
        old, new = self.chosen()
        return old != new and bool(old[3] or new[3]) and self.pixels() > 0

    def apply_change(self) -> None:
        """Apply: the change is one undo step. The box stays open with the
        same colors, and From is highlighted for the next change."""
        if not self.can_apply():
            return
        self.replaced = self.pixels()
        self._done(*self.chosen())
        self.applied.append(self.chosen())
        self.row = ROWS.index("from")
        self.picture_changed()

    def undo_apply(self) -> None:
        """Ctrl+Z: the last Apply is undone, and its colors are in the box
        again, so that Apply can repeat it. Preview is unchecked. Otherwise,
        the preview would show the same change again, and the undo would not
        be visible. Nothing from before the box opened is undone."""
        if not self.applied:
            return
        self.ed.step_history(redo=False)
        self.values = dict(zip(ROWS, self.applied.pop()))
        self.replaced = 0
        self.previewed = False
        self.picture_changed()

    def picture_changed(self) -> None:
        """After an Apply or its undo: the pixels are counted again, and the
        hint for Esc says whether Esc cancels everything or only closes."""
        self.counted = {}
        self.keys = [self.keys[0], APPLIED_LINE if self.applied else OK_LINE]
        self.changed()

    def ok(self) -> None:
        if self.can_apply():
            super().ok()
        else:
            self.cancel()

    # -- the eyedropper ----------------------------------------------------------------------
    def color_at(self, cx: int, cy: int) -> Optional[tuple]:
        """From takes the exact color of the selected picture's own pixel,
        fully transparent included, so that the color is always found in the
        picture. Anywhere else, and for To, it is the color that shows on
        the slide."""
        s = self.ed.session
        if ROWS[self.row] == "from" and not inside(self.box, cx, cy):
            color = ops.recolorable_pixel(s.current, s.selection, *self.ed.view.to_slide(cx, cy), self.ed.elapsed())
            if color is not None:
                return color
        return super().color_at(cx, cy)

    # -- keys and the mouse ------------------------------------------------------------------
    def key(self, ev: Key) -> None:
        if ev.ctrl and not ev.shift and ev.letter == "Z":
            self.undo_apply()
        else:
            super().key(ev)

    def own_key(self, ev: Key) -> bool:
        if ev.letter == "A":
            self.apply_change()
            return True
        return super().own_key(ev)

    def mouse(self, ev) -> None:
        if isinstance(ev, MouseDown) and ev.button == LEFT and inside(self.apply_button(), ev.x, ev.y):
            self.apply_change()
        else:
            super().mouse(ev)

    # -- drawing -----------------------------------------------------------------------------
    def apply_button(self) -> Tuple[int, int, int, int]:
        """The Apply button, under Preview and as wide, at the right end of
        the To row."""
        x, _y, w, h = self.preview_box()
        return x, self.box[1] + self.row_y(1), w, h

    def paint_below(self, c, x: int, y: int) -> None:
        n = self.pixels()
        said = (f"{self.replaced} replaced" if self.replaced else
                "no pixels" if n == 0 else "1 pixel" if n == 1 else f"{n} pixels")
        c.text(x + PAD, y + self.row_y(len(ROWS)) + 1, said, font(), T.DIM)
        super().paint_below(c, x, y)
        bx, by, bw, bh = self.apply_button()
        on = self.can_apply()
        c.frame(bx, by, bw, bh, T.EDGE if on else T.GRAYED)
        tx = bx + (bw - text_w(APPLY.replace("&", ""))) // 2
        label(c, tx, by + TEXT_DY, APPLY, T.TEXT if on else T.DIM, None if on else T.DIM)
