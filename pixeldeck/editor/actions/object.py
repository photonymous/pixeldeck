from ...doc.objects.base import BLENDED, DISTORT, DITHER, FILL, FRAMES, GIF, INTERP, ORIGINAL_SIZE, PHOTO, POINTS, QR, TEXT_INK, \
    TEXT, WIDTH
from ...edit import ops
from ..qrbox import open_box
from .registry import action, on_selection


def _any(ed):
    return bool(ed.session.selected())


def _for_background(ed) -> bool:
    """Is any object selected other than the slide's title?"""
    s = ed.session
    return bool(ops.for_background(s.slide, s.selection))


def _rotatable(ed):
    """Rotating and flipping: in a picture worked in from inside, only the
    pixels Select pixels holds, never the whole object (`Editor.in_picture`)."""
    return ed.objects.inner() is not None if ed.in_picture() else _any(ed)


# The stacking order is the object's even from inside a picture (a drawing
# put above or below the one it is traced from), and what is chosen in it stays.
_ORDER = dict(applies=_any, takes_turns=True)



def ink_names(ed) -> set:
    """What the outline is called for what is selected: "Line" for a line
    or an open polygon, "Outline" for a shape's."""
    names = {o.ink_name() for top in ed.session.selected() for o in top.walk()
             if o.members is None and WIDTH in o.props()}
    if not names and WIDTH in ed.next_props():
        names = {ed.tool.makes.INK_NAME}           # the next object the tool makes
    return names


def outline_label(ed) -> str:
    """Object > Outline..., or Line... for lines (and open polygons) only."""
    return "&Line..." if ink_names(ed) == {"Line"} else "Out&line..."


def ink_title(ed, prop: str) -> str:
    """The color chooser's heading: LINE COLOR, OUTLINE COLOR, TEXT COLOR."""
    if prop == TEXT_INK:
        return "TEXT COLOR"
    return "LINE COLOR" if ink_names(ed) == {"Line"} else "OUTLINE COLOR"


action("obj.order", "&Order", applies=_any, sub="order", run=lambda ed: None)
action("obj.top", "Raise to &top", "}", **_ORDER, run=on_selection(ops.order, "top"))
action("obj.raise", "&Raise", "]", **_ORDER, run=on_selection(ops.order, "up"))
action("obj.lower", "&Lower", "[", **_ORDER, run=on_selection(ops.order, "down"))
action("obj.bottom", "Lower to &bottom", "{", **_ORDER, run=on_selection(ops.order, "bottom"))
# Transform: rotating, mirroring, and a picture's four corners (Distort, below). Its letter is R, as it
# was when the submenu was Rotate: T is Cut's in the right-click menus.
action("obj.transform", "T&ransform", applies=_rotatable, sub="transform", run=lambda ed: None)
action("rotate.right", "Rotate &right", "Ctrl+R", applies=_rotatable,
       run=lambda ed: ed.objects.rotate_selection(90), help="obj.rotate", on_pixels=True)
action("rotate.left", "Rotate &left", "Ctrl+L", applies=_rotatable,
       run=lambda ed: ed.objects.rotate_selection(-90), help="obj.rotate", on_pixels=True)
action("rotate.half", "Rotate &180 degrees", applies=_rotatable, run=lambda ed: ed.objects.rotate_selection(180),
       help="obj.rotate", on_pixels=True)
action("rotate.across", "Flip &horizontal", applies=_rotatable,
       run=lambda ed: ed.objects.rotate_selection(flip="across"), help="obj.rotate", on_pixels=True)
action("rotate.down", "Flip &vertical", applies=_rotatable,
       run=lambda ed: ed.objects.rotate_selection(flip="down"), help="obj.rotate", on_pixels=True)
def _untransformable(ed) -> bool:
    """Would Untransform change any of what is selected?"""
    return any(o.original() != o for o in ed.session.selected())


action("obj.untransform", "&Untransform", applies=_untransformable, run=on_selection(ops.untransform))
# Crop to slide: the pixels of each selected picture that lie outside the slide removed. The
# picture is arranged first, at 1x or in the 50% view, which shows what lies outside the slide.
action("obj.crop", "Crop to &slide", needs=ORIGINAL_SIZE,
       applies=lambda ed: ed.gif_editing is None and any(ops.can_crop(o) for o in ed.session.selected()),
       run=on_selection(ops.crop_to_slide))
action("obj.merge", "&Fuse into bitmap", applies=_any, run=lambda ed: ed.objects.merge())
action("obj.to_background", "Fuse into bac&kground", applies=_for_background,
       run=on_selection(ops.fuse_into_background))
