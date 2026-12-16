"""For each approved screen, a script of real input that brings the real
program to the state the screen shows. The golden test then requires all
57,600 pixels of the program's frame to equal the approved frame.

Set-up (which deck is open, the current style) uses driver helpers; what the
screen shows is reached by pressing keys and moving the mouse.
"""

from __future__ import annotations

import functools
import math
import random
from dataclasses import replace
from typing import Callable, Dict

from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Text
from pixeldeck.doc.style import Style
from pixeldeck.edit import folds
from pixeldeck.editor import marks
from pixeldeck.editor.pickers.color import swatch_spot
from pixeldeck.pixels import png
from pixeldeck.pixels.surface import Image
from pixeldeck.ui.menu import REVEAL_HOLD_MS, REVEAL_STEP_MS
from pixeldeck.ui.widgets import text_w

from devtools import files as F
from devtools.driver import DECKS, HOME, Driver, sample_bytes, sample_deck, starting_with

SCENARIOS: Dict[str, Callable[[], Driver]] = {}

# What the scenarios aim at in the sample deck (tests/fixtures/pitch.pdeck):
# its colors, the lines of slide 2, the fourth bar of slide 3, and the
# moment slide 7 is looked at (each GIF's speed was chosen to show a
# particular frame then).
CORAL, CREAM, GOLD, INK, SKY = (255, 124, 92), (255, 241, 214), (255, 214, 64), (20, 16, 36), (80, 170, 230)
WHY_LINES = ["► Every pixel is a decision.", "► Blocky is a look, not a bug.",
             "► You can count them: 57,600.", "► Nobody squints at slide 14."]
BAR_3 = (248, 52, 44, 96)
GIF_TIME = 1200


def squiggle(x0: int, x1: int, base: int, amp: float, period: float, wobble: float = 0.0):
    """A hand-drawn looking stroke: one sine plus a slower, smaller one."""
    return [(x, int(round(base + amp * math.sin((x - x0) / period)
                          + wobble * math.sin((x - x0) / (period * 2.7) + 1.3))))
            for x in range(x0, x1 + 1, 2)]


def golden(name: str):
    def wrap(fn):
        SCENARIOS[name] = fn
        return fn
    return wrap


def recent_driver(**kw) -> Driver:
    return Driver(recent=F.RECENT_PATHS, **kw)


def examples_driver() -> Driver:
    """The installed program, with its sample decks in place."""
    folder = HOME + "/.local/share/pixeldeck/app/decks/"
    d = Driver(files={folder + "tutorial.pdeck": sample_bytes(), folder + "showcase.pdeck": sample_bytes()})
    d.platform.samples = [folder + "tutorial.pdeck", folder + "showcase.pdeck"]
    return d


def with_files(damaged: str = "", export: bool = False) -> Driver:
    return F.driver(damaged, export, recent=F.RECENT_PATHS)


# ---------------------------------------------------------------------------
# Part 1: the menus
# ---------------------------------------------------------------------------
@golden("title_menu_first_launch")
def _():
    return Driver().key("Esc")


@golden("menu_bar")
def _():
    return Driver().hold("Alt").move(150, 92)


@golden("menu_file")
def _():
    d = recent_driver().open_sample(0, modified=True)
    return d.key("Alt+f").point_at("Save")


@golden("menu_file_long_name")
def _():
    # The File menu's heading band shows at most 30 characters of the
    # filename: the extension kept, and … in the middle of the rest.
    d = recent_driver().open_sample(0, modified=True, path=DECKS + "/quarterly-business-review-2026-final.pdeck")
    return d.key("Alt+f").point_at("Save")


@golden("menu_file_path")
def _():
    # The heading band highlighted (Down, then Up). One second later, the deck's full path
    # moves right, one screen pixel every 30 ms, until the left end of the path shows.
    d = recent_driver().open_sample(0, modified=True, path=DECKS + "/quarterly-business-review-2026-final.pdeck")
    d.key("Alt+f", "Down", "Up").at(1000)
    level = d.opened().levels[0]
    distance = text_w(level.title_path) - text_w(level.title)
    return d.at(1000 + REVEAL_HOLD_MS + distance * REVEAL_STEP_MS)


