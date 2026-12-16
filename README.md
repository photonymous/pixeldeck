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

- Create text using built-in bitmap fonts

- Import pictures and animated GIFs

- Create QR codes with error correction, then edit their pixels to make custom QR codes

- Present fullscreen with transitions

- Export the deck as PNG files, a PDF, or a single .html page that plays in a browser

- Automatic and configurable palettization (indexing) of colors for imported JPEGs

- Work almost entirely from the keyboard, including while you draw.
  Press `?` at any time to explain whatever is on screen

The screenshots below are of slides made in Pixel Deck.

![The Pixel Deck title slide](docs/readme.png)

The Tools menu lists each drawing tool with its one-key shortcut. Lines
can be thick or thin, dashed or dotted, and can end in arrows. A
rectangle, circle or closed polygon can be filled with any of 16
two-color dither patterns.

![Lines and shapes, with the Tools menu and the Dither box](docs/readme-2.png)

A text object can use any of 23 bitmap fonts, including a classic serif,
a typewriter font, an italic, a console font and tiny 3x5 fonts. The Text
style box sets a text object's color, font, scale, line spacing, rasterization
style (Soft or Hard) and alignment, and the slide shows each change
immediately. A text object can be scaled to up to 16 times its normal
size. Special characters may be inserted via the character map (`F2`).
Some of the fonts even include line-drawing characters for nifty ASCII art.

![Text in several fonts, with the Text style box and the Character map](docs/readme-3.png)

Menus and dialog boxes appear only when you need them. Hold `Alt` to show the
menu bar, and press `Esc` to close whatever is open. Each dialog box lists its
hotkeys along its bottom edge, so you can mostly work without the mouse. The color
chooser maintains a row of your most recent colors and a row of custom
colors. In File > Preferences..., you can switch between dark and light
mode and choose the color of the bars that fill the space around the
slide (which might be none, depending on your monitor's aspect ratio).

![The menu bar with the File menu open, the color chooser and the Preferences box](docs/readme-4.png)

The Pencil tool draws pixel by pixel within a bitmap object.
The picture on this slide is a single bitmap,
and the title is a text object in front of the bitmap.

![A pixel-art lighthouse at night, drawn as a bitmap](docs/readme-5.png)

Pixel Deck runs on Linux and Windows. With some help (please help!) it may
someday work on macOS. I do not have a Mac to assist development.

Pixel Deck is still in an early phase of development, so expect it to
change quickly. Your decks are safe, though: every version opens decks
saved by every earlier version, all the way back to 0.1.0. It only works in one
direction: an older version of Pixel Deck can't open a deck saved by a newer version.
If you try, Pixel Deck will tell you how to update the software instead. Hopefully
I can get to a 1.0 release soon, at which point the file format should settle down.
Fingers crossed! Note that the file format is essentially a ZIP file containing a
JSON file and supporting assets, such as PNGs and GIFs. There is no
autosave, but through the magic of `Ctrl+S` technology, you can save
quickly, conveniently, and often :-)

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
`showcase.pdeck` is a tour of many key features in action. To open a
sample deck from inside Pixel Deck, choose Help > Examples.

**Getting updates:** On Linux and on Windows, you can update Pixel Deck
in any of three ways:

- In Pixel Deck, choose Help > About Pixel Deck... > Check for updates.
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

## Finding commands and keyboard shortcuts

Pixel Deck tries to adhere to the principle of discoverability:
every feature should be easy to discover. The user shouldn't need to
memorize a list of keyboard shortcuts, because the program should show
you the keys you need in context:

- **The menu bar lists every command.** Hold `Alt` to show the menu bar.
  Every command has exactly one place in the File, Edit, View, Slide,
  Tools, Object or Help menu. If the command has a keyboard shortcut, the
  command's menu entry shows the shortcut. A
  command that does not apply at the moment is gray rather than hidden,
  so the menus always show everything that the program can do. Each
  entry has a hot letter, so every command can be reached from the
  keyboard. For example, `Alt`+`F` opens the File menu.
- **A right-click menu lists what you can do with the clicked item.** It
  holds every command that applies to that item, with the same names,
  hot letters and order as in the menu bar.
- **Hints show the keys for the current context.** Every dialog box
  shows hints at its bottom, such as
  `Enter:OK  Esc:Cancel  ?:Help`. While you drag or draw, a hint line
  (usually at the bottom of the screen)
  shows useful keys that apply to what you are doing. For example,
  `Shift:square` appears while you drag to draw a rectangle.
- **`?` explains whatever is on screen.** When a menu is open, `?`
  explains the highlighted entry. Otherwise, `?` changes the mouse
  pointer into the help pointer, and a click with the help pointer
  shows a help box explaining what you clicked on. This works on parts
  of the user interface too,
  such as the status line. Every hint line and the heading of every
  right-click menu show `?:help` as a reminder. The menu bar shows
  `Help:?`. `Alt`+`?` opens the Help menu.
- **Searchable help.** Press `?` and then `/`, and type the name of
  a command or an everyday word, such as "eraser" or "make a GIF". Press
  `Enter` to open the highlighted topic.
- **Find command.** Press `/` and type part of a command's name. The
  list shows where each command is in the menus and its shortcut. Press
  `Enter` to run the highlighted command.

## Saving, exporting and preferences

Decks are saved as `.pdeck` files. To use a deck outside the program,
export it (File > Export) as PNG files, as a PDF, or as a single web page
(.html file) that plays in any browser. The HTML export includes any
animated GIFs and transitions, so it presents the same as from within
Pixel Deck. A GIF on a
slide can also be exported on its own (File > Export > Selected GIF...).
Selected objects can be exported together as a single PNG or JPEG file
(File > Export > Selection as image...). Exporting as a JPEG requires Pillow.

The interface is in dark mode by default. File > Preferences... selects dark
or light mode. In light mode, a new deck starts with a white slide and
black ink. The slide decks themselves never change when you switch modes. The
preferences and the list of recent slide decks are stored in
`~/.config/pixeldeck/` on Linux (`$XDG_CONFIG_HOME/pixeldeck/` when that
variable is set) and in `%APPDATA%\pixeldeck\` on Windows. The
File > Open recent submenu lists the recently accessed slide decks.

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

**To build a release, or to install or run Pixel Deck from a copy of
this repository:**

Run one of these commands in the repository's folder. The commands work
on Linux and on Windows.

    make release    # builds a release in dist/release/
    make install    # builds a release and installs Pixel Deck from it
    make run        # starts Pixel Deck from this folder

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
  `python3 devtools/readme.py` exports slides 2 to 5 at the same scale
  as `docs/readme-2.png` to `docs/readme-5.png`. Slides 2 to 4 show menus
  and boxes that are captured from the program. After the interface
  changes, run `python3 devtools/readme.py --slides` to rebuild those
  three slides. The rebuild replaces any changes made to them in the
  program.
- To build a release or install from this repository with `make`, see
  Dependencies.

## License

Pixel Deck is released under the MIT License (`LICENSE`). Some of the
bundled fonts carry their own notices, which are in
`pixeldeck/data/fonts/NOTICES.txt`. To report a security issue, see
`SECURITY.md`.
