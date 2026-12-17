"""Editing marks drawn over the slide: marching ants (and where they are
grabbed), the marching outline of selected pixels, the hover strobe on the
object a click would select, the rotation handle,
rubber bands, the text cursor and the tag that follows the pointer while
dragging."""

from __future__ import annotations

import math

from functools import lru_cache
from typing import Optional, Tuple

from ..pixels import shapes
from ..pixels.geom import Box, clamp, corners, gap, union
from ..pixels.patterns import luma_int
from ..pixels.surface import H, W, Image, Raster, Surface, picked
from ..ui import theme as T
from ..ui.frost import fill
from ..ui.widgets import text_w, tooltip

ANTS_STEP_MS = 100       # the ants march one pixel every 100 ms
ANTS_PERIOD = 4          # two white, two black

# Ants as noise: each pixel where an ant would be is white (25%), black
# (25%) or left as it is (see-through, 50%), tossed again every
# ANTS_STEP_MS. The white and the black are half see-through themselves
# (NOISE_INKS): each is blended halfway into what is under it. False
# (`--marching-ants` on the command line) draws marching ants instead,
# solid white and black.
ANTS_NOISE = True
NOISE_INKS = (T.WHITE + (128,), T.BLACK + (128,))

# The hover strobe (`strobe`) marks the object that a click would select.
# Every pixel of the object's outline shows the same one of these four
# states, and the strobe moves to the next state every STROBE_STEP_MS:
# white, unchanged, black, unchanged. None leaves the pixel as it is
# (transparent). The white and the black are 25% opaque, fainter than a
# selected object's twinkling outline, so that the hover strobe is less
# distracting.
STROBE_STEP_MS = 50
STROBE_INKS = (T.WHITE + (64,), None, T.BLACK + (64,), None)

def ants_phase(now: int) -> int:
    """The step the ants are on: it counts up every ANTS_STEP_MS (marching
    ants take it modulo ANTS_PERIOD, noise tosses again on each)."""
    return now // ANTS_STEP_MS


def _toss(a: int, b: int, step: int) -> int:
    """A coin for (a, b) at `step`: 0 white (25%), 1 black (25%), 2
    see-through (50%); the same every time it is asked, so repaints between
    steps show the same noise. (White and black as NOISE_INKS has them.)"""
    h = (a * 73856093 ^ b * 19349663 ^ step * 83492791) & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x45D9F3B) & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x45D9F3B) & 0xFFFFFFFF
    h ^= h >> 16
    return min(h % 4, 2)


def _noise(c: Surface, pixels, step: int) -> None:
    """Noise on these canvas pixels, each tossed for where it is. A pixel
    named twice (a path closes on its first, a lasso crosses itself) is
    drawn once: its white or black is half see-through, and would double."""
    for px, py in dict.fromkeys(pixels):
        t = _toss(px, py, step)
        if t < 2:
            c.put(px, py, NOISE_INKS[t])


def strobe_phase(now: int) -> int:
    """The hover strobe's current step, which increases by one every
    STROBE_STEP_MS."""
    return now // STROBE_STEP_MS


def strobe_ink(step: int):
    """The ink that the hover strobe puts on every pixel of the outline at
    `step`: an ink from STROBE_INKS, or None, which leaves the pixels as
    they are."""
    return STROBE_INKS[step % len(STROBE_INKS)]


def outline_pixels(box: Box, within: Optional[Box] = None) -> list:
    """The outermost pixels of `box`, each named once: the top line, the
    bottom line, then the two side walls between them. `within`: only the
    pixels inside this box (the canvas, because zoomed in, a box can be
    many times its size)."""
    x, y, w, h = box
    if w <= 0 or h <= 0:
        return []
    x1, y1 = x + w - 1, y + h - 1
    xs, ys, sides, rows = range(x, x1 + 1), range(y + 1, y1), sorted({x, x1}), sorted({y, y1})
    if within is not None:
        wx, wy, ww, wh = within
        xs = range(max(x, wx), min(x1, wx + ww - 1) + 1)
        ys = range(max(y + 1, wy), min(y1 - 1, wy + wh - 1) + 1)
        sides = [px for px in sides if wx <= px < wx + ww]
        rows = [py for py in rows if wy <= py < wy + wh]
    return [(px, py) for py in rows for px in xs] + [(px, py) for py in ys for px in sides]


def strobe(c: Surface, box: Box, step: int = 0) -> Box:
    """The hover strobe on the outermost pixels of `box`, which is the box
    of an object that a click would select. All of the pixels strobe
    together through STROBE_INKS. A selected object's twinkling outline
    changes pixel by pixel, while the hover strobe changes all at once, so
    the two can be told apart at a glance."""
    ink = strobe_ink(step)
    if ink is not None:
        for px, py in outline_pixels(box, (0, 0, c.w, c.h)):
            c.put(px, py, ink)
    return box


