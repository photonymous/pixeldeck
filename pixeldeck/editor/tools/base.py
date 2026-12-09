"""What a tool declares: its name, label and shortcut, its pointer, what the mouse
does, the marks it draws while working, its hint line and its status
readout. The Tools menu, the title menu and the direct key all come from
here (tools/__init__.py lists the tools in order)."""

from __future__ import annotations

from typing import List, Optional, Tuple

from ...pixels.events import LEFT, Clicks
from ...pixels.geom import clamp
from ...pixels.surface import Surface
from ..aim import Aim
from ..outline import outline_of
from .drag import Drag

TIP_KEYS = {"+": 1, "=": 1, "-": -1, "_": -1}
# The tip sizes, pixels across, of the Pencil and of Select pixels' Brush.
# `session.tip` and `session.brush_tip` are indexes into this list. An even
# tip has no middle pixel: the pixel pointed at is its lower-right one.
TIP_SIZES = (1, 2, 3, 5, 7, 9)
TIP_MAX = len(TIP_SIZES) - 1


def tip_size(index: int) -> int:
    """A tip's size, pixels across, from its index in `TIP_SIZES`."""
    return TIP_SIZES[index]


def tip_key(ed, ev) -> bool:
    """+ and - make the tip in hand bigger and smaller: the Pencil's, or
    the Brush's of Select pixels (`Editor.tip_now`)."""
    step = TIP_KEYS.get(ev.char or "")
    if step is None or ev.ctrl:
        return False
    ed.set_tip(clamp(ed.tip_now() + step, 0, TIP_MAX))
    return True


