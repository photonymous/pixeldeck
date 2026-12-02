"""A command never runs in the middle of a drag (SPECIFICATION.md, section
4). While a mouse button is held in a drag, a command key does nothing.
Esc still cancels the drag, the zoom keys still change the view, and Shift
and Ctrl still modify the drag. The window's close button asks about
unsaved changes exactly as File > Quit does, including while pixels are
lifted."""

from devtools.driver import DECKS, Driver, sample_bytes
from pixeldeck.doc import pdeck
from pixeldeck.doc.objects import Line
from pixeldeck.doc.style import Style
from pixeldeck.editor.dialogs.message import MessageBox
from pixeldeck.pixels.events import CloseRequested
from tests.behavior.test_select_pixels import picture, with_picture

PITCH = DECKS + "/pitch.pdeck"


def saved_sample() -> Driver:
    """The sample deck, open and unchanged, with its file on the disk."""
    return Driver(files={PITCH: sample_bytes()}).open_sample(0)


def ids(d) -> list:
    return [o.id for slide in d.session.view.slides for obj in slide.objects for o in obj.walk()]


def with_line() -> Driver:
    """A new deck with one selected line from (40, 40) to (80, 60)."""
    d = Driver()
    s = d.session
    line = Line(40, 40, 80, 60, Style(ink=(255, 255, 255, 255)), s.new_id())
    s.commit_slide(s.current.add(line), {line.id})
    return d


# -- a command key during a drag ------------------------------------------------------------------
def test_a_command_key_during_a_pencil_stroke_does_nothing_and_the_saved_deck_opens_again():
    d = saved_sample()
    slides = len(d.session.deck.slides)
    d.key("p").down(100, 100).move(120, 110)
    d.key("Ctrl+m")                                   # New slide: ignored until the button is released
    assert len(d.session.view.slides) == slides and d.app.editor.dragging()
    d.up(125, 115)
    assert not d.app.editor.dragging() and len(set(ids(d))) == len(ids(d))
    d.key("Ctrl+s")
    assert not d.session.modified
    assert pdeck.loads(d.platform.files[PITCH]) == d.session.deck
    d.key("Ctrl+m")                                   # after the release the same key works
    assert len(d.session.deck.slides) == slides + 1


def test_a_new_sketch_takes_its_id_when_the_stroke_is_kept_not_when_the_button_is_pressed():
    d = saved_sample()
    s = d.session
    d.key("p").down(100, 100).move(120, 110)
    taken = s.new_id()                                # the id that the stroke's preview shows
    line = Line(1, 1, 5, 5, Style(), taken)
    s.commit_slide(s.current.add(line))               # another object takes that id before the release
    d.up(125, 115)
    assert len(set(ids(d))) == len(ids(d))
    assert s.deck.slides[0].find(taken) == line
    assert pdeck.loads(pdeck.dumps(s.deck)) == s.deck


def test_help_and_the_menu_bar_do_not_open_during_a_drag_so_the_release_ends_the_drag():
    d = saved_sample()
    ed = d.app.editor
    d.key("p").down(100, 100).move(120, 110)
    d.key("?")
    assert d.app.stack.top is ed                      # no help pointer over the stroke
    d.key("Alt")
    assert not d.app.bar.visible
    d.key("Alt+f")
    assert d.app.stack.top is ed                      # no File menu
    d.key("c")
    assert d.app.stack.top is ed                      # no color chooser
    d.up(120, 110)
    assert not ed.dragging()
    before = d.session.deck
    d.move(150, 150)                                  # the mouse moves with no button held
    assert d.session.deck == before and d.session.preview is None
    d.key("?")
    assert d.app.stack.top is not ed                  # after the release, `?` opens help again


def test_select_all_during_a_drag_of_a_lines_end_changes_nothing_and_the_screen_still_draws():
    d = with_line()
    line = d.session.selected()[0]
    d.key("Ctrl+m", "PgUp")                           # a second slide, so that a deck-wide command would show
    d.session.select({line.id})
    d.down(80, 60).move(90, 70)
    assert d.app.editor.dragging()
    d.key("Ctrl+a")
    assert d.session.selection == {line.id}
    d.app.step(0)                                     # the frame draws, with the drag's tag
    assert d.app.broken is None and not d.platform.errors
    d.up(90, 70)
    assert d.session.selected()[0].box() != line.box() and d.session.selection == {line.id}


