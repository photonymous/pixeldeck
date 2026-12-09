"""What differs on Windows (`platform/windows.py`, and the Windows side of
`base.py` and `tk_backend.py`), checked on any system with Windows faked:
pictures to and from the clipboard's bitmap format, the drives as the top
of the file tree, where the settings are kept, and which key is Alt. The
tests at the end reach into Windows itself and run only there."""

import os
import struct
import sys

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.assets import Asset
from pixeldeck.doc.background import ImageBg
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.pixels import png
from pixeldeck.pixels.surface import Image
from pixeldeck.platform import base, windows
from tests.decks import with_deck_json

pytestmark = pytest.mark.commit
on_windows = pytest.mark.skipif(sys.platform != "win32", reason="reaches into Windows itself")


def picture(w=5, h=3):
    """Every pixel different, all opaque."""
    return Image(w, h, bytes(v for n in range(w * h) for v in (10 + n, 100 + n, 200 + n, 255)))


def dib(w, h, bits, rows, *, comp=0, header=40, extra=b"", used=0):
    """A DIB of the given rows, each already padded as the format asks."""
    head = struct.pack("<IiiHHIIiiII", header, w, h, 1, bits, comp, 0, 2835, 2835, used, 0)
    return head.ljust(header, b"\0") + extra + b"".join(rows)


# -- pictures to and from the clipboard's bitmap ------------------------------------------
def test_an_opaque_picture_survives_the_trip_through_a_bitmap_pixel_for_pixel():
    img = picture()
    back = png.read(windows.png_from_dib(windows.dib_from_png(png.write_rgba(img))))
    assert (back.w, back.h, back.data) == (img.w, img.h, img.data)


def test_the_bitmap_is_32_bits_bottom_row_first_blue_green_red():
    img = Image(2, 2, bytes((1, 2, 3, 255, 4, 5, 6, 255, 7, 8, 9, 255, 10, 11, 12, 255)))
    data = windows.dib_from_png(png.write_rgba(img))
    assert struct.unpack_from("<IiiHHI", data, 0) == (40, 2, 2, 1, 32, 0)
    assert data[40:] == bytes((9, 8, 7, 255, 12, 11, 10, 255, 3, 2, 1, 255, 6, 5, 4, 255))


def test_what_is_see_through_goes_into_the_bitmap_on_white():
    img = Image(3, 1, bytes((200, 0, 0, 0, 0, 0, 0, 255, 100, 50, 0, 128)))
    back = png.read(windows.png_from_dib(windows.dib_from_png(png.write_rgba(img))))
    assert back.pixel(0, 0) == (255, 255, 255, 255)          # clear: white
    assert back.pixel(1, 0) == (0, 0, 0, 255)                # opaque: itself
    assert back.pixel(2, 0) == (177, 152, 127, 255)          # half: halfway to white


def test_a_24_bit_bitmap_with_padded_rows_is_read_bottom_row_first():
    # 3 pixels a row: 9 bytes, padded to 12
    low = bytes((3, 2, 1, 6, 5, 4, 9, 8, 7)) + b"\0\0\0"
    high = bytes((30, 20, 10, 60, 50, 40, 90, 80, 70)) + b"\0\0\0"
    back = png.read(windows.png_from_dib(dib(3, 2, 24, [low, high])))
    assert [back.pixel(x, 0) for x in range(3)] == [(10, 20, 30, 255), (40, 50, 60, 255), (70, 80, 90, 255)]
    assert [back.pixel(x, 1) for x in range(3)] == [(1, 2, 3, 255), (4, 5, 6, 255), (7, 8, 9, 255)]


def test_a_top_down_bitmap_is_read_top_row_first():
    rows = [bytes((3, 2, 1, 0)), bytes((6, 5, 4, 0))]
    back = png.read(windows.png_from_dib(dib(1, -2, 32, rows)))
    assert (back.pixel(0, 0), back.pixel(0, 1)) == ((1, 2, 3, 255), (4, 5, 6, 255))


def test_a_32_bit_bitmap_with_color_masks_is_read_by_them():
    """A screenshot comes so: the masks after the header say where each
    color is. Here red is the lowest byte, the other way round from usual."""
    masks = struct.pack("<III", 0x000000FF, 0x0000FF00, 0x00FF0000)
    back = png.read(windows.png_from_dib(dib(1, 1, 32, [bytes((1, 2, 3, 0))], comp=3, extra=masks)))
    assert back.pixel(0, 0) == (1, 2, 3, 255)
    long_header = dib(1, 1, 32, [bytes((1, 2, 3, 0))], comp=3, header=124)   # the masks inside a long header
    long_header = long_header[:40] + masks + long_header[52:]
    assert png.read(windows.png_from_dib(long_header)).pixel(0, 0) == (1, 2, 3, 255)


