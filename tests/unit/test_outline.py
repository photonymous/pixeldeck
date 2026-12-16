"""The outline that Object > Image > Draw outline draws (pixels/outline.py)."""

import pytest

from pixeldeck.pixels.outline import outlined

ART, CLEAR, INK = (200, 0, 0, 255), (9, 9, 9, 0), (0, 0, 0, 255)


def pixels(*rows):
    """Rows of `#` (the art) and `.` (transparent) as (w, h, RGBA pixels)."""
    return len(rows[0]), len(rows), b"".join(bytes(ART if c == "#" else CLEAR) for row in rows for c in row)


def drawn(*rows):
    """The same rows after the outline is drawn, with `o` for the outline."""
    w, h, data = pixels(*rows)
    (out,), (left, _top, right, _bottom) = outlined(w, h, (data,), INK)
    wide = w + left + right
    names = {ART: "#", INK: "o"}
    text = "".join(names.get(tuple(out[o:o + 4]), "." if not out[o + 3] else "?") for o in range(0, len(out), 4))
    return [text[k:k + wide] for k in range(0, len(text), wide)]


@pytest.mark.parametrize("rows, want", [
    (["#"], [".o.", "o#o", ".o."]),                                        # grows on every side, with no corners
    (["....", ".##.", "...."], [".oo.", "o##o", ".oo."]),                  # room on every side: the same size
    (["#..", "##.", "..."], [".o..", "o#o.", "o##o", ".oo."]),             # grows at the left and top alone
    (["...", "..."], ["...", "..."]),                                      # no art: no outline
])
def test_the_outline_is_the_transparent_pixels_that_share_an_edge_with_the_art(rows, want):
    assert drawn(*rows) == want


def test_a_hole_is_outlined_only_if_one_of_its_pixels_stays_transparent():
    full = ["####", "#..#", "#..#", "####"]
    assert drawn(*full) == [".oooo.", "o####o", "o#..#o", "o#..#o", "o####o", ".oooo."]
    roomy = ["#####", "#...#", "#...#", "#...#", "#####"]
    assert [r[1:-1] for r in drawn(*roomy)[1:-1]] == ["#####", "#ooo#", "#o.o#", "#ooo#", "#####"]
    # Two holes: each is decided on its own.
    both = ["#######", "#.#...#", "###...#", "###...#", "#######"]
    assert [r[1:-1] for r in drawn(*both)[1:-1]] == ["#######", "#.#ooo#", "###o.o#", "###ooo#", "#######"]


def test_a_narrow_gap_that_is_open_to_the_outside_is_outlined():
    assert drawn("#.#", "#.#", "###") == [".o.o.", "o#o#o", "o#o#o", "o###o", ".ooo."]


def test_semi_transparent_pixels_are_art_and_do_not_change():
    half = (0, 200, 0, 1)
    (out,), sides = outlined(1, 1, (bytes(half),), (1, 2, 3, 128))
    assert sides == (1, 1, 1, 1) and tuple(out[16:20]) == half
    assert tuple(out[4:8]) == (1, 2, 3, 128) and out[3] == 0


def test_all_frames_grow_together_by_what_any_of_them_needs():
    frames = [pixels(*rows)[2] for rows in (["#..", "...", "..."], ["...", "...", "..#"], ["...", "...", "..."])]
    out, sides = outlined(3, 3, frames, INK)
    assert sides == (1, 1, 1, 1) and all(len(f) == 4 * 25 for f in out)
