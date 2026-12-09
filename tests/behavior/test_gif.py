"""Export GIF, the frames an edited GIF keeps, editing the frames on the
slide, the frame list and Animate (specification, sections 9.1 and 11.5).
Tests are named by the stage that built them (s1 to s5) and, where it
applies, by the way they reach the feature."""

import io
import os
from dataclasses import replace

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.editor import menus
from pixeldeck.editor.dialogs.files import FileDialog
from pixeldeck.editor.dialogs.message import MessageBox
from pixeldeck.pixels import gif
from pixeldeck.pixels.surface import Image

from devtools import files as F
from devtools.driver import DECKS, Driver, menu_names
from tests.decks import deck_json, with_deck_json

pytestmark = pytest.mark.commit

EXPORT = DECKS + "/export"


def labels(items):
    return [i.plain for i in items if i is not None]


def fixture_gifs():
    out = {}
    for name, data in list(F.sprites().items()) + list(F.backgrounds().items()):
        if name.endswith(".gif"):
            out[name.rsplit("/", 1)[1]] = data
    return out


def slime(d, tag="slime2"):
    """Select one of slide 7's GIFs with a click; the driver must be on slide 7."""
    d.click_on(tag)
    return d.session.selected()[0]


def with_export_files():
    return F.driver(export=True)


# -- Stage 1: the GIF writer -------------------------------------------------------------------------
@pytest.mark.parametrize("name", sorted(fixture_gifs()))
def test_s1_what_the_writer_writes_reads_back_as_the_same_pixels_and_times(name):
    frames, times = gif.read(fixture_gifs()[name])
    back, back_times = gif.read(gif.write(frames, times))
    assert [f.data for f in back] == [f.data for f in frames] and back_times == times


def test_s1_the_writer_compresses():
    frames, times = gif.read(fixture_gifs()["walk_cycle.gif"])
    data = gif.write(frames, times)
    assert len(data) < sum(len(f.data) for f in frames) // 20


