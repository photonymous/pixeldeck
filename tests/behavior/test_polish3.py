"""Notes from using the program, a third round of seventeen, named by the
note's number."""

import pytest

from pixeldeck.doc.objects import raster_of
from pixeldeck.editor.dialogs.files import FileDialog
from pixeldeck.editor.dialogs.message import MessageBox
from pixeldeck.pixels import png

from devtools import files as F
from devtools.driver import DECKS, Driver

pytestmark = pytest.mark.commit

EXPORT = DECKS + "/export"


def top(d) -> str:
    return type(d.app.stack.top).__name__


# -- 1: All slides as PNGs asks before it replaces anything ------------------------------------
def pngs_into_export(files, dirs):
    """The sample deck, File > Export > All slides as PNGs, into export/ at 1x."""
    d = Driver(files=files, dirs=dirs).open_sample(4)
    return d.key("Alt+f", "e", "p").type("e").key("Enter", "Tab", *["Down"] * 5, "Enter")


def test_1_export_pngs_asks_once_for_the_whole_export_saying_how_many_are_there():
    files, dirs = F.everything(export=True)             # export/ holds pitch-01 to pitch-03.png
    older = {n: files[f"{EXPORT}/pitch-0{n}.png"] for n in (1, 2, 3)}
    d = pngs_into_export(files, dirs)
    box = d.app.stack.top
    assert isinstance(box, MessageBox) and box.title == "REPLACE FILES"
    assert box.text == "pitch-01.png and 2 other files already exist. Replace them?"
    assert box.choices[box.selected] == "&Cancel"
    d.key("Enter")                                       # Enter gives Cancel: back at the file list
    assert isinstance(d.app.stack.top, FileDialog)
    assert all(d.platform.files[f"{EXPORT}/pitch-0{n}.png"] == older[n] for n in older)
    assert f"{EXPORT}/pitch-04.png" not in d.platform.files      # nothing written at all
    d.key("Enter", "r")                                  # asked again, and replaced
    out = {p: v for p, v in d.platform.files.items() if p.startswith(EXPORT + "/pitch-")}
    assert len(out) == 8 and top(d) == "Editor"
    assert all(png.size(v) == (320, 180) for v in out.values())


def test_1_with_one_file_there_it_is_named_and_with_none_nothing_is_asked():
    files, dirs = F.everything(export=True)
    del files[EXPORT + "/pitch-01.png"], files[EXPORT + "/pitch-03.png"]
    d = pngs_into_export(dict(files), dirs)
    assert d.app.stack.top.text == "pitch-02.png already exists. Replace it?"
    assert d.app.stack.top.title == "REPLACE FILE"
    d.key("c")
    assert isinstance(d.app.stack.top, FileDialog)
    del files[EXPORT + "/pitch-02.png"]
    d = pngs_into_export(files, dirs)                    # only other files there: straight out
    assert top(d) == "Editor" and f"{EXPORT}/pitch-08.png" in d.platform.files
    assert f"{EXPORT}/intro.gif" in d.platform.files


# -- 2: `=` is `+` without Shift ------------------------------------------------------------------
def test_2_equals_makes_the_tip_bigger_as_plus_does_for_the_pencil_and_the_brush():
    d = Driver().open_sample(0)
    d.key("p", "=")
    assert d.session.tip == 1                            # 1x1 to 3x3
    d.down(40, 100).key("=").up(40, 100)                 # in the middle of a stroke too
    assert d.session.tip == 2
    d.key("b", "=", "=")                                 # the Brush of Select pixels has its own tip
    assert d.session.brush_tip == 2 and d.session.tip == 2


def test_2_equals_makes_a_selected_gif_faster_and_no_menu_or_help_shows_it():
    from pixeldeck.editor.actions import ACTIONS
    d = Driver().open_sample(6)
    d.click(*d.pixel_of("slime1"))
    speed = d.obj("slime1").speed
    d.key("=")
    assert d.obj("slime1").speed == speed + 1
    d.key("+", "-", "-")
    assert d.obj("slime1").speed == speed
    assert ACTIONS["gif.faster"].shortcut == "+" and ACTIONS["gif.faster"].also == ("=",)


# -- 9: a selected object is grabbed in its box and no further --------------------------------------
def the_end(d):
    """(the shadow, the text over it) of the sample's last slide: the same
    words, the shadow 3 pixels down and right."""
    shadow, upper = [o for o in d.session.slide.objects if o.KIND == "TEXT" and o.text.upper() == "THE END"]
    assert shadow.box()[:2] == (upper.box()[0] + 3, upper.box()[1] + 3)
    return shadow, upper


def shadow_pixel_below(d, top_box, shadow):
    """A pixel of the shadow text that sticks out below the box of the text
    over it, past the row just outside that box (which grabs its bottom
    wall, to resize it)."""
    bottom = top_box[1] + top_box[3]
    sx, sy, sw, sh = shadow.box()
    for y in range(bottom + 1, sy + sh):
        for x in range(sx, sx + sw):
            hit = d.app.editor.hit(x, y)
            if hit is not None and hit.id == shadow.id:
                return x, y
    raise AssertionError("the shadow does not stick out")


def test_9_with_the_upper_text_selected_the_shadow_under_it_is_clicked_where_it_sticks_out():
    d = Driver().open_sample(7)                          # THE END, and its shadow 3 pixels down and right
    shadow, upper = the_end(d)
    ux, uy, uw, uh = upper.box()
    d.session.select({upper.id})
    x, y = shadow_pixel_below(d, upper.box(), shadow)    # two or three rows below the selected text's box
    assert uy + uh < y < uy + uh + 3
    d.click(x, y)
    assert d.session.selection == {shadow.id}            # (it took the upper text again, 5 pixels round its box)


