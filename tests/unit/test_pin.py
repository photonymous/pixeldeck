"""A picture's walls and where its pixels are, are two things
(doc/objects/rotatable.py): a canvas grown or shrunk never moves a pixel
it had, at any stretch, mirror and angle, on the slide or in the view it
is drawn in; and Untransform reverts it to its own size and rotation, on whole pixels,
where that view shows it."""

import random
from dataclasses import replace
from fractions import Fraction

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Bitmap, raster_of
from pixeldeck.doc.objects.rotatable import upright_at
from pixeldeck.editor.tools.pencil import shown_as_before
from pixeldeck.pixels.resample import taps_at
from pixeldeck.pixels.surface import Image, Surface, nearest_indices

pytestmark = pytest.mark.commit

SW, SH = 12, 8
BLUE = b"\x00\x00\xff\xff"


def picture(kw=1.0, kh=1.0, angle=0, flip=False, interp="nearest", seed=1):
    rnd = random.Random(seed)
    data = bytes(b for _ in range(SW * SH) for b in (rnd.randrange(1, 256), rnd.randrange(256), 0, 255))
    pic = Bitmap.from_image(Image(SW, SH, data), 120, 70, 1)
    return replace(pic, w=round(SW * kw), h=round(SH * kh), angle=angle, flip=flip, interp=interp)


def drawn(obj) -> dict:
    s = Surface(400, 260, (0, 0, 0))
    raster_of(obj, 0).apply(s)
    return {(x, y): tuple(s.get(x, y)) for y in range(260) for x in range(400) if tuple(s.get(x, y)) != (0, 0, 0)}


def grown(kept, step):
    """`kept` after one stroke past an edge of the view it is drawn in
    (or a wall dragged in, cutting what the right edge grew)."""
    up = kept.upright()
    if step == "shrink":
        new = up.on_canvas((up.x, up.y, up.src_w - 1, up.src_h))
    else:
        pt = {"right": (up.x + up.src_w, up.y + 3), "left": (up.x - 1, up.y + 3), "top": (up.x + 4, up.y - 1),
              "bottom": (up.x + 4, up.y + up.src_h), "corner": (up.x - 2, up.y - 2)}[step]
        new = up.with_pixels({pt: BLUE})
    return shown_as_before(new, kept)


def unmoved(before: dict, after: dict, smooth: bool) -> list:
    """The pixels of `before` that `after` changed (not counting what was
    drawn, nor, for a smooth picture, its blended edge)."""
    def inside(p):
        return all((p[0] + i, p[1] + j) in before for i in range(-8, 9) for j in range(-8, 9))
    return [p for p, c in before.items() if after.get(p) != c and (not smooth or inside(p))
            and not (after.get(p, (0, 0, 0))[2] > 0 and after.get(p, (0, 0, 0))[0] == 0)]


STRETCHES = [(1, 1), (2, 2), (3, 3), (2, 3), (2.5, 2.5), (0.5, 0.5)]
ANGLES = [0, 90, 180, 270, 30, 45, 17]
QUICK = [((2, 2), 90, False, "nearest"), ((2.5, 2.5), 0, False, "nearest"), ((3, 3), 45, True, "nearest"),
         ((2, 3), 270, False, "linear"), ((1, 1), 30, False, "nearest")]
EVERY = [(k, a, f, i) for k in STRETCHES for i in ("nearest", "linear") for a in ANGLES for f in (False, True)]


def check_growth(k, angle, flip, interp, first_grown):
    shown = picture(*k, angle=angle, flip=flip, interp=interp)
    if first_grown:                                    # already grown once: pinned from the start
        shown = grown(shown, "corner")
    before = drawn(shown)
    kept = shown
    for step in ("right", "left", "top", "bottom", "corner", "shrink"):
        kept = grown(kept, step)
    assert kept.pinned() or (k, angle, flip) == ((1, 1), 0, False)     # pixel for pixel and upright: none needed
    assert unmoved(before, drawn(kept), interp == "linear") == []


@pytest.mark.parametrize("k,angle,flip,interp", QUICK)
@pytest.mark.parametrize("first_grown", [False, True])
def test_a_canvas_grown_and_shrunk_never_moves_a_pixel_the_picture_had(k, angle, flip, interp, first_grown):
    check_growth(k, angle, flip, interp, first_grown)


