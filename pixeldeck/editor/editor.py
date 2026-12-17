"""The editor: the bottom layer of the stack, where the slide is edited.

It routes events, holds what is edited in place (a text being typed, a
bitmap drawn in, a GIF whose frames are edited: one slot, `editing`,
editor/editing.py) and what Select pixels has chosen (`pixels`,
editor/pixelsel.py), opens the menus, and draws the slide with its marks.
What the commands do is elsewhere: `files` (FileOps), `slides` (SlideOps)
and `objects` (ObjectOps), over the plain functions of edit/.

A key is offered to each of these in turn (`key`): the keys that move the
pointer and press its buttons; Esc while the mouse is busy; the rule for a
key pressed during a drag, which runs no command (`drag_key`); Select
pixels' own keys; what is edited in place, which may take the key or end
for it; the tool's own keys, and a tool at work (a polygon); Esc; the menu
bar (Alt), `?`, Enter on a bitmap and the action table; and last the arrow
keys, which pan a zoomed view with Shift and nudge the selection without
Shift.
"""

from __future__ import annotations

from typing import Optional, Tuple

from ..doc.background import ColorBg
from ..doc.objects import Text, raster_of
from ..doc.objects.base import DISTORT, FRAMES, GIF, PHOTO, PIXELS, QR, TEXT
from ..doc.objects.gif import LOOK_MS
from ..doc.render import render_around, render_slide
from ..pixels.events import HELD_M, LEFT, RIGHT, Key, MouseDown, MouseMove, MouseUp, Wheel
from ..pixels.geom import inside
from ..pixels.rotate import rotate_point
from ..pixels.surface import H, W, Raster, Surface
from ..ui import theme as T
from ..ui.layers import Layer, next_blink
from ..ui.widgets import corner_note, corner_note_box, hint_line, menu_bar, status, status_box
from . import help as helpmod
from ..edit import folds
from . import marks, menus
from .aim import Aim
from .actions import ACTIONS, actions_for
from .barkeys import BarKeys
from .commands import FindCommand
from .dropper import DropperSwitch
from .editing import Editing, PictureEditing
from .files import FileOps
from .gifedit import NOTE_KEYS as GIF_NOTE_KEYS
from .gifedit import FrameOps, GifEditing
from .halfview import HalfView
from .keypointer import NUDGE_KEYS, KeyPointer
from .objects import ObjectOps
from .outline import outline_of
from .pixelsel import PixelSelection
from .qrbox import open_box
from .readout import Readout
from .pickers.charmap import CharMap
from .slides import SlideOps
from .tools import TOOLS
from .tools.pencil import Sketching
from .tools.pixshapes import SHAPE
from .tools.text import Typing
from .view import View

# A slide is bare on a plain background that is the paper of a new deck in some mode.
BARE = tuple(ColorBg(p["PAPER"]) for p in T.PALETTES.values())


