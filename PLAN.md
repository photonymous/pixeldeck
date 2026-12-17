# Pixel Deck: how it is built and tested

This file describes how the program is structured and tested, and why.
`SPECIFICATION.md` and the approved screens define what the program does;
this file never overrides them.

Code and tests cite this file by section ("PLAN.md, 4.3"), so the section
numbers must not change.

Contents:

1. Decisions
2. How a change is made
3. Architecture
4. Tests
5. History

## 1. Decisions

| # | Decision | Why |
|---|---|---|
| D1 | **Pure Python and its standard library. Nothing to install.** The window, keyboard, mouse and the final image on screen all come from `tkinter`, which ships with Python. No pygame or numpy. The one optional exception is Pillow, which is requested by name only when a JPEG is imported (`pixels/jpeg.py`). | The canvas is only 320x180 pixels, and the standard library is fast enough for that size (frame times are in 4.7). |
| D4 | **All program logic runs without a window.** `tkinter` is confined to one module. | Every behavior can be tested by script, and moving to another window library is a contained job. |

D2 and D3 are retired. The program's approved screens are part of the
specification (4.1).

What D1 means in practice:

| Need | Standard-library answer |
|---|---|
| Window, fullscreen, keys, mouse, timer | `tkinter` |
| Whole-number scaling with no interpolation | Tk's built-in image zoom, which copies pixels exactly. Only the part of the frame that changed is scaled again. |
| The frame buffer | A `bytearray`, filled and copied by slices, which run at C speed |
| Reading and writing PNG and GIF | Hand-written on top of `zlib` and `struct`, with an LZW coder for GIF (`pixels/png.py`, `pixels/gif.py`) |
| PDF export | Hand-written (`pixels/pdf.py`) |
| The `.pdeck` file | `zipfile` and `json` |
| The system clipboard | `wl-copy`/`wl-paste` or `xclip` when installed, accessed through the platform |

D1 was evaluated against NumPy (1.26) and kept. Frames would gain
nothing: every worst-case frame is well under 16 ms, and the time goes to
drawing shapes and text one at a time and to slice copies that already run
at C speed. Only whole-image operations would gain much (10 to 60x on a
320x180 image), and the difference is noticeable only while dragging the
size or rotation handle of a large image, which resizes or rotates it
again at every step. Against that, importing NumPy costs 72 ms at every
start and in every test process, and the golden screens and pinned
digests require bit-exact results. If those drags start to matter, the
fixes that need no NumPy come first: Pillow's `rotate` and `resize`, which
run in C, and a drag that reuses the image as it was resized or rotated
once at the start of the drag.

## 2. How a change is made

- **Specification section 1.2 comes first.** A feature is built in the
  program, tried out, and its screens are reviewed and accepted; only then
  is it written into the specification. Anything discovered during the
  build is raised as a proposal, not added without notice.
- **Screens.** `python3 devtools/screens.py` lists the approved screens
  that a change alters and writes a before | after | difference image of
  each one to `tests/golden/failures/`. `--expect a,b` fails unless exactly
  those screens changed; `--accept a b` makes what the program currently
  draws the approved screens and writes their images to `docs/screens/`.
- **Tests.** Run `./check` after every change and `./check commit` before
  a commit (4.0).
- **Comments describe what the code does now**, and why, where that is not
  obvious. The history of the code (the dates, what it did before, who
  asked for the change) belongs in the commit message, not in the code.

## 3. Architecture

### 3.1 What the interface asks of the structure

| The interface has | So the program has |
|---|---|
| The same action in a bar menu, a right-click menu, the title menu and as a direct key, always with the same hot letter | One definition per action; menus are lists of action names (3.7) |
| Entries that are grayed out in the bar menus and absent from right-click menus, depending on the selection | Each object kind declares which actions apply to it; menus query the object kinds instead of knowing about them |
| `?` explaining any menu entry, any object and any part of the screen | Every action, object kind and drawn part of the interface carries a help topic |
| `Esc` closing the innermost open element | Everything that opens is a layer on a single stack (3.9) |
| A status readout and a right-click menu heading that describe the selection | Each object kind describes itself in one place |
| Twinkling outlines, a blinking cursor, GIF frames, transitions captured halfway through | Time is an input, so any moment can be reproduced exactly (3.4) |
| The scale note, the file lists, the recent decks, the preferences | The display size, the files, the recent list and the preferences are inputs too |
| Fonts, dither patterns, transitions, tools, backgrounds | Lists that are meant to grow are registries, not `if` chains (3.8) |
| Present mode showing a slide exactly as the editor does | One slide renderer, used by the editor, present mode and export (3.6) |

