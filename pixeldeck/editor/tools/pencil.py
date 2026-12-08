"""Pencil: freehand. + and - change the tip size.

The left button draws in the foreground color, the right button in the
background color; in pencil mode the right button draws and does not open
the right-click menu. A fully see-through color clears pixels.

Strokes go into the selected bitmap (any bitmap: a sketch, an imported
PNG, a paste); with none selected a stroke starts a new sketch, which is then
selected so the next stroke joins it. Tools > New sketch (N) starts a fresh
one. Each stroke is one undo step.

With the 1x1 tip a stroke leaves out the doubled corner pixels that make a
curve look like a staircase (shapes.pixel_perfect).

While Select pixels has chosen pixels in the bitmap, a stroke changes only
them (Editor.drawing_clip); Esc lets them go.

Ctrl+click takes the color under the pointer for that button
(Editor.take_color), and draws nothing.

Shift+click draws a straight line from where the last stroke in this sketch
ended to the click, with the same tip and that button's color; with no
stroke before it, a dot. While Shift is held with the mouse, before the
click, the line is shown in the left button's color as the click would draw
it (`PencilTool.line_preview`), but it is not drawn.

The bitmap being drawn in shows its marching ants but no handles (those
belong to the Select tool). Its walls, where the ants run, can be dragged
with the left button: that makes its canvas bigger or smaller on that side,
clear where it grows and cut off where it shrinks, and never stretches it. A
corner moves two walls. A click on a wall without moving still draws a dot.

While the pencil is the tool and one bitmap is selected, the bitmap is
shown pixel for pixel and upright (as rotated text is while typed in), so
strokes land where they are aimed; it goes back to how it is shown when
another tool or another selection is chosen. A box in the corner says so
(EDITING 1:1, Esc:done). Every stroke is kept as one undo step; Esc ends
the drawing, for any bitmap, and leaves it selected with the Select tool
(Editor.step_out), and Enter goes back in with the tool that drew last.
"""

from __future__ import annotations

from dataclasses import replace

from ...doc.objects import Bitmap, new_sketch
from ...doc.objects.base import PIXELS
from ...doc.objects.rotatable import regrown, regrown_quad
from ...pixels.events import LEFT
from ...pixels import shapes
from ...ui import theme as T
from ...ui.widgets import HELP
from ..aim import Aim
from ..editing import PictureEditing
from .base import Tool, tip_key, tip_size
from .drag import Drag
from .fold import DragsFold
from .walls import DragsWalls, WallDrag


def shown_as_before(up: Bitmap, shown: Bitmap) -> Bitmap:
    """The upright bitmap `up` (after strokes) as it is kept: stretched,
    mirrored, rotated and distorted like `shown`, the bitmap drawing began with, its
    old pixels staying where they were on the slide, wherever its walls
    went (`rotatable.regrown`)."""
    if shown.as_drawn:
        return up
    x, y, w, h, pin = regrown(shown, (up.x, up.y), (up.src_w, up.src_h))
    return replace(up, x=x, y=y, w=w, h=h, angle=shown.angle, flip=shown.flip, pin=pin,
                   quad=regrown_quad(shown, (up.x, up.y), (up.src_w, up.src_h)))


class Sketching(PictureEditing):
    """A bitmap being drawn in (editor/editing.py). It is the session's
    working object (edit/session.py): shown upright and pixel for pixel,
    kept as it was shown before, with every stroke one undo step. It
    answers what a GIF's editing does (editor/gifedit.py), so that the
    tools that work in either need not know which it is."""

    def __init__(self, ed, obj: Bitmap):
        super().__init__(ed, obj)
        # Is the bitmap shown differently while drawn in (it was stretched,
        # mirrored or rotated)?
        self.one_to_one = not obj.as_drawn
        ed.session.begin_working(obj, Bitmap.upright, shown_as_before)

    def note(self):
        return "EDITING 1:1" if self.one_to_one else None

    def stroke(self) -> None:
        """The stroke being previewed is done: one undo step."""
        self.ed.session.finish_preview({self.id})

    def finish(self) -> None:
        """Back to the bitmap as it is kept."""
        self.ed.session.end_working()


def stroke_mask(ed, points) -> set:
    """The slide pixels of a stroke through `points`, with the current tip."""
    path = shapes.polyline_points(points) if len(points) > 1 else [points[0]]
    d = tip_size(ed.session.tip)
    if d == 1:
        path = shapes.pixel_perfect(path)      # 1 pixel wide: no doubled corners
    return shapes.stroke_mask(path, d, square=True)


