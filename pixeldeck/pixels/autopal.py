"""The palette a JPEG was drawn in, found again from its pixels alone:
`auto`, the box ticked beside the bits in the PICTURE box.

A picture drawn in a few colors (pixel art, a chart, a dithered scan) and
saved as a JPEG comes back with every pixel a little off its color. Counted
by color, its pixels are then not a few points but a few hills, one round
each color of the palette, as wide as the JPEG's noise. `find` looks for
those hills; nothing is given to it but the picture.

It looks twice. The first look is only at how many pixels have each color,
never at where they are, so a picture dithered all over, with no flat part
anywhere, is found as well as one in flat fields. It finds the colors that
many pixels have. The second look is at the pixels that fit none of those
colors, each where it is: a star in a black sky or a lamp on a panel has
too few pixels to make a hill, and is found by having nothing round it
that a JPEG could have made it from.

1. **Counting.** Every pixel's color is counted, in brightness and two
   color differences (Y, Cb, Cr: a JPEG keeps these three apart, so its
   noise has a width of its own in each).
2. **Coarser and coarser.** The counts go into cells 2 wide, and those into
   cells 4, 8 and 16 wide, each made of the eight before it: the same
   histogram at four scales. Each cell keeps its pixels' sums and sums of
   squares, so a hill's middle and width are exact at every scale.
3. **Hills.** At a scale, every cell belongs to the hill it climbs, going
   each time to the fullest cell next to it. Two hills are one where no
   valley parts them: where, on the way from the lesser top to the other,
   the count never falls below a quarter of that top, or falls by no more
   than chance does to a count. A palette's colors are hills with empty
   valleys between them; the colors of a photograph run into each other,
   and its hills join.
4. **The noise.** A hill's width (its pixels' root mean square distance
   from their middle, in Y, Cb and Cr) is the JPEG's noise round that
   color. The middle hill's width, the hills weighed by their pixels, is
   taken for the picture's: a few hills that hold two colors do not move
   it. From here on the noise is taken as bell-shaped (Gaussian), and
   distances are counted in noise widths.
5. **Colors that pay.** A hill is kept as a color only if it pays for
   itself. A palette with one more color fits the pixels better, by half
   the color's pixels times its squared distance from the nearest color
   kept; that must beat what a color costs, twice the logarithm of the
   pixels counted (the Bayesian information criterion's charge for a
   color's three values and its share). So a few stray pixels never make
   a color. A JPEG's noise also has a longer tail than a bell, and some of
   it comes in lumps, so three more things are a color's noise and not
   colors: a hill nearer than `NEAR` widths to a fuller one; a hill with
   too few pixels for its distance (`SHARE` of the fuller one's at `FAR`
   widths, 16 times fewer for twice as far); and a small hill as bright as
   a fuller one, with its hue on the way to another color's (`_smeared`:
   a JPEG keeps hue more coarsely than brightness, most at half the size,
   and smears it along every edge).
6. **The scale.** The finest scale is taken at which there are 1 to 256
   such colors and three quarters of the pixels lie right round them (in
   the cells at their tops and the cells next to those): cells finer than
   the noise leave a hill's pixels strewn over many cells, and a
   photograph never gathers its pixels round a few tops at any scale.
   Then wider cells are tried, as long as every color that goes (taken
   into a neighbor) is noise: within `NEAR` of the noise widths read at
   the wider cells, where the hills are whole, or small beside the
   colors that stay, with less than a quarter of an even share of the
   pixels. Lumps of noise go that way, and the colors stay. If no scale will do, there
   is no palette: `find` gives None, and the picture is a photograph.
   (One color is taken at this point: a sea of it, with rare colors yet
   to be found. A picture of one color and nothing else has no palette.)
7. **The palette.** Every pixel counted is given to the color nearest it
   in noise widths, and each color is the middle value (the median, in
   red, green and blue) of its pixels, which a few far-off pixels cannot
   pull aside; where a quarter of them are cut off at 0 or 255, that is
   the value.
8. **Rare colors** (`_rare`). Every pixel takes the color nearest it in
   noise widths, and a pixel that fits none is looked at where it is. A
   JPEG puts a pixel far from every color only by blending it with what
   lies beside it or by ringing from an edge within a block's width, so a
   pixel that neither accounts for is a color of its own: a new rare
   color, or one the picture has elsewhere, dimmed, as a JPEG dims a lone
   pixel. The pixels round it that its own ringing threw off are its
   fringe, and take their surroundings' color. A picture that would need
   more than 256 colors this way is no picture drawn in few.

The most used color is first. `recovered` then gives the picture in that
palette, each pixel the color it was given, and `drawn_in` is the two
together. Such a picture is one of few colors, and stays so when it is made
smaller, snapped to its colors or shown in grays (pixels/fewcolors.py).

What it finds, measured on pictures saved by Pillow (tests/unit/
test_autopal.py holds it to some of this): flat pictures of 2 to 16 colors
at quality 50 and up, with color kept whole or at half size, and of 64
colors with color kept whole; pictures dithered all over, of up to 64
colors, at quality 85 and up with color kept whole. With more colors,
lower quality or color at half size, some colors that are much alike come
back as one. A picture dithered pixel by pixel in a file that keeps color
at half size has its hues blended in the file itself, and no palette is
found in it; nor in a dithered picture whose noise is as wide as its
colors are apart. Of 42 photographs tried, 40 had none, as they should;
two, each all but two tones, were given two or three colors.

Rare colors, measured the same way on pictures the size of a slide: lone
white pixels on black (5 of them, or 40) are all found at quality 50 and
up, with color kept whole or at half size; lone colored pixels on a dark
ground likewise, in the color the file kept (a file that keeps color at
half size keeps a lone pixel's brightness and nearly none of its hue);
lamps of 2 x 2 pixels in four colors on a gray panel are all found at
quality 90, and all but a few at 75 and 50, where two to five shades
that were never drawn come with them. A lone pixel that sits on the edge
between two colors, or is fainter than the ringing of an edge within a
block's width of it, is not told from that edge's noise, and is lost.

Pure Python, the standard library only, and nothing to set: the numbers
below are how sure it wants to be, the same for every picture.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

from .fewcolors import MOST, RGB, Lookup, Nearest, indexed, painted, rgb
from .patterns import LUMA, Color3, luma
from .surface import Image

Place = Tuple[float, float, float]       # a color in Y, Cb and Cr
Noise = Tuple[float, float, float]       # how far a pixel strays from its color, in each of them

CELLS = (2, 4, 8, 16)        # the histogram's cells, from the finest: noise wider than the last is no JPEG's
VALLEY = 0.25                # between two colors the count falls below this much of the lesser one's peak
SURE = 3.0                   # and by this many times what chance alone does to a count
COVERED = 0.75               # of the pixels lie right round the colors of a palette
LUMP = 0.25                  # of a color's even share of the pixels: one with no more, gone when the cells are wider, was noise
QUIET = 0.5                  # no noise is narrower: whole numbers are that far off
NEAR = 2.0                   # noise widths: nearer than this to a fuller color is that color
FAR = 4.0                    # noise widths: a color this far from another must have...
SHARE = 0.01                 # ...this much of the other's pixels, 16 times less for twice as far
EDGE = 0.25                  # of a color's pixels, at most, are its edges with their hue smeared...
EDGE_WHOLE = 0.05            # ...in a file that keeps color at half size; this much in one that keeps it whole
CUT = 0.25                   # of a color's pixels at 0 or at 255: that is where the color is
# The second look: the pixels that fit no color.
ODD = 8.0                    # noise widths: a pixel this far from every color fits none of them
CLOSE = 3                    # pixels: a JPEG blends a pixel with what lies this near it
BLOCK = 8                    # pixels: a JPEG works in blocks this wide, and its ringing stays in them
OVER = 0.25                  # of the difference between two colors: how far past them a JPEG overshoots at their edge
RING = 0.25                  # of the difference between two colors a block's width apart: how far ringing throws a pixel off
SPILL = 0.1                  # of their largest difference, in Y, Cb or Cr: what ringing adds in the other two
GROUP = 3                    # pixels touching: at an edge, fewer that fit no color are the edge's overshoot
SOLID = 5                    # pixels of a color within `CLOSE` of a pixel: that many, and the color is beside it
DIM = 0.6                    # of the way from its surroundings to a color: a lone pixel that far is that color, dimmed
ASIDE = 0.25                 # of the way between two colors: how far off the line between them a pixel on the way may be
MANY = 0.1                   # of the pixels fit no color: too many to look at each (the picture is left as it is)

_STEPS = (1 << 18, 1 << 9, 1)
# A cell's 26 neighbors, as its key and theirs differ, and the 13 of them that come after it.
_AROUND = tuple(a * _STEPS[0] + b * _STEPS[1] + c for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)
                if (a, b, c) != (0, 0, 0))
_AHEAD = tuple(o for o in _AROUND if o > 0)
_HALVED = ~((1 << 8) | (1 << 17))        # a cell's key halved: what a neighbor's bit left behind


class Found:
    """A palette found: `colors`, the most used first, and `noise`, how far
    a pixel strays from its color in Y, Cb and Cr. `index`, if it has one,
    is each pixel's color among them, for the picture of `size` it was
    found in."""

    __slots__ = ("colors", "noise", "index", "size")

    def __init__(self, colors: Sequence[Color3], noise: Noise,
                 index: Optional[bytes] = None, size: Optional[Tuple[int, int]] = None):
        self.colors, self.noise, self.index, self.size = list(colors), tuple(noise), index, size

    def __len__(self) -> int:
        return len(self.colors)


# ---------------------------------------------------------------------------
# Finding the palette
# ---------------------------------------------------------------------------
def find(img: Image, halved: bool = False) -> Optional[Found]:
    """The palette `img` was drawn in, or None if it has none of 2 to 256
    colors (a photograph). `halved`: the JPEG kept its two color
    differences at half the size, as its header says (pixels/jpeg.py)."""
    common = _common(_counted(img), halved)
    if common is None:
        return None
    colors, noise = common
    got = _rare(img, colors, noise, halved)
    if got is None:
        return None
    index, colors = got
    used = Counter(index)
    if len(used) < 2:
        return None                          # one color is no palette
    order = sorted(used, key=lambda i: (-used[i], colors[i]))
    moved = bytearray(256)
    for n, i in enumerate(order):
        moved[i] = n
    return Found([colors[i] for i in order], noise, index.translate(bytes(moved)), img.size)


class _Hill(NamedTuple):
    """A hill of the histogram that is kept as a color."""

    top: int                     # the cell at its top (its key)
    n: int                       # its pixels
    at: Place                    # its middle, in Y, Cb and Cr


def _common(counts: Dict[Color3, int], halved: bool) -> Optional[Tuple[List[Color3], Noise]]:
    """The first look: the colors that many pixels have, found from how
    many pixels have each color alone, and the noise round them. One color
    will do here (a sea of it, with a few pixels of others: `_rare`)."""
    total = sum(counts.values())
    cells = _cells(counts)
    best = None                  # (the colors, the noise, the scale) at the widest cells that lose none worth keeping
    for scale in range(len(CELLS)):
        if scale:
            cells = _coarser(cells)
        got = _peaks(cells) if total >= SURE * SURE * len(cells) else None
        if got is None:
            continue                 # cells too fine for the picture: too few pixels in each to tell a peak
        peaks, hill = got
        noise = _noise(peaks)
        colors = _paying(peaks, noise, total, halved)
        if not (1 <= len(colors) <= MOST and _round(cells, colors) >= COVERED * total):
            if best is not None:
                break
            continue
        if best is not None and _lost(best[0], scale - best[2], hill, colors, noise, total):
            break                    # wider cells would take a color with them
        best = (colors, noise, scale)
    if best is None:
        return None
    colors, noise, _scale = best
    return _palette(counts, [c.at for c in colors], noise), noise


def _lost(colors: List[_Hill], wider: int, hill: Dict[int, int], now: List[_Hill], noise: Noise, total: int) -> bool:
    """Would a color worth keeping be lost with cells `wider` steps wider?
    One of `colors` goes if its hill there is not one of the colors `now`,
    or a fuller one of `colors` is on the same hill. It is not worth
    keeping if it is small beside the colors there are then: no more than
    `LUMP` of an even share of the pixels (with 16 colors, 1 pixel in 64).
    Nor if it is the noise of the color that takes it: nearer than `NEAR`
    of the noise widths read there, where the hills are whole, and with no
    more than `LUMP` of that color's pixels (two colors as full as each
    other are two colors, however wide the hill they make together)."""
    small = LUMP * total / len(now)
    tops = {c.top: c for c in now}
    taken = set()
    for top, n, at in colors:                # the fullest first
        for _ in range(wider):
            top = (top >> 1) & _HALVED
        top = hill.get(top)
        if top in tops and top not in taken:
            taken.add(top)
        elif n > small and (top not in tops or n > LUMP * tops[top].n
                            or _apart(at, tops[top].at, noise) >= NEAR * NEAR):
            return True
    return False


def _apart(a, b, noise: Noise) -> float:
    """How far apart two colors are in Y, Cb and Cr, in noise widths (the
    three taken together), squared."""
    return (((a[0] - b[0]) / noise[0]) ** 2 + ((a[1] - b[1]) / noise[1]) ** 2 + ((a[2] - b[2]) / noise[2]) ** 2) / 3


def _counted(img: Image) -> Dict[Color3, int]:
    """How many pixels have each color: every pixel is counted."""
    data = img.data
    return Counter(zip(data[0::4], data[1::4], data[2::4]))


def _ycc(r: float, g: float, b: float) -> Place:
    """Brightness and the two color differences, as a JPEG keeps them,
    each 0 to 255."""
    y = luma(r, g, b)
    return y, 0.564 * (b - y) + 128.0, 0.713 * (r - y) + 128.0


def _in_noise(noise: Noise) -> tuple:
    """`_ycc` in noise widths, as the three rows of numbers `Nearest`
    measures by: the same sums, written out for red, green and blue."""
    ny, nu, nv = noise
    return ((0.299 / ny, 0.587 / ny, 0.114 / ny, 0.0),
            (-0.168636 / nu, -0.331068 / nu, 0.499704 / nu, 128.0 / nu),
            (0.499813 / nv, -0.418531 / nv, -0.081282 / nv, 128.0 / nv))


def _nearest(colors: Sequence[Color3], noise: Noise) -> Nearest:
    """Which of `colors` a pixel is nearest to, in noise widths of Y, Cb and Cr."""
    return Nearest(colors, _in_noise(noise))


def _cells(counts: Dict[Color3, int]) -> Dict[int, list]:
    """The finest histogram: cells 2 wide in Y, Cb and Cr. Each holds its
    pixels' number, their sums and the sums of their squares, so a cloud's
    middle and width are exact whatever the cells' size."""
    cells: Dict[int, list] = {}
    kr, kg, kb = LUMA
    for (r, g, b), n in counts.items():      # `_ycc`, written out: this runs for every color there is
        y = kr * r + kg * g + kb * b
        u = 0.564 * (b - y) + 128.0
        v = 0.713 * (r - y) + 128.0
        key = (int(y) >> 1) << 18 | (int(u) >> 1) << 9 | int(v) >> 1
        c = cells.get(key)
        if c is None:
            cells[key] = [n, n * y, n * u, n * v, n * y * y, n * u * u, n * v * v]
        else:
            c[0] += n
            c[1] += n * y
            c[2] += n * u
            c[3] += n * v
            c[4] += n * y * y
            c[5] += n * u * u
            c[6] += n * v * v
    return cells