action("obj.tile_background", "Tile &as background", applies=_for_background,
       run=on_selection(ops.tile_as_background))
# The kinds' submenus: the same in the Object menu and in a right-click menu.
action("obj.outline", "Out&line...", needs=WIDTH, run=lambda ed: ed.objects.pick_outline(),
       label_for=outline_label, styles_next=True)
action("obj.fill_menu", "I&nterior", needs=FILL, sub="fill", run=lambda ed: None, styles_next=True)
action("obj.text", "Text &style...", needs=TEXT_INK, run=lambda ed: ed.objects.pick_text(), styles_next=True)
action("obj.image", "&Image", needs=ORIGINAL_SIZE, sub="image", run=lambda ed: None)
# Interior
action("obj.fill", "&Color...", "C", bind=False, needs=FILL, run=lambda ed: ed.objects.pick_color(interior=True),
       styles_next=True)
action("obj.dither", "&Dither...", needs=DITHER, run=lambda ed: ed.objects.pick_dither(), styles_next=True)
action("obj.gradient", "&Gradient...", needs=DITHER, run=lambda ed: ed.objects.pick_gradient(), styles_next=True)
# A polygon's points and sides: gone into, as a text is typed in (`Editor.step_in`)
action("obj.edit_points", "Edit &points", "Enter", needs=POINTS, run=lambda ed: ed.step_in(), half_view=False)
# Text: its color, font, scale and alignment are in the Text style box
action("obj.edit_text", "Edit te&xt", "Enter", needs=TEXT, run=lambda ed: ed.edit_selected_text(),
       half_view=False)
# A QR code: its text and error correction level, in the QR CODE box (editor/qrbox.py)
action("obj.edit_qr", "Edit &QR code...", "Enter", needs=QR, applies=lambda ed: ed.session.selected_one(QR) is not None,
       run=lambda ed: open_box(ed, ed.session.selected_one(QR)), half_view=False)
def group_label(ed) -> str:
    objs = ed.session.selected()
    return "Un&group" if len(objs) == 1 and objs[0].members is not None else "&Group"


action("obj.group", "&Group", "Ctrl+G", applies=lambda ed: ed.objects.can_group(),
       run=lambda ed: ed.objects.group_or_ungroup(), label_for=group_label)
action("obj.gif", "GIF &playback...", needs=GIF, run=lambda ed: ed.objects.pick_playback())
# A photo: its colors chosen again (Enter, as a text is edited), or made a bitmap to draw in.
action("obj.photo_colors", "Photo &colors...", "Enter", needs=PHOTO,
       applies=lambda ed: ed.session.selected_one(PHOTO) is not None, run=lambda ed: ed.files.photo_colors())
action("obj.to_bitmap", "Convert to &bitmap", needs=PHOTO, run=lambda ed: ed.objects.to_bitmaps())
action("obj.recolor", "Replace co&lor...", "Shift+R", needs=FRAMES, run=lambda ed: ed.objects.pick_recolor(),
       while_sketching=True)
# Gray while Select pixels has pixels selected: the outline is the entire picture's.
action("obj.draw_outline", "Draw &outline...", "Shift+O", needs=FRAMES, applies=lambda ed: ed.pixels.region is None,
       run=lambda ed: ed.objects.pick_draw_outline(), while_sketching=True)
# A picture's four corners, dragged apart with the Select tool (tools/select.py); Untransform puts them
# back. It is in the Transform submenu, after the rotations and the flips.
action("obj.distort", "&Distort", needs=DISTORT,
       applies=lambda ed: ed.gif_editing is None and ed.session.selected_one(DISTORT) is not None,
       run=lambda ed: ed.distort_selected(), half_view=False)


# -- a GIF's frames (editor/gifedit.py) --------------------------------------------------------------
def _one_to_edit(ed) -> bool:
    return ed.gif_editing is None and ed.session.selected_one(FRAMES) is not None


# A bitmap: edited as a GIF of one frame, from a menu only; its Enter draws in it (the Pencil).
action("obj.edit_frames", "Edit fra&mes", "Enter", needs=FRAMES, key_needs=GIF, applies=_one_to_edit,
       run=lambda ed: ed.edit_frames(), half_view=False)
action("obj.frames", "Fram&es", needs=FRAMES, sub="frames", run=lambda ed: None)
# Each starts the editing of a GIF that is not being edited; none ends it.
def _frame(name, label, shortcut="", do=None, run=None, needs=GIF, applies=lambda ed: ed.frames.can(), **kw):
    """A Frames action: `do(editing)`, or `run(ed)`."""
    action(name, label, shortcut, needs=needs, applies=applies, while_sketching=True, half_view=False,
           run=run or (lambda ed: ed.frames.do(do)), **kw)


