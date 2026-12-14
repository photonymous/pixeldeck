"""The hint line, the status readout and the note above it, for the
editor: what they say (`hint`, `text`, `note`), when the readout shows
(`shown`), and which corner each is in (`arrange`, `place`), never over
what is edited, each other or the pointer (placing.py)."""

from __future__ import annotations

from typing import Optional

from ..pixels.surface import H
from ..ui import theme as T
from ..ui.widgets import HELP, corner_note_box, hint_line_box, status_box
from . import help as helpmod
from .actions import ACTIONS
from . import placing
from .outline import outline_of
from .commands import FindCommand
from .gifedit import NOTE_KEYS as GIF_NOTE_KEYS
from .halfview import HALF_HINT

EMPTY_HINT = [("Alt", "menu bar"), ("/", "find command"), HELP]   # on an empty slide
BAR_HINT = [("←→", "menu"), ("↓", "open"), ("Esc", "close")]   # while a tapped Alt keeps the bar visible
MIRROR_HINT = [("M+H", "horizontal"), ("M+V", "vertical"), HELP]  # while M is held, where Mirror works,
MIRROR_CENTER_HINT = [("M+H", "horizontal"), ("M+V", "vertical"), ("M+C", "center"), HELP]  # and a fold was moved
STATUS_FLASH_MS = 1500   # the readout shows this long after the tool, the slide or the zoom changes
SAVED_MS = 1500          # the readout says SAVED this long after a save, unless a key or a click comes first
PENCIL_HINT_MS = 2000    # what the Pencil's right button draws shows this long (Tool.gesture_hints)
NOT_GIVEN = object()