def ants(c: Surface, box: Box, phase: int = 0) -> Box:
    """Marching ants on the outermost pixels of `box` (one frame of them):
    two white, two black, repeating, so they look the same on any slide.
    Every selection outline, dragged box and marquee is drawn by this.
    The noise of a pixel depends only on where the pixel is, so the noise
    is drawn on the pixels within the canvas alone: an object many times
    wider than the slide costs no more than an object the size of the slide."""
    if ANTS_NOISE:
        _noise(c, outline_pixels(box, (0, 0, c.w, c.h)), phase)
    else:
        _ants_on(c, shapes.polyline_points(corners(box), closed=True), phase)
    return box


def _ants_on(c: Surface, pixels, phase: int, by_place: bool = False) -> None:
    """Ants on these canvas pixels: the noise (`ANTS_NOISE`), or two white
    and two black, repeating, counted along them (`by_place`: by where each
    is, for pixels in no order)."""
    if ANTS_NOISE:
        _noise(c, pixels, phase)
        return
    for n, (px, py) in enumerate(pixels):
        c.put(px, py, T.WHITE if ((px + py if by_place else n) + phase) % ANTS_PERIOD < 2 else T.BLACK)


def region_ants(c: Surface, region, view, phase: int = 0, edge=None) -> Box:
    """Marching ants round a region of slide pixels (pixels/region.py): a
    rectangle's as every box's (`ants`); any other shape's on the outermost
    canvas pixels of what is in, two white and two black along each side as
    they run. `edge`: its canvas pixels, if already worked out."""
    if region.is_rect:
        return ants(c, view.box(region.box), phase)
    if edge is None:
        edge = region.edge(view.k, view.ox, view.oy, (view.ox, view.oy) + view.shown())
    _ants_on(c, edge, phase, by_place=True)
    return view.box(region.box)


def path_ants(c: Surface, points, phase: int = 0) -> None:
    """Marching ants along a path of canvas pixels, closed back to its
    start: the lasso while it is drawn."""
    _ants_on(c, shapes.polyline_points(list(points), closed=True), phase)


# -- the marching outline of selected pixels -------------------------------------------------------
# Selected pixels (Select pixels) have a marching outline, so that it can
# be told apart from the twinkling outline of the picture they are in, even
# where the two outlines lie on the same canvas pixels. The marching
# outline is noise in the same inks and the same mix as the twinkling
# outline, but its pattern is fixed and moves along the outline, one canvas
# pixel every ANTS_STEP_MS, clockwise around the selected pixels. The
# pattern is random along the outline, so it makes no crawling stripes over
# a dotted or dashed drawing.

# Every 4 pixels of the pattern hold white (0), black (1) and two unchanged
# pixels (2) in one of these 12 orders, chosen at random for each block. So
# the mix is exactly the twinkling outline's (25%, 25%, 50%), any 7 pixels
# in a row hold both inks, and no stretch of the outline is ever blank.
MARCH_BLOCKS = ((0, 1, 2, 2), (0, 2, 1, 2), (0, 2, 2, 1), (1, 0, 2, 2), (1, 2, 0, 2), (1, 2, 2, 0),
                (2, 0, 1, 2), (2, 0, 2, 1), (2, 1, 0, 2), (2, 1, 2, 0), (2, 2, 0, 1), (2, 2, 1, 0))


def marching() -> bool:
    """Whether selected pixels show the marching outline. With
    `--marching-ants`, they show marching ants, as every outline does."""
    return ANTS_NOISE


def march_at(n: int) -> int:
    """The pattern's pixel at place `n`, for any whole number: 0 white, 1
    black, 2 unchanged."""
    return _march_block(n >> 2)[n & 3]


@lru_cache(maxsize=1 << 16)
def _march_block(block: int) -> tuple:
    """The 4 pixels of the pattern in `block`: the same every time it is
    asked, for any whole number, so the pattern never repeats."""
    h = (block * 83492791 ^ 0x9E3779B9) & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x45D9F3B) & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x45D9F3B) & 0xFFFFFFFF
    h ^= h >> 16
    return MARCH_BLOCKS[h % len(MARCH_BLOCKS)]


def march(c: Surface, cells, phase: int = 0, below: Optional[Surface] = None) -> None:
    """The marching outline on `cells`: (px, py, n) for each canvas pixel of
    an outline, where n counts the pixels along the outline. The pattern
    moves toward larger n. `below`: the screen before any outline was drawn.
    Each pixel is first returned to what `below` has there, so the marching
    outline replaces a twinkling outline on the same pixel and is never
    blended over it."""
    w, h = c.w, c.h
    for px, py, n in cells:
        if not (0 <= px < w and 0 <= py < h):
            continue
        if below is not None:
            c.put(px, py, below.get(px, py))
        at = n - phase
        t = _march_block(at >> 2)[at & 3]
        if t < 2:
            c.put(px, py, NOISE_INKS[t])