def test_an_8_bit_bitmap_is_read_through_its_palette():
    palette = bytes((30, 20, 10, 0, 60, 50, 40, 0))            # two colors, blue first
    back = png.read(windows.png_from_dib(dib(2, 1, 8, [bytes((1, 0, 0, 0))], extra=palette, used=2)))
    assert (back.pixel(0, 0), back.pixel(1, 0)) == ((40, 50, 60, 255), (10, 20, 30, 255))


@pytest.mark.parametrize("data", [b"", b"\x28\0\0\0", dib(4, 4, 32, [b"\0" * 16]),       # cut short
                                  dib(2, 2, 16, [b"\0" * 4] * 2), dib(2, 2, 32, [b"\0" * 8] * 2, comp=1),
                                  dib(0, 2, 32, []), dib(1, 1, 32, [b"\0" * 4], header=12)])
def test_a_bitmap_that_cannot_be_read_is_no_picture_and_no_error(data):
    assert windows.png_from_dib(data) is None


def test_a_png_from_the_clipboard_is_cut_at_its_end():
    """The clipboard's memory may be longer than what was put there, and
    Pixel Deck knows its own copy by its bytes."""
    data = png.write_rgba(picture(), extra=[(b"pdOB", b"objects")])
    assert windows.whole_png(data + b"\0" * 13) == data
    assert windows.whole_png(data) == data
    assert windows.whole_png(data[:-5]) is None
    assert windows.whole_png(b"BM plain bitmap") is None


# -- files ----------------------------------------------------------------------------------
@pytest.fixture
def disk(monkeypatch, tmp_path):
    """The real disk, asked as Windows is."""
    monkeypatch.setattr(windows, "drives", lambda: ["C:", "D:"])
    fs = base.DiskFiles(config_dir=str(tmp_path))
    fs.on_windows = True
    return fs


def test_on_windows_the_top_of_the_tree_holds_the_drives(disk):
    assert disk.list_dir("/") == ["C:", "D:"]
    assert disk.join("/", "C:") == "C:"                       # a drive, not `/C:`
    assert disk.join("C:", "Users") == "C:/Users"
    assert disk.join("C:/Users", "ada") == "C:/Users/ada"
    assert disk.on_disk("C:") == "C:/"                        # the drive's top, not the folder last used on it
    assert disk.on_disk("C:/Users") == "C:/Users"


def test_on_windows_nothing_is_written_among_the_drives(disk):
    with pytest.raises(OSError):
        disk.write("/talk.pdeck", b"x")


def test_elsewhere_paths_are_joined_and_asked_for_as_they_are(tmp_path):
    fs = base.DiskFiles(config_dir=str(tmp_path))
    fs.on_windows = False
    assert fs.join("/", "home") == "/home" and fs.on_disk("C:") == "C:"
    (tmp_path / "Talk.pdeck").write_bytes(b"")
    folder = str(tmp_path).replace("\\", "/")
    assert fs.exists(folder + "/Talk.pdeck") and not fs.exists(folder + "/none.pdeck")
    assert fs.is_hidden(folder + "/.cache") and not fs.is_hidden(folder + "/Talk.pdeck")


def test_the_settings_are_kept_where_each_system_keeps_them(monkeypatch):
    monkeypatch.setenv("APPDATA", os.path.join("C:", "Users", "ada", "AppData", "Roaming"))
    assert base.config_folder(True) == os.path.join("C:", "Users", "ada", "AppData", "Roaming", "pixeldeck")
    monkeypatch.setenv("XDG_CONFIG_HOME", "/somewhere")
    assert base.config_folder(False) == os.path.join("/somewhere", "pixeldeck")
    monkeypatch.delenv("XDG_CONFIG_HOME")
    assert base.config_folder(False) == os.path.join(os.path.expanduser("~"), ".config", "pixeldeck")


def test_a_path_on_a_drive_is_a_whole_path():
    assert pdeck.whole_path("/home/ada/sky.png") and pdeck.whole_path("C:/Users/ada/sky.png")
    assert not pdeck.whole_path("sky.png") and not pdeck.whole_path("pictures/sky.png")
    assert not pdeck.whole_path("C:") and not pdeck.whole_path("")


@pytest.mark.parametrize("source,folder,written,back", [
    ("C:/talks/art/sky.png", "C:/talks", "art/sky.png", "C:/talks/art/sky.png"),   # inside: travels with it
    ("D:/pictures/sky.png", "C:/talks", None, ""),                # another drive: not told
    ("C:/pictures/sky.png", "C:/talks", None, ""),                # beside, not inside: not told
])
def test_a_background_pictures_file_is_named_only_inside_the_decks_folder(source, folder, written, back):
    tile = Asset(png.write_rgba(Image(2, 2, bytes((1, 2, 3, 255)) * 4)), "sky.png")
    deck = Deck([Slide(background=ImageBg(tile, source))])
    data = pdeck.dumps(deck, folder)
    assert pdeck._open(data)[1]["slides"][0]["background"].get("file") == written
    assert pdeck.loads(data, folder).slides[0].background.source_file() == back


