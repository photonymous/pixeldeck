"""Tools > Select pixels: its five shapes (Marquee, Lasso, Brush, By color contiguous
and anywhere), Shift adding and Ctrl taking away, and what is done with the
pixels chosen (copy, clear, fill, lift, rotate), always within the one picture
edited in place: a bitmap or a GIF's frame, the same way."""

from dataclasses import replace

import pytest

from pixeldeck.doc.objects import Bitmap
from pixeldeck.edit import folds
from pixeldeck.editor import menus
from pixeldeck.pixels.region import Region
from pixeldeck.pixels.surface import Image
from pixeldeck.ui.widgets import HELP

from devtools.driver import DECKS, Driver
from tests.golden.scenarios import landscape

RED, BLUE, CLEAR = b"\xff\x00\x00\xff", b"\x00\x00\xff\xff", bytes(4)
AT = (40, 40)


def with_picture(rows=None) -> Driver:
    """A new deck with one selected bitmap at AT: by default 8x8, its left
    half red and its right half blue, but for one red pixel at (6, 2)."""
    rows = rows or ["rrrrbbbb", "rrrrbbbb", "rrrrbbrb", "rrrrbbbb",
                    "rrrrbbbb", "rrrrbbbb", "rrrrbbbb", "rrrrbbbb"]
    px = {"r": RED, "b": BLUE, ".": CLEAR}
    img = Image(len(rows[0]), len(rows), b"".join(px[ch] for row in rows for ch in row))
    d = Driver()
    s = d.session
    bmp = Bitmap.from_image(img, *AT, s.new_id())
    s.commit_slide(s.current.add(bmp), {bmp.id})
    return d


def picture(d):
    return d.session.slide.find(d.session.selected()[0].id)


def pixel(d, x, y):
    """The bitmap's own pixel at slide pixel (x, y)."""
    return picture(d).pixels_in((x, y, 1, 1)).data


def region(d):
    return d.app.editor.marquee_region()


def test_its_keys_choose_the_tool_and_the_shape_and_keep_what_is_chosen():
    d = with_picture()
    d.key("q").drag((41, 41), (43, 43))
    assert d.session.tool == "marquee" and d.session.pixel_shape == "marquee"
    first = region(d)
    for key, shape in (("o", "lasso"), ("b", "brush"), ("u", "contiguous"), ("a", "anywhere"), ("q", "marquee")):
        d.key(key)
        assert (d.session.tool, d.session.pixel_shape) == ("marquee", shape)
        assert region(d) == first                                 # still there, to add to or take from
    d.key("s").key("u")
    assert region(d) is None                                      # another tool let it go


def test_the_tools_menu_holds_select_objects_and_select_pixels_with_its_shapes():
    assert menus.BAR_NAMES[4] == "Tools" and menus.bar_letter("Tools") == "T"
    d = with_picture().key("Alt+t")                               # (gray with no bitmap selected)
    names = [i.name for i in menus.bar_menu_items(d.app.editor, "Tools") if i]
    assert names[:2] == ["tool.select", "tool.marquee"]
    assert menus.SUBMENUS["pixels"] == ["pixels.marquee", "pixels.lasso", "pixels.brush", "pixels.contiguous",
                                        "pixels.anywhere", None, "pixels.invert", "pixels.fill",
                                        "pixels.crop"]
    d.open_at("Select pixels").point_at("By color, anywhere").key("Enter")
    assert (d.session.tool, d.session.pixel_shape) == ("marquee", "anywhere")


def test_by_color_contiguous_takes_the_touching_area_and_anywhere_every_pixel_of_the_color():
    d = with_picture()
    d.key("u").click(41, 41)
    assert len(list(region(d).points())) == 32 and not region(d).has(46, 42)
    d.key("a").click(41, 41)                                      # a click inside chooses again
    assert len(list(region(d).points())) == 33 and region(d).has(46, 42)
    assert d.app.editor.lifted() is None


def test_by_color_a_drag_inside_moves_the_pixels_and_off_the_picture_nothing_is_chosen():
    d = with_picture()
    d.key("u").drag((41, 41), (41, 43))
    assert d.app.editor.lifted() is None                          # no region yet: the press chose it
    d.drag((41, 41), (41, 44))
    assert d.app.editor.lifted() is not None and region(d).box == (40, 43, 4, 8)
    d.key("Enter", "Esc").click(200, 100)                         # the black slide round the picture
    assert region(d) is None and d.session.tool == "marquee"      # never the slide; the bitmap stays at hand


def test_del_clears_only_the_pixels_chosen():
    d = with_picture()
    d.key("a").click(41, 41).key("Del")
    assert pixel(d, 41, 41) == CLEAR and pixel(d, 46, 42) == CLEAR and pixel(d, 45, 42) == BLUE


def crop_to_selection(d):
    return d.key("Alt+t").open_at("Select pixels").point_at("Crop to selection").key("Enter")


def test_crop_to_selection_shrinks_the_canvas_to_the_selections_bounding_box_in_one_undo_step_on_every_frame():
    d = with_picture()
    d.key("q").drag((42, 41), (45, 44))
    before = len(d.session.history.undo_stack)
    crop_to_selection(d)
    p = picture(d)
    assert p.box() == (42, 41, 4, 4) and (p.src_w, p.src_h) == (4, 4)
    assert pixel(d, 42, 41) == RED and pixel(d, 43, 44) == RED and pixel(d, 44, 41) == BLUE and pixel(d, 45, 44) == BLUE
    assert len(d.session.history.undo_stack) == before + 1
    assert region(d).box == (42, 41, 4, 4)                       # still selected: now the entire picture
    assert not menus.fits(d.app.editor, "pixels.crop")
    d.key("Ctrl+z")
    assert picture(d).box() == (40, 40, 8, 8)
    d = with_picture()                                            # an irregular selection: its bounding box
    d.key("a").click(46, 42)                                      # every red pixel: the left half, and one more
    crop_to_selection(d)
    assert picture(d).box() == (40, 40, 7, 8) and pixel(d, 46, 42) == RED
    d = Driver().open_sample(6).click_on("slime2").key("Enter", "q")      # a GIF: every frame alike
    ed = d.app.editor
    w = d.session.working
    x, y, bw, bh = w.box()
    d.drag(ed.view.box((x + 2, y + 3, 1, 1))[:2], ed.view.box((x + bw - 3, y + bh - 2, 1, 1))[:2])
    shown = w.whole_gif()
    crop_to_selection(d)
    g = d.session.deck.slides[6].find(w.id)
    assert ed.gif_editing is not None and g.frame_count() == shown.frame_count()
    for old, new in zip(shown.images(), g.images()):
        assert (new.w, new.h) == (bw - 4, bh - 4) and new == old.cut(2, 3, bw - 4, bh - 4)
    gx, gy, gw, gh = shown.box()
    k = gw // bw                                                  # the GIF is shown enlarged: it stays so
    assert g.box() == (gx + 2 * k, gy + 3 * k, (bw - 4) * k, (bh - 4) * k)


def test_crop_to_selection_is_gray_with_nothing_or_the_entire_picture_selected_and_shift_c_then_does_what_c_does():
    d = with_picture().key("q")
    assert not menus.fits(d.app.editor, "pixels.crop")
    d.key("v")                                                    # the entire picture
    assert not menus.fits(d.app.editor, "pixels.crop")
    d.drag((42, 41), (45, 44))
    assert menus.fits(d.app.editor, "pixels.crop")
    d.key("p")                                                    # only Select pixels crops
    assert not menus.fits(d.app.editor, "pixels.crop")
    d = with_picture()
    d.key("q").drag((42, 41), (45, 44)).key("Shift+c")
    assert picture(d).box() == (42, 41, 4, 4) and d.app.stack.top is d.app.editor
    d.key("Shift+c")                                              # the entire picture is selected now
    assert d.app.stack.top is not d.app.editor                    # the FILL WITH COLOR chooser, as C opens


def test_shift_adds_and_ctrl_takes_away_with_any_shape():
    d = with_picture()
    d.key("q").drag((40, 40), (41, 41))
    d.key("u").down(45, 45, shift=True).up(45, 45)                # Shift+click adds the blue area
    assert region(d).has(40, 40) and region(d).has(47, 47) and not region(d).has(43, 43)
    d.key("q").down(46, 40, ctrl=True).move(47, 47, ctrl=True).up(47, 47)
    assert not region(d).has(47, 47) and region(d).has(45, 45) and region(d).has(40, 40)


