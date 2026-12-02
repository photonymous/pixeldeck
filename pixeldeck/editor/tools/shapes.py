"""Line, Rectangle and Circle: drag from one corner (or end) to the other.
With Shift a rectangle is square, a circle is a true circle, and a line
keeps to the nearest of the eight directions.

When the drag ends, the new shape is selected and the Select tool becomes
active, so the shape can be resized, rotated and moved at once, exactly as
when it is clicked with the Select tool later. While one of these tools is
active, a press always starts a new shape: these tools never grab a
selected object."""

from __future__ import annotations

from ...doc.objects import Ellipse, Line, Rect
from ...pixels.geom import from_corners, squared, toward_eight
from ...ui.widgets import HELP
from .. import marks
from .base import Tool
from .drag import Drag


class ShapeDrag(Drag):
    """A line, rectangle or circle dragged out from `anchor`, previewed as
    it goes."""

    def __init__(self, tool, ed, x: int, y: int):
        self.tool = tool
        self.anchor = self.last = (x, y)
        self.preview(ed)

    def end(self, ed, x, y):
        """Where the drag ends for a pointer at (x, y): there, or where
        Shift keeps it."""
        return self.tool.constrain(self.anchor, (x, y)) if "shift" in ed.move_mods else (x, y)

    def preview(self, ed):
        s = ed.session
        self.obj = self.tool.make(ed, self.anchor, self.last, s.new_id())
        s.preview_slide(s.current.add(self.obj))

    def move(self, ed, x, y):
        self.last = self.end(ed, x, y)
        self.preview(ed)

    def up(self, ed, x, y):
        self.last = self.end(ed, x, y)
        if self.last == self.anchor:
            ed.session.cancel_preview()
            return
        self.preview(ed)
        # The new object is selected afterwards, and nothing else, and the
        # Select tool becomes active: the new shape has the same handles as
        # any object selected with the Select tool, and a right-click
        # anywhere in its bounding box opens its menu.
        ed.session.finish_preview({self.obj.id})
        ed.set_tool("select")

    def cancel(self, ed):
        ed.session.cancel_preview()

    def tag(self, ed, c):
        if self.last == self.anchor:
            return None
        _x, _y, w, h = self.obj.box()
        px, py = self.last
        cx, cy = ed.canvas_at
        return marks.corner_tag(c, cx, cy, f"{w}x{h}", px >= self.anchor[0], py >= self.anchor[1])


class DragShape(Tool):
    pointer_kind = "cross"

    def make(self, ed, a, b, new_id):
        raise NotImplementedError

    constrain = staticmethod(squared)        # what Shift does to the far corner

    def down(self, ed, x, y, ev):
        # A new shape is started: whatever was selected is deselected at
        # once, so that only the new shape shows as being worked on. A click
        # that draws nothing leaves nothing selected.
        ed.session.select(())
        self.drag = ShapeDrag(self, ed, x, y)


class LineTool(DragShape):
    name, label, shortcut = "line", "&Line", "L"
    readout, help = "LINE", "tool.line"
    makes = Line
    constrain = staticmethod(toward_eight)

    def make(self, ed, a, b, new_id):
        return Line(a[0], a[1], b[0], b[1], ed.session.style, new_id)


class RectTool(DragShape):
    name, label, shortcut = "rect", "&Rectangle", "R"
    readout, help = "RECTANGLE", "tool.rect"
    makes = Rect
    pointer_kind = "rect"

    def gesture_hints(self, ed):
        """While a rectangle is dragged: Shift makes it square."""
        return [[("Shift", "square"), HELP]] if self.busy else []

    def make(self, ed, a, b, new_id):
        return Rect(*from_corners(a, b), ed.session.style, new_id)


class CircleTool(DragShape):
    name, label, shortcut = "circle", "C&ircle", "I"
    readout, help = "CIRCLE", "tool.circle"
    makes = Ellipse
    pointer_kind = "circle"

    def make(self, ed, a, b, new_id):
        return Ellipse(*from_corners(a, b), ed.session.style, new_id)
