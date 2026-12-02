"""The file list's sizes and preview cost little (SPECIFICATION.md, 11.5):
a picture's size is read from the start of its file, the preview is made
beside the program, a GIF's from its first frame alone, and a picture too
large is not decoded for it."""

import struct
import time
import zlib

from devtools.driver import DECKS, Driver
from pixeldeck.editor import files as file_ops
from pixeldeck.pixels import gif, png
from pixeldeck.pixels.surface import Image


def gif_bytes(frames: int) -> bytes:
    return gif.write([Image(4, 4, bytes([k * 40 % 256]) * 64) for k in range(frames)], [100] * frames)


def big_png_header(w: int, h: int) -> bytes:
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return (png.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"")) + chunk(b"IEND", b""))


def test_the_list_reads_only_the_start_of_each_picture_for_its_size():
    big = png.write_rgba(Image(300, 300, bytes(range(256)) * 1406 + bytes(64))) + bytes(200_000)
    d = Driver(files={f"{DECKS}/a.png": big, f"{DECKS}/b.gif": gif_bytes(2)}).open_sample(0).key("Ctrl+i")
    notes = dict(d.app.stack.top.entries)
    assert notes["a.png"] == "300x300" and notes["b.gif"] == "4x4"
    assert {f"{DECKS}/a.png", f"{DECKS}/b.gif"} <= set(d.platform.head_reads)


def test_a_gif_preview_decodes_its_first_frame_only(monkeypatch):
    d = Driver(files={f"{DECKS}/anim.gif": gif_bytes(5)}).open_sample(0)

    def whole(_data):
        raise AssertionError("every frame decoded for a preview")
    monkeypatch.setattr(gif, "read", whole)
    d.key("Ctrl+i").type("anim")
    pic, info = d.app.stack.top.preview()
    assert pic is not None and info == "4x4  5 frames"


def test_a_picture_too_large_is_not_decoded_for_its_preview(monkeypatch):
    d = Driver(files={f"{DECKS}/huge.png": big_png_header(6000, 5000)}).open_sample(0)
    monkeypatch.setattr(png, "read", lambda _d: (_ for _ in ()).throw(AssertionError("decoded")))
    d.key("Ctrl+i").type("huge")
    assert d.app.stack.top.preview() == (None, "6000x5000  too large to preview")
    assert 6000 * 5000 > file_ops.PREVIEW_PIXELS


def test_the_preview_is_made_beside_the_program_and_shown_once_ready():
    d = Driver(files={f"{DECKS}/anim.gif": gif_bytes(3)}).open_sample(0).key("Ctrl+i")
    d.platform.background_work = True                   # a thread, as in the real program
    d.type("anim")
    box = d.app.stack.top
    first = box.preview()
    assert first in ((None, "reading..."),) or first[1] == "4x4  3 frames"
    if box._preview_job is not None:
        assert box.next_wake(d.now) is not None         # it looks again until the preview is in
    end = time.monotonic() + 5
    while box._preview_job is not None and time.monotonic() < end:
        box._preview_job[1].finished or time.sleep(0.01)
        box.tick(d.now)
    pic, info = box.preview()
    assert pic is not None and info == "4x4  3 frames"
