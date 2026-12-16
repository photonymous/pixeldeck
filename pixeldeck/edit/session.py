"""The editing session: the open deck, the current slide, the selection, the
style for new objects, history, clipboard and the unsaved flag. No drawing.

What undo and redo go through is one state (edit/history.py): the deck, the
current slide, the selected objects and the pixels Select pixels has
selected. A change to the deck is a step (`commit`), and so is a change to
the selected pixels alone (`select_pixels`).

Three decks, and who uses which:

* `deck` is the deck as kept: what is saved, presented and undone. Only this
  module assigns it.
* `base` is the deck as edited: what every change is built on. It is `deck`,
  except while one object is being edited in place (below).
* `view` is what is shown: `base`, or `preview` while something is being
  dragged or chosen in a picker. A preview becomes the deck (one history
  step) when the gesture is finished, or is dropped when canceled.

Editing in place: a text being typed in, or a bitmap the pencil draws in,
may be shown differently from how it is kept (a rotated text is upright while
typed; a stretched bitmap is pixel for pixel while drawn in). That one
object is the *working object*. `begin_working` takes the two functions that
turn the kept object into the working one and back. From then on everything
handed to `commit` or `preview_slide` holds the object in its working form,
and `commit` turns it back before it reaches `deck`. So tools never need to
know that editing in place is going on.
"""

from __future__ import annotations

import posixpath
from dataclasses import replace
from typing import Callable, Iterable, List, NamedTuple, Optional, Tuple

from ..doc.deck import PALETTE_ROW, Deck, Slide, new_deck
from ..doc.objects import Obj
from ..doc.starts import tidied_deck
from ..doc.stats import colors_put
from ..doc.style import NO_COLOR, Style, rgba
from ..pixels.events import LEFT
from ..pixels.geom import clamp
from ..pixels.patterns import Color
from .history import Entry, History
from .ops import within_reach


# A run of arrow presses that move the selection is one undo step
# (`Session.commit_nudge`): a press joins the one before it when no more
# than this has passed since. It is longer than a keyboard's repeat delay
# (the wait before a held key starts repeating, usually 250 to 660 ms), so
# that a held key is always one step.
NUDGE_JOIN_MS = 1000


class _Nudge(NamedTuple):
    """The last press of a run of nudges: what the next one must match to join it."""
    way: tuple                     # (dx, dy)
    when: int                      # the time of the press, in milliseconds
    deck: Deck                     # the deck it left
    selection: frozenset           # what it moved, still selected
    slide_no: int


def _as_it_is(obj: Obj) -> Obj:
    return obj


def _kept_as_it_is(obj: Obj, origin: Obj) -> Optional[Obj]:
    return obj


class _Working:
    """The object being edited in place."""

    __slots__ = ("id", "slide_no", "origin", "obj", "clean", "kept", "to_working", "to_kept")

    def __init__(self, obj: Obj, slide_no: int, kept: Optional[Obj], to_working, to_kept):
        self.id = obj.id
        self.slide_no = slide_no
        self.to_working, self.to_kept = to_working, to_kept
        self.kept = kept                     # the object in `deck`; None if it is not there (yet)
        self.take(kept if kept is not None else obj)

    def take(self, origin: Obj) -> None:
        """Start again from the object as kept."""
        self.origin = origin                 # what the working object was made from
        self.obj = self.clean = self.to_working(origin)    # `clean`: as it was when last kept

    @property
    def changed(self) -> bool:
        return self.obj is not self.clean and self.obj != self.clean


def changed_slide(before: Deck, after: Deck) -> Optional[Tuple[int, int]]:
    """(n, n) when `after` differs from `before` in slide n alone, and None
    otherwise. Slides are values, so a slide that did not change is the
    same object in both decks."""
    if len(before.slides) != len(after.slides):
        return None
    changed = [n for n, (a, b) in enumerate(zip(before.slides, after.slides)) if a is not b]
    return (changed[0], changed[0]) if len(changed) == 1 else None