def test_9_inside_its_box_the_selected_object_keeps_every_click_and_outside_it_none():
    d = Driver().open_sample(7)
    shadow, upper = the_end(d)
    ux, uy, uw, uh = upper.box()
    d.session.select({upper.id})
    ed = d.app.editor
    drawn = raster_of(shadow, 0)
    inside = next((x, y) for y in range(uy, uy + uh) for x in range(ux, ux + uw)
                  if shadow.hit(x, y, drawn) and not upper.hit(x, y, raster_of(upper, 0)))
    assert ed.hit(*inside).id == upper.id                # a pixel of the shadow alone, inside the selected box
    d.click(*inside)
    assert d.session.selection == {upper.id}             # not taken: the selected object has its whole box
    assert ed.hit(ux, uy).id == upper.id and ed.hit(ux + uw - 1, uy + uh - 1).id == upper.id
    panel = d.session.slide.objects[0]                   # the filled rectangle behind both
    for x, y in ((ux - 1, uy), (ux, uy - 1), (ux + uw - 1, uy - 1)):
        assert ed.hit(x, y).id == panel.id               # one pixel outside: whoever has pixels there
    d.click(ux + 20, uy - 1)                             # the pixel just outside still grabs its wall, to resize
    assert d.session.selection == {upper.id}
    d.click(ux + 20, uy - 2)                             # and one further is the panel's
    assert d.session.selection == {panel.id}


def test_9_a_selected_dot_is_grabbed_by_its_own_box_alone_and_a_line_by_its_own_pixels():
    d = Driver().open_sample(0)
    d.key("p").click(100, 100).key("Esc")                # a sketch of one pixel, left selected
    dot = d.session.selected()[0]
    assert dot.box() == (100, 100, 1, 1) and d.session.tool == "select"
    ed = d.app.editor
    assert ed.hit(100, 100).id == dot.id
    assert all(ed.hit(100 + dx, 100 + dy) is None or ed.hit(100 + dx, 100 + dy).id != dot.id
               for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("arrow"))
    arrow, ed = d.obj("arrow"), d.app.editor
    px = arrow.raster().pixels()
    end = max(px)                                        # its rightmost pixel
    assert ed.hit(*end).id == arrow.id
    assert ed.hit(end[0] + 1, end[1]) is None            # one pixel past it, selected or not
    d.key("Esc")
    assert ed.hit(*end).id == arrow.id and ed.hit(end[0] + 1, end[1]) is None


# -- 8: a run of arrow presses is one undo step ------------------------------------------------------
def steps(d) -> int:
    return len(d.session.history.undo_stack)


def nudged(d, key: str, times: int, every: int = 30):
    """A held arrow key: `times` presses, `every` milliseconds apart."""
    for _ in range(times):
        d.at(d.now + every).key(key)
    return d


def test_8_a_held_arrow_key_is_one_undo_step_and_one_redo():
    d = Driver().open_sample(4).at(5000)
    d.click(*d.pixel_of("rect"))
    x, y = d.obj("rect").box()[:2]
    before = steps(d)
    d.at(6000).key("Right")
    d.at(6500)                                           # the keyboard's repeat delay, then the repeats
    nudged(d, "Right", 24)
    assert d.obj("rect").box()[:2] == (x + 25, y) and steps(d) == before + 1
    d.key("Ctrl+z")
    assert d.obj("rect").box()[:2] == (x, y) and steps(d) == before      # the whole run, at once
    d.key("Ctrl+y")
    assert d.obj("rect").box()[:2] == (x + 25, y)
    d.key("Ctrl+z")
    assert d.obj("rect").box()[:2] == (x, y)


def test_8_another_direction_or_a_pause_over_a_second_starts_a_new_step():
    d = Driver().open_sample(4).at(5000)
    d.click(*d.pixel_of("rect"))
    x, y = d.obj("rect").box()[:2]
    before = steps(d)
    nudged(d, "Right", 3)
    nudged(d, "Down", 2)                                 # another way: a step of its own
    assert steps(d) == before + 2
    d.at(d.now + 1000).key("Down")                       # a second later, to the millisecond: the same run
    assert steps(d) == before + 2
    d.at(d.now + 1001).key("Down")                       # longer: a new step
    assert steps(d) == before + 3 and d.obj("rect").box()[:2] == (x + 3, y + 4)
    d.key("Ctrl+z")
    assert d.obj("rect").box()[:2] == (x + 3, y + 3)
    d.key("Ctrl+z")
    assert d.obj("rect").box()[:2] == (x + 3, y)
    d.key("Ctrl+z")
    assert d.obj("rect").box()[:2] == (x, y)


def test_8_anything_done_in_between_ends_the_run_but_the_mouse_only_moving_does_not():
    d = Driver().open_sample(4).at(5000)
    px, py = d.pixel_of("rect")
    d.click(px, py)
    before = steps(d)
    nudged(d, "Right", 2).move(200, 170)                 # the hand brushes the mouse: still the run
    nudged(d, "Right", 2)
    assert steps(d) == before + 1
    d.hold("Shift").release("Shift")                     # another key, even one that does nothing
    nudged(d, "Right", 2)
    assert steps(d) == before + 2
    d.click(*d.pixel_of("rect"))                         # a click, on the same object
    nudged(d, "Right", 2)
    assert steps(d) == before + 3
    d.wheel(160, 90, -1).wheel(160, 90, 1)               # the wheel
    nudged(d, "Right", 2)
    assert steps(d) == before + 4
    d.key("Ctrl+z", "Ctrl+y")                            # undone and redone: the run is over
    nudged(d, "Right", 2)
    assert steps(d) == before + 5


def test_8_another_selection_is_another_run_and_a_full_history_loses_no_step_to_a_run():
    from pixeldeck.edit.session import NUDGE_JOIN_MS
    assert NUDGE_JOIN_MS == 1000
    d = Driver().open_sample(4).at(5000)
    d.click(*d.pixel_of("rect"))
    before = steps(d)
    nudged(d, "Right", 2)
    d.session.select({d.ids("star")[0]})                 # (chosen without a key or a click)
    nudged(d, "Right", 2)
    assert steps(d) == before + 2
    h = d.session.history
    for n in range(h.depth):                             # 200 steps kept: the list is full
        d.at(d.now + 2000).key("Up" if n % 2 else "Down")
    assert len(h.undo_stack) == h.depth
    oldest = h.undo_stack[0]
    nudged(d, "Left", 1)                                 # a new step pushes the oldest out
    second = h.undo_stack[0]
    assert second is not oldest
    nudged(d, "Left", 30)                                # the rest of the run pushes nothing out
    assert h.undo_stack[0] is second and len(h.undo_stack) == h.depth


