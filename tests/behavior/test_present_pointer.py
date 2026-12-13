"""The pointer in present mode (specification, section 10): the ordinary
arrow while the mouse moves, hidden after POINTER_IDLE_MS without
movement, and hidden on entering present mode until the mouse moves."""

from pixeldeck.app.app import POINTER_IDLE_MS, present_card
from pixeldeck.ui import pointers

from devtools.driver import Driver


def arrow_over(d, x, y) -> bytes:
    """Present mode's frame with the arrow drawn at (x, y) by hand."""
    out = d.app.player.frame(d.app.now)
    pointers.draw(out, x, y, "arrow")
    return out.to_bytes()


def test_present_mode_starts_with_no_pointer_and_a_mouse_move_shows_the_arrow():
    d = Driver().open_sample(0).move(100, 100).key("F5")
    plain = d.app.player.frame(d.app.now).to_bytes()
    assert d.frame() == plain
    d.move(250, 120)
    assert d.frame() == arrow_over(d, 250, 120) != plain


def test_the_pointer_hides_after_the_idle_time_and_the_app_wakes_for_it():
    d = Driver().open_sample(0).key("F5").at(1000).move(250, 120)
    wake = d.app.next_wake()
    assert wake == POINTER_IDLE_MS                            # a still slide: the only reason to wake
    d.at(1000 + POINTER_IDLE_MS - 1)
    assert d.frame() == arrow_over(d, 250, 120)
    d.at(1000 + POINTER_IDLE_MS)
    assert d.frame() == d.app.player.frame(d.app.now).to_bytes()
    assert d.app.next_wake() is None
    d.move(251, 120)
    assert d.frame() == arrow_over(d, 251, 120)


def test_changing_slides_keeps_the_pointer_and_the_card_is_under_it():
    d = Driver().open_sample(0).key("F5").move(250, 120).key("Right")
    assert d.app.pointer_visible
    d.key("?")
    out = d.app.player.frame(d.app.now)
    present_card(out, frosted=True)
    pointers.draw(out, 250, 120, "arrow")
    assert d.frame() == out.to_bytes()


def test_the_pointer_is_the_arrow_whatever_tool_is_active():
    a = Driver().open_sample(0).key("F5").move(250, 120).frame()
    b = Driver().open_sample(0).key("p", "F5").move(250, 120).frame()
    c = Driver().open_sample(0)
    c.session.crosshairs = True                               # View > Crosshairs: not while presenting
    c = c.key("r", "F5").move(250, 120).frame()
    assert a == b == c
