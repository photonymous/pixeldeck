"""The program, driven through three calls and nothing else:

    app.handle(event)      a key, mouse or window event, in canvas coordinates
    app.tick(now)          the time in milliseconds, supplied by the platform
    app.frame() -> Surface the 320x180 picture for this state and time

Everything from outside (display size, files, the recent list, a color
picked from the desktop) comes through the platform object, so the same
program runs in a window or headless in a test, and any moment can be
reproduced exactly.
"""

from __future__ import annotations

import traceback
from typing import Optional, Tuple

from ..doc import pdeck
from ..doc.deck import Deck
from ..doc.objects.gif import LOOK_MS
from ..edit.session import Session
from ..editor.aim import Aim
from ..editor.dialogs.message import MessageBox, error
from ..editor.editor import Editor
from ..editor.menus import BarMenu
from ..editor.title import TitleMenu
from ..editor.tools.base import tip_size
from ..pixels import scale as scaling
from ..pixels.events import MODIFIERS, RELEASED, CloseRequested, FocusLost, Key, KeyUp, Leave, MouseDown, MouseMove, MouseUp, Wheel
from ..pixels.surface import H, W, Image, Surface
from ..pixels.geom import inside
from ..present import player as present
from ..present import web
from ..present.player import Player
from ..ui import pointers
from ..ui import theme as T
from ..ui.layers import Stack
from ..ui.menu import Item
from ..ui.boxtext import help_box, help_box_size
from ..ui.widgets import hint_line
from ..editor.keypointer import NUDGE_KEYS
from .menubar import MenuBarState


# The pointer is hidden after this long with no movement, press, release or
# notch of the wheel, as it is while a text is typed: it is not drawn and
# hovers over nothing (no hover strobe, no lit part), until the mouse is used again.
POINTER_IDLE_MS = 5000
TRANSITION_FRAME_MS = 16      # a transition is drawn again this often
PRESENT_HINT_MS = 3000        # the PRESENTING hint shows this long (`present_hint`)
PRESENT_HINT_FADE_MS = 500    # and fades out over the last part of that time
DRAG_START = 2                # while presenting, a press that moves more than this many canvas pixels is a drag
PRESENT_STILL = 1             # while presenting, a hidden pointer shows when the mouse moves more than this many slide pixels
WRONG = "SOMETHING WENT WRONG"
RECOVERED = "recovered.pdeck"  # where the deck is kept when the program cannot go on drawing