def _coarser(cells: Dict[int, list]) -> Dict[int, list]:
    """The histogram in cells twice as wide: each the eight it is made of."""
    out: Dict[int, list] = {}
    for key, c in cells.items():
        k = (key >> 1) & _HALVED
        o = out.get(k)
        if o is None:
            out[k] = list(c)
        else:
            _add(o, c)
    return out


def _add(to: list, c: list) -> None:
    to[0] += c[0]
    to[1] += c[1]
    to[2] += c[2]
    to[3] += c[3]
    to[4] += c[4]
    to[5] += c[5]
    to[6] += c[6]


def _peaks(cells: Dict[int, list]) -> Optional[Tuple[List[tuple], Dict[int, int]]]:
    """The histogram's peaks that stand clear: (the cell at the top, all
    the pixels of the hill, as a cell holds them), the fullest first; and
    for every cell, the top of its hill.

    Every cell belongs to the hill it climbs, going each time to the
    fullest cell next to it. Two hills are one where no valley parts them:
    where, on the way from the lesser top to the other, the count never
    falls below `VALLEY` of that top, or falls by no more than chance does
    (`SURE` times the square root of the count). None if the cells are too
    fine for the picture: more hills than could ever be a palette."""
    up: Dict[int, int] = {}
    get = cells.get
    for key, c in cells.items():
        most, to = c[0], key
        for o in _AROUND:
            nb = get(key + o)
            if nb is not None and (nb[0] > most or (nb[0] == most and key + o > to)):
                most, to = nb[0], key + o
        up[key] = to
    tops = [key for key, to in up.items() if key == to]
    if sum(1 for key in tops if cells[key][0] >= SURE * SURE) > 8 * MOST:
        return None
    hill: Dict[int, int] = {}
    for key in up:
        path = []
        while key not in hill and up[key] != key:
            path.append(key)
            key = up[key]
        top = hill.get(key, key)
        hill[key] = top
        for k in path:
            hill[k] = top
    # The passes: between two hills, the highest of the lower counts of two cells that touch.
    passes: Dict[int, Dict[int, int]] = {}
    for key, c in cells.items():
        a = hill[key]
        for o in _AHEAD:
            nb = get(key + o)
            if nb is not None:
                b = hill[key + o]
                if a != b:
                    low = c[0] if c[0] < nb[0] else nb[0]
                    pa = passes.setdefault(a, {})
                    if pa.get(b, 0) < low:
                        pa[b] = low
                        passes.setdefault(b, {})[a] = low
    # The lesser of two hills that no valley parts joins the other, the lowest tops first.
    joined: Dict[int, int] = {}

    def now(top: int) -> int:
        while top in joined:
            top = joined[top]
        return top

    for top in sorted(tops, key=lambda k: (cells[k][0], k)):
        height = cells[top][0]
        ways = passes.get(top)
        if not ways:
            continue
        other, low = max(ways.items(), key=lambda w: (w[1], w[0]))
        if low >= VALLEY * height or height - low < SURE * math.sqrt(height):
            joined[top] = other
            theirs = passes[other]
            del theirs[top]
            for k, v in ways.items():
                if k != other:
                    del passes[k][top]
                    if theirs.get(k, 0) < v:
                        theirs[k] = v
                        passes[k][other] = v
            del passes[top]
    whole: Dict[int, list] = {}
    for key, c in cells.items():
        top = hill[key] = now(hill[key])
        w = whole.get(top)
        if w is None:
            whole[top] = list(c)
        else:
            _add(w, c)
    peaks = [(top, w) for top, w in whole.items() if cells[top][0] >= SURE * SURE]
    peaks.sort(key=lambda p: (-p[1][0], p[0]))
    return peaks, hill


