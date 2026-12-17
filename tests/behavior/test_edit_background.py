"""Edit background, Fuse into background and Tile as background, from the
menu bar and from the right-click menus."""

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.background import ColorBg, ImageBg
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Bitmap, Rect
from pixeldeck.doc.render import render_slide
from pixeldeck.doc.style import Style
from pixeldeck.editor import menus
from pixeldeck.pixels.surface import Image, Surface

from devtools.driver import Driver
from tests.behavior.test_boxes import center, screen_box

pytestmark = pytest.mark.commit

KEYS = {"Fuse into background": "k", "Tile as background": "a"}


def empty_spot(d):
    """A point of the slide that no object covers."""
    ed = d.app.editor
    return next((x, y) for y in range(20, 160, 4) for x in range(2, 300, 4)
                if ed.hit(*ed.view.to_slide(x, y)) is None)


def entry(d, name):
    return next(i for i in menus.bar_menu_items(d.app.editor, "Object") if i is not None and i.name == name)


def check_one_undo_step(d, before):
    after, selection = d.session.deck, d.session.selection
    d.key("Ctrl+z")
    assert d.session.deck == before
    d.key("Ctrl+y")
    assert d.session.deck == after and d.session.selection == selection


@pytest.mark.parametrize("how", ["menu bar", "right-click"])
def test_edit_background_selects_a_bitmap_below_every_object_in_one_undo_step(how):
    d = Driver().open_sample(4)
    before, tool = d.session.deck, d.app.editor.tool
    if how == "menu bar":
        d.key("Alt+s", "b", "e")
    else:
        d.right_click(*empty_spot(d)).open_at("Edit background")
    s = d.session.slide
    bitmap = s.objects[0]
    assert isinstance(bitmap, Bitmap) and d.session.selection == {bitmap.id} and s.background == ColorBg()
    assert s.objects[1:] == before.slides[4].objects and d.app.editor.tool is tool
    assert render_slide(s).to_bytes() == render_slide(before.slides[4]).to_bytes()
    check_one_undo_step(d, before)


@pytest.mark.parametrize("label", KEYS)
@pytest.mark.parametrize("how", ["menu bar", "right-click"])
def test_the_object_commands_replace_the_background_in_one_undo_step(how, label):
    d = Driver().open_sample(4)
    before, circle = d.session.deck, d.obj("circle")
    if how == "menu bar":
        d.click_on("circle").key("Alt+o", KEYS[label])
    else:
        d.right_click(*center(screen_box(d, "circle"))).open_at(label)
    s = d.session.slide
    assert isinstance(s.background, ImageBg) and s.find(circle.id) is None and not d.session.selection
    assert len(s.objects) == len(before.slides[4].objects) - 1
    check_one_undo_step(d, before)


def test_the_object_commands_are_gray_with_nothing_or_only_the_title_selected():
    d = Driver().open_sample(4)
    title = d.session.slide.title_id
    for selection, gray in (((), True), ((title,), True), ((title, d.ids("circle")[0]), False)):
        d.session.select(selection)
        for name in ("obj.to_background", "obj.tile_background"):
            assert entry(d, name).disabled == gray, (selection, name)
    d.session.select((title,))
    offered = {i.name for i in menus.object_context_items(d.app.editor, d.session.selected()) if i is not None}
    assert "obj.merge" in offered and not offered & {"obj.to_background", "obj.tile_background"}


def test_the_background_can_be_drawn_on_with_the_pencil_and_fused_again():
    d = Driver().open_sample(4)
    spot = empty_spot(d)
    at = d.app.editor.view.to_slide(*spot)
    objects = d.session.slide.objects
    before = render_slide(d.session.slide)
    d.key("Alt+s", "b", "e", "p").click(*spot)
    drawn = render_slide(d.session.slide)
    assert drawn.get(*at) != before.get(*at)
    d.key("Alt+o", "k")                                  # while the Pencil tool still draws in the bitmap
    assert d.session.slide.objects == objects and isinstance(d.session.slide.background, ImageBg)
    assert render_slide(d.session.slide).to_bytes() == drawn.to_bytes()


def test_a_deck_with_a_fused_and_a_tiled_background_is_the_same_after_it_is_saved_and_opened():
    d = Driver().open_sample(4)
    d.click_on("circle").key("Alt+o", "k")
    fused = d.session.slide.background
    d.key("PgDn", "PgDn")
    d.session.select(d.ids("slime1"))
    d.key("Alt+o", "a")
    tiled = d.session.slide.background
    assert isinstance(fused, ImageBg) and isinstance(tiled, ImageBg)
    again = pdeck.loads(pdeck.dumps(d.session.deck))
    assert (again.slides[4].background, again.slides[6].background) == (fused, tiled)
    for old, new in zip(d.session.deck.slides, again.slides):
        assert render_slide(old).to_bytes() == render_slide(new).to_bytes()


