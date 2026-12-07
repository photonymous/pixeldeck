"""The Pencil's straight line, shown while Shift is held and drawn by the
click (specification, section 6, "Straight lines in a bitmap")."""

import pytest

from pixeldeck.app.app import POINTER_IDLE_MS
from pixeldeck.pixels.events import FocusLost
from pixeldeck.ui.widgets import HELP

from devtools.driver import Driver

pytestmark = pytest.mark.commit


def stroked():
    """A Pencil stroke from (100, 50) to (110, 50), and the pointer at (130, 80)."""
    d = Driver()
    d.key("p").drag((100, 50), (110, 50)).move(130, 80)
    return d


def shown(d):
    ed = d.app.editor
    return ed.tool.line_preview(ed)


def test_holding_shift_shows_the_line_that_the_click_draws_and_draws_nothing_until_then():
    d = stroked()
    deck, plain = d.session.deck, d.app.frame()
    d.press("Shift")
    line = shown(d)
    assert line is not None and d.app.editor.status.hint() == [("Click", "draw line"), HELP]
    assert d.session.deck is deck and d.session.preview is None
    x, y = d.app.editor.view.pt(120, 65)                    # halfway along the line
    assert d.app.frame().get(x, y) != plain.get(x, y)
    d.click(130, 80, shift=True).let_go("Shift")
    assert d.session.slide.find(line.id) == line            # the click draws exactly what was shown
    d.key("Ctrl+z")
    assert d.session.slide.find(line.id) != line


def test_with_no_stroke_before_it_nothing_is_shown():
    d = Driver()
    d.key("p").move(130, 80).press("Shift")
    assert shown(d) is None


def test_the_line_is_hidden_with_a_button_held_after_an_arrow_key_and_after_the_keys_are_lost():
    d = stroked()
    d.press("Shift").down(130, 80, shift=True)
    assert shown(d) is None                                  # a button held: drawing
    d.up(130, 80).move(131, 80, shift=True)
    assert shown(d) is not None
    d.key("Left")                                            # Shift+Left pans: nothing is shown
    assert shown(d) is None
    d.move(132, 80, shift=True)
    assert shown(d) is not None                              # the mouse again
    d.app.handle(FocusLost())
    assert shown(d) is None
    d.move(133, 80, shift=True)
    assert shown(d) is not None                              # back, Shift still held
    d.let_go("Shift")
    assert shown(d) is None


def test_the_pointer_stays_while_shift_is_held():
    d = stroked()
    d.press("Shift")
    d.app.tick(d.app.now + 2 * POINTER_IDLE_MS)
    assert d.app.pointer_visible and shown(d) is not None
    d.let_go("Shift")
    d.app.tick(d.app.now + 2 * POINTER_IDLE_MS)
    assert not d.app.pointer_visible
