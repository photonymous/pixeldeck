"""Mirror's geometry for one picture (edit/folds.py, `Mirror`), tried
without an editor."""

from dataclasses import dataclass, replace
from typing import Optional

from pixeldeck.doc.objects.mirroring import Mirroring
from pixeldeck.edit import folds
from pixeldeck.edit.folds import Mirror
from pixeldeck.pixels.region import Region


@dataclass(frozen=True)
class Pic:
    """A picture, upright and pixel for pixel, as folds see one: a box and Mirror."""
    x: int
    y: int
    w: int
    h: int
    mirror: Optional[Mirroring] = None

    def box(self):
        return (self.x, self.y, self.w, self.h)


def test_off_it_changes_nothing_and_a_picture_folds_through_its_middle():
    pic = Pic(10, 20, 8, 5)
    off = folds.of(pic)
    assert off.images({(11, 21)}) == {(11, 21)} and off.side_of(11, 21) == (0, 0)
    assert len(off.twins()) == 1 and folds.of(None) == Mirror()
    pic = folds.toggled(pic, "x")
    m = folds.of(pic)
    assert (m.across, m.down, m.fx) == (True, False, 2 * 10 + 8)
    assert folds.toggled(pic, "x").mirror is None          # off, in the middle: what a new picture has


def test_a_dragged_fold_moves_with_the_picture_and_stays_put_when_its_canvas_grows():
    pic = folds.with_fold(folds.toggled(Pic(10, 20, 8, 5), "x"), "x", 25)
    assert folds.at(pic)[0] == 25 and folds.moved(pic) and pic.mirror.fx == 5
    assert folds.at(replace(pic, x=30))[0] == 65             # moved with it
    grown = replace(pic, x=6, w=12, mirror=pic.mirror.shifted(4, 0))
    assert folds.at(grown)[0] == 25                          # grown 4 at the left: still on the slide where it was
    assert folds.at(replace(pic, w=2))[0] == 23              # always inside the picture
    assert not folds.moved(folds.centered(pic)) and folds.at(folds.centered(pic))[0] == 28


def test_points_and_a_region_are_mirrored_about_the_folds_and_cut_to_the_picture():
    m = Mirror(True, True, 8, 6, (0, 0, 8, 6))           # folds between pixels 3|4 and 2|3
    assert m.images({(0, 0)}) == {(0, 0), (7, 0), (0, 5), (7, 5)}
    assert set(m.region(Region.rect((0, 0, 1, 1))).points()) == {(0, 0), (7, 0), (0, 5), (7, 5)}
    small = m._replace(box=(0, 0, 4, 3))                 # the images off the picture are cut off
    assert set(small.region(Region.rect((0, 0, 1, 1))).points()) == {(0, 0)}


def test_sides_name_each_part_and_a_pixel_on_a_fold_counts_as_left_of_it():
    m = Mirror(True, False, 9, 0, (0, 0, 9, 1))          # the fold through the middle of pixel 4
    sides = dict((side, part) for part, side in m.sides(Region.rect((0, 0, 9, 1))))
    assert set(sides) == {(-1, 0), (1, 0)}
    assert sides[(-1, 0)].has(4, 0) and sides[(1, 0)].has(4, 0)
    assert m.side_of(4, 0) == (-1, 0) and m.side_of(5, 0) == (1, 0)


def test_walls_dragged_keep_a_rectangle_the_mirror_image_of_itself():
    m = Mirror(True, False, 20, 0, (0, 0, 20, 10))       # the fold between pixels 9|10
    was = (6, 2, 8, 3)                                   # 6..13: its own mirror image
    assert m.kept_walls((4, 2, 10, 3), "w", was) == (4, 2, 12, 3)    # the east wall goes out with it
    assert m.kept_walls((3, 2, 11, 3), "w", (3, 2, 5, 3)) == (3, 2, 11, 3)   # was not: as dragged
