"""A two-color picture enlarged 8 times by Scale2x applied three times, the
first step of RotSprite, which rotates pixel art with fewer jagged edges
than sampling the picture itself.

Scale2x (also called EPX) makes each pixel P a 2 x 2 block. With A above P,
B to its right, C to its left and D below it:

    top-left     = A if A = C, A != B and C != D; otherwise P
    top-right    = B if A = B, A != C and B != D; otherwise P
    bottom-left  = C if C = D, C != A and D != B; otherwise P
    bottom-right = D if B = D, B != A and D != C; otherwise P

So it fills the inside corner of each staircase step and leaves straight
edges as they are. It adds no colors, and it lights no pixel outside the
box around the lit pixels it starts from.

The enlarged picture is never built whole. A rotated picture needs only the
8x pixel under the center of each of its pixels, and each 8x pixel depends
only on the pixels near it, so `Enlarged8.lit` works out just the pixels
asked for, keeping each result for the next question.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Set, Tuple

TIMES = 8                     # how much bigger: Scale2x three times
_ROUNDS = 3


class Enlarged8:
    """A set of lit pixels, enlarged 8 times by Scale2x applied three times.
    Pixel (x, y) of the enlargement lies within pixel (x // 8, y // 8) of
    the original."""

    def __init__(self, lit: Iterable[Tuple[int, int]]):
        self.base: Set[Tuple[int, int]] = set(lit)
        self.known: List[Dict[Tuple[int, int], bool]] = [{} for _ in range(_ROUNDS + 1)]

    def lit(self, x: int, y: int) -> bool:
        """Is pixel (x, y) of the 8x enlargement lit?"""
        return self._at(_ROUNDS, x, y)

    def _at(self, rounds: int, x: int, y: int) -> bool:
        if rounds == 0:
            return (x, y) in self.base
        known = self.known[rounds]
        v = known.get((x, y))
        if v is not None:
            return v
        up = rounds - 1
        px, py = x >> 1, y >> 1                    # the pixel this one is a quarter of (>> floors negatives too)
        p = self._at(up, px, py)
        a = self._at(up, px, py - 1)
        b = self._at(up, px + 1, py)
        c = self._at(up, px - 1, py)
        d = self._at(up, px, py + 1)
        right, lower = x & 1, y & 1
        if not right and not lower:
            v = a if (a == c and c != d and a != b) else p
        elif right and not lower:
            v = b if (a == b and a != c and b != d) else p
        elif not right:
            v = c if (d == c and d != b and c != a) else p
        else:
            v = d if (b == d and b != a and d != c) else p
        known[(x, y)] = v
        return v
