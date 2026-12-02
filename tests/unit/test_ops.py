"""The operations on a slide's selection (pixeldeck/edit/ops.py, rotating.py),
tried on their own: a slide and a selection in, a slide out."""

from pixeldeck.doc.deck import Slide
from pixeldeck.doc.objects import Line, Rect, Text
from pixeldeck.edit import ops, rotation


def slide():
    title = Text(4, 4, "Title", id=1)
    a, b, c = Rect(10, 10, 20, 20, id=2), Line(0, 0, 9, 9, id=3), Rect(50, 50, 8, 6, id=4)
    return Slide((title, a, b, c), title_id=1), (title, a, b, c)


def ids(s):
    return [o.id for o in s.objects]


def test_order_moves_the_selection_and_stops_at_the_ends():
    s, _ = slide()
    assert ids(ops.order(s, {2}, "up")) == [1, 3, 2, 4]
    assert ids(ops.order(s, {2}, "top")) == [1, 3, 4, 2]
    assert ids(ops.order(s, {4}, "up")) == [1, 2, 3, 4]
    assert ids(ops.order(s, {3, 4}, "bottom")) == [3, 4, 1, 2]
    assert ids(ops.order(s, {2, 3}, "down")) == [2, 3, 1, 4]
    assert ops.order(s, set(), "top") is s


def test_copies_get_fresh_ids_and_paste_lands_beside_the_originals_or_at_the_pointer():
    s, (_t, a, b, _c) = slide()
    assert ops.paste_offset(s, [a, b]) == (4, 4)              # the originals are still there
    assert ops.paste_offset(ops.delete(s, {2, 3}), [a, b]) == (0, 0)
    assert ops.paste_offset(s, [a, b], at=(100, 90)) == (100, 90)   # their box starts at 0, 0
    new, sel = ops.add_copies(s, [a, b], 4, 4, 9)
    assert sel == {9, 10} and new.objects[-2:] == (a.moved(4, 4).with_id(9), b.moved(4, 4).with_id(10))


def test_a_hidden_title_is_not_moved_deleted_or_restyled():
    s, (title, a, _b, _c) = slide()
    from dataclasses import replace
    hidden = replace(s, title_shown=False)
    assert ops.selected(hidden, {1, 2}) == [a]
    assert ops.move(hidden, {1, 2}, 3, 0).find(1) == title
    assert ids(ops.delete(hidden, {1, 2})) == [1, 3, 4]


def test_grouping_puts_the_group_in_place_of_the_topmost_and_leaves_the_title_out():
    s, (title, a, b, c) = slide()
    assert ops.group_or_ungroup(s, {2}, 9) is None and ops.group_or_ungroup(s, {1, 2}, 9) is None
    grouped, sel = ops.group_or_ungroup(s, {1, 2, 4}, 9)
    assert sel == {9} and ids(grouped) == [1, 3, 9] and grouped.find(9).members() == (a, c)
    apart, parts = ops.group_or_ungroup(grouped, {9}, 20)
    assert parts == {20, 21} and ids(apart) == [1, 3, 20, 21]
    assert apart.find(20) == a.with_id(20) and ops.can_group([grouped.find(9)]) and not ops.can_group([a])


def test_restyle_reaches_only_what_has_the_property():
    s, (_t, a, b, _c) = slide()
    new, last = ops.restyle(s, {2, 3}, "fill", fill=(1, 2, 3))
    assert new.find(2).style.fill == (1, 2, 3, 255) and new.find(3) == b and last == new.find(2)
    assert ops.restyle(s, {3}, "fill", fill=(1, 2, 3)) == (s, None)


def test_text_scale_steps_through_whole_numbers_and_whole_fractions_between_1_16th_and_16():
    t = Text(0, 0, "A", sx=16, sy=1, id=1)
    assert (ops.scaled_text(t, 1, -1).sx, ops.scaled_text(t, 1, -1).sy) == (16, 0.5)
    assert (ops.scaled_text(t, -1, 1).sx, ops.scaled_text(t, -1, 1).sy) == (15, 2)
    assert ops.scaled(1 / 2, 1 / 3, -1, 1) == (1 / 3, 1 / 2)
    assert ops.scaled(1 / 16, 1, -1, 0) == (1 / 16, 1)
    assert ops.scaled(1.37, 0.7, 1, -1) == (2, 0.5)       # from a scale in between: the next step
    assert ops.scaled(1.37, 0.7, -1, 1) == (1, 1)


