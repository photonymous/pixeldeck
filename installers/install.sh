#!/bin/sh
# Install Pixel Deck on Linux, for the current user (SPECIFICATION.md, 11.6).
#
#   curl -fsSL https://github.com/photonymous/pixeldeck/releases/latest/download/install.sh | sh
#   sh install.sh        from a folder holding the release (pixeldeck.zip and SHA256SUMS)
#
# Run it again to update or repair. It finds a Python 3.10 or newer with
# tkinter; if there is none it says which package is missing and offers to
# install it (the one step that needs sudo, and only if you agree). Then it
# fetches the release, checks its checksum, and hands over to the Python
# installer inside it, which puts everything under your home folder.
#
# PIXELDECK_SOURCE   a folder or web address to fetch the release from
# PIXELDECK_PYTHON   the Python to use, instead of looking for one
# PIXELDECK_ANSWER   yes or no: the answer to every question (no terminal needed)

set -u

SOURCE="${PIXELDECK_SOURCE:-https://github.com/photonymous/pixeldeck/releases/latest/download}"
PY=""

say() { printf '%s\n' "$*"; }

# ask "question": true for yes. Read from the terminal, since under
# `curl | sh` this script itself is the standard input.
ask() {
    case "${PIXELDECK_ANSWER:-}" in
        yes) return 0 ;;
        no) return 1 ;;
    esac
    if ! { : < /dev/tty; } 2>/dev/null; then
        return 1
    fi
    printf '%s [y/N] ' "$1" > /dev/tty
    read -r answer < /dev/tty || return 1
    case "$answer" in
        [yY]*) return 0 ;;
        *) return 1 ;;
    esac
}

# usable PYTHON: true if it runs, is 3.10 or newer, and has tkinter
usable() {
    "$1" -c 'import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1
}

# in_env PATH: true if PATH is inside an active virtual or conda
# environment, whose Python goes when the environment does.
in_env() {
    for env in "${VIRTUAL_ENV:-}" "${CONDA_PREFIX:-}"; do
        [ -n "$env" ] || continue
        case "$1" in "$env"/*) return 0 ;; esac
    done
    return 1
}

# The system's own Python first: the installed program is started by the
# Python found here, so it should be one that stays.
find_python() {
    if [ -n "${PIXELDECK_PYTHON:-}" ]; then
        if usable "$PIXELDECK_PYTHON"; then PY="$PIXELDECK_PYTHON"; return 0; fi
        return 1
    fi
    for name in /usr/bin/python3 python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
        path=$(command -v "$name" 2>/dev/null) || continue
        in_env "$path" && continue
        if usable "$path"; then PY="$path"; return 0; fi
    done
    return 1
}

# The distribution, from /etc/os-release: debian, fedora, arch, suse or unknown.
family() {
    ids=""
    if [ -r /etc/os-release ]; then
        ids=$(. /etc/os-release; printf '%s %s' "${ID:-}" "${ID_LIKE:-}")
    fi
    case " $ids " in
        *" debian "*|*" ubuntu "*) say debian ;;
        *" fedora "*|*" rhel "*|*" centos "*) say fedora ;;
        *" arch "*) say arch ;;
        *" suse "*|*" opensuse "*|*opensuse*) say suse ;;
        *) say unknown ;;
    esac
}

# package_command WHAT: the command that installs WHAT (python, pillow,
# xclip, wl-clipboard) on this distribution, or nothing.
package_command() {
    case "$(family):$1" in
        debian:python) say "sudo apt install python3 python3-tk" ;;
        fedora:python) say "sudo dnf install python3 python3-tkinter" ;;
        arch:python) say "sudo pacman -S --needed python tk" ;;
        suse:python) say "sudo zypper install python3 python3-tk" ;;
        debian:pillow) say "sudo apt install python3-pil" ;;
        fedora:pillow) say "sudo dnf install python3-pillow" ;;
        arch:pillow) say "sudo pacman -S --needed python-pillow" ;;
        suse:pillow) say "sudo zypper install python3-Pillow" ;;
        debian:*) say "sudo apt install $1" ;;
        fedora:*) say "sudo dnf install $1" ;;
        arch:*) say "sudo pacman -S --needed $1" ;;
        suse:*) say "sudo zypper install $1" ;;
    esac
}

# offer WHAT WHY: say what is missing and offer the command that installs it.
offer() {
    cmd=$(package_command "$1")
    [ -n "$cmd" ] || return 1
    say ""
    say "$2 This command installs it:"
    say ""
    say "    $cmd"
    say ""
    if ask "Run this command now?"; then
        sh -c "$cmd" < /dev/tty
        return $?
    fi
    return 1
}

# Everything runs from main, called on the last line: under `curl | sh` a
# download cut off halfway then runs nothing at all.
main() {
    say "Pixel Deck installer"

    # 1 and 2. A usable Python, or what to install for one.
    if ! find_python; then
        if command -v python3 >/dev/null 2>&1 && python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
            why="Pixel Deck requires the tkinter module for Python, which is not installed."
        else
            why="Pixel Deck requires Python 3.10 or newer with the tkinter module."
        fi
        if [ "$(family)" = unknown ]; then
            say ""
            say "$why Install the missing packages with your system's package manager:"
            say "  Debian, Ubuntu, Mint:  sudo apt install python3 python3-tk"
            say "  Fedora:                sudo dnf install python3 python3-tkinter"
            say "  Arch:                  sudo pacman -S --needed python tk"
            say "  openSUSE:              sudo zypper install python3 python3-tk"
            say "Then run this installer again."
            exit 1
        fi
        if ! offer python "$why" || ! find_python; then
            say ""
            say "Nothing was installed. Run this installer again after Python and tkinter are installed."
            exit 1
        fi
    fi
    say "Using $PY ($("$PY" -c 'import sys; print(sys.version.split()[0])'))"

    # Optional extras, each its own question, each fine to decline.
    if ! "$PY" -c 'import PIL' >/dev/null 2>&1; then
        offer pillow "Optional: Pillow lets Pixel Deck import JPEG files." || true
    fi
    # Pictures on the clipboard: Pixel Deck uses wl-copy on Wayland and xclip
    # otherwise, and xclip on Wayland too when wl-copy is missing (the desktop
    # keeps the two clipboards in step). So either one is enough; one is
    # offered only when neither is there.
    if ! command -v wl-copy >/dev/null 2>&1 && ! command -v xclip >/dev/null 2>&1; then
        if [ -n "${WAYLAND_DISPLAY:-}" ]; then
            offer wl-clipboard "Optional: wl-clipboard lets Pixel Deck copy and paste images to and from other programs." || true
        elif [ -n "${DISPLAY:-}" ]; then
            offer xclip "Optional: xclip lets Pixel Deck copy and paste images to and from other programs." || true
        fi
    fi

    # 3. The release: from beside this script if it is there, else fetched.
    #    Checked against SHA256SUMS and unpacked by Python, which is there now.
    here=""
    case "$0" in
        */*) [ -f "$0" ] && here=$(cd "$(dirname "$0")" && pwd) ;;
        *) [ -f "./$0" ] && here=$(pwd) ;;
    esac
    if [ -z "${PIXELDECK_SOURCE:-}" ] && [ -n "$here" ] && [ -f "$here/pixeldeck.zip" ] && [ -f "$here/SHA256SUMS" ]; then
        SOURCE="$here"
    fi
    tmp=$(mktemp -d "${TMPDIR:-/tmp}/pixeldeck-XXXXXX") || exit 1
    trap 'rm -rf "$tmp"' EXIT
    say "Fetching Pixel Deck from $SOURCE"
    "$PY" -I - "$SOURCE" "$tmp" <<'EOF' || exit 1
