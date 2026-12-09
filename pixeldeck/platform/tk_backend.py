"""The real window, through tkinter: the only module that imports it.

Fullscreen, the bars beside the picture gray (dark or light with the
mode, black while presenting), the system pointer hidden (Pixel Deck draws its own in
canvas pixels, and never off the screen). Each frame is loaded into a 320x180 photo image and copied
into a screen-sized one with Tk's own zoom, which replicates pixels exactly:
nearest neighbor, never interpolated. Only the rows and columns that changed
since the last frame are copied again.

What differs between the systems is asked of `windows.py` or `linux.py`
(pictures on the clipboard, a color from the screen, what to arrange before
the window is made); this module picks one of the two by the system it runs
on, and holds the few differences in what Tk itself reports (`alt_bits`).
"""

from __future__ import annotations

import base64
import importlib.util
import os
import platform as machine
import sys
import time
import tkinter as tk
import traceback
from typing import List, Optional, Tuple

from ..pixels import scale as scaling
from ..pixels.events import RELEASED, CloseRequested, FocusLost, Key, KeyUp, Leave, MouseDown, MouseMove, MouseUp, Wheel
from ..pixels.surface import H, W
from . import linux, windows
from .base import DiskFiles, Platform, config_folder

WINDOWS = sys.platform == "win32"
DESKTOP = windows if WINDOWS else linux

KEYSYMS = {
    "Escape": "Esc", "Return": "Enter", "KP_Enter": "Enter", "Tab": "Tab", "ISO_Left_Tab": "Tab",
    "BackSpace": "Backspace", "Delete": "Del", "KP_Delete": "Del", "Up": "Up", "Down": "Down",
    "Left": "Left", "Right": "Right", "Prior": "PgUp", "Next": "PgDn", "Home": "Home", "End": "End",
    "KP_Prior": "PgUp", "KP_Next": "PgDn", "KP_Up": "Up", "KP_Down": "Down", "KP_Left": "Left",
    "KP_Right": "Right", "KP_Home": "Home", "KP_End": "End", "space": "Space", "Insert": "Insert",
    "Alt_L": "Alt", "Alt_R": "Alt", "Meta_L": "Alt", "Meta_R": "Alt", "ISO_Level3_Shift": "Alt",
    "Shift_L": "Shift", "Shift_R": "Shift", "Control_L": "Ctrl", "Control_R": "Ctrl",
}
KEYSYMS.update({f"F{n}": f"F{n}" for n in range(1, 13)})


# Tk's bits for the keys held in an event's `state`.
SHIFT_BIT, CTRL_BIT = 0x1, 0x4
WHEEL_NOTCH = 120          # what `<MouseWheel>` reports for one notch of a wheel
BUTTON_MASK = 0x1f00       # the bits of an event's state for mouse buttons 1 to 5, held down


def alt_bits(on_windows: bool = WINDOWS) -> Tuple[int, ...]:
    """The bits of an event's `state` that mean Alt is held. On X it is
    Mod1 (0x8), or the bit Tk gives Alt itself; on Windows 0x8 is Num Lock,
    which is on most of the time, and only Tk's own bit is Alt."""
    return (0x20000,) if on_windows else (0x8, 0x20000)


ALT_BITS = alt_bits()
# With Ctrl held a key may type a control code, or nothing: it is named by
# its key then. The numeric keypad's + and - are the same keys.
CTRL_KEYS = {"question": "?", "plus": "+", "minus": "-", "equal": "=", "bracketleft": "[", "bracketright": "]",
             "braceleft": "{", "braceright": "}", "KP_Add": "+", "KP_Subtract": "-",
             "semicolon": ";", "colon": ":", "apostrophe": "'", "quotedbl": '"'}


