"""The bugs found by the bug hunt of 2026-12-09 (BUG_FIX_PLAN.md). Each test
drives the recipe that reproduced a bug, and checks the fixed behavior."""

from dataclasses import replace

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.background import GradientBg
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Bitmap, Photo, Polygon, Rect, Text
from pixeldeck.doc.objects.group import Group
from pixeldeck.doc.render import render_slide
from pixeldeck.doc.style import Style
from pixeldeck.editor.gifedit import GifEditing
from pixeldeck.pixels.events import CloseRequested
from pixeldeck.editor.tools.text import rotated_again, upright
from pixeldeck.pixels.patterns import Ramp
from pixeldeck.pixels.rotate import rotate_point
from pixeldeck.pixels.surface import Image

from devtools.driver import DECKS, HOME, Driver
from tests.behavior.test_photo import kept as kept_photo

pytestmark = pytest.mark.commit


def kinds(d):
    return [type(o).__name__ for o in d.session.slide.objects]


# -- Step 1: undoing Add frame ----------------------------------------------------------------------
def animated(*keys):
    """A new deck with a Pencil stroke, made a GIF by Object > Image >
    Animate, then a second stroke in the GIF's frame."""
    d = Driver()
    d.key("p").drag((100, 50), (140, 90)).key("Esc")
    d.key("Alt+o", "i", "a", *keys)
    assert d.app.editor.gif_editing is not None
    return d


def drawn_in_bitmap(d):
    """The bitmap is selected, the Pencil is active, and a stroke draws in
    the bitmap."""
    d.app.frame()
    bm = d.session.selected()
    assert d.top_name == "Editor" and d.app.editor.gif_editing is None
    assert len(bm) == 1 and isinstance(bm[0], Bitmap) and d.session.tool == "pencil"
    d.drag((115, 60), (120, 85))
    assert kinds(d) == ["Bitmap"] and d.session.slide.objects[0].id == bm[0].id
    assert d.session.slide.objects[0].rgba != bm[0].rgba


def test_step_1_undoing_add_frame_draws_in_the_bitmap_again():
    d = animated()
    d.drag((105, 52), (145, 95))
    d.key("Ctrl+z", "Ctrl+z")
    drawn_in_bitmap(d)


@pytest.mark.parametrize("keys", [[","], ["."], ["Esc", "Enter"]])
def test_step_1_undoing_add_frame_after_other_keys_draws_in_the_bitmap_again(keys):
    d = animated(*keys)
    d.key("Ctrl+z")
    drawn_in_bitmap(d)


def test_step_1_a_redo_of_add_frame_ends_the_drawing_in_the_bitmap():
    d = animated()
    d.key("Ctrl+z").app.frame()
    d.key("Ctrl+y").app.frame()
    assert kinds(d) == ["Gif"] and d.top_name == "Editor"


def test_step_1_a_converted_photo_made_a_gif_comes_back_as_a_photo():
    d, pic = kept_photo()
    d.key("p", "Enter")                               # Convert
    d.key("Esc", "Alt+o", "i", "a")
    assert d.app.editor.gif_editing is not None
    x, y, w, h = d.app.editor.view.box(pic.box())
    d.drag((x + 4, y + 4), (x + w - 4, y + h - 4))
    d.key("Ctrl+z", "Ctrl+z", "Ctrl+z")
    d.app.frame()
    assert d.top_name == "Editor" and isinstance(d.session.slide.find(pic.id), Photo)
    assert d.app.editor.editing is None


def test_step_1_an_editing_in_place_that_raises_costs_the_editing_and_not_the_session(monkeypatch):
    d = animated()

    def broken(self, pointer):
        raise RuntimeError("broken")
    monkeypatch.setattr(GifEditing, "hint", broken)
    d.app.step(0)
    assert d.app.broken is None and d.app.editor.editing is None
    assert d.top_name == "MessageBox" and kinds(d) == ["Gif"]