@golden("menu_file_recent_path")
def _():
    # Entry 2 of Open recent highlighted, halfway through the motion: the key 2 stays in place,
    # and the folders of the deck's full path show in part.
    d = recent_driver().open_sample(0, modified=True).key("Alt+f", "r", "Down").at(1000)
    return d.at(1000 + REVEAL_HOLD_MS + text_w("~/decks/") // 2 * REVEAL_STEP_MS)


@golden("menu_bar_unsaved")
def _():
    # With unsaved changes, the unsaved mark: a yellow * at the right end of the bar.
    return Driver().open_sample(0, modified=True).hold("Alt").move(150, 92)


@golden("menu_unsaved")
def _():
    # Alt+* opens the unsaved mark's menu, against the right edge, the filename in its heading band.
    return Driver().open_sample(0, modified=True).key("Alt+*").point_at("Save")


@golden("menu_view")
def _():
    # The View menu, zoomed in to 4x: the pointer hovers over the pan row's up arrow,
    # which alone takes the highlight.
    from pixeldeck.ui.menu import cell_boxes
    d = Driver().open_sample(0, modified=True).wheel(160, 90, -1, 3).key("Alt+v")
    level = d.opened().levels[0]
    n = next(k for k, i in enumerate(level.items) if i is not None and i.name == "view.pan")
    x, y, w, h = cell_boxes(level.rows[n], level.items[n])[1]
    return d.move(x + 2, y + 4)


@golden("menu_view_1x")
def _():
    # At 1x, the pan row is gray. Its letter highlights the left arrow, gray on the highlight.
    return Driver().open_sample(0, modified=True).key("Alt+v", "n")


@golden("menu_view_edge")
def _():
    # Against the right edge of the slide, the right arrow is gray; Right moves the highlight onto it.
    d = Driver().open_sample(0, modified=True).wheel(160, 90, -1, 3)
    return d.key(*["Shift+Right"] * 40).key("Alt+v", "n", "Right", "Right")


@golden("menu_help")
def _():
    # The Help menu: Explain shows ?, the key of the help pointer.
    return examples_driver().open_sample(0, modified=True).key("Alt+h").point_at("Explain")


@golden("menu_help_examples")
def _():
    d = examples_driver().open_sample(0, modified=True)
    return d.key("Alt+h").open_at("Examples").point_at("Tutorial")


@golden("menu_file_recent")
def _():
    d = recent_driver().open_sample(0, modified=True)
    return d.key("Alt+f").open_at("Open recent").point_at("2 roadmap-2027.pdeck")


@golden("menu_file_recent_scrolled")
def _():
    d = recent_driver().open_sample(0, modified=True)
    d.key("Alt+f").open_at("Open recent").point_at("2 roadmap-2027.pdeck")
    x, y = d.app.pointer_pos
    return d.wheel(x, y, 1, times=12).point_at("Clear recent")


@golden("menu_edit")
def _():
    d = Driver().open_sample(4, modified=True).click_on("star")
    return d.key("Alt+e").point_at("Duplicate")


@golden("menu_slide_background")
def _():
    d = Driver().open_sample(5, modified=True)
    return d.key("Alt+s").open_at("Background").point_at("Gradient...")


@golden("menu_slide_transition")
def _():
    d = Driver().open_sample(5, modified=True)
    return d.key("Alt+s").open_at("Transition").point_at("Dissolve")


@golden("menu_tools_pencil_tip")
def _():
    d = Driver().open_sample(4, modified=True)
    d.key("Alt+t", "p")              # the Pencil tool
    d.key("Alt+t", "z", "5")            # the 5x5 tip
    return d.key("Alt+t").open_at("Tip size").point_at("7 px")


def object_menu(slide: int, tag: str, *path: str, at: int = 0) -> Driver:
    """The Object menu, the pointer resting on each entry of `path` in turn."""
    d = Driver().open_sample(slide, modified=True).click_on(tag)
    d.at(at)
    d.key("Alt+o")
    for label in path[:-1]:
        d.open_at(label)                 # a submenu opens when its entry is clicked
    if path:
        d.point_at(path[-1])
    return d


@golden("pick_outline_line")
def _():
    # The Line box of a line: 4 px chosen, stepped up from 2 px, and the arrows row has the keys
    # (Object > Line...). It opens by the pointer, clear of the line.
    d = Driver().open_sample(4, modified=True).click_on("arrow").move(60, 40)
    d.key("Alt+o", "l", "Right", "Right", "a", "Right", "Right", "Right")
    return d.move_in_box(120, 56)


@golden("pick_outline_shape")
def _():
    # The Outline box of a circle: no arrows row, dashed chosen.
    d = Driver().open_sample(4, modified=True).click_on("circle").move(250, 60)
    d.key("Alt+o", "l", "d", "Right", "Right")
    return d.move_in_box(110, 43)


@golden("box_dragged")
def _():
    # The circle's Outline box, dragged by its heading from where it opened
    # (pick_outline_shape) to the bottom-left corner: the pointer is four
    # arrows while it is over the heading.
    d = Driver().open_sample(4, modified=True).click_on("circle").move(250, 60)
    d.key("Alt+o", "l")
    x, y = d.box()[:2]
    d.drag((x + 100, y + 5), (101, 86))
    return d.move(103, 87)


@golden("menu_object_text")
def _():
    # A text selected: Text style... opens its box; Edit text and Character
    # map are entries of their own.
    return object_menu(0, "pixel", "Text style...")


@golden("pick_text")
def _():
    # The Text style box of a text of two lines: centered, the Justify row has the
    # keys (Object > Text style...). It opens by the pointer, clear of the text.
    d = Driver().open_sample(1, modified=True, without=["line2", "line3"])
    d.click_on("line1").key("Enter", "Enter").type("So count them.").key("Esc")
    d.click_on("line1").move(150, 120).key("Alt+o", "s", "j", "Right")
    return d.move_in_box(120, 70)


@golden("pick_recolor")
def _():
    # The Replace color box of a GIF: its coral taken with Ctrl+click and
    # the Pencil, the right button's color a sky blue, so every frame's
    # coral is blue on the slide under the box (Object > Image > Replace color...,
    # Preview checked). The eyedropper on the GIF still reads the coral.
    d = Driver().open_sample(6, modified=True)
    x, y = d.pixel_of("slime2")
    d.click(x, y).key("p").down(x, y, ctrl=True).up(x, y).key("s")
    d.session.bg_ink = SKY + (255,)
    d.move(150, 60).key("Alt+o", "i", "l", "p")
    return d.move(x, y).at(GIF_TIME)


@golden("pick_draw_outline")
def _():
    # The Draw outline box of a GIF whose art touches its edges: the white
    # outline is previewed outside them (Object > Image > Draw outline...).
    d = Driver().open_sample(6, modified=True).click_on("slime2")
    d.session.deck = replace(d.session.deck, recent=((255, 255, 255),))
    return d.move(150, 60).key("Alt+o", "i", "o", "Right").move_in_box(112, 28).at(GIF_TIME)


@golden("pick_playback")
def _():
    # The GIF playback box of a GIF: ping-pong, two steps faster, the Speed
    # row has the keys (Object > Image > GIF playback...). It opens by the pointer,
    # clear of the GIF, which plays on under it.
    d = Driver().open_sample(6, modified=True).click_on("slime2").move(150, 60)
    d.key("Alt+o", "i", "p", "p", "Right", "Right", "+", "+")
    d.at(GIF_TIME)
    return d.move_in_box(130, 40)


@golden("menu_object_next")
def _():
    # The Rectangle tool and nothing selected: the entries for a rectangle's style are live.
    d = Driver().open_sample(4, modified=True)
    d.session.style = d.style_of("rect", 4)
    return d.key("r", "Alt+o").open_at("Interior").point_at("Dither...")


@golden("menu_object_gif")
def _():
    return object_menu(6, "slime2", "Image", "Interpolation", at=GIF_TIME)


# -- right-click menus --------------------------------------------------------------
@golden("context_shape")
def _():
    d = Driver().open_sample(4)
    return d.right_click(232, 118).open_at("Order").point_at("Raise")


@golden("context_line")
def _():
    d = Driver().open_sample(4).click_on("arrow")
    return d.right_click(92, 58).point_at("Line...")     # on its end's pixel: a line is grabbed by its own pixels


@golden("context_text")
def _():
    d = Driver().open_sample(3)
    return d.right_click(176, 142).point_at("Text style...")


@golden("context_gif")
def _():
    d = Driver().open_sample(6).click_on("slime1")
    d.at(GIF_TIME)
    return d.right_click(43, 126).open_at("Image").open_at("Interpolation").point_at("Linear")


@golden("context_several")
def _():
    d = Driver().open_sample(4)
    d.drag((183, 100), (312, 161))
    return d.right_click(196, 122).open_at("Interior").point_at("Color...")


@golden("context_background")
def _():
    d = Driver().open_sample(5)
    return d.right_click(74, 16).point_at("Background gradient...")


@golden("title_menu_mid_edit")
def _():
    return Driver().open_sample(4).key("Esc")


# ---------------------------------------------------------------------------
# Help
# ---------------------------------------------------------------------------
@golden("help_menu_item")
def _():
    d = Driver().open_sample(6, modified=True).at(GIF_TIME)
    d.key("Alt+f").point_at("Import...")
    x, y = d.app.pointer_pos
    return d.key("?").move(x + 1, y).move(x, y)


@golden("help_gray_entry")
def _():
    d = Driver().open_sample(0, modified=True)
    d.key("Alt+t")
    d.key("Down", times=8)              # the keys reach a gray entry too: Floodfill, nothing selected
    return d.key("?").leave()


@golden("help_search")
def _():
    d = Driver().open_sample(4, modified=True).move(236, 136)
    return d.key("?", "/").type("fill").key("Down")     # search help, from the help pointer


@golden("find_command")
def _():
    # Help > Find command (`/`): the commands that match "color", best first.
    return Driver().open_sample(4, modified=True).key("/").type("color").leave()


@golden("find_command_scrolled")
def _():
    # The list scrolled down: the bands above and below the 6 rows.
    return Driver().open_sample(4, modified=True).key("/").type("a").key("Down", times=8).leave()


@golden("find_command_gray")
def _():
    # A gray command highlighted: a box at the bottom says what it needs.
    return Driver().open_sample(4, modified=True).key("/").type("frame time").leave()


@golden("find_command_long_reason")
def _():
    # The longest statement of what a gray command needs, on several lines.
    return Driver().open_sample(4, modified=True).key("/").type("crop to slide").leave()


@golden("find_command_busy_slide")
def _():
    # The command bar over the title slide: the blurred background.
    return Driver().open_sample(0, modified=True).key("/").type("zoom").leave()


@golden("help_selected_object")
def _():
    d = Driver().open_sample(0, modified=True).click_on("deck")
    d.move(104 + 188 - 8, 56 - 28).key("?")                    # ? is the help pointer, a selection or not
    return d.click_on("deck").leave()                # it explains what it clicks; no pointer shown


@golden("help_pointer")
def _():
    d = Driver().open_sample(4, modified=True)
    return d.key("?").hold("Alt").move(236, 136)       # the help pointer, then the menu bar (Alt+? opens Help)


@golden("help_clicked")
def _():
    # The help pointer clicks the File menu's heading band: the deck's filename.
    d = Driver().open_sample(4, modified=True)
    return d.key("?", "Alt+f").click(40, 16)


@golden("help_scrolled")
def _():
    d = Driver().open_sample(4, modified=True)
    x, y = d.pixel_of("pen0")           # a bitmap: more help than the screen holds
    return d.click(x, y).key("?").click(x, y).wheel(x, y, 1, 2)   # the help pointer explains it


# ---------------------------------------------------------------------------
# Part 2: no menu open
# ---------------------------------------------------------------------------
@golden("launch")
def _():
    return Driver().move(214, 118)


@golden("drag_rectangle")
def _():
    d = Driver().open_sample(2, without=["bar3", "bar3labels"])
    d.session.style = Style(ink=CREAM, fill=GOLD, fill2=CORAL,
                            pattern="d8")
    x, y, w, h = BAR_3
    return d.key("r").drag((x, y + h - 1), (x + w - 1, y), release=False)


@golden("drag_line")
def _():
    d = Driver().open_sample(4, without=["arrow"])
    d.session.style = d.style_of("arrow", 4)
    return d.key("l").drag((20, 40), (92, 58), release=False)


@golden("drag_circle")
def _():
    d = Driver().open_sample(4, without=["circle"])
    d.session.style = d.style_of("circle", 4)
    return d.key("i").drag((194, 34 + 47), (194 + 47, 34), release=False)


@golden("resize_circle")
def _():
    d = Driver().open_sample(4).click_on("circle")
    return d.drag((241, 81), (253, 77), release=False)      # the corner handle, on the outline


@golden("select_box")
def _():
    return Driver().open_sample(4).drag((183, 100), (312, 161), release=False)


@golden("select_several")
def _():
    d = Driver().open_sample(4)
    d.drag((183, 100), (312, 161))
    d.at(200)
    return d.drag((232, 134), (218, 128), release=False)


@golden("pencil_stroke")
def _():
    d = Driver().open_sample(4)
    d.session.style = Style(ink=GOLD)
    d.session.tip = 3
    pts = squiggle(200, 280, 20, 4, 6.0, 1.5)
    return d.key("p").stroke(pts)


@golden("drawing_aids")
def _():
    # A 24x24 sketch on a new deck, drawn in with Tools > Mirror > Horizontal
    # and Vertical and Tools > Tiled on, zoomed in: one curve in its top-left
    # quarter comes four times, and its copies all round show the tile.
    d = Driver()
    d.session.style = Style(ink=GOLD)
    d.key("p").drag((100, 60), (123, 83))                   # the sketch: a diagonal 24x24
    d.key("Alt+t", "m", "h", "v", "Esc", "e", "Alt")       # the letters leave the menus open: Alt closes them
    d.wheel(112, 72, -1, 2)
    d.session.style = Style(ink=CORAL)
    view = d.app.editor.view
    d.stroke([view.pt(*p) for p in ((103, 70), (104, 66), (106, 63), (109, 62), (111, 61))], release=True)
    return d.at(3000).move(300, 20)


@golden("mirror_line_grab")
def _():
    # The drawing_aids sketch, the pointer where the vertical mirror line
    # crosses the top of the ants: that line solid, with its grabber across
    # it, the horizontal one still half see-through.
    d = SCENARIOS["drawing_aids"]()
    ed = d.app.editor
    obj = ed.mirror_shown()
    x, y, _w, _h = ed.view.box(obj.box())
    a, _b = marks.fold_lines(folds.at(obj)[0], ed.view.ox, ed.view.k)
    return d.move(a, y)


@golden("mirror_keys_held")
def _():
    # The drawing_aids sketch with M held down: the hint line names the
    # Mirror keys, M+H and M+V.
    return SCENARIOS["drawing_aids"]().press("m", repeats=2)


@golden("status_out_of_the_way")
def _():
    # The pencil comes to the bottom-right corner; the readout has moved to the bottom-left.
    d = Driver().open_sample(4)
    d.session.style = Style(ink=GOLD)
    d.session.tip = 2
    pts = squiggle(250, 306, 168, 3, 5.0, 1.0)
    return d.key("p").stroke(pts)


@golden("status_above_a_hint")
def _():
    # A polygon's hint line has the bottom-left corner, so the readout goes to the top-right.
    d = Driver().open_sample(4)
    d.session.style = Style(ink=CREAM)
    d.key("g")
    for p in ((236, 150), (262, 138), (290, 152)):
        d.click(*p)
    return d.move(300, 170)


@golden("editing_1_to_1")
def _():
    # A copy of the circle as a bitmap, rotated a quarter and stretched, with the pencil chosen.
    d = Driver().open_sample(4).click_on("circle").key("Ctrl+b", "Ctrl+v", "Ctrl+r")
    x, y, w, h = d.session.selected()[0].box()
    d.drag((x + w - 1, y + h // 2), (x + w + 30, y + h // 2))
    return d.key("p").move(150, 96)


@golden("fill_flooded")
def _():
    # A box drawn with the pencil on slide 5, and its inside flooded with the Floodfill tool.
    d = Driver().open_sample(4)
    d.session.style = Style(ink=CREAM)
    d.session.tip = 2
    d.key("p")
    corners = [(250, 96), (300, 96), (300, 106), (250, 106), (250, 96)]
    for a, b in zip(corners, corners[1:]):
        d.drag(a, b)
    d.session.style = Style(ink=CORAL)
    return d.key("f").click(280, 101)


@golden("polygon_points")
def _():
    d = Driver().open_sample(0, modified=True, without=["near"])
    d.session.style = Style(ink=INK)
    deck, tags = sample_deck()
    near = deck.slides[0].find(tags[0]["near"][0]).points
    d.key("g").hold("Alt")                      # the menu bar shows while Alt is held
    for p in near[:6]:
        d.click(*p)
    return d.move(*near[6])


@golden("typing_text")
def _():
    d = Driver().open_sample(1, without=["line3"])
    d.session.style = Style(ink=CREAM)
    d.session.font = "console16"
    return d.key("t").click(24, 110).type(WHY_LINES[3][:22])


@golden("select_in_text")
def _():
    d = Driver().open_sample(1).click_on("line1").key("Enter", "Home")
    return d.key(*["Right"] * 2, *["Shift+Right"] * 6)       # "Blocky", after the arrow and its space


@golden("typing_next_line")
def _():
    d = Driver().open_sample(1, without=["line2", "line3"]).click_on("line1")
    return d.key("Enter", "Enter").type(WHY_LINES[2][:13])


@golden("text_line_gap")
def _():
    # A new text of two lines in Calculator 5x7 at 2x, being typed with a
    # space of 3 between its lines (set in the Text style box): 3 slide
    # pixels between the descenders of the first and the capitals of the
    # second, not scaled with the text. (At 0, the default, they would touch.)
    d = Driver().open_sample(4, without=["star"])
    d.session.sx = d.session.sy = 2
    d.session.line_gap = 3
    return d.key("t").click(250, 34).type("jog").key("Enter").type("Hi!").at(250)


@golden("pick_character")
def _():
    d = Driver().open_sample(3)
    obj = d.obj("console")
    d.click_on("console").key("Enter")
    d.key(*["Backspace"] * (len(obj.text) - obj.text.index("╦")))
    d.move(20, 76).key("F2")
    layer = d.app.stack.top
    while layer.current != "╦":
        d.key("Right")
    return d.move_in_box(226, 84)


@golden("edit_text")
def _():
    d = Driver().open_sample(5)
    obj = d.obj("tail")
    d.click_on("tail").key("Enter")
    return d.key(*["Left"] * (len(obj.text) - obj.text.index("ribbon")))


@golden("drag_text")
def _():
    d = Driver().open_sample(7)
    d.at(200)
    return d.drag((172, 116), (188, 122), release=False)


def font_picker(page: int) -> Driver:
    d = Driver().open_sample(3).click_on("big").move(138, 13)
    d.key("Alt+o", "s", "f")
    d.key("PgDn", times=page)
    return d.move_in_box(120, 82 if page == 0 else 40)


@golden("pick_font")
def _():
    return font_picker(0)


@golden("pick_font_page_2")
def _():
    return font_picker(1)


@golden("pick_font_page_3")
def _():
    # The last page: the largest fonts, Display 19x16 at the end.
    return font_picker(2)


@golden("pick_color_hex")
def _():
    # The same chooser, a hex code being typed in its heading (#, then
    # digits): six typed, the fill already that color on the slide, the
    # cursor waiting for the alpha.
    d = Driver().open_sample(4).click_on("rect").move(162, 66)
    d.key("Alt+o", "n", "c", "#")
    return d.type("FF6B2C").move(60, 160)


@golden("pick_color_value")
def _():
    # The same chooser, G's value clicked and being typed: a field, blue,
    # "12" in it with the cursor after, the fill already that green.
    d = Driver().open_sample(4).click_on("rect").move(162, 66)
    d.key("Alt+o", "n", "c")
    from pixeldeck.editor.pickers.color import value_field
    fx, fy, fw, _fh = value_field(*d.box()[:2], 1)
    d.click(fx + fw // 2, fy + 4).type("12")
    return d.move(60, 160)


@golden("pick_drawing_colors")
def _():
    # Tools > Colors... (the two drawing colors as overlapping squares, X:swap),
    # the keys on the swatches, moved down to CUSTOM and along to its second
    # color: framed in blue, the color taken, Del:remove beside +:add.
    d = Driver().open_sample(4)
    d.move(40, 60).key("Alt+t", "c")
    d.app.frame()
    d.key(*["Tab"] * 5, "Down", "Right", "Right")         # past the squares to the swatches
    return d.move(20, 170)


@golden("pick_drawing_colors_pair")
def _():
    # Tools > Colors, Tab to the two squares (after the alpha strip): framed
    # in blue, Right rings the background, which N then makes no color.
    d = Driver().open_sample(4)
    d.session.bg_ink = (40, 200, 90, 255)
    d.move(40, 60).key("Alt+t", "c")
    d.app.frame()
    d.key("Tab", "Tab", "Tab", "Right")
    return d.move(20, 170)


@golden("pick_no_color")
def _():
    # The rectangle's fill chooser, the keys moved Right past A onto the no
    # color swatch (ringed yellow, Space:none) and Space pressed: no
    # color, hex 000000 00, the rectangle and the strips grayed out where
    # they were.
    d = Driver().open_sample(4).click_on("rect").move(162, 66)
    d.key("c", "i")
    d.app.frame()
    d.key("Tab", "Tab", "Tab", "Right", "Right", "Right", "Right", "Space")
    return d.move(60, 170)


@golden("box_off_screen")
def _():
    # The circle's Outline box dragged by its heading past the left edge of
    # the screen: most of it off, the right end of its heading (the grip)
    # still there to take hold of.
    d = Driver().open_sample(4, modified=True).click_on("circle").move(250, 60)
    d.key("Alt+o", "l")
    x, y, w, _h = d.box()
    d.drag((x + w - 5, y + 5), (40, 60))
    return d.move(42, 61)


@golden("pick_color")
def _():
    d = Driver().open_sample(4).click_on("rect").move(162, 66)
    d.key("Alt+o", "n", "c")
    picker = d.opened()
    n = picker.colors()[0].index(SKY)
    bx, by = picker.box[:2]
    from pixeldeck.editor.pickers.color import level_row, strip_box
    sx, sy = swatch_spot(bx, by, 0, n)
    d.click(sx + 3, sy + 3, button=3)                 # the SKY swatch of MOST RECENT, right button: the interior
    d.key(*["Tab"] * 3)                               # round to the alpha strip
    d.key(*["Down"] * (255 - 200))
    d.app.frame()
    ax, ay, _aw, _ah = strip_box(*picker.box[:2], 1)
    return d.move(ax + 3, ay + level_row(200) + 2)    # on the alpha strip's knob


@golden("pick_from_screen")
def _():
    d = Driver().open_sample(0)
    d.right_click(10, 100).key("c", "e")
    return d.move(150, 92)


@golden("enter_mark_off_view")
def _():
    # Zoomed in at the top-left, the selected text out of view: its Enter
    # mark stays on the screen, and the readout keeps clear of it.
    d = Driver().open_sample(3, modified=True).click_on("wide")
    return d.wheel(0, 0, -1).move(150, 60)


@golden("pick_line_color")
def _():
    # A line's color: one square, no fill, no "none".
    d = Driver().open_sample(4).click_on("arrow").move(60, 100)
    return d.key("Alt+o", "l", "c")


@golden("pick_circle_outline")
def _():
    # A circle's outline and fill in one chooser, the ring chosen by O.
    d = Driver().open_sample(4).click_on("circle").move(20, 30)
    return d.key("Alt+o", "n", "c", "o")


@golden("pick_hollow_fill")
def _():
    # A hollow rectangle just drawn, and so selected with the Select tool,
    # then C, then I (Interior). The rectangle has no fill, which the
    # chooser shows as fully transparent (#FFFFFF 00); there is no "none".
    d = Driver()
    d.key("r").drag((40, 40), (110, 90)).move(200, 30)
    return d.key("c", "i")


@golden("pick_dither")
def _():
    d = Driver().open_sample(2).click_on("bar2").move(8, 30)
    d.key("Alt+o", "n", "d")
    return d.move_in_box(54, 52)


@golden("pick_gradient")
def _():
    d = Driver().open_sample(0)
    d.move(182, 22).key("Alt+s", "b", "g", "Down", "Down")
    return d.move_in_box(84, 37)


@golden("pick_gradient_interior")
def _():
    # Object > Interior > Gradient... for a rectangle: Dither and Smooth
    # both checked (Floyd-Steinberg), pointing down and to the right (300
    # degrees), the Angle row has the keys.
    d = Driver().open_sample(4, modified=True).click_on("rect").move(150, 120)
    d.key("Alt+o", "n", "g", "End", "Right", "Space", "Up", "Right", "Right")
    return d.move(300, 20)


@golden("import_image")
def _():
    d = with_files().open_sample(6, without=["slime1", "slime2", "slime4", "slimewide"])
    return d.key("Ctrl+i", "Backspace").type("a").key("Enter").type("s").key("Enter").type("sl")


@golden("background_image")
def _():
    d = with_files().open_sample(5)
    d.right_click(310, 40).key("i", "Backspace").type("a").key("Enter").type("b").key("Enter")
    return d.type("su").leave()                                  # the screen shows no pointer


@functools.lru_cache(maxsize=None)
def landscape(w=200, h=120) -> Image:
    """A made-up photograph: sky, sun, hills and sea, in smooth shades (made
    here, so that the screen needs no JPEG decoder, whose pixels vary).
    Made once per size and shared: its pixels are bytes, never changed."""
    out = bytearray()
    for y in range(h):
        for x in range(w):
            hill = 70 + 14 * math.sin(x / 23) + 6 * math.sin(x / 7 + 1)
            if y > 95:                                          # the sea
                t = (y - 95) / (h - 95)
                px = (20, int(90 + 60 * t + 20 * math.sin(x / 5 + y)), int(150 + 60 * t))
            elif y > hill:                                      # the hills
                t = (y - hill) / max(1.0, 95 - hill)
                px = (int(40 + 50 * t), int(120 - 50 * t), int(40 + 10 * t))
            else:                                               # the sky, and the sun
                t = y / 80
                px = (int(250 - 120 * t), int(150 + 60 * t), int(90 + 160 * t))
                sun = math.hypot(x - 145, y - 38)
                if sun < 16:
                    px = (255, 250, int(200 + 3 * sun))
                elif sun < 30:
                    k = (30 - sun) / 14
                    px = tuple(int(c + (255 - c) * k * 0.6) for c in px)
            out += bytes(max(0, min(255, c)) for c in px) + b"\xff"
    return Image(w, h, bytes(out))


@golden("jpeg_colors")
def _():
    # A JPEG just chosen in Import: on the slide at once, in 4 bits (2x2x2
    # cube + 8 grays), dithered; the PICTURE box beside it. It fits the
    # slide, so Size is gray, and it has many colors, so Blend is too.
    d = Driver().open_sample(4)
    d.move(296, 160)
    d.app.editor.files.import_photo(landscape())
    return d.key("4").leave()


@golden("jpeg_colors_auto")
def _():
    # A JPEG of a picture drawn in a few colors, just chosen in Import: a
    # palette is found in it, so it starts at auto, ticked beside the bits,
    # shown in the colors it was drawn in, found from its pixels (here the
    # landscape in flat fields, with a JPEG's noise made up). The bits and
    # Dither are gray: nothing is dithered at auto.
    from pixeldeck.pixels.palette import reduced
    flat = reduced(landscape(), 5, False, False)
    rnd = random.Random(9)
    noisy = bytearray(flat.data)
    for i in range(0, len(noisy), 4):
        for ch in range(3):
            noisy[i + ch] = max(0, min(255, round(noisy[i + ch] + rnd.gauss(0, 3))))
    d = Driver().open_sample(4)
    d.move(296, 160)
    d.app.editor.files.import_photo(Image(flat.w, flat.h, bytes(noisy)))
    return d.leave()


@functools.lru_cache(maxsize=None)
def program_window(w=720, h=400) -> Image:
    """A made-up screenshot of a program, larger than the slide, in a few
    flat colors: a title bar, a list down the side, lines of text and a
    chart. Thin rules a pixel wide, so that it is no enlarged pixel art."""
    px = [[(236, 236, 240)] * w for _ in range(h)]

    def rect(x0, y0, x1, y1, col):
        for yy in range(max(0, y0), min(h, y1)):
            px[yy][max(0, x0):min(w, x1)] = [col] * (min(w, x1) - max(0, x0))
    rect(0, 0, w, 31, (52, 58, 74))
    for i, col in enumerate([(230, 80, 70), (240, 190, 60), (90, 190, 90)]):
        rect(14 + 20 * i, 9, 27 + 20 * i, 22, col)
    rect(0, 31, 157, h, (214, 218, 228))
    rect(157, 31, 158, h, (150, 154, 166))
    for i in range(9):
        top = 52 + 31 * i
        if i == 2:
            rect(9, top - 9, 148, top + 13, (70, 120, 220))
        rect(19, top, 19 + 90 + (i * 17) % 40, top + 5, (255, 255, 255) if i == 2 else (110, 116, 132))
    rect(185, 52, 690, 73, (52, 58, 74))
    for i in range(6):
        rect(185, 95 + 19 * i, 185 + 450 - (i * 83) % 160, 101 + 19 * i, (90, 96, 110))
    rect(185, 225, 700, 385, (255, 255, 255))
    for i, col in enumerate([(70, 120, 220), (90, 190, 90), (240, 190, 60), (230, 80, 70), (150, 100, 200)]):
        rect(215 + 90 * i, 365 - [90, 62, 112, 40, 76][i], 269 + 90 * i, 365, col)
    rect(199, 365, 687, 366, (52, 58, 74))
    return Image(w, h, b"".join(bytes(c) + b"\xff" for row in px for c in row))


@golden("picture_pasted")
def _():
    # A screenshot of a program pasted, larger than the slide and of few
    # colors: on the slide at once, made as large as fits, in its own
    # colors, nothing blended, and the PICTURE box beside it. Size has the
    # keys (fit, 1/3 and fill to step through); Blend is unticked, so the
    # colors rows are gray and the line under them says its colors are kept.
    d = Driver().open_sample(4)
    d.move(296, 160)
    d.platform.clipboard_png = png.write_rgba(program_window())
    return d.key("Ctrl+v").leave()


def bouncing_ball(frame: int, n: int = 3, w: int = 120, h: int = 80) -> Image:
    """A frame of a small pixel-art scene, a ball bouncing over hills under
    the sun, with each pixel saved as an n x n block."""
    sky, sun, hill, grass, ball = (90, 160, 230), (250, 210, 80), (70, 150, 80), (50, 110, 60), (230, 80, 70)
    bottom = 58 - [0, 12, 20, 12][frame % 4]
    px = []
    for y in range(h):
        row = []
        for x in range(w):
            col = sky
            if (x - 96) ** 2 + (y - 16) ** 2 <= 64:
                col = sun
            if y > 52 + 6 * math.sin(x / 11):
                col = hill
            if y > 64:
                col = grass
            if (x - 40) ** 2 + (y - (bottom - 6)) ** 2 <= 36:
                col = ball
            row.append(bytes(col) + b"\xff")
        line = b"".join(p * n for p in row)
        px += [line] * n
    return Image(w * n, h * n, b"".join(px))


@golden("picture_gif")
def _():
    # An animated GIF pasted, larger than the slide: pixel art saved at 3x,
    # 360x240. The PICTURE box for a GIF has the Size row alone, with the
    # whole fractions 1/1, 1/2 and 1/3. The row starts at 1/3, its own
    # size, even though 1/2 already fits, and the line under the row says
    # that 1/3 is lossless.
    from pixeldeck.pixels import gif
    d = Driver().open_sample(4)
    d.move(296, 160)
    d.platform.clipboard_png = gif.write([bouncing_ball(k) for k in range(4)], [120] * 4)
    return d.key("Ctrl+v").leave()


@golden("picture_fill")
def _():
    # A photograph pasted, larger than the slide and of many colors, with
    # fill chosen on the Size row: it covers the slide, and the line under
    # the rows says what was trimmed. (The landscape made larger smoothly,
    # with a photograph's grain made up.) No palette is found in it, so it
    # is in every color.
    from pixeldeck.pixels.resample import LINEAR, resample
    rnd = random.Random(5)
    img = resample(landscape(), 480, 360, LINEAR)
    grain = bytes(max(0, min(255, b + rnd.randint(-6, 6))) if i % 4 != 3 else b for i, b in enumerate(img.data))
    d = Driver().open_sample(4)
    d.move(296, 160)
    d.platform.clipboard_png = png.write_rgba(Image(img.w, img.h, grain))
    return d.key("Ctrl+v", "Right").leave()


@golden("picture_working")
def _():
    # The progress box, for a picture that takes a while to be looked at:
    # shown once the work has taken a third of a second, with how much of
    # it is done. Esc stops it.
    from types import SimpleNamespace
    from pixeldeck.editor.working import SHOW_AFTER, Working
    d = Driver().open_sample(4)
    d.move(296, 160)
    job = SimpleNamespace(done=0.58, finished=False, stopped=False, error=None)
    ed = d.app.editor
    d.app.stack.push(Working(ed, "PICTURE", "reading scan.png", job, lambda _r: None, lambda _e: None))
    return d.at(SHOW_AFTER).leave()


@golden("convert_to_bitmap")
def _():
    # A photo kept at 6 bits, then the Pencil chosen: it asks first, since
    # a photo is drawn in only as a bitmap.
    d = Driver().open_sample(4)
    d.move(296, 160)
    d.app.editor.files.import_photo(landscape())
    return d.key("6", "Enter", "p").leave()


@golden("resize_gif")
def _():
    d = Driver().open_sample(6)
    px, py = d.pixel_of("slime4")
    d.right_click(px, py).key("i", "p", "h", "Right", "Enter")     # Image > GIF playback...: Hold frame 1
    d.drag((187, 108), (191, 108))                # its right side, grabbed by the ants
    d.at(GIF_TIME)
    return d.drag((124, 76), (112, 60), release=False)       # its top-left corner


def distorted_slime() -> Driver:
    """Slide 7's 4x GIF with Distort on (Object > Transform > Distort) and its
    two top corners dragged inward and down, so that it leans back."""
    d = Driver().open_sample(6).click_on("slime4").key("Alt+o", "r", "d")
    return d.drag((124, 76), (138, 94)).drag((187, 76), (176, 90))


@golden("distort")
def _():
    # Distort on, with the pointer on the top-right corner: a ring on each
    # corner, the twinkling outline from corner to corner, the crosshair
    # around the corner's handle, the rotation handle, and `Esc:done` in the
    # hint line.
    d = distorted_slime()
    d.at(GIF_TIME)
    return d.move(176, 90)


@golden("menu_object_transform")
def _():
    # The 2x GIF distorted, Distort ended with Esc, and Object > Transform
    # open with the pointer on Distort. The GIF is selected as any object
    # is: its walls are the box that holds its four corners, and the status
    # readout gives that box's size.
    d = Driver().open_sample(6).click_on("slime2").key("Alt+o", "r", "d")
    d.drag((66, 108), (73, 115)).drag((97, 108), (92, 113)).key("Esc")
    d.at(GIF_TIME)
    return d.key("Alt+o").open_at("Transform").point_at("Distort")


@golden("slide_list")
def _():
    return Driver().open_sample(2).key("Tab")


LONG_DECK = [
    "Quarterly review", "Agenda", "Where we were", "Where we are", "Revenue", "Costs",
    "Margin", "Headcount", "Hiring plan", "Product: shipped", "Product: slipped",
    "Product: next", "Customers won", "Customers lost", "Support load", "Uptime",
    "Incidents", "What we learned", "Roadmap Q1", "Roadmap Q2", "Risks", "Asks",
    "Budget", "Timeline", "Open questions", "Thanks",
]


def long_deck() -> Deck:
    """26 slides; each title sits above the top edge of its slide. Slide 17
    carries the sample deck's third slide, which is what shows behind the list."""
    kinds = ["cut", "dissolve", "wipe right", "fade", "blinds", "push"]
    sample, _tags = sample_deck()
    slides, nid = [], 1000
    for n, title in enumerate(LONG_DECK):
        t = Text(0, -40, title, "lcd", 1, 1, Style(), nid)
        nid += 1
        if n == 16:
            base = sample.slides[2]
            slides.append(Slide(base.objects + (t,), base.background, kinds[n * 5 % 6], t.id, True))
        else:
            slides.append(Slide((t,), transition=kinds[n * 5 % 6], title_id=t.id))
    return Deck(tuple(slides))


@golden("slide_list_long")
def _():
    return Driver().open(long_deck(), 16).key("Tab")


@golden("slide_title")
def _():
    d = Driver().open_sample(2)
    d.key("Alt+s", "t", "Backspace", "Backspace")
    return d.move_in_box(150, 24)


@golden("open_deck")
def _():
    d = F.driver()
    return d.key("Ctrl+o").type("d").key("Enter").type("pitch")


@golden("open_deck_drives")
def _():
    """On Windows the top of the tree holds the drives."""
    home = "C:/Users/user"
    files = {home + path[len(F.HOME):]: data for path, data in F.decks().items()}
    files["D:/shared/team.pdeck"] = next(iter(files.values()))
    d = Driver(files=files, home=home, start=home + "/decks", drives=("C:", "D:"))
    return d.key("Ctrl+o", "Backspace", "Backspace", "Backspace", "Backspace")


@golden("save_as")
def _():
    d = with_files().open_sample(4)
    return d.key("Alt+f", "a").type("-v2")


@golden("ask_replace")
def _():
    d = with_files().open_sample(4)
    return d.key("Alt+f", "a").type("-1").key("Enter")


@golden("pick_fill_pixels")
def _():
    # C with pixels chosen: By color, anywhere on a GIF's frame (choosing
    # Select pixels with the GIF selected edits its frames) took the slime's
    # coral, zoomed in to 4x, and the color chooser shows it sky blue on the
    # slide beside the box.
    d = Driver().open_sample(6, modified=True)
    x, y = d.pixel_of("slime2")
    d.click(x, y).key("a").wheel(x, y, -1, 3)
    d.click(*d.app.editor.view.block(x, y))
    d.key("c", "#").type("%02X%02X%02X" % SKY).key("Enter")
    return d.move(300, 170)


@golden("marquee_hint")
def _():
    d = Driver().open_sample(4).click_on("pen2")                    # a bitmap, as drawn: Del can clear in it
    # Dragged from inside it: a press above its box would be on the stroke
    # over it, and take that one in hand.
    return d.key("q").drag((90, 150), (40, 136)).move(150, 60)


@golden("marquee_lifted")
def _():
    # The same rectangle over slide 5's pen stroke, its pixels lifted by a
    # drag from inside it and moved up and right, the hole left see-through.
    d = Driver().open_sample(4).click_on("pen2")
    d.key("q").drag((90, 150), (40, 136))
    return d.drag((60, 143), (72, 133)).move(150, 60)


@golden("menu_tools_select_pixels")
def _():
    # Tools > Select pixels, its shapes, Invert selection and Fill with color in the submenu, the Marquee
    # chosen in the selected bitmap.
    d = Driver().open_sample(4, modified=True).click_on("pen2").key("q")
    return d.key("Alt+t").open_at("Select pixels").point_at("By color, contiguous")


@golden("pixels_lasso")
def _():
    # A lasso being drawn round the left end of slide 5's coral pen stroke,
    # closed straight back to its start as it goes.
    d = Driver().open_sample(4).click_on("pen2")
    return d.key("o").stroke([(16, 138), (40, 134), (64, 140), (70, 156), (44, 162), (20, 158)])


@golden("pixels_by_color")
def _():
    # By color, contiguous: a click on the coral pen stroke takes the stroke,
    # its ants on its own outermost pixels; Shift held, the pointer adds.
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen2")
    d.click(x, y)
    d.key("u").click(x, y)
    return d.move(150, 60, shift=True)


@golden("pixels_by_color_zoomed")
def _():
    # The same, zoomed in to 3x, a lasso's worth of it taken away with Ctrl.
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen2")
    d.click(x, y)
    d.key("u").click(x, y)
    d.wheel(x, y, -1, 2)
    d.key("o").down(*d.app.editor.view.block(x - 3, y - 6), ctrl=True)
    for p in ((x + 3, y - 6), (x + 3, y + 6), (x - 3, y + 6)):
        d.move(*d.app.editor.view.block(*p), ctrl=True)
    bx, by = d.app.editor.view.block(x - 3, y + 6)
    return d.up(bx, by).move(bx + 40, by - 30)


@golden("pixels_gathered")
def _():
    # By color, anywhere in a GIF's frame, zoomed in: a drag across the
    # slime gathers each color it passes over, and with them every pixel of
    # those colors in the frame, and nowhere else.
    d = Driver().open_sample(6)
    x, y = d.pixel_of("slime2")
    d.click(x, y).key("a").wheel(x, y, -1, 3)
    v = d.app.editor.view
    return d.stroke([v.block(x + dx, y) for dx in range(-3, 4)])


@golden("ask_unsaved")
def _():
    return Driver().open_sample(4, modified=True).key("Ctrl+n")


@golden("error_box")
def _():
    d = with_files(damaged="holiday.pdeck").open_sample(4)
    return d.key("Ctrl+o").type("h").key("Enter")


@golden("cannot_paste")
def _():
    # Text copied in another program that is too long for one text object:
    # one line of 12,000 characters would be 72,000 slide pixels wide.
    d = Driver().open_sample(4)
    d.platform.put_clipboard_text("Pixel Deck " * 1091)
    return d.key("Ctrl+v")


@golden("cannot_save_too_large")
def _():
    # A line of text that fits at 1x is pasted and then enlarged to 4x with
    # Ctrl+Shift and the arrow keys. The text object is now wider than the
    # limit for a deck. Save names the object and the slide, and says what
    # to do.
    d = with_files().open_sample(4)
    d.platform.put_clipboard_text("Every pixel is a decision. " * 60)
    d.key("Ctrl+v")
    d.key("Ctrl+Shift+Right", "Ctrl+Shift+Up", times=3)
    return d.key("Ctrl+s")


@golden("cannot_save_program_folder")
def _():
    # The installed program is in a folder that the file list shows. The
    # usual folder, ~/.local/share/pixeldeck, is hidden. A sample deck is
    # open, and Save as is navigated into the program's sample decks folder.
    program = HOME + "/apps/pixeldeck"
    sample = program + "/app/decks/tutorial.pdeck"
    d = Driver(files={sample: sample_bytes()}, start=HOME)
    d.platform.program = program
    d.app.editor.files.open_path(sample)
    d.key("Alt+f", "a", "Tab")                       # Save as opens in the home folder; Tab gives the list the keys
    for folder in ("apps", "pixeldeck", "app", "decks"):
        d.at(d.now + 2000).type(folder[0]).key("Enter")
    return d.key("Tab").type("-mine").key("Enter")


@golden("export_pngs")
def _():
    d = with_files(export=True).open_sample(4)
    return d.key("Alt+f", "e", "p").type("e").key("Enter")


@golden("ask_replace_pngs")
def _():
    # All slides as PNGs into a folder that holds three of them already:
    # asked once for the whole export.
    d = with_files(export=True).open_sample(4)
    return d.key("Alt+f", "e", "p").type("e").key("Enter", "Enter")


@golden("export_pdf")
def _():
    d = with_files(export=True).open_sample(4)
    return d.key("Alt+f", "e", "d").type("e").key("Enter")


@golden("export_html")
def _():
    d = with_files(export=True).open_sample(4)
    return d.key("Alt+f", "e", "h").type("e").key("Enter")


@golden("export_gif")
def _():
    # The middle slime of slide 7, written out at 4x into the export folder.
    d = with_files(export=True).open_sample(6)
    d.click_on("slime2").at(GIF_TIME)
    d.key("Alt+f", "e", "g")
    d.key("Tab").type("e").key("Enter", "Tab")              # into export/, then the scale
    return d.key("Right", "Right", "Right").leave()         # 4x; the screen shows no pointer


@golden("present")
def _():
    return Driver().open_sample(0).key("F5")


@golden("present_keys")
def _():
    return Driver().open_sample(0).key("F5", "?")      # the keys' card, over the slide


@golden("present_dissolve")
def _():
    d = Driver().open_sample(1).key("Shift+F5").at(1000).key("Right")
    return d.at(1250)


@golden("present_fade")
def _():
    d = Driver().open_sample(0)
    d.key("Alt+s", "n", "f", "F5").at(1000).key("Right")
    return d.at(1100)


@golden("present_blinds")
def _():
    d = Driver().open_sample(4).key("Shift+F5").at(1000).key("Right")
    return d.at(1250)


def gif_being_edited() -> Driver:
    """The middle slime of slide 7 with its frames edited: on its third
    frame, zoomed in, a stroke across it."""
    d = Driver().open_sample(6).click_on("slime2").at(GIF_TIME)
    d.key("Enter", ".")
    d.wheel(80, 124, -1, 3)
    d.session.style = Style(ink=GOLD)
    return d.drag((66, 122), (106, 126))


@golden("gif_editing")
def _():
    return gif_being_edited().move(150, 100)


@golden("gif_frame_time")
def _():
    # The same, the pointer on the frame bar's clock: its hint names its key, `/`.
    d = gif_being_edited()
    _box, parts = d.app.editor.gif_editing.bar()
    px, py, pw, ph = parts["time"]
    return d.move(px + pw // 2, py + ph // 2)


@golden("gif_onion_skin")
def _():
    # The same, with the onion skin on (O): the second frame faint and red
    # and the fourth faint and blue under the third, the pointer on the
    # frame bar's onion skin button.
    d = gif_being_edited().key("k")
    _box, parts = d.app.editor.gif_editing.bar()
    px, py, _w, _h = parts["onion"]
    return d.move(px + 3, py + 3)


@golden("gif_frames_menu")
def _():
    return gif_being_edited().key("Alt+o", "i", "e").point_at("Next frame")


@golden("frame_list")
def _():
    # A fifth frame added after the third, the third held for 400 ms, and the
    # frame list opened by a click on the frame bar's count.
    d = gif_being_edited().key("Alt+o", "i", "a", "Alt+o", "i", "e", "t", "Backspace", "Backspace", "Backspace")
    d.type("400").key("Enter")
    _box, parts = d.app.editor.gif_editing.bar()
    x, y, w, h = parts["count"]
    return d.click(x + w // 2, y + h // 2).key("Up").move(250, 150)


@golden("frame_list_held")
def _():
    # The same GIF on its third frame, held there (Object > Image > Frames >
    # Hold on this frame), and the frame list opened: the third frame is
    # marked held.
    d = gif_being_edited().key("Alt+o", "i", "e", "h", "Alt")     # a switch leaves the menu open: Alt closes it
    _box, parts = d.app.editor.gif_editing.bar()
    x, y, w, h = parts["count"]
    return d.click(x + w // 2, y + h // 2).move(250, 150)


@golden("pick_playback_held")
def _():
    # The GIF playback box of a GIF with four frames, Hold stepped to its
    # third frame: the GIF on the slide stands on it at once.
    d = Driver().open_sample(6, modified=True).click_on("slime2").move(150, 60)
    d.key("Alt+o", "i", "p", "h", "Right", "Right", "Right")
    d.at(GIF_TIME)
    return d


def click_gifs(d: Driver) -> Driver:
    """Slide 7 with its 1x GIF set to start on the first click and its wide
    GIF on the second, each through the GIF PLAYBACK box (Start: Right
    steps along to the click)."""
    d.click_on("slime1").key("Alt+o", "i", "p", "t", "Right", "Enter")
    d.click_on("slimewide").key("Alt+o", "i", "p", "t", "Right", "Right", "Enter")
    return d


@golden("pick_playback_start")
def _():
    # The GIF playback box of the 4x GIF, Start stepped to Click 1: it
    # takes the 1x GIF's place, which moves along to Click 2, and the wide
    # GIF to Click 3. Each GIF that starts on a click shows its number, the
    # one being changed in the selection color.
    d = click_gifs(Driver().open_sample(6, modified=True))
    d.click_on("slime4").move(150, 60)
    d.key("Alt+o", "i", "p", "t", "Right")
    d.at(GIF_TIME)
    return d.move_in_box(130, 40)


@golden("present_gif_waiting")
def _():
    # Present here on slide 7, one click later: the 1x GIF has started and
    # plays, the wide GIF waits on its first frame for the next click, and
    # the pointer shows where the mouse moved.
    d = click_gifs(Driver().open_sample(6, modified=True))
    d.key("Shift+F5").at(1000).click(160, 40)
    return d.at(1000 + GIF_TIME).move(200, 60)


@golden("preview_gif_waiting")
def _():
    # The preview of slide 7, Space held, one advance later: the 1x GIF has
    # started and plays, and the wide GIF waits on its first frame. The 4x
    # GIF starts immediately and plays from its first frame.
    d = click_gifs(Driver().open_sample(6, modified=True))
    d.key("Space", "Right")
    return d.at(GIF_TIME)


@golden("present_pointer")
def _():
    # Present mode with the mouse just moved: the laser dot, over the
    # slide, whatever tool is active (the Pencil here).
    return Driver().open_sample(0).key("p", "F5").move(250, 120)


@golden("present_hint")
def _():
    # Present mode after Z, which works only in the editor: the PRESENTING
    # hint in the bottom-left corner, under the laser dot.
    return Driver().open_sample(0).key("F5").move(60, 172).key("z")


@golden("bitmap_animate")
def _():
    # Slide 5's pencil sketch, opened by Edit frames from its right-click
    # menu (Image > Frames): a GIF of one frame, with the pointer on the +
    # that gives it its second.
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen0")
    d.click(x, y).right_click(x, y).key("i", "e", "m")
    _box, parts = d.app.editor.gif_editing.bar()
    px, py, _w, _h = parts["add"]
    return d.move(px + 3, py + 3)


@golden("menu_file_export")
def _():
    # File > Export, with the star and the circle of slide 5 selected, so
    # Image is live and GIF is gray.
    d = recent_driver().open_sample(4)
    d.click_on("star").click_on("circle", shift=True)
    return d.key("Alt+f").open_at("Export").point_at("Selection as image...")


@golden("export_image")
def _():
    # The same two, written out at 3x as a JPEG into the export folder.
    d = with_files(export=True).open_sample(4)
    d.click_on("star").click_on("circle", shift=True)
    d.key("Alt+f", "e", "i")
    d.key("Tab").type("e").key("Enter", "Tab")              # into export/, then the scale
    return d.key("Right", "Right", "Tab", "Down").leave()   # 3x, and the format: JPEG


# ---------------------------------------------------------------------------
# Light and dark modes (specification, sections 2 and 16)
# ---------------------------------------------------------------------------
@golden("preferences")
def _():
    # File > Preferences..., over the sample deck, on Dark.
    return recent_driver().open_sample(0).key("Alt+f", "p")


SHOWN_VERSION = "0.1.0"    # the version the About screens show, so that a release changes no screen


def about_box(latest=None, installed=True):
    """Help > About Pixel Deck..., over the sample deck, showing
    SHOWN_VERSION; `latest`: what the check finds (None: not checked), the
    network and the installer stood in for. The menu's way to the box is
    tests/behavior/test_about.py's."""
    from pixeldeck.editor.dialogs.about import AboutBox

    class Installed:
        def installed_here(self, _package):
            return installed

    d = recent_driver().open_sample(0)
    box = AboutBox(d.app.editor, latest=lambda: latest, make_installer=Installed, version=SHOWN_VERSION)
    d.app.stack.push(box)
    if latest is not None:
        d.key("u")
    d.app.frame()
    return d


@golden("about")
def _():
    # The version, license and address, and Check for updates.
    return about_box()


@golden("about_newer")
def _():
    # Checked: a newer version, for a copy the installer put in place.
    return about_box("9.9.9")


@golden("about_current")
def _():
    # Checked: this is the latest.
    return about_box(SHOWN_VERSION)


LIGHT = {"mode": "light"}

# Screens shown again in Light mode, as light_<name>: what Light changes,
# part by part. Each is the scenario of the same name, run on a platform
# whose preference starts at Light, so no scenario is written twice.
LIGHT_SCREENS = ["launch", "title_menu_first_launch", "menu_file", "context_shape", "pick_color",
                 "pick_outline_shape", "pick_font", "pick_gradient", "save_as", "slide_list",
                 "help_clicked", "error_box", "gif_editing", "drag_rectangle", "preferences"]


def light(name: str) -> Callable[[], Driver]:
    """The scenario `name`, in Light mode."""
    scenario = SCENARIOS[name]
    return lambda: starting_with(LIGHT, scenario)


for _name in LIGHT_SCREENS:
    SCENARIOS["light_" + _name] = light(_name)


@golden("open_deck_long_names")
def _():
    # Open deck in a folder whose path is long, among decks whose names are:
    # each name shortened in its middle, short of its count of slides, the
    # path shortened at its start, short of the title. Nothing leaves the box.
    folder = DECKS + "/clients/2026/quarterly business reviews"
    files = {f"{folder}/{name}.pdeck": F.blank_deck(n) for name, n in (
        ("Quarterly Review 2026 Q3 - final FINAL (revised by Bob)", 12),
        ("quarterly-business-review-v1", 9), ("quarterly-business-review-v2", 11), ("notes", 2))}
    files[f"{folder}/pitch.pdeck"] = sample_bytes()
    d = Driver(files=files, dirs=[folder, folder + "/archive of everything from last year"])
    d.key("Ctrl+o")
    d.app.stack.top.cd(folder)
    return d.type("quarterly-business-review-v2")


@golden("pick_custom_empty_slot")
def _():
    # The drawing colors on a new deck, the keys on the fourth slot of CUSTOM,
    # which is empty: it is the slot being edited, ringed in yellow, the row's
    # name EDITING SLOT 4 with +:Assign beside it.
    d = Driver()
    d.move(40, 60).key("c")
    d.app.frame()
    d.key(*["Tab"] * 5, "Down", "Right", "Right", "Right")   # past the squares to the swatches
    return d.move(20, 170)


@golden("pixels_in_hand")
def _():
    # Select pixels just chosen (the Lasso) in the selected bitmap, nothing
    # chosen yet: the hint line says what Shift and Ctrl do with every shape.
    d = Driver().open_sample(4)
    return d.click_on("pen2").key("o").move(120, 100)


@golden("hover_strobe")
def _():
    # The Select tool's pointer hovers over the star on slide 5, and
    # nothing is selected, so the outline of the star's box strobes. At the
    # start of a cycle, the entire outline is 25% white (specification,
    # section 5.4).
    d = Driver().open_sample(4)
    return d.at(1200).move(284, 40)


@golden("preferences_bars")
def _():
    # File > Preferences... > Bars > Custom...: the color chooser over the
    # box, a teal typed in it. The window's bars are that color already (no
    # screen shows them: they are beside the picture), and so is the swatch
    # at the end of the row, when the chooser is out of its way.
    d = recent_driver().open_sample(0).key("Alt+f", "p")
    d.key("c", "#").type("008080")
    return d.key("Enter")


# ---------------------------------------------------------------------------
# Around the slide (specification, section 5.7)
# ---------------------------------------------------------------------------
def star_and_circle_off_the_slide() -> Driver:
    """Slide 5 with its star dragged off the right edge and its circle off
    the left, and nothing selected."""
    d = Driver().open_sample(4)
    x, y = d.pixel_of("star")
    d.at(1000).drag((x, y), (x + 80, y))
    x, y = d.pixel_of("circle")
    d.at(3000).drag((x, y), (x - 250, y))
    return d.key("Esc")


def whole_area(d: Driver) -> Driver:
    """Two ticks of the wheel out from 1x, after a rest: the 50% view."""
    return d.at(d.app.now + 1000).wheel(150, 100, 1).at(d.app.now + 100).wheel(150, 100, 1)


@golden("edge_shadow")
def _():
    # The star and the circle are wholly off the slide: each shows as a line
    # on the screen's edge on its side, as long as it is there, in the
    # white half of its first blink. The circle went off at 3000 ms, so
    # both shadows blink from then.
    return star_and_circle_off_the_slide().at(3200).move(150, 100)


@golden("wheel_again")
def _():
    # One tick of the wheel out from 1x: nothing but the hint line, which
    # says what a second tick does.
    d = star_and_circle_off_the_slide().at(3200).move(150, 100)
    return d.wheel(150, 100, 1)


@golden("half_view")
def _():
    # The 50% view: the slide at half size, framed, in the middle of all
    # there is around it, the star and the circle out there. The pointer
    # hovers over the star: its box's outline strobes, and the readout says
    # what it is and where.
    d = whole_area(star_and_circle_off_the_slide())
    x, y, w, h = d.app.editor.view.box(d.obj("star").box())
    return d.at(d.app.now + 700).move(x + w // 2, y + h // 2)


@golden("half_view_drag")
def _():
    # The circle dragged back toward the slide in the 50% view, with the
    # Select tool: its outline, no handles, and the tag of where it is.
    d = whole_area(star_and_circle_off_the_slide())
    x, y, w, h = d.app.editor.view.box(d.obj("circle").box())
    d.at(d.app.now + 1000).down(x + w // 2, y + h // 2)
    return d.move(x + w // 2 + 40, y + h // 2 + 12)


@golden("half_view_faint")
def _():
    # What would be missed there has a dotted mark: a bitmap with nothing
    # drawn in it, on the slide, and a single pixel off it. (Both are put
    # there by the scenario, not drawn: there is nothing of them to draw.)
    # A click inside a mark takes the object; the pointer is kept clear of
    # both here, since it is bigger than the smaller mark.
    from pixeldeck.doc.objects import Bitmap
    d = Driver().open_sample(4)
    s = d.session
    for img, at in ((Image(24, 16), (150, 60)), (Image(1, 1, bytes(CREAM) + b"\xff"), (-90, 40))):
        bmp = Bitmap.from_image(img, *at, s.new_id())
        s.commit_slide(s.current.add(bmp), ())
    whole_area(d)
    return d.at(d.app.now + 800).move(60, 150)


def colors_kept_open() -> Driver:
    """Slide 5, the Pencil, and its chooser of the drawing colors opened
    with C, its Keep open ticked with a click: the keys are the slide's. A
    stroke in coral, then a dip into gold on MOST RECENT and a stroke that
    runs on under the chooser."""
    d = Driver().open_sample(4)
    d.session.style = Style(ink=CORAL)
    d.session.tip = 3
    d.key("p").move(250, 30).key("c")
    picker = d.opened()
    x, y = picker.keep_box()[:2]
    d.click(x + 3, y + 3)
    d.app.frame()
    for n, pts in enumerate((squiggle(30, 150, 120, 9, 9.0, 3.0), squiggle(60, 230, 146, 6, 8.0, 2.0))):
        if n:
            sx, sy = swatch_spot(*picker.box[:2], 0, picker.colors()[0].index(GOLD))
            d.click(sx + 3, sy + 3)
        d.stroke(pts, release=True)
    return d.at(6000)


@golden("colors_kept_open")
def _():
    # The drawing colors chooser kept open while the slide is drawn on, the
    # keys the slide's: one line of keys, C:Colors; no band in its heading,
    # its letters and numbers dim, its colors as ever. The gold stroke runs
    # on under it, and the Pencil's tip rests on the slide.
    return colors_kept_open().move(120, 150)


@golden("colors_kept_keys")
def _():
    # C gave the chooser the keys, on the swatches, where the mouse was last,
    # and Tab took them round to the rectangle: its heading is lit again,
    # the rectangle framed yellow, and its line names Enter and Esc.
    d = colors_kept_open().move(120, 150)
    return d.key("c", "Tab")


@golden("colors_kept_shape")
def _():
    # The chooser kept open, the keys the slide's, and the Select tool has
    # selected the rectangle: the chooser follows the selection and shows
    # the rectangle's outline and interior, the outline selected.
    d = colors_kept_open().key("s").click(144, 58)
    return d.move(60, 170)


@golden("pick_text_color")
def _():
    # C on a text object, opened directly on the slide: one square, the
    # Keep open check box with E and # beside it, and no N:none line.
    d = Driver().open_sample(4).click_on("title").move(100, 30)
    return d.key("c").move(60, 170)


@golden("qr_box")
def _():
    # Tools > New QR code...: a URL and a line of sales copy pasted into the
    # QR CODE box, the copy wrapped at a space and its last word selected.
    # The code appears at the right of the slide, and the box opens clear of it.
    d = Driver().open_sample(5)
    d.app.platform.put_clipboard_text("https://example.com/sale\nSpring sale: 30% off every deck template until Friday.")
    d.key("Alt+t", "o", "Ctrl+v")
    return d.key(*["Shift+Left"] * 7).move(300, 170)