def test_del_during_a_drag_of_lifted_pixels_does_nothing_and_after_the_release_clears_only_those_pixels():
    d = with_picture()
    d.key("q").drag((41, 41), (43, 43))               # Select pixels: a 3x3 region
    d.down(42, 42).move(46, 46)
    assert d.app.editor.dragging()
    d.key("Del")
    assert len(d.session.slide.objects) == 1 and d.app.editor.dragging()
    d.up(46, 46)
    assert d.app.editor.lifted() is not None          # the pixels are still lifted, where they were dragged to
    d.key("Del")
    assert len(d.session.slide.objects) == 1          # only the lifted pixels are deleted, never the bitmap
    assert picture(d).box()[2:] == (8, 8)


def test_esc_the_zoom_keys_and_the_modifiers_still_work_during_a_drag():
    d = saved_sample()
    ed = d.app.editor
    d.key("p").down(100, 100).move(120, 110)
    d.key("Ctrl++")
    assert ed.view.k == 2 and ed.dragging()           # the zoom keys change the view
    d.key("Ctrl+-")
    d.hold("Shift")
    assert "shift" in ed.move_mods and ed.dragging()
    d.release("Shift").hold("Ctrl")
    assert "ctrl" in ed.move_mods and ed.dropper.since is not None    # Ctrl still reaches the eyedropper switch
    d.release("Ctrl")
    d.key("+")
    assert d.session.tip == 1                         # the Pencil's own key: a bigger tip
    d.key("Esc")
    assert not ed.dragging() and d.session.preview is None and not d.session.modified
    d.up(120, 110)
    assert not d.session.modified                     # the canceled stroke left nothing


def test_a_drag_in_the_50_percent_view_ignores_command_keys_too():
    d = saved_sample()
    ed = d.app.editor
    x, y = d.pixel_of("sun")
    d.click(x, y)
    d.key("Ctrl+-")
    assert ed.view.half
    cx, cy = ed.view.pt(x, y)
    d.down(cx, cy).move(cx + 10, cy + 5)
    assert ed.dragging()
    count = len(d.session.view.slides[0].objects)
    d.key("Del")
    assert len(d.session.view.slides[0].objects) == count and ed.dragging()
    d.up(cx + 10, cy + 5)
    assert not ed.dragging() and len(d.session.deck.slides[0].objects) == count


# -- the window's close button ----------------------------------------------------------------------
def lifted_paste() -> Driver:
    """A saved, unchanged deck with one bitmap. A copy of that bitmap has
    been pasted into the bitmap as lifted pixels and moved, and the lifted
    pixels are not placed yet."""
    d = with_picture()
    d.key("Ctrl+c")
    d.platform.dirs.add(DECKS)
    assert d.app.editor.files.write(DECKS + "/one.pdeck") and not d.session.modified
    d.key("q", "Ctrl+v", "Right", "Right", "Down")
    assert d.app.editor.lifted() is not None and not d.session.modified
    return d


def test_the_close_button_asks_about_unsaved_changes_while_pixels_are_lifted_as_quit_does():
    for close in (lambda d: d.app.handle(CloseRequested()), lambda d: d.key("Ctrl+q")):
        d = lifted_paste()
        close(d)
        top = d.app.stack.top
        assert not d.platform.quit_requested
        assert isinstance(top, MessageBox) and top.title == "UNSAVED CHANGES"
        assert d.app.editor.lifted() is None and d.session.modified      # the pixels were placed first


def test_the_close_button_quits_at_once_when_nothing_is_changed():
    d = saved_sample()
    d.app.handle(CloseRequested())
    assert d.platform.quit_requested


def test_the_close_button_during_a_drag_cancels_the_drag_and_then_asks_or_quits():
    d = saved_sample()
    d.key("p").down(100, 100).move(120, 110)
    d.app.handle(CloseRequested())
    assert not d.app.editor.dragging() and d.platform.quit_requested     # the canceled stroke changed nothing