# -- Step 2: reopening the open deck ----------------------------------------------------------------
def saved_then_changed():
    """A new deck with a rectangle, saved as test.pdeck, then a second
    rectangle that is not saved yet."""
    d = Driver()
    d.key("r").drag((30, 30), (80, 70))
    d.key("Ctrl+s")
    d.key("Backspace", times=20).type("test").key("Enter")
    assert d.session.path == HOME + "/test.pdeck" and not d.session.modified
    d.key("r").drag((150, 30), (200, 70))
    assert len(d.session.slide.objects) == 2 and d.session.modified
    return d


def reopened_shows_the_saved_deck(d):
    d.key("s")                                        # Save, in UNSAVED CHANGES
    assert d.top_name == "Editor" and len(d.session.slide.objects) == 2 and not d.session.modified
    d.key("Ctrl+s")
    assert len(pdeck.loads(d.platform.read(HOME + "/test.pdeck")).slides[0].objects) == 2


def test_step_2_open_recent_after_save_opens_the_deck_as_saved():
    d = saved_then_changed()
    d.key("Alt+f", "r", "1")
    assert d.top.title == "UNSAVED CHANGES"
    reopened_shows_the_saved_deck(d)


def test_step_2_open_after_save_opens_the_deck_as_saved():
    d = saved_then_changed()
    d.key("Ctrl+o")
    d.type("test").key("Enter")
    assert d.top.title == "UNSAVED CHANGES"
    reopened_shows_the_saved_deck(d)


# -- Step 3: Ctrl+C in a picture with Select pixels active ------------------------------------------
def copied_and_pasted(d, obj):
    """Select pixels in the selected picture `obj`, Ctrl+C with no pixels
    selected, then Esc, Esc, the Select tool and Ctrl+V. The pasted object
    equals `obj`, and Ctrl+S saves the deck."""
    d.key("q", "Ctrl+c")
    assert d.app.editor.sketching is not None and d.session.clipboard == (obj,)
    d.key("Esc", "Esc", "s", "Ctrl+v")
    pasted = d.session.slide.objects[-1]
    assert pasted.id != obj.id and replace(pasted, id=obj.id, x=obj.x, y=obj.y) == obj
    d.key("Ctrl+s")
    assert d.top_name == "Editor" and not d.session.modified


def test_step_3_ctrl_c_in_a_gif_copies_the_gif():
    d = Driver(dirs=[DECKS]).open_sample(6)
    d.click_on("slime2")
    copied_and_pasted(d, d.obj("slime2"))


def test_step_3_ctrl_c_in_a_stretched_and_rotated_bitmap_copies_the_bitmap_as_it_is_kept():
    d = Driver(dirs=[DECKS]).open_sample(4)
    img = Image(8, 6, bytes((30 * x, 40 * y, 90, 255)[i] for y in range(6) for x in range(8) for i in range(4)))
    bm = replace(Bitmap.from_image(img, 140, 80, d.session.new_id()), w=24, h=12, angle=30)
    d.session.commit_slide(d.session.slide.add(bm), {bm.id})
    copied_and_pasted(d, bm)


def test_step_3_paste_leaves_out_an_object_that_the_deck_cannot_save():
    d = Driver().open_sample(6)
    d.click_on("slime2").key("Enter")
    frame = d.session.working
    d.key("Esc", "Esc")
    d.session.clipboard = (frame,)
    deck = d.session.deck
    d.key("s", "Ctrl+v")
    assert d.session.deck is deck


# -- Step 4: a gradient with a single color -----------------------------------------------------------
GREEN = (20, 160, 60, 255)
LOOKS = [(False, False), (False, True), (True, False), (True, True)]      # (smooth, dither)


def test_step_4_the_recipe_keeps_a_background_of_a_single_color():
    d = Driver()
    d.key("Alt+s", "b", "g").key("r", times=10).key("s", "Space")
    d.app.frame()
    assert d.top.ramp().colors == ((0, 0, 0, 255),) and d.top.ramp().smooth and d.top.ramp().dither
    d.key("Enter")
    d.app.frame()
    assert d.top_name == "Editor" and d.session.slide.background.ramp.colors == ((0, 0, 0, 255),)


