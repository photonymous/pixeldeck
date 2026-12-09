"""Dither patterns and the paints that use them.

A paint answers one question: which color goes at pixel (x, y)? Patterns
are anchored to the canvas, not to the shape, so two touching shapes with
the same pattern meet without a seam. Only a gradient without dither
(`Ramp`) blends two colors into a third; every other paint takes each
pixel's color from its own colors.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Iterable, Optional, Sequence, Tuple

Color = Tuple[int, ...]          # (r, g, b) or (r, g, b, a)
Color3 = Tuple[int, int, int]    # (r, g, b) only

BLACK, WHITE = (0, 0, 0), (255, 255, 255)
SOLID_BLACK, SOLID_WHITE = (0, 0, 0, 255), (255, 255, 255, 255)     # as (r, g, b, a)

BAYER4 = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))

# '#' takes color A, '.' takes color B (or stays transparent).
TILES = {
    "hlines": ("####", "....", "....", "...."),
    "vlines": ("#...", "#...", "#...", "#..."),
    "diag":   ("...#", "..#.", ".#..", "#..."),
    "rdiag":  ("#...", ".#..", "..#.", "...#"),
    "grid":   ("####", "#...", "#...", "#..."),
    "cross":  ("#...#...", ".#.#....", "..#.....", ".#.#....",
               "#...#...", ".....#.#", "......#.", ".....#.#"),
    "brick":  ("########", "...#....", "...#....", "...#....",
               "########", ".......#", ".......#", ".......#"),
    "weave":  ("##..##..", "#..##..#", "..##..##", ".##..##.",
               "##..##..", "#..##..#", "..##..##", ".##..##."),
}

# The sixteen patterns of the dither picker, in picker order. Each has its
# own key: 1-9, 0, A-F.
PATTERNS = ["solid", "d14", "d12", "d10", "d8", "d6", "d4", "d2",
            "hlines", "vlines", "diag", "rdiag", "grid", "cross", "brick", "weave"]
PATTERN_KEYS = "1234567890ABCDEF"
GRADIENT_BANDS = 5       # a gradient's dither bands from one stop to the next, unless told
GRADIENT_ANGLE = 270     # a gradient's direction, unless told: down, from the top edge to the bottom edge
MAX_BANDS = 16           # the most dither bands from one color to the next that the Gradient box offers


def _is_dither(pattern: str) -> bool:
    """An ordered dither n/16 ("d8"), not a tile ("diag")?"""
    return pattern[0] == "d" and pattern[1:].isdigit()


def check_pattern(pattern) -> str:
    """The pattern, if it is one of PATTERNS; ValueError otherwise."""
    if pattern not in PATTERNS:
        raise ValueError(f"unknown pattern: {pattern!r}")
    return pattern


def pattern_bit(pattern: str, x: int, y: int) -> bool:
    """True where the pattern takes color A."""
    if pattern == "solid":
        return True
    if _is_dither(pattern):                              # ordered dither n/16
        return BAYER4[y & 3][x & 3] < int(pattern[1:])
    tile = TILES[pattern]
    row = tile[y % len(tile)]
    return row[x % len(row)] == "#"


def pattern_period(pattern: str) -> int:
    """How many pixels along a row before the pattern repeats."""
    if pattern == "solid":
        return 1
    if _is_dither(pattern):
        return 4
    return len(TILES[pattern][0])


def opaque(c: Optional[Color]) -> bool:
    return c is not None and (len(c) == 3 or c[3] == 255)


def rgb_bytes(c: Color) -> bytes:
    return bytes((c[0], c[1], c[2]))


def tiled_row(paint, y: int, x0: int, x1: int, period: int) -> bytes:
    """RGB bytes for pixels x0..x1-1 of row y of `paint`, whose colors repeat
    every `period` pixels along the row."""
    tile = b"".join(rgb_bytes(paint.at(x, y)) for x in range(x0, x0 + period))
    n = x1 - x0
    return (tile * (n // period + 1))[:3 * n]


# How bright red, green and blue look to the eye (ITU-R BT.601).
LUMA = (0.299, 0.587, 0.114)


def luma(r: float, g: float, b: float) -> float:
    """The brightness of a color, 0 to 255."""
    return 0.299 * r + 0.587 * g + 0.114 * b


def luma_int(r: int, g: int, b: int) -> int:
    """`luma` in whole numbers, rounded down: the same weights in thousandths."""
    return (299 * r + 587 * g + 114 * b) // 1000


class Paint:
    """Color A, optionally dithered against color B (None = see-through)."""

    __slots__ = ("a", "b", "pattern")

    def __init__(self, a: Optional[Color], b: Optional[Color] = None, pattern: str = "solid"):
        self.a, self.b, self.pattern = a, b, pattern

    def at(self, x: int, y: int) -> Optional[Color]:
        if self.pattern == "solid" or pattern_bit(self.pattern, x, y):
            return self.a
        return self.b

    def colors(self):
        if self.pattern == "solid":
            return [self.a]
        return [self.a, self.b]

    def row_bytes(self, y: int, x0: int, x1: int) -> Optional[bytes]:
        """RGB bytes for pixels x0..x1-1 of row y, or None if any is not opaque."""
        if not all(opaque(c) for c in self.colors()):
            return None
        return tiled_row(self, y, x0, x1, pattern_period(self.pattern))

    def __repr__(self):
        return f"Paint({self.a}, {self.b}, {self.pattern!r})"


class Gradient:
    """A vertical color ramp made of dither bands between color stops: the
    old form of gradient, which a deck keeps until the gradient is changed
    (doc/background.py). New gradients are `Ramp`s."""

    __slots__ = ("stops", "bands")

    def __init__(self, stops: Sequence[Tuple[int, Color]], bands: int = GRADIENT_BANDS):
        self.stops, self.bands = list(stops), bands

    def at(self, x: int, y: int) -> Optional[Color]:
        stops = self.stops
        if y <= stops[0][0]:
            return stops[0][1]
        for (y0, c0), (y1, c1) in zip(stops, stops[1:]):
            if y < y1:
                band = (y - y0) * self.bands // (y1 - y0)
                level = band * 16 // self.bands
                return c1 if BAYER4[y & 3][x & 3] < level else c0
        return stops[-1][1]

    def colors(self):
        return [c for _, c in self.stops]

    def row_bytes(self, y: int, x0: int, x1: int) -> Optional[bytes]:
        if not all(opaque(c) for c in self.colors()):
            return None
        return tiled_row(self, y, x0, x1, 4)


@dataclass(frozen=True)
class Ramp:
    """A gradient through `colors`, spaced evenly, from one edge of what it
    fills to the opposite edge. `angle` is the direction it points, in
    degrees, measured counterclockwise from pointing right: 0 points right,
    90 up, 180 left and 270 down. The first color is at the edge that the
    gradient points away from, and the last color is at the edge that it
    points to.

    Between two colors, `dither` and `smooth` choose one of four looks:

    * dither: `bands` bands of ordered dither, in the two colors only;
    * dither and smooth: Floyd-Steinberg error diffusion, in the two colors
      only, with no steps;
    * neither: `bands` flat bands, each a blend of the two colors;
    * smooth: every pixel takes the color blended between the two.

    A Ramp is a value: what it fills is given when it paints (`over`,
    `across`)."""
    colors: Tuple[Color, ...]
    bands: int = GRADIENT_BANDS
    angle: int = GRADIENT_ANGLE
    smooth: bool = False
    dither: bool = True

    def __post_init__(self):
        colors = tuple(tuple(int(v) for v in c) for c in self.colors)
        if not colors:
            raise ValueError("a gradient has no colors")
        object.__setattr__(self, "colors", tuple(c if len(c) == 4 else c[:3] + (255,) for c in colors))
        object.__setattr__(self, "angle", int(self.angle) % 360)
        object.__setattr__(self, "bands", int(self.bands))
        object.__setattr__(self, "smooth", bool(self.smooth))
        object.__setattr__(self, "dither", bool(self.dither))
        if self.bands < 1:
            raise ValueError(f"a gradient needs a band or more, not {self.bands}")

    def direction(self) -> Tuple[float, float]:
        """The way it points, one pixel long, across and down the slide."""
        a = math.radians(self.angle)
        return round(math.cos(a), 12) + 0.0, round(-math.sin(a), 12) + 0.0

    def over(self, points: Iterable[Tuple[int, int]]) -> "RampPaint":
        """The paint that runs from one edge of these pixels to the other."""
        dx, dy = self.direction()
        points = list(points)
        if not points:
            return RampPaint(self, 0.0, 0.0, (0, 0, 0, 0))
        along = [x * dx + y * dy for x, y in points]
        xs, ys = [x for x, _ in points], [y for _, y in points]
        return RampPaint(self, min(along), max(along), (min(xs), min(ys), max(xs), max(ys)))

    def across(self, x: int, y: int, w: int, h: int) -> "RampPaint":
        """The paint that runs from one edge of this rectangle to the other."""
        return self.over(((x, y), (x + w - 1, y), (x, y + h - 1), (x + w - 1, y + h - 1)))

    def rotated(self, angle: int, flip: bool = False) -> "Ramp":
        """Rotated clockwise by `angle` degrees with what it fills, after
        that was mirrored left to right (`flip`)."""
        a = 180 - self.angle if flip else self.angle
        return replace(self, angle=(a - angle) % 360)


EPSILON = 1e-9           # a pixel exactly on a band's edge is in the band that starts there


def _mix(a: Color, b: Color, f: float) -> Color:
    """The color a fraction `f` of the way from a to b."""
    return (int(a[0] + (b[0] - a[0]) * f + 0.5), int(a[1] + (b[1] - a[1]) * f + 0.5),
            int(a[2] + (b[2] - a[2]) * f + 0.5), int(a[3] + (b[3] - a[3]) * f + 0.5))


SLIDE_BOX = (0, 0, 319, 179)     # the slide's pixels (surface.W and surface.H): Floyd-Steinberg works within them


class RampPaint:
    """A Ramp painting what lies between `lo` and `hi` along its direction.
    `box` (x0, y0, x1, y1, inclusive) holds every pixel that it paints.
    Floyd-Steinberg diffuses its error across the part of that box on the
    slide, row by row, so a shape far larger than the slide costs no more
    than the slide."""

    __slots__ = ("ramp", "lo", "dx", "dy", "scale", "last", "opaque", "rows", "box", "diffused")

    def __init__(self, ramp: Ramp, lo: float, hi: float, box: Tuple[int, int, int, int]):
        self.ramp, self.lo = ramp, lo
        self.box = (max(box[0], SLIDE_BOX[0]), max(box[1], SLIDE_BOX[1]),
                    max(min(box[2], SLIDE_BOX[2]), max(box[0], SLIDE_BOX[0])),
                    max(min(box[3], SLIDE_BOX[3]), max(box[1], SLIDE_BOX[1])))
        self.dx, self.dy = ramp.direction()
        self.last = len(ramp.colors) - 1
        steps = self.last * (1 if ramp.smooth else ramp.bands)
        self.scale = steps / (hi - lo) if hi > lo else 0.0
        self.opaque = all(c[3] == 255 for c in ramp.colors)
        self.rows = {}                   # a gradient that runs across: its rows, kept (`row_bytes`)
        self.diffused = None             # Floyd-Steinberg's choice for each pixel of `box`, once worked out

    def at(self, x: int, y: int) -> Color:
        ramp, last = self.ramp, self.last
        colors = ramp.colors
        if not last:
            return colors[0]
        if ramp.smooth and ramp.dither:
            return colors[self.diffusion(x, y)]
        u = (x * self.dx + y * self.dy - self.lo) * self.scale
        if ramp.smooth:
            u = min(max(u, 0.0), last)
            k = min(int(u + EPSILON), last - 1)
            return _mix(colors[k], colors[k + 1], u - k)
        bands = ramp.bands
        step = min(max(int(u + EPSILON), 0), last * bands)
        k = min(step // bands, last - 1)
        band = step - k * bands
        if not ramp.dither:
            return _mix(colors[k], colors[k + 1], band / bands)
        return colors[k + 1] if BAYER4[y & 3][x & 3] < band * 16 // bands else colors[k]

    def colors(self):
        return list(self.ramp.colors)

    # -- Floyd-Steinberg ---------------------------------------------------------------------
    def diffusion(self, x: int, y: int) -> int:
        """Which of the colors Floyd-Steinberg gives pixel (x, y) of `box`.
        A gradient with a single color gives every pixel that color."""
        if not self.last:
            return 0
        if self.diffused is None:
            self.diffused = self.diffuse()
        x0, y0, x1, y1 = self.box
        x, y = min(max(x, x0), x1), min(max(y, y0), y1)
        return self.diffused[(y - y0) * (x1 - x0 + 1) + x - x0]

    def diffuse(self) -> bytearray:
        """Each pixel of `box`, row by row from the top, takes whichever of
        the two colors around it is nearer to its blended color plus the
        error carried to it, and passes its own error on: 7/16 to the pixel
        after it, and 3/16, 5/16 and 1/16 to the three pixels below. A
        gradient with a single color gives every pixel that color."""
        colors = [tuple(float(v) for v in c) for c in self.ramp.colors]
        last = self.last
        x0, y0, x1, y1 = self.box
        w = x1 - x0 + 1
        out = bytearray(w * (y1 - y0 + 1))
        if not last:
            return out
        scale = self.scale               # smooth: one step from one color to the next
        du = self.dx * scale
        here = [[0.0] * 4 for _ in range(w + 2)]
        o = 0
        for y in range(y0, y1 + 1):
            below = [[0.0] * 4 for _ in range(w + 2)]
            u = (x0 * self.dx + y * self.dy - self.lo) * scale
            for i in range(1, w + 1):
                v = 0.0 if u < 0.0 else last if u > last else u
                k = int(v + EPSILON)
                if k > last - 1:
                    k = last - 1
                f = v - k
                a, b, e = colors[k], colors[k + 1], here[i]
                t = [a[n] + (b[n] - a[n]) * f + e[n] for n in range(4)]
                da = sum((t[n] - a[n]) ** 2 for n in range(4))
                db = sum((t[n] - b[n]) ** 2 for n in range(4))
                if db < da:
                    k, a = k + 1, b
                out[o] = k
                o += 1
                r, l1, l2, l3 = here[i + 1], below[i - 1], below[i], below[i + 1]
                for n in range(4):
                    err = t[n] - a[n]
                    r[n] += err * 0.4375
                    l1[n] += err * 0.1875
                    l2[n] += err * 0.3125
                    l3[n] += err * 0.0625
                u += du
            here = below
        return out

    # -- rows ----------------------------------------------------------------------------------
    def row_bytes(self, y: int, x0: int, x1: int) -> Optional[bytes]:
        if not self.opaque:
            return None
        ramp = self.ramp
        if ramp.smooth and ramp.dither and self.last:     # a single color: `run` gives that color
            colors = [bytes(c[:3]) for c in ramp.colors]
            return b"".join([colors[self.diffusion(x, y)] for x in range(x0, x1)])
        if self.dx == 0:                 # the same along the row, but for the dither's 4-pixel tile
            return tiled_row(self, y, x0, x1, 4 if ramp.dither else 1)
        if self.dy == 0:                 # every row alike, but for the dither's 4-row tile
            key = (y & 3 if ramp.dither else 0, x0, x1)
            row = self.rows.get(key)
            if row is None:
                row = self.rows[key] = self.run(y, x0, x1)
            return row
        return self.run(y, x0, x1)

    def run(self, y: int, x0: int, x1: int) -> bytes:
        """The RGB bytes of pixels x0..x1-1 of row y, as `at` gives them,
        worked out along the row at once (for every look but
        Floyd-Steinberg's)."""
        ramp, last = self.ramp, self.last
        colors = [c[:3] for c in ramp.colors]
        out = bytearray(3 * (x1 - x0))
        if not last:
            out[:] = bytes(colors[0]) * (x1 - x0)
            return bytes(out)
        u = (x0 * self.dx + y * self.dy - self.lo) * self.scale
        du = self.dx * self.scale
        o = 0
        if ramp.smooth:
            for _ in range(x1 - x0):
                v = 0.0 if u < 0.0 else last if u > last else u
                k = int(v + EPSILON)
                if k > last - 1:
                    k = last - 1
                f = v - k
                a, b = colors[k], colors[k + 1]
                out[o] = int(a[0] + (b[0] - a[0]) * f + 0.5)
                out[o + 1] = int(a[1] + (b[1] - a[1]) * f + 0.5)
                out[o + 2] = int(a[2] + (b[2] - a[2]) * f + 0.5)
                o += 3
                u += du
            return bytes(out)
        bands, top = ramp.bands, last * ramp.bands
        bayer = BAYER4[y & 3]
        dither = ramp.dither
        for x in range(x0, x1):
            step = int(u + EPSILON)
            step = 0 if step < 0 else top if step > top else step
            k = step // bands
            if k > last - 1:
                k = last - 1
            band = step - k * bands
            if dither:
                out[o:o + 3] = colors[k + 1] if bayer[x & 3] < band * 16 // bands else colors[k]
            else:
                a, b, f = colors[k], colors[k + 1], band / bands
                out[o] = int(a[0] + (b[0] - a[0]) * f + 0.5)
                out[o + 1] = int(a[1] + (b[1] - a[1]) * f + 0.5)
                out[o + 2] = int(a[2] + (b[2] - a[2]) * f + 0.5)
            o += 3
            u += du
        return bytes(out)

    def __repr__(self):
        return f"RampPaint({self.ramp}, {self.lo})"


def as_paint(paint):
    """A bare color becomes a solid Paint; paints pass through."""
    if paint is None or hasattr(paint, "at"):
        return paint
    return Paint(paint)
