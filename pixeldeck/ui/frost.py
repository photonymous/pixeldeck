"""The blurred, semi-transparent background of a panel (`frost`).

A panel that covers the slide can fill its background with what is
beneath it, blurred and mixed into the panel color (pixels/blur.py),
instead of with the opaque panel color. Each drawing function that fills
a panel's background takes a `frosted` argument, and each caller says
whether its panel's background is blurred. To keep a panel opaque, its
caller passes `frosted=False`.

The blur runs again only when the pixels beneath a box change. A cache
keeps the last result for each box and color, so the panels themselves
keep no state.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Tuple

from ..pixels import blur
from ..pixels.patterns import Color
from ..pixels.surface import Surface

Box = Tuple[int, int, int, int]

CACHE_SIZE = 32          # boxes whose blur is kept; the oldest is dropped first

# {(box, color): (the pixels beneath, the blurred result)}
_kept: "OrderedDict[tuple, tuple]" = OrderedDict()


def fill(c: Surface, x: int, y: int, w: int, h: int, color: Color, frosted: bool) -> None:
    """The background of a panel: `color`, blurred over what is beneath it
    if `frosted`, else opaque."""
    if frosted:
        frost(c, (x, y, w, h), color)
    else:
        c.fill_rect(x, y, w, h, color)


def frost(c: Surface, box: Box, color: Color) -> None:
    """Fill `box` with `color`, semi-transparent over a blurred copy of
    what is beneath the box. The part of the box outside `c.clip` is left
    alone."""
    x, y, w, h = box
    cx0, cy0, cx1, cy1 = c.clip
    x0, y0 = max(x, cx0), max(y, cy0)
    x1, y1 = min(x + w, cx1), min(y + h, cy1)
    if x1 <= x0 or y1 <= y0:
        return
    box = (x0, y0, x1 - x0, y1 - y0)
    key = (box, tuple(color[:3]))
    under = blur.beneath(c, box)
    kept = _kept.get(key)
    if kept is None or kept[0] != under:
        kept = (under, blur.blurred_mix(c, box, color))
        _kept[key] = kept
        if len(_kept) > CACHE_SIZE:
            _kept.popitem(last=False)
    else:
        _kept.move_to_end(key)
    c.blit_surface(kept[1], x0, y0)
