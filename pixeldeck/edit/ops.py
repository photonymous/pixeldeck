"""What can be done to the selected objects of a slide, as plain functions:
a slide and a selection in, a new slide out. Nothing here knows about the
editor, the session or the screen, so each can be tried on its own.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Callable, Iterable, List, Optional, Sequence, Set, Tuple

from ..doc.assets import Asset
from ..doc.background import ColorBg, ImageBg
from ..doc.deck import Slide
from ..doc.objects import Group, Obj, Bitmap
from ..doc.objects.base import (ARROWS, BLENDED, DASHES, FILL, INK, FRAMES, GIF, INTERP, PHOTO, TEXT,
                                TEXT_INK, WIDTH, raster_of)
from ..doc.objects.gif import MAX_SPEED, MIN_SPEED
from ..doc.objects.text import next_step
from ..doc.render import render_slide
from ..doc.starts import set_start, tidied
from ..doc.style import NO_COLOR
from ..pixels.geom import clamp, limited, pulled_in, union
from ..pixels.resample import LINEAR
from ..pixels.surface import AROUND, Image
from .clipboard import SLIDE, flatten, slide_pixels

PASTE_OFFSET = 4          # a copy lands this far down and right of its original


def selected(slide: Slide, selection: Iterable[int]) -> List[Obj]:
    """The selected objects that can be seen, bottom first."""
    return [o for o in slide.objects if o.id in selection and not slide.is_hidden(o)]


def map_selected(slide: Slide, selection: Iterable[int], fn: Callable[[Obj], Obj],
                 needs: Optional[str] = None) -> Tuple[Slide, Optional[Obj]]:
    """Every selected object (that has the property `needs`) replaced by
    `fn(object)`: (the new slide, the last object changed or None)."""
    last = None
    for o in selected(slide, selection):
        if needs is None or needs in o.props():
            last = fn(o)
            slide = slide.replace_obj(last)
    return slide, last


def can_crop(obj: Obj) -> bool:
    """Is `obj` a picture that Crop to slide would change
    (`PlacedImage.slide_crop`)?"""
    return obj.slide_crop() is not None


def cropped_to_slide(obj: Obj) -> Optional[Obj]:
    """The picture `obj` cropped to the slide (Object > Image > Crop to
    slide, `PlacedImage.cropped_to_slide`), or None if it is not a
    picture or cannot be cropped."""
    return obj.cropped_to_slide()


def crop_to_slide(slide: Slide, selection: Iterable[int]) -> Slide:
    """Every selected picture that lies partly outside the slide, with the
    pixels outside the slide removed. The slide shows what it showed
    before. A picture that cannot be cropped is left as it is."""
    for o in selected(slide, selection):
        new = cropped_to_slide(o)
        if new is not None:
            slide = slide.replace_obj(new)
    return slide


def to_bitmaps(slide: Slide, selection: Iterable[int]) -> Slide:
    """Every selected photo made a bitmap that looks just as it does."""
    return map_selected(slide, selection, lambda o: o.as_bitmap(), needs=PHOTO)[0]


# -- the clipboard's commands -----------------------------------------------------------------
def delete(slide: Slide, selection: Iterable[int]) -> Slide:
    return slide.remove({o.id for o in selected(slide, selection)})


def paste_offset(slide: Slide, objs: Sequence[Obj], at: Optional[Tuple[int, int]] = None) -> Tuple[int, int]:
    """How far pasted copies are moved: to the pointer (`at`), or a little
    down and right if the originals are still where they were, else not at all."""
    if at is not None:
        box = union(o.box() for o in objs)
        return at[0] - box[0], at[1] - box[1]
    if any(slide.find(o.id) == o for o in objs):
        return PASTE_OFFSET, PASTE_OFFSET
    return 0, 0


def add_copies(slide: Slide, objs: Sequence[Obj], dx: int, dy: int, new_id: int) -> Tuple[Slide, Set[int]]:
    """Copies of `objs`, moved by (dx, dy), on top: (the new slide, their
    ids). The move stops at half a slide past the slide (`reach`)."""
    dx, dy = reach(objs, dx, dy)
    copies = [o.moved(dx, dy).with_id(new_id + n) for n, o in enumerate(objs)]
    return slide.add(*copies), {o.id for o in copies}


def move(slide: Slide, selection: Iterable[int], dx: int, dy: int) -> Slide:
    """The selected objects moved by (dx, dy), or as far that way as they
    may go (`reach`)."""
    dx, dy = reach(selected(slide, selection), dx, dy)
    return map_selected(slide, selection, lambda o: o.moved(dx, dy))[0]


# -- within reach -----------------------------------------------------------------------------
def reach(objs: Iterable[Obj], dx: int, dy: int) -> Tuple[int, int]:
    """How far of (dx, dy) these objects may be moved together: no object's
    box may be put more than half a slide past the slide (`AROUND`: 160
    pixels past its left or right edge, 90 past its top or bottom), so that
    nothing is ever out of reach (the 50% view shows that whole area). They
    stop together, keeping their places to each other. One that already
    sticks out further may not go further, but may come back."""
    return limited(dx, dy, [o.box() for o in objs], AROUND)


# Each slide asked about, with the answer, by the slide itself (not its
# value, which is long to compare): the slides of a deck opened again, or
# of a deck made from another, are not gone through twice.
_REACHED_LIMIT = 512
_reached: dict = {}


def within_reach(deck):
    """`deck` with every object that lies wholly beyond that area moved
    back to its edge: a deck saved before moves had a limit. Such an object was wholly off its slide, so no slide looks any
    different for it."""
    slides = []
    for slide in deck.slides:
        got = _reached.get(id(slide))
        if got is None or got[0] is not slide:
            fixed = slide
            for o in slide.objects:
                dx, dy = pulled_in(o.box(), AROUND)
                if dx or dy:
                    fixed = fixed.replace_obj(o.moved(dx, dy))
            if len(_reached) >= _REACHED_LIMIT:
                _reached.clear()
            got = _reached[id(slide)] = (slide, fixed)
        slides.append(got[1])
    return deck.with_slides(slides) if any(a is not b for a, b in zip(slides, deck.slides)) else deck


# -- order ------------------------------------------------------------------------------------
def order(slide: Slide, selection: Iterable[int], how: str) -> Slide:
    """The selected objects to the "top" or "bottom", or one step "up" or "down"."""
    objs = list(slide.objects)
    chosen = [o for o in objs if o.id in selection]
    if not chosen:
        return slide
    rest = [o for o in objs if o.id not in selection]
    if how == "top":
        objs = rest + chosen
    elif how == "bottom":
        objs = chosen + rest
    else:
        step = 1 if how == "up" else -1
        idx = [n for n, o in enumerate(objs) if o.id in selection]
        for n in (reversed(idx) if step > 0 else idx):
            m = n + step
            if 0 <= m < len(objs) and objs[m].id not in selection:
                objs[n], objs[m] = objs[m], objs[n]
    return slide.with_objects(objs)


# -- groups -----------------------------------------------------------------------------------
def can_group(objs: Sequence[Obj]) -> bool:
    return len(objs) > 1 or (len(objs) == 1 and objs[0].members is not None)


def group_or_ungroup(slide: Slide, selection: Iterable[int], new_id: int) -> Optional[Tuple[Slide, Set[int]]]:
    """Several objects become one group, in place of the topmost; a group on
    its own comes apart again, its members getting fresh ids. The slide's
    title stays out of groups, since it names the slide. (The new slide, the
    new selection), or None if there is nothing to do."""
    chosen = [o for o in slide.objects if o.id in selection]
    if len(chosen) == 1 and chosen[0].members is not None:
        parts = [c.with_id(new_id + n) for n, c in enumerate(chosen[0].members)]
        objs: List[Obj] = []
        for o in slide.objects:
            objs.extend(parts if o.id == chosen[0].id else [o])
        return slide.with_objects(objs), {o.id for o in parts}
    chosen = [o for o in chosen if o.id != slide.title_id]
    if len(chosen) < 2:
        return None
    group = Group(tuple(chosen), new_id)
    return in_place_of(slide, chosen, group), {group.id}


def in_place_of(slide: Slide, chosen: Sequence[Obj], new: Obj) -> Slide:
    """The slide with `new` in place of the objects `chosen`, at the stacking
    position of the topmost object of `chosen`. The title never joins the
    new object. A title that was stacked between objects of `chosen` moves
    just above the new object, so that the title stays above the objects
    that were below it."""
    ids = {o.id for o in chosen}
    top = max(slide.index(o.id) for o in chosen)
    low = min(slide.index(o.id) for o in chosen)
    title = slide.title_obj
    lift = title is not None and title.id not in ids and low < slide.index(title.id) < top
    objs = []
    for n, o in enumerate(slide.objects):
        if n == top:
            objs.append(new)
            if lift:
                objs.append(title)
        elif o.id not in ids and not (lift and o is title):
            objs.append(o)
    return slide.with_objects(objs)


def merge(slide: Slide, selection: Iterable[int], new_id: int) -> Optional[Tuple[Slide, Set[int]]]:
    """The selected objects replaced by one bitmap of them as they are
    drawn, in the place of the topmost: lines and shapes become pixels the
    pencil can draw in, and a GIF gives its first frame. The slide's title
    stays out, as it stays out of groups. (The new slide, the new
    selection), or None if there is nothing to merge."""
    chosen = [o for o in selected(slide, selection) if o.id != slide.title_id]
    got = flatten(chosen, whole=True)
    if got is None:
        return None
    bitmap = Bitmap.from_image(*got, new_id)
    return in_place_of(slide, chosen, bitmap), {bitmap.id}


# -- the background ---------------------------------------------------------------------------
def for_background(slide: Slide, selection: Iterable[int]) -> List[Obj]:
    """The selected objects that Fuse into background and Tile as background
    use: every visible selected object except the slide's title."""
    return [o for o in selected(slide, selection) if o.id != slide.title_id]