def test_the_right_button_takes_away_with_every_shape_as_ctrl_does():
    d = with_picture()
    d.key("q").drag((40, 40), (47, 47))                           # the whole picture
    d.down(46, 40, 3).move(47, 47).up(47, 47, 3)                  # Marquee: two columns away
    assert not region(d).has(47, 47) and region(d).has(45, 45)
    assert d.app.editor.lifted() is None                          # it started inside: nothing lifted
    d.key("o").down(40, 46, 3)                                    # Lasso: the bottom two rows away
    for p in ((45, 46), (45, 47)):
        d.move(*p)
    d.up(40, 47, 3)
    assert not region(d).has(42, 47) and region(d).has(42, 45)
    d.key("b").click(40, 40, 3)                                   # Brush: one pixel away
    assert not region(d).has(40, 40) and region(d).has(41, 40)
    d.key("a").right_click(41, 41)                                # By color, anywhere: every red away
    assert not region(d).has(41, 41) and not region(d).has(46, 42) and region(d).has(44, 44)
    d.key("u").right_click(44, 44)                                # By color, contiguous: the blue area away
    assert region(d) is None
    assert not isinstance(d.app.stack.top, menus.ContextMenu)       # and never a right-click menu


def test_the_right_button_keeps_to_its_own_gesture_and_takes_nothing_from_nothing():
    d = with_picture()
    d.key("q").right_click(42, 42)
    assert region(d) is None and not isinstance(d.app.stack.top, menus.ContextMenu)
    d.down(40, 40).move(43, 43).down(45, 45, 3).up(45, 45, 3)     # a right press mid-drag is ignored
    d.move(44, 44).up(44, 44)
    assert region(d).box == (40, 40, 5, 5)


@pytest.mark.parametrize("key", ["q", "p", "f"])
def test_with_alt_held_a_right_click_on_the_bars_row_opens_no_menu_and_ends_nothing(key):
    d = with_picture().key(key)
    tool, selection, deck = d.session.tool, d.session.selection, d.session.deck
    d.hold("Alt").down(200, 5, 3).up(200, 5, 3).release("Alt")
    assert not isinstance(d.app.stack.top, menus.ContextMenu)
    assert (d.session.tool, d.session.selection, d.session.deck) == (tool, selection, deck)
    assert d.app.editor.sketching is not None


def copies_the_entire_picture(d, obj):
    """Select pixels in the selected picture `obj`, then Ctrl+C with no
    pixels selected: the clipboard holds `obj` as it is kept. Pasted with
    the Select tool, the copy equals `obj`, and Ctrl+S saves the deck."""
    d.key("q", "Ctrl+c")
    assert d.app.editor.sketching is not None and d.session.clipboard == (obj,)
    d.key("Esc", "Esc", "s", "Ctrl+v")
    pasted = d.session.slide.objects[-1]
    assert pasted.id != obj.id and replace(pasted, id=obj.id, x=obj.x, y=obj.y) == obj
    d.key("Ctrl+s")
    assert d.top_name == "Editor" and not d.session.modified


def test_the_lasso_chooses_what_it_encloses_and_ctrl_c_copies_only_that_or_with_none_the_entire_picture():
    d = with_picture()
    d.key("o").down(40, 40)
    for p in ((47, 40), (40, 47)):
        d.move(*p)
    d.up(40, 47)
    r = region(d)
    assert r.has(40, 40) and r.has(41, 45) and not r.has(47, 47)
    d.key("Ctrl+c")
    copied = d.session.clipboard[0]
    assert (copied.x, copied.y) == r.box[:2]
    img = copied.image()
    assert img.pixel(0, 0) == (255, 0, 0, 255) and img.pixel(img.w - 1, img.h - 1)[3] == 0
    d = Driver(dirs=[DECKS]).open_sample(6)                     # no pixels selected in a GIF
    d.click_on("slime2")
    copies_the_entire_picture(d, d.obj("slime2"))
    d = Driver(dirs=[DECKS]).open_sample(4)                     # nor in a stretched, rotated bitmap
    img = Image(8, 6, bytes((30 * x, 40 * y, 90, 255)[i] for y in range(6) for x in range(8) for i in range(4)))
    bm = replace(Bitmap.from_image(img, 140, 80, d.session.new_id()), w=24, h=12, angle=30)
    d.session.commit_slide(d.session.slide.add(bm), {bm.id})
    copies_the_entire_picture(d, bm)


def test_the_brush_paints_pixels_in_from_a_single_one_and_ctrl_takes_them_away():
    d = with_picture()
    d.key("b").click(42, 42)
    assert sorted(region(d).points()) == [(42, 42)]               # a click: the one pixel under the 1x1 tip
    d.drag((43, 42), (45, 42))                                    # from beside it: paints on, lifts nothing
    assert d.app.editor.lifted() is None
    assert sorted(region(d).points()) == [(x, 42) for x in range(42, 46)]
    d.key("+", "+").click(41, 45)                                 # a 3x3 tip, added again
    assert region(d).has(40, 44) and region(d).has(42, 46) and region(d).has(44, 42)
    d.down(42, 42, ctrl=True).move(44, 42, ctrl=True).up(44, 42)  # Ctrl takes away, 3 across
    assert not region(d).has(43, 42) and not region(d).has(45, 41) and region(d).has(40, 44)
    d.key("Ctrl+z")
    assert region(d).has(43, 42)                                  # one stroke, one undo step


def test_the_brush_tip_is_its_own_and_stays_on_the_picture():
    d = with_picture()
    d.key("b", "+")
    ed = d.app.editor
    d.click(43, 43)                                               # 2x2: the pixel pointed at, and those
    assert region(d).box == (42, 42, 2, 2) and ed.tool.status(ed) == "BRUSH 2x2 2x2"    # above and left of it
    d.key("Esc", "+", "+")
    assert (d.session.brush_tip, d.session.tip) == (3, 0)
    assert ed.tool.status(ed) == "BRUSH 5x5" and ed.tip_now() == 3
    assert ed.pointer(100, 100) == "brush"
    d.click(40, 40)                                               # the picture's corner: cut to it
    assert region(d).box == (40, 40, 3, 3)
    assert ed.tool.status(ed) == "BRUSH 5x5 3x3"
    d.key("Esc")
    assert region(d) is None
    d.key("p")
    assert ed.tip_now() == 0                                      # the Pencil's is still its own


def test_lifted_pixels_of_any_shape_leave_a_hole_of_their_shape_and_rotate_with_it():
    d = with_picture()
    d.key("u").click(45, 45)                                      # the blue area, round the red pixel
    d.drag((45, 45), (45, 55))
    assert d.app.editor.lifted() is not None
    assert region(d).has(45, 55) and not region(d).has(46, 52)    # the red pixel's place, moved too
    d.key("Enter")
    assert pixel(d, 46, 42) == RED and pixel(d, 45, 41) == CLEAR  # only blue went
    assert pixel(d, 45, 52) == BLUE and pixel(d, 46, 52) == CLEAR  # the bitmap grew to hold it
    d2 = with_picture(["rr..", "r...", "....", "...."])
    d2.key("u").click(40, 40).key("Ctrl+r")                       # an L rotated a quarter
    assert sorted(region(d2).points()) == sorted(Region.of_points({(40, 40), (41, 40), (41, 41)}).points())


def test_ctrl_shift_drag_moves_any_region_alone_and_the_pointer_shows_add_and_take():
    d = with_picture()
    d.key("a").click(41, 41)
    before = region(d)
    d.down(41, 41, shift=True, ctrl=True).move(41, 43, shift=True, ctrl=True).up(41, 43)
    assert region(d) == before.moved(0, 2).clipped((40, 40, 8, 8)) and d.app.editor.lifted() is None
    assert not region(d).has(40, 48)                              # cut to the picture where it went past
    ed = d.app.editor
    d.move(100, 100, shift=True)
    assert ed.pointer(100, 100) == "cross_add"
    d.move(100, 100, ctrl=True)
    assert ed.pointer(100, 100) == "cross_take"


@pytest.mark.commit
def test_the_readout_names_the_shape():
    d = with_picture()
    d.key("o")
    assert d.app.editor.tool.status(d.app.editor) == "LASSO"
    d.key("u").click(41, 41)
    assert d.app.editor.tool.status(d.app.editor) == "COLOR 4x8"
    d.key("a").click(41, 41)
    assert d.app.editor.tool.status(d.app.editor) == "COLOR ANYWHERE 7x8"


