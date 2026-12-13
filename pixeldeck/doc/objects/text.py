from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import List, Tuple

from ...pixels import font as fonts
from ...pixels.cache import MB, remembered, shared_cache
from ...pixels.geom import mask_box
from ...pixels.resample import LINEAR
from ...pixels.rotate import cos_sin, rotate_mask, rotated_box
from ...pixels.rotsprite import TIMES, Enlarged8
from ...pixels.surface import Image, Raster
from ...pixels.transform import transformed
from ..style import Style
from .base import INK, TEXT, TEXT_INK, Obj, register
from .rotatable import RotatesAboutMiddle, whole_step


ALIGNS = ("left", "center", "right")
GAP_MIN, GAP_MAX = -8, 32  # the space between a text's lines, in slide pixels
MAX_SCALE = 16           # the largest scale of a text, each way
MIN_SCALE = 1 / 16       # the smallest
# The scales a Hard text keeps to: 1/16 ... 1/2, 1, 2 ... 16.
STEPS = tuple(1 / d for d in range(MAX_SCALE, 1, -1)) + tuple(range(1, MAX_SCALE + 1))


def tidy(scale: float):
    """A scale as a text keeps it: within MIN_SCALE and MAX_SCALE, and a
    whole number as an int."""
    s = min(float(MAX_SCALE), max(MIN_SCALE, float(scale)))
    r = round(s)
    return int(r) if abs(s - r) < 1e-9 else s


def scale_label(scale) -> str:
    """A scale as it is shown: 2, 1/3, 1.37."""
    if isinstance(scale, int):
        return str(scale)
    d = 1 / scale
    if abs(d - round(d)) < 1e-6:
        return f"1/{round(d)}"
    return f"{scale:.2f}".rstrip("0").rstrip(".")


def step(scale) -> object:
    """The scale a Hard text dragged to `scale` keeps to: the nearest
    whole number, or 1/d for a whole d."""
    num, den = whole_step(scale, True)
    return tidy(min(num, MAX_SCALE) / min(den, MAX_SCALE))


def next_step(scale, by: int):
    """The next of STEPS above `scale` (`by` 1) or below it (-1); at the
    end it stays."""
    if by > 0:
        return next((v for v in STEPS if v > scale + 1e-9), scale)
    if by < 0:
        return next((v for v in reversed(STEPS) if v < scale - 1e-9), scale)
    return scale


def _half_up(v: float) -> int:
    return math.floor(v + 0.5)


# The lit pixels of a text object are computed once for each scale and
# rotation, because the bounding box is needed at every frame and computing
# the pixels is slow, especially with RotSprite. The results are cached in
# a cache that is limited in bytes. A cache limited by its number of
# entries held hundreds of megabytes after one long text object was rotated
# through many angles.
DRAWINGS_LIMIT = 24 * MB
POINT_BYTES = 72               # the approximate memory that one (x, y) point takes in a list or a tuple
_drawings = shared_cache(DRAWINGS_LIMIT)


def _points_weight(points) -> int:
    return POINT_BYTES * len(points)