def key_from(keysym: str, char: str, state: int, on_windows: bool = WINDOWS) -> Optional[Key]:
    """A Tk key event as a Pixel Deck key: named by the character it types."""
    mods = set(mouse_mods(state))
    if any(state & bit for bit in alt_bits(on_windows)):
        mods.add("alt")
    if keysym in KEYSYMS:
        return Key(KEYSYMS[keysym], frozenset(mods))
    if char and len(char) == 1 and ord(char) >= 32 and ord(char) != 127 and not 0xD800 <= ord(char) <= 0xDFFF:
        # (half of a character beyond the first 65536, as Windows can send an emoji: not typed)
        if on_windows and {"ctrl", "alt"} <= mods:
            mods -= {"ctrl", "alt"}            # AltGr, which Windows reports as Ctrl and Alt: it typed this character
        return Key(char, frozenset(mods))
    if len(keysym) == 1:                       # Ctrl+letter types a control code
        return Key(keysym.lower() if "ctrl" in mods else keysym, frozenset(mods))
    if keysym in CTRL_KEYS:
        return Key(CTRL_KEYS[keysym], frozenset(mods))
    return None


def mouse_mods(state: int) -> frozenset:
    """Shift and Ctrl held during a Tk mouse event: Shift constrains a drag
    and Ctrl frees a bitmap's resize."""
    return frozenset(m for m, bit in (("shift", SHIFT_BIT), ("ctrl", CTRL_BIT)) if state & bit)


FINE_BELOW_MS = 50         # waits shorter than this hold Windows' 1 ms timer (`time_finely`)


def ppm(rgb: bytes, w: int = W, h: int = H) -> bytes:
    return b"P6 %d %d 255\n" % (w, h) + rgb


def same_start(a: bytes, b: bytes) -> int:
    """How many bytes a and b (of one length, not equal) begin with alike:
    found by halving, each comparison of slices at C speed."""
    lo, hi = 0, len(a) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if a[:mid] == b[:mid]:
            lo = mid
        else:
            hi = mid - 1
    return lo


def changed_box(a: Optional[bytes], b: bytes) -> Optional[Tuple[int, int, int, int]]:
    """(x0, y0, x1, y1) of the pixels that differ, or None if none do."""
    if a is None:
        return (0, 0, W, H)
    if a == b:
        return None
    stride = 3 * W
    rows = [y for y in range(H) if a[y * stride:(y + 1) * stride] != b[y * stride:(y + 1) * stride]]
    y0, y1 = rows[0], rows[-1] + 1
    x0, x1 = W, 0
    for y in rows:
        ra, rb = a[y * stride:(y + 1) * stride], b[y * stride:(y + 1) * stride]
        i = same_start(ra, rb)                       # the first byte that differs
        j = stride - 1 - same_start(ra[::-1], rb[::-1])   # the last
        x0, x1 = min(x0, i // 3), max(x1, j // 3 + 1)
    return (x0, y0, x1, y1)


ICONS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "icons")


def window_icons(root) -> list:
    """The window's icon, for its title bar, the taskbar and the window
    switcher: the 16, 32 and 48 pixel drawings, the window manager taking
    the size it needs. Kept by the caller, since Tk drops an image nobody
    holds. Nothing, if this Tk cannot read PNG (before 8.6)."""
    images = []
    try:
        for size in (48, 32, 16):
            with open(os.path.join(ICONS, f"pixeldeck-{size}.png"), "rb") as fp:
                images.append(tk.PhotoImage(master=root, data=base64.b64encode(fp.read()).decode("ascii")))
        root.iconphoto(True, *images)
    except (OSError, tk.TclError):
        return []
    return images


