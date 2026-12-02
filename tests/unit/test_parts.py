"""The parts of a dialog and their one rule (ui/parts.py)."""

from pixeldeck.pixels.events import Key
from pixeldeck.pixels.surface import Surface
from pixeldeck.ui.parts import Checkbox, Parts, Radios, Stepper, TextInput
from pixeldeck.ui.widgets import fit_hints, hints_w

from devtools.driver import mods


def key(name, shift=False):
    return Key(name, mods(shift=shift))


def test_tab_moves_the_keys_and_only_the_part_that_has_them_takes_the_arrows():
    text, step, radios = TextInput("ab"), Stepper(3, 1, 12, "SCALE"), Radios(["PNG", "JPEG"])
    parts = Parts([text, None, step, radios])            # a part a dialog does not have is left out
    assert parts.focus is text and parts.lit(text) and not parts.lit(step)
    parts.key(key("Up"), 0)
    assert step.value == 3 and radios.index == 0         # the text has the keys: nothing else moves
    parts.key(key("Tab"), 0)
    parts.key(key("Up"), 0)
    assert parts.focus is step and step.value == 4
    parts.key(key("Tab"), 0)
    parts.key(key("Down"), 0)
    assert parts.focus is radios and radios.index == 1 and step.value == 4
    parts.key(key("Tab"), 0)
    assert parts.focus is text                           # round again
    parts.key(key("Tab", shift=True), 0)
    assert parts.focus is radios                         # Shift+Tab goes back
    assert parts.hints()[-1] == ("Tab", "next")


def test_a_click_gives_a_part_the_keys_and_is_that_parts():
    c = Surface(320, 180)
    text, check = TextInput("hello"), Checkbox("Show on the slide", True)
    parts = Parts([text, check])
    text.draw(c, 10, 10, 100, parts.lit(text), 0)
    check.draw(c, 10, 30, 100, parts.lit(check))
    assert parts.click(15, 33, 0) and parts.focus is check and not check.on
    assert parts.click(12 + 4 * 2, 14, 0) and parts.focus is text and text.caret == 2
    assert not parts.click(300, 170, 0)                  # nowhere: nothing changes
    assert parts.focus is text


def test_a_text_line_edits_at_its_cursor():
    t = TextInput("pitch", allow=lambda text, ch: ch != "/")
    for k in ("Left", "Left"):
        t.key(key(k))
    t.key(key("x"))
    assert (t.value, t.caret) == ("pitxch", 4)
    t.key(key("Backspace"))
    t.key(key("Del"))
    assert (t.value, t.caret) == ("pith", 3)
    t.key(key("/"))                                 # not allowed: nothing typed
    t.key(key("Home"))
    t.key(key("-"))
    assert (t.value, t.caret) == ("-pith", 1)
    t.key(key("End"))
    assert t.caret == 5 and not t.key(key("Up"))         # the arrows up and down are not a line's


def test_a_stepper_stays_in_its_range_and_radios_wrap():
    s = Stepper(12, 1, 12, "SCALE")
    s.key(key("Right"))
    assert s.value == 12
    for _ in range(20):
        s.key(key("Down"))
    assert s.value == 1
    r = Radios(["PNG", "JPEG"])
    r.key(key("Up"))
    assert r.index == 1


def test_a_hint_line_keeps_what_is_needed_and_drops_the_rest_in_order():
    needed = [("Enter", "save"), ("Tab", "next")]
    extra = [("Esc", "cancel"), ("?", "help")]
    roomy = fit_hints(needed, extra, 300)
    assert roomy == needed + extra
    tight = fit_hints(needed, extra, hints_w(needed + [("?", "help")]))
    assert tight == needed                               # help never takes the place of Esc
