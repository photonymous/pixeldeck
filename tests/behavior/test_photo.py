"""The PICTURE box (editor/pickers/photo.py) for a photo: a picture of many
colors comes onto the slide at once, in every color or, if a palette is
found in it, the one it was drawn in (`auto`), and the box beside it
changes that palette, black and white, and dithering, each change seen on
the slide. Enter keeps it; Esc takes it away. Its colors are never the
color chooser's memory. (Pictures larger than the slide, and of few
colors: test_picture.py.)

Most of these bring in pixels made here, as a JPEG's would be once read,
so that they need no Pillow; the last ones read a real JPEG."""

import functools
import io

import pytest

from dataclasses import replace

from pixeldeck.doc import pdeck
from pixeldeck.doc.objects import Bitmap, Photo
from pixeldeck.editor import menus
from pixeldeck.editor.pickers.photo import COLORS
from pixeldeck.pixels.palette import AUTO, FULL, palette
from pixeldeck.pixels.surface import Image

from devtools import files as F
from devtools.driver import Driver

pytestmark = pytest.mark.commit

W_, H_ = 40, 30


def photo():
    """A small picture with many colors, as a JPEG's might be."""
    return Image(W_, H_, b"".join(bytes((6 * x, 8 * y, (5 * x + 3 * y) % 256, 255))
                                  for y in range(H_) for x in range(W_)))


def shown(d):
    """The photograph as it is on the slide now, preview and all."""
    return [o for o in d.session.view.slides[d.session.slide_no].objects if o.KIND == "PHOTO"]


def colors_of(obj):
    """The colors a photo shows (or a bitmap's)."""
    data = obj.shown_pixels().data if obj.KIND == "PHOTO" else obj.rgba
    return {data[i:i + 3] for i in range(0, len(data), 4)}


def allowed(bits, gray):
    return {bytes(c) for c in palette(bits, gray).colors()}