class TkPlatform(DiskFiles, Platform):
    def __init__(self, fullscreen: bool = True, hidden: bool = False):
        DiskFiles.__init__(self)
        DESKTOP.prepare()                    # before any window: on Windows, no stretching by the display scaling
        self.root = tk.Tk(className="pixeldeck")      # its window class, Pixeldeck: the menu entry names it
        self.root.title("Pixel Deck")
        self.icons = window_icons(self.root)
        self.root.configure(bg="black", cursor="none")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        if hidden:
            self.root.withdraw()
        self.fullscreen = fullscreen
        self.screen = (self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        k = max(1, scaling.factor(*self.screen) // 2)
        self.window = (W * k, H * k)
        self.size = self.screen if fullscreen else self.window
        self.small = tk.PhotoImage(width=W, height=H)
        self.big = tk.PhotoImage(width=self.size[0], height=self.size[1])
        # A canvas and not a label: when the picture changes, a label draws
        # all of itself again, the whole screen for a pointer moved by a
        # pixel; a canvas draws again only the area that changed (4.5 times
        # quicker at 4K on a Windows machine without graphics acceleration).
        self.view = tk.Canvas(self.root, bg="black", bd=0, highlightthickness=0, cursor="none",
                              takefocus=0)
        self.picture = self.view.create_image(0, 0, image=self.big, anchor="nw")
        self.view.pack(fill="both", expand=True)
        self.root.geometry(f"{self.size[0]}x{self.size[1]}")
        self.root.minsize(W, H)              # at least one screen pixel for each canvas pixel
        self.hidden = hidden                 # fullscreen comes once the window is shown: see take_focus
        self.app = None
        self.last: Optional[bytes] = None
        self.start = time.monotonic()
        self.pending = None
        self.closing = False
        self.down: dict = {}        # keycode -> the name its press was sent with (`on_key`)
        self.key_up: dict = {}      # keycode -> (the pending release, its timestamp), until it settles
        self.wheel = 0              # what the wheel has turned short of a whole notch (`on_wheel`)
        self.fine = False           # Windows' 1 ms timer held, while animating (`time_finely`)
        self.frame: Optional[int] = None    # the outermost window, once shown, with its taskbar pin set
        self.outside = False        # the pointer is in the bars of a window, and the system pointer shows

    # -- Platform ------------------------------------------------------------------------
    def display_size(self):
        return self.size

    def set_fullscreen(self, on: bool) -> None:
        self.fullscreen = on
        if on and self.outside:
            self.show_system_pointer(False)
        self.root.attributes("-fullscreen", on)
        if not on:
            self.root.geometry(f"{self.window[0]}x{self.window[1]}")
        self.resize(self.screen if on else self.window)

    def set_backdrop(self, color) -> None:
        # The enlarged picture is a photo image the size of the window, with
        # nothing in it beside the picture: the canvas's color shows there.
        hexed = "#%02x%02x%02x" % tuple(color[:3])
        self.root.configure(bg=hexed)
        self.view.configure(bg=hexed)

    def quit(self) -> None:
        self.closing = True
        self.time_finely(False)
        DESKTOP.clear_relaunch(self.frame)
        self.root.after(0, self.root.destroy)

    def on_close(self) -> None:
        if self.app is not None:
            self.send(CloseRequested())
        else:
            self.quit()

    # -- the system clipboard ------------------------------------------------------------
    # tkinter's clipboard holds text only, so pictures go the system's own
    # way (`windows.py`, `linux.py`). Text needs neither.
    def put_clipboard_text(self, text: str) -> None:
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except tk.TclError:
            pass

    def get_clipboard_text(self) -> Optional[str]:
        try:
            return self.root.clipboard_get()
        except tk.TclError:              # nothing there, or not text
            return None

    def window_handle(self) -> Optional[int]:
        """The window as the system knows it: Windows gives its clipboard
        only to a program that names a window of its own."""
        try:
            return self.root.winfo_id()
        except tk.TclError:
            return None

    def put_clipboard_image(self, png: bytes) -> None:
        if not DESKTOP.put_image(png, self.window_handle()):
            # No way to hand the picture over. The clipboard is still taken
            # over, so that text copied earlier does not win over what was
            # copied here just now.
            try:
                self.root.clipboard_clear()
            except tk.TclError:
                pass

    def get_clipboard_image(self) -> Optional[bytes]:
        return DESKTOP.get_image(self.window_handle())

    # -- a color from the screen ---------------------------------------------------------
    def now(self) -> int:
        return int((time.monotonic() - self.start) * 1000)

    def run(self, app) -> None:
        self.app = app
        r = self.root
        r.bind("<KeyPress>", self.on_key)
        r.bind("<KeyRelease>", self.on_key_up)
        r.bind("<Motion>", self.on_motion)
        r.bind("<ButtonPress>", self.on_button)
        r.bind("<ButtonRelease>", self.on_release)
        r.bind("<MouseWheel>", self.on_wheel)
        r.bind("<Leave>", lambda e: self.send(Leave()))
        r.bind("<FocusOut>", self.on_focus_out)
        r.bind("<Configure>", self.on_configure)
        r.report_callback_exception = self.on_error
        self.redraw()
        if not self.hidden:
            r.after(0, self.take_focus)
        r.mainloop()

    def on_error(self, kind, value, tb) -> None:
        """An error in a key or mouse event, or a timer: logged and said in
        the program (App.report), which carries on."""
        text = "".join(traceback.format_exception(kind, value, tb))
        try:
            self.app.report(text)
            self.redraw()
        except Exception:
            if sys.stderr is not None:
                print(text, file=sys.stderr)

    def take_focus(self) -> None:
        """Fullscreen only once the window is on the screen, then raised and
        given the keyboard. Under XWayland (GNOME on Wayland), fullscreen set
        before the window first shows, and GNOME's guard against windows
        taking focus unasked, could leave a freshly started Pixel Deck drawn
        on top but deaf to the keyboard and mouse until Alt or Esc was
        pressed a few times."""
        r = self.root
        try:
            r.wait_visibility()
            if self.fullscreen:
                r.attributes("-fullscreen", True)
            r.lift()
            r.focus_force()
            # Only now: on Windows, Tk makes the outermost frame when the window is first shown.
            frame = int(r.wm_frame(), 16)
            if DESKTOP.set_relaunch(frame, sys.executable):
                self.frame = frame
        except (tk.TclError, ValueError):    # closed before it showed, or no frame reported
            pass

    def on_focus_out(self, e) -> None:
        """The releases of the keys held would go missing, Space's and
        Alt's among them: the preview ends, and the menu bar is hidden."""
        for code in list(self.key_up):
            self.root.after_cancel(self.key_up.pop(code)[0])
        self.down.clear()
        self.send(KeyUp("Space"))
        self.send(FocusLost())

    def canvas_xy(self, e) -> Tuple[int, int]:
        """Where a mouse event is, in canvas pixels, never off the screen:
        a position in the bars is held at the canvas's edge. While the
        pointer is held at the edge (`holds_at_edge`), the hidden system
        pointer is moved back there too, where the system allows it (X11
        does; Wayland ignores it), so that moving back answers at once."""
        x, y = scaling.to_canvas(e.x, e.y, *self.size)
        cx, cy = scaling.onto_canvas(e.x, e.y, *self.size)
        if (cx, cy) != (x, y) and e.type in (tk.EventType.Motion, tk.EventType.ButtonPress) \
                and self.holds_at_edge(e):
            self.warp_to(cx, cy, e.state)
        return cx, cy

    def in_bars(self, e) -> bool:
        """Is the mouse event outside the canvas, in the bars or past the window?"""
        return scaling.to_canvas(e.x, e.y, *self.size) != scaling.onto_canvas(e.x, e.y, *self.size)

    def holds_at_edge(self, e) -> bool:
        """Is the pointer held at the edge of the canvas when it moves into
        the bars? Always in fullscreen, and in a window while a mouse button
        is held down or pressed, so that a drag cannot end off the slide.
        Otherwise the pointer leaves the window freely (`on_motion`)."""
        return self.fullscreen or e.type == tk.EventType.ButtonPress or bool(e.state & BUTTON_MASK)

    def on_motion(self, e) -> None:
        """The mouse moved. In a window with no mouse button held down, the
        pointer crosses the bars freely: Pixel Deck's own pointer is hidden
        there (`Leave`), and the system pointer shows instead."""
        if self.in_bars(e) and not self.holds_at_edge(e):
            if not self.outside:
                self.show_system_pointer(True)
                self.send(Leave())
            return
        if self.outside:
            self.show_system_pointer(False)
        self.send(MouseMove(*self.canvas_xy(e), mouse_mods(e.state)))

    def show_system_pointer(self, on: bool) -> None:
        """Show the system pointer (in the bars of a window) or hide it (over
        the canvas, where Pixel Deck draws its own pointer)."""
        self.outside = on
        cursor = "" if on else "none"
        self.root.configure(cursor=cursor)
        self.view.configure(cursor=cursor)

    def move_pointer(self, cx: int, cy: int) -> None:
        self.warp_to(cx, cy, 0)

    def warp_to(self, cx: int, cy: int, state: int) -> None:
        wx, wy = scaling.window_xy(cx, cy, *self.size)
        try:                                   # queued, with the keys held, so a Shift drag stays constrained
            self.root.event_generate("<Motion>", warp=True, x=wx, y=wy, state=state, when="tail")
        except tk.TclError:
            pass

    def send(self, ev) -> None:
        if self.closing:
            return
        self.app.tick(self.now())
        self.app.handle(ev)
        self.redraw()

    # The releases of the keys in RELEASED. X11, unless a program asks it
    # not to (Tk does not), repeats a held key as a release and a press
    # carrying the same timestamp, sent together. A release counts once the
    # events waiting have been handled with no such press among them (as
    # SDL tells them). Each key is known by its keycode, the key itself, so
    # its release has the name its press had, though Shift or Ctrl was let
    # go first (Shift+= types +, its release alone would type =).
    #
    # Every key ends here ("break"): Tk's own bindings for all windows never
    # see one. On Windows those hand Alt, Alt with a letter and F10 to the
    # system, which then waits for a key for the window's own menu (and
    # sounds a bell for a letter that menu does not have); everywhere, they
    # would move the focus on Tab.
    def on_key(self, e) -> str:
        k = key_from(e.keysym, e.char, e.state)
        if k is None:
            return "break"
        pending = self.key_up.get(e.keycode)
        if pending is not None and pending[1] == e.time:
            self.root.after_cancel(self.key_up.pop(e.keycode)[0])    # still held: that release was a repeat
            k = Key(self.down.get(e.keycode, k.key), k.mods)
        elif k.key in RELEASED:
            if pending is not None:                                  # let go and pressed again at once
                self.root.after_cancel(self.key_up.pop(e.keycode)[0])
                self.let_go(e.keycode)
            self.down[e.keycode] = k.key
        self.send(k)
        return "break"

    def on_key_up(self, e) -> str:
        k = key_from(e.keysym, e.char, e.state)
        if k is not None and k.key in ("Alt", "Shift", "Ctrl"):
            self.send(KeyUp(k.key))
        elif e.keycode in self.down:
            pending = self.key_up.pop(e.keycode, None)
            if pending is not None:
                self.root.after_cancel(pending[0])
            self.key_up[e.keycode] = (self.root.after_idle(lambda: self.let_go(e.keycode)), e.time)
        return "break"

    def let_go(self, keycode: int) -> None:
        self.key_up.pop(keycode, None)
        name = self.down.pop(keycode, None)
        if name is not None:
            self.send(KeyUp(name))

    def on_wheel(self, e) -> None:
        """A wheel reports 120 a notch, and each notch is a step. A touchpad
        reports many small amounts: they add up to a step, so that two
        fingers scroll as far as a wheel would and not twenty times as far."""
        if e.delta == 0:
            return
        if (self.wheel > 0) != (e.delta > 0):
            self.wheel = 0                       # turned the other way: what was left over is dropped
        self.wheel += e.delta
        steps = int(self.wheel / WHEEL_NOTCH)    # toward zero
        self.wheel -= steps * WHEEL_NOTCH
        for _ in range(abs(steps)):
            self.send(Wheel(*self.canvas_xy(e), -1 if steps > 0 else 1))

    def on_button(self, e) -> None:
        if e.num in (4, 5):
            self.send(Wheel(*self.canvas_xy(e), -1 if e.num == 4 else 1))
        elif e.num in (1, 3):
            if self.outside:                   # a press in the bars of a window: held at the edge from now on
                self.show_system_pointer(False)
            self.send(MouseDown(*self.canvas_xy(e), e.num, mouse_mods(e.state)))

    def on_release(self, e) -> None:
        if e.num in (1, 3):
            self.send(MouseUp(*self.canvas_xy(e), e.num))

    def on_configure(self, e) -> None:
        if e.widget is self.root and (e.width, e.height) != self.size and e.width > 1:
            self.resize((e.width, e.height))

    def resize(self, size) -> None:
        self.size = size
        self.big = tk.PhotoImage(width=size[0], height=size[1])
        self.view.itemconfigure(self.picture, image=self.big)
        self.last = None
        self.redraw()

    def redraw(self) -> None:
        if self.closing or self.app is None:
            return
        self.show(self.app.step(self.now()).to_bytes())
        if self.pending is not None:
            self.root.after_cancel(self.pending)
            self.pending = None
        wait = self.app.next_wake()
        self.time_finely(wait is not None and wait < FINE_BELOW_MS)
        if wait is not None:
            self.pending = self.root.after(max(1, wait), self.redraw)

    def time_finely(self, on: bool) -> None:
        """Windows rounds a timer up to its own tick, about 15.6 ms: a
        transition's 16 ms frames come at 16 or 31, and a GIF's 20 ms look
        at 31. While something animates that fast, its 1 ms timer is held;
        otherwise it is given back, so an idle program costs the system
        nothing. Linux needs neither."""
        if WINDOWS and on != self.fine:
            windows.fine_timer(on)
            self.fine = on

    def show(self, rgb: bytes) -> None:
        """Put a frame on screen, re-scaling only the area that changed."""
        box = changed_box(self.last, rgb)
        self.last = rgb
        if box is None:
            return
        k = scaling.placement(*self.size)[0]
        # Only the area that changed goes into the small picture. A window
        # smaller than the canvas shows only part of that area, because Tk
        # refuses a negative position (`scaling.shown_area`).
        shown = scaling.shown_area(box, *self.size)
        if shown is None:
            return
        x0, y0, x1, y1, to_x, to_y = shown
        area = b"".join(rgb[3 * (y * W + x0):3 * (y * W + x1)] for y in range(y0, y1))
        self.small.tk.call(self.small, "put", ppm(area, x1 - x0, y1 - y0), "-format", "ppm", "-to", x0, y0)
        self.big.tk.call(self.big, "copy", self.small, "-from", x0, y0, x1, y1,
                         "-to", to_x, to_y, "-zoom", k, k)


# -- python3 -m pixeldeck --diagnose ----------------------------------------------------------
DIAGNOSE_FILE = "pixeldeck-diagnose.txt"
TIMER_TICKS = 60


def facts(root, granted: str) -> List[str]:
    """What this machine gives the program, a line each. `granted`: what
    the system answered when asked not to stretch the window."""
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    k = scaling.factor(sw, sh)
    pillow = "installed" if importlib.util.find_spec("PIL") else "not installed (JPEG import reports this)"
    return [
        "Pixel Deck --diagnose",
        f"python      {sys.version.split()[0]} ({machine.architecture()[0]}) {sys.executable}",
        f"system      {machine.platform()}  [{sys.platform}]",
        f"tk          {root.tk.call('info', 'patchlevel')}  {root.tk.call('tk', 'windowingsystem')}",
        f"session     {os.environ.get('XDG_SESSION_TYPE', '-')}  wayland={'yes' if os.environ.get('WAYLAND_DISPLAY') else 'no'}",
        f"scaling     asked of the system: {granted}",
        f"screen      {sw}x{sh}  enlargement {k}x  ({W * k}x{H * k})",
        f"tk scaling  {float(root.tk.call('tk', 'scaling')):.4f}  ({root.winfo_fpixels('1i'):.1f} pixels per inch)",
        f"alt bits    {', '.join(hex(b) for b in ALT_BITS)}",
        f"config      {config_folder()}",
        f"clipboard   {DESKTOP.clipboard_route()}",
        f"pillow      {pillow}",
        f"console     {'yes' if sys.stderr is not None else 'no (started without one)'}",
    ]


def diagnose() -> int:
    """`pixeldeck --diagnose`: a plain window that lists what the machine
    reports (versions, the screen and its scaling, where the settings are
    kept, how pictures reach the clipboard, how evenly timers tick, how
    long a frame takes to reach the screen), then every key pressed and
    every turn of the wheel as Tk reports it and as Pixel Deck reads it.
    All of it is also written to a file in the home folder, to send on."""
    granted = DESKTOP.prepare()
    root = tk.Tk()
    root.title("Pixel Deck: diagnose")
    path = os.path.join(os.path.expanduser("~"), DIAGNOSE_FILE)
    lines: List[str] = []
    text = tk.Text(root, width=110, height=34, font="TkFixedFont", takefocus=0)
    bar = tk.Frame(root)

    def say(line: str) -> None:
        lines.append(line)
        if sys.stdout is not None:
            print(line, flush=True)
        text.configure(state="normal")
        text.insert("end", line + "\n")
        text.configure(state="disabled")
        text.see("end")

    def save() -> None:
        try:
            with open(path, "w", encoding="utf-8") as fp:
                fp.write("\n".join(lines) + "\n")
        except OSError:
            pass

    def copy() -> None:
        root.clipboard_clear()
        root.clipboard_append("\n".join(lines) + "\n")

    def close() -> None:
        save()
        root.destroy()

    tk.Button(bar, text="Copy all", command=copy, takefocus=0).pack(side="left", padx=4, pady=4)
    tk.Button(bar, text="Save and close", command=close, takefocus=0).pack(side="left", padx=4, pady=4)
    tk.Label(bar, text=f"Press keys and scroll the mouse wheel. The results are saved to {path}. The file "
                       "includes the names of your folders, so review it before you send it.").pack(side="left", padx=8)
    bar.pack(fill="x")
    text.pack(fill="both", expand=True)
    root.protocol("WM_DELETE_WINDOW", close)
    for line in facts(root, granted):
        say(line)

    # How long a whole frame takes to reach a screen-sized picture.
    k = scaling.factor(root.winfo_screenwidth(), root.winfo_screenheight())
    small, big = tk.PhotoImage(width=W, height=H), tk.PhotoImage(width=W * k, height=H * k)
    frame = bytes(range(256)) * ((3 * W * H) // 256 + 1)
    took = []
    for n in range(4):
        began = time.perf_counter()
        small.tk.call(small, "put", ppm(frame[n:n + 3 * W * H]), "-format", "ppm", "-to", 0, 0)
        big.tk.call(big, "copy", small, "-from", 0, 0, W, H, "-to", 0, 0, "-zoom", k, k)
        took.append((time.perf_counter() - began) * 1000)
    say(f"frame       a whole frame enlarged {k}x: " + ", ".join(f"{t:.1f}" for t in took) + " ms")

    def key(kind: str, e) -> str:
        got = key_from(e.keysym, e.char, e.state)
        say(f"{kind:8}keysym={e.keysym} keycode={e.keycode} state={e.state:#x} char={e.char!r} -> "
            f"{'nothing' if got is None else got.key + ''.join(' +' + m for m in sorted(got.mods))}")
        return "break"

    def listen() -> None:
        say("Timers done. Now press keys and scroll the mouse wheel:")
        root.bind("<KeyPress>", lambda e: key("press", e))
        root.bind("<KeyRelease>", lambda e: key("release", e))
        root.bind("<MouseWheel>", lambda e: say(f"wheel   delta={e.delta} state={e.state:#x}"))
        root.bind("<ButtonPress>", lambda e: say(f"button  {e.num} state={e.state:#x}") if e.widget is text else None)
        root.focus_force()
        save()

    def timers(label: str, then) -> None:
        """Ask for a 1 ms timer TIMER_TICKS times over and say how far
        apart the ticks really came."""
        at = [time.perf_counter()]

        def tick() -> None:
            at.append(time.perf_counter())
            if len(at) <= TIMER_TICKS:
                root.after(1, tick)
                return
            gaps = sorted((b - a) * 1000 for a, b in zip(at, at[1:]))
            say(f"timers      {label}: 1 ms asked for; median {gaps[len(gaps) // 2]:.2f} ms, longest {gaps[-1]:.2f} ms")
            then()

        root.after(1, tick)

    def fine() -> None:
        if WINDOWS and windows.fine_timer(True):
            timers("with the 1 ms system timer", lambda: (windows.fine_timer(False), listen()))
        else:
            listen()

    timers("as the system is", fine)
    root.mainloop()
    return 0
