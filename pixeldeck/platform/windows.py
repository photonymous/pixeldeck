"""What Pixel Deck asks of Windows itself, through ctypes: sharp pixels at
any display scaling, pictures on the clipboard, a taskbar pin that starts
Pixel Deck again, the drives, hidden files, and a message box for when
there is no terminal to print to.

Only the standard library. This module can be imported anywhere (the tests
do, to check how pictures are converted); only calling the functions that
reach into Windows needs Windows. `linux.py` answers the same calls on
Linux, and `tk_backend.py` picks one of the two.
"""

from __future__ import annotations

import ctypes
import os
import struct
import sys
import time
from typing import List, Optional

from ..pixels import png
from ..pixels.errors import ImageError
from ..pixels.surface import Image

NAME = "windows"
APP_ID = "PixelDeck.PixelDeck"           # what the taskbar knows the program by: see prepare

CF_DIB = 8
CF_HDROP = 15             # the files copied in File Explorer
GMEM_MOVEABLE = 0x0002
MB_ICONERROR = 0x10
FILE_ATTRIBUTE_HIDDEN, FILE_ATTRIBUTE_SYSTEM = 0x2, 0x4
# The whole desktop, every monitor: left, top, width, height.
BI_RGB, BI_BITFIELDS = 0, 3
# A picture from the clipboard larger than this is refused, not converted.
MAX_PIXELS = 64 * 1024 * 1024
# The names under which programs offer a PNG on the clipboard.
PNG_FORMATS = ("PNG", "image/png")

_libs = None


class _Libs:
    """The two system libraries, with the types of every call used here
    declared: on 64-bit Windows a handle or pointer left undeclared is cut
    to 32 bits."""

    def __init__(self):
        ptr, uint, size_t, c_int = ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_int
        k = self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        u = self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        for fn, args, res in (
                (k.GlobalAlloc, [uint, size_t], ptr), (k.GlobalLock, [ptr], ptr),
                (k.GlobalUnlock, [ptr], c_int), (k.GlobalSize, [ptr], size_t),
                (k.GlobalFree, [ptr], ptr), (k.GetLogicalDrives, [], uint),
                (u.OpenClipboard, [ptr], c_int), (u.CloseClipboard, [], c_int),
                (u.EmptyClipboard, [], c_int), (u.SetClipboardData, [uint, ptr], ptr),
                (u.GetClipboardData, [uint], ptr), (u.IsClipboardFormatAvailable, [uint], c_int),
                (u.RegisterClipboardFormatW, [ctypes.c_wchar_p], uint),
                (u.MessageBoxW, [ptr, ctypes.c_wchar_p, ctypes.c_wchar_p, uint], c_int)):
            fn.argtypes, fn.restype = args, res


def libs() -> _Libs:
    global _libs
    if _libs is None:
        _libs = _Libs()
    return _libs


# -- before the window ------------------------------------------------------------------
def prepare() -> str:
    """Before the window is made: tell Windows that this program places its
    own pixels. Without it, at a display scaling of 125% or 150% Windows
    reports a smaller screen and stretches the whole window, which blurs
    every pixel. Returns what was granted, in words, for --diagnose.
    It also gives the program a taskbar entry of its own, so the taskbar
    shows Pixel Deck's icon and not that of the Python running it."""
    try:
        shell32 = ctypes.WinDLL("shell32")
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
        shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (OSError, AttributeError):
        pass
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
        shcore.SetProcessDpiAwareness.restype = ctypes.c_long
        code = shcore.SetProcessDpiAwareness(2)          # every monitor at its own scaling
        if code == 0:
            return "per monitor"
        return "already set (code 0x%08X)" % (code & 0xFFFFFFFF)   # by a manifest, or a call before this one
    except (OSError, AttributeError):
        pass
    try:                                                 # before Windows 8.1
        return "system" if libs().user32.SetProcessDPIAware() else "refused"
    except (OSError, AttributeError):
        return "not available"


# -- the clipboard ----------------------------------------------------------------------
def clipboard_route() -> str:
    return "Windows clipboard (PNG and DIB)"


class _Clipboard:
    """The clipboard, opened for `window` and closed again. Another program
    may hold it for a moment: tried for a quarter of a second."""

    def __init__(self, window):
        self.window = window
        self.open = False

    def __enter__(self) -> bool:
        for _ in range(25):
            if libs().user32.OpenClipboard(self.window):
                self.open = True
                break
            time.sleep(0.01)
        return self.open

    def __exit__(self, *exc) -> None:
        if self.open:
            libs().user32.CloseClipboard()