@pytest.mark.full
@pytest.mark.parametrize("k,angle,flip,interp", EVERY)
def test_at_every_stretch_angle_mirror_and_way_of_resizing_too(k, angle, flip, interp):
    check_growth(k, angle, flip, interp, False)
    check_growth(k, angle, flip, interp, True)


@pytest.mark.parametrize("angle", [0, 90, 30])
def test_the_view_drawn_in_depends_on_where_the_pixels_are_not_on_the_walls(angle):
    """Grown, the view moves by exactly what it grew by on the left and top,
    so every pixel stays where it was; undone (the picture as it was kept
    before), it is back where it was."""
    shown = picture(2, 2, angle=angle)
    at = upright_at(shown)
    left = grown(shown, "left")
    assert upright_at(left) == (at[0] - 1, at[1])
    corner = grown(left, "corner")
    assert upright_at(corner) == (at[0] - 3, at[1] - 2)
    assert upright_at(grown(corner, "right")) == upright_at(corner)
    assert upright_at(shown) == at


def test_a_pin_is_saved_and_read_back_exactly_fractions_too():
    pic = grown(grown(picture(37 / 12, 2.5, angle=90), "left"), "top")
    assert pic.pinned() and any(isinstance(n, Fraction) and n.denominator not in (1, 2, 4) for n in pic.pin.numbers())
    deck = Deck((Slide((pic,)),))
    back = pdeck.loads(pdeck.dumps(deck, "/tmp"), "/tmp").slides[0].objects[0]
    assert back == pic and drawn(back) == drawn(pic)


@pytest.mark.parametrize("pin", [[1, 2], [0, 0, 0, 5, 1, 1], "1/0", [0, 0, "1/0", 5, 1, 1], [0, 0, 5, 5, "x", 1],
                                 [0, 0, 5, 5, float("nan"), 1], [0, 0, 5, 5, 10 ** 9, 1]])
def test_a_damaged_pin_is_a_damaged_deck(pin):
    deck = Deck((Slide((grown(picture(2, 2, angle=90), "left"),)),))
    data = pdeck.dumps(deck, "/tmp")
    import io
    import json
    import zipfile
    src = zipfile.ZipFile(io.BytesIO(data))
    doc = json.loads(src.read("deck.json"))
    doc["slides"][0]["objects"][0]["pin"] = pin
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for n in src.namelist():
            z.writestr(n, json.dumps(doc) if n == "deck.json" else src.read(n))
    with pytest.raises(pdeck.DeckError):
        pdeck.loads(out.getvalue(), "/tmp")


@pytest.mark.parametrize("k,angle,flip", [((2, 2), 90, True), ((2.5, 2.5), 0, False), ((3, 2), 30, False)])
def test_untransform_is_its_own_size_and_upright_on_whole_pixels_where_the_view_drawn_in_shows_it(k, angle, flip):
    pic = grown(grown(picture(*k, angle=angle, flip=flip), "left"), "corner")
    view = pic.upright()
    plain = pic.original()
    assert (plain.angle, plain.flip, plain.pin) == (0, False, None)
    assert (plain.x, plain.y, plain.w, plain.h) == (view.x, view.y, plain.src_w, plain.src_h)
    assert drawn(plain) == drawn(view) and plain.rgba == pic.rgba


def test_resizing_takes_the_pixel_under_each_center_exactly_wherever_it_starts():
    """The source pixel under each new pixel's center, worked out exactly:
    the same columns whole multiples and fractions always took, and a
    start moved by whole pixels of the picture's own moves them by as many."""
    for src, dst in ((12, 24), (12, 36), (16, 32), (12, 6), (12, 4), (8, 8)):
        assert nearest_indices(src, dst) == [i * src // dst + (src // dst) // 2 if dst < src else i * src // dst
                                             for i in range(dst)]
    for src, size in ((12, Fraction(30)), (12, Fraction(37)), (5, Fraction(2))):
        first, base = taps_at(src, 0, size, "nearest")
        k = size / src
        for grow in (1, 2, 5):                 # grown on the left by whole pixels of its own
            f2, more = taps_at(src + grow, -grow * k, size + grow * k, "nearest")
            lined = {first + n: t[0][0] for n, t in enumerate(base)}
            assert all(more[x - f2][0][0] == i + grow for x, i in lined.items())
