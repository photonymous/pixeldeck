"""JPEG pictures, read and written with Pillow when it is installed.

Pillow is the one thing outside the standard library the program can use,
and it is optional: without it everything else works, and a JPEG says what
is missing (`NeedsPillow`). It is asked for only when a JPEG is actually
read, so the program starts no slower for it.

A JPEG is turned into plain pixels here, upright (a camera's note of which
way up the picture was taken is followed). A photograph has far more pixels
than a 320x180 slide can show, so one larger than `fit` is made smaller.
For a preview it is taken one pixel in every N, never blended, like every
other preview. On its way into a deck (`blend`) it is made the largest size
that fits, by whatever ratio that takes (a photograph has no pixel grid to
keep), each pixel the average of what it covers, which keeps the
photograph's noise out of its palette (pixels/palette.py). As a slide's
background (`cover`) it is made to cover the slide and cut to it.

`recovered` is the other way in, for a JPEG of a picture drawn in a few
colors: its palette is found from its own pixels, before anything is made
smaller (pixels/autopal.py), every pixel takes its color of it, and only
then is the picture made the same size as above, each pixel the most
central color of the block it stands for. Nothing is blended, so every
pixel of it is a color of the palette.
"""

from __future__ import annotations

import importlib
import io
import os
from functools import cached_property
from typing import Optional, Tuple

from . import autopal, fewcolors
from .geom import clamp
from .resample import whole_blocks
from .errors import ImageError
from .surface import Image

SIGNATURE = b"\xff\xd8\xff"
ENDINGS = (".jpg", ".jpeg")
SPREAD = 5                   # of a large picture's own pixels, across and down, for each pixel it is shown in


class NeedsPillow(ImageError):
    """The file is a JPEG, and Pillow is not installed to read it."""


FORMATS = ["JPEG", "MPO"]          # the only decoders of Pillow's a file may reach (MPO: a camera's JPEG)


def get_pillow() -> str:
    """How to get Pillow, said where a JPEG needs it."""
    if os.name == "nt":
        return "Run Pixel Deck's installer again and accept its offer to install Pillow"
    return ("Install Pillow (python3-pil on Debian and Ubuntu, python3-pillow on Fedora), or run "
            "Pixel Deck's installer again, which offers to install it")


def is_jpeg(data: bytes) -> bool:
    return data[:3] == SIGNATURE


def pillow():
    """Pillow's Image and ImageOps modules, or NeedsPillow."""
    try:
        return importlib.import_module("PIL.Image"), importlib.import_module("PIL.ImageOps")
    except ImportError as e:
        raise NeedsPillow("Pillow is not installed") from e


def _frame(data: bytes) -> int:
    """Where the file's start of frame is: its size and its channels."""
    if not is_jpeg(data):
        raise ImageError("not a JPEG file")
    at = 2
    while at + 9 <= len(data):
        if data[at] != 0xFF:
            raise ImageError("damaged JPEG file")
        kind = data[at + 1]
        if kind == 0xFF:                     # padding
            at += 1
            continue
        if 0xD0 <= kind <= 0xD9 or kind == 0x01:     # markers with nothing after them
            at += 2
            continue
        if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):       # a start of frame
            return at
        at += 2 + ((data[at + 2] << 8) | data[at + 3])
    raise ImageError("damaged JPEG file")


def size(data: bytes) -> Tuple[int, int]:
    """(width, height) from the file's own header; Pillow is not needed."""
    at = _frame(data)
    return (data[at + 7] << 8) | data[at + 8], (data[at + 5] << 8) | data[at + 6]


def halved(data: bytes) -> bool:
    """Does the file keep its two color differences smaller than its
    brightness (4:2:0 and the like, as most do)? From its header: the
    first channel has more samples than the second. A file that cannot be
    read this far is taken not to."""
    try:
        at = _frame(data)
    except ImageError:
        return False
    if at + 15 > len(data) or data[at + 9] != 3:
        return False
    first, second = data[at + 11], data[at + 14]
    return first >> 4 > second >> 4 or first & 15 > second & 15


