"""The pixel surface: an RGB frame buffer held in a bytearray.

Every write to a `Surface` clips to `clip`, a color with alpha is blended
into what is underneath, rounding to the nearest whole value, and nothing
softens an edge (the pinned digests hold it to exactly this).

`Raster` is a drawing recorded once and replayed many times: the slide
renderer keeps one per object, so an object that has not changed is copied
row by row at C speed instead of being drawn again.
"""

from __future__ import annotations

from array import array
from bisect import bisect_right
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .geom import Point
from .patterns import BLACK, Color, as_paint, opaque, rgb_bytes

W, H = 320, 180
# Everything on a slide is kept within half a slide of it (pixels/geom.py,
# `limited`): this box, in slide pixels, which the 50% view shows whole.
AROUND = (-(W // 2), -(H // 2), 2 * W, 2 * H)

CLEAR = bytes(4)         # a fully see-through RGBA pixel


class Image:
    """An RGBA picture: width, height and 4 bytes per pixel, row by row."""

    __slots__ = ("w", "h", "data")

    def __init__(self, w: int, h: int, data: Optional[bytes] = None):
        self.w, self.h = w, h
        self.data = bytes(data) if data is not None else bytes(4 * w * h)
        if len(self.data) != 4 * w * h:
            raise ValueError("image data has the wrong length")

    @property
    def size(self) -> Tuple[int, int]:
        return (self.w, self.h)

    def pixel(self, x: int, y: int) -> Color:
        i = 4 * (y * self.w + x)
        return tuple(self.data[i:i + 4])

    def resize(self, w: int, h: int) -> "Image":
        """Nearest neighbor: each pixel the source pixel under its center."""
        if (w, h) == (self.w, self.h):
            return self
        return picked(self, nearest_indices(self.w, w), nearest_indices(self.h, h))

    def cut(self, x: int, y: int, w: int, h: int) -> "Image":
        """The w x h pixels of the picture whose top-left pixel is (x, y)."""
        rows = [self.data[4 * (self.w * j + x):4 * (self.w * j + x + w)] for j in range(y, y + h)]
        return Image(w, h, b"".join(rows))

    def __eq__(self, other):
        return isinstance(other, Image) and (self.w, self.h, self.data) == (other.w, other.h, other.data)

    def __hash__(self):
        return hash((self.w, self.h, self.data))


# The array type code whose items are 32 bits: one RGBA pixel each.
PIXEL_CODE = next(code for code in "IL" if array(code).itemsize == 4)


def picked(img: Image, xs: Sequence[int], ys: Sequence[int]) -> Image:
    """A picture of len(xs) x len(ys) pixels: the pixel of `img` in column
    xs[i] of row ys[j] at (i, j), copied whole. Each row is picked once
    from the pixels as 32-bit items, which `map` does at C speed, and a
    row that `ys` repeats is reused."""
    pixels = array(PIXEL_CODE)
    pixels.frombytes(img.data)
    sw = img.w
    made: Dict[int, bytes] = {}
    rows = []
    for sy in ys:
        row = made.get(sy)
        if row is None:
            line = pixels[sy * sw:(sy + 1) * sw]
            row = made[sy] = array(PIXEL_CODE, map(line.__getitem__, xs)).tobytes()
        rows.append(row)
    return Image(len(xs), len(ys), b"".join(rows))


def nearest_indices(src: int, dst: int) -> List[int]:
    """Which source column each of `dst` columns takes: the one under its
    center, worked out exactly in whole numbers (a center exactly on the
    line between two takes the second), so that it never depends on a
    rounding (pixels/resample.py)."""
    return [min(src - 1, (2 * i + 1) * src // (2 * dst)) for i in range(max(0, dst))]


class Surface:
    """An opaque RGB frame buffer. All drawing clips to `self.clip`, which
    must lie within the buffer: a clip box that reaches past the left or
    right edge lets a row's pixels appear at the other side."""

    __slots__ = ("w", "h", "buf", "clip")

    def __init__(self, w: int = W, h: int = H, color: Color = BLACK):
        self.w, self.h = w, h
        self.buf = bytearray(rgb_bytes(color) * (w * h))
        self.clip = (0, 0, w, h)

    def copy(self) -> "Surface":
        other = Surface.__new__(Surface)
        other.w, other.h, other.clip = self.w, self.h, self.clip
        other.buf = bytearray(self.buf)
        return other

    def to_bytes(self) -> bytes:
        return bytes(self.buf)

    # -- copying between surfaces of one size (no clip) --------------------------
    def assign(self, other: "Surface") -> None:
        """Every pixel of `other` here."""
        self.buf[:] = other.buf

    def row(self, y: int, x: int = 0, n: Optional[int] = None) -> bytes:
        """`n` pixels of row y from x (all the rest by default), as RGB bytes."""
        o = 3 * (y * self.w + x)
        return bytes(self.buf[o:o + 3 * (self.w - x if n is None else n)])

    def put_row(self, y: int, rgb: bytes, x: int = 0) -> None:
        """RGB bytes into row y from x."""
        o = 3 * (y * self.w + x)
        self.buf[o:o + len(rgb)] = rgb

    def take_span(self, src: "Surface", y: int, x: int, n: int, from_x: Optional[int] = None) -> None:
        """`n` pixels of row y of `src`, from `from_x` (`x` by default), here
        from pixel x of the same row."""
        o, f = 3 * (y * self.w + x), 3 * (y * src.w + (x if from_x is None else from_x))
        self.buf[o:o + 3 * n] = src.buf[f:f + 3 * n]

    def take_pixels(self, src: "Surface", indexes) -> None:
        """These pixels of `src` (each numbered y * w + x) here."""
        b, s = self.buf, src.buf
        for i in indexes:
            o = 3 * i
            b[o:o + 3] = s[o:o + 3]

    # -- single pixels -----------------------------------------------------
    def put(self, x: int, y: int, c: Optional[Color]) -> None:
        if c is None:
            return
        x0, y0, x1, y1 = self.clip
        if not (x0 <= x < x1 and y0 <= y < y1):
            return
        i = (y * self.w + x) * 3
        b = self.buf
        if len(c) == 3 or c[3] == 255:
            b[i], b[i + 1], b[i + 2] = c[0], c[1], c[2]
        elif c[3]:
            a = c[3]
            na = 255 - a
            b[i] = (c[0] * a + b[i] * na + 127) // 255
            b[i + 1] = (c[1] * a + b[i + 1] * na + 127) // 255
            b[i + 2] = (c[2] * a + b[i + 2] * na + 127) // 255

    def get(self, x: int, y: int) -> Color:
        i = (y * self.w + x) * 3
        return (self.buf[i], self.buf[i + 1], self.buf[i + 2])

    # -- fills -------------------------------------------------------------
    def fill_rect(self, x: int, y: int, w: int, h: int, paint) -> None:
        paint = as_paint(paint)
        if paint is None:
            return
        cx0, cy0, cx1, cy1 = self.clip
        x0, x1 = max(x, cx0), min(x + w, cx1)
        y0, y1 = max(y, cy0), min(y + h, cy1)
        if x0 >= x1 or y0 >= y1:
            return
        stride = self.w * 3
        for j in range(y0, y1):
            row = paint.row_bytes(j, x0, x1)
            if row is not None:
                o = j * stride + x0 * 3
                self.buf[o:o + len(row)] = row
            else:
                for i in range(x0, x1):
                    self.put(i, j, paint.at(i, j))

    def paint_mask(self, mask: Iterable[Point], paint) -> None:
        paint = as_paint(paint)
        for x, y in mask:
            self.put(x, y, paint.at(x, y))

    def frame(self, x: int, y: int, w: int, h: int, color: Color) -> None:
        """1 px rectangle outline."""
        self.hline(x, y, w, color)
        self.hline(x, y + h - 1, w, color)
        self.vline(x, y, h, color)
        self.vline(x + w - 1, y, h, color)

    def hline(self, x: int, y: int, w: int, color: Color) -> None:
        if opaque(color):
            self.fill_rect(x, y, w, 1, color)
        else:
            for i in range(x, x + w):
                self.put(i, y, color)

    def vline(self, x: int, y: int, h: int, color: Color) -> None:
        for j in range(y, y + h):
            self.put(x, j, color)

    # -- text --------------------------------------------------------------
    def text(self, x: int, y: int, text: str, font, color: Color,
             sx: int = 1, sy: int = 1) -> None:
        """Draw text with its cell box at (x, y); each font pixel = sx*sy block."""
        if sx == 1 and sy == 1 and (len(color) == 3 or color[3] == 255):
            # Nearly all the text the interface draws: solid, at 1x. The
            # same pixels as below, written straight into the buffer.
            x0, y0, x1, y1 = self.clip
            buf, stride, rgb = self.buf, self.w * 3, bytes(color[:3])
            for px, py in font.pixels(text):
                qx, qy = x + px, y + py
                if x0 <= qx < x1 and y0 <= qy < y1:
                    i = qy * stride + qx * 3
                    buf[i:i + 3] = rgb
            return
        if len(color) == 3 or color[3] == 255:
            # Enlarged and solid (the title menu): each font pixel's block
            # written a row at a time.
            x0, y0, x1, y1 = self.clip
            buf, stride, rgb = self.buf, self.w * 3, bytes(color[:3])
            for px, py in font.pixels(text):
                bx, by = x + px * sx, y + py * sy
                a, b = max(bx, x0), min(bx + sx, x1)
                if a < b:
                    seg = rgb * (b - a)
                    for qy in range(max(by, y0), min(by + sy, y1)):
                        i = qy * stride + a * 3
                        buf[i:i + len(seg)] = seg
            return
        put = self.put
        for px, py in font.pixels(text):
            bx, by = x + px * sx, y + py * sy
            for j in range(sy):
                for i in range(sx):
                    put(bx + i, by + j, color)

    # -- pictures ------------------------------------------------------------
    def blit(self, img: Image, x: int, y: int) -> None:
        """Copy an RGBA image 1:1, honoring its alpha."""
        Raster().add_image(img, x, y).apply(self)

    def blit_surface(self, other: "Surface", x: int = 0, y: int = 0) -> None:
        for j in range(other.h):
            ty = y + j
            if not (self.clip[1] <= ty < self.clip[3]):
                continue
            a = max(x, self.clip[0])
            b = min(x + other.w, self.clip[2])
            if a >= b:
                continue
            so = (j * other.w + (a - x)) * 3
            to = (ty * self.w + a) * 3
            self.buf[to:to + 3 * (b - a)] = other.buf[so:so + 3 * (b - a)]

    # -- whole-frame effects -------------------------------------------------
    def dim(self, keep: float = 0.35, toward: int = 0) -> None:
        """Push the frame into the background behind a modal screen: every
        channel `keep` of the way from the gray level `toward` (0, black, by
        default) to what it was."""
        lut = bytes(int(v * keep + toward * (1 - keep)) for v in range(256))
        buf = self.buf
        dimmed = buf.translate(lut)
        w = self.w
        veil = bytes((toward,))
        for y in range(self.h):
            o = y * w * 3
            row = bytearray(dimmed[o:o + 3 * w])
            first = 1 if (y & 1) == 0 else 0       # pixels where x + y is odd go all the way
            for k in range(3):
                part = row[3 * first + k::6]
                row[3 * first + k::6] = veil * len(part)
            buf[o:o + 3 * w] = row

    def scaled(self, levels: int, level: int) -> "Surface":
        """Every channel times level/levels, rounded down: one fade step."""
        lut = bytes(v * level // levels for v in range(256))
        other = self.copy()
        other.buf = bytearray(self.buf.translate(lut))
        return other


# What a run's tuple and a blended pixel's cost beside their colors (the
# weight a cache gives a raster: `Raster.weight`).
RUN_BYTES, PX_BYTES = 80, 120


class Raster:
    """A drawing recorded as row runs and blended pixels, replayed by `apply`.

    Opaque pixels become runs of RGB bytes, copied by slice. Pixels with
    alpha are kept in drawing order, repeats included, so that replaying
    blends exactly as drawing them one at a time would.
    """

    __slots__ = ("ops", "_pixels", "_rows", "_box")

    def __init__(self):
        self.ops: List[Tuple] = []
        self._pixels = self._rows = self._box = None

    # -- recording -------------------------------------------------------------
    def add_points(self, points: Iterable[Point], paint) -> "Raster":
        paint = as_paint(paint)
        if paint is None:
            return self
        solid: Dict[Point, Color] = {}
        blended: List[Tuple[int, int, Color]] = []
        at = paint.at
        for x, y in points:
            c = at(x, y)
            if c is None:
                continue
            if len(c) == 3 or c[3] == 255:
                solid[(x, y)] = c
            elif c[3]:
                blended.append((x, y, c))
        if solid:
            self.ops.append(("runs", _runs(solid)))
        if blended:
            self.ops.append(("px", blended))
        self._pixels = self._rows = self._box = None
        return self

    def add_rect(self, x: int, y: int, w: int, h: int, paint) -> "Raster":
        paint = as_paint(paint)
        if paint is None or w <= 0 or h <= 0:
            return self
        if paint.row_bytes(y, x, x + w) is None:
            return self.add_points(((i, j) for j in range(y, y + h) for i in range(x, x + w)), paint)
        self.ops.append(("runs", [(j, x, paint.row_bytes(j, x, x + w)) for j in range(y, y + h)]))
        self._pixels = self._rows = self._box = None
        return self

    def add_image(self, img: Image, x: int, y: int) -> "Raster":
        runs, blended = [], []
        data, w = img.data, img.w
        for j in range(img.h):
            row = data[4 * w * j:4 * w * (j + 1)]
            alphas = row[3::4]
            if alphas.count(255) == w:
                rgb = bytearray(3 * w)
                rgb[0::3], rgb[1::3], rgb[2::3] = row[0::4], row[1::4], row[2::4]
                runs.append((y + j, x, bytes(rgb)))
                continue
            i = 0
            while i < w:
                a = alphas[i]
                if a == 255:
                    k = i
                    while k < w and alphas[k] == 255:
                        k += 1
                    seg = row[4 * i:4 * k]
                    rgb = bytearray(3 * (k - i))
                    rgb[0::3], rgb[1::3], rgb[2::3] = seg[0::4], seg[1::4], seg[2::4]
                    runs.append((y + j, x + i, bytes(rgb)))
                    i = k
                else:
                    if a:
                        blended.append((x + i, y + j, tuple(row[4 * i:4 * i + 4])))
                    i += 1
        if runs:
            self.ops.append(("runs", runs))
        if blended:
            self.ops.append(("px", blended))
        self._pixels = self._rows = self._box = None
        return self

    def moved(self, dx: int, dy: int) -> "Raster":
        """The same drawing, `dx` and `dy` pixels away (its rows of bytes
        shared, not copied)."""
        r = Raster()
        for kind, data in self.ops:
            if kind == "runs":
                r.ops.append(("runs", [(y + dy, x + dx, row) for y, x, row in data]))
            else:
                r.ops.append(("px", [(x + dx, y + dy, c) for x, y, c in data]))
        return r

    @classmethod
    def coverage(cls, rasters: Iterable["Raster"]) -> "Raster":
        """A drawing that touches exactly the pixels that any of `rasters`
        touches, for `covers` alone: its pixels are opaque black, and it is
        never drawn."""
        rows: Dict[int, List[Tuple[int, int]]] = {}
        for r in rasters:
            for y, (starts, ends) in r._spans().items():
                rows.setdefault(y, []).extend(zip(starts, ends))
        runs = []
        for y in sorted(rows):
            spans = sorted(rows[y])
            a, b = spans[0]
            for s, e in spans[1:]:
                if s <= b:
                    b = max(b, e)
                else:
                    runs.append((y, a, bytes(3 * (b - a))))
                    a, b = s, e
            runs.append((y, a, bytes(3 * (b - a))))
        out = cls()
        if runs:
            out.ops.append(("runs", runs))
        return out

    def extend(self, other: "Raster") -> "Raster":
        self.ops.extend(other.ops)
        self._pixels = self._rows = self._box = None
        return self

    # -- replaying ---------------------------------------------------------------
    def bounds(self) -> Tuple[int, int, int, int]:
        """(x0, y0, x1, y1) around every pixel it draws; empty (x0 > x1) if none."""
        if self._box is None:
            xs, ys, ends = [], [], []
            for kind, data in self.ops:
                if kind == "runs":
                    ys += [p[0] for p in data]
                    xs += [p[1] for p in data]
                    ends += [p[1] + len(p[2]) // 3 for p in data]
                else:
                    xs += [p[0] for p in data]
                    ys += [p[1] for p in data]
                    ends += [p[0] + 1 for p in data]
            self._box = (min(xs), min(ys), max(ends), max(ys) + 1) if xs else (1, 1, 0, 0)
        return self._box

    def apply(self, s: Surface) -> None:
        cx0, cy0, cx1, cy1 = s.clip
        buf, stride = s.buf, s.w * 3
        bx0, by0, bx1, by1 = self.bounds()
        inside = cx0 <= bx0 and cy0 <= by0 and bx1 <= cx1 and by1 <= cy1
        for kind, data in self.ops:
            if kind == "runs" and inside:          # nearly always: nothing to clip
                for y, x, row in data:
                    o = y * stride + x * 3
                    buf[o:o + len(row)] = row
            elif kind == "runs":
                for y, x, row in data:
                    if y < cy0 or y >= cy1:
                        continue
                    n = len(row) // 3
                    a, b = max(x, cx0), min(x + n, cx1)
                    if a >= b:
                        continue
                    o = y * stride + a * 3
                    buf[o:o + 3 * (b - a)] = row[3 * (a - x):3 * (b - x)]
            else:
                put = s.put
                for x, y, c in data:
                    put(x, y, c)

    def to_image(self, box: Tuple[int, int, int, int]) -> Image:
        """The drawing on its own, as an RGBA picture of `box` (x, y, w, h):
        see-through wherever it draws nothing, and exactly as see-through as
        what it draws. Blended pixels are laid over what is beneath them by
        the ordinary rule (source over), rounded as `Surface.put` rounds."""
        x0, y0, w, h = box
        out = bytearray(4 * w * h)
        for kind, data in self.ops:
            if kind == "runs":
                for y, x, row in data:
                    if not y0 <= y < y0 + h:
                        continue
                    a, b = max(x, x0), min(x + len(row) // 3, x0 + w)
                    if a >= b:
                        continue
                    seg = row[3 * (a - x):3 * (b - x)]
                    o = 4 * ((y - y0) * w + (a - x0))
                    n = b - a
                    out[o:o + 4 * n:4], out[o + 1:o + 4 * n:4], out[o + 2:o + 4 * n:4] = seg[0::3], seg[1::3], seg[2::3]
                    out[o + 3:o + 4 * n:4] = b"\xff" * n
            else:
                for x, y, c in data:
                    if not (x0 <= x < x0 + w and y0 <= y < y0 + h):
                        continue
                    o = 4 * ((y - y0) * w + (x - x0))
                    sa, da = c[3], out[o + 3]
                    na = 255 - sa
                    oa = sa + (da * na + 127) // 255
                    if oa:
                        for k in range(3):
                            out[o + k] = (c[k] * sa * 255 + out[o + k] * da * na + (oa * 255) // 2) // (oa * 255)
                    out[o + 3] = oa
        return Image(w, h, bytes(out))

    def covers(self, x: int, y: int) -> bool:
        """Is (x, y) one of the pixels this drawing touches? Answered from
        its rows of spans (`_spans`), made once."""
        if self._rows is None:
            self._rows = self._spans()
        starts_ends = self._rows.get(y)
        if starts_ends is None:
            return False
        starts, ends = starts_ends
        i = bisect_right(starts, x) - 1
        return i >= 0 and x < ends[i]

    def _spans(self) -> Dict[int, Tuple[List[int], List[int]]]:
        """{row: (starts, ends)}: the pixels it touches in each row, as
        spans that neither overlap nor touch, left to right."""
        rows: Dict[int, List[Tuple[int, int]]] = {}
        for kind, data in self.ops:
            if kind == "runs":
                for yy, xx, row in data:
                    rows.setdefault(yy, []).append((xx, xx + len(row) // 3))
            else:
                for xx, yy, _c in data:
                    rows.setdefault(yy, []).append((xx, xx + 1))
        out = {}
        for yy, spans in rows.items():
            spans.sort()
            starts, ends = [spans[0][0]], [spans[0][1]]
            for a, b in spans[1:]:
                if a <= ends[-1]:
                    ends[-1] = max(ends[-1], b)
                else:
                    starts.append(a)
                    ends.append(b)
            out[yy] = (starts, ends)
        return out

    def pixels(self) -> set:
        """Every pixel it touches, as a set, made once (a line's `near`, the
        web page's boxes; `covers` asks its spans)."""
        if self._pixels is None:
            cover = set()
            for kind, data in self.ops:
                if kind == "runs":
                    for yy, xx, row in data:
                        cover.update((xx + i, yy) for i in range(len(row) // 3))
                else:
                    cover.update((xx, yy) for xx, yy, _ in data)
            self._pixels = cover
        return self._pixels

    def blended(self) -> set:
        """The pixels it draws partly see-through, wherever they end up."""
        return {(x, y) for kind, data in self.ops if kind == "px" for x, y, _c in data}

    def left_partly_clear(self) -> set:
        """The pixels it leaves partly see-through, as `to_image` keeps them:
        blended pixels that no solid run of its own covers later."""
        out = set()
        for kind, data in self.ops:
            if kind == "runs":
                for y, x, row in data:
                    for i in range(len(row) // 3):
                        out.discard((x + i, y))
            else:
                out.update((x, y) for x, y, _c in data)
        return out

    def weight(self) -> int:
        """About how many bytes it holds: its rows of runs, its blended
        pixels, and its spans and the set of covered pixels once they have been
        asked for."""
        n = 0
        for kind, data in self.ops:
            if kind == "runs":
                n += sum(len(row) for _y, _x, row in data) + RUN_BYTES * len(data)
            else:
                n += PX_BYTES * len(data)
        if self._pixels is not None:
            n += PX_BYTES * len(self._pixels)
        if self._rows is not None:
            n += sum(RUN_BYTES * len(starts) for starts, _e in self._rows.values())
        return n


def _runs(solid: Dict[Point, Color]) -> List[Tuple[int, int, bytes]]:
    """Group opaque pixels into horizontal runs of RGB bytes."""
    rgb = {c: rgb_bytes(c) for c in set(solid.values())}     # each color's bytes, made once
    rows: Dict[int, List[int]] = {}
    for (x, y) in solid:
        rows.setdefault(y, []).append(x)
    out = []
    for y in sorted(rows):
        xs = sorted(rows[y])
        start = prev = xs[0]
        parts = [rgb[solid[(start, y)]]]
        for x in xs[1:]:
            if x == prev + 1:
                parts.append(rgb[solid[(x, y)]])
            else:
                out.append((y, start, b"".join(parts)))
                start, parts = x, [rgb[solid[(x, y)]]]
            prev = x
        out.append((y, start, b"".join(parts)))
    return out
