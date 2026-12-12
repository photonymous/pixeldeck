"""Held Space: the slide as presenting would show it, at the zoom and scroll
being worked at, and nothing else (specification, section 12)."""

import pytest

from pixeldeck.doc.render import render_slide
from pixeldeck.editor.dialogs.message import MessageBox
from pixeldeck.pixels.events import CloseRequested, FocusLost, KeyUp

from devtools.driver import Driver

pytestmark = pytest.mark.commit


def presented(d):
    """The current slide as presenting shows it, through the editor's view:
    on the preview's clock once the preview has started."""
    ed, p = d.app.editor, d.app.preview
    if p is None:
        return ed.view.apply(render_slide(d.session.kept_slide(), ed.elapsed())).to_bytes()
    return ed.view.apply(render_slide(d.session.kept_slide(), d.app.now - p.shown_at, starts=p.started)).to_bytes()


def let_go(d):
    d.app.handle(KeyUp("Space"))
    return d


def test_held_space_shows_only_the_slide_and_letting_go_brings_everything_back():
    d = Driver().open_sample(4)
    d.click_on("rect").move(*d.pixel_of("star"))        # a selection, hover ants, the pointer
    editing = d.frame()
    assert editing != presented(d)
    d.key("Space")
    assert d.frame() == presented(d)                               # no ants, no handle, no pointer, no readout
    d.key("Space", "Space")                                        # the held key repeating
    d.move(10, 10).wheel(10, 10, -1)                               # the mouse moving, the wheel: nothing
    assert d.app.previewing and d.frame() == presented(d) and d.app.editor.view.k == 1
    let_go(d)
    assert not d.app.previewing and d.frame() != presented(d)
    assert d.session.selected()[0] == d.obj("rect") and d.session.tool == "select"


def test_the_preview_keeps_the_zoom_and_scroll():
    d = Driver().open_sample(4)
    d.wheel(200, 60, -1, times=3)
    assert d.app.editor.view.k == 4
    d.key("Space")
    assert d.frame() == presented(d) and d.app.editor.view.k == 4


def test_a_gif_being_edited_plays_in_the_preview_and_its_editing_goes_on():
    d = Driver().open_sample(6).click_on("slime2").at(1200).key("Enter")
    ge = d.app.editor.gif_editing
    frame = ge.working.frame
    d.key("Space")
    shots = set()
    for t in range(1200, 1200 + 8 * 800, 400):
        d.at(t)
        assert d.frame() == presented(d)
        shots.add(d.frame())
    assert len(shots) > 1                                          # it moves
    let_go(d)
    assert d.app.editor.gif_editing is ge and ge.working.frame == frame and not ge.playing


def test_a_rotated_bitmap_drawn_in_upright_shows_rotated_in_the_preview():
    d = Driver().open_sample(4).click_on("circle").key("Ctrl+b", "Ctrl+v", "Ctrl+r", "p")
    ed = d.app.editor
    assert ed.sketching.one_to_one
    upright = d.session.working
    d.key("Space")
    kept = d.session.kept_slide().find(upright.id)
    assert kept.angle == 90 and d.frame() == presented(d)
    let_go(d)
    assert ed.sketching.one_to_one and d.session.working == upright


def test_space_types_in_a_text_and_belongs_to_an_open_box():
    d = Driver().open_sample(3)
    x, y = d.pixel_of("wide")
    d.at(1000).click(x, y).at(1100).click(x, y).at(1200)             # typing in it
    d.key("Space")
    assert not d.app.previewing and " " in d.app.editor.typing.obj.text
    d.key("Esc", "Esc").key("Alt+f")                                # a menu open
    d.key("Space")
    assert not d.app.previewing


def test_slide_preview_in_the_menu_shows_it_until_esc_and_a_click_there_selects_nothing():
    d = Driver().open_sample(4).click_on("rect")
    d.key("Alt+v", "w")
    assert d.app.previewing and d.frame() == presented(d)
    d.click_on("star").key("Space", "Right")                       # advances: no GIF waits, so the slide restarts
    assert d.app.previewing and d.session.selected()[0] == d.obj("rect")
    d.key("Esc")
    assert not d.app.previewing and d.session.selected()[0] == d.obj("rect")


def test_losing_the_keys_ends_a_held_preview_and_esc_ends_it_too():
    d = Driver().open_sample(4)
    d.key("Space")
    d.click_on("star")
    assert d.app.previewing and not d.session.selection
    d.app.handle(FocusLost())                                      # the release of Space will not come
    assert not d.app.previewing
    d.key("Space", "Esc")
    assert not d.app.previewing
    d.key("Space")                                                 # the held key repeating: no new preview
    assert not d.app.previewing
    let_go(d).key("Space")
    assert d.app.previewing


def test_space_while_a_tapped_alt_keeps_the_menu_bar_visible_hides_the_bar_and_previews_on_the_first_press():
    d = Driver().open_sample(4)
    d.key("Alt")
    assert d.app.overlay
    d.key("Space")                                                 # the first press, with no repeat yet
    assert not d.app.overlay and d.app.previewing == "held" and d.frame() == presented(d)
    d.key("Space")                                                 # the held key repeats
    assert d.app.previewing == "held"
    let_go(d)
    assert not d.app.previewing and not d.app.overlay
    d = Driver().open_sample(3)
    x, y = d.pixel_of("wide")
    d.at(1000).click(x, y).at(1100).click(x, y).at(1200)           # typing in a text object: Space types
    assert " " not in d.app.editor.typing.obj.text
    d.key("Alt", "Space")
    assert not d.app.overlay and not d.app.previewing and " " in d.app.editor.typing.obj.text


def test_the_windows_close_button_ends_the_preview_so_that_the_unsaved_changes_box_shows():
    for start in (lambda d: d.key("Alt+v", "w"), lambda d: d.key("Space")):     # View > Preview, and Space held
        d = Driver().open_sample(4, modified=True)
        start(d)
        assert d.app.previewing
        d.app.handle(CloseRequested())
        box = d.app.stack.top
        assert not d.app.previewing and isinstance(box, MessageBox) and box.title == "UNSAVED CHANGES"
        assert d.frame() != presented(d)                           # the box is drawn, over the editor
        d.key("c")                                                 # Cancel: the box takes the key
        assert d.top_name == "Editor" and not d.platform.quit_requested and not d.app.previewing