def test_the_photo_is_on_the_slide_at_once_in_every_color_and_enter_keeps_it_selected():
    d = brought(photo())
    n = len(d.session.slide.objects)
    assert type(d.top).__name__ == "PhotoBox" and d.top.chosen() == (FULL, False, True, 0, False)
    assert d.top.row == COLORS and d.top.is_gray("size") and d.top.is_gray("blend")     # it fits: no size to choose
    pic, = shown(d)
    assert pic.shown_pixels().data == photo().data and (pic.x, pic.y) == ((320 - W_) // 2, (180 - H_) // 2)
    assert len(d.session.deck.slides[d.session.slide_no].objects) == n - 1      # not kept yet
    d.key("Enter")
    kept = d.session.selected()
    assert type(d.top).__name__ == "Editor" and len(kept) == 1 and kept[0].KIND == "PHOTO"
    assert d.session.tool == "select"
    d.key("Ctrl+z")
    assert not shown(d)                                                     # one undo step


def test_esc_takes_the_photo_away_and_changes_nothing():
    d = brought(photo())
    deck = d.session.deck
    d.key("Down", "Space", "Esc")
    assert d.session.deck == deck and not shown(d) and d.session.preview is None


def test_digits_type_the_bits_and_plus_minus_and_the_arrows_step_them_to_full():
    d = brought(photo())
    d.key("Down", "4")                      # from any row: it goes back to Colors
    assert d.top.chosen()[0] == 4 and d.top.row == COLORS
    d.key("1", "2")
    assert d.top.chosen()[0] == 12
    d.key("1", "7")                         # 17 is no number of bits: the 7 starts again
    assert d.top.chosen()[0] == 7
    d.key("0")                              # nor is 0
    assert d.top.chosen()[0] == 7
    d.key("1", "6", "+", "Right")           # past 16: full, and no further
    assert d.top.chosen()[0] == FULL
    d.key("-", "-", "Left")
    assert d.top.chosen()[0] == 14
    d.key("1", "Left", "Left")              # it stops at 1 bit
    assert d.top.chosen()[0] == 1 and colors_of(shown(d)[0]) <= {bytes((0, 0, 0)), bytes((255, 255, 255))}


def test_full_keeps_the_photos_own_pixels():
    d = brought(photo())
    d.key("1", "6", "Right")
    assert shown(d)[0].shown_pixels().data == photo().data


def test_black_and_white_and_dither_are_ticked_with_space_the_arrows_their_letters_and_clicks():
    d = brought(photo())
    d.key("b", "Space")                     # B&W: 256 grays
    pic, = shown(d)
    assert d.top.chosen()[:3] == (FULL, True, True) and all(c[0] == c[1] == c[2] for c in colors_of(pic))
    d.key("2", "d", "Right")                # 4 grays, not dithered: plain bands
    assert d.top.chosen()[:3] == (2, True, False)
    assert colors_of(shown(d)[0]) <= allowed(2, True)
    d.app.frame()
    cell = d.top.cells[("dither", 0)]
    d.click(cell[0] + 3, cell[1] + 4)
    assert d.top.chosen()[:3] == (2, True, True)


def test_nothing_is_remembered_for_the_next_picture_each_starts_from_what_it_is():
    d = brought(photo())
    d.key("5", "b", "Space", "d", "Space", "Enter")
    assert "jpeg_colors" not in d.platform.prefs()
    d.app.editor.files.import_photo(photo())
    assert d.top.chosen()[:3] == (FULL, False, True)


def test_a_photos_colors_are_not_the_color_choosers_memory_and_that_is_kept_in_the_file():
    d = brought(photo())
    before = d.session.deck.recent
    d.key("Enter")                                        # placed: none of its colors is a recent color
    assert d.session.deck.recent == before
    again = pdeck.loads(pdeck.dumps(d.session.deck))
    assert again == d.session.deck
    assert [o for o in again.slides[d.session.slide_no].objects if o.KIND == "PHOTO"]
    pic = d.session.selected()[0]
    assert pic.KIND == "PHOTO" and pic.colors() == []


# -- a photo stays a photo ---------------------------------------------------------------------------
def kept(*keys):
    d = brought(photo())
    d.key(*keys, "Enter")
    return d, d.session.selected()[0]


def test_made_smaller_a_photo_is_averaged_then_dithered_at_its_new_size():
    d, pic = kept("1")                    # 1 bit: black and white, dithered
    half = replace(pic, w=W_ // 2, h=H_ // 2)
    px = half.shown_pixels()
    assert (px.w, px.h) == (W_ // 2, H_ // 2)
    assert {px.data[i:i + 3] for i in range(0, len(px.data), 4)} <= allowed(1, False)
    # Not every 2nd pixel of the full-size dither: dithered again at the new size.
    full = pic.shown_pixels()
    sampled = bytes(b for y in range(0, H_, 2) for x in range(0, W_, 2) for b in full.pixel(x, y))
    assert px.data != sampled


def test_made_bigger_a_photo_grows_in_blocks_dithered_at_its_own_size_and_smoothly_only_in_every_color():
    d, pic = kept("3")
    big = replace(pic, w=2 * W_, h=2 * H_)
    assert big.shown_pixels().size == (W_, H_)            # dithered at its own size...
    img = big.raster().to_image(big.box())
    assert all(img.pixel(2 * x, 2 * y) == img.pixel(2 * x + 1, 2 * y + 1) for x in range(5) for y in range(5))
    smooth = replace(big, bits=FULL, interp="linear")     # ...and in every color it can be Linear,
    assert smooth.interp == "linear" and smooth.shown_pixels().size == (2 * W_, 2 * H_)   # at the size shown


def test_enter_and_a_double_click_open_the_box_again_and_esc_leaves_the_photo_as_it_was():
    d, pic = kept()
    d.key("Enter")
    assert type(d.top).__name__ == "PhotoBox" and d.top.chosen()[:3] == (FULL, False, True)
    d.key("2")
    assert shown(d)[0].bits == 2                                            # shown, not kept yet
    assert d.session.deck.slides[d.session.slide_no].find(pic.id).bits == FULL
    d.key("Esc")
    assert d.session.slide.find(pic.id) == pic
    px, py = d.app.editor.view.box(pic.box())[:2]
    d.click(px + 5, py + 5).click(px + 5, py + 5)
    assert type(d.top).__name__ == "PhotoBox"
    d.key("b", "Space", "Enter")
    assert d.session.slide.find(pic.id).gray


def test_the_pencil_on_a_photo_asks_first_and_convert_makes_a_bitmap_that_looks_the_same():
    d, pic = kept()
    d.key("p")
    assert type(d.top).__name__ == "MessageBox" and d.top.title == "CONVERT TO BITMAP?"
    d.key("Enter")                                    # Convert
    bm = d.session.selected()[0]
    assert isinstance(bm, Bitmap) and bm.id == pic.id and d.session.tool == "pencil"
    assert bm.raster().to_image(bm.box()).data == pic.raster().to_image(pic.box()).data
    d.key("Ctrl+z")                                   # a photo again, and nothing asked again
    assert isinstance(d.session.selected()[0], Photo) and d.session.tool == "select"
    assert type(d.top).__name__ == "Editor"
    d, pic = kept()                                   # converted, made a GIF and drawn in: undone,
    d.key("p", "Enter", "Esc", "Alt+o", "i", "a")     # it is a photo again
    assert d.app.editor.gif_editing is not None
    x, y, w, h = d.app.editor.view.box(pic.box())
    d.drag((x + 4, y + 4), (x + w - 4, y + h - 4))
    d.key("Ctrl+z", "Ctrl+z", "Ctrl+z")
    d.app.frame()
    assert type(d.top).__name__ == "Editor" and isinstance(d.session.slide.find(pic.id), Photo)
    assert d.app.editor.editing is None


def test_the_fill_tool_on_a_photo_asks_too_keep_photo_changes_nothing_and_an_undo_never_asks():
    d, pic = kept()
    deck = d.session.deck
    d.key("f")
    assert d.top.title == "CONVERT TO BITMAP?"
    d.key("k")                                        # Keep photo
    assert d.session.deck == deck and d.session.tool == "select" and type(d.top).__name__ == "Editor"
    d.key("p", "Esc")                                 # Esc keeps it too
    assert d.session.deck == deck and d.session.tool == "select"
    for tool in ("p", "f"):                           # an undo that brings back a selected photo
        d, pic = kept()                               # makes Select the active tool, and asks nothing
        d.key("Del", tool)
        assert d.session.slide.find(pic.id) is None and type(d.top).__name__ == "Editor"
        d.key("Ctrl+z")
        d.app.frame()
        assert type(d.top).__name__ == "Editor" and d.session.tool == "select" and d.session.selected() == [pic]
        d.key("Ctrl+y", tool, "Ctrl+z")
        d.app.frame()
        assert type(d.top).__name__ == "Editor" and d.session.tool == "select"
        d.key(tool)                                   # choosing the tool again still asks
        assert d.top.title == "CONVERT TO BITMAP?"


def test_convert_to_bitmap_in_the_menu_asks_nothing_and_replace_color_waits_for_it():
    d, pic = kept()
    assert not menus.fits(d.app.editor, "obj.recolor") and not menus.fits(d.app.editor, "obj.edit_frames")
    d.app.editor.run("obj.to_bitmap")
    assert isinstance(d.session.selected()[0], Bitmap) and menus.fits(d.app.editor, "obj.recolor")


def test_copy_as_bitmap_pastes_a_bitmap_to_draw_in_and_leaves_the_photo():
    d, pic = kept()
    d.app.editor.run("edit.copy_bitmap")
    d.key("Ctrl+v")
    pasted = d.session.selected()[0]
    assert isinstance(pasted, Bitmap) and pasted.id != pic.id
    assert d.session.slide.find(pic.id) == pic
    assert pasted.image().data == pic.raster().to_image(pic.box()).data


def test_a_photo_is_kept_in_the_file_with_its_colors_and_its_own_pixels():
    d, pic = kept("5", "d", "Space")
    deck = pdeck.loads(pdeck.dumps(d.session.deck))
    again = deck.slides[d.session.slide_no].find(pic.id)
    assert again == pic and (again.bits, again.gray, again.dither) == (5, False, False)
    assert again.source.frames[0].data == photo().data


# -- a real JPEG ----------------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def a_jpeg(w, h):
    """Columns of black and white, one pixel wide (made once per size)."""
    pil = pytest.importorskip("PIL.Image")
    img = pil.new("L", (w, h))
    img.putdata([255 * (x % 2) for _y in range(h) for x in range(w)])
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=95, subsampling=0)
    return out.getvalue()


def test_a_large_jpeg_is_averaged_down_to_fit_not_sampled():
    d = F.with_a_file(a_jpeg(1280, 720))
    d.key("Ctrl+i").type("photo").key("Enter", "1", "6", "Right", "Enter")      # full: its own pixels
    pic = d.session.selected()[0]
    assert (pic.w, pic.h) == (320, 180)
    # One pixel in four would be all black; the average of 4 x 4 is mid gray.
    grays = [pic.shown_pixels().pixel(x, 90)[0] for x in range(100, 110)]
    assert all(100 < g < 156 for g in grays), grays


def test_a_jpeg_background_goes_through_the_box_and_esc_leaves_the_background_as_it_was():
    d = F.with_a_file(a_jpeg(320, 180))
    bg = d.session.slide.background
    d.right_click(4, 4).key("i")
    d.app.stack.top.cd(F.SPRITES)
    d.type("photo").key("Enter")
    assert type(d.top).__name__ == "PhotoBox"
    d.key("1")
    shown_bg = d.session.view.slides[d.session.slide_no].background
    px = shown_bg.asset.frames[0]
    assert {px.data[i:i + 3] for i in range(0, len(px.data), 4)} <= allowed(1, False)
    d.key("Esc")
    assert d.session.slide.background == bg


@pytest.mark.parametrize("size, comes_in", [((640, 480), (240, 180)), ((330, 190), (313, 180)),
                                            ((1024, 768), (240, 180)), ((2000, 150), (320, 24)),
                                            ((2500, 5), (320, 1)), ((200, 100), (200, 100))])
def test_a_jpeg_larger_than_the_slide_comes_in_as_large_as_fits(size, comes_in):
    d = F.with_a_file(a_jpeg(*size))
    d.key("Ctrl+i").type("photo").key("Enter", "Enter")
    pic = d.session.selected()[0]
    assert (pic.w, pic.h) == comes_in and pic.source_size() == comes_in


@pytest.mark.parametrize("size", [(1600, 1200), (800, 600), (200, 150), (320, 180), (300, 900)])
def test_a_jpeg_background_covers_the_slide_whatever_its_shape(size):
    d = F.with_a_file(a_jpeg(*size))
    d.right_click(4, 4).key("i")
    d.app.stack.top.cd(F.SPRITES)
    d.type("photo").key("Enter", "Enter")
    assert d.session.slide.background.asset.frames[0].size == (320, 180)     # all of the slide, once: no seam


# -- resizing and moving ------------------------------------------------------------------------------
def big_photo():
    """A photo that fills most of the slide (200x120), kept at 8 bits."""
    from tests.golden.scenarios import landscape
    d = brought(landscape())
    d.key("8", "Enter")
    return d, d.session.selected()[0]


def drag_corner(d, pic, dx, dy, ctrl=False):
    x, y, w, h = pic.box()
    d.down(x + w - 1, y + h - 1).move(x + w - 1 + dx, y + h - 1 + dy, ctrl=ctrl)    # the corner ant
    hint = d.app.editor.status.hint()
    d.up(x + w - 1 + dx, y + h - 1 + dy)
    return d.session.selected()[0], hint


def test_a_photos_corner_resizes_it_to_any_size_in_proportion():
    d, pic = big_photo()
    got, hint = drag_corner(d, pic, -40, -12)
    assert (got.w, got.h) == (180, 108)                    # the same factor across and down, no steps
    assert (got.x, got.y) == (pic.x, pic.y)                # the opposite corner stays
    assert ("Ctrl", "stretch") in hint


def test_ctrl_stretches_a_photo_and_a_side_moves_alone():
    d, pic = big_photo()
    got, _hint = drag_corner(d, pic, -40, -12, ctrl=True)
    assert (got.w, got.h) == (160, 108)
    d2, pic2 = big_photo()
    x, y, w, h = pic2.box()
    d2.drag((x + w - 1, y + h // 2), (x + w - 31, y + h // 2))
    assert (d2.session.selected()[0].w, d2.session.selected()[0].h) == (170, 120)


def test_made_larger_than_its_own_pixels_a_photo_keeps_to_whole_multiples_unless_linear():
    d, pic = kept("3")                               # 40x30
    got, _hint = drag_corner(d, pic, 30, 20)               # asked for 1.75x: 2x
    assert (got.w, got.h) == (80, 60)
    d, pic = kept("3")
    d.session.commit_slide(d.session.slide.replace_obj(replace(pic, bits=FULL, interp="linear")))
    got, _hint = drag_corner(d, d.session.selected()[0], 30, 20)
    assert (got.w, got.h) == (70, 52)                      # linear (in every color): any size, in proportion


def test_a_photo_moved_or_rotated_is_not_dithered_again():
    d, pic = big_photo()
    first = pic.shown_pixels()
    assert pic.moved(7, 3).shown_pixels() is first
    assert replace(pic, angle=30, flip=True).shown_pixels() is first
    assert replace(pic, w=100, h=60).shown_pixels() is not first
    assert replace(pic, bits=4).shown_pixels() is not first


def at_30(bits=3, **kw):
    """A photo of its own, rotated off the quarters."""
    return Photo.from_image(photo(), 60, 40, 5, bits=bits, **kw).rotated(30, 80, 55)


def seen(obj):
    """What it draws, in its box."""
    return obj.raster().to_image(obj.box())


def colors_seen(obj):
    img = seen(obj)
    return {img.data[i:i + 3] for i in range(0, len(img.data), 4) if img.data[i + 3]}


def test_a_rotated_photo_is_put_in_its_palette_last_so_the_dither_is_made_for_the_pixels_shown():
    """Dithered and then rotated, its dither was rotated with it: pixels of
    the pattern were dropped and doubled. Now the picture is rotated and
    what is shown is dithered."""
    for pic in (at_30(), replace(at_30(), w=30, h=20), replace(at_30(), w=30, h=45)):
        assert pic.rotated_pixels() is not None
        there = colors_seen(pic)
        assert len(there) > 2 and there <= allowed(3, False)
        img = seen(pic)
        assert {img.data[i:i + 3] for i in range(0, len(img.data), 4) if not img.data[i + 3]} == {bytes(3)}
    upright = Photo.from_image(photo(), 60, 40, 5, bits=3)
    assert replace(upright, angle=90).rotated_pixels() is None and replace(upright, flip=True).rotated_pixels() is None


def test_a_photo_in_every_color_and_linear_is_blended_as_it_rotates_and_its_edge_is_soft():
    pic = replace(at_30(FULL), interp="linear")
    img = seen(pic)
    own = {pic.source.frames[0].data[i:i + 3] for i in range(0, 4 * W_ * H_, 4)}
    assert colors_seen(pic) - own
    assert any(0 < img.data[i] < 255 for i in range(3, len(img.data), 4))
    assert colors_seen(replace(pic, interp="nearest")) <= own


def test_a_rotated_photo_is_worked_out_once_for_its_angle_and_wherever_it_is():
    pic = at_30()
    first = pic.rotated_pixels()
    assert pic.moved(7, 3).rotated_pixels() is first
    assert replace(pic, angle=31).rotated_pixels() is not first
    assert replace(pic, bits=4).rotated_pixels() is not first


def test_a_rotated_photo_made_a_bitmap_is_the_pixels_it_showed_upright():
    """What the author saw is what is kept: the dither as it was shown."""
    small_own = replace(Photo.from_image(drawn(W_, H_), 60, 40, 5, bits=AUTO), w=27, h=20).rotated(30, 80, 55)
    for pic in (at_30(), replace(at_30(FULL), interp="linear"), small_own):
        made = pic.as_bitmap()
        assert (made.angle, made.flip, made.box(), made.id, made.interp) == (0, False, pic.box(), pic.id, pic.interp)
        assert seen(made).data == seen(pic).data


def test_a_photo_in_blocks_rotates_its_blocks():
    """Shown larger than its own size it is dithered at its own size, and
    each pixel is the block under its center."""
    blocks = replace(at_30(), w=2 * W_, h=2 * H_)
    assert blocks.rotated_pixels() is None
    own = blocks.shown_pixels()
    upright = seen(replace(blocks, angle=0))
    assert own.size == (W_, H_) and upright.size == (2 * W_, 2 * H_)
    assert all(upright.pixel(x, y) == own.pixel(x // 2, y // 2) for y in range(2 * H_) for x in range(2 * W_))
    assert colors_seen(blocks) <= {own.data[i:i + 3] for i in range(0, len(own.data), 4)}   # nothing blended
    assert colors_seen(blocks) <= allowed(3, False)
    made = blocks.as_bitmap()
    assert (made.angle, made.src_w, made.src_h) == (blocks.angle, W_, H_) and seen(made).data == seen(blocks).data


def test_a_photo_in_its_own_palette_rotated_gains_no_color_and_smaller_takes_the_most_central():
    own = Photo.from_image(drawn(W_, H_), 60, 40, 5, bits=AUTO).rotated(30, 80, 55)
    four = {bytes(c) for c in FOUR}
    assert own.recovered() is not None
    for pic in (own, replace(own, w=2 * W_, h=2 * H_)):              # the pixel under each center
        assert pic.rotated_pixels() is None and colors_seen(pic) == four
    for size in ((30, 20), (27, 23), (13, 30)):                      # smaller: no pixel passed over, none blended
        small = replace(own, w=size[0], h=size[1])
        assert small.rotated_pixels() is not None and colors_seen(small) == four
        gray = replace(small, gray=True)
        assert all(c[0] == c[1] == c[2] for c in colors_seen(gray)) and len(colors_seen(gray)) == 4
    lines = Image(W_, H_, b"".join(bytes(FOUR[1] if y % 3 == 0 else FOUR[0]) + b"\xff" for y in range(H_) for _x in range(W_)))
    third = replace(Photo.from_image(lines, 60, 40, 5, bits=AUTO), w=W_, h=H_ // 3).rotated(30, 80, 55)
    img = seen(third)                                                # black has two rows in three: the most central
    there = [img.data[i:i + 3] for i in range(0, len(img.data), 4) if img.data[i + 3]]
    assert there.count(bytes(FOUR[0])) > 0.9 * len(there)            # all but pixels at the top edge, on a white row alone


def test_convert_to_bitmap_keeps_linear():
    d, pic = kept("3")
    assert replace(pic, bits=FULL, interp="linear").as_bitmap().interp == "linear"


# -- a photo in a palette keeps to its colors: always Nearest -----------------------------------------
def test_a_photo_in_a_palette_is_always_nearest_whatever_makes_it():
    """Blending would give it colors its palette does not have. Nothing
    leaves a Linear behind to come back later: an old deck opens as
    Nearest, and is kept so."""
    img = photo()
    for bits in (1, 8, 16, AUTO):
        pic = Photo.from_image(img, 0, 0, 1, bits=bits)
        assert pic.palettized and replace(pic, interp="linear").interp == "nearest"
        assert Photo(0, 0, W_, H_, pic.source, 1, bits, interp="linear").interp == "nearest"
    full = replace(Photo.from_image(img, 0, 0, 1, bits=FULL), interp="linear")
    assert not full.palettized and full.interp == "linear"
    assert replace(full, gray=True).interp == "linear"            # every gray: nothing it may not have
    assert full.with_colors(8, False, True).interp == "nearest"
    assert full.with_colors(AUTO, False, False).interp == "nearest"
    assert full.with_colors(8, False, True).with_colors(FULL, False, False).interp == "nearest"


def test_linear_is_gray_for_a_photo_in_a_palette_and_says_why():
    from pixeldeck.edit import ops
    from pixeldeck.editor.help import topic
    d, pic = kept("3")
    ed = d.app.editor
    assert menus.fits(ed, "obj.interpolation") and menus.fits(ed, "interp.nearest")
    assert not menus.fits(ed, "interp.linear") and "palette" in topic("interp.linear")["gray"]
    for items in (menus.submenu(ed, "interpolation"), menus.context_submenu(ed, "interpolation", [pic])):
        assert [(i.name, i.disabled) for i in items] == [("interp.nearest", False), ("interp.linear", True)]
    assert ops.set_interp(d.session.slide, d.session.selection, "linear").find(pic.id).interp == "nearest"
    d.session.commit_slide(d.session.slide.replace_obj(replace(pic, bits=FULL)))
    assert menus.fits(ed, "interp.linear")
    ed.run("interp.linear")
    assert d.session.selected()[0].interp == "linear"


def test_choosing_a_palette_for_a_linear_photo_makes_it_nearest_in_the_same_step():
    d, pic = kept("3")
    d.session.commit_slide(d.session.slide.replace_obj(replace(pic, bits=FULL, interp="linear")))
    d.key("Enter").key("3", "Enter")                               # the PICTURE box: 3 bits
    now = d.session.selected()[0]
    assert (now.bits, now.interp) == (3, "nearest")
    d.key("Ctrl+z")
    back = d.session.selected()[0]
    assert (back.bits, back.interp) == (FULL, "linear")


# -- auto: the palette the picture was drawn in ----------------------------------------------------------
FOUR = [(0, 0, 0), (255, 255, 255), (200, 30, 30), (30, 60, 200)]


def drawn(w=60, h=40, step=6):
    """A picture drawn in four colors, in flat fields."""
    return Image(w, h, b"".join(bytes(FOUR[(x // step + y // step) % 4]) + b"\xff"
                                for y in range(h) for x in range(w)))


def noisy(img, seed=9, by=3):
    """`img` with a JPEG's noise made up: no two pixels quite alike."""
    import random
    rnd = random.Random(seed)
    out = bytearray(img.data)
    for i in range(0, len(out), 4):
        for ch in range(3):
            out[i + ch] = max(0, min(255, round(out[i + ch] + rnd.gauss(0, by))))
    return Image(img.w, img.h, bytes(out))


def brought(img):
    d = Driver().open_sample(4)
    d.move(300, 170)
    d.app.editor.files.import_photo(img)
    return d


def reopened(img):
    """`img` as a photo on the slide in every color, its box opened again
    (Enter): a picture of exactly a few colors would come in as a bitmap."""
    d = Driver().open_sample(4)
    pic = Photo.from_image(img, 130, 70, d.session.new_id(), bits=FULL)
    d.session.commit_slide(d.session.slide.add(pic), {pic.id})
    d.move(300, 170)
    d.key("Enter")
    return d


def test_auto_is_a_box_beside_the_bits_ticked_with_a_space_or_a_click_and_dither_is_gray_there_and_at_full():
    d = brought(photo())
    b = d.top
    assert b.chosen()[:3] == (FULL, False, True) and b.is_gray("dither")      # every color: nothing to dither
    d.key("8")
    assert not b.is_gray("dither")
    d.key("Down", "a")                      # A, from any row: it goes to Colors
    assert b.chosen()[:3] == (AUTO, False, True) and b.row == COLORS and b.is_gray("dither")
    d.key("Down")
    assert b.row == COLORS + 1
    d.key("Down")                           # over the gray rows, Size and Blend among them
    assert b.row == COLORS
    d.key("Up")
    assert b.row == COLORS + 1
    d.key("d")                              # its letter goes nowhere
    assert b.row == COLORS + 1
    d.app.frame()
    assert ("dither", 0) not in b.cells     # and there is nothing of it to click
    d.key("a")                              # unticked: the bits and the tick as they were
    assert b.chosen()[:3] == (8, False, True) and not b.is_gray("dither")
    d.key("Space")                          # Space on Colors ticks its box
    assert b.chosen()[0] == AUTO
    d.app.frame()
    cell = b.cells[("bits", "auto")]
    d.click(cell[0] + 3, cell[1] + 4)
    assert b.chosen()[0] == 8
    d.click(cell[0] + 3, cell[1] + 4)
    assert b.chosen()[0] == AUTO


def test_whatever_sets_the_bits_unticks_auto_and_they_start_from_the_bits_shown():
    d = brought(photo())
    b = d.top
    d.key("5", "a")
    assert b.chosen()[0] == AUTO and b.values["bits"] == 5      # the bits stay, shown gray
    d.key("Right")
    assert b.chosen()[0] == 6
    d.key("a", "-")
    assert b.chosen()[0] == 5
    d.key("a", "1", "2")
    assert b.chosen()[0] == 12
    d.key("a")
    d.app.frame()
    plus = b.cells[("bits", 1)]
    d.click(plus[0] + 3, plus[1] + 4)
    assert b.chosen()[0] == 13
    d.key("1", "6", "+", "+")               # full is the last step: auto is not one of them
    assert b.chosen()[0] == FULL


def test_a_picture_drawn_in_few_colors_under_a_jpegs_noise_starts_at_auto_in_them():
    d = brought(noisy(drawn()))
    assert d.top.chosen()[0] == AUTO
    assert colors_of(shown(d)[0]) == {bytes(c) for c in FOUR}
    assert d.top.below_text() == "auto: 4 colors"


def test_at_auto_a_picture_drawn_in_few_colors_is_shown_in_them_and_the_line_says_how_many():
    d = reopened(drawn())
    d.key("a")
    assert colors_of(shown(d)[0]) == {bytes(c) for c in FOUR}
    assert d.top.auto_text(False) == "auto: 4 colors"
    d.key("b", "Space")                     # B&W: each color its gray
    grays = colors_of(shown(d)[0])
    assert len(grays) == 4 and all(c[0] == c[1] == c[2] for c in grays)
    assert d.top.auto_text(True) == "auto: 4 gray levels"


def test_at_auto_a_photograph_is_shown_as_at_16_bits_undithered_and_the_line_says_so():
    d = brought(photo())
    d.key("a")
    pic, = shown(d)
    assert d.top.auto_text(False) == "auto: 65536 colors" and d.top.auto_text(True) == "auto: 256 gray levels"
    assert pic.shown_pixels().data == replace(pic, bits=16, dither=False).shown_pixels().data


def test_at_auto_a_photo_made_smaller_keeps_to_its_colors_and_bigger_grows_in_blocks():
    d = reopened(drawn())
    d.key("a", "Enter")
    pic = d.session.selected()[0]
    four = {bytes(c) for c in FOUR}
    for size in ((30, 20), (41, 23), (59, 12)):
        small = replace(pic, w=size[0], h=size[1])
        assert small.shown_pixels().size == size and colors_of(small) <= four      # nothing blended
    averaged = replace(pic, bits=FULL, w=41, h=23)
    assert not colors_of(averaged) <= four                                         # as every other setting blends
    big = replace(pic, w=120, h=80)
    assert big.shown_pixels().size == (60, 40)
    assert replace(big, interp="linear").interp == "nearest"                       # never smoothly: in blocks


def test_at_auto_a_few_lone_pixels_of_a_color_of_their_own_are_kept():
    """Stars in a black sky: too few to be found by their number, found by
    having nothing round them that could have made them."""
    sky = bytearray(bytes((0, 0, 0, 255)) * (60 * 40))
    stars = [60 * 5 + 7, 60 * 12 + 40, 60 * 25 + 22, 60 * 33 + 51]
    for at in stars:
        sky[4 * at:4 * at + 3] = bytes((255, 255, 255))
    d = reopened(Image(60, 40, bytes(sky)))
    d.key("a")
    assert d.top.auto_text(False) == "auto: 2 colors"
    px = shown(d)[0].shown_pixels().data
    assert [n for n in range(60 * 40) if px[4 * n:4 * n + 3] != bytes(3)] == stars


def test_auto_is_kept_in_the_file_and_the_next_picture_starts_from_what_it_is():
    d = brought(noisy(drawn()))
    d.key("Enter")
    pic = d.session.selected()[0]
    assert pic.bits == AUTO and pic.auto is not None
    again = pdeck.loads(pdeck.dumps(d.session.deck)).slides[d.session.slide_no].find(pic.id)
    assert again == pic and again.bits == AUTO and colors_of(again) == {bytes(c) for c in FOUR}
    d.app.editor.files.import_photo(photo())
    assert d.top.chosen()[0] == FULL       # no palette in it: every color
    d.key("Esc", "Enter")                   # the photo kept, opened again: at auto
    assert d.top.chosen()[0] == AUTO


@functools.lru_cache(maxsize=None)
def a_drawn_jpeg(w, h, step):
    """`drawn`, saved as most JPEGs are: its color at half size."""
    pil = pytest.importorskip("PIL.Image")
    img = drawn(w, h, step)
    out = io.BytesIO()
    pil.frombytes("RGBA", img.size, img.data).convert("RGB").save(out, "JPEG", quality=85)
    return out.getvalue()


def nearly(colors, wanted, by=3):
    return len(colors) == len(wanted) and all(any(max(abs(a - b) for a, b in zip(c, w)) <= by for w in wanted)
                                              for c in colors)


def test_a_large_jpeg_drawn_in_few_colors_comes_in_at_auto_in_them_and_the_photo_keeps_that_picture():
    d = F.with_a_file(a_drawn_jpeg(1280, 720, 40))
    d.key("Ctrl+i").type("photo").key("Enter")
    assert d.top.chosen()[0] == AUTO and d.top.auto_text(False) == "auto: 4 colors"
    d.key("Enter")
    pic = d.session.selected()[0]
    assert (pic.w, pic.h) == (320, 180) and pic.auto is not None and nearly(colors_of(pic), FOUR)
    assert len({pic.source.frames[0].data[i:i + 3] for i in range(0, 4 * 320 * 180, 4)}) > 50    # averaged: blended
    assert pdeck.loads(pdeck.dumps(d.session.deck)) == d.session.deck
    d.key("Enter", "8", "Enter")            # other colors chosen: the picture in its own palette stays with it
    eight = d.session.selected()[0]
    assert eight.bits == 8 and eight.auto == pic.auto
    d.key("Enter", "a", "Enter")
    assert d.session.selected()[0] == pic


def test_a_jpeg_kept_at_other_colors_still_keeps_the_picture_in_its_own_palette_for_later():
    d = F.with_a_file(a_drawn_jpeg(640, 360, 20))
    d.key("Ctrl+i").type("photo").key("Enter", "6", "Enter")
    pic = d.session.selected()[0]
    assert pic.bits == 6 and pic.auto is not None
    assert nearly(colors_of(replace(pic, bits=AUTO)), FOUR)


def test_a_jpeg_background_at_auto_is_in_the_palette_it_was_drawn_in():
    d = F.with_a_file(a_drawn_jpeg(640, 360, 20))
    d.right_click(4, 4).key("i")
    d.app.stack.top.cd(F.SPRITES)
    d.type("photo").key("Enter")
    assert d.top.chosen()[0] == AUTO and d.top.auto_text(False) == "auto: 4 colors"
    d.key("Enter")
    px = d.session.slide.background.asset.frames[0]
    assert px.size == (320, 180) and nearly({px.data[i:i + 3] for i in range(0, len(px.data), 4)}, FOUR)
