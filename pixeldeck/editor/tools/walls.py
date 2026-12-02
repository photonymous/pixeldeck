"""Grabbing a box by its walls, for the tools whose box resizes that way:
the Select tool (a selected object), the Pencil (the bitmap drawn in) and
the Marquee (its rectangle). A wall is grabbed by its marching ants and the
pixel just outside them, a corner by the ants nearest it (`marks.grab_at`).
Over them, and while they are dragged, the pointer is a grabber lying on
the ants (`marks.grabber`), and a tag by the pointer gives the box's size.

What a dragged wall does to the thing in the box is the tool's own: the
Pencil grows the canvas, the Marquee moves its rectangle's side, the Select
tool resizes the object (in whole steps, or in proportion)."""

from __future__ import annotations

from typing import Optional

from ...pixels.events import LEFT
from ...pixels.geom import Box, limited_sides, with_sides_moved
from ...pixels.surface import AROUND
from .. import marks
from ..aim import Aim
from .drag import Drag


class WallDrag(Drag):
    """A drag of a box's walls, from slide pixel `start` and the box then
    (slide pixels). What it does to the thing in the box is the tool's: a
    subclass beside the tool says."""

    def __init__(self, tool, walls: str, x: int, y: int, box: Box, button: int = LEFT):
        self.tool, self.walls, self.start, self.box, self.button = tool, walls, (x, y), box, button

    def moved(self, x: int, y: int) -> Box:
        """The box the drag started from, with the walls being dragged moved
        as far as the pointer, now at slide pixel (x, y)."""
        sx, sy = self.start
        dx, dy = limited_sides(self.box, self.walls, x - sx, y - sy, AROUND)   # no wall further than half a slide off
        return with_sides_moved(self.box, self.walls, dx, dy)

    def size_tag(self, ed, c, w: int, h: int):
        return walls_tag(ed, c, self.walls, w, h)

    def aim(self, ed, cx, cy):
        return self.tool.walls_aim(ed, self.walls, cx, cy)


class DragsWalls:
    def walls_box(self, ed) -> Optional[Box]:
        """The box (slide pixels) whose walls can be grabbed now, or are
        being dragged; None if there is none."""
        return None

    def walls_at(self, ed, cx: int, cy: int) -> str:
        """The walls canvas pixel (cx, cy) grabs, or ""."""
        box = self.walls_box(ed)
        return marks.grab_at(ed.view.box(box), cx, cy) if box is not None else ""

    def walls_aim(self, ed, walls: str, cx: int, cy: int) -> Aim:
        """The pointer over `walls`, or dragging them: a grabber on the ants."""
        kind = marks.grab_pointer(walls)
        box = self.walls_box(ed)
        if box is None:
            return Aim(kind)
        box = ed.view.box(box)
        return Aim(kind, lambda c: marks.grabber(c, kind, box, (cx, cy), ed.under))


def walls_tag(ed, c, walls: str, w: int, h: int):
    """The box's size by the pointer while `walls` are dragged, beyond the
    corner being dragged (a wall counts as right and down along it)."""
    return marks.corner_tag(c, *ed.canvas_at, f"{w}x{h}", "w" not in walls, "n" not in walls)
