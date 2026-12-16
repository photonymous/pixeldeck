"""Habits of pixel editors, for drawing in bitmaps and GIFs. Tests are
named by the habit's number, 2.1 to 2.8 (onion skin, mirror, Select
pixels and the rest). The last ones, named `hex`, are the typed hex code
in the color chooser, which came with them (specification, 8.1)."""

from dataclasses import replace

import pytest

from pixeldeck.doc.objects import Bitmap, Rect
from pixeldeck.doc.objects.base import raster_of
from pixeldeck.doc.render import render_slide
from pixeldeck.doc.style import Style
from pixeldeck.edit import folds
from pixeldeck.editor import menus
from pixeldeck.editor.actions import ACTIONS
from pixeldeck.editor.readout import MIRROR_CENTER_HINT, MIRROR_HINT

from devtools.driver import Driver


def slide(d, n=None):
    s = d.session
    return s.deck.slides[s.slide_no if n is None else n]


# -- 2.8 Ctrl+Shift+Z ------------------------------------------------------------------------------
def test_2_8_ctrl_shift_z_redoes_as_ctrl_y_does():
    d = Driver().open_sample(0)
    n = len(slide(d).objects)
    d.key("p").drag((40, 100), (60, 110))
    d.key("Ctrl+z")
    assert len(slide(d).objects) == n
    d.key("Ctrl+Shift+z")
    assert len(slide(d).objects) == n + 1
    d.key("Ctrl+z", "Ctrl+Shift+Z")                            # with Shift the letter may come capital
    assert len(slide(d).objects) == n + 1


def test_2_8_ctrl_shift_z_redoes_typing_too():
    d = Driver()
    d.key("t").click(40, 150).type("ab").key("Ctrl+z")
    assert not slide(d).objects
    d.key("Ctrl+Shift+z")
    assert [o.text for o in slide(d).objects] == ["ab"]


# -- 2.3 Pixel-perfect strokes ------------------------------------------------------------------------
def test_2_3_pixel_perfect_leaves_out_the_elbow_of_every_l():
    from pixeldeck.pixels.shapes import pixel_perfect
    assert pixel_perfect([(0, 0), (1, 0), (1, 1), (2, 1), (2, 2)]) == [(0, 0), (1, 1), (2, 2)]
    assert pixel_perfect([(0, 0), (1, 0), (2, 0), (2, 0)]) == [(0, 0), (1, 0), (2, 0)]   # straight stays
    assert pixel_perfect([(0, 0), (1, 1), (2, 2)]) == [(0, 0), (1, 1), (2, 2)]