def _noise(peaks: List[tuple]) -> Noise:
    """The JPEG's noise in Y, Cb and Cr: how wide the middle hill is (its
    pixels' root mean square distance from their middle), the hills weighed
    by their pixels. A few hills that hold two colors do not move it."""
    out = []
    half = sum(w[0] for _top, w in peaks) / 2
    for axis in (1, 2, 3):
        spread = sorted((max(0.0, w[axis + 3] / w[0] - (w[axis] / w[0]) ** 2), w[0]) for _top, w in peaks)
        seen, var = 0, 0.0
        for var, n in spread:
            seen += n
            if seen >= half:
                break
        out.append(max(QUIET, math.sqrt(var)))
    return tuple(out)


def _paying(peaks: List[tuple], noise: Noise, total: int, halved: bool = False) -> List[_Hill]:
    """The peaks that pay for themselves as colors, the fullest first:
    (the cell at the top, its pixels, where it is in Y, Cb and Cr).

    A palette with one more color fits the pixels better, by half the new
    color's pixels times its squared distance, in noise widths, from the
    nearest color it had (never counted as more than `FAR` widths); that
    must beat what a color costs, twice the logarithm of the pixels counted
    (the Bayesian information criterion's charge for a color's three values
    and its share). And a JPEG's noise has a longer tail than a bell: the
    pixels it throws `FAR` widths off are `SHARE` of a color's, 16 times
    fewer for twice as far. A color no fuller than that, so near a fuller
    one, is taken for its noise."""
    charge = 2 * math.log(max(2, total))
    ny, nu, nv = noise
    kept: List[_Hill] = []
    for top, w in peaks:
        n = w[0]
        if n * FAR * FAR / 2 <= charge:
            break                                    # nor does any smaller one
        at = (w[1] / n, w[2] / n, w[3] / n)
        pays = True
        for _top, m, other in kept:
            apart = _apart(at, other, noise)
            if (apart < NEAR * NEAR or n * min(apart, FAR * FAR) / 2 <= charge
                    or n <= m * SHARE * min(1.0, (FAR * FAR / apart) ** 2)
                    or (n <= (EDGE if halved else EDGE_WHOLE) * m and abs(at[0] - other[0]) <= NEAR * ny
                        and _smeared(at, other, kept, nu, nv))):
                pays = False
                break
        if pays:
            kept.append(_Hill(top, n, at))
    return kept


