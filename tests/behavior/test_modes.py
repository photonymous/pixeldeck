"""What the program does today while a text is typed, while the pencil draws
in a bitmap, and with a mixed group, recorded from the running program;
where what they record looks like a mistake, the test says so and the
specification lists it (section 19)."""

import pytest

from pixeldeck.doc.objects import Text
from pixeldeck.doc.render import render_slide
from pixeldeck.doc.style import Style
from pixeldeck.edit import ops
from pixeldeck.editor.tools.text import rotated_again, upright
from pixeldeck.pixels.rotate import rotate_point

from devtools.driver import Driver, noise_over

pytestmark = pytest.mark.commit


def rotated_bitmap():
    """The sample circle copied as a bitmap, rotated a quarter, saved, with
    the pencil chosen: shown upright and 1:1 for editing."""
    d = Driver().open_sample(4).click_on("circle").key("Ctrl+b", "Ctrl+v", "Ctrl+r")
    rotated = d.session.selected()[0]
    d.session.mark_saved(d.session.path)
    d.key("p")
    return d, rotated


def base_deck(d):
    """The deck as it is shown and edited right now."""
    return d.session.base


def kept_deck(d):
    """The deck as it is kept right now: what the last undo step left."""
    return d.session.deck


def working(d, obj_id):
    return base_deck(d).slides[d.session.slide_no].find(obj_id)


def kept(d, obj_id):
    return kept_deck(d).slides[d.session.slide_no].find(obj_id)


# -- the pencil in a rotated bitmap ------------------------------------------------------
def test_the_star_follows_the_strokes_not_the_upright_view():
    d, rotated = rotated_bitmap()
    ed = d.app.editor
    assert ed.sketching.one_to_one and not d.session.modified and ed.status.note_keys() == [("Esc", "done")]
    shown = working(d, rotated.id)
    assert shown.angle == 0 and kept(d, rotated.id) == rotated and (shown.w, shown.h) == (rotated.src_w, rotated.src_h)
    d.session.style = Style(ink=(255, 0, 0))
    d.click(shown.x + 2, shown.y + 1)                          # lands exactly where aimed
    assert render_slide(base_deck(d).slides[4]).get(shown.x + 2, shown.y + 1) == (255, 0, 0)
    assert d.session.modified and kept(d, rotated.id).angle == 90
    d.key("Esc")                                               # done: the stroke is kept
    assert d.session.modified and kept(d, rotated.id) != rotated and kept(d, rotated.id).angle == 90
    assert ed.sketching is None and d.session.selection == {rotated.id}
    assert d.session.tool == "select"                          # out to the object, to stretch or rotate
    d.key("Enter")                                             # back in, with the Pencil
    assert d.session.tool == "pencil" and ed.sketching.one_to_one


def test_undo_and_redo_while_drawing_in_a_rotated_bitmap_go_a_stroke_at_a_time():
    d, rotated = rotated_bitmap()
    shown = working(d, rotated.id)
    d.session.style = Style(ink=(255, 0, 0))
    d.click(shown.x + 2, shown.y + 1)
    one = kept(d, rotated.id)
    d.click(shown.x + 4, shown.y + 1)
    two = kept(d, rotated.id)
    assert one != rotated and two != one and one.angle == two.angle == 90
    d.key("Ctrl+z")
    assert kept(d, rotated.id) == one and working(d, rotated.id).angle == 0
    assert d.app.editor.sketching.one_to_one and d.session.selection == {rotated.id}
    d.key("Ctrl+y")
    assert kept(d, rotated.id) == two and working(d, rotated.id).angle == 0
    d.key("Ctrl+z", "Ctrl+z")
    assert kept(d, rotated.id) == rotated and not d.session.modified
    d.key("Ctrl+y", "Enter")                                   # Enter: drawn in already, nothing
    assert d.app.editor.sketching.one_to_one
    d.key("Esc")                                               # done, with the one stroke
    assert kept(d, rotated.id) == one and d.app.editor.sketching is None