# -- gathering colors by dragging, the picture's own pixels, and switching shapes ----------------------
def drag_held(d, a, b, **mods):
    """A drag with the modifiers held from the press on."""
    return d.down(*a, **mods).move(*b, **mods).up(*b)


def test_a_drag_gathers_every_color_it_passes_over():
    d = with_picture(["rrbbbb", "rrbbbb", "rrbbbb"])
    d.key("u").drag((40, 41), (43, 41))                           # across red into blue
    assert sorted(region(d).points()) == sorted((x, y) for x in range(40, 46) for y in range(40, 43))
    assert d.app.editor.tool.status(d.app.editor) == "COLOR 2 COLORS 6x3"


def test_a_new_drag_off_the_selection_starts_over_shift_adds_and_ctrl_takes_away():
    d = with_picture(["rrbb", "rrbb", "rrbb"])
    d.key("u").click(40, 40)                                      # red
    d.drag((42, 40), (43, 40))                                    # off the selection: blue alone
    assert region(d).has(42, 40) and not region(d).has(40, 40)
    drag_held(d, (40, 40), (41, 40), shift=True)                  # Shift: red added
    assert region(d).has(40, 40) and region(d).has(42, 40)
    drag_held(d, (42, 41), (43, 41), ctrl=True)                   # Ctrl: blue taken away
    assert region(d).has(40, 40) and not region(d).has(42, 40)


def test_colors_are_read_from_the_pictures_own_pixels_and_see_through_is_one():
    d = with_picture(["r.", "rr"])                                # one see-through pixel, showing black
    d.key("u").click(41, 40)
    assert list(region(d).points()) == [(41, 40)]                 # it alone: never the slide's black round it
    d.key("Esc").key("q").drag((30, 30), (60, 60))                # a rectangle round the whole bitmap
    assert region(d).box == (40, 40, 2, 2)                        # cut to the bitmap


def test_only_the_selected_pixels_themselves_count_as_inside():
    d = with_picture(["r.r", "...", "r.r"])
    d.key("a").click(40, 40)                                      # the four red corners
    d.drag((41, 41), (41, 45))                                    # between them: gathers, does not move
    assert d.app.editor.lifted() is None and region(d).has(41, 41) and not region(d).has(40, 40)


def test_switching_between_contiguous_and_anywhere_gathers_again_the_other_way():
    d = with_picture()                                            # red half, and one lone red pixel
    d.key("u").click(41, 41)
    assert not region(d).has(46, 42)
    d.key("a")
    assert region(d).has(46, 42) and len(list(region(d).points())) == 33
    d.key("u")
    assert not region(d).has(46, 42)
    d.key("q")
    drag_held(d, (46, 46), (47, 47), shift=True)                  # a rectangle added: not all by color now
    before = region(d)
    d.key("a")
    assert region(d) == before                                    # nothing to gather again


# -- the picture at hand ---------------------------------------------------------------------------
def test_it_needs_a_bitmap_gif_or_photo_selected_as_fill_does():
    d = Driver().open_sample(4)
    assert not d.session.selected()
    assert not menus.fits(d.app.editor, "tool.marquee") and not menus.fits(d.app.editor, "pixels.contiguous")
    d.key("u")
    assert d.session.tool == "select"


def test_a_selection_started_on_another_bitmap_works_in_that_one_so_del_clears_at_once():
    d = Driver().open_sample(4).click_on("pen0")
    x, y = d.pixel_of("pen2")
    d.key("u").click(x, y)                                      # by color, on the coral stroke
    assert [o.id for o in d.session.selected()] == d.ids("pen2")
    assert d.app.editor.sketching.id == d.ids("pen2")[0]        # edited in place at once
    assert d.app.editor.status.hint() == [("Ctrl+Shift+drag", "move outline"), ("C", "color"), HELP]
    d.key("Del")
    assert d.app.stack.top is d.app.editor                      # no message: cleared
    assert d.obj("pen2").image().pixel(x - d.obj("pen2").x, y - d.obj("pen2").y)[3] == 0
    d.key("Ctrl+z")
    assert d.obj("pen2").image().pixel(x - d.obj("pen2").x, y - d.obj("pen2").y)[3] == 255


def test_a_selection_started_elsewhere_or_added_to_leaves_what_is_selected():
    d = Driver().open_sample(4).click_on("pen2")
    held = d.session.selection
    d.key("q").drag((200, 20), (230, 40))                       # on the circle: no bitmap there
    assert d.session.selection == held
    x, y = d.pixel_of("pen0")
    d.down(x, y, shift=True).move(x + 4, y + 4).up(x + 4, y + 4)  # Shift adds: the bitmap at hand stays
    assert d.session.selection == held
    bx, by, bw, bh = d.obj("pen2").box()
    d.drag((bx + 1, by + 1), (bx + 6, by + 6))                  # inside its box, on a see-through pixel
    assert d.session.selection == held


def test_with_a_photo_it_asks_to_convert_it_first_as_the_pencil_does():
    d = Driver().open_sample(4)
    d.app.editor.files.import_photo(landscape())
    d.key("6", "Enter")                                         # kept, and still selected
    assert d.session.selected()[0].KIND == "PHOTO"
    d.key("q")
    assert d.app.stack.top.title == "CONVERT TO BITMAP?"
    d.key("k")                                                  # Keep photo: nothing changed, Select again
    assert d.session.selected()[0].KIND == "PHOTO" and d.session.tool == "select"
    d.key("q", "c")                                             # Convert: a bitmap to select pixels in
    d.drag((100, 60), (120, 80)).key("Del")
    pic = d.session.selected()[0]
    assert pic.KIND == "BITMAP" and pic.image().pixel(105 - pic.x, 65 - pic.y)[3] == 0


@pytest.mark.commit                 # 40 ms or more, run on its own: it dithers a photo and fills a region
def test_undo_back_past_the_convert_makes_it_a_photo_again_with_select_on():
    d = Driver().open_sample(4)
    d.app.editor.files.import_photo(landscape())
    d.key("6", "Enter")
    d.key("q", "c", "u")                                        # Convert, then By color contiguous
    d.drag((100, 60), (120, 80)).key("a", "Del")                # By color anywhere, deleted
    d.key("Ctrl+z")                                             # the pixels back
    assert d.session.selected()[0].KIND == "BITMAP"
    d.key("Ctrl+z", "Ctrl+z")                                   # what was selected: as U took it, then nothing
    assert d.session.selected()[0].KIND == "BITMAP" and region(d) is None
    d.key("Ctrl+z")                                             # a photo again: nothing to select pixels in
    assert d.session.selected()[0].KIND == "PHOTO" and d.session.tool == "select"
    assert d.top_name == "Editor"
    d.key("Ctrl+y", "Ctrl+y")                                   # a bitmap again, with the pixels deleted
    assert d.session.selected()[0].KIND == "BITMAP"


def test_the_readout_is_about_the_selected_pixels_while_there_are_some():
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen2")
    d.click(x, y).key("u").click(x, y)
    assert d.app.editor.status.text() == "COLOR 135x17"             # not BITMAP 135x17
    d.key("Esc")
    assert d.app.editor.status.text().startswith("EDITING BITMAP")


def test_in_hand_with_nothing_chosen_the_hint_says_what_shift_and_ctrl_do():
    d = Driver().open_sample(4).click_on("pen2")
    for key in "qoua":
        d.key(key)
        assert d.app.editor.status.hint() == [("Shift", "add"), ("Ctrl/Rt.clk.", "remove"), HELP]


def test_the_readout_moved_by_the_hint_line_goes_home_while_a_menu_is_open():
    d = Driver().open_sample(4).click_on("pen2").key("q")
    ed = d.app.editor
    assert ed.status.corner()[0] == "ne"                          # the hint line has the bottom row
    d.key("Alt+t")
    assert ed.status.corner()[0] == "se"                          # no hint under the menu: home again
    d.key("Esc", "Esc")
    assert ed.status.corner()[0] == "ne"


def test_selected_pixels_go_when_another_slide_is_shown():
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen2")
    d.click(x, y).key("u").click(x, y)
    assert d.app.editor.marquee() is not None and len(d.session.history.undo_stack) == 1
    d.key("PgDn")
    assert d.app.editor.marquee() is None and d.session.tool == "select"   # no picture at hand there
    assert d.session.pixels is None and not d.session.history.undo_stack   # and no step to bring them back


# -- C fills them, the same in a bitmap and in a GIF's frame ----------------------------------------
GREEN = b"\x00\xff\x00\xff"


