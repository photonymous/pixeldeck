"""GIFs that start on a click (specification, sections 9, 9.2 and 10): the
GIF PLAYBACK box's Start row, the numbers that each slide keeps in order
after any change, and present mode, where an advance starts the next
waiting GIF before it changes slides."""

from dataclasses import replace

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Gif
from pixeldeck.doc.objects.gif import Frames
from pixeldeck.doc.render import render_slide
from pixeldeck.doc.starts import gifs, set_start, tidied
from pixeldeck.editor.pickers.playback import PlaybackBox
from pixeldeck.pixels.events import Key, KeyUp, MouseDown
from pixeldeck.present.player import Player

from devtools.driver import Driver
from tests.decks import with_deck_json

pytestmark = pytest.mark.commit

SLIMES = ("slime1", "slime2", "slime4", "slimewide")      # slide 7's GIFs, bottom first


def numbers(d) -> dict:
    """Each of slide 7's GIFs, by tag, with its click number (0: Immediately)."""
    return {tag: d.obj(tag).start for tag in SLIMES if d.obj(tag) is not None}


def all_numbers(slide) -> list:
    """Every GIF's number on the slide, in stacking order, groups included."""
    return [g.start for _n, g in gifs(slide)]


def box(d) -> PlaybackBox:
    top = d.app.stack.top
    assert isinstance(top, PlaybackBox)
    return top


def start_on_click(d, tag: str, steps: int) -> Driver:
    """The GIF `tag` set through the box: Start, Right `steps` times, Enter."""
    d.click_on(tag).key("Alt+o", "i", "p", "t", *["Right"] * steps, "Enter")
    return d


def three(d=None) -> Driver:
    """Slide 7 with slime1, slime2 and slime4 on Click 1, 2 and 3."""
    d = d or Driver().open_sample(6, modified=True)
    for n, tag in enumerate(("slime1", "slime2", "slime4")):
        start_on_click(d, tag, n + 1)
    assert numbers(d) == {"slime1": 1, "slime2": 2, "slime4": 3, "slimewide": 0}
    return d


# -- the Start row ----------------------------------------------------------------------------
def test_the_start_row_offers_immediately_through_one_past_the_highest_number():
    d = Driver().open_sample(6, modified=True).click_on("slime1").key("Alt+o", "i", "p")
    assert box(d).options("start") == [0, 1]
    d.key("Esc")
    d = three()
    d.click_on("slimewide").key("Alt+o", "i", "p")
    assert box(d).options("start") == [0, 1, 2, 3, 4]          # it can join the end of the order
    d.key("Esc")
    d.click_on("slime2").key("Alt+o", "i", "p")
    assert box(d).options("start") == [0, 1, 2, 3]             # it has a number: as far as the highest
    assert box(d).values["start"] == 2


def test_the_start_row_is_gray_while_hold_is_on_and_a_held_gif_has_no_number():
    d = three()
    d.click_on("slime2").key("Alt+o", "i", "p", "h", "Right")
    assert box(d).is_gray("start")
    d.key("t")
    assert box(d).rows[box(d).row] == "hold"                   # its hot letter passes over it
    d.key("Enter")
    assert numbers(d) == {"slime1": 1, "slime2": 0, "slime4": 2, "slimewide": 0}


def test_with_two_gifs_selected_only_immediately_can_be_chosen():
    d = three()
    d.click_on("slime1").click_on("slimewide", shift=True)
    d.key("Alt+o", "i", "p")
    b = box(d)
    assert b.several and b.options("start") == [0, 1] and b.values["start"] == 1
    d.key("t", "Right", "Right")                               # round the ends: back where it began
    assert d.session.view.slides[6] == d.session.deck.slides[6]
    d.key("t", "Left", "Enter")
    assert numbers(d) == {"slime1": 0, "slime2": 1, "slime4": 2, "slimewide": 0}


# -- one number for each GIF --------------------------------------------------------------------
def test_a_new_number_slides_the_others_along_and_enter_is_one_undo_step():
    d = three()
    d.click_on("slime4").key("Alt+o", "i", "p", "t", "Left", "Left")
    assert {t: d.session.slide.find(d.ids(t)[0]).start for t in SLIMES} == \
        {"slime1": 2, "slime2": 3, "slime4": 1, "slimewide": 0}      # shown at once
    d.key("Enter")
    assert numbers(d) == {"slime1": 2, "slime2": 3, "slime4": 1, "slimewide": 0}
    d.key("Ctrl+Z")
    assert numbers(d) == {"slime1": 1, "slime2": 2, "slime4": 3, "slimewide": 0}