def _smeared(at, one, colors: List[_Hill], nu: float, nv: float) -> bool:
    """Is `at` the color `one` with its hue smeared toward another color?
    A JPEG that keeps the two color differences at half the size (most do)
    gives a pixel at an edge some of its neighbor's hue and leaves its
    brightness alone. So a color as bright as a fuller one, with its Cb and
    Cr on the way from that one's to another color's, is that one's edge."""
    au, av = (at[1] - one[1]) / nu, (at[2] - one[2]) / nv
    for _top, _m, other in colors:
        if other is one:
            continue
        bu, bv = (other[1] - one[1]) / nu, (other[2] - one[2]) / nv
        long = bu * bu + bv * bv
        if long < NEAR * NEAR:
            continue
        along = (au * bu + av * bv) / long
        if 0.0 < along <= 1.0 and abs(au * bv - av * bu) <= NEAR * math.sqrt(long):
            return True
    return False


def _round(cells: Dict[int, list], colors: List[_Hill]) -> int:
    """How many pixels lie right round the colors: in the cells at their
    tops and the cells next to those."""
    seen = set()
    for top, _n, _at in colors:
        seen.add(top)
        seen.update(top + o for o in _AROUND)
    return sum(cells[k][0] for k in seen if k in cells)


def _palette(counts: Dict[Color3, int], centers: List[Place], noise: Noise) -> List[Color3]:
    """The colors as red, green and blue: each the median of the pixels
    nearest its hill's middle, the most used color first."""
    near = Nearest(centers, _in_noise(noise), [(c[0] / noise[0], c[1] / noise[1], c[2] / noise[2]) for c in centers])
    members: List[List[Tuple[int, int, int, int]]] = [[] for _ in centers]
    for (r, g, b), n in counts.items():
        members[near.index(r, g, b)].append((r, g, b, n))
    found = []
    for got in members:
        if not got:
            continue
        mass = sum(m[3] for m in got)
        color = tuple(_middle([(m[ch], m[3]) for m in got], mass) for ch in range(3))
        found.append((mass, color))
    found.sort(key=lambda f: (-f[0], f[1]))
    colors: List[Color3] = []
    for _mass, color in found:
        if color not in colors:
            colors.append(color)
    return colors