def stroked_into(ed, base, points, color):
    """The bitmap `base` with a stroke through `points` painted in `color`,
    mirrored or wrapped as Mirror and Tiled say, and only in the pixels
    chosen with Select pixels, if any."""
    pts = ed.aided(stroke_mask(ed, points), base)
    clip = ed.drawing_clip()
    if clip is not None:                       # pixels chosen: only they are drawn in
        pts = {p for p in pts if clip.has(*p)}
    return base.painted(pts, color)


class Stroke(Drag):
    """A stroke of the Pencil, previewed as it goes: into the selected
    bitmap (`base`), or a new sketch. With `straight` it starts where the
    last stroke in that bitmap ended."""

    def __init__(self, tool, ed, x: int, y: int, button: int, straight: bool = False):
        self.tool, self.button = tool, button
        pic = ed.session.selected_one(PIXELS)
        self.base = None          # the bitmap this stroke goes into, if any
        if pic is not None:
            sk = ed.sketching
            if sk is None or sk.id != pic.id:
                ed.finish_sketching()
                ed.sketching = Sketching(ed, pic)
            self.base = ed.session.selected()[0]       # its upright version
        self.points = [(x, y)]
        ended = tool.ended
        if straight and ended is not None and self.base is not None and ended[0] == self.base.id:
            self.points.insert(0, ended[1])            # a straight line from the last stroke's end
        self.preview(ed)

    def color(self, ed):
        ink = ed.session.drawing_color(self.button)
        return tuple(ink) if ink is not None else T.INK

    def stroked(self, ed):
        s = ed.session
        if self.base is not None:
            return stroked_into(ed, self.base, self.points, self.color(ed))
        mask = stroke_mask(ed, self.points)
        # A new sketch takes its id each time it is previewed, and again
        # when the stroke is kept. It never takes its id when the button is
        # pressed: another object could take the same id before the button
        # is released, and a deck in which two objects have the same id
        # cannot be opened again.
        return new_sketch(mask, self.color(ed), s.new_id())

    def preview(self, ed):
        s = ed.session
        obj = self.stroked(ed)
        if obj is None:
            return
        slide = s.current
        s.preview_slide(slide.replace_obj(obj) if self.base is not None else slide.add(obj))

    def move(self, ed, x, y):
        if (x, y) != self.points[-1]:
            self.points.append((x, y))
            self.preview(ed)

    def up(self, ed, x, y):
        self.move(ed, x, y)
        self.done(ed)

    def done(self, ed):
        """The stroke is kept: one undo step."""
        s = ed.session
        if s.preview is None:
            return
        if self.base is not None and ed.sketching is not None:
            self.tool.ended = (self.base.id, self.points[-1])
            ed.sketching.stroke()
            return
        obj = self.stroked(ed)
        self.tool.ended = (obj.id, self.points[-1]) if obj is not None else None
        if obj is not None:
            s.preview_slide(s.current.add(obj))    # the sketch with its current id, which is the id that is kept
        # Selected, so the next stroke joins it.
        s.finish_preview(selection={obj.id} if obj is not None else None)

    def cancel(self, ed):
        ed.session.cancel_preview()


class CanvasDrag(WallDrag):
    """The walls of the bitmap drawn in dragged: its canvas bigger or
    smaller on that side, never stretched. Let go where it was pressed, it
    is a dot, as anywhere else."""

    def __init__(self, tool, ed, walls: str, x: int, y: int, button: int):
        self.base = ed.session.working
        super().__init__(tool, walls, x, y, self.base.box(), button)

    def move(self, ed, x, y):
        s = ed.session
        s.preview_slide(s.current.replace_obj(self.base.on_canvas(self.moved(x, y))))

    def up(self, ed, x, y):
        self.move(ed, x, y)
        s = ed.session
        if (x, y) == self.start:               # pressed and let go: a dot, as anywhere else
            s.cancel_preview()
            Stroke(self.tool, ed, x, y, self.button).done(ed)
        elif s.preview is not None and s.slide.find(self.base.id) != self.base:
            ed.sketching.stroke()              # one undo step, like a stroke
        else:
            s.cancel_preview()

    def cancel(self, ed):
        ed.session.cancel_preview()

    def tag(self, ed, c):
        _x, _y, w, h = ed.session.slide.find(self.base.id).box()
        return self.size_tag(ed, c, w, h)


