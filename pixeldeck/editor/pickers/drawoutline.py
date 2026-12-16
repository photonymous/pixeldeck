"""The Draw outline box (Object > Image > Draw outline...): the color of the
outline drawn around the art of the selected bitmaps, and of the selected
GIFs in every frame (pixels/outline.py).

The one row is the color. It starts as black. The eyedropper and Preview
(P) are the ones that the Replace color box has too (slidecolors.py).
Enter draws the outline as one undo step, whether or not Preview is
checked, and Esc cancels.
"""

from __future__ import annotations

from ...pixels.patterns import SOLID_BLACK
from ...ui.boxtext import OK_LINE
from .slidecolors import SlideColorsBox


class DrawOutlineBox(SlideColorsBox):
    help_name = "picker.draw_outline"
    help_title = title = "DRAW OUTLINE"
    width = 132               # wide enough for a hex code with its alpha, and Preview beside it
    cells_x = 30
    below = 1
    labels = {"color": "&Color"}
    titles = {"color": "OUTLINE COLOR"}
    starts_previewed = True
    keys = [[("←→", "color"), ("Space", "open")], OK_LINE]

    def __init__(self, ed, at, apply, done, cancel):
        super().__init__(ed, at, ("color",), {"color": SOLID_BLACK}, 0, apply, done, cancel)

    def chosen(self) -> tuple:
        return (self.values["color"],)
