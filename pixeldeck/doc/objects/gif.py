"""GIFs: animated pictures, played frame by frame. (Still pictures, pencil
sketches included, are `Bitmap`s.)

A GIF that has never been edited is kept as the original file (`asset`),
decoded when shown. The first edit takes its frames and times out of the
file and into the object (`edited`, a `Frames`), as a bitmap keeps its
pixels: each frame is its own block of pixels, so a change to one frame
replaces one block and every undo step shares the rest. The original file
is then no longer kept.

They keep their source pixels, and resizing samples them nearest-neighbor,
so a stretched GIF simply gets blockier and never blurs, unless its
interpolation is linear (rotatable.py).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cached_property
from typing import List, Optional, Sequence, Tuple

from ...pixels import gif as gif_file
from ...pixels import png
from ...pixels.geom import clamp
from ...pixels.recolor import replaced
from ...pixels.resample import LINEAR, NEAREST
from ...pixels.surface import Image, Raster
from ..assets import Asset
from .base import BLENDED, DISTORT, FRAMES, GIF, INTERP, ORIGINAL_SIZE, Obj, raster_of, register
from .mirroring import Mirroring, shifted
from .rotatable import Pin, PlacedImage, Quad, canvas_cut

MIN_SPEED, MAX_SPEED = -4, 4      # each step halves or doubles the speed


def play_order(n: int, mode: str) -> List[int]:
    """The frames in the order they play, once round: Ping-pong goes there and back."""
    return list(range(n)) + (list(range(n - 2, 0, -1)) if mode == "pingpong" else [])


def frame_playing(times: Sequence[int], mode: str, speed: int, elapsed_ms: int) -> int:
    """The frame of a GIF that has played this long, at `speed` (each step
    halves or doubles it), whose frames show for `times` ms each. The web
    page plays by the same rule (present/web.py)."""
    e = elapsed_ms << speed if speed >= 0 else elapsed_ms >> -speed
    seq = play_order(len(times), mode)
    total = sum(times[i] for i in seq)
    if mode == "once":
        if e >= total:
            return seq[-1]
    else:
        e %= total
    for i in seq:
        if e < times[i]:
            return i
        e -= times[i]
    return seq[-1]
DEFAULT_MS = 100                  # a frame whose file gives it no time is shown this long
LOOK_MS = 20                      # a slide with a GIF playing is looked at this often, for its next frame
MIN_MS, MAX_MS = 20, 60000        # a frame's time, as it can be set
# The frame `raster_of` is asked for to get the pixels that any frame
# draws (`Gif.any_frame`).
ANY_FRAME = "any"
_SOLID = bytes([0] + [255] * 255)     # each alpha byte made opaque, unless it is 0


@dataclass(frozen=True)
class Frames:
    """An edited GIF's frames: each `w` x `h` RGBA pixels of its own (`cels`),
    shown for its time in milliseconds (`times`). In the file they are one
    PNG holding the frames one under another, and the times."""
    w: int
    h: int
    cels: Tuple[bytes, ...]
    times: Tuple[int, ...]

    def __post_init__(self):
        if not self.cels or len(self.cels) != len(self.times) \
                or any(len(c) != 4 * self.w * self.h for c in self.cels):
            raise ValueError("a GIF's frames do not match")

    @cached_property
    def images(self) -> List[Image]:
        return [Image(self.w, self.h, c) for c in self.cels]

    def on_canvas(self, at: Tuple[int, int], box: Tuple[int, int, int, int],
                  own: Optional[Tuple[int, bytes]] = None) -> "Frames":
        """Every frame on a canvas that covers `box`, with the frames'
        top-left corner at `at`. Each pixel stays where it is. The canvas
        is clear where it grows, and the frames are cut off where it
        shrinks (`canvas_cut`). `own` is (k, pixels) for a frame k whose
        pixels are already on the new canvas."""
        cels = tuple(own[1] if own is not None and k == own[0] else canvas_cut(c, (self.w, self.h), at, box)
                     for k, c in enumerate(self.cels))
        return Frames(box[2], box[3], cels, self.times)

    @cached_property
    def asset(self) -> Asset:
        """The frames as one PNG, one under another, for the file."""
        return Asset(png.write_rgba(Image(self.w, self.h * len(self.cels), b"".join(self.cels))),
                     "frames.png")

    @classmethod
    def from_png(cls, img: Image, times: Sequence[int]) -> "Frames":
        """Frames of the PNG `img`, which holds them one under another."""
        n = len(times)
        if n == 0 or img.h % n:
            raise ValueError("a GIF's frames do not match its times")
        size = 4 * img.w * (img.h // n)
        return cls(img.w, img.h // n, tuple(img.data[k * size:(k + 1) * size] for k in range(n)),
                   tuple(int(t) for t in times))


@register
@dataclass(frozen=True)
class Gif(PlacedImage, Obj):
    """A GIF: frames, their timings and how it plays."""
    x: int
    y: int
    w: int
    h: int
    asset: Optional[Asset] = None     # the file it came from, until it is edited
    mode: str = "loop"            # loop, once, pingpong
    speed: int = 0                # steps faster (+) or slower (-)
    hold: int = 0                 # 0: it plays; n: it holds frame n (from 1), still. In the file
                                  # an older deck's true is 1 and false 0 (doc/pdeck.py)
    start: int = 0                # 0: it plays as soon as its slide appears; n: in present mode, it
                                  # waits on its first frame until the slide's nth click (doc/starts.py)
    id: int = 0
    angle: int = 0
    flip: bool = False
    edited: Optional[Frames] = None   # its frames, once it has been edited
    interp: str = "nearest"           # resized nearest or linear
    backdrop: str = "checker"         # what the frame list shows its frames on (rotatable.BACKDROPS)
    pin: Optional[Pin] = None         # where its pixels are, once its canvas has grown (rotatable.Pin)
    mirror: Optional[Mirroring] = None   # Tools > Mirror, as it keeps it (objects/mirroring.py)
    quad: Optional[Quad] = None       # where its four corners are, once it is distorted (rotatable.Quad)

    DISTORTS = True          # Object > Transform > Distort: its corners are grabbed, and its sides between them
    GRABS_SIDES = True
    TYPE = "gif"
    KIND = "GIF"
    PROPS = frozenset({ORIGINAL_SIZE, GIF, FRAMES, INTERP, BLENDED, DISTORT})
    HELP = "kind.gif"
    SHRINKS = True

    def __post_init__(self):
        super().__post_init__()
        if (self.asset is None) == (self.edited is None):
            raise ValueError("a GIF is either its file or its edited frames")

    # -- its frames ----------------------------------------------------------------------
    def images(self) -> List[Image]:
        return self.edited.images if self.edited is not None else self.asset.frames

    def times(self) -> List[int]:
        """Each frame's time in ms, as it plays."""
        if self.edited is not None:
            return list(self.edited.times)
        return [d if d > 0 else DEFAULT_MS for d in self.asset.delays]

    def pixel_blocks(self) -> tuple:
        return self.frames().cels

    def frames(self) -> Frames:
        """Its frames as an edited GIF holds them (taken out of the file if
        it was never edited)."""
        if self.edited is not None:
            return self.edited
        imgs = self.asset.frames
        return Frames(imgs[0].w, imgs[0].h, tuple(i.data for i in imgs), tuple(self.times()))

    def with_cut(self, cut, x, y, w, h, pin) -> "Gif":
        """Every frame cut alike: the GIF keeps its frames, as an edited GIF does."""
        left, top, right, bottom = cut
        edited = self.frames().on_canvas((0, 0), (left, top, right - left, bottom - top))
        return replace(self, x=x, y=y, w=w, h=h, pin=pin, asset=None, edited=edited,
                       mirror=shifted(self.mirror, -left, -top))

    def with_blocks(self, blocks, size, place, **kw) -> "Gif":
        x, y, w, h, pin = place
        return replace(self, x=x, y=y, w=w, h=h, pin=pin, asset=None,
                       edited=Frames(*size, tuple(blocks), tuple(self.times())), **kw)

    def with_frames(self, cels: Sequence[bytes], times: Sequence[int]) -> "Gif":
        """The same GIF, placed and playing as it is, with these frames (all
        of its own size). Itself if they are the frames it has."""
        f = self.frames()
        new = Frames(f.w, f.h, tuple(cels), tuple(times))
        if self.edited is None and new == f:
            return self
        return replace(self, asset=None, edited=new) if new != self.edited else self

    def with_cel(self, n: int, rgba: bytes) -> "Gif":
        """Frame `n` with these pixels; itself if they are the same."""
        f = self.frames()
        if f.cels[n] == rgba:
            return self
        return self.with_frames(f.cels[:n] + (bytes(rgba),) + f.cels[n + 1:], f.times)

    def recolored(self, old, new) -> Tuple["Gif", int]:
        """(itself with every pixel of the color `old` made `new` in every
        frame, how many there were in all)."""
        f = self.frames()
        got = [replaced(c, old, new) for c in f.cels]
        n = sum(k for _c, k in got)
        return (self.with_frames([c for c, _k in got], f.times) if n else self), n

    def stored(self):
        return (self.edited.asset,) if self.edited is not None else (self.asset,)

    def frame_count(self) -> int:
        return len(self.images())

    def source_size(self):
        return self.images()[0].size

    def raster(self, frame=0) -> Raster:
        """The drawing of frame `frame`, or with ANY_FRAME the pixels that
        any of its frames draws (`any_frame`)."""
        if frame == ANY_FRAME:
            return self.any_frame()
        frames = self.images()
        return self.placed(frames[frame % len(frames)])

    def any_frame(self) -> Raster:
        """The pixels that any of its frames draws, for `hit` alone. Nearest
        draws each pixel from the frame's pixel under its center, and the
        pixel is drawn where that pixel is not fully transparent. So the
        GIF's mask, which is opaque wherever any frame is not fully
        transparent, is placed once. Linear softens the outer edge, so
        there the drawing of each frame is combined."""
        if self.interp == LINEAR:
            return Raster.coverage(raster_of(self, f) for f in range(self.frame_count()))
        return self.placed(self.mask(), NEAREST)

    def mask(self) -> Image:
        """A picture of its own size that is opaque black wherever any of
        its frames is not fully transparent, and clear everywhere else."""
        frames = self.images()
        w, h = frames[0].size
        alpha = 0
        for f in frames:
            alpha |= int.from_bytes(f.data[3::4], "big")
        data = bytearray(4 * w * h)
        data[3::4] = alpha.to_bytes(w * h, "big").translate(_SOLID)
        return Image(w, h, bytes(data))

    def hit(self, x, y, raster):
        """While it plays, by a pixel of any of its frames, so a click
        needs no luck in timing; held, by the frame it shows."""
        if not self.animates():
            return raster.covers(x, y)
        return raster_of(self, ANY_FRAME).covers(x, y)

    def held(self) -> Optional[int]:
        """The frame it holds (counted from 0), if Hold is on: it stands
        still on it wherever it is shown, the slide, present mode, the web
        page and the slides as pictures. None while it plays."""
        n = self.frame_count()
        return min(self.hold, n) - 1 if self.hold > 0 and n > 1 else None

    def with_start(self, start: int) -> "Gif":
        return self if start == self.start else replace(self, start=start)

    def with_hold(self, hold: int) -> "Gif":
        """Holding frame `hold` (from 1; 0: playing), one it has."""
        return replace(self, hold=clamp(hold, 0, self.frame_count()))

    def animates(self) -> bool:
        return self.frame_count() > 1 and self.held() is None

    def frame_at(self, elapsed_ms: int, starts=None) -> int:
        """The frame it shows `elapsed_ms` after its slide appeared. `starts`
        is given by present mode and the web page: for each click number
        that has started, the slide's time when it started. A GIF that starts
        on a click shows its first frame until its number is in `starts`, then
        plays from its first frame. Without `starts` (the editor, the exports)
        every GIF plays from the moment its slide appears."""
        if self.frame_count() == 1:
            return 0
        held = self.held()
        if held is not None:
            return held
        if starts is not None and self.start > 0:
            if self.start not in starts:
                return 0
            elapsed_ms -= starts[self.start]
        return self.frame_playing(elapsed_ms)

    def frame_playing(self, elapsed_ms: int) -> int:
        """The frame showing this long after it started to play, held or not."""
        return frame_playing(self.times(), self.mode, self.speed, elapsed_ms)

    # -- as a file of its own -------------------------------------------------------
    def played(self) -> Tuple[List[Image], List[int], bool]:
        """What the slide plays, frame by frame: (frames, the time each is
        shown in ms, whether it starts again). Faster and Slower change the
        times, Ping-pong goes there and back, Play once does not start
        again, and a held frame is that frame alone."""
        frames = self.images()
        if self.held() is not None or len(frames) == 1:
            return [frames[self.held() or 0]], [0], False
        times = [t / (1 << self.speed) if self.speed >= 0 else t * (1 << -self.speed)
                 for t in self.times()]
        seq = play_order(len(frames), self.mode)
        return [frames[i] for i in seq], [round(times[i]) for i in seq], self.mode != "once"

    def as_file(self, scale: int = 1) -> bytes:
        """A GIF file of it, as the slide plays it (`played`): its own pixels,
        upright, each made a `scale` x `scale` block. One that was never
        edited and plays as it came, at 1x, is the very file it was imported
        from. Raises pixels.gif.TooManyColors for a frame of more than a
        GIF holds."""
        if self.edited is None and scale == 1 and (self.mode, self.speed) == ("loop", 0) and self.held() is None:
            return self.asset.data
        frames, times, loop = self.played()
        if scale > 1:
            frames = [f.resize(f.w * scale, f.h * scale) for f in frames]
        return gif_file.write(frames, times, loop)

    def describe(self, frame: int = 0) -> str:
        return "GIF {}x{} FRAME {}/{}".format(*self.size_shown(), frame + 1, self.frame_count())

    def colors(self):
        return []
