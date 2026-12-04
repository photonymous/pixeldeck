"""Where the color chooser's parts are: its sizes and offsets, and the
boxes drawing and clicks both use (a part is never spelled twice)."""

from __future__ import annotations

from ....doc.deck import PALETTE_ROW
from ....ui.boxtext import FIELD_H, HEAD_H, foot_h, text_w


W_ = 140                        # the chooser's width
SWATCHES = PALETTE_ROW          # swatches a row holds: as many as fit in the chooser
SW, SW_STEP = 7, 8              # a swatch, and one to the next: neighbors share their 1 px ring
ROWS = ("MOST RECENT", "CUSTOM")    # the rows of swatches
SWATCH_Y, SWATCH_STEP = 56, 17     # the first row's name, down from the chooser's top; one row to the next
CUSTOM = 1                      # the row the author fills
HS_X, HS_Y, HS_W, HS_H = 5, 12, 84, 30     # the hue (across) and saturation (down) rectangle
STRIP_W = 5                     # the brightness and alpha strips: as tall as the rectangle
V_X, A_X = 93, 102
VALUES_Y = 44                   # the row of R, G, B and A boxes, down from the top
VALUE_X, VALUE_W, VALUE_STEP = 10, 17, 33   # the first box, a box's width, one box to the next
PAIR_SIZE, PAIR_STEP = 16, 8    # the two drawing-color squares and how far apart they sit
PAIR_X, PAIR_Y = 112, 14        # the foreground square: 1 px clear, inside its blue frame, of the frame's
PAIR_FRAME = (109, 11, 29, 29)  # top-left; the background's ring meets the frame's bottom-right
FOCUS_H = SWATCH_STEP * len(ROWS) + 2      # the blue frame round the swatches while they have the keys
BODY_H = SWATCH_Y - 2 + FOCUS_H + 1     # the height down to the rule above the keys, under that frame
SAMPLE = 23                     # the shape sample's size, and its outline's width
SAMPLE_RING = 3
DARK = 64                       # a color darker than this (`luma_int`) is dark: the sample's thin line is white
                                # between an outline and an interior that are both dark
SAMPLE_X, SAMPLE_Y = 110, 13    # the color's square (25 square), or the shape's sample
CHECKER = ((90, 90, 100), (150, 150, 160))     # the checkerboard's two grays (`widgets.checker`)
HEX_RIGHT = 13                  # the hex code's field ends this far from the box's right edge, clear of the grip
EYEDROPPER_LINE = [("E", "eyedropper"), ("#", "hex")]     # the second line of keys, in every color chooser
NO_COLOR_KEY = ("N", "none")    # after them, where there is room (not beside Keep open)
NONE_CHANNEL = 4                # the row of values' fifth stop: the no color swatch after A
KEEP = "&Keep open"             # the check box of a chooser opened directly on the slide: `K`
KEEP_BOX = 7                    # the check box's square
HEX_MAX = 8                     # RRGGBBAA


def swatch_spot(x: int, y: int, row: int, n: int):
    """The top-left corner of swatch `n` of `row`, in a chooser at (x, y)."""
    return x + 5 + n * SW_STEP, y + SWATCH_Y + 7 + row * SWATCH_STEP


def value_field(x: int, y: int, n: int):
    """The box of channel `n`'s value (R, G, B, A), in a chooser at (x, y):
    where it is clicked, and typed in."""
    return (x + VALUE_X + n * VALUE_STEP, y + VALUES_Y, VALUE_W, FIELD_H)


def none_swatch(x: int, y: int):
    """The no color swatch, after the A box, in a chooser at (x, y)."""
    fx, fy, fw, fh = value_field(x, y, 3)
    return (fx + fw + 3, fy + (fh - SW) // 2, SW, SW)


def none_ring(x: int, y: int):
    """The no color swatch with its ring, in a chooser at (x, y): where it
    is clicked."""
    sx, sy, sw, sh = none_swatch(x, y)
    return (sx - 1, sy - 1, sw + 2, sh + 2)


def swatches_frame(x: int, y: int, w: int):
    """The blue frame round the swatches while they have the keys, in a
    chooser at (x, y), `w` wide: a row clear of the box's border and of the
    swatches' rings. A click in it is the swatches'."""
    return (x + 2, y + SWATCH_Y - 2, w - 4, FOCUS_H)


def pair_squares(x: int, y: int):
    """The top-left corners of the foreground square and the background's,
    in a drawing colors chooser at (x, y)."""
    px, py = x + PAIR_X, y + PAIR_Y
    return (px, py), (px + PAIR_STEP, py + PAIR_STEP)


def sample_spot(x: int, y: int):
    """The top-left corner of the color's square, or of the shape's sample
    inside its frame, in a chooser at (x, y)."""
    return x + SAMPLE_X, y + SAMPLE_Y


def hs_box(x: int, y: int):
    """The hue and saturation rectangle, in a chooser at (x, y)."""
    return (x + HS_X, y + HS_Y, HS_W, HS_H)


def strip_box(x: int, y: int, n: int):
    """The brightness strip (0) or the alpha strip (1), in a chooser at (x, y)."""
    return (x + (V_X, A_X)[n], y + HS_Y, STRIP_W, HS_H)


def keep_box(box, lines: int):
    """Where the Keep open check box is, with its words, in a chooser at
    `box` that has this many `lines` of keys: at the left of the first
    line, kept open or not, so that checking the box does not move it (the
    chooser only loses the lines below)."""
    x, y, _w, h = box
    wide = KEEP_BOX + 3 + text_w(KEEP.replace("&", ""))
    return (x + 5, y + h - foot_h([[]] * lines) + 1, wide, KEEP_BOX)


def hex_field(x: int, y: int, w: int):
    """The box of the heading's hex readout, of a chooser at (x, y), `w`
    wide: a dark well, where a hex code is typed, room for `# ` and eight
    digits and the cursor, ending clear of the grip."""
    fw = text_w("# " + "0" * (HEX_MAX + 1)) + 3
    return (x + w - HEX_RIGHT - fw, y + 1, fw, HEAD_H)
