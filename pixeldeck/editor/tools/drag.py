"""What the mouse is in the middle of: a drag, from a press to the release
of the button that pressed. A tool holds the one under way (`Tool.drag`),
and its moves, its release, Esc, the tag that measures it and the pointer
while it lasts go to it: a tool's own `down` only decides which drag a
press starts (tools/base.py). Each kind of drag is one small class beside
the tool or the sub-gesture it belongs to: a Mirror line (tools/fold.py),
a box's walls (tools/walls.py), a part of the selected object
(tools/grab.py), a stroke, a shape being drawn, chosen pixels or the
region alone moved (tools/marquee.py)."""

from __future__ import annotations

from typing import Optional

from ...pixels.events import LEFT
from ..aim import Aim


class Drag:
    button = LEFT             # the button that started it: only its release ends it
    walls = ""                # the walls it drags, if any ("n".."se", tools/walls.py)

    def move(self, ed, x: int, y: int) -> None:
        """The pointer is at slide pixel (x, y)."""

    def up(self, ed, x: int, y: int) -> None:
        """The button is let go at slide pixel (x, y). The drag is over
        already (`Tool.drag` is None), so it may start another."""

    def cancel(self, ed) -> None:
        """Given up (Esc, another tool, a menu): what it changed goes back."""
        ed.session.cancel_preview()

    def marks(self, ed, c):
        """Drawn on the canvas while it lasts, the tag last; returns the
        tag's box."""
        return self.tag(ed, c)

    def tag(self, ed, c):
        """The tag by the pointer that measures it, drawn on the canvas;
        returns its box (the hint line keeps clear of it), or None."""
        return None

    def aim(self, ed, cx: int, cy: int) -> Optional[Aim]:
        """The pointer while it lasts, at canvas pixel (cx, cy); None for
        the tool's own."""
        return None
