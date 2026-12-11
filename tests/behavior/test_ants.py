"""Ants as noise (the default) and as marching ants (`--marching-ants`),
the marching outline of selected pixels, and the hover strobe on the object
a click would select: specification, section 5.4."""

import sys
from collections import Counter

import pytest

from pixeldeck import __main__ as start
from pixeldeck.doc.render import render_slide
from pixeldeck.editor import marks
from pixeldeck.platform.headless import Headless
from pixeldeck.pixels.surface import Surface
from pixeldeck.ui import theme as T

from pixeldeck.app.app import POINTER_IDLE_MS

from devtools.driver import Driver, noise_over, strobe_over


def top(f, box):
    x, y, w, h = box
    return [f.get(x + i, y) for i in range(w)]


def selected_star(d):
    d.click_on("star").move(200, 170)                    # the pointer off its walls
    return d.app.editor.view.box(d.obj("star").box())


def noise(d, box, step):
    """The top of a box as its twinkling outline shows it at `step`: the
    slide under it, each pixel as the noise makes it."""
    x, y, w, h = box
    under = top(render_slide(d.session.slide, d.app.editor.elapsed()), box)
    return [noise_over(under[i], marks._toss(x + i, y, step)) for i in range(w)]


def test_the_noise_is_white_black_or_see_through_a_quarter_a_quarter_and_a_half():
    counts = Counter(marks._toss(x, y, s) for x in range(60) for y in range(60) for s in range(4))
    n = sum(counts.values())
    assert abs(counts[0] / n - 0.25) < 0.02 and abs(counts[1] / n - 0.25) < 0.02
    assert abs(counts[2] / n - 0.5) < 0.02
    # The marching outline's pattern has exactly that mix, and any 7 pixels in a row hold both inks.
    pattern = [marks.march_at(n) for n in range(-2000, 2000)]
    assert [pattern.count(t) for t in (0, 1, 2)] == [1000, 1000, 2000]
    assert all({0, 1} <= set(pattern[i:i + 7]) for i in range(len(pattern) - 6))


def test_a_selections_noise_is_tossed_again_every_100_ms_and_the_same_on_every_repaint_between():
    d = Driver().open_sample(4).at(1000)
    box = selected_star(d)
    one = top(d.at(1010).app.frame(), box)
    assert one == noise(d, box, marks.ants_phase(1010))
    assert top(d.at(1090).app.frame(), box) == one                 # the same step: the same noise
    d.move(201, 170)
    assert top(d.app.frame(), box) == one                          # a repaint for the pointer too
    assert top(d.at(1100).app.frame(), box) != one                 # the next step: tossed again
    # Selected pixels march: the pattern moves one pixel along the outline at each step. It replaces
    # the picture's twinkling outline on the same pixels, and is never blended over it.
    d = two_pictures("q").key("Ctrl+a").at(1000).move(200, 170)    # all of A, which is (40, 40, 8, 8), red
    red, box, step = (255, 0, 0), (40, 40, 8, 8), marks.ants_phase(1000)
    marching = lambda places, step: [noise_over(red, marks.march_at(n - step)) for n in places]
    assert top(d.app.frame(), box) == marching(range(8), step)
    assert top(d.at(1190).app.frame(), box) == marching(range(8), step + 1)
    d.key("Esc").drag((40, 40), (43, 43)).at(1200).move(200, 170)  # a rectangle on two of the picture's walls
    f, step = d.app.frame(), marks.ants_phase(1200)
    assert top(f, (40, 40, 4, 4)) == marching(range(4), step)
    assert top(f, (44, 40, 4, 8)) == noise(d, (44, 40, 4, 8), step)                  # the rest of the wall twinkles
    d.key("p").at(1300).move(200, 170)                             # the Pencil keeps the selection and its outline
    assert top(d.app.frame(), (40, 40, 4, 4)) == marching(range(4), marks.ants_phase(1300))


def test_the_noise_leaves_half_the_ants_pixels_as_they_were():
    d = Driver().open_sample(4).at(1000)
    box = selected_star(d)
    x, y, w, h = box
    step = marks.ants_phase(1000)
    f = d.app.frame()
    under = top(render_slide(d.session.slide, d.app.editor.elapsed()), box)
    tosses = [marks._toss(x + i, y, step) for i in range(w)]
    assert {0, 1, 2} <= set(tosses)
    assert all(f.get(x + i, y) == under[i] for i, t in enumerate(tosses) if t == 2)
    assert any(f.get(x + i, y) != under[i] for i, t in enumerate(tosses) if t < 2)


