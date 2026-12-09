"""Tools > Crosshairs (`F6`): a line across the screen and a line down it
through the pointer (specification, sections 6 and 15)."""

import pytest

from pixeldeck.pixels.surface import H, W
from pixeldeck.ui import pointers

from devtools.driver import Driver

pytestmark = pytest.mark.commit

X, Y = 150, 90


def changed(a, b) -> set:
    return {(x, y) for y in range(H) for x in range(W) if a.get(x, y) != b.get(x, y)}


def with_and_without(d):
    """The screen with the crosshairs on, and with them off."""
    d.session.crosshairs = True
    on = d.app.frame()
    d.session.crosshairs = False
    return on, d.app.frame()


def test_f6_draws_lines_across_the_screen_in_a_color_that_contrasts_with_each_pixel():
    d = Driver()
    d.key("s").move(X, Y)
    off = d.app.frame()
    d.key("F6")
    assert d.session.crosshairs
    on = d.app.frame()
    lines = changed(on, off)
    # The arrow is 9x9, with its corner at the hot spot: each arm starts one
    # pixel beyond it.
    assert {x for x, y in lines if y == Y} == set(range(0, X - 1)) | set(range(X + 10, W))
    assert {y for x, y in lines if x == X} == set(range(0, Y - 1)) | set(range(Y + 10, H))
    assert all(x == X or y == Y for x, y in lines)
    assert all(on.get(x, y)[:3] == pointers.contrasting(off.get(x, y), pointers.CROSSHAIRS) for x, y in lines)
    assert pointers.CROSSHAIRS == 0.5                          # half way: softer than the pointer's own lines
    d.key("F6")
    assert not d.session.crosshairs and changed(d.app.frame(), off) == set()


@pytest.mark.parametrize("tool", ["s", "p", "r", "i", "g", "t"])
def test_each_arm_starts_one_pixel_beyond_the_pointer_and_leaves_the_pointer_unchanged(tool):
    d = Driver()
    d.key(tool).move(X, Y)
    on, off = with_and_without(d)
    d.app.pointer_visible = False
    pointer = changed(off, d.app.frame()) | {(X, Y)}
    lines = changed(on, off)
    assert all(on.get(x, y) == off.get(x, y) for x, y in pointer)

    def near(x, y):
        return any(abs(x - px) <= 1 and abs(y - py) <= 1 for px, py in pointer)

    assert not any(near(x, y) for x, y in lines)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        arm = [(x, y) for x, y in lines if (x - X) * dx > 0 or (y - Y) * dy > 0]
        assert arm
        fx, fy = min(arm, key=lambda p: abs(p[0] - X) + abs(p[1] - Y))
        assert near(fx - dx, fy - dy)              # the pixel before the arm is beside the pointer


def test_the_crosshairs_are_hidden_in_a_menu_in_preview_and_with_the_pointer():
    d = Driver().open_sample(0)
    d.key("s").move(X, Y).key("Alt+t")
    on, off = with_and_without(d)
    assert changed(on, off) == set()               # a menu is open
    d.key("Esc", "Esc").press("Space")
    on, off = with_and_without(d)
    assert changed(on, off) == set()               # the preview
    d.let_go("Space").move(X, Y)
    d.app.pointer_visible = False
    on, off = with_and_without(d)
    assert changed(on, off) == set()               # the pointer is hidden
