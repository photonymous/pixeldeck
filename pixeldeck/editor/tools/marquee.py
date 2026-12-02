"""Select pixels (the tool still called the Marquee inside): choose a region
of the pixels of the picture at hand; marching ants stay round it. Ctrl+C
copies the pixels in it as one bitmap, see-through where the region leaves
out; Del clears them; C fills them with one color.

The picture at hand is the one the tool works in, the same way for a bitmap
and for a GIF: the selected bitmap, or the frame of the GIF whose frames are
edited, as the session's working object (edit/session.py), shown pixel for
pixel and upright however it is stretched or rotated on the slide, as the
Pencil and the Floodfill tool show it. So the tool can be chosen only while there
is one (`needs_bitmap`), and what it chooses never reaches past it: other
objects and the background are never selected.

Tools > Select pixels has five shapes (`session.pixel_shape`):

* Marquee (Q): drag a rectangle.
* Lasso (O): drag freehand; letting go closes the path back to its start.
* Brush (B): paint the pixels in, a square tip of 1x1 to 9x9 (+ and -,
  `session.brush_tip`, its own and not the Pencil's). A plain stroke adds
  to what is selected, Shift too, and Ctrl takes away; Esc starts over.
  Where every pixel under the tip is selected a plain press lifts them
  and drags them instead, the pointer the move pointer there: painting
  there would add nothing. Anywhere else it paints, and the rectangle's
  walls are not grabbed. Pixels already lifted (pasted, or moved by an
  arrow key) are dragged by a press on any one of them, with the Brush as
  with every shape.
* By color, contiguous (U): click a pixel; the pixels of its color that
  touch it, edge to edge, as the Floodfill tool floods.
* By color, anywhere (A): click a pixel; every pixel of its color.

Below them, Invert selection (V) inverts what is selected, within
the picture, and Fill with color... (C) fills it with one color.

The by-color shapes read the picture's own pixels: see-through is a color
of its own there, whatever shows through it. A drag with them gathers
every color the pointer passes over (pixels/region.py, `Gather`); a drag
that starts on a selected pixel moves the selected pixels instead, and a click on one starts over with its color. They remember what
they gathered (`recipe`) and which way (`contiguous`), so that choosing the
other of contiguous and anywhere gathers it again that way, until anything
else changes the region.

Shift at the press adds what the shape chooses to the region, Ctrl takes it
away; Ctrl+Shift+drag moves the region alone, leaving the pixels, and
Ctrl+Shift with an arrow key moves it a pixel at a time, as far as the
picture's edge. Only the
selected pixels themselves count as inside the region (zoom in to hit them).

The region can also move pixels. A drag that starts inside it, or an arrow
key, *lifts* the pixels in it: they follow the pointer (or move a pixel at
a time), the ants with them, and leave a see-through hole where they were. `Enter`, a click outside, another tool or
another command puts them down, as one undo step; `Esc` puts them back
where they were. While lifted, Rotate and Flip rotate them by quarter rotations,
and the region with them. Pasting with the tool in hand lands in the picture
as lifted pixels (`lift_pasted`).

What is chosen and what is lifted are the editor's, not the tool's
(`Editor.pixels`, editor/pixelsel.py): the Pencil and Floodfill draw only
in them, and every change to the picture, what is selected with it, is one
undo step there. This module is the mouse, the keys and the marks: each
drag is one object (tools/drag.py), and a press only decides which starts.

A rectangle is changed as every box is: its ants (and the pixel just
outside them) are dragged to move a wall, the ants nearest a corner to move
that corner (tools/walls.py). Where nothing can be lifted (a GIF playing),
a plain drag inside the region moves the region alone, as Ctrl+Shift+drag
does. When a gesture ends, the region is cut to the picture's box.
"""

from __future__ import annotations

from typing import Optional

