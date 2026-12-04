# Pixel Deck

Pixel Deck creates slideshow presentations, where pixels are first-class
citizens. Every slide is a 320x180 pixel canvas, and the program's
interface is drawn on the same 320x180 grid. The entire window is scaled
up by the largest whole number that fits your screen, so every pixel stays
square and sharp. Pixel Deck provides a low-distraction pixel-art editing
environment where menus and other UI features appear only on demand. The
result is "full immersion" in the pixel-art-slide-deck creation process,
with no high-res elements from the OS breaking the fourth wall.

Key capabilities and features:

- Draw with the line, shape, pencil and floodfill tools

- Create text in 23 bitmap fonts

- Import pictures and animated GIFs

- Present fullscreen with transitions

- Export the deck as PNG files, a PDF, or a single .html page that plays in a browser

- Automatic and configurable palettization (indexing) of colors for imported JPEGs.

![The Pixel Deck title slide](docs/readme.png)

Pixel Deck runs on Linux and Windows. With some help (please help!) it may
someday work on macOS. I do not have a Mac to assist development.

Version 0.1 is the first public release. Pixel Deck is still in an early
phase of development, so expect it to change quickly. Until version 1.0,
a deck saved by one version may not open in a later version, but it will
always open in the version that saved it. Hopefully I can get to a 1.0
release soon, at which point Pixel Deck will start supporting backward
compatibility for older files. Note that the file format is essentially
a ZIP file containing a JSON file and supporting assets, such as PNGs
and GIFs. There is no autosave, so save your work often (`Ctrl+S`).

## Installation

Pixel Deck's installer installs into your own user account, not system-wide.
So the installer does not need administrator rights, except on Linux to
install any missing system packages: Python, tkinter, Pillow, or a
clipboard tool. The installer prompts you for that if it is needed.

**Linux** (Ubuntu, Fedora, Arch, openSUSE and probably others), install with this command:

    curl -fsSL https://github.com/photonymous/pixeldeck/releases/latest/download/install.sh | sh

**Windows 10 and 11**, install in any of three ways:

