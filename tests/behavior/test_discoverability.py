"""Making features easy to find, one or more tests per item, named by
the item's number (3, 5, 6, 10, 11, 12)."""

import pytest

from pixeldeck.editor.help import HelpBox, topic

from devtools.driver import Driver

pytestmark = pytest.mark.commit


def box(d) -> HelpBox:
    top = d.app.stack.top
    assert isinstance(top, HelpBox), type(top).__name__
    return top


def highlighted(d) -> str:
    level = d.app.stack.top.top
    return level.items[level.selected].plain


# -- 3. `?` explains the menu row asked about ---------------------------------------------------
def test_3_the_pointer_on_a_gray_row_is_what_help_explains_and_it_starts_with_what_it_needs():
    d = Driver()
    d.key("Alt+t").point_at("Pencil").point_at("Floodfill").key("?")
    assert box(d).title == "FLOODFILL"
    assert box(d).text.startswith("Select one bitmap or GIF to floodfill its pixels.\n")   # a paragraph of its own


def test_3_a_right_click_menu_with_no_row_explains_menus_under_its_own_heading():
    d = Driver()
    d.right_click(160, 100).key("?")
    assert box(d).title == "SLIDE 1 OF 1"
    assert box(d).text == topic("menu")["text"]


def test_3_fill_by_the_keys_alone_explained_while_gray_then_used_once_a_bitmap_is_selected():
    d = Driver()
    d.key("Alt+t")
    for _ in range(8):
        d.key("Down")
    assert highlighted(d) == "Floodfill"
    d.key("Enter")                                     # gray: nothing happens
    assert highlighted(d) == "Floodfill" and d.session.tool == "select"
    d.key("?")
    assert box(d).title == "FLOODFILL" and box(d).text.startswith("Select one bitmap or GIF")
    d.key("Esc", "Esc")                                # the help, then the menu
    d.key("p").drag((100, 80), (120, 90))              # a sketch, selected
    d.key("Alt+t")
    for _ in range(8):
        d.key("Down")
    d.key("Enter")
    assert d.session.tool == "fill"


def test_3_a_gray_rows_letter_highlights_it_and_runs_nothing():
    d = Driver()
    d.key("Alt+t", "f")
    assert highlighted(d) == "Floodfill" and d.session.tool == "select"
    d.key("?")
    assert box(d).title == "FLOODFILL"


def test_3_right_on_a_gray_submenu_opens_nothing_and_stays_in_the_menu():
    d = Driver()
    d.key("Alt+o", "Down")
    assert highlighted(d) == "Order"
    d.key("Right")
    chain = d.app.stack.top
    assert chain.name == "Object" and len(chain.levels) == 1
    d.key("?")
    assert box(d).text.startswith("Select objects to change their order.\n")


def test_3_the_pointer_gives_help_focus_in_a_parent_menu_and_the_next_key_takes_it_back():
    d = Driver()
    d.key("Alt+f").open_at("Export")
    d.point_at("Selected GIF...").key("?")
    assert box(d).text.startswith("Select one GIF to export its animation.\n")
    d.key("Esc")
    d.point_at("Open recent").key("?")                 # the File menu, under the open submenu
    assert box(d).title == "OPEN RECENT"
    d.key("Esc")
    d.key("Down")                                      # the keys: the submenu again, GIF to PDF
    d.key("?")
    assert box(d).title == "DECK AS PDF"


def test_3_a_gray_row_is_drawn_dim_on_its_highlight():
    from pixeldeck.ui import theme as T
    d = Driver()
    d.key("Alt+t").point_at("Floodfill")
    frame = d.app.frame()
    level = d.app.stack.top.top
    x, y, w, h = level.rows[level.selected]
    colors = {frame.get(px, py)[:3] for px in range(x + 1, x + w - 1) for py in range(y, y + h)}
    assert tuple(T.SEL) in colors and tuple(T.SEL_GRAYED) in colors
    assert tuple(T.SEL_TEXT) not in colors and tuple(T.HOT) not in colors