def test_the_white_and_the_black_of_the_noise_are_half_see_through():
    """Each is blended halfway into what is under it: over a color, a
    lighter and a darker one of it, never white or black themselves."""
    color = (200, 100, 50)
    c = Surface(40, 30, color)
    marks.ants(c, (5, 5, 30, 20), 7)
    seen = {c.get(5 + i, 5) for i in range(30)}
    assert seen == {color, (228, 178, 153), (100, 50, 25)}
    assert {noise_over(color, t) for t in range(3)} == seen
    assert c.get(4, 5) == color and c.get(6, 6) == color           # one pixel thin, as ever


def test_a_pixel_an_outline_passes_twice_is_blended_once():
    """A box's outline closes on its first pixel, and a lasso's path can
    cross itself: half see-through ink drawn twice there would show."""
    color = (200, 100, 50)
    kinds = {noise_over(color, t) for t in range(3)}
    for step in range(8):
        c = Surface(40, 30, color)
        marks.ants(c, (5, 5, 30, 20), step)
        assert c.get(5, 5) in kinds
        c = Surface(40, 30, color)
        marks.path_ants(c, [(5, 5), (30, 20), (30, 5), (5, 20)], step)       # a figure of eight
        assert {c.get(x, y) for x in range(40) for y in range(30)} <= kinds
        for below in (None, Surface(40, 30, color)):                         # the marching outline of a lasso
            c = Surface(40, 30, color)
            marks.march_path(c, [(5, 5), (30, 20), (30, 5), (5, 20)], step, below)
            assert {c.get(x, y) for x in range(40) for y in range(30)} <= kinds


# -- the hover strobe on the object a click would select ----------------------------------------
WHITE25, BLACK25, AS_IT_WAS = 0, 1, 2          # what the outline is at a step, as `strobe_over` names them


def outline_now(d, box):
    """What the outermost pixels of `box` are in the frame showing: WHITE25,
    BLACK25 or AS_IT_WAS, all around (but for what the pointer covers), or
    None if they are not all one thing."""
    f = d.app.frame()
    under = render_slide(d.session.slide, d.app.editor.elapsed())
    px, py = d.app.pointer_pos
    clear = [p for p in marks.outline_pixels(box) if abs(p[0] - px) > 8 or abs(p[1] - py) > 8]
    kinds = {t for t in (WHITE25, BLACK25, AS_IT_WAS)
             if all(f.get(*p) == strobe_over(under.get(*p), t) for p in clear)}
    return min(kinds) if kinds else None


def hovered_star(d, at=1200):
    box = d.app.editor.view.box(d.obj("star").box())
    d.at(at).move(284, 40)                                         # on the star's top point
    assert d.app.editor.hovered() == d.obj("star") and not d.session.selected()
    return box


def test_the_outline_of_the_object_a_click_would_select_strobes_white_clear_black_clear_every_50_ms():
    d = Driver().open_sample(4)
    box = hovered_star(d, 1200)                                    # step 24: a cycle begins
    assert outline_now(d, box) == WHITE25                          # all around at once
    assert outline_now(d.at(1250), box) == AS_IT_WAS
    assert outline_now(d.at(1300), box) == BLACK25
    assert outline_now(d.at(1350), box) == AS_IT_WAS
    assert outline_now(d.at(1400), box) == WHITE25                 # a cycle is four steps
    assert d.at(1449).app.frame().to_bytes() == d.at(1400).app.frame().to_bytes()   # nothing between steps


@pytest.mark.commit
def test_the_strobe_wakes_the_program_every_50_ms_with_nothing_selected():
    d = Driver().open_sample(4)
    hovered_star(d, 1000)
    assert d.app.next_wake() == 50
    d.at(1020)
    assert d.app.next_wake() == 30
    d.move(10, 170)                                                # off it: nothing to wake for
    assert d.app.editor.hovered() is None and d.app.next_wake() == POINTER_IDLE_MS   # but the pointer, at rest


def test_the_strobes_white_and_black_are_a_quarter_opaque_and_the_twinkling_outline_stays_half():
    """The hover strobe is less distracting than a selected object's
    twinkling outline."""
    white, clear1, black, clear2 = marks.STROBE_INKS
    assert (white[3], black[3]) == (64, 64) and clear1 is None and clear2 is None
    assert [ink[3] for ink in marks.NOISE_INKS] == [128, 128]
    gray = (100, 100, 100)
    assert strobe_over(gray, WHITE25) == (139, 139, 139) and strobe_over(gray, BLACK25) == (75, 75, 75)
    assert noise_over(gray, 0) != strobe_over(gray, WHITE25)


