"""Photos: a JPEG brought in, kept as its own colors and drawn in a palette.

A photo keeps the picture as it came in (`source`: no larger than a slide,
each pixel the average of those it stands for, see pixels/jpeg.py) and how
many colors it is shown in (`bits`, `gray`, `dither`, see pixels/palette.py).
Its palette is put on as it is drawn, so dithering is always at the size it
is shown:

* Shown smaller than its own pixels, it is first made smaller, each pixel
  the average of those it covers, then dithered at that size. Shrinking
  never breaks the dither.
* Shown at its own size or larger, it is dithered at its own size and then
  made bigger as a bitmap is, each pixel a block (chunky, the way every
  picture in Pixel Deck grows).
* Mirrored or rotated by quarters after that, its pixels moved as they are.
* Rotated to any other angle, it is stretched and rotated first, in its
  own colors and in one sampling (pixels/transform.py), and its palette is
  put on last: the dither is made for the pixels shown and is never itself
  rotated. (The dither is how a photo is shown, not what it is.) Shown
  larger than its own size it keeps its blocks: dithered at its own size,
  each pixel then the block under its center.

A photo in a palette keeps to its palette's colors whatever is done to it,
so its Interpolation is always Nearest (`palettized`): blending would make
colors the palette does not have. Only a photo in every color (`full`) can
be Linear, made bigger and rotated smoothly.

At `auto` (kept as bits past `full`) it is shown in the palette it was drawn in,
found again from its pixels (pixels/autopal.py), and never dithered. The
picture in that palette is `auto`, made when the JPEG came in, from the
file's own pixels before they were made smaller; a photo without one (it
came in before there was `auto`, or its file had no palette) has it found
from `source` instead, and failing that is shown as at 16 bits. Such a
picture is never averaged: shown smaller, each pixel is the most central
color of the pixels it stands for, upright of its block and rotated of
what it covers (pixels/fewcolors.py), so every pixel stays a color of the
palette. Shown larger it grows in blocks.

Its colors are never the color chooser's memory: nobody chose them. It has
no pixels to draw in: the Pencil, the Fill tool, Replace color and Edit
frames work in a bitmap, which `as_bitmap` makes of it (what is shown, its
palette and place kept), once the author has agreed to it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Optional, Tuple

from ...pixels import autopal, fewcolors
from ...pixels.palette import AUTO, FULL, in_auto, reduced
from ...pixels.resample import LINEAR, NEAREST, resample
from ...pixels.surface import Image, Raster
from ...pixels.distort import AVERAGE
from ...pixels.transform import cleared, transformed
from ..assets import Asset
from .base import BLENDED, DISTORT, INTERP, ORIGINAL_SIZE, PHOTO, Obj, register
from .bitmap import Bitmap
from .rotatable import PlacedImage, Quad, stepped, whole_step

@lru_cache(maxsize=24)
def _drawn_in(source: Asset) -> Optional[Image]:
    """A picture in the palette it was drawn in, found from its pixels;
    None for one that has none. Looked for once, for the last few pictures."""
    return autopal.drawn_in(source.frames[0])


@lru_cache(maxsize=24)
def _shown(source: Asset, auto: Optional[Asset], w: int, h: int, interp: str, bits: int, gray: bool,
           dither: bool) -> Image:
    """A photo's pixels in its palette, before they are placed
    (`Photo.shown_pixels`), kept for the pictures last shown. Where a
    photo is, how it is rotated and whether it is mirrored change nothing
    of them, so a photo that is dragged, nudged or rotated is not dithered
    again for every frame (a slide's worth of Floyd-Steinberg takes most
    of a tenth of a second)."""
    img = source.frames[0]
    resize = (w, h) != img.size and (interp == LINEAR or w < img.w or h < img.h)
    if bits < AUTO:
        if resize:
            img = resample(img, w, h, LINEAR)        # made smaller: each pixel an average
        return reduced(img, bits, gray, dither)
    own = auto.frames[0] if auto is not None else _drawn_in(source)
    if own is not None and resize:           # in its own palette: nothing blended, nothing dithered
        own = fewcolors.resized(own, w, h)
    elif resize:
        img = resample(img, w, h, LINEAR)
    return in_auto(img, own, gray)           # no palette to find: as at 16 bits, undithered


@lru_cache(maxsize=24)
def _rotated(source: Asset, w: int, h: int, interp: str, bits: int, gray: bool, dither: bool,
             angle: int, flip: bool) -> Tuple[Image, int, int]:
    """A photo rotated off the quarters, as it is shown with its top-left
    at (0, 0): (its pixels, their x, their y). Stretched and rotated in its
    own colors, and only then put in its palette, so the dither is made
    for the pixels shown. Kept for the last few, as `_shown` is."""
    img = source.frames[0]
    blended = interp == LINEAR or w < img.w or h < img.h     # as `_shown` resizes: smaller is an average
    img, x, y = transformed(img, w, h, angle, flip, LINEAR if blended else NEAREST)
    img = reduced(img, bits, gray, dither) if bits < AUTO else in_auto(img, None, gray)
    return cleared(img), x, y


@lru_cache(maxsize=24)
def _own_rotated(source: Asset, auto: Optional[Asset], w: int, h: int, gray: bool,
                 angle: int, flip: bool) -> Tuple[Image, int, int]:
    """A photo in the palette it was drawn in, shown smaller and rotated
    off the quarters, with its top-left at (0, 0): (its pixels, their x,
    their y). Each pixel the most central color of those it covers, so
    nothing is blended; kept for the last few."""
    own = auto.frames[0] if auto is not None else _drawn_in(source)
    img, x, y = fewcolors.transformed(own, w, h, angle, flip)
    return (fewcolors.grays(img) if gray else img), x, y


@register
@dataclass(frozen=True)
class Photo(PlacedImage, Obj):
    x: int
    y: int
    w: int
    h: int
    source: Asset                 # its own pixels, as they came in: a PNG among the deck's assets
    id: int = 0
    bits: int = 8                 # 1 to 16 bits, FULL: every color, or AUTO: the palette it was drawn in
    gray: bool = False            # grays instead of colors
    dither: bool = True           # Floyd-Steinberg (never at AUTO)
    angle: int = 0
    flip: bool = False
    interp: str = NEAREST         # made bigger in blocks, or smoothly
    auto: Optional[Asset] = None  # the picture in the palette it was drawn in, found from the JPEG's own pixels
    quad: Optional[Quad] = None   # where its four corners are, once it is distorted (rotatable.Quad)

    SHRINKS = True           # shown smaller than its own size: averaged, then dithered
    PINS = False             # no `pin`: Crop to slide crops it only where whole numbers place it
    ANY_SIZE = True          # the mouse resizes it to any size, a corner keeping its shape (`resized_in_steps`)
    DISTORTS = True          # Object > Transform > Distort: its corners are grabbed, and its sides between them
    GRABS_SIDES = True
    TYPE = "photo"
    KIND = "PHOTO"
    PROPS = frozenset({ORIGINAL_SIZE, INTERP, PHOTO, DISTORT})         # and BLENDED, in every color (`props`)
    HELP = "kind.photo"

    @classmethod
    def from_image(cls, img: Image, x: int, y: int, new_id: int, name: str = "photo.png", **colors) -> "Photo":
        """A photo of these pixels, at its own size, with its top-left at
        (x, y); `colors` are any of `bits`, `gray` and `dither`."""
        return cls(x, y, img.w, img.h, Asset.of_image(img, name), new_id, **colors)

    def source_size(self):
        return self.source.frames[0].size

    def recovered(self) -> Optional[Image]:
        """Its picture in the palette it was drawn in, at its own size:
        `auto`, or else found now from `source`. None if it has no palette."""
        return self.auto.frames[0] if self.auto is not None else _drawn_in(self.source)

    def shown_pixels(self) -> Image:
        """Its pixels in its palette, before they are placed: at the size it
        is shown if that is smaller than its own (or it is linear), else at
        its own size, to be made bigger in blocks."""
        return _shown(self.source, self.auto, self.w, self.h, self.interp, self.bits, self.gray, self.dither)

    # Dragged by the mouse, a photo takes any size up to its own: it is
    # averaged and dithered again at whatever size it is shown, so it has no
    # blocks to keep even. A corner keeps its shape (the same factor across
    # and down); a side moves alone. Made larger than its own pixels it keeps
    # to whole multiples, as a bitmap does, unless it is Linear: each of its
    # pixels is then a block. (`Ctrl` stretches it freely: `resized`.)
    def any_size(self) -> bool:
        return False

    def corner_size(self, free, sw, sh):
        f = max(free.w / sw, free.h / sh)
        return self.side_size(sw * f, sw), self.side_size(sh * f, sh)

    def side_size(self, asked, own):
        f = asked / own
        if f > 1 and self.interp != LINEAR:
            return stepped(own, whole_step(f, False))
        return max(1, round(own * f))

    def __post_init__(self):
        super().__post_init__()
        if self.palettized and self.interp != NEAREST:
            # A photo in a palette is never blended. Set here, whatever makes it
            # (a deck opened, its colors changed) leaves no Linear behind to come back later.
            object.__setattr__(self, "interp", NEAREST)

    @property
    def palettized(self) -> bool:
        """Is it shown in a palette: of 1 to 16 bits, or (auto) the one it
        was drawn in? Then every pixel it shows must be a color of that."""
        return self.bits != FULL

    def props(self) -> frozenset:
        return self.PROPS if self.palettized else self.PROPS | {BLENDED}

    def rotated_pixels(self) -> Optional[Tuple[Image, int, int]]:
        """Rotated off the quarters, the pixels it shows where they are not
        `shown_pixels` rotated as they are: (the pixels, how far across and
        down they start from its x and y). None where they are that: upright,
        at a quarter, and shown larger than its own size, in blocks.

        In the palette it was drawn in and shown smaller, each pixel is the
        most central color of those it covers. Any other photo is stretched
        and rotated in its own colors, its palette put on the pixels shown.
        A distorted photo is always drawn this way (`distorted_pixels`)."""
        if self.quad is not None:
            return self.distorted_pixels()
        if self.angle % 90 == 0:
            return None
        own = self.source_size()
        smaller = self.w < own[0] or self.h < own[1]
        place = (self.w, self.h, self.angle % 360, self.flip)
        if self.bits >= AUTO and self.recovered() is not None:
            return _own_rotated(self.source, self.auto, *place[:2], self.gray, *place[2:]) if smaller else None
        if smaller or (self.w, self.h) == own or self.interp == LINEAR:
            return _rotated(self.source, *place[:2], self.interp, self.bits, self.gray, self.dither, *place[2:])
        return None

    def distorted_pixels(self) -> Tuple[Image, int, int]:
        """Distorted, the pixels it shows: (the pixels, how far across and
        down they start from its x and y). In the palette it was drawn in,
        each pixel is the pixel under its center, so no color is blended.
        Any other photo is distorted in its own colors, averaged where it
        is shown smaller, and its palette is put on the pixels shown.
        Mirrored or rotated by quarters, its pixels are moved after that,
        so it is not dithered again."""
        home = self.moved(-self.x, -self.y)
        own = self.recovered() if self.bits >= AUTO else None
        if own is not None:
            img, x, y = home.distorted_image(own, NEAREST)
            return (fewcolors.grays(img) if self.gray else img), x, y

        def palette(img: Image) -> Image:
            img = reduced(img, self.bits, self.gray, self.dither) if self.bits < AUTO else in_auto(img, None, self.gray)
            return cleared(img)
        return home.distorted_image(self.source.frames[0], LINEAR if self.interp == LINEAR else AVERAGE, palette)

    def raster(self, frame: int = 0) -> Raster:
        rotated = self.rotated_pixels()
        if rotated is not None:
            img, dx, dy = rotated
            return Raster().add_image(img, self.x + dx, self.y + dy)
        return self.placed(self.shown_pixels(), NEAREST if self.angle % 90 else None)

    def colors(self):
        """None for the color chooser's memory: nobody chose them."""
        return []

    def stored(self):
        return (self.source,) if self.auto is None else (self.source, self.auto)

    def with_colors(self, bits: int, gray: bool, dither: bool) -> "Photo":
        return replace(self, bits=bits, gray=gray, dither=dither)

    def with_cut(self, cut, x, y, w, h, pin) -> "Photo":
        """Its own pixels cut, and its picture in the palette it was drawn
        in cut alike. A photo has no pin: `cropped_to_slide` crops only a
        photo that whole numbers place exactly."""
        left, top, right, bottom = cut
        box = (left, top, right - left, bottom - top)
        img = self.source.frames[0]
        auto = self.auto
        if auto is not None:
            own = auto.frames[0]
            auto = Asset.of_image(own.cut(*box), auto.name) if own.size == img.size else None
        return replace(self, x=x, y=y, w=w, h=h, source=Asset.of_image(img.cut(*box), self.source.name), auto=auto)

    def as_bitmap(self) -> Bitmap:
        """A bitmap that looks just as it does, in its place, stretched and
        rotated as it is: its pixels the ones it shows before being placed.
        A photo rotated so that it has no such pixels (`rotated_pixels`)
        becomes the pixels it shows, upright, in the box they fill."""
        rotated = self.rotated_pixels()
        if rotated is not None:
            img, dx, dy = rotated
            return Bitmap(self.x + dx, self.y + dy, img.w, img.h, img.w, img.h, img.data, self.id, 0, False,
                          self.interp)
        img = self.shown_pixels()
        return Bitmap(self.x, self.y, self.w, self.h, img.w, img.h, img.data, self.id, self.angle, self.flip,
                      self.interp)
