"""The shapes Select pixels chooses with (Tools > Select pixels), one class
each, in the order of the menu (`SHAPES`). Each declares its name (as the
session keeps it, `session.pixel_shape`), its label and key, its readout
and what it does differently, and is the drag of that shape being drawn
(tools/drag.py): what it chooses so far (`drawn`), its ants, its tag and
its readout. The actions of the shapes, their submenu and the editor's
lists of their actions are made from `SHAPES`, as the tools' are from
TOOLS, so a new shape is one class here.

A shape is drawn in place of what is chosen, or added to it or taken from
it (`combine`: "add" or "take", from `base`, what was chosen when it
began); when it is let go, what it chose, with its mirror images while
Mirror is on, becomes what is chosen, cut to the picture (`finish`)."""

from __future__ import annotations

from typing import List, Optional, Tuple

from ...pixels.events import LEFT
from ...pixels.geom import from_corners
from ...pixels.region import Gather, Region, Selected
from ...pixels.shapes import line_points, stroke_mask
from .. import marks
from ..aim import Aim
from ..pixelsel import combined, own_pixels
from .base import tip_size
from .drag import Drag


class Choosing(Drag):
    """A drag of Select pixels that changes what is chosen: Esc gives back
    what was chosen as the button went down (`MarqueeTool.restore_chosen`)."""

    def __init__(self, tool):
        self.tool = tool

    def cancel(self, ed):
        self.tool.restore_chosen(ed)

    def aim(self, ed, cx, cy):
        return Aim("brush") if self.tool.shape(ed).paints else None    # the tip itself


class Shape(Choosing):
    name = ""                 # as the session keeps it (`session.pixel_shape`) and in its action, pixels.<name>
    label = ""                # in Tools > Select pixels, with its hot letter
    key = ""
    readout = ""              # in the status readout
    paints = False            # True: a plain press paints, adding to what is chosen, and the pointer is its tip
    grabs_walls = True        # False: the rectangle's walls are never grabbed with it in hand
    tip = False               # True: + and - size its tip (Tools > Tip size)
    by_color = False          # True: it chooses by color, a click inside what is chosen chooses again

    def __init__(self, tool, ed, x: int, y: int, combine: str, button: int = LEFT, pic=None):
        super().__init__(tool)
        self.combine, self.button = combine, button
        self.base: Optional[Region] = ed.pixels.region if combine else None
        self.anchor = self.last = (x, y)
        self.start(ed, x, y, pic)

    @classmethod
    def readout_of(cls, ed) -> str:
        """Its name in the status readout."""
        return cls.readout

    def start(self, ed, x: int, y: int, pic) -> None:
        """The shape starts at slide pixel (x, y), in the picture `pic`."""

    def extend(self, ed, x: int, y: int) -> None:
        """The pointer reaches slide pixel (x, y), from `last`."""

    def drawn(self) -> Optional[Region]:
        """What the shape chooses, so far."""
        return None

    def move(self, ed, x, y):
        if (x, y) != self.last:
            self.extend(ed, x, y)
        self.last = (x, y)

    def up(self, ed, x, y):
        self.move(ed, x, y)
        self.finish(ed)

    def finish(self, ed) -> None:
        """What the shape chose becomes what is chosen, cut to the picture."""
        px = ed.pixels
        px.region = px.cut_to_picture(combined(self.combine, self.base, px.mirrored(self.drawn())))

    def box(self, rect):
        """The box the readout gives while it is drawn (`rect`: what is
        chosen now)."""
        got = combined(self.combine, self.base, self.drawn())
        return got.box if got is not None else None

    def colors(self) -> int:
        """How many colors it has gathered so far, for the readout."""
        return 0

    def ants(self, ed, c, phase: int) -> None:
        """The ants of what is added to or taken from, and of the shape."""
        if self.base is not None:
            ed.pixels.ants(c, self.base, phase)
        self.shape_ants(ed, c, phase)

    def shape_ants(self, ed, c, phase: int) -> None:
        got = ed.pixels.mirrored(self.drawn())
        if got is not None:
            ed.pixels.ants(c, got, phase)

    def aim(self, ed, cx, cy):
        if self.tool.shape(ed).paints:
            return Aim("brush")
        if self.combine:
            return Aim("cross_add" if self.combine == "add" else "cross_take")
        return None