def _image_background(slide: Slide, used: Sequence[Obj], img: Image, x: int = 0, y: int = 0) -> Slide:
    """The slide without the objects `used`, with `img` at (x, y) as its
    background."""
    return replace(slide.remove({o.id for o in used}),
                   background=ImageBg(Asset.of_image(img, "background.png"), x=x, y=y))


def edit_background(slide: Slide, new_id: int) -> Tuple[Slide, Set[int]]:
    """The slide's background as a bitmap below every other object, over a
    plain black background: (the new slide, the new selection). An image
    background gives its first frame at its own size and position: where
    the objects were when Tile as background was used, or the top-left
    corner. Every other kind of background gives a bitmap of the slide's
    size."""
    bg = slide.background
    if isinstance(bg, ImageBg):
        img, x, y = bg.asset.frames[0], bg.x, bg.y
    else:
        img, x, y = slide_pixels(render_slide(slide.with_objects(())), SLIDE)
    bitmap = Bitmap.from_image(img, x, y, new_id)
    return replace(slide, objects=(bitmap,) + slide.objects, background=ColorBg()), {new_id}


def fuse_into_background(slide: Slide, selection: Iterable[int]) -> Slide:
    """The selected objects drawn into the background where they are, and
    removed from the slide. The background becomes an image of the slide's
    size. The objects are drawn directly onto the background, because
    blending semi-transparent pixels twice can change their colors."""
    used = for_background(slide, selection)
    if not used:
        return slide
    return _image_background(slide, used, slide_pixels(render_slide(slide.with_objects(used)), SLIDE)[0])