def _set(fmt: int, data: bytes) -> bool:
    """Hand `data` to the open clipboard as format `fmt`."""
    k, u = libs().kernel32, libs().user32
    handle = k.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        return False
    at = k.GlobalLock(handle)
    if not at:
        k.GlobalFree(handle)
        return False
    ctypes.memmove(at, data, len(data))
    k.GlobalUnlock(handle)
    if not u.SetClipboardData(fmt, handle):              # the clipboard owns the memory only if it took it
        k.GlobalFree(handle)
        return False
    return True


def _get(fmt: int) -> Optional[bytes]:
    """What the open clipboard holds as format `fmt`."""
    k, u = libs().kernel32, libs().user32
    handle = u.GetClipboardData(fmt)
    if not handle:
        return None
    size = k.GlobalSize(handle)
    at = k.GlobalLock(handle)
    if not at or not size:
        return None
    try:
        return ctypes.string_at(at, size)
    finally:
        k.GlobalUnlock(handle)


def put_image(data: bytes, window=None) -> bool:
    """Offer a picture on the clipboard, twice over: the PNG itself, byte
    for byte (what Pixel Deck reads back, with the objects it carries, and
    what programs that keep transparency ask for), and a plain bitmap, on
    white, which is what every other Windows program pastes. `window` is
    the handle of a window of this program: without one the clipboard
    takes nothing. False if the clipboard could not be had."""
    try:
        dib = dib_from_png(data)
    except ImageError:
        dib = None
    with _Clipboard(window) as opened:
        if not opened:
            return False
        u = libs().user32
        u.EmptyClipboard()
        done = _set(u.RegisterClipboardFormatW(PNG_FORMATS[0]), data)
        if dib is not None:
            done = _set(CF_DIB, dib) or done
        return bool(done)


def get_image(window=None) -> Optional[bytes]:
    """The picture on the clipboard, as a PNG: the PNG a program offered,
    as it is, or else its bitmap made into one. None when there is no
    picture."""
    dib = None
    with _Clipboard(window) as opened:
        if not opened:
            return None
        u = libs().user32
        for name in PNG_FORMATS:
            fmt = u.RegisterClipboardFormatW(name)
            if fmt and u.IsClipboardFormatAvailable(fmt):
                data = whole_png(_get(fmt) or b"")
                if data is not None:
                    return data
        if u.IsClipboardFormatAvailable(CF_DIB):
            dib = _get(CF_DIB)
    return png_from_dib(dib) if dib else None


def get_file(window=None) -> Optional[str]:
    """The one file that File Explorer copied, if exactly one was copied."""
    with _Clipboard(window) as opened:
        if not opened or not libs().user32.IsClipboardFormatAvailable(CF_HDROP):
            return None
        data = _get(CF_HDROP)
    files = dropped_files(data or b"")
    return files[0].replace("\\", "/") if len(files) == 1 else None


def dropped_files(data: bytes) -> List[str]:
    """The paths in a DROPFILES structure, as CF_HDROP holds it: a header
    of 20 bytes whose first number is where the list starts and whose last
    number says whether the list is in UTF-16. Each path ends with a zero
    character, and an empty path ends the list."""
    if len(data) < 20:
        return []
    start, wide = struct.unpack_from("<I", data, 0)[0], struct.unpack_from("<i", data, 16)[0]
    if wide:
        text = data[start:].decode("utf-16-le", "replace")
    else:
        text = data[start:].decode("mbcs" if sys.platform == "win32" else "latin-1", "replace")
    return [p for p in text.split("\0\0", 1)[0].split("\0") if p]


def whole_png(data: bytes) -> Optional[bytes]:
    """`data` up to the end of its PNG, or None if it is not one: memory
    from the clipboard may be longer than what was put there."""
    if data[:8] != png.SIGNATURE:
        return None
    at = 8
    while at + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, at)
        at += 12 + length
        if kind == b"IEND":
            return data[:at] if at <= len(data) else None
    return None


def dib_from_png(data: bytes) -> bytes:
    """A PNG as the bitmap Windows programs paste (a DIB: 32 bits a pixel,
    bottom row first, blue-green-red). What is see-through is put on white,
    as that format has no transparency most programs honor."""
    img = png.read(data)
    w, h, src = img.w, img.h, img.data
    n = w * h
    r, g, b, a = bytearray(src[0::4]), bytearray(src[1::4]), bytearray(src[2::4]), src[3::4]
    if a.count(255) != n:
        for i, alpha in enumerate(a):
            if alpha != 255:
                r[i] = (r[i] * alpha + 255 * (255 - alpha) + 127) // 255
                g[i] = (g[i] * alpha + 255 * (255 - alpha) + 127) // 255
                b[i] = (b[i] * alpha + 255 * (255 - alpha) + 127) // 255
    flat = bytearray(4 * n)
    flat[0::4], flat[1::4], flat[2::4], flat[3::4] = b, g, r, b"\xff" * n
    rows = [bytes(flat[4 * w * y:4 * w * (y + 1)]) for y in range(h - 1, -1, -1)]
    header = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 32, BI_RGB, 4 * n, 2835, 2835, 0, 0)
    return header + b"".join(rows)


