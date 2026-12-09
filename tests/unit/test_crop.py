"""Object > Image > Crop to slide (SPECIFICATION.md, section 9): the pixels
of a picture that lie outside the slide are removed, every remaining pixel
stays where it was, and the slide shows the picture as before."""

import random

import pytest

from pixeldeck.doc.deck import Slide
from pixeldeck.doc.objects import Bitmap, Gif, Photo
from pixeldeck.doc.objects.gif import Frames
from pixeldeck.doc.objects.mirroring import Mirroring
from pixeldeck.doc.objects.rotatable import slide_cut
from pixeldeck.doc.render import render_slide
from pixeldeck.edit import ops
from pixeldeck.pixels.palette import FULL
from pixeldeck.pixels.surface import Image


def speckled(w: int, h: int, seed: int = 3) -> bytes:
    """w x h pixels that all differ from each other, some of them transparent."""
    rng = random.Random(seed * 1000 + w * 31 + h)
    return b"".join(bytes((rng.randrange(256), rng.randrange(256), n % 251, 0 if rng.random() < 0.2 else 255))
                    for n in range(w * h))


def shown(obj, frame: int = 0) -> bytes:
    return render_slide(Slide((obj,)), frame).to_bytes()


def cropped(obj):
    new = ops.cropped_to_slide(obj)
    assert new is not None
    return new


def test_a_bitmap_past_the_top_left_corner_keeps_only_what_the_slide_shows():
    b = Bitmap(-10, -4, 40, 30, 40, 30, speckled(40, 30), 1)
    c = cropped(b)
    assert (c.x, c.y, c.w, c.h, c.src_w, c.src_h, c.pin) == (0, 0, 30, 26, 30, 26, None)
    assert c.image().data == b.image().cut(10, 4, 30, 26).data
    assert shown(c) == shown(b)


def test_a_bitmap_past_the_bottom_right_corner_is_cut_there():
    b = Bitmap(300, 170, 40, 30, 40, 30, speckled(40, 30), 1)
    c = cropped(b)
    assert (c.x, c.y, c.w, c.h) == (300, 170, 20, 10) and shown(c) == shown(b)


def test_a_stretched_bitmap_keeps_a_block_that_lies_partly_on_the_slide():
    b = Bitmap(-5, -7, 60, 60, 20, 20, speckled(20, 20), 1)          # 3x: the slide's edge cuts a block
    c = cropped(b)
    assert (c.src_w, c.src_h) == (19, 18) and (c.w, c.h) == (57, 54) and (c.x, c.y) == (-2, -1)
    assert shown(c) == shown(b)


def test_a_shrunk_bitmap_is_cut_between_the_pixels_it_shows():
    b = Bitmap(-6, 0, 30, 20, 60, 40, speckled(60, 40), 1)            # 1/2
    c = cropped(b)
    assert (c.x, c.w, c.src_w) == (0, 24, 48) and shown(c) == shown(b)


def test_a_mirror_keeps_its_folds_where_they_were_on_the_slide():
    b = Bitmap(-10, 0, 40, 30, 40, 30, speckled(40, 30), 1, mirror=Mirroring(True, False, 50, None))
    c = cropped(b)
    assert c.mirror.fx == 30                                        # the fold at 25 px of 40 is at 15 px of 30


def test_every_frame_of_a_gif_is_cut_alike_and_keeps_its_time():
    frames = Frames(30, 20, tuple(speckled(30, 20, k) for k in range(3)), (100, 200, 300))
    g = Gif(-10, 165, 30, 20, edited=frames, id=1)
    c = cropped(g)
    assert (c.x, c.y, c.w, c.h, c.asset) == (0, 165, 20, 15, None) and c.times() == [100, 200, 300]
    for k in range(3):
        assert c.images()[k].data == g.images()[k].cut(10, 0, 20, 15).data
        assert shown(c, k) == shown(g, k)


def test_a_photo_at_its_own_size_is_cut_with_its_palette_kept():
    img = Image(40, 30, speckled(40, 30))
    p = Photo.from_image(img, -10, 0, 1, bits=FULL)
    c = cropped(p)
    assert (c.x, c.w) == (0, 30) and c.bits == FULL and c.source.frames[0] == img.cut(10, 0, 30, 30)
    assert shown(c) == shown(p)


def test_a_photo_that_whole_numbers_cannot_place_after_the_crop_is_not_cropped():
    p = Photo.from_image(Image(40, 30, speckled(40, 30)), -5, 0, 1, bits=FULL)
    shrunk = Photo(-5, 0, 30, 30, p.source, 1, bits=FULL)            # 0.75 across: the cut falls inside a pixel
    assert not ops.can_crop(shrunk) and ops.cropped_to_slide(shrunk) is None


@pytest.mark.parametrize("obj", [
    Bitmap(10, 10, 40, 30, 40, 30, speckled(40, 30), 1),                      # within the slide
    Bitmap(-50, 0, 40, 30, 40, 30, speckled(40, 30), 1),                      # wholly outside it
    Bitmap(-10, 0, 40, 30, 40, 30, speckled(40, 30), 1, 90),                  # rotated
    Bitmap(-10, 0, 40, 30, 40, 30, speckled(40, 30), 1, 0, True),             # mirrored
    Bitmap(-10, 0, 40, 30, 40, 30, speckled(40, 30), 1, quad=(0, 0, 1, 0.1, 1, 1, 0, 1)),     # distorted
])
def test_a_picture_that_crop_to_slide_would_not_change_or_cannot_crop_is_left_alone(obj):
    assert slide_cut(obj) is None and not ops.can_crop(obj)
    assert ops.crop_to_slide(Slide((obj,)), [obj.id]).objects[0] is obj