def test_esc_after_an_undo_keeps_what_the_undo_left():
    d, rotated = rotated_bitmap()
    shown = working(d, rotated.id)
    d.click(shown.x + 2, shown.y + 1)
    one = kept(d, rotated.id)
    d.click(shown.x + 4, shown.y + 1)
    d.key("Ctrl+z", "Esc")
    assert kept(d, rotated.id) == one and d.session.modified
    assert d.app.editor.sketching is None and d.session.selection == {rotated.id}


def test_c_changes_the_drawing_colors_and_the_drawing_goes_on():
    """The color key does not end the drawing as other keys do: the
    strokes made before it and after it are drawn in the one view."""
    d, rotated = rotated_bitmap()
    shown = working(d, rotated.id)
    d.session.style = Style(ink=(255, 0, 0, 255))
    d.click(shown.x + 2, shown.y + 1)
    d.key("c")
    assert d.top_name == "ColorPicker" and d.app.stack.top.form == "pair" and d.app.editor.sketching.one_to_one
    d.key(*["Tab"] * 4, "Down", "Enter")                       # the row of values: a little less red
    assert d.top_name == "Editor" and d.session.style.ink == (254, 0, 0, 255)
    assert d.app.editor.sketching.one_to_one and working(d, rotated.id).angle == 0
    d.click(shown.x + 4, shown.y + 1)
    assert d.app.frame().get(shown.x + 2, shown.y + 1) == (255, 0, 0)
    d.move(0, 0)
    assert d.app.frame().get(shown.x + 4, shown.y + 1) == (254, 0, 0)
    d.type("+")                                                # nor does the tip size
    assert d.session.tip == 1 and d.app.editor.sketching.one_to_one
    d.key("Esc")                                               # done: both strokes kept
    assert kept(d, rotated.id) != rotated and d.app.editor.sketching is None
    d.key("Ctrl+z", "Ctrl+z")                                  # one undo step each
    assert kept(d, rotated.id) == rotated and not d.session.modified


def test_c_with_nothing_selected_opens_what_the_tool_colors_next_and_types_a_c_in_a_text():
    d = Driver().open_sample(0)
    shown = []
    for tool in "srlt":                                    # Select, Rectangle, Line, Text
        d.key(tool, "c")
        shown.append((d.app.stack.top.form, d.app.stack.top.title))
        d.key("Esc")
    assert shown == [("pair", "COLORS"), ("shape", "OUTLINE COLOR"), ("one", "LINE COLOR"), ("one", "TEXT COLOR")]
    d.key("t").click(200, 150).key("c", "i")
    assert d.top_name == "Editor" and d.app.editor.typing.obj.text == "ci"


def test_another_slide_or_tool_ends_the_drawing_keeps_the_strokes_and_returning_draws_again():
    d, rotated = rotated_bitmap()
    shown = working(d, rotated.id)
    d.click(shown.x + 2, shown.y + 1)
    one = kept(d, rotated.id)
    d.key("PgDn")
    assert d.app.editor.sketching is None and d.session.slide_no == 5
    assert d.session.deck.slides[4].find(rotated.id) == one
    d.down(60, 60, ctrl=True).up(60, 60)                       # a color taken from the next slide
    d.key("PgUp")                                              # back: still selected, drawing again
    assert d.session.selection == {rotated.id} and d.app.editor.sketching is not None
    d.key("PgDn").click(60, 60).key("PgUp")                    # unless a stroke there selected its sketch
    assert d.session.selection == frozenset() and d.app.editor.sketching is None
    d.key("Ctrl+z", "Ctrl+z")                                  # the undo selects it: drawing again
    assert kept(d, rotated.id) == rotated and d.app.editor.sketching is not None


# -- typing ---------------------------------------------------------------------------------
def rotated_title_being_typed_in():
    d = Driver().open_sample(4)
    d.session.select({d.obj("title").id})
    d.key("Ctrl+r")
    rotated = d.obj("title")
    d.key("Enter").type(" ONE TWO")
    return d, rotated