def test_rotations_in_a_row_are_worked_out_from_where_they_began():
    s, (_t, a, b, _c) = slide()
    objs = lambda sl: ops.selected(sl, {2, 3})
    cur, rotations = s, None
    for _ in range(4):
        cur, rotations = rotation.rotate(cur, 0, objs(cur), rotations, 90)
    assert cur == s and rotations.angle == 0
    cur, rotations = rotation.rotate(cur, 0, objs(cur), rotations, flip="across")
    cur, rotations = rotation.rotate(cur, 0, objs(cur), rotations, flip="across")
    assert cur == s
    moved = ops.move(cur, {2}, 1, 0)                           # something else happened in between
    _cur, again = rotation.rotate(moved, 0, objs(moved), rotations, 90)
    assert again.base[2] == a.moved(1, 0) and again.angle == 90
    assert rotation.rotate(s, 0, [], rotations, 90) == (s, rotations)


# -- the slides of a deck (pixeldeck/edit/slides.py) --------------------------------------------
def deck():
    from pixeldeck.doc.background import ColorBg
    from pixeldeck.doc.deck import Deck
    first = Slide((Text(4, 4, "One", "micro", 2, 1, id=1), Rect(1, 1, 5, 5, id=2)), ColorBg((9, 9, 9)),
                  "fade", title_id=1)
    return Deck((first, Slide((Rect(0, 0, 3, 3, id=3),))))


def title_for(new_id):
    from pixeldeck.edit import slides
    return slides.new_title(new_id, "lcd", 1, 1, (255, 0, 0, 255))


def test_a_new_slide_takes_after_the_one_before_and_a_copy_gets_fresh_ids():
    from pixeldeck.edit import slides
    d = deck()
    blank = slides.blank_after(d, 0, title_for)
    t = blank.title_obj
    assert (t.text, t.font, t.sx, t.id) == ("", "micro", 2, 4) and blank.background == d.slides[0].background
    assert blank.transition == "cut" and slides.blank_after(d, 1, title_for).title_obj.font == "lcd"
    copy = slides.copy_of(d, 0)
    assert [o.id for o in copy.objects] == [4, 5] and copy.title_id == 4 and copy.title == "One"
    longer = slides.insert_after(d, 0, copy)
    assert longer.slides[1] is copy and len(longer.slides) == 3


def test_slides_are_removed_and_moved_but_never_all_of_them_and_never_off_the_ends():
    from pixeldeck.edit import slides
    d = deck()
    one = slides.remove(d, 0)
    assert len(one.slides) == 1 and slides.remove(one, 0) is one
    assert slides.swap(d, 0, -1) == (d, 0) and slides.swap(d, 1, 1) == (d, 1)
    moved, m = slides.swap(d, 0, 1)
    assert m == 1 and moved.slides == (d.slides[1], d.slides[0])
    assert [slides.followed(c, 0, 1) for c in (0, 1, 2)] == [1, 0, 2]


def test_titles_backgrounds_and_transitions():
    from pixeldeck.edit import slides
    d = deck()
    assert slides.with_title(d, 0, title_for) is d
    titled = slides.with_title(d, 1, title_for)
    assert titled.slides[1].title_id == 4 and titled.slides[1].title == ""
    assert slides.retitled(titled, 1, "Two").slides[1].title == "Two"
    hidden = slides.retitled(titled, 1, "Two", False).slides[1]
    assert hidden.title == "Two" and not hidden.title_shown
    assert slides.retitled(titled, 1, "Two").slides[1].title_shown       # left as it was
    assert slides.background_to_all(d, 0).slides[1].background == d.slides[0].background
    assert [s.transition for s in slides.transition_to_all(d, 0).slides] == ["fade", "fade"]
    assert slides.set_transition(d, 1, "push").slides[1].transition == "push"