def in_hand(how: str) -> Driver:
    """The picture with Select pixels in hand: as a bitmap, or edited as a
    GIF's frame (Edit frames, a bitmap being a GIF of one frame)."""
    d = with_picture()
    if how == "frame":
        d.key("Alt+o", "i", "e", "m")
        assert d.app.editor.gif_editing is not None
    return d.key("a")


def fill(d, hexcode="00FF00"):
    return d.key("c", "#").type(hexcode).key("Enter", "Enter")


@pytest.mark.parametrize("how", ["bitmap", "frame"])
def test_c_fills_the_selected_pixels_as_one_step_shown_as_the_color_is_chosen(how):
    d = in_hand(how).click(41, 41)                                # every red pixel, the lone one too
    before = d.session.deck
    d.key("c", "#").type("00FF00").key("Enter")
    assert d.app.stack.top.title == "FILL WITH COLOR"
    assert pixel(d, 46, 42) == GREEN and d.session.deck is before   # shown while choosing, not kept yet
    d.key("Enter")
    assert pixel(d, 41, 41) == GREEN and pixel(d, 46, 42) == GREEN and pixel(d, 45, 42) == BLUE
    assert region(d) is not None and d.session.tool == "marquee"  # still chosen, to fill again
    d.key("Ctrl+z")
    assert pixel(d, 41, 41) == RED and pixel(d, 46, 42) == RED
    assert region(d) is not None                                  # undo keeps what is chosen, in both


@pytest.mark.parametrize("how", ["bitmap", "frame"])
def test_esc_in_the_fill_chooser_leaves_the_pixels_as_they_were(how):
    d = in_hand(how).click(41, 41)
    before = d.session.deck
    d.key("c")
    assert not d.app.stack.top.keeps                         # no Keep open check box
    d.key("#").type("00FF00").key("Enter", "Esc")
    assert pixel(d, 41, 41) == RED and d.session.deck is before


def test_c_without_pixels_chosen_opens_the_drawing_colors():
    from pixeldeck.editor.pickers.color import ColorPicker
    d = in_hand("bitmap").key("c")
    assert isinstance(d.app.stack.top, ColorPicker) and d.app.stack.top.form == "pair"
    assert not menus.fits(d.app.editor, "pixels.fill")


def test_a_stretched_bitmap_is_shown_upright_and_filled_in_its_own_pixels():
    d = with_picture()
    s = d.session
    big = replace(picture(d), w=16, h=16)                         # twice its own size on the slide
    s.commit_slide(s.current.replace_obj(big), {big.id})
    d.key("a")
    shown = picture(d)
    assert (shown.w, shown.h, shown.x, shown.y) == (8, 8, 44, 44)  # pixel for pixel, round its middle
    fill(d.click(45, 45))
    kept = s.deck.slides[0].find(big.id)
    assert (kept.w, kept.h) == (16, 16) and kept.image().pixel(1, 1) == (0, 255, 0, 255)


def test_ctrl_v_with_select_pixels_in_a_bitmap_lands_in_it_as_lifted_pixels():
    d = in_hand("bitmap")
    d.key("q").drag((40, 40), (41, 41)).key("Ctrl+c", "Ctrl+v")
    count = len(d.session.slide.objects)
    assert d.app.editor.lifted() is not None and count == 1       # no new object: pixels in the bitmap
    d.key("Right", "Right", "Right", "Right", "Enter")
    assert pixel(d, 44, 40) == RED and len(d.session.slide.objects) == 1


@pytest.mark.parametrize("tool", ["p", "f"])
def test_ctrl_v_with_the_pencil_or_fill_in_a_bitmap_lands_in_it_and_select_pixels_takes_over(tool):
    d = with_picture()
    d.key("q").drag((40, 40), (41, 41)).key("Ctrl+c", tool, "Ctrl+v")
    assert d.session.tool == "marquee" and d.app.editor.lifted() is not None
    assert len(d.session.slide.objects) == 1                      # no new object: pixels in the bitmap
    d.key("Right", "Right", "Right", "Right", "Enter")
    assert pixel(d, 44, 40) == RED and len(d.session.slide.objects) == 1


def test_ctrl_v_with_nothing_selected_still_makes_a_new_bitmap():
    d = with_picture()
    d.key("q").drag((40, 40), (41, 41)).key("Ctrl+c", "p", "Esc", "Esc", "Ctrl+v")   # what is chosen, the bitmap
    assert len(d.session.slide.objects) == 2 and d.app.editor.lifted() is None


# -- the Pencil and Floodfill draw only in the pixels chosen ---------------------------------------
GREEN = b"\x00\xff\x00\xff"


def test_the_pencil_draws_only_in_the_pixels_chosen_and_esc_lets_them_go():
    d = with_picture()
    d.session.style = d.session.style.with_(ink=(0, 255, 0, 255))
    d.key("q").drag((41, 41), (44, 44)).key("p")
    ed = d.app.editor
    assert d.session.tool == "pencil" and ed.drawing_clip().box == (41, 41, 4, 4)   # kept, to draw in
    assert ed.tool.gesture_hints(ed) == [[("Esc", "deselect"), HELP]]
    d.drag((41, 42), (46, 42))
    assert [pixel(d, x, 42) for x in (41, 44, 45, 46)] == [GREEN, GREEN, BLUE, RED]
    d.key("Esc")
    assert ed.drawing_clip() is None and d.session.tool == "pencil"
    d.key("Ctrl+z")
    assert ed.drawing_clip().box == (41, 41, 4, 4)               # dropping it is an undo step too
    d.key("Esc").drag((41, 46), (46, 46))
    assert pixel(d, 46, 46) == GREEN                              # anywhere again


def test_floodfill_stays_in_the_pixels_chosen_and_switching_back_keeps_them():
    d = with_picture()
    d.session.style = d.session.style.with_(ink=(0, 255, 0, 255))
    d.key("b").drag((41, 41), (41, 44)).key("f").click(41, 41)  # a brushed column, flooded
    assert [pixel(d, 41, y) for y in (40, 41, 44, 45)] == [RED, GREEN, GREEN, RED]
    assert pixel(d, 42, 42) == RED                                # the red around it: past the edge
    d.click(46, 46)
    assert pixel(d, 46, 46) == BLUE                               # outside what is chosen: nothing
    d.key("q")
    assert region(d).box == (41, 41, 1, 4)
    d.key("s")
    assert d.app.editor.pixels.region is None           # another tool lets it go


def test_the_steps_that_only_changed_what_is_chosen_end_with_the_drawing_whatever_tool_was_in_hand():
    d = with_picture()
    d.key("q").drag((41, 41), (44, 44)).key("p").key("Esc")      # chosen, then let go with the Pencil
    assert d.session.history.holds_pixels()                       # Ctrl+Z would bring it back
    d.key("s")                                                    # out of the picture
    assert not d.session.history.holds_pixels() and d.session.pixels is None
    d.key("Ctrl+z")
    assert not d.session.slide.objects                            # the step before it: the picture itself


# -- the levels: Esc steps out one at a time, Enter goes back in with the tool that drew last ------
@pytest.mark.parametrize("how", ["bitmap", "frame"])
def test_esc_steps_out_a_level_at_a_time_and_enter_goes_back_in_with_the_same_tool(how):
    d = in_hand(how).key("b").click(41, 41)                       # pixels chosen, with the Brush
    ed = d.app.editor
    d.key("Esc")
    assert region(d) is None and ed.sketching is not None and d.session.pixel_shape == "brush"
    d.key("Esc")                                                  # out to the object: still selected
    assert ed.sketching is None and d.session.tool == "select" and len(d.session.selection) == 1
    d.key("Enter")                                                # back in: the Brush again
    assert ed.sketching is not None and (d.session.tool, d.session.pixel_shape) == ("marquee", "brush")
    d.key("Esc", "Esc")
    assert not d.session.selection


def test_a_gif_steps_out_and_back_in_as_a_bitmap_does():
    d = Driver().open_sample(6)                                   # slide 7: the slimes
    d.click_on("slime2").key("Enter")                   # its frames edited, with the Pencil
    ed = d.app.editor
    assert ed.gif_editing is not None and d.session.tool == "pencil"
    d.key("f", "Esc")                                             # Floodfill, then out to the GIF
    assert ed.gif_editing is None and d.session.tool == "select" and len(d.session.selection) == 1
    d.key("Enter")
    assert ed.gif_editing is not None and d.session.tool == "fill"


