"""A picture pasted or imported that is larger than the slide, or of many
colors, comes in through the PICTURE box (editor/files.py, `bring_in`;
pixels/incoming.py; editor/pickers/photo.py): at the size chosen (fit, 1/N
or fill), as a bitmap in its own colors if it has few, or as a photo whose
colors are chosen if it has many or is blended. A picture that fits, of
few colors, comes in as it is. Slow work shows the progress box
(editor/working.py). (A photo's colors: test_photo.py.)"""

import threading

import pytest

from pixeldeck.doc.objects import Bitmap, Gif, Photo
from pixeldeck.editor import working
from pixeldeck.editor.pickers.photo import COLORS, ROWS
from pixeldeck.pixels import gif, png
from pixeldeck.pixels.palette import AUTO, FULL
from pixeldeck.pixels.surface import Image

from devtools.driver import Driver

pytestmark = pytest.mark.commit

INKS = [(20, 24, 40), (230, 232, 236), (70, 120, 220), (90, 190, 90), (240, 190, 60)]


def screenshot(w, h):
    """A picture of a few flat colors, as a screenshot of a program is, with
    no blocks larger than a pixel (a one-pixel line every so often)."""
    def ink(x, y):
        if x % 37 == 0 or y % 23 == 0:
            return INKS[0]
        return INKS[1 + (x // 50 + y // 40) % 4]
    return Image(w, h, b"".join(bytes(ink(x, y)) + b"\xff" for y in range(h) for x in range(w)))


def gradient(w, h):
    """A picture of many colors."""
    return Image(w, h, b"".join(bytes(((x * 255) // w, (y * 255) // h, (x + y) % 256, 255))
                                for y in range(h) for x in range(w)))


def enlarged(img, n):
    """`img` with each pixel an n x n block: pixel art saved n times its size."""
    rows = []
    for y in range(img.h):
        row = b"".join(img.data[4 * (y * img.w + x):4 * (y * img.w + x) + 4] * n for x in range(img.w))
        rows += [row] * n
    return Image(img.w * n, img.h * n, b"".join(rows))


def pasted(img, at=None):
    d = Driver().open_sample(4)
    d.move(300, 170)
    d.platform.clipboard_png = png.write_rgba(img)
    if at is None:
        d.key("Ctrl+v")
    else:
        d.right_click(*at).open_at("Paste here")
    return d


def shown(d):
    """What is on the slide now that is not on the sample slide: the picture, preview and all."""
    return d.session.view.slides[d.session.slide_no].objects[-1]


def colors(img):
    return {img.data[i:i + 4] for i in range(0, len(img.data), 4)}


# -- as it is --------------------------------------------------------------------------------------
def enlarged_gif(frames, n, ms=100):
    """An animated GIF of these frames, each pixel an n x n block."""
    return gif.write([enlarged(f, n) for f in frames], [ms] * len(frames))


def pasted_gif(data, at=None):
    d = Driver().open_sample(4)
    d.move(300, 170)
    d.platform.clipboard_png = data
    if at is None:
        d.key("Ctrl+v")
    else:
        d.right_click(*at).open_at("Paste here")
    return d


def test_a_picture_that_fits_of_few_colors_comes_in_as_it_is_with_no_box():
    img = screenshot(120, 80)
    d = pasted(img)
    pic = d.session.selected()[0]
    assert d.top_name == "Editor" and isinstance(pic, Bitmap) and pic.image().data == img.data


def test_pixel_art_that_fits_keeps_its_blocks():
    img = enlarged(screenshot(30, 20), 4)                 # 120x80: it fits, so nothing is looked for
    pic = pasted(img).session.selected()[0]
    assert (pic.w, pic.h) == (120, 80)


def test_pixel_art_larger_than_the_slide_starts_at_its_own_size_and_other_sizes_are_offered():
    small = screenshot(80, 45)
    d = pasted(enlarged(small, 8))                         # 640x360
    b = d.top
    assert d.top_name == "PhotoBox" and [s.text() for s in b.sizes] == ["1/8 80x45", "fit 320x180"]
    assert b.chosen()[3] == 0 and b.below_text() == "8x8 blocks: 1/8 is lossless"
    assert shown(d).image().data == small.data
    d.key("Right")
    assert (shown(d).w, shown(d).h) == (320, 180) and b.below_text() == "keeps its 4 colors"
    d.key("Left", "Enter")
    pic = d.session.selected()[0]
    assert d.top_name == "Editor" and isinstance(pic, Bitmap) and pic.image().data == small.data


def test_pixel_art_whose_own_size_is_the_only_size_comes_in_with_no_box():
    small = screenshot(320, 180)
    d = pasted(enlarged(small, 2))                         # 640x360: 1/2, fit and fill are all 320x180
    pic = d.session.selected()[0]
    assert d.top_name == "Editor" and isinstance(pic, Bitmap) and pic.image().data == small.data


def test_pixel_art_sizes_are_measured_from_the_original_and_its_own_size_comes_first():
    small = screenshot(200, 200)
    d = pasted(enlarged(small, 3))                         # 600x600, its own size 200x200: taller than the slide
    assert [s.text() for s in d.top.sizes] == ["1/3 200x200", "fit 180x180", "1/4 150x150", "fill 320x180"]
    assert shown(d).image().data == small.data


# -- larger than the slide, of few colors ------------------------------------------------------------
def test_a_large_picture_of_few_colors_comes_in_fitted_in_its_own_colors_as_a_bitmap():
    img = screenshot(700, 300)
    d = pasted(img)
    b = d.top
    assert d.top_name == "PhotoBox" and b.title == "PICTURE"
    assert b.facts == "pasted 700x300, 5 colors"
    assert [s.text() for s in b.sizes] == ["fit 320x137", "1/3 233x100", "fill 320x180"]
    assert b.row == ROWS.index("size") and not b.is_gray("size") and not b.is_gray("blend")
    assert all(b.is_gray(r) for r in ("bits", "gray", "dither"))     # its colors are kept: nothing to choose
    assert b.below_text() == "keeps its 5 colors"
    pic = shown(d)
    assert isinstance(pic, Bitmap) and (pic.w, pic.h) == (320, 137) and colors(pic.image()) <= colors(img)
    assert (pic.x, pic.y) == (0, (180 - 137) // 2)
    d.key("Enter")
    kept = d.session.selected()[0]
    assert d.top_name == "Editor" and kept == pic and d.session.tool == "select"
    d.key("Ctrl+z")
    assert not [o for o in d.session.slide.objects if o.id == kept.id]      # one undo step


def test_the_size_row_steps_through_fit_one_nth_and_fill_and_fill_says_what_it_trims():
    d = pasted(screenshot(700, 300))
    d.key("Right")
    assert (shown(d).w, shown(d).h) == (233, 100) and d.top.chosen()[3] == 1
    d.key("Right")
    assert (shown(d).w, shown(d).h, shown(d).x, shown(d).y) == (320, 180, 0, 0)
    assert d.top.below_text() == "fill: sides trimmed"
    d.key("Right")                                         # no further
    assert d.top.chosen()[3] == 2
    d.key("Left", "Left", "Left")
    assert d.top.chosen()[3] == 0
    d.app.frame()
    plus = d.top.cells[("size", 1)]
    d.click(plus[0] + 3, plus[1] + 4)
    assert d.top.chosen()[3] == 1


def test_a_size_the_same_as_one_before_it_is_not_offered_twice():
    d = pasted(screenshot(640, 360))                       # fit, 1/2 and fill are all 320x180
    assert [s.text() for s in d.top.sizes] == ["fit 320x180"] and d.top.is_gray("size")
    assert d.top.row == ROWS.index("blend")               # the first row that applies


def test_blend_averages_it_and_the_colors_rows_then_apply_and_it_comes_in_as_a_photo():
    img = screenshot(700, 300)
    d = pasted(img)
    d.key("l")                                             # Blend's letter: to its row
    assert d.top.row == ROWS.index("blend")
    d.key("Space")
    b = d.top
    assert b.chosen()[4] is True and not b.is_gray("bits") and b.below_text() == "all colors"
    pic = shown(d)
    assert isinstance(pic, Photo) and pic.bits == FULL and colors(pic.shown_pixels()) - colors(img)   # blended
    d.key("4")
    assert shown(d).bits == 4 and d.top.row == COLORS
    d.key("Enter")
    assert isinstance(d.session.selected()[0], Photo) and d.session.selected()[0].bits == 4


def test_digits_and_auto_do_nothing_while_the_colors_rows_do_not_apply():
    d = pasted(screenshot(700, 300))
    d.key("4", "a", "+")
    assert d.top.chosen()[:3] == (FULL, False, True) and isinstance(shown(d), Bitmap)


def test_esc_takes_the_picture_away():
    d = pasted(screenshot(700, 300))
    deck = d.session.deck
    d.key("Right", "Esc")
    assert d.session.deck == deck and d.session.preview is None and d.top_name == "Editor"


def test_paste_here_puts_its_top_left_at_the_click():
    d = pasted(screenshot(700, 300), at=(10, 20))
    assert (shown(d).x, shown(d).y) == (10, 20)
    d.key("Enter")
    assert d.session.selected()[0].box()[:2] == (10, 20)


def test_a_large_picture_see_through_only_fully_keeps_its_clear_pixels_where_they_are():
    w, h = 700, 300
    img = screenshot(w, h)
    data = bytearray(img.data)
    for y in range(h):
        for x in range(w // 2):                          # the left half clear
            data[4 * (y * w + x):4 * (y * w + x) + 4] = bytes((255, 0, 255, 0))
    d = pasted(Image(w, h, bytes(data)))
    assert d.top.facts == "pasted 700x300, 5 colors"     # clear is no color
    pic = shown(d).image()
    left = {pic.pixel(x, y) for x in range(150) for y in range(pic.h)}
    right = {pic.pixel(x, y) for x in range(170, pic.w) for y in range(pic.h)}
    assert left == {(0, 0, 0, 0)} and all(c[3] == 255 for c in right)


# -- larger than the slide, of many colors --------------------------------------------------------------
def test_a_large_picture_of_many_colors_comes_in_as_a_photo_in_every_color_averaged():
    d = pasted(gradient(800, 600))
    b = d.top
    assert b.facts == "pasted 800x600, many colors" and b.is_gray("blend") and not b.is_gray("bits")
    assert b.chosen()[:3] == (FULL, False, True)          # no palette found in it
    assert [s.text() for s in b.sizes] == ["fit 240x180", "1/4 200x150", "fill 320x180"]
    pic = shown(d)
    assert isinstance(pic, Photo) and (pic.w, pic.h) == (240, 180)
    d.key("Right", "Enter")
    assert (d.session.selected()[0].w, d.session.selected()[0].h) == (200, 150)


def test_a_large_picture_drawn_in_few_colors_under_noise_starts_at_auto():
    from tests.behavior.test_photo import FOUR, drawn, noisy
    d = pasted(noisy(drawn(640, 480, 40)))
    assert d.top.chosen()[0] == AUTO and d.top.below_text() == "auto: 4 colors"
    assert {c[:3] for c in colors(shown(d).shown_pixels())} == {bytes(c) for c in FOUR}
    d.key("Enter")
    assert d.session.selected()[0].auto is not None


def test_a_picture_of_many_colors_see_through_comes_in_as_a_bitmap_in_every_color():
    w, h = 400, 300
    img = gradient(w, h)
    data = bytearray(img.data)
    for i in range(3, len(data), 4):
        data[i] = (i // 4) % 256                           # soft: every amount of see-through
    d = pasted(Image(w, h, bytes(data)))
    b = d.top
    assert b.facts == "pasted 400x300, transparent" and all(b.is_gray(r) for r in ("blend", "bits", "gray", "dither"))
    assert b.below_text() == "all colors, transparency kept"
    pic = shown(d)
    assert isinstance(pic, Bitmap) and any(0 < c[3] < 255 for c in colors(pic.image()))


def test_a_picture_that_fits_of_many_colors_opens_the_box_for_its_colors_alone():
    d = pasted(gradient(200, 100))
    assert d.top_name == "PhotoBox" and d.top.is_gray("size") and d.top.row == COLORS
    assert d.top.sizes[0].text() == "200x100"


# -- a picture that cannot be read ---------------------------------------------------------------------
def test_a_picture_that_cannot_be_read_or_a_copied_file_that_is_no_picture_pastes_the_text_instead():
    d = Driver().open_sample(4)
    good = png.write_rgba(screenshot(10, 10))
    d.platform.clipboard_png = good[:40]                   # its header, and then nothing
    d.platform.clipboard_text = "hello"
    d.key("Ctrl+v")
    assert d.session.selected()[0].KIND == "TEXT"
    d.platform.clipboard_png = None
    d.platform.files["/home/user/notes.txt"] = good        # a PNG's bytes, but not named as a picture
    for copied in ("/home/user/notes.txt", "/home/user/gone.png"):
        d.platform.clipboard_file = copied
        d.key("Esc", "Ctrl+v")
        assert d.session.selected()[0].KIND == "TEXT" and d.top_name == "Editor"


# -- the progress box ------------------------------------------------------------------------------
def slow_paste(img):
    """A paste whose work waits for `go` (in a thread of its own, as on a
    real desktop), so that the progress box can be seen."""
    d = pasted_later(img)
    go = threading.Event()
    real = working.Job.run

    def run(job):
        job.report(0.4)
        go.wait(5)
        real(job)
    return d, go, run


def pasted_later(img):
    d = Driver().open_sample(4)
    d.move(300, 170)
    d.platform.clipboard_png = png.write_rgba(img)
    d.platform.background_work = True
    return d


def wait_for(job):
    for _ in range(500):
        if job.finished:
            return
        threading.Event().wait(0.01)
    raise AssertionError("the work did not finish")


def test_slow_work_shows_the_progress_box_after_a_third_of_a_second_and_then_the_picture_box(monkeypatch):
    d, go, run = slow_paste(screenshot(700, 300))
    monkeypatch.setattr(working.Job, "run", run)
    d.at(1000).key("Ctrl+v")
    w = d.top
    assert d.top_name == "Working" and not w.shows(d.app.now)
    d.app.frame()
    assert w.box == (0, 0, 0, 0)                           # not yet: quick work shows nothing
    d.at(1000 + working.SHOW_AFTER)
    d.app.frame()
    assert w.shows(d.app.now) and w.box[2] > 0 and w.job.done == pytest.approx(0.4)
    d.key("4", "Enter")                                    # the keys wait meanwhile
    assert d.top is w
    go.set()
    wait_for(w.job)
    d.at(1400)
    assert d.top_name == "PhotoBox" and isinstance(shown(d), Bitmap)


def test_esc_in_the_progress_box_stops_the_work_and_adds_nothing(monkeypatch):
    d, go, run = slow_paste(screenshot(700, 300))
    monkeypatch.setattr(working.Job, "run", run)
    deck = d.session.deck
    d.at(1000).key("Ctrl+v").at(1500)
    w = d.top
    d.key("Esc")
    go.set()
    wait_for(w.job)
    d.at(1600)
    assert d.top_name == "Editor" and d.session.deck == deck and d.session.preview is None


# -- an animated GIF ---------------------------------------------------------------------------------
def gif_frames(w, h, n=3):
    """n frames of a picture of few colors, each moved a pixel to the right."""
    base = screenshot(w + n, h)
    return [base.cut(k, 0, w, h) for k in range(n)]


def test_an_animated_gif_that_fits_comes_in_as_its_file_with_no_box():
    data = gif.write(gif_frames(120, 80), [100] * 3)
    d = pasted_gif(data)
    pic = d.session.selected()[0]
    assert d.top_name == "Editor" and isinstance(pic, Gif) and pic.asset is not None and (pic.w, pic.h) == (120, 80)
    d = pasted_gif(None)                                     # the file, copied in a file manager: Paste here
    d.platform.files["/home/user/dance.gif"] = data          # brings it in as File > Import does, at the click
    d.platform.clipboard_file = "/home/user/dance.gif"
    d.right_click(50, 40).open_at("Paste here")
    pic = d.session.selected()[0]
    assert isinstance(pic, Gif) and pic.asset.data == data and pic.asset.name == "dance.gif"
    assert (pic.x, pic.y, pic.w, pic.h) == (50, 40, 120, 80)


def test_an_animated_gif_of_blocks_starts_at_its_own_size_and_comes_in_decimated():
    frames = gif_frames(200, 200)
    d = pasted_gif(enlarged_gif(frames, 3))                 # 600x600
    b = d.top
    assert d.top_name == "GifSizeBox" and b.title == "PICTURE" and b.rows == ["size"]
    assert b.facts == "pasted 600x600, 3 frames"
    assert [s.text() for s in b.sizes] == ["1/1 600x600", "1/2 300x300", "1/3 200x200", "1/4 150x150"]
    assert b.chosen()[3] == 2 and b.below_text() == "3x3 blocks: 1/3 is lossless"
    pic = shown(d)
    assert (pic.w, pic.h, pic.x, pic.y) == (200, 200, 60, -10)
    assert [img.data for img in pic.images()] == [f.data for f in frames] and pic.times() == [100] * 3
    d.key("Enter")
    kept = d.session.selected()[0]
    assert d.top_name == "Editor" and isinstance(kept, Gif) and kept.asset is None and kept.frames() == pic.frames()
    d.key("Ctrl+z")
    assert not [o for o in d.session.slide.objects if o.id == kept.id]      # one undo step


def test_an_animated_gif_at_1_1_keeps_its_file_and_a_smaller_size_takes_one_pixel_of_each_block():
    frames = gif_frames(200, 200)
    data = enlarged_gif(frames, 3)
    d = pasted_gif(data)
    d.key("Left")
    assert d.top.below_text() == "keeps the colors of every frame"
    d.key("Left")
    pic = shown(d)
    assert pic.asset is not None and pic.asset.data == data and (pic.w, pic.h) == (600, 600)
    d.key("Right")                                           # 1/2: the pixel just past each 2x2 block's center
    pic = shown(d)
    big = enlarged(frames[0], 3)
    assert (pic.w, pic.h) == (300, 300) and pic.images()[0].pixel(5, 7) == big.pixel(11, 15)


def test_an_animated_gif_without_blocks_starts_at_the_first_whole_fraction_that_fits():
    frames = gif_frames(700, 300)
    d = pasted_gif(gif.write(frames, [100] * 3), at=(10, 20))
    b = d.top
    assert [s.text() for s in b.sizes] == ["1/1 700x300", "1/2 350x150", "1/3 233x100"]
    assert b.chosen()[3] == 2 and b.below_text() == "keeps the colors of every frame"
    assert (shown(d).x, shown(d).y) == (10, 20)


def test_esc_takes_an_animated_gif_away():
    d = pasted_gif(enlarged_gif(gif_frames(200, 200), 3))
    deck = d.session.deck
    d.key("Esc")
    assert d.session.deck == deck and d.session.preview is None and d.top_name == "Editor"


# -- Crop to slide (tests/unit/test_crop.py has the pixels) -----------------------------------------
def test_a_gif_still_taller_than_the_slide_is_cropped_from_the_50_percent_view_in_one_step():
    frames = gif_frames(200, 200)
    d = pasted_gif(enlarged_gif(frames, 3))                 # 600x600: kept at 1/3, 200x200 at 60,-10
    d.key("Enter")
    kept = d.session.selected()[0]
    d.key("Ctrl+-", "Alt+o")
    d.open_at("Image").open_at("Crop to slide")
    gif = d.session.selected()[0]
    assert (gif.x, gif.y, gif.w, gif.h) == (60, 0, 200, 180) and gif.frame_count() == 3
    assert [img.data for img in gif.images()] == [f.cut(0, 10, 200, 180).data for f in frames]
    d.key("Ctrl+z")
    assert d.session.selected()[0] == kept                     # one undo step


def test_crop_to_slide_is_gray_for_a_picture_that_lies_within_the_slide():
    from pixeldeck.editor.actions.registry import ACTIONS
    d = pasted(screenshot(120, 80))
    crop = ACTIONS["obj.crop"]
    assert not crop.applies(d.app.editor)
    d.key("Left", times=101)                                  # from x 100 to x -1
    assert d.session.selected()[0].x == -1 and crop.applies(d.app.editor)
