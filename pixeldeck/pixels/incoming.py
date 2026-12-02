"""A picture brought in, pasted or imported: what it is, and the sizes and
pixels it can come in at (the PICTURE box, editor/pickers/photo.py, shows
them).

What is looked at, once, when it comes in:

* **How see-through it is** (`see_through`): not at all, only fully (`hard`:
  each pixel clear or solid, a sprite's way), or partly (`soft`: smooth
  edges, shadows).
* **How many colors it has** (`few_colors`): 256 or fewer, counted exactly
  (an indexed PNG, pixel art, a diagram, most screenshots of programs), or
  more (a photograph, a gradient, a JPEG's noise).
* **Whether it is pixel art made bigger** (`block_scale`), if it is larger
  than the slide: every N x N block one color. It then comes in at its own
  size, 1/N.

Then what it is (`kind`) decides how it is made smaller:

* `FEW`: 256 colors or fewer, see-through only fully if at all, and not
  a JPEG file (whose colors are never exact: `auto` finds them). Made
  smaller with nothing blended, each pixel the most central color of the
  block it stands for (pixels/fewcolors.py), so no new color appears, and
  it comes in as a bitmap. Blended instead (`blend`, for a dithered
  picture), it is averaged and comes in as a photo, its colors chosen.
* `MANY`: more colors, and opaque. Averaged, and it comes in as a photo,
  its colors chosen; its palette is looked for under a JPEG's noise
  (`own`, pixels/autopal.py) so that `auto` can give it back.
* `CLEAR`: more colors, and see-through. Averaged, see-through weighted, and
  it comes in as a bitmap in all its colors: a photo has no see-through, and
  a palette has no half-clear pixels.

The sizes (`sizes`), for a picture larger than the slide: `fit`, the largest
that fits, whatever the ratio; `whole`, its own size divided by the
smallest whole number that fits both ways; `fill`, covering the slide, the
rest trimmed evenly. A picture that fits has one size, its own.

Everything slow is done in `Incoming()`, which reports how far it has got
and may be stopped (`Canceled`) by the function it reports to: it runs
while the progress box shows (editor/working.py). The pixels for each
choice are then quick: they are made from copies kept for the purpose,
at most twice as large across as the largest size offered (averaged), or
`SPREAD` pixels of the original across and down for each pixel shown (for
a palette, which takes colors as they are, never blended).
"""

from __future__ import annotations

from dataclasses import dataclass
from math import gcd
from typing import Callable, Dict, Optional, Tuple

from . import autopal, fewcolors
from .geom import clamp
from .resample import LINEAR, resample
from .surface import H, W, Image

FEW, MANY, CLEAR = "few", "many", "clear"
NONE, HARD, SOFT = "none", "hard", "soft"
MOST = 256                   # a picture of more colors than this has many
SPREAD = 5                   # as pixels/jpeg.py: of the original, across and down, for each pixel shown
ROWS_AT_ONCE = 64            # counted in steps of this many rows, so that a photograph stops early

Report = Callable[[float], None]


class Canceled(Exception):
    """Raised by a report function to stop the work (Esc in the progress box)."""


def _quiet(_done: float) -> None:
    pass


# ---------------------------------------------------------------------------
# What the picture is
# ---------------------------------------------------------------------------
def see_through(img: Image) -> str:
    """NONE (every pixel opaque), HARD (each clear or opaque) or SOFT (some
    partly clear)."""
    alpha = img.data[3::4]
    if alpha.count(255) == len(alpha):
        return NONE
    return HARD if not alpha.translate(None, b"\x00\xff") else SOFT


def cleared(img: Image) -> Image:
    """A picture see-through only fully, with every clear pixel (0, 0, 0, 0),
    so that clear pixels of different colors count as one."""
    alpha = img.data[3::4]
    mask = bytearray(len(img.data))
    for ch in range(4):
        mask[ch::4] = alpha
    n = len(img.data)
    kept = int.from_bytes(img.data, "little") & int.from_bytes(mask, "little")
    return Image(img.w, img.h, kept.to_bytes(n, "little"))


def few_colors(img: Image, report: Report = _quiet) -> Optional[int]:
    """How many colors a picture has (clear, of a picture `cleared`, not
    counted), or None if it has more than MOST. Counted a few rows at a
    time, so that a photograph is found out within its first rows."""
    view = memoryview(img.data).cast("I")
    seen: set = set()
    step = ROWS_AT_ONCE * img.w
    for start in range(0, len(view), step):
        seen.update(view[start:start + step])
        if len(seen) > MOST + 1:
            return None
        report(min(1.0, (start + step) / max(1, len(view))))
    clear = 1 if 0 in seen and see_through(img) != NONE else 0
    n = len(seen) - clear
    return n if n <= MOST else None