def test_esc_in_the_middle_of_a_drag_with_select_pixels_stops_only_the_drag():
    d = with_picture()
    d.key("q").drag((41, 41), (43, 43))                           # pixels chosen
    d.drag((44, 44), (46, 46), release=False)                     # a second drag, the mouse still down
    d.key("Esc")
    ed = d.app.editor
    assert d.session.tool == "marquee" and ed.sketching is not None and not ed.tool.busy
    assert region(d).box == (41, 41, 3, 3) and d.session.selection
    d.up(46, 46)                                                  # letting go then changes nothing
    assert region(d).box == (41, 41, 3, 3)
    d.key("Esc")                                                  # and Esc again goes one level out
    assert region(d) is None and ed.sketching is not None
    d.drag((41, 41), (43, 43)).drag((43, 43), (39, 46), release=False)      # a corner dragged, by its ants
    assert region(d).box != (41, 41, 3, 3)
    d.key("Esc").up(39, 46)
    assert region(d).box == (41, 41, 3, 3)                        # back where it was
    d.drag((46, 46), (47, 47), release=False).key("Esc").up(47, 47)         # a new marquee
    assert region(d).box == (41, 41, 3, 3)
    d.drag((42, 42), (45, 45), release=False).key("Esc").up(45, 45)         # the pixels dragged
    assert region(d).box == (41, 41, 3, 3) and ed.lifted() is None and pixel(d, 41, 41) == RED


def test_esc_in_the_middle_of_a_stroke_takes_the_stroke_back_and_the_bitmap_stays_drawn_in():
    d = with_picture()
    d.key("p").drag((41, 42), (43, 42))                           # a first stroke, kept
    kept = d.session.deck
    d.drag((41, 44), (43, 44), release=False)
    d.key("Esc")
    ed = d.app.editor
    assert d.session.tool == "pencil" and ed.sketching is not None and not ed.tool.busy
    assert d.session.deck is kept and pixel(d, 42, 44) == RED     # the stroke gone, the first one kept
    assert d.session.selection
    d.up(43, 44)
    assert d.session.deck is kept and pixel(d, 42, 44) == RED
    d.key("Esc")                                                  # and Esc again steps out
    assert ed.sketching is None and d.session.selection


@pytest.mark.parametrize("key", ["p", "f"])
def test_esc_while_the_mirror_line_is_dragged_puts_it_back_and_only_that(key):
    d = mirror_on(with_picture()).key(key)
    ed = d.app.editor
    d.down(43, 40).move(45, 40).key("Esc")
    assert folds.at(picture(d))[0] == 88 and d.session.tool == {"p": "pencil", "f": "fill"}[key]
    assert ed.sketching is not None and not ed.tool.busy


def test_the_pencil_dragging_a_wall_tells_the_hint_line_where_its_tag_is():
    d = with_picture().key("p")
    ed = d.app.editor
    d.down(40, 44).move(36, 44)                                   # the left wall, dragged
    assert ed.tool.walls == "w" and ed.tool.measure_box(ed) is not None


def test_esc_from_typing_leaves_the_text_selected_with_the_select_tool():
    d = Driver().key("t").click(30, 30).type("Hi").key("Esc")
    assert d.app.editor.typing is None and d.session.tool == "select" and len(d.session.selection) == 1
    assert d.session.selected()[0].text == "Hi"
    assert d.app.editor.next_props() == frozenset()               # the Object menu is about that text
    d.key("Enter")
    assert d.app.editor.typing is not None                        # back in, typing
    d.key("Esc", "Esc")
    assert d.session.selection == set()                           # a second Esc clears the selection


# -- what is selected is undone and redone, the same in a bitmap and in a GIF's frame ----------------
def steps(d):
    h = d.session.history
    return len(h.undo_stack), len(h.redo_stack)


def gathered(d):
    """How the by-color shapes gathered what is selected, if they did."""
    mq = d.app.editor.pixels
    return (mq.recipe, mq.contiguous) if mq.recipe is not None else None


@pytest.mark.parametrize("how", ["bitmap", "frame"])
def test_every_finished_gesture_is_one_undo_step_and_the_picture_is_not_touched(how):
    d = in_hand(how)
    deck, (undos, _) = d.session.deck, steps(d)
    seen = [region(d)]
    d.key("q").drag((40, 40), (41, 41))                           # a rectangle
    seen.append(region(d))
    d.key("u").down(45, 45, shift=True).up(45, 45)                # Shift adds the blue area
    seen.append(region(d))
    d.key("q").down(46, 40, ctrl=True).move(47, 47, ctrl=True).up(47, 47)   # Ctrl takes two columns away
    seen.append(region(d))
    d.down(40, 40, shift=True, ctrl=True).move(42, 42, shift=True, ctrl=True).up(42, 42)   # moved alone
    seen.append(region(d))
    d.key("Esc")                                                  # dropped
    seen.append(region(d))
    assert seen[0] is None and seen[5] is None and len(set(seen[1:5])) == 4
    assert steps(d) == (undos + 5, 0) and d.session.deck is deck
    for was in reversed(seen[:5]):
        d.key("Ctrl+z")
        assert region(d) == was and d.session.tool == "marquee"
    assert steps(d) == (undos, 5)
    for was in seen[1:]:
        d.key("Ctrl+y")
        assert region(d) == was
    assert steps(d) == (undos + 5, 0) and d.session.deck is deck


def test_selecting_pixels_does_not_make_the_deck_unsaved():
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen2")
    d.click(x, y).key("u").click(x, y)
    assert region(d) is not None and steps(d) == (1, 0) and not d.session.modified
    d.key("Ctrl+z")
    assert region(d) is None and not d.session.modified


def test_by_color_each_click_that_adds_a_color_is_a_step_and_a_drag_over_many_is_one():
    d = in_hand("bitmap").click(41, 41)                           # every red pixel
    undos = steps(d)[0]
    d.down(45, 45, shift=True).up(45, 45)                         # and every blue one
    assert d.app.editor.status.text() == "COLOR ANYWHERE 2 COLORS 8x8" and steps(d) == (undos + 1, 0)
    d.key("Ctrl+z")                                               # the stray color taken back
    assert len(list(region(d).points())) == 33 and d.app.editor.status.text() == "COLOR ANYWHERE 7x8"
    d.key("Ctrl+y")
    assert d.app.editor.status.text() == "COLOR ANYWHERE 2 COLORS 8x8"
    d.key("Esc").drag((41, 45), (46, 45))                         # both colors in one drag: one step
    assert d.app.editor.status.text() == "COLOR ANYWHERE 2 COLORS 8x8" and steps(d) == (undos + 3, 0)
    d.key("Ctrl+z")
    assert region(d) is None


def test_undo_brings_back_how_the_colors_were_gathered_so_u_and_a_still_gather_again():
    d = in_hand("bitmap").key("u").click(41, 41)                  # the red area that touches
    touching, undos = region(d), steps(d)[0]
    d.key("a")                                                    # gathered again: the lone red pixel too
    everywhere = region(d)
    assert everywhere.has(46, 42) and steps(d) == (undos + 1, 0)
    d.key("Ctrl+z")
    assert region(d) == touching and gathered(d)[1] is True
    assert d.session.pixel_shape == "anywhere"                    # undo leaves the shape in hand
    d.key("u")
    assert region(d) == touching and steps(d) == (undos, 1)       # as it was gathered already: no step
    d.key("a")
    assert region(d) == everywhere and steps(d) == (undos + 1, 0)
    d.key("Ctrl+z", "a")                                          # A in hand, what U gathered: A gathers again
    assert region(d) == everywhere
    d.key("a")
    assert steps(d) == (undos + 1, 0)                             # and once more changes nothing


@pytest.mark.parametrize("how", ["bitmap", "frame"])
def test_moved_pixels_and_what_was_selected_go_back_together_in_one_step(how):
    d = in_hand(how).key("u").click(41, 41)
    before, how_gathered, undos = region(d), gathered(d), steps(d)[0]
    d.drag((41, 41), (41, 44))                                    # lifted and moved three pixels down
    assert d.app.editor.lifted() is not None and steps(d) == (undos, 0)    # not a step while lifted
    d.key("Enter")
    after = region(d)
    assert after.box == (40, 43, 4, 8) and pixel(d, 41, 41) == CLEAR and steps(d) == (undos + 1, 0)
    d.key("Ctrl+z")                                               # one step: the pixels and the region
    assert pixel(d, 41, 41) == RED and region(d) == before and gathered(d) == how_gathered
    d.key("Ctrl+y")
    assert pixel(d, 41, 41) == CLEAR and region(d) == after and gathered(d) is None


