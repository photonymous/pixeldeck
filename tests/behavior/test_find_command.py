"""Help > Find command (`/`): the command bar, which finds a command by its
name and runs it (editor/commands.py)."""

from collections import OrderedDict

import pytest

from pixeldeck.editor import menus, search
from pixeldeck.editor.actions import ACTIONS
from pixeldeck.editor.commands import FindCommand, commands, short_route
from pixeldeck.editor.help import HelpBox, topic
from pixeldeck.pixels import blur
from pixeldeck.ui import frost
from pixeldeck.ui import theme as T
from pixeldeck.ui.widgets import text_w, wrap

from devtools.driver import Driver
from tests.behavior.test_select_pixels import with_picture

pytestmark = pytest.mark.commit
real_blur = blur.blurred_mix


def bar(d) -> FindCommand:
    top = d.app.stack.top
    assert isinstance(top, FindCommand), type(top).__name__
    return top


def listed(d) -> list:
    return [c.action for c in commands(d.app.editor)]


def slime_edited():
    d = Driver().open_sample(6)
    d.click_on("slime2").at(1200).key("Enter")
    assert d.app.editor.gif_editing is not None
    return d


# -- the list of commands ---------------------------------------------------------------
def test_the_list_holds_every_command_that_the_menu_bar_reaches_once_and_nothing_else():
    """Computed from the menus themselves: when a command moves in the
    menus, the list follows. An entry that opens a submenu is not listed,
    and the pan row lists its four targets."""
    reach, todo = set(), [n for menu, names in menus.BAR.items() if menu != menus.UNSAVED for n in names]
    while todo:
        n = todo.pop()
        if n is None:
            continue
        a = ACTIONS[n]
        if a.sub in menus.SUBMENUS:
            todo += menus.SUBMENUS[a.sub]
        elif a.cells:
            reach |= {cell for cell, _glyph, _key in a.cells}
        elif a.sub is None:
            reach.add(n)
    names = listed(Driver())
    assert len(names) == len(set(names))
    assert set(names) == reach
    for n in ("file.recent", "help.examples", "file.export_menu", "obj.image", "obj.frames", "view.pan"):
        assert n not in names, n
    for n in ("view.pan_left", "view.pan_up", "view.pan_right", "view.pan_down"):
        assert n in names, n


def test_the_list_is_in_menu_bar_order_and_a_route_too_long_for_its_row_loses_its_middle_steps():
    cs = commands(Driver().app.editor)
    assert [c.action for c in cs[:3]] == ["file.new", "file.open", "file.save"]
    assert cs[-1].action == "file.about"
    for c in cs:
        if not c.action.startswith("view.pan_"):
            assert c.route == search.route(c.action), c.action
    pan = next(c for c in cs if c.action == "view.pan_left")
    assert (pan.where, pan.label, pan.shortcut) == ("View > ", "Pan left", "Shift+←")
    time = next(c for c in cs if c.action == "frame.time")
    assert (time.where, time.label, time.shortcut) == ("Object > Image > Frames > ", "Frame time...", "")
    # A route too long for its row loses its middle steps, and the
    # highlighted row reveals the full route.
    route = time.where
    assert short_route(route, 999) == route
    assert short_route(route, text_w("Object > ... > Frames > ")) == "Object > ... > Frames > "
    assert short_route(route, text_w("Object > ... > ")) == "Object > ... > "
    d = Driver().key("/").type("frame time")
    b = bar(d)
    b.chosen().label = "Frame time of every single frame"     # the label stays whole; the route gives way
    d.frame()
    assert b.reveal[1] == text_w(route) - text_w("Object > ... > ")
    assert b.next_wake(d.app.now) <= 1000


def test_a_label_that_follows_the_selection_is_listed_as_the_menu_shows_it_now():
    d = Driver().open_sample(1)
    d.key("Ctrl+a", "Ctrl+g")
    group = next(c for c in commands(d.app.editor) if c.action == "obj.group")
    assert group.label == "Ungroup" and not group.gray


def test_a_command_that_the_menu_bar_shows_gray_is_gray_with_what_it_needs():
    d = Driver()
    time = next(c for c in commands(d.app.editor) if c.action == "frame.time")
    assert time.gray and time.why == topic("frame.time")["gray"]
    assert not menus.fits(d.app.editor, "frame.time")