def test_undo_while_typing_in_a_rotated_text_keeps_it_upright_and_keeps_it_rotated():
    d, rotated = rotated_title_being_typed_in()
    tid = rotated.id
    assert working(d, tid).angle == 0 and working(d, tid).text == rotated.text + " ONE TWO"
    d.key("Ctrl+z")
    assert d.app.editor.typing is not None
    assert working(d, tid).angle == 0 and working(d, tid).text == rotated.text + " ONE "
    assert kept(d, tid).angle == 90 and kept(d, tid).text == rotated.text + " ONE "
    d.key("Ctrl+z", "Ctrl+z")
    assert kept(d, tid) == rotated and working(d, tid).angle == 0
    d.key("Esc")
    assert d.obj("title") == rotated and d.app.editor.typing is None


def test_redo_while_typing_in_a_rotated_text_keeps_it_rotated():
    """Fixed in the restructuring: the upright working copy used to go onto the redo
    stack, so redo brought the text back unrotated and undo then stuck."""
    d, rotated = rotated_title_being_typed_in()
    tid = rotated.id
    d.key("Ctrl+z", "Ctrl+y")
    assert working(d, tid).text == rotated.text + " ONE TWO" and working(d, tid).angle == 0
    assert kept(d, tid).angle == 90
    d.key("Ctrl+z", "Ctrl+z", "Ctrl+z")
    assert kept(d, tid) == rotated
    d.key("Ctrl+y", "Ctrl+y", "Ctrl+y", "Esc")
    assert d.obj("title").angle == 90 and d.obj("title").text == rotated.text + " ONE TWO"
    d.key("Ctrl+z")                                            # each undo step is rotated too
    assert d.obj("title").angle == 90 and d.obj("title").text == rotated.text + " ONE "


def test_typing_in_a_rotated_text_object_keeps_the_point_that_its_alignment_fixes_in_place():
    d = Driver()
    d.key("t").click(100, 60).type("HELLO").key("Esc", "Ctrl+r")
    before = d.session.selected()[0]
    assert before.angle == 90
    d.key("Enter", "End").type(" WORLD").key("Esc")             # typed at the end: every character stays
    after = d.session.slide.find(before.id)
    assert after.text == "HELLO WORLD" and set(before.points()) <= set(after.points())
    for angle, flip in ((90, False), (180, False), (30, False), (0, True), (90, True)):
        for align in ("left", "center", "right"):
            for added in (" WORLD", "\nAB"):
                origin = Text(100, 60, "HELLO", angle=angle, flip=flip, align=align, id=1)
                kept = rotated_again(upright(origin).with_text("HELLO" + added), origin)
                case = (angle, flip, align, added)
                assert (kept.angle, kept.flip, kept.text) == (angle, flip, "HELLO" + added), case
                f = {"left": 0, "center": 0.5, "right": 1}[align]    # along the top edge of the upright block
                was = rotate_point(origin.x + f * origin.size()[0], origin.y, angle, *origin.middle(), flip)
                now = rotate_point(kept.x + f * kept.size()[0], kept.y, angle, *kept.middle(), flip)
                assert abs(was[0] - now[0]) <= 0.5 and abs(was[1] - now[1]) <= 0.5, case
                if angle % 90 == 0 and (align == "left" or added == "\nAB"):
                    assert set(origin.points()) <= set(kept.points()), case    # exact: every old pixel stays


def test_alt_opens_the_menu_bar_while_typing_and_the_typing_carries_on():
    """Alt shows the menu bar and leaves the typing be;
    an entry that cannot run while typing ends it when it is chosen."""
    d = Driver().open_sample(4)
    n = len(d.session.deck.slides[4].objects)
    d.key("t").click(120, 160).type("HELLO BIG")
    d.key("Alt+e")
    assert d.top_name == "BarMenu" and d.app.editor.typing is not None
    d.key("u")                                                 # Edit > Undo: a word goes
    assert d.top_name == "Editor" and d.app.editor.typing.obj.text == "HELLO "
    d.type("X").key("Alt+o", "m")                              # Object > Character map
    assert d.top_name == "CharMap" and d.app.editor.typing is not None
    d.key("Esc").type("Y")
    assert d.app.editor.typing.obj.text == "HELLO XY"
    d.key("Alt+e", "a")                                        # Select all: on the characters
    assert d.app.editor.typing.selected_text() == "HELLO XY"
    d.key("Alt+s", "a")                                        # Slide > Add slide ends it
    assert d.app.editor.typing is None and d.session.slide_no == 5
    assert d.session.deck.slides[4].objects[-1].text == "HELLO XY"
    assert len(d.session.deck.slides[4].objects) == n + 1


