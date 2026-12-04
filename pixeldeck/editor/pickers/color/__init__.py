"""The color chooser: a rectangle of hue (across) and saturation (down),
a brightness strip and an alpha strip beside it, a row of R, G, B and A
values under it, a preview, and two rows of sixteen swatches, so a limited palette is something kept by habit, not by force:
the colors chosen last anywhere in the deck, and the deck's sixteen custom
slots, which only the author fills. (A color already on the slide is taken
with the eyedropper, `E`.) One rule for the custom row: the slot ringed in
yellow is the one being edited, empty or filled, and every change to the
color goes into it, wherever the keys are (the row's name says `EDITING
SLOT 3` meanwhile). A click or an arrow on a filled slot takes its color
and edits it; a click on an empty one puts the color there and edits it;
an arrow on an empty one edits it too, which it fills at the first change
of the color, or at `+`. `+` puts the color in the slot being edited, else
in the first empty one, and edits that; `Del` empties the slot being
edited. Editing ends with a MOST RECENT swatch, a second click on the slot,
`Del`, or the other of two colors being selected. Esc leaves the
custom slots as they are: they are no part of what a chooser changes on
the slide.
Both rows are kept with the deck (`Deck.recent`, `Deck.custom`).

No color is a color: fully see-through, `NO_COLOR` (0, 0, 0, 0), which
draws nothing and catches no clicks. The swatch after the A box sets it
(with two colors, the left button sets the selected color and the right
button the second color), as do Space with the keys on that swatch and `N` anywhere in the
chooser (`ColorPicker.no_color`). Its ring and strips stay where they were,
grayed out: the rectangle, the brightness strip or alpha raised again
start from the color they show (white, in a chooser opened on no color).

The chooser edits a target (`targets`) that has one color or two. The
preview is one square of the color; for the two drawing colors, two
overlapping squares; for a shape's outline and interior, a small sample of
the shape, its interior inside a ring of its outline with a thin line
between them (`draw_sample`). With two colors, the left button sets the
selected color, and the right button selects the second color and sets
it. The chooser remembers the color the user selected (`Target.remember`).
Esc is the way back to the color there was.

The rectangle and the strips are dragged from end to end; the arrows reach
the steps between, which are finer than their pixels. The chooser keeps
its own hue, saturation and brightness (`ColorPicker.hsv`), so a step that
rounds to the same red, green and blue still moves the ring, and a gray or
black keeps the hue it had.

The hex code in the heading, in a dark well, can be typed in: `#`, or a
click on it, starts typing a hex code there (`typed_color`), and `Ctrl+V`
takes one from the clipboard. So can each value, in its box: a click on
it, or a digit while a part that mixes the color has the keys, starts
typing a number from 0 to 255 there.

The chooser that `C` opens can be kept open while the user works on the
slide (`keep`, its Keep open check box): the one box that stays beside the
editor instead of in front of it. Kept open, it follows what `C` would
color.

The package: `layout` (where the parts are), `model` (the arithmetic of
colors and hex codes), `draw` (drawing the parts), `parts` (the parts that
take keys and clicks), `targets` (what a chooser colors), `keep` (Keep
open) and `picker` (`ColorPicker`, `color_over`, `sub_color`,
`type_hex_over`)."""

from .layout import (CUSTOM, EYEDROPPER_LINE, HS_W, PAIR_STEP, PAIR_X, PAIR_Y, SAMPLE_X, SAMPLE_Y,  # noqa: F401
                     SWATCHES, hex_field, hs_box, none_swatch, strip_box, swatch_spot, value_field)
from .model import hsv_rgb, level_at, level_row, typed_color  # noqa: F401
from .draw import row_name  # noqa: F401
from .picker import ColorPicker, color_over, sub_color, type_hex_over  # noqa: F401
from .targets import Target, drawing_colors, one_color, shape_colors  # noqa: F401