def test_3_every_entry_that_can_be_gray_says_what_it_needs():
    from pixeldeck.editor import menus
    from pixeldeck.editor.actions import ACTIONS
    from pixeldeck.editor.actions.registry import always
    from pixeldeck.editor.tools import TOOLS
    can_be_gray = {f"tool.{t.name}" for t in TOOLS if t.needs_bitmap}
    for names in menus.every_menu().values():
        for n in names:
            if n is None or n.startswith("tool."):
                continue
            if ACTIONS[n].applies is not always or ACTIONS[n].needs:
                can_be_gray.add(n)
    missing = sorted(n for n in can_be_gray if not topic(ACTIONS[n].topic)["gray"])
    assert not missing, missing


# -- 5. The drawing model the hints are for ----------------------------------------------------
def test_5_a_row_of_rectangles_each_its_own_object_the_fill_changed_for_the_next_one():
    d = Driver().key("r")
    d.drag((20, 40), (50, 70)).key("r").drag((60, 40), (90, 70))
    assert len(d.session.slide.objects) == 2               # two gestures, two objects
    d.key("Esc", "r", "Alt+o", "n", "c", "Right", "Enter")  # nothing selected: the next one's fill
    d.drag((100, 40), (130, 70))
    objs = d.session.slide.objects
    assert len(objs) == 3 and d.session.tool == "select"  # each finished shape: the Select tool
    assert objs[2].style.fill != objs[1].style.fill and objs[0].style == objs[1].style


def test_5_pencil_strokes_build_one_sketch_and_esc_esc_p_starts_another():
    d = Driver().key("p")
    d.drag((20, 100), (40, 110)).drag((50, 100), (70, 120))
    assert len(d.session.slide.objects) == 1
    d.key("Esc", "Esc", "p").drag((200, 100), (220, 110))
    assert len(d.session.slide.objects) == 2


# -- 10. File > Export says what each entry writes out -------------------------------------------
@pytest.mark.parametrize("select", ["nothing", "several", "gif"])
def test_10_the_export_labels_fit_beside_the_file_menu_with_their_letters(select):
    d = Driver().open_sample(4 if select == "several" else 6)
    if select == "several":
        d.click(*d.pixel_of("star")).click(*d.pixel_of("circle"), shift=True)
    elif select == "gif":
        d.click(*d.pixel_of("slime1"))
    d.key("Alt+f").open_at("Export")
    d.app.frame()
    file, export = d.app.stack.top.levels
    assert [(i.plain, i.letter) for i in export.items] == [
        ("All slides as PNGs...", "P"), ("Selected GIF...", "G"), ("Deck as PDF...", "D"),
        ("Deck as HTML...", "H"), ("Selection as image...", "I")]
    fx, fy, fw, fh = file.box()
    x, y, w, h = export.box()
    assert x == fx + fw - 1 and x + w <= 320 - 1          # beside File, on the screen
    gray = {i.plain: i.disabled for i in export.items}
    assert gray["Selected GIF..."] == (select != "gif")
    assert gray["Selection as image..."] == (select == "nothing")


def test_10_alt_f_e_and_the_letters_still_reach_each_export():
    d = Driver().open_sample(4)
    d.key("Alt+f", "e", "p")
    assert type(d.app.stack.top).__name__ == "FileDialog"
    d.key("Esc", "Alt+f", "e", "d")
    assert type(d.app.stack.top).__name__ == "FileDialog"


# -- 11. Presentation controls on demand ----------------------------------------------------------
def presenting(d):
    return d.app.player


def test_11_question_mark_shows_the_card_over_the_slide_and_hides_it_again():
    d = Driver().open_sample(2).at(1000).key("F5")
    bare = d.frame()
    d.key("?")
    assert presenting(d).card and d.frame() != bare
    d.key("?")
    assert not presenting(d).card and d.frame() == bare


