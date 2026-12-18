"""What the program needs from the world outside, in one interface.

Two implementations: `headless` (everything supplied by a script, for tests)
and `tk_backend` (a real fullscreen window). Only `tk_backend` imports
tkinter. Paths are always written with forward slashes, on Windows too
(`C:/Users/ada/talk.pdeck`), and `/` is the top of the tree: on Windows
it holds the drives.
"""

from __future__ import annotations

import json
import os
import posixpath
import tempfile
import time
from typing import Callable, Dict, List, Optional, Tuple

from .. import __version__
from . import windows

WINDOWS = os.name == "nt"
PACKAGE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the folder of the `pixeldeck` package
RESERVED = {"con", "prn", "aux", "nul", *(f"com{n}" for n in range(1, 10)), *(f"lpt{n}" for n in range(1, 10))}
ERROR_LOG = "pixeldeck-error.log"       # in the config folder
ERROR_LOG_MAX = 1_000_000               # bytes
# The sample decks, in the order of Help > Examples. The release puts the
# sample decks in `decks/`, next to this package (devtools/release.py,
# DECKS). In a git checkout, the sample decks are in `docs/`.
SAMPLE_DECKS = ("tutorial.pdeck", "showcase.pdeck")
SAMPLE_FOLDERS = ("decks", "docs")


def flushed(fp) -> None:
    """Write the open file's data to the disk and wait until the disk has
    it. On Windows, `os.fsync` calls `FlushFileBuffers`, which also empties
    the drive's own cache."""
    fp.flush()
    os.fsync(fp.fileno())


def windows_name_ok(name: str) -> bool:
    """Can Windows hold a file of this name? Not with `< > : " | ? *` or a
    control character in it (a `:` would write a hidden part of another
    file), nor ending in a dot or space, nor a device's name (`con`,
    `nul.pdeck`)."""
    return (bool(name) and not any(ch in '<>:"|?*' or ord(ch) < 32 for ch in name)
            and not name.endswith((".", " ")) and name.split(".")[0].strip().lower() not in RESERVED)


def _umask() -> int:
    mask = os.umask(0)
    os.umask(mask)
    return mask


def within(path: str, folder: str, same: Callable[[str, str], bool]) -> bool:
    """Is `path` the folder `folder`, or inside that folder? Both are
    absolute paths with forward slashes. `same(a, b)` says whether two
    names are the same name."""
    parts, top = path.rstrip("/").split("/"), folder.rstrip("/").split("/")
    return len(parts) >= len(top) and all(same(a, b) for a, b in zip(parts, top))


class Platform:
    fullscreen = True
    background_work = True     # long work runs in a thread of its own (editor/working.py)

    def display_size(self) -> Tuple[int, int]:
        """The size of the window (or screen, when fullscreen) in screen pixels."""
        raise NotImplementedError

    def set_fullscreen(self, on: bool) -> None:
        raise NotImplementedError

    def quit(self) -> None:
        raise NotImplementedError

    def log_error(self, text: str) -> str:
        """Keep the details of an error the program did not expect, for the
        user to read or send on: where they were written, or "" if nowhere."""
        return ""

    def set_backdrop(self, color: Tuple[int, int, int]) -> None:
        """The color of the bars beside the picture, where the window is not
        the picture's shape."""

    def move_pointer(self, cx: int, cy: int) -> None:
        """The arrow keys have moved Pixel Deck's own pointer to canvas
        pixel (cx, cy): move the hidden system pointer there too, where the
        system allows it (X11 does; Wayland does not, and there the mouse
        takes over again from where it is, as soon as it moves)."""

    # -- the system clipboard ------------------------------------------------------------
    # It holds one thing at a time: putting a picture there takes it over,
    # so that no text is left on it, and the other way round.
    def put_clipboard_image(self, png: bytes) -> None:
        """Offer a PNG on the system clipboard, for other programs to paste."""

    def get_clipboard_image(self) -> Optional[bytes]:
        """The PNG on the system clipboard, if there is one. On Linux, a
        GIF that a program offers is read first."""
        return None

    def get_clipboard_file(self) -> Optional[str]:
        """The path of the one file that a file manager copied to the system
        clipboard, if exactly one was copied. Any kind of file."""
        return None

    def put_clipboard_text(self, text: str) -> None:
        """Offer text on the system clipboard."""

    def get_clipboard_text(self) -> Optional[str]:
        """The text on the system clipboard, if there is any."""
        return None

    # -- files ---------------------------------------------------------------------------
    def home(self) -> str:
        raise NotImplementedError

    def start_folder(self) -> str:
        """The folder the program was started from."""
        return self.home()

    def list_dir(self, path: str) -> List[str]:
        raise NotImplementedError

    def is_dir(self, path: str) -> bool:
        raise NotImplementedError

    def read(self, path: str) -> bytes:
        raise NotImplementedError

    def write(self, path: str, data: bytes) -> None:
        raise NotImplementedError

    def join(self, folder: str, name: str) -> str:
        """The path of `name` in `folder`."""
        return posixpath.join(folder, name)

    def exists(self, path: str) -> bool:
        """Is there a file or folder of this name already? Asked as the
        system compares names: where capitals do not tell two files apart
        (Windows), `Talk.pdeck` is there when `talk.pdeck` is."""
        return posixpath.basename(path) in self.list_dir(posixpath.dirname(path) or "/")

    def is_hidden(self, path: str) -> bool:
        """Is this one of the files and folders the system keeps out of
        its own lists? A name starting with a period, everywhere."""
        return posixpath.basename(path.rstrip("/")).startswith(".")

    def display_path(self, path: str) -> str:
        home = self.home().rstrip("/")
        if path == home:
            return "~"
        if path.startswith(home + "/"):
            return "~" + path[len(home):]
        return path

    def program_folder(self) -> Optional[str]:
        """The folder in which the installer keeps the program and its
        sample decks. The result is None for a copy of the program that the
        installer did not install, such as a git checkout or a pip install.
        An update replaces the contents of that folder and an uninstall
        removes the folder, so the editor never saves a file there
        (`in_program_folder`)."""
        return None

    def in_program_folder(self, path: str) -> bool:
        """Is this file or folder the program folder, or inside it?"""
        folder = self.program_folder()
        return bool(folder) and within(path, folder, self.same_name)

    def sample_decks(self) -> List[str]:
        """The paths of the sample decks that Help > Examples opens, in the
        order of `SAMPLE_DECKS`. A sample deck that is missing is left out.
        A pip install has no sample decks."""
        return []

    def same_name(self, a: str, b: str) -> bool:
        """Do these two names refer to the same file? On Windows, names
        that differ only in capitalization are the same name."""
        return a == b

    # -- the recent list -----------------------------------------------------------------
    def recent(self) -> List[str]:
        raise NotImplementedError

    def add_recent(self, path: str) -> None:
        raise NotImplementedError

    def clear_recent(self) -> None:
        raise NotImplementedError

    # -- preferences ---------------------------------------------------------------------
    # Kept as they are given: what each one may be, and what it is when it is
    # missing or not one of those, is the program's to say (app.set_mode).
    def prefs(self) -> Dict[str, object]:
        """The preferences kept, by name."""
        return {}

    def set_pref(self, name: str, value) -> None:
        """Keep one preference for the next time the program starts."""