@register
@dataclass(frozen=True)
class Text(RotatesAboutMiddle, Obj):
    """Text has no box: a position, a font, an X and Y scale and a color.

    A scale is a whole number, or less than 1 (a Hard text keeps to 1/2,
    1/3 ... unless Ctrl frees it), or any number for a Soft one; each way
    from 1/16 to 16. `smooth` says how its pixels are drawn at a scale that
    is not a whole number, or rotated:

    * Hard (`smooth` false): every pixel the text's color. Upright or
      rotated by quarters: made bigger, a pixel is lit if the font pixel
      under its center is (nearest); made smaller, if any font pixel whose
      center falls in it is (ink preserving), so no stroke of the font is
      lost. Rotated to any other angle: RotSprite. The font pixels are
      enlarged 8 times by Scale2x (pixels/rotsprite.py), and a pixel is lit
      if the enlarged pixel under its center is, its center taken back
      through the rotation, the mirror and the scale in a single step.
    * Soft (`smooth` true): as a Linear bitmap is drawn
      (pixels/transform.py), its font pixels blended, and so
      semi-transparent at its edges.

    It may run to several lines. Its color is the style's ink. Rotated
    (`angle`) or mirrored (`flip`) text keeps its letters and rotates its
    pixels about the middle of its lit pixels, as a bitmap does.

    `align` places each line within the width of the longest: "left",
    "center" or "right". (x, y) is the top-left of that block whatever the
    alignment, so changing it does not move the block.

    Its lines are a cell apart, scaled, so that the letters of one line rest
    on those of the next, and `line_gap` slide pixels more (-8 to 32, never
    scaled; below 0 the lines overlap, though a line never starts above the
    one before it: `gap`). The gap is added after the scaling, line by line,
    so at every scale it is exactly that many pixels.
    """
    x: int
    y: int
    text: str
    font: str = "lcd"
    sx: float = 1
    sy: float = 1
    style: Style = field(default_factory=Style)
    id: int = 0
    angle: int = 0
    flip: bool = False
    align: str = "left"
    smooth: bool = False
    line_gap: int = 0

    TYPE = "text"
    KIND = "TEXT"
    PROPS = frozenset({INK, TEXT, TEXT_INK})
    HELP = "kind.text"
    INK_NAME = "Text"

    def __post_init__(self):
        if self.align not in ALIGNS:
            raise ValueError(f"not an alignment: {self.align!r}")
        object.__setattr__(self, "sx", tidy(self.sx))
        object.__setattr__(self, "sy", tidy(self.sy))
        object.__setattr__(self, "line_gap", max(GAP_MIN, min(GAP_MAX, int(self.line_gap))))

    @property
    def blocky(self) -> bool:
        """Drawn as each font pixel a block of whole pixels: Hard, at whole
        scales."""
        return not self.smooth and isinstance(self.sx, int) and isinstance(self.sy, int)

    @property
    def color(self):
        return self.style.ink

    def bitmap_font(self):
        return fonts.font(self.font)

    def own_ink(self) -> Tuple[int, int, int, int]:
        """The box round the lit font pixels, at scale 1, from (x, y), the
        lines a cell apart (no gap)."""
        return self.bitmap_font().ink_box(self.text, 1, 1, self.align)

    def gap(self) -> int:
        """The slide pixels added between its lines: `line_gap`, except that
        a line never starts above the one before it (at least one pixel
        below its top)."""
        return max(self.line_gap, 1 - self.at_y(self.bitmap_font().line_h))

    def line_of(self, row: int) -> int:
        """Which of its lines the font's row `row` is on."""
        return row // self.bitmap_font().line_h

    def at_x(self, n: float) -> int:
        """How far right of x the font's column n starts, in slide pixels."""
        return n * self.sx if isinstance(self.sx, int) else _half_up(n * self.sx)

    def at_y(self, n: float) -> int:
        """How far below y the font's row n starts, in slide pixels."""
        return n * self.sy if isinstance(self.sy, int) else _half_up(n * self.sy)

    def ink_place(self) -> Tuple[int, int, int, int]:
        """Where the lit pixels are, upright: the box round the lit font
        pixels, scaled, and the gap between the lines added, on the slide."""
        ix, iy, iw, ih = self.own_ink()
        if not iw:
            return (self.x, self.y, 0, 0)
        g = self.gap()
        x0 = self.at_x(ix)
        y0 = self.at_y(iy) + self.line_of(iy) * g
        y1 = self.at_y(iy + ih) + self.line_of(iy + ih - 1) * g
        return (self.x + x0, self.y + y0, max(1, self.at_x(ix + iw) - x0), max(1, y1 - y0))

    def plain_points(self):
        """The lit pixels before any rotation."""
        if not self.blocky:
            return _hard_points(replace(self, x=0, y=0, id=0, angle=0, flip=False, style=Style()),
                                self.x, self.y)
        sx, sy, x, y, g = self.sx, self.sy, self.x, self.y, self.gap()
        lh = self.bitmap_font().line_h
        pts = []
        for px, py in self.bitmap_font().pixels(self.text, self.align):
            bx, by = x + px * sx, y + py * sy + (py // lh) * g
            for j in range(sy):
                for i in range(sx):
                    pts.append((bx + i, by + j))
        return pts

    def line_step(self):
        """From the top of one of its lines to the top of the next, in slide
        pixels: the cell, scaled (a fraction of a pixel, at a scale that is
        not a whole number), and the gap."""
        return self.bitmap_font().line_h * self.sy + self.gap()

    def line_top(self, line: int) -> int:
        """How far below y its line `line` starts, in slide pixels."""
        return self.at_y(line * self.bitmap_font().line_h) + line * self.gap()

    def middle(self):
        x, y, w, h = self.ink_place()
        return x + w / 2, y + h / 2

    def points(self):
        if self.smooth:
            img, x, y = self.smooth_pixels()
            return [(x + i % img.w, y + i // img.w) for i, a in enumerate(img.data[3::4]) if a]
        if not self.is_rotated:
            return self.plain_points()
        if self.angle % 90 == 0:
            return _rotated_points(self)
        return _rotsprite_points(self)

    def smooth_pixels(self) -> Tuple[Image, int, int]:
        """A Soft text's pixels, blended, and where their top-left is."""
        img, dx, dy = _smooth_at_home(replace(self, x=0, y=0, id=0))
        return img, self.x + dx, self.y + dy

    def raster(self, frame: int = 0) -> Raster:
        r = Raster()
        if self.style.ink is None:
            return r
        if self.smooth:
            img, x, y = self.smooth_pixels()
            return r.add_image(img, x, y)
        r.add_points(self.points(), self.style.ink)
        return r

    def defaults(self):
        return {"font": self.font, "sx": self.sx, "sy": self.sy, "smooth": self.smooth, "line_gap": self.line_gap,
                "ink": self.style.ink}

    def origin(self):
        return (self.x, self.y)

    def size(self):
        w, h = self.bitmap_font().measure(self.text, 1, 1)
        return self.at_x(w), self.at_y(h) + self.text.count("\n") * self.gap()

    def box(self):
        """The box hugging the lit pixels (what the marching ants follow)."""
        if self.is_rotated or self.smooth:
            pts = self.points()
            if not pts:
                return (self.x, self.y, 0, 0)
            return mask_box(pts)
        return self.ink_place()

    def own_scale(self):
        return self.sx, self.sy

    def resized(self, box):
        """The X and Y scales that make the lit pixels fill the box asked
        for, with their top-left at the box's (see `resized_in_steps`)."""
        ix, iy, iw, ih = self.own_ink()
        if not iw or not ih:
            return self
        x, y, w, h = box
        if self.is_rotated:
            if self.angle % 180 == 90:
                w, h = h, w
            elif self.angle % 90:
                bx, by, bw, bh = self.box()
                w, h = iw * self.sx * w / max(bw, 1), ih * self.sy * h / max(bh, 1)
        return replace(self, sx=tidy(w / iw), sy=tidy(h / ih)).anchored_at(x, y)

    def resized_in_steps(self, box, sides: str):
        """Dragged by the mouse, a Hard text keeps to whole scales, or 1/2,
        1/3 ... (STEPS), across and down each on its own; a Soft one takes
        any size, as a Linear bitmap does."""
        free = self.resized(box)
        if self.smooth or free is self:
            return free
        sx = step(free.sx) if free.sx != self.sx else self.sx
        sy = step(free.sy) if free.sy != self.sy else self.sy
        return replace(self, sx=sx, sy=sy).anchored_at(*box[:2])

    def original(self):
        """Untransform: its pure form, 1x across and down, upright and
        unmirrored, about its middle (where it is shown upright while it is
        typed in, made 1x there)."""
        if (self.sx, self.sy, self.angle % 360, self.flip) == (1, 1, 0, False):
            return self
        return replace(self, sx=1, sy=1, angle=0, flip=False).moved_middle(*self.middle())

    def describe(self, frame: int = 0) -> str:
        return f"TEXT {fonts.info(self.font).label} {scale_label(self.sx)}x{scale_label(self.sy)}"

    def named(self, frame: int = 0) -> str:
        """TEXT alone: the status readout does not name the font or the scale."""
        return self.KIND

    def colors(self):
        return [self.style.ink] if self.style.ink is not None else []

    def with_text(self, text: str) -> "Text":
        return replace(self, text=text)

    def line_starts(self):
        """How far each line starts from the block's left edge, in slide
        pixels (see `align`)."""
        return [self.at_x(o) for o in self.bitmap_font().line_offsets(self.text, self.align)]


@remembered(_drawings, _points_weight)
def _rotated_points(t: Text):
    return sorted(rotate_mask(t.plain_points(), t.angle, *t.middle(), t.flip))


def _rotsprite_points(t: Text):
    return [(px + t.x, py + t.y) for px, py in _rotsprite_lit(replace(t, x=0, y=0, id=0, style=Style()))]


@remembered(_drawings, _points_weight)
def _rotsprite_lit(t: Text) -> Tuple[Tuple[int, int], ...]:
    """A Hard text object rotated to an angle that is not a quarter rotation, from
    its (x, y) at (0, 0): the pixels whose centers, taken back through the
    rotation, the mirror and the scale, fall on a lit pixel of its font
    pixels enlarged 8 times by Scale2x. Its lines are placed as a Soft
    text's are (`_smooth_at_home`): each line spaced apart by the gap has
    an enlargement of its own, in its own place."""
    ix, iy, iw, ih = t.own_ink()
    if not iw:
        return ()
    pts = list(t.bitmap_font().pixels(t.text, t.align))
    x0, y0, w, h = t.ink_place()
    if t.gap() and t.line_of(iy) != t.line_of(iy + ih - 1):
        lines = {}
        for px, py in pts:
            lines.setdefault(t.line_of(py), []).append((px, py))
        parts = []
        for line in sorted(lines):
            lx, ly, lw, lh = mask_box(lines[line])
            tx, ty = t.at_x(lx), t.at_y(ly) + line * t.gap()
            tw, th = max(1, t.at_x(lx + lw) - tx), max(1, t.at_y(ly + lh) - t.at_y(ly))
            parts.append((Enlarged8(lines[line]), lx, ly, lw, lh, tx, ty, tw, th))
    else:
        parts = [(Enlarged8(pts), ix, iy, iw, ih, x0, y0, w, h)]
    cx, cy = x0 + w / 2, y0 + h / 2
    c, s = cos_sin(t.angle)
    bx, by, bw, bh = rotated_box((x0, y0, w, h), t.angle, cx, cy, t.flip)
    lit = []
    for j in range(by, by + bh):
        dy = j + 0.5 - cy
        for i in range(bx, bx + bw):
            dx = i + 0.5 - cx
            ux, uy = dx * c + dy * s, -dx * s + dy * c     # rotated back (as rotate.sample does), then mirrored
            if t.flip:
                ux = -ux
            ux, uy = cx + ux, cy + uy
            for big, lx, ly, lw, lh, tx, ty, tw, th in parts:
                if tx <= ux < tx + tw and ty <= uy < ty + th:
                    fx = lx + (ux - tx) * lw / tw              # in font pixels
                    fy = ly + (uy - ty) * lh / th
                    if big.lit(math.floor(fx * TIMES), math.floor(fy * TIMES)):
                        lit.append((i, j))
                        break
    return tuple(lit)


def _spread(own: int, shown: int) -> List[List[int]]:
    """Along one axis, for each of `own` font pixels, the `shown` pixels it
    lights: made bigger, those whose center lies on it (nearest); made
    smaller, the one its own center lies in (ink preserving)."""
    if shown >= own:
        out: List[List[int]] = [[] for _ in range(own)]
        for i in range(shown):
            out[min(own - 1, int((i + 0.5) * own / shown))].append(i)
        return out
    return [[min(shown - 1, int((k + 0.5) * shown / own))] for k in range(own)]


@remembered(_drawings, _points_weight)
def _hard_lit(t: Text) -> Tuple[Tuple[int, int], ...]:
    """A Hard text's lit pixels, upright, from its (x, y) at (0, 0)."""
    ix, iy, iw, ih = t.own_ink()
    if not iw:
        return ()
    # Scaled as one block with its lines a cell apart, then each line moved
    # down by the gaps above it.
    x0, y0 = t.at_x(ix), t.at_y(iy)
    w, h = max(1, t.at_x(ix + iw) - x0), max(1, t.at_y(iy + ih) - y0)
    across, down = _spread(iw, w), _spread(ih, h)
    g, lh = t.gap(), t.bitmap_font().line_h
    lit = set()
    for px, py in t.bitmap_font().pixels(t.text, t.align):
        dy = y0 + (py // lh) * g
        for j in down[py - iy]:
            for i in across[px - ix]:
                lit.add((x0 + i, dy + j))
    return tuple(sorted(lit))


def _hard_points(t: Text, x: int, y: int):
    return [(px + x, py + y) for px, py in _hard_lit(t)]


@remembered(_drawings, lambda got: len(got[0].data))
def _smooth_at_home(t: Text) -> Tuple[Image, int, int]:
    """A Soft text at (0, 0): its font pixels in its color, stretched,
    mirrored and rotated as a Linear bitmap is (pixels/transform.py); and
    where their top-left is."""
    ix, iy, iw, ih = t.own_ink()
    if not iw or t.style.ink is None:
        return Image(0, 0, b""), 0, 0
    ink = tuple(t.style.ink)
    color = bytes(ink[:3]) + bytes((ink[3] if len(ink) > 3 else 255,))
    pts = list(t.bitmap_font().pixels(t.text, t.align))
    x0, y0, w, h = t.ink_place()
    if t.gap() and t.line_of(iy) != t.line_of(iy + ih - 1):
        # Lines spaced apart (or overlapping): each line stretched on its
        # own and put where its gap puts it, then the whole rotated.
        return _rotated_smooth(_smooth_lines(t, pts, color, x0, y0, w, h), t, x0, y0)
    img, dx, dy = transformed(_font_image(pts, color, ix, iy, iw, ih), w, h, t.angle, t.flip, LINEAR)
    return img, x0 + dx, y0 + dy


def _font_image(pts, color: bytes, ix: int, iy: int, iw: int, ih: int) -> Image:
    """These font pixels in `color`, in their box (ix, iy, iw, ih)."""
    data = bytearray(4 * iw * ih)
    for px, py in pts:
        o = 4 * ((py - iy) * iw + (px - ix))
        data[o:o + 4] = color
    return Image(iw, ih, bytes(data))


def _smooth_lines(t: Text, pts, color: bytes, x0: int, y0: int, w: int, h: int) -> Image:
    """A Soft text upright, its lines each stretched on its own and placed
    with the gap between them, in the box (x0, y0, w, h) its lit pixels fill.
    Where lines overlap (a gap below 0) the later is laid over the earlier."""
    lines = {}
    for px, py in pts:
        lines.setdefault(t.line_of(py), []).append((px, py))
    out = bytearray(4 * w * h)
    for line in sorted(lines):
        lx, ly, lw, lh = mask_box(lines[line])
        tx, ty = t.at_x(lx), t.at_y(ly) + line * t.gap()
        tw, th = max(1, t.at_x(lx + lw) - tx), max(1, t.at_y(ly + lh) - t.at_y(ly))
        img, dx, dy = transformed(_font_image(lines[line], color, lx, ly, lw, lh), tw, th, 0, False, LINEAR)
        ox, oy = tx + dx - x0, ty + dy - y0
        for j in range(img.h):
            if not 0 <= oy + j < h:
                continue
            for i in range(img.w):
                a = img.data[4 * (j * img.w + i) + 3]
                if a and 0 <= ox + i < w:
                    o = 4 * ((oy + j) * w + ox + i)
                    out[o:o + 3] = color[:3]
                    out[o + 3] = a + out[o + 3] * (255 - a) // 255
    return Image(w, h, bytes(out))


def _rotated_smooth(img: Image, t: Text, x0: int, y0: int) -> Tuple[Image, int, int]:
    """An upright Soft text's pixels, filling its box at (x0, y0), mirrored
    and rotated as the text is."""
    if not t.is_rotated:
        return img, x0, y0
    rotated, dx, dy = transformed(img, img.w, img.h, t.angle, t.flip, LINEAR)
    return rotated, x0 + dx, y0 + dy