# -- Tools > Tiled, with the repeats as the slide will show them -----------------------------------
GREEN, RED = (0, 200, 0, 255), (220, 0, 0, 255)


def tile_drawn_in(*above):
    """A green 20x10 bitmap at (100, 50), drawn in with the Pencil tool and
    Tiled on, below the objects `above`."""
    tile = Bitmap.from_image(Image(20, 10, bytes(GREEN) * 200), 100, 50, 1)
    d = Driver().open(Deck((Slide((tile,) + above),)))
    d.session.select({1})
    d.key("Alt+t", "e", "Alt")
    assert d.app.editor.tiled
    d.session.style = Style(ink=RED)
    return d


def on_slide(d, x, y):
    """The color at slide pixel (x, y), before the marks."""
    d.frame()
    c = Surface()
    d.app.editor.draw_slide(c)
    return d.app.editor.under.get(x, y)


def test_the_repeats_have_the_bitmaps_own_colors_and_cover_the_slide():
    d = tile_drawn_in()
    for x, y in ((105, 55), (5, 5), (315, 175), (2, 100), (200, 50)):
        assert on_slide(d, x, y) == GREEN[:3]


def test_the_repeats_show_a_stroke_before_the_mouse_button_is_released():
    d = tile_drawn_in()
    d.drag((104, 53), (110, 53), release=False)
    for dx, dy in ((0, 0), (20, 0), (-100, -50), (200, 120)):
        assert on_slide(d, 107 + dx, 53 + dy) == RED[:3]
        assert on_slide(d, 107 + dx, 57 + dy) == GREEN[:3]


def test_the_repeats_are_below_the_objects_that_are_above_the_bitmap():
    d = tile_drawn_in(Rect(200, 100, 30, 30, Style(ink=RED, fill=RED), 2))
    assert on_slide(d, 215, 115) == RED[:3] and on_slide(d, 190, 115) == GREEN[:3]


def test_ctrl_click_on_a_repeat_takes_the_color_that_it_shows():
    d = tile_drawn_in()
    d.down(205, 125, ctrl=True).up(205, 125)
    assert d.session.drawing_color(1)[:3] == GREEN[:3]


def test_a_tile_can_be_edited_again_where_it_was_drawn():
    d = tile_drawn_in()
    d.key("Esc")
    before = d.session.slide.objects
    d.key("Alt+o", "a")
    tiled = d.session.slide
    d.key("Alt+s", "b", "e")
    assert [(o.box(), o.rgba) for o in d.session.slide.objects] == [(o.box(), o.rgba) for o in before]
    d.key("Alt+o", "a")
    assert d.session.slide == tiled


def test_edit_background_turns_tiled_on_for_a_tile_and_the_slide_looks_the_same():
    d = tile_drawn_in()
    d.key("Esc", "Alt+o", "a")
    tiled = d.session.deck
    ed = d.app.editor
    d.key("Alt+s", "b", "e")
    assert ed.tiled and d.session.tool == "pencil"
    for x, y in ((105, 55), (5, 5), (315, 175)):
        assert on_slide(d, x, y) == GREEN[:3]
    d.session.style = Style(ink=RED)
    d.drag((118, 53), (123, 53))                         # across the right edge of the tile
    assert on_slide(d, 101, 53) == on_slide(d, 201, 103) == RED[:3]
    d.key("Ctrl+z", "Ctrl+z")                            # the stroke, then Edit background
    assert d.session.deck == tiled and not ed.tiled and ed.sketching is None
    d.key("Ctrl+y", "Ctrl+y")
    assert on_slide(d, 101, 53) == RED[:3]


def test_edit_background_leaves_tiled_off_for_a_background_that_does_not_repeat():
    d = Driver().open_sample(4)
    d.click_on("circle").key("Alt+o", "k", "Alt+s", "b", "e")
    assert not d.app.editor.tiled and d.app.editor.tiled_id is None and d.session.tool == "select"


def test_edit_background_keeps_the_floodfill_tool_for_a_tile():
    other = Bitmap.from_image(Image(8, 8, bytes(RED) * 64), 200, 100, 2)
    d = tile_drawn_in(other)
    d.key("Esc", "Alt+o", "a")
    d.session.select({2})                                # Floodfill needs a selected bitmap
    d.key("f", "Alt+s", "b", "e")
    ed = d.app.editor
    assert ed.tiled and d.session.tool == "fill" and ed.sketching.id == d.session.slide.objects[0].id
    assert on_slide(d, 5, 5) == GREEN[:3]


def test_edit_background_returns_to_1x_from_the_50_percent_view_for_a_tile():
    d = tile_drawn_in()
    d.key("Esc", "Alt+o", "a")
    d.app.editor.halfview.enter()
    d.frame()
    d.key("Alt+s", "b", "e")
    d.move(20, 20)
    assert not d.app.editor.view.half and d.app.editor.tiled and d.session.tool == "pencil"
