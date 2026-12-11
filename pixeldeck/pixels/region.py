"""A region: any set of slide pixels, as Select pixels chooses them.

A region is a box (x, y, w, h) and, for each pixel of the box, whether it is
in. A plain rectangle keeps no bits at all (`bits` is None), so the Marquee's
rectangle is still a rectangle: its walls can be dragged, and its ants run
round its box as every box's do.

Regions are made by the four shapes of Select pixels (`rect`, `lasso`,
`by_color`) and combined by Shift (`union`) and Ctrl (`minus`). Every way
of making or combining one trims it to the pixels that are in, and gives
None when none are.

`Selected` is everything Select pixels has selected, as the one value an
undo step holds: the region and, when the by-color shapes gathered it, how.
"""

from __future__ import annotations

import math
from typing import Iterator, List, NamedTuple, Optional, Sequence, Tuple

from . import flood
from .geom import Box, Point, clip, mask_box
from .shapes import polyline_points
from .surface import CLEAR, Image

ONE = bytes([0]) + bytes([1]) * 255    # bytes.translate: every byte that is not 0 becomes 1


def big(bits) -> int:
    """Bytes of 0s and 1s as one number, so that `|` and `& ~` work on every
    byte at once (a byte of 1 never carries into the next)."""
    return int.from_bytes(bits, "big")