from ...doc.objects.base import GIF, PHOTO, PIXELS
from ...pixels.events import LEFT, RIGHT
from ...pixels.region import Region
from ...pixels.shapes import stroke_mask
from ...ui.widgets import HELP
from .. import marks
from ..aim import Aim
from ..pixelsel import signs
from .base import Tool, tip_key
from .drag import Drag
from .fold import DragsFold
from .pixshapes import SHAPE, Brush, Choosing, Shape
from .walls import DragsWalls, WallDrag

NUDGES = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}
REMOVES = ("Ctrl/Rt.clk.", "remove")      # in the hint line: what makes what is chosen smaller


class RectWalls(WallDrag):
    """The rectangle's walls dragged (with Mirror on, the walls across a
    fold from them too, the other way)."""

    def move(self, ed, x, y):
        box = ed.pixels.mirror().kept_walls(self.moved(x, y), self.walls, self.box)
        ed.pixels.region = ed.pixels.cut_to_picture(ed.pixels.mirrored(Region.rect(box)))

    def up(self, ed, x, y):
        self.move(ed, x, y)

    def cancel(self, ed):
        self.tool.restore_chosen(ed)

    def tag(self, ed, c):
        r = ed.pixels.region
        return self.size_tag(ed, c, r.w, r.h) if r is not None else None


class RegionDrag(Choosing):
    """The region alone dragged, leaving the pixels (Ctrl+Shift, or where
    nothing can be lifted); with Mirror on, each side of its folds as the
    mirror image of the side pressed on. Cut to the picture when let go."""

    def __init__(self, tool, ed, x: int, y: int):
        super().__init__(tool)
        ed.pixels.forget()
        self.start = (x, y)
        self.parts = ed.pixels.mirror().sides(ed.pixels.region)
        self.lead = ed.pixels.mirror().side_of(x, y)

    def move(self, ed, x, y):
        sx, sy = self.start
        ed.pixels.region = ed.pixels.region_moved(self.parts, self.lead, x - sx, y - sy)

    def up(self, ed, x, y):
        self.move(ed, x, y)
        ed.pixels.region = ed.pixels.cut_to_picture(ed.pixels.region)

    def tag(self, ed, c):
        r = ed.pixels.region
        return marks.box_tag(c, ed.view.box(r.box), f"{r.x},{r.y}") if r is not None else None

    def aim(self, ed, cx, cy):
        return Aim("move")


class PixelDrag(Drag):
    """The chosen pixels dragged, lifted first if they were not; with
    Mirror on, each piece as the mirror image of the one pressed on."""

    def __init__(self, tool, ed, x: int, y: int):
        self.tool = tool
        if ed.pixels.lifted is None:
            ed.pixels.lift()
        self.start = (x, y)
        self.starts = [(p.x, p.y) for p in ed.pixels.lifted.pieces]     # where each piece was
        self.lead = ed.pixels.mirror().side_of(x, y)

    def move(self, ed, x, y):
        (px, py), lf = self.start, ed.pixels.lifted
        now = []
        for p, (lx, ly) in zip(lf.pieces, self.starts):
            gx, gy = signs(p.side, self.lead)
            now.append((lx + gx * (x - px), ly + gy * (y - py)))
        if now != [(p.x, p.y) for p in lf.pieces]:
            for p, (nx, ny) in zip(lf.pieces, now):
                p.x, p.y = nx, ny
            ed.pixels.region = lf.region
            ed.pixels.show()

    def up(self, ed, x, y):
        self.move(ed, x, y)

    def cancel(self, ed):
        """The pixels go back where they were: put back, as if never
        lifted, if this drag lifted them."""
        t = self.tool
        if ed.pixels.lifted is None:
            t.restore_chosen(ed)
        elif t.before_gesture is not None and t.before_gesture[2] is None:
            ed.pixels.put_back()
        else:
            for piece, (x, y) in zip(ed.pixels.lifted.pieces, self.starts):
                piece.x, piece.y = x, y
            ed.pixels.region = ed.pixels.lifted.region
            ed.pixels.show()

    def aim(self, ed, cx, cy):
        return Aim("move")


