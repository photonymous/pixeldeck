"""Mirror as a bitmap or GIF keeps it (Tools > Mirror; specification,
section 6): whether the Pencil, the Floodfill tool and Select pixels work
in it mirrored left to right (`across`, Horizontal) and top to bottom
(`down`, Vertical), and where each fold is once its line has been dragged.

It belongs to the picture, like its angle: it is saved in the deck, every
change to it is an undo step, and a copy of the picture keeps it. A new
picture has none (`None`).

A fold is counted in half pixels from the picture's own top-left pixel,
so it moves with the picture. An even number falls between two pixels,
an odd one through the middle of a pixel. A fold whose line was never
dragged (None) runs through the picture's middle, whatever its size. When
the picture's canvas grows or shrinks at its left or top (`shifted`), a
dragged fold is renumbered so that it stays where it was on the slide."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional


@dataclass(frozen=True)
class Mirroring:
    across: bool = False          # Horizontal: mirrored left to right, about the vertical fold
    down: bool = False            # Vertical: mirrored top to bottom, about the horizontal fold
    fx: Optional[int] = None      # the vertical fold, in half pixels from the left edge; None: the middle
    fy: Optional[int] = None      # the horizontal fold, from the top edge; None: the middle

    def shifted(self, dx: int, dy: int) -> "Mirroring":
        """The same folds after the canvas grew by `dx` pixels at its left
        and `dy` at its top (negative: it shrank there). A dragged fold
        stays where it was on the slide; one in the middle stays in the
        middle."""
        if (dx, dy) == (0, 0) or (self.fx is None and self.fy is None):
            return self
        return replace(self, fx=None if self.fx is None else self.fx + 2 * dx,
                       fy=None if self.fy is None else self.fy + 2 * dy)


OFF = Mirroring()


def kept(m: Optional[Mirroring]) -> Optional[Mirroring]:
    """`m` as a picture keeps it: None when Mirror is off with the folds in
    the middle, which is what a new picture has."""
    return None if m is None or m == OFF else m


def shifted(m: Optional[Mirroring], dx: int, dy: int) -> Optional[Mirroring]:
    """`Mirroring.shifted`, for a picture that may have none."""
    return None if m is None else m.shifted(dx, dy)