# -- 3: Ctrl+ and Ctrl- zoom, Ctrl+0 goes back to 1x ------------------------------------------------
def view(d):
    v = d.app.editor.view
    return "50%" if v.half else v.k


def test_3_ctrl_plus_and_minus_zoom_a_whole_step_about_the_pointer_as_the_wheel_does():
    d = Driver().open_sample(4).move(200, 60)
    w = Driver().open_sample(4).move(200, 60).wheel(200, 60, -1, 3)
    d.key("Ctrl++", "Ctrl+=", "Ctrl+Shift++")           # with Shift, as + is typed on many keyboards
    v, wv = d.app.editor.view, w.app.editor.view
    assert (v.k, v.ox, v.oy) == (wv.k, wv.ox, wv.oy) == (4, 150, 45)    # the pixel under the pointer stays
    d.key("Ctrl+-")
    w.wheel(200, 60, 1)
    assert (v.k, v.ox, v.oy) == (wv.k, wv.ox, wv.oy)
    for _ in range(20):
        d.key("Ctrl++")
    assert v.k == 16


def test_3_without_the_pointer_over_the_slide_the_zoom_is_about_the_middle():
    d = Driver().open_sample(4)                          # no mouse event yet: no pointer
    d.key("Ctrl++")
    v = d.app.editor.view
    assert (v.k, v.ox, v.oy) == (2, 80, 45)
    d.move(10, 10).key("t").click(10, 10).type("HI")     # typing hides the pointer
    d.key("Ctrl++")
    assert (v.k, v.ox, v.oy) == (3, 107, 60)             # about the middle of the view, still
    assert d.app.editor.typing is not None               # and the typing goes on
    d.type("!")
    assert d.app.editor.typing.obj.text == "HI!"


def test_3_one_press_between_1x_and_the_50_percent_view_and_a_held_key_stops_at_1x():
    d = Driver().open_sample(4).move(160, 90)
    d.key("Ctrl+-")
    assert view(d) == "50%"                              # one press (the wheel takes two ticks)
    d.key("Ctrl+-")
    assert view(d) == "50%"                              # no further out
    d.key("Ctrl++")
    assert view(d) == 1                                  # one press back
    d.press("Ctrl++", repeats=3)                         # held from 1x: in, and on
    assert view(d) == 5
    d.let_go("+").press("Ctrl+-", repeats=10)            # held out: stops at 1x
    assert view(d) == 1
    d.let_go("-").key("Ctrl+-")                          # a fresh press goes on
    assert view(d) == "50%"
    d.press("Ctrl++", repeats=5)                         # held from 50%: to 1x, and stops there
    assert view(d) == 1
    d.let_go("+").press("Ctrl+-", repeats=2)             # held at 1x: the fresh press goes out, repeats do nothing
    assert view(d) == "50%"


def test_3_ctrl_0_goes_to_1x_with_the_whole_slide_from_any_zoom_and_from_50_percent():
    d = Driver().open_sample(4).move(300, 170)
    d.key("Ctrl++", "Ctrl++", "Ctrl++", "Ctrl+0")
    v = d.app.editor.view
    assert (v.k, v.ox, v.oy, v.half) == (1, 0, 0, False)
    d.key("Ctrl+-", "Ctrl+0")
    assert (v.k, v.ox, v.oy, v.half) == (1, 0, 0, False)


def test_3_the_zoom_keys_end_nothing_and_are_nothing_done_in_the_50_percent_view():
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen2")
    d.click(x, y).key("p")                               # drawing in a bitmap
    sk = d.app.editor.sketching
    d.key("Ctrl++", "Ctrl+-")
    assert d.app.editor.sketching is sk and d.session.tool == "pencil"
    d.key("Ctrl+-")                                      # to the 50% view and straight back
    assert view(d) == "50%" and d.app.editor.resume is None      # nothing done there
    d.key("Ctrl++")
    assert view(d) == 1 and d.session.tool == "pencil" and d.app.editor.sketching is not None


def test_3_the_step_to_50_percent_is_not_taken_in_the_middle_of_a_drag():
    d = Driver().open_sample(4)
    d.key("r").down(100, 100).move(120, 110)
    d.key("Ctrl+-")
    assert view(d) == 1
    d.key("Ctrl++")
    assert view(d) == 2                                  # a whole step is, as the wheel's
    d.up(120, 110)


def test_3_the_slides_help_and_the_keys_page_name_the_zoom_keys():
    from pixeldeck.editor import help as H
    assert ("Ctrl +/-", "zoom") in H.topic("region.slide")["keys"]
    assert ("Ctrl 0", "1x") in H.topic("region.slide")["keys"]
    page = H.topic("keys")["text"]
    assert "- Ctrl +/-: zoom in, out" in page and "- Ctrl 0: back to 1x" in page
    assert "Ctrl+=" not in page and "Ctrl =" not in page   # Ctrl+= works and is shown nowhere


# -- 11: the pointer hides when the mouse has been still 5 seconds, and on another slide ---------------
def test_11_after_5_seconds_still_the_pointer_is_hidden_and_rests_on_nothing():
    from pixeldeck.app.app import POINTER_IDLE_MS
    assert POINTER_IDLE_MS == 5000
    d = Driver().open_sample(4).at(1000).move(284, 40)  # on the star's top point: its strobe
    assert d.app.editor.hovered() is not None and d.app.next_wake() == 50
    d.at(5999)
    assert d.app.pointer_visible
    shown = d.frame()
    d.at(6000)                                           # no event: the tick alone hides it
    assert not d.app.pointer_visible and d.app.editor.hovered() is None
    hidden = d.frame()
    assert hidden != shown and d.app.frame_aim is None
    assert hidden == d.at(6100).frame()                  # no strobe: still, and asleep
    assert d.app.next_wake() is None
    d.move(284, 40)                                      # back at once, where it is
    assert d.app.pointer_visible and d.app.editor.hovered() is not None


