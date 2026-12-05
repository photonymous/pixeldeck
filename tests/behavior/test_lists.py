"""Lists in boxes: one click chooses a row, a double-click opens it (as
Enter does); the wheel scrolls a list without changing what is chosen, and
its scroll bar's thumb can be dragged (`ScrollBar`, `Clicks` in
ui/boxtext.py)."""

import pytest

from pixeldeck.ui.boxtext import DOUBLE_MS

from devtools.driver import Driver
from devtools import files as F

pytestmark = pytest.mark.commit


def file_list(d):
    """Open... in the decks folder, drawn once."""
    d.key("Ctrl+o").type("d").key("Enter")
    d.app.frame()
    return d.app.stack.top


def row_of(p, name):
    n = [f for f, _s in p.entries].index(name)
    return n, p.rows[n]


def with_decks():
    files, dirs = F.everything()
    return Driver(files=files, dirs=dirs)


def test_a_click_chooses_a_folder_and_only_a_double_click_opens_it():
    d = with_decks()
    p = file_list(d)
    folder = p.folder
    n, (x, y, w, h) = row_of(p, "talks/")
    d.at(1000).click(x + 10, y + 3)
    assert p.selected == n and p.folder == folder              # chosen, not opened
    d.at(1000 + DOUBLE_MS + 100).click(x + 10, y + 3)          # a slow second click: still only chosen
    assert p.folder == folder
    d.at(5000).click(x + 10, y + 3).at(5000 + DOUBLE_MS - 50).click(x + 10, y + 3)
    assert p.folder.endswith("talks")                          # a double-click opens it


def test_enter_opens_the_folder_a_click_chose():
    d = with_decks()
    p = file_list(d)
    _n, (x, y, w, h) = row_of(p, "talks/")
    d.at(1000).click(x + 10, y + 3).key("Enter")
    assert p.folder.endswith("talks")


def test_the_wheel_scrolls_the_file_list_without_changing_what_is_chosen():
    d = with_decks()
    p = file_list(d)
    chosen = p.selected
    first = p.bar.first
    d.wheel(100, 90, 1)
    d.app.frame()
    assert p.selected == chosen and p.bar.first > first
    d.wheel(100, 90, -1, times=10)
    d.app.frame()
    assert p.bar.first == 0 and p.selected == chosen
    d.key("Down")                                              # a key brings the chosen row back in view
    d.app.frame()
    assert p.bar.first <= p.selected < p.bar.first + p.bar.shown


def test_the_file_lists_scroll_bar_is_dragged():
    d = with_decks()
    p = file_list(d)
    tx, ty, tw, th = p.bar.track
    d.down(tx + 4, ty + th - 1)                                # the foot of the bar: the end of the list
    d.app.frame()
    assert p.bar.first == p.bar.last > 0
    d.move(tx + 4, ty - 40)                                    # held, it follows the pointer anywhere
    d.app.frame()
    assert p.bar.first == 0
    d.up(tx + 4, ty - 40)
    assert d.app.stack.top is p and not p.bar.dragging


def long_deck_list():
    from tests.golden.scenarios import long_deck
    d = Driver().open(long_deck(), 16).key("Tab")
    d.app.frame()
    return d, d.app.stack.top


def test_the_slide_list_goes_to_a_slide_on_a_double_click_and_scrolls_by_the_wheel():
    d, p = long_deck_list()
    n, (x, y, w, h) = min(p.rows.items())
    d.at(1000).click(x + 20, y + 3)
    assert p.current == n and d.app.stack.top is p             # chosen
    d.at(1000 + DOUBLE_MS + 100).click(x + 20, y + 3)
    assert d.app.stack.top is p                                # two slow clicks: still chosen only
    first = p.bar.first
    d.wheel(x, y, 1)
    d.app.frame()
    assert p.bar.first > first and p.current == n              # scrolled; the chosen slide stays chosen
    d.wheel(x, y, -1, times=20)
    d.app.frame()
    n, (x, y, w, h) = min(p.rows.items())
    d.at(9000).click(x + 20, y + 3).at(9100).click(x + 20, y + 3)
    assert d.app.stack.top is not p and d.session.slide_no == n


