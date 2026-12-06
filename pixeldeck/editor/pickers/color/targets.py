"""What a color chooser colors: its target.

A target holds the colors the chooser starts from, one or two, and says
which form the chooser takes:

* "one": a single color, shown as one square;
* "pair": the two drawing colors, foreground and background, shown as two
  overlapping squares;
* "shape": a shape's outline and interior, shown as a sample of the shape.

A target also holds the three functions every picker is given
(pickers/base.py): `apply(*chosen)` as the colors change, `done(*chosen)`
on Enter and `cancel()` on Esc. What `chosen` holds depends on the form:
`(color,)` for one color, `(foreground, background, which)` for the
drawing colors, and `(outline, interior, touched)` for a shape, where
`touched` holds the indexes of the colors that were changed.

The drawing colors and the style of the next object are values of the
session, not of the deck (`session`). A kept-open chooser keeps each
change to them at once, and no change to them is an undo step.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from ....doc.style import rgba
from ....ui import theme as T

SHAPE_TITLES = ("OUTLINE COLOR", "INTERIOR COLOR")
QR_TITLES = ("DARK COLOR", "LIGHT COLOR")          # a QR code's modules, and its quiet zone with the light ones


def _nothing(*_chosen) -> None:
    pass


@dataclass
class Target:
    form: str                            # "one", "pair" or "shape"
    colors: list                         # one color, or two; None where there is none (a hollow shape's interior)
    titles: tuple                        # the chooser's heading for each color
    which: int = 0                       # the color selected for the keys at first
    kind: str = ""                       # the shape of the sample: "rect", "circle" or "polygon"
    apply: Callable = _nothing
    done: Callable = _nothing
    cancel: Callable = _nothing
    session: bool = False                # session values: kept open, each change is kept at once
    remember: Callable = _nothing        # remember(which): the user selected that color, for the next chooser
    of: tuple = field(default=())        # what it colors, to tell one target from another


def one_color(title: str, color, apply: Optional[Callable] = None, done: Optional[Callable] = None,
              cancel: Optional[Callable] = None, **kw) -> Target:
    """A single color. `color` None: there is no color now (a hollow
    shape's interior, from a deck saved with one)."""
    return Target("one", [color], (title,), apply=apply or _nothing, done=done or _nothing,
                  cancel=cancel or _nothing, **kw)


def shape_colors(kind: str, outline, interior, which: int, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None, **kw) -> Target:
    """A rectangle's, circle's or closed polygon's outline and interior, or
    a QR code's dark and light colors."""
    return Target("shape", [outline, interior], QR_TITLES if kind == "qr" else SHAPE_TITLES, which, kind, apply or _nothing, done or _nothing,
                  cancel or _nothing, **kw)


def drawing_colors(session) -> Target:
    """The two drawing colors: the foreground, which new objects take and
    the Pencil's left button draws in, and the background, which the
    Pencil's right button draws in. They are also the next object's
    outline and interior (`Session.bg_ink`). The color selected for the
    keys is the one the user selected last in a chooser of two colors."""
    s = session

    def done(fg, bg, _which):
        s.style = s.style.with_(ink=fg)
        s.bg_ink = bg

    def remember(which):
        s.color_last = which

    return Target("pair", [rgba(s.style.ink or T.INK), rgba(s.bg_ink)], ("COLORS", "COLORS"),
                  s.color_last or 0, done=done, session=True, of=("drawing",), remember=remember)
