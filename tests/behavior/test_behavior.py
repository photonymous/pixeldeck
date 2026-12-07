"""Behavior that a still picture cannot show (PLAN.md, 4.3). Scripted input on the
headless program, asserting on the deck and the session. Each test names the
section of the specification it checks."""

import random

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.render import render_slide
from pixeldeck.editor import marks
from pixeldeck.doc.objects import Ellipse, Rect, Text
from pixeldeck.doc.style import Style
from pixeldeck.editor.dialogs.files import FileDialog
from pixeldeck.editor.dialogs.message import MessageBox
from pixeldeck.editor.help import HelpBox, HelpPointer, topics
from pixeldeck.editor.pickers.color import PAIR_X, PAIR_Y
from pixeldeck.editor.menus import BarMenu, ContextMenu
from pixeldeck.editor.title import TitleMenu
from pixeldeck.edit.history import DEPTH
from pixeldeck.pixels import png
from pixeldeck.pixels.geom import inside, union
from pixeldeck.ui.boxtext import help_box_size, help_scroll_track
from pixeldeck.ui.menu import MenuChain
from pixeldeck.ui.widgets import scrolled_to

from devtools import files as F
from devtools.driver import DECKS, Driver, menu_names, noise_over


def top(d):
    return type(d.app.stack.top).__name__


# -- 3. Modes ------------------------------------------------------------------------
def test_3_esc_closes_submenu_then_menu_back_to_the_bar_then_the_bar_then_opens_the_title_menu():
    d = Driver().open_sample(4)
    d.key("Alt+s", "b")
    chain = d.app.stack.top
    assert isinstance(chain, BarMenu) and len(chain.levels) == 2 and d.app.overlay
    d.key("Esc")
    assert len(chain.levels) == 1 and not chain.closed and d.app.overlay
    d.key("Esc")
    assert chain.closed and top(d) == "Editor" and d.app.overlay    # back to the bar, Slide highlighted
    assert d.app.bar.pick == "Slide"
    d.key("Esc")
    assert top(d) == "Editor" and not d.app.overlay                  # the bar is hidden
    d.key("Esc")
    assert top(d) == "TitleMenu"
    d.key("Esc")
    assert top(d) == "Editor"


def test_3_alt_shows_the_bar_at_once_a_tap_leaves_it_visible_and_a_second_tap_hides_it():
    d = Driver().open_sample(4)
    d.hold("Alt")
    assert d.app.overlay and top(d) == "Editor"      # at once, on the press
    d.release("Alt")
    assert d.app.overlay and top(d) == "Editor"      # tapped: it stays visible
    d.hold("Alt")
    assert d.app.overlay
    d.release("Alt")
    assert not d.app.overlay                         # tapped again: hidden
    d.key("Alt")
    assert d.app.overlay
    d.key("Esc")                                     # Esc hides it too
    assert not d.app.overlay and top(d) == "Editor"
    d.hold("Alt").key("Right").release("Alt")        # Alt used with another key: hidden on release
    assert not d.app.overlay


def test_3_while_a_tap_keeps_the_bar_visible_a_menu_letter_drops_it_and_a_second_alt_f_does_too():
    d = Driver().open_sample(4)
    d.key("Alt", "s")                                # tapped, then S: the Slide menu
    assert d.app.stack.top.name == "Slide" and d.session.tool == "select"
    d.key("Esc", "Esc")
    assert not d.app.overlay
    d.key("Alt", "Alt+f")                            # a second press of Alt, with F: File
    assert d.app.stack.top.name == "File"
    d.key("Alt")                                     # a tap with a menu dropped closes it all
    assert top(d) == "Editor" and not d.app.overlay
    d.key("Alt+f")
    assert d.app.stack.top.name == "File" and d.app.overlay   # Alt released, the menu keeps the bar
    d.key("Alt+e")                                   # a menu open: Alt+E moves to Edit
    assert d.app.stack.top.name == "Edit" and d.app.overlay


def test_3_while_a_tap_keeps_the_bar_visible_a_shortcut_acts_and_hides_it_a_meaningless_key_does_nothing():
    d = Driver().open_sample(4)
    d.key("Alt", "r")                                # R, Rectangle: it acts, the bar is hidden
    assert d.session.tool == "rect" and not d.app.overlay and top(d) == "Editor"
    d.key("Alt", "h", "7", "F7")                     # no meaning: nothing happens, the bar stays
    assert d.session.tool == "rect" and d.app.overlay and top(d) == "Editor"
    d.key("Right", "Right", "Right")                 # the arrows move along the bar without Alt
    assert d.app.bar.pick == "Tools" and top(d) == "Editor"
    d.key("Enter")                                   # Enter drops it, as Down does
    assert d.app.stack.top.name == "Tools"
    d.key("Esc")
    assert d.app.overlay and top(d) == "Editor" and d.app.bar.pick == "Tools"
    d.key("Ctrl+z")                                  # a Ctrl shortcut acts and hides it too
    assert not d.app.overlay


def test_3_while_a_tap_keeps_the_bar_visible_a_click_on_a_name_drops_it_and_one_elsewhere_hides_it():
    d = Driver().open_sample(4)
    tool = d.session.tool
    d.key("Alt")
    x, w = d.app.editor.bar_places()["Edit"]
    d.click(x + 2, 4)
    assert d.app.stack.top.name == "Edit"
    d.key("Esc")
    assert d.app.overlay and top(d) == "Editor"
    selected = set(d.session.selection)
    d.click(*d.pixel_of("star"))                     # hides the bar, and goes no further
    assert not d.app.overlay and set(d.session.selection) == selected and d.session.tool == tool


def test_3_losing_the_keys_hides_a_bar_left_visible_by_a_tap():
    from pixeldeck.pixels.events import FocusLost
    d = Driver().open_sample(4)
    d.key("Alt")
    d.app.handle(FocusLost())
    assert not d.app.overlay
    d.hold("Alt")
    d.app.handle(FocusLost())                        # Alt+Tab: its release never comes
    assert not d.app.overlay and not d.app.bar.alt_held


def test_3_alt_highlights_the_menu_used_last_and_arrows_move_it_down_drops_it():
    d = Driver().open_sample(4)
    d.hold("Alt")
    assert d.app.bar.pick == "File" and top(d) == "Editor"    # highlighted, not dropped
    d.key("Right", "Right")
    assert d.app.bar.pick == "Slide" and top(d) == "Editor"
    d.key("Down")
    assert d.app.stack.top.name == "Slide"
    d.release("Alt").key("Esc", "Esc")
    assert not d.app.overlay
    d.hold("Alt")
    assert d.app.bar.pick == "Slide"                  # the one used last
    d.key("Left").release("Alt")
    assert not d.app.overlay and top(d) == "Editor"   # released without dropping: gone


def test_3_a_missed_alt_release_does_not_leave_the_bar_up():
    from pixeldeck.pixels.events import Key
    d = Driver().open_sample(4)
    d.app.handle(Key("Alt"))                         # the window loses the keys; no release comes
    d.app.handle(Key("r"))
    assert not d.app.overlay and d.session.tool == "rect"


def test_3_right_enters_a_submenu_and_left_comes_back_out():
    d = Driver().open_sample(4)
    d.key("Alt+s")
    chain = d.app.stack.top
    while chain.top.items[chain.top.selected or 0].plain != "Background" or chain.top.selected is None:
        d.key("Down")
    d.key("Right")
    assert len(chain.levels) == 2 and chain.name == "Slide"
    d.key("Left")
    assert len(chain.levels) == 1 and chain.name == "Slide" and not chain.closed
    d.key("Left")                                     # in the menu itself: the menu before
    assert d.app.stack.top.name == "Edit"
    d.key("Down", "Right")                            # on an entry without a submenu: the next menu
    assert d.app.stack.top.name == "Slide"


def test_3_first_launch_title_menu_grays_resume_save_present():
    d = Driver().key("Esc")
    menu = d.app.stack.top
    assert [menu.enabled(n) for n in range(6)] == [False, True, True, False, False, True]
    assert menu.selected == 1


def test_3_f5_presents_from_the_first_slide_and_shift_f5_from_this_one():
    d = Driver().open_sample(3).key("F5")
    assert d.app.mode == "present" and d.app.player.n == 0
    d.key("Esc")
    assert d.app.mode == "editor"
    d.session.go(3)
    d.key("Shift+F5")
    assert d.app.player.n == 3


# -- 4. Input ------------------------------------------------------------------------
def test_4_tool_letters_act_with_the_overlay_hidden_and_open_menus_when_shown():
    d = Driver().open_sample(4)
    d.key("r")
    assert d.session.tool == "rect"
    d.key("Alt+s")
    assert isinstance(d.app.stack.top, BarMenu) and d.app.stack.top.name == "Slide"
    assert d.session.tool == "rect"


def test_4_keys_type_while_text_is_being_entered():
    d = Driver().open_sample(4)
    d.key("t").click(150, 170).type("SLR")
    assert d.session.tool == "text"
    assert d.app.editor.typing.obj.text == "SLR"


def test_4_the_pointer_hides_while_a_text_is_typed_and_on_another_slide():
    d = Driver().open_sample(4).move(10, 10)
    d.key("Tab", "Esc", "Alt+f", "Esc", "Alt+s", "Esc", "Esc")
    assert d.app.pointer_visible                     # keys that do not type leave it alone
    d.key("t").click(150, 170).type("Hi")
    assert not d.app.pointer_visible
    d.move(11, 170)
    assert d.app.pointer_visible
    d.key("Esc")
    assert not d.app.pointer_visible                 # the key that ends typing still counts
    d.move(12, 170).key("Alt+f", "Esc")
    assert d.app.pointer_visible
    d.key("PgDn")
    assert not d.app.pointer_visible                 # another slide: hidden at once