def test_11_while_the_card_shows_nothing_moves_and_esc_still_returns_to_editing():
    d = Driver().open_sample(2).at(1000).key("F5", "?")
    for k in ("Right", "Space", "PgDn", "Enter", "End", "Left", "Home"):
        d.key(k)
    d.click(100, 100).right_click(100, 100)
    assert presenting(d).n == 0 and presenting(d).card
    d.key("Esc")
    assert d.app.mode == "editor" and d.session.slide_no == 0


def test_11_on_a_one_slide_deck_and_on_the_last_slide_the_card_keeps_the_place():
    d = Driver().at(1000).key("F5", "?", "?", "Right")
    assert d.app.mode == "present" and presenting(d).n == 0
    d = Driver().open_sample(0).at(1000).key("Shift+F5", "End", "?", "Right", "?")
    last = len(d.session.deck.slides) - 1
    assert presenting(d).n == last and not presenting(d).card


def test_11_the_slides_playback_clock_and_a_transition_run_on_under_the_card():
    d = Driver().open_sample(6).at(1000).key("Shift+F5")
    shown_at = presenting(d).shown_at
    d.at(1300).key("?").at(1700).key("?")
    assert presenting(d).shown_at == shown_at
    d.at(2000).frame()
    plain = Driver().open_sample(6).at(1000).key("Shift+F5").at(2000)
    assert d.frame() == plain.frame()                  # the GIFs are where they would be anyway
    d = Driver().open_sample(1).at(1000).key("Shift+F5", "Right").at(1100).key("?")   # a dissolve
    assert presenting(d).animating() and presenting(d).card
    d.at(1100 + 600).frame()
    assert not presenting(d).animating() and presenting(d).n == 2


def test_11_present_and_present_here_say_how_to_see_the_keys():
    for name in ("slide.present", "slide.present_here"):
        assert "press ? for a card of the keys" in topic(name)["text"]


# -- 6. One gesture hint where it fits ---------------------------------------------------------------
from pixeldeck.editor import placing                       # noqa: E402
from pixeldeck.editor.editor import PENCIL_HINT_MS          # noqa: E402
from pixeldeck.ui.widgets import hint_line_box              # noqa: E402

HELP = ("?", "help")


def hint(d):
    d.app.frame()
    return d.app.editor.hint()


def hint_box(d):
    ed = d.app.editor
    corner, top = ed.hint_corner()
    return hint_line_box(ed.hint(), corner=corner, top=top)


def test_6_dragging_a_rectangle_says_shift_makes_it_square_until_it_is_let_go():
    d = Driver().open_sample(2).key("r").down(100, 60).move(130, 80)
    assert hint(d) == [("Shift", "square"), HELP]
    d.up(130, 80)
    assert hint(d) is None