def _byte_of(mask: int) -> Optional[int]:
    """Which byte of a pixel a color mask selects, if it is one whole byte."""
    for n in range(4):
        if mask == 0xFF << (8 * n):
            return n
    return None


def png_from_dib(dib: bytes) -> Optional[bytes]:
    """The bitmap Windows programs copy (a DIB) as a PNG, every pixel
    opaque. 8, 24 and 32 bits a pixel, uncompressed; None for anything
    else, or for data that is cut short."""
    try:
        (size,) = struct.unpack_from("<I", dib, 0)
        if size < 40:
            return None
        w, h, _planes, bits, comp, _imgsize, _xp, _yp, used, _imp = struct.unpack_from("<iiHHIIiiII", dib, 4)
        top_down, h = h < 0, abs(h)
        if w <= 0 or h <= 0 or w * h > MAX_PIXELS:
            return None
        at = size
        order = (2, 1, 0)                                    # where red, green and blue are in a pixel
        if comp == BI_BITFIELDS:
            if bits != 32:
                return None
            masks = struct.unpack_from("<III", dib, 40)       # after a short header, or inside a long one
            order = tuple(_byte_of(m) for m in masks)
            if None in order:
                return None
            if size == 40:
                at += 12
        elif comp != BI_RGB:
            return None
        palette = None
        if bits == 8:
            count = used or 256
            table = dib[at:at + 4 * count].ljust(4 * 256, b"\0")
            palette = (table[2::4], table[1::4], table[0::4])  # the red, the green, the blue of each entry
            at += 4 * count
        elif bits not in (24, 32):
            return None
        stride = ((w * bits + 31) // 32) * 4
        if at + stride * h > len(dib):
            return None
        out = bytearray(b"\xff" * (4 * w * h))
        step = bits // 8
        for y in range(h):
            row = dib[at + y * stride:at + y * stride + step * w]
            to = 4 * w * (y if top_down else h - 1 - y)
            for c in range(3):
                if palette is not None:
                    out[to + c:to + 4 * w:4] = row.translate(palette[c])
                else:
                    out[to + c:to + 4 * w:4] = row[order[c]::step]
        return png.write_rgba(Image(w, h, bytes(out)))
    except (struct.error, ValueError):
        return None


# -- the taskbar ----------------------------------------------------------------------------
# prepare() gives the program an AppUserModelID of its own, so the Start menu
# shortcut, which runs pythonw.exe, is not what the taskbar knows the window
# by. Without the properties below, pinning the window to the taskbar would
# pin pythonw.exe with no script to run.
PACKAGE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IID_PROPERTY_STORE = "{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}"
APP_USER_MODEL = "{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"         # the properties' format ID, in propkey.h
RELAUNCH_COMMAND, RELAUNCH_ICON, RELAUNCH_NAME, USER_MODEL_ID = 2, 3, 4, 5
VT_EMPTY, VT_LPWSTR = 0, 31


class _Guid(ctypes.Structure):
    _fields_ = [("data1", ctypes.c_uint32), ("data2", ctypes.c_uint16), ("data3", ctypes.c_uint16),
                ("data4", ctypes.c_ubyte * 8)]


class _PropertyKey(ctypes.Structure):
    _fields_ = [("fmtid", _Guid), ("pid", ctypes.c_uint32)]


class _PropVariant(ctypes.Structure):
    """A PROPVARIANT that holds a string or nothing: the type, three
    reserved words, then a union two pointers wide (16 bytes on 32-bit
    Windows, 24 on 64-bit)."""
    _fields_ = [("vt", ctypes.c_ushort), ("reserved", ctypes.c_ushort * 3),
                ("value", ctypes.c_void_p), ("rest", ctypes.c_void_p)]


def relaunch_command(executable: str, package: str = PACKAGE) -> Optional[str]:
    """The command that starts this copy of Pixel Deck again: the
    installer's launch.py beside the package, run by pythonw.exe so that
    no console window opens. None when there is no launch.py, as in a
    copy run from the source with `python -m pixeldeck`, where the
    command would depend on the current folder."""
    launch = os.path.join(os.path.dirname(package), "launch.py")
    if not os.path.isfile(launch):
        return None
    quiet = os.path.join(os.path.dirname(executable), "pythonw.exe")
    return f'"{quiet if os.path.isfile(quiet) else executable}" "{launch}"'


def _window_properties(window: int, values) -> bool:
    """Set the window's taskbar properties, each (pid, text), or clear a
    property where the text is None. True if Windows accepted all of them."""
    ole32, shell32 = ctypes.WinDLL("ole32"), ctypes.WinDLL("shell32")
    ole32.CoInitialize(None)                 # S_FALSE when COM is already started on this thread: fine
    ole32.IIDFromString.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(_Guid)]
    shell32.SHGetPropertyStoreForWindow.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Guid),
                                                    ctypes.POINTER(ctypes.c_void_p)]
    shell32.SHGetPropertyStoreForWindow.restype = ctypes.c_long
    iid, fmtid, store = _Guid(), _Guid(), ctypes.c_void_p()
    ole32.IIDFromString(IID_PROPERTY_STORE, ctypes.byref(iid))
    ole32.IIDFromString(APP_USER_MODEL, ctypes.byref(fmtid))
    if shell32.SHGetPropertyStoreForWindow(window, ctypes.byref(iid), ctypes.byref(store)) != 0 \
            or not store.value:
        return False
    vtable = ctypes.cast(store, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]

    def method(index, *args):                # IUnknown's three methods, then IPropertyStore's
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *args)(vtable[index])

    set_value = method(6, ctypes.POINTER(_PropertyKey), ctypes.POINTER(_PropVariant))
    ok = True
    try:
        for pid, text in values:
            var = _PropVariant()
            buffer = ctypes.create_unicode_buffer(text) if text is not None else None
            if buffer is not None:           # SetValue copies the string, so the buffer may go
                var.vt, var.value = VT_LPWSTR, ctypes.cast(buffer, ctypes.c_void_p).value
            else:
                var.vt = VT_EMPTY
            ok = set_value(store, ctypes.byref(_PropertyKey(fmtid, pid)), ctypes.byref(var)) == 0 and ok
        ok = method(7)(store) == 0 and ok    # Commit
    finally:
        method(2)(store)                     # Release
    return ok