def config_folder(on_windows: bool = WINDOWS) -> str:
    """Where the preferences and the recent list are kept:
    `%APPDATA%/pixeldeck` on Windows; elsewhere `~/.config/pixeldeck`, or
    `$XDG_CONFIG_HOME/pixeldeck` when that is set."""
    if on_windows:
        base = windows.config_base()
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "pixeldeck")


class DiskFiles:
    """Files on the real disk, and the recent list and the preferences kept
    in the user's config folder."""

    MAX_RECENT = 35          # one per key of the Open recent submenu (editor/menus.py, RECENT_KEYS)
    on_windows = WINDOWS

    def __init__(self, config_dir: Optional[str] = None):
        self.config_dir = config_dir or config_folder(self.on_windows)
        self._start = os.getcwd().replace("\\", "/")
        self._program: Optional[str] = None      # the program folder after the first lookup, or "" if there is none
        self._samples: Optional[List[str]] = None   # the sample decks after the first lookup

    def log_error(self, text: str) -> str:
        """Appended to the error log in the config folder, with the time and
        the version. A log grown past ERROR_LOG_MAX starts again."""
        path = os.path.join(self.config_dir, ERROR_LOG)
        try:
            os.makedirs(self.config_dir, exist_ok=True)
            fresh = not os.path.exists(path) or os.path.getsize(path) > ERROR_LOG_MAX
            with open(path, "w" if fresh else "a", encoding="utf-8", errors="replace") as fp:
                fp.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')}, Pixel Deck {__version__}\n{text.rstrip()}\n\n")
        except OSError:
            return ""
        return path.replace("\\", "/")

    def read_head(self, path: str, size: int) -> bytes:
        """The first `size` bytes of a file, for what its start says (a
        picture's size) without reading it all."""
        with open(path, "rb") as fp:
            return fp.read(size)

    def home(self) -> str:
        return os.path.expanduser("~").replace("\\", "/")

    def start_folder(self) -> str:
        return self._start

    def program_folder(self) -> Optional[str]:
        """The installer puts this package in `app/`, next to its record
        `install.json` (installer.py). The folder that holds both is the
        program folder. The folder is looked up once and then remembered."""
        if self._program is None:
            app = os.path.dirname(PACKAGE)
            root = os.path.dirname(app)
            installed = os.path.basename(app) == "app" and os.path.isfile(os.path.join(root, "install.json"))
            self._program = os.path.realpath(root).replace("\\", "/") if installed else ""
        return self._program or None

    def sample_decks(self) -> List[str]:
        """The sample decks are in `decks/` next to this package, both in an
        install and in an unpacked release. In a git checkout, they are in
        `docs/`. The first of these folders that holds a sample deck is
        used. The sample decks are looked up once and then remembered."""
        if self._samples is None:
            self._samples = []
            top = os.path.dirname(PACKAGE)
            for folder in SAMPLE_FOLDERS:
                found = [os.path.join(top, folder, n) for n in SAMPLE_DECKS]
                found = [p.replace("\\", "/") for p in found if os.path.isfile(p)]
                if found:
                    self._samples = found
                    break
        return list(self._samples)

    def in_program_folder(self, path: str) -> bool:
        """The answer uses the file's real path, so a link that points
        into the program folder counts as inside the program folder."""
        folder = self.program_folder()
        if not folder:
            return False
        real = os.path.realpath(self.on_disk(path)).replace("\\", "/")
        return within(real, folder, self.same_name)

    def same_name(self, a: str, b: str) -> bool:
        return a.lower() == b.lower() if self.on_windows else a == b

    # On Windows the top of the tree, `/`, holds the drives, and a drive is
    # written `C:`, so that the folders in it are `C:/Users` as everywhere.
    def on_disk(self, path: str) -> str:
        """The path as the system is asked for it. A drive on its own gets
        its slash: without it Windows means the folder last used on that
        drive, not its top."""
        return path + "/" if self.on_windows and len(path) == 2 and path[1] == ":" else path

    def list_dir(self, path: str) -> List[str]:
        if self.on_windows and path == "/":
            return windows.drives()
        return os.listdir(self.on_disk(path))

    def is_dir(self, path: str) -> bool:
        return os.path.isdir(self.on_disk(path))

    def join(self, folder: str, name: str) -> str:
        if self.on_windows and folder == "/":
            return name                       # a drive: `C:`, not `/C:`
        return posixpath.join(folder, name)

    def exists(self, path: str) -> bool:
        return os.path.lexists(self.on_disk(path))

    def is_hidden(self, path: str) -> bool:
        if posixpath.basename(path.rstrip("/")).startswith("."):
            return True
        # A drive itself is often marked hidden; what is in it is asked about.
        return self.on_windows and len(path.rstrip("/")) > 2 and windows.hidden(path)

    def read(self, path: str) -> bytes:
        with open(path, "rb") as fp:
            return fp.read()

    def write(self, path: str, data: bytes) -> None:
        """Written whole or not at all: into a new file beside it, then put
        in its place. A symbolic link is followed, so the file it points to
        is the one replaced; on Windows a name Windows cannot hold is
        refused (the name after the last slash of either kind). A file that
        cannot be written is refused with `PermissionError`.

        The new file's data reaches the disk before the new file replaces
        the old file (`flushed`). After a power loss, the disk therefore
        holds either the old file or the complete new file."""
        if self.on_windows and not windows_name_ok(posixpath.basename(path.replace("\\", "/"))):
            raise OSError(f"{path}: not a name Windows can hold")
        if self.on_windows and path.startswith("/") and not path.startswith("//"):
            raise PermissionError(path)       # the list of drives holds no files
        real = os.path.realpath(path)
        if os.path.exists(real) and not os.access(real, os.W_OK):
            # A read-only file is refused. On Linux and macOS, renaming the
            # new file over the target needs only permission to write in the
            # folder, so the rename alone would replace the file.
            raise PermissionError(path)
        fd, tmp = tempfile.mkstemp(prefix=".pixeldeck-", suffix=".part", dir=os.path.dirname(real) or ".")
        try:
            with os.fdopen(fd, "wb") as fp:
                fp.write(data)
                flushed(fp)
            if os.path.exists(real):
                os.chmod(tmp, os.stat(real).st_mode & 0o7777)
            else:
                os.chmod(tmp, 0o666 & ~_umask())
            os.replace(tmp, real)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise

    # -- small files in the config folder ---------------------------------------------
    def _load(self, name: str, default):
        """What the JSON file `name` in the config folder holds, or `default`
        when it is missing or damaged, or holds another type of value."""
        try:
            with open(os.path.join(self.config_dir, name), encoding="utf-8") as fp:
                data = json.load(fp)
        except (OSError, ValueError):
            return default
        return data if isinstance(data, type(default)) else default

    def _save(self, name: str, data) -> None:
        """Keep `data` as the JSON file `name` in the config folder. A config
        folder that cannot be written is no reason to stop."""
        try:
            os.makedirs(self.config_dir, exist_ok=True)
            with open(os.path.join(self.config_dir, name), "w", encoding="utf-8") as fp:
                json.dump(data, fp, indent=1)
        except OSError:
            pass

    def recent(self) -> List[str]:
        return [p for p in self._load("recent.json", []) if isinstance(p, str)]

    def add_recent(self, path: str) -> None:
        path = os.path.abspath(path).replace("\\", "/")
        items = [path] + [p for p in self.recent() if p != path]
        self._save("recent.json", items[:self.MAX_RECENT])

    def clear_recent(self) -> None:
        self._save("recent.json", [])

    def prefs(self) -> Dict[str, object]:
        return self._load("prefs.json", {})

    def set_pref(self, name: str, value) -> None:
        self._save("prefs.json", dict(self.prefs(), **{name: value}))