def _middle(values: List[Tuple[int, int]], mass: int) -> int:
    """The middle of (value, how many) pairs: the median, or 0 or 255 if
    `CUT` of them are exactly that (values past either end were cut off
    there, so the middle of what is left is too far in)."""
    for end in (0, 255):
        if sum(n for v, n in values if v == end) >= CUT * mass:
            return end
    seen = 0
    for v, n in sorted(values):
        seen += n
        if 2 * seen >= mass:
            return v
    return values[-1][0]


# ---------------------------------------------------------------------------
# The second look: rare colors
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# The second look: rare colors
# ---------------------------------------------------------------------------
NONE = 255                                            # in an index: the pixel fits no color
_NONE = bytes((NONE,))


class _Sorted(Lookup):
    """As `Lookup`, but a pixel `ODD` noise widths or more from its nearest
    color has 255: it fits none."""

    def __missing__(self, v: int) -> int:
        r, g, b = rgb(v)
        near = self.near
        i = near.index(r, g, b)
        x, y, z = near.at(r, g, b)
        p = near.points[i]
        if (x - p[0]) ** 2 + (y - p[1]) ** 2 + (z - p[2]) ** 2 >= 3 * ODD * ODD:
            i = NONE
        self[v] = i
        return i


class _Odd(NamedTuple):
    """A pixel that fits no color, and that nothing round it explains."""

    off: float                   # how far it is from its surroundings' color, in noise widths (squared)
    at: int                      # where it is: its number in the picture, row by row
    p: Place                     # its Y, Cb and Cr
    back: int                    # its surroundings' color: the one most pixels round it have
    around: Set[int]             # the colors beside it


class _Dot(NamedTuple):
    """A pixel given a rare color."""

    full: float                  # how far it is on the way from its surroundings to the color: 1, all the way
    rgb: bytes                   # its own red, green and blue
    at: int                      # where it is
    back: int                    # its surroundings' color


