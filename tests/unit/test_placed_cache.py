"""A picture is drawn once at home and moved (doc/objects/base.py,
`raster_of`, `Obj.at_home`); a drawing answers `covers` from its spans
(pixels/surface.py, `Raster.covers`)."""

from pixeldeck.doc.objects.base import raster_of
from pixeldeck.doc.objects.bitmap import Bitmap
from pixeldeck.pixels.surface import Image, Raster, Surface

RGBA = bytes(v for i in range(6 * 4) for v in ((i * 40) % 256, (i * 90) % 256, 50, 255))


def drawn(r):
    s = Surface()
    r.apply(s)
    return s.to_bytes()


def test_a_rotated_picture_moved_is_its_drawing_at_home_moved():
    home = Bitmap(0, 0, 12, 8, 6, 4, RGBA, 1, 30, False)
    there = home.moved(101, 57)
    assert there.at_home() == (home, 101, 57)
    assert drawn(raster_of(there)) == drawn(raster_of(home).moved(101, 57))


def test_moving_a_picture_never_draws_it_again(monkeypatch):
    b = Bitmap(3, 4, 12, 8, 6, 4, RGBA, 7, 45, False)
    raster_of(b)
    calls = []
    monkeypatch.setattr(Bitmap, "raster", lambda self, frame=0: calls.append(self) or Raster())
    for dx in range(1, 6):
        raster_of(b.moved(dx, 2))
    assert calls == []


def test_covers_says_what_the_set_of_pixels_says():
    r = Raster().add_points([(1, 1), (2, 1), (5, 1), (5, 2), (9, 9)], (255, 0, 0))
    r.add_points([(3, 1), (2, 1)], (0, 0, 255, 100))
    r.add_image(Image(2, 2, bytes((1, 2, 3, 255)) * 3 + bytes(4)), 4, 4)
    pixels = r.pixels()
    assert all(r.covers(x, y) == ((x, y) in pixels) for x in range(-2, 12) for y in range(-2, 12))