class PencilTool(DragsFold, DragsWalls, Tool):
    name, label, shortcut = "pencil", "&Pencil", "P"
    help = "tool.pencil"
    pointer_kind = "tip"
    uses_right_button = True
    draws_in_bitmaps = True
    paints = True
    takes_colors = True
    keys_point = True

    def __init__(self):
        super().__init__()
        self.ended = None         # (bitmap id, slide pixel): where the last stroke ended

    def status(self, ed):
        d = tip_size(ed.session.tip)
        return f"PENCIL {d}x{d}"

    def line_start(self, ed):
        """Where the straight line that a Shift+click would draw starts (the
        end of the last stroke in the bitmap being drawn in), while Shift
        alone is held and the mouse placed the pointer last; else None. Not
        while a button is held, nor once an arrow key has moved the pointer
        (Shift+arrows pans, and lines drawn from the keyboard are not shown
        first), nor while a menu or a box is open or the help pointer is out."""
        app = ed.app
        if self.busy or app.buttons or ed.move_mods != {"shift"} or not ed.mouse_aimed:
            return None
        if ed.typing is not None or ed.view.half or app.stack.front is not ed or app.pointer_pos is None \
                or app.over_beside() is not None or ed.help.active_pointer() is not None:
            return None
        sk, ended, pic = ed.sketching, self.ended, ed.session.selected_one(PIXELS)
        if sk is None or ended is None or pic is None or not ended[0] == sk.id == pic.id:
            return None
        return ended[1]

    def line_preview(self, ed):
        """The bitmap being drawn in with the line that a Shift+click would
        draw, in the left button's color, for the slide to show in place of
        the bitmap; None if a click would not draw a line. Nothing is drawn
        or kept until the click."""
        start = self.line_start(ed)
        if start is None:
            return None
        end = ed.view.to_slide(*ed.app.pointer_pos)
        ink = ed.session.drawing_color(LEFT)
        return stroked_into(ed, ed.session.selected()[0], [start, end], tuple(ink) if ink is not None else T.INK)

    def gesture_hints(self, ed):
        """While Shift is held for a straight line (`line_start`): what the
        click does. For a moment after the Pencil is chosen or its background
        color changes (`Editor.pencil_hint_until`): what the right button draws."""
        if self.line_start(ed) is not None:
            return [[("Click", "draw line"), HELP]]
        if not self.busy and ed.drawing_clip() is not None:
            return [[("Esc", "deselect"), HELP]]   # why a stroke may not land everywhere
        if self.busy or ed.app.now >= ed.status.pencil_hint_until:
            return []
        clear = ed.session.bg_ink[3] == 0
        return [[("Rt.clk.", "erase" if clear else "background"), HELP]]

    def first_key(self, ed, ev):
        """+ and - make the tip bigger and smaller."""
        return tip_key(ed, ev)

    def walls_box(self, ed):
        """The bitmap being drawn in, whose walls drag its canvas bigger or
        smaller. They are grabbed by its ants and the pixel just outside them
        (tools/walls.py), never further in, so everything but its very edge
        is always free to draw on, and zoomed in, where the ants are thinner
        than a pixel, the edge pixels too. It is the bitmap as shown, a wall
        being dragged included, so the grabber moves with the wall."""
        obj = ed.session.working if ed.sketching is not None else None
        if obj is None:
            return None
        shown = ed.session.slide.find(obj.id)
        return (shown or obj).box()

    def down(self, ed, x, y, ev):
        if self.fold_down(ed, ev):
            return
        if "ctrl" in ev.mods:
            ed.take_color(x, y, ev.button)     # the eyedropper: no stroke
            return
        straight = "shift" in ev.mods
        walls = self.walls_at(ed, *ed.canvas_at) if ev.button == LEFT and not straight else ""
        if walls:
            # A drag from here moves the wall; a click without moving still
            # draws its dot (`CanvasDrag.up`).
            self.drag = CanvasDrag(self, ed, walls, x, y, ev.button)
            return
        self.drag = Stroke(self, ed, x, y, ev.button, straight)

    def hover(self, ed, x, y):
        if self.line_start(ed) is not None:
            return Aim(self.pointer_kind)          # Shift+click draws a line, even on a wall or a mirror line
        fold = self.fold_hover(ed, x, y)
        if fold is not None:
            return fold
        walls = self.walls_at(ed, x, y)
        return self.walls_aim(ed, walls, x, y) if walls else Aim(self.pointer_kind)