def drawn(d):
    """The slide pixels of the last sketch that are not see-through."""
    pic = slide(d).objects[-1]
    return {(pic.x + i % pic.src_w, pic.y + i // pic.src_w)
            for i in range(pic.src_w * pic.src_h) if pic.rgba[4 * i + 3]}


def stairs(d, x=40, y=100):
    """A freehand stroke that goes across, down, across, down."""
    d.down(x, y).move(x + 1, y).move(x + 1, y + 1).move(x + 2, y + 1).move(x + 2, y + 2).up(x + 2, y + 2)


def test_2_3_a_1x1_pencil_stroke_has_no_doubled_corners():
    d = Driver().open_sample(0)
    d.key("p")
    stairs(d)
    assert drawn(d) == {(40, 100), (41, 101), (42, 102)}


def test_2_3_a_bigger_tip_and_a_straight_line_are_drawn_as_before():
    d = Driver().open_sample(0)
    d.key("p", "+").click(100, 100)                          # 2x2: the pixel pointed at, and those
    assert drawn(d) == {(99, 99), (100, 99), (99, 100), (100, 100)}         # above and left of it
    d.key("Esc", "Esc", "p", "+")                            # a new sketch, 3x3
    stairs(d)
    assert len(drawn(d)) == 4 * 4 + 1 + 4                   # each step of the 3x3 square, all of it
    d.key("Esc", "Esc", "p", "-", "-").click(100, 100).click(110, 103, shift=True)
    assert len(drawn(d)) == 11                               # Shift+click: a straight line, every pixel


# -- 2.2 Onion skin -----------------------------------------------------------------------------------
def editing_slime(d, frame: int = 1):
    """Slide 7's middle slime, its frames being edited, on the frame with
    this index (the second frame by default)."""
    d.open_sample(6)
    d.click_on("slime2").key("Enter")
    ge = d.app.editor.gif_editing
    ge.go(frame)
    return ge


def test_2_2_k_shows_the_frames_before_and_after_faintly_under_the_frame():
    d = Driver()
    ge = editing_slime(d)
    assert ge.onion() is None
    plain = d.frame()
    d.key("k")
    assert d.app.editor.onion and ge.onion() is not None
    assert d.frame() != plain
    assert d.app.editor.gif_editing is ge                        # the editing goes on
    d.key("k")
    assert ge.onion() is None and d.frame() == plain


def test_2_2_the_onion_skin_is_never_part_of_the_slide_a_presentation_or_an_export():
    d = Driver()
    ge = editing_slime(d)
    kept = render_slide(slide(d)).to_bytes()
    d.key("k")
    assert ge.onion() is not None and render_slide(slide(d)).to_bytes() == kept
    d.key("Esc")                                                 # the editing ends
    assert render_slide(slide(d)).to_bytes() == kept
    assert d.app.editor.gif_editing is None


def test_2_2_the_first_frame_has_no_frame_before_and_a_playing_gif_no_onion_skin():
    d = Driver()
    ge = editing_slime(d)
    d.key("k")
    ge.go(0)
    before, after = ge.working.gif.frames().cels[:2]
    from pixeldeck.editor.gifedit import onion_raster
    w = ge.working
    assert ge.onion() is onion_raster(None, after, w.src_w, w.src_h, w.x, w.y)
    d.app.editor.run("frame.play")
    assert ge.onion() is None


def test_2_2_k_on_a_selected_gif_starts_its_editing_and_the_frame_bar_button_toggles_it():
    d = Driver().open_sample(6).click_on("slime2").key("k")
    ge = d.app.editor.gif_editing
    assert ge is not None and d.app.editor.onion
    _box, parts = ge.bar()
    x, y, w, h = parts["onion"]
    d.click(x + 2, y + 2)
    assert not d.app.editor.onion
    d.move(x + 2, y + 2)
    assert d.app.editor.status.hint() == [("K", "onion skin on"), ("?", "help")]


# -- 2.1 The eyedropper on Ctrl+click ------------------------------------------------------------------
def test_2_1_ctrl_click_with_the_pencil_takes_the_color_shown_and_draws_nothing():
    d = Driver().open_sample(0)
    shown = render_slide(slide(d)).get(10, 10)
    n = len(slide(d).objects)
    d.key("p").down(10, 10, ctrl=True).up(10, 10)
    assert d.session.style.ink == tuple(shown[:3]) + (255,)
    assert len(slide(d).objects) == n                          # no stroke
    d.down(12, 12, button=3, ctrl=True).up(12, 12, button=3)
    assert d.session.bg_ink == tuple(render_slide(slide(d)).get(12, 12)[:3]) + (255,)
    assert d.app.stack.top is d.app.editor


def test_2_1_in_the_bitmap_drawn_in_it_takes_the_color_seen_not_its_own_pixel():
    """What the eye sees there: through a clear pixel of the sketch, the
    slide under it, never "no color"."""
    d = Driver().open_sample(0)
    d.session.style = Style(ink=(10, 200, 30))
    d.key("p").drag((40, 100), (60, 100)).drag((40, 104), (40, 104))   # a sketch with a gap in it
    d.session.style = Style(ink=(1, 2, 3))
    d.down(50, 100, ctrl=True).up(50, 100)
    assert d.session.style.ink == (10, 200, 30, 255)
    d.down(50, 102, button=3, ctrl=True).up(50, 102, button=3)
    assert d.session.bg_ink == tuple(render_slide(slide(d)).get(50, 102)[:3]) + (255,)


def test_2_1_ctrl_click_with_the_fill_tool_takes_the_color_and_floods_nothing():
    d = Driver().open_sample(0)
    d.session.style = Style(ink=(10, 200, 30))
    d.key("p").drag((40, 100), (60, 100))
    before = slide(d).objects[-1]
    d.session.style = Style(ink=(1, 2, 3))
    d.key("f").down(45, 100, ctrl=True).up(45, 100)
    assert d.session.style.ink == (10, 200, 30, 255) and slide(d).objects[-1] == before


def test_2_1_moving_the_mouse_with_ctrl_held_shows_the_dropper():
    d = Driver().open_sample(0)
    d.key("p").move(100, 100)
    assert d.app.editor.pointer(100, 100) == "tip"
    d.move(100, 100, ctrl=True)
    assert d.app.editor.pointer(100, 100) != "dropper"     # within the same canvas pixel
    d.move(101, 100, ctrl=True)
    assert d.app.editor.pointer(101, 100) == "dropper"     # one canvas pixel
    d.key("r").move(105, 100, ctrl=True)
    assert d.app.editor.pointer(105, 100) != "dropper"     # only for the tools that take colors


def test_2_1_holding_ctrl_with_the_mouse_still_shows_the_dropper_after_500_ms():
    from pixeldeck.editor.dropper import SWITCH_MS
    from pixeldeck.pixels.events import FocusLost
    d = Driver().open_sample(0)
    d.key("p").move(100, 100).at(1000)
    d.hold("Ctrl")
    assert d.app.pointer_kind() == "tip"
    assert d.app.next_wake() == SWITCH_MS                  # the window is drawn again then
    d.at(1000 + SWITCH_MS - 1)
    d.hold("Ctrl")                              # the keyboard repeats a held Ctrl
    assert d.app.pointer_kind() == "tip"
    d.at(1000 + SWITCH_MS)
    assert d.app.pointer_kind() == "dropper"
    d.release("Ctrl")
    assert d.app.pointer_kind() == "tip"
    d.hold("Ctrl")
    d.at(3000)
    d.app.handle(FocusLost())                              # its release never comes
    assert d.app.pointer_kind() == "tip"


def test_2_1_a_quick_ctrl_z_never_shows_the_dropper():
    d = Driver().open_sample(0)
    d.key("p").drag((40, 100), (60, 110)).move(100, 100).at(1000)
    n = len(slide(d).objects)
    d.hold("Ctrl")
    d.at(1100)
    d.key("Ctrl+z")
    assert len(slide(d).objects) == n - 1
    for t in (1600, 5000):
        d.at(t)
        assert d.app.pointer_kind() == "tip"
    d.move(110, 105, ctrl=True)                            # the mouse moving does not bring it back
    assert d.app.pointer_kind() == "tip"
    d.release("Ctrl")
    d.hold("Ctrl")                              # pressed again: it can switch again
    d.move(115, 105, ctrl=True)
    assert d.app.pointer_kind() == "dropper"


def test_2_1_a_key_pressed_after_the_dropper_shows_switches_back_to_the_tool():
    """A slow Ctrl+Z: the dropper has appeared, and Z takes it away until
    Ctrl is released."""
    d = Driver().open_sample(0)
    d.key("p").move(100, 100).at(1000)
    d.hold("Ctrl")
    d.at(2000)
    assert d.app.pointer_kind() == "dropper"
    d.key("Ctrl+z")
    assert d.app.pointer_kind() == "tip"
    d.at(4000).move(120, 120, ctrl=True)
    assert d.app.pointer_kind() == "tip"
    d.release("Ctrl")
    assert d.app.pointer_kind() == "tip"


def test_2_1_shift_or_alt_with_ctrl_held_keeps_the_dropper_away():
    for other in ("Shift", "Alt"):
        d = Driver().open_sample(0)
        d.key("p").move(100, 100).at(1000)
        d.hold("Ctrl")
        d.press(other)
        d.at(2000)
        assert d.app.pointer_kind() != "dropper", other
        d.let_go(other)
        d.release("Ctrl")


def test_2_1_ctrl_click_samples_before_the_dropper_shows_and_after_a_shortcut():
    d = Driver().open_sample(0)
    d.key("p").move(10, 10).at(1000)
    d.hold("Ctrl")
    assert d.app.pointer_kind() == "tip"
    d.down(10, 10, ctrl=True).up(10, 10)
    assert d.session.style.ink == tuple(render_slide(slide(d)).get(10, 10)[:3]) + (255,)
    d.key("Ctrl+z")            # nothing to undo
    d.down(12, 12, button=3, ctrl=True).up(12, 12, button=3)
    assert d.session.bg_ink == tuple(render_slide(slide(d)).get(12, 12)[:3]) + (255,)
    d.release("Ctrl")


def test_2_1_semicolon_held_as_a_button_with_ctrl_is_not_another_key():
    """With the keyboard pointer, Ctrl+`;` is Ctrl+click: the dropper stays."""
    d = Driver().open_sample(0)
    d.key("p").move(10, 10).at(1000)
    d.hold("Ctrl")
    d.at(2000)
    assert d.app.pointer_kind() == "dropper"
    d.press(";")
    assert d.app.pointer_kind() == "dropper"
    d.let_go(";")
    d.release("Ctrl")
    steps = len(d.session.history.undo_stack)
    d.key("?").at(3000).key("Right")                    # under the help pointer the arrows still move it,
    d.hold("Ctrl")
    d.at(4000)
    assert d.app.pointer_pos == (11, 10) and d.app.pointer_kind() == "help"     # and Ctrl is no dropper
    d.release("Ctrl")
    d.key(";")                                          # `;` is the help pointer's click: it explains
    assert d.top_name == "HelpBox" and len(d.session.history.undo_stack) == steps


# -- 2.4 Moving a Marquee region ------------------------------------------------------------------------
RED, BLUE = (255, 0, 0), (0, 0, 255)


def two_dots(d):
    """A sketch on an empty deck: a red dot at (40, 40) and a blue one at
    (50, 40), the line between them see-through; selected, the Marquee the tool."""
    d.session.style = Style(ink=RED)
    d.key("p").click(40, 40)
    d.session.style = Style(ink=BLUE)
    d.click(50, 40)
    d.key("q")
    return slide(d).objects[-1]


def px(d, x, y):
    pic = slide(d).objects[-1]
    if not (pic.x <= x < pic.x + pic.src_w and pic.y <= y < pic.y + pic.src_h):
        return None
    o = 4 * ((y - pic.y) * pic.src_w + (x - pic.x))
    return tuple(pic.rgba[o:o + 4])


def test_2_4_a_drag_inside_the_rectangle_moves_the_pixels_and_enter_puts_them_down():
    d = Driver()
    two_dots(d)
    d.drag((38, 38), (43, 43))                                  # round the red dot
    kept = d.session.deck
    d.drag((40, 40), (45, 44))
    assert d.app.editor.lifted() is not None
    assert d.app.editor.marquee() == (45, 44, 4, 1)             # the part over the bitmap, gone with it
    assert render_slide(d.session.slide).get(45, 44) == RED      # shown where it is now
    assert d.session.deck is kept                               # nothing kept yet
    d.key("Enter")
    assert d.app.editor.lifted() is None
    assert px(d, 45, 44) == RED + (255,) and px(d, 40, 40)[3] == 0
    assert px(d, 50, 40) == BLUE + (255,)
    d.key("Ctrl+z")                                             # one undo step for the whole move
    assert px(d, 40, 40) == RED + (255,)


def test_2_4_a_click_outside_another_tool_or_another_command_puts_them_down():
    for finish in (lambda d: d.click(100, 100), lambda d: d.key("s"), lambda d: d.key("PgDn")):
        d = Driver()
        two_dots(d)
        d.drag((38, 38), (43, 43)).key("Right")
        finish(d)
        assert d.app.editor.lifted() is None
        assert px(d, 41, 40) == RED + (255,) if d.session.slide_no == 0 else True


def test_2_4_ctrl_r_rotates_lifted_pixels_and_not_the_bitmap():
    d = Driver()
    d.session.style = Style(ink=RED)
    d.key("p").drag((40, 40), (42, 40))                         # a red bar 3 wide
    d.key("q").drag((39, 39), (43, 41))
    d.key("Ctrl+r", "Enter")
    pic = slide(d).objects[-1]
    assert pic.angle == 0
    assert [px(d, 41, y) for y in (39, 40, 41)] == [RED + (255,)] * 3   # now upright
    assert px(d, 40, 40)[3] == 0


def test_2_4_del_on_lifted_pixels_leaves_the_hole():
    d = Driver()
    two_dots(d)
    d.drag((38, 38), (43, 43)).key("Right", "Del")
    assert d.app.editor.lifted() is None
    assert px(d, 40, 40)[3] == 0 and px(d, 41, 40)[3] == 0


def test_2_4_a_stretched_bitmap_is_shown_upright_and_its_pixels_lift():
    d = Driver()
    pic = two_dots(d)
    d.key("s")
    x, y, w, h = pic.box()
    d.session.commit_slide(slide(d).replace_obj(pic.resized((x, y, 2 * w, 2 * h))), {pic.id})
    d.key("q")
    shown = d.session.slide.find(pic.id)                        # as shown, not as kept
    assert (shown.w, shown.h) == (pic.src_w, pic.src_h)        # pixel for pixel while in hand
    sx, sy = shown.x, shown.y                                   # the red dot, upright
    d.drag((sx - 2, sy - 2), (sx + 3, sy + 3)).drag((sx, sy), (sx + 2, sy))
    assert d.app.editor.lifted() is not None
    d.key("Enter")
    kept = d.session.deck.slides[0].find(pic.id)
    assert (kept.w, kept.h) == (2 * kept.src_w, 2 * kept.src_h)   # still stretched as it is kept


def test_2_4_the_marquee_works_in_a_gifs_frame_without_ending_its_editing():
    d = Driver()
    ge = editing_slime(d, 0)
    fx, fy, fw, fh = ge.working.box()
    d.key("q")
    assert d.app.editor.gif_editing is ge and d.session.tool == "marquee"
    d.drag((fx, fy), (fx + 7, fy + fh - 1))                     # the left half
    before = ge.working.rgba
    d.key("Right", "Enter")
    assert d.app.editor.gif_editing is ge
    assert ge.working.rgba != before and ge.working.frame == 0
    d.key("Esc", "Esc")                                         # the rectangle, then the editing
    assert d.app.editor.gif_editing is None


def test_2_4_copy_in_a_frame_takes_its_own_pixels_and_paste_lands_lifted_in_the_next():
    d = Driver()
    ge = editing_slime(d, 0)
    fx, fy, fw, fh = ge.working.box()
    d.key("q").drag((fx, fy), (fx + fw - 1, fy + fh - 1)).key("Ctrl+c")
    got = d.session.clipboard[0]
    assert got.rgba == ge.working.rgba and (got.x, got.y) == (fx, fy)   # see-through as it is
    d.key(".")
    assert d.app.editor.gif_editing is ge and ge.working.frame == 1
    under = ge.working.gif.frames().cels[1]
    opaque = [i for i in range(0, len(got.rgba), 4) if got.rgba[i + 3] == 255]
    assert any(under[i:i + 4] != got.rgba[i:i + 4] for i in opaque)     # the two frames differ
    d.key("p", "Ctrl+v")                                        # with the Pencil: the Marquee takes over
    assert d.session.tool == "marquee" and d.app.editor.lifted() is not None
    assert d.app.editor.marquee() == (fx, fy, fw, fh)            # in place, over the frame
    d.key("Enter")
    cels = ge.working.gif.frames().cels
    assert cels[0] == got.rgba                                  # the frame copied from is unchanged
    assert all(cels[1][i:i + 4] == got.rgba[i:i + 4] for i in opaque)  # placed over the next frame
    assert d.app.editor.gif_editing is ge


def test_2_4_esc_takes_a_paste_away():
    d = Driver()
    ge = editing_slime(d, 0)
    fx, fy, fw, fh = ge.working.box()
    d.key("q").drag((fx, fy), (fx + 3, fy + 3)).key("Ctrl+c", ".")
    before = ge.working
    d.key("Ctrl+v", "Esc")
    assert d.app.editor.lifted() is None and d.app.editor.marquee() is None
    assert ge.working.rgba == before.rgba


# -- 2.5 Replace color ---------------------------------------------------------------------------------
CORAL = (255, 124, 92, 255)


def test_2_5_replace_color_changes_one_color_in_every_frame_as_one_step():
    d = Driver().open_sample(6).click_on("slime2")
    gif = d.session.selected()[0]
    count = sum(c[o:o + 4] == bytes(CORAL) for c in gif.frames().cels for o in range(0, len(c), 4))
    assert count > 0
    d.session.style = Style(ink=CORAL[:3])
    d.session.bg_ink = (0, 0, 255, 255)
    d.key("Alt+o", "i", "l")
    assert d.top_name == "ReplaceColorBox"
    assert d.session.deck.slides[6].find(gif.id) == gif           # only shown, not kept yet
    d.key("Enter")
    after = d.session.deck.slides[6].find(gif.id)
    cels = after.frames().cels
    assert not any(c[o:o + 4] == bytes(CORAL) for c in cels for o in range(0, len(c), 4))
    assert sum(c[o:o + 4] == bytes((0, 0, 255, 255)) for c in cels for o in range(0, len(c), 4)) >= count
    d.key("Ctrl+z")
    assert d.session.deck.slides[6].find(gif.id) == gif


def test_2_5_esc_puts_everything_back_and_see_through_counts_as_one_color():
    from pixeldeck.pixels.recolor import replaced
    data = bytes((1, 2, 3, 0, 9, 9, 9, 0, 5, 5, 5, 255))
    out, n = replaced(data, (0, 0, 0, 0), (7, 7, 7, 255))
    assert n == 2 and out == bytes((7, 7, 7, 255) * 2 + (5, 5, 5, 255))
    d = Driver().open_sample(6).click_on("slime2")
    before = d.session.deck
    d.session.style = Style(ink=CORAL[:3])
    d.key("Alt+o", "i", "l", "p")
    assert d.session.view != before
    d.key("Esc")
    assert d.session.deck is before and d.session.view is before


def test_replace_color_previews_only_while_preview_is_checked_and_always_opens_with_it_unchecked():
    d = Driver().open_sample(6).click_on("slime2")
    before = d.session.deck
    d.session.style = Style(ink=CORAL[:3])
    p = d.key("Alt+o", "i", "l").opened()
    assert d.session.view is before                               # Preview starts unchecked
    x, y, w, h = p.preview_box()
    d.click(x + w // 2, y + h // 2)
    assert d.session.view != before
    d.key("p")
    assert d.session.view is before
    d.key("p", "Esc", "Alt+o", "i", "l")
    assert d.session.view is before                               # unchecked again the next time


def test_the_eyedropper_is_active_in_the_replace_color_box():
    d = Driver()
    CLEAR, HALF, RED_, BLUE = (9, 9, 9, 0), (0, 200, 0, 128), (200, 0, 0, 255), (0, 0, 255, 255)
    pic = Bitmap(20, 100, 40, 10, 4, 1, b"".join(map(bytes, (RED_, HALF, CLEAR, RED_))), 901)
    cover = Rect(50, 100, 10, 10, Style(ink=None, fill=BLUE), 902)
    s = d.session
    s.commit(s.deck.with_slide(0, replace(s.slide, objects=(pic, cover))))
    s.select({901})
    p = d.move(200, 20).key("Alt+o", "i", "l", "p").opened()
    white_or_black = tuple(s.slide.background.raster().to_image((200, 170, 1, 1)).data)
    assert d.move(25, 105).app.pointer_kind() == "dropper"
    for x, color in ((25, RED_), (35, HALF), (45, (0, 0, 0, 0)), (55, BLUE), (200, white_or_black)):
        d.click(x, 170 if x == 200 else 105)                      # From: the picture's own pixel, or what covers it
        assert p.values["from"] == color and d.top_name == "ReplaceColorBox"
    d.key("t").click(55, 105)
    assert p.values["to"] == BLUE and p.values["from"] == white_or_black
    d.key("f").click(25, 105)                                     # the red is previewed as blue now
    assert s.view.slides[0].find(901).rgba[:4] == bytes(BLUE)
    d.click(25, 105)                                              # and is still taken as red
    assert p.values["from"] == RED_
    d.key("t").click(45, 105)                                     # To: the color that shows there
    assert p.values["to"] == white_or_black
    assert d.move_in_box(60, 5).app.pointer_kind() == "grab"      # the heading
    assert d.move_in_box(60, 20).app.pointer_kind() == "arrow"


def test_from_takes_the_pixel_of_a_mirrored_rotated_resized_picture():
    data = b"".join(bytes((i * 10, 255 - i * 10, i, 255)) for i in range(20))
    pic = Bitmap(30, 30, 35, 28, 5, 4, data, 7).rotated(33, 50, 50, flip=True)
    x0, y0, w, h = pic.box()
    shown = raster_of(pic).to_image((x0, y0, w, h)).data
    for j in range(h):
        for i in range(w):
            want = tuple(shown[4 * (j * w + i):4 * (j * w + i) + 4])
            assert pic.source_pixel(x0 + i, y0 + j) == (want if want[3] else None)


def test_2_5_replace_color_while_a_gifs_frames_are_edited_keeps_the_editing():
    d = Driver().open_sample(6).click_on("slime2").key("Enter")
    ge = d.app.editor.gif_editing
    d.session.style = Style(ink=CORAL[:3])
    d.session.bg_ink = (0, 0, 255, 255)
    d.key("Alt+o", "i", "l", "Enter")
    assert d.app.editor.gif_editing is ge
    assert bytes(CORAL) not in b"".join(ge.working.gif.frames().cels[k] for k in range(1))


# The Replace color box stays open after Apply.
BLUE_, GREEN_ = (0, 0, 255, 255), (0, 200, 0, 255)


def two_color_box(*keys):
    """The Replace color box of a bitmap with 2 red pixels and 1 green
    pixel, from red to blue, after `keys` are pressed: (driver, box, a
    function that gives the bitmap's pixels as kept in the deck)."""
    d = Driver()
    s = d.session
    red = (200, 0, 0, 255)
    pic = Bitmap(20, 100, 30, 10, 3, 1, b"".join(map(bytes, (red, GREEN_, red))), 901)
    s.commit(s.deck.with_slide(0, replace(s.slide, objects=(pic,))))
    s.select({901})
    s.style, s.bg_ink = Style(ink=red[:3]), BLUE_
    p = d.move(200, 20).key("Alt+o", "i", "l", *keys).opened()

    def kept():
        data = s.deck.slides[0].find(901).rgba
        return [tuple(data[o:o + 4]) for o in range(0, len(data), 4)]
    return d, p, kept


def test_apply_keeps_the_replace_color_box_open_and_each_apply_is_one_undo_step():
    d, p, kept = two_color_box()
    red = kept()[0]
    steps = len(d.session.history.undo_stack)
    d.key("t")
    x, y, w, h = p.apply_button()
    d.click(x + w // 2, y + h // 2)
    assert d.top is p and kept() == [BLUE_, GREEN_, BLUE_]
    assert p.rows[p.row] == "from" and p.replaced == 2 and p.keys[-1][1] == ("Esc", "close")
    assert not p.can_apply()
    d.click(x + w // 2, y + h // 2).key("a")                      # gray: nothing happens
    assert len(d.session.history.undo_stack) == steps + 1
    d.click(35, 105)                                              # the green pixel is the next From
    assert p.values["from"] == GREEN_ and p.replaced == 0 and p.can_apply()
    d.key("a")
    assert kept() == [BLUE_] * 3
    d.key("Esc")
    assert d.top is not p and kept() == [BLUE_] * 3               # Esc keeps what was applied
    d.key("Ctrl+z")
    assert kept() == [BLUE_, GREEN_, BLUE_]
    d.key("Ctrl+z")
    assert kept() == [red, GREEN_, red]


def test_esc_discards_only_the_change_that_was_not_applied():
    d, p, kept = two_color_box("p", "a")
    d.click(35, 105)
    assert bytes(GREEN_) not in d.session.view.slides[0].find(901).rgba       # previewed as blue
    d.key("Esc")
    assert kept() == [BLUE_, GREEN_, BLUE_] and d.session.view is d.session.deck


def test_enter_after_apply_applies_the_next_change_or_only_closes():
    d, p, kept = two_color_box("a")
    steps = len(d.session.history.undo_stack)
    d.key("Enter")
    assert d.top is not p and len(d.session.history.undo_stack) == steps
    d, p, kept = two_color_box("a")
    d.click(35, 105).key("Enter")
    assert d.top is not p and kept() == [BLUE_] * 3


def test_apply_is_gray_when_the_colors_are_the_same_or_from_is_not_in_the_picture():
    d, p, kept = two_color_box()
    assert p.can_apply()
    p.set(to=p.values["from"])
    assert not p.can_apply()
    p.set(**{"from": (1, 2, 3, 255)})
    assert not p.can_apply()
    p.set(**{"from": (0, 0, 0, 0), "to": (9, 9, 9, 0)})           # transparent counts as one color
    assert not p.can_apply()


def test_ctrl_z_in_the_replace_color_box_undoes_the_last_apply_and_unchecks_preview():
    d, p, kept = two_color_box("p", "Ctrl+z")
    before = kept()
    assert before[0] != BLUE_ and p.previewed          # no Apply yet: nothing to undo
    colors = p.chosen()
    d.key("a").click(35, 105).key("Ctrl+z")
    assert d.top is p and kept() == before
    assert d.session.view is d.session.deck and not p.previewed
    assert p.chosen() == colors and p.can_apply() and p.keys[-1][1] == ("Esc", "cancel")
    d.key("Ctrl+z")                                               # the step before the box opened stays
    assert kept() == before
    d.key("a")
    assert kept() == [BLUE_, GREEN_, BLUE_]


def test_apply_and_its_undo_keep_the_editing_of_a_gifs_frames():
    d = Driver().open_sample(6).click_on("slime2").key("Enter")
    ge, before = d.app.editor.gif_editing, d.session.deck
    d.session.style = Style(ink=CORAL[:3])
    d.session.bg_ink = BLUE_
    p = d.key("Alt+o", "i", "l", "a").opened()
    assert d.app.editor.gif_editing is ge and d.session.deck != before and p.pixels() == 0
    d.key("Ctrl+z")
    assert d.app.editor.gif_editing is ge and d.top is p
    assert d.session.deck == before and p.pixels() > 0


def test_apply_and_its_undo_while_a_bitmap_is_drawn_in():
    d, p, kept = two_color_box()
    before = kept()
    p = d.key("Esc", "p", "Alt+o", "i", "l", "a").opened()
    assert d.app.editor.sketching is not None and kept() == [BLUE_, GREEN_, BLUE_]
    d.key("Ctrl+z")
    assert d.top is p and kept() == before and p.pixels() == 2
    d.key("a", "Esc")
    assert d.app.editor.sketching is not None and d.session.tool == "pencil"
    assert kept() == [BLUE_, GREEN_, BLUE_]


def test_shift_r_opens_the_replace_color_box_for_a_bitmap_or_a_gif_and_is_r_otherwise():
    d = Driver().open_sample(6).click_on("slime2").key("Shift+r")
    assert d.top_name == "ReplaceColorBox" and d.session.tool == "select"
    d.key("Esc", "r")
    assert d.session.tool == "rect"                               # R alone is the Rectangle tool
    d = Driver().open_sample(6).click_on("slime2").key("Enter", "Shift+r")
    assert d.top_name == "ReplaceColorBox" and d.app.editor.gif_editing is not None
    d = Driver().open_sample(6).key("Shift+r")                    # nothing is selected
    assert d.top_name == "Editor" and d.session.tool == "rect"


# -- Draw outline ----------------------------------------------------------------------------------------
BLACK_ = (0, 0, 0, 255)


def outline_box(pic, *keys):
    """The Draw outline box of the picture `pic`, after `keys` are pressed."""
    d = Driver()
    s = d.session
    s.commit(s.deck.with_slide(0, replace(s.slide, objects=(pic,))))
    s.select({pic.id})
    return d, d.move(5, 5).key("Alt+o", "i", "o", *keys).opened()


def test_draw_outline_starts_black_and_previews_and_is_one_undo_step():
    red = (200, 0, 0, 255)
    pic = Bitmap(100, 100, 3, 3, 1, 1, bytes(red), 901)                       # one pixel, shown at 3x
    d, p = outline_box(pic)
    s = d.session
    assert d.top_name == "DrawOutlineBox" and p.values["color"] == BLACK_
    assert s.deck.slides[0].find(901) == pic and s.view.slides[0].find(901) != pic      # Preview starts checked
    d.key("p")
    assert s.view is s.deck
    steps = len(s.history.undo_stack)
    d.key("Enter")                                                             # drawn with Preview unchecked too
    new = s.slide.find(901)
    assert new.box() == (97, 97, 9, 9) and new.source_size() == (3, 3)
    assert new.source_pixel(100, 100) == red and new.source_pixel(97, 100) == BLACK_
    assert new.source_pixel(97, 97)[3] == 0                                    # no corner
    assert len(s.history.undo_stack) == steps + 1
    d.key("Ctrl+z")
    assert s.slide.find(901) == pic


def test_esc_in_the_draw_outline_box_changes_nothing():
    d, p = outline_box(Bitmap(100, 100, 1, 1, 1, 1, bytes(BLACK_), 901))
    before = d.session.deck
    d.key("Esc")
    assert d.session.deck is before and d.session.view is before


def test_the_eyedropper_sets_the_outline_color():
    d, p = outline_box(Bitmap(100, 100, 10, 10, 1, 1, bytes((200, 0, 0, 255)), 901))
    d.click(105, 105)
    assert p.values["color"] == (200, 0, 0, 255) and d.top is p


@pytest.mark.parametrize("change", [dict(w=12, h=9), dict(w=12, h=12, angle=90), dict(w=12, h=9, angle=33, flip=True),
                                    dict(w=12, h=9, quad=(0.1, 0.0, 0.9, 0.1, 1.0, 1.0, 0.0, 0.9))])
def test_every_pixel_stays_where_it_is_when_the_outline_makes_a_picture_grow(change):
    pic = replace(Bitmap(100, 80, 4, 3, 4, 3, bytes((200, 0, 0, 255)) * 12, 901), **change)
    new = pic.outlined(BLACK_)
    assert new.source_size() == (6, 5)
    x0, y0, w, h = pic.box()
    at = [(x, y) for y in range(y0, y0 + h) for x in range(x0, x0 + w) if raster_of(pic).covers(x, y)]
    same = sum(new.source_pixel(x, y) == pic.source_pixel(x, y) for x, y in at)
    assert at and same >= len(at) * (1 if pic.quad is None else 0.95)


def test_draw_outline_draws_in_every_frame_and_keeps_the_editing():
    d = Driver().open_sample(6).click_on("slime2").key("Enter")
    ge, before = d.app.editor.gif_editing, d.session.deck
    gid = d.ids("slime2")[0]
    d.key("Alt+o", "i", "o", "Enter")
    was, gif = before.slides[6].find(gid).frames(), d.session.deck.slides[6].find(gid).frames()
    assert d.app.editor.gif_editing is ge and len(gif.cels) == len(was.cels) and gif.w > was.w
    for old, new in zip(was.cels, gif.cels):
        assert new.count(bytes(BLACK_)) > old.count(bytes(BLACK_))
    d.key("Ctrl+z")
    assert d.session.deck == before and d.app.editor.gif_editing is ge


def test_draw_outline_is_gray_while_pixels_are_selected():
    d = Driver()
    s = d.session
    s.commit(s.deck.with_slide(0, replace(s.slide, objects=(Bitmap(100, 100, 9, 9, 9, 9, bytes(BLACK_) * 81, 901),))))
    s.select({901})
    fits = lambda: menus.fits(d.app.editor, "obj.draw_outline")      # noqa: E731
    assert fits()
    d.key("q")
    assert fits()                                                    # the tool alone changes nothing
    d.drag((102, 102), (105, 105))
    assert d.app.editor.pixels.region is not None and not fits()
    d.key("Alt+o", "i", "o")
    assert d.top_name != "DrawOutlineBox"
    d.key("Esc", "Esc", "Esc", "p")
    assert d.app.editor.pixels.region is not None and not fits()     # the Pencil keeps the selected pixels


def test_shift_o_opens_the_draw_outline_box_and_is_o_while_pixels_are_selected():
    d = Driver().open_sample(6).click_on("slime2").key("Shift+o")
    assert d.top_name == "DrawOutlineBox" and d.session.tool == "select"
    d.key("Esc", "o")
    assert d.session.tool == "marquee" and d.session.pixel_shape == "lasso"      # O alone is the Lasso
    d.key("Shift+o")
    assert d.top_name == "DrawOutlineBox"                                        # no pixels are selected
    d.key("Esc", "q", "Ctrl+a")
    region = d.app.editor.pixels.region
    assert region is not None and d.session.pixel_shape != "lasso"
    d.key("Shift+o")
    assert d.top_name == "Editor" and d.session.pixel_shape == "lasso"
    assert d.app.editor.pixels.region == region


# -- 2.7 Mirror drawing and 2.6 Tiled mode -------------------------------------------------------------
def square_sketch(d):
    """A 10x10 sketch at (100, 50): its diagonal, drawn with the Pencil."""
    d.session.style = Style(ink=RED)
    d.key("p").drag((100, 50), (109, 59))
    return slide(d).objects[-1]


def now(d, obj):
    """`obj` as it is on the slide now: Mirror is the picture's own, and
    each change to it gives a new object."""
    return d.session.slide.find(obj.id)


def test_2_7_mirror_draws_each_stroke_again_about_the_middle():
    d = Driver()
    pic = square_sketch(d)
    d.key("Alt+t", "m", "h", "Alt")
    assert folds.mirrors(now(d, pic))[0]
    d.session.style = Style(ink=BLUE)
    d.click(101, 52)
    assert px(d, 101, 52) == BLUE + (255,) and px(d, 108, 52) == BLUE + (255,)
    d.key("Alt+t", "m", "v", "Alt")
    d.click(102, 51)
    assert {px(d, 102, 51), px(d, 107, 51), px(d, 102, 58), px(d, 107, 58)} == {BLUE + (255,)}


from pixeldeck.ui.menu import MenuChain


def test_space_switches_an_on_off_entry_and_the_menu_stays_open():
    d = Driver()
    pic = square_sketch(d)
    d.key("Alt+t", "m", "Space")                               # Horizontal: on at once
    sub = d.app.stack.top.top
    assert folds.mirrors(now(d, pic))[0] and sub.items[sub.selected].check
    d.key("Down", "Space", "Space", "Space")                   # Vertical, switched three times
    assert folds.mirrors(now(d, pic))[1] and d.app.stack.top.levels[-1] is sub
    d.key("Esc", "Esc")                                        # out, a level at a time: the switches stay
    assert not isinstance(d.app.stack.top, MenuChain)
    assert folds.mirrors(now(d, pic))[0] and folds.mirrors(now(d, pic))[1]


def down_to(d, name: str):
    """The Down key until the entry `name` of the last open menu is highlighted; that menu."""
    level = d.app.stack.top.top
    for _ in range(len(level.items) + 1):
        if level.selected is not None and level.items[level.selected].name == name:
            return level
        d.key("Down")
    raise AssertionError(f"{name} is not in the menu")


def checks(level) -> list:
    return [i.name for i in level.items if i is not None and i.check]


def test_mirrors_letters_and_enter_switch_and_the_menu_stays_open():
    # An on/off entry's letter and
    # Enter switch it as Space does, and leave the menu open, so Horizontal
    # and Vertical are set in one go. (Until then its letter switched it and
    # closed the menus, and Enter only ever switched it on, so Enter after
    # switching one off switched it back on.)
    d = Driver()
    pic = square_sketch(d)
    d.key("Alt+t", "m", "h", "v")                              # both on, the menu still open
    sub = d.app.stack.top.top
    assert folds.mirrors(now(d, pic))[0] and folds.mirrors(now(d, pic))[1]
    assert d.app.stack.top.levels[-1] is sub and sub.items[sub.selected].name == "mirror.down"   # V highlighted
    d.key("v", "Enter")                                        # off, and Enter on the same row: on again
    assert folds.mirrors(now(d, pic))[1] and d.app.stack.top.levels[-1] is sub
    d.key("Enter")                                             # Enter takes nothing back: off, as Space would
    assert not folds.mirrors(now(d, pic))[1] and d.app.stack.top.levels[-1] is sub
    d.key("Esc")                                               # back to Tools
    assert len(d.app.stack.top.levels) == 1
    d.key("Alt")                                               # a tap of Alt closes every menu
    assert not isinstance(d.app.stack.top, MenuChain)
    assert folds.mirrors(now(d, pic))[0] and not folds.mirrors(now(d, pic))[1]


def test_m_held_with_h_or_v_switches_mirror():
    # M is held as a modifier, as Ctrl is: M+H and M+V switch Horizontal and
    # Vertical, and the hint line names them while M is held. M tapped on its
    # own does nothing, and a key pressed after M is let go acts as usual.
    d = Driver()
    pic = square_sketch(d)
    d.key("m")
    assert d.app.editor.status.hint() != MIRROR_HINT
    assert not folds.mirrors(now(d, pic))[0] and d.app.editor.sketching is not None
    d.press("m", repeats=3)                                    # held: the keyboard repeats it
    assert d.app.editor.status.hint() == MIRROR_HINT
    d.key("h")
    assert folds.mirrors(now(d, pic))[0] and not folds.mirrors(now(d, pic))[1]
    d.key("v", "h")                                            # Vertical on, Horizontal off
    assert not folds.mirrors(now(d, pic))[0] and folds.mirrors(now(d, pic))[1]
    d.let_go("m")
    assert d.app.editor.status.hint() != MIRROR_HINT
    d.key("v")                                                 # without M: V is no Mirror key
    assert folds.mirrors(now(d, pic))[1]
    assert ACTIONS["mirror.across"].shortcut == "M+H" and ACTIONS["mirror.down"].shortcut == "M+V"


def test_m_held_with_c_centers_the_folds_once_one_was_moved():
    # M+C is Mirror > Center: with the folds in the middle it does nothing
    # (and C does not open the drawing colors); once a fold is moved, the
    # hint line adds M+C, and M+C moves the folds back to the middle.
    d = Driver()
    pic = square_sketch(d)
    d.press("m").key("h")
    assert d.app.editor.status.hint() == MIRROR_HINT
    d.key("c")
    assert d.app.stack.front is d.app.editor and not folds.moved(now(d, pic))
    fx, _fy = folds.at(now(d, pic))
    d.app.editor.change_mirror(folds.with_fold(now(d, pic), "x", fx + 4))
    assert d.app.editor.status.hint() == MIRROR_CENTER_HINT
    d.key("c")
    assert not folds.moved(now(d, pic)) and folds.at(now(d, pic))[0] == fx
    assert d.app.stack.front is d.app.editor and folds.mirrors(now(d, pic))[0]
    d.let_go("m")
    assert ACTIONS["mirror.center"].shortcut == "M+C"


def test_m_held_types_while_a_text_object_is_typed_in():
    # Where M types, it is no modifier: M then H typed with M still held
    # types both letters.
    d = Driver()
    d.key("t").click(40, 40).type("a")
    d.press("m").key("h").let_go("m")
    assert d.app.editor.typing.obj.text == "amh"
    assert d.app.editor.status.hint() != MIRROR_HINT


@pytest.mark.commit
@pytest.mark.parametrize("menu, name, is_on", [
    ("Alt+t", "draw.tiled", lambda d: d.app.editor.tiled),
    ("Alt+v", "draw.crosshairs", lambda d: d.session.crosshairs),
    ("Alt+v", "file.fullscreen", lambda d: d.app.platform.fullscreen)])
def test_enter_switches_every_on_off_entry_and_leaves_the_menu_open(menu, name, is_on):
    d = Driver()
    square_sketch(d)
    if is_on(d):                                               # the test's window starts fullscreen
        d.key(menu)
        down_to(d, name)
        d.key("Space", "Esc", "Esc")
    assert not is_on(d)
    d.key(menu)
    down_to(d, name)
    d.key("Enter")
    assert is_on(d) and isinstance(d.app.stack.top, MenuChain)
    d.key("Enter")                                             # as Space: off again, still open
    assert not is_on(d) and isinstance(d.app.stack.top, MenuChain)
    letter = d.app.stack.top.top.items[d.app.stack.top.top.selected].letter
    d.key(letter.lower())                                      # its letter the same
    assert is_on(d) and isinstance(d.app.stack.top, MenuChain)


@pytest.mark.commit
@pytest.mark.parametrize("which", ["frame.onion", "frame.play"])
def test_enter_switches_a_gifs_frames_switches_too(which):
    d = Driver().open_sample(6).click_on("slime2").key("Enter")
    is_on = (lambda: d.app.editor.onion) if which == "frame.onion" else (lambda: d.app.editor.frames.playing())
    assert not is_on()
    d.key("Alt+o")                                             # Object > Image > Frames
    for name in ("obj.image", "obj.frames"):
        down_to(d, name)
        d.key("Right")
    down_to(d, which)
    d.key("Enter")
    assert is_on() and isinstance(d.app.stack.top, MenuChain)
    d.key("Enter")
    assert not is_on() and isinstance(d.app.stack.top, MenuChain)


def test_space_picks_a_tip_size_and_the_menu_stays_open():
    # Space switches what is on or
    # off and picks one of several; it never closes a menu.
    d = Driver()
    square_sketch(d)
    d.key("Alt+t")
    down_to(d, "draw.tip")
    d.key("Right")
    sub = down_to(d, "tip.2")
    d.key("Space")
    assert d.session.tip == 2 and d.app.stack.top.top is sub and checks(sub) == ["tip.2"]
    down_to(d, "tip.4")
    d.key("Space")
    assert d.session.tip == 4 and d.app.stack.top.top is sub and checks(sub) == ["tip.4"]
    assert sub.items[sub.selected].name == "tip.4"             # the highlight stays on its row
    down_to(d, "tip.1")
    d.key("Enter")                                             # Enter picks and closes, as ever
    assert d.session.tip == 1 and not isinstance(d.app.stack.top, MenuChain)


@pytest.mark.commit
def test_space_picks_a_tool_and_the_menu_shows_what_is_so_now():
    d = Driver()
    d.key("Alt+t")
    root = d.app.stack.top.top
    swap = lambda: next(i for i in root.items if i is not None and i.name == "draw.swap")   # noqa: E731
    assert checks(root) == ["tool.select"] and swap().disabled   # Swap colors: gray without a tool that paints
    down_to(d, "tool.pencil")
    d.key("Space")
    assert d.session.tool == "pencil" and d.app.stack.top.top is root
    assert checks(root) == ["tool.pencil"] and not swap().disabled
    assert root.items[root.selected].name == "tool.pencil"
    down_to(d, "tool.rect")
    d.key("Space")
    d.frame()
    assert d.session.tool == "rect" and checks(root) == ["tool.rect"] and swap().disabled


@pytest.mark.commit
def test_space_does_nothing_on_a_command_a_submenu_or_a_gray_entry():
    d = Driver()
    d.key("Alt+t")
    root = down_to(d, "tool.marquee")                          # gray: no bitmap; and a submenu besides
    d.key("Space")
    assert d.session.tool == "select" and d.app.stack.top.levels == [root]
    down_to(d, "draw.tip")                                     # a submenu: Space does not open it
    d.key("Space")
    assert d.app.stack.top.levels == [root]
    down_to(d, "draw.new_qr")                                  # a command: Space does not run it
    d.key("Space")
    assert d.session.tool == "select" and d.app.stack.top.levels == [root]


@pytest.mark.commit
def test_space_picks_a_shape_of_select_pixels_and_a_transition():
    d = Driver()
    square_sketch(d)
    d.key("Alt+t")
    down_to(d, "tool.marquee")
    d.key("Right")
    sub = down_to(d, "pixels.lasso")
    assert checks(sub) == []                                   # the Pencil is the tool: no shape is in use
    d.key("Space")
    assert (d.session.tool, d.session.pixel_shape) == ("marquee", "lasso") and d.app.stack.top.top is sub
    assert checks(sub) == ["pixels.lasso"]
    d.key("Esc", "Esc", "Esc", "Alt+s")
    down_to(d, "slide.transition")
    d.key("Right")
    sub = d.app.stack.top.top
    was = checks(sub)
    d.key("Down", "Space")
    now = sub.items[sub.selected].name
    assert checks(sub) == [now] and [now] != was and d.app.stack.top.top is sub
    assert d.session.slide.transition == now.split(".", 1)[1]


def test_a_click_switches_an_on_off_entry_and_esc_keeps_the_switch():
    d = Driver()
    pic = square_sketch(d)
    d.key("Alt+t", "m")
    d.frame()                                                  # lays the rows out
    sub = d.app.stack.top.top
    x, y, _w, _h = sub.rows[sub.items.index(next(i for i in sub.items if i and i.name == "mirror.down"))]
    d.click(x + 12, y + 5)
    assert folds.mirrors(now(d, pic))[1] and d.app.stack.top.top is sub   # still open
    d.key("Esc")                                               # out of the submenu: the switch stays
    assert folds.mirrors(now(d, pic))[1] and len(d.app.stack.top.levels) == 1


def test_a_click_on_a_choice_picks_it_and_leaves_the_menu_open_and_its_letter_closes_it():
    # A click acts as Space does
    # (until then a click on one of several picked it and closed the menus,
    # Interpolation's alone excepted); a choice's letter, as Enter, picks
    # it and closes them.
    d = Driver()
    square_sketch(d)
    d.key("Alt+t", "z")                                        # Tip size
    d.frame()
    sub = d.app.stack.top.top
    x, y, _w, _h = sub.rows[sub.items.index(next(i for i in sub.items if i and i.name == "tip.3"))]
    d.click(x + 12, y + 5)
    assert d.session.tip == 3 and d.app.stack.top.top is sub and checks(sub) == ["tip.3"]
    d.key("2")                                                 # its letter: picked, and the menus close
    assert d.session.tip == 1 and not isinstance(d.app.stack.top, MenuChain)


def test_2_7_mirror_copies_what_a_floodfilled_across_the_fold():
    # The flooded pixels are copied
    # across, so the outcome is symmetric whatever shape is on the other
    # side. (Until then a second flood started from the mirrored spot, and
    # here filled the triangle above the diagonal as well.)
    d = Driver()
    pic = square_sketch(d)
    d.app.editor.change_mirror(folds.toggled(now(d, pic), "x"))
    d.session.style = Style(ink=BLUE)
    d.key("f").click(100, 58)                                   # below the diagonal, on the left
    assert px(d, 101, 58) == BLUE + (255,)
    assert px(d, 108, 58) == BLUE + (255,) and px(d, 109, 58) == BLUE + (255,)   # copied across
    assert px(d, 108, 51) != BLUE + (255,)                      # above the diagonal: not flooded
    for y in range(50, 60):                                     # the outcome is symmetric
        assert [px(d, 100 + i, y) == BLUE + (255,) for i in range(5)] == \
            [px(d, 109 - i, y) == BLUE + (255,) for i in range(5)]


from pixeldeck.editor.actions import ACTIONS


def test_2_7_mirror_belongs_to_one_bitmap_and_a_new_one_starts_without_it():
    d = Driver()
    first = square_sketch(d)
    d.key("Alt+t", "m", "h", "Alt")                            # Mirror for the first sketch
    d.key("Esc")
    d.session.select(())
    d.frame()
    assert not ACTIONS["draw.mirror"].applies(d.app.editor)    # gray: no bitmap to mirror in
    d.session.style = Style(ink=BLUE)
    d.key("p").drag((150, 50), (155, 50))                      # a new sketch: drawn as it is, not mirrored
    second = slide(d).objects[-1]
    assert second.id != first.id and not folds.mirrors(now(d, second))[0]
    d.click(151, 50)
    assert d.app.editor.mirrors(d.session.selected()[0]) == (False, False)
    d.session.select((first.id,))
    assert d.app.editor.mirrors(d.session.selected()[0]) == (True, False)   # the first one keeps its own


@pytest.mark.parametrize("how", ["undone", "deleted"])
def test_2_7_a_new_drawing_never_starts_mirrored_though_it_gets_a_freed_id(how):
    # Mirror is the picture's own. A mirrored sketch undone or deleted, and
    # then a new one drawn, which is given the same id: the new one starts
    # with Mirror off. (Until then the program kept Mirror by id, so the new
    # drawing started mirrored.)
    d = Driver()
    first = square_sketch(d)
    d.press("m").key("h", "v").let_go("m")
    assert d.app.editor.mirrors(now(d, first)) == (True, True)
    d.key("Esc")
    if how == "undone":
        while slide(d).objects:
            d.key("Ctrl+z")
    else:
        d.key("s").click(105, 55).key("Del")
    assert not slide(d).objects
    second = square_sketch(d)
    assert second.id == first.id and second.mirror is None
    assert d.app.editor.mirrors(now(d, second)) == (False, False)


def test_2_7_mirror_is_a_change_to_the_picture_undone_and_redone_like_any_other():
    d = Driver()
    pic = square_sketch(d)
    saved = d.session.deck
    d.session.saved = saved                                      # as if just saved
    d.press("m").key("h").let_go("m")
    assert folds.mirrors(now(d, pic)) == (True, False) and d.session.modified
    d.drag((104, 50), (107, 50))                                 # the line dragged: one step too
    assert folds.moved(now(d, pic))
    d.key("Ctrl+z")
    assert folds.mirrors(now(d, pic)) == (True, False) and not folds.moved(now(d, pic))
    d.key("Ctrl+z")
    assert folds.mirrors(now(d, pic)) == (False, False) and not d.session.modified
    d.key("Ctrl+y")
    assert folds.mirrors(now(d, pic)) == (True, False)


def test_2_7_a_copy_keeps_mirror_and_its_lines():
    d = Driver()
    pic = square_sketch(d)
    d.press("m").key("v").let_go("m")
    d.drag((100, 54), (100, 56))                                 # the horizontal line, a pixel lower
    kept = now(d, pic).mirror
    assert kept.down and kept.fy is not None
    d.key("Esc", "Esc").key("s").click(105, 55).key("Ctrl+d")
    copy = d.session.selected()[0]
    assert copy.id != pic.id and copy.mirror == kept


def test_2_7_mirror_is_saved_with_the_deck():
    from pixeldeck.doc import pdeck
    d = Driver()
    pic = square_sketch(d)
    d.press("m").key("h").let_go("m")
    d.drag((104, 50), (106, 50))
    d.key("Esc")
    back = pdeck.loads(pdeck.dumps(d.session.deck)).slides[0].find(pic.id)
    assert back.mirror == now(d, pic).mirror and back.mirror.across and back.mirror.fx is not None


def test_2_7_a_bitmap_edited_as_a_gif_keeps_mirror_through_its_frames():
    # Edit frames shows the bitmap as a GIF's frame: Mirror comes along, and
    # what is changed there is kept, on the GIF the bitmap becomes.
    d = Driver()
    pic = square_sketch(d)
    d.press("m").key("h").let_go("m")
    d.key("Esc").key("Alt+o", "i", "e", "m")                     # Object > Image > Frames > Edit frames
    ed = d.app.editor
    assert ed.gif_editing is not None and ed.mirrors(ed.session.working) == (True, False)
    d.press("m").key("v").let_go("m")
    d.key("Esc")
    assert ed.gif_editing is None and folds.mirrors(now(d, pic)) == (True, True)


def test_2_6_tiled_brings_a_stroke_off_one_edge_round_to_the_other_and_never_grows_it():
    d = Driver()
    pic = square_sketch(d)
    d.key("Alt+t", "e", "Alt")
    assert d.app.editor.tiled
    d.session.style = Style(ink=BLUE)
    d.drag((107, 52), (112, 52))                               # off the right edge
    after = slide(d).objects[-1]
    assert after.box() == pic.box()
    assert px(d, 100, 52) == BLUE + (255,) and px(d, 102, 52) == BLUE + (255,)


def test_2_6_tiled_fill_goes_round_the_edges():
    from pixeldeck.pixels.flood import flood
    W2 = bytes((0, 0, 0, 0))
    R2 = bytes((255, 0, 0, 255))
    # a 3x1 tile: clear, red, clear; the flood from the left reaches the right only round the edge
    data = W2 + R2 + W2
    assert flood(3, 1, data, 0, 0, (0, 0, 255)) [8:12] == W2
    assert flood(3, 1, data, 0, 0, (0, 0, 255), wrap=True)[8:12] == bytes((0, 0, 255, 255))


def test_2_6_the_tile_shows_round_itself_only_while_drawn_in():
    d = Driver()
    square_sketch(d)
    plain = d.frame()
    d.key("Alt+t", "e", "Alt")
    tiled = d.frame()
    assert tiled != plain
    d.key("s")                                                  # another tool: not drawn in any more
    assert d.frame() != tiled


def test_tiled_is_for_one_picture_and_ends_when_the_drawing_in_it_ends():
    d = Driver()
    ed = d.app.editor
    assert not menus.fits(ed, "draw.tiled")                     # nothing to tile: gray
    square_sketch(d)
    d.key("Alt+t", "e", "Alt")
    assert ed.tiled
    d.key("f").key("q").key("p").key("Ctrl+s").key("Esc")       # the drawing tools, and a Save as box canceled
    assert ed.tiled and ed.sketching is not None
    d.key("Esc")
    assert ed.sketching is None and not ed.tiled
    d.key("Enter")                                              # drawn in again: Tiled starts off
    assert ed.sketching is not None and not ed.tiled
    d.key("Esc")
    ACTIONS["draw.tiled"].run(ed)                                         # on a bitmap that is only selected: it is drawn in
    d.move(10, 10)
    assert ed.tiled and d.session.tool == "pencil"
    d.drag((200, 120), (210, 125))                              # a stroke elsewhere grows no tile
    first = d.session.selected()[0]
    assert first.box() == (100, 50, 10, 10)


def test_tiled_waits_while_the_50_percent_view_interrupts_the_drawing():
    d = Driver()
    ed = d.app.editor
    square_sketch(d)
    d.key("Alt+t", "e", "Alt")
    ed.halfview.enter()
    d.frame()
    d.key("Right")                                              # the sketch is moved with the Select tool
    assert ed.sketching is None
    ed.halfview.leave()
    d.move(20, 20)
    assert ed.sketching is not None and ed.tiled


# -- A typed hex code in the color chooser -------------------------------------------------------------
def fill_chooser(d):
    d.open_sample(4)
    d.click_on("rect").key("Alt+o", "n", "c")
    return d.app.stack.top


def test_hex_typed_after_hash_sets_the_color_at_six_digits_and_enter_ends_typing_then_closes():
    from pixeldeck.editor.pickers.color import typed_color
    assert typed_color("ff00aa", 128) == (255, 0, 170, 128)
    assert typed_color("#FF00AA80", 255) == (255, 0, 170, 128)
    assert typed_color("F0A", 255) is None and typed_color("F0A", 255, finished=True) == (255, 0, 170, 255)
    assert typed_color("12345", 255) is None and typed_color("GG0000", 255) is None
    assert typed_color("000000", 0) == (0, 0, 0, 255)                   # see-through becomes solid
    d = Driver()
    picker = fill_chooser(d)
    rect_id = d.ids("rect")[0]
    d.key("#").type("12AB34")
    assert picker.color == (0x12, 0xAB, 0x34, 255) and picker.typed == "12AB34"
    assert d.session.view.slides[4].find(rect_id).style.fill == (0x12, 0xAB, 0x34, 255)   # shown at once
    d.key("Enter")                                              # typing ends; the chooser stays
    assert d.app.stack.top is picker and picker.typed is None
    d.key("Enter")                                              # OK
    assert d.app.stack.top is d.app.editor
    assert d.session.deck.slides[4].find(rect_id).style.fill == (0x12, 0xAB, 0x34, 255)


def test_hex_esc_stops_typing_and_puts_the_color_back_and_letters_are_not_the_choosers_keys():
    d = Driver()
    picker = fill_chooser(d)
    before = picker.color
    d.key("#").type("FF")                                            # hex digits, not the chooser's keys
    assert picker.which == 1 and picker.typed == "FF"
    d.type("0000")
    assert picker.color[:3] == (255, 0, 0)
    d.key("Esc")
    assert picker.typed is None and picker.color == before and d.app.stack.top is picker
    d.key("#").type("F0A").key("Backspace").type("AB")
    assert picker.typed == "F0AB"


def test_hex_a_short_code_counts_when_typing_ends_and_a_click_on_the_readout_starts_it():
    from pixeldeck.editor.pickers.color import hex_field
    d = Driver()
    picker = fill_chooser(d)
    d.app.frame()
    fx, fy, fw, fh = hex_field(*picker.box[:3])
    d.click(fx + fw // 2, fy + 3)
    assert picker.typed == "" and picker.spot == picker.box[:2]     # typing, not dragging
    d.type("0F0").click(picker.box[0] + 30, picker.box[1] + 46)      # elsewhere: between R's and G's boxes
    assert picker.typed is None and picker.color[:3] == (0, 255, 0)


def test_hex_ctrl_v_takes_a_code_from_the_clipboard():
    d = Driver()
    picker = fill_chooser(d)
    d.app.platform.put_clipboard_text("  #3366cc ")
    d.key("Ctrl+v")
    assert picker.color[:3] == (0x33, 0x66, 0xCC)
    d.app.platform.put_clipboard_text("not a color")
    d.key("Ctrl+v")
    assert picker.color[:3] == (0x33, 0x66, 0xCC)