def fitted(w: int, h: int, fit: Tuple[int, int], cover: bool = False) -> Tuple[int, int]:
    """The size a picture of w x h is made on its way in: no larger than
    `fit`, as large as fits it; with `cover`, the size that just covers it,
    larger if need be."""
    if cover:
        k = max(fit[0] / w, fit[1] / h)
        return max(fit[0], round(w * k)), max(fit[1], round(h * k))
    if w <= fit[0] and h <= fit[1]:
        return w, h
    k = min(fit[0] / w, fit[1] / h)
    return clamp(round(w * k), 1, fit[0]), clamp(round(h * k), 1, fit[1])


def _opened(data: bytes):
    """(Pillow, the picture upright as RGBA). NeedsPillow without Pillow;
    ImageError if Pillow cannot read it."""
    pil, ops = pillow()
    try:
        return pil, ops.exif_transpose(pil.open(io.BytesIO(data), formats=FORMATS)).convert("RGBA")
    except Exception as e:                   # Pillow fails in many ways; all mean "cannot read"
        raise ImageError("not a JPEG this program can read") from e


def _pillow_says(work):
    """`work()`, with whatever Pillow raises as ImageError."""
    try:
        return work()
    except ImageError:
        raise
    except Exception as e:
        raise ImageError("not a JPEG this program can read") from e


def read(data: bytes) -> Image:
    """The whole picture as RGBA pixels, at its own size."""
    _pil, im = _opened(data)
    return _pillow_says(lambda: Image(*im.size, im.tobytes()))


