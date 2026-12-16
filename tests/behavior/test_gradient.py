"""Gradients: the new form (evenly spaced colors, bands, an angle, dithered
or not, smooth or not), as a slide background and as the interior of a
rectangle, circle or closed polygon."""

from __future__ import annotations

from dataclasses import replace

from pixeldeck.doc import pdeck
from pixeldeck.doc.background import GradientBg
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Rect
from pixeldeck.doc.render import render_slide
from pixeldeck.doc.style import Style
from pixeldeck.editor.pickers.gradient import GradientPicker
from pixeldeck.pixels.patterns import Gradient, Ramp
from pixeldeck.pixels.surface import Surface

from devtools.driver import Driver
from tests.decks import deck_json

RED, BLUE = (200, 0, 0, 255), (0, 0, 200, 255)


def drawn(obj) -> Surface:
    s = Surface(320, 180)
    obj.raster().apply(s)
    return s


# -- drawing ----------------------------------------------------------------------------------
def test_a_gradient_pointing_down_draws_as_the_old_top_to_bottom_gradient():
    new = Ramp((RED, BLUE), 5, 270).across(0, 0, 320, 180)
    old = Gradient(((0, RED), (179, BLUE)), 5)
    assert all(new.at(x, y) == old.at(x, y) for y in range(180) for x in range(0, 320, 7))


def test_the_first_color_is_at_the_edge_it_points_away_from_and_the_last_at_the_edge_it_points_to():
    for angle, first, last in ((0, (0, 5), (319, 5)), (90, (5, 179), (5, 0)), (180, (319, 5), (0, 5)),
                               (270, (5, 0), (5, 179))):
        paint = Ramp((RED, BLUE), 5, angle).across(0, 0, 320, 180)
        assert (paint.at(*first), paint.at(*last)) == (RED, BLUE), angle


def test_a_gradient_of_a_single_color_draws_as_that_color_and_the_box_keeps_a_single_color():
    green = (20, 160, 60, 255)
    for smooth in (False, True):
        for dither in (False, True):
            ramp = Ramp((green,), 5, 30, smooth, dither)
            rect = Rect(40, 30, 50, 40, Style(ink=None, gradient=ramp), 1)
            back = pdeck.loads(pdeck.dumps(Deck((Slide((rect,), GradientBg(ramp=ramp)),))))
            s = render_slide(back.slides[0])
            assert {s.get(x, y) for y in range(0, 180, 3) for x in range(0, 320, 3)} == {green[:3]}
            paint = ramp.across(0, 0, 320, 180)
            assert paint.row_bytes(7, 0, 320) == bytes(green[:3]) * 320 and paint.at(9, 9) == green
    d = Driver()                                               # the box's colors removed down to one
    d.key("Alt+s", "b", "g").key("r", times=10).key("s", "Space")
    d.app.frame()
    assert d.top.ramp().colors == ((0, 0, 0, 255),) and d.top.ramp().smooth and d.top.ramp().dither
    d.key("Enter")
    d.app.frame()
    assert d.top_name == "Editor" and d.session.slide.background.ramp.colors == ((0, 0, 0, 255),)


def test_a_smooth_gradient_without_dither_blends_the_colors_pixel_by_pixel():
    paint = Ramp(((0, 0, 0), (200, 100, 0)), 5, 0, smooth=True, dither=False).across(0, 0, 101, 1)
    assert [paint.at(x, 0) for x in (0, 50, 100)] == [(0, 0, 0, 255), (100, 50, 0, 255), (200, 100, 0, 255)]
    assert paint.row_bytes(0, 0, 101) == b"".join(bytes(paint.at(x, 0)[:3]) for x in range(101))


def test_a_rows_bytes_match_its_pixels_at_any_angle_in_every_look():
    for angle in (0, 45, 90, 165, 270, 300):
        for smooth in (False, True):
            for dither in (False, True):
                paint = Ramp((RED, (0, 200, 0), BLUE), 3, angle, smooth, dither).across(10, 10, 60, 40)
                for y in (10, 31, 49):
                    assert paint.row_bytes(y, 10, 70) == b"".join(bytes(paint.at(x, y)[:3]) for x in range(10, 70))


