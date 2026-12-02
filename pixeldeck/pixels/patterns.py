"""Dither patterns and the paints that use them.

A paint answers one question: which color goes at pixel (x, y)? Patterns
are anchored to the canvas, not to the shape, so two touching shapes with
the same pattern meet without a seam. Nothing here ever blends two colors
into a third.
"""

from __future__ import annotations

from typing import Optional, Sequence, Tuple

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
        p = pattern_period(self.pattern)
        tile = b"".join(rgb_bytes(self.at(x, y)) for x in range(x0, x0 + p))
        n = x1 - x0
        return (tile * (n // p + 1))[:3 * n]

    def __repr__(self):
        return f"Paint({self.a}, {self.b}, {self.pattern!r})"


class Gradient:
    """A vertical color ramp made of dither bands between color stops."""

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
        tile = b"".join(rgb_bytes(self.at(x, y)) for x in range(x0, x0 + 4))
        n = x1 - x0
        return (tile * (n // 4 + 1))[:3 * n]


def as_paint(paint):
    """A bare color becomes a solid Paint; paints pass through."""
    if paint is None or hasattr(paint, "at"):
        return paint
    return Paint(paint)