def test_esc_restores_every_number():
    d = three()
    d.click_on("slime4").key("Alt+o", "i", "p", "t", "Left", "Left", "Esc")
    assert numbers(d) == {"slime1": 1, "slime2": 2, "slime4": 3, "slimewide": 0}
    assert d.session.slide == d.session.deck.slides[6]


def test_immediately_closes_the_gap():
    d = three()
    d.click_on("slime1").key("Alt+o", "i", "p", "t", "Left", "Enter")
    assert numbers(d) == {"slime1": 0, "slime2": 1, "slime4": 2, "slimewide": 0}


def test_a_click_on_click_n_joins_the_end_of_the_order():
    d = three()
    d.click_on("slimewide").key("Alt+o", "i", "p")
    b = box(d)
    d.app.frame()
    x, y, w, h = b.cells[("start", "click")]
    d.click(x + w // 2, y + h // 2).key("Enter")
    assert numbers(d)["slimewide"] == 4


# -- keeping the numbers tidy after other edits -------------------------------------------------
def test_deleting_a_gif_closes_its_gap_and_undo_brings_it_back():
    d = three()
    d.click_on("slime2").key("Del")
    assert numbers(d) == {"slime1": 1, "slime4": 2, "slimewide": 0}
    d.key("Ctrl+Z")
    assert numbers(d) == {"slime1": 1, "slime2": 2, "slime4": 3, "slimewide": 0}


@pytest.mark.parametrize("how", ["duplicate", "copy and paste"])
def test_a_copy_goes_to_the_end_of_the_order(how):
    d = three()
    d.click_on("slime1")
    d.key("Ctrl+D") if how == "duplicate" else d.key("Ctrl+C", "Ctrl+V")
    copy = d.session.selected()[0]
    assert copy.start == 4 and numbers(d) == {"slime1": 1, "slime2": 2, "slime4": 3, "slimewide": 0}
    d.key("Ctrl+Z")
    assert all_numbers(d.session.current) == [1, 2, 3, 0]


def test_several_new_gifs_keep_their_own_order_at_the_end():
    d = three()
    d.click_on("slime2").click_on("slime1", shift=True).key("Ctrl+D")
    copies = sorted(d.session.selected(), key=lambda o: o.x)
    assert [o.start for o in copies] == [4, 5]                 # slime1's copy, then slime2's


def test_moving_a_gif_to_another_slide_closes_the_gap_and_puts_it_at_the_end_there():
    d = three()
    d.click_on("slime1").key("Ctrl+X")
    assert numbers(d) == {"slime2": 1, "slime4": 2, "slimewide": 0}
    start_on_click(d, "slimewide", 3)
    d.key("PgUp")                                              # slide 6, which has no click GIFs
    d.key("Ctrl+V")
    assert d.session.selected()[0].start == 1
    d.key("PgDn", "Ctrl+V")                                    # and back on slide 7: after the others
    assert d.session.selected()[0].start == 4


def test_grouping_and_ungrouping_keep_the_numbers():
    d = three()
    d.click_on("slime1").click_on("slime4", shift=True).key("Ctrl+G")
    assert all_numbers(d.session.current) == [2, 1, 3, 0]      # slime2, then the group of slime1 and slime4
    d.key("Ctrl+G")                                            # ungrouped: the members get new ids
    assert sorted(all_numbers(d.session.current)) == [0, 1, 2, 3]
    assert [g.start for _n, g in sorted(gifs(d.session.current), key=lambda p: p[1].x)] == [1, 2, 3, 0]


def test_the_numbering_rules_on_slides():
    cels = tuple(bytes([k * 40, 0, 0, 255]) * 4 for k in range(3))

    def gif(i, start=0):
        return Gif(i, 0, 2, 2, edited=Frames(2, 2, cels, (100, 100, 100)), start=start, id=i)

    slide = Slide((gif(1, 1), gif(2, 2), gif(3, 3), gif(4)))
    assert all_numbers(set_start(slide, [3], 1)) == [2, 3, 1, 0]
    assert all_numbers(set_start(slide, [1], 3)) == [3, 1, 2, 0]
    assert all_numbers(set_start(slide, [4], 9)) == [1, 2, 3, 4]       # past the end: the end
    assert all_numbers(set_start(slide, [2], 0)) == [1, 0, 2, 0]
    assert tidied(slide) is slide
    assert all_numbers(tidied(Slide((gif(1, 2), gif(2, 2), gif(3, 7), gif(4, -3))))) == [1, 2, 3, 0]
    assert all_numbers(tidied(Slide((gif(1, 1), replace(gif(2, 2), hold=1), gif(3, 3))))) == [1, 0, 2]


def test_a_deck_read_with_repeated_numbers_and_gaps_is_put_in_order():
    d = three()

    def numbered(raw):
        by_id = {o["id"]: o for o in raw["slides"][6]["objects"]}
        by_id[d.ids("slime1")[0]]["start"] = 5
        by_id[d.ids("slime2")[0]]["start"] = 2
        by_id[d.ids("slime4")[0]]["start"] = 2
        by_id[d.ids("slimewide")[0]]["start"] = 2.7                # read as a whole number, as Hold is
    slide = pdeck.loads(with_deck_json(pdeck.dumps(d.session.deck), numbered)).slides[6]
    got = {tag: slide.find(d.ids(tag)[0]).start for tag in SLIMES}
    assert got == {"slime1": 4, "slime2": 1, "slime4": 2, "slimewide": 3}   # 2, 2, 2 in stacking order


# -- present mode -------------------------------------------------------------------------------
def presented(d, now=1000):
    d.at(now).key("Shift+F5")
    return d.app.player


def test_a_waiting_gif_shows_its_first_frame_and_each_advance_starts_the_next():
    d = three()
    slide = d.session.deck.slides[6]
    p = presented(d)
    for t in (1000, 1700, 2900):
        assert p.frame(t).buf == render_slide(slide, t - 1000, starts={}).buf
    assert render_slide(slide, 700, starts={}).buf != render_slide(slide, 700).buf   # others play, these wait
    d.at(3000).key("Right")
    assert (p.n, p.started) == (6, {1: 2000})
    assert p.frame(3500).buf == render_slide(slide, 2500, starts={1: 2000}).buf
    d.at(4000).click(10, 10)
    d.at(5000).key("Space")
    assert (p.n, p.started) == (6, {1: 2000, 2: 3000, 3: 4000})     # each started at its own advance
    d.at(6000).key("Right")                                    # every GIF has started: the next slide
    assert (p.n, p.started) == (7, {})


def test_arriving_at_the_slide_again_resets_its_gifs_and_going_back_changes_slides():
    d = three()
    p = presented(d)
    d.at(2000).key("Right", "Right")
    d.at(3000).key("Left")                                     # never undoes a start: the slide before
    assert (p.n, p.started) == (5, {})
    d.at(4000).key("Right")
    assert (p.n, p.started) == (6, {})                         # all waiting again
    d.at(5000).key("End")
    d.at(6000).key("Home")
    assert p.n == 0 and p.started == {}


def test_the_key_card_blocks_advances():
    d = three()
    p = presented(d)
    d.key("?", "Right").click(10, 10)
    assert p.started == {}
    d.key("?", "Right")
    assert p.started == {1: 0}


def test_a_slide_whose_gifs_all_wait_does_not_animate():
    cels = tuple(bytes([k * 40, 0, 0, 255]) * 4 for k in range(3))
    g = Gif(0, 0, 2, 2, edited=Frames(2, 2, cels, (100, 100, 100)), start=1, id=1)
    deck = Deck((Slide(()), Slide((g,))))
    p = Player(deck, 1, 0)
    assert not p.playing()
    p.handle(MouseDown(5, 5, 1), 500)
    assert p.playing() and p.frame(500).get(0, 0)[:3] == (0, 0, 0) and p.frame(650).get(0, 0)[:3] == (40, 0, 0)
    p.handle(MouseDown(5, 5, 1), 900)                          # the last slide: nothing more happens
    assert p.n == 1 and p.started == {1: 500}


def test_the_app_stays_idle_on_a_slide_whose_gifs_wait():
    d = Driver().open_sample(6, modified=True)
    for n, tag in enumerate(SLIMES):
        start_on_click(d, tag, n + 1)
    d.at(1000).key("Shift+F5")
    assert d.app.next_wake() is None
    d.key("Right")
    assert d.app.next_wake() is not None


def test_the_editor_plays_every_gif_whatever_its_start_and_the_preview_presents_the_slide_alone():
    d = three()
    slide = d.session.deck.slides[6]
    assert slide.animates()
    assert render_slide(slide, 700).buf == render_slide(replace(
        slide, objects=tuple(o.with_start(0) for o in slide.objects)), 700).buf

    # The preview restarts the slide's GIFs, and the GIFs that start on a click wait.
    d.at(1000).key("Space")
    p = d.app.preview
    d.at(1700)
    assert d.app.frame().buf == render_slide(slide, 700, starts={}).buf
    d.at(2000).key("Right")
    assert p.started == {1: 1000}
    d.at(2500).click(10, 10).at(2600).right_click(10, 10)          # Click 2, then back: the slide restarts
    assert (p.started, p.shown_at) == ({}, 2600)
    d.key("Right", "Right", "Right", "Right")                      # all three started, then a restart
    assert p.started == {}
    d.key("Right", "Home")
    assert p.started == {} and d.app.previewing
    d.app.handle(KeyUp("Space"))
    assert not d.app.previewing and d.session.slide_no == 6


# -- the numbers on the slide -------------------------------------------------------------------
def test_the_numbers_show_on_the_slide_only_while_the_box_is_open():
    d = three()
    d.click_on("slimewide").move(300, 20)

    def corner(frame, tag):                    # the 5x5 pixels inside the top-left of the GIF's box
        x, y = d.app.editor.view.block(*d.obj(tag).box()[:2])
        return [frame[3 * (320 * (y + j) + x + i):][:3] for j in range(5) for i in range(5)]

    before = d.frame()
    d.key("Alt+o", "i", "p")
    shown = d.frame()
    for tag in ("slime1", "slime2", "slime4"):
        assert corner(shown, tag) != corner(before, tag), tag
    assert corner(shown, "slimewide") == corner(before, "slimewide")     # Immediately: no number
    d.key("t", "Right")                                         # its number follows the change at once
    assert corner(d.frame(), "slimewide") != corner(before, "slimewide")
    d.key("Esc")
    assert d.frame() == before


# -- a deck that has only one slide -------------------------------------------------------------------
def one_slide():
    """A deck that has only one slide, with a GIF that plays immediately and
    a GIF that starts on a click."""
    cels = tuple(bytes([k * 40, 0, 0, 255]) * 4 for k in range(3))
    now = Gif(0, 0, 2, 2, edited=Frames(2, 2, cels, (100, 100, 100)), mode="once", id=1)
    later = Gif(4, 0, 2, 2, edited=Frames(2, 2, cels, (100, 100, 100)), start=1, id=2)
    return Deck((Slide((now, later), transition="wipe left"),))


@pytest.mark.parametrize("event", [Key("PgDn"), Key("Right"), Key("Space"), Key("Home"), Key("End"),
                                   MouseDown(5, 5, 1)])
def test_in_a_one_slide_deck_an_advance_restarts_the_slide_once_its_gifs_have_started(event):
    p = Player(one_slide(), 0, 0)
    if event == MouseDown(5, 5, 1) or event.key not in ("Home", "End"):
        p.handle(event, 1000)                      # an advance starts the waiting GIF first
        assert p.started == {1: 1000} and p.shown_at == 0
    p.handle(event, 2000)
    assert (p.n, p.shown_at, p.started, p.transition) == (0, 2000, {}, None)   # from its start, as a cut
    assert p.frame(2000).buf == render_slide(one_slide().slides[0], 0, starts={}).buf


@pytest.mark.parametrize("event", [Key("PgUp"), Key("Left"), Key("Backspace"), MouseDown(5, 5, 3)])
def test_in_a_one_slide_deck_going_back_restarts_the_slide(event):
    p = Player(one_slide(), 0, 0)
    p.handle(MouseDown(5, 5, 1), 500)
    p.handle(event, 2000)
    assert (p.shown_at, p.started) == (2000, {})


def test_in_a_longer_deck_the_first_and_last_slides_do_not_restart():
    deck = Deck(one_slide().slides * 2)
    p = Player(deck, 1, 0)
    for k in ("Right", "Right", "End"):
        p.handle(Key(k), 1000)
    assert (p.n, p.shown_at, p.started) == (1, 0, {1: 1000})
    p.handle(Key("Home"), 2000)
    for k in ("Left", "Home"):
        p.handle(Key(k), 3000)
    assert (p.n, p.shown_at) == (0, 2000)


def test_the_key_card_blocks_a_restart():
    p = Player(one_slide(), 0, 0)
    for k in ("?", "Right", "Right", "Left", "Home"):
        p.handle(Key(k), 1000)
    assert (p.shown_at, p.started) == (0, {})
