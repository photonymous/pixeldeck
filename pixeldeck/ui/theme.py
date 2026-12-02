"""Colors and sizes of the interface.

Colors are named by their role, not by what they look like: `T.TEXT` is
the color of text, whatever the mode. Each mode has a palette giving every
role a color, and `use(mode)` makes it the one in force, by setting this
module's names. Everything that draws therefore reads `T.ROLE` when it
draws, never at import (a test holds the code to that).

Dark: flat dark panels with a one-pixel light border; yellow for keys and
hot letters; blue for the highlighted row. Light: pale panels with a dark
border; burnt orange for keys; pale blue for the highlighted row.

`BLACK` and `WHITE` are not roles: they are the two literal colors, for
marks that lie over a slide (handles, marching ants, the Enter mark, a
slider's knob), which must show on any slide in any mode.
"""

from contextlib import contextmanager

from ..pixels import font as fonts
from ..pixels.patterns import BLACK, WHITE

PALETTES = {
    "dark": {
        "BACK": BLACK,              # behind everything: keylines, wells
        "BARS": (64, 64, 64),       # the window beside the picture, while editing
        "FRONT": WHITE,             # the strongest ink: headings, the ring of what is chosen
        "BG": (14, 14, 20),         # a panel
        "EDGE": (104, 104, 124),    # a panel's border, rules
        "TEXT": (206, 206, 216),
        "DIM": (120, 120, 138),     # secondary text
        "HOT": (255, 214, 64),      # keys and the letter you press
        "SEL": (40, 84, 190),       # the highlighted row
        "SEL_IDLE": (44, 44, 60),   # the chosen row of a list that does not have the keys: gray, not blue
        "SEL_TEXT": WHITE,          # text on a highlighted row
        "SEL_DIM": (190, 200, 235),  # secondary text on a highlighted row
        "SEL_GRAYED": (128, 146, 206),  # a gray entry's text on a highlighted row
        "TITLE_BG": (38, 38, 52),   # a heading band
        "TITLE_TEXT": (160, 160, 180),  # a right-click menu's heading
        "SCROLL_TRACK": (56, 56, 74),
        "ALERT": (230, 80, 80),     # frame of an error message
        "GRAYED": (72, 72, 88),     # an entry that cannot be used
        "LOGO": ((255, 214, 64), (255, 241, 214), (92, 50, 110)),   # PIXEL, DECK, their shadow
        "VEIL": 0,                  # the gray level a dialog pushes the screen behind it toward
        "PAPER": (0, 0, 0, 255),    # a new deck's slide (a deck's colors: r, g, b, a)
        "INK": (255, 255, 255, 255),  # a new deck's drawing color
    },
    # Chosen for the job, not inverted by a formula: burnt orange where Dark
    # has yellow, and a pale highlighted row with black text, so that the
    # same HOT, TEXT and DIM can be drawn on a panel and on a highlighted row.
    "light": {
        "BACK": WHITE,
        "BARS": (192, 192, 192),
        "FRONT": BLACK,
        "BG": (238, 238, 243),
        "EDGE": (110, 110, 130),
        "TEXT": (40, 40, 52),
        "DIM": (112, 112, 130),
        "HOT": (184, 68, 0),
        "SEL": (184, 210, 255),
        "SEL_IDLE": (212, 212, 224),
        "SEL_TEXT": BLACK,
        "SEL_DIM": (64, 78, 124),
        "SEL_GRAYED": (112, 128, 168),
        "TITLE_BG": (210, 210, 224),
        "TITLE_TEXT": (84, 84, 104),
        "SCROLL_TRACK": (198, 198, 212),
        "ALERT": (204, 44, 44),
        "GRAYED": (178, 178, 192),
        "LOGO": ((226, 120, 0), (92, 50, 110), (255, 214, 140)),
        "VEIL": 255,
        "PAPER": (255, 255, 255, 255),
        "INK": (0, 0, 0, 255),
    },
}
MODES = tuple(PALETTES)
DEFAULT_MODE = "dark"
mode = DEFAULT_MODE


def use(name: str) -> None:
    """Make this mode's palette the one in force."""
    global mode
    globals().update(PALETTES[name])
    mode = name


@contextmanager
def using(name: str):
    """This mode's palette while the `with` block runs, and the one in force
    before it again afterward."""
    was = mode
    use(name)
    try:
        yield
    finally:
        use(was)


use(DEFAULT_MODE)

ROW_H = 9
BAR_H = 10
UNDER_BAR = BAR_H + 1    # the first row under the menu bar
TITLE_H = 10
SEP_H = 5
CHAR_W = 6


def uifont():
    return fonts.ui_font()


def tiny():
    """Nano 3x5, the font of the boxes (ui/boxtext.py)."""
    return fonts.font("nano")
