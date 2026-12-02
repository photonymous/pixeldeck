"""Editing a GIF's frames on the slide (specification, section 9.1).

Frames are to a GIF what slides are to a deck. A GIF is edited where it is:
it stops on the frame that was showing, is shown pixel for pixel and
upright, and the Pencil and the Floodfill tool draw in that frame. A small bar
hangs just outside it, the *frame bar*:

    ◄  2/4  ►   (clock)   ▶   +   (onion)

previous and next frame, the frame list, this frame's time, play and stop,
a copy of this frame after it, and the onion skin: the frame before (tinted
red) and the frame after (tinted blue) shown faintly under the one being
drawn in. `,` `.` `/` `Space` and `K` do the same from the keys, and Object >
Frames has every frame action. `Esc` ends the editing. Nothing is accepted
or abandoned: every stroke and every change to the frames is one undo step.

The frame being drawn in is the session's working object (a `GifFrame`,
doc/objects/frame.py), so this is the editing in place a bitmap already
has (tools/pencil.py), with a frame number added.
"""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache
from typing import Dict, Optional, Tuple

from ..doc.objects.frame import GifFrame
from ..doc.objects.gif import MAX_MS, MIN_MS
from ..doc.objects.rotatable import BACKDROPS
from ..edit import frames
from ..pixels.events import LEFT, RIGHT
from ..pixels.geom import Box, clamp, inside
from ..pixels.surface import H, W, Image, Raster, Surface
from ..ui import theme as T
from ..ui.widgets import HELP, text_w
from .actions import ACTIONS
from .aim import Aim
from .dialogs.prompt import Prompt
from .dialogs.slides import FrameList
from .editing import PictureEditing
from .pickers.base import previewing

NOTE = "EDITING GIF"
NOTE_KEYS = [("Esc", "done")]
KEYS_HINT = [(",.", "frame"), ("/", "time"), ("Space", "preview"), ("Esc", "done"), HELP]

# The frame bar's parts, left to right: what each does, as the action
# behind it (whose help topic explains it), and what the hint line says
# while the pointer rests on it.
PARTS = ("previous", "count", "next", "time", "play", "add", "onion")
PART_ACTION = {"previous": "frame.previous", "count": "frame.list", "next": "frame.next", "time": "frame.time",
               "play": "frame.play", "add": "frame.add", "onion": "frame.onion"}
PART_HINT = {"previous": "previous frame", "count": "frame list", "next": "next frame", "time": "frame time",
             "play": "play", "add": "add a frame", "onion": "onion skin"}
LINE_AFTER = ("next", "time", "play", "add")     # the parts a line follows on the bar
# The onion skin: the frame before and the frame after, each tinted toward
# its color by half and drawn this see-through (of 255) under the frame.
ONION_BEFORE, ONION_AFTER = (255, 40, 40), (40, 110, 255)
ONION_ALPHA = 96
ICON_W = 11              # the width of a part that holds one small picture
BAR_H = 11
GAP = 2                  # between the GIF's box and the bar


