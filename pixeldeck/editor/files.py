"""New, Open, Open recent, Save, Save as, Import, Export PNGs, Export PDF,
Export HTML, Export GIF and Quit, with
the unsaved-changes question and error messages. Nothing is ever lost
without asking, and a failure never leaves a half-loaded deck."""

from __future__ import annotations

import posixpath
import traceback
from dataclasses import replace
from functools import cache
from typing import Callable, Optional, Tuple

from ..doc import pdeck
from ..doc.assets import Asset
from ..doc.background import ImageBg
from ..doc.objects import Bitmap, Photo, from_asset
from ..doc.objects.gif import Frames
from ..doc.objects.base import GIF, PHOTO
from ..doc.render import render_slide
from ..edit import clipboard
from ..edit import slides as deck_ops
from ..pixels import autopal, gif, incoming, jpeg, palette, pdf, png
from ..pixels.incoming import Incoming, IncomingGif, Size
from ..pixels.errors import ImageError
from ..pixels.resample import resample
from ..pixels.surface import H, W, Image
from ..ui import theme as T
from .dialogs.files import PICTURES, FileDialog, preview_image, reduced_note, surface_image
from .dialogs.message import ask_replace, ask_unsaved, error, note
from .dialogs.about import AboutBox
from .dialogs.prefs import PreferencesBox
from . import working
from .pickers.photo import GifSizeBox, PhotoBox, starting


def block_note(n: int, at: int = 0) -> dict:
    """The line under the PICTURE box's rows while the size at index `at`
    is 1/n, for a picture that is n x n blocks (none for 1)."""
    return {at: f"{n}x{n} blocks: 1/{n} is lossless"} if n > 1 else {}


IMPORT_PREF = "import_folder"         # prefs.json: the folder the last picture was taken from
IMAGE_FORMATS = [("PNG", ".png"), ("JPEG", ".jpg")]     # Export image's choice


PROGRAM_FOLDER = ("This folder belongs to the installed program. An update replaces everything in it, "
                  "and an uninstall removes it. Choose another folder.")

# The name that a message uses for each kind of object (`FileOps.refusal`), by the kind's type in the file.
OBJECT_NAMES = {"text": "A text object", "bitmap": "A bitmap", "gif": "A GIF", "photo": "A photo",
                "rect": "A rectangle", "circle": "A circle", "line": "A line", "polygon": "A polygon",
                "group": "A group"}

HEAD_BYTES = 64 * 1024        # what is read of a picture for its size in the file list
PREVIEW_PIXELS = 24_000_000   # a PNG larger than this is not decoded for a preview


