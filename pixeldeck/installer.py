"""Install, update and uninstall Pixel Deck for the current user.

    python3 installer.py install [--from DIR] [--yes] [--with-pillow] [--force]
    python3 installer.py update  [--yes] [--force]
    python3 installer.py uninstall [--yes] [--remove-preferences]
    python3 installer.py status

The same code on Linux and Windows (SPECIFICATION.md, 11.6). It uses
the standard library alone and imports nothing of Pixel Deck's, so the
install scripts can run it straight from the unpacked release, before
anything is installed, and an uninstall can run it from a copy outside the
folder it removes. `pixeldeck --update` and `--uninstall` come here too.

Where things go (nothing outside the user's own folders, no administrator):

    Linux                                   Windows
    ~/.local/share/pixeldeck/   the root    %LOCALAPPDATA%\\Programs\\PixelDeck\\
      app/        the program               app\\
      lib/        Pillow, if asked for      lib\\
      install.json  the record              install.json
      uninstall.sh  removes it, no Python   uninstall.cmd
    ~/.local/bin/pixeldeck                  bin\\pixeldeck.cmd, bin\\ on the user PATH
    ~/.local/share/applications/            Start menu: Pixel Deck.lnk
    ~/.local/share/mime/packages/           HKCU\\Software\\Classes (.pdeck)
    ~/.local/share/icons/hicolor/           Settings > Apps entry (HKCU)

Uninstalling is made safe in these ways, since it will be done often:
- It removes only what the record (`install.json`) lists, and only at the
  places this file would put things: a record that names any other place
  is refused, whatever it says.
- A file outside the root goes only if it is still exactly what was
  written there (its SHA-256 is in the record); one changed since is kept,
  and said so.
- In the root it removes its own folders and files by name, never the root
  as a whole; the root goes only if that leaves it empty, so whatever else
  was put there stays.
- Links are removed as links, never followed.
- A registry value goes only if it still holds what was written; a key
  only if it is Pixel Deck's own, or is left empty.
- Only its own entry is taken out of the user PATH; the rest, and the
  value's type, are kept.
- The preferences and the recent list stay unless asked for.
- It can run again after a failure, or after things were removed by hand:
  what is already gone is passed over.
The record is written after each step of an install, so even an install
that stopped half-way can be undone.

An install replaces only the files that the installer owns, and a failed
install leaves a working program:
- Outside the root, a file that already exists is replaced only if the
  installer wrote the file and nobody has changed the file since. Any
  other file is kept. The install reports each kept file, and the rest of
  the install still works.
- The record names the version that is really in app/. The new version
  is written to the record only after the new program is in place. The
  record marks an install that did not finish, and `update` finishes
  that install.
- If the new program cannot be put in place, the previous program is
  restored.
"""

from __future__ import annotations

import os
import sys

# Run as a script, this file's folder would come first on the module path,
# and the program's own platform/ would hide the standard library's
# `platform` (which other standard modules import): it is taken off first.
if sys.path and os.path.abspath(sys.path[0] or os.curdir) == os.path.dirname(os.path.abspath(__file__)):
    del sys.path[0]

import argparse                                                # noqa: E402
import hashlib                                                 # noqa: E402
import json                                                    # noqa: E402
import re                                                      # noqa: E402
import shutil                                                  # noqa: E402
import stat                                                    # noqa: E402
import subprocess                                              # noqa: E402
import tempfile                                               # noqa: E402
import time                                                   # noqa: E402
import urllib.request                                         # noqa: E402
import zipfile                                                # noqa: E402
from typing import Callable, Dict, List, Optional             # noqa: E402

NAME = "Pixel Deck"
MARK = "pixeldeck-installer"          # in every text file written outside the program's folder
DEFAULT_SOURCE = "https://github.com/photonymous/pixeldeck/releases/latest/download"
RECORD = "install.json"
FORMAT = 1
ZIP, VERSION_FILE, SUMS = "pixeldeck.zip", "VERSION", "SHA256SUMS"
ICON_SIZES = (16, 32, 48, 64, 128, 256)
PROG_ID = "PixelDeck.Deck"
CLASSES = "Software\\Classes"
UNINSTALL_KEY = "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\PixelDeck"
OWN_KEYS = (CLASSES + "\\" + PROG_ID, UNINSTALL_KEY)          # Pixel Deck's alone: removed whole
# What an install puts in the root, by name: an uninstall removes these and nothing else there.
ROOT_ITEMS = ("app", "app.new", "app.old", "lib", "bin", "icons", "pixeldeck.ico",
              "uninstall.sh", "uninstall.cmd", RECORD, RECORD + ".tmp")
COPIED = ("pixeldeck", "decks", "README.md", "LICENSE")       # from the unpacked release into app/


class Failed(Exception):
    """Something the user is told in one sentence, without a traceback."""


# ---------------------------------------------------------------------------
# Where things go
# ---------------------------------------------------------------------------
class Layout:
    """Every place an install may write, for one user. `env` stands for
    os.environ and `home` for the user's folder, so the tests can install
    into a made-up one; `windows` picks the system's set of places."""

    def __init__(self, windows: Optional[bool] = None, env: Optional[Dict[str, str]] = None,
                 home: Optional[str] = None):
        self.windows = (os.name == "nt") if windows is None else windows
        self.env = dict(os.environ if env is None else env)
        self.home = home or self.env.get("USERPROFILE" if self.windows else "HOME") or os.path.expanduser("~")
        j = os.path.join
        if self.windows:
            local = self.env.get("LOCALAPPDATA") or j(self.home, "AppData", "Local")
            roaming = self.env.get("APPDATA") or j(self.home, "AppData", "Roaming")
            self.root = j(local, "Programs", "PixelDeck")
            self.bin_dir = j(self.root, "bin")
            self.launcher = j(self.bin_dir, "pixeldeck.cmd")
            self.shortcut = j(roaming, "Microsoft", "Windows", "Start Menu", "Programs", NAME + ".lnk")
            self.config = j(roaming, "pixeldeck")
            self.desktop = self.mime = None
            self.icons: Dict[int, str] = {}
        else:
            data = self.env.get("XDG_DATA_HOME") or j(self.home, ".local", "share")
            self.data = data
            self.root = j(data, "pixeldeck")
            self.bin_dir = j(self.home, ".local", "bin")
            self.launcher = j(self.bin_dir, "pixeldeck")
            self.shortcut = None
            self.desktop = j(data, "applications", "pixeldeck.desktop")
            self.mime = j(data, "mime", "packages", "pixeldeck.xml")
            self.icons = {n: j(data, "icons", "hicolor", f"{n}x{n}", "apps", "pixeldeck.png") for n in ICON_SIZES}
            self.config = j(self.env.get("XDG_CONFIG_HOME") or j(self.home, ".config"), "pixeldeck")
        self.app = j(self.root, "app")
        self.lib = j(self.root, "lib")
        self.record = j(self.root, RECORD)

    def outside(self) -> List[str]:
        """The only files outside the root an install may write, and so the
        only ones an uninstall may remove."""
        places = [self.desktop, self.mime, self.shortcut, *self.icons.values()]
        if not self.windows:
            places.append(self.launcher)
        return [p for p in places if p]

    def launch_script(self) -> str:
        return os.path.join(self.app, "launch.pyw" if self.windows else "launch.py")


def same_path(a: str, b: str, windows: bool) -> bool:
    a, b = os.path.normpath(a), os.path.normpath(b)
    return a.lower() == b.lower() if windows else a == b