def test_s1_every_color_is_kept_and_a_frame_of_more_than_256_is_refused():
    colors = [bytes((n, 255 - n, n // 2, 255)) for n in range(256)]
    full = Image(16, 16, b"".join(colors))
    assert gif.read(gif.write([full], [100]))[0][0].data == full.data
    seen = Image(16, 16, bytes(4) + b"".join(colors[1:]))           # 255 colors and see-through
    assert gif.read(gif.write([seen], [100]))[0][0].data == seen.data
    over = Image(17, 16, b"".join(colors) + bytes((9, 9, 9, 255)) * 16)
    with pytest.raises(gif.TooManyColors) as got:
        gif.write([Image(17, 16, bytes(4) * 272), over], [100, 100])
    assert (got.value.frame, got.value.count, got.value.clear) == (1, 257, False)


def test_s1_frames_that_share_more_than_256_colors_each_get_their_own_table():
    a = Image(16, 16, b"".join(bytes((n, 0, 0, 255)) for n in range(256)))
    b = Image(16, 16, b"".join(bytes((0, n, 1, 255)) for n in range(256)))
    back, _ = gif.read(gif.write([a, b], [100, 100]))
    assert [f.data for f in back] == [a.data, b.data]


def test_s1_a_long_stream_fills_the_code_table_and_starts_it_again():
    import random
    rng = random.Random(3)
    palette = [bytes((rng.randrange(256), rng.randrange(256), 7, 255)) for _ in range(200)]
    img = Image(200, 150, b"".join(rng.choice(palette) for _ in range(200 * 150)))
    assert gif.read(gif.write([img], [100]))[0][0].data == img.data


def test_s1_times_keep_to_hundredths_and_play_once_does_not_loop():
    frames, _ = gif.read(fixture_gifs()["coin.gif"])
    data = gif.write(frames, [5, 33, 1000, 120], loop=False)
    assert gif.read(data)[1] == [20, 30, 1000, 120] and b"NETSCAPE2.0" not in data
    assert b"NETSCAPE2.0" in gif.write(frames, [100] * 4, loop=True)


# -- Stage 1: what is exported -------------------------------------------------------------------
def test_s1_a_gif_that_was_never_edited_exports_byte_for_byte_at_1x():
    d = Driver().open_sample(6)
    for tag in ("slime1", "slime2", "slime4", "slimewide"):
        obj = d.obj(tag)
        if (obj.mode, obj.speed, obj.hold) == ("loop", 0, False):
            assert obj.as_file(1) == obj.asset.data
    obj = replace(d.obj("slime2"), mode="loop", speed=0, hold=False, w=99, h=7, angle=33, flip=True)
    assert obj.as_file(1) == obj.asset.data                    # stretched and rotated: its own pixels


def test_s1_an_export_plays_as_the_slide_plays_it():
    d = Driver().open_sample(6)
    obj = replace(d.obj("slime1"), mode="loop", speed=0, hold=False)
    own, _ = gif.read(obj.asset.data)
    frames, times = gif.read(replace(obj, speed=1).as_file())
    assert [f.data for f in frames] == [f.data for f in own] and times == [50] * 4
    frames, times = gif.read(replace(obj, speed=-2).as_file())
    assert times == [400] * 4
    data = replace(obj, mode="pingpong").as_file()
    frames, _ = gif.read(data)
    assert [f.data for f in frames] == [own[i].data for i in (0, 1, 2, 3, 2, 1)]
    assert b"NETSCAPE2.0" in data and b"NETSCAPE2.0" not in replace(obj, mode="once").as_file()
    frames, _ = gif.read(replace(obj, hold=True).as_file())
    assert [f.data for f in frames] == [own[0].data]


def test_s1_the_scale_makes_each_pixel_a_whole_block():
    d = Driver().open_sample(6)
    obj = replace(d.obj("slime1"), mode="loop", speed=0, hold=False)
    frames, _ = gif.read(obj.as_file(3))
    own, _ = gif.read(obj.asset.data)
    assert frames[0].size == (48, 48) and frames[2].data == own[2].resize(48, 48).data


# -- Stage 1: where Export GIF is found --------------------------------------------------------
def test_s1_save_a_gif_as_a_file_from_the_file_menu():
    d = with_export_files().open_sample(6)
    obj = slime(d)
    d.key("Alt+f", "e", "g")
    assert isinstance(d.app.stack.top, FileDialog) and d.app.stack.top.name == "pitch-gif2"
    d.key("Tab").type("e").key("Enter", "Tab", "Right", "Enter")         # into export/, at 2x
    data = d.platform.files[EXPORT + "/pitch-gif2.gif"]
    assert gif.read(data)[0][0].size == (32, 32) and d.top_name == "Editor"
    assert gif.read(data)[0][0].data == gif.read(obj.as_file(2))[0][0].data


def test_s1_export_gif_is_gray_in_the_file_menu_unless_a_gif_is_selected():
    d = Driver().open_sample(6)
    gray = lambda: {i.plain: i.disabled for i in menus.submenu(d.app.editor, "export") if i}
    assert gray()["Selected GIF..."]
    slime(d)
    assert not gray()["Selected GIF..."]


def test_s1_save_a_gif_as_a_file_from_its_right_click_menu_and_the_object_menu():
    d = Driver().open_sample(6)
    x, y = d.pixel_of("slime1")
    d.right_click(x, y).key("i")                                     # Image
    assert "Export GIF..." in labels(d.app.stack.top.top.items)
    d.key("Esc", "Esc").key("Alt+o", "i")
    assert "Export GIF..." in labels(d.app.stack.top.top.items)
    d.key("Esc", "Esc", "Esc").click(150, 10)                        # a text: no GIF entries
    d.right_click(*d.pixel_of("title"))
    assert "file.export_gif" not in menu_names(d.app.stack.top.top.items)


def test_s1_a_file_of_that_name_already_there_is_asked_about_first():
    d = with_export_files().open_sample(6)
    d.platform.files[EXPORT + "/pitch-gif2.gif"] = b"older"
    slime(d)
    d.key("Alt+f", "e", "g", "Tab").type("e").key("Enter", "Tab", "Enter")
    assert isinstance(d.app.stack.top, MessageBox) and "pitch-gif2.gif already exists. Replace it?" in d.app.stack.top.text
    d.key("c")
    assert d.platform.files[EXPORT + "/pitch-gif2.gif"] == b"older"
    d.key("Enter", "r")
    assert d.platform.files[EXPORT + "/pitch-gif2.gif"] == d.obj("slime2").as_file(1)


# -- Stage 2: the object keeps edited frames; format 3 --------------------------------------------
def edited(g, n=1, color=(255, 124, 92, 255)):
    """`g` with frame n's top row painted, as the first edit leaves it."""
    f = g.frames()
    cel = bytes(color) * f.w + f.cels[n][4 * f.w:]
    return g.with_cel(n, cel)


def test_s2_a_gif_never_edited_stays_its_file_and_the_first_edit_takes_its_frames_out():
    d = Driver().open_sample(6)
    g = d.obj("slime1")
    assert g.edited is None and g.asset is not None and g.with_cel(2, g.frames().cels[2]) is g
    e = edited(g)
    assert e.asset is None and e.edited is not None and e.frame_count() == 4
    assert e.times() == g.times() and e.images()[0].data == g.images()[0].data
    assert e.frame_at(150) == g.frame_at(150) and e.raster(1) != g.raster(1)


def test_s2_a_change_to_one_frame_shares_every_other_frame_with_the_step_before():
    d = Driver().open_sample(6)
    e = edited(d.obj("slime1"))
    again = edited(e, 2, (1, 2, 3, 255))
    assert all(again.edited.cels[n] is e.edited.cels[n] for n in (0, 1, 3))


def test_s2_a_deck_with_an_edited_gif_saves_and_opens_to_the_same_deck():
    d = Driver().open_sample(6)
    s = d.session
    e = edited(d.obj("slime1"))
    s.commit_slide(s.current.replace_obj(e))
    data = pdeck.dumps(s.deck)
    assert pdeck.loads(data) == s.deck
    assert deck_json(data)["format"] == pdeck.FORMAT


def test_s2_the_file_of_an_edited_gif_is_no_longer_kept():
    import zipfile
    from pixeldeck.doc.deck import Deck, Slide
    d = Driver().open_sample(6)
    g = d.obj("slime1")
    alone = Deck((Slide((edited(g),)),))
    names = zipfile.ZipFile(io.BytesIO(pdeck.dumps(alone))).namelist()
    assert names == ["deck.json", "assets/" + alone.slides[0].objects[0].edited.asset.filename]


def test_s2_the_deck_with_an_edited_gif_kept_among_the_tests_opens():
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "formats")
    deck = pdeck.loads(open(os.path.join(here, "released", "edited_gif.pdeck"), "rb").read())
    g = next(o for o in deck.slides[0].objects if getattr(o, "edited", None) is not None)
    assert g.frame_count() == 5 and g.times()[-1] == 300 and (g.w, g.h) == (64, 64)


def test_s2_damaged_edited_frames_give_an_error_and_nothing_else():
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "formats")
    good = open(os.path.join(here, "released", "edited_gif.pdeck"), "rb").read()
    for mutate in (lambda o: o["edited"].update(times=[100, 100, 100]),      # 64 rows do not make 3 frames
                   lambda o: o["edited"].update(times=[]),
                   lambda o: o.pop("edited")):                                # neither file nor frames
        def change(raw):
            mutate(next(o for o in raw["slides"][0]["objects"] if "edited" in o))
        with pytest.raises(pdeck.DeckError):
            pdeck.loads(with_deck_json(good, change))


def test_s2_an_edited_gif_exports_its_own_frames_and_times():
    d = Driver().open_sample(6)
    g = replace(d.obj("slime1"), speed=0)
    e = edited(g, 3)
    e = e.with_frames(e.edited.cels, (100, 200, 300, 400))
    frames, times = gif.read(e.as_file())
    assert [f.data for f in frames] == [i.data for i in e.images()] and times == [100, 200, 300, 400]
    assert e.as_file() != g.asset.data


def test_s2_a_frame_of_too_many_colors_says_so_and_writes_nothing():
    from pixeldeck.doc.objects import Gif
    from pixeldeck.doc.objects.gif import Frames
    d = with_export_files().open_sample(6)
    plain = bytes((0, 0, 0, 255)) * 400
    rich = b"".join(bytes((n % 256, n // 256, 7, 255)) for n in range(300)) + bytes(4) * 100
    g = Gif(10, 10, 20, 20, edited=Frames(20, 20, (plain, rich), (100, 100)), id=d.session.new_id())
    d.session.commit_slide(d.session.current.add(g), {g.id})
    d.key("Alt+f", "e", "g", "Tab").type("e").key("Enter", "Tab", "Enter")
    box = d.app.stack.top
    assert isinstance(box, MessageBox)
    assert box.text == ("Frame 2 has 301 colors, including transparent, but a GIF can hold only 256. "
                        "Nothing was written.")
    assert not any(p.endswith(".gif") and "pitch-gif" in p for p in d.platform.files)


def test_a_playing_gif_is_clicked_by_a_pixel_of_any_frame_not_only_the_one_showing():
    from pixeldeck.doc.objects.base import raster_of
    d = Driver().open_sample(6).at(GIF_TIME)
    ed = d.app.editor
    for tag in ("slime1", "slime2", "slime4", "slimewide"):
        obj = d.obj(tag)
        showing = raster_of(obj, obj.frame_at(ed.elapsed()))
        x0, y0, w, h = obj.box()
        spots = [(x, y) for y in range(y0, y0 + h) for x in range(x0, x0 + w)
                 if not showing.covers(x, y)
                 and any(raster_of(obj, f).covers(x, y) for f in range(obj.frame_count()))]
        spot = next((p for p in spots if ed.hit(*p) is obj), None)
        if spot is not None:
            break
    assert spot is not None, "no GIF on slide 7 has a pixel only some frames cover"
    d.click(*spot)
    assert d.session.selected() == [obj]
    held = replace(obj, hold=True)
    assert held.hit(*spot, raster_of(held, 0)) == raster_of(held, 0).covers(*spot)   # held: the frame shown


# -- Stage 3: editing the frames on the slide ------------------------------------------------------
def gif_with_holes(**kw):
    """A playing GIF of 4 frames, 13x9, whose pixels are opaque, semi-transparent
    or fully transparent at random. The 3x3 pixels in its top-left corner
    are fully transparent in every frame."""
    import random
    from pixeldeck.doc.objects.gif import Frames, Gif
    rand = random.Random(3)
    w, h, n = 13, 9, 4

    def cel():
        return bytes(b for k in range(w * h) for b in
                     ((0, 0, 0, 0) if (k % w < 3 and k // w < 3) or rand.random() < 0.5
                      else (rand.randrange(256), 9, 9, rand.choice((255, 255, 128, 1)))))
    g = Gif(7, 5, w, h, edited=Frames(w, h, tuple(cel() for _ in range(n)), (40,) * n), id=1)
    return replace(g, **kw)


@pytest.mark.parametrize("kw", [
    {}, {"w": 39, "h": 27}, {"w": 7, "h": 5}, {"w": 29, "h": 11}, {"angle": 90, "w": 26, "h": 18},
    {"flip": True, "w": 26, "h": 18}, {"angle": 15, "w": 26, "h": 18},
    {"w": 26, "h": 18, "quad": (0.1, 0, 1, 0.2, 0.9, 1, 0, 0.8)},
    {"interp": "linear", "w": 26, "h": 18}, {"interp": "linear", "angle": 15, "w": 30, "h": 20},
    {"grown": 0}, {"grown": 30}, {"grown": 90}],
    ids=["1x", "3x", "smaller", "odd size", "quarter rotation", "mirrored", "15 degrees", "distorted",
         "linear", "linear at 15 degrees", "grown", "grown at 30 degrees", "grown at 90 degrees"])
def test_a_playing_gif_is_hit_on_exactly_the_pixels_that_its_frames_draw_together(kw):
    """The "grown" cases are the GIF grown by a stroke past its edge: at
    fractional positions, pinned (`at_geometry`), and at that angle."""
    from pixeldeck.doc.objects.base import raster_of
    from pixeldeck.doc.objects.gif import ANY_FRAME
    if "grown" in kw:
        g = gif_with_holes().at_geometry(7.5, 5.25, 26.5, 18.0, 20.75, 14.25, kw["grown"])
        assert g.pinned()
    else:
        g = gif_with_holes(**kw)
    together = set().union(*(raster_of(g, f).pixels() for f in range(g.frame_count())))
    assert raster_of(g, ANY_FRAME).pixels() == together
    x0, y0, bw, bh = g.box()
    assert all(g.hit(x, y, raster_of(g, 0)) == ((x, y) in together)
               for y in range(y0 - 1, y0 + bh + 1) for x in range(x0 - 1, x0 + bw + 1))


def test_hovering_over_a_pixel_that_every_frame_leaves_clear_draws_only_the_frame_shown(monkeypatch):
    """The hover strobe asks what a click would select, on every frame that
    is drawn. That check used to draw every frame of a playing GIF wherever
    no frame had a pixel. A GIF too large for the cache then drew all of its
    frames again for each frame shown. Here the cache keeps one drawing."""
    from pixeldeck.doc.deck import Deck, Slide
    from pixeldeck.doc.objects import base
    from pixeldeck.doc.objects.gif import Gif
    from pixeldeck.pixels.cache import Cache
    g = gif_with_holes(w=26, h=18)
    d = Driver().open(Deck(slides=(Slide(objects=(g,)),)))
    monkeypatch.setattr(base, "_rasters", Cache(1, base._rasters.weigh))
    drawn = [[]]
    raster = Gif.raster
    monkeypatch.setattr(Gif, "raster", lambda self, frame=0: drawn[-1].append(frame) or raster(self, frame))
    d.move(8, 6)                                # the GIF's top-left corner, clear in every frame
    assert d.app.editor.view.to_slide(8, 6) == (8, 6) and d.app.editor.hit(8, 6) is None
    drawn = []
    for t in range(1000, 1400, 20):
        drawn.append([])
        d.at(t).frame()
    assert all(len({f for f in frames if f != "any"}) == 1 for frames in drawn), drawn


GIF_TIME = 1200           # slime2 shows its second frame then (scenarios.py)


def editing(tag="slime2", how="Enter"):
    """Slide 7 with one of its GIFs selected at GIF_TIME and its frames edited."""
    d = Driver().open_sample(6).click_on(tag).at(GIF_TIME)
    if how == "Enter":
        d.key("Enter")
    return d


def ge(d):
    return d.app.editor.gif_editing


def kept(d, tag="slime2"):
    return d.session.deck.slides[6].find(d.ids(tag)[0])


def bar_click(d, part):
    _box, parts = ge(d).bar()
    x, y, w, h = parts[part]
    return d.click(x + w // 2, y + h // 2)


def inside_gif(d, dx=2, dy=5):
    """A canvas point on the frame being drawn in."""
    bx, by, _bw, _bh = d.app.editor.view.box(ge(d).working.box())
    return bx + dx, by + dy


def test_s3_change_a_gif_enter_or_a_double_click_starts_editing_on_the_frame_showing():
    d = editing()
    assert ge(d) is not None and ge(d).working.frame == 1 and d.session.tool == "pencil"
    d.key("Esc")
    assert ge(d) is None and d.session.tool == "select"
    d = Driver().open_sample(6).at(GIF_TIME)
    x, y = d.pixel_of("slime2")
    d.click(x, y).click(x, y)
    assert ge(d) is not None


def test_s3_change_a_gif_its_right_click_menu_the_object_menu_and_its_help_say_how():
    d = Driver().open_sample(6)
    x, y = d.pixel_of("slime1")
    d.right_click(x, y).key("i", "e")                                # Image > Frames
    items = {i.plain: i for i in d.app.stack.top.levels[-1].items if i}
    assert items["Edit frames"].key == "Enter" and "Next frame" in items     # the right-click menu has Frames
    d.key("m")
    assert ge(d) is not None and d.top_name == "Editor"
    d.key("Esc").key("Alt+o", "i", "e")
    menu = {i.plain: i for i in d.app.stack.top.levels[-1].items if i}
    assert menu["Edit frames"].key == "Enter" and not menu["Edit frames"].disabled
    d.key("Esc", "Esc", "Esc", "Esc").explain_selected()        # out of the menus, then the bar hidden
    assert ("Enter", "edit frames") in d.app.stack.top.keys


def test_s3_know_they_are_editing_the_gif_stops_and_the_screen_says_so():
    d = editing()
    ed = d.app.editor
    assert ed.status.text() == "GIF 16x16 FRAME 2/4 100ms"
    assert ed.status.note() == "EDITING GIF" and ed.status.note_keys() == [("Esc", "done")]
    before = d.frame()
    d.at(GIF_TIME + 5000)
    assert ed.status.text() == "GIF 16x16 FRAME 2/4 100ms"        # stopped
    assert ("Esc", "done") in ed.status.hint()


def test_s3_it_is_shown_pixel_for_pixel_and_upright_and_goes_back_to_how_it_was_placed():
    d = editing("slime4")                                      # 64x64: four times its own size
    w = ge(d).working
    assert (w.w, w.h) == (16, 16) and w.middle() == kept(d, "slime4").middle()
    d.key("Ctrl+r")                                            # nothing chosen: from inside, nothing rotates
    assert ge(d) is not None and kept(d, "slime4").angle == 0
    d.key("Esc", "Ctrl+r")                                     # stepped out: the GIF rotates, as it was placed
    g = kept(d, "slime4")
    assert ge(d) is None and (g.w, g.h) == (64, 64) and g.angle == 90


def test_s3_entering_and_leaving_changes_nothing():
    d = editing()
    before = d.session.deck
    d.key(".", ".", ",", "Space", "Space", "Esc")
    assert d.session.deck is before and kept(d).edited is None and not d.session.history.undo_stack


def test_s3_see_another_frame_with_the_keys_the_bar_and_the_menu_going_round_at_the_ends():
    d = editing()
    d.key(".")
    assert ge(d).working.frame == 2
    d.key(".", ".")
    assert ge(d).working.frame == 0
    d.key(",")
    assert ge(d).working.frame == 3
    bar_click(d, "previous")
    assert ge(d).working.frame == 2
    bar_click(d, "next")
    assert ge(d).working.frame == 3
    d.key("Alt+o", "i", "e", "n")
    assert ge(d) is not None and ge(d).working.frame == 0


def test_s3_frame_keys_on_a_gif_that_is_not_edited_start_the_editing_first():
    d = Driver().open_sample(6).click_on("slime2").at(GIF_TIME)
    d.key(".")
    assert ge(d) is not None and ge(d).working.frame == 2


def test_s3_see_it_move_the_bar_and_the_menu_play_it_with_every_frame_where_the_gif_is_and_stop_it_on_the_frame_showing():
    from pixeldeck.doc.objects import raster_of
    d = editing()
    bar_click(d, "play")
    assert ge(d).playing and d.session.working.animates()
    w = d.session.working
    x, y = w.gif_box()[:2]
    assert (x, y) != (0, 0)                                   # drawn at the corner and moved back (raster_of)
    for k in range(w.frame_count()):
        own = w.gif.images()[k]
        x0, y0, x1, y1 = raster_of(w, k).bounds()
        assert x <= x0 and y <= y0 and x1 <= x + own.w and y1 <= y + own.h, k
    d.at(GIF_TIME + 800 * 2)                                   # slime2 is eight times slower: 800 ms a frame
    shown = ge(d).shown_frame()
    d.move(160, 20)                                            # off the bar, whose buttons have hints of their own
    assert d.app.editor.status.hint() == [(",.", "frame"), ("/", "time"), ("Space", "preview"), ("Esc", "done"),
                                   ("?", "help")]
    bar_click(d, "play")
    assert not ge(d).playing and ge(d).working.frame == shown
    d.key("Alt+o", "i", "e")
    play = next(i for i in d.app.stack.top.levels[-1].items if i and i.plain == "Play")
    assert play.key == "" and not play.check                  # no key: Space previews


def test_s3_the_pencil_draws_in_the_frame_and_each_stroke_is_one_undo_step():
    d = editing()
    d.drag(inside_gif(d), inside_gif(d, 8, 5))
    d.drag(inside_gif(d, 2, 9), inside_gif(d, 8, 9))
    g = kept(d)
    assert g.edited is not None and g.asset is None and len(d.session.history.undo_stack) == 2
    d.key("Ctrl+z")
    assert ge(d) is not None and len(d.session.history.undo_stack) == 1
    d.key("Ctrl+z")
    assert ge(d) is not None and kept(d).edited is None       # back to the file it was
    d.key("Ctrl+y")
    assert kept(d).edited is not None


def test_s3_a_stroke_past_the_gifs_edge_grows_every_frame_as_a_bitmap_grows():
    """It is not cut off at the GIF's edge."""
    d = editing()
    before = kept(d)
    old = before.frames()
    bx, by, bw, bh = d.app.editor.view.box(ge(d).working.box())
    d.drag((bx - 6, by + 3), (bx + bw + 6, by + 3))
    g = kept(d)
    assert g.source_size() == (29, 16) and g.frame_count() == 4 and len(d.session.history.undo_stack) == 1
    f = g.frames()
    shown = ge(d).working.frame
    for k, (o, n) in enumerate(zip(old.cels, f.cels)):
        if k == shown:
            continue                                           # the frame drawn in has the stroke
        for y in range(16):                                    # the others: where they were, clear round
            assert n[4 * (29 * y + 6):4 * (29 * y + 22)] == o[64 * y:64 * (y + 1)]
            assert n[4 * 29 * y:4 * (29 * y + 6)] == bytes(24) and n[4 * (29 * y + 22):4 * 29 * (y + 1)] == bytes(28)
    d.drag((bx - 9, by - 9), (bx - 7, by - 7))                 # all outside: it grows to hold it too
    assert kept(d).source_size() == (32, 25) and len(d.session.history.undo_stack) == 2
    d.key("Ctrl+z", "Ctrl+z")
    assert kept(d).source_size() == (16, 16) and kept(d).frames() == old


@pytest.mark.parametrize("past", ["right", "left"])
def test_s3_a_stretched_gif_grown_by_a_stroke_stays_where_it_is_drawn_in(past):
    """slime2 is twice its own size: grown, its middle moves, but the frame
    shown pixel for pixel stays put, the dot under the pointer, as a bitmap
    drawn in does; a step to another frame keeps the place too. Undo puts
    it back about the GIF's middle."""
    d = editing()
    ed = d.app.editor
    x, y, w, h = ge(d).working.box()
    dot = (x + w + 9, y + 8) if past == "right" else (x - 9, y - 4)
    d.click(*ed.view.pt(*dot))
    f = ge(d).working
    assert kept(d).source_size() == ((26, 16) if past == "right" else (25, 20))
    assert (f.x, f.y) == ((x, y) if past == "right" else dot)              # it grew, and did not move
    assert f.rgba[4 * ((dot[1] - f.y) * f.src_w + dot[0] - f.x) + 3] == 255   # the dot is where it was put
    at = f.box()
    d.key(".")
    assert ge(d).working.box() == at
    d.key(",", "Ctrl+z")
    assert ge(d).working.box() == (x, y, w, h)


def test_s3_the_fill_tool_floods_in_the_frame():
    d = editing()
    d.key("f")                                                 # the Floodfill tool works too,
    assert d.session.tool == "fill" and ge(d) is not None      # and the editing goes on
    d.click(*inside_gif(d, 1, 1))
    assert kept(d).edited is not None
    d.key("p")
    assert d.session.tool == "pencil" and ge(d) is not None    # and back
    d.key("Esc")
    assert d.session.tool == "select" and ge(d) is None        # the tool there was before


def test_s3_fill_chosen_with_a_gif_selected_edits_its_frames():
    d = Driver().open_sample(6).click_on("slime2").at(GIF_TIME).key("f")
    assert ge(d) is not None and d.session.tool == "fill"
    d.key("Esc")                                               # the GIF stays selected, but is no bitmap
    assert ge(d) is None and d.session.tool == "select" and d.session.selected()


def test_s3_add_a_frame_with_the_bar_and_the_menu():
    d = editing()
    bar_click(d, "add")
    assert kept(d).frame_count() == 5 and ge(d).working.frame == 2
    assert kept(d).edited.cels[1] == kept(d).edited.cels[2]
    d.key("Alt+o", "i", "a")                                   # Image > Add frame
    assert kept(d).frame_count() == 6 and ge(d).working.frame == 3


def test_s3_remove_and_reorder_frames_from_the_menu():
    d = editing()
    cels = kept(d).frames().cels
    d.key("Alt+o", "i", "e", "e")                                   # Move earlier
    assert kept(d).edited.cels == (cels[1], cels[0], cels[2], cels[3]) and ge(d).working.frame == 0
    d.key("Alt+o", "i", "e", "l")
    assert kept(d).edited.cels == cels and ge(d).working.frame == 1
    d.key("Alt+o", "i", "e", "r")
    assert kept(d).edited.cels == (cels[0], cels[2], cels[3]) and ge(d).working.frame == 1


def test_s3_change_the_speed_of_one_frame_from_the_menu_and_the_readout_follows():
    d = editing()
    d.key("Alt+o", "i", "e", "t", "Backspace", "Backspace", "Backspace")
    d.type("250x")                                             # only digits are typed
    assert d.app.editor.status.text() == "GIF 16x16 FRAME 2/4 250ms"
    d.key("Enter")
    assert kept(d).times() == [100, 250, 100, 100] and ge(d) is not None


def test_s3_a_gif_left_with_one_frame_is_a_bitmap():
    d = editing()
    d.key("Alt+o", "i", "e", "r", times=3)
    assert kept(d).KIND == "BITMAP" and ge(d) is not None
    d.key("Esc")
    assert d.session.selected()[0].KIND == "BITMAP"


def test_s3_a_key_that_belongs_to_something_else_ends_the_editing_and_does_what_it_does():
    d = editing()
    d.drag(inside_gif(d), inside_gif(d, 8, 5))
    d.key("PgDn")
    assert ge(d) is None and d.session.slide_no == 7 and d.session.deck.slides[6].find(d.ids("slime2", 6)[0]).edited


def test_s3_the_menu_bar_does_not_end_the_editing():
    d = editing()
    d.hold("Alt").release("Alt")
    d.key("Alt+o", "Esc")
    assert ge(d) is not None and d.top_name == "Editor"


def test_s3_learn_what_it_is_the_help_pointer_explains_each_part_of_the_bar_and_the_note():
    d = editing()
    d.key("?")
    assert d.top_name == "HelpPointer" and ge(d) is not None
    _box, parts = ge(d).bar()
    for part, topic in (("previous", "PREVIOUS FRAME"), ("next", "NEXT FRAME"), ("count", None),
                        ("play", "PLAY"), ("add", "ADD FRAME")):
        x, y, w, h = parts[part]
        name, _title = d.app.thing_at(x + w // 2, y + h // 2)
        assert name == {"previous": "frame.previous", "next": "frame.next", "count": "frame.list",
                        "play": "frame.play", "add": "frame.add"}[part]
    x, y = inside_gif(d)
    assert d.app.thing_at(x, y)[0] == "gif.editing"
    note = [b for b, n in d.app.editor.regions() if n == "region.gif_note"][0]
    assert d.app.thing_at(note[0] + 2, note[1] + 2)[0] == "region.gif_note"
    bx, by, bw, bh = parts["add"]
    d.click(bx + 2, by + 2)
    assert d.top_name == "HelpBox" and d.app.stack.top.title == "ADD FRAME"


def test_s3_the_hint_line_names_the_key_of_a_part_of_the_bar_and_never_says_click():
    """No part says `Click:` and what it does."""
    from pixeldeck.editor.gifedit import KEYS_HINT
    d = editing()
    _box, parts = ge(d).bar()
    for part, says in (("previous", [(",", "previous frame"), ("?", "help")]),
                       ("next", [(".", "next frame"), ("?", "help")]),
                       ("time", [("/", "frame time"), ("?", "help")]),
                       ("count", KEYS_HINT), ("play", KEYS_HINT), ("add", KEYS_HINT)):   # no key: the keys
        x, y, w, h = parts[part]
        d.move(x + w // 2, y + h // 2)
        assert d.app.editor.status.hint() == says, part
        assert d.app.pointer_kind() == "arrow"


def test_s3_the_bar_stays_on_the_screen():
    d = Driver().open_sample(6)
    s = d.session
    g = replace(kept(d, "slime1"), y=170, x=-10, w=16, h=16)      # at the bottom-left corner
    s.commit_slide(s.current.replace_obj(g), {g.id})
    d.key("Enter")
    (x, y, w, h), _parts = ge(d).bar()
    assert x >= 1 and y + h <= 180 - 11 and y >= 1


# -- Stage 4: the frame list ------------------------------------------------------------------------
def frame_list(d):
    bar_click(d, "count")
    assert d.top_name == "FrameList"
    return d.app.stack.top


def test_s4_see_every_frame_at_once_from_the_bar_and_from_the_menu():
    d = editing()
    layer = frame_list(d)
    assert layer.current == 1 and layer.count() == 4
    d.key("Esc")
    assert d.top_name == "Editor" and ge(d) is not None
    d.key("Alt+o", "i", "e", "i")
    assert d.top_name == "FrameList"


def test_s4_the_keys_highlight_a_frame_and_enter_goes_to_it():
    d = editing()
    layer = frame_list(d)
    d.key("Down", "Down")
    assert layer.current == 3
    d.key("Home")
    assert layer.current == 0
    d.key("End", "Enter")
    assert d.top_name == "Editor" and ge(d).working.frame == 3


def test_s4_a_click_highlights_and_a_click_on_the_highlighted_row_goes_to_it():
    d = editing()
    layer = frame_list(d)
    d.app.frame()
    x, y, w, h = layer.rows[0]
    d.click(x + 5, y + 2)
    assert layer.current == 0 and d.top_name == "FrameList"
    d.click(x + 5, y + 2)
    assert d.top_name == "Editor" and ge(d).working.frame == 0


def test_s4_ctrl_arrows_move_the_highlighted_frame():
    d = editing()
    cels = kept(d).frames().cels
    layer = frame_list(d)
    d.key("Ctrl+Down")
    assert layer.current == 2 and kept(d).edited.cels == (cels[0], cels[2], cels[1], cels[3])
    d.key("Ctrl+Up", "Ctrl+Up", "Ctrl+Up")
    assert layer.current == 0 and kept(d).edited.cels[0] == cels[1]


def test_s4_add_remove_and_time_from_the_lists_letters():
    d = editing()
    layer = frame_list(d)
    d.key("Up", "a")                                           # a copy of frame 1, after it
    assert kept(d).frame_count() == 5 and layer.current == 1
    d.key("r")
    assert kept(d).frame_count() == 4
    d.key("t", "Backspace", "Backspace", "Backspace")
    d.type("70").key("Enter")
    assert kept(d).times()[layer.current] == 70 and d.top_name == "FrameList"
    d.key("l", "Backspace", "Backspace", "Backspace", "Backspace")
    d.type("250").key("Enter")
    assert kept(d).times() == [250] * 4
    assert len(d.session.history.undo_stack) == 4                 # each one undo step
    d.key("Esc", "Ctrl+z")
    assert kept(d).times() == [100, 70, 100, 100] and ge(d) is not None


def test_s4_a_time_is_kept_to_tens_between_20_ms_and_a_minute():
    from pixeldeck.editor.gifedit import typed_ms
    assert [typed_ms(t) for t in ("125", "5", "0", "99999", "")] == [130, 20, 20, 60000, None]


def test_s4_its_hint_line_and_letters_and_help():
    from pixeldeck.editor.dialogs.slides import FRAME_LETTERS
    from pixeldeck.editor.actions import ACTIONS
    from pixeldeck.ui.widgets import hot_letter
    assert [hot_letter(ACTIONS[n].label) for n in FRAME_LETTERS] == ["A", "R", "T", "L", "B"]
    d = editing()
    frame_list(d)
    d.key("?")
    assert d.top_name == "HelpBox" and d.app.stack.top.title == "FRAME LIST"


# -- Stage 5: Animate ------------------------------------------------------------------------------------
def animating():
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen0")
    d.click(x, y)
    return d, d.session.selected()[0]


def test_s5_make_an_animation_a_bitmaps_menus_have_add_frame_and_edit_frames_and_its_help_says_so():
    d, pic = animating()
    x, y = d.pixel_of("pen0")
    d.right_click(x, y).key("i")                                     # Image
    items = {i.plain: i for i in d.app.stack.top.levels[-1].items if i}
    assert "Add frame" in items and "Animate" not in items and "GIF playback..." not in items
    d.key("e")                                                       # Frames: Edit frames alone
    assert [i.plain for i in d.app.stack.top.levels[-1].items if i] == ["Edit frames"]
    assert d.app.stack.top.levels[-1].items[0].key == ""             # a bitmap's Enter draws in it
    d.key("Esc", "Esc", "Esc", "Alt+o", "i")
    menu = {i.plain: i for i in d.app.stack.top.levels[-1].items if i}
    assert not menu["Add frame"].disabled and menu["GIF playback..."].disabled
    d.key("e")
    sub = {i.plain: i for i in d.app.stack.top.levels[-1].items if i}
    assert not sub["Edit frames"].disabled and sub["Next frame"].disabled and sub["Remove frame"].disabled
    d.key("Esc", "Esc", "Esc", "Esc").explain_selected()        # out of the menus, then the bar hidden
    assert ("Enter", "draw in it") in d.app.stack.top.keys and "second frame converts it into a GIF" in d.app.stack.top.text


def test_enter_on_a_bitmap_draws_in_it_as_a_double_click_does_and_it_stays_a_bitmap():
    d, pic = animating()
    d.key("Enter")
    assert d.session.tool == "pencil" and ge(d) is None and d.app.editor.sketching is not None
    assert d.session.deck.slides[4].find(pic.id).KIND == "BITMAP"
    d, pic = animating()
    d.key("Alt+o", "i", "e")                                         # Edit frames shows no Enter for it
    assert d.app.stack.top.levels[-1].items[0].key == ""
    d = Driver().open_sample(6).click_on("slime1").key("Alt+o", "i", "e")
    assert d.app.stack.top.levels[-1].items[0].key == "Enter"


def test_s5_a_bitmap_is_edited_as_a_gif_of_one_frame_and_a_second_frame_makes_it_a_gif():
    d, pic = animating()
    d.key("Alt+o", "i", "e", "m")                                    # Edit frames, from the menu
    assert ge(d) is not None and d.app.editor.status.text() == "GIF 131x11 FRAME 1/1 100ms"
    assert ge(d).frame_bar.count_text() == "1/1"
    d.key("Esc")
    assert d.session.deck.slides[4].find(pic.id) == pic and not d.session.history.undo_stack
    d.key("Alt+o", "i", "e", "m")
    bar_click(d, "add")
    g = d.session.deck.slides[4].find(pic.id)
    assert g.KIND == "GIF" and g.frame_count() == 2 and g.box() == pic.box()
    d.key("Alt+o", "i", "e", "r")
    assert d.session.deck.slides[4].find(pic.id).KIND == "BITMAP"


def test_s5_add_frame_on_a_selected_bitmap_animates_it_and_gives_it_its_second_frame():
    d, pic = animating()
    d.key("Alt+o", "i", "a")                                   # Image > Add frame
    g = d.session.deck.slides[4].find(pic.id)
    assert g.KIND == "GIF" and g.frame_count() == 2 and g.box() == pic.box() and ge(d) is not None
    d.key("Ctrl+z")
    assert d.session.deck.slides[4].find(pic.id) == pic


def sketch_animated(*keys):
    """A new deck with a Pencil stroke, made a GIF by Object > Image > Add
    frame while the Pencil draws in the stroke's bitmap, then `keys`."""
    d = Driver()
    d.key("p").drag((100, 50), (140, 90)).key("Esc")
    d.key("Alt+o", "i", "a", *keys)
    assert ge(d) is not None
    return d


def draws_in_the_bitmap(d):
    """The bitmap is selected, the Pencil is active, and a stroke draws in
    the bitmap."""
    d.app.frame()
    bm = d.session.selected()
    assert d.top_name == "Editor" and ge(d) is None
    assert [o.KIND for o in bm] == ["BITMAP"] and d.session.tool == "pencil"
    d.drag((115, 60), (120, 85))
    objs = d.session.slide.objects
    assert [o.KIND for o in objs] == ["BITMAP"] and objs[0].id == bm[0].id and objs[0].rgba != bm[0].rgba


def test_s5_add_frame_while_drawing_in_a_bitmap_keeps_the_drawing_and_its_undo_draws_in_the_bitmap_again():
    d, pic = animating()
    x, y = d.pixel_of("pen0")
    d.key("p").drag((x + 2, y + 2), (x + 6, y + 3))
    d.key("Alt+o", "i", "a")
    g = d.session.deck.slides[4].find(pic.id)
    assert g.KIND == "GIF" and g.frame_count() == 2 and g.raster() != pic.raster()
    d = sketch_animated()                                      # a stroke in the frame, then undo twice
    d.drag((105, 52), (145, 95)).key("Ctrl+z", "Ctrl+z")
    draws_in_the_bitmap(d)
    for keys in ([","], ["."], ["Esc", "Enter"]):              # other keys first, then undo
        d = sketch_animated(*keys).key("Ctrl+z")
        draws_in_the_bitmap(d)
    d = sketch_animated().key("Ctrl+z")                        # a redo ends the drawing in the bitmap
    d.app.frame()
    d.key("Ctrl+y").app.frame()
    assert [o.KIND for o in d.session.slide.objects] == ["GIF"] and d.top_name == "Editor"

def test_s5_a_stretched_bitmap_animated_keeps_its_place_and_size():
    d, pic = animating()
    s = d.session
    big = replace(pic, w=pic.src_w * 2, h=pic.src_h * 2, angle=90)
    s.commit_slide(s.current.replace_obj(big), {big.id})
    d.key("Alt+o", "i", "e", "m")
    assert (ge(d).working.w, ge(d).working.h) == (pic.src_w, pic.src_h)
    bar_click(d, "add")
    d.key("Esc")
    g = s.deck.slides[4].find(pic.id)
    assert g.KIND == "GIF" and (g.w, g.h, g.angle) == (big.w, big.h, 90) and g.box() == big.box()


def test_the_object_menu_fits_without_scrolling_and_frames_is_in_its_image_submenu():
    d = editing()
    d.key("Alt+o")
    level = d.app.stack.top.top
    assert level.window() == (0, len(level.items))              # no ▾ more
    d.key("i", "e")                                            # Image > Frames
    names = [i.plain if i else None for i in d.app.stack.top.levels[-1].items]
    assert names[:3] == ["Edit frames", None, "Next frame"] and "Add frame" not in names


# -- A GIF's walls: the canvas of every frame -------------------------------------------------------------
def test_dragging_a_wall_makes_the_canvas_of_every_frame_bigger_without_stretching():
    d = editing()
    before = kept(d).frames()
    bx, by, bw, bh = ge(d).working.box()
    d.drag((bx + bw - 1, by + 8), (bx + bw + 4, by + 8))       # the right wall, 5 out
    d.drag((bx + 5, by), (bx + 5, by - 3))                     # the top wall, 3 up
    f = kept(d).edited
    assert (f.w, f.h) == (21, 19) and len(f.cels) == 4 and f.times == before.times
    for old, new in zip(before.cels, f.cels):                  # every frame: its pixels where they were
        for y in range(16):
            assert new[4 * 21 * (y + 3):4 * 21 * (y + 3) + 64] == old[64 * y:64 * (y + 1)]
            assert new[4 * 21 * (y + 3) + 64:4 * 21 * (y + 4)] == bytes(20)      # clear where it grew
        assert new[:4 * 21 * 3] == bytes(4 * 21 * 3)
    assert len(d.session.history.undo_stack) == 2 and ge(d) is not None
    d.key("Ctrl+z", "Ctrl+z")
    assert kept(d).edited is None                              # the file it was, again


def test_dragging_a_wall_in_cuts_every_frame_off():
    d = editing()
    before = kept(d).frames()
    bx, by, bw, bh = ge(d).working.box()
    d.drag((bx, by + 8), (bx + 6, by + 8))                     # the left wall, 6 in
    f = kept(d).edited
    assert (f.w, f.h) == (10, 16)
    assert all(new[:40] == old[24:64] for old, new in zip(before.cels, f.cels))


def test_a_wall_of_a_stretched_gif_keeps_its_old_pixels_where_they_were_on_the_slide():
    from pixeldeck.doc.objects import raster_of
    d = editing("slime4")                                      # four times its own size
    g = kept(d, "slime4")
    bx, by, bw, bh = ge(d).working.box()
    d.drag((bx + bw - 1, by + 8), (bx + bw + 9, by + 8))       # 10 of its own pixels wider
    d.key("Esc")
    new = kept(d, "slime4")
    assert (new.x, new.y, new.w, new.h) == (g.x, g.y, g.w + 40, g.h) and new.source_size() == (26, 16)
    old_pixels, new_pixels = dict(raster_of(g, 1).pixels()), dict(raster_of(new, 1).pixels())
    assert old_pixels and all(new_pixels.get(p) == c for p, c in old_pixels.items())


def test_a_stroke_still_stops_at_the_wall_and_the_wall_is_shown_by_the_resize_pointer():
    d = editing()
    bx, by, bw, bh = d.app.editor.view.box(ge(d).working.box())
    d.move(bx + bw - 1, by + 8)
    assert d.app.pointer_kind() == "wall_e"
    d.move(bx + 8, by + 8)
    assert d.app.pointer_kind() == "tip"


# -- The hint line and the readout keep out of the way --------------------------------------------------
def boxes_of(d):
    """(the hint line's box, the readout's and note's boxes), as drawn."""
    from pixeldeck.ui.widgets import hint_line_box
    ed = d.app.editor
    d.frame()
    hint = ed.status.hint()
    return (hint_line_box(hint, 8, *ed.status.hint_corner()) if hint else None,
            ed.status.boxes(*ed.status.corner()))


def overlap(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def test_nothing_covers_a_gif_being_edited_at_the_bottom_of_the_slide_and_nothing_overlaps_around_a_large_gif():
    for x in (8, 150, 290):
        d = Driver().open_sample(6)
        s = d.session
        g = replace(kept(d, "slime4"), x=x, y=160, w=16, h=16)
        s.commit_slide(s.current.replace_obj(g), {g.id})
        d.at(GIF_TIME).key("Enter").move(160, 60)
        ed = d.app.editor
        hint, status = boxes_of(d)
        bar = ge(d).bar()[0]
        frame = ed.view.box(ge(d).working.box())
        assert bar[1] + bar[3] <= 180 and bar[0] >= 0 and bar[0] + bar[2] <= 320
        for part in [hint] + status:
            assert not overlap(part, frame) and not overlap(part, bar), (x, part)
        assert not any(overlap(hint, b) for b in status)
    # A GIF too large to leave a corner free: the frame bar is placed first,
    # and the hint line and the readout are pushed apart from it and from
    # each other.
    from pixeldeck.doc.objects import Gif
    from pixeldeck.doc.objects.gif import Frames
    for gw, gh, gx, gy in ((200, 180, 60, 0), (320, 180, 0, 0), (300, 170, 0, 10), (120, 175, 200, 5)):
        d = Driver()
        s = d.session
        cel = bytes((90, 140, 90, 255)) * (gw * gh)
        g = Gif(gx, gy, gw, gh, edited=Frames(gw, gh, (cel, cel), (100, 100)), id=s.new_id())
        s.commit_slide(s.current.add(g), {g.id})
        d.key("Enter")
        for pointer in ((10, 10), (160, 4), (300, 170), (20, 175), (160, 90)):
            d.move(*pointer)
            hint, status = boxes_of(d)
            parts = [hint, ge(d).bar()[0]] + status
            assert not any(overlap(a, b) for i, a in enumerate(parts) for b in parts[i + 1:]), (gw, gh, pointer)


def test_the_hint_line_leaves_its_corner_for_the_pointer_and_comes_back():
    d = Driver().open_sample(4)
    d.key("g").click(100, 60).click(140, 80)                   # a polygon in progress: a hint line
    ed = d.app.editor
    d.move(160, 90)
    assert ed.status.hint_at == "sw"
    d.move(20, 166)                                            # within 8 px of it
    assert ed.status.hint_at == "nw" and boxes_of(d)[0][1] == 0
    d.move(20, 150)                                            # not yet 24 px clear of its home
    assert ed.status.hint_at == "nw"
    d.move(20, 140)
    assert ed.status.hint_at == "sw"
    hint, status = boxes_of(d)
    assert not any(overlap(hint, b) for b in status)


def test_the_hint_line_goes_below_the_menu_bar_when_that_shows():
    d = Driver().open_sample(4)
    d.key("g").click(100, 60).click(140, 80).move(20, 166)
    d.hold("Alt")
    hint, status = boxes_of(d)
    assert hint[1] == 11 and not any(overlap(hint, b) for b in status)


def test_the_readout_keeps_clear_of_a_text_being_typed_in_its_corner():
    d = Driver().open_sample(4)
    d.key("t").click(250, 168).type("typing here").hold("Alt")     # the readout shows with the menu bar
    d.move(60, 40)
    _hint, status = boxes_of(d)
    text = d.session.working.box()
    assert not any(overlap(b, text) for b in status)


def test_the_help_pointers_hint_is_drawn_once_and_where_the_hint_line_is():
    d = editing()
    d.key("?")
    assert d.app.editor.status.hint() == [("Click", "explain"), ("/", "search help"), ("Esc", "cancel")]
    d.key("Esc").key("Esc").key("Esc")
    d = Driver().open_sample(4).key("?")                       # nothing selected: the help pointer
    assert d.top_name == "HelpPointer" and d.app.editor.status.hint() == [("Click", "explain"), ("/", "search help"), ("Esc", "cancel")]


def test_a_gif_dragged_smaller_is_shown_at_a_whole_fraction_of_its_size():
    d = Driver().open_sample(6).click_on("slime1")
    g = d.obj("slime1")
    x, y, w, h = g.box()
    sw, sh = g.source_size()
    d.drag((x + w - 1, y + h - 1), (x + sw // 2 - 1, y + sh // 2 - 1))     # to half its own size
    assert (d.obj("slime1").w, d.obj("slime1").h) == (sw // 2, sh // 2)


def test_interpolation_is_chosen_by_right_click_kept_in_the_file_and_blends_when_linear():
    d = Driver().open_sample(6)
    px = d.pixel_of("slimewide")
    d.click(*px)
    g = d.obj("slimewide")
    assert g.interp == "nearest"
    d.right_click(*px).key("i", "i", "l")                   # Image > Interpolation > Linear
    lin = d.obj("slimewide")
    assert lin.interp == "linear" and lin.images() == g.images()
    assert pdeck.loads(pdeck.dumps(d.session.deck)) == d.session.deck
    assert "interp" not in pdeck._object(g)                  # nearest is not written
    nearest_img = g.raster(0).to_image(g.box())
    nearest_colors = set(nearest_img.data[i:i + 4] for i in range(0, 4 * g.w * g.h, 4))
    linear_img = lin.raster(0).to_image(lin.box())
    linear_colors = set(linear_img.data[i:i + 4] for i in range(0, len(linear_img.data), 4))
    assert (g.w, g.h) != g.source_size()                     # stretched: linear makes new shades
    assert linear_colors - nearest_colors
    d.key("Ctrl+z")
    assert d.obj("slimewide").interp == "nearest"


def test_a_click_on_nearest_or_linear_picks_it_and_the_menu_stays_open_to_compare():
    from pixeldeck.ui.menu import MenuChain
    d = Driver().open_sample(6)
    px = d.pixel_of("slimewide")
    d.click(*px)
    d.right_click(*px).key("i", "i")                        # Image > Interpolation
    d.frame()                                                # lays the rows out
    sub = d.app.stack.top.top

    def click(name):
        x, y, _w, _h = sub.rows[sub.items.index(next(i for i in sub.items if i and i.name == name))]
        d.click(x + 12, y + 5)

    click("interp.linear")
    assert d.obj("slimewide").interp == "linear" and d.app.stack.top.top is sub
    assert [i.check for i in sub.items if i] == [False, True]
    click("interp.nearest")
    assert d.obj("slimewide").interp == "nearest" and d.app.stack.top.top is sub
    assert [i.check for i in sub.items if i] == [True, False]
    d.key("Down", "Space")                                   # Space picks it too
    assert d.obj("slimewide").interp == "linear" and d.app.stack.top.top is sub
    d.key("Enter")                                           # picks the highlighted one and closes
    assert not isinstance(d.app.stack.top, MenuChain) and d.obj("slimewide").interp == "linear"


def test_a_linear_gif_resizes_freely_and_a_nearest_one_in_whole_steps():
    d = Driver().open_sample(6)
    px = d.pixel_of("slime1")
    d.click(*px)
    x, y, w, h = d.obj("slime1").box()                        # 16x16, its own size
    d.drag((x + w - 1, y + h - 1), (x + w - 1 + 7, y + h - 1 + 3))
    assert d.obj("slime1").box()[2:] == (16, 16)               # nearest: 23x19 is nearer 1x than 2x
    d.right_click(*px).key("i", "i", "l")                      # Image > Interpolation > Linear
    d.drag((x + w - 1, y + h - 1), (x + w - 1 + 7, y + h - 1 + 3))
    assert d.obj("slime1").box() == (x, y, 23, 19)             # linear: exactly what was asked


# -- The frame list's backdrop: black, white or the checkerboard, each GIF's own -----------------------
def listing_frames(tag: str = "slime2", d=None) -> Driver:
    """The frame list of a slime of slide 7, drawn once."""
    d = d or Driver().open_sample(6)
    d.click_on(tag).at(1200).key("Enter")
    d.app.editor.frames.open_list()
    d.app.frame()
    return d


def pane_corner(d):
    """The color of the frame list's preview pane at its top-left pixel,
    where the frame (16x16, shown 2x, centered) never reaches."""
    from pixeldeck.editor.dialogs.slides import LIST_W, PREVIEW, TOP
    x, y, w, _h = d.app.stack.top.box
    return d.app.frame().get(x + LIST_W + (w - LIST_W - PREVIEW[0]) // 2, y + TOP + 3)


def kept_backdrop(d, tag: str = "slime2") -> str:
    """The backdrop of the GIF as the deck keeps it."""
    return d.session.base.slides[6].find(d.ids(tag)[0]).backdrop


def test_the_frame_list_shows_a_frame_on_the_checkerboard_and_b_steps_to_black_white_and_back():
    d = listing_frames()
    lst = d.app.stack.top
    assert lst.backdrop == "checker" and pane_corner(d) == (90, 90, 100)
    d.key("b")
    assert lst.backdrop == "black" and pane_corner(d) == (0, 0, 0)
    d.key("b")
    assert lst.backdrop == "white" and pane_corner(d) == (255, 255, 255)
    d.key("b")
    assert lst.backdrop == "checker" and pane_corner(d) == (90, 90, 100)


def test_the_backdrop_is_the_gifs_own_in_the_deck_one_undo_step_and_no_preference():
    d = listing_frames()
    frame = d.app.editor.gif_editing.working.frame
    d.key("b")
    assert kept_backdrop(d) == "black" and d.session.modified
    assert d.app.editor.gif_editing.working.frame == frame       # the frame being edited stays
    assert "frame_backdrop" not in d.platform.prefs()
    d.key("Esc", "Ctrl+z")
    assert kept_backdrop(d) == "checker"
    d.key("Ctrl+y")
    assert kept_backdrop(d) == "black"


def test_a_click_on_a_backdrops_square_chooses_it_for_that_gif_alone():
    d = listing_frames()
    lst = d.app.stack.top
    assert set(lst.squares) == {"black", "white", "checker"}
    x, y, w, h = lst.squares["white"]
    d.click(x + w // 2, y + h // 2)
    assert lst.backdrop == "white" and pane_corner(d) == (255, 255, 255)
    assert d.app.stack.top is lst                                # the list stays open
    d.key("Esc", "Esc", "Esc")
    listing_frames("slime1", d)                                  # another GIF: its own, the checkerboard
    assert d.app.stack.top.backdrop == "checker" and pane_corner(d) == (90, 90, 100)
    assert kept_backdrop(d) == "white" and kept_backdrop(d, "slime1") == "checker"


def test_a_backdrop_is_saved_with_the_deck_and_only_when_it_is_not_the_checkerboard():
    d = listing_frames().key("b", "b", "Esc", "Esc")
    deck = d.session.base
    assert pdeck.loads(pdeck.dumps(deck)) == deck
    objs = [o for s in deck_json(pdeck.dumps(deck))["slides"] for o in s["objects"] if o["type"] == "gif"]
    assert sorted(o.get("backdrop", "-") for o in objs).count("white") == 1
    assert all(o.get("backdrop") in (None, "white") for o in objs)


def test_a_backdrop_the_program_does_not_know_is_read_as_the_checkerboard():
    deck = Driver().open_sample(6).session.base

    def plaid(raw):
        for s in raw["slides"]:
            for o in s["objects"]:
                if o["type"] in ("gif", "bitmap"):
                    o["backdrop"] = "plaid"
    read = pdeck.loads(with_deck_json(pdeck.dumps(deck), plaid))
    pics = [o for s in read.slides for o in s.objects if o.TYPE in ("gif", "bitmap")]
    assert pics and all(o.backdrop == "checker" for o in pics)


def test_a_bitmap_given_frames_and_a_gif_left_with_one_keep_their_backdrop():
    from pixeldeck.doc.objects import Bitmap
    from pixeldeck.doc.objects.frame import GifFrame, as_gif
    pic = replace(Bitmap.from_image(Image(2, 2, bytes(16)), 0, 0), backdrop="white")
    g = as_gif(pic)
    assert g.backdrop == "white"
    assert GifFrame.of(g, 0).kept().backdrop == "white"          # one frame: kept as a bitmap, with it
