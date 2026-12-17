"""Edit background, Fuse into background and Tile as background
(pixeldeck/edit/ops.py): a slide and a selection in, a new slide out."""

from dataclasses import replace

import pytest

from pixeldeck.doc.assets import Asset
from pixeldeck.doc.background import ColorBg, DitherBg, GradientBg, ImageBg
from pixeldeck.doc.deck import Slide
from pixeldeck.doc.objects import Bitmap, Group, Rect, Text, from_asset
from pixeldeck.doc.render import render_slide
from pixeldeck.doc.style import Style
from pixeldeck.edit import ops
from pixeldeck.pixels import gif
from pixeldeck.pixels.patterns import Ramp
from pixeldeck.pixels.surface import H, W, Image

pytestmark = pytest.mark.commit

RED, BLUE = (200, 30, 40, 255), (20, 40, 220, 255)


def speckled(w, h, alpha=255):
    """A picture in which neighboring pixels differ."""
    return Image(w, h, b"".join(bytes(((x * 37 + y * 5) % 256, (y * 53) % 256, (x * y) % 256, alpha))
                                for y in range(h) for x in range(w)))


def image_bg(img):
    return ImageBg(Asset.of_image(img, "picture.png"), "/home/user/picture.png")


WHOLE = {
    "color": ColorBg((90, 20, 130)),
    "dither": DitherBg(RED, BLUE, "d8"),
    "gradient stops": GradientBg(((0, RED), (H, BLUE)), 8),
    "gradient ramp": GradientBg(ramp=Ramp((RED, BLUE), 8, 45)),
    "image": image_bg(speckled(W, H)),
}
TILE = image_bg(speckled(24, 17))


def slide(background=WHOLE["gradient ramp"]):
    return Slide((Text(4, 4, "Title", id=1), Rect(10, 10, 20, 20, id=2), Rect(50, 50, 8, 6, id=4)),
                 background, title_id=1)


def shown(s):
    return render_slide(s).to_bytes()


def ids(s):
    return [o.id for o in s.objects]


@pytest.mark.parametrize("kind", WHOLE)
def test_edit_background_changes_no_pixel_and_fuse_into_background_gives_the_background_back(kind):
    s = slide(WHOLE[kind])
    edited, sel = ops.edit_background(s, 9)
    assert shown(edited) == shown(s) and edited.background == ColorBg()
    assert sel == {9} and ids(edited) == [9, 1, 2, 4] and edited.title_id == 1       # below every other object
    assert edited.find(9).box() == (0, 0, W, H)
    fused = ops.fuse_into_background(edited, sel)
    assert shown(fused) == shown(s) and fused.objects == s.objects and fused.title_id == 1
    assert fused.background.asset.frames[0].size == (W, H) and fused.background.source_file() == ""


def test_an_image_that_does_not_cover_the_slide_becomes_one_bitmap_of_its_own_size_and_tiles_again():
    s = slide(TILE)
    edited, sel = ops.edit_background(s, 9)
    assert edited.find(9).box() == (0, 0, 24, 17)
    assert edited.find(9).rgba == TILE.asset.frames[0].data
    tiled = ops.tile_as_background(edited, sel)
    assert shown(tiled) == shown(s) and tiled.objects == s.objects
    assert tiled.background.asset.frames[0].data == TILE.asset.frames[0].data


def test_transparent_pixels_of_an_image_background_look_the_same_while_it_is_edited():
    s = slide(image_bg(speckled(W, H, alpha=100)))
    edited, sel = ops.edit_background(s, 9)
    assert shown(edited) == shown(s) == shown(ops.fuse_into_background(edited, sel))


def test_an_animated_gif_gives_its_first_frame():
    frames = [Image(8, 6, bytes(c) * 48) for c in (RED, BLUE)]
    asset = Asset(gif.write(frames, [100, 100]), "two.gif")
    edited, _sel = ops.edit_background(slide(ImageBg(asset)), 9)
    assert edited.find(9).rgba == frames[0].data
    s = replace(slide(), objects=(from_asset(asset, 5, (30, 40)),))
    for change in (ops.fuse_into_background, ops.tile_as_background):
        out = change(s, {5})
        assert not out.objects and render_slide(out).get(31, 41) == RED[:3]