def test_6_resizing_a_bitmap_or_a_hard_text_that_snaps_says_ctrl_frees_it_and_a_smooth_text_says_nothing():
    d = Driver().open_sample(6)
    obj = d.obj("slime4")
    x, y, w, h = d.app.editor.view.box(obj.box())
    d.click(x + w // 2, y + h // 2)
    d.down(x + w - 1, y + h - 1).move(x + w + 20, y + h + 20)
    assert hint(d) == [("Ctrl", "free resize"), HELP]
    d.up(x + w + 20, y + h + 20)
    assert hint(d) is None
    for smooth, said in ((False, [("Ctrl", "free resize"), HELP]), (True, None)):
        d = Driver().open_sample(3)
        d.click(*d.pixel_of("wide"))
        if smooth:
            d.key("Alt+o", "s", "p", "Left", "Enter")             # Text style: Pixels, Soft
        assert d.obj("wide").smooth == smooth
        x, y, w, h = d.app.editor.view.box(d.obj("wide").box())
        d.down(x + w - 1, y + h - 1).move(x + w + 30, y + h + 10)
        assert hint(d) == said


def test_6_choosing_the_pencil_says_what_its_right_button_draws_for_a_moment():
    d = Driver().open_sample(2).at(1000).key("p")             # (a bare slide's own hint comes first)
    assert hint(d) == [("Rt.clk.", "erase"), HELP]          # the background color starts clear
    d.at(1000 + PENCIL_HINT_MS)
    assert hint(d) is None
    assert d.app.next_wake() is None or d.app.next_wake() > 0
    d.key("x")                                                  # swap: the right button has the ink now
    assert hint(d) == [("Rt.clk.", "background"), HELP]


def test_6_a_marquee_says_how_to_move_its_outline_and_that_c_fills():
    d = Driver().open_sample(4)
    x, y, w, h = d.app.editor.view.box(d.obj("pen0").box())
    d.click(*d.pixel_of("pen0"))                                # the bitmap, as drawn
    d.key("q").drag((x + 2, y + 2), (x + 10, y + 10))
    assert hint(d) == [("Ctrl+Shift+drag", "move outline"), ("C", "color"), HELP]
    d.drag((20, 20), (40, 30))                                  # off the bitmap: nothing chosen
    assert d.app.editor.marquee() is None
    assert hint(d) == [("Shift", "add"), ("Ctrl/Rt.clk.", "remove"), HELP]
    d.drag((x + 2, y + 2), (x + 10, y + 10)).key("Esc")         # nothing chosen: what Shift and Ctrl do
    assert hint(d) == [("Shift", "add"), ("Ctrl/Rt.clk.", "remove"), HELP]
    d.key("s")
    assert hint(d) is None


def test_6_the_secondary_hint_goes_first_when_space_is_tight():
    d = Driver().open_sample(4)
    x, y, w, h = d.app.editor.view.box(d.obj("pen0").box())
    d.click(*d.pixel_of("pen0")).key("q").drag((x + 2, y + 2), (x + 10, y + 10))
    ed = d.app.editor
    ed.hint_fits = lambda line, edited=True: len(line) < 3   # as if the long line fitted nowhere
    assert ed.hint() == [("C", "color"), HELP]
    ed.hint_fits = lambda line, edited=True: False           # nor the short one
    assert ed.hint() is None


def test_6_the_hint_covers_what_is_drawn_in_when_no_corner_is_clear_of_it():
    # What is on the slide never hides a hint: zoomed in until the bitmap
    # fills the screen, the Pencil still says what its right button draws,
    # in a corner clear of the pointer.
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("pen2"))                                # 17 px tall: 272 at 16x
    for _ in range(20):
        d.wheel(*d.pixel_of("pen2"), -1)                        # zoomed in: the bitmap fills the screen
    d.at(5000).key("p")
    assert d.app.editor.pencil_hint_until > d.app.now
    assert hint(d) == [("Rt.clk.", "erase"), HELP]
    for at in ((40, 175), (40, 4)):                             # the pointer by either corner
        d.move(*at)
        assert hint(d) is not None and placing.gap(hint_box(d), at) > placing.FLEES


def test_6_selected_pixels_keep_their_hint_over_a_picture_that_fills_the_screen():
    # By color anywhere in a bitmap zoomed to fill the screen: the hint
    # line still says how the outline moves and that C fills.
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen2")
    d.click(x, y).key("a").click(x, y)
    for _ in range(20):
        d.wheel(x, y, -1)
    d.move(160, 90)
    assert d.app.editor.tool.region is not None
    assert hint(d) == [("Ctrl+Shift+drag", "move outline"), ("C", "color"), HELP]