# -- the command bar ---------------------------------------------------------------------
def test_slash_opens_the_command_bar_and_esc_closes_it_changing_nothing():
    d = Driver().open_sample(1)
    d.click_on(next(iter(d.tags[1])))
    selection, tool = set(d.session.selection), d.session.tool
    for close in ("Esc", "/"):                  # a second `/` closes it, as Alt closes the menu bar
        d.key("/")
        b = bar(d)
        widths = set()
        for query in ("a", "color", "crop to selection"):
            b.retype(query, d.app.now)
            d.frame()
            widths.add(b.box[2])
            assert b.box[:2] == (0, 0) and len(b.rows) <= FindCommand.ROWS
        assert widths == {320}
        d.key(close)
        assert not isinstance(d.app.stack.top, FindCommand)
        assert set(d.session.selection) == selection and d.session.tool == tool


def test_help_find_command_opens_the_command_bar_and_names_its_key():
    d = Driver().key("Alt+h")
    row = next(i for i in d.app.stack.top.levels[0].items if i and i.plain == "Find command")
    assert row.key == "/" and row.letter == "F"
    d.key("f")
    bar(d)


def test_enter_runs_the_highlighted_command():
    d = Driver()
    slides = len(d.session.deck.slides)
    d.key("/").type("add slide").key("Enter")
    assert len(d.session.deck.slides) == slides + 1
    assert not isinstance(d.app.stack.top, FindCommand)
    d.key("/").type("undo")
    assert bar(d).chosen().action == "edit.undo"
    d.key("Enter")
    assert len(d.session.deck.slides) == slides


def test_a_name_that_starts_with_the_query_ranks_first():
    d = Driver().key("/").type("fill")
    found = [c.action for c in bar(d).found]
    assert found.index("pixels.fill") < found.index("tool.fill")


def test_tab_completes_the_name_of_the_highlighted_command_and_keeps_it_highlighted():
    d = Driver().key("/").type("flood").key("Tab")
    b = bar(d)
    assert b.query == "Floodfill" and b.chosen().action == "tool.fill"


