"""What Select pixels has chosen in the picture at hand, and the pixels
it has lifted off it (the tool itself, the mouse and the keys, is
tools/marquee.py).

It is the editor's (`Editor.pixels`), not the tool's: the Pencil and Flood
fill draw only in it while it is there, and the editor's commands copy,
cut, clear, paint and rotate it, whichever of those tools is in hand.

The picture at hand is the one the tool works in, the same way for a
bitmap and for a GIF: the selected bitmap, or the frame of the GIF whose
frames are edited, as the session's working object (edit/session.py),
shown pixel for pixel and upright. What is chosen never reaches past it.

What is selected is undone and redone too. The region and how it was
gathered are one value (`Selected`, pixels/region.py) that the session
keeps and every undo step holds beside the deck (edit/session.py). This
holds the same kind of value (`sel`), which a drag changes freely:
`region` reads its pixels, and setting `region` forgets how the pixels
before were gathered, since a recipe is only good for the region it made.
When a gesture is finished the value becomes the session's, as one undo
step (`settle`, after every event), or as part of the step that changed
the picture (`keep`), so that moved pixels and what is selected go back
together. After undo or redo it takes the session's again (`restored`).
What is selected, and the steps that changed only that, last as long as
the one picture is drawn in, with Select pixels, the Pencil or Floodfill:
when that ends (`Editor.finish_sketching`) they go (`leave`), and undo is
about the deck alone as with every other tool.

Lifted pixels (a drag or an arrow key, or a paste) follow the pointer and
leave a see-through hole where they were; `put_down` keeps them as one
undo step, `put_back` puts them back as if never lifted. Every change to
the picture is kept the way a Pencil stroke is (`keep`: one undo step
through the editing in place), for a bitmap and a GIF's frame alike.
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from ..doc.objects.base import PIXELS
from ..edit import folds
from ..pixels.region import Gather, Region, Selected
from ..pixels.rotate import mirrored, quarter_rotated
from ..pixels.surface import CLEAR, H, W, Image
from . import marks, outline

def own_pixels(pic) -> Tuple[Image, int, int]:
    """The picture's own pixels, see-through ones included, and where its
    top-left is on the slide: what the by-color shapes read."""
    x, y, w, h = pic.box()
    return pic.pixels_in((x, y, w, h)), x, y


def combined(combine: str, base: Optional[Region], got: Optional[Region]) -> Optional[Region]:
    """`got` added to `base` (Shift), taken from it (Ctrl), or in its place."""
    if combine == "add":
        return got.union(base) if got is not None else base
    if combine == "take":
        return base.minus(got) if base is not None else None
    return got


class Piece:
    """Some lifted pixels: `img` with its top-left at (x, y) on the slide.
    `shape` is which pixels of `img`'s box are in the region, at (0, 0).
    `side` is which side of Mirror's folds they came from (`Mirror.
    sides`): (0, 0) while Mirror is off, so there is one piece."""

    __slots__ = ("img", "x", "y", "shape", "side")

    def __init__(self, img: Image, x: int, y: int, shape: Region, side: Tuple[int, int] = (0, 0)):
        self.img, self.x, self.y, self.shape, self.side = img, x, y, shape, side

    @property
    def region(self) -> Region:
        return self.shape.moved(self.x, self.y)


class Lifted:
    """Pixels lifted off a picture, in one piece or (with Mirror on) one for
    each side of its folds, over `hole` (the picture with see-through where
    they were). `before` is the picture as it was, to put them back."""

    def __init__(self, before, hole, pieces: List[Piece], came_from):
        self.before, self.hole, self.pieces = before, hole, pieces
        self.came_from = came_from    # what was selected before they were lifted (`Selected`); None for a paste

    @property
    def region(self) -> Region:
        out = None
        for p in self.pieces:
            out = p.region.union(out)
        return out

    @property
    def box(self) -> Tuple[int, int, int, int]:
        return self.region.box

    @property
    def x(self) -> int:
        return self.box[0]

    @property
    def y(self) -> int:
        return self.box[1]

    @property
    def img(self) -> Image:
        """Every piece in one picture, over the box of them all (to copy)."""
        if len(self.pieces) == 1:
            return self.pieces[0].img
        bx, by, bw, bh = self.box
        data = bytearray(4 * bw * bh)
        for p in self.pieces:
            d, w = p.img.data, p.img.w
            for j in range(p.img.h):
                for i in range(w):
                    o = 4 * (j * w + i)
                    if d[o + 3]:
                        t = 4 * ((p.y - by + j) * bw + p.x - bx + i)
                        data[t:t + 4] = d[o:o + 4]
        return Image(bw, bh, bytes(data))

    def picture(self):
        """The picture with the lifted pixels where they are now."""
        pic = self.hole
        for p in self.pieces:
            pic = pic.stamped(p.img, p.x, p.y)
        return pic


def signs(side: Tuple[int, int], lead: Tuple[int, int]) -> Tuple[int, int]:
    """Which way a part on `side` of Mirror's folds goes, along each axis,
    when the part on side `lead` goes forward: the same way (1) on the same
    side, or where Mirror is off; the opposite way (-1) across a fold."""
    return tuple(1 if s == 0 or s == t else -1 for s, t in zip(side, lead))


def centered(v: float, sign: int) -> int:
    """`v` to a whole pixel, halves rounded away from the leading part's
    mirror image the way its twin's are rounded towards it, so that twins
    rotated about their middles stay mirror images."""
    return math.floor(v + 0.5) if sign > 0 else math.ceil(v - 0.5)


class PixelSelection:
    def __init__(self, ed):
        self.ed = ed
        self.sel: Optional[Selected] = None    # what is selected, and how the by-color shapes gathered
                                               # it: one value (`region`, `recipe`, `contiguous`)
        self.lifted: Optional[Lifted] = None
        self.colors = 0           # how many colors are seen in the region, when by color chose it
        self._edge = (None, None)  # (key, canvas pixels) of the ants last drawn round an irregular region
        self._marching: dict = {}  # key: the canvas pixels of the marching outline last drawn around an irregular region

    @property
    def region(self) -> Optional[Region]:
        """The selected pixels, in slide pixels; None for none."""
        return self.sel.region if self.sel is not None else None

    @region.setter
    def region(self, region: Optional[Region]) -> None:
        """Other pixels are selected, by anything but a by-color click or
        drag (`ByColor.finish`, `regathered`): how the ones before were gathered is not
        how these were, so it is forgotten with them."""
        self.sel = Selected(region) if region is not None else None
        self.colors = 0

    @property
    def recipe(self) -> Optional[tuple]:
        """What the by-color shapes gathered: ((combine, seeds), ...), to
        gather it again the other way; None once anything else changed
        the region."""
        return self.sel.recipe if self.sel is not None else None

    @property
    def contiguous(self) -> bool:
        """Which way `recipe` was gathered: as touching areas, or anywhere."""
        return self.sel is not None and self.sel.contiguous

    @property
    def rect(self):
        """The box of what is selected (slide pixels), or None."""
        return self.region.box if self.region is not None else None

    def drop(self) -> None:
        """Esc with the Pencil or Floodfill: what is selected goes, so they
        draw anywhere again (one undo step, `settle`)."""
        self.put_down()
        self.region = None

    # -- what is selected, as an undo step holds it --------------------------------------------------
    def take(self, sel: Optional[Selected]) -> None:
        """What is selected is `sel` from now on, how it was gathered too."""
        self.sel, self.colors = sel, 0
        if self.recipe is not None:
            self.count_colors()

    def record(self, joined: bool = False) -> None:
        """What is selected now becomes the session's: one undo step, or
        `joined` to the step that has just changed the picture. A change
        that leaves the same pixels selected (only how they were gathered
        is forgotten) is no step: there would be nothing to see go back."""
        s = self.ed.session
        now, was = self.sel, s.pixels
        if now is was:                         # most often nothing changed: the very same value
            return
        same = (now.region if now is not None else None) == (was.region if was is not None else None)
        s.select_pixels(now, step=not joined and not same)

    def settle(self) -> None:
        """After every event with a tool that draws in pictures in hand,
        unless Select pixels is in the middle of a drag: a finished gesture
        that changed what is selected is one undo step. Not while pixels
        are lifted: putting them down is the step (`keep`), and putting
        them back is none."""
        if self.lifted is None:
            self.record()

    def restored(self) -> None:
        """After undo or redo: what is selected is what the step holds."""
        self.take(self.ed.session.pixels)

    def leave(self) -> None:
        """The picture is no longer drawn in (a tool that draws in none,
        another picture or another slide), or Select pixels is put away
        with nothing selected: lifted pixels are put down, the region
        goes, and the steps that changed only what was selected are
        forgotten with it. (Select pixels lets go of its drag first:
        `MarqueeTool.let_go`.)"""
        self.put_down()
        self.region = None
        self.ed.session.forget_pixels()

    # -- the picture the region can move pixels in -------------------------------------------------------
    def picture(self):
        """The picture at hand: the bitmap or GIF frame edited in place (the
        session's working object), as it is kept before anything is lifted
        off it. None if there is none, and while a GIF plays."""
        sk, s = self.ed.sketching, self.ed.session
        if sk is None or sk.playing or sk.slide != s.slide_no:
            return None
        w = s.working
        return w if w is not None and PIXELS in w.props() else None

    def cut_to_picture(self, region: Optional[Region]) -> Optional[Region]:
        """`region` cut to the picture's box: what is selected never
        reaches past it."""
        pic = self.picture()
        if region is None or pic is None:
            return None
        return region.clipped(pic.box())

    def pastes_here(self) -> bool:
        """Does Ctrl+V land in the picture at hand, as lifted pixels? While
        a tool that draws in bitmaps (the Pencil, Floodfill or Select pixels) is
        in hand and there is one; Select pixels then becomes the tool."""
        return self.ed.tool.draws_in_bitmaps and self.picture() is not None

    def keep(self, pic) -> None:
        """`pic`, the picture at hand changed, kept as one undo step, as a
        Pencil stroke is (the same for a bitmap and a GIF's frame)."""
        s = self.ed.session
        before = s.deck
        s.preview_slide(s.current.replace_obj(pic))
        if self.ed.sketching is not None:
            self.ed.sketching.stroke()
        else:
            s.finish_preview(s.selection)
        self.record(joined=s.deck is not before)   # what is selected changed in the same step

    def paint(self, color) -> bool:
        """The selected pixels made `color` (see-through clears them), as one
        undo step. False if the region is not over the picture."""
        self.put_down()
        pic = self.picture()
        area = self.over_picture()
        if area is None:
            return False
        self.forget()
        self.keep(pic.painted(area.points(), color))
        return True

    def painted_slide(self, color):
        """The slide with the selected pixels made `color`, for a color
        chooser to show before it is kept; None if nothing would change."""
        pic, area = self.picture(), self.over_picture()
        if area is None:
            return None
        return self.ed.session.current.replace_obj(pic.painted(area.points(), color))

    def over_picture(self) -> Optional[Region]:
        """The part of the region over the picture at hand; None if none."""
        pic = self.picture()
        if self.region is None or pic is None:
            return None
        return self.region.clipped(pic.box())

    def can_lift(self) -> bool:
        return self.lifted is None and self.over_picture() is not None

    def lift(self) -> bool:
        """The pixels in the region come off the picture at hand; the region
        shrinks to the part of it over the picture."""
        if not self.can_lift():
            return False
        pic = self.picture()
        area = self.over_picture()
        was = self.sel
        hole = pic.painted(area.points(), (0, 0, 0, 0))
        pieces = []
        for part, side in folds.of(pic).sides(area):    # one for each side of Mirror's folds
            x, y, _w, _h = part.box
            pieces.append(Piece(part.masked(pic.pixels_in(part.box), x, y), x, y, part.moved(-x, -y), side))
        self.lift_pieces(pic, hole, pieces, was)
        return True

    def lift_pieces(self, before, hole, pieces: List[Piece], came_from) -> None:
        self.lifted = Lifted(before, hole, pieces, came_from)
        self.region = self.lifted.region
        self.show()

    def lift_pasted(self, img: Image, x: int, y: int) -> None:
        """A picture pasted into the frame being edited (or the bitmap at
        hand): lifted pixels over it, with nothing taken out."""
        self.put_down()
        pic = self.picture()
        if pic is None:
            return
        self.lift_pieces(pic, pic, [Piece(img, x, y, Region(0, 0, img.w, img.h))], None)

    def show(self) -> None:
        s = self.ed.session
        lf = self.lifted
        s.preview_slide(s.current.replace_obj(lf.picture()))

    def put_down(self) -> bool:
        """The lifted pixels stay where they are: one undo step."""
        lf = self.lifted
        if lf is None:
            return False
        self.lifted = None
        s = self.ed.session
        if s.current.find(lf.before.id) is None:
            s.cancel_preview()
            return True
        self.keep(lf.picture())
        return True

    def put_back(self) -> None:
        """Esc: the lifted pixels go back where they were, as if never
        lifted, and what was selected with them, as it was gathered; a
        paste is taken away."""
        lf = self.lifted
        self.lifted = None
        self.ed.session.cancel_preview()
        if lf is not None:
            self.take(lf.came_from)

    # -- the clipboard keys, while Select pixels is the tool (`ObjectOps.inner`) -------------------
    def copy(self, ops) -> None:
        """Ctrl+C: the lifted pixels, as they are; else the picture's own
        pixels in the region, see-through where the region leaves out."""
        lf = self.lifted
        if lf is not None:
            ops.copy_pixels((lf.img, lf.x, lf.y))
            return
        area, pic = self.over_picture(), self.picture()
        if area is not None:
            x, y = area.box[:2]
            ops.copy_pixels((area.masked(pic.pixels_in(area.box), x, y), x, y))

    def cut(self, ops) -> None:
        self.copy(ops)
        self.delete(ops, copied=True)

    def delete(self, ops, copied: bool = False) -> None:
        """Del: the lifted pixels are gone, the hole stays; else the pixels
        in the region are cleared (`ObjectOps.clear_marquee`)."""
        if self.lifted is not None:
            self.drop_lifted()
        else:
            ops.clear_marquee(copied)

    def drop_lifted(self) -> None:
        """Del while lifted: the lifted pixels are gone, the hole stays."""
        lf = self.lifted
        if lf is None:
            return
        self.lifted = None
        self.keep(lf.hole)

    def rotate(self, quarters: int = 0, flip: str = "") -> bool:
        """Rotate or flip the lifted pixels about their middle, and the
        region with them (lifting them first if the region is over the
        picture at hand). With Mirror on, each side of its folds rotates
        about its own middle: the side the pointer is on as asked, the
        others as its mirror images, so the other way round across one
        fold (a flip is its own mirror image)."""
        if self.lifted is None and not self.lift():
            return False
        lf = self.lifted
        lead = self.mirror().side_of(*self.ed.view.to_slide(*self.ed.canvas_at))
        for p in lf.pieces:
            sx, sy = signs(p.side, lead)
            q = quarters * sx * sy

            def rotated(img):
                return mirrored(img, flip == "across") if flip else quarter_rotated(img, q)

            cx, cy = p.x + p.img.w / 2, p.y + p.img.h / 2
            p.img = rotated(p.img)
            p.shape = Region.of_image(rotated(p.shape.image()), 0, 0)
            p.x, p.y = centered(cx - p.img.w / 2, sx), centered(cy - p.img.h / 2, sy)
        self.region = lf.region
        self.show()
        return True

    def invert(self) -> bool:
        """Invert selection (V): every pixel of the picture at hand that was
        not selected is, and those that were are not; with nothing selected,
        the whole picture. Lifted pixels are put down first. One undo step
        (`settle`). False if there is no picture at hand."""
        self.put_down()
        pic = self.picture()
        if pic is None:
            return False
        whole = Region.rect(pic.box())
        self.region = whole.minus(self.over_picture()) if whole is not None else None
        return True

    def crop_box(self) -> Optional[Tuple[int, int, int, int]]:
        """The bounding box that Crop to selection would crop the picture
        at hand to, in slide pixels. None when no pixels of the picture
        are selected, and when the box is the entire picture."""
        pic, area = self.picture(), self.over_picture()
        if area is None and self.lifted is not None and pic is not None:
            area = self.lifted.region.clipped(pic.box())
        if area is None or area.box == pic.box():
            return None
        return area.box

    def crop(self) -> bool:
        """Crop to selection: the picture's canvas shrinks to the bounding
        box of the selected pixels, as a drag of its walls with the Pencil
        does. In a GIF, every frame is cropped the same way. Lifted pixels
        are placed first. One undo step. False if there is nothing to crop."""
        self.put_down()
        box = self.crop_box()
        if box is None:
            return False
        self.keep(self.picture().on_canvas(box))
        return True

    def select_whole(self) -> bool:
        """Select all (Ctrl+A) in the picture at hand: every pixel of it,
        also when some are selected already (unlike V, which then
        inverts). Lifted pixels are put down first. One undo step
        (`settle`). False if there is no picture at hand."""
        self.put_down()
        pic = self.picture()
        if pic is None:
            return False
        self.region = Region.rect(pic.box())
        return True

    def nudge(self, dx: int, dy: int) -> None:
        """An arrow key: the lifted pixels move a pixel; with Mirror on, the
        side of its folds the pointer is on that way, the others as its
        mirror images."""
        lf = self.lifted
        lead = self.mirror().side_of(*self.ed.view.to_slide(*self.ed.canvas_at))
        for p in lf.pieces:
            sx, sy = signs(p.side, lead)
            p.x += sx * dx
            p.y += sy * dy
        self.region = lf.region
        self.show()

    def region_moved(self, parts, lead, dx: int, dy: int) -> Optional[Region]:
        """The region of `parts` ((part, side), as `Mirror.sides`
        gives them) moved by (dx, dy), each side of Mirror's folds as the
        mirror image of side `lead`."""
        out = None
        for part, side in parts:
            sx, sy = signs(side, lead)
            out = part.moved(sx * dx, sy * dy).union(out)
        return out

    def nudge_region(self, dx: int, dy: int) -> None:
        """Ctrl+Shift with an arrow key: the region alone moves one pixel,
        leaving the pixels, as Ctrl+Shift+drag moves it. It stops at the
        picture's edge: a step that would cut some of it off is not taken
        (a drag is cut when it ends, once; key by key the region would be
        shaved away, with no way back but undo). One undo step (`settle`)."""
        parts = self.mirror().sides(self.region)
        moved = self.region_moved(parts, self.mirror().side_of(*self.ed.view.to_slide(*self.ed.canvas_at)), dx, dy)
        if self.cut_to_picture(moved) == moved:
            self.region = moved

    # -- choosing ----------------------------------------------------------------------------------------
    def forget(self) -> None:
        """The region is about to be changed by something else than a
        by-color click or drag (a wall or the whole of it dragged, its
        pixels painted): what those gathered is no longer what is selected."""
        self.region = self.region

    def count_colors(self) -> None:
        """How many colors the picture has in the region (the readout gives
        them); see-through is one."""
        r, pic = self.region, self.picture()
        if r is None or pic is None:
            self.colors = 0
            return
        img, ox, oy = own_pixels(pic)
        d, w = img.data, img.w
        seen = set()
        for px, py in r.points():
            x, y = px - ox, py - oy
            if 0 <= x < w and 0 <= y < img.h:
                o = 4 * (y * w + x)
                seen.add(d[o:o + 4] if d[o + 3] else CLEAR)
        self.colors = len(seen)

    def regathered(self, contiguous: bool) -> None:
        """Tools > Select pixels, from one shape that chooses by color to the
        other (or to the same again), with no drag under way: what was
        gathered is gathered again the other way, `contiguous` or anywhere.
        So it is when undo has brought back what was gathered the other way
        than the shape now in hand: choosing that shape again gathers it
        this way."""
        if self.recipe is None or self.lifted is not None or self.contiguous == contiguous:
            return
        pic = self.picture()
        if pic is None:
            return
        got = own_pixels(pic)
        region = None
        for combine, seeds in self.recipe:
            g = Gather(*got, contiguous)
            for p in seeds:
                g.add(*p)
            region = combined(combine, region, self.mirrored(g.region()))
        self.sel = Selected(region, self.recipe, contiguous) if region is not None else None
        self.count_colors()

    # -- Mirror (Tools > Mirror): what is chosen is chosen on the other side of each fold too ---------
    def mirror(self):
        """Mirror as it is for the picture at hand (edit/folds.py, `Mirror`)."""
        return folds.of(self.picture())

    def mirrored(self, region: Optional[Region]) -> Optional[Region]:
        """`region` and its mirror images in the picture at hand, while
        Mirror is on for it."""
        return self.mirror().region(region)

    def ants(self, c, region: Region, phase: int) -> None:
        """The outline of `region`, a region of selected pixels: the marching
        outline (`marching`), or marching ants with `--marching-ants`. The
        ants of a shape other than a rectangle are worked out once for each
        region and view, and only for the part of the region that the view
        shows."""
        v = self.ed.view
        if marks.marching():             # selected pixels show the marching outline, not the twinkling outline
            marks.march(c, self.marching(region), phase, self.ed.before_outlines)
            return
        if region.is_rect:
            marks.region_ants(c, region, v, phase)
            return
        key = (region, v.k, v.ox, v.oy)
        if self._edge[0] != key:
            self._edge = (key, region.edge(v.k, v.ox, v.oy, (v.ox, v.oy) + v.shown()))
        marks.region_ants(c, region, v, phase, self._edge[1])

    def outline_shows(self, region: Region) -> bool:
        """Does any pixel of the outline of `region` lie on the screen?"""
        if region.is_rect:
            return outline.box_outline_shows(self.ed.view.box(region.box))
        return outline.pixels_show((px, py) for px, py, _n in self.marching(region))

    def marching(self, region: Region) -> list:
        """The canvas pixels of the outline of `region`, in order along the
        outline, for the marching outline (`marks.march`). The pixels of a
        shape other than a rectangle are worked out once for each region and
        view, for the two regions drawn last: while a shape is added or
        removed, the previous selection keeps its outline next to the shape."""
        v = self.ed.view
        if region.is_rect:
            return marks.box_cells(v.box(region.box), (0, 0, W, H))
        key = (region, v.k, v.ox, v.oy)
        cells = self._marching.get(key)
        if cells is None:
            if len(self._marching) >= 2:
                del self._marching[next(iter(self._marching))]
            cells = self._marching[key] = region.marching(v.k, v.ox, v.oy, (v.ox, v.oy) + v.shown())
        return cells