@pytest.mark.parametrize("said", ["//server/share/x.png", "\\\\server\\share\\x.png", "../../x.png",
                                  "/etc/x.png", "C:/Users/ada/x.png", "a/../../x.png"])
def test_a_background_file_outside_the_decks_folder_is_never_followed(said):
    tile = Asset(png.write_rgba(Image(2, 2, bytes((1, 2, 3, 255)) * 4)), "sky.png")
    data = pdeck.dumps(Deck([Slide(background=ImageBg(tile, "C:/talks/sky.png"))]), "C:/talks")
    elsewhere = with_deck_json(data, lambda raw: raw["slides"][0]["background"].update(file=said))
    assert pdeck.loads(elsewhere, "C:/talks").slides[0].background.source_file() == ""


def test_a_taskbar_pin_starts_the_installed_copy_through_pythonw_and_its_launch_script(tmp_path):
    """The command a pin runs: pythonw.exe, so that no console window opens,
    and the installer's launch.py beside the package."""
    app, py = tmp_path / "app", tmp_path / "Py"
    (app / "pixeldeck").mkdir(parents=True)
    py.mkdir()
    (py / "python.exe").write_text("")
    package, python = str(app / "pixeldeck"), str(py / "python.exe")
    assert windows.relaunch_command(python, package) is None          # run from the source: no pin command
    (app / "launch.py").write_text("")
    launch = str(app / "launch.py")
    assert windows.relaunch_command(python, package) == f'"{python}" "{launch}"'
    (py / "pythonw.exe").write_text("")
    assert windows.relaunch_command(python, package) == f'"{py / "pythonw.exe"}" "{launch}"'


def test_the_taskbar_property_value_is_as_wide_as_windows_makes_it():
    """A PROPVARIANT is 16 bytes on 32-bit Windows and 24 on 64-bit."""
    import ctypes
    assert ctypes.sizeof(windows._PropVariant) == (24 if ctypes.sizeof(ctypes.c_void_p) == 8 else 16)
    assert ctypes.sizeof(windows._PropertyKey) == 20


# -- on Windows itself ------------------------------------------------------------------------
@on_windows
def test_windows_takes_a_windows_taskbar_properties_and_gives_them_back():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError as e:                             # a Python whose Tcl is broken, as on some CI machines
        pytest.skip(f"Tk cannot start: {e}")
    try:
        root.update()                                    # shown, so that Tk has made the outermost frame
        frame = int(root.wm_frame(), 16)
        assert windows._window_properties(frame, ((windows.RELAUNCH_NAME, "Pixel Deck"),
                                                  (windows.USER_MODEL_ID, "PixelDeck.Test")))
        assert windows._window_properties(frame, ((windows.USER_MODEL_ID, None), (windows.RELAUNCH_NAME, None)))
    finally:
        root.destroy()


@on_windows
def test_windows_lists_its_drives_and_the_one_this_runs_on_is_among_them():
    assert os.getcwd()[:2].upper() in windows.drives()


@on_windows
def test_windows_is_asked_not_to_stretch_the_window_and_answers():
    assert isinstance(windows.prepare(), str)


@on_windows
def test_a_file_windows_hides_is_hidden_and_a_plain_one_is_not(tmp_path):
    import subprocess
    plain, secret = tmp_path / "plain.txt", tmp_path / "secret.txt"
    plain.write_text("a")
    secret.write_text("b")
    subprocess.run(["attrib", "+h", str(secret)], check=True)
    assert windows.hidden(str(secret)) and not windows.hidden(str(plain))
    fs = base.DiskFiles(config_dir=str(tmp_path))
    folder = str(tmp_path).replace("\\", "/")
    assert fs.is_hidden(folder + "/secret.txt") and not fs.is_hidden(folder + "/plain.txt")
    assert fs.exists(folder + "/PLAIN.TXT")                    # capitals do not tell files apart here
    assert not fs.is_hidden(folder[:2])                          # a drive is never hidden from the list
    assert fs.is_dir(folder[:2]) and "/" not in fs.join("/", folder[:2])


def dropfiles(paths, wide=True):
    """A DROPFILES structure, as File Explorer puts it on the clipboard (CF_HDROP)."""
    text = "".join(p + "\0" for p in paths) + "\0"
    return struct.pack("<IiiII", 20, 0, 0, 0, 1 if wide else 0) + text.encode("utf-16-le" if wide else "latin-1")


def test_the_files_that_file_explorer_copied_are_read_from_the_drop_list():
    assert windows.dropped_files(dropfiles(["C:\\Users\\me\\dance.gif"])) == ["C:\\Users\\me\\dance.gif"]
    assert windows.dropped_files(dropfiles(["C:\\a.png", "D:\\b.gif"])) == ["C:\\a.png", "D:\\b.gif"]
    assert windows.dropped_files(dropfiles(["C:\\a.png"], wide=False)) == ["C:\\a.png"]
    assert windows.dropped_files(b"") == [] and windows.dropped_files(dropfiles([])) == []