class App:
    def __init__(self, platform, now: int = 0):
        self.platform = platform
        self.now = now
        self.session = Session()           # its deck is started in set_mode, below
        self.stack = Stack()
        self.editor = Editor(self)
        self.stack.push(self.editor)
        self.mode = "editor"
        self.player: Optional[Player] = None
        self.fullscreen_before = True          # was the window fullscreen when the show started?
        self.pointer_pos: Optional[Tuple[int, int]] = None
        self.mouse_at: Optional[Tuple[int, int]] = None   # where the mouse last showed the pointer, in the bars too
        self.pointer_visible = False
        self.bar = MenuBarState()  # whether the menu bar shows (Alt held or tapped), and its highlight
        self.slide_shown_at = now
        self.slide_visits = 0      # how many times a slide has been shown anew: the edge shadows blink then
        self.box_spots = {}        # where each kind of box was dragged to, until the program quits
        self.keeps_colors = False  # the color chooser's Keep open, as it was left, until then too
        self.previews_recolor = False   # the Replace color box's Preview, as it was left, until then too
        self.previewing = ""       # "held": Space is held down; "menu": View > Preview was chosen
        self.preview: Optional[Player] = None   # the preview: the current slide, presented alone
        self.bars: Optional[Tuple[int, int, int]] = None   # the bars' color, if one was chosen (`set_bars`)
        self.held_keys = set()     # the keys of RELEASED pressed and not let go
        self.pointer_moved_at = now   # the last mouse event (`idle_pointer`)
        self.present_hint_until = -1  # the PRESENTING hint shows until then (`present_hint`)
        self.pressed_at: Optional[Tuple[int, int]] = None   # where the last mouse button went down
        self.buttons = set()       # the mouse buttons held down
        self.key_repeat = False    # is the key being handled one of them, still held: a repeat?
        self.frame_aim: Optional[Aim] = None   # what the pointer was aimed at as the last frame was drawn
        self.broken: Optional[str] = None   # the screen cannot be drawn: what the error screen says
        self.set_bars(platform.prefs().get("bars"))
        self.set_mode()

    # -- the three calls -------------------------------------------------------------------
    def handle(self, ev) -> None:
        if self.broken is not None:
            if isinstance(ev, CloseRequested) or isinstance(ev, Key) and ev.key == "Esc":
                self.platform.quit()
            return
        nudge = self.session.nudge_run()
        self.key_repeat = False
        if isinstance(ev, Key) and ev.key in RELEASED:
            self.key_repeat = ev.key in self.held_keys
            self.held_keys.add(ev.key)
        elif isinstance(ev, KeyUp):
            self.held_keys.discard(ev.key)
        elif isinstance(ev, FocusLost):
            self.held_keys.clear()             # their releases will not come
        if isinstance(ev, (MouseMove, MouseDown, MouseUp, Wheel)) or isinstance(ev, Leave) and ev.bars:
            self.pointer_moved_at = self.now
            if isinstance(ev, MouseDown):
                self.buttons.add(ev.button)
                self.pressed_at = (ev.x, ev.y)
            elif isinstance(ev, MouseUp):
                self.buttons.discard(ev.button)
        if isinstance(ev, (Key, MouseDown)):
            self.editor.status.end_saved()
        self.dispatch(ev)
        self.editor.watch_off_slide()          # the edge shadows blink from the moment of the event
        if isinstance(ev, (Key, MouseDown, Wheel)) and self.session.nudge_run() is nudge:
            # Anything but the next arrow press of a run of nudges ends the
            # run: that press then starts an undo step of its own.
            self.session.end_nudge()

    def dispatch(self, ev) -> None:
        stays_hidden = self.laser_stays_hidden(ev)
        if isinstance(ev, (MouseMove, MouseDown, MouseUp, Wheel)) and not stays_hidden:
            self.editor.dropper.mouse(ev, self.pointer_pos)   # whether held Ctrl has switched the pointer
            if isinstance(ev, MouseMove) and (ev.x, ev.y) != self.pointer_pos:
                self.editor.mouse_aimed = True     # not the system pointer following an arrow key
            self.pointer_pos = self.mouse_at = (ev.x, ev.y)
            self.pointer_visible = True
        elif isinstance(ev, Leave):
            self.pointer_pos = None
            if not ev.bars:
                self.mouse_at = None               # out of the window
            elif not stays_hidden:
                self.mouse_at = ev.at
                self.pointer_visible = True        # the arrow over the bars (`bars_arrow_shows`)
            return
        if isinstance(ev, CloseRequested):
            # The preview ends first. The preview draws only the slide, so
            # it would hide the UNSAVED CHANGES box and take the box's keys.
            # A presentation does the same, so it ends first too when Quit
            # is about to ask.
            self.previewing = ""
            if self.mode == "present" and self.session.modified:
                self.stop_present()
            self.editor.files.quit()               # the same as File > Quit (`FileOps.unless_unsaved`)
            return
        bar = self.bar
        if isinstance(ev, FocusLost):
            bar.focus_lost()
            if self.previewing == "held":
                self.previewing = ""                 # the release of Space will not come
            self.editor.keypointer.let_go()          # a key held as a button: its release will not come
            self.editor.move_mods = frozenset()      # nor will Shift's or Ctrl's
            self.editor.dropper.reset()
            return
        if isinstance(ev, Key):
            self.editor.dropper.key(ev)              # a key with Ctrl held keeps the eyedropper away
            if ev.key in NUDGE_KEYS:
                self.editor.mouse_aimed = False      # Shift+arrows pans: no Pencil line is shown
            if ev.key == "Alt":
                if not self.drag_held():           # Alt does not show the menu bar during a drag (`Editor.drag_key`)
                    bar.alt_down()
                return
            bar.touched()
            if bar.alt_held and "alt" not in ev.mods and ev.key not in MODIFIERS:
                bar.alt_held = False       # its release was missed (the window lost the keys)
            if ev.key in MODIFIERS:
                self.editor.modifier(ev.key, True)   # Shift or Ctrl on their own do nothing but change
                return                               # the pointer (Ctrl+click's eyedropper, editor/dropper.py)
        elif isinstance(ev, (MouseDown, Wheel)):
            bar.touched()
        if self.previewing and self.preview_event(ev):
            return
        if isinstance(ev, KeyUp):
            if ev.key in ("Shift", "Ctrl"):
                self.editor.modifier(ev.key, False)
            if ev.key == "Alt" and bar.alt_up():
                self.alt_tapped()
                if self.mode == "present":
                    self.present_hint()           # the menu bar is the editor's
            elif self.mode == "editor":
                self.editor.keypointer.key_up(ev)         # `;` and `'` let go, as a mouse button
            return
        if bar.visible and not self.bar_can_show():
            bar.hide()
        if isinstance(ev, MouseUp) and bar.swallow_up:
            bar.swallow_up = False
            return
        if bar.visible and isinstance(ev, MouseDown) and not self.editor.barkeys.on_name(ev):
            bar.hide(by_click=True)        # a click away from the bar hides it, and goes no further
            return
        if self.mode == "present":
            if isinstance(ev, Key) and ev.key not in present.KEYS or isinstance(ev, Wheel) \
                    or isinstance(ev, MouseMove) and self.buttons and self.pressed_at is not None \
                    and max(abs(ev.x - self.pressed_at[0]), abs(ev.y - self.pressed_at[1])) > DRAG_START:
                self.present_hint()
            if isinstance(ev, Key) and ev.key == "F11" and not ev.mods:
                self.toggle_fullscreen()           # only the window changes: the show goes on
            elif not self.player.handle(ev, self.now):
                self.stop_present()
            return
        if isinstance(ev, Key) and ev.key == "Space" and not ev.mods and not self.key_repeat:
            # A tapped Alt keeps the menu bar visible. Space hides the bar
            # first and then previews, on this first press: a repeat of the
            # held key never starts the preview.
            bar.hide()
            if self.can_preview():
                self.begin_preview("held")
                return
        if isinstance(ev, Key) and ev.key == "F12":
            # The screenshot takes the screen as it is, so it goes before any
            # open menu or dialog gets the key.
            self.editor.objects.screenshot()
            return
        if bar.visible and isinstance(ev, Key) and self.editor.barkeys.visible_key(ev):
            return
        typing = self.editor.typing is not None
        self.stack.handle(ev)
        self.editor.sync_sketching()
        self.editor.status.place()
        if isinstance(ev, Key) and (typing or self.editor.typing is not None):
            self.pointer_visible = False      # hidden while a text is typed, until the mouse moves

    def drag_held(self) -> bool:
        """Is a drag in progress on the slide while the editor is the front layer?"""
        return self.mode == "editor" and self.stack.front is self.editor and self.editor.dragging()

    # -- the preview: the slide as presented, while Space is held ------------------------
    def can_preview(self) -> bool:
        """Does Space preview now? In the editor, with no box or menu open,
        no text being typed (where Space types) and no drag under way."""
        ed = self.editor
        return (self.mode == "editor" and self.stack.front is ed and ed.typing is None
                and not ed.tool.busy and not self.bar.shown)

    def start_preview(self) -> None:
        """View > Preview: the preview until Esc."""
        self.begin_preview("menu")

    def begin_preview(self, how: str) -> None:
        """Present the current slide alone, as a deck of one slide: every GIF
        starts from its first frame, and every GIF that starts on a click
        waits for an advance."""
        self.previewing = how
        self.preview = Player(Deck((self.session.kept_slide(),)), 0, self.now)

    def preview_event(self, ev) -> bool:
        """An event while the preview shows: True if it is taken. The
        release of Space ends a held preview, and `Esc` ends either
        preview. The keys and buttons of present mode advance and go back
        as in a deck of one slide. The held key's repeats, the mouse
        moving, the wheel and every other key do nothing."""
        if isinstance(ev, KeyUp):
            if ev.key != "Space" or self.previewing != "held":
                return False
            self.previewing = ""
            return True
        if isinstance(ev, Key) and ev.key == "Space" and self.previewing == "held":
            return True                    # still held: the key repeats
        if isinstance(ev, Key) and ev.key == "?":
            return True                    # present mode's card of keys is not part of the preview
        if isinstance(ev, (Key, MouseDown)) and not self.preview.handle(ev, self.now):
            self.previewing = ""           # Esc
        return True

    def tick(self, now: int) -> None:
        self.now = now
        for layer in self.stack:
            layer.tick(now)
        self.idle_pointer()

    # -- errors nobody expected ---------------------------------------------------------------
    def report(self, text: str) -> None:
        """An error the program did not expect (a traceback): written to the
        log, and said in a box over whatever is open. One box at a time."""
        where = self.platform.log_error(text)
        if any(isinstance(l, MessageBox) and l.title == WRONG for l in self.stack):
            return
        self.stack.push(error(self.editor, WRONG, "Your deck is still open. "
                              + (f"The details are in {where}" if where else "The details could not be saved.")))

    def step(self, now: int) -> Surface:
        """`tick`, then `frame`, as the window calls them, and never an
        exception: what fails is closed (the topmost box or menu, the show,
        the preview) and the frame tried again, then the error is reported.
        If even the editor alone cannot be drawn, the deck is kept in the
        config folder and an error screen says so, with Esc to quit."""
        failures, reported = [], False
        while self.broken is None:
            try:
                self.tick(now)
                out = self.frame()
            except Exception:
                failures.append(traceback.format_exc())
                if len(failures) > 20 or not self.drop_failing():
                    self.go_broken(failures[0])
                continue
            if not failures or reported:
                return out
            self.report(failures[0])           # and drawn once more, with its box
            reported = True
        return self.broken_screen()

    def drop_failing(self) -> bool:
        """Close what is most likely to have failed: False if only the
        editor is left."""
        if self.mode == "present":
            self.stop_present()
        elif self.previewing:
            self.previewing = ""
        elif self.stack.top is not None and self.stack.top is not self.editor:
            self.stack.top.close()
        elif self.mode == "editor" and self.editor.drop_editing():
            pass                               # the editing in place ends, and the session stays
        else:
            return False
        return True

    def go_broken(self, text: str) -> None:
        if self.broken is not None:
            return
        where = self.platform.log_error(text)
        folder = where.rsplit("/", 1)[0] if where else ""
        kept = ""
        if folder:
            try:
                self.platform.write(folder + "/" + RECOVERED, pdeck.dumps(self.session.deck, checked=False))
                kept = f" A copy of your deck was saved to {folder}/{RECOVERED}."
            except Exception:
                pass
        self.broken = ("Pixel Deck cannot draw the screen." + kept
                       + (f" The details are in {where}" if where else ""))

    def broken_screen(self) -> Surface:
        c = Surface()
        with T.using("dark"):
            h = help_box_size(WRONG, self.broken, (), present.CARD_W, close=("Esc", "quit"))[0]
            help_box(c, (W - present.CARD_W) // 2, (H - h) // 2, WRONG, self.broken, (), present.CARD_W,
                     close=("Esc", "quit"), frosted=False)    # the screen of last resort draws nothing it need not
        return c

    # -- the pointer at rest ---------------------------------------------------------------
    def idle_pointer(self) -> None:
        """After POINTER_IDLE_MS with the mouse still, the pointer is
        hidden (`pointer_visible`, as while a text is typed); the next
        mouse event shows it again where it is. Never while a button is
        held (a drag that pauses keeps its pointer), nor while something is
        worked by pointing (`Layer.needs_pointer`)."""
        if self.pointer_visible and self.pointer_may_hide() and \
                self.now - self.pointer_moved_at >= POINTER_IDLE_MS:
            self.pointer_visible = False

    def laser_stays_hidden(self, ev) -> bool:
        """While presenting, a hidden pointer shows again only when the
        mouse moves more than PRESENT_STILL slide pixels from where the
        pointer was hidden (`mouse_at`), over the canvas or over the bars.
        A button press, a button release, a notch of the wheel or a smaller
        movement leaves the pointer hidden, and `mouse_at` stays where the
        pointer was hidden."""
        if self.mode != "present" or self.pointer_visible:
            return False
        if isinstance(ev, (MouseDown, MouseUp, Wheel)):
            return True
        if isinstance(ev, MouseMove):
            at = (ev.x, ev.y)
        elif isinstance(ev, Leave) and ev.bars:
            at = ev.at
        else:
            return False
        if at is None or self.mouse_at is None:
            return False
        return max(abs(at[0] - self.mouse_at[0]), abs(at[1] - self.mouse_at[1])) <= PRESENT_STILL

    def pointer_may_hide(self) -> bool:
        if self.mode == "present":                 # nothing there is worked by pointing
            return not self.buttons
        return not self.buttons and not any(layer.needs_pointer for layer in self.stack)

    def hide_pointer(self) -> None:
        """Another slide is shown (PgUp, PgDn, the slide list): the pointer
        is hidden at once, so that nothing lights up on the new slide until
        the mouse moves. Not while a button is held."""
        if self.pointer_may_hide():
            self.pointer_visible = False

    def frame(self) -> Surface:
        if self.mode == "present":
            out = self.player.frame(self.now)
            if self.player.card:
                present_card(out, frosted=True)
            elif self.now < self.present_hint_until:
                left = self.present_hint_until - self.now
                faded(out, present_hint_line, min(1.0, left / PRESENT_HINT_FADE_MS))
            if self.pointer_shows():               # the arrow alone: nothing else is aimed at there
                pointers.draw(out, *self.pointer_pos, "laser")
            return out
        if self.previewing:
            out = self.preview.frame(self.now)
            self.editor.zoomed_in_place(out)       # at the view's zoom and scroll
            return out
        # What the pointer is aimed at, worked out once for the frame: the
        # editor's hover strobe and the pointer, which is drawn last, both read it.
        self.frame_aim = self.pointer_aim() if self.pointer_shows() else None
        c = Surface()
        for layer in self.stack:               # the editor is the bottom layer
            if layer.dims:
                c.dim(layer.dims, toward=T.VEIL)
            layer.draw(c, self)
        self.draw_pointer(c, self.frame_aim)
        return c

    # -- the pointer -------------------------------------------------------------------------
    def pointer_shows(self) -> bool:
        """Is the pointer drawn: shown, and on the screen?"""
        if not self.pointer_visible or self.pointer_pos is None:
            return False
        x, y = self.pointer_pos
        return 0 <= x < W and 0 <= y < H

    def pointer_aim(self) -> Optional[Aim]:
        """What the pointer is aimed at (editor/aim.py): in the editor, as its
        tool says; over a box or a menu, its pointer. None if it is hidden.
        Round a chooser kept open beside the editor, the slide is the
        editor's."""
        top = self.stack.top
        if top is None:
            return None
        if top.beside and self.over_beside() is None:
            top = self.editor
        if top is self.editor:
            return self.editor.aim(*self.pointer_pos)
        return Aim(top.pointer or "arrow")

    def over_beside(self):
        """The box kept open beside the editor (a color chooser) that the
        pointer is over, if a click there would be the box's: nothing is
        open over it, and no stroke on the slide is passing under it."""
        top = self.stack.top
        if top is not None and top.beside and self.pointer_pos is not None and top.holds(*self.pointer_pos):
            return top
        return None

    def editor_pointer(self) -> Optional[Tuple[int, int]]:
        """Where the pointer is, if it is the editor's to show something
        by: it shows (it is hidden while a text is typed and when it has
        been still a while), the editor is in front, the pointer is not
        over a box kept open beside it, and it is not the help pointer."""
        if not self.pointer_visible or self.stack.front is not self.editor or self.over_beside() is not None \
                or self.editor.help.active_pointer() is not None:
            return None
        return self.pointer_pos

    def bars_arrow_shows(self) -> bool:
        """Does the arrow over the bars show, while the pointer is there?
        It hides when the pointer over the canvas would: after the mouse is
        still for a moment, while a text object is typed in, and when
        another slide is shown (`idle_pointer`)."""
        return self.pointer_visible

    def bars_pointer(self, color):
        """The pointer that the platform shows over the bars beside the
        canvas, in the bars' `color`: the laser dot while presenting, and
        the arrow otherwise (`pointers.arrow_over`)."""
        return pointers.laser_over(color) if self.mode == "present" else pointers.arrow_over(color)

    def pointer_kind(self) -> Optional[str]:
        aim = self.pointer_aim()
        return aim.pointer if aim is not None else None

    def draw_pointer(self, c: Surface, aim: Optional[Aim]) -> None:
        if aim is None:
            return
        if self.session.crosshairs and self.mode == "editor" and self.editor_pointer() is not None:
            self.draw_crosshairs(c, aim)
        self.draw_pointer_only(c, aim)

    def draw_crosshairs(self, c: Surface, aim: Optional[Aim]) -> None:
        """View > Crosshairs: a horizontal line and a vertical line across
        the screen through the pointer's hot spot, each pixel in a color that
        contrasts with the pixel under it. Each of the four arms starts one pixel
        beyond the pointer's own pixels, so the pointer is drawn unchanged."""
        x, y = self.pointer_pos
        mark = (1, 2, 3)                  # the pointer is drawn on a blank screen, to find its pixels
        scratch = Surface(color=mark)
        if aim.grabber is None:
            self.draw_pointer_only(scratch, aim)
        scratch.put(x, y, (0, 0, 0))      # the hot spot always counts as the pointer's

        def near(px: int, py: int) -> bool:
            return any(0 <= px + i < W and 0 <= py + j < H and scratch.get(px + i, py + j)[:3] != mark
                       for i in (-1, 0, 1) for j in (-1, 0, 1))

        for dx, dy, n in ((1, 0, W - 1 - x), (-1, 0, x), (0, 1, H - 1 - y), (0, -1, y)):
            start = 1 + max((d for d in range(n + 1) if near(x + dx * d, y + dy * d)), default=-1)
            for d in range(start, n + 1):
                px, py = x + dx * d, y + dy * d
                c.put(px, py, pointers.contrasting(c.get(px, py), pointers.CROSSHAIRS))

    def draw_pointer_only(self, c: Surface, aim: Aim) -> None:
        x, y = self.pointer_pos
        if aim.pointer in ("tip", "brush"):
            view = self.editor.view          # the tip's real size at the current zoom; Select pixels'
            color = self.editor.pencil_color() if aim.pointer == "tip" else None   # Brush paints no color
            pointers.tip_ring(c, *view.block(*view.to_slide(x, y)), tip_size(self.editor.tip_now()), view.k, color)
        elif aim.grabber is not None:
            aim.grabber(c)                   # drawn on the ants or the outline it grabs
        else:
            pointers.draw(c, x, y, aim.pointer if aim.pointer in pointers.POINTERS else "cross",
                          tip_size(self.session.tip))

    # -- modes --------------------------------------------------------------------------------
    @property
    def overlay(self) -> bool:
        """The menu bar (with the deck name) shows while Alt is held, after
        Alt is tapped until it is hidden again, and for as long as a menu
        from it is dropped. The status readout is the editor's own and
        shows whenever the editor is in front."""
        if self.mode != "editor":
            return False
        top = self.stack.front
        return (self.bar.alt_held and (top is self.editor or top.is_help)) \
            or (self.bar.visible and top is self.editor) \
            or any(layer.holds_bar for layer in self.stack)

    def bar_can_show(self) -> bool:
        """Can a tapped Alt leave the bar visible? Only over the editor
        itself, with no menu, box or box of help in front of it. The help
        pointer does not count: the keys are the editor's while it is out."""
        return self.mode == "editor" and self.stack.front is self.editor

    def alt_tapped(self) -> None:
        """Alt tapped (app/menubar.py) leaves the bar visible; tapped again,
        it hides the bar, and closes a menu dropped from it."""
        menu = self.stack.find(BarMenu)
        if menu is not None:
            menu.close()
        self.bar.visible = menu is None and not self.bar.visible and self.bar_can_show()

    def open_title_menu(self) -> None:
        if self.stack.find(TitleMenu) is None:
            self.editor.cancel_gestures()
            self.stack.push(TitleMenu(self.editor))

    def start_present(self, n: int) -> None:
        self.editor.cancel_gestures()
        for layer in list(self.stack):
            if layer is not self.editor and not layer.kept:    # a chooser kept open is there afterward
                layer.close()
        self.mode = "present"
        self.player = Player(self.session.deck, n, self.now)
        self.pointer_visible = False                # hidden until the mouse moves
        self.platform.set_backdrop(T.BLACK)         # presenting is the same in every mode
        # The show is always fullscreen. F11 toggles fullscreen during the
        # show, and the editor gets back the window it had (`stop_present`).
        self.fullscreen_before = self.platform.fullscreen
        if not self.platform.fullscreen:
            self.platform.set_fullscreen(True)

    def present_hint(self) -> None:
        """Something that works only in the editor happened while
        presenting: a key that present mode does not use, the wheel, or a
        drag. The hint line says PRESENTING and how to return to the editor,
        for PRESENT_HINT_MS, and then fades out."""
        self.present_hint_until = self.now + PRESENT_HINT_MS

    def stop_present(self) -> None:
        n = self.player.n
        self.mode = "editor"
        self.player = None
        self.platform.set_backdrop(self.bars_color())
        if self.platform.fullscreen != self.fullscreen_before:
            self.platform.set_fullscreen(self.fullscreen_before)
        self.session.go(n)
        self.slide_changed()

    def set_mode(self, mode: Optional[str] = None) -> None:
        """Put a mode (Dark or Light) in force: `mode`, or the one in the
        preferences; one the program does not know, or none, is Dark. The
        whole interface takes its colors, and so do the bars beside the
        picture. The untouched untitled deck of a launch has nothing in it,
        so it starts again on the new mode's paper; any other deck is the
        deck it was."""
        if mode is None:
            mode = self.platform.prefs().get("mode")
        T.use(mode if mode in T.MODES else T.DEFAULT_MODE)
        if self.mode != "present":
            self.platform.set_backdrop(self.bars_color())
        if not self.session.have_deck:
            self.session.start_new(T.PAPER, T.INK)

    def bars_color(self) -> Tuple[int, int, int]:
        """The color of the bars beside the picture while editing, where the
        window is not the picture's shape (at its sides, or above and below
        it): the one chosen in the preferences, the same in every mode, or
        else the mode's own gray (`T.BARS`)."""
        return self.bars if self.bars is not None else T.BARS

    def set_bars(self, color=None) -> None:
        """Put a color for the bars in force: `color` (red, green, blue), or
        with None the mode's own. Anything else (a damaged preference) is
        None. Presenting keeps its black bars."""
        ok = (isinstance(color, (list, tuple)) and len(color) == 3
              and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 255 for v in color))
        self.bars = tuple(color) if ok else None
        if self.mode != "present":
            self.platform.set_backdrop(self.bars_color())

    def toggle_fullscreen(self) -> None:
        self.platform.set_fullscreen(not self.platform.fullscreen)

    def slide_changed(self, visit: bool = True) -> None:
        """The current slide has just appeared: its GIFs start from the
        beginning. A visit also starts the blinks of the slide's edge
        shadows (`Editor.watch_off_slide`). An undo or a redo restarts the
        GIFs but is not a visit."""
        self.slide_shown_at = self.now
        if visit:
            self.slide_visits += 1

    # -- facts about the display ---------------------------------------------------------------
    def scale(self) -> int:
        return scaling.factor(*self.platform.display_size())

    def web_page(self, title: str) -> str:
        """The open deck as one web page that plays it (`deck_page`): the
        editor asks for it here, since playing a deck is present mode's."""
        return deck_page(self.session.deck, title)

    def scale_note(self) -> str:
        """The line at the foot of the title menu."""
        width, height = self.platform.display_size()
        return f"display {width}x{height}   scale {scaling.factor(width, height)}x"

    def picker_at(self) -> Tuple[int, int]:
        """Where pickers would like to open: at the pointer. They open as
        near there as they can without covering what they change
        (pickers/base.py)."""
        return self.pointer_pos if self.pointer_pos is not None else (W // 3, H // 4)

    # -- what is where (for the help pointer) -------------------------------------------------------
    def thing_at(self, x: int, y: int):
        """(help topic, title or None) of whatever is drawn at (x, y)."""
        for layer in reversed(list(self.stack)):
            if layer is self.editor or layer.is_help:
                continue
            for box, thing in layer.regions():
                if inside(box, x, y):
                    if isinstance(thing, Item):
                        return (thing.name or thing.help or "menu"), None
                    return thing, None
        return self.editor.thing_at(x, y)

    # -- time -------------------------------------------------------------------------------------
    def next_wake(self) -> Optional[int]:
        """Milliseconds until the picture next changes by itself, or None when
        nothing is animating (an idle program uses no processor time)."""
        player = self.player if self.mode == "present" else self.preview if self.previewing else None
        if player is not None:
            if player.animating():
                waits = [TRANSITION_FRAME_MS]
            else:
                waits = [LOOK_MS] if player.playing() else []
        else:
            waits = [w for w in (layer.next_wake(self.now) for layer in self.stack) if w is not None]
        if self.mode == "present" and self.now < self.present_hint_until:
            left = self.present_hint_until - self.now
            waits.append(TRANSITION_FRAME_MS if left <= PRESENT_HINT_FADE_MS else left - PRESENT_HINT_FADE_MS)
        if self.pointer_visible and self.pointer_may_hide():   # the pointer goes, having been still
            waits.append(max(1, self.pointer_moved_at + POINTER_IDLE_MS - self.now))
        return min(waits) if waits else None

    # -- for tests and the command line ------------------------------------------------------------
    def open_deck(self, deck: Deck, path: Optional[str] = None, slide: int = 0) -> None:
        self.session.load(deck, path)
        self.session.slide_no = slide
        self.slide_changed()


def present_card(c: Surface, keys=present.CARD_KEYS, *, frosted: bool) -> None:
    """The card of present mode's keys (`?` while presenting), in the middle
    of the screen, over the slide. Presenting is the same in every mode, so
    the card is always in Dark's colors. The exported page draws the card
    opaque (`deck_page`)."""
    w, close = present.CARD_W, present.CARD_CLOSE
    with T.using("dark"):
        h = help_box_size(present.CARD_TITLE, present.CARD_TEXT, keys, w, close=close)[0]
        help_box(c, (W - w) // 2, (H - h) // 2, present.CARD_TITLE, present.CARD_TEXT, keys, w, close=close,
                 frosted=frosted)


def present_hint_line(c: Surface):
    """The PRESENTING hint (`App.present_hint`), in Dark's colors, as the card."""
    with T.using("dark"):
        return hint_line(c, present.HINT_KEYS, frosted=False, lead=present.HINT_TITLE)


def faded(c: Surface, draw, alpha: float) -> None:
    """What `draw` draws on `c`, at `alpha` from 0 to 1. `draw` returns the
    box that it drew; its keyline, a pixel beyond the box, is included."""
    if alpha >= 1:
        draw(c)
        return
    top = c.copy()
    x, y, w, h = draw(top)
    for py in range(max(0, y - 1), min(H, y + h + 1)):
        for px in range(max(0, x - 1), min(W, x + w + 1)):
            c.put(px, py, pointers.blend(c.get(px, py), top.get(px, py)[:3], alpha))


def web_hint(c: Surface) -> None:
    """The line at the foot of an exported page for its first seconds,
    telling a first-time viewer the keys; in Dark's colors, as the card."""
    with T.using("dark"):
        hint_line(c, web.HINT_KEYS, frosted=False)    # drawn alone for the page: opaque (`drawn_alone`)


def drawn_alone(draw) -> Image:
    """What `draw` draws on a 320x180 canvas, alone: an RGBA picture, clear
    wherever it draws nothing. It is drawn twice, over black and over
    white; a pixel that differs is one it left alone (it draws nothing
    partly see-through)."""
    dark, light = Surface(color=(0, 0, 0)), Surface(color=(255, 255, 255))
    draw(dark)
    draw(light)
    out = bytearray(4 * W * H)
    on_dark, on_light = dark.to_bytes(), light.to_bytes()
    for i in range(W * H):
        rgb = on_dark[3 * i:3 * i + 3]
        if rgb == on_light[3 * i:3 * i + 3]:
            out[4 * i:4 * i + 4] = rgb + b"\xff"
    return Image(W, H, bytes(out))


def deck_page(deck: Deck, title: str) -> str:
    """The deck as one web page that plays it (File > Export > Deck as
    HTML): present mode in a browser, with its card of the keys and the
    opening hint drawn here, by the program, in the interface font."""
    card = drawn_alone(lambda c: present_card(c, web.CARD_KEYS, frosted=False))
    return web.page(deck, title, {"card": card, "hint": drawn_alone(web_hint)})