# Windows' own programs, by full path: a bare name is looked for in the
# current folder first, where a file of that name would run instead.
SYSTEM_TOOLS = {"powershell": "WindowsPowerShell\\v1.0\\powershell.exe", "reg": "reg.exe",
                "find": "find.exe", "choice": "choice.exe", "chcp": "chcp.com"}


def system_tool(name: str) -> str:
    return os.path.join(os.environ.get("SystemRoot") or "C:\\Windows", "System32", SYSTEM_TOOLS[name])


def cmd_tool(name: str) -> str:
    """The same, as a batch file names it."""
    return f"\"%SystemRoot%\\System32\\{SYSTEM_TOOLS[name]}\""


# ---------------------------------------------------------------------------
# What Windows is asked to do, kept apart so the tests can stand in for it
# ---------------------------------------------------------------------------
class Windows:
    """The registry under HKEY_CURRENT_USER, the Start menu shortcut and the
    notices that tell Explorer something changed."""

    def __init__(self):
        import winreg                      # only on Windows
        self.reg = winreg

    def get(self, key: str, name: str):
        """(value, type) of a value, or None if there is no such value. Any
        other failure stops the install: a PATH that could not be read must
        never be taken for an empty one and written back as just ours."""
        r = self.reg
        try:
            with r.OpenKey(r.HKEY_CURRENT_USER, key) as k:
                return r.QueryValueEx(k, name)
        except FileNotFoundError:
            return None
        except OSError as e:
            raise Failed(f"HKCU\\{key} {name or '(default)'} could not be read ({e.strerror or e}); "
                         "no further changes were made.")

    def set(self, key: str, name: str, value, kind: Optional[int] = None) -> None:
        r = self.reg
        if kind is None:
            kind = r.REG_DWORD if isinstance(value, int) else r.REG_SZ
        with r.CreateKey(r.HKEY_CURRENT_USER, key) as k:
            r.SetValueEx(k, name, 0, kind, value)

    def delete_value(self, key: str, name: str) -> None:
        r = self.reg
        try:
            with r.OpenKey(r.HKEY_CURRENT_USER, key, 0, r.KEY_SET_VALUE) as k:
                r.DeleteValue(k, name)
        except OSError:
            pass

    def is_empty(self, key: str) -> bool:
        r = self.reg
        try:
            with r.OpenKey(r.HKEY_CURRENT_USER, key) as k:
                subkeys, values, _ = r.QueryInfoKey(k)
                return subkeys == 0 and values == 0
        except OSError:
            return False

    def exists(self, key: str) -> bool:
        r = self.reg
        try:
            r.CloseKey(r.OpenKey(r.HKEY_CURRENT_USER, key))
            return True
        except OSError:
            return False

    def delete_tree(self, key: str) -> None:
        r = self.reg
        try:
            with r.OpenKey(r.HKEY_CURRENT_USER, key) as k:
                children = []
                i = 0
                while True:
                    try:
                        children.append(r.EnumKey(k, i))
                    except OSError:
                        break
                    i += 1
            for child in children:
                self.delete_tree(key + "\\" + child)
            r.DeleteKey(r.HKEY_CURRENT_USER, key)
        except OSError:
            pass

    expand_sz = property(lambda self: self.reg.REG_EXPAND_SZ)

    def shortcut(self, lnk: str, target: str, args: str, icon: str, folder: str) -> None:
        """A .lnk file, made by Windows' own shell object through PowerShell;
        the values go in by environment, so no quoting can go wrong."""
        script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:PD_LNK); "
                  "$s.TargetPath = $env:PD_TARGET; $s.Arguments = $env:PD_ARGS; "
                  "$s.WorkingDirectory = $env:PD_FOLDER; $s.IconLocation = $env:PD_ICON; "
                  "$s.Description = 'Slide decks in pixel art'; $s.Save()")
        env = dict(os.environ, PD_LNK=lnk, PD_TARGET=target, PD_ARGS=args, PD_ICON=icon, PD_FOLDER=folder)
        subprocess.run([system_tool("powershell"), "-NoProfile", "-NonInteractive", "-Command", script],
                       env=env, check=True, capture_output=True)

    def changed(self) -> None:
        """Tell Explorer the file types and the environment changed."""
        import ctypes
        try:
            ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)        # SHCNE_ASSOCCHANGED
            result = ctypes.c_size_t()
            ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 2000,
                                                     ctypes.byref(result))         # WM_SETTINGCHANGE
        except (AttributeError, OSError):
            pass


# ---------------------------------------------------------------------------
# Small pieces
# ---------------------------------------------------------------------------
def reason(e: BaseException) -> str:
    """The reason that the system gave for refusing an operation."""
    return (e.strerror if isinstance(e, OSError) and e.strerror else str(e)).rstrip(".")


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for block in iter(lambda: fp.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def version_of(package_dir: str) -> str:
    """The `__version__` in a copy of the program, read, not imported."""
    with open(os.path.join(package_dir, "__init__.py"), encoding="utf-8") as fp:
        m = re.search(r'^__version__\s*=\s*"([^"]+)"', fp.read(), re.M)
    if not m:
        raise Failed(f"No version was found in {package_dir}.")
    return m.group(1)


def installed_version(layout: "Layout") -> Optional[str]:
    """The version of the program in app/, read from the program itself.
    This is the version that is really installed, regardless of what the
    record says. The result is None if app/ holds no program."""
    try:
        return version_of(os.path.join(layout.app, "pixeldeck"))
    except (OSError, Failed):
        return None


def version_key(v: str):
    """1.10.0 after 1.9.0: the numbers compared as numbers."""
    return tuple(int(n) if n.isdigit() else 0 for n in re.split(r"[.\-+]", v.strip()))


def sh_quote(s: str) -> str:
    return "'" + s.replace("'", "'\\''") + "'"


def desktop_arg(s: str) -> str:
    """One argument of a desktop entry's Exec line, by the Desktop Entry
    rules: quoted, with `"`, `` ` ``, `$` and `\\` escaped by a backslash,
    then every backslash doubled (the rule for any string value), and `%`
    written `%%`."""
    q = "".join("\\" + c if c in '"`$\\' else c for c in s).replace("\\", "\\\\")
    return '"' + q.replace("%", "%%") + '"'


# The folders a batch file names through a variable: cmd.exe reads a batch
# file in the console's code page, never as UTF-8, so a user name with an
# accent typed into the file would be mangled; a variable is expanded right
# whatever the code page.
CMD_VARIABLES = ("LOCALAPPDATA", "APPDATA", "USERPROFILE")


def cmd_path(path: str, env: Dict[str, str], root: Optional[str] = None, root_var: str = "") -> str:
    """`path` as a batch file writes it: under `root` through `root_var`,
    else under one of CMD_VARIABLES through it, the rest with `%` doubled."""
    def under(top: str) -> Optional[str]:
        top = top.rstrip("\\/")
        if top and path.lower().startswith(top.lower()) and path[len(top):len(top) + 1] in ("", "\\", "/"):
            return path[len(top):]
        return None
    if root:
        rest = under(root)
        if rest is not None:
            return root_var + rest.replace("%", "%%")
    for var in sorted(CMD_VARIABLES, key=lambda v: -len(env.get(v) or "")):
        rest = under(env.get(var) or "")
        if rest is not None:
            return f"%{var}%" + rest.replace("%", "%%")
    return path.replace("%", "%%")


def cmd_text(lines: List[str]) -> str:
    """A batch file's text. Should anything outside ASCII remain (a Python
    in a folder no variable names), the console is switched to UTF-8 first,
    which cmd.exe then reads the rest of the file in."""
    if not all(ord(c) < 128 for line in lines for c in line):
        lines = lines[:1] + [f"{cmd_tool('chcp')} 65001 >nul"] + lines[1:]
    return "\r\n".join(lines) + "\r\n"


def write_text(path: str, text: str, newline: str = "\n") -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline=newline) as fp:
        fp.write(text)
    os.replace(tmp, path)


