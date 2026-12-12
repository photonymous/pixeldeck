"""Golden frames: the approved screens are the test (specification, section 1)."""

import pytest

from devtools.driver import starting_with
from . import frames, picture
from .scenarios import LIGHT, SCENARIOS

NAMES = frames.order()
# The screens of Light mode and of the Preferences box, and the slow ones,
# run before a commit, not after every change.
MODE_SCREENS = {n for n in NAMES if n.startswith("light_") or n == "preferences"}
# Screens that take over the Quick tier's 30 ms for a single test.
SLOW_SCREENS = {"jpeg_colors", "jpeg_colors_auto", "picture_pasted", "picture_fill", "colors_kept_open",
                "colors_kept_keys", "colors_kept_shape", "cannot_save_too_large", "picture_gif"}
PRESENTING = [n for n in NAMES if n.startswith("present")]
DARK_SCENARIOS = [n for n in NAMES if not n.startswith("light_")]


def test_every_approved_screen_has_a_scenario_and_every_scenario_a_screen():
    assert set(NAMES) == set(SCENARIOS)


@pytest.mark.parametrize("name", [pytest.param(n, marks=pytest.mark.commit) if n in MODE_SCREENS | SLOW_SCREENS else n
                                  for n in NAMES])
def test_golden(name):
    expected, got = frames.approved(name), frames.shot(name)
    assert expected is not None, f"{name} has no approved frame: devtools/screens.py --accept {name}"
    if got != expected:
        where = picture.write_diff(name, expected, got)
        pytest.fail(f"{name}: {picture.count_diff(expected, got)} pixels differ from the approved screen "
                    f"(first: {picture.first_diffs(expected, got, 3)}); see {where}")


@pytest.mark.commit
def test_every_scenario_draws_in_light_mode():
    """Only some screens are approved in Light; every other one must at
    least draw in it. Presenting belongs to the deck: it draws exactly the
    approved frames in Light too. (A screen with no interface on it, such
    as a text being typed, draws the same in both modes.)"""
    failed = []
    for name in DARK_SCENARIOS:
        try:
            frame = starting_with(LIGHT, SCENARIOS[name]).frame()
        except Exception as e:          # noqa: BLE001 - name every scenario that fails
            failed.append(f"{name}: {type(e).__name__}: {e}")
            continue
        if name in PRESENTING and frame != frames.approved(name):
            failed.append(f"{name}: presenting is not the same in Light")
    assert not failed, failed


def test_there_are_screens_of_presenting():
    assert len(PRESENTING) == 7, PRESENTING