def test_putting_lifted_pixels_back_is_no_step_and_keeps_how_they_were_gathered():
    d = in_hand("bitmap").key("u").click(41, 41)
    before, how_gathered, count = region(d), gathered(d), steps(d)
    d.drag((41, 41), (41, 44)).key("Esc")
    assert (region(d), gathered(d), steps(d)) == (before, how_gathered, count)
    d.drag((41, 41), (41, 44)).key("Ctrl+z")                      # Ctrl+Z puts them back too
    assert (region(d), gathered(d), steps(d)) == (before, how_gathered, count)
    assert d.app.editor.lifted() is None and pixel(d, 41, 41) == RED


def test_cleared_pixels_come_back_with_what_was_selected_as_it_was_gathered():
    d = in_hand("bitmap").key("u").click(41, 41)
    how_gathered = gathered(d)
    d.key("Del")
    assert gathered(d) is None                                    # cleared: no longer what was gathered
    d.key("Ctrl+z")
    assert pixel(d, 41, 41) == RED and gathered(d) == how_gathered
    d.key("a")
    assert region(d).has(46, 42)                                  # so A gathers again


def test_a_paste_taken_away_with_esc_drops_what_was_selected_and_undo_brings_it_back():
    d = in_hand("bitmap").key("q").drag((40, 40), (41, 41))
    before = region(d)
    d.key("Ctrl+c", "Ctrl+v", "Esc")
    assert region(d) is None
    d.key("Ctrl+z")
    assert region(d) == before
    d.key("Ctrl+v", "Right", "Enter")                             # pasted and put down: one step
    assert region(d).box == (41, 40, 2, 2)
    d.key("Ctrl+z")
    assert region(d) == before and pixel(d, 42, 40) == RED


def test_a_new_gesture_after_undo_leaves_nothing_to_redo():
    d = in_hand("bitmap").key("q").drag((40, 40), (41, 41)).drag((44, 44), (46, 46))
    d.key("Ctrl+z")
    assert region(d).box == (40, 40, 2, 2) and steps(d)[1] == 1
    d.drag((42, 42), (43, 43))
    assert steps(d)[1] == 0


@pytest.mark.parametrize("leave", ["l", "s"])
def test_put_away_the_tool_forgets_the_steps_that_only_changed_what_was_selected(leave):
    d = in_hand("bitmap")
    deck, count = d.session.deck, steps(d)
    d.key("q").drag((40, 40), (41, 41)).key("Del")                # a region, and its pixels cleared
    d.drag((44, 44), (46, 46)).key("Ctrl+z")                      # another, taken back: a step to redo
    assert steps(d) == (count[0] + 2, 1)
    d.key(leave)                                                  # the Line tool, the Select tool
    assert d.session.tool != "marquee" and d.session.pixels is None
    assert steps(d) == (count[0] + 1, 0)                          # the cleared pixels alone
    assert all(e.pixels is None and not e.pixels_only for e in d.session.history.undo_stack)
    d.key("Ctrl+z")
    assert d.session.deck == deck                                 # undo is about the deck again


def test_esc_in_the_one_to_one_view_drops_what_is_chosen_then_steps_out_keeping_the_strokes():
    d = with_picture()
    s = d.session
    big = replace(picture(d), w=16, h=16)
    s.commit_slide(s.current.replace_obj(big), {big.id})
    kept, count = s.deck.slides[0].find(big.id), steps(d)
    d.key("a").click(45, 45).key("Del")                           # one stroke: the red pixels cleared
    d.down(49, 49, shift=True).up(49, 49).key("Ctrl+z")           # a selection step, and taken back
    d.key("Esc")                                                  # the region goes
    assert region(d) is None and d.app.editor.sketching.one_to_one
    d.key("Esc")                                                  # out to the object, the stroke kept
    assert d.app.editor.sketching is None and s.selection == {big.id} and d.session.tool == "select"
    assert s.deck.slides[0].find(big.id) != kept
    d.key("Ctrl+z")
    assert s.deck.slides[0].find(big.id) == kept


@pytest.mark.parametrize("how", ["bitmap", "frame"])
def test_v_inverts_what_is_chosen_within_the_picture_as_one_step(how):
    d = in_hand(how)
    d.key("v")
    assert region(d) == Region.rect((40, 40, 8, 8))               # nothing chosen: the whole picture
    d.key("Esc").key("u").click(41, 41)                           # the red area, not the lone red pixel
    undos = steps(d)[0]
    d.key("v")
    assert region(d).has(46, 42) and region(d).has(47, 47) and not region(d).has(41, 41)
    assert region(d).box == (44, 40, 4, 8)                        # never past the picture
    assert gathered(d) is None and steps(d) == (undos + 1, 0)
    assert d.session.tool == "marquee" and (how == "bitmap" or d.app.editor.gif_editing is not None)
    d.key("Ctrl+z")
    assert not region(d).has(46, 42) and region(d).has(41, 41)
    d.key("Ctrl+y", "v", "v")                                     # twice is back where it was
    assert region(d).has(46, 42) and not region(d).has(41, 41)


def test_v_with_all_of_it_chosen_leaves_nothing_and_lifted_pixels_go_down_first():
    d = in_hand("bitmap").key("v", "v")
    assert region(d) is None
    d.key("u").click(41, 41).drag((41, 41), (41, 44))
    assert d.app.editor.lifted() is not None
    d.key("v")
    assert d.app.editor.lifted() is None and pixel(d, 41, 41) == CLEAR   # put down where they were moved
    assert region(d).has(41, 41) and not region(d).has(41, 44)


def test_v_moves_the_outline_onto_the_new_outermost_pixels_closed_at_the_holes_corners_zoomed_in():
    d = with_picture()
    d.key("q").drag((42, 42), (45, 45))
    inner = Region.rect((42, 42, 4, 4))
    assert region(d) == inner
    d.key("v")
    hole = region(d)
    at_1x = set(hole.edge(1, 0, 0))
    assert (42, 42) not in at_1x and (41, 43) in at_1x and (46, 43) in at_1x   # just outside the old outline
    assert (40, 40) in at_1x and (47, 47) in at_1x                           # and the picture's own edge
    assert (41, 41) not in at_1x                                             # 1x stays one pixel thin
    k = 4
    zoomed = set(hole.edge(k, 40, 40))
    corner = ((41 - 40) * k + k - 1, (41 - 40) * k + k - 1)                  # inward corner of (41, 41)
    assert corner in zoomed
    # Every canvas pixel of the hole's outline touches two others side by side: no break.
    ring = {(x, y) for x, y in zoomed if k <= x < 7 * k and k <= y < 7 * k}
    assert all(sum((x + dx, y + dy) in ring for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))) == 2
               for x, y in ring)


def test_a_rotated_outline_zoomed_in_never_breaks_at_a_step():
    from pixeldeck.editor.outline import RotatedOutline, Walls
    from pixeldeck.editor.view import View
    v = View()
    v.k = 4
    px = set(RotatedOutline(v, Walls((20, 20, 14, 8), 20, 27.0, 24.0)).pixels)
    assert all(sum((x + dx, y + dy) in px for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))) >= 2
               for x, y in px)


def test_v_is_gray_without_select_pixels_in_hand():
    d = with_picture()
    assert not menus.fits(d.app.editor, "pixels.invert")
    d.key("v")
    assert d.session.tool == "select" and region(d) is None


@pytest.mark.parametrize("how", ["bitmap", "frame"])
def test_the_menu_bar_keeps_what_is_chosen_so_its_commands_act_on_it(how):
    d = in_hand(how).click(41, 41)                                # every red pixel
    chosen = region(d)
    d.key("Alt+t")
    assert region(d) == chosen and menus.fits(d.app.editor, "pixels.invert")
    d.key("x", "i")                                               # Select pixels > Invert selection
    assert region(d) == Region.rect((40, 40, 8, 8)).minus(chosen)


# -- a review of Select pixels ---------------------------------------------------------------------------
def checked(d) -> list:
    """The shapes with a check mark under Tools > Select pixels."""
    return [i.name for i in menus.submenu(d.app.editor, "pixels") if i is not None and i.check]


def test_a_shape_has_its_check_mark_only_while_select_pixels_is_the_tool():
    d = with_picture().key("b")
    assert checked(d) == ["pixels.brush"]
    d.key("p")                                                    # the Pencil: the Brush is only remembered
    assert checked(d) == [] and d.session.pixel_shape == "brush"
    assert [i.name for i in menus.bar_menu_items(d.app.editor, "Tools") if i is not None and i.check] == ["tool.pencil"]
    d.key("Esc", "Enter")                                         # out, and back in with the tool that drew last
    assert d.session.tool == "pencil" and checked(d) == []
    d.key("b")
    assert checked(d) == ["pixels.brush"]