def test_4_shift_and_ctrl_alone_do_not_end_typing():
    """Bug: pressing Shift for a capital ended the text, and the letter then
    acted as a tool key (Shift+T picked the Text tool instead of typing T)."""
    from pixeldeck.pixels.events import Key, KeyUp
    d = Driver().open_sample(4)
    d.key("t").click(150, 170).type("a")
    for k in ("T", "e", "X", "t"):
        if k.isupper():
            d.app.handle(Key("Shift"))
            d.app.handle(Key(k, frozenset({"shift"})))
            d.app.handle(KeyUp("Shift"))
        else:
            d.app.handle(Key(k))
    d.app.handle(Key("Ctrl"))
    d.app.handle(KeyUp("Ctrl"))
    assert d.app.editor.typing is not None
    assert d.app.editor.typing.obj.text == "aTeXt"


# -- 5. Objects, style, order, selection ------------------------------------------------
def test_5_2_a_new_object_takes_the_style_of_the_last_one_drawn_or_styled_but_the_drawing_colors():
    d = Driver().open_sample(4)
    colors = (d.session.style.ink, d.session.bg_ink)
    d.click(*d.pixel_of("circle"))
    d.key("Alt+o", "l", *["Right"] * 3, "Enter")    # restyle: width 2 to 5 (the Outline box)
    assert (d.session.style.ink, d.session.bg_ink) == colors and d.obj("circle").style.fill is not None
    d.key("i").drag((10, 150), (30, 170))
    new = d.session.deck.slides[4].objects[-1]
    assert isinstance(new, Ellipse) and new.style.width == 5
    assert (new.style.ink, new.style.fill) == (colors[0], None)     # hollow: the background is transparent


def test_5_3_order_keys_move_the_object_and_do_nothing_at_the_ends():
    d = Driver().open_sample(4)
    ids = lambda: [o.id for o in d.session.deck.slides[4].objects]
    rect = d.ids("pile_rect")[0]
    d.click(*d.pixel_of("pile_rect"))
    start = ids().index(rect)
    d.key("]")
    assert ids().index(rect) == start + 1
    d.key("[")
    assert ids().index(rect) == start
    d.key("}")
    assert ids()[-1] == rect
    before = ids()
    d.key("]")
    assert ids() == before                 # already on top: no change, no history step
    d.key("{")
    assert ids()[0] == rect


def test_5_1_resizing_a_circle_changes_its_parameters_and_a_pencil_stroke_keeps_its_pixels():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("circle")).drag((241, 81), (253, 77))
    c = d.obj("circle")
    assert (c.w, c.h) == (60, 44)
    pen = d.obj("pen0")
    d.session.select({pen.id})
    x, y, w, h = pen.box()
    d.drag((x + w - 1, y + h - 1), (x + w - 1 + w, y + h - 1 + h))
    stretched = d.obj("pen0")
    assert stretched.rgba == pen.rgba and (stretched.w, stretched.h) == (2 * w, 2 * h)
    d.key("Alt+o", "u")                  # untransform
    assert (d.obj("pen0").w, d.obj("pen0").h) == (pen.src_w, pen.src_h)


def test_5_4_shift_click_adds_and_removes_and_arrows_nudge_one_pixel():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("rect"))
    d.click(*d.pixel_of("star"), shift=True)
    assert d.session.selection == {d.ids("rect")[0], d.ids("star")[0]}
    d.click(*d.pixel_of("star"), shift=True)
    assert d.session.selection == {d.ids("rect")[0]}
    x = d.obj("rect").x
    d.key("Right", "Right", "Left")
    assert d.obj("rect").x == x + 1


def test_5_4_a_selection_box_selects_what_it_fully_encloses():
    d = Driver().open_sample(4).drag((183, 100), (312, 161))
    assert d.session.selection == {d.ids(t)[0] for t in ("pile_rect", "pile_circle", "pile_tri")}
    d.drag((183, 100), (300, 161))                  # misses part of the triangle
    assert d.ids("pile_tri")[0] not in d.session.selection


def test_edit_menu_clipboard():
    d = Driver().open_sample(4)
    n = len(d.session.deck.slides[4].objects)
    d.click(*d.pixel_of("rect")).key("Ctrl+c", "Ctrl+v")
    assert len(d.session.deck.slides[4].objects) == n + 1
    d.key("Del")
    assert len(d.session.deck.slides[4].objects) == n
    d.click(*d.pixel_of("rect")).key("Ctrl+d", "Ctrl+d")
    assert len(d.session.deck.slides[4].objects) == n + 2
    d.key("Ctrl+a")
    assert len(d.session.selection) == n + 2
    d.key("Ctrl+x")
    assert d.session.deck.slides[4].objects == ()
    d.session.go(5)
    d.key("Ctrl+v")
    assert len(d.session.deck.slides[5].objects) == len(d.session.saved.slides[5].objects) + n + 2


def test_undo_any_sequence_of_edits_then_as_many_undos_restores_an_equal_deck():
    rng = random.Random(11)
    d = Driver().open_sample(4)
    original = d.session.deck
    steps = 0
    for _ in range(40):
        objs = d.session.deck.slides[4].objects
        if not objs:
            break
        d.session.select({rng.choice(objs).id})
        key = rng.choice(["Right", "Up", "]", "[", "}", "{", "Ctrl+d", "Del"])
        before = d.session.deck
        d.key(key)
        steps += d.session.deck != before
    for _ in range(steps):
        d.key("Ctrl+z")
    assert d.session.deck == original
    assert not d.session.modified


def test_undo_keeps_the_last_200_steps():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("rect"))
    for n in range(DEPTH + 30):
        d.key("Down" if n % 2 else "Right")           # (a run of presses one way would be one step)
    undone = 0
    while d.session.undo():
        undone += 1
    assert undone == DEPTH


# -- 7. Text ---------------------------------------------------------------------------
def test_7_enter_starts_a_new_line_in_the_same_text_and_backspace_joins_it_again():
    d = Driver().open_sample(4)
    d.session.font, d.session.sx, d.session.sy = "micro", 1, 2
    n = len(d.session.deck.slides[4].objects)
    d.key("t").click(120, 160).type("ONE").key("Enter").type("TWO")
    t = d.app.editor.typing.obj
    assert t.text == "ONE\nTWO" and len(d.session.deck.slides[4].objects) == n + 1
    d.key("Backspace", "Backspace", "Backspace", "Backspace")    # TWO, then the line break
    assert d.app.editor.typing.obj.text == "ONE"
    d.key("Enter").type("2").key("Up", "End").type("!").key("Down").type("X").key("Esc")
    assert d.session.deck.slides[4].objects[-1].text == "ONE!\n2X"


def test_7_undo_while_typing_takes_back_a_word_and_typing_carries_on():
    d = Driver().open_sample(4)
    n = len(d.session.deck.slides[4].objects)
    d.key("t").click(120, 160).type("HELLO BIG").key("Enter").type("WORLD")
    d.key("Ctrl+z")
    assert d.app.editor.typing.obj.text == "HELLO BIG\n"
    d.key("Ctrl+z")
    assert d.app.editor.typing.obj.text == "HELLO "
    d.type("SMALL")                                           # still typing, at the end
    assert d.app.editor.typing.obj.text == "HELLO SMALL"
    d.key("Ctrl+z", "Ctrl+z")
    assert d.app.editor.typing is None and len(d.session.deck.slides[4].objects) == n
    d.key("Ctrl+y")
    assert d.session.deck.slides[4].objects[-1].text == "HELLO "


def test_7_the_cursor_shows_on_the_line_it_is_on():
    d = Driver().open_sample(4)
    d.session.font, d.session.sx, d.session.sy = "micro", 1, 1
    d.key("t").click(100, 140).type("AB").key("Enter").type("C")
    t = d.app.editor.typing.obj
    from pixeldeck.editor import marks
    assert marks.caret_place(t, len(t.text)) == (t.x + t.bitmap_font().line_width("C"), t.y + 8)  # a cell down
    assert marks.caret_place(t, 2) == (t.x + t.bitmap_font().line_width("AB"), t.y)
    from dataclasses import replace
    t2 = replace(t, line_gap=5)
    assert marks.caret_place(t2, len(t.text)) == (t.x + t.bitmap_font().line_width("C"), t.y + 13)  # and its gap


def test_7_a_text_with_nothing_typed_is_not_kept():
    d = Driver().open_sample(4)
    n = len(d.session.deck.slides[4].objects)
    d.key("t").click(150, 172).key("Esc")
    assert len(d.session.deck.slides[4].objects) == n
    assert not d.session.modified


def test_7_ctrl_shift_arrows_scale_text_by_whole_numbers():
    d = Driver().open_sample(3)
    d.click(*d.pixel_of("wide"))
    d.key("Ctrl+Shift+Up", "Ctrl+Shift+Up", "Ctrl+Shift+Left")
    t = d.obj("wide")
    assert (t.sx, t.sy) == (3, 3)


def test_7_typing_is_one_undo_step():
    d = Driver().open_sample(4)
    d.key("t").click(150, 172).type("HELLO").key("Esc")
    assert d.session.modified
    d.key("Ctrl+z")
    assert not d.session.modified


def test_character_map_types_the_chosen_character():
    d = Driver().open_sample(3)
    d.click(*d.pixel_of("console")).key("F2")
    m = d.app.stack.top
    m.current = "♥"
    d.key("Enter", "Enter", "Esc")
    assert d.app.editor.typing.obj.text.endswith("♥♥")