def test_the_text_scale_keys_and_the_character_map_work_while_typing():
    d = Driver().open_sample(4)
    d.key("t").click(120, 160).type("HI").key("Ctrl+Shift+Right", "Ctrl+Shift+Up", "Ctrl+Shift+Up")
    t = d.app.editor.typing.obj
    assert (t.sx, t.sy, t.text) == (2, 3, "HI") and (d.session.sx, d.session.sy) == (2, 3)
    d.key("F2")
    assert d.top_name == "CharMap" and d.app.editor.typing is not None
    d.app.stack.top.current = "♥"
    d.key("Enter", "Esc").type("!").key("Esc")
    last = d.session.deck.slides[4].objects[-1]
    assert (last.text, last.sx, last.sy) == ("HI♥!", 2, 3)
    d.key("Ctrl+z")                                            # the word, scale and all
    assert len(d.session.deck.slides[4].objects) == len(Driver().open_sample(4).session.deck.slides[4].objects)


def test_only_the_keys_of_actions_marked_for_it_are_commands_while_typing():
    d = Driver().open_sample(4)
    d.key("t").click(120, 160).type("AB CD")
    d.key("Ctrl+Shift+q")                                       # no command's key: ends the typing
    assert d.app.editor.typing is None and d.session.deck.slides[4].objects[-1].text == "AB CD"
    d = Driver().open_sample(4)
    d.key("t").click(120, 160).type("s")                         # a tool's letter is just a letter
    assert d.app.editor.typing.obj.text == "s" and d.session.tool == "text"


def test_a_new_text_is_not_in_the_deck_as_kept_until_it_is_typed_in():
    d = Driver().open_sample(4)
    n = len(d.session.deck.slides[4].objects)
    d.key("t").click(120, 160)
    assert len(base_deck(d).slides[4].objects) == n + 1 and len(kept_deck(d).slides[4].objects) == n
    d.type("A")
    assert base_deck(d).slides[4].objects[-1].text == "A" and len(kept_deck(d).slides[4].objects) == n
    d.key("Backspace", "Esc")
    assert len(d.session.deck.slides[4].objects) == n and not d.session.modified
    assert d.session.selection == set()


def test_the_star_while_typing_follows_the_text_as_it_would_be_kept():
    """Changed in the restructuring. The star used to show as soon as the Text tool was
    clicked, before anything was typed, and as soon as a rotated text was
    opened for typing."""
    d = Driver().open_sample(4)
    d.key("t").click(120, 160)
    assert not d.session.modified
    d.type("A")
    assert d.session.modified                                  # before the word is an undo step
    d.key("Backspace")
    assert not d.session.modified
    d.key("Esc")
    d.session.select({d.obj("title").id})
    d.key("Ctrl+r")
    d.session.mark_saved(d.session.path)
    d.key("Enter")
    assert not d.session.modified
    d.type("!")
    assert d.session.modified
    d.key("Backspace", "Esc")
    assert not d.session.modified


# -- a mixed group ----------------------------------------------------------------------------
def mixed_group(without=()):
    """A line, a text and an animated GIF of the sample deck's slide 7, grouped."""
    d = Driver().open_sample(6, without=without)
    slide = d.session.deck.slides[6]
    line = next(o for o in slide.objects if o.KIND == "LINE")
    text = next(o for o in slide.objects if getattr(o, "text", "") == "1x")
    gif = slide.find(d.ids("slime1")[0])
    d.session.select({line.id, text.id, gif.id})
    d.key("Ctrl+g")
    return d, d.session.selected()[0], (line, text, gif)