@pytest.mark.commit
@pytest.mark.parametrize("how", ["bitmap", "frame"])
@pytest.mark.parametrize("key", ["?", "Shift+?", "z", "F7", "Ctrl+Right", "Shift+Enter"])
def test_a_key_that_does_nothing_and_the_help_key_leave_what_is_selected(how, key):
    d = in_hand(how).key("q").drag((41, 41), (43, 43))
    was, count = region(d), steps(d)
    d.key(key)
    assert region(d) == was and steps(d) == count and d.app.editor.sketching is not None
    assert d.session.tool == "marquee"
    assert d.top_name == ("HelpPointer" if "?" in key else "Editor")


def test_a_key_that_does_nothing_leaves_lifted_pixels_in_hand_and_the_pencils_drawing():
    d = in_hand("bitmap").key("q").drag((41, 41), (43, 43)).key("Right")
    assert d.app.editor.lifted() is not None
    d.key("z", "?", "Esc")                                        # nothing, the help pointer, and it away again
    assert d.app.editor.lifted() is not None and region(d).box == (42, 41, 3, 3)
    d.key("Enter", "p")                                           # put down; the Pencil draws only in them
    sk = d.app.editor.sketching
    d.key("F7", "Ctrl+Shift+Right")                               # with the Pencil: neither is anything's key
    assert d.app.editor.sketching is sk and d.app.editor.drawing_clip().box == (42, 41, 3, 3)


def test_a_key_of_something_else_still_ends_the_drawing_and_does_what_it_does():
    d = in_hand("bitmap").key("q").drag((41, 41), (43, 43))
    d.key("Ctrl+m")                                               # a new slide
    assert len(d.session.deck.slides) == 2 and d.app.editor.sketching is None and region(d) is None


@pytest.mark.commit
@pytest.mark.parametrize("how", ["bitmap", "frame"])
def test_the_help_pointer_on_the_picture_explains_select_pixels(how):
    d = in_hand(how).key("b").drag((41, 41), (43, 43)).key("?")
    assert d.app.thing_at(42, 42)[0] == "tool.marquee"            # on what is selected, and beside it
    assert d.app.thing_at(46, 46)[0] == "tool.marquee"
    assert d.app.thing_at(100, 100)[0] == "region.slide"
    d.click(46, 46)
    assert d.top_name == "HelpBox" and d.app.stack.top.title == "SELECT PIXELS"
    assert region(d) is not None
    d = with_picture().key("p", "?")                              # the Pencil: the bitmap explains itself
    assert d.app.thing_at(42, 42)[0] == picture(d).HELP


@pytest.mark.commit
@pytest.mark.parametrize("how", ["bitmap", "frame"])
def test_ctrl_shift_arrows_move_the_outline_alone_a_pixel_at_a_time_as_far_as_the_edge(how):
    d = in_hand(how).key("q").drag((41, 41), (43, 43))
    before, count = picture(d), steps(d)[0]
    d.key("Ctrl+Shift+Right", "Ctrl+Shift+Down")
    assert region(d).box == (42, 42, 3, 3) and picture(d) == before          # the pixels stay
    assert d.app.editor.lifted() is None and steps(d)[0] == count + 2        # a step each
    d.key("Ctrl+z")
    assert region(d).box == (42, 41, 3, 3)
    d.key("Ctrl+Shift+Right", "Ctrl+Shift+Up", times=12)
    assert region(d).box == (45, 40, 3, 3)                                   # stopped at the picture's walls
    undos = steps(d)[0]
    d.key("Ctrl+Shift+Right")
    assert region(d).box == (45, 40, 3, 3) and steps(d)[0] == undos          # no step where nothing moved
    d.key("u").click(41, 41)                                                 # by color: a shape that is no rectangle
    was = region(d)
    d.key("Ctrl+Shift+Right")
    assert region(d) == was.moved(1, 0) and gathered(d) is None
    d.key("Ctrl+Shift+Left", "Ctrl+Shift+Left")                              # at the left wall already
    assert region(d) == was
    d.key("Right")                                                           # lifted: the keys move the pixels
    lifted = d.app.editor.lifted().box
    d.key("Ctrl+Shift+Right")
    assert d.app.editor.lifted().box == lifted


@pytest.mark.commit
@pytest.mark.parametrize("shape", ["q", "o", "b", "u", "a"])
def test_lifted_pixels_are_dragged_with_every_shape_the_brush_too(shape):
    d = in_hand("bitmap").key("q").drag((41, 41), (43, 43)).key("Ctrl+c", "p", "Ctrl+v")
    ed = d.app.editor
    assert d.session.tool == "marquee" and ed.lifted().box == (41, 41, 3, 3)
    d.key(shape).move(42, 42)
    assert ed.lifted() is not None and ed.pointer(42, 42) == "move"
    assert ed.status.hint() == [("Drag", "move"), ("Enter", "place"), ("Esc", "return"), HELP]
    d.drag((42, 42), (45, 44))
    assert ed.lifted().box == (44, 43, 3, 3) and region(d).box == (44, 43, 3, 3)
    d.key("Enter")
    assert ed.lifted() is None and pixel(d, 44, 43) == RED


@pytest.mark.commit
def test_the_brush_still_paints_beside_lifted_pixels_and_on_pixels_that_are_not_lifted():
    d = in_hand("bitmap").key("q").drag((41, 41), (43, 43)).key("Ctrl+c", "Ctrl+v", "b")
    ed = d.app.editor
    assert ed.pointer(46, 46) == "brush"                          # beside them: the tip
    d.move(42, 42, ctrl=True)
    assert ed.pointer(42, 42) == "brush"                          # Ctrl takes away, on them too
    d.move(46, 46).drag((46, 46), (47, 46))                       # a stroke beside them puts them down and paints
    assert ed.lifted() is None and region(d).has(46, 46) and region(d).has(41, 41)
    d.key("+", "+").move(42, 42)                                  # a 3x3 tip over the 3x3 not lifted: it moves them
    assert ed.pointer(42, 42) == "move"
    d.move(43, 43)                                                # partly off what is chosen: the tip, painting
    assert ed.pointer(43, 43) == "brush"
    d.drag((43, 43), (43, 46))
    assert ed.lifted() is None and region(d).has(43, 47) and region(d).has(41, 41)


@pytest.mark.commit
def test_the_brush_drags_chosen_pixels_when_the_whole_tip_is_on_them():
    d = with_picture()
    ed = d.app.editor
    d.key("q").drag((41, 41), (45, 45)).key("b", "+", "+")        # 5x5 chosen, a 3x3 Brush
    d.move(43, 43)
    assert ed.pointer(43, 43) == "move"                           # the whole tip on chosen pixels
    d.move(41, 43)
    assert ed.pointer(41, 43) == "brush"                          # half of it off them: it paints
    d.move(43, 43, ctrl=True)
    assert ed.pointer(43, 43) == "brush"                          # Ctrl still takes away, deep inside too
    d.move(43, 43, shift=True)
    assert ed.pointer(43, 43) == "brush"
    was = region(d)
    d.drag((43, 43), (44, 45))                                    # a plain drag: lifted and moved
    assert ed.lifted() is not None and region(d) == was.moved(1, 2)
    assert pixel(d, 41, 41) == CLEAR                              # the hole it left
    d.key("Enter")
    assert ed.lifted() is None and pixel(d, 42, 43) == RED
    d.down(44, 45, ctrl=True).up(44, 45)                          # Ctrl deep inside: a hole taken away
    assert not region(d).has(44, 45) and region(d).has(42, 43)


def test_the_brush_paints_where_the_tip_is_not_all_on_chosen_pixels():
    d = with_picture()
    ed = d.app.editor
    d.key("q").drag((42, 41), (42, 47)).key("b", "+", "+")        # a column 1 px wide, a 3x3 Brush
    d.move(42, 44)
    assert ed.pointer(42, 44) == "brush"                          # thinner than the tip: never taken hold of
    d.drag((42, 44), (42, 45))
    assert ed.lifted() is None and region(d).has(41, 44) and region(d).has(43, 45)
    d.key("Esc").key("q").drag((40, 40), (42, 42)).key("b")      # chosen up to the picture's corner
    d.move(40, 40)
    assert ed.pointer(40, 40) == "move"                           # only the tip's pixels on the picture count
    d.move(39, 40)
    assert ed.pointer(39, 40) == "brush"                          # off the picture itself: not taken hold of