def test_11_a_press_a_release_or_the_wheel_count_as_movement_and_a_held_button_keeps_it():
    d = Driver().open_sample(4).at(0).move(10, 170)
    d.at(4000).wheel(10, 170, -1).wheel(10, 170, 1)
    d.at(8999)
    assert d.app.pointer_visible                         # 5 s from the wheel
    d.at(9000)
    assert not d.app.pointer_visible
    d.key("r").down(100, 100).move(130, 120)             # a drag that pauses
    d.at(30000)
    assert d.app.pointer_visible and d.app.next_wake() != 30000 + 5000 - d.now
    d.up(130, 120)
    d.at(34999)
    assert d.app.pointer_visible
    d.at(35000)
    assert not d.app.pointer_visible


def test_11_another_slide_hides_it_at_once_by_the_keys_and_by_the_slide_list():
    d = Driver().open_sample(4).at(0).move(160, 90)
    d.key("PgDn")
    assert not d.app.pointer_visible and d.session.slide_no == 5
    d.move(160, 90).key("PgUp")
    assert not d.app.pointer_visible and d.session.slide_no == 4
    d.move(160, 90).key("Tab", "Down", "Enter")          # chosen in the slide list
    assert d.session.slide_no == 5 and not d.app.pointer_visible
    d.move(160, 90).key("Ctrl+m")                        # a slide added is no slide flipped to
    assert d.app.pointer_visible


def test_11_while_something_is_worked_by_pointing_it_stays():
    d = Driver().open_sample(4).at(0).move(160, 90)
    d.key("?")                                           # help's pointer
    d.at(20000)
    assert d.app.pointer_visible
    d.key("Esc")
    d.at(20001)
    assert not d.app.pointer_visible                     # (still since 0)


# -- 12: Ctrl+A selects all the pixels of the picture being edited -----------------------------------
def region_box(d):
    r = d.app.editor.tools["marquee"].region
    return r.box if r is not None else None


def test_12_with_the_pencil_in_a_bitmap_ctrl_a_selects_it_all_and_makes_select_pixels_the_tool():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("pen2")).key("u", "p")          # Select pixels last had its contiguous shape
    pen = d.app.editor.sketching
    assert d.session.tool == "pencil" and pen is not None
    steps = len(d.session.history.undo_stack)
    d.key("Ctrl+a")
    pic = d.session.working
    assert region_box(d) == pic.box() and d.session.tool == "marquee" and d.session.pixel_shape == "contiguous"
    assert d.app.editor.sketching is pen and d.session.selection == {pic.id}    # still drawn in, the object alone
    assert len(d.session.history.undo_stack) == steps + 1                         # one undo step
    d.key("Ctrl+z")
    assert region_box(d) is None


def test_12_with_select_pixels_it_is_all_of_it_also_when_some_is_selected_and_lifted_pixels_go_down_first():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("pen2")).key("q").drag((90, 150), (40, 136))
    pic = d.session.working
    d.key("Ctrl+a")
    assert region_box(d) == pic.box()                    # not inverted, as V would
    d.key("Ctrl+a")
    assert region_box(d) == pic.box()
    d.key("q").drag((90, 150), (40, 136)).key("Right")   # lifted and moved
    assert d.app.editor.lifted() is not None
    d.key("Ctrl+a")
    assert d.app.editor.lifted() is None and region_box(d) == d.session.working.box()


def test_12_in_a_gifs_frame_it_is_the_frame_showing_and_elsewhere_every_object_as_before():
    d = Driver().open_sample(6)
    d.click(*d.pixel_of("slime1")).key("Enter")          # its frames edited, with the Pencil
    ge = d.app.editor.gif_editing
    assert ge is not None and d.session.tool == "pencil"
    d.key("Ctrl+a")
    assert d.app.editor.gif_editing is ge and region_box(d) == d.session.working.box()
    assert d.session.tool == "marquee"
    d.key("Esc", "Esc", "Esc")                           # out: nothing chosen, the frames done, nothing selected
    d.key("Ctrl+a")
    assert d.session.selection == {o.id for o in d.session.slide.visible_objects()}
    d.key("r", "Esc", "Ctrl+a")                          # a shape tool: every object too
    assert d.session.selection == {o.id for o in d.session.slide.visible_objects()}


def test_12_select_alls_help_says_what_it_selects_where():
    from pixeldeck.editor import help as H
    text = H.topic("edit.select_all")["text"]
    assert "every object" in text and "all its pixels" in text and "characters" in text


# -- 10: the frame's time from the frame bar's clock and from `/` -------------------------------------
def slime_edited(d=None):
    d = d or Driver().open_sample(6)
    d.click(*d.pixel_of("slime2")).at(1200).key("Enter")
    return d