@pytest.mark.parametrize("background", [*WHOLE.values(), TILE], ids=[*WHOLE, "tile"])
def test_fuse_into_background_changes_no_pixel_when_the_objects_are_below_all_others(background):
    parts = (Bitmap.from_image(speckled(40, 30, alpha=90), 60, 60, 21),           # semi-transparent
             Rect(80, 70, 50, 40, Style(fill=(0, 255, 0, 120)), 22),              # over the bitmap
             Bitmap.from_image(speckled(60, 50), -20, -15, 23),                   # extends off the slide
             Group((Rect(300, 160, 40, 40, id=24), Text(200, 100, "Group", id=25)), 26))
    s = slide(background)
    s = replace(s, objects=parts + s.objects)
    fused = ops.fuse_into_background(s, {21, 22, 23, 26})
    assert shown(fused) == shown(s) and ids(fused) == [1, 2, 4] and fused.title_id == 1


def test_an_unselected_object_then_covers_the_fused_pixels():
    s = Slide((Rect(10, 10, 20, 20, Style(fill=RED), 1), Rect(10, 10, 20, 20, Style(fill=BLUE), 2)))
    assert render_slide(s).get(20, 20) == BLUE[:3]
    assert render_slide(ops.fuse_into_background(s, {2})).get(20, 20) == RED[:3]


@pytest.mark.parametrize("at", [(0, 0), (100, 70), (-9, 30), (40, -5), (-30, -40), (310, 175)])
def test_tile_as_background_keeps_the_pixels_in_place_and_repeats_them_from_there(at):
    img = speckled(24, 17)
    tiled = render_slide(ops.tile_as_background(replace(slide(), objects=(Bitmap.from_image(img, *at, 5),)), {5}))
    for y in range(0, H, 7):
        for x in range(0, W, 5):
            assert tiled.get(x, y) == img.pixel((x - at[0]) % 24, (y - at[1]) % 17)[:3]


@pytest.mark.parametrize("at", [(0, 0), (103, 61), (-9, 30), (40, -5)])
def test_edit_background_gives_a_tile_back_whole_where_it_was(at):
    s = replace(slide(), objects=(Bitmap.from_image(speckled(24, 17), *at, 5),))
    tiled = ops.tile_as_background(s, {5})
    edited, sel = ops.edit_background(tiled, 5)
    assert edited.objects == s.objects and sel == {5}
    assert ops.tile_as_background(edited, sel) == tiled


def test_a_tile_is_the_bounding_box_of_the_objects_and_its_transparent_pixels_show_black():
    s = Slide((Rect(10, 10, 4, 4, Style(ink=RED, fill=RED), 1), Rect(30, 20, 4, 4, Style(ink=BLUE, fill=BLUE), 2)),
              ColorBg((90, 90, 90)))
    out = ops.tile_as_background(s, {1, 2})
    assert out.background.asset.frames[0].size == (24, 14)
    pixels = render_slide(out)
    for dx, dy in ((0, 0), (24, 0), (0, 14), (48, 28)):
        assert pixels.get(11 + dx, 11 + dy) == RED[:3] and pixels.get(31 + dx, 21 + dy) == BLUE[:3]
        assert pixels.get(20 + dx, 11 + dy) == (0, 0, 0)


def test_the_title_is_never_fused_or_tiled():
    s = slide()
    for change in (ops.fuse_into_background, ops.tile_as_background):
        assert change(s, {1}) is s and change(s, set()) is s
        assert ids(change(s, {1, 2})) == [1, 4] and change(s, {1, 2}).title == "Title"
        assert change(s, {1, 2}).background == change(s, {2}).background
        hidden = replace(s, title_shown=False)
        assert change(hidden, {1}) is hidden