@pytest.mark.parametrize("zoom", [0, 15])                  # 1x and 16x
@pytest.mark.parametrize("to", [(4, 4), (316, 4), (4, 176), (316, 176)])
def test_6_a_rectangle_dragged_to_any_corner_keeps_its_hint_on_screen_and_clear(zoom, to):
    d = Driver().open_sample(2)
    for _ in range(zoom):
        d.wheel(160, 90, -1)
    assert d.app.editor.view.k == zoom + 1
    d.key("r").down(160, 90)
    for step in range(1, 5):
        d.move(160 + (to[0] - 160) * step // 4, 90 + (to[1] - 90) * step // 4)
    ed = d.app.editor
    if hint(d) is None:
        return                                                  # no room: none is fine
    x, y, w, h = box = hint_box(d)
    assert 0 <= x and x + w <= 320 and 0 <= y and y + h <= 180
    for tag in ed.measure_boxes():
        assert not placing.reaches(box, tag)
    assert placing.gap(box, d.app.pointer_pos) > placing.FLEES
    for part in ed.status_boxes(*ed.status_corner()):
        assert not placing.reaches(box, part)
    before = hint_box(d)
    d.move(*d.app.pointer_pos)                                  # the pointer rests: it settles
    assert hint_box(d) == before


def test_6_with_the_readout_faded_the_hint_still_leaves_its_corner_for_the_pointer():
    d = Driver().open_sample(4)
    x, y, w, h = d.app.editor.view.box(d.obj("pen0").box())
    d.click(*d.pixel_of("pen0")).key("q").drag((x + 2, y + 2), (x + 10, y + 10))
    d.at(10000).move(200, 60)
    assert not d.app.editor.status_shown()                      # the readout has faded
    assert d.app.editor.hint_corner()[0] == "sw"
    d.move(20, 174)                                             # the pointer goes to the hint
    assert d.app.editor.hint_corner()[0] == "nw"
    assert placing.gap(hint_box(d), d.app.pointer_pos) > placing.FLEES


def test_6_with_the_menu_bar_up_the_hint_keeps_below_it_and_clear_of_the_readout():
    d = Driver().open_sample(4)
    x, y, w, h = d.app.editor.view.box(d.obj("pen0").box())
    d.click(*d.pixel_of("pen0")).key("q").drag((x + 2, y + 2), (x + 10, y + 10))
    d.move(20, 174).hold("Alt")
    ed = d.app.editor
    box = hint_box(d)
    assert hint(d) is not None and box[1] > 10                  # below the bar
    for part in ed.status_boxes(*ed.status_corner()):
        assert not placing.reaches(box, part)


def test_6_while_a_gifs_frames_are_edited_its_own_hint_comes_first():
    d = Driver().open_sample(6)
    d.click(*d.pixel_of("slime4")).key("Enter").at(3000).key("p")
    assert d.app.editor.gif_editing is not None
    assert ("Rt.clk.", "erase") not in (hint(d) or [])


# -- 12. Search inside help --------------------------------------------------------------------------
from pixeldeck.editor.help import POINTER_HINT, SEARCH, HelpPointer, HelpSearch   # noqa: E402


def searching(d) -> HelpSearch:
    top = d.app.stack.top
    assert isinstance(top, HelpSearch), type(top).__name__
    return top


def test_12_the_help_pointer_and_every_box_of_help_say_slash_searches():
    d = Driver().move(200, 60).key("?")
    assert d.app.editor.hint() == POINTER_HINT and SEARCH in POINTER_HINT
    assert hint_line_box(POINTER_HINT)[2] <= 320
    d.key("Esc", "Alt+f", "?")
    assert SEARCH in box(d).keys


def test_12_from_a_blank_slide_eraser_finds_how_to_erase_by_the_keys_alone():
    d = Driver().key("?", "/").type("eraser")
    s = searching(d)
    assert s.found[0].name == "Pencil" and s.found[0].shortcut == "P"
    assert s.found[0].route == "Tools > Pencil"
    d.key("Enter")
    assert box(d).title == "PENCIL" and "right-click erases" in box(d).text
    d.key("Esc")                                         # back to the list, as it was
    assert searching(d).query == "eraser" and searching(d).selected == 0
    d.key("Esc")                                         # back to the help pointer
    assert isinstance(d.app.stack.top, HelpPointer)
    d.key("Esc")
    assert d.app.stack.top is d.app.editor


def test_12_from_a_gray_fill_row_make_a_gif_finds_add_frame_and_backs_out_to_the_fill_row():
    d = Driver()
    d.key("Alt+t")
    for _ in range(8):
        d.key("Down")
    d.key("?", "/").type("make a GIF")
    assert [e.topic for e in searching(d).found[:2]] == ["frame.add", "obj.edit_frames"]
    d.key("Enter")
    assert "converts it into a GIF" in box(d).text
    d.key("Esc", "Esc")                                  # the result, the search
    assert box(d).title == "FLOODFILL"
    d.key("Esc")
    assert highlighted(d) == "Floodfill"


def test_12_down_and_enter_choose_and_returning_keeps_the_highlighted_row():
    d = Driver().key("?", "/").type("export")
    d.key("Down", "Down")
    chosen = searching(d).found[2]
    d.key("Enter")
    assert box(d).text == topic(chosen.topic)["text"]
    d.key("Esc")
    assert searching(d).selected == 2 and searching(d).query == "export"


def test_12_aliases_that_lead_to_one_topic_are_listed_once():
    d = Driver().key("?", "/").type("paste")
    topics_found = [e.topic for e in searching(d).found]
    assert topics_found.count("edit.paste") == 1          # Paste and Paste here


def test_12_names_rank_ahead_of_a_word_buried_in_a_paragraph():
    d = Driver().key("?", "/").type("fill")
    names = [e.name for e in searching(d).found[:4]]
    assert sorted(names[:3]) == ["Fill with color", "Floodfill", "Interior"]


def test_12_an_empty_query_browses_and_an_unmatched_one_stays_editable():
    d = Driver().key("?", "/")
    every = len(searching(d).found)
    assert every > 100
    d.type("qqqq")
    assert searching(d).found == []
    d.frame()                                            # says so, and draws
    d.key("Backspace", "Backspace", "Backspace", "Backspace").type("undo")
    assert searching(d).found[0].topic == "edit.undo"


def test_12_long_queries_and_long_lists_stay_inside_the_box():
    d = Driver().key("?", "/").type("a very long question about how to make the rectangle square please")
    d.frame()
    s = searching(d)
    x, y, w, h = s.box
    assert 0 <= x and x + w <= 320 and 0 <= y and y + h <= 180
    d.key("Esc", "/")                                    # a fresh search: everything, by name
    s = searching(d)
    d.key("PgDn", "PgDn", "PgDn")
    assert s.first > 0 and s.first <= s.selected < s.first + s.ROWS
    d.frame()
    assert all(box_[1] + box_[3] <= y + h for box_ in s.rows.values())


def test_12_slash_in_a_narrow_scrolling_topic_box_shows_the_search_hint_legibly():
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen0")
    d.click(x, y).key("?").click(x, y)                   # a bitmap: more help than fits
    b = box(d)
    assert b.last > 0 and SEARCH in b.keys
    rows = help_rows(b)
    assert any(SEARCH in row for row in rows)
    d.key("/")
    assert isinstance(d.app.stack.top, HelpSearch)
    d.key("Esc")
    assert d.app.stack.top is b


def help_rows(b):
    from pixeldeck.ui.boxtext import help_box_size
    return help_box_size(b.title, b.text, b.keys, b.w)[4]


def test_12_slash_types_as_text_while_editing():
    d = Driver().key("t").click(100, 100).type("a/b")
    assert d.app.editor.typing.obj.text == "a/b"


def test_12_hot_short_or_keys_finds_the_page_of_keyboard_shortcuts_first():
    """What is on that page is held to the code by tests/unit/test_shortcut_page.py."""
    from pixeldeck.editor import help as H, search as S
    for query in ("hot", "hotkeys", "short", "shortcuts", "keys", "keyboard", "cheat sheet"):
        assert S.search(H.index(), query)[0].topic == "keys", query


def test_12_a_list_in_help_has_no_empty_lines_between_its_items_and_indents_what_they_wrap_onto():
    from pixeldeck.ui.widgets import wrap
    assert wrap("HEAD\n- A: one\n- B: a much longer item", 12) == ["HEAD", "A: one", "B: a much", "  longer", "  item"]
    assert wrap("one\ntwo", 12) == ["one", "", "two"]