def test_search_help_chooses_a_topic_on_a_click_and_reads_it_on_a_double_click():
    d = Driver().open_sample(4)
    d.key("?", "/")
    s = d.app.stack.top
    d.app.frame()
    n, (x, y, w, h) = sorted(s.rows.items())[2]
    d.at(1000).click(x + 10, y + 3)
    assert s.selected == n and d.app.stack.top is s
    d.at(1100).click(x + 10, y + 3)
    assert d.app.stack.top is not s                            # a box of help, over the search
    d.key("Esc")
    assert d.app.stack.top is s
    d.wheel(x, y, 1)
    d.app.frame()
    assert s.first > 0 and s.selected == n


def test_the_character_map_types_a_character_on_a_double_click():
    d = Driver().open_sample(5)
    typed = []
    from pixeldeck.editor.pickers.charmap import CharMap
    m = CharMap(d.app.editor, "calculator", "A", None, typed.append)
    d.app.stack.push(m)
    d.app.frame()
    ch, (x, y, w, h) = list(m.cells.items())[5]
    d.at(1000).click(x + 2, y + 2)
    assert m.current == ch and typed == []
    d.at(1100).click(x + 2, y + 2)
    assert typed == [ch]
    first = m.bar.first
    d.wheel(x, y, 1)
    d.app.frame()
    assert m.bar.first > first


def test_the_font_picker_scrolls_by_the_wheel_and_a_double_click_is_ok():
    d = Driver().open_sample(5)
    from pixeldeck.editor.pickers.font import FontPicker
    chosen = []
    p = FontPicker(d.app.editor, "calculator", 1, 1, None, done=lambda *c: chosen.append(c))
    d.app.stack.push(p)
    d.app.frame()
    d.wheel(100, 90, 1)
    d.app.frame()
    assert p.first > 0
    key, (x, y, w, h) = next(iter(p.rows.items()))
    d.at(1000).click(x + 30, y + 2)
    assert p.font == key and d.app.stack.top is p
    d.at(1100).click(x + 30, y + 2)
    assert d.app.stack.top is not p and chosen and chosen[0][0] == key


def test_the_font_picker_dragged_partly_off_the_screen_draws_nothing_at_the_other_side():
    """A font picker dragged as far as it goes to the left or to the right
    leaves the rest of the screen untouched: its list's pixels past the
    screen's edge do not appear at the other side of the screen."""
    from pixeldeck.editor.pickers.font import FONT_PICKER, FontPicker
    from pixeldeck.pixels.surface import H, W, Surface
    from pixeldeck.ui.boxtext import GRAB_KEPT
    d = Driver().open_sample(5)
    p = FontPicker(d.app.editor, "calculator", 1, 1, None)
    w = FONT_PICKER[0]
    for x, outside in ((GRAB_KEPT - w, range(GRAB_KEPT, W)), (W - GRAB_KEPT, range(0, W - GRAB_KEPT))):
        c = Surface(W, H)
        p.paint(c, x, 0)
        drawn = [(qx, qy) for qy in range(H) for qx in outside if c.get(qx, qy) != (0, 0, 0)]
        assert not drawn, (x, drawn[:5])


# -- a row scrolled out of sight -------------------------------------------------------------------
def test_a_key_does_nothing_to_a_slide_scrolled_out_of_sight_but_bring_it_back():
    d, p = long_deck_list()
    slides = len(d.session.deck.slides)
    d.wheel(100, 90, -1, times=20)                             # the top of the list: slide 17 is out of sight
    d.app.frame()
    assert not p.bar.first <= p.current < p.bar.first + p.bar.shown
    d.key("r")                                                 # Remove: only shows it
    d.app.frame()
    assert len(d.session.deck.slides) == slides and p.bar.first <= p.current < p.bar.first + p.bar.shown
    d.key("r")                                                 # seen now: removed
    assert len(d.session.deck.slides) == slides - 1


def test_enter_shows_a_row_scrolled_out_of_sight_before_it_goes_there():
    d, p = long_deck_list()
    d.wheel(100, 90, -1, times=20)
    d.app.frame()
    d.key("Enter")
    d.app.frame()
    assert d.app.stack.top is p and p.bar.first <= p.current < p.bar.first + p.bar.shown
    d.key("Enter")
    assert d.app.stack.top is not p and d.session.slide_no == 16


def test_undo_works_in_the_slide_list_and_the_slide_comes_back_highlighted():
    d, p = long_deck_list()
    slides = d.session.deck.slides
    d.key("r")
    assert len(d.session.deck.slides) == len(slides) - 1
    d.key("Ctrl+z")
    assert d.app.stack.top is p and d.session.deck.slides == slides and p.current == 16
    d.key("Ctrl+y")
    assert d.app.stack.top is p and len(d.session.deck.slides) == len(slides) - 1