def read_preview(data: bytes, fit: Tuple[int, int]) -> Image:
    """The picture within `fit` for a file list's preview, as every preview
    is made smaller: 1/N, each pixel exactly the average of the N x N it
    stands for (resample.whole_blocks). Pillow averages, so that even a
    camera's 4000x3000 is quick. The photo itself comes in by `read_fitted`."""
    _pil, im = _opened(data)
    w, h = im.size
    n = max(1, -(-w // fit[0]), -(-h // fit[1]))
    if n == 1:
        return _pillow_says(lambda: Image(w, h, im.tobytes()))
    (nw, x0, bw), (nh, y0, bh) = whole_blocks(w, n), whole_blocks(h, n)

    def work():
        part = im.crop((x0, y0, x0 + nw * bw, y0 + nh * bh)).reduce((bw, bh))   # each pixel an average
        return Image(nw, nh, part.tobytes())
    return _pillow_says(work)


def read_fitted(data: bytes, fit: Tuple[int, int]) -> Image:
    """The picture on its way into a deck: if it is larger than `fit`, made
    the largest size that fits, whatever the ratio, each pixel the average
    of what it covers; else as it is."""
    pil, im = _opened(data)
    w, h = im.size

    def work():
        if w > fit[0] or h > fit[1]:
            nw, nh = fitted(w, h, fit)
            return Image(nw, nh, im.resize((nw, nh), _filters(pil).BOX).tobytes())   # each pixel an average
        return Image(w, h, im.tobytes())
    return _pillow_says(work)


def shrunk(img: Image, w: int, h: int) -> Image:
    """`img` (a JPEG's pixels, read) made w x h by Pillow, each pixel the
    average of what it covers: what a picture brought in is made smaller
    from (pixels/incoming.py), much quicker than in Python."""
    pil, _ops = pillow()
    return _pillow_says(lambda: Image(w, h, pil.frombytes("RGBA", img.size, img.data)
                                      .resize((w, h), _filters(pil).BOX).tobytes()))


def read_cover(data: bytes, fit: Tuple[int, int]) -> Image:
    """The picture for a slide's background: made the size that just covers
    `fit`, larger if need be, and cut to `fit` about its middle."""
    pil, im = _opened(data)
    w, h = im.size

    def work():
        filters, pic = _filters(pil), im
        nw, nh = fitted(w, h, fit, cover=True)
        if (nw, nh) != (w, h):               # averaged down, or made larger smoothly
            pic = pic.resize((nw, nh), filters.BOX if nw < w else filters.BICUBIC)
        left, top = (nw - fit[0]) // 2, (nh - fit[1]) // 2
        return Image(fit[0], fit[1], pic.crop((left, top, left + fit[0], top + fit[1])).tobytes())
    return _pillow_says(work)


def _filters(pil):
    """Pillow's resampling filters (moved in version 9.1)."""
    return getattr(pil, "Resampling", pil)


def recovered(data: bytes, fit: Tuple[int, int], cover: bool = False) -> Optional[Image]:
    """The picture in the palette it was drawn in, the size `read` brings
    it in at (`blend`, or `cover`); None if it has no palette (a
    photograph). The palette is found from the file's own pixels and each
    takes its color of it; made smaller, each pixel is then the most
    central color of its block, never a blend (pixels/autopal.py). Made
    larger, to cover the slide, it is made larger smoothly and each pixel
    takes the nearest color of the palette.

    Of a picture with more than `SPREAD` pixels across or down for each one
    it comes in with, only that many are taken, evenly spread and none of
    them blended: enough to find its palette and to choose each pixel's
    color by, and a 12-megapixel file takes no longer than one of a
    megapixel."""
    pil, ops = pillow()
    try:
        im = ops.exif_transpose(pil.open(io.BytesIO(data), formats=FORMATS)).convert("RGBA")
        w, h = im.size
        nw, nh = fitted(w, h, fit, cover)
        sw, sh = min(w, SPREAD * nw), min(h, SPREAD * nh)
        if (sw, sh) != (w, h):
            im = im.resize((sw, sh), _filters(pil).NEAREST)
        own = Image(sw, sh, im.tobytes())
    except Exception as e:                   # as in `read`
        raise ImageError("not a JPEG this program can read") from e
    found = autopal.find(own, halved(data))
    if found is None:
        return None
    if nw > w or nh > h:                     # only to cover: larger, smoothly
        return fewcolors.snapped(read_cover(data, fit), found.colors)
    pic = fewcolors.resized(autopal.recovered(own, found), nw, nh)
    if cover:
        left, top = (nw - fit[0]) // 2, (nh - fit[1]) // 2
        rows = [pic.data[4 * (nw * y + left):4 * (nw * y + left + fit[0])] for y in range(top, top + fit[1])]
        pic = Image(fit[0], fit[1], b"".join(rows))
    return pic


class Jpeg:
    """A JPEG on its way into a deck: `img`, its pixels within `fit` as
    `read` brings them in (each an average; with `cover`, a slide's worth
    that covers `fit`), and `own`, the same picture in the palette it was
    drawn in (`recovered`; None if it has none), found from the file's
    own pixels the first time it is asked for."""

    def __init__(self, data: bytes, fit: Tuple[int, int], cover: bool = False):
        self.img = read_cover(data, fit) if cover else read_fitted(data, fit)
        self._file = (data, fit, cover)

    @cached_property
    def own(self) -> Optional[Image]:
        try:
            return recovered(*self._file)
        except ImageError:                   # read once already: it will not happen, and is no palette
            return None


def write(img: Image, quality: int = 95) -> bytes:
    """An opaque picture as a JPEG file: high quality, and every pixel's
    color kept at full size (no 4:2:0 subsampling, which would smear the
    colors of pixel art). Raises NeedsPillow without Pillow."""
    pil, _ops = pillow()
    pic = pil.frombytes("RGBA", (img.w, img.h), bytes(img.data)).convert("RGB")
    buf = io.BytesIO()
    pic.save(buf, "JPEG", quality=quality, subsampling=0)
    return buf.getvalue()
