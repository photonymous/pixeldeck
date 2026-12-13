"""A deck that Save writes can always be opened again (SPECIFICATION.md,
section 5). The editor does not make an object larger than the limit for a
deck: a paste that is too long is refused, and typing stops at the limit.
Save applies the reader's rules before it replaces a file, so a refused
save keeps the file's bytes and the unsaved mark. A deck that Open refuses
leaves the open deck unchanged."""

import io
import zipfile
from dataclasses import replace

import pytest

from devtools.driver import DECKS, Driver, sample_bytes
from pixeldeck.doc import pdeck
from pixeldeck.doc.objects import Text
from pixeldeck.doc.objects.rect import Rect
from pixeldeck.doc.style import Style
from pixeldeck.editor.dialogs.message import MessageBox
from pixeldeck.editor.objects import TOO_LONG

PITCH = DECKS + "/pitch.pdeck"
INK = Style(ink=(255, 255, 255, 255))


def saved_sample() -> Driver:
    """The sample deck, open and unchanged, with its file on the disk."""
    return Driver(files={PITCH: sample_bytes()}).open_sample(0)


def box(d, title: str) -> MessageBox:
    top = d.app.stack.top
    assert isinstance(top, MessageBox) and top.title == title, (type(top).__name__, getattr(top, "title", ""))
    return top


def longest_line(font: str = "calculator") -> int:
    """The largest number of `W` characters that one line of a text object
    can hold at 1x. One more character makes the text object too large."""
    low, high = 1, pdeck.COORD_LIMIT
    while low < high:
        mid = (low + high + 1) // 2
        if pdeck.fits(Text(0, 0, "W" * mid, font, 1, 1, INK, 1)):
            low = mid
        else:
            high = mid - 1
    return low


# -- text of any length ----------------------------------------------------------------------------
@pytest.mark.commit
def test_pasting_text_too_long_for_one_text_object_is_refused_and_an_object_the_deck_cannot_save_left_out():
    d = saved_sample()
    d.platform.put_clipboard_text("W" * 12000)        # one line, 72,000 slide pixels wide
    d.key("Ctrl+v")
    assert box(d, "CANNOT PASTE").text == TOO_LONG
    assert not d.session.modified and not d.session.selection
    d.key("Enter", "Ctrl+s")
    assert pdeck.loads(d.platform.files[PITCH]) == d.session.deck
    d = Driver().open_sample(6)                       # a GIF's frame, edited in place, is no object
    d.click_on("slime2").key("Enter")                 # a deck can hold
    frame = d.session.working
    d.key("Esc", "Esc")
    d.session.clipboard = (frame,)
    deck = d.session.deck
    d.key("s", "Ctrl+v")
    assert d.session.deck is deck


@pytest.mark.commit
def test_pasted_text_that_fits_is_saved_and_opens_again():
    for text in ("W" * 2000, ("W" * 39 + "\n") * 50):
        d = saved_sample()
        d.platform.put_clipboard_text(text)
        d.key("Ctrl+v")
        obj = d.session.selected()[0]
        assert obj.text == text.rstrip("\n") and pdeck.fits(obj)
        d.key("Ctrl+s")
        assert not d.session.modified and d.app.stack.top is d.app.editor
        assert pdeck.loads(d.platform.files[PITCH]) == d.session.deck


@pytest.mark.commit
def test_typing_and_pasting_into_a_text_object_stop_at_the_size_limit():
    most = longest_line()
    d = Driver()
    s = d.session
    full = Text(0, 0, "W" * most, "calculator", 1, 1, INK, s.new_id())
    s.commit_slide(s.current.add(full), {full.id})
    d.key("Enter")                                    # type in the text object, the cursor at its end
    typing = d.app.editor.typing
    assert typing is not None and typing.caret == most
    d.type("W")
    assert typing.obj.text == "W" * most and typing.caret == most      # full: the character is not added
    d.key("Backspace")
    d.type("i")
    assert typing.obj.text == "W" * (most - 1) + "i"                   # a character that fits is added
    d.platform.put_clipboard_text("WWWW")
    d.key("Ctrl+v")
    assert box(d, "CANNOT PASTE").text == TOO_LONG
    d.key("Enter", "Esc")
    assert pdeck.loads(pdeck.dumps(s.deck)) == s.deck


# -- a save that is refused ------------------------------------------------------------------------
def test_a_save_that_open_would_refuse_keeps_the_file_and_the_unsaved_mark_and_names_the_object():
    d = saved_sample()
    s = d.session
    d.key("PgDn")                                     # slide 2
    huge = Rect(0, 0, 4096, 4096, INK, s.new_id())    # added directly to the deck, past the editor's limits
    s.commit_slide(s.current.add(huge))
    d.key("Ctrl+s")
    text = box(d, "CANNOT SAVE").text
    assert text == ("pitch.pdeck was not saved. A rectangle on slide 2 is too large to save. Make that object "
                    "smaller or delete it, then save again. Your deck is still open.")
    assert d.platform.files[PITCH] == sample_bytes() and s.modified
    assert any("Refused" in e for e in d.platform.errors)      # the editor should not have made it: logged
    d.key("Enter")
    s.commit_slide(s.current.remove({huge.id}))
    d.key("Ctrl+s")
    assert not s.modified and pdeck.loads(d.platform.files[PITCH]) == s.deck


