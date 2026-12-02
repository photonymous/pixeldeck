"""Editing one object in place (pixeldeck/edit/session.py): the deck as kept
never holds the object as it is shown while edited. And the selected pixels
as part of what undo and redo go through."""

from dataclasses import replace

from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Rect
from pixeldeck.edit.session import Session

SHIFT = 100


def shown(kept):
    """The stand-in for "upright": the object 100 px to the right."""
    return replace(kept, x=kept.x + SHIFT)


def as_kept(obj, origin):
    """Back again; a rectangle 1 px wide stands in for "nothing typed"."""
    return None if obj.w == 1 else replace(obj, x=obj.x - SHIFT)


def session():
    a, b = Rect(10, 10, 20, 20, id=1), Rect(50, 10, 20, 20, id=2)
    s = Session(Deck((Slide((a, b)), Slide())), "/x.pdeck")
    return s, a, b


def test_the_working_object_is_shown_in_base_and_never_reaches_the_deck_unconverted():
    s, a, b = session()
    s.begin_working(a, shown, as_kept)
    assert s.working == shown(a) and s.current.find(1) == shown(a) and s.slide.find(1) == shown(a)
    assert s.deck.slides[0].find(1) == a and not s.modified and not s.history.undo_stack
    wider = replace(s.working, w=30)
    s.set_working(wider)
    assert s.current.find(1) == wider and s.deck.slides[0].find(1) == a
    assert s.modified                                        # as it would be kept, it differs
    assert s.checkpoint() and len(s.history.undo_stack) == 1
    assert s.deck.slides[0].find(1) == replace(a, w=30) and s.working == wider
    assert not s.checkpoint()                                # nothing new to keep
    assert not s.end_working() and s.working is None and s.base is s.deck


def test_any_commit_made_while_editing_in_place_keeps_the_object_converted():
    s, a, b = session()
    s.begin_working(a, shown, as_kept)
    extra = Rect(0, 0, 5, 5, id=s.new_id())
    s.commit_slide(s.current.add(extra))                     # built on base, like every tool does
    assert s.deck.slides[0].objects == (a, b, extra)         # `a` as kept, untouched
    s.preview_slide(s.current.replace_obj(replace(s.working, h=7)))
    assert s.slide.find(1).h == 7 and s.deck.slides[0].find(1) == a
    s.finish_preview()
    assert s.deck.slides[0].find(1) == replace(a, h=7) and s.working == replace(shown(a), h=7)


def test_undo_and_redo_act_on_the_deck_as_kept_and_show_it_as_edited_again():
    s, a, b = session()
    s.begin_working(a, shown, as_kept)
    s.set_working(replace(s.working, w=30))
    s.checkpoint()
    s.set_working(replace(s.working, w=40))                  # not kept yet: undo drops it
    assert s.undo() and s.deck.slides[0].find(1) == a and s.working == shown(a)
    assert s.redo() and s.deck.slides[0].find(1) == replace(a, w=30)
    assert s.working == replace(shown(a), w=30)
    assert all(e.deck.slides[0].find(1).x == a.x for e in s.history.undo_stack + s.history.redo_stack)


def test_a_new_object_is_not_kept_until_there_is_something_to_keep():
    s, a, b = session()
    new = Rect(0, 0, 1, 9, id=s.new_id())                    # 1 px wide: "nothing typed"
    s.begin_working(new, shown, as_kept)
    assert s.current.objects[-1] == shown(new) and len(s.deck.slides[0].objects) == 2
    assert s.new_id() == new.id + 1 and not s.modified
    s.set_working(replace(s.working, w=8))
    assert s.modified and s.checkpoint()
    assert s.deck.slides[0].objects[-1] == replace(new, w=8)
    assert s.undo() and s.working is None                    # the step that made it is gone
    assert len(s.deck.slides[0].objects) == 2


def test_ending_with_nothing_to_keep_removes_the_object_and_ending_unchanged_is_no_step():
    s, a, b = session()
    s.begin_working(a, shown, as_kept)
    assert not s.end_working() and not s.history.undo_stack and s.deck.slides[0].find(1) is a
    s.begin_working(a, shown, as_kept)
    s.set_working(replace(s.working, w=1))
    assert s.end_working() and s.deck.slides[0].objects == (b,)
    new = Rect(0, 0, 1, 9, id=s.new_id())
    s.begin_working(new, shown, as_kept)
    assert not s.end_working() and s.deck.slides[0].objects == (b,)


def test_going_to_another_slide_ends_editing_in_place():
    s, a, b = session()
    s.begin_working(a, shown, as_kept)
    s.set_working(replace(s.working, w=30))
    s.go(1)
    assert s.working is None and s.deck.slides[0].find(1) == replace(a, w=30)



# -- the selected pixels: a step of their own, beside the deck -------------------------------------
def test_selected_pixels_are_a_step_of_their_own_that_leaves_the_deck_as_it_is():
    s, a, b = session()
    deck = s.deck
    s.select_pixels("one")                                   # any value: the session only keeps it
    s.select_pixels("two")
    s.select_pixels("two")                                   # the same again: no step
    assert s.pixels == "two" and len(s.history.undo_stack) == 2 and s.deck is deck and not s.modified
    assert s.undo() == "pixels" and s.pixels == "one" and s.deck is deck
    assert s.undo() == "pixels" and s.pixels is None and s.undo() == ""
    assert s.redo() == "pixels" and s.redo() == "pixels" and s.pixels == "two" and s.redo() == ""


def test_a_change_to_the_deck_holds_what_was_selected_and_a_change_joined_to_it_is_no_step():
    s, a, b = session()
    s.select_pixels("one")
    s.commit_slide(s.current.replace_obj(replace(a, w=30)))
    s.select_pixels("moved", step=False)                     # with the pixels: the same step
    assert len(s.history.undo_stack) == 2
    assert s.undo() == "deck" and s.pixels == "one" and s.deck.slides[0].find(1) == a
    assert s.redo() == "deck" and s.pixels == "moved" and s.deck.slides[0].find(1).w == 30


def test_forgetting_the_selected_pixels_leaves_the_steps_that_changed_the_deck_and_only_those():
    s, a, b = session()
    s.select_pixels("one")
    s.commit_slide(s.current.replace_obj(replace(a, w=30)))
    s.select_pixels("two")
    s.commit_slide(s.current.replace_obj(replace(a, w=40)))
    s.select_pixels("three")
    assert s.undo() and s.undo() and s.undo()                # back to w=30 with "one" selected
    assert len(s.history.undo_stack) == 2 and len(s.history.redo_stack) == 3
    s.forget_pixels()
    assert s.pixels is None and len(s.history.undo_stack) == 1 and len(s.history.redo_stack) == 1
    assert s.redo() == "deck" and s.deck.slides[0].find(1).w == 40 and s.pixels is None and not s.redo()
    assert s.undo() == "deck" and s.undo() == "deck" and s.deck.slides[0].find(1) == a
    assert s.pixels is None and not s.undo()
