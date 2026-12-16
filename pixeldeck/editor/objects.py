"""What the Edit, Tools and Object menus do to the selection: the clipboard,
moving and rotating, groups, style, the text scale and font, GIF playback.

Each is a few lines over the plain functions of edit/ (ops.py, rotating.py,
clipboard.py): find what to act on, call the function, keep the result as
one undo step. What opens a picker is here too.
"""

from __future__ import annotations

from typing import Callable

from ..doc import pdeck, starts
from ..doc.objects import Bitmap
from ..doc.objects.base import ARROWS, DASHES, DITHER, FILL, GIF, INK, TEXT, TEXT_INK, WIDTH
from ..doc.style import NO_COLOR, visible
from ..edit import clipboard, ops, rotation
from ..pixels.geom import clip
from ..pixels.patterns import SOLID_BLACK, SOLID_WHITE, Ramp
from ..ui import theme as T
from ..ui.widgets import HELP
from .actions.object import ink_names, ink_title
from .dialogs.message import MessageBox, note
from .pickers.base import previewing
from .pickers.color import ColorPicker, drawing_colors, one_color, shape_colors
from .pickers.dither import DitherPicker
from .pickers.gradient import GradientPicker
from .pickers.outline import OutlineBox
from .pickers.playback import PlaybackBox
from .pickers.recolor import ReplaceColorBox
from .pickers.text import TextBox


OFF_PICTURE = "The selected pixels are not over the picture."
TOO_LONG = "The text on the clipboard is too long for one text object. Nothing was pasted."


