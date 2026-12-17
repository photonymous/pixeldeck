"""Slides: going through them, adding, duplicating, removing and moving them,
their titles, backgrounds and transitions."""

from __future__ import annotations

from typing import Callable, Optional

from ..doc.background import BACKGROUNDS, ImageBg
from ..doc.deck import Slide
from ..pixels.patterns import SOLID_BLACK
from ..ui.menu import MenuChain, MenuLevel
from ..edit import ops, slides as deck_ops
from . import menus
from .dialogs.prompt import Prompt
from .dialogs.slides import SlideList
from .pickers.base import previewing
from .pickers.color import ColorPicker
from .pickers.dither import DitherPicker
from .pickers.gradient import GradientPicker


# The picker that chooses each kind of background, and what its arguments
# begin with (the color chooser wants a heading). An image is chosen from a
# file list instead (FileOps.background_dialog).
BACKGROUND_PICKERS = {
    "color": (ColorPicker.single, ("BACKGROUND",)),
    "dither": (DitherPicker, ()),
    "gradient": (GradientPicker, ()),
}


class SlideOps:
    def __init__(self, ed):
        self.ed = ed
        self.list_target: Optional[int] = None      # the slide list's highlighted slide

    @property
    def session(self):
        return self.ed.session

    def changed(self) -> None:
        self.ed.app.slide_changed()

    # -- going ----------------------------------------------------------------------------
    def go(self, step: int) -> None:
        self.go_to(self.session.slide_no + step)

    def go_to(self, n: int) -> None:
        self.ed.cancel_gestures()
        before = self.session.slide_no
        self.session.go(n)
        if self.session.slide_no != before:
            self.changed()
            self.ed.app.hide_pointer()         # nothing lights up on the new slide until the mouse moves

    # -- adding and removing ----------------------------------------------------------------
    def new_title(self, new_id: int):
        s = self.session
        return deck_ops.new_title(new_id, s.font, s.sx, s.sy, s.style.ink, s.smooth, s.line_gap)

    def add(self, after: Optional[int] = None) -> None:
        s = self.session
        n = s.slide_no if after is None else after
        blank = deck_ops.blank_after(s.base, n, self.new_title)
        s.commit(deck_ops.insert_after(s.base, n, blank), (), slide_no=n + 1, affected=(n, n + 1))
        self.changed()

    def duplicate(self, n: Optional[int] = None) -> None:
        s = self.session
        n = s.slide_no if n is None else n
        s.commit(deck_ops.insert_after(s.base, n, deck_ops.copy_of(s.base, n)), (), slide_no=n + 1,
                 affected=(n, n + 1))
        self.changed()

    def remove(self, n: Optional[int] = None) -> None:
        s = self.session
        n = s.slide_no if n is None else n
        if len(s.base.slides) < 2:
            return
        deck = deck_ops.remove(s.base, n)
        last = len(deck.slides) - 1
        if n < s.slide_no:                         # a slide before the current slide: the same slide stays current
            s.commit(deck, s.selection, slide_no=s.slide_no - 1, affected=(n, min(n, last)))
        else:
            s.commit(deck, () if n == s.slide_no else s.selection, slide_no=min(s.slide_no, last),
                     affected=(n, min(n, last)))
        self.changed()

    def move_slide(self, n: int, step: int) -> int:
        s = self.session
        deck, m = deck_ops.swap(s.base, n, step)
        if m != n:
            s.commit(deck, s.selection, slide_no=deck_ops.followed(s.slide_no, n, m), affected=(n, m))
        return m

    def move(self, step: int) -> None:
        self.move_slide(self.session.slide_no, step)

    # -- titles ---------------------------------------------------------------------------
    def title_prompt(self, n: Optional[int] = None) -> None:
        s = self.session
        n = s.slide_no if n is None else n
        base = deck_ops.with_title(s.base, n, self.new_title)
        slide = base.slides[n]
        self.ed.app.stack.push(Prompt(self.ed, f"SLIDE {n + 1} TITLE", slide.title,
                                      *previewing(s, lambda text, shown: deck_ops.retitled(base, n, text, shown)),
                                      check="Show on the slide", ticked=slide.title_shown))

    # -- backgrounds ----------------------------------------------------------------------
    def set_background(self, bg) -> None:
        s = self.session
        s.commit(deck_ops.set_background(s.base, s.slide_no, bg))

    def with_background(self, make: Callable):
        """(apply, done, cancel) for a picker that chooses the current slide's
        background: `make(*chosen)` is the background."""
        s = self.session
        return previewing(s, lambda *chosen: deck_ops.set_background(s.base, s.slide_no, make(*chosen)))

    def pick_background(self, kind: str) -> None:
        """Choose a background of this kind for the current slide, starting
        from the one it has (or, if that is another kind, from its colors)."""
        cls, picker, before = BACKGROUNDS[kind], *BACKGROUND_PICKERS[kind]
        bg = self.session.slide.background
        start = bg if type(bg) is cls else cls.from_colors(bg.colors() or [SOLID_BLACK])
        self.ed.app.stack.push(picker(self.ed, *before, *start.choice(), self.ed.app.picker_at(),
                                      *self.with_background(cls.made)))

    def edit_background(self) -> None:
        """Slide > Background > Edit: the background becomes a selected
        bitmap at the bottom of the stacking order. A background that
        repeats across the slide is a tile: the bitmap is then drawn in
        with Tiled on, so the slide keeps showing the repeats."""
        s = self.session
        bg = s.current.background
        s.commit_slide(*ops.edit_background(s.current, s.new_id()))
        if isinstance(bg, ImageBg) and bg.repeats():
            self.ed.draw_tiled()

    def background_to_all(self) -> None:
        s = self.session
        s.commit(deck_ops.background_to_all(s.base, s.slide_no))

    # -- transitions ----------------------------------------------------------------------
    def transition_slide_no(self) -> int:
        """The slide whose transition is being chosen: the slide list's
        highlighted one while it is choosing, else the current slide."""
        n = self.list_target if self.list_target is not None else self.session.slide_no
        return min(n, len(self.session.base.slides) - 1)

    def transition_target(self) -> Slide:
        return self.session.base.slides[self.transition_slide_no()]

    def set_transition(self, name: str) -> None:
        s = self.session
        s.commit(deck_ops.set_transition(s.base, self.transition_slide_no(), name))

    def transition_to_all(self) -> None:
        s = self.session
        s.commit(deck_ops.transition_to_all(s.base, self.transition_slide_no()))

    # -- the slide list -----------------------------------------------------------------------
    def open_list(self) -> None:
        self.ed.cancel_gestures()
        self.ed.app.stack.push(SlideList(self.ed))

    def listed(self) -> int:
        layer = self.ed.app.stack.find(SlideList)
        return layer.current if layer is not None else self.session.slide_no

    def list_layer(self):
        return self.ed.app.stack.find(SlideList)

    def list_add(self) -> None:
        n = self.listed()
        self.add(after=n)
        layer = self.list_layer()
        if layer:
            layer.current = n + 1

    def list_duplicate(self) -> None:
        n = self.listed()
        self.duplicate(n)
        layer = self.list_layer()
        if layer:
            layer.current = n + 1

    def list_remove(self) -> None:
        self.remove(self.listed())

    def list_title(self) -> None:
        self.title_prompt(self.listed())

    def list_transition(self) -> None:
        layer = self.list_layer()
        n = self.listed()
        self.list_target = n
        items = menus.submenu(self.ed, "transition")
        x, y = (layer.box[0] + 150, layer.box[1] + 14) if layer else (100, 40)

        def closed():
            self.list_target = None

        self.ed.app.stack.push(MenuChain(MenuLevel(items, x, y), on_close=closed,
                                         on_help=self.ed.help.menu_item))