def test_a_save_repairs_two_objects_with_the_same_id_and_the_saved_deck_opens_again():
    """Two objects with the same id are a fault in the program, and the
    author cannot see or change an id. Save gives the second object a new
    id, logs the fault, and saves. No work is lost, and every slide looks
    the same as before."""
    from pixeldeck.doc.render import render_slide
    d = saved_sample()
    s = d.session
    first = next(o for o in s.current.objects if o.id != s.current.title_id)
    twin = Rect(0, 0, 5, 5, INK, first.id)
    later = Rect(9, 9, 5, 5, INK, s.deck.slides[1].title_id)           # the id of slide 2's title, used on slide 1
    s.commit(s.deck.with_slide(0, replace(s.current, objects=s.current.objects + (twin, later))))
    before = [render_slide(slide, 0).to_bytes() for slide in s.deck.slides]
    title = s.deck.slides[1].title
    d.key("Ctrl+s")
    assert d.app.stack.top is d.app.editor and not s.modified          # saved, with no message
    back = pdeck.loads(d.platform.files[PITCH])
    assert back == s.deck
    ids = [o.id for slide in back.slides for o in slide.objects]
    assert len(ids) == len(set(ids)) and back.slides[0].find(first.id) == first
    assert [render_slide(slide, 0).to_bytes() for slide in back.slides] == before
    assert back.slides[1].title == title and back.slides[1].title_obj is not None    # still that slide's title
    assert any("same id" in e for e in d.platform.errors)              # the fault is logged, to be reported
    d.key("Ctrl+s")
    assert len(d.platform.errors) == 1                                 # nothing left to repair


def test_quitting_through_a_save_that_is_refused_does_not_quit():
    d = saved_sample()
    s = d.session
    s.commit_slide(s.current.add(Rect(0, 0, 4096, 4096, INK, s.new_id())))
    d.key("Ctrl+q")
    box(d, "UNSAVED CHANGES")
    d.key("Enter")                                    # Save
    box(d, "CANNOT SAVE")
    assert not d.platform.quit_requested and s.modified
    assert d.platform.files[PITCH] == sample_bytes()


@pytest.mark.parametrize("limit", ["UNPACKED_LIMIT", "JSON_LIMIT"])
def test_a_save_of_a_deck_too_large_to_open_keeps_the_file_and_the_unsaved_mark_and_says_what_to_do(
        monkeypatch, limit):
    """The test lowers the limit to one byte less than the deck needs,
    because the real limits would need decks of 32 MB and 512 MB."""
    d = saved_sample()
    s = d.session
    s.commit_slide(s.current.add(Rect(0, 0, 5, 5, INK, s.new_id())))
    infos = zipfile.ZipFile(io.BytesIO(pdeck.dumps(s.deck, checked=False))).infolist()
    size = sum(i.file_size for i in infos if limit == "UNPACKED_LIMIT" or i.filename == "deck.json")
    monkeypatch.setattr(pdeck, limit, size - 1)
    megabytes = getattr(pdeck, limit) >> 20
    d.key("Ctrl+s")
    if limit == "UNPACKED_LIMIT":
        why = (f"A deck can take at most {megabytes} MB, and most of that size is its pictures and GIFs. Make "
               "some pictures or GIFs smaller or delete them, or move some slides to another deck.")
    else:
        why = (f"The objects of a deck, apart from their pictures, can take at most {megabytes} MB. Delete some "
               "text objects or polygons, or move some slides to another deck.")
    assert box(d, "CANNOT SAVE").text == (f"pitch.pdeck was not saved. The deck is too large to save. {why} "
                                          "Then save again. Your deck is still open.")
    assert d.platform.files[PITCH] == sample_bytes() and s.modified
    assert not d.platform.errors                       # not a fault of the program: nothing logged
    d.key("Enter")
    monkeypatch.undo()
    d.key("Ctrl+s")
    assert not s.modified and pdeck.loads(d.platform.files[PITCH]) == s.deck


# -- a deck that Open refuses ----------------------------------------------------------------------
def test_a_deck_that_open_refuses_leaves_the_open_deck_unchanged_and_usable():
    from pixeldeck.doc.deck import Deck, Slide
    from pixeldeck.doc.objects.polygon import Polygon
    hostile = pdeck.dumps(Deck((Slide(()), Slide((Polygon((), INK, True, 1),)))), checked=False)
    d = Driver(files={PITCH: sample_bytes(), DECKS + "/bad.pdeck": hostile}).open_sample(0)
    before = d.session.deck
    d.app.editor.files.open_path(DECKS + "/bad.pdeck")
    text = box(d, "CANNOT OPEN").text
    assert text == "bad.pdeck is not a Pixel Deck file, or it is damaged. Your open deck is unchanged."
    assert d.session.deck is before and d.session.path == PITCH
    d.key("Enter")
    d.app.step(0)                                     # the screen draws
    assert d.app.broken is None
    d.key("r").drag((10, 10), (30, 30))               # a rectangle is drawn
    d.key("Ctrl+s")
    assert not d.session.modified and pdeck.loads(d.platform.files[PITCH]) == d.session.deck
