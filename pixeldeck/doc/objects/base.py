"""What every object kind declares, and the registry of kinds.

An object is a frozen value. Editing builds a new object; nothing is ever
changed in place, so a rasterized object can be cached against its value.

Each kind declares, in one place:

* `KIND`: the name shown in the status readout and right-click heading;
* `PROPS`: which style properties and object actions apply to it, which is
  what grays entries in the Object menu and leaves them out of right-click
  menus;
* `HELP`: its help topic.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Optional, Tuple, Type

from ...pixels.geom import Box
from ...pixels.cache import MB, Cache
from ...pixels.half import half_image
from ...pixels.surface import Raster


# Property names used by PROPS and by the actions that need them.
INK, FILL, DITHER, WIDTH, ARROWS, DASHES = "ink", "fill", "dither", "width", "arrows", "dashes"
TEXT_INK = "text_ink"        # its ink is a text's color (Object > Text > Color)
TEXT, ORIGINAL_SIZE, GIF = "text", "original_size", "gif"
PIXELS = "pixels"            # the pencil can draw in it
FRAMES = "frames"            # its frames can be edited on the slide (a GIF; a bitmap is animated)
INTERP = "interp"            # it has an Interpolation: how its pixels are resized and rotated (a bitmap, a GIF, a photo)
BLENDED = "blended"          # its Interpolation can be Linear: blending gives it no color it may not have
                             # (a bitmap, a GIF, a photo in every color; not a photo in a palette)
PHOTO = "photo"              # a photo: its colors can be chosen again, and it can become a bitmap
POINTS = "points"            # its points and sides are edited, gone into (a polygon)
QR = "qr"                    # a QR code: its text is edited in a box, and it has an error correction level
DISTORT = "distort"          # its four corners can be dragged apart: a picture (Object > Transform > Distort)

KINDS: Dict[str, Type["Obj"]] = {}

# Every object's drawing, kept against its value (and GIF frame): an object
# that has not changed is never drawn again, only copied. The key weighs
# the pixels its object holds (a bitmap's own), which the cache keeps alive:
# a GIF's frames are weighed once across all of its entries (`_key_weight`).
# A picture is drawn once where it would be at the slide's top-left corner
# (`Obj.at_home`) and moved from there, so that a picture dragged about is
# not resampled and rotated again at every step.
RASTER_LIMIT = 64 * MB
HALF_LIMIT = 16 * MB


def _key_weight(key) -> int:
    """The weight of the pixels that an entry's object holds, as this
    entry's share. A GIF has an entry for each frame, and every entry
    holds the same frames. Each entry therefore weighs one frame, so the
    entries of a GIF weigh its frames once in all. A GIF that weighed all
    of its frames in each entry would leave room for only a few entries,
    and every frame would be drawn again on every loop."""
    blocks = key[0].pixel_blocks()
    return sum(len(b) for b in blocks) // len(blocks) if blocks else 0


_rasters = Cache(RASTER_LIMIT, lambda key, r: _key_weight(key) + r.weight())


def raster_of(obj: "Obj", frame=0) -> Raster:
    key = (obj, frame)
    r = _rasters.get(key)
    if r is None:
        home = obj.at_home()
        if home is None or home[1:] == (0, 0):
            r = obj.raster(frame)
        else:
            r = raster_of(home[0], frame).moved(*home[1:])
        r = _rasters.put(key, r)
    return r


# Every object's drawing at half size, for the 50% view (pixels/half.py):
# the picture kept against the object moved to where its box starts on pixel
# 0 or 1 each way, so that an object dragged about is shrunk once and not at
# every step; and the picture as a drawing where the object is, kept as
# `_rasters` are.
_half_pictures = Cache(HALF_LIMIT, lambda key, got: _key_weight(key) + (len(got[0].data) if got else 0))
_half_rasters = Cache(HALF_LIMIT, lambda key, r: _key_weight(key) + r.weight())


def half_raster_of(obj: "Obj", frame=0, at: Tuple[int, int] = (0, 0)) -> Raster:
    """The object's drawing at half size, in the half-size pixels of the
    50% view counted from the slide's own top-left (so slide pixel (x, y)
    is in half-size pixel (x >> 1, y >> 1)), moved by `at` (where that
    top-left is in the picture it goes into)."""
    key = (obj, frame, at)
    r = _half_rasters.get(key)
    if r is not None:
        return r
    bx, by = obj.box()[:2]
    ex, ey = bx - (bx & 1), by - (by & 1)        # an even move: the same blocks of four
    near = (obj.moved(-ex, -ey), frame)
    got = _half_pictures.get(near)
    if got is None:
        full = raster_of(near[0], frame)
        x0, y0, x1, y1 = full.bounds()
        got = half_image(full.to_image((x0, y0, x1 - x0, y1 - y0)), x0, y0) if x0 < x1 else ()   # (): it draws nothing
        _half_pictures.put(near, got)
    r = Raster()
    if got:
        r.add_image(got[0], got[1] + ex // 2 + at[0], got[2] + ey // 2 + at[1])
    return _half_rasters.put(key, r)


def register(cls):
    KINDS[cls.TYPE] = cls
    return cls


class Obj:
    TYPE = "object"          # name in the file format
    KIND = "OBJECT"
    INK_NAME = "Line"        # what its ink is called in the Object menu: "Line color..."
    PROPS: frozenset = frozenset()
    HELP = "object"
    ANY_SIZE = False         # True: the mouse resizes it to any size, a corner keeping its shape (a photo)
    GRABS_SIDES = False      # True: the sides between its vertices are grabbed too (a polygon's)
    HAS_WALLS = True         # False: no box resizes it, and its points are grabbed instead (a line's ends)
    EDITS_POINTS = False     # True: its points are grabbed only once it is gone into (a polygon's)
    DISTORTS = False         # True: its four corners are grabbed while Distort is on (a picture's)

    # What a kind without these fields answers when asked. Each kind that has
    # one declares it as a field, with its own default.
    style = None             # its style, if it has one
    angle = 0                # how far it is rotated, in degrees clockwise
    interp = None            # how its pixels are resized ("nearest" or "linear"), if it has pixels
    quad = None              # where a distorted picture's four corners are (objects/rotatable.py)
    mirror = None            # Tools > Mirror, for a bitmap or GIF that has it (objects/mirroring.py)
    start = 0                # a GIF's click number in present mode, 0 if none (doc/starts.py)

    id: int

    # -- drawing -------------------------------------------------------------
    def raster(self, frame: int = 0) -> Raster:
        raise NotImplementedError

    def box(self) -> Box:
        raise NotImplementedError

    def frame_at(self, elapsed_ms: int, starts=None):
        """The frame it shows at this moment of the slide: 0 for a still
        kind (a group answers for each member, as a tuple). `starts`: the
        click numbers that have started in present mode (`Gif.frame_at`)."""
        return 0

    def animates(self) -> bool:
        """Does its picture change by itself as time passes (a playing GIF)?"""
        return False

    # -- describing ------------------------------------------------------------
    def describe(self, frame: int = 0) -> str:
        _x, _y, w, h = self.box()
        return f"{self.KIND} {w}x{h}"

    def named(self, frame: int = 0) -> str:
        """The object in the status readout's words: as it describes itself,
        unless its kind says less there."""
        return self.describe(frame)

    def colors(self) -> List[tuple]:
        """The colors this object contributes to the color chooser's memory."""
        s = self.style
        return s.colors() if s else []

    def pixel_blocks(self) -> tuple:
        """The RGBA pixels it holds as its own, block by block: none for a
        drawn shape, a bitmap's one, every frame of a GIF."""
        return ()

    def props(self) -> frozenset:
        return self.PROPS

    def ink_name(self) -> str:
        """What its ink is called (see INK_NAME)."""
        return self.INK_NAME

    def defaults(self) -> dict:
        """What the next object drawn takes from this one: `style` (the whole
        style), or any of `ink`, `font`, `sx`, `sy`. Nothing, for a bitmap."""
        s = self.style
        return {"style": s} if s is not None else {}

    def origin(self) -> Tuple[int, int]:
        """The position shown while it is moved."""
        return self.box()[:2]

    def stored(self) -> tuple:
        """The files the deck keeps for it (a bitmap's PNG, a GIF's file):
        none for a drawn shape."""
        return ()

    def original(self) -> "Obj":
        """Untransform: as it was made. A picture at its own size, upright
        and unmirrored; a text at 1x, upright; a rectangle, circle or polygon
        upright, its size kept. Itself for a kind that keeps no rotation (a
        line, whose slant is how it was drawn)."""
        return self

    def slide_crop(self):
        """Object > Image > Crop to slide: what of a picture's own pixels it
        keeps and where it is then (objects/rotatable.py). None for a kind
        that is not a picture."""
        return None

    def cropped_to_slide(self) -> Optional["Obj"]:
        """The picture cropped to the slide; None if `slide_crop` is None."""
        return None

    def held(self) -> Optional[int]:
        """The frame it holds, still, counted from 0 (a GIF); None: it plays,
        or has no frames to hold."""
        return None

    def with_hold(self, hold: int) -> "Obj":
        """Holding frame `hold` (from 1; 0: playing), for a kind that holds
        frames; itself otherwise."""
        return self

    def recolored(self, old, new) -> Tuple["Obj", int]:
        """Every pixel of exactly the color `old` made `new`: (the object,
        how many pixels changed). A kind with no pixels of its own changes
        none."""
        return self, 0

    def vertices(self) -> Optional[Tuple[List[Tuple[int, int]], bool]]:
        """(its vertices, closed) for a kind drawn through points the Select
        tool grabs one by one (a line's two ends, a polygon's corners); else
        None."""
        return None

    def with_vertices(self, pts) -> "Obj":
        """Itself with these vertices, as `vertices` gives them."""
        return self

    def walk(self):
        """This object and, for a group, everything inside it."""
        yield self

    def with_start(self, start: int) -> "Obj":
        """A GIF with this click number (doc/starts.py); any other kind is itself."""
        return self

    # The objects that this object holds if it is a container (a group),
    # and None otherwise.
    # A group's field of the same name holds its members.
    members: Optional[tuple] = None

    # -- editing ---------------------------------------------------------------
    def moved(self, dx: int, dy: int) -> "Obj":
        return replace(self, x=self.x + dx, y=self.y + dy)

    def resized(self, box: Box) -> "Obj":
        return self

    def at_home(self) -> Optional[Tuple["Obj", int, int]]:
        """(it moved to its home, the move back from there), for a kind
        whose drawing is drawn at home and moved (`raster_of`); None for one
        drawn where it is."""
        return None

    def anchored_at(self, x: int, y: int) -> "Obj":
        """Moved so that its box's top-left corner is at (x, y): after a
        resize, which keeps the corner where it was asked to be."""
        nx, ny, _w, _h = self.box()
        return self.moved(x - nx, y - ny)

    def resized_in_steps(self, box: Box, sides: str) -> "Obj":
        """Resized by the mouse, to the size the kind keeps to: `sides` are
        the sides being dragged ("se" a corner, "e" a side). Most kinds take
        any size; a bitmap keeps to whole multiples of its own."""
        return self.resized(box)

    def with_id(self, new_id: int) -> "Obj":
        return replace(self, id=new_id)

    def restyled(self, **kw) -> "Obj":
        return replace(self, style=self.style.with_(**kw))

    def restyled_for(self, prop: str, **kw) -> "Obj":
        """Restyled, as an object that has the property `prop` (a group
        restyles only its members that have it)."""
        return self.restyled(**kw)

    # -- rotating (pixel-area coordinates, see pixels/rotate.py) -------------------
    def pivot(self) -> Tuple[float, float]:
        """What the object rotates about on its own: the middle of its box."""
        x, y, w, h = self.box()
        return x + w / 2, y + h / 2

    def rotated(self, angle: int, cx: float, cy: float, flip: bool = False) -> "Obj":
        """Rotated clockwise by whole degrees about (cx, cy); with `flip`,
        mirrored left to right about the vertical line through cx first."""
        raise NotImplementedError

    def rotation(self) -> Optional[Tuple[int, float, float]]:
        """(angle, cx, cy) for an object rotated to an angle that is no
        quarter rotation, about (cx, cy): its walls are its own box's, rotated
        with it, and not the screen's. None for one upright or rotated by
        quarters, whose walls are its box's (and for a kind with no angle)."""
        a = self.angle % 360
        if a % 90 == 0:
            return None
        cx, cy = self.pivot()
        return a, cx, cy

    def straight(self) -> "Obj":
        """Rotated back upright about the point it rotates about: its own box,
        whose walls a rotated object is resized by (`rotation`). Itself if
        it is not rotated."""
        t = self.rotation()
        return self.rotated(-t[0], t[1], t[2]) if t else self

    def rotated_back(self, angle: int, cx: float, cy: float) -> "Obj":
        """Rotated back to `angle` about (cx, cy), the point it rotated about
        before it was made `straight`: after its walls are moved."""
        return self.rotated(angle, cx, cy)

    def angle_shown(self) -> int:
        """The angle the rotation handle's tag counts from: how far it is
        rotated from never having been rotated, in whole clockwise degrees."""
        return self.angle % 360

    def flipped(self, cx: float) -> "Obj":
        """Mirrored left to right about the vertical line through cx."""
        return self.rotated(0, cx, 0, flip=True)

    # -- hit testing -----------------------------------------------------------
    def hit(self, x: int, y: int, raster: Raster) -> bool:
        return raster.covers(x, y)

    def near(self, x: int, y: int, raster: Raster, reach: int) -> bool:
        """Is (x, y) within `reach` pixels of the object? By its box, unless
        the kind is too thin for that (a line goes by its own pixels)."""
        bx, by, bw, bh = self.box()
        return bx - reach <= x < bx + bw + reach and by - reach <= y < by + bh + reach
