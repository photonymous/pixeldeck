"""Polygon: click each point; the next side follows the mouse. Enter closes
it, and so does a click on the first point or a double-click; with the
pointer on the first point, the side being placed goes to it; Shift+Enter
ends it open, as a line of several segments; Esc cancels it. Each point is
a step of its own: Ctrl+Z (or Backspace) takes the last one back, Ctrl+Y
puts it back, and with no points left Ctrl+Z undoes in the deck as ever.
The finished polygon is one step of the deck. With Shift the
next point keeps to the nearest of the eight directions from the last.

When the polygon is finished, it is selected and the Select tool becomes
active, as with the other shape tools (tools/shapes.py). Its points and
sides are the next level in, as a text object's characters are: Enter, a
double-click or the Enter mark goes in (`edit`), with this tool active.
This tool then grabs the polygon's points and sides, each one marked
(tools/grab.py). Del removes the point under the pointer, and + adds a
point on the side under the pointer. Esc goes back out to the polygon,
with the Select tool. A click anywhere else ends the editing and starts a
new polygon. At the object level this tool grabs nothing: a press always
places a point. The first point of a new polygon deselects whatever was
selected."""

from __future__ import annotations

from dataclasses import replace

from ...doc.objects import Polygon
from ...pixels import shapes
from ...pixels.events import LEFT
from ...pixels.geom import toward_eight
from ...ui.widgets import HELP
from .. import marks, points
from ..aim import Aim
from .base import Tool
from .grab import GrabsSelected