class GifEditing(PictureEditing):
    """A GIF whose frames are edited in place (editor/editing.py), as a
    bitmap being drawn in is a `Sketching`. It says EDITING GIF, not EDITING
    1:1, and has the frame bar."""

    note_help = "region.gif_note"

    def __init__(self, ed, obj, frame: int, restore_tool: Optional[str]):
        super().__init__(ed, obj)
        self.frame = frame
        self.playing = False
        self.restore_tool = restore_tool     # the tool to go back to when the editing ends
        self.frame_bar = FrameBar(self)
        ed.session.begin_working(obj, self.to_working, self.to_kept)

    # -- the working object ------------------------------------------------------------------
    def to_working(self, kept) -> GifFrame:
        return GifFrame.of(kept, self.frame, self.playing)

    @staticmethod
    def to_kept(working: GifFrame, origin):
        return working.kept()

    @property
    def session(self):
        return self.ed.session

    @property
    def working(self) -> GifFrame:
        return self.session.working

    def gif(self):
        """The GIF as it is now, this frame's strokes included."""
        return self.working.whole_gif()

    def count(self) -> int:
        return self.working.frame_count()

    # -- what Sketching does -------------------------------------------------------------------
    def stroke(self) -> None:
        """The stroke being previewed is done: one undo step. The frame is
        then shown afresh from the GIF as kept, so that after a wall of a
        stretched GIF is dragged it is where it will be from now on."""
        self.session.finish_preview({self.id})
        self.session.rework()

    def finish(self) -> None:
        """The editing ends: the GIF is shown as it is placed again, and the
        tool it was edited with gives way to the one there was before."""
        self.session.end_working()
        if self.restore_tool and self.ed.tool.draws_in_bitmaps:
            self.session.tool = self.restore_tool

    def after_history(self) -> None:
        """After undo or redo: the frame shown is one the GIF still has."""
        w = self.working
        if w is not None:
            self.frame = w.frame

    # -- what the editor asks of what is edited in place -------------------------------------------
    def note(self):
        return NOTE

    def boxes(self):
        return [self.bar()[0]]

    def regions(self):
        return [(box, PART_ACTION[name]) for name, box in self.bar()[1].items()]

    def aim(self, x, y):
        return Aim("arrow") if self.frame_bar.part_at(x, y) is not None else None

    def mouse_down(self, ev, sx, sy, on_bar):
        """A press on the frame bar is the bar's (a left click does what the
        part does), and no further."""
        if ev.button not in (LEFT, RIGHT) or self.frame_bar.part_at(ev.x, ev.y) is None:
            return False
        if ev.button == LEFT:
            self.frame_bar.click(self.frame_bar.part_at(ev.x, ev.y))
        return True

    def own_key(self, ev):
        """`?` gives the help pointer: the frame bar and the note can be clicked."""
        if not ev.mods and ev.key == "?":
            self.ed.help.pointer()
            return True
        return False

    def marks(self, c):
        self.frame_bar.draw(c, self.ed.app.editor_pointer())

    def resume_state(self):
        return {**super().resume_state(), "frame": self.working.frame}

    # -- going through the frames ---------------------------------------------------------------
    def show(self) -> None:
        self.session.rework()

    def go(self, n: int) -> None:
        self.playing = False
        self.frame = n % self.count()
        self.show()

    def step(self, d: int) -> None:
        self.go(self.working.frame + d if not self.playing else self.shown_frame() + d)

    def shown_frame(self) -> int:
        """The frame on the slide: while it plays, the one playing."""
        w = self.working
        return w.frame_at(self.ed.elapsed())

    def toggle_play(self) -> None:
        """Play the GIF in place, as the slide plays it; again, and it
        stops on the frame showing."""
        if self.playing:
            self.frame = self.shown_frame()
            self.playing = False
        else:
            self.playing = True
        self.show()

    def stop(self) -> None:
        if self.playing:
            self.toggle_play()

    # -- the onion skin ---------------------------------------------------------------------------
    def onion(self) -> Optional[Raster]:
        """The frame before and the frame after the one drawn in, faint and
        tinted, at its place: what goes just beneath it while the onion
        skin is on (`Editor.onion`). None while the GIF plays, and for a
        GIF of one frame. They do not go round: the first frame has no
        frame before it."""
        w = self.working
        if not self.ed.onion or w is None or w.playing:
            return None
        cels = w.gif.frames().cels
        n = w.frame
        before = cels[n - 1] if n > 0 else None
        after = cels[n + 1] if n + 1 < len(cels) else None
        if before is None and after is None:
            return None
        gx, gy, gw, gh = w.gif_box()
        return onion_raster(before, after, gw, gh, gx, gy)

    # -- changing the frames ----------------------------------------------------------------------
    def deck_with(self, gif, frame: int):
        """The deck with the GIF changed to `gif`, frame `frame` showing."""
        s = self.session
        return s.base.with_slide(s.slide_no, s.current.replace_obj(GifFrame.of(gif, frame)))

    def change(self, gif, frame: int) -> None:
        """Keep `gif` as one undo step, with frame `frame` showing."""
        self.stop()
        self.frame = frame
        self.session.commit(self.deck_with(gif, frame), {self.id})

    def add(self, n: Optional[int] = None) -> int:
        """A copy of frame n (the one showing), after it; it is shown."""
        self.stop()
        n = self.working.frame if n is None else n
        self.change(frames.copied(self.gif(), n), n + 1)
        return n + 1

    def remove(self, n: Optional[int] = None) -> int:
        """Frame n (the one showing) goes; a GIF keeps at least one."""
        self.stop()
        g = self.gif()
        n = self.working.frame if n is None else n
        new = frames.removed(g, n)
        if new is not None:
            self.change(new, min(n, len(g.frames().cels) - 2))
        return self.frame if new is not None else n

    def move(self, step: int, n: Optional[int] = None) -> int:
        """Frame n (the one showing) one place earlier (-1) or later (+1); it
        stays the frame shown."""
        self.stop()
        n = self.working.frame if n is None else n
        new = frames.swapped(self.gif(), n, n + step)
        if new is None:
            return n
        self.change(new, n + step)
        return n + step

    def toggle_hold(self) -> None:
        """Object > Frames > Hold on this frame: the GIF holds the frame
        showing, wherever it is shown; chosen on the frame it holds, it
        plays again. One undo step."""
        self.stop()
        n = self.working.frame
        self.change(frames.hold_toggled(self.gif(), n), n)

    def holding(self) -> bool:
        """Is the frame showing the one the GIF holds?"""
        w = self.working
        return w is not None and not self.playing and w.gif.held() == w.frame

    def timed(self, ms: int, n: Optional[int]):
        """The GIF with frame n's time (every frame's, for None) set to ms."""
        return frames.timed(self.gif(), ms, n)

    def time_prompt(self, n: Optional[int] = None, every: bool = False) -> None:
        """A one-line box for frame n's time (the one showing), or for every
        frame's, in milliseconds. The readout follows as it is typed."""
        self.stop()
        n = self.working.frame if n is None else n
        which = None if every else n
        start = self.gif().times()[n]
        title = "EVERY FRAME'S TIME, MS" if every else f"FRAME {n + 1} TIME, MS"

        def deck_for(text):
            ms = typed_ms(text)
            return self.deck_with(self.timed(ms, which) if ms is not None else self.gif(), self.frame)

        def kept(text):
            self.frame = self.working.frame

        apply, done, cancel = previewing(self.session, deck_for, kept)
        self.ed.app.stack.push(Prompt(self.ed, title, str(start), apply, done, cancel,
                                      digits=True, help_name="frame.time"))

    # -- the frame bar ------------------------------------------------------------------------------
    def bar(self) -> Tuple[Box, Dict[str, Box]]:
        """(box, {part: box}) of the frame bar (`FrameBar.layout`)."""
        return self.frame_bar.layout()

    def hint(self, pointer) -> list:
        return self.frame_bar.hint(pointer)

    def count_text(self) -> str:
        return self.frame_bar.count_text()


