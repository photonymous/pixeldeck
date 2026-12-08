"""Grabbing the one selected object: by the Select tool, and by the
Polygon tool for the points and sides of a polygon gone into. One
implementation, so the selected object is grabbed, drawn and dragged the
same way whichever of the two tools is active. Line, Rectangle, Circle
and Polygon make the Select tool active when a shape is finished
(tools/shapes.py), so a new shape is adjusted with the Select tool.

What is grabbed (specification, section 5.4): its walls by its marching
ants, which resize it (tools/walls.py, `marks.grab_at`), and a polygon's or
a line's points and a polygon's sides on the outline itself
(editor/points.py). The ants win where they and the outline meet. Over a
part, and while it is dragged, the pointer is a grabber lying on that part
(`marks.grabber`, `marks.grab_slide_pixels`), and a tag by the pointer says
what the drag does: the size, the point, how far the side has moved.

A picture that keeps to whole multiples of its own size (a bitmap or a
GIF, unless Linear), or a text to whole scales (unless Soft), snaps to
them, so a short drag may change nothing. Its
walls still follow the pointer, the ants and the grabber on them, while
the picture shows the size it will snap to; a tag by the pointer gives the
scale the walls are at (`1.3x`, across and down at a corner); and the
status readout says INTEGER SCALING MODE. Ctrl frees it.

The rotation handle and moving the entire object belong to the Select
tool alone (tools/select.py)."""

from __future__ import annotations

from typing import NamedTuple, Optional

import math

from ...doc.objects.base import ORIGINAL_SIZE, QR, TEXT
from ...pixels.geom import along_one_axis, further_out, in_proportion, limited_sides, with_sides_crossed
from ...pixels.rotate import cos_sin
from ...pixels.surface import AROUND
from ...pixels.resample import LINEAR
from ...ui.widgets import HELP
from .. import marks, points
from ..aim import Aim
from ..outline import Walls, outline_of, walls_of
from .drag import Drag
from .walls import DragsWalls, walls_tag


class Part(NamedTuple):
    """What a press on the one selected object takes hold of, other than
    the whole of it."""
    kind: str             # "rotate": the rotation handle (Select only); "resize": walls; "point", "side"
    which: object = None  # for "resize" the walls ("n".."se"); for "point" and "side" its index


class PartDrag(Drag):
    """A part of the one selected object dragged: its walls (resizing it),
    a polygon's or a line's point, or a polygon's side."""

    def __init__(self, tool, part: Part, obj, x: int, y: int):
        self.tool, self.part, self.grabbed, self.start = tool, part, obj, (x, y)
        self.walls = part.which if part.kind == "resize" else ""
        self.moved = False              # has the pointer moved since the press?
        self.side_moved = (0, 0)        # how far a side has been moved
        self.free_walls = None          # where the walls are, while a picture snaps to whole multiples

    def move(self, ed, x, y):
        """The part dragged as far as slide pixel (x, y): previewed."""
        s = ed.session
        dx, dy = x - self.start[0], y - self.start[1]
        if dx or dy:
            self.moved = True
        obj, kind = self.grabbed, self.part.kind
        if kind == "resize":
            rotation = obj.rotation()
            own = obj.straight()                 # its own box: rotated, its walls are dragged along its own sides
            if rotation:
                dx, dy = along_own(dx, dy, rotation[0])
            dx, dy = limited_sides(own.box(), self.walls, dx, dy, AROUND)   # a wall stops half a slide off the slide
            if "shift" in ed.move_mods and len(self.walls) == 2:
                dx, dy = in_proportion(own.box(), self.walls, dx, dy)
            free = "ctrl" in ed.move_mods        # Ctrl frees a bitmap from whole multiples of its size, a text from whole scales
            new = resized(obj, self.walls, dx, dy, free)
            box = with_sides_crossed(own.box(), self.walls, dx, dy)[0]
            self.free_walls = (Walls(box, *rotation) if rotation else Walls(box)) \
                if snaps(obj) and not free and self.moved else None
        elif kind == "point":
            new = points.moved_point(obj, self.part.which, dx, dy)
        else:
            if "shift" in ed.move_mods:            # Shift keeps it to one axis, as a move does
                dx, dy = along_one_axis(dx, dy)
            self.side_moved = (dx, dy)
            new = points.moved_side(obj, self.part.which, dx, dy)
        if new is obj and (dx or dy) and kind != "resize":
            return                               # a picture's corners would make no convex outline: as the drag last left it
        if further_out(new.box(), obj.box(), AROUND):
            return                               # past the limit (a point, a side, a size it snapped to): as it was
        s.preview_slide(s.current.replace_obj(new))

    def up(self, ed, x, y):
        """The drag ends at slide pixel (x, y): one undo step, the object
        still selected. If the pointer never moved, nothing changes."""
        self.move(ed, x, y)
        s = ed.session
        if self.moved and s.preview is not None:
            if self.part.kind == "resize":
                ed.objects.remember_style(s.preview.slides[s.slide_no].find(self.grabbed.id))
            s.finish_preview(s.selection)
        else:
            s.cancel_preview()

    def tag(self, ed, c):
        """The tag by the pointer: the size, the point, how far the side
        has moved."""
        if not self.moved:
            return None
        objs = ed.session.selected()
        if not objs:
            return None
        cx, cy = ed.canvas_at
        kind = self.part.kind
        if kind == "resize" and self.free_walls is not None:
            return self.scale_tag(ed, c)
        if kind == "resize":
            _x, _y, w, h = objs[0].straight().box()      # its own size, rotated or not
            return walls_tag(ed, c, self.walls, w, h)
        if kind == "point":
            px, py = points.points_of(objs[0])[0][self.part.which]
            return marks.corner_tag(c, cx, cy, f"{px},{py}", True, True)
        return marks.corner_tag(c, cx, cy, "{:+d},{:+d}".format(*self.side_moved), True, True)

    def scale_tag(self, ed, c):
        """The scale the dragged walls are at, by the pointer: across for a
        side wall, down for a top or bottom one, both at a corner."""
        obj = self.grabbed
        fx, fy = obj.straight().resized(self.free_walls.box).own_scale()
        if obj.angle % 180 == 90:        # its own across is the screen's down
            fx, fy = fy, fx
        walls = self.walls
        parts = ([f"{fx:.1f}x"] if set(walls) & set("we") else []) + \
                ([f"{fy:.1f}x"] if set(walls) & set("ns") else [])
        return marks.scale_tag(c, *ed.canvas_at, " ".join(parts), "w" not in walls, "n" not in walls)

    def aim(self, ed, cx, cy):
        return self.tool.grab_aim(ed, self.part, cx, cy)


