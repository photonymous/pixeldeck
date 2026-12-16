"""One frame of a GIF, as it is shown while the GIF's frames are edited.

Editing a GIF's frames is editing a bitmap in place (edit/session.py): the
frame being drawn in is the session's working object, a `GifFrame`. It is a
bitmap of that frame's pixels, pixel for pixel and upright about the GIF's
middle, so the Pencil and the Fill tool draw in it through the methods a
bitmap has for them. It carries the whole GIF (`gif`) and which frame it is
(`frame`), and gives the GIF back with the frame's new pixels (`kept`).

A GIF grows as a bitmap does: a stroke, or pixels put down, past its edge
grow the frame being drawn in by the bitmap's own rule (`Bitmap.with_pixels`),
and every other frame gets the same new canvas, clear where it grew, when
the frame is kept (`whole_gif`): once a stroke, not at every move of the
mouse while it is drawn. Dragging one of its walls gives every frame the
new canvas the same way (`on_canvas`).

It is never kept in a deck. A GIF left with one frame is kept as a bitmap,
and a bitmap is edited as a GIF of one frame (Edit frames).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional, Tuple, Union

from ...pixels.geom import clamp
from ...pixels.surface import Raster
from .base import FRAMES, GIF, ORIGINAL_SIZE, PIXELS
from .gif import DEFAULT_MS, Frames, Gif
from .bitmap import Bitmap
from .mirroring import shifted
from .rotatable import canvas_cut, regrown, regrown_quad, upright_at


@dataclass(frozen=True)
class GifFrame(Bitmap):
    gif: Optional[Gif] = None             # the GIF as kept, but for this frame's new pixels
    frame: int = 0                        # which of its frames this is
    playing: bool = False                 # the GIF plays in place instead (nothing is drawn then)
    home: Optional[Tuple[int, int]] = None   # where the GIF's frames lie (top-left): where this frame
                                          # was until a stroke grew it (`whole_gif`)

    KIND = "GIF"
    DISTORTS = False         # a frame is drawn in upright; the GIF it belongs to keeps the distortion
    GRABS_SIDES = False
    PROPS = frozenset({ORIGINAL_SIZE, PIXELS, GIF, FRAMES})
    HELP = "gif.editing"

    @classmethod
    def of(cls, kept: Union[Gif, Bitmap], frame: int, playing: bool = False) -> "GifFrame":
        """Frame `frame` of the GIF `kept` (or of a bitmap, as a GIF of one
        frame), upright and pixel for pixel about the point it rotates about,
        as a bitmap is drawn in (`rotatable.upright_at`)."""
        gif = kept if isinstance(kept, Gif) else as_gif(kept)
        frame = clamp(frame, 0, gif.frame_count() - 1)
        img = gif.images()[frame]
        x, y = upright_at(gif)
        return cls(x, y, img.w, img.h, img.w, img.h, img.data, gif.id, backdrop=gif.backdrop, mirror=gif.mirror,
                   gif=gif, frame=frame, playing=playing, home=(x, y))

    def kept(self) -> Union[Gif, Bitmap]:
        """The GIF with this frame's pixels, placed and playing as it was. A
        GIF of one frame is kept as a bitmap."""
        g = self.whole_gif()
        if g.frame_count() > 1:
            return g
        return Bitmap(g.x, g.y, g.w, g.h, self.src_w, self.src_h, self.rgba, g.id, g.angle, g.flip,
                      interp=g.interp, backdrop=g.backdrop, pin=g.pin, mirror=g.mirror, quad=g.quad)

    def gif_box(self) -> Tuple[int, int, int, int]:
        """Where the GIF's frames lie, upright and pixel for pixel (slide
        pixels): this frame's box, unless a stroke has grown it."""
        img = self.gif.images()[0]
        x, y = self.home if self.home is not None else (self.x, self.y)
        return x, y, img.w, img.h

    def whole_gif(self) -> Gif:
        """The GIF with this frame's pixels: on this frame's canvas, every
        other frame too, if a stroke has grown it (clear where it grew,
        each pixel where it was on the slide), and Mirror as this frame has
        it (it is the GIF's, for every frame)."""
        box = (self.x, self.y, self.src_w, self.src_h)
        if box == self.gif_box():
            gif = self.gif.with_cel(self.frame, self.rgba)
        else:
            gif = self._recanvased(box, self.rgba)
        return gif if gif.mirror == self.mirror else replace(gif, mirror=self.mirror)

    def _recanvased(self, box, own: bytes) -> Gif:
        """The GIF with every frame on a canvas covering `box`, this one's
        pixels being `own` (already on it), the others cut or cleared to
        it, each pixel staying where it is on the slide. Nothing is
        stretched, and a GIF shown stretched or rotated keeps its old pixels
        where they were (`rotatable.regrown`), as a bitmap does."""
        x, y, w, h = box
        edited = self.gif.frames().on_canvas(self.gif_box()[:2], box, (self.frame, own))
        nx, ny, nw, nh, pin = regrown(self.gif, (x, y), (w, h))
        return replace(self.gif, x=nx, y=ny, w=nw, h=nh, pin=pin, asset=None, edited=edited,
                       quad=regrown_quad(self.gif, (x, y), (w, h)))

    # -- how it plays and reads ----------------------------------------------------------------
    @property
    def mode(self):
        return self.gif.mode

    @property
    def speed(self):
        return self.gif.speed

    @property
    def hold(self):
        return self.gif.hold

    @property
    def start(self):
        return self.gif.start

    def with_start(self, start: int) -> "GifFrame":
        gif = self.gif.with_start(start)
        return self if gif is self.gif else replace(self, gif=gif)

    def frame_count(self) -> int:
        return self.gif.frame_count()

    def animates(self) -> bool:
        return self.playing

    def frame_at(self, elapsed_ms: int, starts=None) -> int:
        """While it plays, the frame the slide would show (held or not);
        otherwise the frame being drawn in."""
        return self.gif.frame_playing(elapsed_ms) if self.playing and self.frame_count() > 1 else self.frame

    def moved(self, dx: int, dy: int) -> "GifFrame":
        """The frame moved, and the GIF and the place of its frames
        (`home`) moved with it. `raster_of` draws an object moved to the
        slide's top-left corner and then moves the drawing back. While the
        GIF plays, every other frame is drawn at `home`, so `home` must
        move too, or those frames land twice as far from the corner."""
        new = replace(self, x=self.x + dx, y=self.y + dy, gif=self.gif.moved(dx, dy) if self.gif else None)
        if self.home is not None:
            new = replace(new, home=(self.home[0] + dx, self.home[1] + dy))
        return new

    def raster(self, frame: int = 0) -> Raster:
        if not self.playing or frame == self.frame:
            return super().raster()
        return Raster().add_image(self.gif.images()[frame], *self.gif_box()[:2])

    def source_pixel(self, x: int, y: int, frame: int = 0):
        """While the GIF plays, the other frames are drawn where the GIF's
        frames lie (`raster`), and their pixels are found there."""
        if not self.playing or frame == self.frame:
            return super().source_pixel(x, y)
        gx, gy, w, h = self.gif_box()
        if not (gx <= x < gx + w and gy <= y < gy + h):
            return None
        o = 4 * ((y - gy) * w + x - gx)
        return tuple(self.gif.images()[frame].data[o:o + 4])

    def describe(self, frame: Optional[int] = None) -> str:
        k = self.frame if frame is None else frame
        return f"GIF {self.w}x{self.h} FRAME {k + 1}/{self.frame_count()} {self.gif.times()[k]}ms"

    # -- the pencil ----------------------------------------------------------------------------------
    # `with_pixels` is the bitmap's own: past the edge the frame grows, and
    # the other frames with it when it is kept (`whole_gif`).

    def recolored(self, old, new):
        """Every frame of the GIF recolored (Replace color), this one with
        its strokes; this frame of it in its place."""
        g, n = self.whole_gif().recolored(old, new)
        return (GifFrame.of(g, self.frame, self.playing) if n else self), n

    def outlined(self, color):
        """Every frame of the GIF outlined (Draw outline), this one with its
        strokes; this frame of it in its place."""
        gif = self.whole_gif()
        new = gif.outlined(color)
        return self if new is gif else GifFrame.of(new, self.frame, self.playing)

    def upright(self) -> "GifFrame":
        return self

    def on_canvas(self, box) -> "GifFrame":
        """Every frame of the GIF on a canvas that covers `box` of the slide
        (a wall was dragged): each frame's pixels stay where they are, clear
        where the canvas grows and cut off where it shrinks. Nothing is
        stretched, and a GIF that is shown stretched or rotated keeps its old
        pixels where they were."""
        x, y, w, h = box[0], box[1], max(1, box[2]), max(1, box[3])
        size, at = (self.src_w, self.src_h), (self.x, self.y)
        if (x, y, w, h) == at + size:
            return self
        own = canvas_cut(self.rgba, size, at, (x, y, w, h))
        gif = self._recanvased((x, y, w, h), own)
        return replace(self, x=x, y=y, w=w, h=h, src_w=w, src_h=h, rgba=own, gif=gif, home=(x, y),
                       mirror=shifted(self.mirror, self.x - x, self.y - y))


def as_gif(pic: Bitmap) -> Gif:
    """A bitmap as a GIF of one frame, placed as it is."""
    return Gif(pic.x, pic.y, pic.w, pic.h, edited=Frames(pic.src_w, pic.src_h, (pic.rgba,), (DEFAULT_MS,)),
               id=pic.id, angle=pic.angle, flip=pic.flip, interp=pic.interp, backdrop=pic.backdrop, pin=pic.pin,
               mirror=pic.mirror, quad=pic.quad)
