"""Pictures for the clipboard: objects drawn into one picture, a rectangle
of the slide as it is shown, and pictures pasted from other programs.

Whatever Pixel Deck copies also goes onto the system clipboard as a PNG, so
other programs can paste it. Ctrl+V pastes a picture from the system
clipboard when another program put it there more recently, then text that
is there (as a new text object); otherwise it pastes what Pixel Deck copied.
"""

from __future__ import annotations

from typing import Optional, Sequence, Tuple

from ..doc import pdeck
from ..doc.assets import Asset
from ..doc.objects import Text, from_asset, raster_of
from ..pixels import font, gif, png
from ..pixels.errors import ImageError
from ..pixels.geom import clip, union
from ..pixels.surface import H, W, Image, Raster, Surface

SLIDE = (0, 0, W, H)


def flatten(objs: Sequence, whole: bool = False) -> Optional[Tuple[Image, int, int]]:
    """The objects drawn together, see-through around them and wherever they
    are see-through themselves: (picture, x, y) on the slide. What is off
    the slide is left out, unless `whole`."""
    if not objs:
        return None
    box = union(o.box() for o in objs)
    on_slide = box if whole else clip(box, SLIDE)
    if on_slide is None or not (on_slide[2] and on_slide[3]):
        return None
    drawing = Raster()
    for o in objs:
        drawing.extend(raster_of(o, o.frame_at(0)))
    return drawing.to_image(on_slide), on_slide[0], on_slide[1]


def picture(objs: Sequence, background=None) -> Optional[Image]:
    """Export image: the objects drawn together, whole (also what is off the
    slide), in the box around them; a GIF on its first frame. See-through
    around them, or with a slide `background` laid on that background and
    opaque everywhere (black where the background does not reach, off the
    slide), for a file that has no see-through."""
    if not objs:
        return None
    box = union(o.box() for o in objs)
    if not (box[2] and box[3]):
        return None
    drawing = Raster()
    if background is not None:
        drawing.extend(background.raster())
    for o in objs:
        drawing.extend(raster_of(o, 0))
    img = drawing.to_image(box)
    if background is None:
        return img
    data = bytearray(img.data)
    for i in range(0, len(data), 4):
        a = data[i + 3]
        if a != 255:
            data[i:i + 4] = bytes((data[i] * a // 255, data[i + 1] * a // 255, data[i + 2] * a // 255, 255))
    return Image(img.w, img.h, bytes(data))


def slide_pixels(shown: Surface, box) -> Optional[Tuple[Image, int, int]]:
    """A rectangle of the slide exactly as shown: (picture, x, y)."""
    on_slide = clip(box, SLIDE)
    if on_slide is None:
        return None
    x0, y0, x1, y1 = on_slide[0], on_slide[1], on_slide[0] + on_slide[2], on_slide[1] + on_slide[3]
    data = bytearray()
    for j in range(y0, y1):
        for i in range(x0, x1):
            data += bytes(shown.get(i, j)) + b"\xff"
    return Image(x1 - x0, y1 - y0, bytes(data)), x0, y0


def offered(img: Image, objs=()) -> bytes:
    """The PNG put on the system clipboard: the picture, and, for objects
    copied (not Copy as bitmap, a screenshot or pixels), the objects
    themselves in a chunk of their own (doc/pdeck.py, `CLIP_CHUNK`), which
    another Pixel Deck pastes as objects and every other program passes over."""
    extra = [(pdeck.CLIP_CHUNK, pdeck.objects_dumps(objs))] if objs else []
    return png.write_rgba(img, extra=extra)


def objects_in(data: bytes) -> Optional[Tuple]:
    """The objects a Pixel Deck put inside this PNG, if it holds any it can
    read; None otherwise (a picture of another program, a damaged chunk, a
    format this program does not read), and the picture is pasted instead."""
    body = png.chunk(data, pdeck.CLIP_CHUNK)
    if body is None:
        return None
    try:
        objs = pdeck.objects_loads(body)
    except pdeck.DeckError:
        return None
    return objs or None


def a_picture(data: bytes) -> bool:
    """Does it start as a PNG or a GIF does? (Read in full only when it is
    brought in, beside the program: editor/files.py, `bring_in`.)"""
    for reader in (png.size, gif.size):
        try:
            reader(data)
            return True
        except (ImageError, ValueError, IndexError):
            pass
    return False


def still_or_asset(data: bytes, name: str = "pasted.png"):
    """A picture's pixels, if it is still; its Asset, if it is an animated
    GIF (which comes in as it is). ImageError if it cannot be read."""
    asset = Asset(data, name)
    asset.decode()
    return asset.frames[0] if len(asset.frames) == 1 else asset


def pasted(data: bytes, new_id: int, at=None):
    """A picture from another program: where the pointer is (`at`), or in
    the middle of the slide. None if it is not a picture this program reads."""
    try:
        asset = Asset(data, "pasted.png")
        asset.decode()
    except (ImageError, ValueError):
        return None
    return from_asset(asset, new_id, at)


def clean_text(text: Optional[str]) -> str:
    """Text from another program as it can be typed: line breaks kept, a tab
    a space, other control characters dropped, and no empty lines at the
    end. "" if there is nothing to type."""
    if not text:
        return ""
    text = font.mended(text).replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    text = "".join(ch for ch in text if ch == "\n" or ord(ch) >= 32 and ord(ch) != 127)
    return text.rstrip("\n") if text.strip() else ""


def pasted_text(text: str, font: str, sx, sy, style, new_id: int, at=None, smooth: bool = False,
                line_gap: int = 0) -> Text:
    """Text from another program as a new text object: its top-left where the
    pointer is (`at`), or its lit pixels in the middle of the slide."""
    obj = Text(0, 0, text, font, sx, sy, style, new_id, smooth=smooth, line_gap=line_gap)
    if at is None:
        x, y, w, h = obj.box()
        at = ((W - w) // 2 - x, (H - h) // 2 - y)
    return obj.moved(*at)