# -- Mirror: what is chosen, and moved, on one side of a fold is on the other side too --------------
# The picture is 8 pixels across at
# x = 40, so its vertical fold is between 43 and 44: 88 half pixels, and
# pixel x mirrors to 87 - x.
def mirror_on(d, axis: str = "h") -> Driver:
    d.key("Alt+t", "m", axis, "Alt")
    return d


def symmetric(r, fold: int = 88) -> bool:
    pts = set(r.points())
    return all((fold - 1 - x, y) in pts for x, y in pts)


def test_mirror_switched_on_for_a_bitmap_only_selected_draws_in_it_and_shows_its_line():
    d = with_picture()
    ed = d.app.editor
    assert d.session.tool == "select" and ed.sketching is None
    mirror_on(d)
    assert ed.sketching is not None and d.session.tool == "pencil"     # as Enter does
    assert ed.mirror_shown() is picture(d) or ed.mirror_shown().id == picture(d).id
    d.key("Esc")                                                       # out to the object
    assert ed.sketching is None and ed.mirror_shown() is None
    mirror_on(d)                                                       # off: it stays where it is
    assert ed.sketching is None and not any(ed.mirrors(picture(d)))


def test_mirror_lines_show_and_are_dragged_with_select_pixels_too():
    d = mirror_on(with_picture().key("q"))
    ed = d.app.editor
    assert d.session.tool == "marquee" and ed.mirror_shown() is not None
    assert ed.pointer(43, 40) == "fold_v"
    d.drag((43, 40), (44, 40))                                         # half a pixel on, as with the Pencil
    assert folds.at(picture(d))[0] == 89 and region(d) is None
    d.down(43, 40).move(45, 40).key("Esc")                             # Esc puts the line back, and only that
    assert folds.at(picture(d))[0] == 89 and d.session.tool == "marquee"


def test_with_mirror_on_what_is_chosen_or_taken_away_is_chosen_on_the_other_side_too():
    d = mirror_on(with_picture().key("q"))
    d.drag((40, 41), (41, 42))
    r = region(d)
    assert r.has(46, 41) and r.has(47, 42) and len(list(r.points())) == 8 and symmetric(r)
    d.key("b").down(40, 42, ctrl=True).up(40, 42)                      # the Brush takes away: the twin goes too
    r = region(d)
    assert not r.has(40, 42) and not r.has(47, 42) and symmetric(r)
    d.drag((41, 45), (41, 45))                                         # and adds
    assert region(d).has(41, 45) and region(d).has(46, 45) and symmetric(region(d))


def test_with_mirror_on_the_chosen_pixels_are_dragged_as_mirror_images():
    d = mirror_on(with_picture().key("q"))
    d.drag((40, 41), (41, 42))                                         # red at the left wall, blue at the right
    d.drag((40, 41), (41, 41))                                         # dragged right: the twin goes left
    assert region(d).box == (41, 41, 6, 2) and symmetric(region(d))
    img = d.app.editor.lifted().img                                    # both sides, as one picture to copy
    assert (img.w, img.h) == (6, 2) and img.data[:4] == RED and img.data[20:24] == BLUE
    d.key("Enter")
    assert pixel(d, 42, 41) == RED and pixel(d, 45, 41) == BLUE
    assert pixel(d, 40, 41) == CLEAR and pixel(d, 47, 41) == CLEAR


def test_with_mirror_on_an_arrow_key_moves_the_side_the_pointer_is_on_and_its_twin_the_other_way():
    d = mirror_on(with_picture().key("q"))
    d.drag((40, 41), (41, 42))
    d.move(41, 45).key("Right")                                        # the pointer on the left
    assert region(d).box == (41, 41, 6, 2)
    d.move(46, 45).key("Right")                                        # on the right: apart again
    assert region(d).box == (40, 41, 8, 2) and symmetric(region(d))


def test_with_mirror_on_each_side_rotates_about_its_own_middle_and_its_twin_the_other_way():
    d = with_picture(["........", "rb....br"] + ["........"] * 6)
    mirror_on(d.key("q")).drag((40, 41), (41, 41))
    d.move(41, 45).key("Ctrl+r")                                       # the left side clockwise
    assert region(d).box == (41, 41, 6, 2) and symmetric(region(d))
    d.key("Enter")
    assert (pixel(d, 41, 41), pixel(d, 41, 42)) == (RED, BLUE)
    assert (pixel(d, 46, 41), pixel(d, 46, 42)) == (RED, BLUE)        # its twin counterclockwise


def test_with_mirror_on_a_rectangle_across_the_fold_stays_its_own_mirror_image_as_a_wall_moves():
    d = mirror_on(with_picture().key("q"))
    d.drag((42, 41), (45, 43))
    assert region(d).box == (42, 41, 4, 3) and region(d).is_rect
    d.drag((42, 42), (41, 42))                                         # the left wall out: the right one too
    assert region(d).box == (41, 41, 6, 3) and region(d).is_rect
    d.drag((46, 42), (45, 42))                                         # the right wall in: the left one too
    assert region(d).box == (42, 41, 4, 3)


def test_with_mirror_on_ctrl_shift_drag_moves_each_side_of_the_outline_as_mirror_images():
    d = mirror_on(with_picture().key("q"))
    d.drag((40, 41), (41, 42))
    d.down(41, 41, shift=True, ctrl=True).move(42, 43, shift=True, ctrl=True).up(42, 43)
    assert region(d).box == (41, 43, 6, 2) and symmetric(region(d)) and d.app.editor.lifted() is None


def test_the_arrows_never_move_the_whole_picture_or_the_view_only_what_is_chosen():
    d = with_picture().key("q")
    view = d.app.editor.view
    d.key("Right", "Down")                           # nothing chosen: nothing happens
    assert (picture(d).x, picture(d).y) == AT and (view.k, view.ox, view.oy) == (1, 0, 0)
    d.move(0, 0).wheel(0, 0, -1, times=3)            # 4x, top-left corner
    d.key("Right")                                   # zoomed in: still nothing
    assert (view.ox, view.oy) == (0, 0) and (picture(d).x, picture(d).y) == AT
    d.key("Shift+Right")                             # Shift pans
    assert (view.ox, view.oy) == (8, 0) and (picture(d).x, picture(d).y) == AT
    d.wheel(0, 0, 1, times=3).drag((40, 40), (43, 43))
    d.key("Right")                                   # pixels chosen: they move, the picture stays
    assert (picture(d).x, picture(d).y) == AT and d.app.editor.pixels.lifted is not None


@pytest.mark.parametrize("tool", ["p", "f", "q"])
@pytest.mark.parametrize("key", ["Del", "Backspace", "Ctrl+X", "Ctrl+R", "Ctrl+L"])
def test_from_inside_a_picture_with_nothing_chosen_no_key_deletes_or_turns_the_whole_picture(tool, key):
    d = with_picture().key(tool)
    ed = d.app.editor
    assert ed.in_picture()
    before = d.session.kept_slide().objects
    d.key(key)
    assert d.session.kept_slide().objects == before and ed.in_picture()
    assert not menus.fits(ed, "edit.delete") and not menus.fits(ed, "edit.cut") and not menus.fits(ed, "rotate.right")
    d.key("Esc")                                     # stepped out to the picture: now the key is about it
    assert not ed.in_picture() and menus.fits(ed, "edit.delete") and menus.fits(ed, "rotate.right")


def test_backspace_clears_the_pixels_chosen_as_del_does_and_deletes_a_selected_object():
    d = with_picture().key("q").drag((40, 40), (43, 43))
    d.key("Backspace")
    assert pixel(d, 41, 41) == CLEAR and pixel(d, 46, 46) == BLUE
    d.key("Esc", "Esc", "Backspace")                 # out to the picture, selected: it goes
    assert not d.session.slide.objects


def test_the_stacking_keys_reorder_the_picture_and_keep_what_is_chosen_in_it():
    d = with_picture()
    s = d.session
    under = Bitmap.from_image(Image(2, 2, RED * 4), 0, 0, picture(d).id + 1)
    s.commit_slide(s.current.add(under), s.selection)
    d.key("q").drag((40, 40), (43, 43))
    chosen = region(d)
    d.key("]")                                       # raised above the bitmap added after it
    assert s.slide.objects[1].id == picture(d).id and region(d) == chosen and d.app.editor.in_picture()
    d.key("[")
    assert s.slide.objects[0].id == picture(d).id and region(d) == chosen and d.app.editor.in_picture()
