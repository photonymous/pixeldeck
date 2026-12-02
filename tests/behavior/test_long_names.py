"""Nothing in a box is drawn over its neighbor or out of the box: a long
name is shortened with `...` (`shortened` in ui/boxtext.py), a long word in
a question is broken, and a field shows the part the cursor is in."""

from dataclasses import replace

import pytest

from pixeldeck.ui import theme as T
from pixeldeck.ui.boxtext import shortened, text_w
from pixeldeck.ui.widgets import wrap

from devtools.driver import DECKS, Driver, sample_bytes
from devtools import files as F

pytestmark = pytest.mark.commit

LONG = "Quarterly Review 2026 Q3 - final FINAL (revised by Bob)"
FOLDER = DECKS + "/a very long folder name that goes on and on and on"


def outside(d, box, like=None) -> int:
    """How many pixels beside the box (to its right and left, in its rows)
    are not what they are in `like`, the same box with short names in it
    (without `like`: not the black of an empty screen): what the box drew
    out of itself."""
    x, y, w, h = box
    c = d.app.frame()
    ref = like.app.frame() if like is not None else None
    beside = [(px, py) for py in range(y, y + h) for px in list(range(0, x - 1)) + list(range(x + w + 1, 320))]
    return sum(1 for p in beside if c.get(*p) != (ref.get(*p) if ref is not None else T.BLACK))


def long_names():
    files = {f"{DECKS}/{LONG}.pdeck": F.blank_deck(2), f"{DECKS}/pitch.pdeck": sample_bytes(),
             f"{FOLDER}/deep.pdeck": F.blank_deck(1)}
    return Driver(files=files, dirs=[FOLDER])


def test_shortened_cuts_at_the_end_in_the_middle_or_at_the_start():
    assert shortened("short", 100) == "short"
    title = shortened("a title that is long", 40)
    assert text_w(title) <= 40 and title.startswith("a ti") and title.endswith("...")
    name = shortened("quarterly-business-review-v2.pdeck", 80, "middle")
    assert text_w(name) <= 80 and name.startswith("quarter") and name.endswith("v2.pdeck") and "..." in name
    path = shortened("~/projects/2026/clients/decks/", 60, "start")
    assert text_w(path) <= 60 and path.startswith("...") and path.endswith("decks/")


def test_a_word_too_long_for_a_line_is_broken_and_paragraphs_keep_apart():
    lines = wrap("Replace " + "x" * 50 + ".pdeck now?", 20)
    assert all(len(line) <= 20 for line in lines) and "".join(lines).count("x") == 50
    assert wrap("one two\nthree", 10) == ["one two", "", "three"]


def test_a_long_file_name_stops_short_of_its_note_and_stays_in_the_list():
    d = long_names()
    d.key("Ctrl+o").type("d").key("Enter")
    d.app.frame()
    p = d.app.stack.top
    d.type("q")
    assert p.current() == LONG + ".pdeck"
    assert outside(d, p.box) == 0


def test_a_long_folder_path_in_the_heading_keeps_its_end_and_the_title():
    d = long_names()
    d.key("Ctrl+o").type("d").key("Enter").type("a").key("Enter")
    d.app.frame()
    p = d.app.stack.top
    assert p.folder == FOLDER and outside(d, p.box) == 0
    x, y, w, h = p.box
    title = [(px, py) for py in range(y + 1, y + 7) for px in range(x + 4, x + 4 + text_w("OPEN DECK"))]
    c = d.app.frame()
    lit = {pt for pt in title if c.get(*pt) == T.FRONT}
    plain = Driver(files={f"{DECKS}/pitch.pdeck": sample_bytes()})
    plain.key("Ctrl+o").type("d").key("Enter")
    cp = plain.app.frame()
    assert lit == {pt for pt in title if cp.get(*pt) == T.FRONT}      # the title reads as it does with a short path


def test_a_name_longer_than_its_field_shows_where_the_cursor_is():
    d = long_names().open_sample(4)
    d.key("Alt+f", "a").type("-" + "long" * 12)
    d.app.frame()
    p = d.app.stack.top
    short = long_names().open_sample(4)
    short.key("Alt+f", "a").type("-2")
    assert outside(d, p.box, short) == 0
    fx, fy, fw, fh = p.name_line.box
    c = d.app.frame()
    cursor = [px for px in range(fx, fx + fw) if c.get(px, fy + 3) == T.SEL_TEXT]
    assert cursor and max(cursor) < fx + fw - 1                      # the cursor, in the field


def test_a_long_slide_title_stops_short_of_its_transition():
    d = Driver().open_sample(0)
    deck = d.session.deck
    slide = deck.slides[0]
    title = slide.find(slide.title_id)
    d.open(deck.with_slide(0, slide.replace_obj(replace(title, text="A title that goes on for much longer than the list is wide"))), 0)
    d.key("Tab")
    d.app.frame()
    p = d.app.stack.top
    x, y, w, h = p.rows[0]
    c = d.app.frame()
    note_w = text_w(deck.slides[0].transition)
    gap = [c.get(px, py) for py in range(y, y + h) for px in range(x + w - 3 - note_w - 5, x + w - 3 - note_w - 1)]
    assert set(gap) == {T.SEL}                                       # blue, clear, between the title and the note


def test_a_question_about_a_long_file_name_keeps_it_in_the_box():
    d = Driver().open_sample(4, modified=True, path=f"{DECKS}/{'x' * 60}.pdeck")
    d.key("Ctrl+n")
    d.app.frame()
    box = d.app.stack.top.box
    short = Driver().open_sample(4, modified=True)
    short.key("Ctrl+n")
    assert outside(d, box, short) == 0 and box[0] > 0 and box[0] + box[2] < 320