def test_the_outline_pixels_of_a_box_each_once_and_only_what_shows():
    assert marks.outline_pixels((10, 20, 4, 3)) == [(10, 20), (11, 20), (12, 20), (13, 20),
                                                    (10, 22), (11, 22), (12, 22), (13, 22), (10, 21), (13, 21)]
    assert sorted(marks.outline_pixels((10, 20, 4, 2))) == sorted((x, y) for x in range(10, 14) for y in (20, 21))
    assert marks.outline_pixels((10, 20, 4, 1)) == [(x, 20) for x in range(10, 14)]     # a line, once
    assert marks.outline_pixels((10, 20, 1, 3)) == [(10, 20), (10, 22), (10, 21)]       # one wall, not two
    assert marks.outline_pixels((10, 20, 0, 3)) == []
    assert marks.outline_pixels((-500, -500, 5000, 5000), (0, 0, 320, 180)) == []        # zoomed in: only what shows
    assert len(marks.outline_pixels((-5, 10, 400, 20), (0, 0, 320, 180))) == 2 * 320
    assert sorted(marks.outline_pixels((300, 170, 40, 40), (0, 0, 320, 180))) == sorted(   # partly off the canvas
        [(x, 170) for x in range(300, 320)] + [(300, y) for y in range(171, 180)])
    # The marching outline lies on the same pixels, counted clockwise from the top-left corner.
    canvas = (0, 0, 320, 180)
    assert sorted(marks.box_cells((10, 20, 4, 3), canvas), key=lambda cell: cell[2]) == [
        (10, 20, 0), (11, 20, 1), (12, 20, 2), (13, 20, 3), (13, 21, 4),
        (13, 22, 5), (12, 22, 6), (11, 22, 7), (10, 22, 8), (10, 21, 9)]
    for box in ((10, 20, 4, 2), (10, 20, 4, 1), (10, 20, 1, 3), (10, 20, 0, 3), (-500, -500, 5000, 5000),
                (-5, 10, 400, 20), (300, 170, 40, 40)):
        assert sorted(cell[:2] for cell in marks.box_cells(box, canvas)) == sorted(marks.outline_pixels(box, canvas))


@pytest.mark.commit
def test_every_pixel_of_the_strobe_is_drawn_once_and_it_is_one_pixel_thin():
    color = (200, 100, 50)
    for box in ((5, 5, 30, 20), (5, 5, 30, 2), (5, 5, 30, 1), (5, 5, 1, 20), (5, 5, 1, 1)):
        x, y, w, h = box
        edge = {(px, py) for px in range(x, x + w) for py in range(y, y + h)
                if px in (x, x + w - 1) or py in (y, y + h - 1)}
        for step, kind in enumerate((WHITE25, AS_IT_WAS, BLACK25, AS_IT_WAS)):
            c = Surface(40, 30, color)
            marks.strobe(c, box, step)
            changed = {(px, py) for px in range(40) for py in range(30) if c.get(px, py) != color}
            assert changed == (set() if kind == AS_IT_WAS else edge)
            assert {c.get(*p) for p in changed} <= {strobe_over(color, kind)}


@pytest.mark.commit
def test_a_hover_is_the_strobe_with_marching_ants_too(marching_ants):
    d = Driver().open_sample(4)
    box = hovered_star(d, 1200)
    assert outline_now(d, box) == WHITE25 and d.app.next_wake() == 50


def test_no_hover_no_selection_no_wake():
    d = Driver().open_sample(4).at(1000).move(10, 170)
    assert d.app.editor.hovered() is None and d.app.next_wake() == POINTER_IDLE_MS   # once, for the pointer
    assert d.at(1000 + POINTER_IDLE_MS).app.next_wake() is None and not d.app.pointer_visible


def test_marching_ants_bring_back_two_white_two_black_marching(marching_ants):
    d = Driver().open_sample(4).at(1000)
    ed = d.app.editor
    box = ed.view.box(d.obj("star").box())
    selected_star(d)
    d.at(2000)
    one = top(d.app.frame(), box)
    assert set(one) == {T.WHITE, T.BLACK}                          # every pixel drawn
    assert top(d.at(2100).app.frame(), box) != one                 # marching
    d = two_pictures("q").key("Ctrl+a").at(2000).move(200, 170)    # selected pixels have marching ants too
    assert set(top(d.app.frame(), (40, 40, 8, 8))) == {T.WHITE, T.BLACK}


class _Window(Headless):
    """The window `python3 -m pixeldeck` opens, without opening one."""
    def __init__(self, fullscreen=True):
        super().__init__()

    def now(self):
        return 0

    def run(self, app):
        pass


@pytest.mark.parametrize("argv, noise", [([], True), (["--windowed"], True),
                                         (["--marching-ants"], False),
                                         (["--windowed", "--marching-ants"], False)])
