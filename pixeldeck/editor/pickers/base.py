"""What every picker shares: Esc cancels, Enter accepts, `?` explains, and
what is chosen is shown on the slide as it changes.

So that the change can be seen, a picker opens as near the pointer as it
can without covering what it changes (placing.box_spot). Its heading drags
it elsewhere, and each kind of picker then opens near where it was put,
until the program quits.

A picker is given three functions when it opens:

* `apply(*chosen)`  every time the choice changes (the slide follows it);
* `done(*chosen)`   on Enter;
* `cancel()`        on Esc.

`previewing` makes all three for the usual case: the choice changes the
deck, shown as a preview until Enter makes it one undo step.
"""

from __future__ import annotations

from typing import Callable, Optional, Tuple

from ...doc.style import NO_COLOR, rgba
from ...pixels.events import Key, Wheel
from ...pixels.geom import clamp, inside
from ...pixels.surface import H, W
from ...ui.boxtext import fit_moved
from ..boxes import Dialog
from ..placing import box_spot


def _nothing(*_chosen) -> None:
    pass


def previewing(session, deck_for: Callable, after: Optional[Callable] = None) -> Tuple[Callable, Callable, Callable]:
    """(apply, done, cancel) for a picker whose choice changes the deck.
    `deck_for(*chosen)` is the deck with the choice made; `after(*chosen)`
    runs on Enter, before the deck is kept (to remember the choice as the
    style for new objects, say). Undo of that step restores the style that
    new objects had before it (`Session.note_next_style`)."""
    def apply(*chosen):
        session.set_preview(deck_for(*chosen))

    def done(*chosen):
        deck = deck_for(*chosen)
        if after is not None:
            session.note_next_style()
            after(*chosen)
        session.commit(deck)

    return apply, done, session.cancel_preview


ZOOM_KEYS = ("+", "=", "-")         # with Ctrl: Zoom in and Zoom out (editor/halfview.py)


class Picker(Dialog):
    places_itself = True
    lets_zoom = True                     # the slide behind it can be zoomed (`passes`)

    def __init__(self, ed, at, apply: Optional[Callable] = None, done: Optional[Callable] = None,
                 cancel: Optional[Callable] = None):
        super().__init__(ed)
        self.at = at                         # where it was asked to open; None: the middle
        self._apply, self._done, self._cancel = apply or _nothing, done or _nothing, cancel or _nothing

    # -- what a picker says about itself -----------------------------------------------
    def chosen(self) -> tuple:
        """What is chosen right now, as the arguments of `apply` and `done`."""
        raise NotImplementedError

    def size(self) -> Tuple[int, int]:
        """Its width and height, as it would be drawn now."""
        raise NotImplementedError

    def paint(self, c, x: int, y: int, w: int, h: int) -> None:
        """Draw it in its box (x, y, w, h), which `draw` has kept on the
        screen (`fit_moved`)."""
        raise NotImplementedError

    def passes(self, ev) -> bool:
        """The slide behind a box can be zoomed while the box is open: the
        wheel over the slide, outside the box, and Ctrl++ and Ctrl+- go to
        the editor. Over the box, the wheel is the box's, as ever."""
        if not self.lets_zoom or self.kept:
            return False
        if isinstance(ev, Wheel):
            return not inside(self.box, ev.x, ev.y)
        return isinstance(ev, Key) and ev.ctrl and not ev.alt and ev.key in ZOOM_KEYS

    def swatch_colors(self) -> list:
        """The colors that Left and Right step through on a color: the
        deck's most recent colors, then its custom colors, as the color
        chooser's two rows of swatches show them, each color once."""
        deck = self.ed.session.deck
        colors = []
        for color in list(deck.recent) + [c for c in deck.custom if c is not None]:
            if tuple(color[:3]) not in colors:
                colors.append(tuple(color[:3]))
        return colors

    def stepped_color(self, color, by: int):
        """The swatch color after `color` (`by` 1) or before it (-1),
        stopping at the ends; None if the deck has no swatch colors. A
        color that is not a swatch steps to the first swatch color (Right)
        or the last (Left). The alpha stays as it is, unless the color is
        fully transparent: then the new color is solid, as a swatch in the
        color chooser makes it."""
        colors = self.swatch_colors()
        if not colors:
            return None
        color = rgba(color) or NO_COLOR
        rgb = tuple(color[:3])
        if color[3] and rgb in colors:
            n = clamp(colors.index(rgb) + by, 0, len(colors) - 1)
        else:
            n = 0 if by > 0 else len(colors) - 1
        return colors[n] + (color[3] or 255,)

    def over(self) -> Tuple[int, int]:
        """Where a chooser opened from it goes: over it."""
        return (self.box[0] + 10, self.box[1] + 10)

    def avoids(self) -> list:
        """Boxes on the screen it opens clear of, if it can, besides what it
        changes."""
        return []

    def help_at(self) -> Tuple[int, int]:
        return self.box[:2]

    # -- where it is -----------------------------------------------------------------------
    def place(self) -> Tuple[int, int]:
        """Where it opens: as near as it can to where it was dragged to last
        (where it was asked to open, if it never was) without covering what
        it changes."""
        w, h = self.size()
        near = self.ed.app.box_spots.get(self.spot_key)
        if near is None:
            near = self.at if self.at is not None else ((W - w) // 2, (H - h) // 2)
        return box_spot(w, h, near, self.ed.changing_boxes() + self.avoids())

    def draw(self, c, ctx=None) -> None:
        if self.spot is None:
            self.spot = self.place()
        w, h = self.size()
        x, y = fit_moved(*self.spot, w, h)
        self.box = (x, y, w, h)
        self.paint(c, x, y, w, h)

    # -- what they all do ----------------------------------------------------------------
    def changed(self) -> None:
        self._apply(*self.chosen())

    def ok(self) -> None:
        self.close()
        self._done(*self.chosen())

    def cancel(self) -> None:
        self.close()
        self._cancel()

    def enter(self) -> None:
        self.ok()