class Session:
    def __init__(self, deck: Optional[Deck] = None, path: Optional[str] = None,
                 paper: Optional[Color] = None, ink: Optional[Color] = None):
        """`paper`: the slide of a new deck (black if not given); `ink`: the
        drawing color to start with (the style's own if not given)."""
        self.history = History()
        self.stepped_slide: Optional[int] = None   # the slide that the last undo or redo affected
        self.clipboard: Tuple[Obj, ...] = ()
        self.tool = "select"
        self.tip = 0                         # pencil tip size, an index into tools/base.py's TIP_SIZES
        self.pixel_shape = "marquee"         # how Select pixels chooses: marquee, lasso, brush, contiguous,
                                             # anywhere
        self.brush_tip = 0                   # Select pixels' Brush tip size, the same way: its own, not the pencil's
        self.crosshairs = False              # lines across the screen through the pointer (View > Crosshairs)
        self.unused_colors: List[tuple] = []     # colors chosen, not yet used (red, green, blue), last first
        if deck is None:
            self.start_new(paper, ink)
        else:
            self.load(deck, path, ink)

    def start_new(self, paper: Optional[Color] = None, ink: Optional[Color] = None) -> None:
        """An untitled deck with one empty slide of `paper` (black if not
        given). The deck is untouched: `touched` is the caller's to set."""
        self.load(new_deck(paper), None, ink)

    def start_next_style(self, ink: Optional[Color] = None) -> None:
        """The next object has the default style, with `ink` (the style's
        own if not given) as the drawing color."""
        self.style = Style() if ink is None else Style(ink=ink)   # its ink and fill are the drawing colors (`bg_ink`)
        self.font = "calculator"             # what a new text is typed in: the interface font
        self.sx = self.sy = 1
        self.smooth = False                  # and Soft or Hard (doc/objects/text.py)
        self.line_gap = 0                    # and the space between its lines, in slide pixels
        self._noted: Optional[tuple] = None  # the next object's style before the change under way (`note_next_style`)

    def next_style(self) -> tuple:
        """Everything that the next object takes: the style, and a text
        object's font, scale, Soft or Hard and line spacing."""
        return (self.style, self.font, self.sx, self.sy, self.smooth, self.line_gap)

    def set_next_style(self, values: tuple) -> None:
        self.style, self.font, self.sx, self.sy, self.smooth, self.line_gap = values

    def note_next_style(self) -> None:
        """Styling a selected object is about to change the next object's
        style too. The step that keeps the change to the deck then holds
        both styles, so undo and redo restore the next object's style with
        the deck."""
        if self._noted is None:
            self._noted = self.next_style()

    def load(self, deck: Deck, path: Optional[str], ink: Optional[Color] = None) -> None:
        """Open `deck`. Nothing of the style used in the deck before carries
        over (`start_next_style`)."""
        self.start_next_style(ink)
        deck = within_reach(deck)            # nothing is further off its slide than can be reached
        deck = tidied_deck(deck)             # click numbers 1, 2, 3 on each slide (doc/starts.py)
        self.deck = deck
        self.preview: Optional[Deck] = None
        self._working: Optional[_Working] = None
        self._base = self._pending = None    # (deck, working object, result), worked out once
        self.path = path
        self.saved = deck                    # the deck as last saved or opened
        self.unused_colors = []
        self.slide_no = 0
        self._left: Optional[Tuple[int, frozenset]] = None   # the selection left on another slide (`go`)
        self.selection = frozenset()
        self.pixels = None                   # what Select pixels has selected (`select_pixels`)
        self._nudge: Optional[_Nudge] = None  # the run of nudges the next arrow press may join
        self.touched = path is not None
        self.history.clear()

    # -- the selection -------------------------------------------------------------
    @property
    def selection(self) -> frozenset:
        """The ids of the selected objects, on the current slide."""
        return self._selection

    @selection.setter
    def selection(self, ids: frozenset) -> None:
        self._selection = ids
        if ids:
            self._left = None                # a new selection replaces the one left on another slide

    # -- the three decks ----------------------------------------------------------
    @property
    def base(self) -> Deck:
        """The deck as it is edited: what every change is built on."""
        w = self._working
        if w is None:
            return self.deck
        c = self._base
        if c is None or c[0] is not self.deck or c[1] is not w.obj:
            slide = self.deck.slides[w.slide_no]
            slide = slide.replace_obj(w.obj) if slide.find(w.id) is not None else slide.add(w.obj)
            c = self._base = (self.deck, w.obj, self.deck.with_slide(w.slide_no, slide))
        return c[2]

    @property
    def current(self) -> Slide:
        """The current slide of `base`."""
        return self.base.slides[self.slide_no]

    @property
    def view(self) -> Deck:
        """The deck as it looks right now, including a gesture in progress."""
        return self.preview if self.preview is not None else self.base

    @property
    def slide(self) -> Slide:
        return self.view.slides[self.slide_no]

    @property
    def modified(self) -> bool:
        """Does the deck, with what is being edited in place as it would be
        kept, differ from the deck last saved?"""
        w = self._working
        if w is None or not w.changed:
            return self.deck != self.saved
        c = self._pending
        if c is None or c[0] is not self.deck or c[1] is not w.obj:
            c = self._pending = (self.deck, w.obj, self._as_kept(self.base))
        return c[2] != self.saved

    @property
    def have_deck(self) -> bool:
        """False only for the untouched untitled deck of a first launch."""
        return self.touched or self.modified

    @property
    def filename(self) -> str:
        if self.path:
            return posixpath.basename(self.path.replace("\\", "/"))
        return "untitled.pdeck"

    def selected(self) -> List[Obj]:
        s = self.slide
        return [o for o in s.objects if o.id in self.selection and not s.is_hidden(o)]

    def selected_one(self, prop: Optional[str] = None) -> Optional[Obj]:
        """The object selected, if it is the only one (and has `prop`)."""
        objs = self.selected()
        return objs[0] if len(objs) == 1 and (prop is None or prop in objs[0].props()) else None

    def new_id(self) -> int:
        """An id no object has yet."""
        return self.base.next_id()

    # -- editing one object in place ------------------------------------------------
    def begin_working(self, obj: Obj, to_working: Callable[[Obj], Obj] = _as_it_is,
                      to_kept: Callable[[Obj, Obj], Optional[Obj]] = _kept_as_it_is) -> None:
        """Edit `obj` in place: an object of the current slide, or a new one
        that is not in the deck yet.

        `to_working(kept)` gives the object as it is shown while edited.
        `to_kept(working, origin)` gives it back as it is kept, `origin` being
        the kept object the working one was made from; None keeps nothing (a
        text with nothing typed)."""
        if self._working is not None:
            self.end_working()
        self.preview = None
        kept = self.deck.slides[self.slide_no].find(obj.id)
        self._working = _Working(obj, self.slide_no, kept, to_working, to_kept)

    @property
    def working(self) -> Optional[Obj]:
        """The object being edited in place, as it is shown; None if none is."""
        return self._working.obj if self._working is not None else None

    def set_working(self, obj: Obj) -> None:
        """Change the working object. Shown at once; not an undo step."""
        self._working.obj = obj

    def rework(self) -> None:
        """Show the working object afresh from the object as kept, after
        what `to_working` shows has changed (another frame of a GIF). What
        was changed in it is kept first."""
        w = self._working
        if w is None:
            return
        self.checkpoint()
        if w.kept is not None:
            w.take(w.kept)

    def checkpoint(self, selection: Optional[Iterable[int]] = None) -> bool:
        """Keep the working object as it is now, as one undo step. False if
        that changes nothing."""
        return self.commit(self.base, selection)

    def end_working(self) -> bool:
        """Keep the working object (see `checkpoint`) and stop editing in place."""
        if self._working is None:
            return False
        changed = self.checkpoint()
        self._working = None
        return changed

    def drop_working(self) -> None:
        """Stop editing in place without keeping the working object, after
        the editing raised an exception (`Editor.drop_editing`)."""
        self._working = None

    def kept_slide(self) -> Slide:
        """The current slide as it looks right now, with the object being
        edited in place as it is kept (a GIF playing, a bitmap stretched and
        rotated again): as presenting would show it."""
        return self._as_kept(self.view).slides[self.slide_no]

    def _as_kept(self, deck: Deck) -> Deck:
        """`deck`, which holds the working object as shown, as it is kept."""
        w = self._working
        if w is None or w.slide_no >= len(deck.slides):
            return deck
        slide = deck.slides[w.slide_no]
        obj = slide.find(w.id)
        if obj is None:
            return deck
        same = obj is w.clean or obj == w.clean
        kept = w.kept if same else w.to_kept(obj, w.origin)
        slide = slide.replace_obj(kept) if kept is not None else slide.remove({w.id})
        return deck.with_slide(w.slide_no, slide)

    # -- changing the deck ----------------------------------------------------------
    def commit(self, deck: Deck, selection: Optional[Iterable[int]] = None,
               slide_no: Optional[int] = None, join: bool = False,
               affected: Optional[Tuple[int, int]] = None) -> bool:
        """Make `deck` (built on `base`) the deck, as one undoable step. False
        if nothing changed. With `join` it is part of the step before it
        (`commit_nudge`): undo goes back to where that one started.
        `affected` gives the number of the slide that the step affects,
        before and after the step. By default, a step that changes a single
        slide affects that slide (`changed_slide`). After an undo or a redo,
        `stepped_slide` gives that slide's number."""
        self.preview = None
        noted, self._noted = self._noted, None
        w = self._working
        obj = None
        if w is not None:
            obj = deck.slides[w.slide_no].find(w.id) if w.slide_no < len(deck.slides) else None
            deck = self._as_kept(deck)
        # Each slide's GIFs that start on a click are numbered 1, 2, 3 again,
        # in the same step (doc/starts.py): a deleted GIF's gap closes, and a
        # pasted one goes to the end of the order.
        untidy = deck
        deck = tidied_deck(deck, self.deck)
        if w is not None:
            if obj is None:
                self._working = None         # the change removed it: nothing is edited in place now
            else:
                w.obj = w.clean = obj
                w.kept = deck.slides[w.slide_no].find(w.id)
                if deck is not untidy and w.kept is not untidy.slides[w.slide_no].find(w.id):
                    w.take(w.kept)           # its number changed: the working object shows it too
        deck = deck.with_custom(self.deck)       # the custom colors are not undone
        if deck == self.deck:
            if selection is not None:
                self.selection = frozenset(selection)
            return False
        if not join:
            if affected is None:
                affected = changed_slide(self.deck, deck)
            styles = (noted, self.next_style()) if noted is not None and noted != self.next_style() else None
            self.history.push(self._state()._replace(affected=affected, next_styles=styles))
        if self.unused_colors:
            deck = self._use_colors(deck)
        self.deck = deck
        self.touched = True
        if slide_no is not None:
            self.slide_no = slide_no
        self.slide_no = clamp(self.slide_no, 0, len(deck.slides) - 1)
        if selection is not None:
            self.selection = frozenset(selection)
        self._prune_selection()
        self.history.record_after(self.slide_no, self.selection)
        return True

    # -- the selected pixels -------------------------------------------------------
    def select_pixels(self, pixels, step: bool = True) -> None:
        """`pixels` is what Select pixels has selected from now on (None:
        nothing), as one undo step of its own. With no `step` it is none:
        the change belongs to the step a change to the deck has just made
        (pixels moved, and what is selected with them), or leaves nothing
        to go back to."""
        if pixels == self.pixels:
            return
        if step:
            self.history.push(self._state(pixels_only=True))
        self.pixels = pixels

    def forget_pixels(self) -> None:
        """Select pixels is put away, or works in another picture: nothing
        is selected, and undo and redo go through the changes to the deck
        alone, as they do with every other tool."""
        self.pixels = None
        self.history.forget_pixels()

    def set_custom(self, colors: Iterable) -> None:
        """New custom colors for the color chooser. They are the deck's,
        saved with it, but not an undo step: undo and redo leave them as
        they are."""
        deck = replace(self.deck, custom=tuple(colors))
        if deck != self.deck:
            self.deck = deck
            self.touched = True

    def colors_chosen(self, colors: Iterable) -> None:
        """Colors just chosen in a color chooser (the last one first) join
        the deck's recent colors once they are used: when a change that is
        kept puts them on a slide (`commit`), in the same undo step."""
        for c in reversed(list(colors)):
            if c is not None and (len(c) < 4 or c[3] > 0):
                rgb = tuple(c[:3])
                if rgb in self.unused_colors:
                    self.unused_colors.remove(rgb)
                self.unused_colors.insert(0, rgb)
        del self.unused_colors[PALETTE_ROW:]

    def _use_colors(self, deck: Deck) -> Deck:
        """`deck`, about to be kept, with the chosen colors it puts on a
        slide in front of its recent colors, the one chosen last first."""
        used = colors_put(self.deck, deck, self.unused_colors)
        if not used:
            return deck
        self.unused_colors = [c for c in self.unused_colors if c not in used]
        recent = [c for c in deck.recent if c not in used]
        return replace(deck, recent=tuple((used + recent)[:PALETTE_ROW]))

    def commit_slide(self, slide: Slide, selection=None, join: bool = False) -> bool:
        return self.commit(self.base.with_slide(self.slide_no, slide), selection, join=join)

    def commit_nudge(self, slide: Slide, way: tuple, now: int) -> bool:
        """An arrow key has moved the selection by `way` (dx, dy), giving
        `slide`, at time `now`. A run of such presses is one undo step: this
        one joins the step of the press before it while it moves the same
        selection of the same slide the same way, no more than
        NUDGE_JOIN_MS after it, with nothing else done in between (the deck
        is the very deck that press left, nothing has been undone, and the
        editor has not ended the run: `end_nudge`). A change of direction
        or a longer pause starts a new step. One undo then takes back the
        whole run, and one redo brings it back."""
        last = self._nudge
        join = (last is not None and last.way == way and 0 <= now - last.when <= NUDGE_JOIN_MS
                and last.deck is self.deck and last.selection == self.selection
                and last.slide_no == self.slide_no and not self.history.redo_stack
                and bool(self.history.undo_stack))
        changed = self.commit_slide(slide, join=join)
        if changed:
            self._nudge = _Nudge(way, now, self.deck, self.selection, self.slide_no)
        elif not join:
            self._nudge = None
        return changed

    def nudge_run(self):
        """The run of nudges the next arrow press may join, as a token to
        hand back to `end_nudge` (None: there is none)."""
        return self._nudge

    def end_nudge(self) -> None:
        """Something else has been done (another key, a click, the wheel):
        the next arrow press starts an undo step of its own."""
        self._nudge = None

    def set_preview(self, deck: Optional[Deck]) -> None:
        self.preview = deck

    def preview_slide(self, slide: Slide) -> None:
        self.preview = self.base.with_slide(self.slide_no, slide)

    def finish_preview(self, selection=None) -> bool:
        if self.preview is None:
            return False
        return self.commit(self.preview, selection)

    def cancel_preview(self) -> None:
        self.preview = None

    def _state(self, pixels_only: bool = False) -> Entry:
        """Everything a step can change, as it is now."""
        return Entry(self.deck, self.slide_no, self.selection, self.pixels, pixels_only)

    def undo(self) -> str:
        """Back one step: "deck" if it changed the deck, "pixels" if it
        changed only what Select pixels had selected, "" if there is none.
        A change to the working object that was not kept yet (`checkpoint`)
        is dropped."""
        got = self.history.undo(self._state())
        self.stepped_slide = got.affected[0] if got is not None and got.affected is not None else None
        self._step_next_style(got, 1, 0)
        return self._restore(got)

    def redo(self) -> str:
        got = self.history.redo(self._state())
        self.stepped_slide = got.affected[1] if got is not None and got.affected is not None else None
        self._step_next_style(got, 0, 1)
        return self._restore(got)

    def _step_next_style(self, got: Optional[Entry], here: int, there: int) -> None:
        """Undo or redo of a step that also changed the next object's style
        changes that style back, unless the user has chosen another style
        since."""
        if got is not None and got.next_styles is not None and self.next_style() == got.next_styles[here]:
            self.set_next_style(got.next_styles[there])

    def _restore(self, got: Optional[Entry]) -> str:
        if got is None:
            return ""
        deck, self.slide_no, self.selection, self.pixels = got[:4]
        before = self.deck.recent
        self.deck = deck.with_custom(self.deck)
        # A chosen color that undo takes off the recent colors is chosen and
        # not yet used again: drawn with once more, it joins them once more.
        gone = [c for c in before if c not in self.deck.recent]
        back = [c for c in self.deck.recent if c not in before]
        if gone or back:
            self.unused_colors = (gone + [c for c in self.unused_colors if c not in gone and c not in back])[:PALETTE_ROW]
        self.preview = None
        w = self._working
        if w is not None:
            # The object as it is kept now is shown as edited again; if this
            # step took it away, or made it another kind of object under the
            # same id (a bitmap a photo again, as it was before it was
            # converted), nothing is edited in place any more.
            kept = None
            if w.slide_no == self.slide_no:
                kept = self.deck.slides[w.slide_no].find(w.id)
            if kept is None or type(kept) is not type(w.origin):
                self._working = None
            else:
                w.kept = kept
                w.take(kept)
        self._prune_selection()
        return "pixels" if got.pixels_only else "deck"

    def mark_saved(self, path: str) -> None:
        self.path = path
        self.saved = self.deck
        self.touched = True

    def go(self, n: int) -> None:
        """Make slide n the current slide. The selection is left on the slide
        it was made on, and is selected again on returning to that slide,
        unless something else was selected in the meantime."""
        n = clamp(n, 0, len(self.deck.slides) - 1)
        if n != self.slide_no:
            self.end_working()
            left = (self.slide_no, self.selection) if self.selection else self._left
            self.slide_no = n
            self.selection = frozenset()
            self._left = left
            if left is not None and left[0] == n:
                self.select(left[1])         # back where it was left: selected again
                self._left = None
            self.preview = None

    @property
    def bg_ink(self) -> Color:
        """The background color: what the right button of the Pencil and
        the Floodfill tool draws in, and the next shape's interior. They
        are one value, `style.fill`. It starts fully transparent, which is
        a hollow interior, so the right button erases."""
        return rgba(self.style.fill) if self.style.fill is not None else NO_COLOR

    @bg_ink.setter
    def bg_ink(self, color) -> None:
        color = rgba(color)
        self.style = self.style.with_(fill=None if color[3] == 0 else color)

    def drawing_color(self, button: int) -> Optional[Color]:
        """The color this mouse button draws in: the left the drawing color
        (None: the interface's ink, for a deck with none), the right the
        background color."""
        return self.style.ink if button == LEFT else self.bg_ink

    def set_drawing_color(self, button: int, color: Color) -> None:
        if button == LEFT:
            self.style = self.style.with_(ink=color)
        else:
            self.bg_ink = color

    def select(self, ids: Iterable[int]) -> None:
        self.selection = frozenset(ids)
        self._prune_selection()

    def _prune_selection(self) -> None:
        ids = {o.id for o in self.slide.objects}
        self.selection = frozenset(i for i in self.selection if i in ids)