# -- 8. Color ---------------------------------------------------------------------------
def test_8_1_the_color_chooser_previews_and_esc_puts_it_back():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("rect")).key("Alt+o", "n", "c")
    old = d.obj("rect").style.fill
    d.key("Tab", "Tab", "Tab", "Up", "Up")                    # past the rectangle and the strips to R
    assert d.session.view.slides[4].find(d.ids("rect")[0]).style.fill[0] == old[0] + 2
    d.key("Esc")
    assert d.session.deck.slides[4].find(d.ids("rect")[0]).style.fill == old
    d.key("Alt+o", "n", "c", "Tab", "Tab", "Tab", "Up", "Enter")
    assert d.obj("rect").style.fill[0] == old[0] + 1


def test_the_eyedropper_takes_a_pixel_and_w_asks_the_system():
    d = Driver().open_sample(0)
    d.right_click(10, 100).key("c", "e")
    from pixeldeck.doc.render import render_slide
    sun = render_slide(d.session.deck.slides[0]).get(150, 92)
    d.click(150, 92)                                  # the sun
    picker = d.app.stack.top
    assert picker.color[:3] == sun
    d.key("Enter")
    assert d.session.deck.slides[0].background.color[:3] == sun


def test_8_2_dither_keys_g_h_x():
    d = Driver().open_sample(2)
    d.click(*d.pixel_of("bar2")).key("Alt+o", "n", "d")
    picker = d.app.stack.top
    a, b = picker.a, picker.b
    d.key("x")
    assert (picker.a, picker.b) == (b, a)
    d.key("3", "Enter")
    assert d.obj("bar2").style.pattern == "d12"


# -- 9. Images ----------------------------------------------------------------------------
def test_9_import_puts_a_gif_on_the_slide_and_it_plays():
    files, dirs = F.everything()
    d = Driver(files=files, dirs=dirs).open_sample(0)
    d.key("Ctrl+i", "Backspace").type("a").key("Enter").type("s").key("Enter").type("sl").key("Enter")
    obj = d.session.deck.slides[0].objects[-1]
    assert obj.KIND == "GIF" and (obj.w, obj.h) == (16, 16)
    assert [obj.frame_at(t) for t in (0, 100, 200, 300, 400)] == [0, 1, 2, 3, 0]


def test_9_gif_playback_modes():
    d = Driver().open_sample(6)
    from dataclasses import replace
    g = replace(d.obj("slime1"), speed=0)
    assert [replace(g, mode="once").frame_at(t) for t in (0, 350, 5000)] == [0, 3, 3]
    assert [replace(g, mode="pingpong").frame_at(t) for t in range(0, 700, 100)] == [0, 1, 2, 3, 2, 1, 0]
    assert replace(g, hold=True).frame_at(250) == 0
    assert replace(g, speed=1).frame_at(100) == 2


def test_an_unreadable_picture_gives_an_error_and_adds_nothing():
    files, dirs = F.everything()
    files[F.SPRITES + "/broken.png"] = b"\x89PNG\r\n\x1a\nrubbish"
    d = Driver(files=files, dirs=dirs).open_sample(0)
    n = len(d.session.deck.slides[0].objects)
    d.key("Ctrl+i", "Backspace").type("a").key("Enter").type("s").key("Enter").type("br").key("Enter")
    assert isinstance(d.app.stack.top, MessageBox)
    assert len(d.session.deck.slides[0].objects) == n


def test_9_a_background_image_remembers_its_file_and_the_file_list_starts_there():
    import io, json, zipfile
    files, dirs = F.everything()
    d = Driver(files=files, dirs=dirs).open_sample(0)
    ed = d.app.editor
    ed.run("bg.image")
    d.key("Backspace").type("a").key("Enter").type("b").key("Enter").type("st").key("Enter")
    stars = F.BACKGROUNDS + "/stars.png"
    assert d.session.slide.background.file == stars
    ed.files.import_folder = None                    # not where the last picture came from: the slide's own
    ed.run("bg.image")
    dialog = d.app.stack.top
    assert isinstance(dialog, FileDialog) and dialog.folder == F.BACKGROUNDS and dialog.current() == "stars.png"
    d.key("Esc")

    def written(path):                               # in the file, relative to the deck's folder
        ed.files.write(path)
        raw = json.loads(zipfile.ZipFile(io.BytesIO(d.platform.files[path])).read("deck.json"))
        return raw["slides"][0]["background"].get("file")
    art = F.BACKGROUNDS.rsplit("/", 1)[0]
    assert written(art + "/talk.pdeck") == "backgrounds/stars.png"      # inside the deck's folder: named
    again = pdeck.loads(d.platform.files[art + "/talk.pdeck"], art)
    assert again.slides[0].background.file == stars
    assert written(DECKS + "/pitch.pdeck") is None                       # anywhere else: never told

    del d.platform.files[stars]                      # the file is gone, and no folder is remembered:
    ed.run("bg.image")                               # where the program was started
    assert d.app.stack.top.folder == DECKS


def test_9_import_starts_where_the_program_was_started_then_where_the_last_picture_came_from():
    from pixeldeck.editor.files import IMPORT_PREF
    files, dirs = F.everything()
    d = Driver(files=files, dirs=dirs, start=F.BACKGROUNDS).open_sample(0)
    d.key("Ctrl+i")                                  # nothing remembered: the folder it was started from
    assert d.app.stack.top.folder == F.BACKGROUNDS   # (not the deck's)
    d.key("Backspace").type("s").key("Enter").type("sl").key("Enter")
    assert d.session.deck.slides[0].objects[-1].KIND == "GIF"
    assert d.platform.prefs()[IMPORT_PREF] == F.SPRITES

    again = Driver(files=files, dirs=dirs, start=F.BACKGROUNDS, prefs=d.platform.prefs()).open_sample(0)
    again.key("Ctrl+i")                              # the next time the program runs: where the last came from
    assert again.app.stack.top.folder == F.SPRITES
    again.key("Esc")
    again.app.editor.run("bg.image")                 # a background image starts there too
    assert again.app.stack.top.folder == F.SPRITES
    again.key("Esc")
    assert again.platform.prefs()[IMPORT_PREF] == F.SPRITES      # looking is not taking a picture

    gone = dict(d.platform.prefs(), **{IMPORT_PREF: F.HOME + "/art/old"})
    d = Driver(files=files, dirs=dirs, start=F.BACKGROUNDS, prefs=gone).open_sample(0)
    d.key("Ctrl+i")                                  # a folder that is gone: where it was started, again
    assert d.app.stack.top.folder == F.BACKGROUNDS


# -- 10. Slides and presenting ---------------------------------------------------------------
def test_10_pgup_pgdn_and_the_slide_list():
    d = Driver().open_sample(0)
    d.key("PgDn", "PgDn")
    assert d.session.slide_no == 2
    d.key("Tab", "Down", "Down", "Enter")
    assert d.session.slide_no == 4
    d.key("Tab", "Ctrl+Up", "Esc")
    assert d.session.slide_no == 3
    assert d.session.deck.slides[3] == d.session.saved.slides[4]


def test_a_new_slide_takes_its_titles_style_from_the_slide_before():
    d = Driver().open_sample(2)
    d.key("Ctrl+m")
    s = d.session.deck.slides[3]
    prev = d.session.deck.slides[2].title_obj
    t = s.title_obj
    assert d.session.slide_no == 3 and len(d.session.deck.slides) == 9
    assert (t.font, t.sx, t.sy, t.x, t.y, t.style.ink) == (prev.font, prev.sx, prev.sy, prev.x, prev.y,
                                                            prev.style.ink)
    assert t.text == ""