### 3.2 What should stay cheap

| A likely change | What it should cost |
|---|---|
| Another font | A BDF file in `fonts/`, converted by `devtools/bdf.py`. Its keys and picker page follow from the sorted order. |
| Another transition or dither pattern | One function and one registry entry. The menu or picker grows automatically. |
| Another tool | One module in `editor/tools/` and one entry in `TOOLS`. Its key, Tools menu entry, title menu entry and help come from its declaration. |
| Another object kind | One module in `doc/objects/`. Selection, menus, the right-click menu, the readout and help follow from its declaration. |
| Another action on objects | One action definition, a function in `edit/ops.py`, and a line in each menu list that should show the action. |
| Another export format | One module next to the PNG, PDF and GIF writers, and one action. |
| A menu that grows taller than the screen | Nothing. Every menu scrolls by the same rule. |
| Another color mode or palette | One more entry in `ui/theme.py`'s `PALETTES`; a rule test holds the new entry to the same roles and contrast floors. |
| A different window library, or a port | Replace one module in `platform/`. |

### 3.3 Layers

Imports go downward only. A test enforces this rule (4.6).

```
   __main__            wires a platform to the app and runs
   ----------------------------------------------------------------
   platform/           window, keys, mouse, clock, files   (tkinter here only)
   ----------------------------------------------------------------
   app/                modes, input routing, frame composition
   ----------------------------------------------------------------
   editor/             actions, menus, tools, pickers, dialogs, help
   present/            player, transitions
   ----------------------------------------------------------------
   edit/               session, history, document operations, clipboard
   ui/                 pixel toolkit: theme, panels, menus, parts, pointers
   ----------------------------------------------------------------
   doc/                deck, slides, objects, style, file format
   ----------------------------------------------------------------
   pixels/             surface, shapes, patterns, fonts, image formats, events
```

| Package | Responsibility | May import |
|---|---|---|
| `pixels/` | A pixel surface; shapes; dither patterns; bitmap fonts; resizing, rotating and floodfill; PNG, GIF, JPEG and PDF; detecting from a JPEG's pixels the palettes it is imported with and the palette it was originally drawn in; the whole-number display scale; the input events (they live here because the platform creates them and the app uses them, and those two packages may not import each other). Knows nothing about decks or the interface. | nothing |
| `doc/` | Deck, Slide, the object kinds, Style, backgrounds, imported assets; drawing a slide (`render.py`); color statistics; reading and writing `.pdeck` files. | `pixels` |
| `ui/` | A general toolkit that draws in pixels: the theme and its color modes, panels, labels with hot letters, hint lines, menus, dialog parts, pointers, the layer stack. Knows nothing about decks. | `pixels` |
| `edit/` | The editing session (deck, slide, selection, style for new objects, history, unsaved flag), the document operations as plain functions, slide operations, rotation, the clipboard's images. No drawing. | `doc`, `pixels` |
| `present/` | Playing a deck: slide order, transitions, GIF timing. | `doc`, `pixels` |
| `editor/` | Pixel Deck's own interface: the action registry, the menus, the tools, pickers, dialogs, the title menu, help, zoom, GIF frame editing. | `ui`, `edit`, `doc`, `pixels` |
| `app/` | The modes (editor, title menu, present), input routing, frame composition, the color mode and the backdrop. | all above |
| `platform/` | The `Platform` interface and its implementations: `tk_backend`, and `headless` for tests. | `pixels` |

### 3.4 The core runs headless and is deterministic

Everything below `platform/` is driven through three calls:

```python
app.handle(event)      # a key, mouse or window event, already in canvas coordinates
app.tick(now)          # the time, supplied by the platform
app.frame() -> Surface # the 320x180 picture for this state and time
```