def tile_as_background(slide: Slide, selection: Iterable[int]) -> Slide:
    """The selected objects made the tile of an image background, and
    removed from the slide. The tile is the bounding box of the objects,
    and the background keeps its position, so the pixels stay where they
    were and Edit background gives the tile back in the same place."""
    used = for_background(slide, selection)
    got = flatten(used, whole=True)
    if got is None:
        return slide
    return _image_background(slide, used, *got)


# -- style, text, bitmaps --------------------------------------------------------------------
def restyle(slide: Slide, selection: Iterable[int], prop: str, **kw) -> Tuple[Slide, Optional[Obj]]:
    """The style values `kw` given to every selected object that has the
    property `prop`."""
    return map_selected(slide, selection, lambda o: o.restyled_for(prop, **kw), needs=prop)


def scaled(sx, sy, dx: int, dy: int):
    """A text scale one step wider or taller (or narrower, shorter): the
    next of 1/16 ... 1/2, 1, 2 ... 16, from a scale that may be between."""
    return next_step(sx, dx), next_step(sy, dy)


def scaled_text(text: Obj, dx: int, dy: int) -> Obj:
    """A text at the next scale (see `scaled`)."""
    sx, sy = scaled(text.sx, text.sy, dx, dy)
    return replace(text, sx=sx, sy=sy)


def text_scale(slide: Slide, selection: Iterable[int], dx: int, dy: int):
    return map_selected(slide, selection, lambda o: scaled_text(o, dx, dy), needs=TEXT)


def set_text(slide: Slide, selection: Iterable[int], **kw) -> Tuple[Slide, Optional[Obj]]:
    """The selected texts given these values of their own: `font`, `sx` and
    `sy` (the scale), `smooth` (Soft or Hard), `align` ("left", "center" or "right": each line placed
    so within the width of the longest, the block staying where it is)."""
    return map_selected(slide, selection, lambda o: replace(o, **kw), needs=TEXT)



def restyle_outline(slide: Slide, selection: Iterable[int], values: dict) -> Tuple[Slide, Optional[Obj]]:
    """An outline's values as Object > Outline... chooses them (`ink` and
    `width`, `fill`, `dash`, `arrow_start` and `arrow_end`), each given to
    every selected object that has its property: the color and the width
    to those with an outline, the fill to those with one, and so on."""
    last = None
    for prop, names in ((WIDTH, ("ink", "width")), (FILL, ("fill",)), (DASHES, ("dash",)),
                        (ARROWS, ("arrow_start", "arrow_end"))):
        some = {k: values[k] for k in names if k in values}
        if some:
            slide, got = restyle(slide, selection, prop, **some)
            last = got or last
    return slide, last


