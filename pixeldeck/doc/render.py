"""The one function that draws a slide. The editor, present mode and export
all call it.

Every object's drawing is kept against its value (objects/base.py), and
every background's here, so what has not changed is only copied.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from ..pixels.cache import MB, Cache
from ..pixels.geom import clip
from ..pixels.half import half_surface
from ..pixels.surface import AROUND, H, W, Raster, Surface
from .background import Background
from .deck import Slide
from .objects import half_raster_of, raster_of

# Backgrounds drawn, kept as objects' drawings are (objects/base.py).
BACKGROUND_LIMIT = 16 * MB
_backgrounds = Cache(BACKGROUND_LIMIT, lambda bg, r: r.weight())
_half_backgrounds = Cache(BACKGROUND_LIMIT, lambda bg, s: 3 * s.w * s.h)

# In the picture of a slide with what is around it (`render_around`), the
# slide is at half size in the middle: its top-left is this canvas pixel.
HALF_AT = (-AROUND[0] // 2, -AROUND[1] // 2)
# An object that would be missed in that picture is named by
# `render_around`, and the editor puts a mark round it. A pixel shows if the
# object changes it by FAINT_BY or more (the differences in red, green and
# blue, added up). An object any of which is on the slide is missed if none
# of its pixels shows: a see-through bitmap, a 5% tint, gray on the same
# gray. (One pixel that shows is enough there: the stars of a night sky are
# single pixels, and a mark round each would be clutter.) An object wholly
# off the slide is on its own out there, and is missed if fewer than
# FAINT_PIXELS of its pixels show: a single pixel too.
FAINT_PIXELS = 9
FAINT_BY = 48


def background_raster(bg: Background) -> Raster:
    r = _backgrounds.get(bg)
    if r is None:
        r = _backgrounds.put(bg, bg.raster())
    return r


def render_slide(slide: Slide, elapsed_ms: int = 0, into: Optional[Surface] = None,
                 under: Optional[Tuple[int, Raster]] = None, starts: Optional[dict] = None) -> Surface:
    """Rasterize the slide, bottom object first. `elapsed_ms` is the time the
    slide has been showing, which decides each GIF's frame. `under`, (an
    object's id, a drawing), puts that drawing just beneath that object:
    the editor's onion skin and the repeats of Tools > Tiled, which are
    never part of the slide. `starts`, given by present mode, holds the
    slide's time at which each click number started; a GIF that starts on a
    click and has not started shows its first frame (`Gif.frame_at`)."""
    s = into if into is not None else Surface()
    background_raster(slide.background).apply(s)
    for obj in slide.objects:
        if under is not None and obj.id == under[0]:
            under[1].apply(s)
        if slide.is_hidden(obj):
            continue
        raster_of(obj, obj.frame_at(elapsed_ms, starts)).apply(s)
    return s


def half_background(bg: Background) -> Surface:
    """A slide's background at half size (pixels/half.py), kept as
    `background_raster` keeps the whole one."""
    s = _half_backgrounds.get(bg)
    if s is None:
        whole = Surface()
        background_raster(bg).apply(whole)
        s = _half_backgrounds.put(bg, half_surface(whole))
    return s


def untitled(slide: Slide, obj) -> bool:
    """Is `obj` the slide's title, with no text to show? Add slide gives
    each new slide an empty title, ready for the slide's own title. The
    empty title draws nothing, so the 50% view would mark it as an object
    that would be missed. The empty title is not lost, though: the slide's
    right-click menu sets the title. So it has no mark."""
    return obj.id == slide.title_id and not slide.title.strip()


def render_around(slide: Slide, elapsed_ms: int = 0, surround=(64, 64, 64),
                  into: Optional[Surface] = None) -> Tuple[Surface, List[int]]:
    """The slide and everything around it that can hold an object (`AROUND`:
    half a slide past each edge), at half size, which is exactly one screen:
    the editor's 50% view. The slide is in the middle (its top-left at
    HALF_AT), on `surround`; every object is drawn at half size by the rule
    of pixels/half.py, bottom object first, the part of it off the slide as
    well. Returns (the picture, the ids of the objects that would be missed
    in it: see FAINT_PIXELS). The slide's title is never among them while
    it has no text (`untitled`)."""
    s = into if into is not None else Surface()
    s.fill_rect(0, 0, s.w, s.h, surround)
    ax, ay = HALF_AT
    s.blit_surface(half_background(slide.background), ax, ay)
    faint = []
    for obj in slide.objects:
        if slide.is_hidden(obj):
            continue
        r = half_raster_of(obj, obj.frame_at(elapsed_ms), HALF_AT)
        x0, y0, x1, y1 = r.bounds()
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, s.w), min(y1, s.h)
        if x0 >= x1 or y0 >= y1:
            if not untitled(slide, obj):
                faint.append(obj.id)             # it draws nothing here at all
            continue
        before = [s.row(y, x0, x1 - x0) for y in range(y0, y1)]
        r.apply(s)
        enough = 1 if clip(obj.box(), (0, 0, W, H)) is not None else FAINT_PIXELS
        if not _shows(before, s, x0, y0, enough) and not untitled(slide, obj):
            faint.append(obj.id)
    return s, faint


def _shows(before: list, s: Surface, x0: int, y0: int, enough: int) -> bool:
    """Did drawing an object change at least `enough` pixels by FAINT_BY
    or more? `before`: the rows of its box as they were, from pixel (x0, y0)
    of the picture `s`."""
    seen = 0
    for j, was in enumerate(before):
        n = len(was)
        now = s.row(y0 + j, x0, n // 3)
        if now == was:
            continue
        for i in range(0, n, 3):
            if abs(now[i] - was[i]) + abs(now[i + 1] - was[i + 1]) + abs(now[i + 2] - was[i + 2]) >= FAINT_BY:
                seen += 1
                if seen >= enough:
                    return True
    return False
