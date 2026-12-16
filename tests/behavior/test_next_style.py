"""The style of the next object: what changes it, and what leaves it as it
was. Only a style that the user chooses carries over to the next object."""

import pytest

from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Rect, Text
from pixeldeck.doc.style import Style

from devtools.driver import Driver

RED = (255, 0, 0, 255)
DASHED = Style(width=4, dash=(4, 3), fill=RED)


def on_slide(*objects) -> Driver:
    d = Driver()
    d.open(Deck((Slide(objects),)), 0)
    return d


def test_a_text_object_that_is_only_opened_leaves_the_next_text_object_as_it_was():
    d = on_slide(Text(20, 20, "HELLO", "lcd", 3, 3, Style(), 1, line_gap=5))
    before = d.session.next_style()
    d.session.select({1})
    d.key("Enter")
    assert d.app.editor.typing is not None
    d.type("A").key("Esc")
    assert d.session.slide.find(1).text == "HELLOA" and d.session.next_style() == before


def test_resizing_a_shape_leaves_the_next_shape_as_it_was():
    d = on_slide(Rect(20, 20, 60, 40, DASHED, 1))
    before = d.session.next_style()
    d.session.select({1})
    d.drag((79, 40), (95, 40))
    assert d.session.slide.find(1).box() != (20, 20, 60, 40) and d.session.next_style() == before


def restyled() -> Driver:
    """A rectangle whose outline was made 4 pixels wide in the Outline box."""
    d = on_slide(Rect(20, 20, 60, 40, Style(), 1))
    d.session.select({1})
    d.app.editor.objects.pick_outline()
    d.app.stack.top.set(width=4)
    return d.key("Enter")


def test_undo_and_redo_of_a_style_change_bring_the_next_objects_style_along():
    d = restyled()
    assert d.session.slide.find(1).style.width == d.session.style.width == 4
    d.key("Ctrl+z")
    assert d.session.slide.find(1).style.width == d.session.style.width == 1
    d.key("Ctrl+y")
    assert d.session.slide.find(1).style.width == d.session.style.width == 4


def test_undo_leaves_a_style_that_was_chosen_after_the_step():
    d = restyled()
    d.session.style = d.session.style.with_(width=6)
    d.key("Ctrl+z")
    assert d.session.slide.find(1).style.width == 1 and d.session.style.width == 6


def test_undo_restores_the_scale_of_the_next_text_object():
    d = on_slide(Text(20, 20, "HELLO", "lcd", 1, 1, Style(), 1))
    d.session.select({1})
    d.key("Ctrl+Shift+Right")
    assert d.session.slide.find(1).sx == d.session.sx == 2
    d.key("Ctrl+z")
    assert d.session.slide.find(1).sx == d.session.sx == 1
    d.key("Enter", "Ctrl+Shift+Right", "Esc")                  # the same while it is typed in
    assert d.session.slide.find(1).sx == d.session.sx == 2
    d.key("Ctrl+z")
    assert d.session.slide.find(1).sx == d.session.sx == 1


@pytest.mark.parametrize("how", ["new", "open"])
def test_a_new_or_opened_deck_starts_with_the_default_style(how):
    d = Driver()
    fresh = d.session.next_style()
    d.session.style, d.session.font, d.session.sx, d.session.line_gap = DASHED, "lcd", 3, 2
    if how == "new":
        d.key("Ctrl+n")
    else:
        d.open(Deck((Slide(),)), 0)
    assert d.session.next_style() == fresh


def test_a_kept_open_chooser_stays_on_the_color_the_user_selected():
    d = on_slide(Rect(20, 20, 60, 40, DASHED, 1), Rect(120, 20, 60, 40, DASHED, 2))
    d.session.select({1})
    d.key("c")
    p = d.opened()
    assert p.which == 0                                        # the outline
    d.key("k", "i", "Enter")
    d.session.select({2})
    d.move(10, 170)
    d.frame()
    assert p.kept and p.target.of[2] == {2} and p.which == 1   # the interior, for the other rectangle too


def test_undo_of_a_color_chosen_for_an_object_restores_the_drawing_color():
    d = on_slide(Rect(20, 20, 60, 40, Style(), 1))
    before = d.session.style.ink
    d.session.select({1})
    d.key("c", "#").type("102030").key("Enter", "Enter")
    assert d.session.slide.find(1).style.ink == d.session.style.ink == (16, 32, 48, 255)
    d.key("Ctrl+z")
    assert d.session.slide.find(1).style.ink == d.session.style.ink == before