def test_10_the_clock_between_next_and_play_opens_the_frame_time_box_for_the_frame_showing():
    from pixeldeck.editor.gifedit import CLOCK_ICON, ICON_W, PARTS
    assert PARTS.index("time") == PARTS.index("next") + 1 == PARTS.index("play") - 1
    assert CLOCK_ICON == (".#####.", "#..#..#", "#..#..#", "#..##.#", "#.....#", "#.....#", ".#####.")
    d = slime_edited()
    ge = d.app.editor.gif_editing
    d.key(".")
    frame = ge.working.frame
    _box, parts = ge.bar()
    x, y, w, h = parts["time"]
    assert w == ICON_W
    d.move(x + w // 2, y + h // 2)
    assert d.app.editor.hint()[0] == ("/", "frame time")
    d.click(x + w // 2, y + h // 2)
    assert d.app.stack.top.title == f"FRAME {frame + 1} TIME, MS"
    d.key("Backspace", "Backspace", "Backspace").type("250").key("Enter")
    assert ge.gif().times()[frame] == 250 and ge.working.frame == frame


def test_10_slash_does_the_same_from_the_keys_and_the_menu_and_the_hint_name_it():
    d = slime_edited()
    ge = d.app.editor.gif_editing
    d.key(",", "/")
    assert d.app.stack.top.title == f"FRAME {ge.working.frame + 1} TIME, MS"
    d.key("Esc")
    assert ("/", "time") in d.app.editor.hint()
    d.key("Alt+o", "i", "e")
    row = next(i for i in d.app.stack.top.levels[-1].items if i and i.plain == "Frame time...")
    assert row.key == "/"


def test_10_the_wider_bar_still_fits_beside_a_gif_at_the_screens_edge():
    from pixeldeck.pixels.surface import W
    d = Driver().open_sample(6)
    x, y = d.pixel_of("slime2")
    d.drag((x, y), (x + 400, y))                         # as far right as it goes
    d.key("Enter")
    box, parts = d.app.editor.gif_editing.bar()
    assert box[0] >= 1 and box[0] + box[2] <= W - 1
    assert parts["onion"][0] + parts["onion"][2] <= box[0] + box[2] - 1


# -- 7: Hold is a frame number ------------------------------------------------------------------------
def slime2(d):
    return d.session.slide.find(d.ids("slime2")[0])


def test_7_the_playback_boxs_hold_row_steps_through_off_and_every_frame_shown_at_once():
    from pixeldeck.doc.render import render_slide
    d = Driver().open_sample(6)
    d.click(*d.pixel_of("slime2")).at(1200)
    d.key("Alt+o", "i", "p", "h")
    box = d.app.stack.top
    assert box.options("hold") == [0, 1, 2, 3, 4]
    d.key("Right", "Right", "Right")
    assert slime2(d).hold == 3 and slime2(d).frame_at(1200) == 2 and slime2(d).frame_at(99999) == 2
    assert not slime2(d).animates() and render_slide is not None            # it stands still on it
    d.key("Right", "Right")                              # past the last frame: round to Off
    assert slime2(d).hold == 0 and slime2(d).animates()
    d.key("Left", "Enter")                               # Left from Off: the last frame; kept
    kept = d.session.deck.slides[6].find(d.ids("slime2")[0])
    assert kept.hold == 4 and kept.held() == 3
    d.key("Ctrl+z")
    assert d.session.deck.slides[6].find(d.ids("slime2")[0]).hold == 0


def test_7_the_box_on_several_gifs_offers_only_the_frames_every_one_has_and_clicks_work():
    from dataclasses import replace
    from pixeldeck.editor.pickers.playback import PlaybackBox
    d = Driver().open_sample(6)
    s = d.session
    two = s.current.find(d.ids("slime1")[0])
    two = two.with_frames(two.frames().cels[:2], two.frames().times[:2])
    s.commit_slide(s.current.replace_obj(two))
    s.select({d.ids("slime1")[0], d.ids("slime2")[0]})
    d.key("Alt+o", "i", "p")
    box = d.app.stack.top
    assert isinstance(box, PlaybackBox) and box.options("hold") == [0, 1, 2]
    d.app.frame()
    x, y, w, h = box.cells[("hold", "next")]
    d.click(x + w // 2, y + h // 2).click(x + w // 2, y + h // 2)
    assert box.values["hold"] == 2
    x, y, w, h = box.cells[("hold", 0)]
    d.click(x + 1, y + 1)
    assert box.values["hold"] == 0
    x, y, w, h = box.cells[("hold", "frame")]
    d.click(x + 1, y + 1)
    assert box.values["hold"] == 1 and replace(two, hold=0) is not None


def test_7_hold_on_this_frame_in_the_frames_menu_with_its_check_mark_and_the_lists_mark():
    from pixeldeck.editor.dialogs.slides import FrameList
    d = Driver().open_sample(6)
    d.click(*d.pixel_of("slime2")).at(1200).key("Enter", ".")
    ge = d.app.editor.gif_editing
    n = ge.working.frame
    d.key("Alt+o", "i", "e", "h")
    row = next(i for i in d.app.stack.top.levels[-1].items if i and i.plain == "Hold on this frame")
    assert ge.gif().hold == n + 1 and row.check
    d.key("Alt", ".")                                    # another frame: no check mark there
    assert not d.app.editor.frames.holding()
    d.key(",")
    assert d.app.editor.frames.holding()
    d.app.editor.frames.open_list()
    lst = d.app.stack.top
    assert isinstance(lst, FrameList)
    d.app.frame()
    d.key("Esc", "Alt+o", "i", "e", "h", "Alt")          # chosen again on the held frame: it plays again
    assert ge.gif().hold == 0


def test_7_the_hold_follows_its_frame_as_frames_are_added_removed_and_moved():
    d = Driver().open_sample(6)
    d.click(*d.pixel_of("slime2")).at(1200).key("Enter")
    ge = d.app.editor.gif_editing
    ge.go(2)
    ge.toggle_hold()
    held = ge.gif().images()[2].data
    assert ge.gif().hold == 3
    ge.add(0)                                            # a frame before it
    assert ge.gif().hold == 4 and ge.gif().images()[3].data == held
    ge.remove(0)                                         # one before it goes
    assert ge.gif().hold == 3 and ge.gif().images()[2].data == held
    ge.move(1, 2)                                        # it moves later
    assert ge.gif().hold == 4 and ge.gif().images()[3].data == held
    ge.move(1, 2)                                        # the one before it moves past it
    assert ge.gif().hold == 3
    ge.remove(2)                                         # it goes: the GIF plays again
    assert ge.gif().hold == 0


def test_7_old_decks_hold_frame_1_and_an_older_program_reads_a_new_deck_as_frame_1():
    import json
    import zipfile
    import io
    from dataclasses import replace
    from pixeldeck.doc import pdeck
    from devtools.driver import sample_deck
    deck, tags = sample_deck()
    oid = tags[6]["slime2"][0]
    data = pdeck.dumps(deck.with_slide(6, deck.slides[6].replace_obj(deck.slides[6].find(oid).with_hold(3))))
    raw = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("deck.json"))
    gifs = {o["id"]: o for o in raw["slides"][6]["objects"] if o["type"] == "gif"}
    assert gifs[oid]["hold"] == 3 and raw["format"] == pdeck.FORMAT            # the old field, a number now
    assert bool(gifs[oid]["hold"]) is True                           # what an older program makes of it
    assert pdeck.loads(data).slides[6].find(oid).hold == 3
    for old, want in ((True, 1), (False, 0)):                        # an older deck's yes and no
        raw["slides"][6]["objects"] = [dict(o, hold=old) if o.get("id") == oid else o
                                       for o in raw["slides"][6]["objects"]]
        z = zipfile.ZipFile(io.BytesIO(data))
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as w:
            for name in z.namelist():
                w.writestr(name, json.dumps(raw) if name == "deck.json" else z.read(name))
        got = pdeck.loads(out.getvalue()).slides[6].find(oid)
        assert got.hold == want and (got.held() == 0 if want else got.held() is None)
    assert replace(deck.slides[6].find(oid), hold=99).held() == 3    # past its frames: its last


def test_7_the_slides_as_pictures_and_the_web_page_show_the_held_frame():
    from pixeldeck.doc.render import render_slide
    from pixeldeck.present import web
    d = Driver().open_sample(6)
    s = d.session
    g = s.current.find(d.ids("slime2")[0])
    s.commit_slide(s.current.replace_obj(g.with_hold(3)))
    pictures = list(d.app.editor.files.slide_pictures(1))
    assert pictures[6] == render_slide(s.slide, 0).to_bytes()
    assert pictures[6] != render_slide(s.slide.replace_obj(g.with_hold(0)), 0).to_bytes()   # not its first frame
    assert pictures[6] == render_slide(s.slide.replace_obj(g.with_hold(0)).replace_obj(g.with_hold(3)), 0).to_bytes()
    held = sum("times" in layer for layer in web.slide_layers(s.slide))
    playing = sum("times" in layer for layer in web.slide_layers(s.slide.replace_obj(g.with_hold(0))))
    assert held == playing - 1                           # on the page it is a still picture, of that frame
    frames, _times, _loop = s.slide.find(g.id).played()
    assert len(frames) == 1 and frames[0].data == g.images()[2].data      # Export GIF: that frame alone


# -- 16: the space between a text's lines, set per text in slide pixels ------------------------------
def test_16_no_font_puts_space_between_lines_of_its_own():
    import gzip
    import json
    import os
    from pixeldeck.pixels import font as fonts
    for info in fonts.infos():
        assert not hasattr(fonts.font(info.key), "line_gap") and not hasattr(info, "line_gap")
        with gzip.open(os.path.join(fonts.DATA, info.key + ".json.gz"), "rt", encoding="utf-8") as fp:
            assert "line_gap" not in json.load(fp), info.key


def test_16_lines_are_a_cell_apart_and_the_gap_is_slide_pixels_at_every_scale():
    from pixeldeck.doc.objects import Text
    one = Text(10, 20, "Hg", "console8", 2, 3)
    three = Text(10, 20, "Hg\nHg\nHg", "console8", 2, 3)
    assert one.size()[1] == 8 * 3 and three.size()[1] == 3 * 8 * 3 and three.line_step() == 8 * 3
    low = max(y for _x, y in three.plain_points() if y < 20 + 8 * 3)        # the first line's lowest row
    high = min(y for _x, y in three.plain_points() if y >= 20 + 8 * 3)      # the second line's highest
    assert high - low == 1                                # by default the letters rest on the next line's
    spaced = Text(10, 20, "Hg\nHg\nHg", "console8", 2, 3, line_gap=5)
    assert spaced.size()[1] == 3 * 8 * 3 + 2 * 5 and spaced.line_step() == 8 * 3 + 5      # never scaled
    assert spaced.box()[3] == three.box()[3] + 2 * 5 and spaced.box()[:2] == three.box()[:2]
    assert sorted(spaced.plain_points()) == sorted((x, y + 5 * ((y - 20) // 24)) for x, y in three.plain_points())


def test_16_the_gap_is_minus_8_to_32_and_a_line_never_starts_above_the_one_before():
    from pixeldeck.doc.objects import Text
    assert Text(0, 0, "a", "lcd", line_gap=100).line_gap == 32 and Text(0, 0, "a", "lcd", line_gap=-50).line_gap == -8
    tight = Text(0, 0, "Hg\nHg", "nano", line_gap=-8)    # a 6-row cell: lines one row apart, not reversed
    assert tight.gap() == -5 and tight.line_step() == 1 and tight.line_top(1) == 1
    over = Text(0, 0, "Hg\nHg", "console16", line_gap=-4)
    assert over.size()[1] == 2 * 16 - 4


def test_16_hard_smooth_and_rotated_texts_all_keep_the_gap():
    from dataclasses import replace
    from pixeldeck.doc.objects import Text
    for t in (Text(10, 20, "Ab\ncd", "lcd", 1.5, 1.5), Text(10, 20, "Ab\ncd", "lcd", 2, 2, smooth=True),
              Text(10, 20, "Ab\ncd", "lcd", 1, 1, angle=30), Text(10, 20, "Ab\ncd", "lcd", 2, 2, smooth=True, angle=30)):
        far = replace(t, line_gap=12)
        assert far.box()[3] > t.box()[3] + 6, t           # the lines are further apart, every way it is drawn
        assert far.points()


def test_16_the_interface_keeps_its_rows_and_a_texts_top_left_stays():
    from pixeldeck.doc.objects import Text
    from pixeldeck.pixels import font as fonts
    ui = fonts.font("calculator")
    assert ui.measure("A\nB") == (ui.line_width("A"), 16)              # menus, boxes, help: a cell apart
    t = Text(40, 50, "AB\nCD", "calculator", line_gap=6)
    assert t.box()[:2] == Text(40, 50, "AB", "calculator").box()[:2]   # it grows downward only


def test_16_typing_and_clicking_follow_the_gap_which_belongs_to_the_line_above():
    from pixeldeck.editor import marks
    d = Driver().open_sample(4)
    d.session.font, d.session.sx, d.session.sy, d.session.line_gap = "console8", 1, 2, 3
    d.key("t").click(100, 100).type("AB").key("Enter").type("CD")
    t = d.app.editor.typing.obj
    assert t.line_gap == 3                                # a new text takes the last one set
    assert marks.caret_place(t, 3) == (t.x, t.y + 19)    # 8 x 2, and 3
    assert marks.caret_at(t, t.x + 1, t.y + 18) == 0      # the gap belongs to the line above
    assert marks.caret_at(t, t.x + 1, t.y + 19) == 3
    d.click(t.x + 9, t.y + 21)                           # a click on the second line's D
    assert d.app.editor.typing.caret == 4


def test_16_the_gap_is_kept_in_the_file_only_when_it_is_set():
    import json
    import zipfile
    import io
    from pixeldeck.doc import pdeck
    from pixeldeck.doc.objects import Text
    from pixeldeck.doc.deck import Deck, Slide
    deck = Deck((Slide((Text(1, 2, "a\nb", "lcd", id=1), Text(1, 30, "a\nb", "lcd", id=2, line_gap=-3))),))
    data = pdeck.dumps(deck)
    texts = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("deck.json"))["slides"][0]["objects"]
    assert "line_gap" not in texts[0] and texts[1]["line_gap"] == -3
    assert pdeck.loads(data).slides[0].objects[1].line_gap == -3


# -- 6: a GIF's canvas grows with what is drawn past its edge ----------------------------------------
def test_6_with_tiled_on_a_stroke_wraps_and_the_gif_does_not_grow():
    d = slime_edited()
    d.key("Alt+t", "e")                                  # Tools > Tiled
    assert d.session.tiled
    bx, by, bw, bh = d.app.editor.view.box(d.app.editor.gif_editing.working.box())
    d.drag((bx - 6, by + 3), (bx + bw + 6, by + 3))
    assert d.session.deck.slides[6].find(d.ids("slime2")[0]).source_size() == (16, 16)


def test_6_a_clear_color_only_clears_and_pixels_put_down_past_the_edge_grow_it():
    from pixeldeck.doc.style import NO_COLOR
    d = slime_edited()
    ge = d.app.editor.gif_editing
    bx, by, bw, bh = d.app.editor.view.box(ge.working.box())
    d.session.style = d.session.style.with_(ink=NO_COLOR)
    d.drag((bx - 6, by + 3), (bx + bw + 6, by + 3))      # see-through: clears what is there, grows nothing
    assert ge.working.source_size() == (16, 16)
    d.key("q").drag((bx + 5, by + 9), (bx + 10, by + 12))   # some of its body chosen, dragged past the edge
    d.drag((bx + 7, by + 10), (bx - 10, by + 10))
    d.key("Enter")
    g = d.session.deck.slides[6].find(d.ids("slime2")[0])
    assert g.source_size()[0] > 16 and g.frame_count() == 4


def test_6_a_stroke_previewed_copies_only_the_frame_drawn_in():
    """The cost: the other frames get the new canvas once, when the stroke
    is kept, not at every move of the mouse."""
    from pixeldeck.doc.objects import frame as frame_mod
    d = slime_edited()
    bx, by, bw, bh = d.app.editor.view.box(d.app.editor.gif_editing.working.box())
    calls = []
    real = frame_mod.GifFrame._recanvased
    frame_mod.GifFrame._recanvased = lambda self, *a: calls.append(1) or real(self, *a)
    try:
        d.down(bx - 6, by + 3)
        for x in range(bx - 6, bx + bw + 6):
            d.move(x, by + 3)
        assert calls == []                               # while it is drawn
        d.up(bx + bw + 6, by + 3)
        assert 1 <= len(calls) <= 3                      # and once it is kept
    finally:
        frame_mod.GifFrame._recanvased = real


# -- 14: objects copied in one Pixel Deck paste as objects in another ---------------------------------
def two_sessions():
    """Two headless programs and one system clipboard: what the first puts
    there, the second finds."""
    a, b = Driver().open_sample(4), Driver().open_sample(1)

    def carry():
        b.platform.clipboard_png, b.platform.clipboard_text = a.platform.clipboard_png, a.platform.clipboard_text
    return a, b, carry


def test_14_copied_objects_paste_as_objects_in_another_session_with_new_ids_where_they_were():
    a, b, carry = two_sessions()
    a.click(*a.pixel_of("star")).click(*a.pixel_of("arrow"), shift=True).click(*a.pixel_of("title"), shift=True)
    copied = a.session.selected()
    a.key("Ctrl+c")
    carry()
    n = len(b.session.slide.objects)
    taken = {o.id for o in b.session.slide.objects}
    b.key("Ctrl+v")
    new = b.session.slide.objects[n:]
    assert [type(o).__name__ for o in new] == [type(o).__name__ for o in copied]       # text stays text ...
    assert [o.box() for o in new] == [o.box() for o in copied]                         # where they were
    assert not {o.id for o in new} & taken and b.session.selection == {o.id for o in new}
    assert [o.moved(0, 0).with_id(0) for o in new] == [o.with_id(0) for o in copied]  # the same objects


def test_14_gifs_keep_their_frames_and_groups_stay_groups_and_paste_here_is_at_the_pointer():
    a, b, carry = two_sessions()
    a.key("PgDn", "PgDn")                                # slide 7: GIFs
    a.click(*a.pixel_of("slime1")).click(*a.pixel_of("slime2"), shift=True).key("Ctrl+g", "Ctrl+x")
    assert not any(o.members() for o in a.session.slide.objects)                      # cut
    carry()
    b.right_click(200, 120).open_at("Paste here")
    pasted = b.session.selected()[0]
    assert pasted.members() is not None and [m.frame_count() for m in pasted.members()] == [4, 4]
    assert pasted.box()[:2] == (200, 120)


def test_14_every_other_program_gets_the_picture_and_reads_the_png_as_ever():
    import io
    a, _b, _carry = two_sessions()
    a.click(*a.pixel_of("star")).key("Ctrl+c")
    data = a.platform.clipboard_png
    assert png.chunk(data, b"pdOB") is not None
    a.key("Ctrl+b")                                      # Copy as bitmap: a plain picture on purpose
    assert png.chunk(a.platform.clipboard_png, b"pdOB") is None
    pil = pytest.importorskip("PIL.Image")               # the rest needs a stock reader: Pillow, optional
    pic = pil.open(io.BytesIO(data))
    pic.load()                                           # a stock reader passes the chunk over
    plain = png.read(data)
    assert pic.size == (plain.w, plain.h) and pic.convert("RGBA").tobytes() == plain.data


def test_14_a_damaged_or_unknown_chunk_pastes_the_picture_and_never_fails():
    import struct
    import zlib
    from pixeldeck.doc import pdeck
    from pixeldeck.pixels import png
    a, b, carry = two_sessions()
    a.click(*a.pixel_of("star")).key("Ctrl+c")
    good = a.platform.clipboard_png
    i = good.index(b"pdOB")
    damaged = good[:i + 20] + bytes([good[i + 20] ^ 0xFF]) + good[i + 21:]          # its CRC no longer matches
    import io
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(pdeck.objects_dumps([a.session.selected()[0]])))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as w:
        for name in z.namelist():
            body = z.read(name)
            w.writestr(name, body.replace(b'"format": %d' % pdeck.FORMAT, b'"format": 99') if name == "deck.json" else body)
    newer = out.getvalue()
    chunk = struct.pack(">I", len(newer)) + b"pdOB" + newer + struct.pack(">I", zlib.crc32(b"pdOB" + newer))
    iend = good.index(b"IEND") - 4
    unknown_format = good[:i - 4] + chunk + good[iend:]
    for data in (damaged, unknown_format, good[:i - 4] + good[iend:]):
        b.platform.clipboard_png = data
        n = len(b.session.slide.objects)
        b.key("Ctrl+v")
        got = b.session.slide.objects[n:]
        assert len(got) == 1 and type(got[0]).__name__ == "Bitmap"                 # the picture, as before
        assert got[0].image().data == png.read(good).data
    assert pdeck.CLIP_LIMIT == 64 << 20


def test_14_within_one_session_nothing_changes_and_pasting_into_a_picture_takes_the_picture():
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("star")).key("Ctrl+c")
    n = len(d.session.slide.objects)
    d.key("Ctrl+v")
    assert type(d.session.slide.objects[n]).__name__ == "Polygon"
    d.click(*d.pixel_of("pen2")).key("p", "Ctrl+v")      # into a bitmap drawn in: lifted pixels
    assert d.app.editor.lifted() is not None


# -- 4: drawing with the keyboard ---------------------------------------------------------------------
def pencil_in_pen2(d=None):
    d = d or Driver().open_sample(4)
    d.click(*d.pixel_of("pen2")).key("p")
    return d


def test_4_arrows_move_the_pointer_one_slide_pixel_never_the_bitmap_and_count_as_movement():
    d = pencil_in_pen2().at(100).move(60, 140)
    pen = d.obj("pen2").box()
    sk = d.app.editor.sketching
    d.at(4000).key("Right", "Right", "Up")
    assert d.app.pointer_pos == (62, 139) and d.obj("pen2").box() == pen and d.app.editor.sketching is sk
    assert d.app.pointer_visible and d.app.pointer_moved_at == 4000            # the 5 seconds start again
    d.at(8999)
    assert d.app.pointer_visible


def test_4_semicolon_held_while_the_arrows_are_pressed_is_one_stroke_and_one_undo_step():
    d = pencil_in_pen2().move(60, 130)
    steps = len(d.session.history.undo_stack)
    d.press(";", repeats=4)                              # held: its repeats press nothing more
    d.key("Right", "Right", "Right")
    d.let_go(";")
    assert len(d.session.history.undo_stack) == steps + 1
    pic = d.session.working
    ink = tuple(d.session.style.ink)
    for x in range(60, 64):
        o = 4 * ((130 - pic.y) * pic.src_w + (x - pic.x))
        assert tuple(pic.rgba[o:o + 4]) == ink
    d.key("Down", "Down", ";")                           # a tap is a dot
    assert len(d.session.history.undo_stack) == steps + 2


def test_4_apostrophe_is_the_right_button_and_shift_and_ctrl_work_as_with_the_mouse():
    from pixeldeck.doc.style import NO_COLOR
    d = pencil_in_pen2().move(60, 130)
    d.key(";")
    pic = d.session.working
    o = 4 * ((130 - pic.y) * pic.src_w + (60 - pic.x))
    assert pic.rgba[o + 3] == 255
    d.key("'")                                           # the background color: see-through, it erases
    pic = d.session.working
    assert tuple(d.session.bg_ink) == tuple(NO_COLOR) and pic.rgba[o + 3] == 0
    d.key(";", "Right", "Right", "Right", "Right")
    d.app.handle(__import__("pixeldeck.pixels.events", fromlist=["Key"]).Key(":", frozenset({"shift"})))
    d.let_go(":")                                        # Shift: a straight line from the last stroke
    pic = d.session.working
    assert all(pic.rgba[4 * ((130 - pic.y) * pic.src_w + (x - pic.x)) + 3] == 255 for x in range(60, 65))
    d.move(20, 20)                                       # Ctrl with the key: the color under the pointer
    under = tuple(__import__("pixeldeck.doc.render", fromlist=["render_slide"]).render_slide(d.session.slide).get(20, 20))
    d.app.handle(__import__("pixeldeck.pixels.events", fromlist=["Key"]).Key(";", frozenset({"ctrl"})))
    d.let_go(";")
    assert tuple(d.session.style.ink)[:3] == under


def test_4_zoomed_in_the_view_scrolls_along_and_shift_arrows_still_pan():
    d = pencil_in_pen2()
    d.wheel(80, 150, -1, 3)                              # 4x
    v = d.app.editor.view
    ox = v.ox
    d.move(*v.pt(v.ox + 79, 150))                        # the last slide pixel shown across
    d.key("Right")
    assert v.ox == ox + 1 and d.app.pointer_pos == v.pt(ox + 80, 150)
    d.key("Shift+Left")
    assert v.ox < ox                                     # Shift+arrows: the view, as ever


def test_4_floodfill_floods_from_the_keys_and_select_pixels_keeps_its_arrows():
    d = pencil_in_pen2().move(30, 145)
    d.key("f", ";")
    assert len(d.session.history.undo_stack) >= 1 and d.session.tool == "fill"
    d.key("q").drag((90, 150), (40, 136)).key("Right")   # Select pixels: its arrows move the pixels chosen
    assert d.app.editor.lifted() is not None


def test_4_the_keys_page_and_the_help_name_the_arrows_and_the_button_keys():
    from pixeldeck.editor import help as H
    page = H.topic("keys")["text"]
    section = page[page.index("PENCIL AND FLOODFILL"):page.index("SELECT PIXELS")]
    assert "- Arrows: move the pointer 1 pixel" in section and "- ; ': the left and right buttons" in section
    assert "; and '" in H.topic("tool.pencil")["text"] and "; and '" in H.topic("tool.fill")["text"]
