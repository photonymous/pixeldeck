"""The pointer in present mode (specification, section 4): the laser dot
while the mouse moves, hidden after POINTER_IDLE_MS without movement, and
hidden on entering present mode until the mouse moves. The pointer over
the bars hides the same way (section 15). The PRESENTING hint (section
10) shows after an action that works only in the editor."""

from pixeldeck.app.app import (DRAG_START, POINTER_IDLE_MS, PRESENT_HINT_FADE_MS, PRESENT_HINT_MS, faded,
                               present_card, present_hint_line)
from pixeldeck.pixels.events import Leave, MouseDown, MouseUp
from pixeldeck.ui import pointers

from devtools.driver import Driver


def dot_over(d, x, y) -> bytes:
    """Present mode's frame with the laser dot drawn at (x, y) by hand."""
    out = d.app.player.frame(d.app.now)
    pointers.draw(out, x, y, "laser")
    return out.to_bytes()


def test_present_mode_starts_with_no_pointer_and_a_mouse_move_shows_the_laser_dot():
    d = Driver().open_sample(0).move(100, 100).key("F5")
    plain = d.app.player.frame(d.app.now).to_bytes()
    assert d.frame() == plain
    d.move(250, 120)
    assert d.frame() == dot_over(d, 250, 120) != plain


def test_the_pointer_hides_after_the_idle_time_and_the_app_wakes_for_it():
    d = Driver().open_sample(0).key("F5").at(1000).move(250, 120)
    wake = d.app.next_wake()
    assert wake == POINTER_IDLE_MS                            # a still slide: the only reason to wake
    d.at(1000 + POINTER_IDLE_MS - 1)
    assert d.frame() == dot_over(d, 250, 120)
    d.at(1000 + POINTER_IDLE_MS)
    assert d.frame() == d.app.player.frame(d.app.now).to_bytes()
    assert d.app.next_wake() is None
    d.move(252, 120)
    assert d.frame() == dot_over(d, 252, 120)


def test_changing_slides_keeps_the_pointer_and_the_card_is_under_it():
    d = Driver().open_sample(0).key("F5").move(250, 120).key("Right")
    assert d.app.pointer_visible
    d.key("?")
    out = d.app.player.frame(d.app.now)
    present_card(out, frosted=True)
    pointers.draw(out, 250, 120, "laser")
    assert d.frame() == out.to_bytes()


def test_the_pointer_is_the_laser_dot_whatever_tool_is_active():
    a = Driver().open_sample(0).key("F5").move(250, 120).frame()
    b = Driver().open_sample(0).key("p", "F5").move(250, 120).frame()
    c = Driver().open_sample(0)
    c.session.crosshairs = True                               # View > Crosshairs: not while presenting
    c = c.key("r", "F5").move(250, 120).frame()
    assert a == b == c


def test_the_laser_dot_is_red_in_the_middle_and_fades_to_nothing_at_its_edge():
    d = Driver().open_sample(0).key("F5").move(250, 120)
    plain = d.app.player.frame(d.app.now)
    out = d.app.frame()
    assert out.get(250, 120)[:3] == pointers.LASER                  # it covers its hot spot
    assert out.get(251, 120)[:3] == pointers.LASER
    edge = out.get(253, 120)[:3]
    assert edge != plain.get(253, 120)[:3] and edge != pointers.LASER
    assert all(out.get(250 + dx, 120 + dy) == plain.get(250 + dx, 120 + dy)
               for dx, dy in ((4, 0), (0, -4), (3, 3), (-3, -3)))


def test_the_pointer_over_the_bars_hides_after_the_idle_time_and_shows_the_laser_dot_while_presenting():
    d = Driver().open_sample(0).at(1000)
    d.app.handle(Leave(bars=True))
    assert d.app.bars_arrow_shows() and d.app.bars_pointer((0, 0, 0)) == pointers.arrow_over((0, 0, 0))
    assert d.app.next_wake() == POINTER_IDLE_MS
    d.at(1000 + POINTER_IDLE_MS)
    assert not d.app.bars_arrow_shows()
    d.app.handle(Leave(bars=True))                            # each movement over the bars shows it again
    assert d.app.bars_arrow_shows()
    d.app.handle(Leave())                                     # out of the window: nothing restarts the time
    d.at(1000 + 2 * POINTER_IDLE_MS)
    assert not d.app.bars_arrow_shows()
    d.key("F5")
    assert not d.app.bars_arrow_shows()                       # hidden on entering present mode
    d.app.handle(Leave(bars=True))
    assert d.app.bars_arrow_shows() and d.app.bars_pointer((0, 0, 0)) == pointers.laser_over((0, 0, 0))