_frame("frame.next", "&Next frame", ".", lambda ge: ge.step(1))
_frame("frame.previous", "&Previous frame", ",", lambda ge: ge.step(-1))
_frame("frame.play", "Pla&y", do=lambda ge: ge.toggle_play(), checked=lambda ed: ed.frames.playing(), toggle=True)
_frame("frame.hold", "&Hold on this frame", do=lambda ge: ge.toggle_hold(), checked=lambda ed: ed.frames.holding(),
       toggle=True)
_frame("frame.onion", "Onion s&kin", "K", run=lambda ed: ed.frames.onion(), checked=lambda ed: ed.onion, toggle=True)
_frame("frame.add", "&Add frame", do=lambda ge: ge.add(), needs=FRAMES)
_frame("frame.remove", "&Remove frame", do=lambda ge: ge.remove(), applies=lambda ed: ed.frames.several())
_frame("frame.earlier", "Move &earlier", do=lambda ge: ge.move(-1))
_frame("frame.later", "Move &later", do=lambda ge: ge.move(1))
_frame("frame.time", "Frame &time...", do=lambda ge: ge.time_prompt())
_frame("frame.list", "Frame l&ist...", run=lambda ed: ed.frames.open_list())
# The frame list's own letters (dialogs/slides.py), about its highlighted frame
action("list.frame_add", "&Add", run=lambda ed: ed.frames.list_add(), help="frame.add", while_sketching=True)
action("list.frame_remove", "&Remove", run=lambda ed: ed.frames.list_remove(), help="frame.remove",
       while_sketching=True)
action("list.frame_time", "&Time", run=lambda ed: ed.frames.list_time(), help="frame.time", while_sketching=True)
action("list.frame_time_all", "Time for a&ll", run=lambda ed: ed.frames.list_time(every=True),
       help="frame.time_all", while_sketching=True)
action("list.frame_backdrop", "&Backdrop", run=lambda ed: ed.frames.list_backdrop(), help="frame.list",
       while_sketching=True)


# The text scale's keys, which work while typing too. No menu shows them:
# the Text style box does, and changes the scale with the same keys.
action("scale.wider", "&Wider", "Ctrl+Shift+→", needs=TEXT, run=lambda ed: ed.objects.text_scale(1, 0), help="obj.text_scale", while_typing=True, styles_next=True)
action("scale.narrower", "&Narrower", "Ctrl+Shift+←", needs=TEXT, run=lambda ed: ed.objects.text_scale(-1, 0),
       help="obj.text_scale", while_typing=True, styles_next=True)
action("scale.taller", "&Taller", "Ctrl+Shift+↑", needs=TEXT, run=lambda ed: ed.objects.text_scale(0, 1), help="obj.text_scale", while_typing=True, styles_next=True)
action("scale.shorter", "&Shorter", "Ctrl+Shift+↓", needs=TEXT, run=lambda ed: ed.objects.text_scale(0, -1),
       help="obj.text_scale", while_typing=True, styles_next=True)

# The speed's keys on a selected GIF. No menu shows them: the Playback box
# does, and changes the speed with the same keys. `=` is `+` without Shift,
# here as for a tip's size and in the boxes; it is shown nowhere.
action("gif.faster", "&Faster", "+", needs=GIF, run=on_selection(ops.set_gif, step=1), help="obj.gif",
       also=("=",))
action("gif.slower", "&Slower", "-", needs=GIF, run=on_selection(ops.set_gif, step=-1), help="obj.gif")


# -- Interpolation: how a bitmap, a GIF or a photo is resized and rotated ------------------------
# Linear is gray for a photo in a palette (1 to 16 bits, or auto): blending would give it colors
# its palette does not have, so it is always Nearest (specification, section 9).
def _interp_of(ed):
    for o in ed.session.selected():
        if INTERP in o.props():
            return o.interp
    return None


action("obj.interpolation", "&Interpolation", needs=INTERP, sub="interpolation", run=lambda ed: None)
for _name, _label, _needs, _help, _beside in (("nearest", "&Nearest", INTERP, "obj.interpolation", ""),
                                              ("linear", "&Linear", BLENDED, "interp.linear", "interp.nearest")):
    action(f"interp.{_name}", _label, needs=_needs, checked=lambda ed, n=_name: _interp_of(ed) == n,
           run=on_selection(ops.set_interp, interp=_name), help=_help, beside=_beside)