All outside input arrives through the `Platform` interface: events, the
clock, the display size, the files, the recent list, the preferences, the
clipboard, and a color picked from elsewhere on the desktop. The headless
platform supplies all of these from a script, so a test can specify
"1920x1080 display, these files, this deck open, press `Alt+O`, time is
0.4 s" and get the exact frame. `app.next_wake()` tells the platform when
the next frame is due. When nothing is animating, no frame is due, and an
idle program uses no processor time.

The program draws the mouse pointer itself inside the 320x180 frame and
hides the system pointer, because the specification defines the pointer
in canvas pixels.

### 3.5 The document is made of immutable values

`Deck`, `Slide`, every object and `Style` are frozen dataclasses. An edit
builds a new deck that shares everything the edit did not change.

| Consequence | |
|---|---|
| Undo and redo | History is a list of states, 200 deep. Each state holds the deck, the slide shown, the selected objects and the pixels that Select pixels has selected, as one immutable value (`edit/history.py`). Undo means "use the previous state"; there are no hand-written inverse operations. |
| Unsaved changes (`*`) | The current deck differs from the deck last saved. |
| Caching | A drawn object is cached against its value; an unchanged object is never drawn again. |
| Drags and pickers | They preview on a temporary deck and add one history step when finished, or none when canceled. |
| Tests | Two decks can be compared with `==`. |

Each object carries a stable `id`, and the selection is a set of ids, so a
selection survives edits and undo. Pixels are shared, never copied.