class Editor(Layer):
    modal = True

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.pixels = PixelSelection(self)  # what Select pixels has chosen and lifted (editor/pixelsel.py)
        self.tools = {cls.name: cls() for cls in TOOLS}
        self.editing: Optional[Editing] = None   # what is edited in place, if anything (editor/editing.py)
        self.under = None                # the screen before the marks were drawn on it (`draw_slide`)
        self.before_outlines = None      # the screen before the outlines were drawn on it (`draw_slide`)
        self.asking_to_convert = False   # a photo is to be drawn in: asked whether to make it a bitmap
        self.converted = None            # the id of the photo last made a bitmap that way
        self.tiled_id = None             # the picture drawn in as a tile (Tools > Tiled), until the drawing ends
        self.barkeys = BarKeys(self)     # the menu bar's keys and clicks (editor/barkeys.py)
        self.files = FileOps(self)
        self.slides = SlideOps(self)
        self.objects = ObjectOps(self)
        self.frames = FrameOps(self)
        self.help = helpmod.Help(self)
        self.view = View()
        self.canvas_at = (0, 0)          # the pointer, in canvas pixels
        self.status = Readout(self)      # the hint line, the status readout and its note (editor/readout.py)
        self.onion = False               # the onion skin while a GIF's frames are edited (gifedit.py)
        self.halfview = HalfView(self)   # the wheel, the zoom keys and the 50% view (editor/halfview.py)
        self._faint = (None, [])         # (slide, the ids of its objects marked in the 50% view)
        self._off = (None, None, {})     # (slide, its visit, {id: box} of its objects wholly off it: `off_slide`)
        self._shadows_from = 0           # when the edge shadows started their blinks (`watch_off_slide`)
        self.keypointer = KeyPointer(self)   # the arrow keys and `;` `'` as the mouse (editor/keypointer.py)
        self.context_at = (0, 0)         # where the last right-click menu was opened, in slide pixels
        self.move_mods = frozenset()     # modifiers held at the last mouse press or move
        self.mouse_aimed = True          # the mouse moved the pointer last, not an arrow key
        self.dropper = DropperSwitch(self)   # when holding Ctrl switches the pointer (editor/dropper.py)

    # -- shorthands ---------------------------------------------------------------------
    @property
    def needs_pointer(self) -> bool:
        """While Shift is held for a Pencil line, the pointer and the line
        stay shown, however long the mouse is still (`App.pointer_may_hide`)."""
        return self.tool.line_start(self) is not None

    @property
    def session(self):
        return self.app.session

    @property
    def tool(self):
        return self.tools[self.session.tool]

    def next_wake(self, now: int) -> Optional[int]:
        """When the editor next looks different by itself: the text cursor
        blinks, the ants march, the hover strobe moves to its next step, the shadows of what is off
        the slide blink or disappear, a hint or the readout goes, a GIF plays."""
        waits = []
        if self.typing is not None:
            waits.append(next_blink(self.typing.blink_from, now))
        if self.session.selected():
            waits.append(marks.ANTS_STEP_MS - now % marks.ANTS_STEP_MS)
        elif self.hovered() is not None:          # the hover strobe on the object a click would select
            waits.append(marks.STROBE_STEP_MS - now % marks.STROBE_STEP_MS)
        if self.shadows():
            waits.append(marks.SHADOW_MS - self.shadow_age() % marks.SHADOW_MS)
        for until in (self.halfview.wheel_until(), self.status.status_until, self.status.pencil_hint_until):
            if until > now:                       # the wheel's hint, the readout, the Pencil's hint go
                waits.append(until - now)
        if self.session.slide.animates():
            waits.append(LOOK_MS)
        switch = self.dropper.wait(now)           # held Ctrl switches the pointer to the eyedropper
        if switch is not None:
            waits.append(switch)
        return min(waits) if waits else None

    def elapsed(self) -> int:
        """How long the current slide has been showing: each GIF's clock."""
        return max(0, self.app.now - self.app.slide_shown_at)

    def engage(self) -> None:
        self.halfview.engage()

    @property
    def typing(self) -> Optional[Typing]:
        """The text being typed, if one is."""
        e = self.editing
        return e if isinstance(e, Typing) else None

    @typing.setter
    def typing(self, t: Optional[Typing]) -> None:
        if t is not None or self.typing is not None:
            self.editing = t

    @property
    def sketching(self) -> Optional[PictureEditing]:
        """The picture being drawn in, if one is: a bitmap, or a GIF's frame
        (the Pencil, Floodfill and Select pixels work in either)."""
        e = self.editing
        return e if isinstance(e, PictureEditing) else None

    @sketching.setter
    def sketching(self, sk: Optional[PictureEditing]) -> None:
        if sk is not None or self.sketching is not None:
            self.editing = sk

    @property
    def gif_editing(self) -> Optional[GifEditing]:
        """The GIF whose frames are being edited, if one is."""
        e = self.editing
        return e if isinstance(e, GifEditing) else None

    def keeps_drawing(self, name: str) -> bool:
        """Does this action leave the drawing in a picture (or a GIF's
        editing) as it is? As the action says (`Action.while_sketching`,
        `keeps`, `on_pixels`, `takes_turns`)."""
        a = ACTIONS[name]
        if a.while_sketching or (a.keeps is not None and a.keeps(self)):
            return True
        if self.session.tool == "marquee" and a.on_pixels:
            return True
        if not a.takes_turns:
            return False
        if self.gif_editing is not None:
            return True
        # In a bitmap: what is chosen stays, for the Pencil and Floodfill.
        return self.tool.draws_in_bitmaps and self.sketching is not None and self.pixels.region is not None

    def run(self, name: str) -> None:
        a = ACTIONS[name]
        if a.views:                                # the zoom: nothing else changes for it
            a.run(self)
            return
        self.engage()                              # in the 50% view, a command is something done there
        if not a.on_pixels:
            self.put_down_lifted()
        if not a.while_typing:
            self.finish_typing()
        if not self.keeps_drawing(name):
            self.finish_sketching()
        a.run(self)

    def targets(self) -> list:
        """What an action would act on: the text being typed, else the selection."""
        if self.typing is not None and self.typing.obj is not None:
            return [self.typing.obj]
        return self.session.selected()

    def next_props(self) -> frozenset:
        """What can be styled beforehand: the style properties of the kind
        of object the current tool makes, while nothing is selected or being
        typed. The Object menu's entries for them are then live and set the
        style of the next object."""
        makes = self.tool.makes
        if makes is None or self.typing is not None or self.session.selected():
            return frozenset()
        return makes.PROPS

    def key_action(self, ev: Key, while_typing: bool = False) -> Optional[str]:
        """The action this key runs right now, if any: bound to it, and fitting
        what is selected."""
        for name in actions_for(ev):
            if (not while_typing or ACTIONS[name].while_typing) and menus.fits(self, name) \
                    and ACTIONS[name].key_fits(self.targets()):
                return name
        return None

    def keeps_sketching(self, ev: Key) -> bool:
        """Does this key leave the pencil's drawing as it is? The keys of the
        actions that do (the drawing colors)."""
        name = self.key_action(ev)
        if name is None:
            # The menu bar leaves it so: the command chosen there decides
            # (`run`), so Select pixels keeps what is chosen for Invert
            # selection and Fill with color. `?` and `/` do too: asking changes nothing.
            return ev.alt or ev.key in ("Alt", "?", "/")
        return self.keeps_drawing(name)

    def idle_key(self, ev: Key) -> bool:
        """Does this key do nothing while a picture is drawn in? It is no
        command's (as things are selected), does not open the menu bar,
        help or the command bar, and moves neither the view nor the picture. Such a key is
        left to do nothing: ending the drawing, as a key of something else
        does, would lose what Select pixels has selected to a slip of the
        finger."""
        if self.key_action(ev) is not None or ev.alt or ev.key in ("Alt", "?", "/", "Esc"):
            return False
        if self.shift_arrow(ev):
            return False
        return not self.moves_objects(ev)

    def sync_sketching(self) -> None:
        """After every event: what is drawn in follows the tool and the
        selection (`follow_selection`), and Tiled ends with the drawing in
        its picture. While the 50% view is to come back to a drawing
        (`HalfView.resume`), Tiled waits for it."""
        self.follow_selection()
        if not self.tiled and not self.tool.busy and self.app.mode == "editor" and self.halfview.resume is None:
            self.tiled_id = None

    def follow_selection(self) -> None:
        """With a tool that draws in bitmaps (the pencil,
        the fill) and one bitmap selected, that bitmap is shown pixel for
        pixel and upright for drawing in; otherwise it is shown as it is kept.
        The Marquee works in a GIF's frame without ending its editing."""
        s = self.session
        if self.view.half and self.halfview.resume is not None and (
                s.tool != "select" or self.typing is not None or self.sketching is not None):
            self.halfview.leave(resume=False)          # another tool, or something edited in place: that is done at 1x
        if self.tool.draws_in_bitmaps and not self.tools["marquee"].busy:
            self.pixels.settle()                   # a finished gesture of Select pixels is one undo step
        if self.tool.busy or self.app.mode != "editor":
            return
        ge = self.gif_editing
        if ge is not None and s.tool == "marquee" and s.selection == {ge.id} and ge.slide == s.slide_no:
            return
        photo = s.selected_one(PHOTO) if self.tool.draws_in_bitmaps and self.typing is None else None
        if photo is not None and photo.id == self.converted:
            self.converted = None                  # Ctrl+Z made it a photo again: nothing to draw in
            self.set_tool("select")
        elif photo is not None:
            self.ask_to_draw_in_photo(photo.id)
            return
        if self.tool.needs_bitmap and not self.bitmap_at_hand():
            self.set_tool("select")                # nothing left for it to work in
        want = s.selected_one(PIXELS) if self.tool.draws_in_bitmaps and self.typing is None else None
        sk = self.sketching
        if sk is not None and (want is None or want.id != sk.id or sk.slide != s.slide_no):
            self.finish_sketching()
            sk = None
            if not self.tool.draws_in_bitmaps:   # a GIF's editing gave the tool back
                return
            want = s.selected()[0] if want is not None else None   # as kept again
        if sk is None and want is not None:
            self.sketching = Sketching(self, want)

    def ask_to_draw_in_photo(self, photo_id: int) -> None:
        """The Pencil or the Floodfill tool with a photo selected: it can be drawn
        in only as a bitmap, so the author is asked first (once). Keeping
        it a photo goes back to the Select tool, nothing changed; so does
        Ctrl+Z after converting it."""
        if self.asking_to_convert:
            return
        self.asking_to_convert = True

        def then(converted: bool) -> None:
            self.asking_to_convert = False
            if converted:
                self.converted = photo_id
            else:
                self.set_tool("select")
        self.objects.ask_to_convert(then)

    # -- the levels of a picture: the object, drawing in it, pixels chosen in it --------------------
    # A bitmap or a GIF is worked on at three levels, as a text is selected
    # or typed in. Selected with the Select tool, it is moved, stretched and
    # rotated; drawn in (the Pencil, Floodfill or Select pixels: a GIF's
    # frame, the same way), its pixels change; with pixels chosen, they
    # alone. Enter (or a double-click, or the Enter mark) goes one level
    # in; Esc one level out: what is chosen goes, then the drawing ends and
    # the picture is left selected with the Select tool, then it is
    # deselected. Going in again draws with the Pencil.
    def step_in(self, obj=None, at=None, ev=None, double: bool = False) -> bool:
        """One level into `obj` (by default the one selected, if it can be:
        `enter_target`), by Enter, the Enter mark, a double-click or the
        Text tool. A text is typed in, the cursor at the end, or with `at`
        where it was clicked (`Typing.clicked_in`: `ev` the press, `double`
        a double-click), unless it is rotated (it is shown upright while
        typed in); a GIF's frames are edited; a photo's colors are asked
        for; a bitmap is drawn in with the Pencil; a polygon's points and
        sides are grabbed, with the Polygon tool (tools/polygon.py). False
        if it is none of these."""
        obj = obj if obj is not None else self.enter_target()
        props = obj.props() if obj is not None else frozenset()
        if obj is not None and obj.EDITS_POINTS:     # a polygon: its points and sides, with the Polygon tool
            self.session.select({obj.id})
            self.set_tool("polygon")
            self.tools["polygon"].edit(self, obj)
            return True
        if TEXT in props:
            self.start_typing(obj, len(obj.text))
            if at is not None and not obj.is_rotated:
                self.typing.clicked_in(*at, ev, double)
            return True
        if QR in props:
            self.session.select({obj.id})
            open_box(self, obj)
            return True
        if not ({GIF, PHOTO, PIXELS} & props):
            return False
        self.session.select({obj.id})
        if GIF in props:
            self.edit_frames()
        elif PHOTO in props:
            self.files.photo_colors()
        else:
            self.set_tool("pencil")
        return True

    def step_out(self) -> None:
        """Esc while drawing in a bitmap or editing a GIF's frames (with
        nothing chosen in it): the drawing ends, and the picture is left
        selected with the Select tool, to be moved, stretched or rotated.
        Every stroke is already kept, one undo step each."""
        sk = self.sketching
        if sk is None:
            return
        oid, s = sk.id, self.session
        self.finish_sketching()
        self.set_tool("select")
        if s.slide.find(oid) is not None:
            s.select({oid})

    def edit_frames(self) -> None:
        """Edit frames (a bitmap: as a GIF of one frame): the selected GIF stops on the
        frame showing and is edited in place, shown pixel for pixel and
        upright. The Pencil becomes the tool if the current one cannot draw
        in bitmaps, and the tool there was comes back when it ends, but for
        Esc (`step_out`)."""
        s = self.session
        objs = s.selected()
        if self.gif_editing is not None or len(objs) != 1 or FRAMES not in objs[0].props():
            return
        frame = objs[0].frame_at(self.elapsed())
        self.finish_typing()
        self.finish_sketching()
        restore = None
        if not self.tool.draws_in_bitmaps:
            if self.tool.busy or s.tool == "marquee":
                self.tool.cancel(self)
            restore, s.tool = s.tool, "pencil"
        self.sketching = GifEditing(self, s.selected()[0], frame, restore)

    def work_in(self, obj) -> None:
        """The bitmap `obj` (selected) is edited in place from now on, at
        once rather than after this event (`sync_sketching`)."""
        sk = self.sketching
        if sk is not None and sk.id == obj.id:
            return
        self.finish_sketching()
        self.sketching = Sketching(self, obj)

    def distort_selected(self) -> None:
        """Object > Transform > Distort: the four corners of the one selected
        picture can be dragged, with the Select tool (tools/select.py)."""
        obj = self.session.selected_one(DISTORT)
        if obj is None:
            return
        self.set_tool("select")
        self.tools["select"].distort(self, obj)

    def finish_sketching(self) -> None:
        """The pencil is done with a bitmap: it is shown as before
        (stretched, rotated), with the new pixels. What Select pixels had
        chosen in it goes with the editing, for a bitmap and a GIF's frame
        alike: its lifted pixels are put down, and the undo steps that only
        changed what was chosen are forgotten. So pixels are only ever
        chosen in the one picture being drawn in."""
        if self.sketching is not None:
            self.tools["marquee"].let_go(self)
            self.pixels.leave()
            if self.tool.busy and self.tool.draws_in_bitmaps:
                self.tool.cancel(self)
            self.sketching.finish()
            self.sketching = None

    def end_lost_editing(self) -> None:
        """The picture edited in place was removed, or became another kind
        of object, by an undo or a redo. The editing ends, and the active
        tool stays active."""
        sk = self.sketching
        if sk is not None:
            if isinstance(sk, GifEditing):
                sk.restore_tool = None
            self.finish_sketching()

    def drop_editing(self) -> bool:
        """Ends the editing in place after the editing raised an exception
        (`App.drop_failing`). False if nothing is edited in place."""
        if self.editing is None:
            return False
        try:
            self.cancel_gestures()
        finally:
            self.editing = None
            self.session.drop_working()
        return True

    # -- objects under the pointer ----------------------------------------------------------
    def hit(self, x: int, y: int):
        """The topmost object at (x, y). Every kind is hit by its own pixels
        (a bitmap where it is not fully see-through), so nothing swallows
        clicks meant for what shows through it. A selected object is also
        grabbed anywhere in its box, and no further: outside the box a click
        goes to whoever has pixels there, even one pixel away, so that what
        lies beside or under it (a text's drop shadow) can be reached without
        deselecting first."""
        s = self.session
        slide = s.slide
        elapsed = self.elapsed()
        # In the 50% view the pointer is on four slide pixels at once, and
        # (x, y) is the first of them: an object with a pixel in any is hit.
        at = [(x + i, y + j) for j in (0, 1) for i in (0, 1)] if self.view.half else [(x, y)]
        for obj in reversed(slide.objects):
            if slide.is_hidden(obj):
                continue
            raster = raster_of(obj, obj.frame_at(elapsed))
            if any(obj.hit(px, py, raster) for px, py in at):
                return obj
            if obj.id in s.selection and self.in_walls(obj, x, y, raster):
                return obj
        if self.view.half:                         # what has no pixel to click is taken by its mark
            cx, cy = self.view.block(x, y)
            faint = self.faint()
            for obj in reversed(slide.objects):
                if obj.id in faint and inside(marks.faint_box(self.view.box(obj.box())), cx, cy):
                    return obj
        return None

    def in_walls(self, obj, x: int, y: int, raster) -> bool:
        """Is slide pixel (x, y) inside a selected object's walls, rotated
        with it if it is (a line: within its reach)?"""
        t = obj.rotation() if obj.HAS_WALLS else None
        if t is None:
            return obj.near(x, y, raster, 0)
        a, cx, cy = t
        bx, by, bw, bh = obj.straight().box()
        u, v = rotate_point(x + 0.5, y + 0.5, -a, cx, cy)
        return bx <= u < bx + bw and by <= v < by + bh

    def faint(self) -> list:
        """The ids of this slide's objects that would be missed in the 50%
        view and have a mark there (doc/render.py, FAINT_PIXELS)."""
        slide = self.session.slide
        if self._faint[0] is not slide:
            self._faint = (slide, render_around(slide, self.elapsed(), self.app.bars_color())[1])
        return self._faint[1]

    # -- events ---------------------------------------------------------------------------
    def handle(self, ev) -> bool:
        if isinstance(ev, Key):
            self.key(ev)
            return True
        if isinstance(ev, (MouseDown, MouseMove, MouseUp, Wheel)):
            # Tools work in slide pixels; the canvas position is kept for marks.
            self.canvas_at = (ev.x, ev.y)
            sx, sy = self.view.to_slide(ev.x, ev.y)
        if isinstance(ev, MouseDown):
            self.move_mods = ev.mods
            self.mouse_down(ev, sx, sy)
        elif isinstance(ev, MouseMove):
            self.move_mods = ev.mods
            if self.editing is not None and self.editing.dragging:
                self.editing.drag(sx, sy)          # selecting the characters dragged over
            else:
                self.tool.move(self, sx, sy)
        elif isinstance(ev, MouseUp):
            if self.editing is not None and self.editing.dragging:
                self.editing.dragging = False
            elif ev.button == LEFT or self.tool.uses_right_button:
                self.tool.up(self, sx, sy, ev.button)
        elif isinstance(ev, Wheel):
            self.halfview.wheel(ev)
        return True

    def modifier(self, key: str, held: bool) -> None:
        """Shift or Ctrl pressed or released on its own: the pointer shows it
        without waiting for the mouse to move (Select pixels' + and -, and
        Ctrl's eyedropper once it switches: editor/dropper.py)."""
        name = key.lower()
        if name in ("shift", "ctrl"):
            self.move_mods = self.move_mods | {name} if held else self.move_mods - {name}
        if self.tool.line_start(self) is not None:
            self.app.pointer_visible = True      # the line a Shift+click would draw shows with the pointer
        if name == "ctrl" and not held:
            self.dropper.reset()

    # -- the wheel, and the 50% view ----------------------------------------------------------------

    def key(self, ev: Key) -> None:
        """A key goes to each of these in turn, until one takes it
        (PLAN.md 3.9)."""
        ev = self.held_m(ev)
        if self.view.half and not self.dragging() and not self.halfview.key(ev):
            return                                 # during a drag, `drag_key` decides, in every view
        for asked in (self.keypointer.key, self.gesture_key, self.editing_key, self.tool_key, self.esc_key,
                      self.command_key, self.arrow_key):
            if asked(ev):
                return

    def m_held(self) -> bool:
        """Is `M` held down as a modifier for the Mirror keys? Not while a
        text object is typed in, where `M` types."""
        return self.typing is None and bool(self.app.held_keys & HELD_M)

    def held_m(self, ev: Key) -> Key:
        """A key pressed while `M` is held: M+H, M+V or M+C (Tools > Mirror),
        for a key that has a command with `M`. Any other key acts as it does
        without `M`."""
        if ev.key in HELD_M or not self.m_held():
            return ev
        with_m = Key(ev.key, ev.mods | {"m"})
        return with_m if actions_for(with_m) else ev

    def gesture_key(self, ev: Key) -> bool:
        """Handle a key that belongs to a gesture in progress. First, Esc
        while a tool is busy cancels only that gesture, and a second Esc
        goes further. Second, a key pressed during a drag follows the rule
        in `drag_key`. Third, Select pixels takes its own keys (Enter, Esc
        and the arrow keys, for lifted pixels) before the picture that it
        works in takes them."""
        if ev.key == "Esc" and not ev.mods and self.tool.busy:
            self.tool.cancel_gesture(self)
            return True
        if self.drag_key(ev):
            return True
        return self.session.tool == "marquee" and self.typing is None and self.tool.first_key(self, ev)

    def dragging(self) -> bool:
        """Is a tool's drag in progress? A drag lasts from the press of a
        mouse button to the release of that button."""
        return self.tool.drag is not None

    def drag_key(self, ev: Key) -> bool:
        """A key pressed during a drag. A command never runs in the middle
        of a drag: the command would act on a deck that the drag is still
        changing. The key is ignored, and the drag continues until the
        mouse button is released. These keys still work during a drag: Esc
        cancels the drag (`gesture_key`), the zoom keys change the view,
        the tool's own keys change its tip, and the keys that act as the
        mouse move the pointer (`KeyPointer.key`, which receives each key
        before this method). Shift and Ctrl never reach this method
        (`App.dispatch`), so Shift and Ctrl still modify the drag, and Ctrl
        still switches the pointer to the eyedropper. The result is True
        if a drag is in progress."""
        if not self.dragging():
            return False
        name = self.key_action(ev)
        if name is not None and ACTIONS[name].views:
            self.run(name)
        else:
            self.tool.first_key(self, ev)
        return True

    def editing_key(self, ev: Key) -> bool:
        """What is edited in place (editor/editing.py): it may take the key,
        or end for it."""
        return self.editing is not None and self.editing.key(ev)

    def tool_key(self, ev: Key) -> bool:
        """The tool's own keys (the tip's size, a polygon's points)."""
        return self.tool.first_key(self, ev)

    def esc_key(self, ev: Key) -> bool:
        """Esc cancels a tool at work, then clears the selection, then opens
        the title menu."""
        if ev.key != "Esc":
            return False
        s = self.session
        if self.tool.busy:
            self.tool.cancel(self)
        elif s.selection:
            s.select(())
        else:
            self.app.open_title_menu()
        return True

    def command_key(self, ev: Key) -> bool:
        """The menu bar (Alt), help (`?`), the command bar (`/`), Enter on a
        bitmap, the action table. `?` and `/` run no command themselves, so
        nothing ends for them: neither the text being typed, which takes
        them as characters first, nor the drawing in a picture, nor the
        pixels lifted by Select pixels."""
        if ev.alt and not ev.ctrl and self.barkeys.key(ev):
            return True
        if ev.key == "?":
            self.help.key()
            return True
        if ev.key == "/" and not ev.ctrl:
            self.find_command()
            return True
        if self.enter_draws(ev):
            return True
        name = self.key_action(ev)
        if name is not None:
            self.run(name)
            return True
        return False

    def find_command(self) -> None:
        """`/`, or Help > Find command: the command bar (editor/commands.py)."""
        self.app.stack.push(FindCommand(self, self.app.now))

    def arrow_key(self, ev: Key) -> bool:
        """Shift with an arrow key pans a zoomed view; a plain arrow key
        moves the selected objects (`moves_objects`), and nothing else: in
        an editing mode the arrows are the mode's own, and taken before
        this (the cursor, the pointer, the pixels chosen)."""
        if self.shift_arrow(ev):
            if self.view.zoomed:
                self.view.pan(*NUDGE_KEYS[ev.key])
            return True                            # at 1x there is nothing to pan, and nothing moves
        if self.moves_objects(ev):
            self.objects.move_selection(*NUDGE_KEYS[ev.key])
            return True
        return False

    def shift_arrow(self, ev: Key) -> bool:
        """Shift with an arrow key, not while typing (where it selects
        characters): it only ever pans, with every tool, and does nothing
        at 1x. The plain arrow keys never pan."""
        return ev.key in NUDGE_KEYS and ev.mods == {"shift"} and self.typing is None

    def moves_objects(self, ev: Key) -> bool:
        """Does this key move the selected objects a pixel? A plain arrow
        key does, at 1x and zoomed in alike, with any tool that works on
        objects (Select, the shapes, Text when nothing is typed). Not in
        the modes that work inside a picture (Select pixels, the Pencil,
        Floodfill), whose arrows move only what they work on: moving the
        whole picture is the Select tool's."""
        return (ev.key in NUDGE_KEYS and not ev.mods and self.typing is None and bool(self.session.selected())
                and self.session.tool != "marquee" and not self.tool.keys_point)

    def mouse_down(self, ev: MouseDown, sx: int, sy: int) -> None:
        if ev.button == RIGHT and self.tool.uses_right_button and self.on_bar_row(ev.y):
            return                                 # the right button is the tool's: no menu there either
        on_bar = ev.button == LEFT and self.on_bar_row(ev.y)
        if not on_bar:
            self.engage()                          # in the 50% view, a press is something done there
        mark = self.enter_mark()
        if ev.button == LEFT and not on_bar and mark is not None and inside(mark, ev.x, ev.y):
            self.step_in()                         # a click on the Enter mark does what Enter does
            return
        if self.editing is not None and self.editing.mouse_down(ev, sx, sy, on_bar):
            return                                 # the text typed in, the frame bar
        if ev.button == RIGHT and self.tool.uses_right_button:
            self.tool.press(self, sx, sy, ev)
            return
        if ev.button == RIGHT:
            self.open_context_menu(ev.x, ev.y)
            return
        if ev.button != LEFT:
            return
        if self.on_bar_row(ev.y):
            for name, (x, w) in self.barkeys.places().items():
                if x <= ev.x < x + w:
                    self.barkeys.open(name)
                    return
            return
        self.tool.press(self, sx, sy, ev)

    # -- menus ---------------------------------------------------------------------------
    def open_context_menu(self, x: int, y: int) -> None:
        """A right-click that opens the right-click menu: what the tool is
        doing is interrupted (an unfinished polygon is kept as an open
        polygon, and anything else is canceled), and lifted pixels are
        placed, first."""
        self.tool.interrupt(self)
        self.put_down_lifted()
        self.context_menu(x, y)

    def context_menu(self, x: int, y: int) -> None:
        s = self.session
        obj = self.hit(*self.view.to_slide(x, y))
        if obj is not None:
            if obj.id not in s.selection:
                s.select({obj.id})
            objs = s.selected()
            title = self.described(objs)
            items = menus.object_context_items(self, objs)
        else:
            s.select(())
            title = self.slide_heading()
            items = menus.background_context_items(self)
        self.context_at = self.view.to_slide(x, y)
        self.app.stack.push(menus.ContextMenu(self, x, y, title, items))

    # -- drawing ---------------------------------------------------------------------------
    def draw(self, c: Surface, ctx=None) -> None:
        """The slide as it is being edited, with the marks of the selection and
        the tool, the menu bar when it shows, and the status readout."""
        if self.view.half:
            self.draw_around(c, ctx)
        else:
            self.draw_slide(c, ctx)
        if self.app.overlay:
            self.draw_bar(c)
        hint = self.status.hint()
        if hint:
            hint_line(c, hint, 8, *self.status.hint_corner(), frosted=True)
        if self.status.shown():
            self.status.place()
            corner, top = self.status.corner()
            status(c, self.status.parts(), corner, top, frosted=True)
            if self.status.note() is not None:
                corner_note(c, self.status.note(), self.status.note_keys(), corner, top, lift=T.UNDER_BAR,
                            frosted=True)

    def draw_around(self, c: Surface, ctx=None) -> None:
        """The 50% view: the slide at half size and everything around it
        that can hold an object (doc/render.py, `render_around`), with the
        slide's frame, the mark of each object that would be missed, the
        outline of each selected object (no handles: nothing is resized or
        rotated here), the hover strobe on the object a click would select,
        and the Select tool's own marks. What a tool laid aside was doing (pixels it had
        selected, a text's cursor) is not shown here; it is there at 1x."""
        s, v = self.session, self.view
        slide = s.slide
        _c, faint = render_around(slide, self.elapsed(), self.app.bars_color(), into=c)
        self._faint = (slide, faint)
        marks.slide_frame(c, v.box((0, 0, W, H)))
        for obj in slide.objects:
            if obj.id in faint:
                marks.faint_mark(c, v.box(obj.box()))
        objs = s.selected()
        for obj in objs:
            outline_of(obj, v).draw(c, marks.ants_phase(self.app.now))
        hover = self.hovered(ctx.frame_aim if ctx is not None else None)
        if hover is not None:
            if hover.id in faint:
                marks.strobe(c, marks.faint_box(marks.selection_box(hover, v)), marks.strobe_phase(self.app.now))
            else:
                outline_of(hover, v).strobe(c, marks.strobe_phase(self.app.now))
        if s.tool == "select":
            self.tool.marks(self, c)

    def draw_slide(self, c: Surface, ctx=None) -> None:
        """The slide at 1x or zoomed in, with the marks of the selection and
        the tool."""
        s = self.session
        e = self.editing
        onion = e.onion() if e is not None else None
        line = self.tool.line_preview(self)  # Shift held with the Pencil: the line a click would draw
        shown = s.slide if line is None else s.slide.replace_obj(line)
        under = self.repeats(shown)
        if onion:
            under = (e.id, Raster().extend(under[1]).extend(onion) if under else onion)
        slide = render_slide(shown, self.elapsed(), into=c, under=under)
        self.tool.slide_marks(self, slide)
        if e is not None:
            e.slide_marks(slide)
        self.zoomed_in_place(c)
        self.under = c.copy()                 # the screen before the marks: what a grabber takes its color from
        lines = self.mirror_lines()
        if lines is not None:
            # Before the ants: each pixel of a line takes its black or white
            # from the drawing under it, never from the ants, which march.
            marks.mirror_folds(c, self.view, *lines, lit=self.lit_fold())
        phase = marks.ants_phase(self.app.now)
        # The marching outline of selected pixels replaces a twinkling outline
        # on the same pixels (`marks.march`), so it needs the screen as it
        # is before the outlines.
        outlined = marks.marching() and (s.tool == "marquee" or self.drawing_clip() is not None)
        self.before_outlines = c.copy() if outlined else None
        if self.typing is None and self.tool.editing_points(self) is None:   # a polygon gone into shows its points
            objs = s.selected()
            if len(objs) == 1:                # its walls (where they are dragged to), or a line's path
                outline = self.tool.selected_outline(self)
                outline.draw(c, phase)
                if self.tool.shows_handles:
                    marks.round_handle(c, *outline.handle_at())
            for obj in objs if len(objs) > 1 else ():      # several: each its own outline, no handles
                outline_of(obj, self.view).draw(c, phase)
        hover = self.hovered(ctx.frame_aim if ctx is not None else None)
        if hover is not None:                 # the object a click would select: its outline strobes
            outline_of(hover, self.view).strobe(c, marks.strobe_phase(self.app.now))
        if self.drawing_clip() is not None:   # the Pencil or Floodfill draws only in these
            self.pixels.ants(c, self.pixels.region, phase)
        marks.edge_shadows(c, self.shadows(), self.view, self.shadow_age())
        self.tool.marks(self, c)
        mark = self.enter_mark()
        if mark is not None:
            marks.enter_mark(c, *mark[:2])
        if e is not None:
            e.marks(c)

    def watch_off_slide(self) -> None:
        """Start the blinks of the edge shadows (`marks.SHADOW_BLINKS`) when
        a slide is visited (`App.slide_changed`), and again when an object
        of the slide has just moved wholly off it. Called after every event
        and before the shadows are drawn or waited for."""
        slide = self.session.slide
        visit = (self.session.slide_no, self.app.slide_visits)
        was_slide, was_visit, was_off = self._off
        if slide is was_slide and visit == was_visit:   # asked at every frame and every wake
            return
        off = {o.id: o.box() for o in slide.objects if marks.off_slide(o.box()) and not slide.is_hidden(o)}
        if off and (visit != was_visit or not off.keys() <= was_off.keys()):
            self._shadows_from = self.app.now
        self._off = (slide, visit, off)

    def off_slide(self) -> list:
        """The boxes of the objects of this slide that are wholly off it
        (those that show at all: not a hidden title). None in the 50% view,
        which shows the objects themselves."""
        self.watch_off_slide()
        return [] if self.view.half else list(self._off[2].values())

    def shadow_age(self) -> int:
        """How long ago the edge shadows started their blinks, in ms."""
        return max(0, self.app.now - self._shadows_from)

    def shadows(self) -> list:
        """The boxes of `off_slide` whose edge shadows show now: only during
        their blinks (`marks.edge_shadows`)."""
        boxes = self.off_slide()
        return boxes if self.shadow_age() < marks.SHADOW_MS * 2 * marks.SHADOW_BLINKS else []

    def draw_bar(self, c: Surface) -> None:
        active = None
        bar = self.app.stack.find(menus.BarMenu)
        if bar is not None:
            active = bar.name
        elif self.app.bar.shown:
            active = self.app.bar.pick
        unsaved = (menus.UNSAVED, menus.UNSAVED_LABEL) if self.session.modified else None
        # While a menu is open, a bare letter goes to that menu: the menu
        # bar's letters are gray unless Alt is held (`BarMenu.draw`).
        gray = bar is not None and not self.app.bar.alt_held
        menu_bar(c, menus.MENU_BAR, active, menus.BAR_AFTER, unsaved, frosted=True,
                 gray_letters=gray)

    # -- the Enter mark ----------------------------------------------------------------------
    def enter_target(self):
        """The object the Enter mark is for: one selected text, GIF, bitmap
        or polygon, while nothing is being typed, drawn in, gone into,
        dragged, resized or rotated."""
        if self.editing is not None or self.tool.busy:
            return None
        objs = self.session.selected()
        if len(objs) != 1 or not ({TEXT, GIF, PIXELS, QR} & objs[0].props() or objs[0].EDITS_POINTS):
            return None
        if self.tool.editing_points(self) is not None:
            return None                            # in it already
        return objs[0]

    def enter_mark(self):
        """Where the Enter mark is (canvas pixels), if it shows: by the lower
        right of the selection, always on the screen (below the menu bar
        when it shows)."""
        obj = self.enter_target()
        if obj is None or self.view.half:          # (Enter itself works in the 50% view, and goes back to 1x)
            return None
        top = T.UNDER_BAR if self.app.overlay else 0
        outline = outline_of(obj, self.view)
        return marks.enter_mark_box(outline.bounds(), (0, top, W, H - top), outline.handle_at())

    def enter_draws(self, ev: Key) -> bool:
        """Enter on one selected bitmap does what a double-click on it does:
        it is drawn in, with the Pencil (`step_in`; shown 1:1 if it is
        stretched or rotated). It stays a bitmap: Edit frames, from
        a menu, or Add frame makes it a GIF."""
        if ev.key != "Enter" or ev.mods:
            return False
        obj = self.enter_target()
        if obj is None or PIXELS not in obj.props():
            return False
        self.step_in()
        return True

    # -- the hint line, the status readout and the note above it ---------------------------------

    def measure_boxes(self) -> list:
        """The tag that measures the drag under way, if the tool shows one."""
        box = self.tool.measure_box(self)
        return [box] if box else []

    def slide_is_bare(self) -> bool:
        """An empty plain slide with nothing going on: what a first launch
        shows. A hint then says where everything is. It goes as soon as
        anything is on the slide, and is never part of the slide."""
        s = self.session
        slide = s.slide
        return (not slide.objects and slide.background in BARE
                and self.app.stack.front is self and not self.app.overlay
                and not self.tool.busy and self.editing is None)

    # -- where they go (placing.py): never over what is edited, each other or the pointer -------
    def editing_boxes(self) -> list:
        """What is being edited in place, in canvas pixels: the text typed
        in, the bitmap drawn in, or the GIF's frame with its frame bar; or,
        when nothing is, the Enter mark by a selected text or GIF. The hint
        line and the readout keep clear of it."""
        obj = self.session.working
        if obj is None:
            mark = self.enter_mark()             # the Enter mark is kept clear too
            return [mark] if mark is not None else []
        return [self.view.box(obj.box())] + (self.editing.boxes() if self.editing is not None else [])

    def part_boxes(self) -> list:
        """The parts of the interface that belong to what is edited in
        place (a GIF's frame bar), in canvas pixels. They are placed first,
        and the hint line and the readout never overlap them."""
        if self.session.working is None or self.editing is None:
            return []
        return self.editing.boxes()

    def beside_boxes(self) -> list:
        """The box kept open beside the editor (a color chooser), if one
        is: the hint line and the readout keep clear of it too."""
        return [layer.box for layer in self.app.stack if layer.beside]

    def mid_gesture(self) -> bool:
        """Is the mouse in the middle of something on the slide (a stroke,
        a drag, characters being selected)? It is the slide's then wherever
        it goes, over a box kept open beside the editor too."""
        return self.tool.busy or (self.editing is not None and self.editing.dragging)

    def changing_boxes(self) -> list:
        """What a box opened now would change, in canvas pixels, so that it
        opens clear of it (placing.box_spot): each object it acts on (the
        text being typed, else each selected object), and what is edited
        in place."""
        out = [self.view.box(o.box()) for o in self.targets()]
        obj = self.session.working
        if obj is not None:
            out.append(self.view.box(obj.box()))
        return out + (self.editing.boxes() if self.editing is not None else [])

    def on_bar_row(self, y: int) -> bool:
        """Is canvas row y on the menu bar, while it shows?"""
        return self.app.overlay and y <= T.BAR_H

    def described(self, objs) -> str:
        """The selected objects in words: one describes itself (as its frame
        shows now), several are counted."""
        if len(objs) == 1:
            return objs[0].describe(objs[0].frame_at(self.elapsed()))
        return f"{len(objs)} OBJECTS"

    def slide_heading(self) -> str:
        s = self.session
        return f"SLIDE {s.slide_no + 1} OF {len(s.deck.slides)}"

    def zoomed_in_place(self, c: Surface) -> None:
        """The slide drawn on `c`, as the view shows it: enlarged in its place
        when zoomed."""
        shown = self.view.apply(c)
        if shown is not c:
            c.assign(shown)

    def aim(self, x: int, y: int) -> Aim:
        """What the pointer at canvas pixel (x, y) is aimed at (editor/aim.py)."""
        if self.on_bar_row(y):
            return Aim("arrow")
        if self.view.half:
            return self.tools["select"].aim(self, x, y)       # the only tool there
        mark = self.enter_mark()
        if mark is not None and inside(mark, x, y):
            return Aim("arrow")
        aimed = self.editing.aim(x, y) if self.editing is not None else None
        if aimed is not None:
            return aimed
        if self.tool.takes_colors and "ctrl" in self.move_mods and self.dropper.shows() and not self.tool.busy:
            return Aim("dropper")                  # Ctrl+click takes the color (take_color)
        return self.tool.aim(self, x, y)

    def pointer(self, x: int, y: int) -> str:
        return self.aim(x, y).pointer

    def hovered(self, aim: Optional[Aim] = None):
        """The object that a click would grab where the pointer hovers, if
        that object is not selected yet: the object the Select tool would
        select, the text object the Text tool would type in, or the picture
        that Floodfill or Select pixels would switch to. Each tool's `hover`
        names this object (`Aim.target`). The object's outline strobes
        (`marks.strobe`), and its ants show once it is grabbed. The same
        holds while a text object is being typed in, except over that text
        object, where a click moves the cursor. None while the tool is
        busy, or the pointer is off the slide or over something else (a
        grabber, the menu bar, the Enter mark, a frame bar). `aim`: what the
        pointer is aimed at, if already worked out for the frame being drawn
        (App.frame)."""
        app = self.app
        if self.view.half:                         # the Select tool is the tool there, whatever is laid aside
            if self.tools["select"].busy:
                return None
        elif self.tool.busy:
            return None
        if not app.pointer_visible or app.editor_pointer() is None:
            return None
        if aim is None:
            aim = self.aim(*app.pointer_pos)
        obj = aim.target
        if obj is None or obj.id in self.session.selection:
            return None
        t = self.typing
        if t is not None and (obj.id == t.obj.id or t.holds(*self.view.to_slide(*app.pointer_pos))):
            return None
        return obj

    def regions(self):
        out = []
        if self.app.overlay:
            for name, (x, w) in menus.bar_places(self).items():
                out.append(((x, 0, w, T.BAR_H), "region.unsaved_mark" if name == menus.UNSAVED else f"menu.{name}"))
        if self.status.shown():
            corner, top = self.status.corner()
            out.append((status_box(self.status.parts(), corner, top), "region.status"))
            e = self.editing
            if e is not None and e.note_help is not None:
                out.append((corner_note_box(e.note(), GIF_NOTE_KEYS, corner, top, lift=T.UNDER_BAR), e.note_help))
        if self.editing is not None and not self.view.half:
            out += self.editing.regions()
        mark = self.enter_mark()
        if mark is not None:
            out.append((mark, "region.enter_mark"))
        return out

    def thing_at(self, x: int, y: int):
        for box, name in self.regions():
            if inside(box, x, y):
                return name, None
        sx, sy = self.view.to_slide(x, y)
        pic = self.pixels.picture() if self.session.tool == "marquee" else None
        if pic is not None and pic.near(sx, sy, None, 0):
            return "tool.marquee", None            # the picture Select pixels works in: what it can do there
        obj = self.hit(sx, sy)
        if obj is not None:
            if obj.DISTORTS and self.tool.editing_points(self) is obj:
                return "obj.distort", None         # a picture being distorted: what a drag does to it now
            return obj.HELP, obj.describe(obj.frame_at(self.elapsed()))
        return "region.slide", self.slide_heading()

    # -- tools ---------------------------------------------------------------------------
    def bitmap_at_hand(self) -> bool:
        """Is there a bitmap to work in: one bitmap selected, or a GIF's
        frame being edited?"""
        return self.session.selected_one(PIXELS) is not None

    def tool_fits(self, name: str) -> bool:
        """Can this tool be chosen now? A tool that works only in bitmaps
        (Floodfill) needs a bitmap at hand, or a GIF selected, whose frames it
        then edits, or a photo, which it asks to make a bitmap."""
        if not self.tools[name].needs_bitmap or self.bitmap_at_hand():
            return True
        return self.session.selected_one(FRAMES) is not None or self.session.selected_one(PHOTO) is not None

    def set_tool(self, name: str) -> None:
        """While a GIF's frames are edited, the tools that draw in bitmaps
        take turns without ending the editing. Floodfill chosen with a GIF
        selected edits its frames."""
        old, new, mq = self.tool, self.tools[name], self.tools["marquee"]
        keep = old.draws_in_bitmaps and new.draws_in_bitmaps and self.pixels.region is not None \
            and self.sketching is not None         # what is chosen stays, to draw in
        if not (keep or (self.gif_editing is not None and new.draws_in_bitmaps)):
            self.finish_sketching()
        if old is mq:
            mq.let_go(self)                        # lifted pixels are put down
            if not keep:
                self.pixels.leave()                # and what is chosen goes, unless it is drawn in
        elif old.busy:
            old.cancel(self)
        self.finish_typing()
        if new is not old:
            old.left(self)
        self.session.tool = name
        if self.tools[name].needs_bitmap and not self.bitmap_at_hand() and not self.session.selected_one(PHOTO):
            self.edit_frames()

    def set_pixel_shape(self, shape: str) -> None:
        """Tools > Select pixels > a shape: how it chooses from now on. With
        Select pixels already in hand the region stays, to be added to or
        taken from with the new shape; between contiguous and anywhere, what
        they gathered is gathered again the other way."""
        old, self.session.pixel_shape = self.session.pixel_shape, shape
        if self.session.tool != "marquee":
            self.set_tool("marquee")
        else:
            was, now = SHAPE[old], SHAPE[shape]
            if was.by_color and now.by_color and not self.tools["marquee"].busy:
                self.pixels.regathered(now.contiguous)

    def brushing(self) -> bool:
        """Is Select pixels' Brush in hand? Then + and - and Tools > Tip
        size are about its tip, and not the Pencil's."""
        s = self.session
        return s.tool == "marquee" and SHAPE[s.pixel_shape].tip

    def tip_now(self) -> int:
        """The tip size that Tools > Tip size shows, as an index into
        TIP_SIZES: the Brush's tip while the Brush is active, and the
        Pencil's tip otherwise."""
        return self.session.brush_tip if self.brushing() else self.session.tip

    def set_tip(self, r: int) -> None:
        if self.brushing():
            self.session.brush_tip = r
        else:
            self.session.tip = r

    def pencil_color(self):
        """The color the pencil pointer shows: always the left button's."""
        return self.session.style.ink or T.INK

    def take_color(self, x: int, y: int, button: int) -> None:
        """Ctrl+click with the Pencil or the Floodfill tool: the color under the
        pointer becomes the left button's color (the foreground) or the
        right button's (the background). It is the color the eye sees on
        the slide there, whatever is stacked to make it, see-through pixels
        included, as the eyedropper of a color chooser takes (`E`)."""
        s = self.session
        if not (0 <= x < W and 0 <= y < H):
            return
        shown = render_slide(s.slide, self.elapsed(), under=self.repeats(s.slide))
        s.set_drawing_color(button, tuple(shown.get(x, y)[:3]) + (255,))

    def aided(self, points, obj, wrap: bool = True) -> set:
        """Slide pixels drawn in the bitmap `obj`, with the drawing aids of
        the Tools menu: each mirrored about its folds (Mirror, edit/folds.py),
        and every pixel off an edge brought round to the opposite edge
        (Tiled, unless not `wrap`)."""
        bx, by, bw, bh = obj.box()
        pts = folds.of(obj).images(points)
        if self.tiled and wrap:
            pts = {(bx + (x - bx) % bw, by + (y - by) % bh) for x, y in pts}
        return pts

    def aids_shown(self):
        """The bitmap the drawing aids are shown for: the one the Pencil or
        the Floodfill tool draws in, while one of the aids is on for it."""
        s = self.session
        if self.sketching is None or not self.tool.paints:
            return None                                               # Select pixels draws nothing
        obj = s.working
        if obj is None or PIXELS not in obj.props():
            return None
        return obj if self.tiled or any(self.mirrors(obj)) else None

    def repeats(self, slide) -> Optional[tuple]:
        """What Tiled shows around the bitmap drawn in, for `render_slide`
        to draw just beneath that bitmap: (the bitmap's id, its repeats).
        The bitmap is taken from `slide`, the slide as shown, so the repeats
        include the stroke that is being drawn. None while Tiled is off."""
        aided = self.aids_shown()
        shown = slide.find(aided.id) if aided is not None and self.tiled else None
        return (shown.id, marks.tiles_around(shown)) if shown is not None else None

    def mirror_shown(self):
        """The bitmap Mirror's lines are shown for, and can be dragged in: the
        one drawn in, with any tool that draws in pictures (the Pencil, Flood
        fill and Select pixels alike), while Mirror is on for it."""
        obj = self.session.working
        if self.sketching is None or not self.tool.draws_in_bitmaps or obj is None \
                or PIXELS not in obj.props() or not any(self.mirrors(obj)):
            return None
        return obj

    def mirror_lines(self):
        """Where Mirror's lines are drawn and grabbed: (the box of the bitmap
        drawn in, its folds, across, down), or None. It is the bitmap as
        shown, so while one of its walls or lines is dragged the lines are
        where they will be once the mouse button is released (a moved fold
        stays where it is, inside the new box)."""
        folded = self.mirror_shown()
        if folded is None:
            return None
        shown = self.session.slide.find(folded.id) or folded
        return (shown.box(), folds.at(shown)) + folds.mirrors(shown)

    def lit_fold(self) -> str:
        """The mirror line drawn solid, the others being half see-through:
        the one the pointer can grab, or is dragging ("x", the vertical
        line, or "y"), as the frame's aim says; "" for none."""
        aim = self.app.frame_aim
        return {"fold_v": "x", "fold_h": "y"}.get(aim.pointer, "") if aim is not None else ""

    def mirrors(self, obj) -> Tuple[bool, bool]:
        """Whether Mirror draws in the bitmap or GIF `obj` left to right, and
        top to bottom. Each has its own, saved with the deck; a new one
        starts with both off (edit/folds.py)."""
        return folds.mirrors(obj)

    def mirror_target(self):
        """The bitmap or GIF Tools > Mirror and Tools > Tiled are for: the one selected (and
        drawn in or edited); None if there is none."""
        obj = self.session.selected_one()
        return obj if obj is not None and (PIXELS in obj.props() or FRAMES in obj.props()) else None

    def toggle_mirror(self, axis: str) -> None:
        """Tools > Mirror > Horizontal ("x": about the vertical fold) or
        Vertical ("y"), switched for the selected bitmap or GIF only."""
        obj = self.mirror_target()
        if obj is None:
            return
        self.change_mirror(folds.toggled(obj, axis))
        obj = self.mirror_target()
        if any(self.mirrors(obj)) and self.enter_target() is obj:
            self.step_in()             # its lines show while it is drawn in: so it is, as Enter does

    def change_mirror(self, obj) -> None:
        """The bitmap or GIF `obj` (as shown) with its Mirror changed: one
        undo step, like any change to it."""
        s = self.session
        s.commit_slide(s.current.replace_obj(obj))

    @property
    def tiled(self) -> bool:
        """Is the picture being drawn in treated as a tile (Tools > Tiled)?"""
        return self.sketching is not None and self.sketching.id == self.tiled_id

    def toggle_tiled(self) -> None:
        """Tools > Tiled, for the selected bitmap or GIF only. Tiled stays on
        until the drawing in that picture ends."""
        obj = self.mirror_target()
        if self.tiled or obj is None:
            self.tiled_id = None
            return
        self.tiled_id = obj.id
        if self.enter_target() is obj:
            self.step_in()             # the tile shows while it is drawn in: so it is, as Enter does

    def draw_tiled(self) -> None:
        """Draw in the selected bitmap with Tiled on: with the active tool
        if it is the Pencil or the Floodfill tool, and otherwise with the
        Pencil. Drawing is not available in the 50% view, so the view
        returns to 1x."""
        self.halfview.leave(resume=False)
        if not self.tool.paints:
            self.set_tool("pencil")
        self.follow_selection()
        self.tiled_id = self.session.selected()[0].id

    def toggle_aid(self, name: str) -> None:
        s = self.session
        setattr(s, name, not getattr(s, name))

    def swap_colors(self) -> None:
        """X with the Pencil or the Floodfill tool: the two drawing colors change
        places (the left button's and the right button's)."""
        s = self.session
        fg = s.style.ink or T.INK
        s.style, s.bg_ink = s.style.with_(ink=s.bg_ink), fg

    # -- undo, and dropping whatever is in progress ----------------------------------------------
    def step_history(self, redo: bool) -> None:
        """While a text is typed, a step goes and typing carries on; otherwise
        whatever the mouse is doing is dropped first. Pixels the marquee
        has lifted go back where they were, and that is the step. With
        Select pixels in hand a step may be one that changed only what is
        selected; either way what is selected is as the step holds it."""
        if self.lifted() is not None:
            if not redo:
                self.pixels.put_back()
            return
        if self.editing is not None and self.editing.undo_redo(redo):
            return
        if self.tool.undo_redo(self, redo):          # a step of the tool's own work under way
            return
        sk = self.sketching
        if sk is None or not self.keeps_drawing("edit.redo" if redo else "edit.undo"):
            self.cancel_gestures()
            sk = None
        elif self.tool.busy:                       # the editing in place goes on, a step back or on
            self.tool.cancel(self)
        step = self.session.redo() if redo else self.session.undo()
        if step:
            if self.tool.draws_in_bitmaps and self.session.selected_one(PHOTO) is not None:
                # An undo or a redo never asks to convert a photo: the photo
                # it brings back is left selected with the Select tool.
                self.converted = None
                self.set_tool("select")
                sk = None
            if sk is not None and step == "deck":
                sk.after_history()
            if self.tool.draws_in_bitmaps and self.sketching is not None:
                self.pixels.restored()
            self.app.slide_changed(visit=False)

    def cancel_gestures(self) -> None:
        if self.tool.busy:
            self.tool.cancel(self)
        self.finish_typing()
        self.finish_sketching()

    def in_picture(self) -> bool:
        """Is a picture worked in from inside: drawn in (the Pencil, Flood
        fill, Select pixels) or a GIF's frames edited, at 1x? Its keys are
        then about what is worked on in it and never about the whole object
        (Delete, Cut, rotating: only the pixels chosen); that is done once
        `Esc` has stepped out to it, as the arrow keys' moving is."""
        return (self.sketching is not None or self.gif_editing is not None) and not self.view.half

    def marquee(self):
        """The box of Select pixels' region, while it has one."""
        return self.pixels.rect if self.session.tool == "marquee" else None

    def drawing_clip(self):
        """The pixels the Pencil and Floodfill may draw in, while Select
        pixels has chosen some in the picture at hand (pixels/region.py);
        None: anywhere."""
        return self.pixels.over_picture() if self.tool.paints else None

    def marquee_region(self):
        """Select pixels' region (pixels/region.py), while it has one."""
        return self.pixels.region if self.session.tool == "marquee" else None

    def lifted(self):
        """The pixels the marquee has lifted, if it has (tools/marquee.py)."""
        return self.pixels.lifted if self.session.tool == "marquee" else None

    def put_down_lifted(self) -> None:
        if self.lifted() is not None:
            self.pixels.put_down()

    # -- typing ---------------------------------------------------------------------------
    def text_target(self) -> Optional[Text]:
        if self.typing is not None:
            return self.typing.obj
        return self.session.selected_one(TEXT)

    def new_text(self, x: int, y: int) -> None:
        s = self.session
        self.typing = Typing(self, Text(x, y, "", s.font, s.sx, s.sy, s.style.with_(), s.new_id(),
                                           smooth=s.smooth, line_gap=s.line_gap), 0)
        s.select(())

    def start_typing(self, obj: Text, caret: int) -> None:
        self.typing = Typing(self, obj, caret)
        self.session.select(())

    def edit_selected_text(self) -> None:
        obj = self.text_target()
        if obj is not None and self.typing is None:
            self.start_typing(obj, len(obj.text))

    def finish_typing(self) -> None:
        """Typing ends, and the text is left selected (a text with nothing
        typed in it is not kept, so nothing is)."""
        t = self.typing
        if t is None:
            return
        self.editing = None
        t.finish()

    def open_char_map(self) -> None:
        obj = self.text_target()
        if obj is None:
            return
        if self.typing is None:
            self.start_typing(obj, len(obj.text))
        t = self.typing
        current = obj.text[t.caret - 1] if t.caret > 0 else ""

        def type_char(ch):
            if self.typing is None:
                target = self.text_target()
                if target is None:
                    return
                self.start_typing(target, len(target.text))
            self.typing.type(ch)

        self.app.stack.push(CharMap(self, obj.font, current, self.app.picker_at(), type_char))