class RectShape(Shape):
    """Marquee (Q): drag a rectangle."""
    name, label, key, readout = "marquee", "Mar&quee", "Q", "MARQUEE"

    def drawn(self):
        return Region.rect(from_corners(self.anchor, self.last)) if self.last != self.anchor else None

    def box(self, rect):
        return from_corners(self.anchor, self.last)

    def shape_ants(self, ed, c, phase):
        v = ed.view
        for tw in ed.pixels.mirror().twins():
            marks.march_box(c, v.box(from_corners(tw(*self.anchor), tw(*self.last))), phase, ed.before_outlines)

    def tag(self, ed, c):
        """The size of the rectangle drawn."""
        r = from_corners(self.anchor, self.last)
        px, py = self.last
        cx, cy = ed.canvas_at
        return marks.corner_tag(c, cx, cy, f"{r[2]}x{r[3]}", px >= self.anchor[0], py >= self.anchor[1])


class Lasso(Shape):
    """Lasso (O): drag freehand; letting go closes the path back to its
    start."""
    name, label, key, readout = "lasso", "Lass&o", "O", "LASSO"

    def start(self, ed, x, y, pic):
        self.path: List[Tuple[int, int]] = [(x, y)]   # its slide pixels

    def extend(self, ed, x, y):
        self.path.append((x, y))

    def drawn(self):
        return Region.lasso(self.path) if len(set(self.path)) > 1 else None

    def box(self, rect):
        return rect

    def shape_ants(self, ed, c, phase):
        v = ed.view
        for tw in ed.pixels.mirror().twins():
            marks.march_path(c, [v.pt(*tw(*p)) for p in self.path], phase, ed.before_outlines)


class Brush(Shape):
    """Brush (B): paint the pixels in, a square tip of 1x1 to 9x9 (+ and -,
    `session.brush_tip`, its own and not the Pencil's). A plain stroke adds,
    as Shift does; it never grabs the rectangle's walls."""
    name, label, key, readout = "brush", "&Brush", "B", "BRUSH"
    paints, grabs_walls, tip = True, False, True

    @staticmethod
    def size(ed) -> int:
        """Its tip, pixels across."""
        return tip_size(ed.session.brush_tip)

    @classmethod
    def readout_of(cls, ed):
        d = cls.size(ed)
        return f"BRUSH {d}x{d}"

    def start(self, ed, x, y, pic):
        self.brushed: Optional[Region] = None         # the slide pixels painted so far
        self.extend(ed, x, y)

    def extend(self, ed, x, y):
        """The tip is stamped on every pixel passed over since the last, cut
        to the picture."""
        pic = ed.pixels.picture()
        if pic is None:
            return
        last = self.last
        path = line_points(last[0], last[1], x, y) if (x, y) != last else [(x, y)]
        stamp = Region.of_points(stroke_mask(path, self.size(ed), square=True))
        stamp = stamp.clipped(pic.box()) if stamp is not None else None
        if stamp is not None:
            self.brushed = stamp.union(self.brushed)

    def drawn(self):
        return self.brushed


class ByColor(Shape):
    """By color: click a pixel, or drag to gather every color passed over
    (pixels/region.py, `Gather`), in the picture's own pixels (see-through
    is a color of its own). What it gathered is kept with what is chosen
    (`recipe`), to gather it again the other way."""
    contiguous = True
    by_color = True

    def start(self, ed, x, y, pic):
        self.gather = Gather(*own_pixels(pic), self.contiguous)
        self.extend(ed, x, y)

    def extend(self, ed, x, y):
        """Every pixel passed over since the last one is gathered."""
        last = self.last
        for p in line_points(last[0], last[1], x, y)[1:] if self.gather.seeds else [(x, y)]:
            self.gather.add(*p)

    def drawn(self):
        return self.gather.region()

    def finish(self, ed):
        """By color, how it was gathered is kept with what it chose."""
        px = ed.pixels
        region = px.cut_to_picture(combined(self.combine, self.base, px.mirrored(self.drawn())))
        if region is None:
            px.region = None
            return
        step = (self.combine, tuple(self.gather.seeds))
        recipe = (step,) if not self.combine else px.recipe + (step,) if px.recipe is not None else None
        px.sel = Selected(region, recipe, recipe is not None and self.gather.contiguous)
        px.count_colors()

    def colors(self):
        return len(self.gather.colors) if not self.combine else 0


class Contiguous(ByColor):
    """By color, contiguous (U): the pixels of its color that touch it, edge
    to edge, as the Floodfill tool floods."""
    name, label, key, readout = "contiguous", "By color, contig&uous", "U", "COLOR"


class Anywhere(ByColor):
    """By color, anywhere (A): every pixel of its color."""
    name, label, key, readout = "anywhere", "By color, &anywhere", "A", "COLOR ANYWHERE"
    contiguous = False


SHAPES = (RectShape, Lasso, Brush, Contiguous, Anywhere)
SHAPE = {s.name: s for s in SHAPES}