class GrabsSelected(DragsWalls):
    @property
    def grabbing(self) -> Optional[PartDrag]:
        """The part of the selected object being dragged, if one is."""
        return self.drag if isinstance(self.drag, PartDrag) else None

    def editing_points(self, ed):
        """The polygon whose points are grabbed, gone into (tools/polygon.py);
        None at the object level."""
        return None

    def selected_walls(self, ed) -> Optional[Walls]:
        """Where the one selected object's walls are (editor/outline.py);
        while a picture that snaps is resized, where they have been
        dragged. None with no walls to grab: several selected, a line, a
        polygon gone into."""
        objs = ed.session.selected()
        if len(objs) != 1 or self.editing_points(ed) is not None:
            return None
        g = self.grabbing
        if g and g.free_walls is not None:
            return g.free_walls
        return walls_of(objs[0])

    def walls_box(self, ed):
        w = self.selected_walls(ed)
        return w.box if w is not None else None

    def selected_outline(self, ed):
        """The one selected object's outline on the canvas, where its walls
        are now (`selected_walls`), or a line's; None for several."""
        objs = ed.session.selected()
        if len(objs) != 1:
            return None
        return outline_of(objs[0], ed.view, self.selected_walls(ed))

    def walls_at(self, ed, cx: int, cy: int) -> str:
        w = self.selected_walls(ed)
        return outline_of(None, ed.view, w).grab_at(cx, cy) if w is not None else ""

    def walls_aim(self, ed, walls: str, cx: int, cy: int) -> Aim:
        """The pointer over `walls`, or dragging them: a grabber on the
        outline, rotated with it if it is."""
        kind = marks.grab_pointer(walls)
        w = self.selected_walls(ed)
        if w is None:
            return Aim(kind)
        outline = outline_of(None, ed.view, w)
        return Aim(kind, lambda c: outline.grabber(c, kind, (cx, cy), ed.under))

    def dragged_walls(self, ed) -> Optional[Walls]:
        """Where the selection's outline runs now, when it is not on the
        object's own walls: a snapping picture's dragged walls."""
        g = self.grabbing
        return g.free_walls if g else None

    def readout_now(self, ed) -> Optional[str]:
        return "INTEGER SCALING MODE" if self.dragged_walls(ed) is not None else None

    def grab_part_at(self, ed, cx: int, cy: int) -> Optional[Part]:
        """The part of the one selected object at canvas pixel (cx, cy)
        that a press takes hold of: its walls (by their outline), a line's
        ends, or a polygon's points (by their handles) and sides once it is
        gone into; else None."""
        objs = ed.session.selected()
        if len(objs) != 1:
            return None
        walls = self.walls_at(ed, cx, cy)
        if walls:
            return Part("resize", walls)
        obj = objs[0]
        if (obj.EDITS_POINTS or obj.DISTORTS) and self.editing_points(ed) is not obj:
            return None                # a polygon not gone into, a picture without Distort on
        if self.editing_points(ed) is not obj:     # a line: its ends have no handles
            got = points.part_at(obj, *ed.view.to_slide(cx, cy))
            return Part(*got) if got else None
        centers = [ed.view.pt(*p) for p in obj.vertices()[0]]
        on = [i for i, (x, y) in enumerate(centers) if marks.on_handle(cx, cy, x, y)]
        if on:
            return Part("point", min(on, key=lambda i: max(abs(cx - centers[i][0]), abs(cy - centers[i][1]))))
        n = points.side_at(obj, *ed.view.to_slide(cx, cy))
        return Part("side", n) if n is not None else None

    def grab_down(self, ed, part: Part, x: int, y: int) -> None:
        """A press on `part` at slide pixel (x, y): its drag starts."""
        self.drag = PartDrag(self, part, ed.session.selected()[0], x, y)

    def gesture_hints(self, ed):
        return self.grab_hints(ed)

    def grab_hints(self, ed):
        """While a bitmap or GIF that keeps to whole multiples of its size,
        or a Hard text, is resized: Ctrl frees it. While a photo's corner is dragged, which
        keeps its shape: Ctrl stretches it."""
        g = self.grabbing
        if not (g and g.part.kind == "resize"):
            return []
        if g.grabbed.ANY_SIZE:          # a photo: its corner keeps its shape
            return [[("Ctrl", "stretch"), HELP]] if len(g.walls) == 2 else []
        return [[("Ctrl", "free resize"), HELP]] if snaps(g.grabbed) else []

    def grab_aim(self, ed, part: Part, cx: int, cy: int) -> Aim:
        """The pointer over `part`, or dragging it, at canvas (cx, cy): a
        grabber lying on the ants, or on a side or a line's end, lit."""
        if part.kind == "resize":
            return self.walls_aim(ed, part.which, cx, cy)
        objs = ed.session.selected()
        if len(objs) != 1 or (part.kind == "point" and self.editing_points(ed) is objs[0]):
            return Aim(part.kind)          # a point with a handle: the handle stays as it is
        lit = points.lit(objs[0], part, *ed.view.to_slide(cx, cy))
        if not lit:
            return Aim(part.kind)
        view, color = ed.view, outline_color(objs[0])
        return Aim(part.kind, lambda c: marks.grab_slide_pixels(c, view, lit, color))

    def grab_hover(self, ed, cx: int, cy: int) -> Optional[Aim]:
        """For the Polygon tool: the grabber if the pointer is over a point
        or side of the polygon gone into; else None (the tool's own
        pointer)."""
        part = self.grab_part_at(ed, cx, cy)
        return self.grab_aim(ed, part, cx, cy) if part is not None else None


