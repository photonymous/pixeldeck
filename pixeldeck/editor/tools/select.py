"""Select: click to select, Shift+click to add or remove, drag to move, drag
the ants of the selection box to resize (a wall, or a corner by the ants
nearest it), drag the round handle to rotate (Shift: steps
of 15 degrees), drag a polygon's points and sides and a line's ends
(those three as every drawing tool does: tools/grab.py), drag on empty
slide for a selection box. Every kind of object is selected, resized and rotated alike. Shift held
during a drag keeps a move to one axis and a corner to the object's
proportions. A second
click on the same text, soon after the first and in the same place, starts
typing in it at the character clicked, and a third selects all of it; on a
GIF, it starts editing its frames.

Object > Transform > Distort (`distort`) goes into a picture's corners, as
the Polygon tool goes into a polygon's points: each corner is marked and
can be dragged by itself, and a side can be dragged with both of its
corners (tools/grab.py). The picture has no walls while this lasts. It
keeps its rotation handle, so that its angle and its corners can be
adjusted together, and a drag inside the picture still moves it. Esc,
selecting anything else, another tool or the 50% view ends it."""

from __future__ import annotations

import math
from typing import Dict, Optional

from ...edit.ops import reach
from ...pixels.geom import along_one_axis, from_corners, union
from .. import marks
from ..aim import Aim
from ...ui.widgets import HELP
from ..outline import PathOutline, outline_of
from .base import Tool
from .drag import Drag
from .grab import GrabsSelected, Part

HANDLE_REACH = 2          # the rotation handle can be grabbed this far from its center


class SelectDrag(Drag):
    """A drag of the Select tool's own, from slide pixel `start`: what is
    selected moved or rotated, or a box dragged to select what it encloses."""

    def __init__(self, x: int, y: int):
        self.start = self.last = (x, y)
        self.moved = False        # has the pointer moved since the press?

    def move(self, ed, x, y):
        self.last = (x, y)
        if (x, y) != self.start:
            self.moved = True
        self.moved_to(ed, x, y)

    def moved_to(self, ed, x: int, y: int) -> None:
        pass

    def up(self, ed, x, y):
        self.move(ed, x, y)
        s = ed.session
        if s.preview is not None:
            s.finish_preview(s.selection)

    def cancel(self, ed):
        ed.session.cancel_preview()

    def tag(self, ed, c):
        return self.moved_tag(ed, c) if self.moved else None

    def moved_tag(self, ed, c):
        return None


class MoveDrag(SelectDrag):
    """The objects selected, moved together."""

    def __init__(self, x: int, y: int, objs):
        super().__init__(x, y)
        self.original: Dict[int, object] = {o.id: o for o in objs}

    def moved_to(self, ed, x, y):
        s = ed.session
        dx, dy = x - self.start[0], y - self.start[1]
        if "shift" in ed.move_mods:
            dx, dy = along_one_axis(dx, dy)
        dx, dy = reach(self.original.values(), dx, dy)      # no further off the slide than half a slide
        slide = s.current
        for obj in self.original.values():
            slide = slide.replace_obj(obj.moved(dx, dy))
        s.preview_slide(slide)

    def moved_tag(self, ed, c):
        objs = ed.session.selected()
        if not objs:
            return None
        if len(objs) == 1:
            box = outline_of(objs[0], ed.view).bounds()
            pos = objs[0].origin()
        else:
            slide_box = union(o.box() for o in objs)
            box = ed.view.box(slide_box)
            pos = slide_box[:2]
        return marks.box_tag(c, box, f"{pos[0]},{pos[1]}")

    def aim(self, ed, cx, cy):
        return Aim("move")


class RotateDrag(SelectDrag):
    """The one selected object rotated by its round handle, about its
    pivot. The tag says how far it is rotated from never having been rotated
    (`Obj.angle_shown`), and Shift keeps that to steps of 15 degrees, so it
    is rotated back upright as easily as to any of them. The angle rotated by
    stays on the tool afterwards (`SelectTool.angle`)."""

    def __init__(self, tool, ed, x: int, y: int, obj):
        super().__init__(x, y)
        self.tool, self.obj, self.pivot = tool, obj, obj.pivot()
        self.base = obj.angle_shown()
        tool.angle = 0
        self.from_angle = self.pointer_angle(ed)

    def pointer_angle(self, ed) -> float:
        """Degrees, clockwise, from the rotation point to the pointer."""
        v = ed.view
        cx, cy = ed.canvas_at
        px, py = v.ox + (cx + 0.5) / v.k, v.oy + (cy + 0.5) / v.k
        return math.degrees(math.atan2(py - self.pivot[1], px - self.pivot[0]))

    def moved_to(self, ed, x, y):
        a = round(self.pointer_angle(ed) - self.from_angle) % 360
        if "shift" in ed.move_mods:
            a = (round((self.base + a) / 15) * 15 - self.base) % 360
        self.tool.angle = a
        self.moved = True
        s = ed.session
        s.preview_slide(s.current.replace_obj(self.obj.rotated(a, *self.pivot) if a else self.obj))

    def moved_tag(self, ed, c):
        return marks.corner_tag(c, *ed.canvas_at, f"ROTATE {(self.base + self.tool.angle) % 360}", True, True)

    def aim(self, ed, cx, cy):
        return Aim("rotate")


