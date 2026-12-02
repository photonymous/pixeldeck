from .registry import action


def _selection(ed):
    return bool(ed.session.selected())


def _selection_or_marquee(ed):
    """Cut, Copy and Delete are about the marquee's rectangle while it has one."""
    return _selection(ed) or ed.marquee() is not None


def _deletable(ed):
    """Delete and Cut: in a picture worked in from inside, only the pixels
    chosen in it, never the whole object (`Editor.in_picture`)."""
    return ed.marquee() is not None if ed.in_picture() else _selection_or_marquee(ed)


def _something_to_cut(ed):
    return ed.typing is not None or _deletable(ed)


def _something_to_copy(ed):
    """Cut and Copy are about the text while one is typed (its selected
    characters), else about the selection or the marquee."""
    return ed.typing is not None or _selection_or_marquee(ed)


def _text(ed):
    return ed.text_target() is not None


# Undo and redo go back and forth through a GIF's strokes and frame changes, and
# through what was chosen in a bitmap and what changed in it, without ending
# the drawing in place.
_UNDO = dict(while_typing=True, on_pixels=True, takes_turns=True,
             keeps=lambda ed: ed.tool.draws_in_bitmaps and ed.sketching is not None
             and ed.session.history.holds_pixels())
action("edit.undo", "&Undo", "Ctrl+Z", run=lambda ed: ed.step_history(redo=False), **_UNDO)
# Ctrl+Shift+Z is redo in most drawing programs, so it is redo here too.
action("edit.redo", "&Redo", "Ctrl+Y", run=lambda ed: ed.step_history(redo=True), also=("Ctrl+Shift+Z",), **_UNDO)
# Cut, Copy, Paste and Select all work on the text while one is typed, and
# do not end the typing; with Select pixels, on the pixels chosen.
action("edit.cut", "Cu&t", "Ctrl+X", applies=_something_to_cut, run=lambda ed: ed.objects.cut(),
       while_typing=True, on_pixels=True)
action("edit.copy", "&Copy", "Ctrl+C", applies=_something_to_copy, run=lambda ed: ed.objects.copy(),
       while_typing=True, on_pixels=True)
action("edit.copy_bitmap", "Copy as &bitmap", "Ctrl+B", applies=_selection,
       run=lambda ed: ed.objects.copy_bitmap())
action("edit.screenshot", "&Screenshot", "F12", run=lambda ed: ed.objects.screenshot())
# A paste lands in the bitmap at hand, or in the GIF's frame, as lifted pixels.
action("edit.paste", "&Paste", "Ctrl+V", run=lambda ed: ed.objects.paste(), while_typing=True, on_pixels=True,
       keeps=lambda ed: ed.tool.draws_in_bitmaps or ed.gif_editing is not None)
action("edit.duplicate", "&Duplicate", "Ctrl+D", applies=_selection, run=lambda ed: ed.objects.duplicate())
# Backspace too, as in other drawing programs (keyboards without a Del key).
action("edit.delete", "D&elete", "Del", applies=_deletable, run=lambda ed: ed.objects.delete(),
       also=("Backspace",), on_pixels=True)
# In a picture at hand, all its pixels (`ObjectOps.select_all`).
action("edit.select_all", "Select &all", "Ctrl+A", run=lambda ed: ed.objects.select_all(),
       while_typing=True, keeps=lambda ed: ed.tool.draws_in_bitmaps and ed.pixels.picture() is not None)
action("edit.select_none", "Select &none", run=lambda ed: ed.objects.select_none())
action("edit.char_map", "Character &map...", "F2", applies=_text, run=lambda ed: ed.open_char_map(),
       while_typing=True, half_view=False)
action("edit.paste_here", "&Paste here", "Ctrl+V", bind=False, run=lambda ed: ed.objects.paste(at=ed.context_at), help="edit.paste")