class _Rare(NamedTuple):
    """A rare color, and the pixels given it so far."""

    place: Place                 # where it is in Y, Cb and Cr
    dots: List[_Dot]
    known: Optional[int]         # the color of the palette it is, dimmed; None for a new one


class _Scene:
    """The picture as the second look sees it: `index`, each pixel's color
    among the common ones as the first look left it (255: it fits none);
    `out`, the same as the second look settles it; `mark`, the rare color
    each pixel was given, counted from 1; and `places`, where the common
    colors are in Y, Cb and Cr."""

    def __init__(self, img: Image, colors: List[Color3], noise: Noise, halved: bool, near: Nearest, index: bytes):
        self.w, self.h, self.data = img.w, img.h, img.data
        self.noise, self.near, self.index = noise, near, index
        self.out = bytearray(index)
        self.mark = bytearray(img.w * img.h)
        self.places = [_ycc(*c) for c in colors]
        self.reach = (2 * BLOCK if halved else BLOCK) - 1     # color at half size is worked in blocks twice as wide

    def rgb(self, at: int) -> bytes:
        return self.data[4 * at:4 * at + 3]

    def within(self, x: int, y: int, far: int) -> Tuple[int, int, range]:
        """The pixels within `far` of (x, y), cut to the picture: the
        columns they run from and to, and their rows."""
        return max(0, x - far), min(self.w, x + far + 1), range(max(0, y - far), min(self.h, y + far + 1))

    def beside(self, of, x: int, y: int) -> Counter:
        """How many pixels of each color lie within `CLOSE` of a pixel."""
        w = self.w
        x0, x1, rows = self.within(x, y, CLOSE)
        seen = Counter(b"".join([of[yy * w + x0:yy * w + x1] for yy in rows]))
        seen.pop(NONE, None)
        return seen

    def rings(self, p: Place, back: int, x: int, y: int) -> bool:
        """Is a pixel no farther from its surroundings' color than the
        ringing of an edge within a block's width?"""
        w, index, places = self.w, self.index, self.places
        x0, x1, rows = self.within(x, y, self.reach)
        seen = set()
        for yy in rows:
            seen.update(index[yy * w + x0:yy * w + x1])
        home = places[back]
        return any(i != back and i != NONE and _rung(p, home, places[i], self.noise, RING) for i in seen)

    def given(self, x: int, y: int, far: int) -> list:
        """The rare colors given within `far` pixels: (which, how near), the nearest first."""
        w, mark = self.w, self.mark
        x0, x1, rows = self.within(x, y, far)
        got: Dict[int, int] = {}
        for yy in rows:
            row = mark[yy * w + x0:yy * w + x1]
            if any(row):
                for xx, n in enumerate(row, x0):
                    if n:
                        d = max(abs(xx - x), abs(yy - y))
                        if got.get(n, far + 1) > d:
                            got[n] = d
        return sorted(got.items(), key=lambda g: (g[1], g[0]))


def _rare(img: Image, colors: List[Color3], noise: Noise, halved: bool = False) -> Optional[Tuple[bytes, List[Color3]]]:
    """Each pixel's color among `colors`, and `colors` with the rare ones
    added: the second look, at every pixel, where it is.

    The first look finds the colors that many pixels have. A star in a
    black sky, a firefly, a lamp on a panel has a few pixels, or one, and
    a JPEG scatters even those, so they make no hill. But a JPEG has only
    two ways to put a pixel far from every color: blending it with what
    lies beside it, and ringing from an edge in its block. So a pixel that
    fits no color (`ODD` noise widths from them all) is looked at where it
    is. If a blend or ringing explains it, it takes its nearest color as
    before (`_unexplained`). If neither does, nothing in the file accounts
    for it but a color of its own, or that color's fringe (`_given`). The
    fringe that fell on pixels of other colors is then taken back
    (`_fringe`), and each rare color gets its value (`_valued`).

    None if the colors would be more than a palette's: no picture drawn
    in few colors."""
    near = _nearest(colors, noise)
    table = _Sorted(near)
    index = bytes([table[v & RGB] for v in memoryview(img.data).cast("I")])
    spots = []
    at = index.find(_NONE)
    while at >= 0:
        spots.append(at)
        at = index.find(_NONE, at + 1)
    if not spots:
        return index, colors
    scene = _Scene(img, colors, noise, halved, near, index)
    if len(colors) >= NONE or len(spots) > MANY * img.w * img.h:      # as before the second look: each its nearest color
        for at in spots:
            scene.out[at] = near.index(*scene.rgb(at))
        return bytes(scene.out), colors
    rare = _given(scene, _unexplained(scene, spots))
    if rare is None:
        return None
    _fringe(scene, rare)
    colors = _valued(scene, rare, colors)    # the rare pixels are given their colors here
    return bytes(scene.out), colors