class BoxDrag(SelectDrag):
    """A box dragged on empty slide: what it encloses is selected, beside
    what was (`base`, with Shift)."""

    def __init__(self, x: int, y: int, base):
        super().__init__(x, y)
        self.base = set(base)

    def moved_to(self, ed, x, y):
        s = ed.session
        x0, y0, w, h = from_corners(self.start, (x, y))
        enclosed = set()
        for o in s.current.visible_objects():
            bx, by, bw, bh = o.box()
            if bw and x0 <= bx and y0 <= by and bx + bw <= x0 + w and by + bh <= y0 + h:
                enclosed.add(o.id)
        s.select(self.base | enclosed)

    def marks(self, ed, c):
        if self.moved:
            marks.ants(c, ed.view.box(from_corners(self.start, self.last)), marks.ants_phase(ed.app.now))
        return self.tag(ed, c)

    def moved_tag(self, ed, c):
        n = len(ed.session.selection)
        px, py = self.last
        return marks.corner_tag(c, *ed.canvas_at, f"{n} OBJECT" + ("" if n == 1 else "S"),
                                px >= self.start[0], py >= self.start[1])


class SelectTool(GrabsSelected, Tool):
    name, label, shortcut = "select", "&Select", "S"
    menu_label = "&Select objects"
    readout = "SELECT"
    pointer_kind = "arrow"
    shows_handles = True
    help = "tool.select"

    def __init__(self):
        super().__init__()
        self.angle = 0                       # what the last rotation by the round handle rotated to
        self.editing = None                  # the id of the picture being distorted, whose corners are grabbed

    def distort(self, ed, obj) -> None:
        """Distort is on for the picture `obj` (selected): its corners and
        sides are grabbed from now on."""
        self.cancel(ed)
        self.editing = obj.id

    def editing_points(self, ed):
        """The picture being distorted, while it is still the only object
        selected. The 50% view ends Distort: nothing is reshaped there."""
        if self.editing is None:
            return None
        objs = ed.session.selected()
        if len(objs) != 1 or objs[0].id != self.editing or not objs[0].DISTORTS or ed.view.half:
            self.editing = None
            return None
        return objs[0]

    def first_key(self, ed, ev) -> bool:
        if ev.key == "Esc" and not ev.mods and self.drag is None and self.editing_points(ed) is not None:
            self.editing = None              # out to the picture, still selected
            return True
        return super().first_key(ed, ev)

    def marks(self, ed, c):
        pic = self.editing_points(ed)
        if pic is not None:                  # its outline from corner to corner, and each corner marked
            pts = pic.vertices()[0]
            phase = marks.ants_phase(ed.app.now)
            for a, b in zip(pts, pts[1:] + pts[:1]):
                PathOutline(ed.view.pt(*a), ed.view.pt(*b)).draw(c, phase)
            for p in pts:
                marks.handle(c, *ed.view.pt(*p))
            marks.round_handle(c, *outline_of(pic, ed.view).handle_at())     # where it is without Distort
        return super().marks(ed, c)

    def hint(self, ed):
        """How Distort ends. The rings say what can be dragged."""
        if self.editing_points(ed) is None or self.drag is not None:
            return super().hint(ed)
        return [("Esc", "done"), HELP]

    def readout_now(self, ed):
        return "DISTORT" if self.editing_points(ed) is not None else super().readout_now(ed)

    def double_click(self, ed, obj, ev) -> bool:
        """Is this click the second of two on the same object? It is
        remembered either way, for the next."""
        if obj is None or ev.mods:
            self.clicks.forget()
            return False
        return self.clicks.count(obj.id, ed.app.now, ed.canvas_at) == 2    # a third click starts again

    def part_at(self, ed, x: int, y: int) -> Optional[Part]:
        """The part of the one selected object at canvas pixel (x, y): the
        rotation handle, or what every tool grabs (`grab_part_at`); else
        None."""
        objs = ed.session.selected()
        if len(objs) != 1 or ed.view.half:       # the 50% view is for arranging: nothing is resized or rotated there
            return None
        tx, ty = outline_of(objs[0], ed.view).handle_at()
        if abs(x - tx) <= HANDLE_REACH and abs(y - ty) <= HANDLE_REACH:
            return Part("rotate")
        return self.grab_part_at(ed, x, y)       # a picture being distorted: its corners and sides, no walls

    def down(self, ed, x, y, ev):
        s = ed.session
        under = ed.hit(x, y)
        if self.double_click(ed, under, ev) and ed.step_in(under, (x, y), ev, double=True):
            return                               # typed in, its frames or colors edited, drawn in: as Enter
        part = self.part_at(ed, *ed.canvas_at)
        if part is not None and part.kind != "rotate":   # with Shift too: it keeps a corner in proportion
            self.grab_down(ed, part, x, y)
            return
        if part is not None:
            self.drag = RotateDrag(self, ed, x, y, s.selected()[0])
            return
        obj = ed.hit(x, y)
        if obj is not None:
            if "shift" in ev.mods:
                s.select(s.selection ^ {obj.id})
                return
            if obj.id not in s.selection:
                s.select({obj.id})
            self.drag = MoveDrag(x, y, s.selected())
            return
        if "shift" not in ev.mods:
            s.select(())
        self.drag = BoxDrag(x, y, s.selection)

    def move(self, ed, x, y):
        if self.drag is not None and (x, y) != self.drag.start:
            self.clicks.forget()             # a drag is not the first half of a double-click
        super().move(ed, x, y)

    def part_aim(self, ed, part: Part, x: int, y: int) -> Aim:
        """The pointer over the part `part` at canvas (x, y)."""
        return Aim("rotate") if part.kind == "rotate" else self.grab_aim(ed, part, x, y)

    def hover(self, ed, x, y):
        part = self.part_at(ed, x, y)
        if part is not None:
            return self.part_aim(ed, part, x, y)
        obj = ed.hit(*ed.view.to_slide(x, y))
        if obj is not None:
            return Aim("move", target=obj)       # a drag here moves it (selecting it first)
        return Aim("arrow")
