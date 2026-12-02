"""Where the hint line and the readout go (editor/placing.py)."""

from pixeldeck.editor.placing import FLEES, RETURNS, choose

HOME, LEFT, UP = (250, 170, 70, 10), (0, 170, 70, 10), (250, 0, 70, 10)
PLACES = {"se": [HOME], "sw": [LEFT], "ne": [UP]}


def test_a_part_is_at_home_when_nothing_is_in_the_way():
    assert choose("se", PLACES) == "se" and choose("sw", PLACES, pointer=(100, 100)) == "se"


def test_it_leaves_for_the_pointer_and_comes_home_only_once_the_pointer_is_well_clear():
    assert choose("se", PLACES, pointer=(250 - FLEES - 1, 175)) == "se"
    assert choose("se", PLACES, pointer=(250 - FLEES, 175)) == "sw"
    assert choose("sw", PLACES, pointer=(250 - RETURNS + 1, 175)) == "sw"       # no flicker at the edge
    assert choose("sw", PLACES, pointer=(250 - RETURNS, 175)) == "se"


def test_it_is_never_put_where_another_part_is_or_touches():
    hint = (0, 170, 250, 10)                                   # reaches the readout's home
    assert choose("se", PLACES, taken=[hint]) == "ne"
    assert choose("se", PLACES, taken=[hint], settle=False) == "ne"
    assert choose("se", PLACES, taken=[(0, 170, 249, 10)]) == "se"


def test_it_keeps_clear_of_what_is_being_edited_by_the_distance_it_keeps_from_the_pointer():
    assert choose("se", PLACES, keep_clear=[(200, 150, 60, 20 - FLEES)]) == "se"
    assert choose("se", PLACES, keep_clear=[(200, 150, 60, 20 - FLEES + 1)]) == "sw"
    assert choose("se", PLACES, keep_clear=[(0, 150, 320, 30)]) == "ne"


def test_when_every_place_covers_what_is_edited_it_takes_the_one_that_covers_least():
    everything = [(0, 0, 320, 180)]
    assert choose("sw", PLACES, keep_clear=everything) == "sw"                  # all alike: it stays
    assert choose("se", PLACES, keep_clear=[(0, 20, 320, 160), (0, 0, 280, 20)]) == "ne"


def test_between_events_it_only_leaves_a_place_it_cannot_have():
    assert choose("sw", PLACES, pointer=(5, 175), settle=False) == "sw"
    assert choose("sw", PLACES, keep_clear=[LEFT], settle=False) == "sw"
    assert choose("sw", PLACES, taken=[LEFT], settle=False) == "se"
