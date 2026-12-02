"""A picture pasted or imported that is larger than the slide, or of many
colors, comes in through the PICTURE box (editor/files.py, `bring_in`;
pixels/incoming.py; editor/pickers/photo.py): at the size chosen (fit, 1/N
or fill), as a bitmap in its own colors if it has few, or as a photo whose
colors are chosen if it has many or is blended. A picture that fits, of
few colors, comes in as it is. Slow work shows the progress box
(editor/working.py). (A photo's colors: test_photo.py.)"""

import threading

import pytest

from pixeldeck.doc.objects import Bitmap, Photo
from pixeldeck.editor import working
from pixeldeck.editor.pickers.photo import COLORS, ROWS
from pixeldeck.pixels import png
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


def box(d):
    return d.app.stack.top


def name(d):
    return type(box(d)).__name__


def shown(d):
    """What is on the slide now that is not on the sample slide: the picture, preview and all."""
    return d.session.view.slides[d.session.slide_no].objects[-1]


def colors(img):
    return {img.data[i:i + 4] for i in range(0, len(img.data), 4)}


# -- as it is --------------------------------------------------------------------------------------
def test_a_picture_that_fits_of_few_colors_comes_in_as_it_is_with_no_box():
    img = screenshot(120, 80)
    d = pasted(img)
    pic = d.session.selected()[0]
    assert name(d) == "Editor" and isinstance(pic, Bitmap) and pic.image().data == img.data


def test_pixel_art_that_fits_keeps_its_blocks():
    img = enlarged(screenshot(30, 20), 4)                 # 120x80: it fits, so nothing is looked for
    pic = pasted(img).session.selected()[0]
    assert (pic.w, pic.h) == (120, 80)


def test_pixel_art_larger_than_the_slide_comes_in_at_its_own_size_with_no_box():
    small = screenshot(80, 45)
    d = pasted(enlarged(small, 8))                         # 640x360
    pic = d.session.selected()[0]
    assert name(d) == "Editor" and isinstance(pic, Bitmap) and pic.image().data == small.data


# -- larger than the slide, of few colors ------------------------------------------------------------
def test_a_large_picture_of_few_colors_comes_in_fitted_in_its_own_colors_as_a_bitmap():
    img = screenshot(700, 300)
    d = pasted(img)
    b = box(d)
    assert name(d) == "PhotoBox" and b.title == "PICTURE"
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
    assert name(d) == "Editor" and kept == pic and d.session.tool == "select"
    d.key("Ctrl+z")
    assert not [o for o in d.session.slide.objects if o.id == kept.id]      # one undo step


def test_the_size_row_steps_through_fit_one_nth_and_fill_and_fill_says_what_it_trims():
    d = pasted(screenshot(700, 300))
    d.key("Right")
    assert (shown(d).w, shown(d).h) == (233, 100) and box(d).chosen()[3] == 1
    d.key("Right")
    assert (shown(d).w, shown(d).h, shown(d).x, shown(d).y) == (320, 180, 0, 0)
    assert box(d).below_text() == "fill: sides trimmed"
    d.key("Right")                                         # no further
    assert box(d).chosen()[3] == 2
    d.key("Left", "Left", "Left")
    assert box(d).chosen()[3] == 0
    d.app.frame()
    plus = box(d).cells[("size", 1)]
    d.click(plus[0] + 3, plus[1] + 4)
    assert box(d).chosen()[3] == 1


def test_a_size_the_same_as_one_before_it_is_not_offered_twice():
    d = pasted(screenshot(640, 360))                       # fit, 1/2 and fill are all 320x180
    assert [s.text() for s in box(d).sizes] == ["fit 320x180"] and box(d).is_gray("size")
    assert box(d).row == ROWS.index("blend")               # the first row that applies