class ObjectOps:
    def __init__(self, ed):
        self.ed = ed
        self.offered_png = None      # the picture this program last put on the system clipboard
        self.rotations = None            # rotations in a row on one selection (edit/rotation.py)

    @property
    def session(self):
        return self.ed.session

    @property
    def app(self):
        return self.ed.app

    # -- selection and clipboard ------------------------------------------------------------
    def typing(self):
        """The text being typed, if one is: the clipboard keys are then about
        its characters."""
        t = self.ed.typing
        return t if t is not None and t.obj is not None else None

    def inner(self):
        """What the clipboard keys are about before the selected objects,
        innermost first: the characters of the text being typed
        (tools/text.py), else what Select pixels has lifted or chosen while
        it is the tool (editor/pixelsel.py); None for the objects. Either
        copies, cuts, deletes and rotates what it holds itself."""
        t = self.typing()
        if t is not None:
            return t
        px = self.ed.pixels
        if self.session.tool == "marquee" and (px.lifted is not None or px.region is not None):
            return px
        return None

    def select_all(self) -> None:
        """Ctrl+A: while a text is typed, its characters; in a picture being
        edited with a tool that works on its pixels (the Pencil, Floodfill
        or Select pixels in any shape: a bitmap drawn in, a GIF's frame
        being edited, or a picture Select pixels has in hand), all its
        pixels, Select pixels then being the tool, in the shape it had
        last, so that what is selected can be moved, copied, deleted or
        filled (with the Pencil it would only fence the strokes in);
        anywhere else, every object on the slide."""
        s, ed = self.session, self.ed
        if self.typing():
            self.typing().select_all()
            return
        if ed.tool.draws_in_bitmaps and ed.pixels.select_whole():
            if s.tool != "marquee":
                ed.set_tool("marquee")     # what is selected stays (`Editor.set_tool`)
            return
        s.select(o.id for o in s.slide.visible_objects())

    def select_none(self) -> None:
        self.session.select(())

    def offer(self, img_at, objs=()) -> None:
        """Put a picture on the system clipboard for other programs, with
        the objects `objs` inside it for another Pixel Deck (clipboard.py,
        `offered`)."""
        if img_at is None:
            return
        self.offered_png = clipboard.offered(img_at[0], objs)
        self.app.platform.put_clipboard_image(self.offered_png)

    def copy(self) -> None:
        """Ctrl+C: the selected objects (or, with Select pixels, the picture's
        own pixels in its region, see-through where the region leaves out).
        Other programs get them as a picture, cropped at the slide's edge.
        Objects entirely off the slide are not cropped: without a picture,
        the system clipboard would keep its older contents, and Paste would
        paste those contents instead of the objects."""
        s = self.session
        inner = self.inner()
        if inner is not None:
            inner.copy(self)
            return
        # A picture edited in place is copied as it is kept in the deck: a
        # GIF and not its frame, and a rotated bitmap rotated.
        kept = s.kept_slide()
        objs = tuple(kept.find(o.id) or o for o in s.selected())
        self.offer(clipboard.flatten(objs) or clipboard.flatten(objs, whole=True), objs)
        s.clipboard = objs                         # only once the copy has succeeded

    def copy_bitmap(self) -> None:
        """Copy as bitmap: the selected objects drawn into one bitmap,
        see-through around them; pasting gives that bitmap."""
        self.copy_pixels(clipboard.flatten(self.session.selected()))

    def screenshot(self) -> None:
        """Edit > Screenshot: the whole screen as it is shown, menus and the
        pointer included, as a 320x180 bitmap for Paste."""
        self.copy_pixels(clipboard.slide_pixels(self.app.frame(), clipboard.SLIDE))

    def copy_pixels(self, got) -> None:
        if got is not None:
            self.session.clipboard = (Bitmap.from_image(*got, 0),)
            self.offer(got)

    def copy_text(self, text: str) -> bool:
        """Characters onto the system clipboard as text. False if there are
        none: then what was copied before stays."""
        if text:
            self.app.platform.put_clipboard_text(text)
        return bool(text)

    def cut(self) -> None:
        inner = self.inner()
        if inner is not None:
            inner.cut(self)
            return
        self.copy()
        self.delete()

    def delete(self) -> None:
        s = self.session
        inner = self.inner()
        if inner is not None:
            inner.delete(self)
        elif s.selected():
            s.commit_slide(ops.delete(s.current, s.selection), ())

    def clear_marquee(self, copied: bool) -> None:
        """Del or Ctrl+X while Select pixels has a region: the pixels in it
        are cleared in the picture at hand, as one undo step. It never
        deletes an object. Where it can clear nothing, it says why."""
        if self.ed.pixels.paint(NO_COLOR):
            return
        ending = "The pixels were copied; nothing was cleared." if copied else "Nothing was changed."
        self.app.stack.push(note(self.ed, "SELECT PIXELS", f"{OFF_PICTURE} {ending}", "tool.marquee"))

    def pick_pixels_color(self) -> None:
        """C while Select pixels has a region: the selected pixels filled
        with one color, shown as it is chosen; Enter keeps it as one undo
        step, the same for a bitmap and a GIF's frame. It starts from the
        foreground drawing color."""
        ed, s = self.ed, self.session
        chosen = ed.pixels
        chosen.put_down()
        if chosen.over_picture() is None:
            self.app.stack.push(note(ed, "SELECT PIXELS", f"{OFF_PICTURE} Nothing was changed.", "tool.marquee"))
            return

        def apply(col):
            slide = chosen.painted_slide(col)
            s.set_preview(s.base.with_slide(s.slide_no, slide) if slide is not None else None)

        def done(col):
            chosen.paint(col)

        fg = tuple(s.style.ink) if s.style.ink is not None else tuple(T.INK)
        self.app.stack.push(ColorPicker.single(ed, "FILL WITH COLOR", fg, self.app.picker_at(), apply, done,
                                               s.cancel_preview))

    def paste(self, at=None) -> None:
        """Ctrl+V, in this order: a picture another program put on the
        system clipboard since this program last copied, or a picture file
        that a file manager copied there (brought in as File > Import
        brings it in); text that is there,
        as a new text object in the current font, color and scale; or else
        what this program copied (which took the system clipboard over, so
        no older text is left on it).
        `at`: the slide pixel to paste at (Paste here), else the middle of
        the slide, or beside the originals."""
        s = self.session
        if at is None and (self.ed.gif_editing is not None or self.ed.pixels.pastes_here()):
            self.paste_into_picture()
            return
        if self.typing():
            # While a text is typed, Ctrl+V types the system clipboard's
            # text at the cursor, as one undo step, and nothing else. While
            # the clipboard holds the picture that this program offered,
            # nothing newer was copied, and reading text would read the
            # picture's bytes as text (tkinter does that): nothing is typed.
            data = self.app.platform.get_clipboard_image()
            if data is not None and data == self.offered_png:
                return
            if not self.typing().paste(clipboard.clean_text(self.app.platform.get_clipboard_text())):
                self.app.stack.push(note(self.ed, "CANNOT PASTE", TOO_LONG))
            return
        data = self.app.platform.get_clipboard_image()
        ours = data is not None and data == self.offered_png
        copied = None if ours else self.ed.files.copied_picture()
        if copied is not None:
            self.ed.files.import_data(*copied, at)
            return
        if data is not None and not ours:
            objs = clipboard.objects_in(data)       # objects copied in another Pixel Deck
            if objs is not None:
                self.add_copies(list(objs), *ops.paste_offset(s.current, objs, at))
                return
            if clipboard.a_picture(data):
                # Looked at beside the program, and through the PICTURE box if
                # it is too large or has many colors (editor/files.py).
                self.ed.files.bring_in(lambda: clipboard.still_or_asset(data), "pasted.png", "pasted", at,
                                       failed=lambda _e: self.paste_rest(at, ours))
                return
        self.paste_rest(at, ours)

    def paste_rest(self, at, ours: bool) -> None:
        """Paste, when no picture from another program is pasted: text from
        the system clipboard, or else what this program copied."""
        s = self.session
        obj = None
        # Our own picture on the system clipboard means nothing newer was copied
        # elsewhere. Reading text then would read the picture's bytes as text
        # (tkinter does that), so it is not read.
        if not ours:
            text = clipboard.clean_text(self.app.platform.get_clipboard_text())
            if text:
                obj = clipboard.pasted_text(text, s.font, s.sx, s.sy, s.style.with_(), s.new_id(), at, s.smooth,
                                            s.line_gap)
                if not pdeck.fits(obj):            # too large: a deck that held it could not be opened again
                    self.app.stack.push(note(self.ed, "CANNOT PASTE", TOO_LONG))
                    return
        if obj is not None:
            s.commit_slide(s.current.add(obj), {obj.id})
            return
        objs = list(s.clipboard)
        if objs:
            self.add_copies(objs, *ops.paste_offset(s.current, objs, at))

    def paste_into_picture(self) -> None:
        """Ctrl+V while a GIF's frames are edited, or with the Pencil, Floodfill
        or Select pixels in a bitmap: the picture lands in the frame showing,
        or in the bitmap, as pixels Select pixels has lifted (it becomes the
        tool), which the arrow keys and a drag
        move and Enter puts down. It keeps its place when that is over the
        picture, else it lands in the picture's middle."""
        s, ed = self.session, self.ed
        data = self.app.platform.get_clipboard_image()
        if data is None:                          # a PNG or GIF file that a file manager copied
            copied = self.ed.files.copied_picture()
            data = copied[1] if copied is not None and clipboard.a_picture(copied[1]) else None
        objs = list(s.clipboard)
        if data is not None and data != self.offered_png:
            obj = clipboard.pasted(data, 0)
            objs = [obj] if obj is not None else objs
        got = clipboard.flatten(objs, whole=True)
        if ed.gif_editing is not None:
            ed.gif_editing.stop()
        pic = s.working if ed.sketching is not None else None
        if got is None or pic is None:
            return
        img, x, y = got
        if clip((x, y, img.w, img.h), pic.box()) is None:
            fx, fy, fw, fh = pic.box()
            x, y = fx + (fw - img.w) // 2, fy + (fh - img.h) // 2
        if s.tool != "marquee":
            ed.set_tool("marquee")
            if ed.sketching is None:                   # the Pencil's or Floodfill's bitmap: still at hand
                ed.work_in(s.selected()[0])
        ed.pixels.lift_pasted(img, x, y)

    def duplicate(self) -> None:
        self.add_copies(self.session.selected(), ops.PASTE_OFFSET, ops.PASTE_OFFSET)

    def add_copies(self, objs, dx: int, dy: int) -> None:
        """Paste copies of `objs`. An object that the deck could not save is
        left out (`pdeck.savable`)."""
        objs = [o for o in objs if pdeck.savable(o)]
        if not objs:
            return
        s = self.session
        s.commit_slide(*ops.add_copies(s.current, objs, dx, dy, s.new_id()))

    def move_selection(self, dx: int, dy: int) -> None:
        """An arrow key: the selection moves a pixel. A run of presses the
        same way is one undo step (`Session.commit_nudge`)."""
        s = self.session
        s.commit_nudge(ops.move(s.current, s.selection, dx, dy), (dx, dy), self.ed.app.now)

    # -- rotating and groups -----------------------------------------------------------------
    def rotate_selection(self, angle: int = 0, flip: str = "") -> None:
        """Rotate each selected object about its own middle, or mirror it
        ("across": left to right, "down": top to bottom)."""
        s = self.session
        inner = self.inner()
        if inner is not None and inner.rotate(angle // 90, flip):
            return                                 # the marquee's pixels, not the object
        slide, self.rotations = rotation.rotate(s.current, s.slide_no, s.selected(), self.rotations, angle, flip)
        s.commit_slide(slide)

    def can_group(self) -> bool:
        return ops.can_group(self.session.selected())

    def group_or_ungroup(self) -> None:
        """Ctrl+G: several objects become one group; a group on its own comes
        apart again."""
        s = self.session
        got = ops.group_or_ungroup(s.current, s.selection, s.new_id())
        if got is not None:
            s.commit_slide(*got)

    def merge(self) -> None:
        """Object > Fuse into bitmap: the selection becomes one bitmap."""
        s = self.session
        got = ops.merge(s.current, s.selection, s.new_id())
        if got is not None:
            s.commit_slide(*got)

    def to_bitmaps(self) -> None:
        """Object > Image > Convert to bitmap: each selected photo becomes a
        bitmap that looks just as it does, to draw in; its colors can no
        longer be chosen again, nor its dither follow its size."""
        s = self.session
        s.commit_slide(ops.to_bitmaps(s.current, s.selection))

    def ask_to_convert(self, then: Callable[[bool], None]) -> None:
        """A photo is about to be drawn in: ask first, since it must become
        a bitmap for that. `then(True)` once it is one; `then(False)` if
        the author would rather keep it a photo."""
        def chosen(n):
            if n == 0:
                self.to_bitmaps()
            then(n == 0)
        self.app.stack.push(MessageBox(
            self.ed, "CONVERT TO BITMAP?",
            "A photo cannot be edited. Convert it to a bitmap to edit it.",
            ["&Convert", "&Keep photo"], chosen, [("←→", "choose"), ("Enter", "ok"), HELP],
            help_name="dialog.convert"))

    # -- style --------------------------------------------------------------------------------
    def style_target(self, prop: str = ""):
        """The style the Object menu shows as chosen: that of the first
        selected object (or group member) that has the property `prop`."""
        for top in self.session.selected():
            for o in top.walk():
                if o.members is None and o.style is not None and (not prop or prop in o.props()):
                    return o.style
        return self.session.style

    def remember_style(self, obj) -> None:
        """A new object takes the style of the last object drawn or styled,
        except for its two colors: those are the drawing colors, which
        change only when the user chooses a color (`Session.bg_ink`)."""
        if obj is None:
            return
        s = self.session
        d = obj.defaults()
        if "style" in d:
            keep = dict(ink=s.style.ink, fill=s.style.fill, gradient=d["style"].gradient)
            if FILL not in obj.props():      # an object without an interior leaves the dither and gradient as they are too
                keep.update(fill2=s.style.fill2, pattern=s.style.pattern, gradient=s.style.gradient)
            s.style = d["style"].with_(**keep)
        s.font, s.sx, s.sy = d.get("font", s.font), d.get("sx", s.sx), d.get("sy", s.sy)
        s.smooth = d.get("smooth", s.smooth)
        s.line_gap = d.get("line_gap", s.line_gap)

    def restyling(self, prop: str, values: Callable):
        """(apply, done, cancel) for a picker that restyles the selection:
        `values(*chosen)` gives the style values to set on every selected
        object that has the property `prop`."""
        return self.restyling_with(lambda slide, sel, v: ops.restyle(slide, sel, prop, **v), values)

    def restyling_with(self, restyle: Callable, values: Callable = lambda v: v, to_style: Callable = lambda v: v):
        """`restyling`, for a box that sets several properties at once:
        `restyle(slide, selection, values)` (edit/ops.py) gives the slide
        and the last object restyled; what `to_style(values)` keeps of them
        becomes the style of the next object too."""
        s = self.session

        def restyled(*chosen):
            return restyle(s.current, s.selection, values(*chosen))

        def remember(*chosen):
            s.style = s.style.with_(**to_style(values(*chosen)))
            self.remember_style(restyled(*chosen)[1])

        return previewing(s, lambda *chosen: s.base.with_slide(s.slide_no, restyled(*chosen)[0]), remember)

    def shape_kind(self):
        """"rect", "circle" or "polygon" if what is colored has both an
        outline and an interior: every selected object or group member is
        a rectangle, circle or closed polygon, or the tool makes one. None
        otherwise."""
        if FILL in self.ed.next_props():
            makes = [self.ed.tool.makes]
        else:
            makes = [type(o) if FILL in o.props() else None for o in self.leaves()]
        if not makes or None in makes:
            return None
        kinds = {cls.TYPE for cls in makes}
        return kinds.pop() if len(kinds) == 1 else "rect"

    def leaves(self) -> list:
        """The selected objects, each group taken apart into its members."""
        return [o for top in self.session.selected() for o in top.walk() if o.members is None]

    # -- the color chooser -------------------------------------------------------------------
    def color_target(self, interior: bool = False):
        """What `C` colors now (pickers/color/targets.py), the first of these
        that applies:

        * the Pencil or the Floodfill tool is active: the drawing colors;
        * a text object is being typed: its color (shown by a kept-open
          chooser only, since `C` types the letter);
        * every selected object is a text object: their color;
        * the selection has a rectangle, circle or closed polygon: the
          outline and the interior. The outline color goes to every selected
          object with an outline, a line color or a text color, and the
          interior color to every selected object with an interior;
        * the selection has lines or open polygons, and perhaps text
          objects, but no shape: their one color;
        * nothing is selected, and the tool makes a rectangle, circle or
          polygon: the next shape's outline and interior; a line or a text
          object: the next object's color;
        * anything else (nothing, or only bitmaps and GIFs selected): the
          drawing colors.

        Interior > Color... (`interior`) skips the first two rules, so that
        it reaches the selected shapes whichever tool is active."""
        ed, s = self.ed, self.session
        if ed.tool.paints and not interior:
            return drawing_colors(s)
        typing = ed.typing.obj if ed.typing is not None and not interior else None
        if typing is not None:
            return one_color("TEXT COLOR", typing.style.ink, of=("typing", typing.id))
        objs = self.leaves()
        of = ("selection", s.slide_no, s.selection)
        if objs and all(TEXT_INK in o.props() for o in objs):
            return one_color("TEXT COLOR", self.shown_color({TEXT_INK}, "ink"),
                             *self.restyling(TEXT_INK, lambda col: {"ink": col}), of=of + ("text",))
        kinds = {type(o).TYPE for o in objs if FILL in o.props()}
        ink = self.shown_color({WIDTH, TEXT_INK, INK}, "ink")
        if kinds:
            fill, kind = self.shown_color({FILL}, "fill"), kinds.pop() if len(kinds) == 1 else "rect"

            def values(outline, fill, touched):
                return {k: v for k, v, n in (("ink", outline, 0), ("fill", fill, 1)) if n in touched}

            return shape_colors(kind, ink, fill, self.shape_which(fill),
                                *self.restyling_with(ops.restyle_colors, values), of=of + (kind,),
                                remember=self.remember_shape)
        texts = any(TEXT_INK in o.props() for o in objs)
        if texts or any(WIDTH in o.props() for o in objs):
            title = "LINE COLOR" if ink_names(ed) == {"Line"} and not texts else "OUTLINE COLOR"
            return one_color(title, ink,
                             *self.restyling_with(ops.restyle_colors, lambda col: {"ink": col}), of=of + ("ink",))
        nxt = ed.next_props()
        if FILL in nxt:
            kind = ed.tool.makes.TYPE

            def keep(outline, fill, touched):
                # A new interior color makes the next shape's interior a plain color (`ops.restyle_colors`).
                plain = {"pattern": "solid"} if 1 in touched else {}
                s.style = s.style.with_(**{k: v for k, v, n in (("ink", outline, 0), ("fill", fill, 1))
                                          if n in touched}, **plain)

            return shape_colors(kind, s.style.ink, s.style.fill, self.shape_which(s.style.fill), done=keep,
                                session=True, of=("next", kind), remember=self.remember_shape)
        if WIDTH in nxt or TEXT_INK in nxt:
            def keep_ink(col):
                s.style = s.style.with_(ink=col)

            return one_color(ink_title(ed, TEXT_INK if TEXT_INK in nxt else WIDTH), s.style.ink, done=keep_ink,
                             session=True, of=("next", s.tool))
        return drawing_colors(s)

    def shape_which(self, fill) -> int:
        """The color that a chooser of a shape's colors selects first: the
        one the user selected last in a chooser of two colors (`color_last`);
        before the user has selected one, the interior of a filled shape and
        the outline of a hollow shape."""
        last = self.session.color_last
        if last is not None:
            return last
        return 1 if visible(fill) else 0

    def remember_shape(self, which: int) -> None:
        """The user selected the outline (0) or the interior (1) in a chooser
        of a shape's colors: the next chooser of two colors selects it first."""
        self.session.color_last = which

    def shown_color(self, props: set, name: str):
        """The color that a box shows for the selected objects (or group
        members) that have any of `props`: their `name` (ink or fill), if
        all of them have the same; otherwise the next object's, which is a
        drawing color."""
        values = {getattr(o.style, name) for o in self.leaves() if o.style is not None and props & o.props()}
        return values.pop() if len(values) == 1 else getattr(self.session.style, name)

    def pick_color(self, interior: bool = False) -> None:
        """`C`, Tools > Colors... and Interior > Color... (`interior`, which
        also selects the interior): the color chooser for what `C` colors
        (`color_target`). A chooser kept open beside the editor gets the
        keys instead."""
        target = self.color_target(interior)
        interior = interior and target.form == "shape"
        kept = self.kept_chooser()
        if kept is not None:
            kept.take_keys()
            if interior:
                if kept.target.of != target.of:      # the Pencil is active, and a shape is selected
                    kept.aim(target)
                    kept.before = list(kept.held)
                kept.select(1)
            return
        if interior:
            target.which = 1
            target.remember(1)
        self.app.stack.push(ColorPicker(self.ed, target, self.app.picker_at(), self.color_target))

    def kept_chooser(self):
        """The color chooser kept open beside the editor, if one is."""
        return next((layer for layer in self.app.stack if isinstance(layer, ColorPicker) and layer.kept), None)

    def pick_outline(self) -> None:
        """Object > Outline... (Line... for lines): the outline's color,
        width, dashes and arrow ends in one box, for the selected objects
        that have each, or for the next object the tool makes."""
        ed, s = self.ed, self.session
        nxt = ed.next_props()

        def has(prop):
            return prop in nxt or any(prop in o.props() for o in ed.targets())

        rows = ["color", "width"] + [row for row, prop in (("dashes", DASHES), ("arrows", ARROWS)) if has(prop)]
        kind = self.shape_kind()
        start = self.style_target(WIDTH).with_(            # the colors as the color chooser shows them
            ink=self.shown_color({WIDTH}, "ink"),
            fill=self.shown_color({FILL}, "fill") if kind is not None else None,
            dash=self.style_target(DASHES).dash,
            arrow_start=self.style_target(ARROWS).arrow_start, arrow_end=self.style_target(ARROWS).arrow_end)
        line = ink_names(ed) == {"Line"}
        kw = dict(color_title=ink_title(ed, WIDTH), kind=kind)
        title = "LINE" if line else "OUTLINE"
        if WIDTH in nxt:                         # the style of the next object: nothing on the slide changes
            def keep(values):
                s.style = s.style.with_(**values)
            ed.app.stack.push(OutlineBox(ed, title, start, rows, self.app.picker_at(), done=keep, **kw))
            return

        ed.app.stack.push(OutlineBox(ed, title, start, rows, self.app.picker_at(),
                                     *self.restyling_with(ops.restyle_outline), **kw))

    def pick_dither(self) -> None:
        st = self.style_target()
        self.app.stack.push(DitherPicker(
            self.ed, st.fill or st.ink or T.INK, st.fill2, st.pattern, self.app.picker_at(),
            *self.restyling("dither", lambda a, b, p: {"fill": a, "fill2": b, "pattern": p})))

    def pick_gradient(self) -> None:
        """Object > Interior > Gradient...: the Gradient box for the interiors
        of the selected rectangles, circles and closed polygons, or of the
        next one that the tool draws. It starts from their gradient, or
        from their interior's colors: the interior color, then the dither's
        second color or the outline color."""
        st = self.style_target(DITHER)
        ramp = st.gradient
        if ramp is None:
            first = st.fill or st.ink or T.INK
            second = next((c for c in (st.fill2, st.ink) if c is not None and c != first),
                          SOLID_WHITE if first[:3] == SOLID_BLACK[:3] else SOLID_BLACK)
            ramp = Ramp((first, second))
        self.app.stack.push(GradientPicker(
            self.ed, ramp, None, self.app.picker_at(),
            *self.restyling(DITHER, lambda r, _kept: {"fill": r.colors[0], "gradient": r})))

    # -- text and GIFs ------------------------------------------------------------------------
    def text_scale(self, dx, dy) -> None:
        s = self.session
        if self.ed.typing is not None:
            obj = self.ed.typing.obj
            if obj is not None:
                new = ops.scaled_text(obj, dx, dy)
                self.ed.typing.set_obj(new)
                s.sx, s.sy = new.sx, new.sy
            return
        if TEXT in self.ed.next_props():       # the scale of the next text
            s.sx, s.sy = ops.scaled(s.sx, s.sy, dx, dy)
            return
        slide, last = ops.text_scale(s.current, s.selection, dx, dy)
        if last is not None:
            s.sx, s.sy = last.sx, last.sy
            s.commit_slide(slide)

    def pick_text(self) -> None:
        """Object > Text style...: the color, font, scale and alignment of the
        selected texts in one box (a group of texts: its color), or the
        color, font and scale of the next text the Text tool makes."""
        ed, s = self.ed, self.session
        if TEXT_INK in ed.next_props():          # the style of the next text: nothing on the slide changes
            def keep(values):
                if "ink" in values:
                    s.style = s.style.with_(ink=values["ink"])
                s.font, s.sx, s.sy = values.get("font", s.font), values.get("sx", s.sx), values.get("sy", s.sy)
                s.smooth = values.get("smooth", s.smooth)
                s.line_gap = values.get("line_gap", s.line_gap)
            start = dict(ink=s.style.ink, font=s.font, sx=s.sx, sy=s.sy, smooth=s.smooth, line_gap=s.line_gap,
                         align="left")
            ed.app.stack.push(TextBox(ed, start, ["color", "font", "wide", "tall", "spacing", "pixels"],
                                      self.app.picker_at(), done=keep))
            return
        texts = [o for o in s.selected() if TEXT in o.props()]   # not those inside a group
        first = texts[0] if texts else None
        start = dict(ink=self.shown_color({TEXT_INK}, "ink"),
                     font=first.font if first else s.font, sx=first.sx if first else s.sx,
                     sy=first.sy if first else s.sy, smooth=first.smooth if first else s.smooth,
                     line_gap=first.line_gap if first else s.line_gap, align=first.align if first else "left")
        rows = ["color"] + (["font", "wide", "tall", "spacing", "pixels", "justify"] if first else [])

        def only_ink(values):                    # a text's font and scale are no part of a style
            return {"ink": values["ink"]} if "ink" in values else {}

        ed.app.stack.push(TextBox(ed, start, rows, self.app.picker_at(),
                                  *self.restyling_with(ops.restyle_text, to_style=only_ink)))

    def pick_recolor(self) -> None:
        """Object > Image > Replace color...: every pixel of one color made
        another, in the selected bitmaps and in every frame of the selected
        GIFs, as one step. It starts from the two drawing colors: the left
        button's (which Ctrl+click with the Pencil takes from the picture)
        becomes the right button's."""
        s = self.session
        fg = tuple(s.style.ink) if s.style.ink is not None else tuple(T.INK)
        counted = {}

        def count(old, new):                   # how many pixels have the color `old`
            if old not in counted:
                counted[old] = ops.recolor(s.current, s.selection, old, old)[1]
            return counted[old]

        box = ReplaceColorBox(self.ed, fg, tuple(s.bg_ink), self.app.picker_at(), count, *previewing(
            s, lambda old, new: s.base.with_slide(s.slide_no, ops.recolor(s.current, s.selection, old, new)[0])))
        self.app.stack.push(box)
        box.changed()                          # shown on the slide from the start, if Preview is checked

    def pick_playback(self) -> None:
        """Object > Image > GIF playback...: how the selected GIFs play, their
        way of playing, speed, the frame they hold and the click that starts
        them, in one box, starting from the first of them. Hold offers the
        frames every one of them has. Start offers Click 1 through one past
        the slide's highest number (as far as the highest for a GIF that has
        a number already), and only Immediately for several GIFs."""
        s = self.session
        gifs = [o for o in s.selected() if GIF in o.props()]
        first = gifs[0]
        start = dict(mode=first.mode, speed=first.speed, hold=first.hold,
                     start=first.start if first.start > 0 and first.hold <= 0 else 0)
        top = starts.highest(s.current)
        self.app.stack.push(PlaybackBox(self.ed, start, self.app.picker_at(), *previewing(
            s, lambda values: s.base.with_slide(s.slide_no, ops.set_gif(s.current, s.selection, **values))),
            frames=min(o.frame_count() for o in gifs),
            clicks=top if start["start"] else top + 1, several=len(gifs) > 1))