def block_scale(img: Image) -> int:
    """The largest N of which the picture is N x N blocks, each one color
    (pixel art saved N times its size), or 1."""
    view = memoryview(img.data).cast("I")
    w, h = img.w, img.h
    rows = [view[y * w:(y + 1) * w] for y in range(h)]
    for n in sorted((d for d in range(2, gcd(w, h) + 1) if w % d == 0 and h % d == 0), reverse=True):
        if all(rows[y] == rows[y - y % n] for y in range(h)) and \
                all(row[k::n] == row[::n] for row in rows[::n] for k in range(1, n)):
            return n
    return 1


# ---------------------------------------------------------------------------
# The sizes it can come in at
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Size:
    kind: str                # "own" (it fits), "fit", "whole" (1/n) or "fill"
    w: int
    h: int
    n: int = 1               # for "whole": divided by this

    def text(self) -> str:
        """As the Size row reads: `fit 240x180`, `1/17 237x177`, `fill 320x180`, `200x120`."""
        size = f"{self.w}x{self.h}"
        return {"own": size, "fit": "fit " + size, "whole": f"1/{self.n} " + size, "fill": "fill " + size}[self.kind]


def fitted(w: int, h: int) -> Tuple[int, int]:
    """The largest size of the same shape within the slide."""
    if w <= W and h <= H:
        return w, h
    k = min(W / w, H / h)
    return clamp(round(w * k), 1, W), clamp(round(h * k), 1, H)


def covering(w: int, h: int) -> Tuple[int, int]:
    """The smallest size of the same shape that covers the slide."""
    k = max(W / w, H / h)
    return max(W, round(w * k)), max(H, round(h * k))


