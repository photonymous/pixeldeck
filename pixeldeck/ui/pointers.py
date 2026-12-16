"""Mouse pointers, drawn by the program inside the 320x180 frame.

Drawn as k = outline and w = fill, and shown by blending the color of the
pixel underneath toward white or black rather than in black and white, so a
pointer shows on anything and keeps the hue of what is under it. Each
pointer has a hot spot.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from ..pixels import font as fonts
from ..pixels import shapes
from ..pixels.patterns import luma_int
from ..pixels.geom import clamp
from ..pixels.surface import Surface
from . import theme as T

# How far a pointer blends the color under it toward white or black, 0 to 1.
# Blending keeps the hue and never leaves the range.
BLEND = 0.5             # the arrow's fill, toward white, and its outline, toward black
STRONG = 0.75           # the thin lines: the crosshair, the pencil's ring
CROSSHAIRS = 0.5        # View > Crosshairs: across the entire screen, so softer
TOO_DARK = 64           # under this brightness the arrow's outline goes toward white
DARK = 128              # under this brightness a thin line goes toward white
CHECKER = ((200, 200, 200), (110, 110, 110))   # the pencil tip of a see-through color


def brightness(col) -> int:
    return luma_int(*col[:3])


def toward(col, end: int, amount: float) -> tuple:
    return tuple(round(v + (end - v) * amount) for v in col[:3])


def contrasting(col, amount: float = STRONG) -> tuple:
    """A thin line's color: well lighter over a dark pixel, well darker
    over a light one, in the same hue. `amount` is how far it blends."""
    return toward(col, 255, amount) if brightness(col) < DARK else toward(col, 0, amount)


def arrow_color(ch: str, col) -> tuple:
    """The arrow's: its fill lighter; its outline darker, or, where what is
    under it is too dark to darken, lighter still than the fill."""
    if ch == "w":
        return toward(col, 255, BLEND)
    return toward(col, 255, STRONG) if brightness(col) < TOO_DARK else toward(col, 0, BLEND)


def _pointer(n: int, stem: int, half: int) -> List[str]:
    """An arrow that is symmetric about its own diagonal.

    The head is a right-angled triangle with its corner at the hot spot and
    legs of n pixels along the top and the left; the stem leaves the middle of
    the long side at exactly 45 degrees. Filled inside, one pixel of outline.
    """
    size = n + 1
    solid = {(x, y) for x in range(size) for y in range(size)
             if x + y <= n or (abs(x - y) <= half and x + y <= n + 2 * stem)}
    rows = []
    for y in range(size):
        row = ""
        for x in range(size):
            if (x, y) not in solid:
                row += "."
            elif all((x + dx, y + dy) in solid for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                row += "w"
            else:
                row += "k"
        rows.append(row)
    return rows


# The arrow, for selecting and for menus and dialogs; the help pointer, the
# same arrow grown until a 5x7 '?' fits in its head with a clear pixel
# between the glyph and the outline on every side; everything else points
# with a thin crosshair, its middle 3x3 left clear so the pixel pointed at
# and its neighbors all show.
CROSSHAIR = ((4, 4), ["....k....", "....k....", "....k....", ".........", "kkk...kkk",
                      ".........", "....k....", "....k....", "....k...."])
# Moving: over a box's heading, which drags the box, and over (or dragging)
# whatever a drag will move: four arrows from a clear middle, each with a
# solid head, so they read as arrows and not as a cross.
def _four_arrows(head: int = 3, shaft: int = 3):
    """Four arrows from a clear 3x3 middle: each a shaft `shaft` pixels long
    and a solid head `head` rows deep, 2 * head - 1 wide at its base."""
    m = head + shaft + 1                    # the middle, from an edge
    n = 2 * m + 1
    pts = set()
    for d in range(head):                   # the heads, tip outward
        for i in range(-d, d + 1):
            pts |= {(m + i, d), (m + i, n - 1 - d), (d, m + i), (n - 1 - d, m + i)}
    for d in range(head, head + shaft):     # the shafts
        pts |= {(m, d), (m, n - 1 - d), (d, m), (n - 1 - d, m)}
    return (m, m), ["".join("k" if (x, y) in pts else "." for x in range(n)) for y in range(n)]


GRAB = _four_arrows()
# Rotating: over the rotation handle and while rotating, a curved line capped
# with an arrowhead at each end, arched round the handle, which shows
# through its clear middle.
ROTATE = ((5, 5), ["...kkkkk...", "..k.....k..", ".k.......k.", ".k.......k.", "kkk.....kkk", ".k.......k."])
# Over the ants (or a mirror line), the pointer is no sprite here: it is
# drawn on the ants of what it grabs (editor/marks.py, `grabber`).
# Over a point's handle (a polygon's point, a distorted picture's corner),
# a drag moves the point, so the pointer is the move pointer.
POINTERS = {"arrow": ((0, 0), _pointer(8, 4, 2)), "help": ((0, 0), _pointer(15, 6, 3)), "grab": GRAB,
            "move": GRAB, "point": GRAB, "rotate": ROTATE}
HELP_MARK_AT = (2, 2)     # where the help pointer's '?' sits, from its hot spot
POINTERS["cross"] = CROSSHAIR
# The eyedropper (Ctrl held with the Pencil or Floodfill, and `E` in a color
# chooser): a pipette, its bulb up and to the right, its glass tube down to
# the hot spot at its tip, the pixel whose color a click takes. The tip is
# open: that pixel is left clear, its outline closing above it and to its
# right, as the arrow's does round its corner, so the pixel and its color
# show. Drawn like the arrow, a light fill inside a dark outline.
POINTERS["dropper"] = ((0, 11), ["........kkk.", ".......kwwwk", ".......kwwwk", "......kwwwwk",
                                 "......kwwkk.", ".....kwkk...", "....kwk.....", "...kwk......",
                                 "..kwk.......", ".kwk........", "kwk.........", ".k.........."])
# The Floodfill tool: four pixels at the hot spot's diagonal neighbors, so the
# pixel a click floods shows between them.
POINTERS["bucket"] = ((1, 1), ["k.k", "...", "k.k"])
# The Line tool: a corner with the hot spot at its lower left, where a new
# line starts. One line of pixels extends up from the hot spot, and another
# extends to its right.
POINTERS["line"] = ((0, 5), ["k....", "k....", "k....", "k....", "k....", ".kkkk"])
# The Rectangle and Circle tools: the crosshair inside a 9x9 square or
# circle that its arms reach, so the pointer shows the shape it draws.
POINTERS["rect"] = ((4, 4), ["kkkkkkkkk", "k...k...k", "k...k...k", "k.......k", "kkk...kkk",
                             "k.......k", "k...k...k", "k...k...k", "kkkkkkkkk"])
POINTERS["circle"] = ((4, 4), ["..kkkkk..", ".k..k..k.", "k...k...k", "k.......k", "kkk...kkk",
                               "k.......k", "k...k...k", ".k..k..k.", "..kkkkk.."])
# The Polygon tool: the crosshair inside an 11x11 diamond, its arms short
# ticks, each a pixel short of a corner.
POINTERS["polygon"] = ((5, 5), [".....k.....", "....k.k....", "...k.k.k...", "..k..k..k..",
                                ".k.......k.", "k.kk...kk.k", ".k.......k.", "..k..k..k..",
                                "...k.k.k...", "....k.k....", ".....k....."])


def _badged(sprite, badge):
    """A crosshair with a small sign beyond its lower right arm, a pixel
    clear of it: Select pixels with Shift (+, adds) or Ctrl (-, takes away)."""
    (hx, hy), rows = sprite
    n = len(rows) + 4
    grid = [list(row.ljust(n, ".")) for row in rows] + [["."] * n for _ in range(4)]
    for bx, by in badge:
        grid[n - 3 + by][n - 3 + bx] = "k"
    return (hx, hy), ["".join(row) for row in grid]


PLUS = [(0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)]
POINTERS["cross_add"] = _badged(CROSSHAIR, PLUS)
POINTERS["cross_take"] = _badged(CROSSHAIR, PLUS[:3])

# No pointer covers the pixel at its hot spot, so the pixel being pointed at
# always stays visible.
for _kind, ((_hx, _hy), _rows) in list(POINTERS.items()):
    _rows = list(_rows)
    _rows[_hy] = _rows[_hy][:_hx] + "." + _rows[_hy][_hx + 1:]
    POINTERS[_kind] = ((_hx, _hy), _rows)

# The Text tool: the bold letter T of Console 7x7, its top-left corner at the
# hot spot, where a new text object starts. The bar is two rows deep, so the
# clear pixel at the hot spot is closed on its right and below, as the
# arrow's tip is. The rows come from the font when the pointer is first
# drawn (`text_rows`).
TEXT_FONT = "console8"
POINTERS["text"] = ((0, 0), [])


def text_rows() -> List[str]:
    """The Text tool's pointer: the T of TEXT_FONT, with the pixel at its
    top-left corner, the hot spot, left clear."""
    if not POINTERS["text"][1]:
        mark = set(fonts.font(TEXT_FONT).pixels("T"))
        x0, y0 = min(i for i, _ in mark), min(j for _, j in mark)
        mark = {(i - x0, j - y0) for i, j in mark} - {(0, 0)}
        w, h = max(i for i, _ in mark) + 1, max(j for _, j in mark) + 1
        POINTERS["text"] = ((0, 0), ["".join("k" if (i, j) in mark else "." for i in range(w))
                                     for j in range(h)])
    return POINTERS["text"][1]


def draw(c: Surface, x: int, y: int, kind: str = "arrow", tip: int = 1) -> None:
    if kind == "tip":
        tip_ring(c, x, y, tip)
        return
    if kind == "laser":
        laser(c, x, y)
        return
    (hx, hy), rows = POINTERS[kind]
    if kind == "text":
        rows = text_rows()
    if kind == "help":    # the '?' in its head, drawn like the outline
        mark = {(HELP_MARK_AT[0] + mx, HELP_MARK_AT[1] + my) for mx, my in T.uifont().pixels("?")}
        rows = ["".join("k" if (i, j) in mark else ch for i, ch in enumerate(row))
                for j, row in enumerate(rows)]
    under = [(px, py, ch, c.get(px, py)) for j, row in enumerate(rows) for i, ch in enumerate(row)
             for px, py in [(x - hx + i, y - hy + j)]
             if ch != "." and 0 <= px < c.w and 0 <= py < c.h]
    for px, py, ch, col in under:
        c.put(px, py, arrow_color(ch, col) if kind in ("arrow", "help", "dropper") else contrasting(col))


# The laser dot, the pointer while presenting: a fuzzy red dot centered on
# its hot spot, 7 pixels across, solid in the middle and fading to fully
# transparent at its edge. Its middle pixel is the hot spot, and the dot
# covers that pixel: nothing is selected while presenting.
LASER = (255, 32, 32)
LASER_R = 3        # the dot reaches this many pixels from its hot spot on each side
LASER_SOLID = 1.0  # within this distance of the hot spot, the dot is solid
LASER_EDGE = 3.5   # at this distance, the dot is fully transparent


def laser_alpha(dx: int, dy: int) -> float:
    """How opaque the laser dot is at (dx, dy) from its hot spot, 0 to 1."""
    d = (dx * dx + dy * dy) ** 0.5
    return clamp((LASER_EDGE - d) / (LASER_EDGE - LASER_SOLID), 0.0, 1.0)


def blend(under, over, alpha: float) -> tuple:
    return tuple(round(u + (o - u) * alpha) for u, o in zip(under[:3], over))


def laser(c: Surface, x: int, y: int) -> None:
    """The laser dot, with its hot spot at (x, y), blended with the pixels under it."""
    for dy in range(-LASER_R, LASER_R + 1):
        for dx in range(-LASER_R, LASER_R + 1):
            a = laser_alpha(dx, dy)
            if a > 0 and 0 <= x + dx < c.w and 0 <= y + dy < c.h:
                c.put(x + dx, y + dy, blend(c.get(x + dx, y + dy), LASER, a))


def laser_over(color) -> Tuple[Tuple[int, int], List[List[Optional[tuple]]]]:
    """The laser dot over a solid `color`, as `arrow_over` gives the arrow."""
    span = range(-LASER_R, LASER_R + 1)
    return (LASER_R, LASER_R), [[blend(color, LASER, laser_alpha(dx, dy)) if laser_alpha(dx, dy) > 0 else None
                                 for dx in span] for dy in span]


def arrow_over(color) -> Tuple[Tuple[int, int], List[List[Optional[tuple]]]]:
    """The arrow over a solid `color`, such as the bars beside the canvas:
    its hot spot, and the color of each of its pixels, or None where the
    pixel is clear."""
    (hx, hy), rows = POINTERS["arrow"]
    return (hx, hy), [[None if ch == "." else arrow_color(ch, color) for ch in row] for row in rows]


def tip_ring(c: Surface, x: int, y: int, size: int, zoom: int = 1, color=T.WHITE) -> None:
    """Pencil pointer: the tip itself, `size` pixels across, in its real
    shape, in the left button's color (a checker for a transparent one),
    inside a one-pixel ring that leaves the corners out. The ring is a thin
    line (`contrasting`), so it shows on anything. `color` None: the ring
    alone (Select pixels' Brush). `zoom`: how many canvas pixels one slide
    pixel covers; (x, y) is then the top-left canvas pixel of the slide pixel."""
    tip = set()
    for dx, dy in shapes.pencil_tip(size):
        for i in range(zoom):
            for j in range(zoom):
                tip.add((x + dx * zoom + i, y + dy * zoom + j))
    ring = {(px + ex, py + ey) for px, py in tip
            for ex, ey in ((1, 0), (-1, 0), (0, 1), (0, -1))} - tip
    for px, py in ring:
        if 0 <= px < c.w and 0 <= py < c.h:
            c.put(px, py, contrasting(c.get(px, py)))
    if color is None:
        return
    if len(color) == 4 and color[3] == 0:      # see-through: a small checker, so it never disappears
        for px, py in tip:
            if 0 <= px < c.w and 0 <= py < c.h:
                c.put(px, py, CHECKER[(px + py) % 2])
        return
    c.paint_mask(tip, color)