@pytest.mark.parametrize("smooth, dither", LOOKS)
def test_step_4_a_gradient_of_a_single_color_draws_as_that_color(smooth, dither):
    ramp = Ramp((GREEN,), 5, 30, smooth, dither)
    rect = Rect(40, 30, 50, 40, Style(ink=None, gradient=ramp), 1)
    deck = Deck((Slide((rect,), GradientBg(ramp=ramp)),))
    back = pdeck.loads(pdeck.dumps(deck))
    s = render_slide(back.slides[0])
    assert {s.get(x, y) for y in range(0, 180, 3) for x in range(0, 320, 3)} == {GREEN[:3]}
    paint = ramp.across(0, 0, 320, 180)
    assert paint.row_bytes(7, 0, 320) == bytes(GREEN[:3]) * 320 and paint.at(9, 9) == GREEN


# -- Step 5: typing in a rotated text object ------------------------------------------------------------
def test_step_5_typing_at_the_end_of_a_rotated_text_object_leaves_its_characters_in_place():
    d = Driver()
    d.key("t").click(100, 60).type("HELLO").key("Esc", "Ctrl+r")
    before = d.session.selected()[0]
    assert before.angle == 90
    d.key("Enter", "End").type(" WORLD").key("Esc")
    after = d.session.slide.find(before.id)
    assert after.text == "HELLO WORLD" and set(before.points()) <= set(after.points())


@pytest.mark.parametrize("angle, flip", [(90, False), (180, False), (30, False), (0, True), (90, True)])
@pytest.mark.parametrize("align", ["left", "center", "right"])
@pytest.mark.parametrize("added", [" WORLD", "\nAB"])
def test_step_5_the_point_that_the_alignment_keeps_fixed_stays_in_place(angle, flip, align, added):
    origin = Text(100, 60, "HELLO", angle=angle, flip=flip, align=align, id=1)
    kept = rotated_again(upright(origin).with_text("HELLO" + added), origin)
    assert (kept.angle, kept.flip, kept.text) == (angle, flip, "HELLO" + added)
    f = {"left": 0, "center": 0.5, "right": 1}[align]      # along the top edge of the upright block
    was = rotate_point(origin.x + f * origin.size()[0], origin.y, angle, *origin.middle(), flip)
    now = rotate_point(kept.x + f * kept.size()[0], kept.y, angle, *kept.middle(), flip)
    assert abs(was[0] - now[0]) <= 0.5 and abs(was[1] - now[1]) <= 0.5
    if angle % 90 == 0 and (align == "left" or added == "\nAB"):
        assert set(origin.points()) <= set(kept.points())  # exact: every old pixel stays


# -- Step 6: Group and Fuse into bitmap around a shown title ---------------------------------------------
def grouped_or_fused(d, how):
    if how == "group":
        d.key("Ctrl+g")
    else:
        d.app.editor.run("obj.merge")


@pytest.mark.parametrize("how", ["group", "merge"])
@pytest.mark.parametrize("which", ["all", "below", "above"])
def test_step_6_group_and_fuse_into_bitmap_leave_every_pixel_of_the_slide_as_it_was(how, which):
    d = Driver().open_sample(7)
    slide = d.session.slide
    t = slide.index(slide.title_id)
    assert 0 < t < len(slide.objects) - 1                 # the title is stacked between other objects
    before = render_slide(slide).to_bytes()
    if which == "all":
        d.key("Ctrl+a")
    else:
        objs = slide.objects[:t] if which == "below" else slide.objects[t + 1:]
        d.session.select(o.id for o in objs)
    grouped_or_fused(d, how)
    after = d.session.slide
    assert len(after.objects) < len(slide.objects) and after.title_id == slide.title_id
    assert render_slide(after).to_bytes() == before