def test_enter_in_a_file_list_shows_the_chosen_row_first_if_it_was_scrolled_away():
    d = with_decks()
    p = file_list(d)
    folder = p.folder
    d.key("Home")                                              # ../, the first row
    d.app.frame()
    d.wheel(100, 90, 1, times=10)
    d.app.frame()
    assert p.selected < p.bar.first
    d.key("Enter")
    d.app.frame()
    assert p.folder == folder and p.bar.first == 0             # shown, not opened
    d.key("Enter")
    assert p.folder != folder


# -- the file lists' names ---------------------------------------------------------------------------
def save_as(d):
    d.open_sample(4)
    d.key("Alt+f", "a")
    d.app.frame()
    return d.app.stack.top


def test_a_name_typed_in_save_as_is_kept_while_the_keys_pass_over_files():
    d = with_decks()
    p = save_as(d)
    d.key("End")
    for _ in range(len(p.name)):
        d.key("Backspace")
    d.type("my-new-talk").key("Tab", "Up", "Up", "Up", "Up")     # over holiday and demo, to a folder
    assert p.current().endswith("/") and p.name == "my-new-talk"
    d.key("Enter", "Tab", "Enter")                               # into the folder, and saved under that name
    assert d.session.path.endswith("/my-new-talk.pdeck")


def test_a_click_or_enter_on_a_file_takes_its_name_whatever_was_typed():
    d = with_decks()
    p = save_as(d)
    d.type("x")
    n, (x, y, w, h) = row_of(p, "demo.pdeck")
    d.at(1000).click(x + 10, y + 3)
    assert p.name == "demo"
    d.at(3000).type("y")                                         # the keys are in the list: a jump, no typing
    d.key("Tab").type("z").key("Tab", "Down", "Enter")           # typed again; Enter on a file takes its name
    assert p.focus == "name" and p.name == p.current()[:-len(".pdeck")]


def test_letters_typed_to_jump_start_over_after_a_pause_or_when_nothing_matches():
    d = with_decks()
    p = file_list(d)
    d.at(1000).type("d")
    assert p.current() == "demo.pdeck"
    d.at(11000).type("r")                                        # ten seconds on: a new name
    assert p.current().startswith("r")
    d.at(11100).type("z")                                        # nothing starts with rz: z alone, if anything does
    assert p.typed == "z"
    d.at(11200).type("p").at(11300).type("i")                    # typed together: pi
    assert p.current().startswith("pi")


def test_an_export_goes_into_the_folder_shown_whichever_file_is_highlighted():
    from tests.golden.scenarios import SCENARIOS
    d = SCENARIOS["export_pngs"]()
    p = d.app.stack.top
    files = [n for n, _s in p.entries if not n.endswith("/")]
    assert files
    for _ in range(len(p.entries)):
        if p.current() in files:
            break
        d.key("Down")
    assert ("Enter", "export") in p.key_hints()
    before = set(d.platform.files)
    d.key("Enter", "r")                                         # (three of them are there already: Replace)
    assert d.app.stack.top is d.app.editor                      # exported: no CANNOT EXPORT
    assert any(f.endswith(".png") for f in set(d.platform.files) - before)
    d = SCENARIOS["export_pngs"]()
    d.key("Down", "Down")                                       # a folder: Enter opens it, and says so
    assert d.app.stack.top.current() == "handout/" and ("Enter", "open folder") in d.app.stack.top.key_hints()


def test_shift_tab_in_a_question_goes_back():
    d = Driver().open_sample(4, modified=True)
    d.key("Ctrl+n")
    q = d.app.stack.top
    assert q.selected == 0
    d.key("Tab")
    assert q.selected == 1
    d.key("Shift+Tab")
    assert q.selected == 0


def test_the_character_map_of_a_wide_font_fits_the_screen():
    from pixeldeck.editor.pickers.charmap import CharMap
    from pixeldeck.pixels import font as fonts
    d = Driver().open_sample(5)
    for key in fonts.keys():
        m = CharMap(d.app.editor, key, "A", None, lambda ch: None)
        d.app.stack.push(m)
        d.app.frame()
        assert m.box[2] <= 318, (key, m.box)
        d.key("Esc")


