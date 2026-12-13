"""The keyboard-first file list with a pixel preview.

The same list serves Import, Open, Save as, background images and the
Exports (PNGs, PDF, HTML, a GIF and an image):
`verb` names what Enter does, `name` adds a line for typing a file name, and
`pane` replaces the preview with something else (an export's scale).

A dialog has parts: the folder list, and as the dialog needs them a name
line, an export's scale and a choice of format. One rule: Tab moves the
keys from part to part, and the part that is blue takes the arrow keys.
The name is typed, its cursor moved with Left and Right; the folder list is
chosen in with Up and Down, and Enter there opens a folder (a file's name is
copied into the name line); the scale and the format change with the
arrows. Enter anywhere else saves (or exports). Every part takes clicks too:
the name where the cursor should go, a row of the list, the scale's - and +,
a format's radio button. The file's ending is the format's, never typed.

It opens in the middle; its heading drags it, and it then opens where it
was put.
"""

from __future__ import annotations

import posixpath
from typing import Callable, List, NamedTuple, Optional, Tuple

from ...pixels.events import LEFT, Key, MouseDown
from ...pixels.surface import H, W, Image, Surface
from ...pixels.resample import reduced
from ...ui import theme as T
from ...ui.listview import ListView
from ...ui.parts import Part, Parts, Radios, Stepper, TextInput
from ...ui.boxtext import (BODY, FIELD_H, GAP, HELP, LIST_H, PAD, ROW_H, SCROLL_ROOM, TEXT_DY, box_foot,
                           box_panel, checker, fit_hints, font, foot_h, shortened, text_w)
from ..boxes import Dialog, HoldsParts
from ..working import Job

W_, H_ = 208, 100
JUMP_MS = 1000                # letters typed to jump to a name belong together this long
TOP = BODY                    # the list, down from the top
LIST_ROWS = 9                 # the folder list's rows at most
LIST_W = 108                  # the list's rows, across from its left edge
PREVIEW_POLL_MS = 50          # how often it looks whether a preview being made is done
PANE_X, PANE_W = 117, 87      # the preview (or an export's pane), across; its width
FOOT = FIELD_H + 3            # the name line, where there is one


def pane_h(named: bool) -> int:
    """The preview's height: down to its info line, above the name line if there is one."""
    return H_ - TOP - 2 - foot_h([()]) - (FOOT if named else 0) - 10