class Region:
    __slots__ = ("x", "y", "w", "h", "bits")

    def __init__(self, x: int, y: int, w: int, h: int, bits: Optional[bytes] = None):
        self.x, self.y, self.w, self.h = x, y, w, h
        self.bits = None if bits is None or all(bits) else bytes(bits)

    # -- making one ---------------------------------------------------------------------------
    @classmethod
    def rect(cls, box: Box) -> Optional["Region"]:
        x, y, w, h = box
        return cls(x, y, w, h) if w > 0 and h > 0 else None

    @classmethod
    def of_bits(cls, x: int, y: int, w: int, h: int, bits) -> Optional["Region"]:
        """The pixels set in `bits` (w x h bytes, row by row, top-left at
        (x, y)), trimmed to those that are in; None if none are."""
        bits = bytes(bits).translate(ONE)
        rows = [bits[j * w:(j + 1) * w] for j in range(h)]
        full = [j for j in range(h) if 1 in rows[j]]
        if not full:
            return None
        j0, j1 = full[0], full[-1] + 1
        i0 = min(len(rows[j]) - len(rows[j].lstrip(b"\0")) for j in full)
        i1 = max(len(rows[j].rstrip(b"\0")) for j in full)
        return cls(x + i0, y + j0, i1 - i0, j1 - j0, b"".join(r[i0:i1] for r in rows[j0:j1]))

    @classmethod
    def of_points(cls, points) -> Optional["Region"]:
        pts = set(points)
        if not pts:
            return None
        x0, y0, w, h = mask_box(pts)
        bits = bytearray(w * h)
        for px, py in pts:
            bits[(py - y0) * w + px - x0] = 1
        return cls.of_bits(x0, y0, w, h, bits)

    @classmethod
    def lasso(cls, path: Sequence[Point]) -> Optional["Region"]:
        """What a freehand path encloses once it is closed back to its start:
        the pixels it runs over, and every pixel whose middle lies inside it
        (even-odd, so a path that crosses itself leaves a hole)."""
        if not path:
            return None
        outline = polyline_points(list(path), closed=True)
        pts = set(outline)
        poly = list(path)
        ys = [p[1] for p in poly]
        n = len(poly)
        for y in range(min(ys), max(ys) + 1):
            xs = []
            for k in range(n):
                (ax, ay), (bx, by) = poly[k], poly[(k + 1) % n]
                if (ay <= y < by) or (by <= y < ay):
                    xs.append(ax + (y - ay) * (bx - ax) / (by - ay))
            xs.sort()
            for a, b in zip(xs[0::2], xs[1::2]):
                pts.update((x, y) for x in range(math.ceil(a), math.floor(b) + 1))
        return cls.of_points(pts)

    @classmethod
    def by_color(cls, img: Image, ox: int, oy: int, px: int, py: int, contiguous: bool) -> Optional["Region"]:
        """The pixels of `img` (its top-left at slide pixel (ox, oy)) of the
        color at slide pixel (px, py): those that touch it edge to edge, as
        the Floodfill tool floods, or (`contiguous` False) all of them. Fully
        see-through pixels are one color, whatever their hidden red, green
        and blue. None if (px, py) is not on the picture. One click's worth
        of `Gather`, for the tests; Select pixels gathers click by click."""
        g = Gather(img, ox, oy, contiguous)
        g.add(px, py)
        return g.region()

    @classmethod
    def of_image(cls, img: Image, x: int, y: int) -> "Region":
        """The pixels of `img` that are not see-through, its box kept whole
        (for the mask of lifted pixels, rotated with them: `image`)."""
        d = img.data
        return cls(x, y, img.w, img.h, bytes(1 if d[4 * i + 3] else 0 for i in range(img.w * img.h)))

    # -- reading it ---------------------------------------------------------------------------
    @property
    def box(self) -> Box:
        return (self.x, self.y, self.w, self.h)

    @property
    def is_rect(self) -> bool:
        return self.bits is None

    def has(self, px: int, py: int) -> bool:
        i, j = px - self.x, py - self.y
        if not (0 <= i < self.w and 0 <= j < self.h):
            return False
        return self.bits is None or bool(self.bits[j * self.w + i])

    def points(self) -> Iterator[Point]:
        for j in range(self.h):
            for i in range(self.w):
                if self.bits is None or self.bits[j * self.w + i]:
                    yield (self.x + i, self.y + j)

    def _bits(self) -> bytes:
        return self.bits if self.bits is not None else bytes([1]) * (self.w * self.h)

    def __eq__(self, other):
        return isinstance(other, Region) and self.box == other.box and self._bits() == other._bits()

    def __hash__(self):
        return hash((self.box, self._bits()))

    def __repr__(self):
        return f"Region{self.box}" + ("" if self.bits is None else f"[{sum(self.bits)} px]")

    # -- changing it --------------------------------------------------------------------------
    def moved(self, dx: int, dy: int) -> "Region":
        return Region(self.x + dx, self.y + dy, self.w, self.h, self.bits)

    def flipped(self, axis: str, fold: int) -> "Region":
        """Mirrored about a fold (Tools > Mirror; edit/folds.py): left to right
        about the vertical line `fold` half slide pixels across ("x"), or top
        to bottom about the horizontal one ("y"). Pixel x goes to fold-1-x."""
        x, y, w, h = self.box
        if axis == "x":
            nx, ny = fold - x - w, y
            bits = None if self.bits is None else b"".join(
                self.bits[j * w:(j + 1) * w][::-1] for j in range(h))
        else:
            nx, ny = x, fold - y - h
            bits = None if self.bits is None else b"".join(
                self.bits[j * w:(j + 1) * w] for j in reversed(range(h)))
        return Region(nx, ny, w, h, bits)

    def clipped(self, within: Box) -> Optional["Region"]:
        """The part of it inside the box `within`; None if none is."""
        c = clip(self.box, within)
        if c is None:
            return None
        if c == self.box:
            return self
        if self.bits is None:
            return Region(*c)
        x, y, w, h = c
        bits = bytearray()
        for j in range(y - self.y, y - self.y + h):
            o = j * self.w + x - self.x
            bits += self.bits[o:o + w]
        return Region.of_bits(x, y, w, h, bits)

    def _over(self, box: Box) -> bytearray:
        """Its bits laid over the box `box`, which holds it."""
        x, y, w, h = box
        out = bytearray(w * h)
        src = self._bits()
        for j in range(self.h):
            o = (self.y - y + j) * w + self.x - x
            out[o:o + self.w] = src[j * self.w:(j + 1) * self.w]
        return out

    def mask(self, box: Box) -> bytes:
        """Which pixels of the box `box` are in it: w x h bytes, row by
        row, 1 where one is."""
        part = self.clipped(box)
        return bytes(part._over(box)) if part is not None else bytes(box[2] * box[3])

    def union(self, other: Optional["Region"]) -> "Region":
        """Shift: what is in either."""
        if other is None:
            return self
        x0, y0 = min(self.x, other.x), min(self.y, other.y)
        x1, y1 = max(self.x + self.w, other.x + other.w), max(self.y + self.h, other.y + other.h)
        box = (x0, y0, x1 - x0, y1 - y0)
        a, b = self._over(box), other._over(box)
        return Region.of_bits(x0, y0, box[2], box[3], (big(a) | big(b)).to_bytes(len(a), "big"))

    def minus(self, other: Optional["Region"]) -> Optional["Region"]:
        """Ctrl: what is in this and not in `other`; None if nothing is left."""
        if other is None:
            return self
        part = other.clipped(self.box)
        if part is None:
            return self
        a, b = self._bits(), part._over(self.box)
        return Region.of_bits(self.x, self.y, self.w, self.h, (big(a) & ~big(b)).to_bytes(len(a), "big"))

    # -- pictures -----------------------------------------------------------------------------
    def masked(self, img: Image, ix: int, iy: int) -> Image:
        """`img` (its top-left at slide pixel (ix, iy)) with every pixel that
        is not in this region made see-through."""
        if self.bits is None and self.x <= ix and self.y <= iy and \
                ix + img.w <= self.x + self.w and iy + img.h <= self.y + self.h:
            return img
        data = bytearray(img.data)
        for j in range(img.h):
            for i in range(img.w):
                if not self.has(ix + i, iy + j):
                    data[4 * (j * img.w + i):4 * (j * img.w + i) + 4] = CLEAR
        return Image(img.w, img.h, bytes(data))

    def image(self) -> Image:
        """Its box as a picture, white where it is in and see-through where
        not, for rotating it as lifted pixels are rotated (`of_image`)."""
        on, off = b"\xff\xff\xff\xff", CLEAR
        return Image(self.w, self.h, b"".join(on if b else off for b in self._bits()))

    # -- its ants -----------------------------------------------------------------------------
    def edge(self, k: int, ox: int, oy: int, within: Optional[Box] = None) -> List[Point]:
        """The canvas pixels its ants run on at zoom `k` with the view's
        top-left at slide pixel (ox, oy): the outermost canvas pixels of
        each slide pixel that is in, on each side where the next slide
        pixel is not. Zoomed in, a pixel whose two sides at a corner are on
        pixels that are in, but whose corner is on one that is not (an
        inward corner: a hole's corner, a step of a slant), has that one
        canvas pixel too, or the ants would skip it there (at 1x that would
        be a whole pixel, and a slant two thick). With `within` (a box of
        slide pixels: what the view shows), only those of the slide pixels
        in it, so that zoomed in the work shrinks to what is on the screen."""
        x0, y0, x1, y1 = self.x, self.y, self.x + self.w, self.y + self.h
        if within is not None:
            wx, wy, ww, wh = within
            x0, y0, x1, y1 = max(x0, wx), max(y0, wy), min(x1, wx + ww), min(y1, wy + wh)
        w, h, bits = self.w, self.h, self._bits()
        ks = range(k)
        out = set()
        for j in range(y0 - self.y, y1 - self.y):
            row = j * w
            by = (self.y + j - oy) * k
            up = j > 0
            down = j < h - 1
            for i in range(x0 - self.x, x1 - self.x):
                if not bits[row + i]:
                    continue
                bx = (self.x + i - ox) * k
                west = i > 0 and bits[row + i - 1]
                east = i < w - 1 and bits[row + i + 1]
                north = up and bits[row - w + i]
                south = down and bits[row + w + i]
                if not west:
                    out.update((bx, by + t) for t in ks)
                if not east:
                    out.update((bx + k - 1, by + t) for t in ks)
                if not north:
                    out.update((bx + t, by) for t in ks)
                if not south:
                    out.update((bx + t, by + k - 1) for t in ks)
                if k > 1:
                    if north and west and not bits[row - w + i - 1]:
                        out.add((bx, by))
                    if north and east and not bits[row - w + i + 1]:
                        out.add((bx + k - 1, by))
                    if south and west and not bits[row + w + i - 1]:
                        out.add((bx, by + k - 1))
                    if south and east and not bits[row + w + i + 1]:
                        out.add((bx + k - 1, by + k - 1))
        return sorted(out)

    def marching(self, k: int, ox: int, oy: int, within: Optional[Box] = None) -> list:
        """The canvas pixels of `edge` in order along the outline, for the
        marching outline (editor/marks.py, `march`): (px, py, n) for each
        pixel, where n counts the pixels clockwise around the selected
        pixels. So n counts the other way around a hole. The count belongs
        to the region, not to the view, so the pattern stays on the same
        pixels while the view is scrolled.

        The outline is walked side by side. Each side of a selected slide
        pixel that faces an unselected pixel is a step, and the next step is
        found from the two pixels ahead. Pixels that touch only at a corner
        are walked around separately. A canvas pixel that lies on several
        sides takes its count from its top side, then its right, bottom and
        left side."""
        w, h, wide = self.w, self.h, self.w + 2
        mask = bytearray(wide * (h + 2))         # the region with one unselected pixel around it
        bits = self._bits()
        for j in range(h):
            mask[(j + 1) * wide + 1:(j + 1) * wide + 1 + w] = bits[j * w:(j + 1) * w]
        ahead = (1, wide, -1, -wide)             # one step along a top, right, bottom and left side
        outside = (-wide, 1, wide, -1)           # from a pixel across that side
        walked = bytearray(4 * len(mask))
        steps = []                               # (place in the mask, side, turns inward after it)
        for start in range(wide + 1, len(mask) - wide - 1):
            if not mask[start]:
                continue
            for side in range(4):
                if mask[start + outside[side]] or walked[4 * start + side]:
                    continue
                p, d = start, side
                while not walked[4 * p + d]:
                    walked[4 * p + d] = 1
                    a = p + ahead[d]
                    if not mask[a]:              # the outline bends around this pixel's corner
                        steps.append((p, d, False))
                        d = (d + 1) & 3
                    elif mask[a + outside[d]]:   # an inward corner
                        steps.append((p, d, True))
                        p, d = a + outside[d], (d - 1) & 3
                    else:
                        steps.append((p, d, False))
                        p = a
        x0, y0, x1, y1 = self.x, self.y, self.x + w, self.y + h
        if within is not None:
            wx, wy, ww, wh = within
            x0, y0, x1, y1 = max(x0, wx), max(y0, wy), min(x1, wx + ww), min(y1, wy + wh)
        last = k - 1
        cells = {}                               # canvas pixel: (side, n); a lower side wins
        for e, (p, d, inward) in enumerate(steps):
            sx, sy = self.x + p % wide - 1, self.y + p // wide - 1
            bx, by, n = (sx - ox) * k, (sy - oy) * k, e * k
            if x0 <= sx < x1 and y0 <= sy < y1:
                if d == 0:
                    run = [(bx + t, by) for t in range(k)]
                elif d == 1:
                    run = [(bx + last, by + t) for t in range(k)]
                elif d == 2:
                    run = [(bx + last - t, by + last) for t in range(k)]
                else:
                    run = [(bx, by + last - t) for t in range(k)]
                for t, at in enumerate(run):
                    had = cells.get(at)
                    if had is None or d < had[0]:
                        cells[at] = (d, n + t)
            if inward and k > 1:                 # the canvas pixel in the corner itself (`edge`)
                ax, ay = ((1, 0), (0, 1), (-1, 0), (0, -1))[d]
                if x0 <= sx + ax < x1 and y0 <= sy + ay < y1:    # it lies in the next slide pixel
                    corner = ((bx + k, by), (bx + last, by + k), (bx - 1, by + last), (bx, by - 1))[d]
                    cells.setdefault(corner, (4, n + k))
        return [(px, py, n) for (px, py), (_side, n) in cells.items()]