def box_cells(box: Box, within: Box) -> list:
    """The outermost pixels of `box` as cells for `march`, counted clockwise
    from the top-left corner. `within`: only the pixels inside this box."""
    x, y, w, h = box
    if w <= 0 or h <= 0:
        return []
    x1, y1 = x + w - 1, y + h - 1
    wx, wy, ww, wh = within
    xs = range(max(x, wx), min(x1, wx + ww - 1) + 1)
    ys = range(max(y + 1, wy), min(y1 - 1, wy + wh - 1) + 1)
    top, right, bottom = 0, w - 1, w - 1 + h - 1
    left = bottom + w - 1
    cells = []
    if wy <= y < wy + wh:
        cells += [(px, y, top + px - x) for px in xs]
    if wx <= x1 < wx + ww:
        cells += [(x1, py, right + py - y) for py in ys]
    if y1 != y and wy <= y1 < wy + wh:
        cells += [(px, y1, bottom + x1 - px) for px in xs]
    if x1 != x and wx <= x < wx + ww:
        cells += [(x, py, left + y1 - py) for py in ys]
    return cells


def march_box(c: Surface, box: Box, phase: int = 0, below: Optional[Surface] = None) -> Box:
    """The outline of a rectangle of selected pixels on the outermost pixels
    of `box`: the marching outline, or marching ants with `--marching-ants`."""
    if not marching():
        return ants(c, box, phase)
    march(c, box_cells(box, (0, 0, c.w, c.h)), phase, below)
    return box


def march_path(c: Surface, points, phase: int = 0, below: Optional[Surface] = None) -> None:
    """The outline along a path of canvas pixels, closed back to its start
    (the lasso while it is drawn): the marching outline, or marching ants
    with `--marching-ants`."""
    if not marching():
        path_ants(c, points, phase)
        return
    cells = {}
    for n, p in enumerate(shapes.polyline_points(list(points), closed=True)):
        cells.setdefault(p, n)           # a pixel that the path crosses twice keeps its first place
    march(c, [(px, py, n) for (px, py), n in cells.items()], phase, below)


# -- what is wholly off the slide ----------------------------------------------------------------
# An object no pixel of whose box is on the slide cannot be seen at 1x or
# zoomed in. It shows as a shadow on the screen's edge on its side: a line
# one pixel thick, as long as the object is there. The shadow blinks white
# and black, so that it shows on any slide. It blinks twice when the slide
# is visited, or when an object has just moved wholly off the slide, and
# then it disappears: a shadow that kept blinking would pull the eye to the
# edge of the screen. A sign only: it grabs nothing, and the 50% view (the
# wheel, out from 1x) is where the object itself is.
SHADOW_MS = 500          # a shadow is white this long, then black this long
SHADOW_BLINKS = 2        # then it disappears
SHADOW_MIN = 4           # a shadow is never shorter, and so long at a corner


def off_slide(box: Box) -> str:
    """The sides of the slide `box` (slide pixels) lies wholly beyond: "w",
    "e", "n", "s", two of them beyond a corner ("nw"), or "" if any of it
    is on the slide."""
    x, y, w, h = box
    return ("n" if y + h <= 0 else "s" if y >= H else "") + ("w" if x + w <= 0 else "e" if x >= W else "")