- **Without a command line (in the GUI):** on the
  [latest release](https://github.com/photonymous/pixeldeck/releases/latest)
  page, under Assets, download `install.cmd` and `install.ps1` into the
  same folder. Then double-click `install.cmd`. The scripts are not
  signed, so Windows may warn that the publisher could not be verified.
  If you see this warning and are okay with it, choose `More info`,
  then `Run anyway`.

- **In PowerShell:** open the Start menu, type `PowerShell`, and press Enter
  to open Windows PowerShell. Paste this command and press Enter:

      irm https://github.com/photonymous/pixeldeck/releases/latest/download/install.ps1 | iex

  The above command works only in PowerShell. If you prefer Command
  Prompt, use the next method.

- **From Command Prompt:** open the Start menu, type `cmd` and press Enter
  to open the Command Prompt. Type `powershell` and press Enter to start
  PowerShell in the same window. Then paste the same command as in the
  PowerShell method and press Enter:

      irm https://github.com/photonymous/pixeldeck/releases/latest/download/install.ps1 | iex

In each case, the installer runs in a window and asks a few questions. To
answer, type `y` (yes) or `n` (no) and press Enter.

The installer looks for Python 3.10 or newer with tkinter. On Linux, it
uses the system's own Python and skips any Python in an active virtual
or conda environment. Pixel Deck always runs on the version of Python it was
installed with. If that Python belonged to an environment, removing the
environment would break Pixel Deck. If Python or tkinter is missing, the
installer shows the single command that provides it (on Windows, a
per-user install with `winget`) and offers to run that command. The
installer also offers to install Pillow, which lets Pixel Deck import and
export JPEG files. Everything else works without Pillow. On Linux, if neither clipboard tool (`wl-clipboard`
or `xclip`) is present, it offers to install one, so that you can copy
pictures to and from other programs. Finally, the installer puts Pixel
Deck in a location where your OS can find it, and tells you where:

| | Linux | Windows |
|---|---|---|
| The program | `~/.local/share/pixeldeck/` | `%LOCALAPPDATA%\Programs\PixelDeck\` |
| Launch | the applications menu, or `pixeldeck` | the Start menu, or `pixeldeck` in a new terminal |
| Sample decks | `~/.local/share/pixeldeck/app/decks/` | `%LOCALAPPDATA%\Programs\PixelDeck\app\decks\` |

To open a deck, double-click a `.pdeck` file, or run `pixeldeck deck.pdeck`
from a terminal. Two sample decks are included: `tutorial.pdeck` explains
what Pixel Deck is for and shows every part of the program, and
`showcase.pdeck` is a tour of many key features in action.

**Getting updates:** On Linux and on Windows, you can update Pixel Deck
in any of three ways:

- In Pixel Deck, choose File > About Pixel Deck... > Check for updates.
- Run `pixeldeck --update` in a terminal.
- Run the installer again, the same way you first installed Pixel Deck.
  Running it again also repairs an existing installation.

Pixel Deck connects to the internet only when you check for updates. It
never does so on its own.

**Removing Pixel Deck:** On Linux and on Windows, run
`pixeldeck --uninstall` in a terminal. On Windows, you can also open
Settings > Apps, find Pixel Deck in the list of installed apps, and choose
Uninstall. The uninstaller asks for confirmation first, removes only
what the installer installed, and keeps your preferences unless you
choose to remove them. It never touches your slide decks.

**Running without installing:** Get a copy of this repository in one
of two ways:

- **With Git:** run these commands in a terminal (on Windows or Linux).
  The first command copies
  the repository into a new folder named `pixeldeck`, and the second
  command changes to that directory:

      git clone https://github.com/photonymous/pixeldeck.git
      cd pixeldeck

- **Without Git:** on this repository's GitHub page, click the green Code
  button, choose Download ZIP, and unpack the downloaded file. Then open a
  terminal in the unpacked folder.

In that folder, run one of the commands below.

On Linux:

    python3 -m pixeldeck                        # opens a new deck in fullscreen
    python3 -m pixeldeck --windowed             # opens a new deck in a window
    python3 -m pixeldeck docs/tutorial.pdeck    # opens an example deck

Press `F11` to switch between fullscreen and a window.

On Windows, in PowerShell or Command Prompt, use the `py` command, which
the python.org installer provides:

    py -m pixeldeck                        # opens a new deck in fullscreen
    py -m pixeldeck --windowed             # opens a new deck in a window
    py -m pixeldeck docs\tutorial.pdeck    # opens an example deck

This requires Python 3.10 or newer with tkinter. On Linux, tkinter is
often a separate package (`python3-tk` on Debian, Ubuntu and Mint,
`python3-tkinter` on Fedora, `tk` on Arch). On Windows, it is included in
the python.org installers.

**When something goes wrong**, Pixel Deck reports the problem in a message
box and writes the details to `pixeldeck-error.log` in its configuration
folder (`~/.config/pixeldeck/` on Linux, `%APPDATA%\pixeldeck\` on
Windows). Running `pixeldeck --diagnose` lists what your system reports
and every key as you press it, and saves the result as
`pixeldeck-diagnose.txt` in your home folder. Both files are meant to be
attached to a bug report. Because both files include the names of your
folders, review them before you send them.

## Keyboard shortcuts

| Key | Action |
|---|---|
| `Esc` | Closes whatever is open, then clears the selection; when nothing is open or selected, opens the title menu |
| `Alt` (held) | Shows the menu bar with the last-used menu highlighted; `←` `→` move along the bar, `↓` opens the highlighted menu |
| `Alt`+`F` | Opens a menu (`F` = File); in a menu, `→` opens a submenu and `←` closes it |
| `?` | Explains whatever is currently on screen |
| `?` then `/` | Searches help: type a word ("eraser", "make a GIF"), and `Enter` opens a topic |
| `S Q L R I G P F T` | Select objects, Select pixels (a marquee), Line, Rectangle, Circle, Polygon, Pencil, Floodfill, Text |
| `Q O B U A` | Select pixels five ways: a marquee, a lasso, a brush (`+` `-` change its size), by color in a connected area, or by color anywhere. `Shift` adds to the selection, `Ctrl` or the right mouse button removes from it, and `V` inverts it; the Pencil and Floodfill then draw only inside the selection |
| `+` / `-` | Makes the pencil tip larger or smaller |
| `N` | Starts a new sketch (the pencil draws in the selected bitmap) |
| `M`+`H`, `M`+`V`, `M`+`C` | Hold `M`, then press `H` or `V`: mirrors what you draw in a bitmap or GIF left to right, or top to bottom. The same keys switch it off. `M`+`C` returns moved mirror lines to the center |
| `C` | Opens the color chooser for what is selected, for the next object the tool draws, or for the drawing colors, without ending a drawing in progress. Check Keep open to leave the chooser open while you work. In the chooser, `E` selects the eyedropper and `#` enters a hex code |
| `Ctrl`+click | With the pencil or the fill active: picks the color under the pointer (with the right button, picks it as the background color) |
| `Ctrl+Z`, `Ctrl+Y` or `Ctrl+Shift+Z` | Undo, redo |
| `Ctrl+R` / `Ctrl+L` | Rotate the selection a quarter rotation right / left (drag the rotation handle for any angle) |
| `Ctrl+G` | Group the selection, or ungroup a selected group |
| `Ctrl+C`, `Ctrl+B`, `Ctrl+V` | Copy (other programs receive a picture), copy as a single bitmap, paste (also pictures and text from other programs) |
| Right-click | Shows every action available for the item you clicked |
| `PgUp` / `PgDn`, `Tab` | Previous / next slide; opens the slide list |
| `F5`, `Shift+F5` | Present from the first slide; present from the current slide |
| `F11` | Switches fullscreen on and off |
| Mouse wheel | Zoom in and out, centered on the pointer |
| Arrow keys | Move the selection by one pixel. While you draw in a bitmap or type, they control the active tool: the Pencil's pointer, the selected pixels, or the text cursor; never the entire bitmap or text object |
| `Shift`+arrow keys | When zoomed in, move the view, regardless of what is selected |
| `Enter` on a GIF | Edit its frames on the slide: `,` `.` go to the previous and next frame, `Space` plays, `K` shows the onion skin, `Esc` finishes |
| `Enter` on a bitmap | Draw in it with the pencil, as a double-click does (to animate it, choose Edit frames from a menu) |
| Drag inside selected pixels | On a bitmap or a GIF frame: moves the selected pixels (the arrow keys also move them); `Enter` places them, `Esc` returns them to where they were; `Del` or `Backspace` clears them. When no pixels are selected, `Del`, `Ctrl+X` and `Ctrl+R` do nothing; to delete, cut or rotate the entire picture, first press `Esc` to return to it as an object |

Decks are saved as `.pdeck` files. To use a deck outside the program,
export it (File > Export) as PNG files, as a PDF, or as a single web page
(.html file) that plays in any browser, including GIFs and transitions. A GIF on a
slide can also be exported on its own (File > Export > Selected GIF...).
Selected objects can be exported together as a single PNG or JPEG file
(File > Export > Selection as image...). Exporting as a JPEG requires Pillow.

The interface is in dark mode by default. File > Preferences... selects dark
or light mode. In light mode, a new deck starts with a white slide and
black ink. The decks themselves never change when you switch modes. The
preferences and the list of recent decks are stored in
`~/.config/pixeldeck/` on Linux (`$XDG_CONFIG_HOME/pixeldeck/` when that
variable is set) and in `%APPDATA%\pixeldeck\` on Windows. The
File > Open recent submenu lists the recently accessed decks, and its
Clear recent entry empties that list.

## Dependencies

**To run Pixel Deck:**

- Required: Python 3.10 or newer, with tkinter.
- Optional: Pillow, to import and export JPEG files.
- Optional, on Linux: `wl-clipboard` or `xclip`, to copy pictures to and
  from other programs.

The installer checks for these and offers to install any that are missing.

**To run the tests:**

- Required: pytest.
- Optional: Pillow and tkinter. If either one is missing, the tests that
  need it are skipped.

**To build a release, or to install Pixel Deck from a copy of this
repository:**

Run one of these commands in the repository's folder. Both commands work
on Linux and on Windows.

    make release    # builds a release in dist/release/
    make install    # builds a release and installs Pixel Deck from it

These commands need:

- On Linux: GNU Make and Git.
- On Windows: GNU Make (`winget install ezwinports.make`), Git,
  and Python with the `py` launcher.

## For developers

- `SPECIFICATION.md` and the approved screens (`tests/golden/approved/`,
  shown as pictures in `docs/screens/`) together form the specification.
  `PLAN.md` describes how the program is built and tested, and why: its
  section 2 says how changes are made, and section 4 covers the test tiers
  and the approved screens. Open questions are listed in section 19 of the
  specification; `TODO.md` lists known work that is not yet done.
- `./check` runs the quick tests, `./check commit` runs the pre-commit
  tier, and `./check full` runs all tests. The tests need pytest (see
  Dependencies).
- `python3 devtools/screens.py` shows which screens a change altered, and
  `--accept a b` accepts them. `python3 devtools/review.py --since <commit>`
  writes a web page for reviewing every screen changed since that commit.
- `docs/showcase.pdeck`, which shows many features in action, and
  `docs/pixeldeck.pdeck`, a short pitch for Pixel Deck, are edited in the
  program itself. `docs/tutorial.pdeck` is built by
  `python3 devtools/tutorial.py`. Rerun it after the interface changes
  (`--check` reports whether a rebuild is needed). `docs/readme.pdeck`,
  the slides for this README, is also edited in the program.
  `docs/readme.png` is its first slide, exported with
  File > Export > All slides as PNGs... at 12x and renamed.
- To build a release or install from this repository with `make`, see
  Dependencies.

## License

Pixel Deck is released under the MIT License (`LICENSE`). Some of the
bundled fonts carry their own notices, which are in
`pixeldeck/data/fonts/NOTICES.txt`. To report a security issue, see
`SECURITY.md`.