class Gather:
    """Colors gathered from a picture by a by-color click or drag (Select
    pixels): each pixel added takes, with `contiguous`, the area of its color
    that touches it edge to edge, else every pixel of its color. `seeds` are
    the pixels added, in order, to gather them again with the other shape."""

    def __init__(self, img: Image, ox: int, oy: int, contiguous: bool):
        self.img, self.ox, self.oy, self.contiguous = img, ox, oy, contiguous
        self.mask = bytearray(img.w * img.h)
        self.colors = set()
        self.seeds: List[Point] = []

    def color(self, i: int) -> bytes:
        o, d = 4 * i, self.img.data
        return d[o:o + 4] if d[o + 3] else CLEAR

    def add(self, px: int, py: int) -> bool:
        """Gather what pixel (px, py) takes; False if it adds nothing (it is
        off the picture, or already taken)."""
        w, h = self.img.w, self.img.h
        x, y = px - self.ox, py - self.oy
        if not (0 <= x < w and 0 <= y < h):
            return False
        self.seeds.append((px, py))
        i = y * w + x
        want = self.color(i)
        mask = self.mask
        if not self.contiguous:
            if want in self.colors:
                return False
            self.colors.add(want)
            for j in range(w * h):
                if not mask[j] and self.color(j) == want:
                    mask[j] = 1
            return True
        if mask[i]:
            return False
        self.colors.add(want)
        got = flood.area(w, h, self.img.data, x, y)        # the area of its color it touches
        self.mask = bytearray((int.from_bytes(mask, "big") | int.from_bytes(got, "big")).to_bytes(w * h, "big"))
        return True

    def region(self) -> Optional[Region]:
        return Region.of_bits(self.ox, self.oy, self.img.w, self.img.h, self.mask)


class Selected(NamedTuple):
    """What Select pixels has selected, as one immutable value, so that an
    undo step can hold it (edit/session.py, `select_pixels`).

    The region is what is selected. When the by-color shapes gathered it,
    `recipe` says how, so that it can be gathered again the other way: for
    each click or drag, whether it added ("add"), took away ("take") or
    started over (""), and the pixels it passed over (`Gather.seeds`); and
    `contiguous` says which way they were gathered. The two belong
    together: a recipe is only good for the region it made."""

    region: Region
    recipe: Optional[tuple] = None     # ((combine, seeds), ...); None once anything else changed the region
    contiguous: bool = False           # gathered as touching areas (else every pixel of each color)