def _unexplained(scene: _Scene, spots: List[int]) -> List[_Odd]:
    """The pixels that fit no color and that nothing round them explains,
    the one farthest from its surroundings first; the rest are given
    their colors here. A pixel is explained, and takes its nearest color
    as before, if

    * in brightness and in each color difference it lies between the
      colors beside it (those with `SOLID` pixels within `CLOSE` of it),
      or past them by no more than a JPEG overshoots (`OVER` of their
      difference): a blend; or
    * it is no farther from its surroundings' color than ringing reaches
      (`_rung`: in each of Y, Cb and Cr, `RING` of the difference between
      that color and another within a block's width of it)."""
    w, out, near, places, noise = scene.w, scene.out, scene.near, scene.places, scene.noise
    pads = tuple(FAR * n for n in noise)
    odd = []
    for at in spots:
        x, y = at % w, at // w
        rgb3 = scene.rgb(at)
        p = _ycc(*rgb3)
        seen = scene.beside(scene.index, x, y)
        if seen:
            back = max(seen, key=lambda i: (seen[i], -i))
            around = {i for i, n in seen.items() if n >= SOLID} or {back}
            for a in range(3):               # between the colors beside it, as a JPEG blends them?
                lo, hi = min(places[i][a] for i in around), max(places[i][a] for i in around)
                pad = OVER * (hi - lo) + pads[a]
                if not lo - pad <= p[a] <= hi + pad:
                    break
            else:
                out[at] = near.index(*rgb3)
                continue
        else:
            around, back = set(), near.index(*rgb3)
        if scene.rings(p, back, x, y):
            out[at] = back
            continue
        odd.append(_Odd(_apart(p, places[back], noise), at, p, back, around))
    odd.sort(key=lambda o: (-o.off, o.at))
    return odd


def _given(scene: _Scene, odd: List[_Odd]) -> Optional[List[_Rare]]:
    """The rare colors, each with the pixels of `odd` given it; the other
    pixels of `odd` take their surroundings' color. They are taken from
    the one farthest from its surroundings down, so a lone pixel comes
    before its own fringe (`_which`). None if there would be more colors
    than a palette holds."""
    lone = {o.at for o in odd}
    rare: List[_Rare] = []
    known: Dict[int, int] = {}               # a color of the palette that lone pixels took: which of `rare` it is
    for o in odd:
        got = _which(scene, o, lone, rare, known)
        if got is None:
            return None
        took, full = got
        if not took:
            scene.out[o.at] = o.back
            continue
        scene.mark[o.at] = took
        rare[took - 1].dots.append(_Dot(full, scene.rgb(o.at), o.at, o.back))
    return rare