import hashlib, os, re, sys, urllib.request, zipfile
src, tmp = sys.argv[1], sys.argv[2]
secure = src.lower().startswith("https://")
def fetch(name):
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", src):
        if not secure and src != os.environ.get("PIXELDECK_SOURCE"):
            raise ValueError(f"{src} is not an https:// address")
        req = urllib.request.Request(src.rstrip("/") + "/" + name, headers={"User-Agent": "pixeldeck-installer"})
        with urllib.request.urlopen(req, timeout=60) as r:
            if secure and not r.geturl().lower().startswith("https://"):
                raise ValueError("the server redirected to an address that is not https://")
            return r.read()
    with open(os.path.join(src, name), "rb") as fp:
        return fp.read()
try:
    data, sums = fetch("pixeldeck.zip"), fetch("SHA256SUMS").decode()
except Exception as e:
    sys.exit(f"Could not fetch the release ({e}). Nothing was installed.")
want = [l.split()[0] for l in sums.splitlines() if l.split()[1:] and l.split()[-1].lstrip("*") == "pixeldeck.zip"]
if not want or hashlib.sha256(data).hexdigest() != want[0].lower():
    sys.exit("The download is damaged: its checksum does not match. Nothing was installed.")
out = os.path.join(tmp, "release")
base = os.path.realpath(out)
with zipfile.ZipFile(__import__("io").BytesIO(data)) as z:
    for n in z.namelist():
        t = os.path.realpath(os.path.join(base, n))
        if n.startswith("/") or ".." in n.split("/") or os.path.commonpath([base, t]) != base:
            sys.exit("The download contains a file with an unsafe name. Nothing was installed.")
    z.extractall(out)
EOF

    # 4. The Python installer does the rest, and says what went where.
    say ""
    "$PY" -I "$tmp/release/pixeldeck/installer.py" install --from "$tmp/release" --yes
    exit $?
}

main "$@"
