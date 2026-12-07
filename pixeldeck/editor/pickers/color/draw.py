"""Drawing the color chooser's parts: the rectangle and the strips, the
row of values, the swatches, the check box, the shape's sample."""

from __future__ import annotations

from ....doc.objects import Ellipse, Rect
from ....doc.style import Style
from ....pixels.patterns import luma_int
from ....pixels.surface import Image
from ....ui import theme as T
from ....ui.boxtext import checker, cursor, font, label, text_w
from ....ui.parts import tick_box
from .layout import (CHECKER, CUSTOM, DARK, HS_H, HS_W, KEEP, KEEP_BOX, NONE_CHANNEL, ROWS, SAMPLE, SAMPLE_RING,
                     SW, SWATCHES, hs_box, none_swatch, strip_box, swatch_spot, value_field)
from .model import hsv_rgb, hue_at, hue_column, level_at, level_row


_sample_masks = {}


def sample_masks(kind: str):
    """(outline, interior, thin line): the pixels of the sample of a
    rectangle, a circle or a polygon, across and down from the sample's
    top-left corner, SAMPLE pixels square. The outline is SAMPLE_RING
    pixels wide. A polygon's sample is a house shape: vertical sides, a
    flat base, and a 45 degree roof that ends in a single pixel. The thin
    line is every interior pixel that shares a side with an outline pixel,
    so that a diagonal line has no doubled pixels."""
    if kind not in _sample_masks:
        mid = (SAMPLE - 1) // 2
        if kind == "polygon":
            shape = {(i, j) for i in range(SAMPLE) for j in range(SAMPLE) if j >= abs(i - mid)}
            interior = {(i, j) for i, j in shape if SAMPLE_RING <= i < SAMPLE - SAMPLE_RING
                        and j < SAMPLE - SAMPLE_RING and j >= abs(i - mid) + SAMPLE_RING + 1}
        else:
            make = Ellipse if kind == "circle" else Rect
            white = (255, 255, 255, 255)
            filled = make(0, 0, SAMPLE, SAMPLE, Style(ink=white, width=SAMPLE_RING, fill=white)).raster()
            ring = make(0, 0, SAMPLE, SAMPLE, Style(ink=white, width=SAMPLE_RING)).raster()
            square = [(i, j) for i in range(SAMPLE) for j in range(SAMPLE)]
            shape = {p for p in square if filled.covers(*p)}
            interior = shape - {p for p in square if ring.covers(*p)}
        outline = shape - interior
        line = {(i, j) for i, j in interior
                if any(n in outline for n in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)))}
        _sample_masks[kind] = (frozenset(outline), frozenset(interior), frozenset(line))
    return _sample_masks[kind]


def thin_line_color(outline, interior) -> tuple:
    """The thin line between the sample's outline and its interior: black,
    or white when both colors are dark (brightness below DARK). A color
    that is missing or fully transparent does not count, so the outline of
    a hollow shape decides alone."""
    seen = [c for c in (outline, interior) if c is not None and (len(c) < 4 or c[3] > 0)]
    return T.WHITE if seen and all(luma_int(*c[:3]) < DARK for c in seen) else T.BLACK


def draw_sample(c, kind: str, x: int, y: int, outline, interior) -> None:
    """The shape's sample at (x, y): its outline, its interior, and the
    thin line between them."""
    ring, inside, line = sample_masks(kind)
    for pixels, color in ((ring, outline), (inside - line, interior), (line, thin_line_color(outline, interior))):
        if color is not None:                # a hollow shape's interior: the checkerboard shows
            c.paint_mask(((x + i, y + j) for i, j in pixels), color)


_hs_pictures = {}


BLACK_HUES = 85           # how bright the rectangle's hues are drawn at brightness 0 (of 255)
CLEAR_HUES = 128          # how strongly the hues are drawn over the checkerboard at alpha 0 (of 255)