def test_the_hint_line_says_how_the_menus_reach_a_command_and_a_gray_command_says_what_it_needs():
    d = Driver().key("/").type("color")
    b = bar(d)
    assert d.app.editor.status.hint() is None                  # the editor's own hint line gives way
    d.frame()
    assert b.foot[1:] == (170, b.foot[2], T.BAR_H)              # the hint line, one line high
    assert b.chosen().by_menu == "Alt+S B C"
    b.retype("crop to selection", d.app.now)
    d.frame()
    assert b.chosen().action == "pixels.crop" and b.chosen().gray
    lines = wrap(b.chosen().why, (320 - 6) // T.CHAR_W)
    assert " ".join(lines).split() == b.chosen().why.split()    # every word of the reason, wrapped
    _x, y, w, h = b.foot
    assert len(lines) > 1 and (w, h, y + h) == (320, len(lines) * T.ROW_H + 1, 180)
    d.key("Enter")
    assert d.app.stack.top is b


def test_question_mark_explains_the_highlighted_command_and_esc_goes_back_to_the_bar():
    d = Driver().key("/").type("frame time").key("?")
    help_box = d.app.stack.top
    assert isinstance(help_box, HelpBox) and help_box.title == "FRAME TIME"
    assert help_box.text.startswith(topic("frame.time")["gray"] + "\n")
    d.key("Esc")
    bar(d)


def test_hovering_highlights_a_row_a_click_runs_it_and_a_click_outside_closes_the_bar():
    d = Driver().key("/").type("zoom")
    b = bar(d)
    d.frame()
    x, y, w, h = b.rows[1]
    d.move(x + 40, y + 3)
    assert b.selected == 1
    ran = b.chosen().action
    assert ran in ("view.zoom_in", "view.zoom_out")
    k = d.app.editor.view.k
    d.click(x + 40, y + 3)
    assert not isinstance(d.app.stack.top, FindCommand)
    assert d.app.editor.view.k != k or d.app.editor.view.half
    d.key("/").frame()
    b = bar(d)
    assert b.up is None and b.down is not None and len(b.rows) == FindCommand.ROWS
    d.click(160, b.down[1] + 4)                                 # the band `▾ N more` scrolls by one command
    d.frame()
    assert b.bar.first == 1 and b.up is not None and b.down is not None
    d.click(160, b.up[1] + 4)
    assert b.bar.first == 0
    d.click(60, 175)                                            # the hint line is the command bar's own
    assert d.app.stack.top is b
    d.click(160, 120)
    assert not isinstance(d.app.stack.top, FindCommand)


def test_slash_types_a_slash_in_a_text_object():
    d = Driver().key("t").click(100, 100).type("a/b")
    assert d.app.editor.typing.obj.text == "a/b"


def test_the_blur_runs_again_only_when_a_gif_beneath_shows_its_next_frame_and_slash_keeps_frame_editing(
        monkeypatch):
    """Every panel's blur goes through one cache (ui/frost.py). The hint
    line's blur is counted apart: nothing beneath the hint line changes."""
    blurs = []
    monkeypatch.setattr(frost, "_kept", OrderedDict())
    monkeypatch.setattr(blur, "blurred_mix", lambda *a: blurs.append(a[1]) or real_blur(*a))
    d = Driver().open_sample(6).drag((150, 100), (150, 40)).key("Esc")    # a GIF up under the drop-down
    d.key("/")
    for t in (0, 0, 100, 300):
        d.at(t).frame()
    drop_down = bar(d).box
    assert blurs.count(drop_down) == 1 and len(blurs) == 2
    d.at(400).frame()                                           # the GIF's next frame
    assert blurs.count(drop_down) == 2 and len(blurs) == 3
    d.key("Esc")
    d = slime_edited()                                          # `/` keeps the editing of the frames
    ge = d.app.editor.gif_editing
    d.key(",", "/")
    bar(d)
    assert d.app.editor.gif_editing is ge
    d.type("frame time").key("Enter")
    assert d.app.stack.top.title == f"FRAME {ge.working.frame + 1} TIME, MS"
    d.key("Esc")
    assert d.app.editor.gif_editing is ge


def test_slash_keeps_the_pixels_lifted_by_select_pixels_where_they_are():
    d = with_picture()
    d.key("u").drag((41, 41), (41, 43)).drag((41, 41), (41, 44))
    lifted = d.app.editor.lifted()
    assert lifted is not None
    d.key("/")
    bar(d)
    d.key("Esc")
    assert d.app.editor.lifted() is not None and d.session.tool == "marquee"


def test_slash_in_the_50_percent_view_opens_the_bar_and_stays_in_that_view():
    d = Driver().open_sample(1).key("Ctrl+-")
    assert d.app.editor.view.half
    d.key("/")
    bar(d)
    assert d.app.editor.view.half
    d.key("Esc")
    assert d.app.editor.view.half


def test_in_the_50_percent_view_a_command_that_is_not_for_that_view_returns_to_1x_and_runs_there():
    d = with_picture()
    d.key("q").drag((41, 41), (43, 43)).key("Ctrl+-")              # 9 of the 64 pixels selected, then the 50% view
    d.key("/").type("invert")
    c = bar(d).chosen()
    assert c.action == "pixels.invert" and not c.gray              # listed as it is at 1x
    d.key("Enter")
    ed = d.app.editor
    assert not ed.view.half and d.session.tool == "marquee"
    assert len(list(ed.marquee_region().points())) == 64 - 9
    d.key("Ctrl+-", "/").type("select all").key("Enter")           # a command for the 50% view runs there
    assert ed.view.half and d.top_name == "Editor"


def test_slash_while_a_tapped_alt_keeps_the_menu_bar_visible_hides_the_bar_and_opens_the_command_bar():
    d = Driver().open_sample(1).key("Alt")
    assert d.app.bar.visible
    d.key("/")
    bar(d)
    assert not d.app.bar.visible
    d.key("Esc")
    assert d.top_name == "Editor" and not d.app.overlay


def test_frame_time_has_no_key():
    assert ACTIONS["frame.time"].shortcut == ""
    d = slime_edited().key("Alt+o", "i", "e")
    row = next(i for i in d.app.stack.top.levels[-1].items if i and i.plain == "Frame time...")
    assert row.key == ""