# -- Step 7: the slide list ---------------------------------------------------------------------------
def test_step_7_removing_a_slide_before_the_current_slide_keeps_the_current_slide():
    d = Driver().open_sample(0)
    d.key("PgDn", times=4)
    assert d.session.slide.title == "Draw things"
    removed = d.session.deck.slides[1]
    d.key("Tab", "Up", "Up", "Up", "r")
    assert d.session.slide.title == "Draw things" and d.top.current == 1
    d.key("Ctrl+z")
    assert d.session.deck.slides[1] == removed and d.top.current == 1
    d.key("Esc")
    assert d.session.slide.title == "Draw things"


def changed_in_list(keys):
    """The slide list opened on slide 5, slide 3 highlighted, then `keys`."""
    def run(d):
        d.key("Tab", "Up", "Up")
        assert d.top.current == 2
        d.key(*keys)
    return run


def titled(d):
    d.key("Tab", "Up", "Up", "t")
    d.type("X").key("Enter")


# (what is done in the list, the highlighted slide after an undo, after a redo)
LIST_STEPS = {
    "remove": (changed_in_list(["r"]), 2, 2),
    "up": (changed_in_list(["Ctrl+Up"]), 2, 1),
    "down": (changed_in_list(["Ctrl+Down"]), 2, 3),
    "duplicate": (changed_in_list(["d"]), 2, 3),
    "transition": (changed_in_list(["n", "f"]), 2, 2),
    "title": (titled, 2, 2),
}


@pytest.mark.parametrize("name", sorted(LIST_STEPS))
def test_step_7_undo_and_redo_in_the_slide_list_highlight_the_slide_that_the_step_affected(name):
    act, undone, redone = LIST_STEPS[name]
    d = Driver().open_sample(4)
    deck = d.session.deck
    act(d)
    assert d.top_name == "SlideList" and d.session.deck != deck
    d.key("Up", "Up")                                     # the highlight moves away
    d.key("Ctrl+z")
    assert d.session.deck == deck and d.top.current == undone
    d.key("Up", "Up")
    d.key("Ctrl+y")
    assert d.session.deck != deck and d.top.current == redone


# -- Step 8: undoing the first word of a new text object -------------------------------------------------
def test_step_8_typing_continues_after_undoing_the_first_word_of_a_new_text_object():
    d = Driver()
    d.key("t").click(100, 60).type("Hi")
    first = d.app.editor.typing.obj
    d.key("Ctrl+z").type("Hello")
    t = d.app.editor.typing
    assert d.session.tool == "text" and t is not None and t.obj.text == "Hello"
    assert (t.obj.x, t.obj.y, t.obj.style, t.obj.font) == (first.x, first.y, first.style, first.font)
    d.key("Esc")
    assert [o.text for o in d.session.slide.objects if isinstance(o, Text)][-1] == "Hello"


def test_step_8_ctrl_y_brings_the_first_word_back():
    d = Driver()
    d.key("t").click(100, 60).type("Hi")
    kept = lambda: d.session.deck.slides[0].objects
    d.key("Ctrl+z")
    assert d.app.editor.typing is not None and kept() == ()
    d.key("Ctrl+y")
    assert d.app.editor.typing.obj.text == "Hi" and [o.text for o in kept()] == ["Hi"]
    d.key("Ctrl+z", "Esc")
    assert kept() == ()                                   # an empty text object is not kept


# -- Step 11: presenting while fullscreen is off -------------------------------------------------------
@pytest.mark.parametrize("start", ["F5", "Shift+F5"])
def test_step_11_presenting_is_fullscreen_and_esc_returns_to_the_window(start):
    d = Driver().open_sample(2)
    d.key("F11")
    assert not d.platform.fullscreen
    d.key(start)
    assert d.app.mode == "present" and d.platform.fullscreen
    d.key("F11")
    assert d.app.mode == "present" and not d.platform.fullscreen
    d.key("F11")
    assert d.app.mode == "present" and d.platform.fullscreen
    d.key("Esc")
    assert d.app.mode == "editor" and not d.platform.fullscreen


def test_step_11_a_show_started_in_fullscreen_returns_to_fullscreen():
    d = Driver().open_sample(2)
    d.key("F5", "F11")
    assert d.app.mode == "present" and not d.platform.fullscreen
    n = d.app.player.n
    d.key("F11")
    assert d.app.player.n == n                            # F11 does not change slides
    d.key("F11", "Esc")
    assert d.app.mode == "editor" and d.platform.fullscreen