def snaps(obj) -> bool:
    """Does it keep to whole multiples of its own size when resized by the
    mouse (a bitmap or a GIF that is not Linear), or to whole scales (a
    text that is not Soft)?"""
    if TEXT in obj.props():
        return not obj.smooth
    if obj.ANY_SIZE:              # a photo takes any size up to its own
        return False
    return bool({ORIGINAL_SIZE, QR} & obj.props()) and obj.interp != LINEAR and obj.quad is None


def outline_color(obj):
    """The color of the outline a point or side grabber lies on: the
    object's ink, or with no outline its fill."""
    st = obj.style
    if st is None:
        return (0, 0, 0)              # a picture's corner or side
    return st.ink if st.ink is not None else st.fill if st.fill is not None else (0, 0, 0)


def along_own(dx: int, dy: int, angle: int):
    """A drag of (dx, dy) on the slide, along the sides of a box rotated
    by `angle`: its own across and down, to the nearest pixel."""
    c, s = cos_sin(angle)
    return math.floor(dx * c + dy * s + 0.5), math.floor(-dx * s + dy * c + 0.5)


def resized(obj, handle: str, dx: int, dy: int, free: bool = False):
    """The object with a corner or side of its own box dragged by (dx, dy),
    along its own sides (`along_own`, for one rotated: `Obj.rotation`). The
    opposite corner or side stays where it is, even when the object cannot
    take exactly the size asked for (a Hard text snaps to whole scales, a
    bitmap to whole multiples of its own size, unless `free`). Dragged past
    the opposite side, a side carries on, and the object is mirrored there,
    as a reflection in that side (`with_sides_crossed`)."""
    rotation = obj.rotation()
    if rotation is None:
        return _resized_upright(obj, handle, dx, dy, free)
    a, cx, cy = rotation
    up = obj.straight()
    new = _resized_upright(up, handle, dx, dy, free)
    return obj if new is up else new.rotated_back(a, cx, cy)


def _resized_upright(obj, handle: str, dx: int, dy: int, free: bool):
    box, across, down = with_sides_crossed(obj.box(), handle, dx, dy)
    left, top, w, h = box
    right, bottom = left + w - 1, top + h - 1
    if across:                          # the side that stays is now on the other side of it
        handle = handle.translate(str.maketrans("we", "ew"))
    if down:
        handle = handle.translate(str.maketrans("ns", "sn"))
    new = obj.resized(box) if free else obj.resized_in_steps(box, handle)
    nx, ny, nw, nh = new.box()
    sx = (right - (nx + nw - 1)) if "w" in handle else (left - nx)
    sy = (bottom - (ny + nh - 1)) if "n" in handle else (top - ny)
    new = new.moved(sx, sy) if (sx or sy) else new
    if not (across or down):
        return new
    x, y, w, h = new.box()
    mx, my = x + w / 2, y + h / 2
    if across and down:
        flipped = new.rotated(180, mx, my)
    elif across:
        flipped = new.flipped(mx)
    else:
        flipped = new.rotated(180, mx, my, flip=True)
    return flipped.anchored_at(x, y)