class PolygonTool(GrabsSelected, Tool):
    name, label, shortcut = "polygon", "Poly&gon", "G"
    readout, help = "POLYGON", "tool.polygon"
    makes = Polygon
    pointer_kind = "polygon"

    @property
    def busy(self) -> bool:
        """A part of the selected one dragged, or points placed."""
        return self.drag is not None or bool(self.points)

    def readout_now(self, ed):
        """POLYGON 3 PTS while points are placed; while the selected one is
        adjusted, what it is, as with the Select tool."""
        return self.status(ed) if self.points else super().readout_now(ed)

    def __init__(self):
        super().__init__()
        self.editing = None            # the id of the polygon gone into, whose points are grabbed
        self.points = []
        self.undone = []               # points taken back by undo, the last taken first to come back
        self.mouse = None
        self.closing = False           # the pointer is on the first point: a click closes

    def place(self, ed, x, y):
        """Where a point goes for a pointer at (x, y): there, or with Shift
        on the nearest of the eight directions from the point before."""
        if self.points and "shift" in ed.move_mods:
            return toward_eight(self.points[-1], (x, y))
        return (x, y)

    def edit(self, ed, obj) -> None:
        """Into the polygon `obj` (selected): its points and sides are
        grabbed from now on."""
        self.cancel(ed)
        self.editing = obj.id

    def editing_points(self, ed):
        """The polygon gone into, while it is still the one selected."""
        if self.editing is None:
            return None
        objs = ed.session.selected()
        if len(objs) != 1 or objs[0].id != self.editing or not objs[0].EDITS_POINTS:
            self.editing = None
            return None
        return objs[0]

    def grab_part_at(self, ed, cx, cy):
        """Only the points and sides of the polygon gone into. At the object
        level this tool grabs nothing, so a press places a point."""
        if self.editing_points(ed) is None:
            return None
        return super().grab_part_at(ed, cx, cy)

    def point_under(self, ed):
        """The index of the point of the polygon gone into whose handle the
        pointer is on, or None."""
        part = self.grab_part_at(ed, *ed.canvas_at)
        return part.which if part is not None and part.kind == "point" else None

    def side_under(self, ed):
        """The index of the side of the polygon gone into that the pointer
        is on (its grabber showing), or None."""
        part = self.grab_part_at(ed, *ed.canvas_at)
        return part.which if part is not None and part.kind == "side" else None

    def add_point(self, ed) -> None:
        """+ (or =) on a side: a new point on it, on the pixel of the side
        under the pointer, so the polygon looks just as it did, and the
        pointer is on the new point, to be dragged or removed. One undo step."""
        poly, n = self.editing_points(ed), self.side_under(ed)
        if n is None:
            return
        pts, closed = poly.vertices()
        a, b = points.sides(pts, closed)[n]
        x, y = ed.view.to_slide(*ed.canvas_at)
        path = [p for p in shapes.line_points(*pts[a], *pts[b]) if p not in (tuple(pts[a]), tuple(pts[b]))]
        if not path:
            return
        at = min(path, key=lambda p: max(abs(p[0] - x), abs(p[1] - y)))
        s = ed.session
        s.commit_slide(s.current.replace_obj(poly.with_point_added(a + 1, at)), {poly.id})

    def remove_point(self, ed) -> None:
        """Del on a point: it goes, the sides either side of it joined by
        one, as one undo step. A polygon keeps three points at least, an
        open one two; a side is never removed."""
        poly, i = self.editing_points(ed), self.point_under(ed)
        if i is None:
            return
        pts, closed = poly.vertices()
        if len(pts) <= (3 if closed else 2):
            return
        s = ed.session
        own = list(poly.points)
        del own[i]                              # its own points: the others stay exactly where they are
        s.commit_slide(s.current.replace_obj(replace(poly, points=tuple(own))), {poly.id})

    def down(self, ed, x, y, ev):
        part = self.grab_part_at(ed, *ed.canvas_at) if not self.points and ev.button == LEFT else None
        if part is not None:              # a point or side of the polygon gone into
            self.grab_down(ed, part, x, y)
            return
        self.editing = None                # a click anywhere else ends it, and starts a polygon
        self.click(ed, x, y)

    def on_first(self, ed) -> bool:
        """Whether the pointer is on the handle of the first point of a
        polygon that can be closed (two points or more)."""
        return len(self.points) >= 2 and marks.on_handle(*ed.canvas_at, *ed.view.pt(*self.points[0]))

    def click(self, ed, x, y):
        again = self.clicks.count(None, ed.app.now, ed.canvas_at, most=None) > 1
        if len(self.points) >= 2:
            # A second click in the same place, or a click on the first
            # point, closes it without adding a point.
            on_first = self.on_first(ed)
            if on_first or again:
                self.finish(ed)
                return
        if not self.points:
            # The first point of a new polygon: what was selected (the
            # polygon drawn before it, say) is deselected at once, so that
            # only the new one shows as being worked on.
            ed.session.select(())
        self.mouse = self.place(ed, x, y)
        self.points.append(self.mouse)
        self.undone = []                   # a new point: what was taken back is gone for good

    def move(self, ed, x, y):
        if self.drag is not None:
            super().move(ed, x, y)
            return
        self.mouse = self.place(ed, x, y)
        self.closing = self.on_first(ed)

    def first_key(self, ed, ev):
        if not self.points and self.editing_points(ed) is not None and self.drag is None \
                and (ev.char or "") in "+=" and ev.char and not ev.ctrl:
            self.add_point(ed)                  # on a side: a point there
            return True
        if not self.points and self.editing_points(ed) is not None and self.drag is None and not ev.mods:
            if ev.key == "Esc":                 # out to the polygon, with the Select tool
                self.editing = None
                ed.set_tool("select")
                return True
            if ev.key in ("Del", "Backspace"):  # the point under the pointer goes, if one is
                self.remove_point(ed)
                return True
            return ev.key == "Enter"            # in already: nothing
        if not self.points:
            return False
        name = ed.key_action(ev)
        if name is not None and (name.startswith("tool.") or name in ("slide.next", "slide.previous")):
            self.interrupt(ed)                         # then the key does what it always does
            return False
        if ev.key == "Enter":
            self.finish(ed, closed=not ev.shift)       # Shift+Enter: left open
            return True
        if ev.key == "Esc":
            self.cancel(ed)
            return True
        if ev.key == "Backspace":
            self.undo_redo(ed, redo=False)
            return True
        return False

    def undo_redo(self, ed, redo):
        """While points are placed, each is one step: undo takes the last
        back, redo puts back the last taken. Taking back the first ends the
        polygon; Ctrl+Y just after still brings it back. While points are
        placed, a redo with nothing to put back does nothing (the deck's
        redo would drop them)."""
        if redo:
            if not self.undone:
                return bool(self.points)
            self.points.append(self.undone.pop())
            return True
        if not self.points:
            self.undone = []                   # the deck's history from here
            return False
        self.undone.append(self.points.pop())
        if not self.points:
            self.clicks.forget()
        return True

    def finish(self, ed, closed: bool = True):
        """Closed, it is a polygon; open, a line of several segments, which
        has no fill."""
        s = ed.session
        pts = self.points
        self.points, self.undone = [], []
        self.clicks.forget()
        self.closing = False
        if len(set(pts)) < 2:
            return
        style = s.style if closed else s.style.with_(fill=None, fill2=None)
        obj = Polygon(tuple(pts), style, closed, s.new_id())
        s.commit_slide(s.current.add(obj), {obj.id})      # the new polygon is selected (see ShapeDrag.up)
        ed.set_tool("select")

    def interrupt(self, ed):
        """A tool key, PgDn, PgUp or a right-click while points are placed: the
        polygon is finished as an open polygon, as Shift+Enter finishes it.
        A polygon with a single point is discarded (`finish`)."""
        if self.drag is None and self.points:
            self.finish(ed, closed=False)
        else:
            super().interrupt(ed)

    def placing_points(self) -> bool:
        return self.drag is None and bool(self.points)

    def cancel(self, ed):
        if self.drag is not None:
            super().cancel(ed)
            return
        self.points, self.undone = [], []
        self.clicks.forget()
        self.closing = False

    def slide_marks(self, ed, c):
        if not self.points:
            return
        # The side being placed follows the mouse, drawn like the sides already
        # placed. The arrowheads come when it is finished: where they go
        # depends on whether it is closed. On the first point, a click
        # closes it: the side goes there, and it is shown closed.
        style = ed.session.style.with_(fill=None, arrow_start=False, arrow_end=False)
        if self.closing and len(self.points) >= 2:
            Polygon(tuple(self.points), style, closed=True).raster().apply(c)
            return
        pts = self.points + ([self.mouse] if self.mouse is not None else [])
        Polygon(tuple(pts), style, closed=False).raster().apply(c)

    def marks(self, ed, c):
        editing = self.editing_points(ed)
        if editing is not None and not self.points:     # gone into: each of its points marked
            for px, py in editing.vertices()[0]:
                marks.handle(c, *ed.view.pt(px, py))
        if self.drag is not None:
            return self.tag(ed, c)
        for px, py in self.points:
            marks.handle(c, *ed.view.pt(px, py))

    def hover(self, ed, x, y):
        if self.points:
            return Aim(self.pointer_kind)
        return self.grab_hover(ed, x, y) or Aim(self.pointer_kind)

    def hint(self, ed):
        if not self.points and self.editing_points(ed) is not None:
            if self.point_under(ed) is not None:
                return [("Drag", "move point"), ("Del", "remove point"), ("Esc", "done"), HELP]
            if self.side_under(ed) is not None:
                return [("Drag", "move side"), ("+", "add point"), ("Esc", "done"), HELP]
            return [("Drag", "move point or side"), ("Esc", "done"), HELP]
        if self.points:
            if self.closing and len(self.points) >= 2:
                return [("Click", "close"), ("Shift+Enter", "open"), ("Esc", "cancel"), HELP]
            return [("Enter", "close"), ("Shift+Enter", "open"), ("Esc", "cancel"), HELP]
        return None

    def status(self, ed):
        if self.points:
            return f"POLYGON {len(self.points)} PTS"
        return self.readout
