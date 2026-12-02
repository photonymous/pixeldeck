"""Floodfill: click to flood.

In a bitmap, every pixel that touches the one clicked and has its color
takes the drawing color: the foreground with the left button, the
background with the right (which starts see-through, so it clears).
See-through counts as a color, and the flood stops at the bitmap's walls.
One click is one undo step. Floodfill works in bitmaps alone (and in a GIF's
frame while it is edited): anywhere else a click does nothing. A shape's
fill color is set from its menu. So the tool can only be chosen while a
bitmap or GIF is selected, and it gives way to the Select tool as soon as
there is no bitmap to work in (Editor.tool_fits, Editor.bitmap_at_hand).

Ctrl+click takes the color under the pointer instead, as with the pencil.

With Mirror on (Tools > Mirror), the pixels the floodfilled are copied
across each fold, so the outcome is symmetric whatever lies on the other
side (`mirrored_flood`).

While Select pixels has chosen pixels in the bitmap, the flood stays in
them, stopping at their edge as at a wall (Editor.drawing_clip); a click
outside them floods nothing. Esc lets them go.

Like the pencil it owns the right button, and it works in the selected
bitmap: a click anywhere inside that bitmap's box floods there, also where
it is see-through. A bitmap that is stretched or rotated is shown pixel for
pixel and upright while it is selected (see tools/pencil.py). A click on
another bitmap, outside the box of the current bitmap, only switches to
that bitmap, and the next click floods. While the pointer hovers over that
bitmap, the hover strobe shows which bitmap a click would switch to
(`hover`). The click that changes which picture is worked in never
changes a pixel too.
"""

from __future__ import annotations

from ...doc.objects.base import PIXELS
from ...pixels.geom import inside
from ...ui import theme as T
from ...ui.widgets import HELP
from ..aim import Aim
from .base import Tool
from .fold import DragsFold


def flooded_pixels(before, after):
    """The slide pixels a flood changed: `after` is `before` flooded, the
    same size. See-through pixels are alike whatever their other bytes."""
    a, b, w = before.rgba, after.rgba, before.src_w
    out = []
    for i in range(0, len(a), 4):
        if a[i:i + 4] != b[i:i + 4] and (a[i + 3] or b[i + 3]):
            n = i // 4
            out.append((before.x + n % w, before.y + n // w))
    return out


def mirrored_flood(ed, base, flooded, color, clip):
    """Mirror: the pixels the floodfilled, copied across each fold, so that
    the outcome is always as symmetric as the folds (Tiled brings the
    copies off an edge round to the opposite one). Copies that fall outside
    the bitmap (a fold off its middle), or outside the pixels chosen, are
    left out. (Flooding again from the mirrored spot would fill whatever
    shape is there, symmetric only if the drawing already is.)"""
    box = base.box()
    pts = [(px, py) for px, py in ed.aided(flooded_pixels(base, flooded), base)
           if inside(box, px, py) and (clip is None or clip.has(px, py))]
    return flooded.painted(pts, color)


class FillTool(DragsFold, Tool):
    name, label, shortcut = "fill", "&Floodfill", "F"
    readout, help = "FLOODFILL", "tool.fill"
    pointer_kind = "bucket"
    uses_right_button = True
    draws_in_bitmaps = True
    paints = True
    takes_colors = True
    keys_point = True
    needs_bitmap = True

    def down(self, ed, x, y, ev):
        s = ed.session
        if self.fold_down(ed, ev):
            return                             # Mirror's line is dragged, not flooded
        if "ctrl" in ev.mods:
            ed.take_color(x, y, ev.button)     # the eyedropper: no flood
            return
        ink = s.drawing_color(ev.button)
        color = tuple(ink) if ink is not None else T.INK
        target = s.selected_one(PIXELS)
        if target is None or not inside(target.box(), x, y):
            obj = ed.hit(x, y)
            if obj is None or PIXELS not in obj.props():
                return
            s.select({obj.id})
            return                             # worked in from now on; the next click floods
        sk = ed.sketching
        if sk is None or sk.id != target.id:
            ed.work_in(target)
        base = s.selected()[0]
        new = base
        clip = ed.drawing_clip()               # pixels chosen: the flood stays in them
        new = base.flooded(x, y, color, wrap=s.tiled, within=clip)
        if new is not base and any(ed.mirrors(base)):
            new = mirrored_flood(ed, base, new, color, clip)
        if new is not base:
            s.preview_slide(s.current.replace_obj(new))
            ed.sketching.stroke()              # one undo step, like a stroke

    def hover(self, ed, x, y):
        """The fill pointer. Over another bitmap, outside the box of the
        current bitmap, the aim also names that bitmap, which the hover
        strobe marks, because a click there switches to it (`down`)."""
        return self.fold_hover(ed, x, y) or Aim(self.pointer_kind, target=self.other_picture(ed, *ed.view.to_slide(x, y)))

    def other_picture(self, ed, x: int, y: int):
        """The bitmap a click at slide pixel (x, y) would go to work in, if it
        is not the one at hand: hit by its own pixels, outside the box of the
        selected bitmap. None while a GIF's frames are edited."""
        if ed.gif_editing is not None:
            return None
        target = ed.session.selected_one(PIXELS)
        if target is not None and inside(target.box(), x, y):
            return None
        obj = ed.hit(x, y)
        return obj if obj is not None and PIXELS in obj.props() and obj.id not in ed.session.selection else None

    def gesture_hints(self, ed):
        """With pixels chosen: Esc lets them go, so it floods anywhere again."""
        if ed.drawing_clip() is not None:
            return [[("Esc", "deselect"), HELP]]
        return []
