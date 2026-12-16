"""Undo and redo: a list of states. Undo is "use the previous one".

A state is everything a step can change, as one immutable value: the deck,
the slide shown, the selected objects, and the pixels Select pixels has
selected. A step that changes any of them puts the state before it on the
list; nothing has a hand-written inverse.
"""

from __future__ import annotations

from typing import List, NamedTuple, Optional, Tuple

DEPTH = 200      # undo keeps the last 200 steps


class Entry(NamedTuple):
    """The state at one end of a step: before it (undo) or after it (redo)."""

    deck: object
    slide_no: int
    selection: frozenset           # the ids of the selected objects
    pixels: object = None          # what Select pixels has selected (pixels/region.py, `Selected`)
    pixels_only: bool = False      # did that step change `pixels` and nothing else?
    # The slide that the step affected: its number before the step and its
    # number after the step. None when the step did not record a slide.
    affected: Optional[Tuple[int, int]] = None
    # The slide shown and the selected objects at the other end of the
    # step. None when the step did not record them.
    other_view: Optional[Tuple[int, frozenset]] = None
    # The style of the next object before the step and after the step. None
    # when the step did not change it.
    next_styles: Optional[tuple] = None


class History:
    def __init__(self, depth: int = DEPTH):
        self.depth = depth
        self.undo_stack: List[Entry] = []
        self.redo_stack: List[Entry] = []

    def push(self, before: Entry) -> None:
        self.undo_stack.append(before)
        if len(self.undo_stack) > self.depth:
            del self.undo_stack[0]
        self.redo_stack.clear()

    def undo(self, current: Entry) -> Optional[Entry]:
        return self._step(self.undo_stack, self.redo_stack, current)

    def redo(self, current: Entry) -> Optional[Entry]:
        return self._step(self.redo_stack, self.undo_stack, current)

    @staticmethod
    def _step(taken: List[Entry], given: List[Entry], current: Entry) -> Optional[Entry]:
        """The state at the other end of the next step; `current` is kept
        as the end of the same step to come back to. If another slide is
        shown than the slide shown at that end when the step was made, the
        kept end shows that slide and its selected objects again, so that
        the step is undone or redone where the step can be seen."""
        if not taken:
            return None
        got = taken.pop()
        back = current._replace(pixels_only=got.pixels_only, affected=got.affected,
                                other_view=(got.slide_no, got.selection), next_styles=got.next_styles)
        if got.other_view is not None and got.other_view[0] != current.slide_no:
            back = back._replace(slide_no=got.other_view[0], selection=got.other_view[1])
        given.append(back)
        return got

    def record_after(self, slide_no: int, selection: frozenset) -> None:
        """The step just made ends with this slide shown and these objects
        selected."""
        if self.undo_stack:
            self.undo_stack[-1] = self.undo_stack[-1]._replace(other_view=(slide_no, selection))

    def forget_pixels(self) -> None:
        """Select pixels is put away: the steps that changed only what it
        had selected are forgotten, and no other step brings selected
        pixels back."""
        for stack in (self.undo_stack, self.redo_stack):
            stack[:] = [e._replace(pixels=None) for e in stack if not e.pixels_only]

    def holds_pixels(self) -> bool:
        """Would undo or redo bring selected pixels back?"""
        return any(e.pixels is not None or e.pixels_only for stack in (self.undo_stack, self.redo_stack)
                   for e in stack)

    def clear(self) -> None:
        self.undo_stack.clear()
        self.redo_stack.clear()