def remove_tree(path: str) -> None:
    """A folder and what is in it, links removed as links (never followed),
    read-only files made writable first (Windows refuses them otherwise)."""
    if os.path.islink(path) or (os.path.exists(path) and not os.path.isdir(path)):
        os.remove(path)
        return
    if not os.path.isdir(path):
        return

    def writable(func, p, _exc):
        os.chmod(p, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        func(p)
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=writable)
    else:
        shutil.rmtree(path, onerror=writable)


def safe_extract(zip_path: str, into: str) -> None:
    """Unpack a release, refusing any name that would land outside `into`."""
    base = os.path.realpath(into)
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            name = info.filename
            target = os.path.realpath(os.path.join(base, name))
            if name.startswith(("/", "\\")) or ".." in re.split(r"[/\\]", name) or \
                    os.path.commonpath([base, target]) != base:
                raise Failed(f"The download contains a file with an unsafe name ({name}). Nothing was installed.")
        z.extractall(base)


# ---------------------------------------------------------------------------
# Fetching a release
# ---------------------------------------------------------------------------
def source() -> str:
    """Where releases come from: PIXELDECK_SOURCE (a folder or a web
    address) in place of the project's latest release."""
    return os.environ.get("PIXELDECK_SOURCE") or DEFAULT_SOURCE


def fetch(name: str, src: Optional[str] = None, timeout: float = 30) -> bytes:
    """A file of the release. A web address must be https://, unless the
    user named another in PIXELDECK_SOURCE (a test server, say); and an
    https:// one must not be redirected to anything less."""
    src = src or source()
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", src):
        secure = src.lower().startswith("https://")
        if not secure and src != os.environ.get("PIXELDECK_SOURCE"):
            raise Failed(f"{src} is not an https:// address, so nothing was downloaded. "
                         "To use this address anyway, set PIXELDECK_SOURCE to it.")
        url = src.rstrip("/") + "/" + name
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "pixeldeck-installer"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if secure and not r.geturl().lower().startswith("https://"):
                    raise Failed(f"{url} was redirected to an address that is not https://.")
                return r.read()
        except Failed:
            raise
        except Exception as e:           # every way the network can fail ends in the same sentence
            raise Failed(f"Could not fetch {url} ({e}).")
    path = os.path.join(src, name)
    try:
        with open(path, "rb") as fp:
            return fp.read()
    except OSError as e:
        raise Failed(f"Could not read {path} ({e.strerror}).")


def latest_version(src: Optional[str] = None, timeout: float = 30) -> str:
    v = fetch(VERSION_FILE, src, timeout).decode("utf-8", "replace").strip()
    if not re.fullmatch(r"\d+(\.\d+)*", v):
        raise Failed(f"The version number of the release could not be read ({v[:40]!r}).")
    return v


def download(into: str, src: Optional[str] = None) -> str:
    """Fetch the release zip, check it against SHA256SUMS, unpack it into
    `into`; the folder unpacked, which holds pixeldeck/installer.py."""
    data = fetch(ZIP, src)
    sums = fetch(SUMS, src).decode("utf-8", "replace")
    want = next((line.split()[0].lower() for line in sums.splitlines()
                 if line.split()[1:] and line.split()[-1].lstrip("*") == ZIP), None)
    if want is None:
        raise Failed(f"{SUMS} does not list {ZIP}. Nothing was installed.")
    if hashlib.sha256(data).hexdigest() != want:
        raise Failed("The download is damaged: its checksum does not match. Nothing was installed.")
    zpath = os.path.join(into, ZIP)
    with open(zpath, "wb") as fp:
        fp.write(data)
    unpacked = os.path.join(into, "release")
    os.makedirs(unpacked)
    safe_extract(zpath, unpacked)
    if not os.path.isfile(os.path.join(unpacked, "pixeldeck", "installer.py")):
        raise Failed("The download is not a Pixel Deck release. Nothing was installed.")
    return unpacked


# ---------------------------------------------------------------------------
# The record
# ---------------------------------------------------------------------------
def read_record(layout: Layout) -> Optional[dict]:
    try:
        with open(layout.record, encoding="utf-8") as fp:
            rec = json.load(fp)
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) and rec.get("format") == FORMAT else None


def write_record(layout: Layout, rec: dict) -> None:
    os.makedirs(layout.root, exist_ok=True)
    tmp = layout.record + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(rec, fp, indent=1)
    os.replace(tmp, layout.record)


# ---------------------------------------------------------------------------
# Install
# ---------------------------------------------------------------------------
LAUNCH = '''"""Starts the installed Pixel Deck ({mark}: written by its installer)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(os.path.dirname(HERE), "lib")         # Pillow, when the installer put it there
sys.path[:0] = [HERE] + ([LIB] if os.path.isdir(LIB) else [])
from pixeldeck.__main__ import main

sys.exit(main())
'''


