"""A photograph's colors brought down to a palette of 2 to 65536 colors,
made on the spot from a number of bits, the way a JPEG comes into a deck.

The palette is a lattice, so nothing is learned from the picture and the
same bits always give the same colors. Where a well-known format has as
many bits it is that format; between them, the palettes follow the design
of the terminals' 256 colors, an even cube with a ramp of grays:

* **1 bit**: black and white. **2 bits**: four grays, as 2-bit grayscale.
* **3 bits**: RGB 1-1-1, the eight pure colors of teletext and the
  terminals. **6 bits**: RGB 2-2-2, 64 colors. **9, 12, 15 bits**: RGB
  3-3-3, 4-4-4, 5-5-5 (512, 4096, 32768 colors). Each an even cube.
* **8 bits**: the 256 colors of terminals, at their usual settings: 16 system
  colors, a 6x6x6 cube on the levels 0, 95, 135, 175, 215, 255, and 24
  grays from 8 to 238. Some system colors are colors of the cube, so it
  holds 249 colors.
* **16 bits**: RGB565, the high color of graphics hardware: 32 levels of
  red and blue, 64 of green. Only 8 of its colors are exact grays; a gray
  between is tinted by at most half a level, which dithering evens out.
* **4, 5, 7, 10, 11, 13, 14 bits**, which no format has: an even cube of
  k x k x k colors, k levels on each of red, green and blue from 0 to 255
  (k the whole cube root of 2^bits), so black and white are two of its
  corners and it holds k exact grays. What the cube leaves of the 2^bits
  goes on more grays, spread evenly between the cube's own, because a
  photograph has much that is nearly gray (10 bits: 10x10x10 + 24 grays).
  At 11 and 14 bits the grays run out, all 256 of them, before the 2^bits
  do, so those palettes are smaller (1972 and 15856 colors).
* **Gray** (black and white): 2^bits grays evenly from black to white, no
  more than the 256 there are; each pixel's gray is its brightness (the
  Rec. 601 weights, as Pillow's "L").

The nearest color to a pixel is found by rounding each of its channels to
its nearest level and, where the palette has grays besides the cube's,
comparing that with the nearest of them, and with the terminals' system
colors at 8 bits. Dithering is Floyd-Steinberg, the rows taken in turn from left
and from right so that its patterns do not run in diagonal streaks, with
the error carried in the colors' own values (sRGB, as most programs do it)
and kept within 0 to 255.

`FULL` is the setting past 16 bits: every color kept (or, in gray, every
gray). Pure Python, and fast enough for a whole slide at every keystroke.

`AUTO`, kept as the number past `FULL`, is the one palette that is learned from
the picture: the colors it was drawn in, found again from its pixels
(pixels/autopal.py). Each pixel takes its color of them and nothing is
dithered; in gray, each color is its brightness. A picture with no
palette to find, a photograph, is shown as at 16 bits, undithered.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List, Optional, Sequence, Tuple

from . import fewcolors
from .geom import clamp
from .patterns import LUMA, luma
from .surface import Image

MIN_BITS, MAX_BITS = 1, 16
FULL = MAX_BITS + 1          # past 16 bits: no palette, every color kept
AUTO = FULL + 1              # past that: the palette the picture was drawn in, found from its pixels

# Floyd-Steinberg: the share of the error each neighbor takes.
_AHEAD, _BEHIND_BELOW, _BELOW, _AHEAD_BELOW = 7 / 16, 3 / 16, 5 / 16, 1 / 16


def _cube_side(n: int) -> int:
    """The whole cube root of n: the largest k with k*k*k <= n."""
    k = round(n ** (1 / 3))
    while k * k * k > n:
        k -= 1
    while (k + 1) ** 3 <= n:
        k += 1
    return k


def _even(count: int) -> List[int]:
    """`count` values evenly from 0 to 255, both ends included."""
    return [round(255 * i / (count - 1)) for i in range(count)]


def _between(a: int, b: int, m: int) -> List[int]:
    """`m` values evenly between a and b (neither end), no more than the
    whole numbers there are."""
    m = min(m, b - a - 1)
    return [round(a + (b - a) * j / (m + 1)) for j in range(1, m + 1)]


# The 256 colors of terminals, at their usual settings.
TERMINAL_SYSTEM = [(0, 0, 0), (205, 0, 0), (0, 205, 0), (205, 205, 0), (0, 0, 238), (205, 0, 205),
                (0, 205, 205), (229, 229, 229), (127, 127, 127), (255, 0, 0), (0, 255, 0),
                (255, 255, 0), (92, 92, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255)]
TERMINAL_LEVELS = [0, 95, 135, 175, 215, 255]
TERMINAL_GRAYS = [8 + 10 * i for i in range(24)]


class Palette:
    """The palette for a number of bits, in color or in gray. `axes` are
    the levels of red, green and blue (none below 3 bits or in gray);
    `grays` the palette's exact grays, black to white, compared with the
    channels' nearest levels when `ramp` is on (it has grays the axes do
    not give); `extras` its colors on neither (the terminals' system colors)."""

    def __init__(self, bits: int, gray: bool):
        self.bits, self.gray = bits, gray
        n = 1 << min(bits, MAX_BITS)
        self.axes: Tuple[List[int], ...] = ()
        self.extras: List[Tuple[int, int, int]] = []
        if gray or bits >= FULL or bits <= 2:
            self.grays = _even(min(n, fewcolors.MOST))
        elif bits == 16:                     # RGB565
            self.axes = (_even(32), _even(64), _even(32))
            self.grays = [0, 255]
        elif bits == 8:                      # the terminals' 256
            self.axes = (TERMINAL_LEVELS,) * 3
            system_grays = [r for r, g, b in TERMINAL_SYSTEM if r == g == b]
            self.grays = sorted(set(TERMINAL_LEVELS + TERMINAL_GRAYS + system_grays))
            self.extras = [c for c in TERMINAL_SYSTEM
                           if not (c[0] == c[1] == c[2]) and not all(v in TERMINAL_LEVELS for v in c)]
        else:                                # an even cube, and grays between its own
            k = _cube_side(n)
            levels = _even(k)
            self.axes = (levels,) * 3
            spare, gaps = n - k ** 3, k - 1
            ramp = [0]
            for g in range(gaps):
                a, b = levels[g], levels[g + 1]
                m = (g + 1) * spare // gaps - g * spare // gaps
                ramp += _between(a, b, m) + [b]
            self.grays = ramp
        # The grays the axes give themselves: their levels in common.
        own = set(self.axes[0]).intersection(*self.axes[1:]) if self.axes else set()
        self.ramp = bool(set(self.grays) - own)
        if self.axes:
            r, g, b = (len(a) for a in self.axes)
            self.count = r * g * b + len(set(self.grays) - own) + len(self.extras)
        else:
            self.count = len(self.grays)
        # The nearest level of each channel and the nearest gray to every value 0..255.
        self.near = tuple(_nearest_table(a) for a in self.axes)
        self.near_gray = _nearest_table(self.grays)
        self.extras_near = _extras_near(self.near, self.extras) if self.extras else {}

    @property
    def full(self) -> bool:
        return self.bits >= FULL

    def __len__(self) -> int:
        """How many colors it has."""
        return self.count

    def colors(self) -> List[Tuple[int, int, int]]:
        """Every color of it, as (r, g, b)."""
        out = {(v, v, v) for v in self.grays}
        if self.axes:
            rs, gs, bs = self.axes
            out.update((r, g, b) for r in rs for g in gs for b in bs)
        out.update(self.extras)
        return sorted(out)

    def nearest(self, r: float, g: float, b: float) -> Tuple[int, int, int]:
        """The palette's color nearest to (r, g, b), each 0..255."""
        ng = self.near_gray
        if self.gray:
            v = ng[_clamp(luma(r, g, b))]
            return v, v, v
        v = ng[_clamp((r + g + b) / 3)]
        if not self.axes:
            return v, v, v
        nr, nn, nb = self.near
        cr, cg, cb = nr[_clamp(r)], nn[_clamp(g)], nb[_clamp(b)]
        best, d = (cr, cg, cb), (r - cr) ** 2 + (g - cg) ** 2 + (b - cb) ** 2
        extras = self.extras_near.get(best, ())
        if self.ramp:
            dg = (r - v) ** 2 + (g - v) ** 2 + (b - v) ** 2
            if dg < d:
                best, d = (v, v, v), dg
        for e in extras:
            de = (r - e[0]) ** 2 + (g - e[1]) ** 2 + (b - e[2]) ** 2
            if de < d:
                best, d = e, de
        return best


def _extras_near(near, extras) -> dict:
    """For each color of the axes, the extras that can be nearer than it
    to a pixel rounding to it: those closer to the box of such pixels than
    the box's farthest corner is to the color. Only those need comparing."""
    spans = []                               # each level's values: (lo, hi)
    for table in near:
        span = {}
        for v, level in enumerate(table):
            lo, _ = span.get(level, (v, v))
            span[level] = (lo, v)
        spans.append(span)
    out = {}
    for r, (r0, r1) in spans[0].items():
        for g, (g0, g1) in spans[1].items():
            for b, (b0, b1) in spans[2].items():
                reach = (max(r - r0, r1 - r) ** 2 + max(g - g0, g1 - g) ** 2
                         + max(b - b0, b1 - b) ** 2)
                got = tuple(e for e in extras
                            if _gap(e[0], r0, r1) ** 2 + _gap(e[1], g0, g1) ** 2
                            + _gap(e[2], b0, b1) ** 2 < reach)
                if got:
                    out[(r, g, b)] = got
    return out


def _gap(v: int, lo: int, hi: int) -> int:
    return lo - v if v < lo else v - hi if v > hi else 0


def _clamp(v: float) -> int:
    i = int(v + 0.5)
    return 0 if i < 0 else 255 if i > 255 else i


def _nearest_table(values: Sequence[int]) -> List[int]:
    """For each of 0..255, the nearest of `values` (sorted)."""
    out, i = [], 0
    for x in range(256):
        while i + 1 < len(values) and abs(values[i + 1] - x) <= abs(values[i] - x):
            i += 1
        out.append(values[i])
    return out


@lru_cache(maxsize=40)
def palette(bits: int, gray: bool) -> Palette:
    return Palette(clamp(bits, MIN_BITS, FULL), gray)


# ---------------------------------------------------------------------------
# A picture brought to a palette
# ---------------------------------------------------------------------------
def reduced(img: Image, bits: int, gray: bool, dither: bool) -> Image:
    """The picture in the palette of `bits` (FULL: every color, or in gray
    every gray), dithered or not. See-through stays as it was. (AUTO is
    no palette of bits: `in_auto`.)"""
    p = palette(bits, gray)
    if p.full and not gray:
        return img
    if gray:
        return _gray(img, p, dither and not p.full)
    return _dithered(img, p) if dither else _mapped(img, p)


def in_auto(img: Image, own: Optional[Image], gray: bool) -> Image:
    """A picture as AUTO shows it: `own`, the picture in the palette it was
    drawn in (`autopal.drawn_in`; in gray, each color its brightness), or,
    if it has none (None), `img` as at 16 bits, undithered."""
    if own is None:
        return reduced(img, MAX_BITS, gray, False)
    return fewcolors.grays(own) if gray else own


def _mapped(img: Image, p: Palette) -> Image:
    """Each pixel its nearest color, without dithering."""
    src = img.data
    out = bytearray(src)
    seen = {}
    for i in range(0, len(src), 4):
        key = src[i:i + 3]
        col = seen.get(key)
        if col is None:
            col = seen[key] = bytes(p.nearest(*key))
        out[i:i + 3] = col
    return Image(img.w, img.h, bytes(out))


def _gray(img: Image, p: Palette, dither: bool) -> Image:
    """Each pixel's brightness, as the nearest gray of the ramp."""
    w, h, src = img.w, img.h, img.data
    near = p.near_gray
    out = bytearray(src)
    kr, kg, kb = LUMA                         # `luma`, written out: this runs for every pixel
    lum = [kr * src[i] + kg * src[i + 1] + kb * src[i + 2] for i in range(0, len(src), 4)]
    if not dither:
        for n, v in enumerate(lum):
            g = near[_clamp(v)]
            out[4 * n:4 * n + 3] = bytes((g, g, g))
        return Image(w, h, bytes(out))
    below = lum[0:w]
    for y in range(h):
        row = below
        below = lum[(y + 1) * w:(y + 2) * w] if y + 1 < h else None
        forward = y % 2 == 0
        xs = range(w) if forward else range(w - 1, -1, -1)
        d = 1 if forward else -1
        base = 4 * y * w
        for x in xs:
            v = row[x]
            v = 0.0 if v < 0 else 255.0 if v > 255 else v
            g = near[int(v + 0.5)]
            o = base + 4 * x
            out[o] = out[o + 1] = out[o + 2] = g
            e = v - g
            if e:
                ahead = 0 <= x + d < w
                if ahead:
                    row[x + d] += e * _AHEAD
                if below is not None:
                    if 0 <= x - d < w:
                        below[x - d] += e * _BEHIND_BELOW
                    below[x] += e * _BELOW
                    if ahead:
                        below[x + d] += e * _AHEAD_BELOW
    return Image(w, h, bytes(out))


def _dithered(img: Image, p: Palette) -> Image:
    """Floyd-Steinberg in color, the rows taken in turn from left and right."""
    w, h, src = img.w, img.h, img.data
    out = bytearray(src)
    near_gray = p.near_gray
    nr, ng, nb = p.near if p.axes else (None, None, None)
    ramp = p.ramp
    extras_near = p.extras_near
    # Each row as floats, r g b r g b ..., the one below gathering its share.
    def channels(y):
        row = src[4 * w * y:4 * w * (y + 1)]
        f = [0.0] * (3 * w)
        f[0::3], f[1::3], f[2::3] = row[0::4], row[1::4], row[2::4]
        return [float(v) for v in f]

    below = channels(0)
    for y in range(h):
        row = below
        below = channels(y + 1) if y + 1 < h else None
        forward = y % 2 == 0
        xs = range(w) if forward else range(w - 1, -1, -1)
        d = 1 if forward else -1
        base = 4 * y * w
        for x in xs:
            i = 3 * x
            r, g, b = row[i], row[i + 1], row[i + 2]
            r = 0.0 if r < 0 else 255.0 if r > 255 else r
            g = 0.0 if g < 0 else 255.0 if g > 255 else g
            b = 0.0 if b < 0 else 255.0 if b > 255 else b
            if nr is None:
                qr = qg = qb = near_gray[int((r + g + b) / 3 + 0.5)]
            else:
                qr, qg, qb = nr[int(r + 0.5)], ng[int(g + 0.5)], nb[int(b + 0.5)]
                extras = extras_near.get((qr, qg, qb)) if extras_near else None
                if ramp:
                    v = near_gray[int((r + g + b) / 3 + 0.5)]
                    if (r - v) ** 2 + (g - v) ** 2 + (b - v) ** 2 < (r - qr) ** 2 + (g - qg) ** 2 + (b - qb) ** 2:
                        qr = qg = qb = v
                if extras:
                    dq = (r - qr) ** 2 + (g - qg) ** 2 + (b - qb) ** 2
                    for er, eg, eb in extras:
                        de = (r - er) ** 2 + (g - eg) ** 2 + (b - eb) ** 2
                        if de < dq:
                            qr, qg, qb, dq = er, eg, eb, de
            o = base + 4 * x
            out[o], out[o + 1], out[o + 2] = qr, qg, qb
            er, eg, eb = r - qr, g - qg, b - qb
            if er or eg or eb:
                ahead = 0 <= x + d < w
                if ahead:
                    j = i + 3 * d
                    row[j] += er * _AHEAD
                    row[j + 1] += eg * _AHEAD
                    row[j + 2] += eb * _AHEAD
                if below is not None:
                    if 0 <= x - d < w:
                        j = i - 3 * d
                        below[j] += er * _BEHIND_BELOW
                        below[j + 1] += eg * _BEHIND_BELOW
                        below[j + 2] += eb * _BEHIND_BELOW
                    below[i] += er * _BELOW
                    below[i + 1] += eg * _BELOW
                    below[i + 2] += eb * _BELOW
                    if ahead:
                        j = i + 3 * d
                        below[j] += er * _AHEAD_BELOW
                        below[j + 1] += eg * _AHEAD_BELOW
                        below[j + 2] += eb * _AHEAD_BELOW
    return Image(w, h, bytes(out))