class Tool:
    name = "tool"                  # "select": its action is tool.select
    label = "&Tool"                # on the title menu, with its hot letter (and in the Tools menu)
    menu_label = ""                # in the Tools menu, when that is not `label`
    submenu = None                 # the submenu its Tools menu row opens, when it has shapes to choose
    shortcut = ""                  # the key that picks it
    readout = "TOOL"               # in the status readout
    pointer_kind = "cross"
    help = "tool"
    uses_right_button = False      # True: the right button is the tool's, not the menu's
    shows_handles = False          # True: a selected object shows the rotation handle, and its ants resize it
    makes = None                   # the kind of object it makes, when that has a style to choose beforehand
    draws_in_bitmaps = False      # True: a selected bitmap is shown pixel for pixel and upright for it
    paints = False                # True: it draws in the drawing colors (the Pencil, Floodfill); with
                                  # pixels chosen by Select pixels, only in them (Editor.drawing_clip)
    takes_colors = False          # True: Ctrl+click takes the color under the pointer (Editor.take_color)
    needs_bitmap = False          # True: chosen and kept only while there is a bitmap to work in
                                  # (Editor.tool_fits, Editor.bitmap_at_hand)
    keys_point = False            # True: the arrow keys move the pointer, `;` and `'` press its buttons
                                  # (editor/keypointer.py)

    def __init__(self):
        self.drag: Optional[Drag] = None     # what the mouse is in the middle of (tools/drag.py)
        self.clicks = Clicks()               # a press's place in a run of them (a double-click)

    @property
    def busy(self) -> bool:
        """Is the mouse in the middle of something (a drag)?"""
        return self.drag is not None

    def line_start(self, ed):
        """Where a Shift+click's straight line would start (the Pencil's)."""
        return None

    def line_preview(self, ed):
        """The bitmap with that line shown, before the click (the Pencil's)."""
        return None

    @property
    def walls(self) -> str:
        """The walls being dragged, if any (tools/walls.py)."""
        return self.drag.walls if self.drag is not None else ""

    def press(self, ed, x: int, y: int, ev) -> None:
        """A press at slide pixel (x, y): nothing while a drag is under way
        (the other button, pressed during it); else the tool's own `down`."""
        if self.drag is None:
            self.down(ed, x, y, ev)

    def down(self, ed, x: int, y: int, ev) -> None:
        """A press with nothing under way: which drag it starts, if any."""

    def move(self, ed, x: int, y: int) -> None:
        if self.drag is not None:
            self.drag.move(ed, x, y)

    def up(self, ed, x: int, y: int, button: int = LEFT) -> None:
        d = self.drag
        if d is not None and button == d.button:
            self.drag = None
            d.up(ed, x, y)

    def first_key(self, ed, ev) -> bool:
        """Keys the tool takes before the commands and the shortcuts of the
        selection (the Pencil's + and -, a polygon's Enter and Backspace)."""
        return False

    def cancel(self, ed) -> None:
        """The work under way given up (another tool, a menu, Esc)."""
        d, self.drag = self.drag, None
        if d is not None:
            d.cancel(ed)

    def interrupt(self, ed) -> None:
        """Another action interrupts the work under way (a right-click that
        opens the right-click menu). By default, the work is canceled."""
        if self.busy:
            self.cancel(ed)

    def placing_points(self) -> bool:
        """Are points of an unfinished polygon placed? Save then keeps the
        points (`FileOps.save`)."""
        return False

    def cancel_gesture(self, ed) -> None:
        """Esc while it is busy: what the mouse is doing stops, and nothing
        else (what is drawn in and what is chosen stay)."""
        self.cancel(ed)

    def slide_marks(self, ed, c) -> None:
        """Drawn on the slide before it is zoomed (work in progress that is
        part of the picture, like a polygon's sides)."""

    def marks(self, ed, c):
        """Drawn on the canvas after zooming, one canvas pixel thin. Returns
        the box of the tag that measures a drag, when one is drawn (the
        hint line keeps clear of it)."""
        return self.drag.marks(ed, c) if self.drag is not None else None

    def tag(self, ed, c):
        """The tag that measures the drag under way, drawn on the canvas;
        returns its box, or None."""
        return self.drag.tag(ed, c) if self.drag is not None else None

    def measure_box(self, ed):
        """The box of the tag that measures the drag under way, if any,
        without showing anything: drawn on a scrap of a canvas."""
        return self.tag(ed, Surface(1, 1))

    def gesture_hints(self, ed) -> List[List[Tuple[str, str]]]:
        """A key that changes the gesture under way, while it can still be
        tried: the hint line to show, then shorter ones to fall back on
        when that does not fit. None of them, no hint."""
        return []

    def hint(self, ed) -> Optional[List[Tuple[str, str]]]:
        return None

    def status(self, ed) -> str:
        return self.readout

    def undo_redo(self, ed, redo: bool) -> bool:
        """Undo (or redo) a step of work the tool has under way and not yet
        made part of the deck (a polygon's points). False if it has none,
        and the deck's own history takes the step."""
        return False

    def readout_now(self, ed) -> Optional[str]:
        """What the status readout says instead of anything else, for the
        moment (INTEGER SCALING MODE while a picture snaps); None for the
        usual readout."""
        return None

    def dragged_walls(self, ed):
        """Where the selection's outline runs while it is resized, when that
        is not on the object's own walls (editor/outline.py, `Walls`); None
        for its own."""
        return None

    def selected_outline(self, ed):
        """The one selected object's outline on the canvas, for a tool that
        does not grab it (editor/outline.py)."""
        objs = ed.session.selected()
        return outline_of(objs[0], ed.view) if len(objs) == 1 else None

    def editing_points(self, ed):
        """The polygon gone into, whose points are grabbed (tools/polygon.py)."""
        return None

    def left(self, ed) -> None:
        """Another tool is chosen: what this one was in goes (a polygon gone into)."""
        self.editing = None

    def aim(self, ed, x: int, y: int) -> Aim:
        """What the pointer at canvas pixel (x, y) is aimed at (editor/aim.py):
        the drag's own pointer while one is under way, else `hover`."""
        if self.drag is not None:
            return self.drag.aim(ed, x, y) or Aim(self.pointer_kind)
        return self.hover(ed, x, y)

    def hover(self, ed, x: int, y: int) -> Aim:
        """The pointer at canvas pixel (x, y) with no drag under way."""
        return Aim(self.pointer_kind)
