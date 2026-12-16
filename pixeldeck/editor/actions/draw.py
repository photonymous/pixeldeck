from ...edit import folds
from ...pixels import shapes
from ..tools import TOOLS
from ..tools.base import TIP_SIZES
from ..tools.pixshapes import SHAPES
from ..qrbox import open_box
from .registry import action

for _tool in TOOLS:
    # A tool with shapes (Select pixels) is a submenu row, chosen by its shapes.
    action(f"tool.{_tool.name}", _tool.menu_label or _tool.label, _tool.shortcut,
           applies=lambda ed, t=_tool.name: ed.tool_fits(t),
           checked=lambda ed, t=_tool.name: ed.session.tool == t,
           run=(lambda ed: None) if _tool.submenu else (lambda ed, t=_tool.name: ed.set_tool(t)),
           sub=_tool.submenu, help=_tool.help, half_view=_tool.name == "select",
           takes_turns=_tool.draws_in_bitmaps, on_pixels=_tool.name == "marquee")

# Tools > Select pixels: how it chooses, each shape on its own key. Choosing
# one chooses the tool, and keeps the region already chosen. Like the tool,
# they need a bitmap, a GIF or a photo selected. A shape has its check mark
# only while Select pixels is the tool in hand: with another tool it is only
# remembered, not in use.
for _shape in SHAPES:
    action(f"pixels.{_shape.name}", _shape.label, _shape.key, applies=lambda ed: ed.tool_fits("marquee"),
           checked=lambda ed, sh=_shape.name: ed.session.tool == "marquee" and ed.session.pixel_shape == sh,
           run=lambda ed, sh=_shape.name: ed.set_pixel_shape(sh), half_view=False, on_pixels=True,
           takes_turns=True)

# V inverts what Select pixels has chosen, within the picture at
# hand; with nothing chosen it chooses the whole picture.
action("pixels.invert", "&Invert selection", "V",
       applies=lambda ed: ed.session.tool == "marquee" and ed.pixels.picture() is not None,
       run=lambda ed: ed.pixels.invert(), half_view=False, on_pixels=True)

# C with pixels selected fills them; its key comes before Tools > Colors...,
# which C opens otherwise.
action("pixels.fill", "&Fill with color...", "C",
       applies=lambda ed: ed.marquee_region() is not None and ed.pixels.picture() is not None,
       run=lambda ed: ed.objects.pick_pixels_color(), half_view=False, on_pixels=True)

# Crop to selection: the picture's canvas shrinks to the bounding box of
# the selected pixels, in every frame of a GIF.
action("pixels.crop", "C&rop to selection", "Shift+C", menu_key="Sh.+C",
       applies=lambda ed: ed.session.tool == "marquee" and ed.pixels.crop_box() is not None,
       run=lambda ed: ed.pixels.crop(), half_view=False, on_pixels=True)

action("draw.new_qr", "New QR c&ode...", run=lambda ed: open_box(ed), half_view=False)
# + and - are the pencil's own keys (tools/pencil.py), and the Brush's of
# Select pixels (tools/marquee.py); here they are only shown. The sizes are
# of whichever of the two is in hand (`Editor.tip_now`), the Pencil's else.
action("draw.tip", "Tip si&ze", "+ -", sub="tip", bind=False, run=lambda ed: None, while_sketching=True,
       half_view=False)
# C: the color chooser, for what is selected, for the next object the tool
# makes, or for the drawing colors (`ObjectOps.color_target`).
action("draw.colors", "&Colors...", "C", run=lambda ed: ed.objects.pick_color(), while_sketching=True)
action("draw.swap", "S&wap colors", "X", applies=lambda ed: ed.tool.paints,
       run=lambda ed: ed.swap_colors(), while_sketching=True, half_view=False)


# The drawing aids. Tiled, an option of the Pencil and the Floodfill tool, is
# on until the drawing in its picture ends; Mirror belongs to the selected
# bitmap or GIF, each its own, and is for every tool that draws in it (Select
# pixels too). When either is switched on for a bitmap or GIF that is only
# selected, the picture is drawn in at once, as Enter does.
def _mirrorable(ed) -> bool:
    return ed.mirror_target() is not None


action("draw.mirror", "&Mirror", applies=_mirrorable, sub="mirror", run=lambda ed: None, while_sketching=True,
       half_view=False)
action("mirror.across", "&Horizontal", "M+H", applies=_mirrorable, checked=lambda ed: ed.mirrors(ed.mirror_target())[0],
       toggle=True, run=lambda ed: ed.toggle_mirror("x"), help="draw.mirror", while_sketching=True, half_view=False)
action("mirror.down", "&Vertical", "M+V", applies=_mirrorable, checked=lambda ed: ed.mirrors(ed.mirror_target())[1],
       toggle=True, run=lambda ed: ed.toggle_mirror("y"), help="draw.mirror", while_sketching=True, half_view=False)


def _folds_moved(ed) -> bool:
    obj = ed.mirror_shown()
    return obj is not None and folds.moved(obj)


def _center_folds(ed) -> None:
    obj = ed.mirror_shown()
    if obj is not None:
        ed.change_mirror(folds.centered(obj))


action("mirror.center", "&Center", "M+C", applies=_folds_moved, run=_center_folds, while_sketching=True, half_view=False)
action("draw.tiled", "Til&ed", applies=_mirrorable, checked=lambda ed: ed.tiled, toggle=True,
       run=lambda ed: ed.toggle_tiled(), while_sketching=True, half_view=False)
action("draw.crosshairs", "&Crosshairs", "F6", checked=lambda ed: ed.session.crosshairs, toggle=True,
       run=lambda ed: ed.toggle_aid("crosshairs"), while_sketching=True)


def _dot_sample(d):
    def draw(c, x, y, color):
        c.paint_mask(shapes.stroke_mask([(x + 8, y + 4)], d, square=True), color)
    return draw


for _r, _d in enumerate(TIP_SIZES):
    action(f"tip.{_r}", f"&{_d} px", checked=lambda ed, r=_r: ed.tip_now() == r,
           run=lambda ed, r=_r: ed.set_tip(r), sample=_dot_sample(_d), sample_w=16, help="draw.tip",
           while_sketching=True, half_view=False)