def set_relaunch(window: Optional[int], executable: str) -> bool:
    """Tell the taskbar how to start Pixel Deck again from a pin: the
    command, the name and the icon. The window's AppUserModelID goes last,
    since the taskbar reads the other properties when the ID is set.
    `window` is the outermost frame (Tk's `wm frame`)."""
    command = relaunch_command(executable)
    if not window or command is None:
        return False
    icon = os.path.join(PACKAGE, "data", "icons", "pixeldeck.ico")
    try:
        return _window_properties(window, ((RELAUNCH_COMMAND, command), (RELAUNCH_NAME, "Pixel Deck"),
                                           (RELAUNCH_ICON, icon), (USER_MODEL_ID, APP_ID)))
    except (OSError, AttributeError):
        return False


def clear_relaunch(window: Optional[int]) -> None:
    """Remove the properties again before the window is destroyed, as
    SHGetPropertyStoreForWindow's documentation requires."""
    if not window:
        return
    try:
        _window_properties(window, ((USER_MODEL_ID, None), (RELAUNCH_COMMAND, None),
                                    (RELAUNCH_NAME, None), (RELAUNCH_ICON, None)))
    except (OSError, AttributeError):
        pass


# -- files ------------------------------------------------------------------------------
def drives() -> List[str]:
    """The drives there are, as `C:`, `D:`."""
    mask = libs().kernel32.GetLogicalDrives()                # a bit for each letter
    return [chr(ord("A") + n) + ":" for n in range(26) if (mask >> n) & 1]


def hidden(path: str) -> bool:
    """Does Windows hide this file or folder from its own file lists?"""
    try:
        attributes = os.stat(path).st_file_attributes
    except (OSError, AttributeError):
        return False
    return bool(attributes & (FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM))


def config_base() -> str:
    """The folder programs keep their settings in: %APPDATA%."""
    return os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")


# -- saying something with no terminal -----------------------------------------------------
def message_box(title: str, text: str) -> None:
    """A message in a box of the system's own: for what goes wrong before
    Pixel Deck's window exists, when it was started without a terminal."""
    try:
        libs().user32.MessageBoxW(None, text, title, MB_ICONERROR)
    except (OSError, AttributeError):
        pass


# -- timers, for --diagnose ----------------------------------------------------------------
def fine_timer(on: bool) -> bool:
    """Ask Windows for timers that tick every millisecond (or give that
    back). True if it agreed."""
    try:
        winmm = ctypes.WinDLL("winmm")
        return (winmm.timeBeginPeriod(1) if on else winmm.timeEndPeriod(1)) == 0
    except (OSError, AttributeError):
        return False