def test_blend_averages_it_and_the_colors_rows_then_apply_and_it_comes_in_as_a_photo():
    img = screenshot(700, 300)
    d = pasted(img)
    d.key("l")                                             # Blend's letter: to its row
    assert box(d).row == ROWS.index("blend")
    d.key("Space")
    b = box(d)
    assert b.chosen()[4] is True and not b.is_gray("bits") and b.below_text() == "all colors"
    pic = shown(d)
    assert isinstance(pic, Photo) and pic.bits == FULL and colors(pic.shown_pixels()) - colors(img)   # blended
    d.key("4")
    assert shown(d).bits == 4 and box(d).row == COLORS
    d.key("Enter")
    assert isinstance(d.session.selected()[0], Photo) and d.session.selected()[0].bits == 4


def test_digits_and_auto_do_nothing_while_the_colors_rows_do_not_apply():
    d = pasted(screenshot(700, 300))
    d.key("4", "a", "+")
    assert box(d).chosen()[:3] == (FULL, False, True) and isinstance(shown(d), Bitmap)


def test_esc_takes_the_picture_away():
    d = pasted(screenshot(700, 300))
    deck = d.session.deck
    d.key("Right", "Esc")
    assert d.session.deck == deck and d.session.preview is None and name(d) == "Editor"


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
    assert box(d).facts == "pasted 700x300, 5 colors"     # clear is no color
    pic = shown(d).image()
    left = {pic.pixel(x, y) for x in range(150) for y in range(pic.h)}
    right = {pic.pixel(x, y) for x in range(170, pic.w) for y in range(pic.h)}
    assert left == {(0, 0, 0, 0)} and all(c[3] == 255 for c in right)


# -- larger than the slide, of many colors --------------------------------------------------------------
def test_a_large_picture_of_many_colors_comes_in_as_a_photo_in_every_color_averaged():
    d = pasted(gradient(800, 600))
    b = box(d)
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
    assert box(d).chosen()[0] == AUTO and box(d).below_text() == "auto: 4 colors"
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
    b = box(d)
    assert b.facts == "pasted 400x300, transparent" and all(b.is_gray(r) for r in ("blend", "bits", "gray", "dither"))
    assert b.below_text() == "all colors, transparency kept"
    pic = shown(d)
    assert isinstance(pic, Bitmap) and any(0 < c[3] < 255 for c in colors(pic.image()))


def test_a_picture_that_fits_of_many_colors_opens_the_box_for_its_colors_alone():
    d = pasted(gradient(200, 100))
    assert name(d) == "PhotoBox" and box(d).is_gray("size") and box(d).row == COLORS
    assert box(d).sizes[0].text() == "200x100"


# -- a picture that cannot be read ---------------------------------------------------------------------
def test_a_picture_that_starts_as_a_png_but_cannot_be_read_pastes_the_text_instead():
    d = Driver().open_sample(4)
    good = png.write_rgba(screenshot(10, 10))
    d.platform.clipboard_png = good[:40]                   # its header, and then nothing
    d.platform.clipboard_text = "hello"
    d.key("Ctrl+v")
    assert d.session.selected()[0].KIND == "TEXT"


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
    w = box(d)
    assert name(d) == "Working" and not w.shows(d.app.now)
    d.app.frame()
    assert w.box == (0, 0, 0, 0)                           # not yet: quick work shows nothing
    d.at(1000 + working.SHOW_AFTER)
    d.app.frame()
    assert w.shows(d.app.now) and w.box[2] > 0 and w.job.done == pytest.approx(0.4)
    d.key("4", "Enter")                                    # the keys wait meanwhile
    assert box(d) is w
    go.set()
    wait_for(w.job)
    d.at(1400)
    assert name(d) == "PhotoBox" and isinstance(shown(d), Bitmap)


def test_esc_in_the_progress_box_stops_the_work_and_adds_nothing(monkeypatch):
    d, go, run = slow_paste(screenshot(700, 300))
    monkeypatch.setattr(working.Job, "run", run)
    deck = d.session.deck
    d.at(1000).key("Ctrl+v").at(1500)
    w = box(d)
    d.key("Esc")
    go.set()
    wait_for(w.job)
    d.at(1600)
    assert name(d) == "Editor" and d.session.deck == deck and d.session.preview is None
