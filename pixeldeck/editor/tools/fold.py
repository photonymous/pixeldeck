"""Dragging Mirror's lines, with every tool that draws in pictures (the
Pencil, Floodfill, Select pixels): a line is grabbed where it crosses the
walls of the bitmap drawn in (`marks.fold_grab_at`), never inside it, where
those tools draw or choose. It moves
by half pixels, so it can fold between two pixels or through the middle of
one: zoomed in it follows the pointer, at 1x it moves half a pixel for each
pixel the pointer moves. A double-click on a line puts it back in the
middle, as Tools > Mirror > Center does. Where the lines are is the
picture's own (edit/folds.py): a drag is previewed as it goes and is one
undo step when the mouse button is released."""

from __future__ import annotations

from typing import Optional

from ...edit import folds
from ...pixels.events import LEFT
from .. import marks
from ..aim import Aim
from .drag import Drag


class FoldDrag(Drag):
    """A Mirror line dragged: it follows the pointer by half pixels."""

    def __init__(self, tool, ed, axis: str, obj):
        self.tool, self.axis, self.obj = tool, axis, obj   # the picture as the drag found it
        self.start = ed.canvas_at                       # the canvas point the drag started at
        fx, fy = folds.at(obj)
        self.at = fx if axis == "x" else fy             # the line then, in half pixels

    def move(self, ed, x, y):
        (cx, cy), axis = self.start, self.axis
        d = ed.canvas_at[0] - cx if axis == "x" else ed.canvas_at[1] - cy
        k = ed.view.k
        if d:
            self.tool.clicks.forget()            # a drag is not the first half of a double-click
        at = self.at + (d if k == 1 else round(2 * d / k))
        s = ed.session
        s.preview_slide(s.current.replace_obj(folds.with_fold(self.obj, axis, at)))   # kept inside the bitmap

    def up(self, ed, x, y):
        self.move(ed, x, y)
        ed.session.finish_preview()              # one undo step, if the line moved

    def cancel(self, ed):
        """Esc while a line is dragged: it goes back where it was."""
        ed.session.cancel_preview()

    def aim(self, ed, cx, cy):
        return fold_aim(ed, self.axis, cx, cy)


class DragsFold:
    def fold_at(self, ed, cx: int, cy: int) -> str:
        """The line canvas pixel (cx, cy) grabs: "x", "y" or ""."""
        lines = ed.mirror_lines()
        if lines is None:
            return ""
        return marks.fold_grab_at(ed.view, *lines, cx, cy)

    def fold_down(self, ed, ev) -> bool:
        """A left press on a line starts dragging it (a second one soon after
        puts it back in the middle). False if the press is not on one."""
        if ev.button != LEFT or ev.mods:
            return False
        axis = self.fold_at(ed, *ed.canvas_at)
        if not axis:
            return False
        obj = ed.session.current.find(ed.mirror_shown().id)
        if self.clicks.count(axis, ed.app.now) == 2:
            ed.change_mirror(folds.with_fold(obj, axis, None))
            return True
        self.drag = FoldDrag(self, ed, axis, obj)
        return True

    def fold_hover(self, ed, cx: int, cy: int) -> Optional[Aim]:
        """The pointer over a line: a short bar on the ants across the line
        (`marks.fold_grabber`); else None."""
        axis = self.fold_at(ed, cx, cy)
        return fold_aim(ed, axis, cx, cy) if axis else None


def fold_aim(ed, axis: str, cx: int, cy: int) -> Aim:
    """The pointer over the line along `axis`, or dragging it, at canvas
    pixel (cx, cy)."""
    kind = "fold_v" if axis == "x" else "fold_h"
    shown = ed.mirror_lines()
    if shown is None:
        return Aim(kind)
    box, (fx, fy) = shown[:2]
    v = ed.view
    lines = marks.fold_lines(fx, v.ox, v.k) if axis == "x" else marks.fold_lines(fy, v.oy, v.k)
    box = v.box(box)
    return Aim(kind, lambda c: marks.fold_grabber(c, axis, box, lines, (cx, cy)))