class Readout:
    def __init__(self, ed):
        self.ed = ed
        self.hint_at = "sw"              # the corners the hint line and the readout are in
        self.status_at = "se"            # (placing.py)
        self.status_seen = None          # (tool, slide, slides, zoom) after the last event
        self.status_until = -1           # the readout shows until then (`shown`)
        self.pencil_seen = (False, None)  # (the Pencil is the tool, its background color) after the last event
        self.pencil_hint_until = -1      # the Pencil's right-button hint shows until then
        self.saved_until = -1            # the readout says SAVED until then (`saved`)

    def saved(self) -> None:
        """A save succeeded: the readout says SAVED for a moment."""
        self.saved_until = self.ed.app.now + SAVED_MS
        self.status_until = max(self.status_until, self.saved_until)

    def end_saved(self) -> None:
        """A key or a click ends SAVED, and the readout is hidden again
        unless the event gives the readout something else to say."""
        if self.ed.app.now < self.saved_until:
            self.saved_until = self.status_until = -1

    def hint(self):
        """The hint line, if there is one now: none while the command bar
        is open, which draws its own; the Mirror keys while `M` is
        held, the help pointer's while it is out, a GIF's keys while its
        frames are edited, the tool's while it has several steps to go, or
        the way in on an empty slide; and failing those, a key that changes
        the gesture under way (`gesture_hint`)."""
        stack = self.ed.app.stack
        if stack.find(FindCommand) is not None:
            return None                  # the command bar draws a hint line of its own
        if self.ed.app.bar.visible:
            return BAR_HINT
        if stack.front is self.ed and self.ed.m_held() and self.ed.mirror_target() is not None:
            return MIRROR_CENTER_HINT if ACTIONS["mirror.center"].applies(self.ed) else MIRROR_HINT
        if stack.find(helpmod.HelpPointer) is not None and stack.find(helpmod.HelpBox) is None:
            return None if stack.find(helpmod.HelpSearch) is not None else helpmod.POINTER_HINT
        if self.ed.halfview.wheel_hint() is not None:
            return self.ed.halfview.wheel_hint()
        if self.ed.view.half:
            return HALF_HINT if stack.front is self.ed and not self.ed.tool.busy else None
        if self.ed.editing is not None and not self.ed.tool.busy:
            hint = self.ed.editing.hint(self.ed.app.editor_pointer())
            if hint is not None:
                return hint
        return self.ed.tool.hint(self.ed) or (EMPTY_HINT if self.ed.slide_is_bare() else None) or self.gesture_hint()

    def gesture_hint(self):
        """The tool's gesture hint (Tool.gesture_hints): the longest of its
        lines that a corner can hold safely, clear of what is being edited;
        failing that, the longest that a corner can hold over it, since
        what is on the slide never hides a hint (`arrange` then puts it
        where it covers least). None while a menu or a box is open over the
        editor, or while the pointer or a measuring tag leaves it no corner.
        The whole gesture is always in the tool's help."""
        if self.ed.app.stack.front is not self.ed:
            return None
        hints = self.ed.tool.gesture_hints(self.ed)
        for edited in (True, False):
            for hint in hints:
                if self.hint_fits(hint, edited):
                    return hint
        return None

    def hint_fits(self, hint, edited: bool = True) -> bool:
        """Can a corner hold this hint line, clear (with `edited`) of what
        is being edited, of the tag that measures a drag and of the
        pointer, leaving the readout a place of its own (whether it shows
        now or not)?"""
        clear = (self.ed.editing_boxes() if edited else []) + self.ed.measure_boxes() + self.ed.beside_boxes()
        readout = list(self.places().values())
        for boxes in self.hint_places(hint).values():
            if placing.cost(boxes, (), clear, self.ed.app.pointer_pos, placing.FLEES):
                continue
            if any(placing.cost(r, boxes, (), None, 0) < placing.TAKEN for r in readout):
                return True
        return False

    def note(self) -> Optional[str]:
        """What the box by the status readout says, when the editor is in a
        mode of its own."""
        if self.ed.view.half:
            return None                            # what is edited in place is laid aside here
        return self.ed.editing.note() if self.ed.editing is not None else None

    def note_keys(self):
        return GIF_NOTE_KEYS                  # Esc:done, for a GIF's frames and EDITING 1:1 alike

    def shown(self) -> bool:
        """The readout shows only while it says something (`says_something`),
        and only with the editor in front: nothing is open over it but help,
        or a menu from the bar is down. It is hidden under right-click menus,
        pickers, dialogs and the title menu."""
        app = self.ed.app
        if app.mode != "editor" or not self.says_something():
            return False
        return app.overlay or all(layer is self.ed or layer.is_help or not layer.in_front for layer in app.stack)

    def says_something(self) -> bool:
        """While something is dragged, resized, rotated or drawn (it gives the
        size as it changes); for a moment after the tool, the slide or the
        zoom changes; with the menu bar (Alt); for as long as the editor
        is in a mode of its own, which the note above it names; and for as
        long as a zoomed view shows none of the selection's outline
        (`outline_out_of_view`)."""
        return (self.ed.tool.busy or self.ed.app.overlay or self.note() is not None or self.ed.view.half
                or self.ed.app.now < self.status_until or self.outline_out_of_view())

    def outline_out_of_view(self) -> bool:
        """Is the view zoomed in, with something selected and no part of
        its outline on the screen? The view can be away from the selection,
        or it can lie entirely inside the selection. The readout then names
        the selection until part of its outline comes into view or the view
        returns to 1x. While Select pixels has pixels selected, the readout
        names those pixels, so their marching outline counts. Otherwise the
        outline of each selected object counts."""
        v = self.ed.view
        if not v.zoomed or v.half:
            return False
        region = self.ed.pixels.region
        if self.ed.session.tool == "marquee" and region is not None:
            return not self.ed.pixels.outline_shows(region)
        objs = self.ed.session.selected()
        return bool(objs) and not any(outline_of(obj, v).shows() for obj in objs)

    def watch(self) -> None:
        """After every event: a change of the tool, the slide or the zoom
        shows the readout for a moment; choosing the Pencil, or changing its
        background color, shows what its right button draws for a moment."""
        s = self.ed.session
        seen = (s.tool, s.slide_no, len(s.deck.slides), self.ed.view.k, self.ed.view.half)
        if self.status_seen is not None and seen != self.status_seen:
            self.status_until = self.ed.app.now + STATUS_FLASH_MS
            self.saved_until = -1            # the readout says what changed instead
        self.status_seen = seen
        pencil = (s.tool == "pencil", tuple(s.bg_ink))
        if pencil[0] and pencil != self.pencil_seen:
            self.pencil_hint_until = self.ed.app.now + PENCIL_HINT_MS
        self.pencil_seen = pencil

    def hint_places(self, hint) -> dict:
        """The hint line's boxes: at home in the bottom-left corner, or in
        the top-left (below the menu bar when it shows)."""
        top = T.UNDER_BAR if self.ed.app.overlay else 0
        return {"sw": [hint_line_box(hint)], "nw": [hint_line_box(hint, corner="nw", top=top)]}

    def places(self, taken=()) -> dict:
        """The boxes of the readout and its note: at home in the
        bottom-right corner, or the bottom-left, or the top-right, or the
        top-right one row down (under a hint line that has the top).
        Last come the places that push it apart from the parts of the
        interface in `taken`: against the right edge, just below or just
        above one of them ("ne@" and how far down). They are for when
        every corner is taken, so that the parts never overlap."""
        text, note = self.parts(), self.note()
        names = ["se", "sw", "ne", "ne2"]
        if taken:
            first = self.top("ne")
            _x, y0, _w, _h = self.boxes("ne", first, text, note)[-1]
            tall = y0 + _h - first                   # the readout and its note, top to bottom
            for _tx, ty, _tw, th in taken:
                for top in (ty + th + 1, ty - tall - 1):
                    if first <= top <= H - tall and f"ne@{top}" not in names:
                        names.append(f"ne@{top}")
        return {place: self.boxes(place[:2], self.top(place), text, note) for place in names}

    def top(self, place: str) -> int:
        """How far down the readout is in a top corner: below the menu bar
        when it shows, and for "ne2" below a hint line's row too. A place
        that pushes it apart ("ne@") says how far down it is."""
        if place.startswith("ne@"):
            return int(place[3:])
        if not place.startswith("ne"):
            return 0
        return (T.BAR_H + 2 if self.ed.app.overlay else 0) + (T.UNDER_BAR if place == "ne2" else 0)

    def arrange(self, settle: bool):
        """(the hint line's corner, the readout's corner). With `settle`
        (after an event) each keeps clear of the pointer and of what is
        being edited, and goes home when it can; without (when drawing), it
        only leaves a place another part has taken."""
        pointer = self.ed.app.pointer_pos if settle else None
        clear = self.ed.editing_boxes() + self.ed.beside_boxes() if settle else ()
        hint = self.hint()
        parts = self.ed.part_boxes()               # a GIF's frame bar: placed first, never overlapped
        hint_at, taken = "sw", list(parts)
        if hint:
            places = self.hint_places(hint)
            hint_clear = list(clear) + (self.ed.measure_boxes() if settle else [])
            hint_at = placing.choose(self.hint_at, places, parts, hint_clear, pointer, settle)
            taken += places[hint_at]
        elif not settle and self.status_at == "se" and not parts:
            return hint_at, "se"                   # at home, and nothing to take its place from it
        return hint_at, placing.choose(self.status_at, self.places(taken), taken, clear, pointer, settle)

    def hint_corner(self):
        """(corner, top) of the hint line now."""
        corner = self.arrange(settle=False)[0]
        return corner, (T.UNDER_BAR if corner == "nw" and self.ed.app.overlay else 0)

    def corner(self):
        """(corner, top) of the readout now: at home in the bottom-right, or
        out of the way in the bottom-left or the top-right (below the menu
        bar when it shows)."""
        place = self.arrange(settle=False)[1]
        return place[:2], self.top(place)

    def boxes(self, corner: str = "se", top: int = 0, text=None, note=NOT_GIVEN) -> list:
        """The boxes of the readout and its note, were they in this corner."""
        note = self.note() if note is NOT_GIVEN else note
        out = [status_box(self.parts() if text is None else text, corner, top)]
        if note is not None:
            out.append(corner_note_box(note, self.note_keys(), corner, top, lift=T.UNDER_BAR))
        return out

    def place(self) -> None:
        """After every event, the hint line and the readout are put where
        they are in nobody's way (`arrange`): the hint line also while the
        readout is hidden. They stay where they are while the help pointer
        is out, so that they can be clicked. While a menu or box is open over
        the editor, the readout goes home if the hint line and what is being
        edited leave it free: the tool's gesture hint that may have moved it
        is not shown then."""
        self.watch()
        pointer_out = self.ed.app.stack.find(helpmod.HelpPointer) is not None
        if self.ed.app.stack.front is not self.ed or pointer_out:
            if not pointer_out and self.shown():
                hint = self.hint()
                taken = self.ed.part_boxes() + (self.hint_places(hint)[self.hint_at] if hint else [])
                clear = self.ed.editing_boxes() + self.ed.beside_boxes()
                self.status_at = placing.choose(self.status_at, self.places(taken), taken, clear, None)
            return
        hint_at, status_at = self.arrange(settle=True)
        if self.hint() is not None:
            self.hint_at = hint_at
        if self.shown():
            self.status_at = status_at

    def parts(self) -> tuple:
        """What the readout says, part by part: the tool, or the selected
        object or the object edited in place, the zoom when it is not 1x,
        and the slide number and count (`SELECT | 5/8`,
        `CIRCLE 48x48 SELECTED | 4x | 5/8`, `EDITING BITMAP 8x8 | 1/1`)."""
        s = self.ed.session
        zoom = ("50%",) if self.ed.view.half else (f"{self.ed.view.k}x",) if self.ed.view.zoomed else ()
        return (self.text(), *zoom, f"{s.slide_no + 1}/{len(s.deck.slides)}")

    def text(self) -> str:
        s = self.ed.session
        if self.ed.view.half:
            return self.around()
        now = self.ed.tool.readout_now(self.ed)
        if now is not None:
            return now
        if self.ed.app.now < self.saved_until:
            return "SAVED"
        said = self.ed.editing.readout() if self.ed.editing is not None else None
        objs = s.selected()
        if said is None and objs:
            said = self.named(objs)
        if said is None:
            return self.ed.tool.status(self.ed)
        return f"EDITING {said}" if self.edits_in_place() else f"{said} SELECTED"

    def named(self, objs) -> str:
        """The selected objects in the readout's words: one names itself
        (`named`: a text object is just TEXT), several are counted."""
        if len(objs) == 1:
            return objs[0].named(objs[0].frame_at(self.ed.elapsed()))
        return self.ed.described(objs)

    def edits_in_place(self) -> bool:
        """Is an object edited in place: a text object being typed, a
        bitmap being drawn in, a GIF's frames being edited, or a polygon in
        point editing? The readout then starts with EDITING. Else, with
        objects selected, it ends with SELECTED."""
        return self.ed.editing is not None or self.ed.tool.editing_points(self.ed) is not None

    def around(self) -> str:
        """The readout in the 50% view: the object the pointer rests on, or
        else the one selected, with where it is (`POLYGON 49x46 AT 355,15`:
        off the slide, its place is what matters); several selected; or
        the Select tool."""
        s = self.ed.session
        objs = s.selected()
        obj = self.ed.hovered() or (objs[0] if len(objs) == 1 else None)
        if obj is not None:
            x, y = obj.box()[:2]
            return f"{self.ed.described([obj])} AT {x},{y}"
        return self.ed.described(objs) if objs else self.ed.tools["select"].readout