def test_the_eyedropper_takes_nothing_beside_the_screen():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("rect")).key("Alt+o", "n", "c", "e")
    eye = d.app.stack.top
    for spot in ((400, 90), (160, 250), (-5, 90), (160, -3)):   # the black bars of a display that is not 16:9
        d.click(*spot)
        assert d.app.stack.top is eye
    d.app.frame()
    d.click(*d.pixel_of("star"))
    assert d.app.stack.top is not eye


# -- one page step, and Home and End, in every list -------------------------------------------------
def test_pgdn_and_pgup_move_the_slide_list_by_the_rows_shown_less_one():
    d, p = long_deck_list()                                   # 26 slides, 12 rows shown
    d.key("Home")
    d.app.frame()
    assert p.current == 0 and p.bar.shown == 12
    d.key("PgDn")
    assert p.current == 11                                     # the last row shown before stays in view
    d.app.frame()
    d.key("PgDn", "PgUp")
    assert p.current == 11
    d.key("End")
    assert p.current == 25


def test_pgdn_in_a_file_list_moves_by_its_rows_shown_less_one():
    d = with_decks()
    p = save_as(d)                                             # a name line: 8 rows show, of 11
    d.key("Tab", "Home")                                       # the keys to the folder list, its first row
    d.app.frame()
    assert p.focus == "list" and p.bar.shown == 8 and len(p.entries) > 8
    d.key("PgDn")
    assert p.selected == 7
    d.key("End")
    assert p.selected == len(p.entries) - 1


def test_search_help_has_home_and_end_and_pages_by_its_rows_less_one():
    d = Driver().open_sample(0)
    d.key("?", "/")
    d.app.frame()
    s = d.app.stack.top
    d.key("PgDn")
    assert s.selected == s.ROWS - 1
    d.key("End")
    assert s.selected == len(s.found) - 1
    d.key("Home")
    assert s.selected == 0


def test_the_character_map_pages_by_its_rows_shown_less_one():
    from pixeldeck.editor.pickers.charmap import ROWS, CharMap
    d = Driver().open_sample(5)
    m = CharMap(d.app.editor, "calculator", "A", None, lambda ch: None)
    d.app.stack.push(m)
    d.key("Home")
    d.app.frame()
    d.key("PgDn")
    assert m.n == (ROWS - 1) * m.cols


def test_the_font_picker_has_home_and_end_and_its_pages_overlap_by_a_font():
    from pixeldeck.editor.pickers.font import FONT_LIST_H, FontPicker, font_pages
    from pixeldeck.pixels import font as fonts
    heights = [f.line_h + 3 for f in fonts.infos()]
    pages = font_pages()
    for first, nxt in zip(pages, pages[1:]):
        shown = first
        while shown < len(heights) and sum(heights[first:shown + 1]) <= FONT_LIST_H:
            shown += 1
        assert first < nxt <= shown - 1                        # the last font shown is on the next page too
    d = Driver().open_sample(5)
    p = FontPicker(d.app.editor, "calculator", 1, 1, None)
    d.app.stack.push(p)
    d.app.frame()
    d.key("End")
    assert p.font == fonts.keys()[-1]
    d.key("Home")
    assert p.font == fonts.keys()[0] and p.first == 0


def test_every_font_name_fits_the_font_box_one_too_wide_showing_its_size_small():
    """Each row shows its font's name in that font, whole, unless the name
    is wider than NAME_MAX (Display 19x16): then its words in it and its
    size after them in the box's letters, so no font widens the box. No
    row runs into the cell or height note at its right."""
    from pixeldeck.editor.pickers.font import FONT_PICKER, NAME_MAX, cell_note, name_parts, note_columns
    from pixeldeck.pixels import font as fonts
    from pixeldeck.ui import theme as T
    from pixeldeck.ui.boxtext import font, text_w
    colon_end = FONT_PICKER[0] - 10 - note_columns()[1] - 1          # as paint() places it
    split = {}
    for key in fonts.keys():
        f = fonts.font(key)
        words, size = name_parts(f)
        if size:
            split[key] = (words, size)
            assert f"{words} {size}" == f.label
        else:
            assert f.line_width(words) <= NAME_MAX, key
        width = f.line_width(words) + (4 + text_w(size, font()) if size else 0)
        note_x = colon_end - text_w(cell_note(key)[0] + ":", T.tiny())
        assert 11 + width + 3 <= note_x, key
    assert split == {"display": ("Display", "19x16")}