def test_a_mixed_group_is_grabbed_restyled_and_rotated_as_one():
    d, group, (line, text, gif) = mixed_group()
    assert list(group.members) == [line, gif, text]              # in drawing order
    assert d.session.selection == {group.id} and d.app.editor.status.text().startswith("GROUP")
    d.session.select(())
    gx, gy, gw, gh = gif.box()
    px, py = next((x, y) for y in range(gy, gy + gh) for x in range(gx, gx + gw)
                  if gif.raster().covers(x, y))                   # a pixel of the GIF's own
    assert d.app.editor.hit(px, py).id == group.id              # grabbed by any member
    d.click(px, py)
    assert d.session.selection == {group.id}
    restyled, _last = ops.restyle(d.session.current, d.session.selection, "width", width=3)
    d.session.commit_slide(restyled)                                     # only the line has a width
    g = d.session.selected()[0]
    assert g.members[0].style.width == 3 and g.members[1:] == (gif, text)
    before = g
    d.key("Ctrl+r")
    g = d.session.selected()[0]
    assert g.members[1].angle == 90 and g.members[2].angle == 90 and g != before
    d.key("Ctrl+l")
    assert d.session.selected()[0] == before
    assert g.frame_at(250) != g.frame_at(0)                      # its GIF still plays


def test_a_gif_in_a_group_keeps_playing_while_nothing_else_happens():
    others = ("slime2", "slime4", "slimewide")                   # its GIF is the only one left
    d, group, (_line, _text, gif) = mixed_group(without=others)
    d.session.select(())
    assert Driver().open_sample(6, without=others).app.next_wake() == 20    # as it is ungrouped
    assert d.app.next_wake() == 20
    d.key("Shift+F5")
    assert d.app.next_wake() == 20                               # and when presenting


# -- handles belong to the Select tool; the pencil drags the walls of a sketch ---------------------
WHITE, BLACK = (255, 255, 255), (0, 0, 0)


def sketch():
    """A sketch 41x31 at (100, 60) on an empty black slide, selected, with the pencil."""
    d = Driver()
    d.key("p").drag((100, 60), (140, 90))
    return d, d.session.selected()[0]


def test_the_rotation_handle_shows_with_the_select_tool_only_and_the_ants_with_every_tool():
    from pixeldeck.editor import marks
    d, pic = sketch()
    x, y, w, h = pic.box()
    frame = lambda: d.app.frame()
    tx, ty = marks.rotation_handle_at(pic.box())
    ring = (tx - 1, ty)                         # the rotation handle's white ring
    for tool in ("p", "l", "t"):
        d.key(tool)
        assert frame().get(*ring) == BLACK, tool
        ants = {frame().get(x + i, y) for i in range(1, 12)}       # along the top edge
        assert noise_over(BLACK, 0) in ants and d.session.selection == {pic.id}, tool
    d.key("s")
    assert frame().get(*ring) == WHITE
    assert frame().get(x - 1, y - 1) == BLACK   # no corner handles: the ants alone are grabbed


def test_dragging_a_wall_with_the_pencil_grows_or_crops_the_sketch_and_never_stretches_it():
    d, pic = sketch()
    assert pic.box() == (100, 60, 41, 31) and pic.as_drawn
    d.drag((140, 75), (160, 75))                                 # the east wall, 20 px out
    wider = d.session.selected()[0]
    assert wider.box() == (100, 60, 61, 31) and wider.as_drawn and (wider.src_w, wider.src_h) == (61, 31)
    row = lambda p, j: p.rgba[4 * j * p.src_w:4 * (j * p.src_w + 41)]
    assert all(row(wider, j) == row(pic, j) for j in range(31))   # every pixel where it was
    assert wider.rgba[4 * 41:4 * 61] == bytes(80)                 # and clear where it grew
    d.drag((100, 75), (111, 75))                                 # the west wall, by its ants, 11 px in
    cropped = d.session.selected()[0]
    assert cropped.box() == (111, 60, 50, 31) and cropped.as_drawn
    assert cropped.rgba[:4 * 30] == pic.rgba[4 * 11:4 * 41]       # the same pixels, 11 columns cut off
    d.drag((111, 60), (105, 50))                                 # a corner moves two walls
    assert d.session.selected()[0].box() == (105, 50, 56, 41)
    d.key("Ctrl+z")                                             # each drag is one undo step
    assert kept(d, pic.id).box() == cropped.box()
    d.key("Ctrl+z", "Ctrl+z")
    assert kept(d, pic.id) == pic