# -- Step 12: Ctrl+V while typing, with Pixel Deck's own picture on the clipboard -------------------------
def test_step_12_ctrl_v_while_typing_types_nothing_when_the_clipboard_holds_our_picture():
    d = Driver().open_sample(2)
    d.click_on("bar0").key("Ctrl+c")
    assert d.platform.clipboard_png is not None
    d.key("t").click(20, 150).type("ab").key("Ctrl+v")
    assert d.app.editor.typing.obj.text == "ab"


def test_step_12_ctrl_v_while_typing_still_types_the_clipboards_text():
    d = Driver().open_sample(2)
    d.click_on("bar0").key("Ctrl+c")
    d.platform.put_clipboard_text("cd")                   # copied in another program since
    d.key("t").click(20, 150).type("ab").key("Ctrl+v")
    assert d.app.editor.typing.obj.text == "abcd"


# -- Step L1: the keys of the title menu ------------------------------------------------------------------
def title_menu():
    d = Driver().open_sample(2)
    d.key("Esc")
    assert d.top_name == "TitleMenu"
    return d


@pytest.mark.parametrize("key, check", [
    ("F5", lambda d: d.app.mode == "present" and d.app.player.n == 0),
    ("Shift+F5", lambda d: d.app.mode == "present" and d.app.player.n == 2),
    ("Tab", lambda d: d.top_name == "SlideList"),
    ("PgUp", lambda d: d.top_name == "Editor" and d.session.slide_no == 1),
    ("PgDn", lambda d: d.top_name == "Editor" and d.session.slide_no == 3),
])
def test_step_l1_each_listed_key_closes_the_title_menu_and_does_its_action(key, check):
    d = title_menu()
    d.key(key)
    assert check(d) and d.app.stack.find(type(d.top)) is not None
    assert all(type(l).__name__ != "TitleMenu" for l in d.app.stack)


def test_step_l1_f11_toggles_fullscreen_and_leaves_the_title_menu_open():
    d = title_menu()
    d.key("F11")
    assert d.top_name == "TitleMenu" and not d.platform.fullscreen
    d.key("F11")
    assert d.top_name == "TitleMenu" and d.platform.fullscreen


# -- Step L2: an unfinished polygon -----------------------------------------------------------------------
def test_step_l2_ctrl_s_saves_without_the_unfinished_polygon_and_the_polygon_takes_more_points():
    d = Driver(dirs=[DECKS]).open_sample(2)
    n = len(d.session.slide.objects)
    d.key("g").click(20, 120).click(60, 150).click(20, 160).key("Ctrl+s")
    assert d.top_name == "Editor" and not d.session.modified
    assert len(pdeck.loads(d.platform.read(DECKS + "/pitch.pdeck")).slides[2].objects) == n
    d.click(5, 140).key("Enter")
    poly = d.session.slide.objects[-1]
    assert len(d.session.slide.objects) == n + 1 and poly.closed and len(poly.points) == 4


@pytest.mark.parametrize("how", ["tool key", "PgDn", "PgUp", "right-click"])
def test_step_l2_a_tool_key_pgdn_pgup_and_a_right_click_keep_an_open_polygon(how):
    d = Driver().open_sample(2)
    n = len(d.session.slide.objects)
    d.key("g").click(20, 120).click(60, 150)
    if how == "right-click":
        d.right_click(100, 100)
        assert d.top_name == "ContextMenu"
        d.key("Esc")
    else:
        d.key("p" if how == "tool key" else how)
        assert (d.session.tool, d.session.slide_no) == {"tool key": ("pencil", 2), "PgDn": ("select", 3),
                                                        "PgUp": ("select", 1)}[how]
    poly = d.session.deck.slides[2].objects[n:]
    assert len(poly) == 1 and not poly[0].closed and poly[0].points == ((20, 120), (60, 150))
    d.key("Ctrl+z")
    assert len(d.session.deck.slides[2].objects) == n