# The frame bar's pictures (`draw_picture`), each centered on its part.
ICONS = {
    "previous": ("..#",
                 ".##",
                 "###",
                 ".##",
                 "..#"),
    "next": ("#..",
             "##.",
             "###",
             "##.",
             "#.."),
    "play": (".#...",
             ".##..",
             ".###.",
             ".####",
             ".###.",
             ".##..",
             ".#..."),
    "stop": ("#####",) * 5,
    "add": ("..#..",
            "..#..",
            "#####",
            "..#..",
            "..#.."),
}

# The frame time's picture: a clock at ten past twelve.
CLOCK_ICON = (".#####.",
              "#..#..#",
              "#..#..#",
              "#..##.#",
              "#.....#",
              "#.....#",
              ".#####.")

# The onion skin's picture: two frames, one behind the other (`o`), drawn
# in the keys' color while the onion skin is on, dim while it is off.
ONION_ICON = ("oooo..",
              "o..o..",
              "o.####",
              "oo#o.#",
              "..#..#",
              "..####")


def draw_picture(c: Surface, rows, cx: int, cy: int, ink, behind=None) -> None:
    """A small picture centered on (cx, cy): rows of `#` (in `ink`), `o`
    (in `behind`) and `.` (nothing)."""
    left, top = cx - len(rows[0]) // 2, cy - len(rows) // 2
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch == "#" or ch == "o":
                c.put(left + i, top + j, ink if ch == "#" else behind)


