"""The slide list, and the same dialog listing a GIF's frames.

The slide list: numbered titles with each slide's transition, and beside
them a preview of the highlighted slide, as Open shows one of a deck. There
is no strip, and no miniatures of the other slides.

Both open in the middle; the heading drags them, and each then opens where
it was put.

The frame list (specification, section 9.1): frames are to a GIF what slides
are to a deck, so it is this dialog again, each row a frame's number and
time, the highlighted frame previewed beside them, and the same keys. Under
its preview, three squares choose what the GIF's frames are shown on: black,
white or the checkerboard, kept with the GIF in the deck. A GIF of dark outlines vanishes on black, one of pale
sparks on white, and either may be lost in the checkerboard's grays.
"""

from __future__ import annotations

from ...doc.objects.rotatable import BACKDROPS, CHECKER
from ...doc.render import render_slide
from ...pixels.events import LEFT, Key, MouseDown
from ...pixels.geom import inside
from ...ui import theme as T
from ...ui.boxtext import (BODY, HELP, LIST_H, PAD, SCROLL_ROOM, TEXT_DY, box_foot, box_panel, checker, font,
                           foot_h, label, shortened, swatch, text_w)
from ...ui.listview import ListView
from ...ui.widgets import index_by_hot_letter
from ..actions import ACTIONS
from ..boxes import Dialog
from .files import preview_image, reduced_note, surface_image

PREVIEW = (80, 45)        # the pane for the highlighted slide: a slide at 1/4, averaged
LIST_W = 150              # the list's share of the panel; the preview has the rest
W_ = 240
TOP = BODY                # the list, down from the top
MIN_BODY = 58             # the panel is at least this tall inside, so the preview fits

LETTERS = ["list.add", "list.duplicate", "list.remove", "list.title", "list.transition"]
FRAME_LETTERS = ["list.frame_add", "list.frame_remove", "list.frame_time", "list.frame_time_all",
                 "list.frame_backdrop"]
SLIDE_KEYS = [("Enter", "go"), ("Ctrl+↑↓", "move"), ("Esc", "close"), HELP]
VISIBLE = 12              # the rows it shows at most

# Each backdrop's color (None: the checkerboard). Its squares, and B, go in
# the order of doc/objects/rotatable.py's BACKDROPS.
BACKDROP_COLORS = {"black": (0, 0, 0), "white": (255, 255, 255), CHECKER: None}
SQUARE = 8                # a backdrop's square, as the color chooser's swatches
SQUARE_STEP = SQUARE + 4  # one square to the next: each ring, and 2 pixels between them
SQUARES_DY = 12           # the squares' rings, down from the bottom of the preview: under its note
SQUARES_H = SQUARES_DY + SQUARE + 2 - 10    # what they add below the note (10: the note's own room)