def test_step_l2_a_polygon_with_a_single_point_is_discarded():
    d = Driver().open_sample(2)
    deck = d.session.deck
    d.key("g").click(20, 120).key("p")
    assert d.session.deck is deck and d.session.tool == "pencil"


# -- Step L3: Flip and Rotate 180 degrees of an object at any angle -------------------------------------------
def rotated_by_41():
    img = Image(12, 8, bytes([200, 30, 30, 255] * 96))
    rect = Rect(100, 50, 50, 30, Style(fill=(0, 0, 200, 255)), 2)
    objs = {"polygon": Polygon(((100, 50), (160, 70), (120, 110)), Style(fill=(0, 200, 0, 255)), True, 1),
            "rect": rect,
            "bitmap": Bitmap.from_image(img, 100, 50, 3),
            "group": Group((replace(rect, id=5), Polygon(((160, 60), (190, 70), (170, 95)), Style(), True, 6)), 4)}
    return {name: o.rotated(41, *o.pivot()) for name, o in objs.items()}


@pytest.mark.parametrize("name", ["polygon", "rect", "bitmap", "group"])
@pytest.mark.parametrize("action", ["rotate.across", "rotate.down", "rotate.half", "rotate.right"])
def test_step_l3_the_bounding_box_of_an_object_at_41_degrees_stays_in_place(name, action):
    obj = rotated_by_41()[name]
    d = Driver().open(Deck((Slide((obj,)),)))
    d.session.select({obj.id})
    d.app.editor.run(action)
    x, y, w, h = obj.box()
    nx, ny, nw, nh = d.session.slide.find(obj.id).box()
    if action == "rotate.right":                          # the middle stays, within half a pixel
        assert abs(nx + nw / 2 - x - w / 2) <= 0.5 and abs(ny + nh / 2 - y - h / 2) <= 0.5
    else:
        assert (nx, ny, nw, nh) == (x, y, w, h)


def test_step_l3_the_recipe_flips_a_polygon_rotated_by_hand_in_place():
    d = Driver()
    d.key("g").click(100, 50).click(160, 70).click(120, 110).key("Enter")
    poly = d.session.selected()[0]
    d.session.commit_slide(d.session.slide.replace_obj(poly.rotated(17, *poly.pivot())), {poly.id})
    before = d.session.selected()[0]
    d.key("Alt+o", "r", "h")
    after = d.session.selected()[0]
    assert after != before and after.box() == before.box()


# -- Step L4: two clicks on the close button ------------------------------------------------------------------
def test_step_l4_a_second_close_request_opens_no_second_box():
    d = Driver().open_sample(2, modified=True)
    d.app.handle(CloseRequested())
    d.app.handle(CloseRequested())
    boxes = [l for l in d.app.stack if getattr(l, "title", None) == "UNSAVED CHANGES"]
    assert len(boxes) == 1
    d.key("c")                                            # Cancel
    assert d.top_name == "Editor" and not getattr(d.platform, "quit_requested", False)
    assert all(getattr(l, "title", None) != "UNSAVED CHANGES" for l in d.app.stack)
    d.app.handle(CloseRequested())                        # asked again after Cancel
    assert d.top.title == "UNSAVED CHANGES"


# -- Step L5: undo never opens CONVERT TO BITMAP? ---------------------------------------------------------------
@pytest.mark.parametrize("tool", ["p", "f"])
def test_step_l5_an_undo_that_brings_back_a_selected_photo_makes_select_the_active_tool(tool):
    d, pic = kept_photo()
    d.key("Del", tool)
    assert d.session.slide.find(pic.id) is None and d.top_name == "Editor"
    d.key("Ctrl+z")
    d.app.frame()
    assert d.top_name == "Editor" and d.session.tool == "select" and d.session.selected() == [pic]
    d.key("Ctrl+y", tool)                                 # choosing the tool again still asks
    d.key("Ctrl+z")
    d.app.frame()
    assert d.top_name == "Editor" and d.session.tool == "select"
    d.key(tool)
    assert d.top.title == "CONVERT TO BITMAP?"
