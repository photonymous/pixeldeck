"""Boxes that open over the editor: dragged by their heading (`Movable`), and
taking the keys (`Dialog`): the pickers, the dialogs, help, the menus.

`Movable` is the dragging by the heading alone, which the dialogs share
with the pickers: the file dialogs, the slide and frame lists, the
questions and the Preferences box open in the middle, and once moved, each
kind opens where it was put, moved wholly onto the screen if it was left
partly off it; so does Search help. A right-click menu's
heading drags it too, but it always opens by what was clicked
(`remembers` off), and so does a box of help, by what it explains.
"""

from __future__ import annotations

from typing import Optional, Tuple

from ..pixels.events import LEFT, Key, MouseDown, MouseMove, MouseUp
from ..pixels.geom import inside
from ..ui.layers import Layer
from ..ui.boxtext import HEAD_H, fit_moved, head_box
from ..ui.widgets import Box, fit


class Movable:
    """A box its heading drags. Mixed into a layer (before `Layer`) that
    has `ed`, `box` (where it is drawn) and `help_name`; it calls
    `start_moving()` when it is made, and `drag(ev)` first with every mouse
    event. Where it was put is kept in `app.box_spots` by its kind
    (`spot_key`) until the program quits."""

    head_h = HEAD_H           # the height of its heading
    remembers = True          # it opens where its kind was put last (a right-click menu does not)
    off_screen = True         # it may be dragged partly off the screen (`fit_moved`; a menu may not)
    places_itself = False     # it finds its own place when it opens (a picker: `Picker.place`)
    rest_pointer: Optional[str] = None     # the pointer over the rest of it (None: the arrow)

    def start_moving(self) -> None:
        self.spot: Optional[Tuple[int, int]] = None    # its top-left corner, once placed
        self.grab: Optional[Tuple[int, int]] = None    # from its corner to the pointer, while dragged

    @property
    def spot_key(self) -> str:
        """The kind of box, for remembering where it was dragged to."""
        return self.help_name

    def size(self) -> Tuple[int, int]:
        """Its width and height, as it would be drawn now, without drawing it."""
        raise NotImplementedError

    def put(self) -> Optional[Tuple[int, int]]:
        """Where a box that opens in the middle is drawn: where it is, or
        where its kind was put last; None, the first time: the middle.
        One that opens where its kind was put last comes wholly onto the
        screen first, however far off it its kind was dragged the last
        time: a question that opened as a sliver in a corner would be
        answered unread. (A box that finds its own place, a picker, does
        that itself.)"""
        if self.spot is None:
            near = self.ed.app.box_spots.get(self.spot_key)
            if near is not None:
                self.spot = near if self.places_itself else fit(*near, *self.size())
        return self.spot

    def corner(self, c, w: int, h: int, down: int = 0) -> Tuple[int, int]:
        """Where the top-left corner of a box `w` by `h` that opens in the
        middle of `c` is drawn: in the middle (`down` pixels lower), or
        where it was put once it has been moved."""
        at = self.put()
        if at is None:
            return (c.w - w) // 2, (c.h - h) // 2 + down
        return fit_moved(*at, w, h, self.head_h)

    def heading(self) -> Box:
        return head_box(self.box, self.head_h)

    def grabs(self, x: int, y: int) -> bool:
        """Does a press here take hold of the box, to drag it? On its
        heading, where nothing else is clicked."""
        return inside(self.heading(), x, y)

    def drag(self, ev) -> bool:
        """Its heading pressed and dragged moves it; True if `ev` did that."""
        if isinstance(ev, MouseDown) and ev.button == LEFT and self.grabs(ev.x, ev.y):
            self.grab = (ev.x - self.box[0], ev.y - self.box[1])
            return True
        if self.grab is None:
            return False
        if isinstance(ev, MouseMove):
            x, y = ev.x - self.grab[0], ev.y - self.grab[1]
            self.spot = fit_moved(x, y, *self.box[2:], self.head_h) if self.off_screen else fit(x, y, *self.box[2:])
            self.box = self.spot + self.box[2:]
        elif isinstance(ev, MouseUp):
            self.grab = None
            if self.remembers:
                self.ed.app.box_spots[self.spot_key] = self.spot
        return isinstance(ev, (MouseMove, MouseUp))

    @property
    def pointer(self) -> Optional[str]:
        """Four arrows over its heading and while it is dragged; elsewhere
        `rest_pointer`."""
        pos = self.ed.app.pointer_pos
        if self.grab is not None or (pos is not None and self.grabs(*pos)):
            return "grab"
        return self.rest_pointer

    def heading_regions(self) -> list:
        """For the help pointer: the heading says what it is for."""
        return [(self.heading(), "box.heading")]


class HoldsParts:
    """Mixed into a box (before `Dialog`) that holds `Parts` (ui/parts.py)
    as `parts`, one of them a line to type in: its cursor's clock is the
    clock of the part that has the keys."""

    @property
    def blink_from(self) -> Optional[int]:
        return self.parts.blink_from


class Dialog(Movable, Layer):
    """A box that takes the keys: Esc cancels, Enter accepts, `?` explains
    it, and its heading drags it. The pickers and the dialogs."""
    help_name = ""            # its help topic
    help_title = ""           # the heading of its help box
    sets_aside = True         # a chooser kept open beside the editor is hidden meanwhile

    def __init__(self, ed):
        super().__init__()
        self.ed = ed
        self.box = (0, 0, 0, 0)              # where it is drawn
        self.start_moving()

    def cancel(self) -> None:
        self.close()

    def enter(self) -> None:
        """Enter."""

    def key(self, ev: Key) -> None:
        """Any key but Esc, Enter and `?`."""

    def mouse(self, ev) -> None:
        """Any mouse event but those that drag it by its heading."""

    def explain(self) -> None:
        """`?`: its box of help."""
        self.ed.help.about(self.help_name, self.help_title, *self.help_at())

    def help_at(self) -> Tuple[int, int]:
        """Where its box of help opens: under it."""
        return self.box[0], self.box[1] + self.box[3] + 2

    def handle(self, ev) -> bool:
        if isinstance(ev, Key):
            if ev.key == "Esc":
                self.cancel()
            elif ev.key == "Enter":
                self.enter()
            elif ev.key == "?":
                self.explain()
            else:
                self.key(ev)
        elif not self.drag(ev):
            self.mouse(ev)
        return True

    def regions(self):
        return self.heading_regions() + [(self.box, self.help_name)]