def test_a_wall_stops_at_the_wall_opposite_and_a_drag_back_to_where_it_began_changes_nothing():
    d, pic = sketch()
    steps = len(d.session.history.undo_stack)
    d.drag((140, 75), (20, 75))                                  # far past the west wall
    assert d.session.selected()[0].box() == (100, 60, 1, 31)
    d.key("Ctrl+z")
    d.down(140, 75).move(150, 80).move(140, 75).up(140, 75)       # out and back: only its dot
    assert d.session.selected()[0].box() == pic.box()
    d.key("Ctrl+z")
    assert kept(d, pic.id) == pic and len(d.session.history.undo_stack) == steps


def test_everything_but_the_very_edge_of_a_sketch_is_free_to_draw_on():
    d, pic = sketch()
    ed = d.app.editor
    assert ed.pointer(120, 75) == "tip" and ed.pointer(101, 61) == "tip"       # one pixel in from the corner
    assert [ed.pointer(*p) for p in ((100, 75), (140, 75), (120, 60), (120, 90))] == \
        ["wall_w", "wall_e", "wall_n", "wall_s"]
    assert ed.pointer(101, 60) == "corner_nw" and ed.pointer(139, 60) == "corner_ne"   # by a corner
    assert [ed.pointer(*p) for p in ((99, 75), (141, 75), (120, 59), (120, 91))] == ["tip"] * 4   # just outside: drawing
    d.session.style = Style(ink=(255, 0, 0))
    d.click(100, 75)                                             # a click on the wall is still a dot
    assert d.session.selected()[0].box() == pic.box()
    assert d.session.selected()[0].rgba[4 * 15 * 41:4 * 15 * 41 + 4] == bytes((255, 0, 0, 255))
    d.drag((101, 61), (110, 61))                                 # a stroke one pixel in from the wall
    assert d.session.selected()[0].box() == pic.box()
    d.session.bg_ink = (0, 255, 0, 255)                          # a background color that shows
    d.down(140, 75, button=3).move(150, 75).up(150, 75, button=3)  # the right button always draws
    assert d.session.selected()[0].box() == (100, 60, 51, 31) and d.session.selected()[0].rgba != pic.rgba


def test_the_walls_of_a_rotated_bitmap_are_dragged_in_its_own_pixels():
    d, rotated = rotated_bitmap()                                 # editing 1:1
    up = working(d, rotated.id)
    x, y, w, h = up.box()
    d.drag((x + w - 1, y + 5), (x + w + 9, y + 5))               # ten more columns of its own pixels
    assert working(d, rotated.id).box() == (x, y, w + 10, h)
    k = kept(d, rotated.id)
    assert k.angle == 90 and (k.src_w, k.src_h) == (rotated.src_w + 10, rotated.src_h)
    d.key("Esc")                                                 # done: kept, one undo step
    assert (kept(d, rotated.id).src_w, d.app.editor.sketching) == (rotated.src_w + 10, None)
    d.key("Ctrl+z")
    assert kept(d, rotated.id) == rotated and not d.session.modified


def test_a_sketch_grown_to_the_corners_of_the_display_can_be_cropped_again():
    d, pic = sketch()
    d.drag((100, 60), (0, 0)).drag((140, 90), (319, 179))        # both corners, out to the display's
    assert d.session.selected()[0].box() == (0, 0, 320, 180)
    d.drag((0, 0), (90, 50)).drag((319, 179), (150, 100))        # and in again
    back = d.session.selected()[0]
    assert back.box() == (90, 50, 61, 51) and back.as_drawn
    assert back.rgba[4 * (10 * 61 + 10):4 * (10 * 61 + 51)] == pic.rgba[:4 * 41]