class NumberedList(Dialog):
    """What the slide list and the frame list share: a highlighted row
    moved by the arrows, PgUp and PgDn, Home and End, and a click; Enter,
    or a double-click on a row, goes to it; Ctrl+↑↓ moves it; each of its
    letters runs an action. The wheel scrolls it, and so does its bar,
    dragged (`ScrollBar`); a key that acts on the highlighted row while it
    is scrolled out of sight only brings it back into view, and acts when
    pressed again (`ScrollBar.reveals`)."""

    blurs_screen = True
    title = ""                        # its heading
    letters: list = []
    closing_keys: tuple = ()          # keys that close it (Esc closes every dialog)
    see_through = False               # its preview may be see-through: shown on a backdrop it chooses
    backdrop = CHECKER                # what it is shown on, if so

    def __init__(self, ed, current: int):
        super().__init__(ed)
        self.list = ListView(self.count, current)
        self.squares = {}                 # {backdrop: its square's box}, where they were drawn (see_through)

    current = property(lambda self: self.list.chosen, lambda self, n: setattr(self.list, "chosen", n),
                       doc="The highlighted row.")
    rows = property(lambda self: self.list.rows, lambda self, rows: setattr(self.list, "rows", rows),
                    doc="{row: its box}, where they were drawn.")
    bar = property(lambda self: self.list.bar, doc="Its scroll bar.")

    # -- what each list says about itself -------------------------------------------------
    def count(self) -> int:
        raise NotImplementedError

    def go(self, n: int) -> None:
        raise NotImplementedError

    def move(self, n: int, step: int) -> int:
        """Move row n one place; the row it went to."""
        raise NotImplementedError

    def list_rows(self) -> list:
        """Its rows: (text, a dim note after it, a dim note at the right)."""
        raise NotImplementedError

    def shown_row(self):
        """(picture, note) for the pane beside the list: the highlighted row's."""
        raise NotImplementedError

    # -- how it is laid out ---------------------------------------------------------------
    def size(self, rows=None):
        rows = self.list_rows() if rows is None else rows
        body = max(min(len(rows), VISIBLE) * LIST_H, MIN_BODY + (SQUARES_H if self.see_through else 0))
        return W_, TOP + body + 1 + foot_h([self.letters, SLIDE_KEYS])

    def draw(self, c, ctx=None) -> None:
        """The numbered rows; beside them the pane with the highlighted row's
        picture and the note under it (if `see_through`, on its backdrop,
        with the backdrops' squares under the note); under it the list's
        letters and keys. In the middle of the screen,
        or where it was put once it has been moved."""
        rows = self.list_rows()
        self.current = min(self.current, len(rows) - 1)
        preview, info = self.shown_row()
        f = font()
        w, h = self.size(rows)
        shown = min(len(rows), VISIBLE)
        first = self.bar.fit(shown, len(rows))
        scrolls = len(rows) > shown
        x, y = self.corner(c, w, h)
        box_panel(c, x, y, w, h, self.title, right=f"{self.current + 1}/{len(rows)}", frosted=True)
        fy = h - foot_h([self.letters, SLIDE_KEYS])     # the rule above the letters and keys
        # The preview pane, to the right of the list.
        pw, ph = PREVIEW
        px, py = x + LIST_W + (w - LIST_W - pw) // 2, y + TOP + 3
        c.vline(x + LIST_W, y + TOP - 1, fy - TOP + 1, T.EDGE)
        if self.see_through:
            color = BACKDROP_COLORS[self.backdrop]
            if color is None:
                checker(c, px, py, pw, ph, 4)
            else:
                c.fill_rect(px, py, pw, ph, color)
        c.frame(px - 1, py - 1, pw + 2, ph + 2, T.EDGE)
        if preview is not None:
            c.blit(preview, px + (pw - preview.w) // 2, py + (ph - preview.h) // 2)
        c.text(px + (pw - text_w(info)) // 2, py + ph + 3, info, f, T.DIM)
        if self.see_through:
            self.draw_squares(c, px + pw // 2, py + ph + SQUARES_DY)
        right = x + LIST_W - PAD - (SCROLL_ROOM if scrolls else 0)
        self.rows = {}
        for row, n in enumerate(range(first, first + shown)):
            text, after, at_right = rows[n]
            ry = y + TOP + row * LIST_H
            is_sel = n == self.current
            if is_sel:
                c.fill_rect(x + 1, ry, right + 3 - x, LIST_H, T.SEL)
            c.text(x + PAD, ry + TEXT_DY, "%2d" % (n + 1), f, T.SEL_TEXT if is_sel else T.TEXT)
            room = right - (x + 16) - (text_w(at_right) + 6 if at_right else 0) - (text_w(after) + 6 if after else 0)
            text = shortened(text, room)             # a long title stops short of what is beside it
            c.text(x + 16, ry + TEXT_DY, text, f, T.SEL_TEXT if is_sel else T.TEXT)
            if after:
                c.text(x + 16 + text_w(text) + 6, ry + TEXT_DY, after, f, T.SEL_DIM if is_sel else T.DIM)
            c.text(right - text_w(at_right), ry + TEXT_DY, at_right, f, T.SEL_DIM if is_sel else T.DIM)
            self.rows[n] = (x + 1, ry, right + 3 - x, LIST_H)
        self.bar.draw(c, x + LIST_W - 4, y + TOP, shown * LIST_H)
        box_foot(c, x, y, w, h, [(), SLIDE_KEYS])    # the letters are the first line's
        cx = x + PAD
        for name in self.letters:
            cx += label(c, cx, y + fy + 2, ACTIONS[name].label, T.DIM) + 6
        self.box = (x, y, w, h)

    def draw_squares(self, c, cx: int, y: int) -> None:
        """The backdrops' squares, centered on cx, their rings' tops at y:
        the chosen one ringed as a chosen swatch is, the others in the
        edge's gray, so that black and white both show on either theme."""
        x = cx - (len(BACKDROPS) * SQUARE_STEP - 4) // 2 + 1
        self.squares = {}
        for name in BACKDROPS:
            chosen = name == self.backdrop
            swatch(c, x, y + 1, BACKDROP_COLORS[name], SQUARE, selected=chosen, ring=T.HOT)
            if not chosen:
                c.frame(x - 1, y, SQUARE + 2, SQUARE + 2, T.EDGE)
            self.squares[name] = (x - 1, y, SQUARE + 2, SQUARE + 2)
            x += SQUARE_STEP

    # -- what they all do ---------------------------------------------------------------------
    def highlight(self, n: int) -> None:
        self.list.choose(n)

    def enter(self) -> None:
        if self.bar.reveals(self.current):
            return
        self.close()
        self.go(self.current)

    def help_at(self):
        return self.box[0] + 20, self.box[1] + 14

    def key(self, ev: Key) -> None:
        k = ev.key
        if k in self.closing_keys:
            self.close()
        elif ev.ctrl and k in ("Up", "Down"):
            if not self.bar.reveals(self.current):
                self.current = self.move(self.current, -1 if k == "Up" else 1)
                self.bar.center(self.current)
        elif self.list.key(ev):
            pass
        elif ev.char and not ev.ctrl:
            n = index_by_hot_letter([ACTIONS[name].label for name in self.letters], ev.char)
            if n is not None and not self.bar.reveals(self.current):
                self.ed.run(self.letters[n])

    def mouse(self, ev) -> None:
        hit = self.list.mouse(ev, self.ed.app.now)      # the wheel, the bar dragged, a row clicked
        if hit is not None and hit[1]:
            self.close()
            self.go(hit[0])


class SlideList(NumberedList):
    help_name = "slide.list"
    help_title = "SLIDE LIST"
    title = "SLIDES"
    letters = LETTERS
    closing_keys = ("Tab",)

    def __init__(self, ed):
        super().__init__(ed, ed.session.slide_no)
        self.shown = None                # (slide, its preview, the note under it), worked out once

    def count(self) -> int:
        return len(self.ed.session.deck.slides)

    def go(self, n: int) -> None:
        self.ed.slides.go_to(n)

    def move(self, n: int, step: int) -> int:
        return self.ed.slides.move_slide(n, step)

    def key(self, ev: Key) -> None:
        """Ctrl+Z and Ctrl+Y (Ctrl+Shift+Z) undo and redo with the list open:
        a slide removed by mistake comes back where it was, highlighted.
        The highlight goes to the slide that the step affected, or to the
        current slide when the step did not record a slide."""
        k = ev.key.lower() if len(ev.key) == 1 else ev.key
        if ev.ctrl and k in ("z", "y"):
            s = self.ed.session
            s.stepped_slide = None
            self.ed.run("edit.redo" if k == "y" or ev.shift else "edit.undo")
            self.highlight(s.stepped_slide if s.stepped_slide is not None else s.slide_no)
            return
        super().key(ev)

    def list_rows(self):
        """Each slide's title and transition; a title hidden from its slide
        names it here the same as any other."""
        return [(s.title, "", s.transition) for s in self.ed.session.view.slides]

    def shown_row(self) -> tuple:
        return self.preview(self.ed.session.view.slides[self.current])

    def preview(self, slide) -> tuple:
        """(picture, note) for the pane: the slide as it is at its start,
        each pixel the average of the N x N it stands for: a true
        impression of the slide matters more here than its pixels."""
        if self.shown is None or self.shown[0] is not slide:
            pic, _k, n = preview_image(surface_image(render_slide(slide, 0)), *PREVIEW)
            self.shown = (slide, pic, reduced_note(n))
        return self.shown[1], self.shown[2]


HELD = "held"            # the frame list's mark at the right of the frame the GIF holds


class FrameList(NumberedList):
    """The frames of the GIF being edited (editor/gifedit.py): each row its
    number and time. Enter goes to the highlighted frame; Ctrl+↑↓ moves it;
    Add, Remove, Time and Time for all."""

    help_name = "frame.list"
    help_title = "FRAME LIST"
    title = "FRAMES"
    letters = FRAME_LETTERS
    see_through = True

    def __init__(self, ed, editing):
        super().__init__(ed, editing.working.frame)
        self.editing = editing
        self.shown = None                # (frame's pixels, its preview, the note under it)

    def gif(self):
        """The GIF as it is shown: a frame's time being typed included."""
        obj = self.ed.session.slide.find(self.editing.id)
        return obj.whole_gif()

    def count(self) -> int:
        return self.gif().frame_count()

    @property
    def backdrop(self) -> str:
        """What the GIF's frames are shown on: its own, kept with it."""
        return self.gif().backdrop

    def mouse(self, ev) -> None:
        """A click on a backdrop's square chooses it (one undo step)."""
        if isinstance(ev, MouseDown) and ev.button == LEFT:
            for name, box in self.squares.items():
                if inside(box, ev.x, ev.y):
                    self.ed.frames.list_backdrop(name)
                    return
        super().mouse(ev)

    def go(self, n: int) -> None:
        self.editing.go(n)

    def move(self, n: int, step: int) -> int:
        return self.editing.move(step, n)

    def list_rows(self):
        """Each frame's time, and `held` by the frame the GIF holds."""
        gif = self.gif()
        held = gif.held()
        return [(f"{t} ms", "", HELD if k == held else "") for k, t in enumerate(gif.times())]

    def shown_row(self) -> tuple:
        return self.preview(self.gif().images()[self.current])

    def preview(self, img) -> tuple:
        """(picture, note) for the pane: the frame, as large as whole
        numbers let it be, or 1/N of its size, averaged, if it is larger."""
        if self.shown is None or self.shown[0] is not img.data:
            pic, k, n = preview_image(img, *PREVIEW)
            note = f"{img.w}x{img.h}" + (f"  {reduced_note(n)}" if n > 1 else f"  shown {k}x" if k > 1 else "")
            self.shown = (img.data, pic, note)
        return self.shown[1], self.shown[2]