def shown(col, i: int, j: int, dark: bool, clear: bool) -> tuple:
    """A color of the rectangle or the brightness strip at (i, j), as the
    state of the color shows it: nearly black at brightness 0, and over the
    checkerboard at alpha 0 (a darker one at both). The hues stay visible,
    because a click there brings the brightness and the alpha back."""
    if dark:
        col = tuple(b * BLACK_HUES // 255 for b in col[:3])
    if not clear:
        return tuple(col[:3])
    under = CHECKER[((i // 2) + (j // 2)) & 1]
    if dark:
        under = tuple(b // 3 for b in under)
    return tuple((under[k] * (255 - CLEAR_HUES) + col[k] * CLEAR_HUES + 127) // 255 for k in range(3))


def hs_picture(dark: bool, clear: bool):
    """The rectangle's colors at full brightness, as `shown` draws them,
    made once for each look."""
    key = (dark, clear)
    if key not in _hs_pictures:
        data = bytearray()
        for j in range(HS_H):
            s = level_at(j)
            for i in range(HS_W):
                data += bytes(shown(hsv_rgb(hue_at(i), s, 255), i, j, dark, clear)) + b"\xff"
        _hs_pictures[key] = Image(HS_W, HS_H, bytes(data))
    return _hs_pictures[key]


def empty_slot(c, x: int, y: int) -> None:
    """A swatch with no color in it: a dim checkerboard, which says empty
    (the bright one of a see-through color says see-through)."""
    for j in range(SW):
        for i in range(SW):
            c.put(x + i, y + j, T.SCROLL_TRACK if ((i // 2) + (j // 2)) & 1 else T.BACK)


def row_name(r: int, editing=None) -> str:
    """The name over row `r` of the swatches. While custom slot `editing`
    follows the color, the custom row says which, in yellow like its ring:
    what is done to the color is done to that slot."""
    return f"EDITING SLOT {editing + 1}" if r == CUSTOM and editing is not None else ROWS[r]


def draw_swatch_row(c, x: int, y: int, r: int, cols, ringed=None) -> None:
    """Row `r` of the chooser at (x, y): all its sixteen slots, filled or
    empty, in gray rings, and one ring in yellow, `ringed`: what the keys
    and the color change now (the MOST RECENT swatch the arrows are on, or
    the custom slot being edited, empty or not). It is the only ring: a
    color that is in a row twice is not ringed twice."""
    for n in range(SWATCHES):
        sx, sy = swatch_spot(x, y, r, n)
        col = cols[n] if n < len(cols) else None
        c.frame(sx - 1, sy - 1, SW + 2, SW + 2, T.EDGE)
        if col is None:
            empty_slot(c, sx, sy)
        else:
            c.fill_rect(sx, sy, SW, SW, tuple(col[:3]))
    if ringed is not None and 0 <= ringed < SWATCHES:    # over the gray rings it shares with its neighbors
        sx, sy = swatch_spot(x, y, r, ringed)
        c.frame(sx - 1, sy - 1, SW + 2, SW + 2, T.HOT)


def draw_keep(c, box, on: bool, ink) -> None:
    """The check box, as every check box is drawn, on a line of keys: its
    square, ticked when on, and its words with the `K` lit."""
    x, y = box[:2]
    tick_box(c, x, y, on, ink, T.FRONT if ink == T.TEXT else ink)
    label(c, x + KEEP_BOX + 3, y + 1, KEEP, ink)


def knob(c, x: int, y: int, w: int) -> None:
    """A strip's knob: a white line across it in black, a pixel beyond each side."""
    c.fill_rect(x - 2, y - 1, w + 4, 3, T.BLACK)
    c.hline(x - 1, y, w + 2, T.WHITE)


def draw_hsv(c, x, y, rgba_, hsv, lit, clear) -> None:
    """The rectangle, its ring, and the brightness and alpha strips, in a
    chooser at (x, y). Each is framed yellow while it has the keys (`lit`,
    a part's name). `clear`: alpha 0, the color is no color, and the
    rectangle and the brightness strip are drawn over the checkerboard
    (`shown`). At brightness 0 the rectangle is drawn nearly black."""
    h, s, v = hsv
    fx, fy, fw, fh = hs_box(x, y)
    c.blit(hs_picture(v == 0, clear), fx, fy)
    c.frame(fx - 1, fy - 1, fw + 2, fh + 2, T.HOT if lit == "field" else T.EDGE)
    rx, ry = fx + hue_column(h), fy + level_row(s)
    c.frame(rx - 2, ry - 2, 5, 5, T.BLACK)              # a ring, the color's own pixel left inside
    c.frame(rx - 1, ry - 1, 3, 3, T.WHITE)
    vx, vy, vw, vh = strip_box(x, y, 0)
    for j in range(vh):
        col = hsv_rgb(h, s, level_at(j))
        for i in range(vw):
            c.put(vx + i, vy + j, shown(col, i, j, False, clear))
    c.frame(vx - 1, vy - 1, vw + 2, vh + 2, T.HOT if lit == "brightness" else T.EDGE)
    knob(c, vx, vy + level_row(v), vw)
    ax, ay, aw, ah = strip_box(x, y, 1)
    top = hsv_rgb(h, s, v) if clear else rgba_      # no color: alpha raised gives what the ring shows
    for j in range(ah):                  # the color over the checkerboard, solid at the top
        a = level_at(j)
        for i in range(aw):
            under = CHECKER[((i // 2) + (j // 2)) & 1]
            c.put(ax + i, ay + j, tuple((under[k] * (255 - a) + top[k] * a + 127) // 255 for k in range(3)))
    c.frame(ax - 1, ay - 1, aw + 2, ah + 2, T.HOT if lit == "alpha" else T.EDGE)
    knob(c, ax, ay + level_row(rgba_[3]), aw)


def draw_values(c, x, y, rgba_, channel, lit, value, ink, clear) -> None:
    """The row of R, G, B and A boxes: dark, in a dim frame, as a field
    is while it is not typed in; the chosen one framed yellow, its letter
    too, while the row has the keys; the one being typed in, blue with a
    block cursor."""
    f = font()
    for n, name in enumerate("RGBA"):
        fx, fy, fw, fh = value_field(x, y, n)
        grayed = clear and n < 3
        chosen = lit and n == channel
        c.text(fx - 5, fy + 2, name, f, T.HOT if chosen else T.DIM if grayed else ink)
        if value is not None and value[0] == n:
            c.fill_rect(fx, fy, fw, fh, T.SEL)
            c.text(fx + 2, fy + 2, value[1], f, T.SEL_TEXT)
            cursor(c, fx + 2 + text_w(value[1]), fy + 2)
            continue
        c.fill_rect(fx, fy, fw, fh, T.BACK)
        c.frame(fx, fy, fw, fh, T.HOT if chosen else T.SCROLL_TRACK)
        digits = "%d" % rgba_[n]
        c.text(fx + fw - 2 - text_w(digits), fy + 2, digits, f, T.DIM if grayed else ink)
    draw_none_swatch(c, *none_swatch(x, y)[:2], lit and channel == NONE_CHANNEL)


def draw_none_swatch(c, x: int, y: int, ringed: bool) -> None:
    """The no color swatch: the bright checkerboard of a see-through
    color (an empty slot's is dim), ringed yellow while the keys are on it."""
    c.frame(x - 1, y - 1, SW + 2, SW + 2, T.HOT if ringed else T.EDGE)
    checker(c, x, y, SW, SW)