def preview_image(img: Image, pane_w: int, pane_h: int) -> Tuple[Image, int, int]:
    """(picture for the pane, whole-number enlargement, 1-in-N reduction).
    A picture that fits is enlarged by the largest whole number that fits;
    one too large is made 1/N of its size, each pixel the average of the
    N x N it stands for, so a dither or a thin line still reads truly."""
    if img.w <= pane_w and img.h <= pane_h:
        k = max(1, min(pane_w // img.w, pane_h // img.h))
        return img.resize(img.w * k, img.h * k), k, 1
    n = max(-(-img.w // pane_w), -(-img.h // pane_h))
    return reduced(img, n), 1, n


def reduced_note(n: int) -> str:
    """What a preview's note says of a picture made 1/N of its size, if it was."""
    return f"1/{n} averaged" if n > 1 else ""


def surface_image(s: Surface) -> Image:
    rgb = s.to_bytes()
    data = bytearray(4 * s.w * s.h)
    data[0::4], data[1::4], data[2::4] = rgb[0::3], rgb[1::3], rgb[2::3]
    data[3::4] = b"\xff" * (s.w * s.h)
    return Image(s.w, s.h, bytes(data))


class FolderList(ListView, Part):
    """The dialog's folder list as a part (ui/listview.py): the arrows,
    PgUp, PgDn, Home and End choose, Enter opens a folder, typing jumps to
    a name, Backspace goes up, a click chooses (a second opens)."""

    name = "list"

    def __init__(self, dialog):
        Part.__init__(self)
        ListView.__init__(self, lambda: len(dialog.entries), moved=dialog.list_moved)
        self.dialog = dialog

    def key(self, ev) -> bool:
        return ListView.key(self, ev) or self.dialog.list_key(ev)

    def click(self, x: int, y: int) -> None:
        self.dialog.click_row(x, y)


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def html_pane(dialog, c, x: int, y: int, w: int) -> None:
    """Export HTML: one file, which plays the deck; no scale."""
    f, r = font(), ROW_H
    c.text(x, y, "WEB PAGE", f, T.TEXT)
    c.text(x, y + r, "fits any screen", f, T.DIM)
    c.hline(x, y + 2 * r, w, T.EDGE)
    c.text(x, y + 2 * r + 3, plural(len(dialog.ed.session.deck.slides), "slide"), f, T.TEXT)
    c.text(x, y + 3 * r + 3, "GIFs play", f, T.TEXT)
    c.text(x, y + 4 * r + 6, f"{dialog.ed.files.stem()}.html", f, T.DIM)


def gif_pane(dialog, c, x: int, top: int, w: int) -> None:
    """Export GIF: one file, the GIF as the slide plays it."""
    f, r, scale = font(), ROW_H, dialog.scale
    frames, _times, loop = dialog.gif.played()
    gw, gh = frames[0].size
    c.text(x, top, f"{gw * scale}x{gh * scale}", f, T.TEXT)
    c.text(x, top + r, plural(len(frames), "frame"), f, T.TEXT)
    c.text(x, top + 2 * r, "loops" if loop else "still" if len(frames) == 1 else "plays once", f, T.DIM)


def image_pane(dialog, c, x: int, top: int, w: int) -> None:
    """Export image: one file, the objects, in the format chosen."""
    scale = dialog.scale
    c.text(x, top, f"{dialog.image.w * scale}x{dialog.image.h * scale}", font(), T.TEXT)
    dialog.radios.draw(c, x, top + ROW_H + 2, w, dialog.parts.lit(dialog.radios))


def pdf_pane(dialog, c, x: int, top: int, w: int) -> None:
    """Export PDF: one file, a page for each slide."""
    f, r, scale = font(), ROW_H, dialog.scale
    c.text(x, top, f"{W * scale}x{H * scale}", f, T.TEXT)
    c.text(x, top + r, plural(len(dialog.ed.session.deck.slides), "page"), f, T.TEXT)
    c.text(x, top + 2 * r + 3, f"{dialog.ed.files.stem()}.pdf", f, T.DIM)


def pngs_pane(dialog, c, x: int, top: int, w: int) -> None:
    """Export PNGs: a file for each slide."""
    f, r, scale = font(), ROW_H, dialog.scale
    count, stem = len(dialog.ed.session.deck.slides), dialog.ed.files.stem()
    c.text(x, top, f"{W * scale}x{H * scale}", f, T.TEXT)
    c.text(x, top + r, plural(count, "file"), f, T.TEXT)
    c.text(x, top + 2 * r + 3, f"{stem}-01.png", f, T.DIM)
    if count > 1:
        c.text(x, top + 3 * r + 3, "...", f, T.DIM)
        c.text(x, top + 4 * r + 3, f"{stem}-{count:02d}.png", f, T.DIM)


class Kind(NamedTuple):
    """What a kind of file dialog lists and does."""
    endings: tuple = ()          # the files it lists (none: those of its formats, or every file)
    exports: bool = False        # a folder is chosen, not a file
    scales: bool = False         # a scale, 1x to 12x
    pane: Optional[Callable] = None     # in place of the preview: what the export makes
    writes: str = ""             # for a list that writes a file: the title of the box that refuses a folder


PICTURES = (".png", ".gif", ".jpg", ".jpeg")
KINDS = {
    "import": Kind(PICTURES),
    "background": Kind(PICTURES),
    "open": Kind((".pdeck",)),
    "save": Kind((".pdeck",), writes="CANNOT SAVE"),
    "export": Kind((".png",), exports=True, scales=True, pane=pngs_pane, writes="CANNOT EXPORT"),
    "export_pdf": Kind((".pdf",), exports=True, scales=True, pane=pdf_pane, writes="CANNOT EXPORT"),
    "export_html": Kind((".html",), exports=True, pane=html_pane, writes="CANNOT EXPORT"),
    "export_gif": Kind((".gif",), scales=True, pane=gif_pane, writes="CANNOT EXPORT"),
    "export_image": Kind(scales=True, pane=image_pane, writes="CANNOT EXPORT"),
}


class FileDialog(HoldsParts, Dialog):
    """Browse folders and pick a file. What the entries are and what Enter
    does is supplied by the caller through `kind`. Its parts (ui/parts.py):
    the name line if a name is typed, the folder list, the scale of an
    export, and a choice of format if there is one."""

    help_name = "dialog.files"

    def __init__(self, ed, kind: str, title: str, folder: str, verb: str,
                 on_pick: Callable[[str], None], name: Optional[str] = None,
                 suffix: str = "", gif=None, formats=(), image=None):
        super().__init__(ed)
        self.fs = ed.app.platform
        self.kind = kind                 # one of KINDS
        self.exports = KINDS[kind].exports
        self.scales = KINDS[kind].scales
        self.named = name is not None    # a file name is typed (Save as, Export GIF)
        self.gif = gif                   # the GIF Export GIF writes
        self.image = image               # the picture Export image writes
        self.formats = list(formats)     # (label, ending) to choose from, as radio buttons
        self.title = self.help_title = title
        self.verb = verb
        self.on_pick = on_pick
        self._suffix = suffix
        self.typed = ""                  # the letters typed to jump to a name, while they are fresh
        self.typed_at = 0                # when the last of them was typed
        self.name_typed = False          # the name line holds what the author typed, not a file's name
        now = ed.app.now
        self.name_line = TextInput(name or "", "name", allow=lambda text, ch: ch not in "/\\",
                                   now=now) if self.named else None
        self.folders = FolderList(self)
        self.stepper = Stepper(ed.app.scale(), 1, 12, "SCALE", "scale") if self.scales else None
        self.radios = (Radios([lab for lab, _e in self.formats], 0, "format", hint="format")
                       if self.formats else None)
        self.parts = Parts([self.name_line, self.folders, self.stepper, self.radios], now)
        self.box = (0, 0, W_, H_)
        self._preview_cache = {}
        self._preview_job = None         # (path, Job): the preview being made
        self._wanted: Optional[str] = None   # the entry to preview next, once that one is made
        self.cd(folder)

    selected = property(lambda self: self.folders.chosen, lambda self, n: setattr(self.folders, "chosen", n),
                        doc="The folder list's chosen row.")
    rows = property(lambda self: self.folders.rows, lambda self, rows: setattr(self.folders, "rows", rows),
                    doc="{row: its box}, where the folder list's rows were drawn.")
    bar = property(lambda self: self.folders.bar, doc="The folder list's scroll bar.")

    # -- what the parts hold ------------------------------------------------------------
    @property
    def focus(self) -> str:
        """The part that has the keys: "name", "list", "scale" or "format"."""
        return self.parts.focus.name

    @property
    def name(self) -> Optional[str]:
        return self.name_line.value if self.name_line else None

    @property
    def scale(self) -> int:
        return self.stepper.value if self.stepper else 1

    @scale.setter
    def scale(self, value: int) -> None:
        self.stepper.value = value

    @property
    def format(self) -> int:
        return self.radios.index if self.radios else 0

    # -- the folder -------------------------------------------------------------------
    def cd(self, folder: str, select: Optional[str] = None) -> None:
        self.folder = folder.rstrip("/") or "/"
        self.entries = self.list_entries()
        self.selected = 0
        for n, (fname, _s) in enumerate(self.entries):
            if fname == select:
                self.selected = n
        self.bar.center(self.selected)
        self.typed = ""

    def list_entries(self) -> List[Tuple[str, str]]:
        fs = self.fs
        try:
            names = fs.list_dir(self.folder)
        except OSError:
            names = []
        dirs = sorted((n for n in names if fs.is_dir(self.join(n)) and not fs.is_hidden(self.join(n))),
                      key=str.lower)
        files = sorted((n for n in names if not fs.is_dir(self.join(n)) and self.wanted(n)),
                       key=lambda n: (posixpath.splitext(n)[0].lower(), n))
        out: List[Tuple[str, str]] = []
        if self.exports:
            out.append(("./", "export here"))
        if self.folder != "/":
            out.append(("../", ""))
        out += [(d + "/", "") for d in dirs]
        out += [(f, self.size_note(f)) for f in files]
        return out

    def wanted(self, name: str) -> bool:
        low = name.lower()
        if KINDS[self.kind].endings:
            return low.endswith(KINDS[self.kind].endings)
        if self.formats:
            return low.endswith(self.endings())
        return True

    @property
    def suffix(self) -> str:
        """The file's ending: the format chosen, or the one there is."""
        return self.formats[self.format][1] if self.formats else self._suffix

    def endings(self) -> tuple:
        """Every ending a file of this kind may have (a JPEG: .jpg or .jpeg)."""
        out = [e for _l, e in self.formats] + ([self._suffix] if self._suffix else [])
        return tuple(out) + ((".jpeg",) if ".jpg" in out else ())

    def bare(self, name: str) -> str:
        """`name` without an ending of this kind, which the dialog adds."""
        low = name.lower()
        for e in sorted(self.endings(), key=len, reverse=True):
            if low.endswith(e) and len(name) > len(e):
                return name[:-len(e)]
        return name

    def join(self, name: str) -> str:
        return self.fs.join(self.folder, name)

    def size_note(self, name: str) -> str:
        return self.ed.files.size_note(self.join(name))

    def display_path(self) -> str:
        return self.fs.display_path(self.folder) + ("" if self.folder == "/" else "/")

    # -- choosing ------------------------------------------------------------------------
    def current(self) -> Optional[str]:
        if not self.entries:
            return None
        return self.entries[self.selected][0]

    def pick(self, path: str) -> None:
        """Pass the chosen file or folder to the code that opened the file
        list. A file list that writes a file first refuses a location in
        the program folder (`FileOps.may_write`), and then stays open."""
        writes = KINDS[self.kind].writes
        if not writes or self.ed.files.may_write(path, writes):
            self.on_pick(path)

    def enter(self) -> None:
        name = self.current()
        if self.named:
            if self.focus != "list":
                if self.bare(self.name or ""):
                    self.pick(self.join(self.bare(self.name) + self.suffix))
            elif name is not None and not self.bar.reveals(self.selected):
                if name.endswith("/"):
                    self.open_folder(name)
                else:                            # a file: its name, and the keys to the name line,
                    self.take_name(asked=True)   # where Enter saves (and asks before it replaces)
                    self.parts.give(self.name_line, self.ed.app.now)
            return
        if self.focus == "scale":                # an export of the folder shown
            self.pick(self.folder)
            return
        if name is None or self.bar.reveals(self.selected):      # scrolled out of sight: shown first
            return
        if name == "./" or (self.exports and not name.endswith("/")):
            self.pick(self.folder)               # an export goes into the folder shown, whichever of
            return                               # the files already there is highlighted
        if name.endswith("/"):
            self.open_folder(name)
            return
        self.pick(self.join(name))

    def take_name(self, asked: bool = False) -> None:
        """Save as: the highlighted file's name goes into the name line,
        without its ending; a file of another format chooses that format.
        A name the author typed is kept while the keys only pass over files
        (on the way to a folder, say): a click or Enter on a file (`asked`)
        takes that file's name whatever was typed."""
        name = self.current()
        if self.name_typed and not asked:
            return
        if self.named and name and not name.endswith("/"):
            self.name_typed = False
            low = name.lower()
            for n, (_label, ending) in enumerate(self.formats):
                if low.endswith(ending) or (ending == ".jpg" and low.endswith(".jpeg")):
                    self.radios.index = n
            self.name_line.set(self.bare(name))

    def open_folder(self, name: str) -> None:
        if name == "../":
            parent, here = posixpath.split(self.folder)
            self.cd(parent, select=here + "/")
        else:
            self.cd(self.join(name[:-1]))

    def jump(self, text: str) -> bool:
        """To the first name that starts with `text`; False if none does."""
        low = text.lower()
        for n, (fname, _s) in enumerate(self.entries):
            if fname.lower().startswith(low):
                self.selected = n
                self.bar.center(n)
                return True
        return False

    def help_at(self):
        return self.box[0] + 20, self.box[1] + 14

    def key(self, ev: Key) -> None:
        """Tab, the arrows, typing and clicks go to the parts (ui/parts.py)."""
        now = self.ed.app.now
        if ev.key == "Tab":
            self.typed = ""
        before = self.name
        self.parts.key(ev, now)
        if self.focus == "name" and self.name != before:
            self.name_typed = True           # typed: the list no longer writes over it

    def mouse(self, ev) -> None:
        if self.bar.mouse(ev):                # the wheel, or the bar dragged
            return
        if isinstance(ev, MouseDown) and ev.button == LEFT:
            self.parts.click(ev.x, ev.y, self.ed.app.now)

    def click_row(self, x: int, y: int) -> None:
        """A click on a row chooses it; a double-click opens it (a folder,
        or in a dialog without a name line, a file), as Enter does."""
        hit = self.folders.press_at(x, y, self.ed.app.now)
        if hit is not None:
            self.typed = ""
            self.take_name(asked=True)
            if hit[1] and (not self.named or self.current().endswith("/")):
                self.enter()

    def list_key(self, ev) -> bool:
        """The folder list's own keys, beyond those that move its chosen
        row: Backspace and typing a name."""
        k = ev.key
        if k == "Backspace":
            if self.typed:
                self.typed = self.typed[:-1]
            elif self.folder != "/":
                self.open_folder("../")
        elif ev.char:
            now = self.ed.app.now
            if now - self.typed_at > JUMP_MS:    # a pause: a new name is being typed
                self.typed = ""
            self.typed_at = now
            self.typed += ev.char
            if not self.jump(self.typed) and len(self.typed) > 1:
                self.typed = ev.char             # nothing starts like that: start again from this letter
                self.jump(self.typed)
            self.take_name()
        else:
            return False
        return True

    def list_moved(self) -> None:
        """A key moved the chosen row: what was typed to jump is done with,
        and Save as takes the file's name."""
        self.typed = ""
        self.take_name()

    # -- drawing ---------------------------------------------------------------------------
    def preview(self):
        """(picture, info line) for the highlighted entry."""
        name = self.current()
        if name is None or name.endswith("/"):
            return None, ""
        path = self.join(name)
        if path not in self._preview_cache:
            self.make_preview(path)
        return self._preview_cache.get(path, (None, "reading..."))

    # The preview is made beside the program (editor/working.py's Job), one
    # at a time: a large picture or GIF takes seconds to read, and the list
    # stays live meanwhile. Moving on while one is made asks for the entry
    # moved to, next.
    def make_preview(self, path: str) -> None:
        if self._preview_job is not None:
            self._wanted = path
            return
        ph = pane_h(self.name is not None)
        job = Job(lambda report: self.ed.files.preview(path, PANE_W, ph), self.ed.app.platform.background_work)
        self._preview_job = (path, job)
        self.collect_preview()

    def collect_preview(self) -> None:
        if self._preview_job is None or not self._preview_job[1].finished:
            return
        (path, job), self._preview_job = self._preview_job, None
        self._preview_cache[path] = job.result if job.error is None else (None, "cannot read")
        wanted, self._wanted = self._wanted, None
        if wanted is not None and wanted not in self._preview_cache:
            self.make_preview(wanted)

    def tick(self, now: int) -> None:
        super().tick(now)
        self.collect_preview()

    def next_wake(self, now: int) -> Optional[int]:
        wake = super().next_wake(now)
        if self._preview_job is None:
            return wake
        return PREVIEW_POLL_MS if wake is None else min(wake, PREVIEW_POLL_MS)

    def size(self):
        return W_, H_

    def draw(self, c, ctx=None) -> None:
        """The dialog's frame, its folder list (blue where it has the keys,
        its chosen row gray where it does not), the preview or an export's
        pane, the name line (drawn blue while it has the keys) and the hint
        line. In the middle of the screen, or where it was put once it has
        been moved."""
        pane = self.export_pane if self.scales or self.exports else None
        preview, info = (None, "") if pane else self.preview()
        name = self.name_line
        if name is not None:
            name.suffix = self.suffix            # the ending is the format's, shown and never typed
        list_lit = self.parts.lit(self.folders)
        f = font()
        w, h = self.size()
        x, y = self.corner(c, w, h, down=4)
        box_panel(c, x, y, w, h, self.title, right=self.display_path(), frosted=True)
        foot = 0 if name is None else FOOT
        bottom = h - foot_h([()])                # the rule above the hint line
        entries = self.entries
        visible = min(LIST_ROWS, (bottom - foot - TOP - 1) // LIST_H)
        shown = min(len(entries), visible)
        first = self.bar.fit(shown, len(entries))     # where the wheel or the bar put it, or the keys
        scrolls = len(entries) > shown
        right = x + LIST_W - (SCROLL_ROOM if scrolls else 0)
        self.rows = {}
        for row, n in enumerate(range(first, first + shown)):
            fname, size = entries[n]
            ry = y + TOP + row * LIST_H
            is_sel = n == self.selected
            lit = is_sel and list_lit
            if lit:
                c.fill_rect(x + 1, ry, right + 2 - x, LIST_H, T.SEL)
            elif is_sel:                         # chosen, but another part has the keys: gray, not blue
                c.fill_rect(x + 1, ry, right + 2 - x, LIST_H, T.SEL_IDLE)
            is_dir = fname.endswith("/")
            room = right - (x + PAD) - (text_w(size) + GAP if size else 0)     # a long name stops short of its note
            c.text(x + PAD, ry + TEXT_DY, shortened(fname, room, "middle"), f,
                   T.SEL_TEXT if lit else (T.HOT if is_dir else T.TEXT))
            c.text(right - text_w(size), ry + TEXT_DY, size, f, T.SEL_DIM if lit else T.DIM)
            self.rows[n] = (x + 1, ry, right + 2 - x, LIST_H)
        self.bar.draw(c, x + LIST_W, y + TOP, shown * LIST_H)
        px, py, pw, ph = x + PANE_X, y + TOP + 2, PANE_W, pane_h(name is not None)
        c.vline(x + PANE_X - 4, y + TOP - 1, bottom - foot - TOP + 1, T.EDGE)
        if pane is not None:
            pane(c, px, py, pw, ph + 10)
        else:
            checker(c, px, py, pw, ph, 4)
            c.frame(px - 1, py - 1, pw + 2, ph + 2, T.EDGE)
            if preview is not None:
                c.blit(preview, px + (pw - preview.w) // 2, py + (ph - preview.h) // 2)
            info = shortened(info, pw + 6)        # the pane, and the margin on either side of it
            c.text(px + (pw - text_w(info)) // 2, py + ph + 3, info, f, T.DIM)
        if name is not None:
            ny = y + bottom - foot
            name_lit = self.parts.lit(name)
            c.hline(x + 1, ny, w - 2, T.EDGE)
            c.text(x + PAD, ny + 4, "NAME", f, T.TEXT if name_lit else T.DIM)
            name.draw(c, x + 24, ny + 2, w - 28, name_lit, self.ed.app.now)
        box_foot(c, x, y, w, h, [self.key_hints()])
        self.box = (x, y, w, h)
        self.folders.boxes = list(self.rows.values())

    def key_hints(self) -> list:
        """The hint line: the keys of the part that has them, then Tab and Esc,
        and `?` where there is room."""
        extra = [("Esc", "cancel"), HELP]
        if self.focus == "list":
            name = self.current() or ""
            folder = name.endswith("/") and name != "./"
            if self.named:                       # a folder is opened; a file gives its name
                keys = [("Enter", "open folder" if folder or not name else "use this name")]
            else:                                # an export goes into the folder shown
                keys = [("Enter", "open folder" if folder and self.exports else self.verb)]
            extra.insert(0, ("type", "jump"))
        else:
            keys = [k for k in self.parts.focus.hints if k[0] != "←→"] + [("Enter", self.verb)]
        keys += [("Tab", "next")] if len(self.parts.parts) > 1 else []
        return fit_hints(keys, extra, W_ - 8)

    def export_pane(self, c, x, y, w, h) -> None:
        """An export's pane: its scale, and what it makes (the kind's pane)."""
        pane = KINDS[self.kind].pane
        y += 1
        if not self.scales:
            pane(self, c, x, y, w)
            return
        f, r = font(), ROW_H
        self.stepper.draw(c, x, y, w, self.parts.lit(self.stepper), f"{self.scale}x")
        c.text(x, y + r + 1, "1x to 12x", f, T.DIM)
        c.hline(x, y + 2 * r + 1, w, T.EDGE)
        pane(self, c, x, y + 2 * r + 4, w)                # what the export makes, line by line