def _which(scene: _Scene, o: _Odd, lone: Set[int], rare: List[_Rare],
           known: Dict[int, int]) -> Optional[Tuple[int, float]]:
    """The rare color an unexplained pixel is given, counted from 1, and
    how far the pixel is on the way to it from its surroundings; 0 for a
    pixel that takes its surroundings' color after all. None if it would
    be one color more than a palette holds. In turn, the pixel is:

    * where two colors or more meet, where a JPEG overshoots most, by a
      pixel or two: no farther from them than they are from each other,
      with fewer than `GROUP` such pixels touching, it is taken for the
      edge;
    * beside a pixel already given a rare color (within `CLOSE`), and at
      least half way to that color from its surroundings: that color too;
    * within a block's width of such a pixel, and no farther from its
      surroundings than that pixel's ringing reaches (half as far as that
      pixel is from them if it is beside it, `RING` of it farther off):
      its fringe, and its surroundings' color;
    * a color the picture has elsewhere, dimmed: a JPEG keeps most of a
      lone pixel but not all, so a pixel at least `DIM` of the way from
      its surroundings to a color takes that color, the nearest such;
    * a new rare color."""
    places, noise = scene.places, scene.noise
    _off, at, p, back, around = o
    home = places[back]
    if _overshoot(scene, o, lone):
        return 0, 1.0
    about = scene.given(at % scene.w, at // scene.w, scene.reach)
    for n, d in about:                       # a pixel beside it has a rare color: that color too?
        if d <= CLOSE:
            got = _toward(p, home, rare[n - 1].place, noise)
            if got is not None and got >= 0.5:
                return n, got
    for n, d in about:                       # or the fringe of one within a block's width
        if _rung(p, home, rare[n - 1].place, noise, 0.5 if d <= CLOSE else RING):
            return 0, 1.0
    best = _dimmed(scene, o, rare)
    if best is None:                         # a new rare color
        if len(places) + len(rare) >= NONE:
            return None
        rare.append(_Rare(p, [], None))
        return len(rare), 1.0
    _d, full, i, took = best
    if i is not None:
        took = known.get(i)
        if took is None:
            rare.append(_Rare(places[i], [], i))
            took = known[i] = len(rare)
    return took, full


def _overshoot(scene: _Scene, o: _Odd, lone: Set[int]) -> bool:
    """Is the pixel where two colors or more meet, no farther from them
    than they are from each other, with fewer than `GROUP` such pixels
    touching it: the edge's overshoot (`_which`'s first rule)?"""
    w, places, noise = scene.w, scene.places, scene.noise
    off, at, _p, _back, around = o
    if len(around) < 2:
        return False
    x = at % w
    meet = max(_apart(places[i], places[j], noise) for i in around for j in around)
    return off <= meet and sum(1 for dy in (-w, 0, w) for dx in (-1, 0, 1)
                               if at + dy + dx in lone and abs((at + dx) % w - x) <= 1) < GROUP


def _dimmed(scene: _Scene, o: _Odd, rare: List[_Rare]):
    """A color the picture has elsewhere, dimmed, that the pixel is at
    least `DIM` of the way to from its surroundings, the nearest such: (how
    far, how full, the palette's color or None, the rare color or 0); None
    if there is none (`_which`'s fourth rule)."""
    places, noise = scene.places, scene.noise
    _off, _at, p, back, around = o
    home = places[back]
    best = None
    for i, place in enumerate(places):
        if i not in around:
            got = _toward(p, home, place, noise)
            if got is not None and got >= DIM:
                d = _apart(p, place, noise)
                if best is None or d < best[0]:
                    best = (d, got, i, 0)
    for n, r in enumerate(rare, 1):
        if r.known is None:
            got = _toward(p, home, r.place, noise)
            if got is not None and got >= DIM:
                d = _apart(p, r.place, noise)
                if best is None or d < best[0]:
                    best = (d, got, None, n)
    return best


def _fringe(scene: _Scene, rare: List[_Rare]) -> None:
    """A rare pixel's ringing also falls on pixels that then fit some
    other color of the palette: one alone of its color, within that
    ringing's reach, is taken for the fringe it is, and takes the rare
    pixel's surroundings' color."""
    w, data, out, mark, places, noise = scene.w, scene.data, scene.out, scene.mark, scene.places, scene.noise
    common = len(places)
    for place, dots, _known in rare:
        for _full, _rgb3, at, back in dots:
            x, y = at % w, at // w
            home = places[back]
            x0, x1, rows = scene.within(x, y, scene.reach)
            for yy in rows:
                row = out[yy * w + x0:yy * w + x1]
                if row.count(back) == len(row):
                    continue
                for xx, i in enumerate(row, x0):
                    q = yy * w + xx
                    if i != back and i < common and not mark[q]:
                        share = 0.5 if max(abs(xx - x), abs(yy - y)) <= CLOSE else RING
                        if _rung(_ycc(*data[4 * q:4 * q + 3]), home, place, noise, share) \
                                and scene.beside(out, xx, yy)[i] < SOLID:
                            out[q] = back


def _valued(scene: _Scene, rare: List[_Rare], colors: List[Color3]) -> List[Color3]:
    """`colors` with the new rare colors added, every pixel given a rare
    color now having it. A rare color's value is the median of the
    fullest quarter of its pixels: the ones a JPEG dimmed least."""
    colors = list(colors)
    for _place, dots, i in rare:
        if i is None:
            dots.sort(key=lambda m: (-m.full, m.at))
            best = [m.rgb for m in dots[:max(1, len(dots) // 4)]]
            color = tuple(sorted(c[ch] for c in best)[len(best) // 2] for ch in range(3))
            if color not in colors:
                colors.append(color)
            i = colors.index(color)
        for dot in dots:
            scene.out[dot.at] = i
    return colors


def _rung(p, home, color, noise, share: float) -> bool:
    """Is `p` no farther from `home` than the ringing of an edge between
    `home` and `color` throws a pixel? A JPEG rings in Y, Cb and Cr each
    on its own: in each, by `share` of the two colors' difference there
    at most, and by `SPILL` of their largest difference, which is what
    its rounding adds, and a few noise widths."""
    apart = [abs(color[a] - home[a]) for a in range(3)]
    spill = SPILL * max(apart)
    return all(abs(p[a] - home[a]) <= share * apart[a] + spill + FAR * noise[a] for a in range(3))


def _toward(p, home, color, noise) -> Optional[float]:
    """How far `p` is on the way from `home` to `color`, all three in Y,
    Cb and Cr and measured in noise widths: 0 at `home`, 1 at `color`.
    None if it is not on the way: off the line between them by more than
    `ASIDE` of its length (and a few noise widths), or past `color` by
    more than a JPEG overshoots."""
    dx, dy, dz = ((color[a] - home[a]) / noise[a] for a in range(3))
    long = dx * dx + dy * dy + dz * dz
    if long <= 0.0:
        return None
    ex, ey, ez = ((p[a] - home[a]) / noise[a] for a in range(3))
    along = (ex * dx + ey * dy + ez * dz) / long
    off = (ex - along * dx) ** 2 + (ey - along * dy) ** 2 + (ez - along * dz) ** 2
    if along > 1 + OVER + FAR / math.sqrt(long) or off > (ASIDE * math.sqrt(long) + FAR) ** 2:
        return None
    return along


# ---------------------------------------------------------------------------
# The picture in its palette
# ---------------------------------------------------------------------------
def recovered(img: Image, found: Found) -> Image:
    """`img` in the palette found in it: each pixel the color `find` gave
    it (the one it is nearest to, in noise widths, or the rare color it
    was taken for). See-through stays as it was. With a palette found
    elsewhere, each pixel takes the color it is nearest to."""
    index = found.index if found.size == img.size else None
    if index is None:
        index = indexed(img, _nearest(found.colors, found.noise))
    return painted(img.w, img.h, index, found.colors, img.data[3::4])


def drawn_in(img: Image, halved: bool = False) -> Optional[Image]:
    """`img` in the palette it was drawn in, each pixel its color of that
    palette; None for a picture with no palette (a photograph). `halved`:
    as for `find`."""
    found = find(img, halved)
    return recovered(img, found) if found is not None else None