def sizes(w: int, h: int) -> list:
    """The sizes a picture of w x h is offered at, in the Size row's order:
    its own if it fits; else `fit`, then `whole` and `fill` where they
    differ from what comes before. `whole` is left out when it would
    give a width or a height of 0 pixels. That happens for a very thin,
    wide picture, where one side divided by n is less than a pixel."""
    if w <= W and h <= H:
        return [Size("own", w, h)]
    out = [Size("fit", *fitted(w, h))]
    n = max(-(-w // W), -(-h // H))
    if w // n >= 1 and h // n >= 1 and (w // n, h // n) != (out[0].w, out[0].h):
        out.append(Size("whole", w // n, h // n, n))
    if (out[0].w, out[0].h) != (W, H):
        out.append(Size("fill", W, H))
    return out


# `fill` enlarges the entire picture until it covers the slide, as long as
# the enlarged picture is at most this many slides wide and this many
# slides high. A picture that would need a larger size is cut first
# (`Incoming._filled`).
FILL_MOST = 4


def trimmed(img: Image, w: int, h: int) -> Image:
    """The middle w x h of a picture, what is over cut off evenly."""
    if (img.w, img.h) == (w, h):
        return img
    left, top = (img.w - w) // 2, (img.h - h) // 2
    rows = [img.data[4 * (img.w * y + left):4 * (img.w * y + left + w)] for y in range(top, top + h)]
    return Image(w, h, b"".join(rows))


def trim_text(w: int, h: int) -> str:
    """What `fill` cuts from a picture of w x h: `top and bottom trimmed` or `sides trimmed`."""
    cw, ch = covering(w, h)
    return "top and bottom trimmed" if ch > H else "sides trimmed" if cw > W else ""


# ---------------------------------------------------------------------------
# The picture on its way in
# ---------------------------------------------------------------------------
def _spare(img: Image) -> Optional[Tuple[int, int, int]]:
    """A color the picture does not have, to stand for its clear pixels
    while it is made smaller as a picture of few colors."""
    have = set(memoryview(img.data).cast("I"))
    for c in ((255, 0, 255), (1, 2, 3), (254, 1, 253)):
        if int.from_bytes(bytes(c) + b"\xff", "little") not in have:
            return c
    for v in range(1 << 24):
        c = (v & 255, v >> 8 & 255, v >> 16)
        if int.from_bytes(bytes(c) + b"\xff", "little") not in have:
            return c
    return None


def _swapped(img: Image, old: int, new: int) -> Image:
    """The picture with each pixel `old` (four bytes, as one number) made `new`."""
    view = memoryview(img.data).cast("I")
    if old not in view:
        return img
    out = bytearray(img.data)
    o = memoryview(out).cast("I")
    for i, v in enumerate(view):
        if v == old:
            o[i] = new
    return Image(img.w, img.h, bytes(out))


class Incoming:
    """A picture on its way in, looked at and made ready (the slow part,
    with `report` told how far it has got, 0 to 1). `halved`: it may have
    come from a JPEG that keeps color at half size (pixels/autopal.py), as
    a pasted picture may. `noisy`: it is a JPEG file, whose colors are
    never exact, so it is never of few colors: `auto` finds what they
    were. `shrink(img, w, h)`: makes the averaged copy (Pillow's, for a
    JPEG, which is quicker); by default `resample`."""

    def __init__(self, img: Image, halved: bool = True, report: Report = _quiet,
                 shrink: Optional[Callable[[Image, int, int], Image]] = None, noisy: bool = False):
        self.original = img.size
        self.clear = see_through(img)
        if self.clear == HARD:
            img = cleared(img)
        report(0.05)
        few = self.clear != SOFT and not noisy
        self.count = few_colors(img, lambda d: report(0.05 + 0.1 * d)) if few else None
        self.kind = FEW if self.count is not None else CLEAR if self.clear != NONE else MANY
        # Pixel art made bigger is looked for only in a picture larger than the slide:
        # one that fits comes in as it is, whatever its blocks.
        self.block = block_scale(img) if self.kind == FEW and (img.w > W or img.h > H) else 1
        if self.block > 1:
            img = img.resize(img.w // self.block, img.h // self.block)   # every block one color: any pixel of it
        report(0.2)
        self.base = img
        self.sizes = sizes(img.w, img.h)
        big = self.sizes[0].kind != "own"
        cw, ch = covering(img.w, img.h) if big else img.size
        self.spare = None
        self.sampled = None              # for nothing blended: SPREAD pixels for each shown
        if self.kind == FEW:
            self.sampled = img.resize(min(img.w, SPREAD * cw), min(img.h, SPREAD * ch))
            if self.clear == HARD and big:
                self.spare = _spare(img)
                self.sampled = _swapped(self.sampled, 0, int.from_bytes(bytes(self.spare) + b"\xff", "little"))
        report(0.3)
        self.averaged = img              # for blending: twice the largest size, averaged
        if big:
            aw, ah = min(img.w, 2 * cw), min(img.h, 2 * ch)
            if (aw, ah) != img.size:
                self.averaged = (shrink or (lambda i, w, h: resample(i, w, h, LINEAR)))(img, aw, ah)
        report(0.7)
        self.own = None                  # MANY: the picture in the palette found under its noise
        if self.kind == MANY:
            sampled = img.resize(min(img.w, SPREAD * cw), min(img.h, SPREAD * ch))
            found = autopal.find(sampled, halved)
            self.own = autopal.recovered(sampled, found) if found is not None else None
        report(1.0)
        self._made: Dict[tuple, Optional[Image]] = {}

    @property
    def too_big(self) -> bool:
        return self.sizes[0].kind != "own"

    def facts(self, source: str) -> str:
        """The line at the top of the box: `pasted 1920x1080, 23 colors`."""
        w, h = self.original
        colors = (f"{self.count} colors" if self.count is not None
                  else "transparent" if self.kind == CLEAR else "many colors")
        return f"{source} {w}x{h}, {colors}"

    def _at(self, img: Image, size: Size, scale) -> Image:
        """`img` made `size` by `scale(img, w, h)`; for `fill`, made to cover
        the slide and trimmed."""
        if size.kind == "own":
            return img
        if size.kind == "fill":
            return self._filled(img, size, scale)
        return scale(img, size.w, size.h)

    def _filled(self, img: Image, size: Size, scale) -> Image:
        """Return `img` enlarged to cover the slide and trimmed to the
        slide's size. A picture whose shape is far from the slide's shape,
        such as 1920x4, covers the slide only at a size of millions of
        pixels, and nearly all of those pixels are then trimmed away. Such
        a picture is first cut to its middle part, slightly larger than
        the part that the slide shows, and only that part is enlarged."""
        cw, ch = covering(*self.base.size)
        if cw > FILL_MOST * W or ch > FILL_MOST * H:
            keep_w = min(img.w, -(-img.w * size.w // cw) + 2)
            keep_h = min(img.h, -(-img.h * size.h // ch) + 2)
            cw, ch = max(size.w, round(keep_w * cw / img.w)), max(size.h, round(keep_h * ch / img.h))
            img = trimmed(img, keep_w, keep_h)
        return trimmed(scale(img, cw, ch), size.w, size.h)

    def picture(self, size: Size, blend: bool = False) -> Image:
        """Its pixels at this size: of few colors and not blended, nothing
        blended (see-through kept); else averaged."""
        key = ("picture", size, blend and self.kind == FEW)
        if key not in self._made:
            if self.kind == FEW and not blend:
                img = self._at(self.sampled, size, fewcolors.resized)
                if self.spare is not None:
                    img = _swapped(img, int.from_bytes(bytes(self.spare) + b"\xff", "little"), 0)
            else:
                img = self._at(self.averaged, size, lambda i, w, h: resample(i, w, h, LINEAR))
            self._made[key] = img
        return self._made[key]

    def own_picture(self, size: Size) -> Optional[Image]:
        """MANY: its pixels in the palette found under its noise, at this
        size, nothing blended; None if it has none."""
        if self.own is None:
            return None
        key = ("own", size)
        if key not in self._made:
            self._made[key] = self._at(self.own, size, fewcolors.resized)
        return self._made[key]

    def asks(self) -> bool:
        """Is there anything to choose? Not for a picture that fits and is
        brought in as it is (few colors, or see-through)."""
        return self.too_big or self.kind == MANY