class FileOps:
    def __init__(self, ed):
        self.ed = ed
        self.quit_box = None         # the UNSAVED CHANGES box that Quit opened (`quit`)

    @property
    def fs(self):
        return self.ed.app.platform

    @property
    def session(self):
        return self.ed.session

    def push(self, layer):
        return self.ed.app.stack.push(layer)

    def fail(self, title: str, text: str) -> None:
        """Close the file list and say what went wrong."""
        self.ed.app.stack.close_all(FileDialog)
        self.push(error(self.ed, title, text))

    @property
    def import_folder(self) -> str:
        """Where Import... and Background image... start: the folder the
        last picture was taken from, remembered from one run of the program
        to the next, or the folder the program was started from when none
        is remembered or it is gone."""
        kept = self.fs.prefs().get(IMPORT_PREF)
        if isinstance(kept, str) and kept and self.fs.is_dir(kept):
            return kept
        return self.fs.start_folder()

    @import_folder.setter
    def import_folder(self, folder: Optional[str]) -> None:
        """Remember `folder` (None forgets it), if it is not remembered already."""
        if self.fs.prefs().get(IMPORT_PREF) != folder:
            self.fs.set_pref(IMPORT_PREF, folder)

    def folder(self) -> str:
        """The folder that Save as and the exports start in. This is the
        folder of the open deck, or the home folder if the deck has no file
        of its own (`own_path`)."""
        path = self.own_path()
        if path and "/" in path:
            return posixpath.dirname(path)
        return self.fs.home()

    def own_path(self) -> Optional[str]:
        """The file that Save writes the open deck to. The result is None
        for a deck that was never saved. It is also None for a deck that
        was opened from the program folder, which is a sample deck of the
        installed program. An update replaces the program folder and an
        uninstall removes it, so a sample deck is a template: Save opens
        Save as, which starts in the home folder."""
        path = self.session.path
        return None if path is None or self.fs.in_program_folder(path) else path

    def may_write(self, path: str, title: str) -> bool:
        """May a file be written to `path`, which is a file or a folder?
        The answer is False for a location in the program folder. A box
        titled `title` then gives the reason. The box opens over the file
        list, and the file list stays open so that the author can choose
        another folder."""
        if not self.fs.in_program_folder(path):
            return True
        self.push(error(self.ed, title, PROGRAM_FOLDER))
        return False

    def stem(self) -> str:
        name = self.session.filename
        return name[:-len(pdeck.EXTENSION)] if name.endswith(pdeck.EXTENSION) else name

    @staticmethod
    def base(path: str) -> str:
        return posixpath.basename(path)

    # -- unsaved changes ------------------------------------------------------------------
    def unless_unsaved(self, then: Callable[[], None]):
        """Run `then`, first asking Save / Discard / Cancel if there are
        changes. The result is the UNSAVED CHANGES box, or None when
        nothing was asked. Everything in progress on the slide is finished first, so that
        the deck holds every change before it is compared with the saved
        deck: a drag is canceled, lifted pixels are placed, a polygon in
        progress is finished as an open polygon, and a text object or a
        picture being edited is finished. Lifted pixels and the points of
        a polygon in progress are not yet in the deck, so the window's
        close button would otherwise quit without asking and lose them."""
        self.ed.tool.interrupt(self.ed)
        self.ed.cancel_gestures()
        if not self.session.modified:
            then()
            return None

        def answer(choice):
            if choice == "save":
                if self.own_path() is None:
                    self.save_as_dialog(after=then)
                elif self.write(self.session.path):
                    then()
            elif choice == "discard":
                then()

        box = ask_unsaved(self.ed, self.session.filename, answer)
        self.push(box)
        return box

    # -- new, open --------------------------------------------------------------------------
    def new_deck(self) -> None:
        def go():
            self.session.start_new(T.PAPER, T.INK)
            self.session.touched = True
            self.ed.app.slide_changed()
        self.unless_unsaved(go)

    def preferences_dialog(self) -> None:
        self.ed.cancel_gestures()
        self.push(PreferencesBox(self.ed))

    def about_dialog(self) -> None:
        self.ed.cancel_gestures()
        self.push(AboutBox(self.ed))

    def open_dialog(self) -> None:
        def picked(path):
            self.open_path(path)
        self.push(FileDialog(self.ed, "open", "OPEN DECK", self.folder(), "open", picked))

    def open_path(self, path: str) -> None:
        """Open the deck at `path`. A file that cannot be opened is reported
        before the question about unsaved changes. The file is read again
        after the question, because Save may have just written the file."""
        data = self.read_deck(path)
        if data is None:
            return

        def go():
            got = self.read_deck(path, data)
            if got is None:
                return
            self.ed.app.stack.close_all(FileDialog)
            self.session.load(got[1], path, T.INK)
            self.fs.add_recent(path)
            self.ed.app.slide_changed()

        self.unless_unsaved(go)

    def read_deck(self, path: str, before=None):
        """(bytes, deck) of the deck file at `path`, or None after the
        message that says why the file cannot be opened. `before` is the
        result of an earlier read. When the file still holds the same bytes,
        the deck of that earlier read is used again."""
        name = self.base(path)
        try:
            data = self.fs.read(path)
        except OSError:
            self.fail("CANNOT OPEN",
                            f"{name} cannot be read. Your open deck is unchanged.")
            return None
        if before is not None and before[0] == data:
            return before
        try:
            deck = pdeck.loads(data, posixpath.dirname(path))
        except pdeck.DeckError as e:
            if "newer" in str(e):
                why = "it was made by a newer version of Pixel Deck. Update Pixel Deck (Help > About Pixel Deck...)"
            elif "older" in str(e):
                why = ("it was made by an earlier version of Pixel Deck, which saves decks in a format this version"
                       " no longer reads. The version that made it can still open it")
            else:
                why = "is not a Pixel Deck file, or it is damaged"
            text = (f"{name} {why}." if why.startswith("is") else f"{name} cannot be opened: {why}.")
            self.fail("CANNOT OPEN", text + " Your open deck is unchanged.")
            return None
        return data, deck

    # -- save -----------------------------------------------------------------------------
    def write(self, path: str) -> bool:
        """Save the deck to `path`. The result is True if the deck was
        written. A deck that could not be opened again is not written
        (`pdeck.dumps`). In that case the file already at `path` keeps its
        bytes, the deck keeps its unsaved mark, and the message says what
        to change. Two objects with the same id are repaired first
        (`unique_ids`)."""
        try:
            self.unique_ids()
            self.fs.write(path, pdeck.dumps(self.session.deck, posixpath.dirname(path)))
        except pdeck.Refused as e:
            if e.obj is not None:          # a fault: the editor should not make such an object
                self.fs.log_error(traceback.format_exc())
            self.fail("CANNOT SAVE", f"{self.base(path)} was not saved. {self.refusal(e)} "
                                     "Your deck is still open.")
            return False
        except Exception as e:
            if not isinstance(e, OSError):         # not the disk: a fault of the program's
                self.fs.log_error(traceback.format_exc())
            self.fail("CANNOT SAVE",
                            f"{self.base(path)} could not be written. Your deck is still open "
                            "and has not been saved.")
            return False
        self.session.mark_saved(path)
        self.fs.add_recent(path)
        self.ed.status.saved()
        return True

    def unique_ids(self) -> None:
        """Repair duplicate ids before a save. If two objects of the deck
        have the same id, the second object takes a new id, as one undo
        step. Open refuses a deck that holds two objects with the same id,
        and the author cannot see or change an id. A save that refused
        such a deck would therefore leave the author no way to keep the
        work. Two objects with the same id are a fault in the program,
        which the editor is built never to cause. The fault is written to
        the error log. No message is shown, because the author cannot act
        on an id."""
        s = self.session
        repaired = pdeck.with_unique_ids(s.deck)
        if repaired is not s.deck:
            self.fs.log_error("Two objects of the deck had the same id. The second object was given a new id "
                              "before the deck was saved.")
            s.commit(repaired)

    @staticmethod
    def refusal(e: pdeck.Refused) -> str:
        """The sentences that say why the deck was not saved and what the
        author can do."""
        if e.why == "total":
            return (f"The deck is too large to save. A deck can take at most {pdeck.UNPACKED_LIMIT >> 20} MB, "
                    "and most of that size is its pictures and GIFs. Make some pictures or GIFs smaller or "
                    "delete them, or move some slides to another deck. Then save again.")
        if e.why == "json":
            return (f"The deck is too large to save. The objects of a deck, apart from their pictures, can take "
                    f"at most {pdeck.JSON_LIMIT >> 20} MB. Delete some text objects or polygons, or move some "
                    "slides to another deck. Then save again.")
        thing = OBJECT_NAMES.get(e.obj.TYPE, "An object")
        if e.why == "large":
            return (f"{thing} on slide {e.slide} is too large to save. Make that object smaller or delete it, "
                    "then save again.")
        return (f"{thing} on slide {e.slide} has a value that Pixel Deck could not read back. "
                "Change or delete that object, then save again.")

    def save(self) -> None:
        ed = self.ed
        if ed.tool.placing_points():
            # An unfinished polygon stays unfinished. The deck is saved
            # without the polygon, and more points can be added after.
            ed.finish_typing()
            ed.finish_sketching()
        else:
            ed.cancel_gestures()
        if self.own_path() is None:
            self.save_as_dialog()
        else:
            self.write(self.session.path)

    def exists(self, path: str) -> bool:
        """Is there a file of this name already? As the system compares
        names: on Windows capitals do not tell two files apart."""
        try:
            return self.fs.exists(path)
        except OSError:
            return False

    def unless_in_the_way(self, path: str, then: Callable[[], None]) -> None:
        """Run `then`, first asking Replace / Cancel if `path` is a file that
        already exists. Cancel leaves whatever is open as it is."""
        if self.exists(path):
            self.push(ask_replace(self.ed, self.base(path), then))
        else:
            then()

    def close_then(self, dialog, path: str, then: Callable[[], None]) -> None:
        """Close the file list and run `then`, asked about first as
        `unless_in_the_way` asks."""
        def go():
            dialog.close()
            then()
        self.unless_in_the_way(path, go)

    def save_as_dialog(self, after: Optional[Callable] = None) -> None:
        def picked(path):
            if not path.endswith(pdeck.EXTENSION):
                path += pdeck.EXTENSION

            def go():
                dialog.close()
                if self.write(path) and after:
                    after()

            if path == self.session.path:      # the deck's own file: that is what Save does
                go()
            else:
                self.unless_in_the_way(path, go)
        dialog = FileDialog(self.ed, "save", "SAVE AS", self.folder(), "save", picked,
                            name=self.stem(), suffix=pdeck.EXTENSION)
        dialog.cd(dialog.folder, select=self.session.filename)
        self.push(dialog)

    # -- pictures -----------------------------------------------------------------------------
    def read_picture(self, path: str):
        """The picture in this file, for a slide's background: an Asset for
        a PNG or GIF, as it is; for a JPEG, a `jpeg.Jpeg`: exactly a slide's
        worth of it, which covers the slide, about its middle, which the
        PICTURE box brings in, and with it the picture in the palette it was
        drawn in (None if it has none), found from the file's own pixels the
        first time it is asked for. None, with a message, if it cannot be
        read."""
        try:
            data = self.fs.read(path)
            if jpeg.is_jpeg(data):
                return jpeg.Jpeg(data, (W, H))
            asset = Asset(data, self.base(path))
            asset.decode()
            return asset
        except (OSError, ImageError) as e:
            self.cannot_import(self.base(path), e)
        return None

    def cannot_import(self, name: str, e: BaseException) -> None:
        """Say why the picture in the file `name` could not be brought in."""
        if isinstance(e, jpeg.NeedsPillow):
            self.fail("CANNOT IMPORT",
                      f"{name} is a JPEG, and Pixel Deck needs Pillow to read JPEG files. {jpeg.get_pillow()}, "
                      "then start Pixel Deck again, or convert the picture to PNG. Nothing was added.")
        else:
            self.fail("CANNOT IMPORT",
                      f"{name} is not a PNG, GIF or JPEG file that Pixel Deck can read. Nothing was added.")

    def photo_box(self, deck_for: Callable, done: Callable, start: dict, own: Callable, avoid=None,
                  box=PhotoBox, **kw) -> None:
        """The PICTURE box: each choice (bits, gray, dither, size, blend)
        shown on the slide as `deck_for(*chosen)`, Enter giving it to
        `done(*chosen)`; Esc puts back what there was. `own()` gives the
        picture in the palette it was drawn in (None: it has none), for the
        box's line at `auto`; `kw` is the rest of what the box is told
        (`PhotoBox`). `box`: the kind of box, `GifSizeBox` for an animated
        GIF."""
        s, made = self.session, {}

        def deck_of(*chosen):
            if chosen not in made:           # each choice made once: stepping back is instant
                made[chosen] = deck_for(*chosen)
            return made[chosen]

        shown = box(self.ed, start, self.ed.app.picker_at(), lambda *c: s.set_preview(deck_of(*c)),
                    done, s.cancel_preview, avoid=avoid, own=own, **kw)
        self.push(shown)
        shown.changed()

    # -- a picture brought in: pasted or imported -----------------------------------------------
    def bring_in(self, read: Callable, name: str, source: str, at=None, halved: bool = True,
                 shrink: Optional[Callable] = None, failed: Optional[Callable] = None, noisy: bool = False) -> None:
        """A picture brought in: `read()` gives its pixels (or, for an
        animated GIF, its Asset). It is looked at beside the program, with
        the progress box if that takes a while (editor/working.py,
        pixels/incoming.py), and then comes in: as it is, if there is
        nothing to choose, or through the PICTURE box.
        `name`: its file in the deck; `source`: what the box's top line
        calls it (`pasted`, `photo.jpg`); `at`: its top-left (Paste here),
        else the middle of the slide. `failed(error)`: when it cannot be
        read (by default, a message). `halved`, `shrink`, `noisy`: as for
        `Incoming`."""
        def work(report):
            got = read()
            report(0.3)
            if isinstance(got, Asset):
                return got, IncomingGif(got.frames, lambda done: report(0.3 + 0.7 * done))
            return Incoming(got, halved, lambda done: report(0.3 + 0.7 * done), shrink, noisy)

        def came(got):
            if isinstance(got, tuple):
                self.offer_gif(*got, source, at)
            else:
                self.offer(got, name, source, at)

        working.run(self.ed, "PICTURE", f"reading {source}", work, came,
                    failed or (lambda e: self.cannot_import(source, e)))

    def offer(self, pic: Incoming, name: str, source: str, at=None) -> None:
        """A picture looked at (`Incoming`) onto the slide: at once, as a
        bitmap, if there is nothing to choose; else through the PICTURE box,
        and once kept, selected."""
        s = self.session
        new_id = s.new_id()

        def where(w, h):
            return at if at is not None else ((W - w) // 2, (H - h) // 2)

        if not pic.asks():
            img = pic.picture(pic.sizes[0])
            obj = Bitmap.from_image(img, *where(img.w, img.h), new_id)
            s.commit_slide(s.current.add(obj), {obj.id})
            self.ed.set_tool("select")
            return
        kind = pic.kind

        def made(bits, gray, dither, size, blend, kept=False):
            size = pic.sizes[size]
            img = pic.picture(size, blend)
            x, y = where(img.w, img.h)
            if kind == incoming.CLEAR or (kind == incoming.FEW and not blend):
                return Bitmap.from_image(img, x, y, new_id)
            photo = Photo.from_image(img, x, y, new_id, name)
            own = pic.own_picture(size) if kept or bits >= palette.AUTO else None
            if own is not None:
                photo = replace(photo, auto=Asset.of_image(own, name))
            return photo.with_colors(bits, gray, dither)

        def deck_for(*chosen, kept=False):
            return s.base.with_slide(s.slide_no, s.current.add(made(*chosen, kept=kept)))

        def done(*chosen):
            s.commit(deck_for(*chosen, kept=True), {new_id})
            self.ed.set_tool("select")

        if kind == incoming.FEW:
            own = cache(lambda: autopal.drawn_in(pic.picture(pic.sizes[0], True)))
        else:
            own = lambda: pic.own                # noqa: E731
        first = pic.sizes[0]
        notes = {incoming.FEW: f"keeps its {pic.count} colors", incoming.CLEAR: "all colors, transparency kept"}
        self.photo_box(deck_for, done, starting(pic.own), own, self.ed.view.box((*where(first.w, first.h), first.w, first.h)),
                       facts=pic.facts(source), sizes=pic.sizes, blend=False if kind == incoming.FEW else None,
                       colors=kind == incoming.MANY, note=notes.get(kind, ""), trims=incoming.trim_text(*pic.base.size),
                       size_notes=block_note(pic.block))

    def offer_gif(self, asset: Asset, pic: IncomingGif, source: str, at=None) -> None:
        """An animated GIF looked at (`IncomingGif`) onto the slide: at
        once, as it is, if it fits the slide; else through the PICTURE box
        for a GIF (`GifSizeBox`), and once kept, selected. At 1/1 the GIF
        keeps its file. At a smaller size, it keeps its decimated frames."""
        s = self.session
        new_id = s.new_id()
        if not pic.asks():
            obj = from_asset(asset, new_id, at)
            s.commit_slide(s.current.add(obj), {obj.id})
            self.ed.set_tool("select")
            return

        def where(size):
            return at if at is not None else ((W - size.w) // 2, (H - size.h) // 2)

        def made(size):
            size = pic.sizes[size]
            whole = from_asset(asset, new_id, where(size))
            if size.n == 1:
                return whole
            cels = tuple(img.data for img in pic.at(size))
            return replace(whole, w=size.w, h=size.h, asset=None,
                           edited=Frames(size.w, size.h, cels, tuple(whole.times())))

        def deck_for(_bits, _gray, _dither, size, _blend):
            return s.base.with_slide(s.slide_no, s.current.add(made(size)))

        def done(*chosen):
            s.commit(deck_for(*chosen), {new_id})
            self.ed.set_tool("select")

        first = pic.sizes[pic.start]
        w, h = pic.frames[0].size
        self.photo_box(deck_for, done, starting(None), lambda: None, self.ed.view.box((*where(first), first.w, first.h)),
                       box=GifSizeBox, facts=f"{source} {w}x{h}, {len(pic.frames)} frames", sizes=pic.sizes,
                       colors=False, note="keeps the colors of every frame", size=pic.start,
                       size_notes=block_note(pic.block, pic.start))

    def import_photo(self, img: Image, name: str = "photo.png", source: str = "photo.jpg") -> None:
        """Pixels brought in as a JPEG's are once read (the tests and the
        screens bring in pixels made there, needing no Pillow)."""
        self.bring_in(lambda: img, name, source, noisy=True)

    def photo_colors(self) -> None:
        """Object > Image > Photo colors...: the box again, for the selected
        photo, starting at its colors."""
        s = self.session
        photo = s.selected_one(PHOTO)
        if photo is None:
            return

        def deck_for(bits, gray, dither, _size, _blend):
            return s.base.with_slide(s.slide_no, s.current.replace_obj(photo.with_colors(bits, gray, dither)))
        start = {"bits": photo.bits, "gray": photo.gray, "dither": photo.dither}
        self.photo_box(deck_for, lambda *c: s.commit(deck_for(*c)), start, photo.recovered,
                       self.ed.view.box(photo.box()), facts=f"photo {photo.w}x{photo.h}",
                       sizes=[Size("own", photo.w, photo.h)])

    def photo_background(self, img: Image, path: str, own: Optional[Callable] = None) -> None:
        """A JPEG's pixels as the slide's background, through the PICTURE
        box: a slide's worth of the photograph, which covers it
        (`read_picture`). A background is never resized, so its palette is
        put on here. `own`: the picture in the palette it was drawn in, as
        for `bring_in`; looked for first, beside the program, so that the
        box can start at `auto` if there is one."""
        s, name = self.session, self.base(path).rsplit(".", 1)[0] + ".png"
        own = cache(own if own is not None else lambda: autopal.drawn_in(img))

        def deck_for(bits, gray, dither, _size, _blend):
            if bits >= palette.AUTO:
                pic = palette.in_auto(img, own(), gray)
            else:
                pic = palette.reduced(img, bits, gray, dither)
            return deck_ops.set_background(s.base, s.slide_no, ImageBg(Asset.of_image(pic, name), path))

        def found(got):
            self.photo_box(deck_for, lambda *c: s.commit(deck_for(*c)), starting(got), own,
                           facts=self.base(path), sizes=[Size("fill", W, H)])
        working.run(self.ed, "PICTURE", f"reading {self.base(path)}", lambda report: own(), found,
                    lambda e: self.cannot_import(self.base(path), e))

    def import_dialog(self) -> None:
        def picked(path):
            name = self.base(path)
            try:
                data = self.fs.read(path)
            except OSError as e:
                self.cannot_import(name, e)
                return
            dialog.close()
            self.import_folder = posixpath.dirname(path)
            self.import_data(path, data)
        dialog = FileDialog(self.ed, "import", "SELECT IMAGE OR GIF FILE", self.import_folder,
                            "import", picked)
        self.push(dialog)

    def import_data(self, path: str, data: bytes, at=None) -> None:
        """Bring in the picture in the file `path`, whose contents are
        `data`, as File > Import does. `at`: its top-left corner (Paste
        here), else the middle of the slide."""
        name = self.base(path)
        stem = name.rsplit(".", 1)[0] + ".png"
        if jpeg.is_jpeg(data):
            self.bring_in(lambda: jpeg.read(data), stem, name, at, halved=jpeg.halved(data), shrink=jpeg.shrunk,
                          noisy=True)
        else:
            self.bring_in(lambda: clipboard.still_or_asset(data, name), stem, name, at, halved=False)

    def copied_picture(self) -> Optional[Tuple[str, bytes]]:
        """The one PNG, GIF or JPEG file that a file manager copied to the
        system clipboard, as its path and its contents. None for any other
        kind of file, for several files, and for a file that cannot be read."""
        path = self.ed.app.platform.get_clipboard_file()
        if path is None or not path.lower().endswith(PICTURES):
            return None
        try:
            return path, self.fs.read(path)
        except OSError:
            return None

    def background_dialog(self) -> None:
        """The file list for a background picture. On a slide whose picture
        came from a file that is still there, it starts at that file."""
        def picked(path):
            got = self.read_picture(path)
            if got is None:
                return
            dialog.close()
            self.import_folder = posixpath.dirname(path)
            if isinstance(got, Asset):
                self.ed.slides.set_background(ImageBg(got, path))
            else:
                self.photo_background(got.img, path, lambda: got.own)
        source = self.session.slide.background.source_file()
        here = pdeck.whole_path(source) and self.exists(source)
        folder = posixpath.dirname(source) if here else self.import_folder
        dialog = FileDialog(self.ed, "background", "BACKGROUND IMAGE", folder, "use", picked)
        if here:
            dialog.cd(folder, select=self.base(source))
        self.push(dialog)

    # -- export ------------------------------------------------------------------------------
    def export_dialog(self) -> None:
        """File > Export > All slides as PNGs: a folder and a scale. If any
        of the files it is about to write is already in the folder, it asks
        first, once for the whole export; Cancel goes back to the file
        list with nothing written."""
        def picked(folder):
            def go():
                dialog.close()
                self.export(folder, dialog.scale)
            there = self.already_there(self.export_paths(folder))
            if there:
                self.push(ask_replace(self.ed, self.base(there[0]), go, len(there)))
            else:
                go()
        dialog = FileDialog(self.ed, "export", "EXPORT PNGS", self.folder(), "export", picked)
        self.push(dialog)

    def slide_pictures(self, scale: int):
        """Each slide as RGB bytes at a whole-number scale, as it is at the
        start: a GIF shows its first frame."""
        for slide in self.session.deck.slides:
            rgb = render_slide(slide, 0).to_bytes()
            yield png.scale_rgb(W, H, rgb, scale) if scale > 1 else rgb

    def export_paths(self, folder: str) -> list:
        """The files All slides as PNGs writes into `folder`, one a slide,
        named after the deck: `deck-01.png`, `deck-02.png`, ..."""
        stem = self.stem()
        return [posixpath.join(folder, f"{stem}-{n + 1:02d}.png") for n in range(len(self.session.deck.slides))]

    def already_there(self, paths) -> list:
        """Those of these files (of one folder) that are there already."""
        return [p for p in paths if self.exists(p)]

    def export(self, folder: str, scale: int) -> bool:
        """Write one file a slide. If a file cannot be written, the export
        stops, and the message names that file and says how many of the
        files were written before it."""
        paths = self.export_paths(folder)
        written = 0
        try:
            for path, rgb in zip(paths, self.slide_pictures(scale)):
                self.fs.write(path, png.write_rgb(W * scale, H * scale, rgb))
                written += 1
        except OSError:
            if written == 0:
                done = "No pictures were written."
            elif written == 1:
                done = f"The first picture of {len(paths)} was written."
            else:
                done = f"The first {written} pictures of {len(paths)} were written."
            self.fail("CANNOT EXPORT",
                      f"{self.base(paths[written])} could not be written to "
                      f"{self.fs.display_path(folder)}. {done} Your deck is unchanged.")
            return False
        return True

    def deck_file_dialog(self, name: str, title: str, ending: str, then) -> None:
        """A folder for one file named after the deck, asked about first if
        it already exists; `then(path, dialog)` writes it."""
        def picked(folder):
            path = posixpath.join(folder, self.stem() + ending)
            self.close_then(dialog, path, lambda: then(path, dialog))
        dialog = FileDialog(self.ed, name, title, self.folder(), "export", picked)
        self.push(dialog)

    def export_pdf_dialog(self) -> None:
        """File > Export PDF: a folder and a scale, as for PNGs."""
        self.deck_file_dialog("export_pdf", "EXPORT PDF", ".pdf",
                              lambda path, dialog: self.export_pdf(path, dialog.scale))

    def export_pdf(self, path: str, scale: int) -> bool:
        """One page per slide, each page one picture of the slide at this
        scale, compressed without loss and marked not to be smoothed."""
        pages = [(W * scale, H * scale, rgb) for rgb in self.slide_pictures(scale)]
        return self.write_export(path, pdf.write(pages))

    def write_export(self, path: str, data: bytes) -> bool:
        """Write an exported file; on failure say so, and give False."""
        try:
            self.fs.write(path, data)
        except OSError:
            self.fail("CANNOT EXPORT",
                      f"{self.base(path)} could not be written to "
                      f"{self.fs.display_path(posixpath.dirname(path))}. Your deck is unchanged.")
            return False
        return True

    def export_html_dialog(self) -> None:
        """File > Export HTML: a folder, and no scale (the page takes the
        largest whole number that fits the screen it is shown on)."""
        self.deck_file_dialog("export_html", "EXPORT HTML", ".html",
                              lambda path, dialog: self.export_html(path))

    def export_html(self, path: str) -> bool:
        """One web page that plays the deck, as present mode does, and holds
        everything it shows: it loads nothing and sends nothing."""
        page = self.ed.app.web_page(self.stem()).encode("utf-8")
        return self.write_export(path, page)

    def gif_target(self):
        """The GIF Export GIF writes: the one selected, alone."""
        return self.session.selected_one(GIF)

    def gif_number(self, obj) -> int:
        """Which GIF of the deck it is, counting from the first slide."""
        n = 0
        for slide in self.session.deck.slides:
            for o in slide.objects:
                if GIF in o.props():
                    n += 1
                    if o.id == obj.id:
                        return n
        return n + 1

    def export_gif_dialog(self) -> None:
        """Export GIF: the selected GIF as a file of its own, as the slide
        plays it, its pixels made bigger by a whole number. A name is typed
        as for Save as; a file that already exists is asked about first."""
        obj = self.gif_target()
        if obj is None:
            return

        def picked(path):
            if not path.endswith(".gif"):
                path += ".gif"
            self.close_then(dialog, path, lambda: self.export_gif(obj, path, dialog.scale))
        dialog = FileDialog(self.ed, "export_gif", "EXPORT GIF", self.folder(), "export", picked,
                            name=f"{self.stem()}-gif{self.gif_number(obj)}", suffix=".gif", gif=obj)
        dialog.scale = 1                       # its own pixels, as it came
        self.push(dialog)

    def export_gif(self, obj, path: str, scale: int) -> bool:
        try:
            data = obj.as_file(scale)
        except gif.TooManyColors as e:
            counted = ", including transparent," if e.clear else ""
            self.push(note(self.ed, "EXPORT GIF", f"Frame {e.frame + 1} has {e.count} colors{counted} "
                           f"but a GIF can hold only 256. Nothing was written.", "file.export_gif"))
            return False
        return self.write_export(path, data)

    # -- export image ---------------------------------------------------------------------------
    def image_target(self):
        """What Export image writes: the selected objects, whatever they are."""
        objs = self.session.selected()
        return objs if objs and clipboard.picture(objs) is not None else None

    def export_image_dialog(self) -> None:
        """Export image: the selected objects as one picture file, PNG or
        JPEG as chosen with the radio buttons beside the list, their pixels
        made bigger by a whole number. Asked as Export GIF asks."""
        objs = self.image_target()
        if objs is None:
            return

        def picked(path):
            self.close_then(dialog, path, lambda: self.export_image(objs, path, dialog.scale))
        dialog = FileDialog(self.ed, "export_image", "EXPORT IMAGE", self.folder(), "export", picked,
                            name=f"{self.stem()}-image", formats=IMAGE_FORMATS,
                            image=clipboard.picture(objs))
        dialog.scale = 1                       # their own pixels, as on the slide
        self.push(dialog)

    def export_image(self, objs, path: str, scale: int) -> bool:
        """PNG keeps what is see-through around and in the objects; a JPEG
        has no see-through, so there they lie on the slide's background."""
        as_jpeg = path.lower().endswith(jpeg.ENDINGS)
        img = clipboard.picture(objs, self.session.slide.background if as_jpeg else None)
        if scale > 1:
            img = resample(img, img.w * scale, img.h * scale)
        try:
            data = jpeg.write(img) if as_jpeg else png.write_rgba(img)
        except jpeg.NeedsPillow:
            self.fail("CANNOT EXPORT", f"Pixel Deck needs Pillow to write {self.base(path)} as a JPEG. "
                      f"{jpeg.get_pillow()}, or export a PNG instead. Nothing was written.")
            return False
        return self.write_export(path, data)

    # -- quit ----------------------------------------------------------------------------------
    def quit(self) -> None:
        """File > Quit, and the window's close button. While the UNSAVED
        CHANGES box for quitting is open, a second request does nothing."""
        box = self.quit_box
        if box is not None and any(layer is box for layer in self.ed.app.stack):
            return
        self.quit_box = self.unless_unsaved(self.fs.quit)

    # -- what the file list shows -----------------------------------------------------------------
    def size_note(self, path: str) -> str:
        low = path.lower()
        try:
            if low.endswith(".pdeck"):
                n = pdeck.slide_count(self.fs.read(path))
                return f"{n} slide" + ("" if n == 1 else "s")
            if low.endswith((".pdf", ".html")):
                return ""                      # listed in Export PDF or HTML, to show what is there
            head = self.fs.read_head(path, HEAD_BYTES)
            if low.endswith(".png"):
                w, h = png.size(head)
            elif low.endswith(jpeg.ENDINGS):
                w, h = jpeg.size(head)
            else:
                w, h = gif.size(head)
            return f"{w}x{h}"
        except (OSError, ImageError, pdeck.DeckError):
            return ""

    def preview(self, path: str, pw: int, ph: int):
        low = path.lower()
        try:
            data = self.fs.read(path)
            if low.endswith(".pdeck"):
                deck = pdeck.loads(data)
                img = surface_image(render_slide(deck.slides[0], 0))
                pic, _k, n = preview_image(img, pw, ph)
                count = len(deck.slides)
                info = f"{count} slide" + ("" if count == 1 else "s")
            elif jpeg.is_jpeg(data):
                w, h = jpeg.size(data)
                pic, _k, n = preview_image(jpeg.read_preview(data, (pw, ph)), pw, ph)
                info, n = f"{w}x{h}", max(1, -(-w // pw), -(-h // ph))
            elif data[:6] in gif.SIGNATURES:
                first, count = gif.first(data)
                pic, _k, n = preview_image(first, pw, ph)
                info = f"{first.w}x{first.h}" + (f"  {count} frames" if count > 1 else "")
            else:
                w, h = png.size(data)
                if w * h > PREVIEW_PIXELS:
                    return None, f"{w}x{h}  too large to preview"
                pic, _k, n = preview_image(png.read(data), pw, ph)
                info = f"{w}x{h}"
            if n > 1:
                info += f"  {reduced_note(n)}"
            return pic, info
        except jpeg.NeedsPillow:
            return None, "needs Pillow"
        except (OSError, ImageError, pdeck.DeckError):
            return None, "cannot read"