class Installer:
    """One install, update or uninstall. `say` prints, `ask` asks a yes or
    no (both stand-ins in the tests); `win` does Windows' part."""

    def __init__(self, layout: Optional[Layout] = None, say: Optional[Callable[[str], None]] = None,
                 ask: Optional[Callable[[str, bool], bool]] = None, win=None,
                 python: Optional[str] = None, run: Callable = subprocess.run):
        self.layout = layout or Layout()
        self.say = say or (lambda text: print(text, flush=True))     # before what a child process prints
        self.ask = ask or ask_terminal
        self.win = win if win is not None else (Windows() if self.layout.windows else None)
        self.python = python or sys.executable
        self.run = run
        self.rec: dict = {}
        self.launcher_ours = True        # false when another file has the launcher's name and was kept
        self.step = ""                   # the step in progress: `main` names it if the install stops
        self.kept: List[str] = []        # files outside the root that already existed and were not replaced
        self.unwritten: List[str] = []   # files outside the root that could not be written, each with its reason

    # -- the record, kept as the install goes ----------------------------
    def begin_record(self) -> None:
        """Start the record of an install. The record keeps the version
        that is installed now, or "" if no version is installed, and
        `finished` is false. `install` writes the new version after the new
        program is in place, and sets `finished` when the whole install is
        done. The record therefore never names a version that is not
        installed, and `update` can tell that an install stopped partway."""
        old = read_record(self.layout) or {}
        self.rec = {"format": FORMAT, "version": installed_version(self.layout) or "", "finished": False,
                    "root": self.layout.root,
                    "python": self.python, "pythonw": self.pythonw(),
                    "installed": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "files": dict(old.get("files", {})),          # path: sha256, outside the root
                    "registry": list(old.get("registry", [])),    # [key, name, value written]
                    "made": list(old.get("made", [])),            # folders it created, outside the root
                    "path_entry": old.get("path_entry")}
        self.make_dirs(os.path.dirname(self.layout.root))      # and writes the record

    def note_file(self, path: str) -> None:
        self.rec["files"][path] = sha256(path)
        write_record(self.layout, self.rec)

    def make_dirs(self, folder: str) -> None:
        """A folder and those above it that are missing, each noted, so an
        uninstall can take away the folders an install made, and no others."""
        missing = []
        while folder and not os.path.isdir(folder) and folder != os.path.dirname(folder):
            missing.append(folder)
            folder = os.path.dirname(folder)
        for f in reversed(missing):
            os.makedirs(f, exist_ok=True)
            if f not in self.rec["made"]:
                self.rec["made"].append(f)
        write_record(self.layout, self.rec)

    def note_value(self, key: str, name: str, value) -> None:
        self.rec["registry"] = [e for e in self.rec["registry"] if e[:2] != [key, name]] + [[key, name, value]]
        write_record(self.layout, self.rec)

    def pythonw(self) -> str:
        """On Windows, the Python that opens no console window."""
        if not self.layout.windows:
            return self.python
        w = os.path.join(os.path.dirname(self.python), "pythonw.exe")
        return w if os.path.isfile(w) else self.python

    # -- install ------------------------------------------------------------
    def install(self, from_dir: str, with_pillow: bool = False, force: bool = False) -> str:
        """`force`: replace an app/ folder even with no record saying it is
        Pixel Deck's. Pillow is added when asked for, and brought up to date
        whenever lib/ holds it already (an update never asks for it)."""
        L = self.layout
        package = os.path.join(from_dir, "pixeldeck")
        if not os.path.isfile(os.path.join(package, "__main__.py")):
            raise Failed(f"{from_dir} does not contain Pixel Deck: pixeldeck/__main__.py is missing.")
        version = version_of(package)
        before = read_record(L)
        if before is None and os.path.lexists(L.app) and not force:
            raise Failed(f"{L.app} already exists, but no install record ({RECORD}) shows that it "
                         "belongs to Pixel Deck. Nothing was changed. Move that folder elsewhere and run the "
                         "installer again, or run the installer with --force to replace the folder.")
        if before is not None:
            self.step = "restoring the previous program"
            self.recover_app()
        was = installed_version(L) if before is not None else None
        self.step = "writing the install record"
        self.begin_record()
        self.step = "putting the program in place"
        try:
            self.put_app(from_dir)
        except Failed:
            if before is not None and was is not None and installed_version(L) == was:
                # The previous program is in place and nothing else was changed,
                # so the record keeps the `finished` value that it had before.
                self.rec["finished"] = before.get("finished", True)
                write_record(L, self.rec)
            raise
        self.rec["version"] = version                    # accurate from now on: the new program is in app/
        write_record(L, self.rec)
        self.step = "registering Pixel Deck with Windows" if L.windows else "adding the launcher and the menu entry"
        if L.windows:
            self.integrate_windows()
        else:
            self.integrate_linux()
        if with_pillow or os.path.isdir(L.lib):
            self.step = "installing Pillow"
            self.add_pillow()
        self.step = "writing the uninstall script"
        self.write_uninstall_script()
        self.rec["finished"] = True
        write_record(L, self.rec)
        self.step = ""
        self.report(version, was)
        return version

    def put_app(self, from_dir: str) -> None:
        """The program into app/, safely: the new copy is made in app.new/
        and swapped in by two renames: app/ to app.old/, then app.new/ to
        app/. If the first rename fails, the previous program has not
        moved. If the second rename fails, the previous program is renamed
        back. Either way the previous version still works, and `Failed`
        says so."""
        L = self.layout
        new, old = L.app + ".new", L.app + ".old"
        remove_tree(new)
        os.makedirs(new)
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
        for name in COPIED:
            src = os.path.join(from_dir, name)
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(new, name), ignore=ignore)
            elif os.path.isfile(src):
                shutil.copy2(src, os.path.join(new, name))
        for script in ("launch.py", "launch.pyw"):
            write_text(os.path.join(new, script), LAUNCH.format(mark=MARK))
        remove_tree(old)                                 # a leftover of an update that could not finish
        had = os.path.isdir(L.app)
        if had:
            try:
                self.rename(L.app, old)
            except OSError:
                remove_tree(new)
                raise Failed("The program's folder is in use. Close Pixel Deck and try again. "
                             "The installed version was not changed.")
        try:
            self.rename(new, L.app)
        except OSError as e:
            why = e.strerror or str(e)
            if had:
                try:
                    self.rename(old, L.app)
                except OSError:
                    raise Failed(f"The new version could not be put in place ({why}), and the previous version "
                                 f"could not be restored. The previous version is in {old}. Run the installer "
                                 "again. The installer restores the previous version before it does anything "
                                 "else.")
            try:
                remove_tree(new)
            except OSError:
                pass                                     # removed by the next install or the uninstall
            raise Failed(f"The new version could not be put in place ({why}). "
                         + ("The previous version is still installed." if had else "Nothing was installed."))
        try:
            remove_tree(old)
        except OSError:
            pass                                         # removed by the next install or the uninstall

    def recover_app(self) -> None:
        """Restore the previous program after an earlier swap that stopped
        between its two renames. Such a swap leaves no app/ folder and
        leaves the previous program in app.old/. The previous program is
        restored before anything else is done, so that a working program
        exists even if this install also fails."""
        app, old = self.layout.app, self.layout.app + ".old"
        if not os.path.lexists(app) and os.path.isdir(old):
            self.rename(old, app)

    def rename(self, src: str, dst: str) -> None:
        """Rename a folder. On Windows, a folder that a program has just
        stopped using can stay locked for a moment while a virus scanner or
        the search index reads it. A refused rename is therefore tried
        again for two seconds."""
        tries = 10 if self.layout.windows else 1
        for n in range(tries):
            try:
                os.rename(src, dst)
                return
            except OSError:
                if n == tries - 1:
                    raise
                time.sleep(0.2)

    # -- files outside the root ---------------------------------------------
    def own(self, path: str, data: bytes) -> bool:
        """May the installer replace the file at `path` with `data`? Only
        if the installer wrote that file and nobody has changed the file
        since. Any of three signs shows that. The file already holds
        `data`. The record lists the file, and the file's checksum is still
        the checksum in the record. The record does not list the file, but
        the file carries `MARK`: an install that stopped before it recorded
        the file leaves the file in that state. A link, a folder, a file of
        another program and a file that was changed after the installer
        wrote it do not belong to the installer, and are not replaced."""
        if os.path.islink(path) or not os.path.isfile(path):
            return False
        try:
            with open(path, "rb") as fp:
                have = fp.read()
        except OSError:
            return False
        if have == data:
            return True
        digest = self.rec["files"].get(path)
        if digest is not None:
            return hashlib.sha256(have).hexdigest() == digest
        return MARK.encode("ascii") in have

    def put_file(self, path: str, data: bytes, mode: Optional[int] = None) -> bool:
        """Write one of the install's files outside the root, and add the
        file to the record. The data is written completely to a temporary
        file in the same folder, and the temporary file is then moved into
        place, so nothing is ever written through a link. An existing file
        that the installer does not own (`own`) is kept and added to
        `kept`. A file that cannot be written is skipped and added to
        `unwritten`. Neither case stops the install. The result is True if
        the file at `path` is now the installer's own file."""
        if os.path.lexists(path) and not self.own(path, data):
            self.kept.append(path)
            return False
        tmp = None
        try:
            self.make_dirs(os.path.dirname(path))
            fd, tmp = tempfile.mkstemp(prefix=".pixeldeck-", suffix=".part", dir=os.path.dirname(path))
            with os.fdopen(fd, "wb") as fp:
                fp.write(data)
            os.chmod(tmp, 0o644 if mode is None else mode)
            os.replace(tmp, path)
        except OSError as e:
            if tmp is not None and os.path.lexists(tmp):
                os.remove(tmp)
            self.unwritten.append(f"{path} ({reason(e)})")
            return False
        self.note_file(path)
        return True

    def icon_file(self, size: int) -> Optional[str]:
        p = os.path.join(self.layout.app, "pixeldeck", "data", "icons", f"pixeldeck-{size}.png")
        return p if os.path.isfile(p) else None

    def integrate_linux(self) -> None:
        L = self.layout
        launch = L.launch_script()
        py = sh_quote(self.python)
        launcher = (f"#!/bin/sh\n# {MARK}: starts Pixel Deck. `pixeldeck --uninstall` removes it.\n"
                    f"if [ ! -x {py} ]; then\n"
                    f"    echo \"Pixel Deck cannot find its Python (\"{py}\"). Run the installer again.\""
                    " >&2\n"
                    "    exit 1\n"
                    "fi\n"
                    f"exec {py} {sh_quote(launch)} \"$@\"\n")
        self.launcher_ours = self.put_file(L.launcher, launcher.encode("utf-8"), 0o755)
        # The menu entry starts the launcher. If another file has the launcher's
        # name and was kept, the menu entry starts the program directly instead.
        start = desktop_arg(L.launcher) if self.launcher_ours else f"{desktop_arg(self.python)} {desktop_arg(launch)}"
        self.put_file(L.desktop, ("[Desktop Entry]\n"
                                  f"# {MARK}: `pixeldeck --uninstall` removes it.\n"
                                  "Type=Application\n"
                                  f"Name={NAME}\n"
                                  "Comment=Slide decks in pixel art\n"
                                  f"Exec={start} %f\n"
                                  "Icon=pixeldeck\n"
                                  "Terminal=false\n"
                                  "Categories=Office;Presentation;\n"
                                  "MimeType=application/x-pixeldeck;\n"
                                  "StartupWMClass=Pixeldeck\n").encode("utf-8"))
        # XML does not allow "--" inside a comment, and update-mime-database
        # ignores a file it cannot parse, so this comment cannot name the
        # --uninstall option the way the other files do.
        self.put_file(L.mime, ('<?xml version="1.0" encoding="UTF-8"?>\n'
                               f"<!-- {MARK}: uninstalling Pixel Deck removes this file. -->\n"
                               '<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">\n'
                               '  <mime-type type="application/x-pixeldeck">\n'
                               "    <comment>Pixel Deck slide deck</comment>\n"
                               '    <icon name="pixeldeck"/>\n'      # decks show the program's icon, as on Windows
                               '    <glob pattern="*.pdeck"/>\n'
                               "  </mime-type>\n"
                               "</mime-info>\n").encode("utf-8"))
        for size, dest in L.icons.items():
            src = self.icon_file(size)
            if src:
                with open(src, "rb") as fp:
                    self.put_file(dest, fp.read())
        self.refresh_linux()

    def refresh_linux(self) -> None:
        """The desktop's caches of menu entries, file types and icons,
        rebuilt by its own tools where they are installed. The icons' cache
        only where there already is one: where there is, the desktop looks
        nowhere else, so icons added or removed beside a stale cache are
        not seen (a gear for Pixel Deck); where there is none, the desktop
        reads the folders themselves, and none is made."""
        L = self.layout
        hicolor = os.path.join(L.data, "icons", "hicolor")
        for cmd, folder in ((["update-mime-database"], os.path.join(L.data, "mime")),
                            (["update-desktop-database"], os.path.dirname(L.desktop)),
                            (["gtk-update-icon-cache", "--force", "--ignore-theme-index", "--quiet"],
                             hicolor if os.path.isfile(os.path.join(hicolor, "icon-theme.cache")) else None)):
            if folder and shutil.which(cmd[0], path=L.env.get("PATH")) and os.path.isdir(folder):
                try:
                    self.run(cmd + [folder], capture_output=True, timeout=60)
                except (OSError, subprocess.SubprocessError):
                    pass

    def integrate_windows(self) -> None:
        L, w = self.layout, self.win
        launch = L.launch_script()
        console = self.python
        self.make_dirs(os.path.dirname(L.shortcut))
        py = cmd_path(console, L.env)
        write_text(L.launcher, cmd_text([
            "@echo off", f"rem {MARK}: starts Pixel Deck from a terminal.",
            f"if exist \"{py}\" goto run",
            f"echo Pixel Deck cannot find its Python (\"{py}\"). Run the installer again.",
            "exit /b 1",
            ":run",
            f"\"{py}\" \"%~dp0..\\app\\launch.py\" %*"]), newline="")
        ico = os.path.join(L.app, "pixeldeck", "data", "icons", "pixeldeck.ico")
        icon = ico if os.path.isfile(ico) else self.pythonw()
        opener = f"\"{self.pythonw()}\" \"{launch}\" \"%1\""
        # The open command runs pythonw.exe, so without the Application key and
        # FriendlyAppName, Explorer's Open with list shows Python's name and icon.
        prog = CLASSES + "\\" + PROG_ID
        for key, name, value in ((CLASSES + "\\.pdeck", "", PROG_ID),
                                 (prog, "", "Pixel Deck slide deck"),
                                 (prog + "\\DefaultIcon", "", icon),
                                 (prog + "\\Application", "ApplicationName", NAME),
                                 (prog + "\\Application", "ApplicationIcon", icon),
                                 (prog + "\\Application", "ApplicationDescription", "Slide decks in pixel art"),
                                 (prog + "\\shell\\open", "FriendlyAppName", NAME),
                                 (prog + "\\shell\\open\\command", "", opener),
                                 (UNINSTALL_KEY, "DisplayName", NAME),
                                 (UNINSTALL_KEY, "DisplayVersion", self.rec["version"]),
                                 (UNINSTALL_KEY, "Publisher", NAME),
                                 (UNINSTALL_KEY, "DisplayIcon", icon),
                                 (UNINSTALL_KEY, "InstallLocation", L.root),
                                 (UNINSTALL_KEY, "UninstallString",
                                  f"\"{console}\" \"{os.path.join(L.app, 'launch.py')}\" --uninstall"),
                                 (UNINSTALL_KEY, "NoModify", 1),
                                 (UNINSTALL_KEY, "NoRepair", 1)):
            self.note_value(key, name, value)             # noted first: a value half-written is still undone
            w.set(key, name, value)
        self.add_to_path(L.bin_dir)
        self.put_shortcut(launch, icon)
        w.changed()

    def put_shortcut(self, launch: str, icon: str) -> None:
        """Make the Start menu shortcut, which is outside the root. An
        existing shortcut is replaced only if the record lists the shortcut
        and its checksum is still the checksum in the record. Any other
        existing shortcut is kept and added to `kept`. Windows makes the
        shortcut, through PowerShell. If PowerShell fails, the install
        continues without the shortcut, and the shortcut is added to
        `unwritten`: Pixel Deck still starts from a terminal and from a
        double-clicked deck."""
        L = self.layout
        if os.path.lexists(L.shortcut):
            digest = self.rec["files"].get(L.shortcut)
            if digest is None or os.path.islink(L.shortcut) or not os.path.isfile(L.shortcut) \
                    or sha256(L.shortcut) != digest:
                self.kept.append(L.shortcut)
                return
        try:
            self.win.shortcut(L.shortcut, self.pythonw(), f"\"{launch}\"", icon, L.home)
        except (OSError, subprocess.SubprocessError) as e:
            self.unwritten.append(f"{L.shortcut} ({reason(e)})")
            return
        self.note_file(L.shortcut)

    def add_to_path(self, folder: str) -> None:
        w = self.win
        got = w.get("Environment", "Path")
        value, kind = got if got else ("", w.expand_sz)
        parts = [p for p in str(value).split(";") if p]
        self.rec["path_entry"] = folder
        write_record(self.layout, self.rec)
        if not any(same_path(p, folder, True) for p in parts):
            w.set("Environment", "Path", ";".join(parts + [folder]), kind)

    def add_pillow(self) -> None:
        """Pillow, for JPEG import, into the install's own lib/: the user's
        Python is left as it was. With --upgrade, since pip --target leaves
        a copy already there alone: Pillow reads untrusted files, and a copy
        built for an older Python stops importing under a newer one."""
        self.say("Installing Pillow for JPEG import..." if not os.path.isdir(self.layout.lib) else
                 "Updating Pillow for JPEG import...")
        r = self.run([self.python, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                      "--upgrade", "--target", self.layout.lib, "Pillow"], capture_output=True, text=True)
        if r.returncode != 0:
            self.say("Pillow could not be installed. Pixel Deck works without Pillow but cannot import JPEG files.")

    def write_uninstall_script(self) -> None:
        """Write a script in the root that removes the install without
        Python, for a system where Python was removed first. The script
        removes the program's own folders. It removes each of the record's
        files outside the root only if the file is still exactly what the
        install wrote: the script compares the file's SHA-256 with the
        checksum in the record, as `uninstall` does. The script keeps a
        file that was changed, and a file whose checksum the system cannot
        compute, and says which files it kept."""
        L = self.layout
        if L.windows:
            # Plain ASCII (see cmd_path): the install's own files through
            # PD_ROOT, this file's folder; the rest through %APPDATA% and the like.
            def at(p: str) -> str:
                return cmd_path(p, L.env, L.root, "%PD_ROOT%")
            reg, find = cmd_tool("reg"), cmd_tool("find")
            lines = ["@echo off", f"rem {MARK}: removes Pixel Deck without Python.",
                     "set \"PD_ROOT=%~dp0\"", "set \"PD_ROOT=%PD_ROOT:~0,-1%\"",
                     "echo This removes Pixel Deck. Your decks and preferences are kept.",
                     f"{cmd_tool('choice')} /m \"Remove Pixel Deck\"", "if errorlevel 2 exit /b 1"]
            # PowerShell computes each file's SHA-256 with Get-FileHash. The path and
            # the checksum are passed in environment variables, so they need no quoting.
            # A PowerShell older than version 4 has no Get-FileHash, and then no file
            # is removed.
            for path, digest in self.rec["files"].items():
                lines += [f"set \"PD_FILE={at(path)}\"", f"set \"PD_SUM={digest}\"",
                          f"{cmd_tool('powershell')} -NoProfile -NonInteractive -Command \""
                          "$f=$env:PD_FILE; if (Test-Path -LiteralPath $f -PathType Leaf) {"
                          " $h=$null; try { $h=(Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash } catch { };"
                          " if ($h -and ($h -eq $env:PD_SUM)) { Remove-Item -LiteralPath $f -Force }"
                          " else { Write-Output ('Kept ' + $f + ' (changed since it was installed)') } }\""]
            for key in OWN_KEYS:
                lines.append(f"{reg} delete \"HKCU\\{key}\" /f >nul 2>nul")
            lines.append(f"{reg} query \"HKCU\\{CLASSES}\\.pdeck\" /ve 2>nul | {find} \"{PROG_ID}\" >nul && "
                         f"{reg} delete \"HKCU\\{CLASSES}\\.pdeck\" /ve /f >nul 2>nul")
            if self.rec.get("path_entry"):
                # The user PATH as stored, %VARIABLES% unexpanded, written back with its own type.
                lines.append(f"set \"PD_BIN={at(self.rec['path_entry'])}\"")
                lines.append(f"{cmd_tool('powershell')} -NoProfile -NonInteractive -Command \""
                             "$k=[Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment',$true);"
                             "if ($k) { $p=$k.GetValue('Path',$null,'DoNotExpandEnvironmentNames');"
                             "if ($p) { $t=$k.GetValueKind('Path');"
                             "$n=($p -split ';' | Where-Object { $_ -and $_ -ne $env:PD_BIN }) -join ';';"
                             "if ($n -ne $p) { $k.SetValue('Path',$n,$t); $c=1 } }; $k.Close() };"
                             # Removing a variable that is not there, through .NET, tells every
                             # window the environment changed (WM_SETTINGCHANGE), as changed() does.
                             "if ($c) { [Environment]::SetEnvironmentVariable('PIXELDECK_UNINSTALL',$null,'User') }\"")
            lines += [f"if exist \"%PD_ROOT%\\{n}\" rmdir /s /q \"%PD_ROOT%\\{n}\""
                      for n in ("app", "app.new", "app.old", "lib", "bin", "icons")]
            lines += [f"if exist \"%PD_ROOT%\\{n}\" del /f /q \"%PD_ROOT%\\{n}\""
                      for n in ("pixeldeck.ico", RECORD)]
            lines += ["echo Pixel Deck is removed.",
                      "cd /d \"%TEMP%\" & (goto) 2>nul & del /f /q \"%~f0\" & rmdir \"%PD_ROOT%\" 2>nul"]
            write_text(os.path.join(L.root, "uninstall.cmd"), cmd_text(lines), newline="")
        else:
            q = sh_quote
            lines = ["#!/bin/sh", f"# {MARK}: removes Pixel Deck without Python.",
                     "printf 'Remove Pixel Deck? Your decks and preferences are kept. [y/N] '",
                     "read answer", 'case "$answer" in [yY]*) ;; *) exit 1;; esac']
            # sum_of prints a file's SHA-256, using whichever tool the system has. It
            # prints nothing if the system has no such tool. remove_own removes a file
            # only if sum_of prints the checksum in the record.
            lines += ["sum_of() {",
                      "    if command -v sha256sum >/dev/null 2>&1; then sha256sum < \"$1\" 2>/dev/null | cut -d' ' -f1",
                      "    elif command -v shasum >/dev/null 2>&1; then shasum -a 256 < \"$1\" 2>/dev/null | cut -d' ' -f1",
                      "    elif command -v openssl >/dev/null 2>&1; then "
                      "openssl dgst -sha256 < \"$1\" 2>/dev/null | sed 's/^.* //'",
                      "    fi",
                      "}",
                      "kept=0",
                      "remove_own() {",
                      "    if [ ! -e \"$1\" ] && [ ! -L \"$1\" ]; then return; fi",
                      "    if [ -f \"$1\" ] && [ ! -L \"$1\" ] && [ \"$(sum_of \"$1\")\" = \"$2\" ]; then",
                      "        rm -f \"$1\"",
                      "    else",
                      "        echo \"Kept $1 (changed since it was installed)\"; kept=1",
                      "    fi",
                      "}"]
            lines += [f"remove_own {q(path)} {digest}" for path, digest in self.rec["files"].items()]
            lines += [f"rm -rf {q(os.path.join(L.root, n))}" for n in ("app", "app.new", "app.old", "lib", "icons")]
            lines += [f"rm -f {q(os.path.join(L.root, RECORD))} {q(os.path.join(L.root, 'uninstall.sh'))}",
                      f"rmdir {q(L.root)} 2>/dev/null"]
            # The desktop's caches, rebuilt without Pixel Deck (as refresh_linux), then
            # the folders the install made, each only if empty: rmdir, never more.
            hicolor = os.path.join(L.data, "icons", "hicolor")
            for tool, folder, only_if in (
                    ("update-mime-database", os.path.join(L.data, "mime"), None),
                    ("update-desktop-database", os.path.dirname(L.desktop), None),
                    ("gtk-update-icon-cache --force --ignore-theme-index --quiet", hicolor,
                     os.path.join(hicolor, "icon-theme.cache"))):
                test = f"[ -f {q(only_if)} ]" if only_if else f"[ -d {q(folder)} ]"
                lines.append(f"if command -v {tool.split()[0]} >/dev/null 2>&1 && {test}; then "
                             f"{tool} {q(folder)} >/dev/null 2>&1; fi")
            made = sorted(self.rec.get("made", []), key=len, reverse=True)
            apps = os.path.dirname(L.desktop)
            if apps in made:                     # a menu folder holding only the cache just rebuilt
                lines.append(f"if [ \"$(ls -A {q(apps)} 2>/dev/null)\" = mimeinfo.cache ]; then "
                             f"rm -f {q(os.path.join(apps, 'mimeinfo.cache'))}; fi")
            mime = os.path.join(L.data, "mime")
            if mime in made:                     # all generated from packages/, once that is empty (as remove_made)
                lines.append(f"if [ -z \"$(ls -A {q(os.path.join(mime, 'packages'))} 2>/dev/null)\" ]; then "
                             f"rm -rf {q(mime)}; fi")
            lines += [f"rmdir {q(d)} 2>/dev/null" for d in made]
            lines += ["if [ \"$kept\" = 1 ]; then echo 'Pixel Deck is removed, except for the files listed above.'",
                      "else echo 'Pixel Deck is removed.'; fi"]
            path = os.path.join(L.root, "uninstall.sh")
            write_text(path, "\n".join(lines) + "\n")
            os.chmod(path, 0o755)

    def report(self, version: str, was: Optional[str]) -> None:
        """Say what was installed and where. `was` is the version that was
        installed before, or None if no version was installed."""
        L = self.layout
        if was and was != version:
            self.say(f"Pixel Deck was updated from {was} to {version}.")
        elif was:
            self.say(f"Pixel Deck {version} was installed again, repairing the existing installation.")
        else:
            self.say(f"Pixel Deck {version} is installed.")
        self.say(f"  The program:   {L.app}")
        if L.windows:
            self.say("  Start it:      choose Pixel Deck in the Start menu, or type `pixeldeck` in a new terminal")
        elif not self.launcher_ours:
            self.say("  Start it:      choose Pixel Deck in the applications menu")
        else:
            self.say(f"  Start it:      choose Pixel Deck in the applications menu, or type `pixeldeck` ({L.launcher})")
            path = L.env.get("PATH", "").split(os.pathsep)
            if not any(same_path(p, L.bin_dir, False) for p in path if p):
                self.say(f"                ({L.bin_dir} is not on your PATH; add it there to start "
                         "Pixel Deck by typing `pixeldeck`)")
        self.say(f"  Sample decks:  {os.path.join(L.app, 'decks')}")
        self.say("                 An update replaces this folder, so Pixel Deck saves your own decks elsewhere.")
        self.say("  Update it:     pixeldeck --update, or Help > About Pixel Deck... > Check for updates")
        self.say("  Remove it:     pixeldeck --uninstall" + (", or Settings > Apps" if L.windows else ""))
        if self.kept:
            self.say("The installer kept these files unchanged, because it did not write them or because "
                     "they were changed after it wrote them:")
            for path in self.kept:
                self.say("  " + path)
            self.say("To get Pixel Deck's own file in place of a kept file, move or delete the kept file and "
                     "run the installer again.")
            if not L.windows and not self.launcher_ours:
                self.say(f"Because {L.launcher} was kept, typing `pixeldeck` does not start this installation. "
                         f"From a terminal, start this installation with: {sh_quote(self.python)} "
                         f"{sh_quote(L.launch_script())}")
        if self.unwritten:
            self.say("The installer could not write these files. Pixel Deck is installed, but the feature "
                     "that each file provides is missing: the menu entry, the file type, an icon, the "
                     "launcher or the shortcut.")
            for line in self.unwritten:
                self.say("  " + line)
            self.say("Correct the cause of each error, then run the installer again to add the missing files.")

    # -- update -------------------------------------------------------------
    def installed_here(self, package_dir: str) -> bool:
        """Is the program in `package_dir` the copy this installer put in
        place (and not a git checkout or a pip install beside it)?"""
        return read_record(self.layout) is not None and \
            same_path(os.path.dirname(os.path.abspath(package_dir)), self.layout.app, self.layout.windows)

    def update(self, force: bool = False, src: Optional[str] = None) -> bool:
        """Fetch the latest release and install it with its own installer,
        if the release is newer than the program in app/. The release is
        also installed if the record says that the last install did not
        finish (`begin_record`), and that install is then repaired. The
        result is True if the release was installed."""
        L = self.layout
        rec = read_record(L)
        if rec is None:
            raise Failed("This copy of Pixel Deck was not set up by the installer, so it cannot update "
                         "itself. Update it the same way it was installed; for a git checkout, run git pull.")
        have = installed_version(L) or rec.get("version") or "0"
        finished = rec.get("finished", True)             # an older record has no `finished` value
        latest = latest_version(src)
        if version_key(latest) <= version_key(have) and finished and not force:
            self.say(f"Pixel Deck {have} is up to date.")
            return False
        if version_key(latest) <= version_key(have) and not force:
            self.say(f"The installation of Pixel Deck {have} did not finish. Installing Pixel Deck {have} again...")
        else:
            self.say(f"Downloading Pixel Deck {latest} (you have {have})...")
        with tempfile.TemporaryDirectory(prefix="pixeldeck-") as tmp:
            unpacked = download(tmp, src)
            quiet = {"creationflags": 0x08000000} if os.name == "nt" else {}      # no console window
            r = self.run([rec.get("python") or self.python, "-I", os.path.join(unpacked, "pixeldeck", "installer.py"),
                          "install", "--from", unpacked, "--yes"], cwd=tmp, capture_output=True, text=True,
                         **quiet)
            for line in (r.stdout + r.stderr).splitlines():
                self.say(line)
            if r.returncode != 0:
                raise Failed(self.after_failed_update(latest))
        self.say(f"Restart Pixel Deck to use version {latest}.")
        return True

    def after_failed_update(self, latest: str) -> str:
        """The message after the release's installer has failed. It names
        the version that is installed now, which is read from app/."""
        now = installed_version(self.layout)
        if now is None:
            return ("The new version could not be installed, and no version is installed now. "
                    "Run the installer again.")
        if version_key(now) == version_key(latest):
            return (f"Version {now} is installed, but its installation did not finish. "
                    "Run `pixeldeck --update` again to finish the installation.")
        return f"The new version could not be installed. Version {now} is still installed."

    # -- uninstall ----------------------------------------------------------
    def uninstall(self, yes: bool = False, remove_preferences: Optional[bool] = None) -> bool:
        L = self.layout
        rec = read_record(L)
        if rec is None:
            if os.path.isdir(L.app):
                raise Failed(f"{L.root} has no readable install record ({RECORD}), so nothing is removed. "
                             f"To remove Pixel Deck manually, delete that folder.")
            self.say("Pixel Deck is not installed for this user, so there is nothing to remove.")
            return False
        if not same_path(rec.get("root", ""), L.root, L.windows):
            raise Failed(f"The install record names {rec.get('root')!r} instead of {L.root}, so nothing is removed.")
        if not yes and not self.ask(f"Remove Pixel Deck {rec.get('version', '')} from {L.root}? "
                                    "Your decks will not be affected.", False):
            self.say("Nothing was removed.")
            return False
        kept: List[str] = []
        allowed = L.outside()
        for path, digest in rec.get("files", {}).items():
            if not any(same_path(path, a, L.windows) for a in allowed):
                if not path.startswith(L.root):
                    kept.append(f"{path} (left in place: the installer never writes there)")
                continue
            if not os.path.lexists(path):
                continue
            if os.path.islink(path) or not os.path.isfile(path) or sha256(path) != digest:
                kept.append(f"{path} (changed since it was installed)")
                continue
            os.remove(path)
        if L.windows and self.win is not None:
            self.unregister(rec, kept)
        for name in ROOT_ITEMS:
            p = os.path.join(L.root, name)
            if os.path.lexists(p) and name != RECORD:
                try:
                    remove_tree(p)
                except OSError as e:
                    kept.append(f"{p} ({e.strerror})")
        if remove_preferences is None:
            remove_preferences = (not yes) and os.path.isdir(L.config) and \
                self.ask(f"Also remove your preferences and your list of recent decks ({L.config})?", False)
        if remove_preferences and os.path.isdir(L.config) and not os.path.islink(L.config):
            remove_tree(L.config)
        if not L.windows:
            self.refresh_linux()
        failed_inside = [k for k in kept if k.startswith(L.root)]
        if not failed_inside:
            for name in (RECORD, RECORD + ".tmp"):
                p = os.path.join(L.root, name)
                if os.path.lexists(p):
                    os.remove(p)
            try:
                os.rmdir(L.root)                          # only if nothing else was put there
            except OSError:
                if os.path.isdir(L.root):
                    kept.append(f"{L.root} (it contains files the installer did not put there)")
        self.remove_made(rec.get("made", []))
        self.say("Pixel Deck was removed." if not kept else "Pixel Deck was removed, except for the following:")
        for k in kept:
            self.say("  " + k)
        return True

    def unregister(self, rec: dict, kept: List[str]) -> None:
        w = self.win
        for key, name, value in rec.get("registry", []):
            if any(key == k or key.startswith(k + "\\") for k in OWN_KEYS):
                continue                                  # removed whole, below
            got = w.get(key, name)
            if got is not None and got[0] == value:
                w.delete_value(key, name)
            elif got is not None:
                kept.append(f"HKCU\\{key} {name or '(default)'} (changed since it was installed)")
            if w.exists(key) and w.is_empty(key):
                w.delete_tree(key)
        for key in OWN_KEYS:
            w.delete_tree(key)
        entry = rec.get("path_entry")
        if entry:
            got = w.get("Environment", "Path")
            if got:
                parts = [p for p in str(got[0]).split(";") if p]
                rest = [p for p in parts if not same_path(p, entry, True)]
                if rest != parts:
                    w.set("Environment", "Path", ";".join(rest), got[1])
        w.changed()

    def remove_made(self, made: List[str]) -> None:
        """The folders the install made, deepest first, each only if it is
        empty, or holds nothing but what the desktop's tools generate: a
        file-type folder whose packages/ is empty is all generated from
        packages/, and a menu folder's mimeinfo.cache from its entries."""
        L = self.layout
        home = os.path.normpath(L.home)
        for folder in sorted(made, key=len, reverse=True):
            if not os.path.isdir(folder) or os.path.islink(folder) or \
                    not os.path.normpath(folder).startswith(home + os.sep):
                continue
            if not L.windows and same_path(folder, os.path.join(L.data, "mime"), False):
                packages = os.path.join(folder, "packages")
                if not os.path.isdir(packages) or not os.listdir(packages):
                    remove_tree(folder)
                    continue
            if not L.windows and same_path(folder, os.path.dirname(L.desktop), False) and \
                    os.listdir(folder) == ["mimeinfo.cache"]:
                os.remove(os.path.join(folder, "mimeinfo.cache"))
            try:
                os.rmdir(folder)
            except OSError:
                pass


