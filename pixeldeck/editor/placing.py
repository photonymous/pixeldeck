"""Where the interface's loose parts go: the hint line, the status readout,
and the boxes that open over the slide (`box_spot`).

Pixel Deck is always full screen and has no frame around the slide to put
things in, so what it shows over the slide must never be in the way. Each
part has a home corner and other corners it can go to, and is put where it
covers none of:

* another part of the interface (it is never put there at all);
* what is being edited in place: a text being typed, a bitmap drawn in, a
  GIF's frame and its frame bar. It keeps FLEES pixels clear of that, since
  that is where the pointer is about to be;
* the pointer.

It leaves a corner when the pointer comes within FLEES pixels of it, and
goes home once the pointer is RETURNS clear of home. The two distances
differ so that it does not flicker at the edge. When no corner is free of
what is being edited (a GIF zoomed to fill the screen), it takes the one
that covers least.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from ..pixels.geom import Box, clamp, covered, gap, grown, reaches
from ..pixels.surface import H, W


FLEES = 8
RETURNS = 24
TAKEN = 10 ** 9           # the cost of a place another part of the interface has
POINTER = 10 ** 6         # the cost of a place the pointer is at


def cost(boxes: Sequence[Box], taken: Sequence[Box], keep_clear: Sequence[Box],
         pointer: Optional[Tuple[int, int]], near: int) -> int:
    """How much in the way a part would be with these boxes; 0 is not at all."""
    if any(reaches(b, t) for b in boxes for t in taken):
        return TAKEN
    c = sum(covered(grown(b, FLEES), k) for b in boxes for k in keep_clear)
    if pointer is not None and any(gap(b, pointer) <= near for b in boxes):
        c += POINTER
    return c


BOX_CLEAR = 6            # a box keeps this many pixels clear of what it changes


def box_spot(w: int, h: int, near: Tuple[int, int], keep_clear: Sequence[Box]) -> Tuple[int, int]:
    """Where a box (a chooser, a dialog) of this size opens: the top-left
    corner nearest `near` from which it covers none of `keep_clear` (what
    it changes, so the change can be seen), keeping BOX_CLEAR pixels from
    it. When no place is clear (the selection fills the screen), the one
    that covers least. Always wholly on the screen."""
    lo_x, hi_x, lo_y, hi_y = 1, max(1, W - w - 1), 1, max(1, H - h - 1)
    clear = [grown(k, BOX_CLEAR) for k in keep_clear]

    def on_screen(v, lo, hi):
        return clamp(v, lo, hi)

    nx, ny = on_screen(near[0], lo_x, hi_x), on_screen(near[1], lo_y, hi_y)
    # The nearest clear place is against an edge of something kept clear,
    # of the screen, or where it was asked for.
    xs = {nx, lo_x, hi_x} | {on_screen(v, lo_x, hi_x) for k in clear for v in (k[0] - w, k[0] + k[2])}
    ys = {ny, lo_y, hi_y} | {on_screen(v, lo_y, hi_y) for k in clear for v in (k[1] - h, k[1] + k[3])}

    def cost(p):
        covers = sum(covered((p[0], p[1], w, h), k) for k in clear)
        return covers, (p[0] - nx) ** 2 + (p[1] - ny) ** 2, p[1], p[0]

    return min(((x, y) for x in xs for y in ys), key=cost)


def choose(current: str, places: Dict[str, List[Box]], taken: Sequence[Box] = (),
           keep_clear: Sequence[Box] = (), pointer: Optional[Tuple[int, int]] = None,
           settle: bool = True) -> str:
    """The place for a part of the interface. `places` maps each place it
    can be to its boxes there, home first. `current` is where it is now.
    With `settle` off it only leaves a place it cannot have (when it is
    drawn between events); otherwise it also keeps clear of the pointer
    and of `keep_clear`, and goes home when home is free again."""
    names = list(places)
    home = names[0]
    if current not in places:
        current = home
    if not settle:
        if cost(places[current], taken, (), None, 0) < TAKEN:
            return current
        return min(names, key=lambda n: (cost(places[n], taken, keep_clear, None, 0), names.index(n)))
    if cost(places[home], taken, keep_clear, pointer, RETURNS - 1) == 0:
        return home
    if cost(places[current], taken, keep_clear, pointer, FLEES) == 0:
        return current
    here = cost(places[current], taken, keep_clear, pointer, FLEES)
    best = min(names, key=lambda n: (cost(places[n], taken, keep_clear, pointer, FLEES), names.index(n)))
    return best if cost(places[best], taken, keep_clear, pointer, FLEES) < here else current