class PendingPress(Choosing):
    """By color, a press inside the region: let go where it was, it chooses
    again by color there; dragged, it lifts and moves the pixels (the
    region alone, where they cannot be lifted)."""

    def __init__(self, tool, x: int, y: int):
        super().__init__(tool)
        self.start = (x, y)

    def dragged(self, ed) -> Drag:
        t = self.tool
        return PixelDrag(t, ed, *self.start) if ed.pixels.can_lift() else RegionDrag(t, ed, *self.start)

    def move(self, ed, x, y):
        if (x, y) == self.start:
            return
        d = self.tool.drag = self.dragged(ed)
        d.move(ed, x, y)

    def up(self, ed, x, y):
        if (x, y) != self.start:
            self.dragged(ed).up(ed, x, y)
            return
        g = self.tool.start_shape(ed, x, y, "")      # a click, not a drag: choose by color there
        if g is not None:
            self.tool.drag = None
            g.finish(ed)


class MarqueeTool(DragsFold, DragsWalls, Tool):
    name, label, shortcut = "marquee", "Mar&quee", ""
    menu_label, submenu = "Select pi&xels", "pixels"    # its keys are its shapes' (actions/draw.py)
    readout, help = "MARQUEE", "tool.marquee"
    pointer_kind = "cross"
    draws_in_bitmaps = True
    needs_bitmap = True
    uses_right_button = True       # the right button takes away, as Ctrl does (`down`)

    def __init__(self):
        super().__init__()
        self.pixels = None            # the editor's pixel selection, which it works on (editor/pixelsel.py)
        self.before_gesture = None    # (sel, colors, lifted, picture's id) as the mouse went down
                                      # (`restore_chosen`, `PixelDrag.cancel`)

    # What is chosen, as the editor's pixel selection holds it.
    region = property(lambda self: self.pixels.region)
    sel = property(lambda self: self.pixels.sel)
    lifted = property(lambda self: self.pixels.lifted)
    recipe = property(lambda self: self.pixels.recipe)
    contiguous = property(lambda self: self.pixels.contiguous)

    def shape(self, ed):
        """The shape in hand (tools/pixshapes.py)."""
        return SHAPE[ed.session.pixel_shape]

    def walls_box(self, ed):
        """The rectangle, while its walls can be dragged (nothing lifted, and
        no shape being added or taken)."""
        r = ed.pixels.region
        if r is None or not r.is_rect or ed.pixels.lifted is not None or self.drawing() \
                or not self.shape(ed).grabs_walls:
            return None                    # the Brush paints next to the walls, and never grabs them
        return r.box

    def inside(self, ed, x: int, y: int) -> bool:
        """Is slide pixel (x, y) one of the selected pixels?"""
        return ed.pixels.region is not None and ed.pixels.region.has(x, y)

    def moves_box(self, ed, x: int, y: int, both: bool) -> bool:
        """Would a drag from slide pixel (x, y) move the region alone?
        Inside it, with Ctrl+Shift (`both`) or where it has no pixels to lift."""
        return ed.pixels.lifted is None and self.inside(ed, x, y) and (both or not ed.pixels.can_lift())

    def drawing(self) -> Optional[Shape]:
        """The shape being drawn, if one is."""
        return self.drag if isinstance(self.drag, Shape) else None

    def over_rect(self, ed, x: int, y: int) -> bool:
        """Is (x, y) inside the region, and would a drag from there move
        pixels (they are lifted, or can be)?"""
        return self.inside(ed, x, y) and (ed.pixels.lifted is not None or ed.pixels.can_lift())

    def holds(self, ed, x: int, y: int, mods) -> bool:
        """Would a plain press at slide pixel (x, y) take hold of lifted
        pixels, to move them? On one of them, with neither Shift nor Ctrl:
        so it is with every shape, the Brush too, which otherwise paints
        wherever it is pressed: a paste can always be moved with the mouse."""
        return ed.pixels.lifted is not None and not ({"shift", "ctrl"} & set(mods)) and self.inside(ed, x, y)

    def tip_inside(self, ed, x: int, y: int) -> bool:
        """Brush: is every pixel under the tip at slide pixel (x, y) selected,
        and can they be lifted? Only the tip's pixels on the picture count,
        so that a selection reaching the picture's edge can be taken hold of
        there; the pixel under the pointer must be selected itself. A
        selection thinner than the tip is never taken hold of so: a smaller
        tip, an arrow key or another shape moves it."""
        if not self.inside(ed, x, y) or not ed.pixels.can_lift():
            return False
        pic = ed.pixels.picture()
        tip = Region.of_points(stroke_mask([(x, y)], Brush.size(ed), square=True))
        tip = tip.clipped(pic.box()) if pic is not None and tip is not None else None
        return tip is not None and all(ed.pixels.region.has(px, py) for px, py in tip.points())

    def brush_grabs(self, ed, x: int, y: int, mods) -> bool:
        """Would a press of the Brush at slide pixel (x, y) take hold of
        pixels, to drag them, rather than paint? With neither Shift nor
        Ctrl: on any lifted pixel, or with the whole tip on selected ones."""
        if {"shift", "ctrl"} & set(mods):
            return False
        return self.holds(ed, x, y, mods) or self.tip_inside(ed, x, y)

    @staticmethod
    def combining(mods) -> str:
        """What the modifiers held at a press make the shape drawn do."""
        shift, ctrl = "shift" in mods, "ctrl" in mods
        return "" if shift == ctrl else "add" if shift else "take"

    def down(self, ed, x, y, ev):
        pic = ed.pixels.picture()                 # what Esc during the gesture gives back:
        self.before_gesture = (ed.pixels.sel, ed.pixels.colors, ed.pixels.lifted, pic.id if pic is not None else None)
        if ev.button == RIGHT:
            # The right button removes with every shape, as Ctrl does,
            # whatever keys are held: it never lifts, moves or grabs walls.
            # The left button puts in and the right takes out, as with the
            # Pencil and Floodfill, whose right button erases.
            self.start_shape(ed, x, y, "take", button=RIGHT)
            return
        if self.fold_down(ed, ev):
            return                             # Mirror's line is dragged, not chosen from
        both = "shift" in ev.mods and "ctrl" in ev.mods
        combine = self.combining(ev.mods)
        if self.shape(ed).paints and not both and not self.brush_grabs(ed, x, y, ev.mods):
            # It paints: a plain stroke adds, as Shift does. But pixels in
            # hand (lifted), or under the whole tip, are moved by a drag.
            self.start_shape(ed, x, y, combine or "add", hand=not combine)
            return
        if not combine:
            walls = self.walls_at(ed, *ed.canvas_at)
            if walls and not both:
                ed.pixels.forget()
                self.drag = RectWalls(self, walls, x, y, ed.pixels.rect)
                return
            if not both and ed.pixels.lifted is None and self.shape(ed).by_color and self.inside(ed, x, y):
                self.drag = PendingPress(self, x, y)     # by color, a click inside chooses again
                return
            if self.moves_box(ed, x, y, both):
                self.drag = RegionDrag(self, ed, x, y)
                return
            if both:
                return
            if self.over_rect(ed, x, y):
                self.drag = PixelDrag(self, ed, x, y)
                return
        self.start_shape(ed, x, y, combine)

    def take_in_hand(self, ed, x: int, y: int) -> bool:
        """A new selection starts at slide pixel (x, y). On another bitmap,
        GIF or photo it is that one the tool works in from now on, without
        leaving for the Select tool and coming back: a bitmap shown pixel
        for pixel is edited at once and the selection starts there; a GIF's
        frames are edited, a stretched or rotated bitmap is shown upright and
        a photo asks to become a bitmap, and the press does only that
        (False). A press inside the picture's box keeps it (a see-through
        pixel of it lets another show), and so does a press on anything
        else, or anywhere while a GIF's frames are edited."""
        s = ed.session
        obj = self.other_picture(ed, x, y)
        if obj is None:
            return True
        props = obj.props()
        s.select({obj.id})
        if GIF in props:
            ed.edit_frames()
            return False
        if PIXELS not in props or not obj.as_drawn:
            return False                       # upright from the next event on, or asked about
        ed.work_in(obj)
        return True

    def other_picture(self, ed, x: int, y: int):
        """The bitmap, GIF or photo a plain press at slide pixel (x, y) would
        take in hand (`take_in_hand`), if it is not the one at hand: hit by
        its own pixels, outside the box of the picture held. None while a
        GIF's frames are edited."""
        if ed.gif_editing is not None:
            return None
        held = ed.pixels.picture()
        if held is not None and held.near(x, y, None, 0):
            return None
        obj = ed.hit(x, y)
        if obj is None or obj.id in ed.session.selection or not ({PIXELS, PHOTO, GIF} & obj.props()):
            return None
        return obj

    def start_shape(self, ed, x: int, y: int, combine: str, hand: Optional[bool] = None,
                    button: int = LEFT) -> Optional[Shape]:
        """A shape starts at (x, y): in place of the region, or to add to it
        or take from it. `hand`: a press that may take another picture in
        hand (by default, one with no modifier). Returns it, now the drag;
        None if the press started none."""
        ed.pixels.put_down()
        was = ed.pixels.picture()
        if (not combine if hand is None else hand) and not self.take_in_hand(ed, x, y):
            return None
        pic = ed.pixels.picture()
        if pic is None:
            return None
        if was is None or pic.id != was.id:
            ed.pixels.region = None                 # another picture: nothing of it is selected yet
        g = self.shape(ed)(self, ed, x, y, combine, button, pic)
        if not combine:
            ed.pixels.region = None
        self.drag = g
        return g

    def cancel(self, ed):
        """The marquee given up: lifted pixels are put down where they are,
        and the region goes."""
        self.let_go(ed)
        ed.pixels.region = None

    def let_go(self, ed) -> None:
        """Another tool, or the picture is no longer drawn in: lifted pixels
        are put down where they are, even while they are dragged, and any
        other drag goes back."""
        if isinstance(self.drag, PixelDrag):
            self.drag = None
        self.cancel_gesture(ed)
        ed.pixels.put_down()

    def cancel_gesture(self, ed) -> None:
        """Whatever the mouse is doing stops, and what is chosen is what it
        was when the mouse went down: a wall or the region dragged goes back,
        and pixels dragged go back where they were (put back, if the drag
        lifted them). A shape being added or taken has not changed it yet."""
        Tool.cancel(self, ed)
        self.before_gesture = None

    def restore_chosen(self, ed) -> None:
        """Esc during a drag: what was chosen when the mouse went down, if
        the same picture is still in hand and nothing is lifted."""
        if self.before_gesture is None:
            return
        sel, colors, _lifted, pic_id = self.before_gesture
        pic = ed.pixels.picture()
        if pic is not None and pic.id == pic_id and ed.pixels.lifted is None:
            ed.pixels.sel, ed.pixels.colors = sel, colors

    def first_key(self, ed, ev) -> bool:
        """Esc puts lifted pixels back, then drops the region, before it
        does anything else. Enter puts lifted pixels down. The arrow keys
        move them a pixel at a time, lifting them first while the region is
        over the picture at hand; with Ctrl+Shift they move the region
        alone, as Ctrl+Shift+drag does. (Esc while the mouse is busy stops
        only that: `Editor.key`, `cancel_gesture`.)"""
        if self.busy:
            return False
        if ev.key == "Esc" and not ev.mods:
            if ed.pixels.lifted is not None:
                ed.pixels.put_back()
                return True
            if ed.pixels.region is not None:
                ed.pixels.region = None
                return True
            return False
        if ev.key == "Enter" and not ev.mods and ed.pixels.lifted is not None:
            ed.pixels.put_down()
            return True
        if self.shape(ed).tip and tip_key(ed, ev):
            return True
        px = ed.pixels
        if ev.key in NUDGES and ev.mods == {"ctrl", "shift"} and px.region is not None and px.lifted is None:
            px.nudge_region(*NUDGES[ev.key])
            return True
        if ev.key in NUDGES and not ev.mods and (ed.pixels.lifted is not None or ed.pixels.can_lift()):
            if ed.pixels.lifted is None:
                ed.pixels.lift()
            ed.pixels.nudge(*NUDGES[ev.key])
            return True
        return False

    # -- what it shows ---------------------------------------------------------------------------------
    def status(self, ed):
        g = self.drawing()
        name = (g if g is not None else self.shape(ed)).readout_of(ed)
        r, n = (g.box(ed.pixels.rect), g.colors()) if g is not None else (ed.pixels.rect, ed.pixels.colors)
        colors = f" {n} COLORS" if n > 1 else ""
        return f"{name}{colors} {r[2]}x{r[3]}" if r else name

    def marks(self, ed, c):
        self.all_ants(ed, c)
        return self.tag(ed, c)

    def all_ants(self, ed, c) -> None:
        """The ants of the region, of a region being added to or taken
        from, and of the shape being drawn."""
        phase = marks.ants_phase(ed.app.now)
        g = self.drawing()
        if g is not None:
            g.ants(ed, c, phase)
        elif ed.pixels.region is not None:
            ed.pixels.ants(c, ed.pixels.region, phase)

    def hover(self, ed, x, y):
        fold = self.fold_hover(ed, x, y)
        if fold is not None:
            return fold
        sx, sy = ed.view.to_slide(x, y)
        mods = ed.move_mods
        both = "shift" in mods and "ctrl" in mods
        combine = self.combining(mods)
        other = self.other_picture(ed, sx, sy) if not combine and not both else None   # the picture the hover strobe marks
        if self.shape(ed).paints and not both and not self.brush_grabs(ed, sx, sy, mods):
            return Aim("brush", target=other)  # the tip itself, as the Pencil shows its own
        if combine:
            return Aim("cross_add" if combine == "add" else "cross_take")
        if both:
            return Aim("move" if self.moves_box(ed, sx, sy, True) else self.pointer_kind)
        walls = self.walls_at(ed, x, y)
        if walls:
            return self.walls_aim(ed, walls, x, y)
        if self.over_rect(ed, sx, sy) or self.moves_box(ed, sx, sy, False):
            return Aim("move")
        return Aim(self.pointer_kind, target=other)

    def hint(self, ed):
        """While pixels are lifted: how to move them, put them down or back."""
        if ed.pixels.lifted is not None and not self.busy:
            return [("Drag", "move"), ("Enter", "place"), ("Esc", "return"), HELP]
        return None

    def readout_now(self, ed) -> Optional[str]:
        """While pixels are selected the readout is about them (`COLOR 2
        COLORS 135x17`), and not about the bitmap or GIF they are in."""
        if ed.pixels.region is None:
            return None
        return self.status(ed)

    def gesture_hints(self, ed):
        """With the tool in hand and nothing selected: Shift adds, and Ctrl
        or the right button removes, said once before they are needed. With
        pixels selected: what nobody would guess, that Ctrl+Shift+drag moves
        the outline alone, and that C fills them. A shorter line where the
        long one does not fit. (Ctrl+C and Del do there what
        they do everywhere, and are in the tool's help.)"""
        if self.busy or ed.pixels.lifted is not None:
            return []
        if ed.pixels.region is None and self.shape(ed).paints:   # the Brush adds with no key at all
            return [[REMOVES, ("+-", "size"), HELP], [REMOVES, HELP]]
        if ed.pixels.region is None:                  # in hand, nothing selected yet: what the keys do
            return [[("Shift", "add"), REMOVES, HELP]]
        if ed.pixels.over_picture() is None:
            return [[("Ctrl+C", "copy pixels"), HELP]]
        return [[("Ctrl+Shift+drag", "move outline"), ("C", "color"), HELP],
                [("C", "color"), HELP]]
