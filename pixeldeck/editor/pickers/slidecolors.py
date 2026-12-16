"""What the Replace color and Draw outline boxes share: each row is a color,
the eyedropper picks colors from the slide, and a Preview check box says
whether the slide shows the change.

Left and Right step the blue row's color through the deck's swatch colors.
C, Space or a click on the color opens the color chooser over the box.

The eyedropper is active whenever the pointer is over the slide, outside
the box. A click there sets the color of the blue row (`color_at`).

Preview (P) shows the change on the slide. Each box always opens with the
same setting (`starts_previewed`).
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from ...doc.render import render_slide
from ...pixels.events import LEFT, Key, MouseDown
from ...pixels.geom import inside
from ...ui import theme as T
from ...ui.boxtext import PAD, TEXT_DY, label, text_w
from ...ui.parts import tick_box
from .color import color_over
from .rows import CELL_H, RowsBox
from .screen import color_tag, tag_spot, tag_w

PREVIEW = "&Preview"
PREVIEW_AT = 11            # the word, from the left edge of its check box


class SlideColorsBox(RowsBox):
    needs_pointer = True             # the eyedropper
    titles: Dict[str, str] = {}      # the color chooser's heading for each row
    starts_previewed = False         # is Preview checked when the box opens?

    def __init__(self, *args):
        self.previewed = self.starts_previewed
        super().__init__(*args)

    def changed(self) -> None:
        """The slide shows the change while Preview is checked, and is shown
        as it was otherwise."""
        if self.previewed:
            super().changed()
        else:
            self._cancel()

    def toggle_preview(self) -> None:
        self.previewed = not self.previewed
        self.changed()

    # -- the eyedropper ----------------------------------------------------------------------
    def color_at(self, cx: int, cy: int) -> Optional[tuple]:
        """The color that a click at canvas pixel (cx, cy) takes for the blue
        row: the color that shows on the slide without the preview. None in
        the box and where there is no pixel to take."""
        if inside(self.box, cx, cy):
            return None
        x, y = self.ed.view.to_slide(cx, cy)
        seen = render_slide(self.ed.session.current, self.ed.elapsed())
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
        self.row = self.rows.index(row)
        before = self.values[row]
        color_over(self, self.titles[row], before, lambda col: self.set(**{row: tuple(col)}),
                   lambda: self.set(**{row: before}))

    def step(self, by: int) -> None:
        self.step_color(self.rows[self.row], by)

    def own_key(self, ev: Key) -> bool:
        if ev.key == "Space" or ev.letter == "C":
            self.pick(self.rows[self.row])
        elif ev.letter == "P":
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
                self.set(**{self.rows[self.row]: color})
            else:
                super().mouse(ev)

    def click(self, row: str, n) -> None:
        self.pick(row)

    def name_reach(self) -> int:
        return self.width                    # anywhere along a row gives it the keys

    # -- drawing -----------------------------------------------------------------------------
    def preview_box(self) -> Tuple[int, int, int, int]:
        """The Preview check box and its word, at the right end of the first
        row."""
        x, y, w, _h = self.box
        wide = PREVIEW_AT + text_w(PREVIEW.replace("&", ""))
        return x + w - PAD - wide, y + self.row_y(0), wide, CELL_H

    def paint_row(self, c, row: str, cx: int, ry: int, lit: bool) -> None:
        self.color_cell(c, row, cx, ry, self.values[row])

    def paint_below(self, c, x: int, y: int) -> None:
        px, py, _w, _h = self.preview_box()
        tick_box(c, px, py + 1, self.previewed, T.TEXT, T.FRONT)
        label(c, px + PREVIEW_AT, py + TEXT_DY, PREVIEW, T.TEXT)

    def draw(self, c, ctx=None) -> None:
        """The box, and the tag with the color that a click takes."""
        super().draw(c, ctx)
        aimed = self.aimed()
        if aimed is not None:
            x, y, color = aimed
            color_tag(c, *tag_spot(x, y, tag_w(color)), color)
