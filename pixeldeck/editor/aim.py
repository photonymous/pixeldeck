"""What the pointer is aimed at: worked out once for each frame drawn
(`App.frame`) from the editor (`Editor.aim`) and the current tool
(`Tool.aim`), and read by everything that shows it. Those are the pointer,
a grabber drawn on what a drag would take hold of, and the hover strobe
on the object a click would select."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from ..pixels.surface import Surface


@dataclass(frozen=True)
class Aim:
    # The pointer's name: a sprite of ui/pointers.py, "tip" (the Pencil's
    # ring), "brush" (Select pixels' Brush: the ring alone) or a grabber's ("wall_n".."corner_se", "point", "side",
    # "fold_v", "fold_h").
    pointer: str
    # Draws a grabber on the ants or the outline it grabs, in place of a sprite.
    grabber: Optional[Callable[[Surface], None]] = None
    # The object a click there would select (the Select tool), which the hover strobe marks.
    target: object = None
