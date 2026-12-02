"""How far off the slide anything may be (specification, section 5.7):
half a slide past it, each way, and the functions that keep a move, a
paste and a resize to that."""

from pixeldeck.pixels.geom import further_out, limited, limited_sides, out_of, pulled_in
from pixeldeck.pixels.surface import AROUND, H, W


def test_the_area_is_the_slide_in_the_middle_of_one_twice_as_wide_and_high():
    assert AROUND == (-160, -90, 640, 360) and (W, H) == (320, 180)
    assert out_of((0, 0, W, H), AROUND) == (0, 0, 0, 0)
    assert out_of((-170, -95, 700, 400), AROUND) == (10, 5, 50, 35)


def test_a_move_is_cut_short_at_each_edge():
    box = (10, 20, 30, 40)
    assert limited(-500, 0, [box], AROUND) == (-170, 0)          # its left edge at -160
    assert limited(500, 0, [box], AROUND) == (440, 0)            # its right edge at 480
    assert limited(0, -500, [box], AROUND) == (0, -110)
    assert limited(0, 500, [box], AROUND) == (0, 210)
    assert limited(-500, 500, [box], AROUND) == (-170, 210)      # each way on its own
    assert limited(-7, 9, [box], AROUND) == (-7, 9)              # a move that stays inside is all taken


def test_several_boxes_stop_together_at_the_first_to_reach_an_edge():
    near, far = (-150, 0, 20, 20), (100, 0, 20, 20)
    assert limited(-50, 0, [near, far], AROUND) == (-10, 0)
    assert limited(-50, 0, [far, near], AROUND) == (-10, 0)      # whatever their order
    assert limited(500, 0, [near, far], AROUND) == (360, 0)


def test_a_box_already_beyond_goes_no_further_but_may_come_back():
    beyond = (-200, 0, 20, 20)                                   # 40 px past the left edge
    assert limited(-5, 0, [beyond], AROUND) == (0, 0)
    assert limited(60, 3, [beyond], AROUND) == (60, 3)
    big = (-200, -100, 1000, 400)                                # bigger than the area: out on every side
    assert limited(-5, -5, [big], AROUND) == (0, 0) and limited(5, 5, [big], AROUND) == (0, 0)


def test_a_dragged_side_stops_at_the_edge_and_the_others_are_free():
    box = (400, 100, 50, 50)                                     # its right edge 30 short of 480
    assert limited_sides(box, "e", 100, 0, AROUND) == (30, 0)
    assert limited_sides(box, "w", 100, 0, AROUND) == (100, 0)   # the left side, dragged right: inward
    assert limited_sides(box, "se", 100, 500, AROUND) == (30, 120)
    assert limited_sides(box, "nw", -1000, -1000, AROUND) == (-560, -190)


def test_further_out_is_about_any_one_side():
    old = (-150, 0, 20, 20)
    assert not further_out((-160, 0, 30, 20), old, AROUND)
    assert further_out((-161, 0, 31, 20), old, AROUND)
    assert not further_out((-200, 0, 20, 20), (-200, 0, 20, 20), AROUND)     # as far out as it was
    assert not further_out((-190, 0, 20, 20), (-200, 0, 20, 20), AROUND)     # coming back


def test_a_box_wholly_beyond_is_pulled_back_just_inside_and_any_other_is_left():
    assert pulled_in((-300, 10, 20, 20), AROUND) == (140, 0)     # its left edge onto -160
    assert pulled_in((900, 600, 20, 20), AROUND) == (-440, -350)
    assert pulled_in((-170, 10, 20, 20), AROUND) == (0, 0)       # partly inside: left alone
    assert pulled_in((0, 0, 20, 20), AROUND) == (0, 0)
    assert pulled_in((2000, 0, 1000, 20), AROUND) == (-2160, 0)  # wider than the area: its left edge on the area's