def test_flat_bands_are_solid_blends_of_the_two_colors():
    paint = Ramp(((0, 0, 0), (200, 100, 0)), 4, 0, dither=False).across(0, 0, 100, 4)
    shades = sorted({paint.at(x, y) for x in range(100) for y in range(4)})
    assert shades == [(0, 0, 0, 255), (50, 25, 0, 255), (100, 50, 0, 255), (150, 75, 0, 255), (200, 100, 0, 255)]
    assert all(paint.at(x, 0) == paint.at(x, 3) for x in range(100))       # no dither pattern


def test_floyd_steinberg_uses_only_the_gradients_colors_in_proportion_without_steps():
    paint = Ramp((RED, BLUE), 5, 0, True, True).across(0, 0, 100, 40)
    pixels = [[paint.at(x, y) for x in range(100)] for y in range(40)]
    assert {p for row in pixels for p in row} == {RED, BLUE}
    share = [sum(row[x] == BLUE for row in pixels) / 40 for x in range(100)]
    assert share[2] < 0.15 and share[97] > 0.85 and 0.3 < sum(share[45:55]) / 10 < 0.7


def test_an_interior_gradient_spans_the_shape_edge_to_edge():
    rect = Rect(100, 50, 40, 30, Style(ink=None, fill=RED, gradient=Ramp((RED, BLUE), 4, 270)))
    s = drawn(rect)
    assert s.get(110, 50) == RED[:3] and s.get(110, 79) == BLUE[:3]


# -- the Gradient box for interiors ---------------------------------------------------------------
def interior_box(d) -> GradientPicker:
    d.key("Alt+o", "n", "g")
    p = d.app.stack.top
    assert isinstance(p, GradientPicker)
    return p


def test_interior_gradient_sets_a_gradient_on_the_selected_shape_as_one_step():
    d = Driver().open_sample(4)
    before = d.obj("rect")
    d.click_on("rect")
    p = interior_box(d)
    assert p.colors[0] == before.style.fill
    d.key("Down", "Right")                                     # the second color: a swatch color
    d.key("End", "Right", "Space", "Enter")                    # Smooth checked
    st = d.obj("rect").style
    assert st.gradient is not None and st.gradient.smooth and st.fill == st.gradient.colors[0]
    d.key("Ctrl+z")
    assert d.obj("rect") == before


def test_the_slide_shows_the_gradient_as_soon_as_the_box_opens():
    d = Driver().open_sample(4)
    before = d.obj("rect")
    d.click_on("rect")
    interior_box(d)
    shown = d.session.slide.find(before.id).style.gradient
    assert shown is not None and d.obj("rect") == before          # shown, not kept yet
    d.key("Esc")
    assert d.session.slide.find(before.id) == before
    d.key("Alt+s", "b", "g")                                       # a background of one color
    assert d.session.slide.background.TYPE == "gradient"
    d.key("Esc")
    assert d.session.slide.background.TYPE == "color"


def test_color_or_dither_replace_an_interior_gradient():
    d = Driver().open_sample(4).click_on("rect")
    interior_box(d)
    d.key("Enter")
    assert d.obj("rect").style.gradient is not None
    d.key("Alt+o", "n", "d", "Right", "Enter")                 # Dither...
    assert d.obj("rect").style.gradient is None
    interior_box(d)
    d.key("Enter")
    d.key("Alt+o", "n", "c", "Tab", "Tab", "Tab", "Down", "Enter")   # Color...: a new interior color
    assert d.obj("rect").style.gradient is None
    assert d.obj("rect").style.pattern == "solid"                  # the dither from before the gradient is gone too


def test_an_outline_change_keeps_an_interior_gradient():
    d = Driver().open_sample(4).click_on("rect")
    interior_box(d)
    d.key("Enter")
    ramp = d.obj("rect").style.gradient
    d.key("Alt+o", "l", "Right", "Enter")                      # a wider outline
    assert d.obj("rect").style.gradient == ramp