def ask_terminal(question: str, default: bool) -> bool:
    try:
        answer = input(f"{question} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    except EOFError:
        return default
    return default if not answer else answer.startswith("y")


def relocated(argv: List[str], layout: Layout) -> Optional[int]:
    """On Windows, a folder in use cannot be removed: an uninstall or update
    run from inside the install runs again from a copy of this file in the
    temporary folder, and this one waits for it. The two paths are compared
    as Windows does: either slash, any case."""
    here = os.path.abspath(__file__)
    inside = os.path.normpath(here).lower().startswith(os.path.normpath(layout.root).lower() + os.sep)
    if not layout.windows or not inside or "--relocated" in argv:
        return None
    tmp = tempfile.mkdtemp(prefix="pixeldeck-")
    try:
        copy = os.path.join(tmp, "installer.py")
        shutil.copyfile(here, copy)
        return subprocess.call([sys.executable, "-I", copy, *argv, "--relocated"], cwd=tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: Optional[List[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    p = argparse.ArgumentParser(prog="installer.py", description="Install, update or remove Pixel Deck.")
    p.add_argument("action", choices=["install", "update", "uninstall", "status"])
    p.add_argument("--from", dest="from_dir",
                   help="the folder of the unpacked release (default: the folder that contains this file)")
    p.add_argument("--yes", action="store_true", help="answer yes to every question, but keep the preferences")
    p.add_argument("--force", action="store_true",
                   help="update even when the version is the same, and install over an app folder that has no "
                        "install record")
    p.add_argument("--with-pillow", action="store_true", help="also install Pillow, which JPEG import requires")
    p.add_argument("--remove-preferences", action="store_true", help="when uninstalling, also remove the preferences")
    p.add_argument("--relocated", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    layout = Layout()
    if args.action in ("uninstall", "update"):
        code = relocated(argv, layout)
        if code is not None:
            return code
    inst = Installer(layout)
    doing = {"install": "installation", "update": "update", "uninstall": "removal"}.get(args.action, args.action)
    try:
        if args.action == "install":
            inst.install(args.from_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         with_pillow=args.with_pillow, force=args.force)
        elif args.action == "update":
            inst.update(force=args.force)
        elif args.action == "uninstall":
            inst.uninstall(yes=args.yes, remove_preferences=True if args.remove_preferences else None)
        else:
            rec = read_record(layout)
            have = installed_version(layout) or (rec or {}).get("version")
            if rec is None:
                print("Pixel Deck is not installed for this user.")
            elif have:
                print(f"Pixel Deck {have} is installed in {layout.root}")
            else:
                print(f"Pixel Deck is installed in {layout.root}, but its version cannot be read.")
            if rec and not rec.get("finished", True):
                print("The installation did not finish. Run `pixeldeck --update`, or run the installer again, "
                      "to finish the installation.")
    except Failed as e:
        print(e, file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError) as e:
        # Anything that the system refused is reported in one sentence, never
        # as a traceback: a folder that cannot be written, a full disk, a
        # tool that failed.
        while_ = f" while {inst.step}" if inst.step else ""
        where = f" ({e.filename})" if isinstance(e, OSError) and e.filename else ""
        print(f"The {doing} stopped{while_}: {reason(e)}{where}. "
              "Correct the cause and run the installer again. The installer then finishes or repairs the "
              "installation.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