def test_the_command_line_chooses_the_ants(monkeypatch, argv, noise):
    from pixeldeck.platform import tk_backend
    monkeypatch.setattr(tk_backend, "TkPlatform", _Window)
    monkeypatch.setattr(marks, "ANTS_NOISE", True)
    assert start.main(argv) == 0
    assert marks.ANTS_NOISE is noise


def test_help_names_the_option(capsys):
    start.main(["--help"])
    assert "--marching-ants" in capsys.readouterr().out


def test_without_tkinter_it_names_the_package_to_install(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "_tkinter", None)          # as if python3-tk were not installed
    assert start.main(["--windowed"]) == 1
    err = capsys.readouterr().err
    assert "needs tkinter" in err and "python3-tk" in err


def test_the_text_tool_strobes_the_text_object_a_click_would_type_in_and_nothing_else():
    d = Driver()
    d.key("t").click(100, 80).type("HELLO").key("Esc", "Esc")      # typed, then nothing selected
    d.key("r").drag((20, 20), (60, 50)).key("Esc", "t")
    ed = d.app.editor
    text = next(o for o in d.session.slide.objects if getattr(o, "text", None) == "HELLO")
    x, y, w, h = text.box()
    d.at(2000).move(*ed.view.pt(x, y + 2))
    assert ed.hovered() == text and ed.pointer(*d.app.pointer_pos) == "text"
    d.at(2100).move(*ed.view.pt(20, 35))                           # the rectangle's wall: a new text
    assert ed.hovered() is None
    d.at(2200).move(*ed.view.pt(x, y + 2)).click(*ed.view.pt(x, y + 2))
    assert ed.typing is not None and ed.typing.obj.id == text.id   # what the strobe showed is what was typed in


def two_pictures(tool: str) -> Driver:
    """Two 8x8 red bitmaps, A at (40, 40) and B at (100, 40), A selected,
    and the tool chosen."""
    from pixeldeck.doc.objects import Bitmap
    from pixeldeck.pixels.surface import Image
    d = Driver()
    s = d.session
    red = Image(8, 8, b"\xff\x00\x00\xff" * 64)
    a = Bitmap.from_image(red, 40, 40, s.new_id())
    b = Bitmap.from_image(red, 100, 40, a.id + 1)
    s.commit_slide(s.current.add(a).add(b), {a.id})
    return d.key(tool)


@pytest.mark.parametrize("tool", ["f", "q", "b"])
def test_floodfill_and_select_pixels_strobe_the_picture_a_click_would_go_to_work_in(tool):
    d = two_pictures(tool)
    ed = d.app.editor
    a, b = d.session.slide.objects
    d.at(2000).move(*ed.view.pt(103, 43))
    assert ed.hovered() == b
    d.at(2100).move(*ed.view.pt(43, 43))                           # the current picture: no strobe
    assert ed.hovered() is None
    d.at(2200).move(*ed.view.pt(103, 43), shift=True)              # Shift adds to what is chosen: B is not taken
    assert ed.hovered() is (b if tool == "f" else None)


def test_floodfills_click_on_another_picture_only_goes_to_work_in_it_the_next_click_floods():
    d = two_pictures("f")
    ed = d.app.editor
    a, b = d.session.slide.objects
    d.click(*ed.view.pt(103, 43))
    assert d.session.selection == {b.id} and d.session.slide.find(b.id).pixels_in((100, 40, 8, 8)).data == b.pixels_in((100, 40, 8, 8)).data
    d.click(*ed.view.pt(103, 43))
    assert d.session.slide.find(b.id).pixels_in((100, 40, 8, 8)).data != b.pixels_in((100, 40, 8, 8)).data


def test_while_typing_the_object_a_click_would_select_strobes_but_not_the_text_object_typed_in():
    d = Driver()
    d.key("t").click(100, 80).type("YO").key("Esc", "Esc", "t").click(100, 120).type("HI")
    ed = d.app.editor
    yo, hi = (next(o for o in d.session.slide.objects if getattr(o, "text", None) == t) for t in ("YO", "HI"))
    d.at(2000).move(*ed.view.pt(yo.x, yo.y + 2))
    assert ed.typing is not None and ed.hovered() == yo            # the Text tool: a click types in it
    d.at(2100).move(*ed.view.pt(hi.x, hi.y + 2))
    assert ed.hovered() is None                                    # in the text typed: a click moves the cursor
    d.key("Esc", "Esc")                                            # the Select tool, nothing selected
    d.at(3000).click(*ed.view.pt(hi.x, hi.y + 2)).at(3050).click(*ed.view.pt(hi.x, hi.y + 2))
    assert ed.typing is not None and d.session.tool == "select"
    d.at(5000).move(*ed.view.pt(yo.x, yo.y + 2))
    assert ed.hovered() == yo                                      # the Select tool: a click selects it