Undo is not limited to the deck; other state uses the same mechanism.
Whatever can be undone is stored as an immutable value in the state, and
each change to that value is a history step. The pixels that Select
pixels has selected were the first such state (`Selected` in
`pixels/region.py`: the region, and how the by-color shapes built it). A
change to the deck is a step (`Session.commit`). A change to the selected
pixels alone is also a step (`Session.select_pixels`), marked as such so
that it never counts as a stroke and can be discarded when the tool is
deactivated (`Session.forget_pixels`). The selected pixels and the lifted
pixels belong to the editor, not to the tool (`PixelSelection`,
`editor/pixelsel.py`), because the Pencil and Floodfill draw only inside
the selection, and the editor's commands copy, cut and rotate the
selection whichever tool is active. The pixel selection works on its
own copy while the mouse button is down and hands that copy to the
session when a gesture is finished (`PixelSelection.settle`, called after
every event), so no gesture has to remember to record itself. Other state
that has its own undo (a polygon's points, a text object being typed)
could move into the history state the same way.

Only `edit/session.py` assigns `session.deck` (a structure test checks
this). The session keeps three decks: `deck` as stored (saved, presented,
undone), `base` as edited, and `view` as shown (`base`, or a preview). A
text object being typed or a bitmap being drawn in may be shown
differently from how it is stored: a rotated text object is shown
upright, and a stretched bitmap is shown unstretched, pixel for pixel.
`begin_working` converts that single *working object* to its working
form, and `commit` converts it back before it reaches `deck`, so tools
never need to know that in-place editing is happening.

### 3.6 Rendering

```
frame = slide                  cached per object, drawn again only for objects that changed
      + editing marks          twinkling outlines, handles, rubber band, drag tag, text cursor
      + layers                 menus, pickers, dialogs, help, bottom to top
      + pointer
```

- `doc.render.render_slide(slide, elapsed)` is the only code that draws a
  slide. The editor, present mode and every export call it.
- The interface reads its colors from the theme's roles at drawing time,
  never at module import time, so switching the color mode redraws
  everything in the new colors (a structure test checks this).
- Budget: 16 ms per frame in the worst cases (4.7). The surface's storage
  is private to `pixels/`.
- The Tk backend compares each frame with the previous one and scales only
  the bounding box of the area that changed, which matters at 12x on a
  3840x2160 screen.

### 3.7 Actions: one definition per thing the user can do

`editor/actions/registry.py` defines `Action`: a name (`object.raise`), a
label with its hot letter marked once (`&Raise`), a shortcut, `applies`
(whether the action can be used on the current selection), `checked`
(whether it is the current choice), `run`, and a help topic that defaults
to the name. Further fields specify whether the action opens a submenu,
whether its key acts directly, which property the selection needs, and
whether the action can run while a text object is being typed or the
Pencil is drawing.

- A menu is a list of action names and separators. This applies to bar
  menus, submenus, right-click menus, the title menu and the letters of
  the slide list.
- A bar menu draws an action in gray when `applies` is false; a
  right-click menu omits the action. That is all there is to specification
  rule 11.1.
- Direct keys are looked up in a single table built from the actions.
- An action has the same letter in every menu by construction; rule
  tests check that letters are unique within each menu and that each
  direct key maps to one action.
- A test lists every action whose `run` is still `todo`, so the amount of
  unfinished work is a known number.

### 3.8 Registries: things the user picks from

| Registry | Where | Feeds |
|---|---|---|
| Object kinds | `doc/objects/` | Drawing, selection, menus, the right-click menu, the readout, help |
| Tools | `editor/tools/__init__.py`, `TOOLS` | Direct keys, the Tools menu, the title menu, help |
| Fonts | `data/fonts/index.json`, generated from the BDF files in `fonts/` | The font picker (its order, keys and pages are derived), the character map |
| Dither patterns | `pixels/patterns.py` | The dither picker, fills, backgrounds |
| Backgrounds | `doc/background.py`, `BACKGROUNDS` | Slide > Background, the file format |
| Transitions | `present/transitions.py` | The transition menus, the slide list, present mode |
| Pointers | `ui/pointers.py` | Tools, the help pointer |
| Color modes | `ui/theme.py`, `PALETTES` | File > Preferences..., every color the interface draws |
| Help topics | `data/help/help.txt` | `?` everywhere |

### 3.9 Layers: one stack for everything that opens

`ui/layers.py` defines `Layer`. Its methods are `handle(event)`,
`tick(now)`, `draw(surface)` and `regions()`. `regions()` lists what is
where on the screen, with the help topic of each region. A layer also
makes a few declarations: `modal`, the pointer that the layer shows, its
help topic, whether the layer is part of help, and whether it holds the
menu bar open. `blurs_screen` declares that the layer blurs the entire
screen beneath it.

The stack, from bottom to top: the editor, then whatever is open: menu,
submenu, picker, dialog, help box, title menu.

- An event goes to the top layer first and passes down the stack until a
  layer uses it; a modal layer uses every event, except the events it
  lets through (`passes`). A picker lets the zoom through: the wheel over
  the slide outside the picker, and `Ctrl`+`+` and `Ctrl`+`-`
  (`Picker.passes`).
- When `Esc` reaches a layer, it closes that layer. With nothing open,
  the key reaches the editor, which first cancels a tool operation in
  progress, then clears the selection, then opens the title menu.
- A picker opened from another picker is one more layer.
- `regions()` provides a single list that answers what the mouse is over,
  what was clicked and what the help pointer explains.
- There is one exception to the rule that the top layer is in front. When
  a color chooser is kept open (`kept`), it stays on the stack
  beside the editor (`beside`) rather than in front of the editor
  (`in_front`) until it receives keyboard focus. It still takes clicks
  made on it (`holds`), and it is hidden while a box that `sets_aside` is
  open over it. As a result, `Stack.top` (the layer opened last) and
  `Stack.front` (the layer with keyboard focus) can differ.

A box knows its own size without drawing (`Movable.size`, `Picker.size`;
`menu_layout` for a menu). Placing a box, restoring it to the screen
position where a box of its kind was last dragged, and hit-testing all use
that size, and each box draws itself with a method of its own. All lists
in boxes use one `ListView` class (`ui/listview.py`: the chosen row, the
scroll bar, double-clicks, the keys, one page step). The color chooser is
a package (`editor/pickers/color/`).

Whatever is being edited in place (a text object being typed, a bitmap
being drawn in, or a GIF's frames being edited) is held as one value in
one slot of the editor (`Editor.editing`; `editor/editing.py`). That value
has three kinds: `Typing`, `Sketching` and `GifEditing`. The editor
queries the value and never checks which kind it is. The value supplies
its note, its parts on the canvas (the frame bar), its hint, its pointer,
its handling of a mouse press and of a key, its own undo, its marks, its
readout, how the editing ends, and what part of it comes back after the
50% view. The clipboard keys ask the innermost thing being edited first:
the characters of a text object, then the pixels Select pixels has chosen
(`ObjectOps.inner`). An operation the mouse is in the middle of is also a
single object, held by the tool (`Tool.drag`, `editor/tools/drag.py`).

Inside the editor, a key goes to the following handlers in order
(`Editor.key`):

1. the keys that move the pointer and press its buttons
   (`editor/keypointer.py`);
2. Esc while the mouse is busy, which stops only the mouse operation,
   and the keys of Select pixels;
3. whatever is being edited in place, which either takes the key or ends
   editing when the key belongs to something else (a picture takes Esc
   and Enter, the keys that size the pencil tip, and any key that would
   otherwise do nothing; a text object
   takes everything except the menu bar and the actions that may run
   while typing);
4. the current tool's own keys;
5. `Esc` (cancel a tool operation in progress, clear the selection, open
   the title menu);
6. the menu bar (`editor/barkeys.py`), `?`, Enter on a bitmap, and the
   action table;
7. the arrow keys (with Shift, they pan when zoomed in; without Shift,
   they nudge the selection).

### 3.10 File layout

```
pixeldeck/                         project root
  SPECIFICATION.md  PLAN.md  README.md  TODO.md  SECURITY.md  LICENSE
  check                             runs a test tier and enforces its time limit
  pyproject.toml  Makefile          `make release`: a release in dist/release/
  installers/                       install.sh, install.ps1, install.cmd
  icons/                            the icon's drawings (devtools/icons.py makes the rest)
  fonts/                            the BDF sources of the fonts drawn for Pixel Deck
  pixeldeck/                        the program: __main__.py, installer.py, and the
                                    packages of 3.3 (pixels/ doc/ ui/ edit/ present/
                                    editor/ app/ platform/), plus data/ (fonts, help,
                                    icons, and the exported page's player)
  devtools/                         the program driven by script (driver.py) and the
                                    tools built on it: screens.py, review.py,
                                    tutorial.py, release.py, bdf.py, icons.py
  movies/                           the demonstration movie, made by driving the program
  docs/                             screens/ (the approved screens as pictures) and the
                                    sample decks
  tests/                            unit/ behavior/ golden/ formats/ snapshots/ fixtures/
```

## 4. Tests

### 4.0 Speed is a requirement

Slow tests do not get run. There are three tiers, each with a time limit
that covers the whole command, from pressing Enter to seeing the result:

| Tier | Command | Limit | Run | Contains |
|---|---|---|---|---|
| Quick | `./check` | **2 seconds** | After every change | Unit, behavior and rule tests; the approved screens, except those for Light mode |
| Pre-commit | `./check commit` | **15 seconds** | Before a commit | Quick, plus tests marked `commit`: structure rules, the Light mode screens, the pinned rasterizer, file format tests on generated decks, snapshots, the Tk backend with its window hidden, the benchmark |
| Full | `./check full` | none | On request | Pre-commit, plus tests marked `full`: large corpora, a long undo sequence, a very large image, a very long deck, the showcase deck |

The limits are enforced, not merely hoped for:

- `./check` times itself. Exceeding the limit counts as a failure, and
  the command prints the slowest tests.
- A single Quick test may take at most 30 ms. A test that needs more time
  belongs in Pre-commit; the run fails and names the test.
- The limits apply to the reference machine, on which the tiers were
  calibrated, at 16 processes. A benchmark scales the limits for other
  machines and other numbers of processes:
  - The benchmark (`devtools/bench.py`) is a small imitation of a test
    run. Before the tests run, `./check` deals a fixed batch of 128 units
    of work out among as many processes as the tests will use. The work
    is standard-library Python of the kinds that Pixel Deck does. The
    processes start, wait until all of them are ready, and then begin
    their work at the same moment. The benchmark takes about 0.04 s at 16
    processes and about 0.25 s at one process.
  - The benchmark measures three times. The startup time is how long a
    process takes from its start until it is ready to work. The unit time
    is how long one unit of work takes in a process while all the
    processes are working. The work time is how long the slowest process
    takes over its share of the batch. Startup is measured separately
    from work because startup is the less steady part, and it would
    otherwise dominate so short a benchmark.
  - While the processes wait for each other, they stay busy. Processes
    that sleep and then wake at the same moment start on a few crowded
    cores, and their work is measured as much slower than it is.
  - `check.bench`, next to `check` and kept out of the repository, holds
    this machine's last five results of each time for each number of
    processes. `./check` uses their medians. `PIXELDECK_CHECK_LABEL` or
    `{"label": "laptop"}` in `check.local` gives the machine a readable
    name there.
  - `devtools/bench.json` is tracked by Git and holds only the reference:
    the reference machine, its number of processes, and its median unit
    time and median batch time. These numbers are fixed, so `./check`
    never changes the tracked file. A machine is identified by a hash of
    its operating system's machine ID, so neither file contains a host
    name or a user name.
  - The 30 ms limit for a single test is multiplied by this machine's
    unit time divided by the reference machine's unit time.
  - A tier's limit is multiplied by this machine's batch time divided by
    the reference machine's batch time. The batch time is the startup
    time plus the work time: the time of a small test run. A machine
    with slower cores, or with fewer processes, takes longer over the
    batch and receives a proportionally higher limit.
  - With fewer processes than the reference machine, the Quick limit is
    up to twice as generous as on the reference machine. Starting the
    processes and collecting the tests take most of the Quick tier's
    time, and that time does not grow as the batch time grows. The
    Pre-commit limit stays proportional to the tier's time at every
    number of processes.
  - If the last five unit times or batch times typically differ from
    their median by more than 10% (the median absolute deviation),
    `./check` prints a warning, because the limits are then less
    reliable. A single outlier does not cause the warning.
  - `PIXELDECK_CHECK_SCALE`, or `{"scale": 3}` in `check.local` next to
    `check` (kept out of the repository), replaces both computed factors
    with a fixed factor.
  - `python3 devtools/bench.py --reference 16` makes the current machine,
    at 16 processes, the reference: the medians of its last five results
    go into `devtools/bench.json`. A change of reference calls for new
    base limits.
  - A change to the workload must raise `VERSION` in `devtools/bench.py`,
    which discards all stored results and the reference. A unit test
    checks the workload's checksum to catch an accidental change.
- The tests run in several processes in parallel, half as many as the
  number of CPUs the machine reports (most machines report two per core):
  16 of 32, or 8 of 16. `-j N` after the tier name, `PIXELDECK_CHECK_JOBS`
  or `{"jobs": N}` in `check.local` sets the number of processes; `-j 1`
  runs all tests in one process. Every process collects all the tests and
  keeps its own share (`tests/sharing.py`): consecutive tests in one file
  are grouped into runs, and the runs are distributed by how long they
  took last time (`check.times`, kept out of the repository). On the reference
  machine, including the benchmark, the three tiers took 2.5, 20.8 and
  30.0 s in one process and 0.70, 3.3 and 3.6 s in 16 processes. A test must meet the 30 ms limit when the tests before
  it in its own file have run first, but no others. A test that was quick
  only because another file had already generated its images belongs in
  Pre-commit.

The time budget shapes the design of both the tests and the program:

| Design rule | Saves |
|---|---|
| The headless program never imports `tkinter`. | Start-up time; tests run where there is no display. |
| Fonts load lazily, one at a time, from small pre-parsed files. | Start-up time of the program and of every test |
| The sample deck is read once per run and shared, which is safe because decks are immutable (3.5). | A deck load per test |
| The per-object cache is shared across tests, so the scenarios draw each sample slide only once. | Most of the drawing time |
| Creating an `App` performs no input or output. | Setup per test |
| Behavior tests assert on the deck and the session, and draw no frame unless the frame is the point of the test. | A frame per test |
| Frames are compared as bytes; an image of the difference is made only on failure. | Comparison time |
| Quick tests use the headless platform's in-memory files. | Disk time and flakiness |
| Structure tests parse the source once, the first time a test needs it. | Collection time in Quick |

### 4.1 Golden frames: the approved screens are the test

Specification 1.1 states that the approved screens are part of the
specification, and 1.2 states that a program that differs from them is
wrong. Golden frames make that rule automatic.

- `tests/golden/approved/` holds one compressed 320x180 frame per screen,
  and `order.txt` holds their order. `docs/screens/` shows them as images.
- For each screen there is a **scenario** in `tests/golden/scenarios.py`: a
  short script of real input (keys, clicks, drags, time) sent through the
  `Driver` of `devtools/driver.py`, which runs the program on the headless
  platform and brings the program to that state.
- `tests/golden/test_golden.py` requires all 57,600 pixels to be equal. On
  failure, it writes a before | after | difference image to
  `tests/golden/failures/`. Every screen has a scenario, and every
  scenario has a screen.
- There is no tolerance and no masked area. A screen that changes on
  purpose is accepted with `devtools/screens.py --accept` after it has
  been reviewed; any other changed screen is a defect.
- Some screens are also approved in Light mode (with `light_` names).
  Every other scenario must at least draw without error in Light mode.
  Present mode draws exactly the same in both color modes, because the
  presented slide's colors belong to the deck.

### 4.2 The rasterizer, pinned

`tests/unit/raster_pinned.json` holds a digest of what the rasterizer and
the fonts draw: shapes of every kind, widths 1 to 6, every dash, arrow
ends, every pattern, odd sizes, zero sizes and one-pixel sizes, shapes
partly off the canvas; every font and every character at several scales;
resizing; gradients and dimming; the pointers. The digests record pixels
that were reviewed and approved, so the rasterizer can be optimized
safely. An intended change is reviewed, then accepted with
`python3 tests/unit/test_raster_pinned.py
--accept`. A larger generated corpus runs in Full.

### 4.3 Behavior tests

Behavior tests cover everything a still image cannot show: they send
scripted input to the headless program and assert on the deck and the
session. There is at least one test per behavioral sentence in the
specification. `tests/behavior/test_behavior.py` holds the general tests;
each of the other files in that folder holds the tests of one piece of
work (a usability review, notes from use, GIFs, boxes, the color modes,
editing in place, discoverability, the habits of pixel editors), named by
that work's item numbers.

### 4.4 Rule tests over the registries

These tests run in `tests/unit/test_rules.py`, over the real tables:

- Hot letters are unique in every menu, including every right-click menu.
- Every action can be found in a menu, the title menu, or the letters of
  the slide list and the frame list, and no action is left `todo`.
- Every action, object kind, tool and part of the screen has a help topic.
- Every menu either fits on the screen or scrolls; only the menus expected
  to scroll do so.
- The Object menu grays out exactly the entries that a right-click menu
  omits.
- Each direct key runs exactly one action (with one deliberate exception,
  `C`). Which actions leave typing and drawing undisturbed is a listed
  decision. An alias does the same as its original action.
- Tools, transitions and backgrounds are each listed once, and every place
  that shows them follows that list.
- Every color mode has the same roles, and text in every mode meets its
  contrast floor against the color it is drawn on.

### 4.5 File format tests

- Saving and then opening a deck produces an equal deck, both for the
  sample deck and for generated decks covering every object kind and style
  value.
- `tests/formats/released/` keeps a deck saved by each release, and three
  older decks (an aligned text object, rotated shapes, an edited GIF).
  Beside each deck is the `deck.json` that the current program writes
  after it opens the deck, and the test compares the two, so a renamed or
  dropped key fails. Each deck also opens and saves back to the same deck.
  The deck of a release is built by the generator of the round-trip test,
  which sets every key that the file can hold. A second test checks that
  every key of every object kind appears in at least one kept deck, so a
  new key needs a new kept deck. A kept deck is never saved again
  (`tests/formats/test_released.py`).
- A file with a newer format version is refused with a message that
  explains how to update. An older format is upgraded as it is read, by a
  step in `pdeck.UPGRADES`, or refused with a message when it is older than
  `pdeck.OLDEST`. A damaged older deck gives an error, even when the
  damage trips the upgrade step. From version 1.0, the file format only
  grows (SPECIFICATION.md, section 5).
- Damaged and truncated files produce an error message, never a crash or a
  partly loaded deck.

### 4.6 Structure tests

These tests run in `tests/unit/test_structure.py` and read the source:

- The import rule of section 3.3.
- Only `platform/tk_backend.py` imports `tkinter`, and the headless program
  never loads it.
- The program imports nothing outside the standard library, and only the
  JPEG reader requests Pillow.
- Nothing outside `doc/objects/` asks an object for its kind; objects
  answer for themselves. No code probes a value with `hasattr` or
  `getattr` by attribute name: anything a kind lacks has a default on its
  base class (except for two listed probes, one of a library and one of a
  bare color).
- Only the session assigns its deck (3.5).
- Only `pixels/` touches a surface's bytes or a drawing's recorded steps (3.6).
- Imports are at the top of each module, except in the two listed files.
- Every layer's `tick` takes the frame clock.
- No color role is read from the theme at module import time (3.6).

### 4.7 Platform and performance

- The Tk backend runs with its window hidden and checks: the scale and the
  bars for a table of display sizes (1366x768 gives 4x with bars of 43 and
  24 px), that every screen pixel is an exact copy of its canvas pixel,
  and that window coordinates map back to canvas coordinates, including
  clicks in the bars.
- What differs between Windows and Linux lives in two modules that answer
  the same calls: `platform/windows.py` (through `ctypes`) and
  `platform/linux.py` (through the desktop's own programs); `tk_backend`
  picks one of them. Their tests simulate the other system where possible
  (which key is Alt, the drives at the top of the file tree, images copied
  to and from the clipboard's bitmap), and the few tests that must call
  into Windows itself run only on Windows
  (`tests/unit/test_windows.py`, `test_tk_backend.py`;
  `.github/workflows/check.yml` runs every tier on both systems).
  `python3 -m pixeldeck --diagnose` lists what a machine reports and each
  key as Tk reports it, for the things only a real desktop can show.
- A benchmark draws the worst cases (dragging on the busiest slide, the
  tallest menu, a transition) against the 16 ms budget. It warns when the
  budget is exceeded and fails only beyond twice the budget, so a slow
  machine does not block work.

### 4.8 Snapshots for states with no approved screen

Some states have no screen of their own (for example, a line halfway
through a drag). Their frames are kept in `tests/snapshots/`, with PNG
files next to them, and are compared in Pre-commit. They are replaced only
by `./check commit
--update-snapshots`, after the images have been reviewed. Snapshots guard
against accidents; they are not part of the specification. A snapshot
important enough to argue about should become an approved screen.

### 4.9 Bugs

Every bug fix comes with a test that failed before the fix.

### 4.10 Keeping the test suite maintainable

A test stays in the suite for what it protects, not for the reason it was
written. In the first ten days of development the suite grew from 472 tests
to 1,849 and no test was removed. An audit on November 30, 2026 showed
that much of that growth was overlap. These rules keep the suite at a size
that can be maintained:

- **Extend an existing test before adding a new one.** A new check first
  becomes an assertion or a case in an existing test for the same feature.
  Write a new test function only when no existing test fits.
- **Reduce a proof to a guard before the commit.** A test that proves a
  fix (4.9), or a parametrized sweep that proves a property for every
  combination of inputs, is needed in full only while the change is being
  made. Before the commit, reduce it to the smallest set of cases that
  would still fail if the bug returned. Mark an exhaustive sweep that is
  worth keeping as `full`.
- **Prefer an approved screen for anything visible.** One approved screen
  checks more than many separate assertions: in the audit, the 148
  approved screens alone caught 59% of the planted bugs. Behavior tests
  cover what a still image cannot show (4.3).
- **Organize tests by feature.** A test belongs in the file for its
  feature, next to the tests it might overlap, not in a file for the
  review or polish round that prompted it. Tests in the existing
  per-round files (`test_review.py`, `test_polish.py`, `test_polish3.py`)
  move to feature files when they are next changed.
- **Retire tests on evidence, at each release.** The audit plants small
  bugs in tested code (a changed operator, constant or condition), runs
  the full suite against each bug, and records which tests fail. A test is
  a candidate for retirement when another test also catches every planted
  bug that it catches. The owner approves the list before any test is
  removed. Planted bugs cannot judge tests that check data files, source
  structure or hostile input (4.5, 4.6); retire those tests by judgment
  only. A retired test remains in the Git history.
- **Watch the ratio between audits.** The suite had 34 tests per 1,000
  lines of program code on November 20, 2026 and 57 on November 30. A
  rising ratio is the signal to consolidate tests before adding more.

The audit was run from temporary scripts and is not yet a `devtools`
command.

## 5. History

Each piece of work after the first build had its own plan, which was
removed once the work was built and its decisions were written into the
specification. Tests that came from such a plan are named by its item
numbers (4.3). Known work that is not yet done is listed in `TODO.md`.