def restyle_colors(slide: Slide, selection: Iterable[int], values: dict) -> Tuple[Slide, Optional[Obj]]:
    """The colors that the color chooser gives the selected objects (`ink`
    and `fill`): the ink to every object that has an outline, a line color
    or a text color, and the fill to every object that has an interior.
    A new interior color makes the interior a plain color: the dither
    pattern becomes solid, and a gradient is removed. Bitmaps and GIFs
    have none of these, and keep their colors."""
    last = None
    for prop, name in ((WIDTH, "ink"), (TEXT_INK, "ink"), (INK, "ink"), (FILL, "fill")):
        if name in values:
            kw = {name: values[name], **({"pattern": "solid"} if name == "fill" else {})}
            slide, got = restyle(slide, selection, prop, **kw)
            last = got or last
    return slide, last


def restyle_text(slide: Slide, selection: Iterable[int], values: dict) -> Tuple[Slide, Optional[Obj]]:
    """A text's values as Object > Text style... chooses them: its color
    (`ink`), and its own font, scale and alignment (`set_text`)."""
    last = None
    if "ink" in values:
        slide, last = restyle(slide, selection, TEXT_INK, ink=values["ink"])
    own = {k: v for k, v in values.items() if k != "ink"}
    if own:
        slide, got = set_text(slide, selection, **own)
        last = got or last
    return slide, last

def untransform(slide: Slide, selection: Iterable[int]) -> Slide:
    """The selected objects reverted to their original size and rotation
    (Object > Untransform, `Obj.original`): a picture to its own size,
    upright and unmirrored, on whole pixels; a text to 1x, upright; any
    other kind upright, its size kept."""
    return map_selected(slide, selection, lambda o: o.original())[0]


def set_gif(slide: Slide, selection: Iterable[int], mode: Optional[str] = None,
            speed: Optional[int] = None, hold: Optional[int] = None, step: int = 0,
            start: Optional[int] = None) -> Slide:
    """How the selected GIFs play: what is given of their mode, their speed
    (steps faster or slower than as made), the frame they hold (from 1;
    0: none) and the click that starts them in present mode (0:
    immediately; doc/starts.py, `set_start`); or `step`: each a step faster
    (+1) or slower (-1) than it is. A GIF whose Hold is on has no click
    number, and the other GIFs' numbers close the gap."""
    def changed(o):
        if mode is not None:
            o = replace(o, mode=mode)
        if speed is not None or step:
            o = replace(o, speed=clamp((o.speed if speed is None else speed) + step, MIN_SPEED, MAX_SPEED))
        if hold is not None:
            o = o.with_hold(hold)
        return o
    before = slide
    slide = map_selected(slide, selection, changed, needs=GIF)[0]
    if start is not None:
        slide = set_start(slide, [o.id for o in selected(slide, selection) if GIF in o.props()], start)
    return tidied(slide, before)


def set_interp(slide: Slide, selection: Iterable[int], interp: str) -> Slide:
    """How the selected pictures are resized and rotated: "nearest", or
    "linear" for those that can be blended (not a photo in a palette)."""
    needs = BLENDED if interp == LINEAR else INTERP
    return map_selected(slide, selection, lambda o: replace(o, interp=interp), needs=needs)[0]


def recolorable_pixel(slide: Slide, selection: Iterable[int], x: int, y: int, elapsed_ms: int = 0) -> Optional[tuple]:
    """The exact color that `recolor` would find at slide pixel (x, y): the
    selected bitmap's or GIF's own pixel there, or NO_COLOR if that pixel is
    fully transparent. None where no selected picture has a pixel, or where
    an object above the picture covers the pixel."""
    for o in reversed(slide.objects):
        if slide.is_hidden(o):
            continue
        frame = o.frame_at(elapsed_ms)
        if o.id in selection and FRAMES in o.props():
            color = o.source_pixel(x, y, frame)
            if color is not None:
                return color if color[3] else NO_COLOR
        if raster_of(o, frame).covers(x, y):
            return None
    return None


def recolor(slide: Slide, selection: Iterable[int], old, new) -> Tuple[Slide, int]:
    """Every pixel of exactly the color `old` made `new`, in the selected
    bitmaps and in every frame of the selected GIFs: (the new slide, how
    many pixels changed)."""
    count = 0
    for o in selected(slide, selection):
        if FRAMES in o.props():
            new_o, n = o.recolored(old, new)
            if n:
                slide = slide.replace_obj(new_o)
                count += n
    return slide, count


def draw_outline(slide: Slide, selection: Iterable[int], color) -> Slide:
    """An outline of `color` around the art of the selected bitmaps, and of
    the selected GIFs in every frame (pixels/outline.py)."""
    for o in selected(slide, selection):
        if FRAMES in o.props():
            new_o = o.outlined(color)
            if new_o is not o:
                slide = slide.replace_obj(new_o)
    return slide