class FrameBar:
    """The frame bar of a GIF whose frames are edited: just outside the
    GIF's box, the previous and next frame, the frame count (the frame
    list), the frame's time, play, add and the onion skin, each a part a
    click runs."""

    def __init__(self, editing):
        self.editing = editing
        self.ed = editing.ed

    def count_text(self) -> str:
        return f"{self.editing.shown_frame() + 1}/{self.editing.count()}"

    def layout(self) -> Tuple[Box, Dict[str, Box]]:
        """(box, {part: box}) of the frame bar, in canvas pixels: just
        outside the GIF's box, below it or above when there is no room,
        moved as needed to stay on the screen. (The hint line and the
        readout keep clear of it: placing.py.)"""
        ed = self.ed
        e = self.editing
        shown = e.session.slide.find(e.id) or e.working     # as it is while a wall is dragged
        bx, by, bw, bh = ed.view.box(shown.box())
        widths = [ICON_W, text_w(self.count_text()) + 6, ICON_W, ICON_W, ICON_W, ICON_W, ICON_W]
        w = sum(widths) + 2 + len(LINE_AFTER)    # the edge all round, and the lines between parts
        top = T.UNDER_BAR if ed.app.overlay else 1
        bottom = H - 1
        x = clamp(W - 1 - w, 1, bx + (bw - w) // 2)
        y = by + bh + GAP
        if y + BAR_H > bottom:
            y = by - GAP - BAR_H
            if y < top:
                y = bottom - BAR_H
        parts = {}
        px = x + 1
        for name, pw in zip(PARTS, widths):
            parts[name] = (px, y + 1, pw, BAR_H - 2)
            px += pw + (1 if name in LINE_AFTER else 0)
        return (x, y, w, BAR_H), parts

    def part_at(self, x: int, y: int) -> Optional[str]:
        box, parts = self.layout()
        if not inside(box, x, y):
            return None
        for name, b in parts.items():
            if inside(b, x, y):
                return name
        return ""                         # on the bar, between parts

    def click(self, part: str) -> None:
        if part:
            self.ed.run(PART_ACTION[part])

    def hint(self, pointer) -> list:
        """With the pointer on a part of the bar that has a key (previous and
        next frame, the clock, the onion skin), that key and what it does;
        otherwise, on another part too, the keys of the editing. Never
        `Click`: nobody needs telling to click."""
        part = self.part_at(*pointer) if pointer is not None else None
        key = part_key(part) if part else ""
        if key:
            what = PART_HINT[part] + ((" off" if self.ed.onion else " on") if part == "onion" else "")
            return [(key, what), HELP]
        return KEYS_HINT

    def draw(self, c: Surface, pointer) -> None:
        box, parts = self.layout()
        x, y, w, h = box
        lit = self.part_at(*pointer) if pointer is not None else None
        c.frame(x - 1, y - 1, w + 2, h + 2, T.BACK)
        c.fill_rect(x, y, w, h, T.BG)
        c.frame(x, y, w, h, T.EDGE)
        for name, (px, py, pw, ph) in parts.items():
            if name == lit:
                c.fill_rect(px, py, pw, ph, T.SEL)
            ink = T.SEL_TEXT if name == lit else T.TEXT
            if name == "count":
                c.text(px + 3, py + 1, self.count_text(), T.uifont(), T.FRONT)
            elif name == "onion":
                draw_picture(c, ONION_ICON, px + pw // 2, py + ph // 2, ink, T.HOT if self.ed.onion else T.DIM)
            elif name == "time":
                draw_picture(c, CLOCK_ICON, px + pw // 2, py + ph // 2, ink)
            else:
                icon = "stop" if name == "play" and self.editing.playing else name
                draw_picture(c, ICONS[icon], px + pw // 2, py + ph // 2, ink)
            if name in LINE_AFTER:
                c.vline(px + pw, y + 1, h - 2, T.EDGE)


@lru_cache(maxsize=16)
def onion_raster(before: Optional[bytes], after: Optional[bytes], w: int, h: int, x: int, y: int) -> Raster:
    """The frames before and after (RGBA, `w` x `h`, either may be None),
    faint and tinted, at slide pixel (x, y): the frame after first, so the
    frame before, nearer in time, is on top."""
    r = Raster()
    for cel, tint in ((after, ONION_AFTER), (before, ONION_BEFORE)):
        if cel is not None:
            r.add_image(Image(w, h, tinted(cel, tint)), x, y)
    return r


def tinted(cel: bytes, tint) -> bytes:
    """A frame's pixels halfway to `tint`, and faint: ONION_ALPHA where the
    frame is solid, less where it is partly see-through, none where it is
    clear."""
    out = bytearray(len(cel))
    tr, tg, tb = tint
    for o in range(0, len(cel), 4):
        a = cel[o + 3]
        if a:
            out[o] = (cel[o] + tr) // 2
            out[o + 1] = (cel[o + 1] + tg) // 2
            out[o + 2] = (cel[o + 2] + tb) // 2
            out[o + 3] = a * ONION_ALPHA // 255
    return bytes(out)


class FrameOps:
    """What Object > Frames, the frame bar and `,` `.` `Space` do. On a GIF
    that is not being edited, each starts the editing first."""

    def __init__(self, ed):
        self.ed = ed

    def editing(self) -> Optional[GifEditing]:
        if self.ed.gif_editing is None:
            self.ed.edit_frames()
        return self.ed.gif_editing

    def target(self):
        """The GIF the frame actions are about: the one edited, or else the
        one selected, alone."""
        ge = self.ed.gif_editing
        if ge is not None:
            return ge.working
        objs = self.ed.session.selected()
        return objs[0] if len(objs) == 1 and objs[0].members() is None else None

    def can(self) -> bool:
        return self.target() is not None

    def several(self) -> bool:
        """Is there a frame to remove, one being left?"""
        t = self.target()
        return t is not None and t.frame_count() > 1

    def playing(self) -> bool:
        ge = self.ed.gif_editing
        return ge is not None and ge.playing

    def holding(self) -> bool:
        """Hold on this frame's check mark: the frame showing is the one
        held, on the GIF edited or the one selected."""
        ge = self.ed.gif_editing
        if ge is not None:
            return ge.holding()
        t = self.target()
        held = t.held() if t is not None else None
        return held is not None and held == t.frame_at(self.ed.elapsed())

    def do(self, what) -> None:
        """`what(editing)`, the editing of the GIF started first if it is not."""
        ge = self.editing()
        if ge is not None:
            what(ge)

    def onion(self) -> None:
        """The onion skin on or off. It stays as it is set, for every GIF,
        until the program is quit."""
        if self.editing() is not None:
            self.ed.onion = not self.ed.onion

    # -- the frame list ------------------------------------------------------------------------------
    def open_list(self) -> None:
        ge = self.editing()
        if ge is not None:
            ge.stop()
            self.ed.app.stack.push(FrameList(self.ed, ge))

    def listed(self):
        """(the editing, the frame list, its highlighted frame), while it is open."""
        layer = self.ed.app.stack.find(FrameList)
        if layer is None or self.ed.gif_editing is None:
            return None
        return self.ed.gif_editing, layer, layer.current

    def list_add(self) -> None:
        got = self.listed()
        if got:
            ge, layer, n = got
            layer.current = ge.add(n)

    def list_remove(self) -> None:
        got = self.listed()
        if got:
            ge, layer, n = got
            layer.current = ge.remove(n)

    def list_time(self, every: bool = False) -> None:
        got = self.listed()
        if got:
            ge, _layer, n = got
            ge.time_prompt(n, every)

    def list_backdrop(self, name: Optional[str] = None) -> None:
        """What the GIF's frames are shown on in the frame list: `name`, or
        (B) the next after the GIF's own, after the checkerboard black. It
        is the GIF's, kept with it in the deck: one undo step."""
        got = self.listed()
        if got:
            ge = got[0]
            gif = ge.gif()
            if name is None:
                name = BACKDROPS[(BACKDROPS.index(gif.backdrop) + 1) % len(BACKDROPS)]
            if name != gif.backdrop:
                ge.change(replace(gif, backdrop=name), ge.working.frame)


def part_key(part: str) -> str:
    """The key that does what a part of the frame bar does: its action's
    shortcut (`,` `.` `/` `K`), or "" for a part that has none."""
    return ACTIONS[PART_ACTION[part]].shortcut


def typed_ms(text: str) -> Optional[int]:
    """A typed time in milliseconds, kept to tens (a GIF keeps hundredths of
    a second) and between 20 ms and a minute; None if nothing is typed."""
    if not text.isdigit():
        return None
    return clamp((int(text) + 5) // 10 * 10, MIN_MS, MAX_MS)