def hint_shows(d) -> bool:
    return d.app.now < d.app.present_hint_until


def test_an_action_that_works_only_in_the_editor_shows_the_presenting_hint():
    for act in (lambda d: d.key("z"), lambda d: d.key("Ctrl+z"), lambda d: d.key("Del"), lambda d: d.key("F5"),
                lambda d: d.hold("Alt").release("Alt"), lambda d: d.wheel(100, 100, 1),
                lambda d: d.down(100, 100).move(100 + DRAG_START + 1, 100)):
        d = Driver().open_sample(0).key("F5")
        assert not hint_shows(d)
        act(d)
        assert hint_shows(d)


def test_present_modes_own_keys_a_click_and_shift_or_ctrl_alone_show_no_hint():
    for act in (lambda d: d.key("Right", "Left", "PgDn", "PgUp", "Space", "Home", "End", "F11"),
                lambda d: d.key("?", "?"), lambda d: d.hold("Shift").release("Shift"),
                lambda d: d.hold("Ctrl").release("Ctrl"), lambda d: d.click(100, 100),
                lambda d: d.down(100, 100).move(100 + DRAG_START, 100 + DRAG_START).up(102, 102)):
        d = Driver().open_sample(0).key("F5")
        act(d)
        assert not hint_shows(d)


def test_the_hint_shows_for_its_time_fades_and_never_shows_with_the_key_card():
    d = Driver().open_sample(0).key("F5").at(1000).key("z")
    assert d.app.next_wake() == PRESENT_HINT_MS - PRESENT_HINT_FADE_MS
    expected = d.app.player.frame(d.app.now)
    present_hint_line(expected)
    assert d.frame() == expected.to_bytes()
    d.at(1000 + PRESENT_HINT_MS - PRESENT_HINT_FADE_MS // 2)  # halfway through the fade
    expected = d.app.player.frame(d.app.now)
    faded(expected, present_hint_line, 0.5)
    assert d.frame() == expected.to_bytes() != d.app.player.frame(d.app.now).to_bytes()
    d.at(1000 + PRESENT_HINT_MS)
    assert d.frame() == d.app.player.frame(d.app.now).to_bytes()
    assert d.app.next_wake() is None
    d.key("z").key("?")                                       # the key card, and no hint over it
    expected = d.app.player.frame(d.app.now)
    present_card(expected, frosted=True)
    assert d.frame() == expected.to_bytes()


def test_a_click_or_a_small_movement_leaves_the_hidden_laser_dot_hidden():
    d = Driver().open_sample(0).move(250, 120).key("F5")
    d.click(250, 120).wheel(250, 120, 1)
    assert not d.app.pointer_visible
    d.move(251, 121)                                          # 1 slide pixel is not enough
    d.move(249, 119)
    assert not d.app.pointer_visible
    d.move(252, 120)                                          # 2 slide pixels from where it was hidden
    assert d.app.pointer_visible and d.app.pointer_pos == (252, 120)


def test_a_click_leaves_the_laser_dot_hidden_after_the_idle_time():
    d = Driver().open_sample(0).key("F5").at(1000).move(250, 120).at(1000 + POINTER_IDLE_MS)
    assert not d.app.pointer_visible
    d.click(250, 120).move(251, 120)
    assert not d.app.pointer_visible
    d.move(248, 120)
    assert d.app.pointer_visible


def test_over_the_bars_a_click_or_a_small_movement_leaves_the_hidden_laser_dot_hidden():
    d = Driver().open_sample(0).key("F5").at(1000)
    d.app.handle(Leave(bars=True, at=(-10, 40)))
    assert d.app.bars_arrow_shows()
    d.at(1000 + POINTER_IDLE_MS)
    assert not d.app.bars_arrow_shows()
    d.app.handle(Leave(bars=True, at=(-11, 41)))              # 1 slide pixel is not enough
    d.app.handle(MouseDown(0, 40, 1, frozenset()))            # a click over the bars is at the edge
    d.app.handle(MouseUp(0, 40, 1))
    assert not d.app.bars_arrow_shows()
    d.app.handle(Leave(bars=True, at=(-12, 40)))              # 2 slide pixels from where it was hidden
    assert d.app.bars_arrow_shows()
    d.at(1000 + 3 * POINTER_IDLE_MS)
    assert not d.app.bars_arrow_shows()
    d.move(0, 40)                                             # from the bars onto the canvas
    assert d.app.pointer_visible and d.app.pointer_pos == (0, 40)
