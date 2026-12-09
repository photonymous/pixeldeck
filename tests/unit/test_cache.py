"""The drawing caches are kept under a limit in bytes (pixels/cache.py)."""

import pytest

from pixeldeck.doc import render
from pixeldeck.doc.background import ColorBg
from pixeldeck.doc.deck import Slide
from pixeldeck.doc.objects import Bitmap, base
from pixeldeck.doc.style import Style
from pixeldeck.pixels.cache import MB, Cache
from pixeldeck.pixels.surface import H, W, Image

from devtools.driver import Driver


def test_the_least_recently_used_goes_first_and_the_last_put_always_stays():
    c = Cache(10, lambda k, v: v)
    c.put("a", 4)
    c.put("b", 4)
    assert c.get("a") == 4                     # "a" used: "b" is now the oldest
    c.put("c", 4)
    assert "b" not in c and c.get("a") == 4 and c.get("c") == 4 and c.size == 8
    c.put("d", 30)                             # heavier than the limit: kept, alone
    assert list(c.entries) == ["d"] and c.size == 30
    c.put("d", 2)                              # put again: weighed again
    assert c.size == 2 and len(c) == 1


def test_a_long_stroke_on_a_full_slide_bitmap_leaves_the_raster_cache_under_its_limit(monkeypatch):
    limit = 2 * MB
    monkeypatch.setattr(base, "_rasters", Cache(limit, base._rasters.weigh))
    d = Driver()
    s = d.session
    bmp = Bitmap.from_image(Image(W, H, b"\x10\x20\x30\xff" * (W * H)), 0, 0, s.new_id())
    s.commit_slide(s.current.add(bmp), {bmp.id})
    d.key("p").down(20, 20)
    for i in range(12):
        d.move(21 + i, 20 + i % 3)
        d.frame()
    d.up(33, 21)
    assert base._rasters.size <= limit and len(base._rasters) < 12


def test_backgrounds_previewed_one_after_another_leave_the_cache_under_its_limit(monkeypatch):
    limit = MB
    monkeypatch.setattr(render, "_backgrounds", Cache(limit, render._backgrounds.weigh))
    for n in range(12):
        render.render_slide(Slide((), ColorBg((n, 0, 0))))
    assert render._backgrounds.size <= limit and len(render._backgrounds) < 12


def test_a_looping_gif_that_fits_under_the_limit_keeps_the_drawing_of_every_frame(monkeypatch):
    """Each entry of a GIF used to weigh all of the GIF's frames. A GIF of
    20 frames that needs about half of the limit kept only a few entries,
    and every frame was drawn again on every loop."""
    from pixeldeck.doc.objects.gif import Frames, Gif
    monkeypatch.setattr(base, "_rasters", Cache(MB, base._rasters.weigh))
    w, h, n = 40, 30, 20
    g = Gif(10, 10, w, h, edited=Frames(w, h, tuple(bytes([k, 50, 90, 255]) * (w * h) for k in range(n)), (40,) * n))
    for f in range(n):
        base.raster_of(g, f)
    assert all((g, f) in base._rasters for f in range(n))


# -- every drawing has one owner, limited in bytes ---------------------------------------------------
@pytest.mark.commit
def test_a_shape_drawn_at_many_angles_is_kept_only_in_the_raster_cache(monkeypatch):
    """A rotated rectangle's drawing was also kept in a second cache, which
    held up to 512 entries and ignored the raster cache's limit in bytes.
    One 200x120 rectangle drawn at 90 angles held 160 MB."""
    import gc
    import tracemalloc
    from pixeldeck.doc.objects.rect import Rect
    limit = 4 * MB
    monkeypatch.setattr(base, "_rasters", Cache(limit, base._rasters.weigh))
    style = Style(ink=(255, 255, 255, 255), fill=(255, 0, 0, 128))
    base.raster_of(Rect(60, 30, 120, 80, style, 1, 2))             # a first drawing, so that tables built only once are not counted
    gc.collect()
    tracemalloc.start()
    try:
        for angle in range(1, 360, 12):
            base.raster_of(Rect(60, 30, 120, 80, style, 1, angle))
        gc.collect()
        held, _peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert base._rasters.size <= limit
    assert held < 3 * limit, f"{held >> 20} MB held with a limit of {limit >> 20} MB"


@pytest.mark.commit
def test_a_text_object_drawn_at_many_angles_stays_under_the_limit_of_its_drawings(monkeypatch):
    from pixeldeck.doc.objects import Text, text
    limit = MB // 4
    monkeypatch.setattr(text._drawings, "limit", limit)
    text._drawings.clear()
    ink = Style(ink=(255, 255, 255, 255))
    for n, angle in enumerate([90, 180, 270] * 4 + list(range(10, 100, 10))):
        for soft in (False, True):
            t = Text(40 + n, 40, "Pixel Deck rotates", "calculator", 2, 2, ink, 1, angle, smooth=soft)
            assert t.box()[2] > 0 and base.raster_of(t).weight() > 0
    assert 0 < text._drawings.size <= limit and len(text._drawings) < 40
    text._drawings.clear()


def test_a_remembered_function_is_asked_once_for_each_argument_while_its_result_is_kept():
    from pixeldeck.pixels.cache import remembered, shared_cache
    cache, asked = shared_cache(100), []

    @remembered(cache, len)
    def doubled(text):
        asked.append(text)
        return text * 2

    @remembered(cache, lambda value: 1)
    def empty(text):
        asked.append("empty " + text)
        return ()
    assert doubled("ab") == "abab" and doubled("ab") == "abab" and asked == ["ab"]
    assert empty("ab") == () and empty("ab") == () and asked == ["ab", "empty ab"]     # the same argument given to another function
    assert cache.size == 5
    doubled("x" * 60)                          # 120 bytes is over the limit, so every older entry is forgotten
    assert len(cache) == 1 and doubled("ab") == "abab" and asked[-1] == "ab"


@pytest.mark.commit
def test_two_threads_using_one_cache_keep_its_entries_and_its_size_consistent():
    """A file's preview is drawn in a background thread. That thread uses
    the same caches as the window's thread, which draws every frame."""
    import sys
    import threading
    c = Cache(200, lambda k, v: v)
    failed = []

    def work(seed: int) -> None:
        try:
            for n in range(20000):
                key = (n * 7 + seed) % 50
                if c.get(key) is None:
                    c.put(key, 1 + key % 9)
                if n % 5000 == seed:
                    c.clear()
        except Exception as e:                 # before the cache had a lock, the entries raised KeyError here
            failed.append(repr(e))
    before = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)                # switch threads as often as possible
    try:
        threads = [threading.Thread(target=work, args=(seed,)) for seed in (0, 1, 2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        sys.setswitchinterval(before)
    assert not failed, failed[:3]
    assert c.size == sum(weight for _value, weight in c.entries.values()) and c.size <= 200