def test_with_a_drawing_tool_the_box_sets_the_gradient_of_the_next_shape():
    d = Driver().key("r")
    interior_box(d)
    d.key("End", "Up", "Right", "Enter")                       # Angle 285
    assert not d.session.slide.objects
    d.drag((20, 20), (60, 50))
    ramp = d.session.slide.objects[0].style.gradient
    assert ramp is not None and ramp.angle == 285


def test_the_next_shape_takes_the_gradient_of_the_last_shape_styled():
    d = Driver().open_sample(4).click_on("rect")
    interior_box(d)
    d.key("Enter")
    ramp = d.obj("rect").style.gradient
    d.key("Esc", "r").drag((10, 150), (30, 170))
    assert d.session.slide.objects[-1].style.gradient == ramp


def test_rotating_or_flipping_a_shape_rotates_or_flips_its_gradient():
    d = Driver().open_sample(4).click_on("rect")
    interior_box(d)
    d.key("End", "Up", "Right", "Enter")                       # 285: down and a little right
    angle = lambda: d.session.selected()[0].style.gradient.angle
    d.key("Ctrl+r")                                            # rotated clockwise by 90 degrees
    assert angle() == 195
    d.key("Ctrl+l", "Ctrl+l")
    assert angle() == 15
    d.key("Ctrl+r", "Alt+o", "r", "h")                         # Flip horizontal: 285 to 255
    assert angle() == 255
    d.key("Alt+o", "r", "v")                                   # Flip vertical: 255 to 105
    assert angle() == 105


def test_a_rotated_polygon_keeps_its_gradient_through_resizing():
    d = Driver().open_sample(4)
    poly = next(o for o in d.session.slide.objects if o.TYPE == "polygon")
    ramp = Ramp((RED, BLUE), 5, 270)
    rotated = replace(poly, style=poly.style.with_(fill=RED, gradient=ramp)).rotated(30, *poly.pivot())
    assert rotated.style.gradient.angle == 240
    straight = rotated.straight()
    assert straight.style.gradient.angle == 270
    back = straight.rotated_back(rotated.angle, *rotated.about)
    assert back.style.gradient.angle == 240


def test_a_group_takes_the_gradient_in_its_shapes():
    d = Driver().open_sample(4)
    d.drag((183, 100), (312, 161)).key("Ctrl+g")                # three shapes, grouped
    interior_box(d)
    d.key("Enter")
    group = d.session.selected()[0]
    assert all(m.style.gradient is not None for m in group.members if m.TYPE in ("rect", "circle", "polygon"))


def test_an_interior_gradient_is_saved_and_read_back():
    d = Driver().open_sample(4).click_on("rect")
    interior_box(d)
    d.key("End", "Space", "Right", "Space", "Enter")           # Dither unchecked, Smooth checked
    data = pdeck.dumps(d.session.deck)
    assert pdeck.loads(data) == d.session.deck
    raw = deck_json(data)
    assert raw["format"] == pdeck.FORMAT >= 3
    styles = [o["style"] for s in raw["slides"] for o in s["objects"] if "style" in o]
    assert sum("gradient" in st for st in styles) == 1          # written only where it is set
    saved = [st["gradient"] for st in styles if "gradient" in st][0]
    assert saved["smooth"] is True and saved["dither"] is False


def test_a_new_background_gradient_is_saved_in_the_new_form_beside_the_old_form():
    old = GradientBg(((0, RED), (90, BLUE)), 5)
    new = GradientBg(ramp=Ramp((RED, BLUE), 6, 45))
    assert set(old.to_json()) == {"type", "stops", "bands"}
    assert set(new.to_json()) == {"type", "colors", "bands", "angle"}      # dithered and not smooth: neither written
    assert GradientBg.from_json(new.to_json(), None) == new and GradientBg.from_json(old.to_json(), None) == old