def test_the_slide_title_is_typed_live_and_title_shown_hides_it():
    d = Driver().open_sample(2)
    d.key("Alt+s", "t", "Backspace", "Backspace")
    assert d.session.view.slides[2].title == "Screen scali"
    d.key("Enter")
    assert d.session.deck.slides[2].title == "Screen scali"
    d.key("Alt+s", "t", "Tab", "Space").at(500)      # Tab to Show on the slide, Space unticks: hidden at once,
    assert not d.session.view.slides[2].title_shown and d.session.deck.slides[2].title_shown
    d.key("Esc")                                      # Esc takes it back
    assert d.session.deck.slides[2].title_shown
    d.right_click(300, 120).key("t")                  # from the right-click menu too
    d.app.frame()                                     # drawn, so it knows where its checkbox is
    x, y, _w, h = d.app.stack.top.checkbox.box
    d.click(x + 20, y + h // 2).key("Enter")          # a click on Show on the slide
    assert not d.session.deck.slides[2].title_shown


def test_10_present_mode_keys_and_staying_on_the_last_slide():
    d = Driver().open_sample(0).key("F5")
    p = d.app.player
    for k in ("PgDn", "Right", "Down", "Space", "Enter"):
        d.key(k)
    assert p.n == 5
    d.click(5, 5)
    assert p.n == 6
    for k in ("PgUp", "Left", "Up", "Backspace"):
        d.key(k)
    assert p.n == 2
    d.click(5, 5, button=3)
    assert p.n == 1
    d.key("End", "Right", "Right")
    assert p.n == 7
    d.key("Home")
    assert p.n == 0
    d.key("Esc")
    assert d.app.mode == "editor" and d.session.slide_no == 0


@pytest.mark.commit
def test_10_every_transition_but_cut_lasts_half_a_second():
    from pixeldeck.present import transitions
    from pixeldeck.pixels.surface import Surface
    a, b = Surface(color=(10, 10, 10)), Surface(color=(200, 0, 0))
    for name in transitions.FRAMES:
        assert transitions.frame(name, a, b, 500).buf == b.buf
        if name != "cut":
            mid = transitions.frame(name, a, b, 250)
            colors = {bytes(mid.buf[i:i + 3]) for i in range(0, len(mid.buf), 3)}
            assert colors <= {bytes(a.buf[:3]), bytes(b.buf[:3]), b"\0\0\0", bytes([2, 2, 2]),
                               bytes([150, 0, 0]), bytes([50, 0, 0])} or name == "fade", name
    assert transitions.frame("fade", a, b, 250).buf == Surface(color=(0, 0, 0)).buf   # halfway is black


# -- 11. Menus ------------------------------------------------------------------------------
def test_11_right_click_menus_only_offer_what_fits():
    d = Driver().open_sample(4)
    d.right_click(*d.pixel_of("arrow"))
    names = set(menu_names(d.app.stack.top.levels[0].items))
    assert "obj.outline" in names and "obj.fill" not in names and "obj.fill_menu" not in names
    d.key("Esc")
    d.right_click(300, 175)
    assert d.app.stack.top.levels[0].title == "SLIDE 5 OF 8"


def test_11_the_outline_is_named_line_for_a_line():
    d = Driver().open_sample(4)

    def outline(tag):
        d.right_click(*d.pixel_of(tag))
        found = [i.plain for i in d.app.stack.top.levels[0].items if i and i.name == "obj.outline"]
        d.key("Esc")
        return found

    for tag, name in (("arrow", "Line..."), ("star", "Outline..."), ("circle", "Outline...")):
        assert outline(tag) == [name], tag
    d.drag((183, 100), (312, 161))                          # three shapes
    d.key("Alt+o")
    assert "Outline..." in [i.plain for i in d.app.stack.top.levels[0].items if i]


def test_11_open_recent_opens_the_deck_and_clear_recent_empties_the_list():
    files, dirs = F.everything()
    d = Driver(files=files, dirs=dirs, recent=[DECKS + "/demo.pdeck"])
    d.key("Alt+f", "r", "1")
    assert d.session.path == DECKS + "/demo.pdeck" and len(d.session.deck.slides) == 12
    d.key("Alt+f", "r", "r")                                    # Clear recent, at the bottom
    assert d.platform.recent() == []


# -- 14. Help ---------------------------------------------------------------------------------
def menu_row(d, label):
    """The middle of the open menu row with this label (the help pointer
    is on top of the menus, so `Driver.point_at` does not find them)."""
    d.frame()
    for level in reversed(d.app.stack.find(MenuChain).levels):
        for n, item in enumerate(level.items):
            if item is not None and item.plain == label and n in level.rows:
                x, y, w, h = level.rows[n]
                return x + w // 2, y + h // 2
    raise AssertionError(f"no open menu row {label!r}")


def test_14_question_mark_explains_menu_entry_then_object_then_becomes_the_pointer():
    d = Driver().open_sample(4)
    d.key("Alt+f", "Down", "?")
    assert isinstance(d.app.stack.top, HelpBox) and d.app.stack.top.title == "NEW DECK"
    d.key("Esc", "Esc", "Esc")
    d.click(*d.pixel_of("star")).explain_selected()          # ? is the help pointer, also with a selection
    assert d.app.stack.top.title.startswith("POLYGON")
    d.key("Esc").key("Ctrl+a")                               # the keys work as usual under the help pointer
    assert isinstance(d.app.stack.top, HelpPointer) and len(d.session.selection) > 1
    d.key("?")                                               # ? puts the help pointer away
    assert d.app.stack.top is d.app.editor
    d.session.select(())
    d.key("?")
    assert isinstance(d.app.stack.top, HelpPointer)
    d.click(*d.pixel_of("rect"))
    assert isinstance(d.app.stack.top, HelpBox) and d.app.stack.top.title == "RECTANGLE"
    assert d.app.pointer_kind() == "help"
    pointer, deck = d.app.stack.find(HelpPointer), d.session.deck
    d.key("Esc", "Alt")                                      # the box; a tap leaves the bar visible
    assert d.app.bar.visible and d.app.overlay and d.app.stack.top is pointer
    d.key("f", "Down")                                       # File drops beneath the help pointer, and the keys walk it
    menu = d.app.stack.find(BarMenu)
    assert d.app.stack.top is pointer and d.app.pointer_kind() == "help"
    d.click(*menu_row(d, "New deck"))                        # explained, not run, and the menu stays open
    assert d.app.stack.top.title == "NEW DECK" and d.session.deck is deck and not menu.closed
    d.key("Esc", "?")                                        # the box; with a menu open, ? explains its entry
    assert d.app.stack.top.title == "NEW DECK"
    d.key("Esc")                                             # the box
    while menu.top.items[menu.top.selected].plain != "Export":
        d.key("Down")
    d.key("Right")                                           # its submenu opens by its key
    sub = next(item for item in menu.top.items if item is not None)
    d.click(*menu_row(d, sub.plain))                         # and a click on its entry explains it
    assert isinstance(d.app.stack.top, HelpBox) and len(menu.levels) == 2
    d.key("Esc", "Esc", "Esc")                               # the box, the submenu, the menu: back to the bar
    assert menu.closed and d.app.bar.visible and d.app.stack.top is pointer
    d.key("Esc", "r")                                        # the bar; a tool key works as usual
    assert d.session.tool == "rect" and d.app.stack.top is pointer
    d.key("Ctrl+o")                                          # a key that opens a dialog puts the help pointer away
    assert isinstance(d.app.stack.top, FileDialog) and d.app.stack.find(HelpPointer) is None


def test_14_help_too_long_for_the_screen_scrolls_by_the_wheel_and_the_keys():
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen0")
    d.click(x, y).explain_selected()
    x, y = d.app.pointer_pos                                          # where the help pointer clicked
    box = d.app.stack.top
    assert box.title == "BITMAP" and box.last > 0
    d.frame()
    assert box.box[1] >= 1 and box.box[1] + box.box[3] <= 179        # all of it is on the screen
    top = d.frame()
    d.wheel(x, y, 1)
    assert box.first == 3 and d.frame() != top
    d.wheel(x, y, -1)
    assert box.first == 0 and d.frame() == top
    d.wheel(x, y, -1)
    assert box.first == 0                                             # no further than the top
    d.wheel(300, 170, 1).wheel(300, 170, -1)                          # wherever the pointer is
    assert box.first == 0
    d.key("Down", "Down", "Up")
    assert box.first == 1
    d.key("PgDn")
    assert box.first == min(box.last, box.shown)                      # a page keeps one line in view
    d.key("End").wheel(x, y, 1, 5)
    assert box.first == box.last                                      # no further than the end
    d.key("Home")
    assert box.first == 0 and d.app.stack.top is box
    d.key("Esc")
    assert d.app.stack.top is not box


def test_14_help_that_fits_does_not_scroll():
    d = Driver().open_sample(4)
    x, y = d.pixel_of("star")
    d.click(x, y).explain_selected()
    box = d.app.stack.top
    d.frame()
    bx, by, bw, bh = box.box
    inside = (bx + bw // 2, by + bh // 2)               # the wheel turned over the box itself
    d.move(*inside)
    before = d.frame()
    d.wheel(*inside, 1).key("Down", "End")
    assert box.last == 0 and box.first == 0 and d.frame() == before


def test_14_a_click_in_a_help_box_is_not_a_click_on_what_is_under_it():
    d = Driver().open_sample(4)
    d.key("?").click(*d.pixel_of("rect"))                             # the help pointer explains the rectangle
    box = d.app.stack.top
    d.frame()
    bx, by, bw, bh = box.box
    d.click(bx + bw // 2, by + bh // 2)                               # in its text
    d.click(bx + 3, by + 3)                                           # in its heading
    assert d.app.stack.top is box and box.title == "RECTANGLE"
    d.click(*d.pixel_of("star"))                                      # anywhere else: the next thing explains itself
    assert d.app.stack.top is not box and d.app.stack.top.title == "POLYGON"
    d.key("Esc", "Esc")
    d.key("Alt+f", "Down", "?")                                       # without the help pointer: a menu entry's
    box = d.app.stack.top
    d.frame()
    bx, by, bw, bh = box.box
    d.click(bx + bw // 2, by + bh // 2)
    assert d.app.stack.top is box
    d.click(*next(p for p in ((2, 2), (317, 177)) if not inside(box.box, *p)))
    assert d.app.stack.find(HelpBox) is None


def test_14_the_scroll_bar_of_a_long_help_box_can_be_pressed_and_dragged():
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen0")
    d.click(x, y).explain_selected()
    box = d.app.stack.top
    d.frame()
    tx, ty, tw, th = help_scroll_track(box.box, box.shown)
    d.down(tx + tw - 3, ty + th - 1)                                  # the foot of the bar: the end of the text
    assert box.first == box.last and d.app.stack.top is box
    d.move(tx + tw - 3, ty + th // 2)
    assert 0 < box.first < box.last
    d.move(tx - 60, ty - 30)                                          # held, it follows the pointer anywhere
    assert box.first == 0
    d.up(tx - 60, ty - 30).move(tx, ty + th - 1)                      # let go: it stays
    assert box.first == 0 and d.app.stack.top is box
    for first in range(box.last + 1):                                 # the thumb's own middle leaves it where it is
        box.first = first
        thumb = max(6, th * box.shown // (box.shown + box.last))
        mid = ty + (th - thumb) * first // box.last + thumb // 2
        assert scrolled_to(mid, ty, th, box.shown, box.shown + box.last) == first


def test_14_every_help_topic_fits_on_the_screen_at_any_width_a_box_opens_at():
    for name, t in topics().items():
        for w in (120, 188):
            h, _head, lines, shown, _rows = help_box_size(t["title"] or name.upper(), t["text"], t["keys"] or [], w)
            assert h <= 178 and 1 <= shown <= len(lines), (name, w)


# -- Files ---------------------------------------------------------------------------------------
def test_save_then_open_gives_the_same_deck_and_clears_the_star():
    files, dirs = F.everything()
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.click(*d.pixel_of("rect")).key("Right")
    assert d.session.modified
    d.key("Ctrl+s")
    assert not d.session.modified
    assert pdeck.loads(d.platform.files[DECKS + "/pitch.pdeck"]) == d.session.deck
    assert d.platform.recent()[0] == DECKS + "/pitch.pdeck"


def test_save_as_writes_a_new_file_named_as_typed():
    files, dirs = F.everything()
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.key("Alt+f", "a").type("-v2").key("Enter")
    assert DECKS + "/pitch-v2.pdeck" in d.platform.files
    assert d.session.path == DECKS + "/pitch-v2.pdeck"


def test_save_as_enter_saves_only_from_the_name_and_tab_moves_between_list_and_name():
    files, dirs = F.everything()
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.key("Alt+f", "a")
    dialog = d.app.stack.top
    assert dialog.focus == "name"
    before = dict(d.platform.files)
    d.key("Tab", "Down", "Enter")                              # in the list, Enter on a file saves nothing:
    assert dialog.focus == "name" and not dialog.closed and dialog.name == "pitch-1"   # its name, to the name line
    assert d.platform.files == before
    d.key("Tab").type("t")                                     # typing in the list jumps, the name stays
    assert dialog.current() == "talks/" and dialog.name == "pitch-1"
    d.key("Enter")                                             # Enter on a folder opens it
    assert dialog.folder == DECKS + "/talks" and not dialog.closed
    d.key("Tab").type("x").key("Enter")                        # back to the name: Enter saves there
    assert d.session.path == DECKS + "/talks/pitch-1x.pdeck"


def test_save_as_clicking_the_name_gives_it_the_keys():
    files, dirs = F.everything()
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.key("Alt+f", "a", "Tab")
    dialog = d.app.stack.top
    d.app.frame()                                    # drawn, so the parts know where they are
    x, y, w, h = dialog.name_line.box
    d.click(x + 4, y + h // 2)                       # on the name's first character
    assert dialog.focus == "name" and dialog.name_line.caret == 0


def test_new_deck_with_changes_asks_and_cancel_keeps_everything():
    d = Driver().open_sample(4, modified=True)
    deck = d.session.deck
    d.key("Ctrl+n")
    assert isinstance(d.app.stack.top, MessageBox)
    d.key("c")
    assert d.session.deck == deck
    d.key("Ctrl+n", "d")
    assert len(d.session.deck.slides) == 1 and d.session.path is None


def test_quit_with_changes_asks_save_and_saves_first():
    files, dirs = F.everything()
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.click(*d.pixel_of("rect")).key("Right", "Ctrl+q")
    assert not d.platform.quit_requested
    d.key("s")
    assert d.platform.quit_requested and not d.session.modified


def test_the_windows_close_button_quits_as_ctrl_q_does():
    from pixeldeck.pixels.events import CloseRequested
    d = Driver().open_sample(4)
    d.app.handle(CloseRequested())
    assert d.platform.quit_requested
    d = Driver().open_sample(4, modified=True)
    d.app.handle(CloseRequested())
    assert not d.platform.quit_requested and isinstance(d.app.stack.top, MessageBox)   # unsaved: asked first


def test_a_damaged_deck_gives_an_error_and_leaves_the_open_deck_untouched():
    files, dirs = F.everything(damaged="holiday.pdeck")
    d = Driver(files=files, dirs=dirs).open_sample(4)
    deck = d.session.deck
    d.key("Ctrl+o").type("h").key("Enter")
    assert isinstance(d.app.stack.top, MessageBox) and d.app.stack.top.title == "CANNOT OPEN"
    assert d.session.deck is deck and d.session.path == DECKS + "/pitch.pdeck"


def test_a_read_only_folder_gives_an_error_and_keeps_the_star():
    files, dirs = F.everything()
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.platform.read_only.add(DECKS)
    d.click(*d.pixel_of("rect")).key("Right", "Ctrl+s")
    assert isinstance(d.app.stack.top, MessageBox) and d.app.stack.top.title == "CANNOT SAVE"
    assert d.session.modified


@pytest.mark.commit
def test_export_pngs_writes_one_file_per_slide_at_the_chosen_scale():
    files, dirs = F.everything(export=True)
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.key("Alt+f", "e", "p").type("e").key("Enter", "Tab", "Down", "Down", "Down", "Enter")   # scale: 3 down
    d.key("r")                                     # three of them are there already: Replace
    out = {p: v for p, v in d.platform.files.items() if p.startswith(DECKS + "/export/pitch-")}
    assert len(out) == 8
    assert png.size(out[DECKS + "/export/pitch-05.png"]) == (320 * 3, 180 * 3)


def test_f11_toggles_fullscreen_and_the_scale_follows_the_window():
    d = Driver()
    d.key("F11")
    assert not d.platform.fullscreen and d.app.scale() == 3
    d.key("F11")
    assert d.platform.fullscreen and d.app.scale() == 6


# -- Zoom (mouse wheel) -----------------------------------------------------------------------
def test_the_wheel_zooms_by_whole_numbers_about_the_pointer():
    from pixeldeck.doc.render import render_slide
    d = Driver().open_sample(4).move(200, 90)
    view = d.app.editor.view
    under = view.to_slide(200, 90)
    d.wheel(200, 90, -1, times=3)
    assert view.k == 4 and view.to_slide(200, 90) == under
    frame, slide = d.app.frame(), render_slide(d.session.slide)
    for cx, cy in ((0, 0), (77, 33), (319, 0), (0, 179), (150, 100)):     # not under the status readout
        if (cx, cy) != (200, 90) and not (190 <= cx <= 215 and 80 <= cy <= 105):
            assert frame.get(cx, cy) == slide.get(*view.to_slide(cx, cy))
    d.wheel(200, 90, -1, times=40)
    assert view.k == 16
    d.wheel(200, 90, 1, times=40)
    assert (view.k, view.ox, view.oy) == (1, 0, 0)


def test_zoomed_edges_stay_on_the_slide():
    d = Driver().open_sample(4)
    d.wheel(0, 0, -1, times=3)
    assert (d.app.editor.view.ox, d.app.editor.view.oy) == (0, 0)
    d.wheel(319, 179, -1, times=5)
    v = d.app.editor.view
    assert v.ox + v.shown()[0] <= 320 and v.oy + v.shown()[1] <= 180


def test_drawing_while_zoomed_works_in_slide_pixels():
    d = Driver().open_sample(4)
    d.wheel(160, 90, -1, times=3)                  # 4x
    v = d.app.editor.view
    a, b = v.to_slide(100, 60), v.to_slide(180, 120)
    d.key("r").drag((100, 60), (180, 120))
    rect = d.session.deck.slides[4].objects[-1]
    assert (rect.x, rect.y, rect.x + rect.w - 1, rect.y + rect.h - 1) == (*a, *b)


def test_selection_marks_stay_one_canvas_pixel_thin_when_zoomed():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("circle"))
    d.wheel(218, 58, -1)                           # 2x about the circle
    v = d.app.editor.view
    x, y, w, h = v.box(d.obj("circle").box())
    frame = d.app.frame()
    slide = render_slide(d.session.slide)
    step = marks.ants_phase(d.app.now)
    along = range(x + 6, x + 18)
    tosses = [marks._toss(i, y, step) for i in along]
    assert {0, 1} <= set(tosses)                                # ants on the top edge
    assert [frame.get(i, y) for i in along] == [noise_over(slide.get(*v.to_slide(i, y)), t)
                                                for i, t in zip(along, tosses)]
    assert frame.get(x + 6, y + 1) == slide.get(*v.to_slide(x + 6, y + 1))   # one pixel thin


def test_the_wheel_over_a_menu_scrolls_it_and_does_not_zoom():
    d = Driver(recent=[f"/home/user/decks/d{n}.pdeck" for n in range(30)]).open_sample(0)
    d.key("Alt+f").open_at("Open recent").point_at("1 d0.pdeck")
    x, y = d.app.pointer_pos
    d.wheel(x, y, 1, times=3)
    assert d.app.editor.view.k == 1 and d.app.stack.top.top.first == 3


def test_the_pencil_pointer_shows_the_tip_at_its_zoomed_size():
    from pixeldeck.pixels import shapes
    d = Driver().open_sample(0)
    d.session.tip = 2
    d.session.style = Style(ink=(255, 214, 64))
    d.key("p").move(161, 91).wheel(161, 91, -1, times=2)        # 3x, a 3 px round tip
    v = d.app.editor.view
    frame = d.app.frame()
    bx, by = v.block(*v.to_slide(161, 91))
    tip = {(bx + dx * 3 + i, by + dy * 3 + j) for dx, dy in shapes.pencil_tip(3) for i in range(3) for j in range(3)}
    ring = {(x + i, y + j) for x, y in tip for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))} - tip
    corners = {(x + i, y + j) for x, y in tip for i in (-1, 0, 1) for j in (-1, 0, 1)} - tip - ring
    zoomed = v.apply(__import__("pixeldeck.doc.render", fromlist=["x"]).render_slide(d.session.slide))
    assert all(frame.get(*p) == (255, 214, 64) for p in tip)       # the tip in the drawing color
    from pixeldeck.ui.pointers import contrasting
    assert all(frame.get(*p) == contrasting(zoomed.get(*p)) for p in ring)   # one canvas pixel of ring
    assert all(frame.get(*p) == zoomed.get(*p) for p in corners)   # its corners left out


# -- Pencil: two colors ------------------------------------------------------------------------
def test_the_pencil_draws_the_foreground_with_the_left_button_and_the_background_with_the_right():
    d = Driver().open_sample(0)
    d.session.style = Style(ink=(255, 214, 64))
    d.session.bg_ink = (40, 200, 90, 255)
    d.key("p").drag((40, 100), (60, 110))
    assert d.session.deck.slides[0].objects[-1].colors() == [(255, 214, 64, 255)]
    d.down(40, 120, button=3).move(60, 130).up(60, 130, button=3)
    sketch = d.session.deck.slides[0].objects[-1]              # the same sketch, now two colors
    assert sketch.KIND == "BITMAP" and (40, 200, 90, 255) in sketch.colors()
    assert render_slide(d.session.deck.slides[0]).get(50, 125) == (40, 200, 90)
    assert d.app.stack.top is d.app.editor                     # no right-click menu


def test_the_pencil_pointer_shows_the_left_buttons_color_and_x_swaps_the_two():
    """X swaps the two drawing colors, and the pointer shows the one the left
    button draws in."""
    d = Driver().open_sample(0)
    d.session.style = Style(ink=(255, 214, 64))
    d.session.bg_ink = (40, 200, 90, 255)
    d.key("p").move(100, 100)
    assert d.app.frame().get(100, 100) == (255, 214, 64)
    d.down(100, 100, button=3).up(100, 100, button=3).move(150, 40)
    assert d.app.frame().get(150, 40) == (255, 214, 64)       # still the left button's
    d.key("x")
    assert d.app.frame().get(150, 40) == (40, 200, 90)         # at once
    assert d.session.style.ink == (40, 200, 90, 255) and d.session.bg_ink == (255, 214, 64, 255)
    d.key("f", "x")                                            # the Floodfill tool too (with a bitmap made above)
    assert d.session.style.ink == (255, 214, 64, 255)
    d.key("s", "Esc", "x")                                     # not with other tools
    assert d.session.style.ink == (255, 214, 64, 255)
    d.key("r").right_click(150, 40)                            # other tools keep the menu
    assert d.app.stack.top is not d.app.editor


def test_the_right_button_selects_the_background_with_the_eyedropper_too_and_the_chooser_remembers_it():
    from pixeldeck.editor.pickers.color import ColorPicker
    d = Driver().open_sample(0)
    d.key("Alt+t", "c")
    p = d.app.stack.top
    assert isinstance(p, ColorPicker) and p.form == "pair" and p.which == 0
    d.key("Tab", "Tab", "Tab", "Tab", "Down")                  # past the squares: keys change the foreground: red - 1
    d.app.frame()
    from pixeldeck.editor.pickers.color import strip_box
    sx, sy, _sw, _sh = strip_box(*p.box[:2], 0)
    d.right_click(sx + 2, sy)                                  # right-click the top of brightness: background
    assert p.which == 1 and p.hsv()[2] == 255 and p.held[1][3] == 0   # the knob was there: still transparent
    d.key("Down")                                              # the keys now change the background's brightness
    d.key("Enter")
    assert d.session.style.ink == (254, 255, 255, 255)
    assert max(d.session.bg_ink[:3]) == 254 and d.session.color_last == 1
    d.key("p").drag((40, 40), (90, 60))                        # the left button draws: the chooser keeps its own
    d.key("c")
    d.app.frame()
    p = d.app.stack.top
    sx, sy, _sw, _sh = strip_box(*p.box[:2], 0)
    d.click(sx + 2, sy)                                        # the left button sets the color selected: the background
    assert p.which == 1 and max(p.held[1][:3]) == 255 and p.held[0] == (254, 255, 255, 255)
    d.click(p.box[0] + PAIR_X + 4, p.box[1] + PAIR_Y + 4)      # the foreground selected again
    d.key("e")
    expect = d.app.frame().get(30, 160)
    d.right_click(30, 160)                                     # the eyedropper's right button: the background too
    assert d.app.stack.top is p and p.which == 1 and p.held[1][:3] == expect


def test_the_drawing_colors_swap_and_their_squares_choose_which_one_changes():
    d = Driver().open_sample(0)
    d.session.style = Style(ink=(255, 214, 64))
    d.session.bg_ink = (40, 200, 90, 255)
    d.key("Alt+t", "c")
    p = d.app.stack.top
    frame = d.app.frame()
    px, py = p.box[0] + PAIR_X, p.box[1] + PAIR_Y
    assert frame.get(px + 3, py + 3) == (255, 214, 64)         # foreground in front, top-left
    assert frame.get(px + 22, py + 22) == (40, 200, 90)        # background behind, bottom-right
    d.click(px + 22, py + 22)
    assert p.which == 1
    d.key("x", "Enter")
    assert d.session.style.ink == (40, 200, 90, 255) and d.session.bg_ink == (255, 214, 64, 255)


# -- One selection for every kind ---------------------------------------------------------------
def test_every_kind_is_grabbed_by_the_same_corners_on_its_outermost_pixels():
    from pixeldeck.editor import marks
    d = Driver().open_sample(4)
    for tag in ("arrow", "rect", "circle", "star", "pen0"):
        o = d.obj(tag)
        x, y, w, h = o.box()
        assert [marks.grab_at(o.box(), *p) for p in ((x, y), (x + w - 1, y), (x, y + h - 1), (x + w - 1, y + h - 1))] \
            == ["nw", "ne", "sw", "se"], tag


def test_the_ants_and_the_pixel_outside_them_grab_the_walls_and_the_three_ants_by_a_corner_grab_it():
    from pixeldeck.editor import marks
    box = (10, 20, 30, 15)                      # x 10..39, y 20..34
    g = lambda x, y: marks.grab_at(box, x, y)
    assert [g(x, 20) for x in (10, 11, 12, 13, 25, 36, 37, 38, 39)] == \
        ["nw", "nw", "nw", "n", "n", "n", "ne", "ne", "ne"]                 # along the top ants
    assert [g(25, y) for y in (18, 19, 20, 21, 33, 34, 35, 36)] == ["", "n", "n", "", "", "s", "s", ""]
    assert g(9, 19) == "nw" and g(40, 35) == "se" and g(9, 23) == "w"     # just outside
    assert g(11, 21) == "" and g(25, 27) == ""                            # inside: free
    assert marks.grab_at((10, 20, 2, 15), 10, 25) == ""                   # no inside: grabbed whole


def test_an_object_too_small_to_have_an_inside_moves_when_its_edge_is_dragged():
    d = Driver()
    d.key("p").drag((20, 25), (40, 25)).key("s")     # a sketch 1 pixel tall
    pic = d.session.selected()[0]
    d.drag((40, 25), (50, 25))
    moved = d.session.selected()[0]
    assert moved.box() == (pic.box()[0] + 10, *pic.box()[1:]) and moved.rgba == pic.rgba


def test_a_side_is_moved_by_grabbing_the_ants():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("rect"))
    x, y, w, h = d.obj("rect").box()
    d.drag((x + w - 1, y + h // 2), (x + w + 9, y + h // 2 + 7))      # the right side
    assert d.obj("rect").box() == (x, y, w + 10, h)                   # only the width changed
    d.drag((x + w // 2, y), (x + w // 2, y - 5))                       # the top side
    assert d.obj("rect").box() == (x, y - 5, w + 10, h + 5)


def test_text_resized_by_its_box_snaps_to_whole_number_scales_and_keeps_its_corner():
    d = Driver().open_sample(3)
    d.click(*d.pixel_of("wide"))                    # WIDE, 4x1
    x, y, w, h = d.obj("wide").box()
    d.drag((x + w - 1, y + h - 1), (x + w - 1 - w // 2, y + h - 1 + 2 * h))
    t = d.obj("wide")
    assert (t.sx, t.sy) == (2, 3)
    assert t.box()[:2] == (x, y)                    # the top-left corner stayed


def test_a_bitmap_dragged_smaller_is_shown_at_a_whole_fraction_taking_pixels_without_blending():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("pen0"))
    pen = d.obj("pen0")
    x, y, w, h = pen.box()
    d.drag((x + w - 1, y + h - 1), (x + w - 1 - (w - w // 2), y + h - 1 - (h - h // 2)))
    small = d.obj("pen0")
    assert (small.w, small.h) == (pen.src_w // 2, pen.src_h // 2)
    assert small.rgba == pen.rgba and (small.src_w, small.src_h) == (pen.src_w, pen.src_h)
    shown = pen.image().resize(small.w, small.h)                 # what is drawn: pixels, not blends
    colors = {tuple(pen.rgba[i:i + 4]) for i in range(0, len(pen.rgba), 4)}
    assert all(tuple(shown.data[i:i + 4]) in colors for i in range(0, len(shown.data), 4))
    d.key("Alt+o", "u")                                               # untransform, as before
    assert (d.obj("pen0").w, d.obj("pen0").h) == (pen.src_w, pen.src_h)


def test_a_line_has_no_walls_its_outline_runs_along_it_and_its_ends_are_grabbed():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("arrow"))
    a = d.obj("arrow")
    ed = d.app.editor
    x, y, w, h = a.box()
    assert ed.pointer(x + w - 1, y) == "arrow"                     # the corner of its box is no wall
    assert ed.pointer(a.x1, a.y1) == "point"
    outline = ed.tool.selected_outline(ed)
    assert outline.pixels[0] == (a.x0, a.y0) and outline.pixels[-1] == (a.x1, a.y1)
    d.drag((a.x1, a.y1), (a.x1 + 20, a.y1 + 10))
    b = d.obj("arrow")
    assert (b.x0, b.y0, b.x1, b.y1) == (a.x0, a.y0, a.x1 + 20, a.y1 + 10)


# -- Pencil: + and - ----------------------------------------------------------------------------
def test_plus_and_minus_change_the_pencil_tip_and_the_draw_menu_shows_them():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("rect"))                      # a selection does not take the keys
    d.key("p")
    sizes = []
    for _ in range(7):                                # 9x9 at most
        sizes.append(d.app.editor.tool.status(d.app.editor))
        d.type("=")
    assert sizes == ["PENCIL 1x1", "PENCIL 2x2", "PENCIL 3x3", "PENCIL 5x5", "PENCIL 7x7", "PENCIL 9x9",
                     "PENCIL 9x9"]
    d.type("-")
    assert d.session.tip == 4
    d.type("_-----")
    assert d.session.tip == 0
    d.key("Alt+t")
    tip = [i for i in d.app.stack.top.top.items if i is not None and i.plain == "Tip size"][0]
    assert tip.key == "+ -"
    d.key("z")                                        # the same sizes, as a list
    assert [i.plain for i in d.app.stack.top.top.items if i is not None] == \
        ["1 px", "2 px", "3 px", "5 px", "7 px", "9 px"]
    d.key("5")                                        # each size's key is its own number
    assert d.session.tip == 3 and d.app.stack.top is d.app.editor


# -- Pencil: sketches ---------------------------------------------------------------------------
def test_pencil_strokes_join_the_selected_sketch_until_it_is_deselected():
    d = Driver().open_sample(0)
    slide = lambda: d.session.deck.slides[0]
    n = len(slide().objects)
    d.key("p").drag((40, 100), (60, 110)).drag((80, 100), (90, 130))
    assert len(slide().objects) == n + 1                       # one sketch, two strokes
    sketch = slide().objects[-1]
    assert sketch.box() == (40, 100, 51, 31) and d.session.selection == {sketch.id}
    d.key("Ctrl+z")
    assert slide().objects[-1].box() == (40, 100, 21, 11)       # undo: one stroke at a time
    d.key("Ctrl+y", "Esc", "Esc", "p")                          # deselected: a new sketch
    d.drag((150, 50), (160, 60))
    assert len(slide().objects) == n + 2
    d.key("s").click(40, 100).key("p")                          # select the first again, by a pixel of its own: it grows
    d.drag((30, 140), (35, 145))
    assert len(slide().objects) == n + 2 and slide().find(sketch.id).box()[3] == 46


def test_a_two_color_sketch_is_saved_and_read_back():
    d = Driver().open_sample(0)
    d.session.bg_ink = (40, 200, 90, 255)
    d.key("p").drag((40, 100), (60, 110))
    d.down(40, 120, button=3).move(60, 130).up(60, 130, button=3)
    deck = d.session.deck
    assert pdeck.loads(pdeck.dumps(deck)) == deck


# -- Groups -------------------------------------------------------------------------------------
@pytest.mark.commit
def test_ctrl_g_groups_the_selection_and_the_group_moves_resizes_and_takes_colors_as_one():
    d = Driver().open_sample(4)
    slide = lambda: d.session.deck.slides[4]
    n = len(slide().objects)
    rect, circle = d.obj("rect"), d.obj("circle")
    d.click(*d.pixel_of("rect")).down(*d.pixel_of("circle"), shift=True)
    d.up(*d.pixel_of("circle"))
    d.key("Ctrl+g")
    group = d.session.selected()[0]
    assert group.KIND == "GROUP" and len(slide().objects) == n - 1
    assert group.box() == union([rect.box(), circle.box()])
    assert d.app.editor.readout().startswith("GROUP")
    d.key("Right")                                         # moves as one
    g = d.session.selected()[0]
    assert [c.box()[0] for c in g.members] == [rect.box()[0] + 1, circle.box()[0] + 1]
    x, y, w, h = g.box()
    d.session.commit_slide(slide().replace_obj(g.resized((x, y, w * 2, h))), {g.id})
    g2 = d.session.selected()[0]
    assert g2.box()[2] in (2 * w - 1, 2 * w) and g2.members[1].box()[2] > circle.box()[2]
    d.app.editor.objects.restyle(width=3)                          # a width goes to both
    assert all(c.style.width == 3 for c in d.session.selected()[0].members)
    assert pdeck.loads(pdeck.dumps(d.session.deck)) == d.session.deck
    d.key("Ctrl+g")                                        # and apart again, with fresh ids
    parts = d.session.selected()
    assert [p.KIND for p in parts] == [rect.KIND, circle.KIND] and len(slide().objects) == n
    assert len({o.id for o in slide().objects}) == n
    d.key("Ctrl+z", "Ctrl+z", "Ctrl+z", "Ctrl+z")
    assert len(slide().objects) == n - 1                   # back to the group


def test_the_slide_title_stays_out_of_a_group():
    d = Driver().open_sample(4)
    slide = d.session.deck.slides[4]
    d.key("Ctrl+a", "Ctrl+g")
    after = d.session.deck.slides[4]
    assert after.title_id == slide.title_id and after.title_obj is not None
    assert len(after.objects) == 2


# -- Rotating ------------------------------------------------------------------------------------
def _mask(obj):
    """The pixels an object draws, relative to its box's top-left."""
    r = obj.raster()
    r.covers(0, 0)
    x, y, _w, _h = obj.box()
    return {(px - x, py - y) for px, py in r._cover}


@pytest.mark.commit
def test_quarter_rotations_are_exact_for_every_kind_and_four_come_back_to_the_start():
    d = Driver().open_sample(4)
    slide0 = d.session.deck.slides[4]
    d.key("Ctrl+a")
    d.key("Ctrl+r", "Ctrl+r", "Ctrl+r", "Ctrl+r")
    assert d.session.deck.slides[4] == slide0                 # exactly as it was
    d.key("Ctrl+r", "Ctrl+l")
    assert d.session.deck.slides[4] == slide0
    for tag in ("rect", "circle", "star", "arrow", "pen0", "title"):
        d.session.select({d.obj(tag).id})
        before = d.obj(tag)
        d.key("Ctrl+r")
        after = d.obj(tag)
        bx, by, bw, bh = before.box()
        assert abs(after.box()[2] - bh) <= 1 and abs(after.box()[3] - bw) <= 1, tag
        if tag in ("pen0", "title"):                          # bitmaps and text: their own pixels, rotated
            assert _mask(after) == {(bh - 1 - y, x) for x, y in _mask(before)}, tag
        d.key("Ctrl+l")
        assert d.obj(tag) == before, tag


@pytest.mark.commit
def test_flips_twice_come_back_and_a_rotated_bitmap_saves_and_reads_back():
    d = Driver().open_sample(6)
    d.click(*d.pixel_of("slime4"))
    before = d.session.selected()[0]
    d.key("Alt+o", "r", "h")                                  # Rotate > Flip horizontal
    flipped = d.session.selected()[0]
    assert flipped.flip and flipped.box() == before.box()
    d.key("Alt+o", "r", "h")
    assert d.session.selected()[0] == before
    d.key("Ctrl+r")
    assert pdeck.loads(pdeck.dumps(d.session.deck)) == d.session.deck


def test_dragging_the_round_handle_rotates_to_any_angle_and_shift_keeps_to_15_degrees():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("rect"))
    rect = d.session.selected()[0]
    tx, ty = marks.rotation_handle_at(rect.box())
    cx, cy = rect.pivot()
    d.down(tx, ty).move(int(cx + 40), int(cy - 30))
    a = d.app.editor.tool.angle
    assert 40 <= a <= 70
    d.move(int(cx + 40), int(cy - 30), shift=True)
    assert d.app.editor.tool.angle % 15 == 0
    d.up(int(cx + 40), int(cy - 30))
    rotated = d.session.selected()[0]
    assert rotated.KIND == "RECT" and rotated.angle == d.app.editor.tool.angle and rotated.style == rect.style
    d.key("Ctrl+z")
    assert d.session.selected()[0] == rect


# -- Clipboard: pictures ------------------------------------------------------------------------
@pytest.mark.commit
def test_select_pixels_copies_the_bitmaps_own_pixels_and_other_programs_get_a_png():
    from pixeldeck.pixels import png
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("pen2"))
    bx, by, bw, bh = d.obj("pen2").box()
    d.key("q").drag((bx - 5, by - 5), (bx + 9, by + 200))      # past the bitmap: cut to it
    assert d.app.editor.marquee() == (bx, by, 10, bh)
    d.key("Ctrl+c")
    img = png.read(d.platform.clipboard_png)
    assert (img.w, img.h) == (10, bh)
    assert img.data == d.obj("pen2").pixels_in((bx, by, 10, bh)).data     # its own pixels, see-through kept
    d.key("Esc", "s", "Ctrl+v")                                # our own copy: a bitmap of it
    pasted = d.session.selected()[0]
    assert pasted.KIND == "BITMAP" and pasted.box()[2:] == (10, bh)
    assert d.app.editor.marquee() is None


@pytest.mark.commit
def test_a_screenshot_is_the_whole_screen_as_shown_and_pastes_as_a_full_size_bitmap():
    from pixeldeck.pixels import png
    d = Driver().open_sample(4)
    d.move(150, 90)                                            # the pointer is on the screen too
    shown = d.app.frame()
    d.key("F12")
    img = png.read(d.platform.clipboard_png)
    assert (img.w, img.h) == (320, 180)
    assert all(tuple(img.data[(j * 320 + i) * 4:(j * 320 + i) * 4 + 3]) == shown.get(i, j)
               for j in range(180) for i in range(320))
    d.key("Ctrl+v")
    pasted = d.session.selected()[0]
    assert pasted.KIND == "BITMAP" and pasted.box() == (0, 0, 320, 180)


@pytest.mark.commit
def test_a_screenshot_with_a_menu_open_has_the_menu_in_it_and_the_menu_stays_open():
    from pixeldeck.pixels import png
    d = Driver().open_sample(4).key("Alt+e")
    top = d.app.stack.top
    shown = d.app.frame()
    d.key("F12")
    img = png.read(d.platform.clipboard_png)
    assert d.app.stack.top is top
    assert all(tuple(img.data[(j * 320 + i) * 4:(j * 320 + i) * 4 + 3]) == shown.get(i, j)
               for j in range(180) for i in range(320))


@pytest.mark.commit
def test_pasting_our_own_picture_never_reads_its_bytes_as_text():
    """On Tk the picture's bytes come back as text ("0x89 0x50 ...") next to
    it on the clipboard. Pasting our own picture must not paste that text."""
    d = Driver().open_sample(4)
    n = len(d.session.deck.slides[4].objects)
    d.key("F12")
    d.platform.clipboard_text = "0x89 0x50 0x4e 0x47"
    d.key("Ctrl+v")
    assert [o.KIND for o in d.session.selected()] == ["BITMAP"]
    assert len(d.session.deck.slides[4].objects) == n + 1


@pytest.mark.commit
def test_copy_as_bitmap_is_see_through_around_the_objects_and_paste_takes_other_programs_pictures():
    from pixeldeck.pixels import png
    d = Driver().open_sample(4)
    n = len(d.session.deck.slides[4].objects)
    d.click(*d.pixel_of("circle"))
    circle = d.session.selected()[0]
    d.key("Ctrl+b")
    img = png.read(d.platform.clipboard_png)
    assert (img.w, img.h) == circle.box()[2:]
    assert img.data[3] == 0                                    # the box's corner is outside the circle
    d.key("Ctrl+v")
    assert d.session.selected()[0].KIND == "BITMAP"
    other = png.write_rgba(__import__("pixeldeck.pixels.surface", fromlist=["Image"]).Image(
        3, 2, bytes([255, 0, 0, 255] * 6)))
    d.platform.clipboard_png = other                           # another program copied a picture
    d.key("Ctrl+v")
    got = d.session.selected()[0]
    assert got.KIND == "BITMAP" and got.box()[2:] == (3, 2)
    assert len(d.session.deck.slides[4].objects) == n + 2
    d.click(*d.pixel_of("rect")).key("Ctrl+c")                 # copying here again: ours comes first
    d.key("Ctrl+v")
    assert d.session.selected()[0].KIND == "RECT"


def test_rotated_text_is_upright_while_typed_in_and_rotated_again_after():
    d = Driver().open_sample(4)
    d.session.select({d.obj("title").id})
    d.key("Ctrl+r")
    rotated = d.obj("title")
    assert rotated.angle == 90
    d.key("Enter")                                            # edit it
    assert d.app.editor.typing.obj.angle == 0 and not d.app.editor.typing.obj.flip
    d.type(" X")
    assert d.app.editor.typing.obj.angle == 0
    d.key("Esc")
    t = d.obj("title")
    assert t.angle == 90 and t.text == rotated.text + " X"
    d.key("Ctrl+z")                                           # each undo step is rotated too
    assert d.obj("title").angle == 90 and d.obj("title").text == rotated.text + " "
    d.key("Ctrl+z")
    assert d.obj("title") == rotated


def test_esc_clears_the_selection_before_it_opens_the_title_menu():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("rect"))
    d.key("Esc")
    assert not d.session.selection and type(d.app.stack.top).__name__ == "Editor"
    d.key("Esc")
    assert type(d.app.stack.top).__name__ == "TitleMenu"


# -- Bitmaps: the pencil draws in any bitmap --------------------------------------------------
@pytest.mark.commit
def test_the_pencil_draws_in_a_pasted_bitmap_and_a_clear_color_clears_pixels():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("circle")).key("Ctrl+b", "Ctrl+v")
    pic = d.session.selected()[0]
    x, y, w, h = pic.box()
    n = len(d.session.deck.slides[4].objects)
    d.session.style = Style(ink=(255, 0, 0))
    d.key("p").drag((x + 5, y + 5), (x + 15, y + 5))
    after = d.session.selected()[0]
    assert after.id == pic.id and len(d.session.deck.slides[4].objects) == n
    assert render_slide(d.session.deck.slides[4]).get(x + 10, y + 5) == (255, 0, 0)
    d.session.bg_ink = (0, 0, 0, 0)                             # right button: see-through
    d.down(x + 10, y + 5, button=3).up(x + 10, y + 5, button=3)
    cleared = d.session.selected()[0]
    o = 4 * (5 * cleared.src_w + 10)
    assert cleared.rgba[o + 3] == 0 and cleared.box() == after.box()


@pytest.mark.commit
def test_a_rotated_stretched_bitmap_is_drawn_in_upright_and_pixel_for_pixel():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("circle")).key("Ctrl+b", "Ctrl+v")
    pic = d.session.selected()[0]
    x, y, w, h = pic.box()
    stretched = pic.resized((x, y, 2 * w, 2 * h)).rotated(90, *pic.resized((x, y, 2 * w, 2 * h)).pivot())
    d.session.commit_slide(d.session.deck.slides[4].replace_obj(stretched), {pic.id})
    d.key("p")
    up = stretched.upright()
    ux, uy = up.x, up.y
    d.down(ux + 3, uy + 3)                                      # drawing: shown upright, own size
    shown = d.session.base.slides[4].find(pic.id)
    assert (shown.w, shown.h, shown.angle) == (pic.src_w, pic.src_h, 0)
    d.up(ux + 3, uy + 3)
    d.key("s")                                                  # another tool: shown as before
    back = d.session.selected()[0]
    assert back.angle == 90 and (back.w, back.h) == (2 * w, 2 * h)
    assert back.rgba != pic.rgba and back.src_w == pic.src_w   # the new pixel, in its own pixels
    d.key("Ctrl+z")
    assert d.session.selected()[0] == stretched


@pytest.mark.commit
def test_choosing_the_pencil_shows_a_selected_rotated_bitmap_upright_at_once():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("circle")).key("Ctrl+b", "Ctrl+v", "Ctrl+r")
    rotated = d.session.selected()[0]
    d.session.mark_saved(d.session.path)
    d.key("p")                                                  # no click yet
    shown = d.session.base.slides[4].find(rotated.id)
    assert shown.angle == 0 and (shown.w, shown.h) == (rotated.src_w, rotated.src_h)
    assert not d.session.modified                               # only shown differently
    d.session.style = Style(ink=(255, 0, 0))
    d.click(shown.x + 2, shown.y + 1)                            # lands exactly where aimed
    assert render_slide(d.session.base.slides[4]).get(shown.x + 2, shown.y + 1) == (255, 0, 0)
    d.key("s")
    assert d.session.selected()[0].angle == 90 and d.session.modified


@pytest.mark.commit
def test_editing_1_to_1_says_so_esc_steps_out_keeping_the_strokes_and_enter_goes_back_in():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("circle")).key("Ctrl+b", "Ctrl+v", "Ctrl+r")
    rotated = d.session.selected()[0]
    d.key("p")
    ed = d.app.editor
    assert ed.sketching.one_to_one and ed.note() == "EDITING 1:1" and ed.note_keys() == [("Esc", "done")]
    shown = d.session.base.slides[4].find(rotated.id)
    d.click(shown.x + 2, shown.y + 1).click(shown.x + 4, shown.y + 1)
    d.key("Esc")                                                # done: out to the object
    kept = d.session.deck.slides[4].find(rotated.id)
    assert kept.angle == 90 and kept.rgba != rotated.rgba and d.session.selection == {rotated.id}
    assert ed.sketching is None and d.session.tool == "select"
    d.key("Enter")                                              # back in, with the Pencil
    assert d.session.tool == "pencil" and ed.sketching.one_to_one
    d.key("Esc", "Esc")                                         # out, then deselected
    assert not d.session.selection


def test_drawing_a_plain_sketch_shows_no_editing_1_to_1_box():
    d = Driver().open_sample(0)
    d.key("p").drag((40, 100), (60, 110))
    assert d.app.editor.sketching is not None and not d.app.editor.sketching.one_to_one


def test_a_name_line_starts_with_the_keys_blue_and_its_cursor_blinks():
    """Save as (and every dialog with a name line) opens with the keys on
    the name: Enter saves under it; Tab gives the keys to the folders."""
    from pixeldeck.ui.layers import caret_on
    d = Driver().open_sample(0).at(1000)
    assert d.app.next_wake() is None                 # nothing moves on this slide
    d.key("Alt+f", "a")
    dialog = d.app.stack.top
    assert isinstance(dialog, FileDialog) and dialog.focus == "name"
    assert caret_on(dialog.blink_from, 1000) and not caret_on(dialog.blink_from, 1600)
    assert d.app.next_wake() == 500                  # the program wakes to blink it
    d.at(1600).type("x")                             # a key shows the cursor again at once
    assert caret_on(dialog.blink_from, 1600)
    d.key("Tab")
    assert dialog.focus == "list"