def _shadow_span(lo: int, hi: int, room: int) -> Tuple[int, int]:
    """Where along an edge `room` pixels long a shadow runs, for what is
    from `lo` to `hi` (canvas pixels, `hi` not included) along it: cut to
    the edge, never shorter than SHADOW_MIN, and at the end of the edge
    for what is wholly past it (beyond a corner)."""
    a, b = max(lo, 0), min(hi, room)
    if a >= b:                                   # wholly past an end of the edge
        return (0, SHADOW_MIN) if hi <= 0 else (room - SHADOW_MIN, room)
    if b - a < SHADOW_MIN:
        a = clamp(room - SHADOW_MIN, 0, a - (SHADOW_MIN - (b - a)) // 2)
        b = a + SHADOW_MIN
    return a, b


def shadow_lines(box: Box, view) -> list:
    """The shadows of an object wholly off the slide, as boxes of canvas
    pixels one pixel thick: on the left or right edge of the screen as far
    down as the object is, on the top or bottom edge as far across; both,
    SHADOW_MIN long, at the corner it lies beyond. None for an object any
    of which is on the slide."""
    sides = off_slide(box)
    if not sides:
        return []
    x, y, w, h = view.box(box)
    out = []
    for side in sides:
        if side in "we":
            a, b = _shadow_span(y, y + h, H)
            out.append((0 if side == "w" else W - 1, a, 1, b - a))
        else:
            a, b = _shadow_span(x, x + w, W)
            out.append((a, 0 if side == "n" else H - 1, b - a, 1))
    return out


def edge_shadows(c: Surface, boxes, view, age: int) -> None:
    """The shadows of these objects' boxes (slide pixels), those of them
    wholly off the slide, `age` ms into their blinks: white, then black."""
    ink = T.WHITE if (age // SHADOW_MS) % 2 == 0 else T.BLACK
    for box in boxes:
        for line in shadow_lines(box, view):
            c.fill_rect(*line, ink)


# -- the 50% view: the slide's frame, and what would be missed ------------------------------------
FAINT_MIN = 7            # the mark round an object that would be missed is at least this big, each way


def slide_frame(c: Surface, box: Box) -> None:
    """The slide's edge in the 50% view, `box` being the slide in canvas
    pixels: a line just outside it, so that a slide the color of what is
    around it still shows, and so that it is plain where an object that
    straddles the edge will be cut."""
    x, y, w, h = box
    c.frame(x - 1, y - 1, w + 2, h + 2, T.EDGE)


def faint_box(box: Box) -> Box:
    """Where the mark of an object that would be missed runs, `box` being
    the object in canvas pixels: one pixel outside it all round, and never
    smaller than FAINT_MIN each way, the object in its middle. A click
    inside it takes the object, which has no pixel of its own to click."""
    x, y, w, h = box
    x, y, w, h = x - 1, y - 1, w + 2, h + 2
    if w < FAINT_MIN:
        x, w = x - (FAINT_MIN - w) // 2, FAINT_MIN
    if h < FAINT_MIN:
        y, h = y - (FAINT_MIN - h) // 2, FAINT_MIN
    return (x, y, w, h)


def faint_mark(c: Surface, box: Box) -> Box:
    """The mark round an object that would be missed in the 50% view (a
    see-through one, a single pixel off the slide: doc/render.py,
    FAINT_PIXELS): a dotted box, every other pixel of it drawn, white and
    black by turns, standing still. Returns its box (`faint_box`)."""
    mark = faint_box(box)
    path = shapes.polyline_points(corners(mark), closed=True)
    for n, (px, py) in enumerate(dict.fromkeys(path)):
        if n % 2 == 0:
            c.put(px, py, T.WHITE if n % 4 == 0 else T.BLACK)
    return mark


def handle(c: Surface, x: int, y: int) -> None:
    """A 3x3 white ring in a black keyline; the center stays open (a
    polygon's points, a distorted picture's corners)."""
    c.frame(x - 2, y - 2, 5, 5, T.BLACK)
    c.frame(x - 1, y - 1, 3, 3, T.WHITE)


def on_handle(px: int, py: int, x: int, y: int) -> bool:
    """Is canvas pixel (px, py) on the handle centered on canvas pixel
    (x, y)? A press on the 3x3 white ring or its open center grabs the
    handle, at every zoom. A press on the black keyline never grabs the
    handle."""
    return abs(px - x) <= 1 and abs(py - y) <= 1


# -- grabbing the ants -------------------------------------------------------------------------
GRAB_CORNER = 2          # the ants this far along from a corner grab the corner


def grab_at(box: Box, px: int, py: int) -> str:
    """Which walls of `box` (canvas pixels, the ants on its outermost
    pixels) canvas pixel (px, py) grabs: "n", "s", "w", "e", two of them
    ("nw", "se", ...) at a corner, or "". Only the ants grab; the corner
    ant and the GRAB_CORNER ants next
    to it along each side grab the corner, fewer on a short side, so that
    the middle of every wall still grabs that wall alone. Nothing further
    in grabs, so
    the inside is always free (to move, to draw on). A box with no inside
    (under 3 pixels either way) has no walls to grab: it is grabbed whole."""
    x, y, w, h = box
    if w < 3 or h < 3:
        return ""
    x1, y1 = x + w - 1, y + h - 1
    if not (x <= px <= x1 and y <= py <= y1) or (x < px < x1 and y < py < y1):
        return ""
    v = "n" if py <= y else "s" if py >= y1 else ""
    hz = "w" if px <= x else "e" if px >= x1 else ""
    if v and not hz:
        hz = _near_end(px, x, x1, "w", "e")
    elif hz and not v:
        v = _near_end(py, y, y1, "n", "s")
    return v + hz


def _near_end(p: int, lo: int, hi: int, a: str, b: str) -> str:
    """`a` if p is near enough lo to grab that corner, `b` if hi, else "".
    The corners reach GRAB_CORNER pixels along a side, less on a short
    one, always leaving its middle pixel to the wall."""
    reach = min(GRAB_CORNER, (hi - lo - 2) // 2)
    return a if p <= lo + reach else b if p >= hi - reach else ""


def grab_pointer(walls: str) -> str:
    """The pointer over these walls: "wall_n".."wall_e" or "corner_nw"..
    "corner_se", drawn as a grabber on the ants themselves (`grabber`)."""
    return f"corner_{walls}" if len(walls) == 2 else f"wall_{walls}"


GRAB_BAR = 15            # a wall's grabber, along the wall
GRAB_ARM = 9             # a corner's grabber, each arm from the corner pixel
FOLD_BAR = 8             # a mirror line's grabber, across the line (9 across a dotted one)
FOLD_ALPHA = 128         # a mirror line at rest: half see-through; solid while it can be grabbed or is dragged


def _light(color) -> bool:
    """Is this color nearer white than black, to the eye?"""
    return luma_int(*color[:3]) >= 128


def contrasting(c: Surface, x: int, y: int):
    """Black on a light pixel, white on a dark one: what Mirror's lines put
    at canvas pixel (x, y) to show against the drawing there. They are
    drawn before the ants, so what they read is the drawing, which holds
    still, never the ants, which march."""
    inside = 0 <= x < c.w and 0 <= y < c.h
    return T.BLACK if inside and _light(c.get(x, y)) else T.WHITE


def _keylined(c: Surface, on, keyline, ink=T.WHITE) -> None:
    """Pixels `on` in `ink` (white or black), with the other round them
    (`keyline`). A grabber on the ants is white in black, as the rotation
    handle is: the ants are themselves white and black, so a solid bar
    shows on them whatever the slide, and nothing about it changes as they
    march. A grabber on an outline takes whichever contrasts with the
    outline's color (`grab_slide_pixels`)."""
    on = set(on)
    edge = T.BLACK if ink == T.WHITE else T.WHITE
    for p in set(keyline) - on:
        c.put(*p, edge)
    for p in on:
        c.put(*p, ink)


def _round(on) -> set:
    """Every pixel touching one of `on`, diagonals too."""
    return {(x + i, y + j) for x, y in on for i in (-1, 0, 1) for j in (-1, 0, 1)}


def grabber_ink(under: Optional[Surface], on) -> tuple:
    """The grabber's own color on the outline (`_keylined`): black, white
    round it, where most of what it lies on is light (a white outline, a
    pale picture), white, black round it, elsewhere, so that it always
    shows. `under`: the screen as it was before any mark was drawn, so the
    outline's own twinkling changes nothing."""
    if under is None or not on:
        return T.WHITE
    light = sum(1 for x, y in on if 0 <= x < under.w and 0 <= y < under.h and _light(under.get(x, y)))
    return T.BLACK if 2 * light > len(on) else T.WHITE


def grabber(c: Surface, kind: str, box: Box, at: Tuple[int, int], under: Optional[Surface] = None) -> None:
    """What the pointer is over a wall or a corner of `box` (canvas pixels),
    drawn on the ants themselves: a solid bar GRAB_BAR long along the
    wall, centered where the pointer is along it and kept on the wall, or
    the corner, solid arms GRAB_ARM long along both its walls; white with
    black round it, or black with white round it on what is mostly light
    (`grabber_ink`, `_keylined`). It lies where the ants are, so it is on
    the screen wherever the box is, against an edge too."""
    x, y, w, h = box
    x1, y1 = x + w - 1, y + h - 1
    walls = kind.split("_", 1)[1]
    if len(walls) == 2:
        cx, sx = (x, 1) if "w" in walls else (x1, -1)
        cy, sy = (y, 1) if "n" in walls else (y1, -1)
        on = [(cx + sx * i, cy) for i in range(min(GRAB_ARM, w))] + \
             [(cx, cy + sy * j) for j in range(min(GRAB_ARM, h))]
    elif walls in ("n", "s"):
        half = GRAB_BAR // 2
        mid = clamp(at[0], x + half, x1 - half) if w > GRAB_BAR else x + w // 2
        row = y if walls == "n" else y1
        on = [(i, row) for i in range(max(x, mid - half), min(x1, mid + half) + 1)]
    else:
        half = GRAB_BAR // 2
        mid = clamp(at[1], y + half, y1 - half) if h > GRAB_BAR else y + h // 2
        col = x if walls == "w" else x1
        on = [(col, j) for j in range(max(y, mid - half), min(y1, mid + half) + 1)]
    _keylined(c, on, _round(on), grabber_ink(under, on))


def grab_slide_pixels(c: Surface, view, pixels, outline) -> None:
    """A grabber on slide pixels (a polygon's or a line's point, a
    polygon's side): at any zoom the whole block each covers, black on a
    light outline (`outline`, its color) and white on a dark one, the other
    round it, so it shows on the line it lies on, at any angle. The color
    is the object's own, not read off the screen, so a dashed outline, or
    the ants nearby, change nothing."""
    on = set()
    for x, y in pixels:
        bx, by = view.block(x, y)
        k = view.k
        on |= {(bx + i, by + j) for i in range(k) for j in range(k)}
    _keylined(c, on, _round(on), T.BLACK if _light(outline) else T.WHITE)


def fold_grabber(c: Surface, axis: str, box: Box, lines: Tuple[int, int], at: Tuple[int, int]) -> None:
    """What the pointer is over a mirror line where it meets the ants: a
    short bar on the ants across the line (`lines`, the canvas columns
    or rows it is drawn in), at the end nearer the pointer; white, black
    round it (`_keylined`)."""
    x, y, w, h = box
    a, b = lines
    reach = FOLD_BAR // 2 if a == b else FOLD_BAR // 2 - 1      # as many each side of the line
    lo, hi = a - reach, b + reach
    if axis == "x":
        row = y if at[1] <= y + h // 2 else y + h - 1
        on = [(i, row) for i in range(max(x, lo), min(x + w - 1, hi) + 1)]
    else:
        col = x if at[0] <= x + w // 2 else x + w - 1
        on = [(col, j) for j in range(max(y, lo), min(y + h - 1, hi) + 1)]
    _keylined(c, on, _round(on))


ROTATE_GAP = 8             # the rotation handle sits this far above the selection


def rotation_handle_at(box: Box) -> Tuple[int, int]:
    """Where the round rotation handle is: above the middle of the top side,
    or below the bottom when there is no room above."""
    x, y, w, h = box
    return (x + (w - 1) // 2, y - ROTATE_GAP if y - ROTATE_GAP >= 2 else y + h - 1 + ROTATE_GAP)


def round_handle(c: Surface, x: int, y: int) -> None:
    """The rotation handle: a corner handle with its corners rounded off."""
    for i, j in ((-1, -2), (0, -2), (1, -2), (-1, 2), (0, 2), (1, 2),
                 (-2, -1), (-2, 0), (-2, 1), (2, -1), (2, 0), (2, 1)):
        c.put(x + i, y + j, T.BLACK)
    c.frame(x - 1, y - 1, 3, 3, T.WHITE)


def selection_box(obj, view) -> Box:
    """Where an object's ants run, in canvas pixels: its outermost pixels."""
    return view.box(obj.box())


def caret_place(obj, index: int):
    """(x, y) of the top-left of the cell at `index` in a text of one or more
    lines."""
    return _cell(obj, index)[:2]


def _cell(obj, index: int, width_of: str = ""):
    """The cell at `index` in a text, as wide as the character `width_of`
    (none: 0) is: (x, y, w, h) on the slide, and (column, row) in the
    font's own pixels, from the text's top-left."""
    font = obj.bitmap_font()
    start = obj.text.rfind("\n", 0, index) + 1
    line = obj.text.count("\n", 0, index)
    fx = font.line_offsets(obj.text, obj.align)[line] + font.line_width(obj.text[start:index])
    fy = line * font.line_h
    x0, y0 = obj.at_x(fx), obj.line_top(line)
    w = obj.at_x(fx + font.glyph(width_of)[0]) - x0 if width_of else 0
    h = obj.at_y(fy + font.line_h) - obj.at_y(fy)
    return obj.x + x0, obj.y + y0, max(1, w) if width_of else 0, max(1, h), fx, fy


def caret_at(obj, x: int, y: int) -> int:
    """The index of the character whose cell holds slide pixel (x, y), for an
    upright text: the nearest line, and on it the character under x, or the
    end of the line if x is beyond it."""
    font = obj.bitmap_font()
    lines = obj.text.split("\n")
    n = clamp(math.floor((y - obj.y + 0.5) / obj.line_step()), 0, len(lines) - 1)
    px = (x - obj.x + 0.5) / obj.sx - font.line_offsets(obj.text, obj.align)[n]     # in the font's pixels
    col = across = 0
    for ch in lines[n]:
        across += font.glyph(ch)[0]
        if px < across:
            break
        col += 1
    return sum(len(line) + 1 for line in lines[:n]) + col


def caret_end(c: Surface, obj, index: Optional[int] = None) -> None:
    """The block that marks where typing goes, after the last character of a
    line; scales with the font."""
    cx, cy, w, h, _fx, _fy = _cell(obj, len(obj.text) if index is None else index, "M")
    c.fill_rect(cx, cy, w, h, obj.color)


def caret_on(c: Surface, obj, index: int, behind: Surface) -> None:
    """The block cursor sitting on a character: the cell in the text's color,
    the character showing the slide behind it. At the end of a line it sits
    after it, as at the end of the text."""
    ch = obj.text[index]
    if ch == "\n":
        caret_end(c, obj, index)
        return
    font = obj.bitmap_font()
    cx, cy, w, h, fx, fy = _cell(obj, index, ch)
    c.fill_rect(cx, cy, w, h, obj.color)
    down = cy - obj.y - obj.at_y(fy)                   # the gaps above its line
    for px, py in font.pixels(ch):
        x0, y0 = obj.x + obj.at_x(fx + px), obj.y + obj.at_y(fy + py) + down
        for y in range(y0, max(y0 + 1, obj.y + obj.at_y(fy + py + 1) + down)):
            for x in range(x0, max(x0 + 1, obj.x + obj.at_x(fx + px + 1))):
                if 0 <= x < c.w and 0 <= y < c.h:
                    c.take_pixels(behind, (y * c.w + x,))


# ---------------------------------------------------------------------------
# The tag by the pointer
# ---------------------------------------------------------------------------
def beyond_corner(px: int, py: int, w: int, h: int, right: bool, down: bool) -> Tuple[int, int]:
    """Where a tag `w` by `h` goes, just beyond the corner being dragged at
    (px, py), on its outside (`right`, `down`: the way the corner faces)."""
    return (px + 6 if right else px - w - 2), (py + 4 if down else py - h - 3)


def corner_tag(c: Surface, px: int, py: int, text: str, right: bool, down: bool) -> Box:
    """A size tag just beyond the corner being dragged, on its outside."""
    return tooltip(c, *beyond_corner(px, py, text_w(text) + 4, TAG_H, right, down), text, frosted=True)


TAG_H = 9                         # a tag's height (widgets.tooltip)
SCALE_INK = (128, 128, 128)       # the scale tag's letters and outline: reads on black and on white


def scale_tag(c: Surface, px: int, py: int, text: str, right: bool, down: bool) -> Box:
    """The scale a snapping picture's walls are dragged to (`1.3x`), just
    beyond the corner being dragged: Nano letters and a one-pixel outline
    in 50% gray (SCALE_INK) on the color behind everything (black in Dark,
    white in Light), so it reads the same in either mode."""
    font = T.tiny()
    color = SCALE_INK
    w, h = font.line_width(text) + 4, font.line_h + 3
    x, y = beyond_corner(px, py, w, h, right, down)
    x, y = clamp(x, 1, c.w - w - 1), clamp(y, 1, c.h - h - 1)
    c.fill_rect(x, y, w, h, T.BACK)
    c.frame(x, y, w, h, color)
    c.text(x + 2, y + 2, text, font, color)
    return (x, y, w, h)


def box_tag(c: Surface, box: Box, text: str) -> Box:
    """A position tag just beyond the bottom-right corner of what is moved."""
    return tooltip(c, box[0] + box[2] + 4, box[1] + box[3] + 2, text, frosted=True)


def start_tag(c: Surface, box: Box, number: int, lit: bool) -> Box:
    """A GIF's click number (`1`), while the GIF PLAYBACK box is open: Nano
    digits in a small tag at the top-left corner of the GIF's box, kept on
    the screen. The tag of a GIF that the box changes (`lit`) is in the
    selection color; every other tag is a panel with a black or white
    outline, as the drag tag is."""
    font = T.tiny()
    text = str(number)
    w, h = font.line_width(text) + 4, font.line_h + 3
    x, y = clamp(box[0], 1, c.w - w - 1), clamp(box[1], 1, c.h - h - 1)
    c.frame(x - 1, y - 1, w + 2, h + 2, T.BACK)
    fill(c, x, y, w, h, T.SEL if lit else T.BG, frosted=not lit)
    c.text(x + 2, y + 2, text, font, T.SEL_TEXT if lit else T.TEXT)
    return (x, y, w, h)


# -- the Enter mark: a selected text, GIF or bitmap says that Enter (or a click here) edits it ---------
ENTER_GLYPH = ("......#",
               "......#",
               "..#...#",
               ".##...#",
               "#######",
               ".##....",
               "..#....")
ENTER_W, ENTER_H = len(ENTER_GLYPH[0]) + 2, len(ENTER_GLYPH) + 2      # with its outline
# Its pixels relative to the top-left of its box: the glyph, and its outline.
ENTER_LIT = frozenset((1 + i, 1 + j) for j, row in enumerate(ENTER_GLYPH) for i, ch in enumerate(row) if ch == "#")
ENTER_EDGE = frozenset((x + i, y + j) for x, y in ENTER_LIT for i in (-1, 0, 1) for j in (-1, 0, 1)) - ENTER_LIT
ENTER_PIXELS = ENTER_LIT | ENTER_EDGE
ENTER_GAP = 2            # how far its nearest pixel is from the selection box, and at least from the rotation handle
ENTER_REACH = 8          # how far round the selection's corner its place is looked for


def enter_mark(c: Surface, x: int, y: int) -> None:
    """The down-and-left arrow of the Enter key, white in a black outline so
    that it shows on any slide; (x, y) is the top-left of its box."""
    for pts, color in ((ENTER_EDGE, T.BLACK), (ENTER_LIT, T.WHITE)):
        for i, j in pts:
            if 0 <= x + i < c.w and 0 <= y + j < c.h:
                c.put(x + i, y + j, color)


# The places tried round the corner, as offsets of the mark's box from it,
# nearest first (by its middle): the first that keeps every rule is the one.
_ENTER_TRIES = sorted(((ox, oy) for oy in range(-ENTER_H - ENTER_REACH, ENTER_REACH + 1)
                       for ox in range(-ENTER_W - ENTER_REACH, ENTER_REACH + 1)),
                      key=lambda o: ((2 * o[0] + ENTER_W - 1) ** 2 + (2 * o[1] + ENTER_H - 1) ** 2, o))


@lru_cache(maxsize=64)
def enter_mark_box(sel: Box, screen: Box, handle: Optional[Tuple[int, int]] = None) -> Box:
    """Where the Enter mark goes for a selection box (canvas pixels: for a
    turned one, the box round its outline), by one rule for every case.
    `handle`: where the rotation handle is, if not where an upright box
    has it. Of the places on `screen` round the selection's
    lower-right corner, it takes the one that best keeps, in this order:
    clear of the rotation handle (its nearest pixel at least ENTER_GAP from
    it) and its box clear of the ants and the pixel outside them; its nearest pixel exactly ENTER_GAP from the selection
    box; its middle
    as near that corner as can be. The glyph's own shape counts, not its
    box. Where the corner is off the screen (the selection near or past an
    edge, or scrolled out of view), the corner is taken at the nearest
    place inside the screen, so the mark is always on the screen."""
    x, y, w, h = sel
    sx, sy, sw, sh = screen
    tx = clamp(sx + sw - 1, sx, x + w - 1)       # the corner, on the screen
    ty = clamp(sy + sh - 1, sy, y + h - 1)
    centers = [handle if handle is not None else rotation_handle_at(sel)]
    reach = 2 + ENTER_GAP - 1                         # the handle's half-width, and the gap
    crowded = {(hx + i, hy + j) for hx, hy in centers
               for i in range(-reach, reach + 1) for j in range(-reach, reach + 1)}
    best, place = None, (tx, ty)
    for dx, dy in _ENTER_TRIES:
        ox, oy = tx + dx, ty + dy
        if not (sx <= ox <= sx + sw - ENTER_W and sy <= oy <= sy + sh - ENTER_H):
            continue
        pts = [(ox + i, oy + j) for i, j in ENTER_PIXELS]
        crowds = not crowded.isdisjoint(pts) or _on_walls((ox, oy, ENTER_W, ENTER_H), sel)
        near = min(gap(sel, p) for p in pts)
        score = (crowds, abs(near - ENTER_GAP))
        if score == (False, 0):
            return (ox, oy, ENTER_W, ENTER_H)         # the nearest place that keeps every rule
        if best is None or score < best:              # else the nearest that keeps the most
            best, place = score, (ox, oy)
    return (*place, ENTER_W, ENTER_H)


def _on_walls(mark: Box, sel: Box) -> bool:
    """Does the mark's box (where a click takes it) cover a pixel that
    grabs a wall of the selection (`grab_at`)?"""
    x, y, w, h = sel
    outer = (x - 1, y - 1, w + 2, h + 2)
    inner = (x + 1, y + 1, w - 2, h - 2)
    mx, my, mw, mh = mark
    inside_inner = inner[2] > 0 and inner[3] > 0 and inner[0] <= mx and inner[1] <= my \
        and mx + mw <= inner[0] + inner[2] and my + mh <= inner[1] + inner[3]
    return _overlap(mark, outer) and not inside_inner


def _overlap(a: Box, b: Box) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


# -- the drawing aids (Tools > Mirror, Tools > Tiled) -------------------------------------------
def tiles_around(obj) -> Raster:
    """The bitmap drawn in, repeated across the entire slide around itself,
    exactly as it will look as a tile. The raster leaves out the bitmap's
    own box, where the bitmap itself is drawn."""
    return _tiles(obj.rgba, obj.src_w, obj.src_h, obj.x, obj.y)


@lru_cache(maxsize=8)
def _tiles(rgba: bytes, w: int, h: int, x: int, y: int) -> Raster:
    r = Raster()
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)      # the bitmap's own box on the slide
    if (x0, y0, x1, y1) == (0, 0, W, H):
        return r
    repeated = picked(Image(w, h, rgba), [(i - x) % w for i in range(W)], [(j - y) % h for j in range(H)])
    data = bytearray(repeated.data)
    if x0 < x1:
        for j in range(y0, y1):
            data[4 * (j * W + x0):4 * (j * W + x1)] = bytes(4 * (x1 - x0))
    return r.add_image(Image(W, H, bytes(data)), 0, 0)


def fold_lines(half: int, origin: int, k: int) -> Tuple[int, int]:
    """The canvas columns (or rows) a fold at `half` half slide pixels is
    drawn in, with the view's `origin` slide pixel and zoom `k`: two side by
    side when it falls between two canvas pixels (a zipper, straddling it),
    the same one twice when it runs through the middle of one."""
    at = 2 * (half // 2 - origin) * k + (half % 2) * k     # in half canvas pixels
    return (at // 2 - 1, at // 2) if at % 2 == 0 else (at // 2, at // 2)


def mirror_folds(c: Surface, view, box: Box, folds: Tuple[int, int], across: bool, down: bool,
                 lit: str = "") -> None:
    """The lines Mirror folds about, inside the bitmap drawn in (`box`, slide
    pixels), each pixel black or white against the one it covers
    (`contrasting`), so they show on any drawing: where a fold falls between
    two pixels, a zipper of pixels on either side of it, one row on the
    left, the next on the right; where it runs through the middle of a
    pixel, a dotted line on it. At rest they are half see-through
    (FOLD_ALPHA), so the drawing reads through them; the line `lit` ("x",
    the vertical one, or "y"), which the pointer can grab or is dragging,
    is solid: what lights up is what a drag takes, and a wall's grabber
    lights none."""
    x, y, w, h = view.box(box)

    def ink(px, py, axis):
        col = contrasting(c, px, py)
        return col if axis == lit else col[:3] + (FOLD_ALPHA,)

    if across:
        a, b = fold_lines(folds[0], view.ox, view.k)
        for py in range(y, y + h):
            if a != b or (py - y) % 2 == 0:
                px = a if (py - y) % 2 == 0 else b
                c.put(px, py, ink(px, py, "x"))
    if down:
        a, b = fold_lines(folds[1], view.oy, view.k)
        for px in range(x, x + w):
            if a != b or (px - x) % 2 == 0:
                py = a if (px - x) % 2 == 0 else b
                c.put(px, py, ink(px, py, "y"))


def fold_grab_at(view, box: Box, folds: Tuple[int, int], across: bool, down: bool,
                 px: int, py: int) -> str:
    """Which of Mirror's lines canvas pixel (px, py) grabs: "x" (the vertical
    one), "y" (the horizontal one) or "". A line is grabbed on its own
    pixels where it crosses the bitmap's ants, at either end."""
    x, y, w, h = view.box(box)
    if across and py in (y, y + h - 1):
        a, b = fold_lines(folds[0], view.ox, view.k)
        if a <= px <= b:
            return "x"
    if down and px in (x, x + w - 1):
        a, b = fold_lines(folds[1], view.oy, view.k)
        if a <= py <= b:
            return "y"
    return ""