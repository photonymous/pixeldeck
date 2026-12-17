# Pixel Deck specification

Pixel Deck is a presentation tool for building slide decks in pixel art.
Everything happens on a 320x180 canvas, including the program's own
interface, so you see a deck at its real resolution while you build it,
instead of viewing it in a small pane inside a larger application.

## 1. How this specification works

### 1.1 What the specification consists of

The specification has two parts that work together:

1. **This document.** It states the rules and the behavior.
2. **The approved screens** in `tests/golden/approved/`, shown as pictures
   in `docs/screens/`. They define what the program looks like, down to
   the pixel: layout, colors, wording, menu contents, hot letters and
   pointers.

Wherever a picture can show something, the approved screens are the
authority and this document describes them. If the two disagree on
appearance, layout or wording, the screens are correct and this document
has a bug. This document defines the behavior that a still image cannot
show, such as what a key does or what happens when the window is resized.

Each screen is one 320x180 frame, together with the scripted input that
brings the program to it (`tests/golden/scenarios.py`). The program must
draw exactly that frame for that input; the tests fail if a single pixel
differs.

    python3 devtools/screens.py              # which screens does the program draw differently now?
    python3 devtools/screens.py --pictures   # write docs/screens/NN_name.png and contact_sheet.png

This document refers to screens by name (`menu_file`), not by number,
because the numbers change when screens are added.

### 1.2 Changing the specification

New features and changes are made in the program itself:

1. The change is built in the program.
2. The change is tried in the program and approved, or revised and tried
   again.
3. The screens before and after the change are compared. Only the screens
   that should change may change (`python3 devtools/screens.py --expect name,name`).
   Those screens are reviewed (the tool writes the before, after and
   difference images side by side) and accepted one at a time
   (`--accept name name`).
4. A feature that no screen shows gets a new screen: a scenario that
   reaches the feature, accepted the same way.
5. This document is updated to match.

As a result, nothing changes by accident, and every change shows up as a
short, exact list of screens.

### 1.3 Where each rule came from

Most of this document records decisions that were made explicitly. Some
details first appeared in the screens and were accepted along with them.
Those details are in force like everything else, and can be revisited
through the process above. Section 19 lists what is not yet defined.

The program is the only implementation, and the screens are frames that
the program drew and that were approved.

## 2. Display

| Rule | |
|---|---|
| Canvas | 320x180 pixels, always. |
| Interface | Drawn inside the same 320x180 grid as the slide. There is no larger window around it. |
| Launch | Always fullscreen. |
| Fullscreen toggle | `F11`, or View > Fullscreen. |
| Window changes | When the window opens, and when fullscreen switches on or off, the window shows only black until the window manager has finished resizing it. The size is final once it has not changed for 0.1 s. The picture then appears once, at the final size. The window opens fullscreen in one step, without first showing at another size. |
| Window size | When fullscreen switches off, the window is 320x180 times half the fullscreen scale factor. The window is centered on the monitor that the window filled. On a 3840x2160 screen, the window is 1920x1080. |
| Smallest window | While fullscreen is off, the window is at least 320x180, one screen pixel for each canvas pixel. A window manager that makes the window smaller anyway gets the middle of the canvas, cropped on every side. |
| Scaling | The largest whole-number factor that fits the window or screen: `max(1, min(width // 320, height // 180))`. |
| Resampling | None. Only nearest neighbor is used; every canvas pixel becomes an NxN block of identical screen pixels. The only interpolation in the program is the one a bitmap or GIF uses for itself when it is set to Linear (section 9). |
| Pointer | The pointer moves freely, in fullscreen and while fullscreen is off. Pixel Deck never moves the system pointer when the mouse moves. Over the canvas, Pixel Deck draws its own pointer. Over the bars, Pixel Deck shows its arrow, or the laser dot while presenting. Outside the window, the system pointer shows. A drag that leaves the canvas continues at the nearest canvas pixel at the edge, so a drag cannot end off the slide (section 15). |
| Left-over space | The scaled canvas is centered, and the rest of the screen is filled with bars. The bars are gray while editing: dark (64, 64, 64) in Dark mode and light (192, 192, 192) in Light mode, or a single color chosen for them in File > Preferences... (section 11.5). They are black while presenting (section 16). |

At 1920x1080 the factor is 6 and there are no bars. At 1366x768 the factor
is 4, with bars of 43 px on the left and right and 24 px at the top and
bottom.

## 3. Modes and the keys that move between them

| State | What is on screen | Screens |
|---|---|---|
| Editor, overlay hidden | The slide, the mouse pointer, whatever the mouse is doing, and the status readout in a corner while it has something to say (section 11.1). Nothing else. This is the normal working state. | `launch`, `drag_rectangle`, `typing_text` |
| Editor, overlay shown | The same, plus the menu bar. The menu bar shows while `Alt` is held, after a tap of `Alt` until it is hidden again (section 3), and for as long as a menu from the bar is open. | `menu_bar`, `polygon_points` |
| Title menu | The logo, a short list of actions, and the keys worth knowing. | `title_menu_first_launch`, `title_menu_mid_edit` |
| Present mode | The slide and nothing else. | `present` |

- **First launch** shows an empty screen: an untitled deck with one empty
  slide, the mouse pointer, and a hint line in the bottom-left corner
  that says `Alt:menu bar  /:find command  ?:help`. The slide is black in
  Dark mode and white in Light mode (section 16). Screens: `launch`,
  `light_launch`.
- **That hint** shows whenever all of these are true: the current slide
  has no objects, its background is the plain background of a new deck's
  slide in either mode (black or white), the editor is in front, the menu
  bar is not showing, and no tool is in use. The hint disappears as soon
  as anything is placed on the slide. It is never part of a slide: it does
  not appear in present mode, in an export, or in a copy of pixels made
  with Select pixels. While both the hint and the pointer are showing, the
  status readout stays out of the pointer's way in the top-right corner
  (section 11.1). Screen: `launch`.
- **`Alt`** shows the menu bar immediately when it is pressed, with the
  most recently used menu highlighted (File at first). While `Alt` is
  held, `←` and `→` move the highlight along the bar, and `↓` opens the
  highlighted menu. When it is released after being used together with
  another key or a click (`Alt`+`F`, `Alt`+`→`), it hides the bar again,
  unless a menu is open; in that case the bar stays visible until the last menu
  closes.
- **A tap of `Alt`** (pressing and releasing it without pressing or
  clicking anything else in between) leaves the menu bar visible, with the
  hint `←→:menu  ↓:open  Esc:close`. While the bar is visible:
  - pressing a menu's letter, with or without `Alt`, opens that menu
    (`F` is File, so `F`, `S`, `T` and `O` open File, Slide, Tools and
    Object instead of performing their usual shortcuts); `←` and `→` move
    the highlight; `↓` or `Enter` opens the highlighted menu;
  - any other regular shortcut of the program hides the bar and then
    performs its usual action, whatever is selected. These shortcuts are
    a menu entry's key, a tool's key, `?`, `/`, `Space`, and the pencil's
    `+` and `-`. `R`, `Delete` and `Ctrl`+`Z` are examples;
  - any other key is treated as an accident: it does nothing, and the bar
    stays visible (this also applies while you are typing in a text
    object; typing continues once the bar is hidden);
  - `Esc` hides the bar, and so does a second tap of `Alt`; a tap while a
    menu is open closes the menu and hides the bar;
  - a click on a menu's name opens that menu; a click anywhere else hides
    the bar and has no other effect;
  - the window losing keyboard focus (`Alt`+`Tab`) hides the bar.
  The bar stays visible only over the editor itself: a tap while a box, a
  right-click menu or a help box is in front leaves nothing visible. The
  help pointer does not count, because the keys work as usual while it
  is active (section 14).
- **`Alt`+letter** opens that menu immediately (`Alt`+`F` opens File). This
  also works with a second press of `Alt` while a tap is keeping the bar
  visible. If a menu is already open, it switches to the other menu. Mouse
  users can tap `Alt` and click a menu's name.
- **`Esc`** closes the innermost open item, in this order: a submenu, then
  its menu (returning to the menu bar, which stays visible with that menu
  highlighted), then the bar, a picker, a dialog, a help box, and the help
  pointer. When nothing is open, it first cancels what the tool is
  doing (a polygon in progress, a drag), then clears the selection, and
  opens the title menu only when nothing is selected. In present mode,
  it returns to the editor. During a drag, `Esc` cancels the drag and
  nothing else, even while drawing in a picture: a Pencil stroke is undone
  and drawing in the picture continues; with Select pixels, the selection
  returns to what it was when the mouse button was pressed (a dragged wall
  or outline moves back, and dragged pixels return to where they were).
  Releasing the mouse button afterward does nothing, and the next `Esc`
  goes up one level, as usual.
- **`F5`** starts present mode from the first slide; **`Shift+F5`** starts
  it from the current slide.
- **Holding `Space`** previews the current slide. The preview presents
  the current slide alone, as present mode presents a deck of one slide.
  The preview stays at the current zoom and scroll position, because
  zooming out would be distracting. The window does not switch to
  fullscreen. The preview hides the pointer, every mark (twinkling outlines, the hover
  strobe, grabbers, the rotation handle, mirror lines, the copies around a
  tile), the readout, the hint line, the `↵` mark, the menu bar, notes
  such as `EDITING GIF`, and a GIF's frame bar and onion skin. Anything
  being edited in place is shown the way it will be kept: a GIF whose
  frames are being edited plays as the slide plays it, and a bitmap shown
  upright at 1:1 for drawing is shown stretched and rotated again,
  including its new strokes.

  When the preview starts, every GIF on the slide starts again from its
  first frame. Every GIF that starts on a click waits on its first frame
  (section 10). The keys and mouse buttons of present mode then work as
  in a deck of one slide. An advance starts the next waiting GIF. Once
  every GIF on the slide has started, the next advance restarts the
  slide. The keys and mouse buttons that go back restart the slide, and
  so do `Home` and `End`. While `Space` is held, the other Next slide
  keys and the left click advance. The pointer stays hidden. Moving the
  mouse and the wheel do nothing. Every other key does nothing either.
  Screen: `preview_gif_waiting`.

  Releasing `Space` ends the preview, and so does `Esc`. Everything
  comes back exactly as it was, including the frame being edited, the
  tool and the selection. Space
  previews in the editor whenever nothing else is using it: it does not
  preview while you are typing in a text object (it types a space), while
  a box or menu is open, or during a drag. On X11, a held key repeats as a
  release and a press with the same timestamp, sent together; such a pair
  counts as a repeat, and any other release of Space ends the preview
  immediately. Windows repeats only the press, and sends the release
  once. When the window loses keyboard focus, the release of `Space`
  will not arrive, so the preview ends at that moment. View > Previe**w**
  shows the preview until you press `Esc`. In that preview, `Space`
  advances, as it does in present mode. A click on the window's close
  button ends the preview first. The question about unsaved changes then
  shows over the editor. There is no keyboard key for a
  GIF's Play: the preview shows the GIF playing along with the rest of
  the slide, and the `▶` button in the frame bar plays the GIF by itself.

### 3.1 The title menu

- Actions, each with a hot letter: **R**esume, **N**ew deck, **O**pen...,
  **S**ave, **P**resent, **Q**uit. Resume, Save and Present are gray when
  there is no deck yet.
- A `KEYS` panel in `key:action` form (section 12): `Esc:this menu`,
  `Alt:menu bar`, `F11:fullscreen`, `F5:present`, `?:help`, `Tab:slide list`,
  `PgUp/PgDn:previous/next slide`, `Right-click:context menu`.
- Each key that the `KEYS` panel lists works while the title menu is
  open. `F5` and `Shift+F5` close the title menu and start the
  presentation. `Tab` closes the title menu and opens the slide list.
  `PgUp` and `PgDn` close the title menu and change the slide. `F11`
  toggles fullscreen and leaves the title menu open, because `F11`
  changes only the window.
- A `TOOLS` panel that names each tool with its key letter in yellow:
  **S**elect, Mar**q**uee, **L**ine, **R**ectangle, C**i**rcle,
  Poly**g**on, **P**encil, **F**lood fill, **T**ext. The names are laid
  out by width: each row holds as many names as fit in the panel, and a
  name that does not fit moves to the next row as a whole. A name is never
  cut off or broken at its space, so there are three rows: four names,
  then three, then `Floodfill` and `Text`. The name is always written
  `Floodfill`, two words with no hyphen, as the noun is spelled.
- Object order keys: `]:raise object`, `[:lower object`, `}:to top`,
  `{:to bottom`.
- A footer line in Nano 3x5 that gives the display size and the current
  scale factor.
- The entire screen behind the title menu is blurred and mixed into the
  panel color, as it is behind a menu (section 16, Blurred panels).

## 4. Input

- **The mouse** draws, selects, moves, resizes and rotates. The right
  button opens a context menu for whatever is under the pointer (section
  11.4), whether or not the overlay is shown. The exceptions are the
  Pencil and Floodfill tools, whose right button draws in the background
  color, and Select pixels, whose right button removes pixels from the
  selection (section 6). With these three tools the right button never
  opens a menu; on the menu bar's row with `Alt` held, a right-button
  press does nothing at all.
- **The mouse wheel** zooms the editor's view of the slide by whole-number
  factors, from 1x to 16x, centered on the pointer: the slide pixel under
  the pointer stays under it. Each notch is one step. Where a touchpad
  reports many small movements for one two-finger stroke, they add up to
  one step, so that the stroke zooms as far as a wheel notch would. The
  slide is enlarged in crisp blocks, while twinkling outlines, the
  rotation handle, tags, menus and the pointer stay one canvas pixel thin.
  Drawing, selecting and dragging work in slide pixels at any zoom. The
  status readout shows the zoom when it is not 1x
  (`CIRCLE 48x48 SELECTED  4x  5/8`). Over a menu or a list, the wheel scrolls it
  instead. While a box is open, the wheel over the slide, outside the
  box, still zooms, so that a change can be inspected up close (dashes
  under the twinkling outline, for example). Over the box, the wheel
  scrolls the box's list if the box has a list, and otherwise does
  nothing. Present mode is never zoomed. Zooming back out to 1x shows the
  entire slide again. One step further out than 1x is the 50% view, which
  shows the slide together with everything around it; reaching it takes
  two notches of the wheel after a pause (section 5.7).
- **`Ctrl`+`+` and `Ctrl`+`-`** zoom from the keyboard, one whole step per
  press, just like one notch of the wheel. They zoom around the pointer
  while it is showing over the slide, and around the center of the view
  otherwise (when the mouse has not been used yet, when the pointer is
  hidden during typing, or when it is over the menu bar). `Ctrl`+`=` is
  `Ctrl`+`+` without `Shift`, and the numeric keypad's `+` and `-` also
  work with `Ctrl`; neither alternative is shown anywhere. The step
  between 1x and the 50% view takes one press in either direction (the
  wheel needs two notches to guard against a roll that keeps going, which
  a key cannot do), but only a fresh press takes that step. The repeats of
  a held key stop at 1x, whether zooming out from a closer zoom or zooming
  in from the 50% view, and never cross it; crossing takes another press.
  (The platform reports the release of these keys, and a held key's
  repeats are told apart as for `Space`: section 3.) Like the wheel, these
  keys do not zoom in the middle of a drag. They also zoom while a box is
  open. **`Ctrl`+`0`** returns to 1x
  with the entire slide showing, from any zoom and from the 50% view. None
  of the three keys ends anything: typing in a text object, drawing in a
  picture, a pixel selection and a drag all continue, and in the 50% view
  nothing that was in progress is affected (section 5.7: when you return,
  whatever was in progress resumes). The View menu shows these keys
  (section 11.2). The slide's help (`Ctrl +/-:zoom`, `Ctrl 0:1x`) and the
  keys page show them too.
- **The click that gives the window the keyboard focus does nothing
  else.** When another window has the focus, a click on Pixel Deck brings
  its window back, and the rest of that click or drag is ignored too. This
  applies everywhere in the window, also while presenting. The next click
  works as usual. After a return with `Alt`+`Tab`, the first click works.
  (`FocusClicks` in `platform/tk_backend.py`.)
- **The keyboard** issues commands.
- **During a drag, a command key does nothing.** A drag lasts from the
  press of a mouse button to the release of that button: a Pencil stroke,
  a shape being drawn, an object or lifted pixels being moved, a wall or a
  handle being dragged. While the button is held, no command runs and
  `Alt` does not show the menu bar, because a command would act on a deck
  that the drag is still changing. The key is ignored; it does not run
  after the release. These keys still work during a drag: `Esc` cancels
  the drag; the zoom keys and the wheel change the view (above); `Shift`
  and `Ctrl` modify the drag, and `Ctrl` still switches the pointer to the
  eyedropper (section 6); `+` and `-` change the tip; and with the Pencil
  or Floodfill the arrow keys still move the pointer, and `;` and `'`
  still press its buttons (section 6). The window's close button during a
  drag cancels the drag and then does what File > Quit does (section
  11.5).
- **Single keys act directly:** the tool keys `S L R I G P F T`, the Select
  pixels shapes `Q O B U A` (section 6), `C` for the
  color chooser (section 8.1), `[ ] { }` for object order, `,` `.` for a GIF's previous
  and next frame (section 9.1), and holding `Space` for the preview
  (above). Holding `M` and pressing `H` or `V` switches Mirror's Horizontal or Vertical setting, and `M+C` returns the folds to the middle (section 6). `F6` switches Crosshairs on and off (section 6). Fullscreen is `F11`, the usual key; a bare `F` does not toggle
  fullscreen. While `Alt` is held, or while a tap of `Alt` keeps the menu
  bar visible, the menus' letters go to the menu bar instead (section 3).
- **Inside an open menu**, every entry has its own unique letter. Arrow
  keys and Enter also work: `→` opens the submenu of the highlighted entry,
  and otherwise moves to the next menu along the bar; `←` closes a
  submenu, and in the menu itself moves to the previous menu.
- **While you are typing in a text object, keys type.** Only the commands
  related to typing still work: undo and redo (`Ctrl+Z`, `Ctrl+Y` or
  `Ctrl+Shift+Z`), the clipboard keys (`Ctrl+A`, `Ctrl+C`, `Ctrl+X`,
  `Ctrl+V`), which then act on the text's characters (section 7), the text
  scale (`Ctrl+Shift`+arrows) and the character map (`F2`). Any other
  command key ends typing first.
- **The arrow keys** move the selected objects by one pixel, at 1x and
  when zoomed in alike, with every tool that works on objects: Select, the
  shape tools, and Text while you are not typing. They never move the
  view; only `Shift`+arrows do that (below). In a mode that works inside
  an object, the arrow keys belong to that mode and never move the object
  itself (moving the object is the Select tool's job). While you are
  typing, they move the text cursor (section 7). **While Select pixels is
  active**, they move only the selected pixels (section 6), and when no
  pixels are selected they do nothing. **While the Pencil or Floodfill is
  active**, they move the pointer one slide pixel per press, at 1x and
  when zoomed in alike; when zoomed in, the view scrolls along when the
  pointer reaches an edge of the visible area. Drawing in place continues.
  It is Pixel Deck's own pointer that moves, and it stays on the slide.
  Where the system allows it (X11, Windows), the hidden system pointer is
  moved along with it; elsewhere (Wayland), the mouse takes over again
  from its own position as soon as it moves. Moving the pointer with the
  keys counts as moving the mouse: it shows the pointer and restarts the
  pointer's 5-second timer.
  **`;` is the left button and `'` is the right button**, exactly: holding
  the key down is the same as holding the button down. A tap draws a dot,
  holding `;` while pressing the arrow keys draws one stroke that is one
  undo step, and with Floodfill, it floods. `'` draws in the background
  color, as the right button does (section 6). `Shift` with the key draws
  a straight line from the end of the last stroke, and `Ctrl` picks up the
  color under the pointer, as with the mouse (keyboards that type `:` and
  `"` for these keys with `Shift` are understood). The repeats of a held
  key press nothing more, and releasing the key releases the button (the
  platform reports the release of these keys, as for `Space`, section 3).
  Select pixels keeps its own use of the arrow keys, which move the
  selected pixels.
  **`Shift`+arrows move the view** when zoomed in, by 32 canvas pixels per
  press (8 slide pixels at 4x), stopping at the slide's edges. This works
  with every tool and whatever is selected, so you can move the view
  without losing a selection, and moving the view does not end drawing in
  place. At 1x, these keys do nothing. While you are typing, they
  select characters instead (section 7).
  The view cannot be moved with the mouse.
- **The pointer** is drawn by Pixel Deck inside the canvas. It disappears
  while you are typing in a text object, after the mouse has been still
  for 5 seconds (no movement, button press, button release or notch of the
  wheel), and immediately when another slide is shown with `PgUp`, `PgDn`
  or the slide list. It reappears immediately, where it was, at the next
  mouse event. While the pointer is hidden, it is not drawn and hovers
  over nothing: there is no hover strobe on what a click would select, no
  highlighted part of a GIF's frame bar, and no hint about what it is
  over. A menu's highlighted row stays where it is, because it is also
  the keyboard's highlight, and the pointer moves it only by moving. The
  pointer is never hidden for being still while a mouse button is held (a
  drag that pauses keeps its pointer), or while the pointer itself is the
  current tool: when picking a color from the screen, and as help's
  pointer after `?`. This way you can flip through slides in the editor
  without things lighting up. The 5 seconds are measured on the program's
  clock: the program wakes up once to hide the pointer
  (`App.idle_pointer`, `POINTER_IDLE_MS`).
- **The pointer in present mode** is the laser dot, a fuzzy red dot
  centered on its hot spot (section 15), whatever tool is active. It
  shows when the mouse moves and is hidden again after the
  same 5 seconds without movement. It is hidden on entering present mode
  until the mouse moves, and changing slides does not hide it. While the
  laser dot is hidden, a click or a notch of the wheel does not show the
  laser dot. The laser dot shows again only when the mouse moves more
  than 1 slide pixel from where the laser dot was hidden. This rule
  applies over the canvas and over the bars. Present
  mode has no hover strobe, no other pointer and no crosshairs, because a
  click in present mode only advances or goes back. The laser dot is
  drawn over the key card (`?`) too. Screen: `present_pointer`.

## 5. Deck, slides and objects

A **deck** is an ordered list of slides. A **slide** has a title, a
background, a transition and a z-ordered list of objects.

A deck is saved as one `.pdeck` file: a zip archive that holds `deck.json`
(the format version, the slides, their objects and their styles) and an
`assets/` folder. The folder holds, each stored once, the original bytes
of every imported GIF and background image, each bitmap's pixels as a PNG,
and each edited GIF's frames as one PNG with the frames stacked vertically
(their times are in `deck.json`).
The file also holds the deck's recent and custom colors, which are the
second and third rows of the color chooser (section 8.1), as `#RRGGBB`
lists named `recent` and `custom` (`null` for an empty custom slot). These
lists are written only when they are not empty.
A GIF or bitmap records the background that the frame list shows its
frames on (`backdrop`: `black` or `white`, section 9.1). The value is
written only when it is not the checkerboard (`checker`), and a value the
program does not recognize is read as the checkerboard. A GIF or bitmap
whose canvas has grown records the exact position of its pixels (`pin`,
six numbers, section 5.5). The pin is written only when the object's
whole-number position and size do not already express it; a pin that is
not six numbers within range makes the deck damaged. A GIF or bitmap
records its Mirror settings (`mirror`, section 6) when Mirror is on or
when a mirror line has been dragged away from the middle. In `mirror`,
`across` and `down` are `true` for Horizontal and Vertical, and `x` and
`y` give a dragged line's position in half pixels from the picture's own
left or top edge. Each of these keys is written only when it is set, and
`mirror` is written only when at least one of them is set. A `mirror`
that is not a mapping, or a line position that is not a number within
range, makes the deck damaged. A distorted bitmap, GIF or photo records
its four corners (`quad`, eight numbers, section 5.5). The corners are
listed in the order top-left, top-right, bottom-right, bottom-left. Each
corner is an x and a y in normalized coordinates: fractions of the width
and height of the picture's box before rotation. `quad` is written only
when the picture is distorted. A `quad` that is not eight numbers within
range, or whose corners do not form a convex polygon in that order, makes
the deck damaged. A polygon rotated to
an angle that is not a quarter rotation records that angle (`angle`) and
the point it rotates about (`about`, two numbers, each a whole number or a
half, section 5.5); a pivot that is not two numbers within range makes the
deck damaged.
A photo records its colors (section 9) in one of two keys. `bits` holds
a bit depth from 1 to 16. `palette` holds `full` for every color, or
`auto` for the palette that the picture was drawn in. A photo writes
`palette` only for those two settings, and then writes no `bits`. A
group lists its members in drawing order (`members`). A bitmap's size in
pixels is not written, because its PNG gives the size.
An image background repeats its image across the slide. Its `x` and `y`
give the slide pixel at which one of the repeats has its top-left corner
(section 10, Tile as background). Each of the two keys is written only
when its value is not 0.
A background image also records the file it was chosen from (`file`),
relative to the deck's folder, so that the deck and its pictures can be
moved together. The file is recorded only when it is inside the deck's
folder, so a deck that is shared never reveals where else its pictures
came from. When a deck is read, a `file` that is an absolute path, a
network location (`//server/share`) or a path that goes up a level (`..`)
is ignored. The deck never needs that file to open, because it stores the
picture's original bytes.

A gradient background has one of two forms. The old form lists color
stops, each at a height (`stops`), with `bands`. The new form lists its
colors (`colors`), which are spaced evenly, with `bands`, the direction it
points in degrees (`angle`, 0 to 359, counterclockwise from pointing
right), `smooth`, which is written only when it is true, and `dither`,
which is written only when it is false. A deck written by this version keeps an old-form gradient as it
was saved, until the gradient is changed in the Gradient box. The
interior of a rectangle, circle or closed polygon may have a gradient of
the new form, in the style's `gradient` key with the same `colors`,
`bands`, `angle`, `smooth` and `dither`. The key is written only when the interior
has a gradient. The style's `fill` then holds the gradient's first color.

The format version is 6. Format 1 is the first public format, which
version 0.1.0 writes. Format 2 renamed three keys: a photo's `bits` of 17
(every color) and 18 (the palette that the picture was drawn in) became
`palette`, a group's `children` became `members`, and a background
image's `source` became `file`. Format 2 also stopped writing a bitmap's
`src_w` and `src_h`, which no version reads. Format 3 added the new form
of gradient: a gradient background's `colors`, `angle`, `smooth` and
`dither`, and a style's `gradient`. Format 4 added the QR code, an
object of the kind `qr`. Format 5 added a GIF's `start`, the click that
starts the GIF in present mode (section 9): a whole number, written only
when it is not 0. Format 5 also added a picture's `quad`, the four
corners of a distorted bitmap, GIF or photo (section 5.5), written only
when the picture is distorted. Format 6 added an image background's `x`
and `y`. A deck of format 1, 2, 3, 4 or 5 is upgraded as it is
read (`pdeck.UPGRADES`). A deck of format 2, 3, 4 or 5 needs no change. A
deck saved in format 2 does not open in version 0.1.0. A deck saved in
format 3 does not open in versions 0.1.0 and 0.2.0. A deck saved in
format 4 does not open in versions 0.3.0 and earlier. A deck saved in
format 5 does not open in versions 0.4.0 and earlier. A deck saved in
format 6 does not open in versions 0.12.0 and earlier.

The number increases whenever the file format changes, so that no
version of the program misreads a deck. Every deck that any version
saved still opens: each format change comes with a step in
`pdeck.UPGRADES` that upgrades the older format as it is read, and
`pdeck.OLDEST`, the oldest format read, is 1 and stays 1. The tests open
a deck saved by each release (`tests/formats/test_released.py`). A deck
older than `pdeck.OLDEST` would be refused, with a message saying that
the version of Pixel Deck it was made with can still open it. A deck
made by a newer Pixel Deck is refused, with a message saying so and
explaining how to update. The file names object
kinds as the program does: a still image is a `bitmap` and a GIF is a
`gif`.

**From version 1.0, the file format only grows.**

- A key, an object kind, a font, a pattern, a transition or a background
  kind can be added. None of them is renamed or removed, and none
  changes its type or its meaning.
- Everything that a font draws today is fixed. This includes a
  character that a font borrows from another font, and a capital that a
  font draws for a lowercase letter. A font can gain only a character
  that it draws as `?` today. A deck that shows `?` for that character
  then shows the character, and the width of that line can change.
- A new key is written only when it is set. A deck without the key is
  drawn exactly as it was drawn before the key existed.
- A key that an object kind writes but does not use never gains a
  meaning for that kind. A text object's style, for example, holds a
  `width` that the text object ignores.
- A limit on a value can rise and never falls.
- The format number increases with every addition. A program refuses a
  deck with a larger number and explains how to update.
- `pdeck.OLDEST` stays 1, as it is before 1.0.
- If a meaning must change, the change is a new key beside the old key,
  or a step in `pdeck.UPGRADES`.

The decks in `tests/formats/released/` test these rules: one deck saved
by each release, each opened and compared with the `deck.json` that the
current program writes for it.

**Reading never fails in any other way.** Whatever a file contains,
reading it produces either a deck or a message, never a crash, and at a
bounded cost: deck.json is at most 32 MB and all entries together at most
512 MB unpacked, and each entry is read only up to that limit, whatever
the zip claims. PNG data is decompressed only as far as its size
requires; a GIF frame is at most 16 megapixels, and all of its frames
decoded take at most 256 MB. A lone half of a character (a surrogate,
which Windows can send for an emoji) is repaired wherever text enters the
program, whether typed, pasted or read from a deck, so that a deck can
always be saved.

**Every object is within limits that the program can draw.** A deck that
holds an object outside these limits is damaged and is refused
(`pdeck._check`). The limits are far larger than any object the editor
makes:

- Numbers are finite. Positions and sizes stay within 32768 pixels in
  either direction.
- Every width and height is at least 1 pixel.
- A bitmap, a GIF or a photo is at most 2^24 pixels in area, and so is
  the exact box that its `pin` records.
- The bounding box of the four corners of a distorted picture, measured
  before any rotation, is at most 32768 pixels wide, 32768 pixels high
  and 2^24 pixels in area.
- A rectangle, a circle, a line, a polygon and a text object each cover at
  most 2^20 pixels, measured before any rotation. That is about 18 slides,
  and four times the area around the slide that an object can be moved in
  (section 5.7). These kinds of object are drawn pixel by pixel, so the
  time and the memory needed to draw them grow with their area.
- A text object holds at most 100,000 characters, and is at most 32768
  pixels wide and 32768 pixels high at its scale.
- A polygon has at least one corner and at most 100,000.
- An edited GIF with more than one frame has at least one frame time
  above 0. Its frames together are at most 2^26 pixels, which is the
  largest size of the PNG that holds the frames.
- No two objects of a deck have the same `id`.

**A deck that is saved can always be opened again.** Save applies these
limits before it replaces a file (`pdeck.check`). A deck that breaks a
limit is not written: the file on the disk keeps its bytes, the deck
keeps its unsaved mark, and a CANNOT SAVE box names the slide and the
kind of object and says what to change (section 11.5). Save also applies
the limits that reading applies to the entire deck: deck.json is at most
32 MB, and all entries together are at most 512 MB unpacked
(`pdeck.dumps`). Save counts the sizes as reading counts them. A deck
over either limit is not written, and a CANNOT SAVE box says that the
deck is too large and what to change. There is one
exception. The author can neither see nor change an `id`, so when two
objects have the same `id`, Save gives the second object a new id as one
undo step, writes the fault to the error log, and saves
(`pdeck.with_unique_ids`). The editor does not make an object outside
the limits in the first place. Pasting text that would make a text
object larger than the limit is refused with a CANNOT PASTE box, and
typing into a text object that is at the limit adds no more characters
(section 7).

Undo keeps the last 200 steps. A step is a change to the deck. While
Select pixels is active, a change to its selection is also a step
(section 6, Undo and redo with Select pixels).

**Undo and redo show the step.** Undo shows the slide that was shown
before the step, with the objects that were selected then. Redo shows the
slide that was shown after the step, with the objects that were selected
then. Redo does this only when another slide is shown. On the same slide,
redo keeps the current selection.

**A run of arrow presses is one step.** An arrow key that moves the
selection (section 4) joins the undo step of the previous press as long
as all of the following hold: it moves the same selection, on the same
slide, in the same direction; nothing else happened in between (no other
key, no click, no notch of the wheel, no undo or redo; moving the mouse
alone does not count); and no more than 1 second has passed since that
press. One second is longer than a keyboard's repeat delay (the wait
before a held key starts repeating, usually 0.25 to 0.66 s), so holding a
key down always makes one step. A change of direction or a longer pause
starts a new step. One `Ctrl+Z` undoes the entire run and one `Ctrl+Y`
redoes it. (`Session.commit_nudge`; the one-second limit is
`NUDGE_JOIN_MS`.) Pixels moved with the arrow keys in Select pixels are
already one step: they stay lifted until they are placed, and placing
them is the step.

**A new deck** (on first launch, or with File > New deck) has one empty
slide in the paper color of the current mode: black in Dark mode, white in
Light mode. A new deck and an opened deck start with the default style for
the next object (section 5.2). The drawing color is then the mode's ink,
which is white in Dark mode and black in Light mode. So a new deck draws
white on black in Dark mode and black on white in Light mode. A deck does
not store a mode: a white deck made in Light mode opens white in either
mode, and a slide in a file that specifies no background is black in either
mode.

### 5.1 Object kinds

| Kind | Made with | Stored as | When resized |
|---|---|---|---|
| Line | Line tool | Parameters | Re-rasterized: stays crisp |
| Rectangle | Rectangle tool | Parameters | Re-rasterized, at its angle if it is rotated |
| Circle | Circle tool (width and height are independent, so it also makes ellipses) | Parameters | Re-rasterized, at its angle if it is rotated |
| Polygon | Polygon tool (closed, or left open as a line of several segments) | Parameters | Re-rasterized |
| Text | Text tool | Parameters | Scaled (section 7): a Hard text object snaps to a whole-number X and Y scale or a whole fraction (1/2, 1/3, ...) unless Ctrl is held; a Soft text object accepts any scale |
| Bitmap | Pencil tool (a sketch), Import (a PNG or a one-frame GIF), a paste from another program (with few colors, or with transparency: section 9), Copy as bitmap, Select pixels | Its own pixels, in any colors, transparent where clear | Nearest neighbor: becomes blockier (or Linear, section 9). Scaled by whole multiples or whole fractions of its native size (section 9) |
| Photo | Import (a JPEG), or a picture with many colors that is imported or pasted (section 9) | The picture as it was imported (no larger than a slide) and its palette settings: bits (or `auto`, the palette it was drawn in), black and white, and dithering | Made smaller: averaged, then dithered at the displayed size. Made bigger: dithered at its native size, then enlarged by nearest neighbor in whole multiples. At `auto`, never averaged or dithered: each pixel is a color from its palette. Always Nearest with a palette; Linear only at `full`. Section 9 |
| GIF | Import, or a paste (an animated GIF) | The original file, played frame by frame; once edited, or once imported at a whole fraction of its size, its own frames and their times | Nearest neighbor (or Linear), by whole multiples or whole fractions of its native size |
| QR code | Tools > New QR code... (section 9.3) | Its text, its error correction level (`level`: `L`, `M`, `Q` or `H`) and its style's `ink` (the dark modules) and `fill` (the light modules and the quiet zone, or none for transparent) | Nearest neighbor, by whole multiples of one slide pixel per module. Rotates by quarter rotations only |
| Group | Edit > Group | Its members, each stored as its own kind | Each member keeps its position and its share of the group's box |

There is no anti-aliasing in any rasterization. Only pictures set to
Linear and Soft text objects blend their pixels (sections 7 and 9).

In the file, a bitmap's pixels are stored as a PNG among the deck's
assets, and so are a photo's.

A **sketch** is a bitmap made with the Pencil. The word describes where a
bitmap came from, as "an imported PNG" and "a paste" do; it is not a
separate kind. When a sketch is selected, the status readout reads
`BITMAP 131x11 SELECTED`, as for any other bitmap. Everything said about
bitmaps applies to a sketch.

### 5.2 Style

| Property | Values | Applies to |
|---|---|---|
| Ink color | Any color | Line, Rectangle, Circle, Polygon, Text |
| Interior color | Any color; a new shape has no interior (hollow) | Rectangle, Circle, closed Polygon |
| Dither fill | One of 16 two-color patterns (section 8.2) | Rectangle, Circle, closed Polygon |
| Interior gradient | Up to 9 colors, bands, angle, Dither, Smooth (section 8.2) | Rectangle, Circle, closed Polygon |
| Line width | 1 to 6 px | Line, Rectangle, Circle, Polygon |
| Dashes | Solid, dotted, dashed, long dash | Line, Rectangle, Circle, Polygon |
| Arrow ends | None, end, start, both | Line, Polygon |
| Alignment | Left, center, right (section 7) | Text |

The ink is a line's color, a shape's outline color, or a text object's
color. In the menus, the ink is the color in the Outline box (Object >
Outline...) for a rectangle, circle or closed polygon; in the Line box
for a line or an open polygon (the menu entry is named **Line...** when
every object it applies to is a line); and in the Text style box (Object
> Text style...) for a text object. A bitmap has no ink: its pixels keep
their own colors.

An open polygon is a line of several segments: it has no fill, so its
menus have no Interior entry, and its outline is named Line, as a line's
is. Every polygon can have arrow ends. An open polygon's ends are its
first and last points. A closed polygon starts and ends at the first
point clicked: End puts an arrowhead there pointing along the last side,
and Start puts an arrowhead there pointing back along the first side. A
thick outline stops short of an arrow tip, as a thick line does. A
rectangle or circle has no ends: arrow ends in its style (carried over
from a line) do not show on it, whether it is upright or rotated.

There is no "none" to choose: a color is removed by making it fully
transparent (alpha 0). A fully transparent color draws nothing and
catches no clicks, exactly like a missing fill, so a hollow shape and a
shape with a fill at alpha 0 look and behave the same. A new rectangle,
circle or polygon has no fill, and a deck saved with no fill or no
outline keeps it that way until it is changed. Nothing prevents a shape
from becoming entirely transparent; `Ctrl+A` and a selection box still
find it.

There are no rounded rectangles.

Arrowheads are solid triangles with no stray pixels. The tip is exactly
the line's end pixel; the arrowhead follows the line's angle as closely
as whole pixels allow, and a horizontal or vertical arrowhead is
symmetric about its line.

A new object takes the style of the last object styled, or a style chosen
for it in advance: with a drawing tool active and nothing selected, the
Object menu sets the style of the next object that tool makes (section
11.1). Selecting or resizing an object, or typing in a text object, does
not change the style of the next object. Undoing a style change also
restores the style that the next object had before that change, unless the
user has chosen another style since. Redo works the same way. Nothing
carries over into a new deck or an opened deck. The colors are the
exception. A new object takes the drawing colors, which change only when
the user chooses a color or undoes that choice (section 8.1). Changing a
shape's width or dashes therefore leaves the drawing colors as they are.

### 5.3 Order

Every object has a position in the slide's z-order. Raise (`]`), Lower
(`[`), Raise to top (`}`) and Lower to bottom (`{`) are available as
keys, in Object > Order, and in every object's right-click menu.

### 5.4 Selection

| Selected object | Shown as | Screens |
|---|---|---|
| Any one object, of any kind, with the Select tool | A twinkling outline on its outermost pixels (its box), which can be dragged to resize it (below), and a round rotation handle above the middle of the top side (below the bottom side when there is no room above). A rotated object's box rotates with it (below). A line has no box: its outline runs along the line, and its ends can be dragged. There are no corner handles. | `resize_circle`, `resize_gif`, `pick_outline_line`, `drag_text` |
| A polygon in point editing (`Enter`, a double-click, the `↵` mark, Edit **p**oints) | A handle on each of its points, as while it is being drawn, and no box: its points and sides can be dragged (below) with the Polygon tool. | |
| A bitmap, GIF or photo with Distort on (Object > Transform > **D**istort, section 5.5) | A corner handle on each of its four corners, drawn as a ring. A twinkling outline along the sides of the 4-sided polygon defined by the corner handles. Its rotation handle. The picture has no walls: its corner handles and sides can be dragged with the Select tool. | `distort` |
| Any one object, with any other tool active | Only its twinkling outline, which cannot be dragged. With Line, Rectangle, Circle or Polygon active, a press always starts a new shape, even on the selected object. The Pencil's walls and the Select pixels rectangle are separate (sections 6, 6.2). | |
| Several objects | Each object has its own twinkling outline. There is no rotation handle, and the outlines do not resize. | `select_several`, `context_several` |

- **Selected and editing.** An object is either selected or being
  edited. A selected object is worked on as a whole: it is moved,
  resized, rotated and restyled. An object is being edited while its
  contents are worked on in place. A text object is being edited while
  it is being typed. A bitmap is being edited while it is being drawn
  in. A GIF is being edited while its frames are being edited. A polygon
  is being edited while it is in point editing. `Esc` ends the editing,
  and the object stays selected. The status readout says `SELECTED` or
  `EDITING` (section 11.1).

- **What can be clicked is exactly what is drawn.** A handle, an outline,
  a line or any other mark is grabbed on its own drawn pixels and nowhere
  else, at every zoom. A handle is grabbed on its 3x3 white ring and its
  open center, and never on its black keyline.
- **The twinkling outline is dragged to resize**, without handles, by one
  rule for every box: a selected object's box with the Select tool, a
  sketch's walls under the Pencil (section 6), and the Select pixels
  rectangle (section 6). The Select pixels rectangle has a marching
  outline (below), and it is grabbed in the same way as a twinkling
  outline. The twinkling outline grabs the wall it lies on:
  dragging it moves that side while the opposite side stays in place. The
  corner pixel of the outline and the 2 pixels next to it along each side
  grab the corner, which moves both of its sides; on a side shorter than 7
  pixels the corners take fewer pixels, so the middle pixel of every side
  still grabs that side alone. Nothing inside the twinkling outline grabs
  a wall, so a drag inside always moves the object (or, under the Pencil,
  draws). These zones are measured in canvas pixels, the same units the
  twinkling outline is drawn in: zoomed in, the outline runs just inside
  the outer edge of the outermost pixels, and the rest of those pixels
  counts as inside. At the edge of the screen, the twinkling outline can
  still be grabbed. Over it, the pointer becomes a *grabber*, shaped like
  what a drag will grab and lying on the twinkling outline itself, both
  before and during the drag: over a wall, a solid bar 15 pixels long
  along the wall, centered on the pointer's position along it and kept on
  the wall; over a corner, the corner itself, with solid arms 9 pixels
  long along both of its walls. A wall or corner grabber is plain white
  with a black border, or plain black with a white border where most of
  what it lies on is light (a white outline, a pale picture), so that it
  always shows. The lightness underneath is read from the screen before
  any marks are drawn, so the grabber does not change as the outline
  twinkles. (A mirror line's grabber is white with a black border, like
  the rotation handle.) The grabber lies where the outline is, so it stays
  on the screen wherever the box is, including at the screen's edge or in
  its corner. A box smaller than 3 pixels in either direction has no
  inside: its twinkling outline does not grab, and dragging it moves the
  object. Zoomed in, the box has an inside and can be resized.
- **A wall dragged past the opposite wall keeps going.** The box then
  extends from the line of the opposite wall to the pixel the dragged wall
  has reached, and the object is mirrored, as if reflected in that line:
  left to right when a side wall is dragged past, top to bottom when the
  top or bottom wall is dragged past (a mirror plus a half rotation), and
  both ways when a corner is dragged past both walls (a half rotation).
  With `Shift`, a corner keeps its proportions on the far side too. A
  bitmap that keeps to whole multiples of its size goes from 1x on one
  side to 1x mirrored on the other, never through a sliver; a Hard text
  object does the same with its scales. A rectangle or circle is
  symmetric, so it looks no different mirrored; a polygon's points are
  mirrored.
- **An object's walls belong to its own box** (`editor/outline.py`).
  Upright, or rotated by quarters, that box is aligned with the screen.
  Rotated to any other angle, the box rotates with the object. The box's
  pixels are those whose centers lie inside it (`pixels/rotated_shape.py`:
  the pixels a rotated rectangle is drawn on), and the twinkling outline
  runs on the outermost of them, those with a side next to a pixel outside
  the box, just as an upright box's outline runs on its own outermost
  pixels. At 1x the outline is those pixels; zoomed in, it is the
  outermost canvas pixels of each of them, on the sides where the
  neighboring pixel is outside, so the outline steps as the pixels do,
  with one canvas pixel filling each step's inward corner so that the
  outline never breaks there. No pixel of the object is ever outside the
  box. Each pixel of the outline belongs to the nearest of the box's walls
  and grabs that wall; the corner pixel and the 2 pixels next to it along
  each wall grab the corner. The grabber lies on the outline, on the
  pixels of the wall being grabbed. Dragging a wall resizes the object
  along its own sides, by as far as the pointer moves along them, and the
  opposite wall stays where it is (to within half a pixel; exactly, for a
  polygon). Once the object is selected, it can be grabbed anywhere inside
  its rotated walls, and a click in a corner of the screen-aligned box
  around it goes to whatever lies there. The rotation handle stands off
  the middle of the box's own top wall (off its bottom wall when there is
  no room on the screen), and the hover strobe runs along the box's own
  walls. When several objects are selected, each is outlined this way. No
  group rotates its box: a group's box stays upright around its members.
- **What a click would grab is shown before the click.** With the Select
  tool, while the pointer hovers over a pixel that would grab an object
  that is not yet selected (by the rule below: a shape or line by its own
  pixels, a bitmap where it is not fully transparent, a playing GIF by a
  pixel of any of its frames), the outline of that object's box strobes
  (below; screen: `hover_strobe`), and the pointer becomes the move
  pointer (four arrows). Only the outline of the top object under the
  pointer strobes, because a click grabs that object. Once the object is
  grabbed, it shows a selected object's twinkling outline. So a thin line or a small sprite needs no
  hunting, and where objects overlap, it is clear which object a click
  will grab. Every tool whose click can grab another object does the
  same, while keeping its own pointer: **the Text tool** over a text
  object that is not selected, because a click there edits that text
  object (section 7) instead of creating a new text object; and **Flood
  fill and Select pixels** over another picture outside the box of the
  current picture, because a click there switches to that picture
  (section 6). While a text object is being typed in, the outline of an
  object that a click would grab also strobes. The text object being typed
  in is the exception: a click on it moves the cursor, so its outline does
  not strobe. Other tools show no hover strobe, because their
  click does something else: the shape tools always draw a new shape, and
  the Pencil draws in the current bitmap even over another object, growing
  the bitmap, so that a drawing can be traced over another.
- **The hover strobe.** Every outermost pixel of the box changes at
  once, cycling through four states, one step every 50 ms: white,
  unchanged (transparent), black, unchanged. One cycle takes 200 ms. The
  white and the black are 25% opaque (alpha 64 of 255), fainter than a
  twinkling outline's, which are 50% opaque, so that the hover strobe is
  less distracting. On a slide that is plain black or plain white, only one of
  the two colors shows, so the outline strobes once per cycle. The
  outline of a line strobes the same way, and so does the outline of an
  object rotated to an angle that is not a multiple of 90 degrees. The hover strobe works the
  same way with `--marching-ants`. It looks nothing like a selection's
  outline, which changes pixel by pixel, so the two can be told apart at
  a glance (`marks.strobe`).
- **A polygon's points and sides, and a line's ends.** A line has no box
  to resize it: when a line is selected, its twinkling outline runs along
  it, from the center of one end pixel to the center of the other, and its
  ends can be dragged. A polygon's points and sides are one level in, as a
  text object's characters are (section 6, Levels). `Enter`, a
  double-click with the Select tool, the polygon's `↵` mark, or Object >
  Edit **p**oints opens it for point editing: the Polygon tool becomes the
  active tool, a ring marks each point, and the polygon's box is hidden.
  `Esc` returns to the polygon, selected, with the Select tool. A click
  anywhere except on a point or side ends point editing and does what a
  Polygon tool click does, starting a new polygon (a click on a point or
  side without moving the mouse does nothing). A rotated polygon's points
  move where they are drawn, and the point it rotates about stays fixed,
  so the other points stay exactly where they are. With the pointer on a
  point's handle, `Del` or `Backspace` removes that point as
  one undo step, and the two sides that met there are joined into one
  side; a closed polygon keeps at least three points and an open polygon
  at least two, and a side cannot be removed. With the pointer on a side,
  `+` (or `=`) adds a point on that side, on the side's pixel nearest the
  pointer, so the polygon looks exactly as it did and the pointer is on
  the new point, ready to drag or remove it; this is one undo step. A
  point is grabbed by its handle. A line's end is grabbed by its own
  pixel and the two pixels next to it along the line.
  A polygon's side is grabbed by the rest of its outline: on the outline
  itself, across the full width of a thick outline ((width - 1) / 2 on
  either side of its center line), and never off it; to aim more
  precisely, zoom in. A point takes priority over a side, and the nearer
  of two points or sides takes priority over the other. Dragging a point
  moves that point alone, and the tag by the pointer shows where it is
  (`293,50`). Dragging a side moves it with the pointer in any direction,
  both of its points moving together and every other point staying in
  place, and the tag shows how far it has moved (`+4,-2`); `Shift`
  constrains the drag to one axis, as it does for a move. A line is
  grabbed by its two ends only; grabbing it anywhere else moves it, as
  with every object. Each drag is one undo step. Over a side or a line's
  end, the pointer is a grabber (below): the grabbed pixels are highlighted,
  black on a light outline and white on a dark one (judged by the object's
  outline color, not by what is on the screen, so a dashed outline makes
  no difference), with the opposite color around them; for a side, up to
  15 pixels are highlighted, centered under the pointer. A polygon in
  point editing has no walls, so a point or side on the edge of its box is
  grabbed like any other point or side.
- **Shift+click** adds an object to the selection or removes it from the
  selection. On the twinkling outline of the selected object, it starts a
  resize instead.
- **Dragging on an empty part of the slide** with the Select tool draws a
  selection box with the same twinkling outline. It selects the objects it
  fully encloses, not those it only touches, and the tag by the pointer
  counts them (`3 OBJECTS`). Screen: `select_box`.
- **The selection stays with its slide.** Showing another slide (`PgDn`,
  `PgUp`, the slide list) deselects the objects, and showing their slide
  again selects them again. A bitmap that the Pencil was drawing in is
  drawn in again, so that you can go to another slide, sample a color
  there with `Ctrl`+click, and come back to keep drawing. Selecting
  something on the other slide, or drawing a new sketch there, gives up
  the earlier selection. Pixels selected with Select pixels are not
  selected again.
- Several selected objects can be moved, ordered, styled, rotated,
  grouped, copied and deleted together, but not resized. While they are
  being moved, the tag shows the position of the box around all of them.
- Their right-click menu (heading `3 OBJECTS`) offers every entry that
  applies to at least one of them, and applies it to the objects it fits.
  Entries that need exactly one object (Edit text) are left out.
- Every kind of object is grabbed by its own pixels, lines included,
  whether selected or not (the pixels are the grid: to aim more precisely,
  zoom in). A bitmap or GIF that is not selected is grabbed only where it
  is not fully transparent, so a sketch does not intercept clicks,
  right-clicks and selection boxes meant for what shows through it. A
  playing GIF is grabbed by a pixel of any of its frames, not only the
  frame showing, so clicking it does not depend on timing. Once an object
  is selected, it can be grabbed anywhere inside its box, so it stays easy
  to move, but no farther out: outside the box, a click goes to whichever
  object has pixels there, even one pixel away (a selected line has no
  box: only its own pixels count). Inside its box, the selected object
  receives every click and drag, even on a pixel where an object beneath
  it shows. (If the object could also be grabbed around its box, it would
  intercept clicks meant for objects beside or beneath it: with a text
  object selected, a copy of it a few pixels away, such as its drop
  shadow, could not be reached without deselecting first. The parts of the
  shadow that extend beyond the box can be clicked, and zooming in makes
  them easy to hit.)

A twinkling outline is noise: each of its pixels is white (25% of the
time), black (25%) or unchanged, showing what is beneath it (50%), chosen
at random again every 100 ms for each pixel independently. The white and
the black are themselves semi-transparent: each is blended halfway into
the pixel beneath it, so over a color the outline shows a lighter and a
darker shade of that color; over black only its white shows, as gray, and
over white only its black shows. The random choice is computed from the
pixel and the time, so every repaint within those 100 ms shows the same
noise, and moving the pointer does not make it twinkle faster.
Because it has no regular rhythm, it makes no crawling stripes over a
dotted or dashed outline, and what is beneath it shows through all of it:
unchanged in the transparent half, halfway in the rest.

Selected pixels have a marching outline instead (section 6, Select
pixels). A marching outline is noise in the same semi-transparent white
and black as the twinkling outline, and in the same proportions, but its
pattern does not change. The pattern moves along the outline, one canvas
pixel every 100 ms. It moves clockwise around the selected pixels, and
therefore counterclockwise around a hole in the selection. Every 4 pixels
of the pattern hold one white pixel, one black pixel and two unchanged
pixels, in an order chosen at random. Any 7 pixels in a row therefore hold
both white and black, and no part of the outline is ever blank. The
pattern never repeats. Because the pattern is random along the outline, it
makes no crawling stripes over a dotted or dashed outline either. A
selected object twinkles and selected pixels march, so the two outlines
can be told apart at a glance, even where they lie on the same canvas
pixels. On those pixels, only the marching outline is drawn: it replaces
the twinkling outline and is never blended with it. As with the twinkling
outline, only the white shows over black, and only the black shows over
white. A white pixel of the pattern therefore disappears when it moves
from a dark color onto a light color, and a black pixel appears near it.

When started with `--marching-ants`, the program draws marching ants
instead wherever this specification says twinkling outline or marching
outline: a repeating pattern of two white and two black pixels that moves
along the line. It moves one step every 100 ms. Every pixel is fully
drawn, so the ants look the same whatever lies beneath them. One routine
(`marks.ants`) draws every box's twinkling outline. One routine
(`marks.march`) draws every marching outline. The rotation handle is a 3x3
white ring in a black keyline with its corners rounded off; its center
pixel stays open, so the slide always shows through the center. (The
same ring, square, marks a polygon's corners while the polygon is being
drawn.)

A filled shape is never filled outside its drawn outline.

While an object is being drawn or resized, a small tag by the pointer
shows its size (`44x96`); while it is being moved, the tag shows its
position (`88,114`); while it is being rotated, the tag shows its angle
relative to its unrotated orientation (`ROTATE 30`). For a text object,
picture, rectangle, circle or polygon, that is the angle the object
stores (a rectangle, circle or polygon at a quarter rotation no longer
stores an angle); for a line, it is the direction the line points from its
start to its end, with 0 to the right and 90 down; for a group, which
stores no angle, it is how far the current drag has rotated the group.
The tag sits just beyond the corner being dragged.

There is no snap-to-grid. The pixels are the grid.

**`Shift` constrains** what the mouse is doing, for as long as it is held:

| Doing | `Shift` gives |
|---|---|
| Dragging a rectangle or circle | A square, or a true circle |
| Dragging a line, placing a polygon's next point | The nearest of the eight directions: horizontal, vertical or a clean diagonal |
| Moving a selection | Movement along one axis only, the axis it has moved farther along |
| Dragging a corner (the twinkling outline near it) | The same proportions, as closely as whole pixels allow |
| Rotating | The angle in 15-degree steps relative to the unrotated orientation (as the tag shows it), so 0 is as easy to return to as any other step |

To constrain a move to one axis, press `Shift` after the drag has begun,
because `Shift` at the click adds to the selection.

### 5.5 Rotating and mirroring

- **Object > Transform** rotates and mirrors the selection: Rotate
  **r**ight (`Ctrl+R`) and Rotate **l**eft (`Ctrl+L`) by a quarter
  rotation, Rotate **1**80 degrees, Flip **h**orizontal and Flip
  **v**ertical. Each object rotates about its own center. The submenu
  also holds the **D**istort function, which stretches a picture to fit a
  4-sided polygon (below).
- **A quarter rotation is exact.** The object's box becomes exactly as
  wide as it was high and as high as it was wide, and every pixel of a
  picture or a text object lands on a pixel. A quarter rotation maps the
  pixel grid onto itself only about a point whose two coordinates are
  both whole numbers or both halves. The center of a box whose width plus
  height is even is such a point. The center of a box whose width plus
  height is odd is not: one of its coordinates is a whole number and the
  other is a half. Such a box rotates about a point half a pixel from its
  center instead. Two points with whole-number coordinates lie beside the
  center, and the box rotates about the point whose coordinates add up to
  an even number (`quarter_pivot`). A box and its three quarter rotations
  share that point. Rotate right followed by Rotate left therefore
  returns the object exactly, and so do four rotations in one direction,
  whether or not anything else was done in between. A group rotates about the point chosen for the group's own
  box, so its members keep their positions relative to each other. Rotate
  180 degrees leaves the box where it is.
- **An object at any other angle** rotates about the center of its
  bounding box. Flip horizontal, Flip vertical and Rotate 180 degrees
  leave the bounding box where it is, and a quarter rotation leaves the
  center of the bounding box where it is.
- **Dragging the round handle** above a single selected object rotates it
  to any whole number of degrees; with `Shift`, to a multiple of 15
  degrees relative to its unrotated orientation (the angle the tag shows,
  section 5.4).
- Lines rotate their points. A polygon rotated by quarters rotates its
  points; rotated to any other angle, it keeps its points and records the
  angle and the point it rotates about (its `about`, each coordinate a
  whole number or a half). It is drawn with each point rotated about that
  point, crisp at any angle, and it keeps its own box, which its walls
  resize, as a rotated rectangle's walls do. When the polygon is rotated
  about another point (a group's center), the point it rotates about
  moves with it, and the polygon is moved by whole pixels. When it is
  back at a quarter rotation, its points are rotated permanently and it is
  upright again, with no angle. Rectangles and circles remain rectangles
  and circles at any angle: for quarter rotations the box is rotated
  exactly (above), and at any other angle the shape records the angle, in whole
  degrees about the center of its box, and is drawn crisply as the outline
  of that rotated box, with its style. It still resizes, restyles and
  reads as a rectangle or circle (`RECT 64x44` is its own size, however it
  is rotated); its twinkling outline rotates with it, and its walls resize
  it along its own sides (section 5.4), as every rotated object's walls
  do. Back at a quarter rotation, it is upright again.
  Text objects, bitmaps, GIFs and photos keep their pixels and record the
  angle and whether they are mirrored. Quarter rotations and mirroring
  move their pixels exactly. At any other angle, a Hard text object is
  drawn with RotSprite and a Soft text object is blended (section 7), and
  a picture is sampled once (see the next point).
- **A stretched and rotated picture is sampled once**
  (`pixels/transform.py`): each pixel of the rotated picture is mapped
  directly back to the picture's own pixels, undoing the rotation, the
  mirroring and the stretch in one step.
  - With Nearest, it takes the picture's pixel under the new pixel's
    center. No color is invented and the edge is crisp. At the native
    size, or a whole multiple of it, the result is pixel for pixel what
    resizing and then rotating would give.
  - With Linear, when no side is shown smaller than its native size, it
    is blended between the four nearest pixel centers (bilinear), as an
    upright picture is when enlarged.
  - With Linear, when a side is shown smaller, it is the average of what
    the new pixel covers, as an upright picture is when reduced: sampled
    at a grid of points over the pixel, from 3 by 3 up to 8 by 8 depending
    on how much smaller the picture is shown, so that no pixel of the
    picture is skipped. (Shown at less than a quarter of its size, it is
    first averaged down by a whole number, exactly.)
  - With Linear, the outer edge is one pixel soft: an edge pixel is as
    transparent as the fraction of it that lies outside the picture. The
    picture's box stays the same.
  - A photo's palette is applied after this (section 9).

  (Resizing a picture first and then rotating the result by its nearest
  pixel would lose Linear in the rotation, and with Nearest a stretched
  picture would often show a neighbor of the correct pixel: at 1.5 times
  its size, three pixels in ten; at half size, three in four. Measured
  against a photograph four times as detailed as the stored picture, over
  four angles: with Linear, a picture that is only rotated comes 3.7 dB
  closer to the true picture, at half size 11 dB closer, and at 0.3 of its
  size 17 dB closer; with Nearest, at sizes that are not whole multiples,
  1.5 to 4 dB closer. Rotating a full slide takes 8 ms with Nearest, where
  resizing first takes 23 ms, and 51 ms with Linear. Two alternatives
  were measured and rejected: averaging down first and then blending, as
  texture maps do, was 3 to 10 dB worse when reducing; bicubic blending
  was less than 1 dB better for four times the work.)
- A picture (a bitmap, GIF or photo), stretched or rotated, looks the
  same wherever it is placed: it is resampled and rotated once, as if it
  stood at the slide's top-left corner, and then moved into place, so
  dragging it costs nothing per step (`doc/objects/base.py`,
  `raster_of`). (Recomputing it at its actual position would cost 48 ms
  per step for a rotated full-slide picture, and at multiples of 45
  degrees a few of its pixels would come out differently from one
  position to another.)
- Consecutive rotations of the same selection are computed from the
  objects as they were before the first rotation, so four quarter
  rotations, or right followed by left, restore exactly what was there.
- **A picture's walls and the position of its pixels are separate.** Its
  walls are its canvas, the window onto its pixels; the position of its
  pixels is independent of the walls. A canvas that grows or shrinks (a
  stroke or pixels placed past its edge, a wall dragged, section 6) never
  moves a pixel it already had, on the slide or in the view it is drawn
  in, at any stretch, mirroring or angle. A picture that has never grown
  is positioned by its box before rotation (`x`, `y`, `w`, `h`), and it
  rotates about the center of that box. A grown picture keeps the exact
  position of its pixels, as fractions where necessary (its *pin*: the
  box before rotation and the point it rotates about, which the walls no
  longer determine, `doc/objects/rotatable.py`), while its whole-number
  position and size stay as close as possible, for its handles and its
  readout. Moved, rotated or mirrored, it keeps its pin; resized, or reset
  with Untransform, it is positioned by whole numbers again. In the file,
  the pin is the picture's `pin`: six numbers, each a whole number, a
  decimal or a fraction such as `"37/12"` (section 5).
  - The position of a pixel's center is always computed exactly, never
    rounded: resizing with Nearest takes the source pixel under the new
    pixel's center (a center exactly on the line between two pixels takes
    the second pixel), Linear's weights are exact fractions, and the
    cosine and sine of 30, 45, 60 degrees and so on are exactly one half,
    or exactly equal to each other. So a pixel lands the same way however
    far the canvas has grown.
- **Distort** (Object > Transform > **D**istort, and the Transform
  submenu of the right-click menu of a bitmap, GIF or photo) gives a
  picture four corner handles. Each corner handle can be dragged to a new
  position. The Distort function needs exactly one selected bitmap, GIF
  or photo. Text objects and shapes cannot be distorted. Object > Fuse
  into bitmap converts them to a bitmap first.
  - **The picture is stretched to fit the 4-sided polygon defined by the
    corner handles.** The mapping is a perspective transformation
    (`pixels/distort.py`). Each corner of the picture maps to its own
    corner of the polygon, and straight lines remain straight. A picture
    can therefore be shown in perspective.
  - **The polygon is always convex.** Its corners keep the order of the
    picture's own corners. No interior angle reaches 180 degrees, and no
    two sides intersect. The triangle formed by a corner and its two
    adjacent corners has an area of at least 0.25 square pixels. If a
    drag would violate this rule, the polygon keeps its last valid
    shape until the pointer returns to a valid position.
  - **While Distort is on**, the Select tool is active. Each corner has a
    corner handle, drawn as a ring, as on a polygon's points (section
    5.4). The twinkling outline follows the sides of the polygon. The
    picture has no walls and no `↵` mark. The picture keeps its rotation
    handle in its usual position, so that the angle and the corners can
    be adjusted together. When the status readout shows, it says
    `DISTORT`.
    - Dragging a corner handle moves that corner alone. The tag by the
      pointer shows the corner's position (`176,90`).
    - Dragging a side moves both of its corners together. The tag shows
      the distance moved (`+4,-2`). `Shift` constrains the drag to one
      axis. A side is grabbed on the twinkling outline outside the corner
      handles.
    - Over a side, the pointer is a grabber, as on a polygon's
      sides. The grabbed pixels are white with a
      black border.
    - A drag anywhere else inside the picture moves the entire picture.
      A drag of the rotation handle rotates the picture (above). Distort
      stays on, and the corner handles move with the picture.
    - A corner or a side stops half a slide away from the slide, as a
      wall does (section 5.7).
    - Each drag is one undo step. A picture whose corner handles are
      back at the corners of its bounding box is no longer distorted.
    - The hint line says `Esc:done ?:help`. The hint line does not list
      the drags, because the corner handles show them. `?` on the
      picture opens the help topic for Distort.
  - **Distort ends** with `Esc`. The picture stays selected with the
    Select tool. Distort also ends when another object is selected, when
    the picture is deselected, when another tool is chosen, and in the
    50% view. The picture stays distorted. Distort is an editor mode and
    is not stored in the deck. Choosing Distort again shows the corner
    handles at their current positions.
  - **The corners are stored in normalized coordinates.** Each corner is
    a fraction of the width and height of the picture's box before
    rotation (the picture's `quad`, section 5). The perspective
    transformation is applied first. The box is then scaled, mirrored and
    rotated as usual. Moving, resizing, rotating and mirroring a
    distorted picture therefore change the box and leave the `quad`
    unchanged. A quarter rotation or a mirroring moves the pixels of the
    distorted picture exactly and changes none of them, as for any
    picture (`PlacedImage.distorted_image`). Rotate right followed by
    Rotate left restores the picture exactly.
  - **A distorted picture's walls are the bounding box of its four
    corners**, measured in the picture's own orientation. The walls
    therefore rotate with the picture, as every object's walls do. The
    status readout and the tag give the size of this bounding box (`GIF
    64x50`). Dragging a wall scales the picture, and the opposite wall
    stays in place. A distorted picture is not limited to whole
    multiples of its native size, so it resizes freely, without `Ctrl`
    and without `INTEGER SCALING MODE` (section 9). The width and height
    of the picture's own box are whole numbers, so a dragged wall can
    stop one pixel away from the pointer.
  - **A distorted picture is rasterized in one resampling pass**, as a
    stretched and rotated picture is (above). Each slide pixel inside
    the polygon is mapped directly back to the picture's source pixels.
    - Nearest uses nearest-neighbor interpolation. Each slide pixel takes
      the color of the source pixel under its center. No new color is
      produced, and the edge is not antialiased. The slide pixels whose
      centers lie inside the polygon are drawn.
    - Linear chooses its filter for each row of slide pixels, because
      the scale of a distorted picture varies across the picture. A row
      that shows the picture at its native size or larger uses bilinear
      interpolation. A row that shows the picture smaller is
      supersampled on a grid of 3 by 3 to 8 by 8 points for each slide
      pixel. A row that shows the picture at less than a quarter of its
      native size samples a copy of the picture that was first
      downsampled by a factor of 2, 4, 8 and so on.
    - With Linear, the outer edge is antialiased over a width of one
      pixel, as a rotated picture's edge is.
    - A photo's palette is applied after resampling (section 9).
    - Rasterizing a full-slide picture takes about 5 ms with Nearest and
      about 60 ms with Linear, at each step of a drag. Moving a distorted
      picture requires no resampling, as for any picture.
  - **Drawing in a distorted bitmap** shows the bitmap upright at its
    native size, with `EDITING 1:1` (section 6). The bitmap is distorted
    again when drawing ends. When a stroke or a dragged wall changes the
    bitmap's canvas, the `quad` is recalculated for the new canvas, so
    that every existing pixel keeps its position on the slide
    (`rotatable.regrown_quad`). There is one exception. A perspective
    transformation has a vanishing line, where the picture's parallel
    lines converge. A canvas that reaches or crosses the vanishing line
    cannot be mapped. In that case the `quad` is unchanged, and the
    picture is stretched to fit the same polygon. The same rules apply
    to a GIF's frames, which are edited upright (section 9.1).
  - **Untransform** removes the distortion (below).
  Screens: `distort`, `menu_object_transform`.
- **Untransform** (Object > **U**ntransform, just below Transform, and in
  every object's right-click menu) resets the selected objects to their
  original size and rotation (`Obj.original`). A bitmap, GIF or photo
  returns to its native size, upright, unmirrored and no longer
  distorted (Distort, above), on whole pixels,
  exactly where it appears while it is being drawn in (Editing 1:1,
  section 6). That position depends on where its pixels are, not on its
  walls, so it is the same however much its canvas has grown. What was
  drawn in the picture, and its canvas, stay as they are. A text object
  returns to its plain form: 1x horizontally and vertically, upright and
  unmirrored, about its center (the same place where it is shown upright,
  at 1x, while it is being typed in). A rectangle, circle or polygon is
  rotated upright about its center (a polygon about the point it rotates
  about) and keeps its size. A line stores no rotation of its own, since
  its slant is how it was drawn, so it stays as it is; a group
  untransforms each member. The menu entry is gray when nothing selected
  would change.

### 5.6 Groups

- **Edit > Group** (`Ctrl+G`) combines the selected objects into one
  group, placed in the z-order where the topmost of them was. When a
  single group is selected, the entry reads **Ungroup** and splits the
  group apart again.
- A group is selected, moved, resized, rotated, ordered and styled as one
  object. A style value is applied to each member that has that property.
- The slide's title is never part of a group, because it names the slide.
  When the title is stacked between the selected objects, the title moves
  just above the new group, so that the title stays above the objects that
  were below it.
- A GIF in a group plays as it does on its own.

### 5.7 Around the slide

An object may be partly or entirely off the slide: for example, a picture
that enters from the side over several slides starts out there. Whatever
is off the slide is never presented or exported. The following rules
keep such objects from being lost: without them, an object nudged
entirely off the slide could be neither seen nor clicked, and only Select
all would reach it.

- **The limit: half a slide beyond each edge.** No object's box may be
  placed more than 160 pixels beyond the slide's left or right edge, or
  90 pixels beyond its top or bottom edge. So everything lies within a
  640x360 area with the slide at its center (`surface.AROUND`). A drag,
  the arrow keys, a paste, Duplicate and a dragged wall all stop at the
  limit (`geom.limited`); several objects moved together stop together,
  as soon as the first of them reaches the limit, and keep their
  positions relative to each other. An object that already extends
  farther (because a rotation or typed text pushed it there, or because it
  is larger than the area) is left where it is, but it can only be moved
  or stretched back, never farther out. A deck is brought within the
  limit when it opens: an object lying entirely beyond the area is moved
  back to the area's edge. This changes the appearance of no slide and is
  not a change that needs saving.
- **The edge shadow of an object entirely off the slide.** At 1x and
  zoomed in, an object whose box has no pixel on the slide shows as a
  line on the screen's edge on the object's side, one pixel thick and as
  long as the object is in that direction: on the left or right edge it
  spans the object's height, and on the top or bottom edge its width. The
  line is never shorter than 4 pixels, and for an object beyond a corner
  it is 4 pixels long on both edges. It blinks twice and then
  disappears. Each blink is white for 500 ms and then black for 500 ms, so
  the edge shadow shows on any slide. On a black slide, it is a white line
  that appears and disappears. The blinks start when the slide is shown:
  when the user goes to the slide, opens the deck or returns from
  presenting. The blinks also start again when an object moves entirely
  off the slide, and then every edge shadow of the slide blinks. An undo
  or a redo is not a visit to the slide. Steady blinking would pull the
  user's eye to the edge of the screen, so the edge shadow stays only
  long enough to be noticed. Zoomed in, it is on the screen's edge in the
  object's direction, where the view shows the object to be. It is only
  an indicator: clicking it grabs nothing. A hidden title has no edge
  shadow. It never appears while presenting, in the preview (`Space` held
  down) or in an export. Screen: `edge_shadow`.
- **The 50% view** shows the entire area on one screen: the slide at
  half size in the center, framed by a line just outside it, on the bar
  color (section 2), with everything around it. The readout says `50%`.
  Screen: `half_view`.
- **Entering and leaving it takes two wheel notches after a pause.** The
  wheel never switches to it by accident. A wheel roll that arrives at 1x
  stops there: further notches do nothing until the wheel has been still
  for 0.4 s. After that, one notch out only shows `Wheel again:whole area`
  on the hint line, and a second notch within 1.5 s switches to the 50%
  view. Returning works the same way: the hint line shows `Wheel
  again:normal size`, a second notch in returns to 1x, and that roll stops
  at 1x instead of continuing to 2x. `Esc` also returns to 1x (once
  nothing is selected in the 50% view). None of this happens in the middle
  of a drag. Screen: `wheel_again`. From the keyboard it takes one press:
  `Ctrl`+`-` at 1x switches to the 50% view, and `Ctrl`+`+` or `Ctrl`+`0`
  returns to 1x (section 4).
- **How it is reduced.** Each screen pixel stands for four slide pixels:
  the pixel at an even column and row, and its neighbors to the right,
  below, and diagonally. For each object separately, the most opaque of
  its four pixels is shown (the first of them when they tie), and the
  objects are then drawn in stacking order (`pixels/half.py`). Nothing is
  blended here. So wherever an object has a pixel, its half-size drawing
  has a pixel there too: a one-pixel line never disappears, nor does a
  thin object lying over another; and inside a filled area one pixel of
  four shows, so a two-color dither shows as one of its two colors.
  (Averaging the four would make a thin line faint and blended, and
  taking whichever pixel comes first would make it disappear.)
- **It is for arranging.** In the 50% view the Select tool is active,
  whatever tool was active before: click, `Shift`+click and a dragged box
  select; a drag and the arrow keys move (the mouse moves two slide pixels
  per screen pixel, the keys one slide pixel per press); and Delete, the
  clipboard, Duplicate, the order keys, Group, undo and redo, switching
  slides and the menus work as they do at 1x. An object can be clicked by
  any of the four slide pixels under the pointer. A selected object shows
  its outline and no handles: nothing can be resized or rotated there, and
  there is no `↵` mark. Hovering over an object shows the hover strobe on
  what a click would grab (section 5.4), and the readout says what the
  object is and where it is (`POLYGON 49x46 AT 340,35`), as it does when
  one object is selected. The hint line says `Drag:move
  Wheel:normal size  ?:help`. No objects are outlined or labeled in any
  other way (since nothing disappears, such marks would be clutter).
  Screen: `half_view_drag`.
- **Everything else is done at 1x.** A tool's key, `Enter`, a
  double-click on an object, and any command that edits in place (Edit
  text, Edit frames, the frame actions, the drawing aids) first return to
  1x and are carried out there. Holding `Space` previews the slide at
  normal size.
- **Looking changes nothing.** Switching to the 50% view ends nothing:
  the tool, the selected objects, pixels selected in a picture, lifted
  pixels, a text object being typed in with its cursor, and a GIF frame
  being edited are set aside as they are, and they are restored exactly
  when the view returns to 1x, with the undo steps unchanged. A key that
  has no function in the 50% view does nothing there. While a text object
  is being typed in, any key returns to the text object and is typed.
  (Switching to the 50% view by accident must cost nothing.)
- **Acting in the 50% view ends editing in place, and editing resumes
  afterward.** The first mouse press, arranging key or menu command in
  the 50% view is carried out with the Select tool, so editing in place
  ends first, just as a click elsewhere at 1x ends it: lifted pixels are
  placed, the typed text is kept, and the picture that was being drawn in
  stays selected. Back at 1x, the previous tool becomes active again if
  it still can be (Floodfill and Select pixels need a selected bitmap).
  If the picture that was being drawn in, or the text object that was
  being typed in, is still the only selected object, editing resumes: the
  text object with its cursor where it was, a GIF on its frame, and the
  picture with the pixels that were selected in it, moved along with the
  picture if the picture was moved in the 50% view (and deselected if the
  picture was changed in any other way). Choosing another tool in the 50%
  view returns to 1x with that tool instead (editor/halfview.py:
  `engage`, `resume_editing`).
- **Objects that would be missed are marked.** In the 50% view, an object
  that cannot be seen there has a dotted box around it, white and black
  and not moving, one pixel outside its box and never smaller than 7x7
  screen pixels; a click inside the mark grabs the object, which has no
  visible pixel to click. An object that is at least partly on the slide
  gets the mark if none of its pixels shows: for example, an object with
  nothing drawn in it, a 5% tint, or gray on the same gray (a pixel shows
  if the object changes what is beneath it by 48 or more, with the red,
  green and blue differences added up). An object entirely off the slide
  also gets the mark when fewer than 9 of its pixels show, such as a
  single pixel. On the slide, one visible pixel is enough. The stars of a
  night sky are single pixels. A mark around each star would be
  clutter. The slide's title gets no mark while it has no text. Add slide
  gives each new slide an empty title. The slide's right-click menu sets
  the title. The empty title is therefore never lost. Screen:
  `half_view_faint`.

## 6. Tools

| Tool | Key | Behavior | Screens |
|---|---|---|---|
| Select objects | `S` | Click to select an object, and drag to move it. To resize the selection, drag the twinkling outline of its box: drag the outline of a side to move that side, or the outline nearest a corner to move that corner (section 5.4). Drag the round handle to rotate (section 5.5). Double-click a text object to type in it (section 7), and click a third time to select all of its text. Double-click a GIF to edit its frames (section 9.1), a bitmap to draw in it with the Pencil (below), or a polygon to edit its points (section 5.4). `Enter` does what a double-click does. | `resize_circle`, `resize_gif`, `drag_text` |
| Select pixels | `Q` `O` `B` `U` `A` | Selects pixels rather than objects, in one of five shapes (below), within the current picture: the selected bitmap, or the frame of the GIF being edited, both handled the same way (below). It is gray unless a bitmap, GIF or photo is selected, as Floodfill is. A marching outline stays around the selected pixels; a rectangle's outline can be dragged to resize it (below). `V` inverts the selection, `C` fills the selected pixels with one color, `Ctrl+C` copies them (the picture's own pixels) as one bitmap that is transparent wherever no pixel was selected, and `Del` and `Ctrl+X` clear them (below). A drag that starts inside the selection moves its pixels (below). `Esc` deselects them. | `pick_fill_pixels`, `marquee_lifted`, `pixels_lasso`, `pixels_by_color`, `pixels_by_color_zoomed` |
| Line | `L` | Drag from one end to the other. | |
| Rectangle | `R` | Drag from one corner to the opposite corner. | `drag_rectangle` |
| Circle | `I` | Drag from one corner of its bounding box to the opposite corner. | |
| Polygon | `G` | Click to place each point; the next side follows the mouse and is drawn like the sides already placed. `Enter` closes the polygon, and so does a click on the first point's handle or a double-click, which adds no point. While the pointer is on the first point's handle, the display shows that a click will close the polygon: the side being placed runs to the first point instead of to the pointer, so the polygon is drawn closed, and the hint line starts with `Click:close`. `Shift+Enter` finishes the polygon open, as a line of several segments with no fill. A tool key, `PgDn`, `PgUp`, a right-click, New deck, Open and Quit also finish a polygon of two points or more as an open polygon. Each of them then does what it always does. A polygon with a single point is discarded. `Ctrl+S` saves the deck without the unfinished polygon. The polygon stays unfinished, so more points can be placed. Arrow ends are applied when the polygon is finished (section 5.2). Esc cancels it (`Esc:cancel`). Each point is its own undo step: `Ctrl+Z` (or Edit > Undo, or `Backspace`) removes the last point, and `Ctrl+Y` (`Ctrl+Shift+Z`) restores it, until a new point is placed; when no points are left, `Ctrl+Z` undoes in the deck as usual. The finished polygon is one undo step, and the Select tool then becomes active (below). Hint line: `Enter:close  Shift+Enter:open  Esc:cancel  ?:help`. In a polygon in point editing (section 5.4), this tool drags the points and sides; the hint line is `Drag:move point or side  Esc:done  ?:help`, over a point it is `Drag:move point  Del:remove point  Esc:done  ?:help`, and over a side it is `Drag:move side  +:add point  Esc:done  ?:help`. | `polygon_points` |
| Pencil | `P` | Draws freehand into a bitmap (below), and can also drag that bitmap's walls. While Select pixels has pixels selected, the Pencil draws only in those pixels (section 6, Drawing only in the selected pixels). It has a square tip of 1x1, 2x2, 3x3, 5x5, 7x7 or 9x9 px; `+` and `-` change the tip size, and the readout shows it, for example `PENCIL 5x5`. With the 1x1 tip, a stroke has no doubled corners (below). The 2x2 tip has no center pixel, so it covers the pixel under the pointer and the pixels above and to the left of it. `Ctrl`+click picks up a color (below). The pointer shows the tip itself, in the left button's color, inside a ring (section 15). | `pencil_stroke`, `menu_draw_pencil_tip`, `drawing_aids` |
| Floodfill | `F` | Click in a bitmap to flood it with the drawing color (below); if Select pixels has pixels selected, the flood stays within them (section 6). It works only in bitmaps, and it is gray unless a bitmap or GIF is selected. The pointer shows four pixels around the pixel a click would fill (section 15). | `fill_flooded` |
| Text | `T` | Click, and a block cursor blinks; then type. Click an existing text object to type in it, with the cursor placed on the character clicked. | `typing_text` |

After drawing, the new object is selected, and nothing else is. A line,
rectangle, circle or polygon becomes the selection as soon as it is drawn,
just as a text object does when typing ends, and the Select tool becomes
active. The new shape therefore has every control that the Select tool
gives a selected object: its walls resize it, a line's ends can be
dragged, the rotation handle rotates it, a drag inside it moves it, and
`Enter` opens a polygon for point editing (section 5.4). This is the same
state as when you click the shape with the Select tool later. A right-click
anywhere in its bounding box opens its menu, `C` colors it, and the Object
menu restyles it (the next object drawn uses the same style, section 5.2).
To draw another shape, choose the tool again, for example with `R` for
Rectangle. The press that starts a new line, rectangle or circle, or the
click that places a new polygon's first point, deselects whatever was
selected, so that only the shape being drawn appears to be in progress. A
click that draws nothing with one of these tools also leaves nothing
selected. While one of these tools is active, a press never grabs the
selected object, even on its twinkling outline: it always starts a new
shape. A Pencil stroke made after drawing a shape starts a new sketch on
top of the shape, because the Pencil draws only into a selected bitmap.
An imported bitmap is placed centered and selected, with the Select tool
active.

**Select pixels' shapes.** Tools > Select pixels opens a submenu listing
the five selection shapes, followed by **I**nvert selection (`V`, below),
**F**ill with color... (`C`, below) and C**r**op to selection (`Shift+C`,
below)
(`menu_tools_select_pixels`).
Choosing a shape also makes Select pixels the active tool, and the readout
shows the shape's name:

| Shape | Key | Readout | What it takes |
|---|---|---|---|
| Mar**q**uee | `Q` | `MARQUEE` | A rectangle, dragged from corner to corner. |
| Lass**o** | `O` | `LASSO` | A freehand outline, dragged. While it is being drawn, it appears as a marching outline, closed by a straight line back to its start. When the mouse button is released, it selects the pixels it passed over and every pixel whose middle lies inside it (`pixels_lasso`). |
| **B**rush | `B` | `BRUSH 1x1` | Painted on: a click selects the pixels under its square tip, and a drag selects every pixel the tip passes over, clipped to the picture. The tip is 1x1, 2x2, 3x3, 5x5, 7x7 or 9x9, sized and placed as the Pencil's tip is (the 2x2 tip covers the pixel under the pointer and the pixels above and to the left of it), and is separate from the Pencil's tip; `+` and `-` change it (as does Tools > Tip size while the Brush is active), and the readout shows the tip size before the size of the selection (`BRUSH 3x3 12x5`). A plain stroke adds to the selection, as `Shift` does; `Ctrl` removes, anywhere; `Esc` deselects everything so you can start over. Where every pixel under the tip is already selected (only the tip pixels that lie on the picture count, and the pixel under the pointer must be one of them), a plain press instead lifts the selected pixels and drags them, as the other shapes do from inside the selection, and the pointer there is the move pointer; painting there would add nothing. A drag that starts with the tip partly outside the selection paints. A selection thinner than the tip can never be grabbed this way; to move it, use a smaller tip, an arrow key or another shape. The Brush does not grab a rectangle's walls, so it paints right up to them; the arrow keys still move the selected pixels, and `Ctrl+Shift`+drag moves the outline alone. Pixels that are already lifted (pasted, or moved with an arrow key) are held above the picture, not part of it: a plain press on any of them moves them, whatever the tip size, as with every shape, and the pointer over them is the move pointer. Otherwise, the pointer is only the ring of its tip (section 15). The Brush exists so that pixels can be selected one at a time. |
| By color, contig**u**ous | `U` | `COLOR` | A click selects the pixels of exactly the clicked color that connect to it edge to edge: the area Floodfill would flood (`pixels_by_color`). A drag selects that area for every pixel the pointer passes over. |
| By color, **a**nywhere | `A` | `COLOR ANYWHERE` | A click selects every pixel in the picture of exactly the clicked color, whether connected to it or not. A drag selects every pixel of each color the pointer passes over (`pixels_gathered`). |

The shape is kept until the program is quit. Choosing another shape while
Select pixels is active keeps the current selection, so that the new shape
can add to it or remove from it. The readout shows the size of the
selection's bounding box (`MARQUEE 40x20`); while pixels are selected, the
readout describes them, not the bitmap or GIF they are in, even though that
object is selected too. A selection holds pixels of one slide only: it is
cleared when another slide is shown.

**The current picture.** Select pixels works in one picture, which it
edits in place, as the Pencil and the Floodfill tool do. That picture is
either the selected bitmap or the frame showing in the GIF being edited
(section 9.1). While the tool is active, the bitmap is shown pixel for
pixel and upright, however it is stretched or rotated on the slide
(section 6, the Pencil; `EDITING 1:1` appears when this changes how it
looks). Bitmaps and GIF frames are handled as one case, by the same code:
the picture is the session's working object. A selection never extends
past the picture: a shape drawn partly outside it, a rectangle's walls
dragged past it, and a region moved with `Ctrl+Shift` are all clipped to
its bounding box, and a click outside it selects nothing. Other objects
and the background are never selected.

Because of this, the tool and each of its shape keys are gray unless a
bitmap, a GIF or a photo is selected, as with Floodfill. Choosing the
tool with a GIF selected edits the GIF's frames; with a photo selected, it
first asks the same question the Pencil asks, `CONVERT TO BITMAP?`
(**K**eep photo returns to the Select tool). When no picture is left
(another slide is shown, or nothing is selected), the Select tool becomes
active. A selection that starts on a different bitmap, GIF or photo works
in that picture instead. A bitmap that is shown exactly as drawn is
switched to at once and the selection starts there, so that pressing `U`,
clicking a pen stroke and pressing `Del` clears that stroke. A stretched
or rotated bitmap is first shown upright, a GIF switches to frame editing,
and a photo asks to be converted to a bitmap; in these cases the press
does only that. A press inside the current picture's bounding box keeps
working in that picture, even where the picture is transparent. So does a
press on anything else, a shape added with `Shift` or removed with `Ctrl`,
and any press while a GIF's frames are being edited. While the pointer
hovers where a press would switch to another picture, the hover strobe
appears on that picture's box (section 5.4).

**Choosing by color.** The by-color shapes read the picture's own pixels.
Fully transparent counts as a color of its own, whatever shows through it,
just as for the Floodfill tool. So:

- **A drag gathers colors.** Pressing on an unselected pixel and dragging
  selects every pixel the pointer passes over, each as a click would, so
  that a stroke across the three shades of a shirt selects the entire
  shirt. The marching outline grows as each new color is added, and the
  readout counts the colors (`COLOR ANYWHERE 2 COLORS 249x122`). Every
  part of the picture the pointer passes over is included, transparent
  pixels too; `Ctrl`+click removes a stray color again.
- **It starts over.** Without `Shift` or `Ctrl`, a click or drag that
  starts on an unselected pixel replaces the current selection.
- **A drag from a selected pixel moves the selection.** Pressing on a
  selected pixel and dragging moves the selected pixels (below), or, where
  they cannot be lifted (a playing GIF), moves only the selection; the
  pointer there is the four arrows.
  A click there without moving starts over with that pixel's color.
- **Only the selected pixels themselves count**, for every shape: a press
  next to them, however close, is not on them. Zoom in to hit small
  selections.
- **They remember what they gathered.** Switching between contiguous and
  anywhere (`U`, `A`) immediately gathers again with the other shape, from
  the same pixels clicked and dragged over and the same steps added and
  removed, applied to the picture as it is now: a shirt selected as one
  connected area becomes every pixel of its colors, and back again.
  Anything else that changes the selection or its pixels (moving the
  selection or the pixels, filling or clearing them, using the Marquee or
  Lasso shape, dragging the selection's walls, `Esc`) ends this memory;
  switching shapes afterward leaves the selection as it is. Undo and redo
  restore what was gathered along with the selection (Undo and redo with
  Select pixels, below).

**Adding and removing.** Holding `Shift` at the press adds what the shape
selects to the selection; holding `Ctrl` removes it. This works for all
five shapes: a `Shift`+drag adds a rectangle or an outline, and a
`Ctrl`+click removes an area of one color. The right button also removes,
with every shape, just as `Ctrl` does, whatever keys are held: a
right-drag removes a rectangle, an outline or a brush stroke, and a
right-click with either By color shape removes an area or every pixel of
a color. The right button never lifts or moves pixels, never grabs a
rectangle's walls, and opens no right-click menu while Select pixels is
active. To reach that menu, press `Esc` to return to the Select tool: once
with nothing selected, twice with pixels selected. Pressing the other
button while one is held down does nothing. The left button adds and the
right button removes, as with the Pencil and Floodfill, whose right
button erases. While either key is held, the crosshair shows a small `+`
or `-` beyond its lower right arm (section 15), and while the shape is
being drawn, the previous selection keeps its marching outline next to
it. What remains is trimmed to its pixels; if nothing remains, nothing is
selected. (`Alt` is the key other programs use for removing; here it is
reserved for the menu bar.) With nothing selected yet, the hint line says so: `Shift:add
Ctrl/Rt.clk.:remove  ?:help`, and with the Brush `Ctrl/Rt.clk.:remove
+-:size  ?:help` (section 12).

**The marching outline.** Selected pixels have a marching outline, not a
twinkling outline (section 5.4). The picture that they are in keeps its
twinkling outline, so the selection can be told apart from the picture.
Where the two outlines lie on the same canvas pixels, only the marching
outline is drawn. When the entire picture is selected, as after `Ctrl+A`,
the marching outline therefore replaces the picture's entire twinkling
outline. A rectangle has its marching outline on the outermost pixels of
its box, as every box has its outline. A selection that is not a rectangle
has its marching outline on the outermost canvas pixels of each selected
pixel, on each side where the neighboring pixel is not selected, so the
outline follows the selection's shape at any zoom
(`pixels_by_color_zoomed`). When zoomed in, an inward corner (a step, or
the corner of a hole such as `V` leaves) has its own canvas pixel too, so
the outline never breaks there. Inverting moves the outline: the pixels
just outside the old outline now form the edge of the selection, and so
does the picture's own edge. The pattern moves clockwise around the
selected pixels and counterclockwise around a hole in the selection, so
inverting also reverses its direction. When the program is started with
`--marching-ants`, the ants march along each side. Only a rectangle's
marching outline can be grabbed to resize the selection.

**Changing the marquee's rectangle.** Once drawn, the rectangle is changed
the same way as every box (section 5.4): drag its marching outline to
move a side, or drag the outline nearest a corner to move that corner.
Over these spots the pointer is a grabber (section 5.4), and the tag shows
the size; a side or corner dragged past the picture stops at its edge. A
drag that starts outside the rectangle draws a new rectangle.
`Ctrl+Shift`+drag inside it moves the rectangle alone and leaves the
pixels where they are, just as it moves a selection of any shape; the
pointer is the move pointer (four arrows, section 15), and the tag shows
the rectangle's position. When the mouse button is released, the rectangle
is clipped to the picture. `Ctrl+Shift` with an arrow key moves the
selection alone in the same way, one pixel at a time and one undo step per
press, and stops at the picture's edge: a step that would clip part of the
selection is not taken, since pressing the key repeatedly would otherwise
shave it away. The keys do what the drag does. The plain arrow keys move
the pixels; see below. While pixels are lifted, the marching outline
cannot be grabbed: the rectangle belongs to the lifted pixels.

**`Del` and `Ctrl+X` with Select pixels.** While Select pixels has pixels
selected, `Del` and `Ctrl+X` act on those pixels and never delete an
object. While you are working inside a picture (drawing in it with the
Pencil, Floodfill or Select pixels, or editing a GIF's frames), they
never delete the picture either: with nothing selected they do nothing,
and Cut and Delete in the Edit menu are gray. Rotating and flipping
(`Ctrl+R`, `Ctrl+L`, Object > Transform) work the same way: they act on the
selected pixels, or do nothing. The entire picture can be deleted, cut or
rotated once `Esc` has returned to it as an object, just as it can be
moved then (section 4, the arrow keys). The stacking order keys (`]` `[`
`}` `{`) act on the picture even from inside it, so that a drawing can be
moved above or below the drawing it is traced from, and the selection
stays selected. `Del` clears the selected pixels in the picture as one
undo step; `Ctrl+X` copies them as `Ctrl+C` does and then clears them as
`Del` does. Cut and Delete in the Edit menu are available whenever pixels
are selected, as Copy is. Since the selection always lies within the
picture, there is only one case in which nothing can be cleared: a GIF
that is playing while its frames are edited. In that case a plain message
box (not the red one, since nothing went wrong), headed `SELECT PIXELS`,
says `The selected pixels are not over the picture. Nothing was changed.`
(after `Ctrl+X`, `The pixels were copied; nothing was cleared.`), with one
answer, **O**K.

**`V` inverts the selection.** While Select pixels is active in a picture,
`V` (Tools > Select pixels > **I**nvert selection) selects every pixel of
that picture that was not selected and deselects those that were; the
selection still never extends past the picture. With nothing selected, it
selects the entire picture; with the entire picture selected, it leaves
nothing selected. Lifted pixels are placed first. Inverting is one undo
step, like every other change to the selection, and it discards what the
by-color shapes gathered, so `U` and `A` no longer gather it again. It is
gray unless Select pixels is active and there is a current picture.

**`Ctrl+A` selects the entire picture.** In a picture being edited with a
tool that works on its pixels, Edit > Select **a**ll (`Ctrl+A`) selects
every pixel of that picture rather than every object on the slide. The
picture can be a bitmap being drawn in, the frame showing in a GIF whose
frames are being edited (not every frame), or the current picture of
Select pixels, where `V` works; the tool can be the Pencil, Floodfill, or
Select pixels in any of its shapes. It always selects the entire picture,
even when part of it is already selected (`V` would invert instead).
Lifted pixels are placed first, and it is one undo step, as `V` is. With
the Pencil or Floodfill active, Select pixels becomes the active tool, in
the shape it had last: with everything selected, the Pencil could draw
only in the selection and could no longer grow the canvas until `Esc`,
whereas Select pixels can move, copy, delete and fill the selection.
Everywhere else (the Select tool, the shape tools, the 50% view), `Ctrl+A`
selects every object on the slide, and while you are typing in a text
object it selects the characters, as usual.

**Crop to selection.** While Select pixels is active, Tools > Select
pixels > C**r**op to selection shrinks the current picture's canvas to
the bounding box of the selected pixels (`Shift+C`). The canvas changes
as it does when the Pencil drags the picture's walls. Every remaining pixel stays where it was, and nothing is stretched. In a
GIF whose frames are being edited, every frame is cropped in the same
way, not only the frame showing. Lifted pixels are placed first. The crop
is one undo step, and the selected pixels stay selected. The command is
gray unless some pixels of the picture are selected and the selection's
bounding box is smaller than the picture. While the command is gray,
`Shift+C` does what `C` does. The menu shows the key as `Sh.+C`, so that
the submenu stays narrow. To remove the parts of a picture that lie
outside the slide, use Object > Image > Crop to slide (section 9).

**`C` fills the selected pixels.** While Select pixels has pixels
selected, `C` (Tools > Select pixels > **F**ill with color...) opens the
color chooser headed `FILL WITH COLOR`, starting on the foreground drawing
color, and the selected pixels preview the color as it changes
(`pick_fill_pixels`). `Enter` applies it as one undo step, in a bitmap or
a GIF's frame alike; `Esc` leaves the pixels as they were. A fully
transparent color clears them, as `Del` does. The selection stays
selected, ready to be filled again or moved. Lifted pixels are placed
first. This is what selecting by color is for: select every shade of a
shirt with one drag using `U` or `A`, then recolor it with `C`. Without a
pixel selection, `C` opens the color chooser as usual (Tools >
Colors..., section 8.1). The hint line says `Ctrl+Shift+drag:move outline
C:color  ?:help`, shortened to `C:color  ?:help` where the long line does
not fit: these are the two features nobody would guess. (`Ctrl+C` and
`Del` do here what they do everywhere, and the tool's help describes
them.)

**Pasting into a picture.** When a tool that draws in bitmaps is active
(the Pencil, Floodfill or Select pixels) and there is a current picture,
`Ctrl+V` pastes into the picture, whether it is a bitmap or a GIF's frame,
as pixels lifted by Select pixels (below), and Select pixels becomes the
active tool. The pixels appear where they were copied from if that spot
is over the picture, and otherwise in the picture's middle; `Enter`
places them and `Esc` removes the paste. To paste a new object instead,
press `Esc` until nothing is selected, or switch to the Select tool and
use Paste here from its right-click menu.

**Moving pixels with Select pixels.** A selection also lets you move the
picture's pixels, the way artists fix a picture: shifting an arm, or
moving a pose over by a pixel. A drag that starts on a selected pixel
*lifts* the selected pixels, and only those. The lifted pixels follow the
pointer along with the marching outline. The pointer is the four-arrow
move pointer. The selected pixels leave a transparent hole where they
were.
The arrow keys lift them the same way and move them one pixel at a time.
Lifted pixels replace whatever they are placed over, except for their own
transparent pixels, which leave what is beneath; a bitmap grows to hold
them, as it does for the pencil, and a GIF's frame clips them at its
edge. They are placed where they are, as one undo step (recorded the same
way as a Pencil stroke, in a bitmap and a GIF's frame alike), by `Enter`,
by a click outside the selection (which starts a new shape), by another
tool, or by any other command. `Esc` returns them to where they were,
together with the selection, and `Ctrl+Z` does the same. Otherwise,
`Ctrl+Z` and `Ctrl+Y` undo and redo the selection together with the
picture (Undo and redo with Select pixels, below), in a bitmap as in a
GIF's frame. While the pixels are lifted, Rotate right and left
(`Ctrl+R`, `Ctrl+L`), Rotate 180 degrees, and Flip horizontal and vertical
rotate or mirror them about their own middle, not the object's, and the
selection rotates with them; `Ctrl+C` copies them as they are; `Del`
discards them, leaving the hole, and `Ctrl+X` copies them and then does
the same. Once lifted (by a drag, an arrow key or a paste), they can be
dragged with every shape, including the Brush with any tip: a plain press
on any of them grabs them, and the pointer over them is the move pointer.
(The Brush grabs pixels that are selected but not lifted only when its
entire tip is on them; see above.) The hint
line says `Drag:move  Enter:place  Esc:return  ?:help`. Screen:
`marquee_lifted`.

**Undo and redo with Select pixels.** The selection is part of what
`Ctrl+Z` and `Ctrl+Y` step through, alongside the deck, in a bitmap and in
a GIF's frame alike.

- **A finished gesture is one step.** Each of these is one step: drawing
  a shape; adding a shape with `Shift` or removing one with `Ctrl`; a
  by-color click; a by-color drag, however many colors it gathers;
  dragging a wall or corner of the rectangle; moving the selection alone
  with `Ctrl+Shift` (a drag, or each press of an arrow key); clearing the
  selection with `Esc`; and gathering again the other way with `U` or `A`.
  `Ctrl+Z` restores the selection as it was before the gesture and
  `Ctrl+Y` reapplies the gesture, so a click that selected too much can be
  undone on its own. Nothing becomes a step while the mouse button is held
  down.
- **The picture and the selection are undone together.** A step that
  changes the picture (pixels cleared, filled, or placed after being
  moved, rotated or pasted) records the selection before it and the
  selection after it. Undoing the placement of pixels returns them to
  where they were, with the selection around them, in a single step; redo
  moves both again. Lifting pixels is not a step: `Esc` and `Ctrl+Z`
  return them, and placing them is the step. Removing a paste with `Esc`
  leaves nothing selected, and that is a step: `Ctrl+Z` restores the
  selection from before the paste.
- **How the selection was gathered comes back with it.** A step records
  what the by-color shapes gathered (the pixels clicked and dragged over,
  each added or removed) and in which way (as connected areas, or
  anywhere), as one value together with the selected pixels, so that `U`
  and `A` gather again after undo as they did before. Undoing cleared,
  filled or moved pixels therefore restores the picture and what was
  gathered from it as a pair. Undo does not change the active shape. If
  undo has restored a selection gathered the other way from the active
  shape, pressing that shape's key again gathers it this way, and the
  other key leaves it as it is. A change that leaves the same pixels
  selected (and only forgets what was gathered) is not a step.
- **The deck is not changed.** A step that changes only the selection
  leaves the deck as it is: it does not mark the deck as unsaved. It
  counts toward the 200 steps, and like every new step it clears the redo
  history.
- **The steps last while the tool works in one picture.** When Select
  pixels is no longer active (another tool than the Pencil or Floodfill
  is chosen, below; nothing is selected; the second `Esc` is pressed,
  below; a GIF's editing ends), when it starts working in another picture,
  or when another slide is shown, the selection is cleared as described
  above, and the steps that changed only the selection are forgotten.
  Undo and redo then apply to the deck alone, as with every other tool,
  and no step brings selected pixels back. (A selection exists only while
  the tool is active, so such a step would have nothing to show.)

**Drawing only in the selected pixels.** While Select pixels has pixels
selected, the Pencil and Floodfill change only those pixels. Switching to
either tool keeps the selection. Lifted pixels are placed first. The
marching outline stays around the selection. Switching back to Select
pixels shows the selection as it was. A Pencil stroke, with either button and through Mirror
and Tiled as usual, leaves every pixel outside the selection unchanged and
never grows the bitmap, since the selection never extends past the
picture. Floodfill floods within the selection, stopping at its edge as
it stops at the picture's walls, and a click outside the selection floods
nothing. This happens automatically, with nothing to switch on. While it
applies, the hint line says `Esc:deselect ?:help`, and `Esc` clears
the selection, as one undo step (`Ctrl+Z` restores it), before it does
anything else, so the tools draw anywhere again. Undo and redo step
through strokes, floods and selection changes together, in a bitmap as in
a GIF's frame. Any other tool, another picture or another slide clears
the selection, as described above. (This pairs well with the Brush: paint
the area to draw in, then shade inside it.)

**The pencil's two colors.** The left button draws in the foreground
color, and the right button draws in the background color. They are also
the next object's colors: the foreground is its outline, line or text
color, and the background is the interior of the next shape (section
8.1). With the Pencil, the right button
therefore draws and does not open the right-click menu. Both colors are
chosen in Tools > **C**olors... (`C`, section 8.1), which leaves a drawing
in progress as it is. With the Pencil or the Floodfill tool, `X` swaps
the two (Tools > S**w**ap colors). The pencil replaces pixels with its
color; a fully transparent color clears them, so there is no separate
eraser. **The background color starts out fully transparent, so the right
button erases** from the first stroke, until another background color or
interior is chosen. A transparent background is also a hollow interior.

**Taking a color.** With the Pencil or the Floodfill tool, `Ctrl`+click
picks up the color under the pointer as the left button's color (the
foreground), and `Ctrl`+right-click picks it up as the right button's
color (the background); nothing is drawn or flooded. The color picked up
is the color that appears on the slide at that spot, however many layers
combine to produce it, in the bitmap being drawn in as anywhere else:
through a transparent pixel, it picks up whatever is underneath. A color
chooser's eyedropper (`E`) picks up the same color. The key is `Ctrl`
rather than `Alt`, the key other pixel editors use, because holding `Alt`
shows the menu bar.

Holding `Ctrl` switches the pointer to the eyedropper. Because `Ctrl` also
starts shortcuts such as `Ctrl`+`Z`, the pointer does not switch the moment
`Ctrl` is pressed. It switches as soon as the mouse moves one canvas
pixel or more with `Ctrl` held, or after `Ctrl` has been held for half a
second. If any other key is pressed while `Ctrl` is held, including
`Shift` and `Alt`, the pointer returns to the tool's pointer, or does not
switch in the first place. The pointer then keeps the tool's pointer until
`Ctrl` is released. A quick
`Ctrl`+`Z`, or several presses of `Z` with `Ctrl` held, never shows the
eyedropper. The keys that act as mouse buttons (`;` and `'`, section 4)
do not count as another key, because `Ctrl` with one of them is a
`Ctrl`+click. Releasing `Ctrl` switches the pointer back at once. A
`Ctrl`+click picks up the color whether or not the pointer has switched.

**What the pencil draws in.** Strokes go into the selected bitmap,
whatever its origin: a sketch (a bitmap the Pencil made, section 5.1), an
imported PNG, or a paste. With no bitmap selected, a stroke starts a new
sketch, a bitmap just large enough to hold the stroke, which is then
selected so that the next stroke is added to it. To start a separate
sketch, press `Esc` twice to deselect the bitmap, then press `P`. Each
stroke is one undo step.

**Strokes without doubled corners.** With the 1x1 tip, wherever three
pixels of a freehand stroke form an "L" (the first and the last touching
only at a corner), the stroke leaves out the elbow pixel, so a curve drawn
1 pixel wide is a clean line rather than a staircase. Pixel artists call
this pixel-perfect. Larger tips draw every pixel of the stroke, and a
straight line (below) has no elbows to leave out.

**Straight lines in a bitmap.** `Shift`+click with the Pencil draws a
straight line from where the last stroke in this sketch ended to the
clicked point, with the same tip and in that button's color (so the right
button erases along a straight line). If there is no earlier stroke in
this sketch, it draws a dot. While `Shift` alone is held, with no mouse
button down, the bitmap shows the line that a click would draw, from the
end of the last stroke to the pointer, in the left button's color, with
the same tip, mirroring, wrapping and Select pixels limits as the drawn
line. The preview follows the mouse, and nothing is drawn or added to the
undo history until the click. It is not shown when a click would draw a
dot, while a menu or a box is open, or once an arrow key has moved the
pointer or panned the view (`Shift`+arrows), until the mouse moves again.
While it shows, the pointer stays visible however long the mouse is
still, and the pointer is the Pencil's tip even over a wall or a mirror
line, because a `Shift`+click there draws the line. When the window loses
keyboard focus, the preview is cleared; the next mouse movement shows it
again if `Shift` is still held. Lines and shapes drawn with the other tools
remain separate objects; Object > **F**use into bitmap (section 11.2)
converts any of them into pixels.

**The walls of a sketch.** The bitmap the pencil draws in shows its
twinkling outline and no rotation handle. Its walls are grabbed by the
twinkling outline, as on every box (section 5.4), and dragged with the
left button: the canvas grows or shrinks on that side, transparent where
it grows and cropped where it shrinks. Every pixel stays where it is;
nothing is stretched (stretching and rotating are done with the Select
tool). Dragging a corner moves two walls, and a wall stops at the
opposite wall. At 1x the twinkling outline lies on the outermost pixels,
so a drag that starts there moves the wall; when zoomed in, the outline
covers only the outer edge of those pixels, and the rest of each pixel can
be drawn on like any other. A click on a wall without moving still draws
a dot there. A sketch smaller than 3 pixels in either direction has no
walls to grab. A tag by the pointer shows the size (`83x33`). Each drag is
one undo step.

**Drawing aids.** The Tools menu has two options, each checked while it is
on (screen: `drawing_aids`): Mirror, for every tool that draws in a
picture (the Pencil, the Floodfill tool and Select pixels), and Tiled,
for the Pencil and the Floodfill tool:

- **Mirror** ▸ **H**orizontal and **V**ertical: everything done in the
  bitmap being drawn in is repeated, mirrored about its folds, left to
  right, top to bottom, or both (four times in all):
  - every Pencil stroke is drawn again, mirrored;
  - a flood is copied across: the pixels it filled are filled again,
    mirrored, and clipped to the bitmap (and to the selected pixels, if
    any), so the result is always symmetric, whatever lies on the other
    side;
  - with Select pixels, every shape also selects, adds or removes its
    mirror images, clipped to the picture; the marching outline of a
    shape being drawn shows them too. Invert selection, `C`, `Del`,
    `Ctrl+C` and `Ctrl+X` then work on both sides at once, as on any
    selection;
  - the selection moves as mirror images. It is divided at each fold into
    a part on each side (a pixel whose middle the fold runs through
    belongs to both). When dragged, the part where the drag started
    follows the pointer, and each other part moves the mirrored way: the
    opposite direction across each fold between them. The same applies to
    the arrow keys, for the part on the pointer's side (left of the fold,
    or above it, when the pointer is on the fold); to Ctrl+Shift+drag and
    Ctrl+Shift with an arrow key, which move the outline alone; and to
    Rotate and Flip, which rotate each part about its own middle, the
    pointer's side as requested and its mirror images the opposite way (a
    flip is its own mirror image). A rectangle that is its own mirror
    image about a fold stays that way while one of its walls is dragged:
    the opposite wall moves the other way. A paste is lifted as one piece
    and is not mirrored;
  - when Mirror is switched on for a bitmap or GIF that is only selected
    (with the Select tool active), drawing in it begins at once, as
    `Enter` does (section 5), so its fold line shows. When Mirror is
    switched off, nothing else changes.
  - **The Mirror keys:** to switch Horizontal or Vertical on or off
    without opening the menu, hold `M` and press `H` or `V` (`M+H`,
    `M+V`), just as you hold `Ctrl` for a Ctrl shortcut. `M+C` does the
    same as Mirror ▸ **C**enter: it returns the folds to the middle, and
    it does nothing while they are already there. Pressing `M` on its own
    does nothing. Any other key pressed while `M` is held does what it
    does without `M`. While `M` is held and Mirror can be used, the hint
    line shows `M+H:horizontal  M+V:vertical  ?:help` (screen:
    `mirror_keys_held`). After a fold has been moved, the hint line shows
    `M+H:horizontal  M+V:vertical  M+C:center  ?:help`. While a text
    object is being typed in, `M` types the letter M as usual.

  Mirror belongs to each bitmap or GIF, not to the tools or to the
  program. Each bitmap or GIF has its own Horizontal and Vertical settings
  and its own mirror lines, and a GIF's settings apply to all of its
  frames. The settings are saved with the deck (`mirror`, section 5).
  Switching Mirror on or off, moving a line, and choosing Center are each
  one undo step, and each marks the deck as changed. A copy made with
  Duplicate, or with Copy and Paste, keeps the settings, just as it keeps
  the picture's angle. A new sketch, an imported picture or any other new
  bitmap starts with both settings off, so nothing is drawn mirrored
  unless mirroring was turned on for that picture. With no bitmap or GIF
  selected, Mirror and its entries are gray. A fold starts through the
  bitmap's middle. While the bitmap is being drawn in, with any of the
  three tools, a line inside it shows where the fold is. Each pixel of the
  line is black over a light pixel and white over a dark one, so the line
  shows on a drawing of any color. It is drawn before the twinkling
  outline, which is drawn over it where it meets the walls (the line shows
  unchanged through the outline's transparent pixels and blended halfway
  through the rest; marching ants cover it completely), so it takes its
  colors from the drawing only. A fold that falls between two pixels is
  drawn as a zipper that straddles it: one pixel on one side, the next
  pixel along on the other side, and so on. A fold through the middle of a
  pixel is drawn as a dotted line on that pixel. The rule applies in
  canvas pixels at any zoom, so at an even zoom a fold through a slide
  pixel's middle is also a zipper.
  - **Moving a fold:** with the Pencil, the Floodfill tool or Select
    pixels, the line is grabbed on its own pixels where it crosses the
    bitmap's twinkling outline, at either end. Inside the bitmap, a press
    always draws or selects.
    Over the grab spot the pointer becomes a grabber (section 5.4): a
    short bar on the twinkling outline across the line, 8 pixels wide
    across a zipper and 9 across a dotted line, at the end nearer the
    pointer, white with a black border. The fold moves by half pixels, so
    it can fall between two pixels or through the middle of one, and it
    stays inside the bitmap. When zoomed in, it follows the pointer; at
    1x, where the pointer has no half pixels, it moves half a pixel for
    each pixel the pointer moves. `Esc` during the drag returns it to
    where it was. A double-click on the line returns the folds to the
    middle, and so does Mirror ▸ **C**enter (`M+C`), which is gray while
    the folds are already in the middle.
  - A moved fold belongs to its bitmap and is saved with it. When a
    stroke grows the bitmap, or when the bitmap's walls are dragged, the
    fold stays in place on the slide. When the bitmap is moved, the fold
    moves with it. Moving a fold is one undo step, recorded when the mouse
    button is released.
  - While a wall of the bitmap is being dragged, the mirror lines are drawn
    across the bitmap at its new size, not its old size. A fold that has
    not been moved runs through the middle of the new size, and a moved
    fold stays where it is, inside the bitmap. Nothing moves when the
    mouse button is released.
- **Tiled** (Til**e**d): the bitmap being drawn in is treated as a tile.
  While the bitmap is being drawn in, its repeats cover the entire slide,
  in the bitmap's own colors. The repeats are never part of the slide.
  They update during a stroke, before the mouse button is released. They
  are drawn at the bitmap's own stacking position, so the objects above
  the bitmap cover them. `Ctrl`+click on a repeat picks up the color that
  the repeat shows. A stroke or flood that runs off
  one edge continues on the opposite edge; a stroke never grows the bitmap
  while Tiled is on. Tiled applies only to the selected bitmap or GIF, and
  it turns off when the drawing in that picture ends. Checking Tiled for a
  picture that is only selected starts the drawing, as `Enter` does. Tiled
  is gray unless one bitmap or GIF is selected.
  Object > Tile as background then makes the bitmap the slide's background
  (section 10). Edit background turns Tiled on for a background that
  repeats. Screen: `drawing_aids`.

**Crosshairs.** View > **C**rosshairs (`F6`), checked while it is on,
draws a horizontal line and a vertical line through the pointer's hot
spot, across the entire screen, to help line up pixels and objects. It
works with every tool, at every zoom and in the 50% view. Each line is
one screen pixel wide. Each of its pixels is the color under it,
blended halfway to white over a dark pixel (brightness under 128) and
halfway to black over a light pixel, so the lines show on any color. The
crosshair pointer's lines blend three quarters of the way (section 15),
and the longer lines blend less so that they stay unobtrusive.
Each of the four arms starts one screen pixel beyond the pointer's own
pixels, so the pointer is drawn as usual. The crosshairs are drawn only
when the editor is in front: they are hidden while a menu or a box is
open, while the pointer is over a color chooser kept open beside the
editor, while the help pointer is active, in Preview and Present, and
while the pointer is hidden. They are never part of the slide or of an
export, but a screenshot (`F12`) includes them, as it includes the
pointer. The setting is kept until the program is quit
(`App.draw_crosshairs` in `app/app.py`).

**The Floodfill tool.** (Floodfill, Object > Interior and Select
pixels > Fill with color... each have a distinct name, so that `F` is
always the tool and `C` always opens a color chooser.) A click in a bitmap
floods it: every pixel that connects to the clicked pixel edge to edge
and has its color takes on the drawing color, the foreground color with
the left button and the background color with the right (which starts out
transparent, so it clears). Transparent counts as a color, and the flood
stops at the bitmap's walls. One click is one undo step. Like the Pencil,
the tool owns the right button and works in the selected bitmap: a click
anywhere inside that bitmap's bounding box floods there, even where the
bitmap is transparent. A click on a bitmap that is not selected (on one of
its own pixels, section 5.4, outside the selected bitmap's bounding box)
only selects that bitmap, so you can work in it, and the next click
floods it: the click that changes which picture is being worked in never
also changes a pixel. While the pointer hovers where a click would do
this, the hover strobe appears on that bitmap's box, just as the Select tool
shows what its click would take hold of (section 5.4). Floodfill is the
Pencil's partner and works only in bitmaps (and in a GIF's frame while it
is being edited, section 9.1): a click on anything else, or on an empty
part of the slide, does nothing. A shape's fill color is set with
**Interior > Color...** in its right-click menu or the Object menu, not
with the Floodfill tool, so the tool always means one thing: flooding the
clicked pixels.

So Floodfill can be chosen (from the Tools menu or with `F`) only while
one bitmap or GIF is selected, or while a GIF's frames are being edited;
otherwise it is gray and `F` does nothing. Choosing it with a GIF selected
edits the GIF's frames (section 9.1). It remains the active tool as long
as there is a bitmap to work in, including when a click on another bitmap
selects that bitmap instead, and the Select tool takes over as soon as
there is none: when the selection is removed (`Del`, undo, another slide)
or becomes several objects, or when a GIF's editing ends. The Pencil does
not give way like this: on an empty part of the slide, it starts a new
sketch. (`Esc` returns from all three tools to the Select tool; see below.)

**A double-click on a bitmap** with the Select tool selects the bitmap and
makes the Pencil the active tool, so drawing begins at once, with the
bitmap shown 1:1 if it is stretched or rotated. `Enter` with one bitmap
selected does the same, as does a click on its `↵` mark (section 12.2);
the bitmap stays a bitmap. Double-clicking a GIF edits its frames (section
9.1), just as double-clicking a text object starts typing in it (section
7): for every kind of object, `Enter` does what a double-click does. (A
bitmap becomes a GIF only on request: Add frame, or Edit frames from a
menu.)

**Levels: `Enter` goes in, `Esc` comes out.** A bitmap or a GIF is worked
on at three levels, just as a text object is first selected and then typed
in (section 7):

| Level | Tool | What it does | `Enter`, double-click, `↵` | `Esc` |
|---|---|---|---|---|
| The object | Select | Moves, stretches, rotates | Goes in: drawing begins | Deselects it |
| Drawing in it | Pencil, Floodfill or Select pixels | Changes its pixels (in a GIF, those of the frame showing) | Nothing: drawing is already active | Returns to the object |
| Pixels selected | The same | Changes only those pixels (section 6, Drawing only in the selected pixels) | Places lifted pixels | Clears the selection; the tool stays active |

Returning to the object ends the drawing (or a GIF's editing), keeps every
stroke (each is already one undo step), makes the Select tool active, and
leaves the picture selected, with its handles, ready to be stretched or
rotated at once. Pressing `Enter` again always makes the Pencil the active
tool. The previous selection is not restored (`Ctrl+Z` brings it back).
Bitmaps and GIFs are handled as one case, by the same code
(`Editor.step_in`, `Editor.step_out`). A sketch drawn on an empty slide
with the Pencil is left selected in the same way. Text follows the same
rule: `Esc` while typing leaves the text object selected with the Select
tool active (section 7). So does a polygon, whose points and sides are its
inner level (section 5.4): `Esc` leaves it selected with the Select tool
active. Only an object that holds something its bounding box cannot
describe has an inner level: a text object has its characters, a bitmap or
GIF its pixels, and a polygon its points. A rectangle, a circle and a line
have none: their box (for a line, its two ends) is all there is to them.

A key that belongs to something else (`PgDn`, `S`) ends the drawing and
does what it always does. A key that belongs to nothing (`Z`, `F7`,
`Ctrl`+an arrow) does nothing at all. `?` shows the help pointer, and `/`
opens the command bar (section 14.2). None of these keys ends the drawing, so afterward Select pixels still
has its selected pixels and any pixels it has lifted. While Select pixels
is active, clicking the help pointer on the picture it works in explains
Select pixels (with another tool, it explains the bitmap or the GIF's
editing, as usual).

**Editing 1:1.** A bitmap that is stretched, mirrored or rotated is shown
pixel for pixel and upright as soon as the Pencil or the Floodfill tool
is active and that bitmap is the only object selected, before any click,
so the first stroke lands where it is aimed. It is shown about the point
it rotates about, so where it appears depends on where its pixels are and
never on its walls: after it grows under a stroke, after a step is undone,
or after it is entered again, every pixel is where it was (section 5.5).
A box just above the status readout says `EDITING 1:1` with `Esc:done`, as
a GIF's editing does: `Esc` returns the bitmap to its stretched, mirrored
or rotated display, keeping the strokes, and leaves it selected with the
Select tool active (Levels, above). Nothing needs to be accepted or
discarded: each stroke is one undo step. Choosing another tool or making
another selection also returns the bitmap to that display, keeping the
strokes. The upright view alone is not an unsaved change. Screen:
`editing_1_to_1`.

(This is not what pixel artists call pixel-perfect; that term means the
stroke without doubled corners described above.)

## 7. Text

- **There is no text box.** A text object consists of its glyphs and
  nothing else: no frame, no margins, no word wrap, no bullets, no shadow.
- **Text entry** is marked by a blinking block cursor the size of one
  character cell at the text object's scale, in the text object's color.
- **One style per text object:** one font, one color, one X scale, one Y
  scale, one line spacing and one alignment.
- **Alignment** is left, center or right, and it matters only for a text
  object with several lines: each line is placed within the width of the
  longest line, and an odd pixel left over goes to the right. Changing the
  alignment does not move the text object as a whole. Alignment is set in
  the Text style box (section 7.3). A new text object is left-aligned.
- **Scale** is set independently for X and Y, from 1/16 to 16. At a
  whole-number scale, each font pixel becomes an X-by-Y block: large,
  blocky text is intended. `Ctrl+Shift`+arrow keys step the scale through
  1/16 ... 1/3, 1/2, 1, 2, 3 ... 16 (from a scale between two of these
  steps, to the next step), both on a selected text object and while
  typing in a text object; the Width and Height rows of the Text style box
  do the same (section 7.3). Dragging a handle of a Hard text object snaps
  the scale to those steps, each axis independently, just as a bitmap
  snaps to whole multiples (section 9), with the same moving walls, scale
  tag and `INTEGER SCALING
  MODE`; `Ctrl` removes the snapping and allows any scale. A Soft text
  object takes any scale without `Ctrl`, as a Linear bitmap does. A scale
  that is not a whole number is shown as a fraction (`1/2x`) or a decimal
  (`1.37x`).
- **Pixels: Soft or Hard** determines how a text object is drawn at a
  scale that is not a whole number, and when it is rotated. A new text
  object is Hard. This is set in the Text style box (section 7.3).
  - **Soft:** the text object is drawn the way a Linear bitmap is drawn
    (section 9), from the font's pixels in the text object's color. Its
    pixels are blended, so its edges are semi-transparent. At 1x and
    unrotated, a Soft text object looks exactly like a Hard one. At 2x and
    every other scale, it is blended, as a Linear bitmap is when enlarged.
    When it is rotated, its edges are soft.
  - **Hard:** every pixel is the text object's color. When the text is
    enlarged, a pixel is lit if the font pixel under its center is lit
    (nearest neighbor). When it is reduced, it is **ink preserving**: a
    pixel is lit if any font pixel whose center falls inside it is lit, so
    no stroke of the font disappears, although letters become bolder and
    may touch. Each axis follows its own rule, so a text object scaled 2
    wide and 1/2 tall uses nearest neighbor horizontally and ink
    preservation vertically. Quarter rotations and mirroring move these
    pixels exactly (section 5.5).
  - **A Hard text object rotated to any other angle is drawn with
    RotSprite.** The
    font's pixels are first enlarged 8 times by applying Scale2x three
    times. Scale2x replaces each pixel with a 2-by-2 block and fills the
    inside corner of each staircase step, so a staircase becomes a
    diagonal band. Straight edges stay as they are, no color is added, and
    no pixel outside the box around the lit pixels becomes lit. A pixel of
    the rotated text object is then lit if the enlarged pixel under its
    center is lit. The pixel's center is mapped back through the rotation,
    the mirror and the scale in a single step, so a scale that is not a
    whole number is never rounded twice. As a result, curves and diagonal
    strokes have cleaner edges and fewer stray corner pixels than they
    would if each pixel sampled the font directly. The enlarged font is
    never built in full: each of its pixels is computed only when a sample
    needs it (`pixels/rotsprite.py`). When a Hard text object is both
    reduced and rotated, each pixel takes one sample, so the text object
    is not ink preserving.
  - Why ink preserving: bitmap fonts were never reduced by software; they
    were redrawn by hand at each size. When a one-color image had to be
    reduced anyway, the usual approach (a common default) was to keep a
    pixel lit if any of the pixels merged into it had ink, because taking
    one pixel from each block (nearest neighbor) loses thin strokes. The
    settings are named Soft and Hard, rather than a bitmap's Linear and
    Nearest, because a Hard text object is not always drawn with nearest
    neighbor: it is ink preserving when reduced, and it is drawn with
    RotSprite when rotated.
  - In the file, a scale that is not a whole number is stored as a
    decimal, and `smooth` is written only when it is true (Soft).
- **Moving** a text object is done by clicking or dragging its own pixels.
- **A text object can have several lines.** `Enter` starts a new line in
  the same text object; `Backspace` at the start of a line joins that line
  to the previous one. `←` and `→` move along the text, `↑` and `↓` move
  between lines, and `Home` and `End` move to the start and end of a line.
  `Ctrl+←` and `Ctrl+→` jump to the start of the previous word and of the
  next word; `Ctrl+Home` and `Ctrl+End` jump to the start and end of the
  text.
- **Characters are selected** with `Shift` and any of those cursor keys,
  starting from the cursor's position. Selected characters are drawn like
  the block cursor, cell by cell, and do not blink. Typing replaces them
  (as do `Enter` and a character from the character map); `Backspace` and
  `Del` remove them; a cursor key pressed without `Shift` clears the
  selection. Replacing the selected characters is one undo step. Screen:
  `select_in_text`.
- **The mouse while typing.** A click inside the text object being edited
  places the cursor on the clicked character; `Shift`+click selects from
  the cursor to the clicked character; dragging selects every character
  dragged over, including both ends. A double-click selects a word (or a
  run of spaces) within its line; a triple-click selects the entire text,
  every line. With the Select tool, three quick clicks on a text object
  select it, start editing it, and select all of its text, ready to be
  typed over. A click with the Text tool on an existing text object places
  the cursor where it was clicked, not at the end. The exception is a
  rotated text object: it is shown unrotated while it is being edited, so
  the cursor goes at the end. A click outside the text object ends typing.
- **The clipboard keys while typing** act on the text and do not end
  typing. `Ctrl+A` selects the entire text. `Ctrl+C` copies the selected
  characters to the system clipboard as text, and `Ctrl+X` cuts them; when
  no characters are selected, these keys do nothing. `Ctrl+V` inserts the
  text on the system clipboard at the cursor, replacing any selected
  characters, as one undo step; it never pastes an object there. While
  the system clipboard still holds the picture that Pixel Deck copied,
  `Ctrl+V` types nothing.
- **Typing ends** with `Esc`, a click anywhere else, or a key or command
  that cannot run while typing, and **it leaves the text object
  selected**: a second `Esc` clears the selection, as it does everywhere.
  `Esc` with the Text tool also switches to the Select tool, so the text
  object shows its handles, as a picture does when drawing in it ends
  (section 6, Levels); `Enter` resumes typing in it. A click elsewhere
  still does what that click normally does (it selects the object under
  the pointer, or nothing). A text object with nothing typed in it is not
  kept, so in that case nothing is selected. While the Text tool is active
  and the text object is still selected, the Object menu applies to that
  text object, not to the next one. Screens: `typing_text`,
  `typing_next_line`.
- **The menu bar while typing.** `Alt` shows the menu bar and typing
  continues; a click on the bar also lets typing continue. Typing ends only
  when the chosen menu command cannot run while typing. As a result,
  Object > Character map works from the menu bar and keeps the cursor
  where it was.
- **Undo while typing** undoes one word at a time, and typing continues.
  Each typed word is one undo step, both during typing and afterward.
  When the undo removes the first word of a new text object, typing
  continues in an empty text object at the same place, with the same
  style. `Ctrl+Y` brings the word back.
- **A rotated or mirrored text object** is shown upright while it is being
  edited, and it is shown rotated again when typing ends and in every undo
  step. When typing changes a
  rotated text object, one point of the upright text object stays on the
  same slide pixel. For a left-aligned text object, this point is the
  top-left corner. For a centered text object, it is the middle of the
  top edge. For a right-aligned text object, it is the top-right corner.
  The rotation is applied about the new center. At a rotation that is not a quarter
  rotation, the pixels are rasterized again. A pixel at the edge of a
  character can change.
- **Double-clicking a text object** with the Select tool (a second click
  on the same text object within 400 ms and 2 px of the first) starts
  editing it, with the cursor on the clicked character. In a rotated text
  object, which is shown upright while it is being edited, the cursor goes
  at the end.
- **Editing an existing text object** (`Enter` on a selected text object,
  Edit te**x**t, or a click on the `↵` mark beside it, section 12.2): the
  block cursor sits on a character, and that character shows through in
  the colors of the slide behind it. `Left` and `Right` move along the
  text. Screen: `edit_text`.
- **The character map** (`F2`, or Character **m**ap... in the Object menu
  and in a text object's right-click menu) shows every character of the
  text object's font, drawn in that font, 24 per row, or as many as fit on
  the screen for a font with wide cells. `Enter` types the highlighted
  character, and the map stays open for the next character; `Esc` closes
  it. In the menu bar, the entry is grayed out unless a text object is
  selected or being edited. Screen: `pick_character`.

### 7.1 Fonts

All fonts are 1-bit bitmap fonts, never anti-aliased (a Soft text object
blends the font's pixels when it draws them, section 7). The font picker
lists them from smallest to largest, by cell height, then width, then name.

**Names and cells.** As is customary for pixel-art fonts, a font is named
by the size of its capitals' ink: the width of the widest capital by the
height of the capitals (a `Q`'s tail or a `J` that dips below the baseline
does not count). The picker shows each font's cell at the right of its
row: the grid its letters sit on, including the blank column and rows
between letters, as `cell:4x6`; a proportional font, whose letters each
have their own width, shows `height:13`. The colons of every row line up,
on every page (`pickers/font.py`, `cell_note`). For example, Tiny 3x5
draws its capitals in 3x5 pixels on a 4x6 cell, and Typewriter 6x6 has
short capitals in a tall cell, with room above and below for accents,
ascenders and descenders. The file keys (`tiny4x6`, `lcd` ...) are what a
deck stores, so a label can change without affecting any deck. The
numbers in a file key are not the numbers in the font's label. The key
`fixed5x7`, for example, is the font labeled Fixed 4x6, whose cell is
5x7, and the key `tiny4x6` is the font labeled Tiny 3x5. Screens:
`pick_font`, `pick_font_page_2`, `pick_font_page_3`.

| Key | Font | Cell | Origin |
|---|---|---|---|
| `1` | Nano 3x5 | 4x6 | Assembled for Pixel Deck from a public-domain 3x5 font (CC0: capitals, digits, some punctuation, and its smaller capitals for c m n o s w), Tiny 3x5 and Tiny Caps 3x5, plus glyphs drawn for it; source `fonts/nano.bdf` |
| `2` | Tiny 3x5 | 4x6 | A public-domain fixed-width bitmap font, 4x6 cell |
| `3` | Tiny Caps 3x5 | 4x6 | Hand-drawn, capitals only |
| `4` | Fixed 4x6 | 5x7 | A public-domain fixed-width bitmap font, 5x7 cell |
| `5` | Fixed 5x6 | 5x8 | A public-domain fixed-width bitmap font, 5x8 cell |
| `6` | Calculator 5x7 | 6x8 | Drawn for a calculator display, with Latin-1, Greek, superscripts and subscripts, and math symbols; its source is `fonts/calculator.bdf` (below) |
| `7` | LCD 5x7 | 6x8 | The classic 5x7 dot-matrix character set |
| `8` | Sans 5x6 | height 8 | A small proportional sans-serif text face, printable ASCII. Drawn for Pixel Deck, every glyph made pixel by pixel; source `fonts/sans8.bdf` |
| `9` | Arcade 7x7 | 8x8 | Modeled on the lettering of 1980s arcade games; capitals only, falling back to Micro for other glyphs |
| `0` | Console 7x7 | 8x8 | A PC text-mode font, 8x8, with line and box drawing characters (public domain) |
| `A` | Micro 7x7 | 8x8 | Modeled on the system font of an 8-bit home computer |
| `B` | Fixed 5x7 | 6x10 | A public-domain fixed-width bitmap font, 6x10 cell |
| `C` | Typewriter 6x6 | 6x11 | A typewriter-style bitmap font; its notice is in `pixeldeck/data/fonts/NOTICES.txt` |
| `D` | Condensed 5x10 | height 12 | A tall, narrow sans-serif with one-pixel strokes, printable ASCII. Drawn for Pixel Deck, every glyph made pixel by pixel; source `fonts/condensed.bdf` |
| `E` | Fixed 5x9 | 6x13 | A public-domain fixed-width bitmap font, 6x13 cell, a common terminal font |
| `F` | Fixed 6x9 | 7x13 | A public-domain fixed-width bitmap font, 7x13 cell |
| `G` | Italic 9x7 | height 13 | A cursive italic, leaning one pixel every three rows, with Latin-1 letters. Drawn for Pixel Deck, every glyph made pixel by pixel; source `fonts/italic.bdf` |
| `H` | Sans Bold 8 | height 13 | A bold, proportional sans-serif bitmap font; its notice is in `NOTICES.txt` |
| `I` | Serif 9x8 | height 14 | A serif text face, with Latin-1 letters and ¡ ¿ « » ° ©. Drawn for Pixel Deck, every glyph made pixel by pixel; source `fonts/serif.bdf` |
| `J` | Fixed 8x10 | 9x15 | A public-domain fixed-width bitmap font, 9x15 cell |
| `K` | Typewriter 9x9 | 9x15 | A typewriter-style bitmap font; its notice is in `NOTICES.txt` |
| `L` | Console 7x10 | 8x16 | A PC text-mode font, 8x16, with line and box drawing characters; its notice is in `NOTICES.txt` |
| `M` | Display 19x16 | height 22 | A large, bold geometric sans-serif for titles, printable ASCII. Drawn for Pixel Deck, every glyph made pixel by pixel; source `fonts/display.bdf` |

**Lines of a text object.** The lines of a text object are one cell apart,
scaled, so by default the letters of one line rest on those of the next:
the descenders of g j p q y may touch the capitals below. Each text object
has its own **space between lines** (`line_gap`), in slide pixels, from -8
to 32, 0 by default, set on the Spacing row of the Text style box (section
7.3). The gap is never scaled: at 2x or at 1.5x, a gap of 3 is 3 pixels,
added after scaling, line by line, so the letters keep their own grid.
Below 0 the lines overlap (a later line is drawn over an earlier one), but
a line never starts above the previous line: at most, the gap brings it up
to one pixel below the top of that line. A text object of n lines is n
cells tall, scaled, plus n - 1 gaps, and a single line is exactly as tall
as its cell; nothing is added above the first line or below the last.
Everything based on a text object's lines follows this rule: its bounding
box; its drawing, Soft or Hard, at any scale and at any angle; the cursor
and the selected characters during typing; placing the cursor with a click
(the gap belongs to the line above it); the web page; and the exports.
When a Soft text object with spaced lines is rotated, it is stretched line
by line and then rotated as a whole. A rotated Hard text object enlarges
each line separately and samples all of its lines in a single step. The
interface keeps its own row spacing. A new text object takes the line
spacing of the last text object that was styled, just as it takes that
object's font and scale. In the deck file, the spacing is written only
when it is not 0. Screen: `text_line_gap`.

The program's own interface is drawn in two fonts:

- **Calculator 5x7** for the menu bar, the menus (drop-down and
  right-click), the title menu, the hint line, the status readout, the
  corner notes and the tags next to the pointer; new text objects also
  start in this font. It has the cell and metrics of LCD 5x7; its
  descenders (g j p q y) drop into the cell's eighth row, within the
  9-pixel rows of the menus.
- **Nano 3x5** for everything in a box: the choosers, the Outline and Text
  style boxes, the dialogs, the help boxes, Search help, the command bar
  and present mode's card of keys (`ui/boxtext.py`). The dialogs are the
  file and slide lists, the questions and messages, Preferences and the
  one-line prompts. This way, the boxes cover less of the slide
  underneath. In a box, lines of text are 7 pixels
  apart, list rows are 8 pixels apart, and fields and buttons are 9 pixels
  high; hints are 6 pixels apart.
- **Every box is drawn the same way** (`box_panel` and `box_foot` in
  `ui/boxtext.py`; nothing else draws a heading or a footer). Its heading
  is a band 7 pixels high, with one row above its capitals and one row
  below. At the left of the band are a mark (`?` for help, `!` for an
  error) and the title, in the strongest ink; at the right are dim words
  (the hex code, `4 stops`, a folder) or keys, ending clear of the grip;
  and directly under the band there is always a rule. The box's keys, at
  its foot, have a rule across the box above them, one row of space above
  the capitals of the first line, and one row below the last line. There
  is one row of space between a rule and whatever is next to it.
- **Lists in a box all work the same way** (`ScrollBar` and `Clicks` in
  `ui/boxtext.py`): the file lists, the slide and frame lists, Search
  help, the character map, the font picker and the text of a help box. A
  click selects a row; a double-click (a second press on the same row
  within 400 ms, as on the slide) opens it, as `Enter` does: it opens a
  folder, a slide or a topic, types a character, or keeps a font. Two slow
  clicks are two separate selections. The mouse wheel scrolls a list three
  rows per notch, wherever the pointer is in the box, without changing the
  selected row. Pressing the scroll bar moves the thumb to that point, and
  dragging the thumb makes it follow the pointer anywhere until the mouse
  button is released. The keys that move the selected row scroll it back
  into view; a click never scrolls, so the row stays under the pointer for
  a second click.
- **One page step, in every list** (`ui/listview.py`, `ListView`): `PgUp`
  and `PgDn` move the selected row by the number of visible rows minus
  one, so that the last row seen stays in view (in the character map, by
  the number of visible rows of characters minus one); `Home` and `End` go
  to the first and last row. The font picker's `PgUp` and `PgDn` move one
  page at a time, each page starting with the last font of the previous
  page; its `Home` and `End` select the first and last font. The text of a
  help box scrolls the same way.
- **`Home` and `End` wherever the arrows move through items:** in a menu
  they highlight the first and last entry (a gray entry too, as the arrows
  do), in the title menu the first and last entry that can be chosen, and
  in a box of rows the first and last row, changing no value. Where the
  arrows choose as they move, `Home` and `End` choose the first and last
  item too: the color chooser's swatches (in the row that has the keys),
  the dither patterns, and the fonts. No hint line shows them; the
  keyboard shortcuts help topic mentions them once.
- **Nothing is done to a row that is not visible.** The wheel and the
  scroll bar can scroll the selected row out of view. A key that acts on
  that row (`Enter`; in the slide and frame lists, also their letter keys
  and `Ctrl+↑↓`) then only scrolls the row back into view; pressed again,
  it acts. So `R` in the slide list never removes a slide that is not on
  the screen, and `Enter` in Open never goes up a folder through a `../`
  row that has been scrolled out of view.
- **Nothing in a box is drawn over its neighbor or outside the box**
  (`shortened` in `ui/boxtext.py`, `wrap` in `ui/widgets.py`). A name too
  long for its space is shortened with `...`. A file name is shortened in
  the middle, keeping its start and the last characters before its
  extension (`Quart...ob).pdeck`), so that it stops short of its note. A
  slide's title is shortened at its end, short of its transition. A folder
  path in a heading is shortened at its start, keeping the end of the path
  and leaving the title whole. A text field shows the part that contains
  the cursor. In a question or a message, a word longer than a line (a
  file name without spaces) is broken at the end of the line. Screen:
  `open_deck_long_names`.
- **Paragraphs.** In a help box, each line of a topic in
  `data/help/help.txt` is a paragraph, followed by an empty line before
  the next paragraph; what a grayed-out entry needs to explain belongs in
  the first paragraph of its help.
- **Selection is shown the same way in every box.** Selected text (a list
  row, a field, a button) is filled: blue in the part that has the keys,
  gray elsewhere. A selected picture (a swatch, a dither pattern, a width
  or dash sample, a color rectangle or strip, a radio button's dot, a
  check mark), which a fill would hide, is ringed or marked instead:
  **white** for what is selected, **yellow** for what the keys currently
  change (the rectangle, strip or value box that the arrow keys move, the
  choice in the row that has the keys, the swatch the arrow keys are on,
  the custom slot being edited, the drawing color that every change
  applies to, the dither pattern). A part that has the keys and holds
  pictures (the swatches) is framed in blue, one row clear of everything.

A test requires every character the interface draws to exist in its font
(`tests/unit/test_bdf.py`): every string of the program in Calculator 5x7,
and every string of the boxes and the help text in Nano 3x5.

**Fonts kept as BDF.** Calculator 5x7, Nano 3x5 and the five fonts drawn
for Pixel Deck (Sans 5x6, Condensed 5x10, Italic 9x7, Serif 9x8, Display
19x16) are kept in this project as BDF 2.1 files, such as
`fonts/calculator.bdf` and `fonts/nano.bdf`. BDF is the standard
plain-text bitmap font format, which FontForge, Bits'N'Picas, the X11
tools and any text editor can read and write. The BDF file is the font's
source. The five fonts drawn for Pixel Deck are proportional
(`SPACING "P"`), each with its own line height, and every BDF uses Unicode
code points. Calculator 5x7 follows these conventions: Unicode code points
(`CHARSET_REGISTRY "ISO10646"`), `FONT_ASCENT 7` and `FONT_DESCENT 1` (an
8-pixel line), a 6-pixel `DWIDTH` for every glyph (`SPACING "C"`), a tight
bounding box per glyph, glyph names `uniXXXX`, and `DEFAULT_CHAR` U+FFFD,
the box shown for a missing character. Two calculator glyphs have no
standard code point and are placed in the private-use area: U+E01A
(superscript minus one) and U+E01B (superscript decimal point). After an
edit, the command `python3
devtools/bdf.py fonts/calculator.bdf calculator "calculator display"`
writes Pixel Deck's font file and its index entry, with the label
following the naming rule; a test fails while the two differ. The font
came from the author's earlier calculator program and now evolves here
independently; the dash, the bullet and the four small triangles were
added from LCD 5x7 for the interface. Nano 3x5 was assembled glyph by
glyph from a public-domain 3x5 font (CC0), Tiny 3x5 and Tiny Caps 3x5,
with some glyphs drawn specifically for it; the header of its BDF records
where each glyph came from. The glyphs drawn for it are: the four arrows
(`←↑→↓`; `↑` and `↓` are 3 pixels wide, and `←` and `→` are 4, so the
program puts one pixel between two arrows that are side by side in a key,
section 12); a check mark (`✓`); a `6` with a full
top row, so that it is not mistaken for a `b` (although it differs by
only one pixel from `8` and from `5`); an `r` whose arm rises a row; and
an `l` that is a stem with a foot to the right (`.#. .#. .#. .#. .##`), so
that it differs from the `1` and `pitch-v11` and `pitch-vl1` can be told
apart in a file list. Its cell is 4x6 (`FONT_ASCENT 5`, `FONT_DESCENT 1`),
its x-height is 4 rows, and its `DEFAULT_CHAR` is `?`; the tail of the q
reaches into the blank column on purpose.

### 7.2 Font picker

- Each row shows the font's name drawn in that font, its key, and its
  cell or height at the right. A name that is wider in its own letters
  than the name of Typewriter 9x9 (126 pixels), which is true only of
  Display 19x16, shows its words in its own letters and its size after
  them in the box's letters (`Display` big, `19x16` small), so no font
  makes the box wider. The box is exactly as wide as the widest full name
  needs in order to end clear of its note, and a test holds every row to
  that width.
- The list is longer than the screen, so it has a scroll bar and pages
  (`PgUp/PgDn:page`), each page starting with the last font of the
  previous page (section 12, One page step). `Home` and `End` select the
  first and last font. A font keeps the same key on every page.
- Heading: `Ctrl+Shift+arrows:scale 4x4`, showing the current scale.
- It opens over the Text style box, from that box (`F`, `Space` on the
  Font row, or a click on the font).
- Screens: `pick_font`, `pick_font_page_2`, `pick_font_page_3`.

### 7.3 The Text style box

Object > Text **s**tyle... opens one box for a text object's style: its
color, font, scale, line spacing, pixels and alignment. Each change is
shown on the slide immediately, as the Outline box (section 8.3) does for
an outline. Edit te**x**t and Character **m**ap... are entries in the
Object menu itself.

- **Rows:** Color (a swatch and its hex code, with its alpha when the
  color is not solid), Font (its name, framed), Width and Height (the
  horizontal and vertical scale, `-  2  +  x`, from 1/16 to 16, section
  7), Spacing (the space between lines in slide pixels, `-  0  +  px`, -8
  to 32, section 7), Pixels (Soft, Hard) and Justify (left, center,
  right, each drawn as three lines aligned that way). A group of text
  objects has only the Color row; the next text object (below) has no
  Justify row. The current Pixels and Justify choices are framed, in
  yellow while the row has the keys and in white otherwise. Each value's
  unit (`x`, `px`) stands in its own column at the right.
- **Keys:** `↑↓` (or `Tab`) select a row, and its name becomes blue; `←→`
  select along the row, stopping at the ends. On the Color row, `←→` step
  through the deck's most recent colors and then its custom colors, in
  the order of the color chooser's two rows of swatches (section 8.1),
  each color once. The alpha stays as it is, unless the color is fully
  transparent: then the new color is solid. A color that is not among
  them steps to the first color (`→`) or the last (`←`). On the Font row,
  `←→` step through the fonts in the font picker's order. `W`, `H`, `S`, `P` and `J`
  jump to their rows, and `Ctrl+Shift`+arrows change the scale from any
  row. `C`, or a click on the color's swatch, opens the color chooser over
  the box (`TEXT COLOR`), and a click on its hex code opens the chooser
  with the hex code being typed (section 8.1); `F`, or a click on the font, opens the font picker over
  it (section 7.2), which also sets the scale. `Space` on the Color or Font
  row opens that row's chooser too, as in the Replace color box. `Enter`
  always keeps the changes, on every row. `Esc` in either one
  restores the previous value and returns to the box. A click on `-`, `+`
  or an alignment selects it.
- **Only what was changed is applied:** on several text objects, a new
  scale leaves each object's font unchanged. `Enter` keeps every change as
  one undo step; `Esc` reverts every change. The box's font, scale, line
  spacing and pixels setting become those of the next text object.
- With the Text tool active and nothing selected, the box sets the next
  text object's color, font, scale, line spacing and pixels setting
  (section 11.1).
- Hint lines: `↑↓:row ←→:choose`, `C:color F:font Space:open`,
  `Enter:ok Esc:cancel ?:help`.
- Screen: `pick_text`.

## 8. Color

- Color is 24-bit RGB plus 8-bit alpha everywhere.
- There is no enforced palette. A limited, indexed look is something the
  author maintains by habit, helped by the color chooser's memory.

### 8.1 Color chooser

- **A hue and saturation rectangle, and two strips.** Hue runs from 0 to
  360 left to right across an 84 by 30 rectangle, and saturation from 0 to
  255 bottom to top, drawn at full brightness; a ring (black, white
  inside, with the color's own pixel left in its center) marks the color.
  Beside the rectangle are a brightness strip (the color's hue and
  saturation, from full brightness at the top to black) and an alpha strip
  (the color over a checkerboard, solid at the top), each with a knob
  across it. A click sets the value, and a drag keeps setting it wherever
  the pointer goes, so the ends of each range, 0 and the maximum, can
  always be reached; the steps in between, finer than the pixels, are made
  with the arrow keys. The chooser keeps its own hue, saturation and
  brightness: a step that rounds to the same red, green and blue still
  moves the ring, and a gray (no hue) or black (no saturation either)
  keeps the previous values, so brightening black brings back the color
  being mixed. When the brightness is 0, a click, a drag or an arrow key
  in the rectangle also sets the brightness to the maximum, because no hue
  or saturation shows in black. At brightness 0, the rectangle is drawn at
  a third of its brightness (`BLACK_HUES`), so that it reads as black
  while its hues still show. A click, a drag or an arrow key that leaves
  the hue, saturation and brightness as they were changes nothing, so it
  does not make a transparent color solid. These values are recalculated from the color when it is
  changed some other way (a typed value or hex code, a swatch, the
  eyedropper).
- **A row of values**, R G B A, each 0 to 255 in a box under the
  rectangle. Each box is dark, with a dim frame, as a field looks when it
  is not being typed in, to show that it can be typed in.
- **A typed value.** A click on a value's box, or a digit typed while the
  rectangle, a strip or the row of values has the keys (the digit goes
  into the box selected in the row), makes the box a field: blue, empty,
  with a block cursor, the same way the hex readout becomes a field
  (below). The row of values gets the keys, on that box. Up to three
  digits can be typed, and a digit that would make the value more than
  255 is not accepted; the color changes as each digit is typed.
  `Backspace` removes a digit. `Enter` stops typing and keeps the value,
  and the chooser stays open, so a second `Enter` means OK; `Esc` stops
  typing and restores the color from before typing began; a click
  elsewhere keeps what was typed. `Tab` and `→` keep the value and move on
  to type in the next box (`R` after `A`), and `Shift+Tab` and `←` move to
  the previous box; `↑` and `↓` keep the value and step it by one, as the
  row's arrow keys do. The transparency exception (below) applies: a red,
  green or blue value makes a transparent color solid. While typing, the
  first hint line says `0-9:0 to 255  Esc:stop`. Screen:
  `pick_color_value`.
- A hex readout (`# 50AAE6 C8`, with a space after the `#`, which would
  otherwise crowd the first digit) sits at the right of the heading, in a
  dark well to show that it can be typed in, ending clear of the grip.
  Next to it is a preview on a checkerboard background so that alpha is
  visible: one square of the color.
- **A typed hex code.** `#`, or a click on the readout, makes the readout
  a blue field in which a hex code is typed after a `#`, with a block
  cursor. Only hex digits are accepted, up to eight, shown in capitals
  whatever case is typed; letters are digits there, not the chooser's
  shortcut keys (`E` is not the eyedropper). Six digits (`FF6B2C`) set the
  color as soon as the sixth digit is typed, keeping its alpha (or making
  it solid if it was transparent, the exception below); eight digits
  (`FF6B2C80`) set the alpha too; three digits (`F6B`, meaning `FF66BB`)
  take effect when typing ends. `Backspace` removes a digit. `Enter` stops
  typing and keeps the color, and the chooser stays open for adjustment,
  so a second `Enter` means OK; `Esc` stops typing and restores the color
  from before typing began, and the chooser stays open in this case too;
  a click elsewhere stops typing and keeps what was typed. `Ctrl+V` in the
  chooser takes a hex code from the clipboard, with or without its `#`,
  and anything else on the clipboard is ignored. While typing, the first
  hint line says `0-9 A-F:hex  Esc:stop` (and not `Tab:next`, which does
  nothing in a hex code). Artists keep palettes as hex codes. Screen:
  `pick_color_hex`. No chooser shows a new-versus-old preview: `Esc` is
  the way back to the previous color.
- **Two rows of swatches**, MOST RECENT and CUSTOM. There is no row of the
  slide's most-used colors, because counting the colors on a slide cannot
  distinguish the colors the author chose from those that came in with a
  picture. A color that is already on the slide is picked with the
  eyedropper, `E`. Each row has sixteen slots, all of them always drawn:
  7-pixel squares whose gray rings touch, like a palette grid. A slot with
  no color is a dim checkerboard (dimmer than the checkerboard that shows
  a transparent color), so in a new deck most of the slots are empty. At
  most one swatch is ringed, in yellow: the custom slot being edited, or
  the MOST RECENT swatch that the arrow keys are on.
  - **MOST RECENT**: the colors most recently chosen anywhere in the deck,
    newest first, each listed once. A color is added when it is chosen in
    a chooser with `Enter` (`Esc` adds nothing) and then used, that is,
    when a change that is kept puts it on a slide, in an object's style,
    in drawn pixels or in a background. A color chosen for something on
    the slide is used immediately; a drawing color is used once something
    drawn in it is kept; a drawing color that is never drawn with is never
    added. Adding the color is part of that change's undo step, so undo
    removes the color again along with the change, and a deck whose
    changes are all undone is unchanged. A color removed by undo counts as
    chosen but not yet used again: once it is drawn with again, it is
    added again. Only red, green and blue are stored (choosing the swatch
    keeps the current alpha, as every swatch does); a fully transparent
    color is never added.
  - **CUSTOM**: sixteen slots that the author fills, never changed by
    anything else; each color stays in the slot where it was placed. One
    rule applies: **the slot ringed in yellow is the slot being edited,
    whether it is empty or filled**, and the row's name, also in yellow,
    reads `EDITING SLOT 3` in place of `CUSTOM`. The slot follows every
    change to the color (the rectangle, the strips, typed values or hex
    code, the eyedropper), whichever part has the keys. It remains the
    slot being edited, still ringed, when the keys move elsewhere, and
    when the keys return to the swatches they land on that slot, so that
    nothing needs to be crossed to reach it again.
    - A click on a filled slot, or moving the arrow keys onto it, takes
      its color and edits that slot. A click on an empty slot puts the
      current color there and edits that slot. Moving the arrow keys onto
      an empty slot edits it without filling it: the slot is filled at the
      first change to the color, or at `+`, so arrow keys moving across
      the row fill no slots.
    - A palette can be built either way: select a slot, then mix its
      color; or mix a color, then press `+` (or click an empty slot).
    - `+` assigns the color to the slot being edited, or, when no slot is
      being edited, to the first empty slot, which is then edited. `Del`
      (or `Backspace`) deletes the color of the slot being edited, and
      that slot is then no longer edited. Both keys work whichever part
      has the keys. Beside the row's name, the box shows `Del:Delete`
      while a filled slot is being edited, `+:Assign` while an empty slot
      is being edited (`pick_custom_empty_slot`), and nothing while no
      slot is being edited.
    - Editing ends when a MOST RECENT swatch is selected, the slot being
      edited is clicked again, `Del` is pressed, or the other of two
      colors is selected (with `O`, `I`, a click on the sample, a square
      or a mouse button, or `X`).
    `Enter` and `Esc`
    both leave the slots as they are: the slots belong to the deck and are
    not part of what the chooser changes on the slide. Changing them is
    not an undo step either: undo and redo leave them unchanged. Changing
    them does change the deck, which then has unsaved changes. (If `Esc`
    restored the slots, it would discard a palette set up in a chooser
    that was then canceled.) So a custom color that is taken and then
    adjusted for one object also changes its slot, unless another swatch
    is selected first; this is intended.
  - MOST RECENT and CUSTOM belong to the deck: they are saved in its file
    (section 5) and restored with it, and an opened deck shows its own.
    They are not a program setting.
- The chooser's parts, in `Tab` order the rectangle, the brightness strip,
  the alpha strip, the row of values and the swatches (plus the drawing
  colors' two squares, below), follow the rule of every dialog with parts
  (section 11.5). `Tab` moves the keys between them; the
  part that has the keys takes the arrow keys and shows that it has them
  (the rectangle's or a strip's frame in yellow; the selected value's box
  and letter in yellow; the swatches framed in blue, with a single line
  one row clear of the box's border and of the swatches); and a click on
  any part gives it the keys. Rectangle: `←→:hue`, `↑↓:saturation`.
  Strips: `↑↓:brightness`, `↑↓:alpha`. Values: `←→:channel`,
  `↑↓:value`. Each step is 1, or 16 with `Shift`. Swatches:
  `←→` move along a row, `↑↓` from row to row (wrapping around from
  CUSTOM to MOST RECENT). Always shown: `E:eyedropper`, `#:hex`, and on
  the last line `Enter:ok`, `Esc:cancel`, `?:help`.
- **One chooser, three forms.** The chooser edits one color or two. Its
  preview, in the square at the top right, shows which form it has:
  - **One color**, shown as a single square: a line, a text object, a
    background, an open polygon, lines and text objects selected together,
    and the colors in other boxes. The heading names the color: `LINE COLOR`,
    `OUTLINE COLOR`, `TEXT COLOR`, and so on (`pick_line_color`,
    `pick_text_color`).
  - **The two drawing colors**, shown as two overlapping squares (below).
  - **A shape's outline and interior**, shown as a sample of the shape,
    for a rectangle, circle or closed polygon. The heading names the
    color that the keys change, `OUTLINE COLOR` or `INTERIOR COLOR`
    (`pick_color`, `pick_circle_outline`). The Outline box's color
    (section 8.3) opens this form too. A selection gets this form when it
    has at least one rectangle, circle or closed polygon, counting the
    members of groups (the table below). The sample then has the shape of
    the selected shapes, or of a rectangle when they differ.
- **The shape sample** is 23 by 23 pixels, with an outline 3 pixels wide:
  a square, a circle, or for a polygon a house shape with vertical sides,
  a flat base and a 45 degree roof that ends in a single pixel. A thin
  line, one pixel wide, separates the outline from the interior, so that
  both can be clicked when their colors are similar or identical. The
  line covers every interior pixel that shares a side with an outline
  pixel. Counting sides only, and not corners, gives a diagonal line with
  no doubled pixels. The line is black. It is white when the outline and
  the interior are both dark, which means a brightness (`luma_int`) below
  64 out of 255. A missing or fully transparent color does not count, so
  the outline of a hollow shape decides alone. A click on the outline
  selects the outline, and a click on the thin line or inside it selects
  the interior. `O` selects the outline and `I` the interior. The sample
  is not a `Tab` stop. `X` swaps the outline and the interior. Only what
  was changed is applied: on several shapes, changing the outline leaves
  each shape's interior unchanged.
- **The left button sets the selected color. The right button selects
  the second color and sets it.** The selected color is the color that
  the keys change: the foreground or the background, the outline or the
  interior. The second color is the background or the interior. This
  applies to the rectangle, the strips, the swatches, the no color swatch
  and the eyedropper. The heading, the ring and the values therefore
  always show the color that the mouse changes. A click on a square or on
  the sample, `O`, `I`, and `←` or `→` while the squares have the keys
  select a color without changing it. A click on a value or on the
  readout leaves the selection unchanged. With one color, both buttons
  set it.
- **The color selected first** is always the same: the foreground in a
  chooser of the drawing colors, and the outline in a chooser of a shape's
  colors.
  - Drawing does not change the choice: the Pencil draws in the
    foreground with the left button and in the background with the right
    button, whichever color the chooser selects.
  - Interior > Color... selects the interior.
  - While a chooser is kept open, the color that the user selected stays
    selected when the chooser follows the selection to other objects.
- **Lines of keys.** The chooser that `C` opens (below) starts with the
  Keep open check box, followed by `E:eyedropper  #:hex`, and then the
  active part's keys and `Tab:next`. The drawing colors add
  `Right-click:background  X:swap`. The shape form adds
  `O:outline  I:interior  X:swap` and `Right-click:interior  N:none`. The
  last line is `Enter:ok  Esc:cancel  ?:help`. The one-color form has no
  room for `N:none` beside the check box, but `N` and the no color swatch
  still work. A chooser opened from another box has no check box: its
  first line is the active part's keys, then `E:eyedropper  #:hex`, with
  `N:none` for one color, then the lines of its form. The chooser is 140
  pixels wide. It is 121 pixels high for the drawing colors, 128 for a
  shape and 114 for one color.
- **No color** (section 5.2) is alpha 0, on the alpha strip. When the
  chooser is opened on a fill or outline that does not exist (a hollow
  shape's fill), it starts fully transparent, `# FFFFFF 00`, and `Enter`
  with nothing changed leaves the fill or outline as it was; a swatch or a
  red, green or blue value makes the color solid (the exception below).
  While alpha is 0, the rectangle and the brightness strip show their
  colors at half strength over the alpha strip's checkerboard
  (`CLEAR_HUES`), over a darker checkerboard when the brightness is also
  0, and the R, G and B letters and numbers are dim, so that a transparent color never looks
  like the white its numbers would produce. The ring and the knob stay
  where the color is, and the part that has the keys is yellow as usual.
  Screen: `pick_hollow_fill`.
- Screens: `pick_color`, `pick_color_value`, `pick_drawing_colors`,
  `pick_text_color`.
- **The eyedropper (`E`)**: everything except the slide is hidden,
  including the chooser, any other box, the selection's marks and the
  readout, so that the slide is seen alone and every pixel can be
  reached. The pointer becomes the eyedropper, and a tag next to it shows
  the color under it. The tag sits below and to the right of the
  pointer's tip. Where the right edge of the screen is too close, the tag
  moves to the left of the tip; where the bottom edge is too close, it
  moves above the tip, on the left. In the bottom-left corner, it moves
  above the tip and to the right of the pipette. The tag never covers the
  tip or the pipette, so the pixel being picked always shows. The tag
  shows no color outside the screen, in the black bars of a display that
  is not 16:9, where a click picks nothing. The hint line follows the
  rules of section 12.1: it moves to the top-left corner when the pointer
  comes within 8 px of it or the tag comes within 8 px of it, and returns
  home once the pointer is 24 px clear of home.
  A click picks the color seen at that point, just as `Ctrl`+click picks
  it. `PgUp`/`PgDn` show other slides, so any pixel of any slide can be
  picked. A color from outside Pixel Deck must come in as a picture: take
  a screenshot of a small patch, paste it, then pick the color from the
  slide (or type the color as a hex code, `#`). `Esc` goes back.
  Screen: `pick_from_screen`.

- **`C`, Tools > Colors... and Interior > Color... are one command.** They
  open the chooser for what `C` colors at that moment, or give a
  kept-open chooser the keys. Interior > Color... also selects the
  interior. The first row of this table that applies decides what `C`
  colors:

  | Situation | What `C` colors |
  |---|---|
  | Select pixels has selected pixels | The selected pixels: Tools > Select pixels > Fill with color... (section 6), a chooser of one color without Keep open |
  | The Pencil or the Floodfill tool is active | The drawing colors |
  | Every selected object is a text object | One color: the text color |
  | The selection has at least one rectangle, circle or closed polygon | The outline and the interior. The outline color goes to every selected object that has an outline, a line color or a text color. The interior color goes to every selected object that has an interior, and makes the interior a plain color (section 8.2). Bitmaps and GIFs keep their colors. The chooser selects the remembered color (above) |
  | The selection has lines or open polygons, and perhaps text objects, but no shape | One color: `LINE COLOR` for lines alone, `OUTLINE COLOR` with text objects. The text objects take the color too |
  | Nothing is selected, and the Rectangle, Circle or Polygon tool is active | The next shape's outline and interior (section 11.1) |
  | Nothing is selected, and the Line or Text tool is active | One color: the color of the next line or text object |
  | Anything else: nothing selected, or only bitmaps and GIFs | The drawing colors |

  When several objects are selected, the chooser decides what to show
  color by color. If every selected object that has the color (the
  outline, line or text color, or the interior) has the same value, the
  chooser shows that value. Otherwise it shows a drawing color: the
  foreground for the outline, line or text color, and the background for
  the interior. Only the colors that the user changes are applied, so
  `Enter` with nothing changed changes nothing. The Color rows of the
  Outline box and the Text style box show colors the same way.

  Interior > Color... skips the rows for the Pencil and the Floodfill
  tool, so that it reaches the selected shapes whichever tool is active.
  While a text object is being typed, `C` types the letter. Using the same key
  for all of these actions is deliberate.
- **The drawing colors** are shown as two overlapping squares in place of
  one: the foreground in front, the background behind. `X` swaps the two
  colors; its hint is `X:swap`. Screen: `pick_drawing_colors`.
- **The drawing colors are the next object's colors.** The foreground is
  the next object's outline, line or text color, and the background is
  the next shape's interior. A transparent background is a hollow
  interior. Choosing a color for anything sets the matching drawing
  color: for the drawing colors, the next object, or selected objects of
  any kind. Nothing else changes them, so restyling a shape's width or
  dashes does not. Drawing an object that has no
  interior, such as a line or a text object, leaves the background as it
  is. These colors belong to the session and not to the deck, so choosing
  them is never an undo step.
- **Keep open.** The chooser that `C` opens has a check box, `Keep open`,
  at the left of the first line of its keys. A chooser opened from
  another box has none, and neither does Fill with color.... The check
  box stays in the same place whether it is checked or not, so a second
  click there unchecks it. It is drawn as the box, then the words, with
  the `K` lit, as a check box is drawn everywhere (not as a key and a
  colon, as a hint is). `K` or a click checks it. When it is checked, the
  chooser stays open while the user works on the slide: it sits beside
  the editor rather than in front of it, the only box that does
  (section 16). In that state:
  - **It follows what `C` would color.** While the keys belong to the
    slide, the chooser applies the table above continuously. It changes
    form when the user selects another object, changes tools, changes
    slides, or uses undo and redo. It shows the colors as they currently
    are, whatever changes them: `Ctrl`+click with the Pencil, `X` on the
    slide, or a pick in another box. While a text object is being typed,
    the chooser shows that text object's color, `TEXT COLOR`. Screen:
    `colors_kept_shape`.
  - **The keys belong to the slide** while the slide is the last thing
    clicked, exactly as when no chooser is open: the tool keys, the arrow
    keys, `+` and `-`, `Del`, `Esc`, held `Space`, and `Alt`.
  - **A click on the chooser, or `C`, gives the chooser the keys** and
    starts a visit. The click can be anywhere on the chooser, including a
    swatch, the rectangle, a strip, a square, the sample, a value, the
    readout, the check box or its heading. The arrow keys then continue
    from the clicked part (along the swatches, up the strip) as in any
    chooser. A click on the chooser while a text object is being typed
    finishes typing first. The text object stays selected, and the visit
    colors it. A rectangle or strip that is being dragged stays with the
    chooser wherever the pointer goes. A press on the chooser draws
    nothing on the slide. A stroke that begins on the slide belongs to
    the slide and passes under the chooser.
  - **The drawing colors and the next object's colors are in use as soon
    as they are chosen**: there is nothing left for `Enter` to accept.
    Whatever was chosen before the box was checked is in use from the
    moment it is checked.
  - **The colors of selected objects** show as a preview during the
    visit. `Enter` keeps them as one undo step and gives the keys back to
    the slide, and the chooser stays open. A click on the slide keeps
    them as one undo step before the click acts. The click then acts as
    usual: it can select another object, and the chooser then shows that
    object's colors. One undo step returns the objects to the colors they
    had before the visit, however many colors were tried. The colors
    chosen during the visit join MOST RECENT in the same undo step.
  - **`Esc` reverts the visit and closes the chooser.** The drawing colors
    and the next object's colors return to what they were when the visit
    started, and the preview of selected objects is dropped. To revert a
    color and keep the chooser open, the user presses `Enter` and then
    `Ctrl+Z`. The eyedropper leaves the keys with the chooser.
  - **A value or a hex code being typed** (after a click on a value's box
    or on the readout) ends with `Enter`, and the chooser keeps the keys;
    a second `Enter` gives them to the slide.
  - **It is shorter**: all lines of keys but one are removed. That line
    has the check box at its left. At its right, it shows
    `Enter:ok  Esc:close` while the keys belong to the chooser
    (`Enter:ok  Esc:stop` while something is being typed), and `C:colors`
    while they belong to the slide. (`?:help` has no room there; `?` works
    as usual.) Every form is 140 by 100 pixels and has the same layout,
    so nothing moves when the chooser changes form.
  - **The chooser shows who has the keys**: while they belong to the
    slide, the chooser's heading has no band and its title is dim, as are
    its letters and numbers (`R` `G` `B` `A`, the four values, the check
    box and its words); nothing in it is highlighted as having the keys.
    Its colors are shown as usual: the rectangle, the strips, the squares
    and the swatches.
  - **It is hidden** while another box (any chooser, dialog or question)
    or the title menu is open, so that only one chooser shows at a time,
    and it returns to where it was afterward. Menus and help open over it.
    The pointer over the chooser is the arrow (four arrows on its
    heading), and around it the pointer is the tool's. The hint line and
    the readout stay clear of it (section 12.1). It is shown again after
    presenting, and holding `Space` previews the slide without it.
  - A drawing color chosen in it is added to MOST RECENT once it is drawn
    with, as with every chosen color.
  - Unchecking the box (with a click, or with `K` while the chooser has
    the keys) makes it an ordinary chooser again: in front, with all its
    lines of keys, and with `Enter` and `Esc` closing it. Every chooser
    opens with the box unchecked.
  - Screens: `colors_kept_open`, `colors_kept_keys`, `colors_kept_shape`.
- With the keys on the swatches, the arrow keys select a swatch, keeping
  the current alpha. A chooser changes nothing until a value is changed.
- One exception to keeping the alpha: a fully transparent color becomes
  solid when it is given a red, green or blue value, a swatch or a pixel
  picked from the screen, since otherwise nothing of the newly chosen
  color would be visible. (The background drawing color starts out fully
  transparent.) Setting A to 0 makes it transparent again.

### 8.2 Dither fills

- Sixteen two-color patterns, each on its own key (`1`-`9`, `0`, `A`-`F`):
  solid, seven ordered-dither densities, horizontal lines, vertical lines,
  two diagonals, grid, cross, brick, weave.
- A dithered fill only ever contains its two colors.
- A new interior color, chosen with Interior > Color... or `C`, makes the
  interior a plain color. The pattern becomes solid, and a gradient is
  removed. This also applies to the next shape. A new outline color
  keeps the pattern.
- `G` and `H` open the color chooser for the first and second color;
  `X:swap` exchanges them.
- `Tab` moves the keys from the patterns to color 1, then to color 2, and
  back to the patterns (`Shift+Tab` goes the other way). On the patterns,
  the arrows choose a pattern, and `Home` and `End` choose the first and
  last. The color that has the keys is blue in the heading, and the
  chosen pattern's ring is then white instead of yellow. On a color, `←→`
  step it through the deck's most recent colors and then its custom
  colors (section 7.3), and `Space` opens the color chooser for it.
- Hint lines: `Arrows:pattern Tab:next` while the patterns have the keys,
  `←→:color Space:open Tab:next` while a color has them, then
  `Enter:ok Esc:cancel ?:help`.
- Screen: `pick_dither`.
- **Interior > Gradient...** opens the Gradient box (section 10,
  Background) for the interiors of the selected rectangles, circles and
  closed polygons, or for the next shape when a drawing tool is active
  and nothing is selected. It starts from their gradient, or from their
  interior color and their dither's second color (else their outline
  color). The gradient runs from one edge of the shape to the opposite
  edge. When a shape is rotated or flipped, its gradient rotates or flips
  with it: rotating a shape clockwise by n degrees subtracts n from the
  gradient's angle, and flipping it mirrors the angle. Interior >
  Color... and Interior > Dither... replace the gradient, and a change to
  the outline keeps it. A new shape takes the gradient of the last shape
  styled, as it takes its dither. Screen: `pick_gradient_interior`.

### 8.3 The Outline box

Object > Out**l**ine... (**L**ine... when everything it applies to is a
line or an open polygon) opens one box for the outline: its color, width,
dashes and arrow ends. Each change is shown on the slide immediately.

- **Rows:** Color (a swatch and its hex code, with its alpha when the
  color is not solid), Width (`1` to `6`,
  each with a bar of that thickness), Dashes (solid, dotted, dashed, long
  dash) and Arrows (none, end, start, both), each choice drawn as a
  sample. A row that does not apply to the selection is left out: a
  rectangle or circle has no Arrows row. The current choice in each row is
  framed, in yellow in the row that has the keys and in white in the
  others.
- **Keys:** `↑↓` (or `Tab`) select a row, and its name becomes blue; `←→`
  select along the row (Width stops at 1 and 6; the other rows wrap
  around). On the Color row, `←→` step through the deck's most recent
  colors and then its custom colors, as in the Text style box (section
  7.3). A row's hot letter (`W`, `D`, `A`) jumps to it, and `Home` and
  `End` go to the first and last row. `C`, `Space` on the Color row, or a click
  on the color's swatch opens the color chooser over the box: for a
  rectangle, circle or closed polygon, the chooser of the outline and
  interior (section 8.1), which also sets the interior; otherwise, the
  chooser of one color. A click on the hex code opens the same chooser
  with the hex code being typed. `Esc` there restores the color and
  returns to the box. A click on a choice selects it.
- **Only what was changed is applied:** on several objects, a new width
  leaves each object's dashes and arrow ends unchanged. `Enter` keeps
  every change as one undo step; `Esc` reverts every change.
- With a drawing tool active and nothing selected, the box sets the next
  object's outline (section 11.1).
- Hint lines: `↑↓:row ←→:choose Space:open`, `Enter:ok Esc:cancel ?:help`.
- Screens: `pick_outline_line`, `pick_outline_shape`.

## 9. Bitmaps, GIFs and the clipboard

- File > Import... (`Ctrl+I`) opens a keyboard-first file list titled
  SELECT IMAGE OR GIF FILE. It lists PNG, GIF and JPEG files with their
  sizes, and shows a preview of the highlighted file and its frame count.
  Folders are listed first, in yellow. Screen: `import_image`.
- The list opens in the folder that the last picture was imported from
  (by Import or as a background image). The program remembers that
  folder between runs (`import_folder` in `prefs.json`, section 11). If
  no folder is remembered, or the remembered folder no longer exists, the
  list opens in the folder the program was started from.
- The same file list is used for Open, Save as, choosing a background
  image, and the five exports (File > Export: PNGs, GIF, PDF, HTML and
  Image). When a picture or slide is too large for the preview, the
  preview shows it at 1/N of its size, each preview pixel being the
  average of the N x N pixels it represents, with the note `1/4 averaged`.
  A preview exists to give an accurate impression of the entire picture,
  which matters more there than keeping whole pixels: a dither shows as
  the tone it produces, and a thin line is not lost. Every preview is
  reduced this way: the file lists' previews (JPEGs included), the slide
  list's and the frame list's. (The 50% view is not a preview and follows
  its own rule, section 5.)
  Each preview pixel represents exactly N x N pixels, whatever the size.
  The fewer than N columns and rows left over are dropped, half on each
  side, so a 251x150 picture is previewed as 83x50 from columns 1 to 249.
  A preview pixel that represented 3.01 pixels would blur and clash with
  a dither or a pixel grid; dropping the leftovers costs less than one
  pixel of the preview. Screens:
  `background_image`, `open_deck`, `save_as`, `export_pngs`, `export_gif`, `export_html`.
  File lists sort by name, ignoring the file extension.
- An imported PNG, or a one-frame GIF, becomes a **bitmap**: an object of
  pixels in any colors, which the pencil can draw in (section 6). When a
  bitmap is given a second frame (Image > Add frame, section 9.1), it
  becomes a GIF. A picture that is larger than the slide, or that has
  many colors, goes through the PICTURE box first (below).
- **JPEG files** (`.jpg`, `.jpeg`) import as photos (below) and can serve
  as background images when the Pillow package is installed. Pillow is the
  only software outside Python that the program can use, and it is
  optional. Without it, the file list still shows JPEGs with their sizes,
  the preview says `needs Pillow`, and choosing a JPEG shows: `photo.jpg is a JPEG, and Pixel
  Deck needs Pillow to read JPEG files. <how to get it>, then start Pixel
  Deck again, or convert the picture to PNG. Nothing was added.` How to get
  it: on Windows, run Pixel Deck's installer again and accept its offer to
  install Pillow; on other systems, install the system's package
  (`python3-pil` on Debian and Ubuntu, `python3-pillow` on Fedora) or run
  the installer again, which offers to install it. The message never suggests `pip install Pillow`, because current
  Linux systems refuse it. Pillow is only ever asked to open a JPEG (with
  its JPEG and MPO readers), never to identify what kind of file a file
  is.
- A JPEG is converted to pixels on import and stored in the deck as a
  PNG, so opening a deck never requires Pillow. It is imported upright
  (the camera's record of which way up the photo was taken is followed).
  A JPEG larger than the slide is scaled to the size chosen on the
  PICTURE box's Size row (below), by default the largest size that fits
  within 320x180, at whatever ratio that requires. Each pixel is the
  average of the source pixels it covers: a photograph has far more
  pixels than a slide can show, it has no pixel grid of its own to
  preserve, and averaging keeps its noise out of its palette. So a
  4000x3000 JPEG is imported as 240x180, and so is a 640x480 one. (The
  file list's preview is averaged too, like every preview.)
- **An incoming picture** (`pixels/incoming.py`) is a picture pasted from
  another program or imported (a PNG, a one-frame GIF, a JPEG). It is
  analyzed immediately as it comes in:
  - **Transparency:** none, full transparency only (each pixel either
    fully transparent or solid, as in a sprite), or partial transparency
    (smooth edges, shadows).
  - **Number of colors:** 256 or fewer, counted exactly (fully
    transparent pixels do not count as a color), or more. A JPEG file
    always counts as having more: its colors are never exact, and `auto`
    recovers the original colors (a JPEG of four flat colors has about
    200 colors after its compression noise).
  - **Whether it is enlarged pixel art,** if it is larger than the slide:
    every N x N block is a single color. The test is exact. The blocks
    start at the picture's top-left corner, and every pixel of a block
    equals the block's top-left pixel. The test tries the largest N
    first. The Size row then offers the original size of the pixel art,
    1/N, first, and the box starts at that size (below). If 1/N is the
    only size, nothing is asked, and the picture comes in at 1/N. A
    picture that already fits the slide comes in unchanged, whatever its
    blocks (a 16x16 picture of one color is not pixel art enlarged 16
    times).
  The analysis decides how the picture comes in:
  - **256 colors or fewer** (an indexed PNG, pixel art, a diagram, most
    screenshots of programs), with no transparency or full transparency
    only: the picture is reduced without blending, each pixel taking the
    most central color of the block it represents (as at `auto`, below),
    so no color appears that the picture did not have, and it comes in as
    a **bitmap**. Checking Blend in the box averages it instead (useful
    for a dithered picture, whose tone would otherwise be lost); that
    creates new colors, so it comes in as a photo, with its colors chosen
    in the box.
  - **More colors, opaque** (a photograph, a gradient): the picture is
    averaged and comes in as a **photo**, with its colors chosen in the
    box.
  - **More colors, with transparency:** the picture is averaged, weighted
    by transparency, and comes in as a **bitmap** in all its colors, with
    its transparency kept. No palette is offered: a photo has no
    transparency, and a palette has no partially transparent pixels.
  - A picture that fits the slide and comes in as a bitmap is added
    immediately, with no questions. Every other picture is placed on the
    slide immediately and the PICTURE box opens beside it (below).
  - **An animated GIF** that fits the slide comes in unchanged, with no
    questions. A larger animated GIF is placed on the slide immediately,
    and the PICTURE box for a GIF opens beside it (below).
- **The progress box** (`editor/working.py`). Reading a large picture,
  analyzing it and reducing it can take seconds (about three seconds for
  a 12-megapixel PNG, in pure Python), so this work runs in a separate
  thread while the program keeps drawing. Once the work has taken a third
  of a second, a box shows its progress, as near the pointer as possible:
  `PICTURE` above a line saying what is being read (`reading pasted`,
  `reading scan.png`), a progress bar with its percentage, and
  `Esc:cancel`. Esc stops the work and nothing is added; other keys wait
  until the work finishes. Quick work shows no box. Screen:
  `picture_working`.
- **The PICTURE box.** An incoming picture (above), or a JPEG chosen as a
  background image, is placed on the slide immediately (an import in the
  middle of the slide; a paste there too, or with its top-left corner at
  the click for Paste here), and the `PICTURE` box opens as near the
  pointer as possible without covering it. The box also opens for a
  photo already on the slide (below). Every change shows on the slide
  immediately, pixel for pixel. Under the box's heading, a gray line
  describes the incoming picture: `pasted 1920x1080, 23 colors`, `photo.jpg
  200x120, many colors`, `pasted 400x300, transparent`; for a photo
  opened again, `photo 200x120`; for a background, the file name. A row
  that does not apply to the picture is gray (the box keeps one layout):
  its name is gray, and the keys and the mouse skip it. The rows:
  - **Size**, for a picture larger than the slide: **fit** (the largest
    size that fits, keeping the aspect ratio, at whatever scale factor:
    `fit 240x180`), then **1/N** (the original size divided by the
    smallest whole number that makes it fit both ways: `1/17 237x177`),
    then **fill** (covering the slide, with the overhang trimmed evenly:
    `fill 320x180`). `←→` or a click on `-` and `+` steps through them. A
    size identical to an earlier one is not offered (1920x1080 has only
    fit). For pixel art enlarged N times (above), the first size is
    **1/N**, the original size of the pixel art (`1/3 200x200`), and a
    later size with the same width and height is left out. Each size is
    measured from the original picture and made from the original, not
    from another size. The
    row is gray, showing the size, for a picture that fits, a photo
    opened again and a background (`fill 320x180`).
  - **Blend**, for a picture of 256 colors or fewer: when unchecked, the
    picture keeps its colors and the color rows are gray; when checked,
    the picture is averaged as it is reduced, and the color rows apply.
  - **Colors**: the number of bits, `1 bit` to `16 bit` (2 to 65536
    colors), plus one step past 16, `full`, which keeps every color of the
    photograph. `-` and `+` sit beside it. To their right on the same row
    is a checkbox, **auto**: it uses the palette the picture was drawn in,
    detected from its pixels (below), instead of the bits. While auto is
    checked, the bits stay as they were, shown in gray, and anything that
    sets them (a digit, `+`, `-`, `←→` on the row, a click on `-` or `+`)
    unchecks auto and continues from the bits shown.
  - **B&W**, a checkbox for grays instead of colors.
  - **Dither**, a checkbox for Floyd-Steinberg dithering; when unchecked,
    each pixel takes its nearest color. At `auto` and at `full` the row is
    gray, the keys skip it and a click does nothing, because nothing is
    dithered there (at `full` every color is kept, so there is nothing to
    mix). The checkbox keeps its state for when other bits are chosen.
  Under the rows is one line. With fill chosen, the line says what fill
  trims: `fill: top and bottom trimmed` or `fill: sides trimmed`. While
  the color rows are gray, the line says what is kept: `keeps its 23
  colors` or `all colors, transparency kept`. While 1/N is chosen for
  pixel art enlarged 3 times, the line reads `3x3 blocks: 1/3 is
  lossless`. Otherwise, the line says how many colors there are, grays
  included: `black and white`, `4 gray levels`, `black, white and 6
  colors`, `249 colors` or `all colors`. In B&W, the line reads, for
  example, `16 gray levels`. At `auto`, the line says what was found:
  `auto: 16 colors`, or in B&W `auto: 12 gray levels`. Except at `auto`, the
  palette is built from the bits alone, never from the photograph, so the
  same bits always give the same colors. Where a well-known format has
  the same number of bits, the palette is that format; between those, the
  palettes follow the design of the 256 terminal colors, an even cube
  with a ramp of grays:
  - 1 bit: black and white. 2 bits: four grays, as in 2-bit grayscale.
  - 3 bits: RGB 1-1-1, the eight pure colors. 6 bits: RGB 2-2-2, 64
    colors. 9, 12 and 15 bits: RGB 3-3-3, 4-4-4 and 5-5-5. Each is an
    even cube.
  - 8 bits: the 256 terminal colors at their usual settings: 16 system
    colors, a 6x6x6 cube on the levels 0, 95, 135, 175, 215 and 255, and
    24 grays from 8 to 238. That makes 249 colors, since some system
    colors are also in the cube.
  - 16 bits: RGB565, with 32 levels of red and blue and 64 of green. Only
    8 of its colors are exact grays; a gray between them is tinted by at
    most half a level, which dithering evens out.
  - 4, 5, 7, 10, 11, 13 and 14 bits, which no format uses: an even cube
    with k levels on each of red, green and blue from 0 to 255, where k is
    the whole-number cube root of 2^bits, so black and white are two of
    its corners and its k grays are exact. Whatever the cube leaves of the
    2^bits colors goes to additional grays, spread evenly between the
    cube's own (10 bits: 10x10x10 + 24 grays). At 11 and 14 bits all 256
    grays are included before the 2^bits colors run out, so those
    palettes are smaller: 1972 and 15856 colors.
  - In B&W, 2^bits grays spaced evenly from black to white, at most the
    256 grays that exist; a pixel's gray is its brightness (Rec. 601
    weights).
  - The nearest color to a pixel is found by rounding each channel to its
    nearest level and, where the palette has grays besides the cube's,
    taking whichever is nearer: that result or the nearest gray (at 8
    bits, the nearest gray or system color). Dithering processes the rows
    alternately from the left and from the right, so its pattern does not
    run in diagonal streaks.
  Keys: `↑↓` (or `Tab`) choose a row, skipping gray rows, and the box
  opens with the keys on the first row that is not gray. `←→` step the
  size or the bits or toggle a checkbox, and so do `Space` and a click (on
  the Colors row, `Space` toggles `auto`). Digits type the bits from any
  row (`1` then `2` gives 12; a digit that does not make a valid number of
  bits starts over). `+` and `-` step the bits from any row. `A` checks or
  unchecks `auto` from any row. `S`, `L`, `C`, `B` and `D` jump to their
  rows. While the color rows are gray, the digits, `+`, `-` and `A` do
  nothing.
  `Enter` keeps the picture as one undo step (the picture is then
  selected, with the Select tool active); `Esc` removes the picture and
  changes nothing (when the box was opened again for a photo on the
  slide, the photo is left as it was).
  **Starting values:** `auto` if a palette is found in the picture,
  otherwise `full`, in every color; the size at fit, or at 1/N for pixel
  art enlarged N times; Blend unchecked.
  Nothing is remembered from one picture to the next (every picture is
  different). Hint lines: `↑↓:row
  ←→:choose`, `0-9:bits A:auto Space:check`, `Enter:ok Esc:cancel ?:help`.
  Screens: `jpeg_colors`, `jpeg_colors_auto`, `picture_pasted`,
  `picture_fill`.
- **The PICTURE box for a GIF.** An animated GIF that is imported or
  pasted and is larger than the slide is placed on the slide immediately,
  and the `PICTURE` box opens beside it, as for a still picture. The gray
  line under the heading describes the GIF: `pasted 600x600, 60 frames`.
  The box has one row:
  - **Size**: whole fractions of the GIF's size, `1/1 600x600`, `1/2
    300x300` and so on, down to the first fraction that fits the slide.
    When every frame is pixel art enlarged N times (the exact test
    above), the list continues to 1/N, even if a larger fraction
    already fits.
    A fraction that would make a side 0 pixels long is left out.
  - At 1/N, each frame keeps one pixel of each N x N block: the pixel at
    the block's center, or the pixel just past the center for an even N.
    A partial block at the right or bottom edge is left out. Every frame
    keeps the same pixel of each block, so no color appears that the
    frame did not have, and nothing flickers.
  - For pixel art enlarged N times, the row starts at 1/N. While 1/N is
    chosen, the line under the row reads `3x3 blocks: 1/3 is lossless`.
    For any other GIF, the row starts at the first fraction that fits the
    slide. At any other size, the line reads `keeps the colors of every
    frame`.
  - At 1/1, the GIF keeps its original file. At a smaller size,
    the GIF keeps its decimated frames and their times, as an edited GIF
    does.
  `←→` or a click on `-` and `+` steps the size. `Enter` keeps the GIF as
  one undo step. The GIF is then selected, and the Select tool is active.
  `Esc` removes the GIF and changes nothing. Hint lines: `←→:choose`,
  `Enter:ok Esc:cancel ?:help`. Screen: `picture_gif`.
- **Auto: the palette a picture was drawn in.** A picture drawn in a few
  colors (pixel art, a chart, a dithered scan) and saved as a JPEG comes
  back with every pixel slightly off its original color. `auto` (the
  checkbox on the Colors row) recovers those colors and shows the picture
  in them, with nothing to set.
  `pixels/autopal.py` implements it (and `pixels/fewcolors.py` handles a
  picture of few colors once its palette is found), in pure Python using
  only the standard library.
  - **What it examines, in two passes:** first, only how many pixels have
    each color, never where those pixels are, so a picture dithered all
    over, with no flat areas, is detected as reliably as a picture of flat
    fields; this pass finds the colors that many pixels share. Second, the
    pixels that match none of those colors, each in its location, which
    finds the rare colors (below).
  - **How:** every pixel's color is counted (not a sample: a color with
    few pixels in a large file would be missed) in brightness and two
    color differences (Y, Cb, Cr, which a JPEG stores separately), into
    cells 2 wide and from those into cells 4, 8 and 16 wide: one histogram
    at four scales. At each scale the cells are gathered into hills, each
    cell joining its fullest neighboring cell, and hills with no valley
    between them are merged. A hill's width is the JPEG's noise around its
    color; the noise is assumed to be bell-shaped (Gaussian), and
    distances are measured in noise widths. A hill is kept as a color only
    if it justifies its cost: the gain from the pixels it explains better
    must exceed the cost of an additional color (the Bayesian information
    criterion's penalty), so a few stray pixels never become a color, and
    what a JPEG smears along an edge counts as the edge's color, not as an
    extra color. The finest scale is chosen at which there are 2 to 256
    such colors with three quarters of the pixels close around them; then
    wider scales are used as long as only noise is lost. Each color is the
    median of its pixels, or 0 or 255 where a quarter of its pixels are
    clipped at that value. The module's comments give every number.
  - **Rare colors:** a star in a black sky, a firefly, or a lamp on a
    control panel has a few pixels, or just one, and forms no hill for the
    histogram to find (a rare color can be the point of a picture). So
    every pixel that matches none of the colors found is examined in its
    location. A JPEG moves a pixel far from every color in only two ways:
    by blending it with its neighbors (within 3 pixels), and by ringing
    from an edge within a block's width (8 pixels, or 16 for color stored
    at half size). A pixel that neither cause explains is a color in its
    own right, even a single pixel: either a new rare color, or a color
    the picture has elsewhere, if the pixel lies at least 0.6 of the way
    to that color from its surroundings (a JPEG keeps most of a lone
    pixel, but not all of it, so stars drawn white stay one color, and
    stars drawn half as bright stay another). The surrounding pixels that
    the lone pixel's own ringing disturbed are its fringe, and they take
    their surroundings' color. A field of one color with such pixels in it
    is a palette of that color and theirs. What cannot be distinguished,
    and is lost: a lone pixel on the edge between two colors, or a lone
    pixel fainter than a quarter of an edge's contrast within a block's
    width of that edge. A file that stores color at half size keeps a lone
    pixel's brightness and almost none of its hue (one red pixel,
    220,30,30, on blue, 30,60,200, becomes 46,61,188 in such a file): the
    pixel is shown in the color the file kept. This is pure Python: the
    time is spent on few pixels, and counting every pixel takes half a
    second at most.
  - **The picture in its palette:** each pixel takes the palette color
    nearest to it, measured in noise widths. Nothing is dithered. In B&W
    each color becomes its brightness.
  - **A photograph has no palette:** where no set of 2 to 256 colors is
    found, `auto` shows the picture as 16 bits does, undithered (without
    dithering, 8 bits breaks a sky into bands, and 16 bits is the palette
    closest to leaving a photograph unchanged). The line reads
    `auto: 65536 colors`.
  - **A JPEG larger than the slide** is not averaged first, which would
    blend its colors away. Instead, the palette is found from the file's
    own pixels, each pixel takes its palette color, and only then is the
    picture reduced to its import size, each pixel being the **most
    central color** of the block of pixels it represents: of the colors in
    the block, the color with the smallest total distance to the block's
    pixels (for grays, the median), so it is always a palette color and
    never a blend. Pixel art saved at 2, 4 or 8 times its size comes in as
    it was drawn. A fine dither loses its tone when reduced: a
    checkerboard of two colors becomes one of them. When a file has more
    than 5 source pixels across or down for each imported pixel, only 5
    are sampled, evenly spread, so a 12-megapixel file takes about as long
    as a 1-megapixel file.
  - **Known limitations:** a file that stores color at half size (most
    do) blends the hues of neighboring pixels. In flat fields that affects
    only the edges, which are assigned to their fields; in a picture
    dithered pixel by pixel it affects every pixel, and no palette is
    found (only the color counts are examined, and the box says nothing
    about it). Colors that are very similar, closer together than the
    noise is wide, come back as one color.
  - **What the deck stores:** the averaged picture, as for every photo,
    and alongside it the picture in its own palette, made when the JPEG is
    imported (even when other colors are chosen in the box, so that
    `auto` can be chosen later). For a photo without a palette picture
    (its file had no palette), the palette is searched for in the averaged
    picture instead.
- **A photo** is what Import makes of a JPEG: an object of its own kind.
  The status readout shows a selected photo as, for example,
  `PHOTO 200x120 SELECTED`. A photo keeps the picture as it
  was imported, along with its palette, and applies the palette whenever
  it is drawn, so its dithering always fits the size at which it is
  shown. (Dithering done once, at import, would break whenever the
  picture is resized.)
  - **A photo in a palette uses only that palette's colors, whatever is
    done to it.** A photo at 1 to 16 bits or at `auto` is always Nearest,
    and Linear is gray for it (Interpolation, below): blending would
    create colors its palette does not have. Only a photo at `full`, which
    keeps every color, can be Linear. Any action that puts a photo in a
    palette also makes it Nearest in the same step (choosing bits or
    `auto` in the PICTURE box for a Linear photo; opening a deck that
    held a Linear photo in a palette), so no Linear setting is left behind
    to reappear later.
  - At `auto`, in its own palette, it is never averaged or dithered: when
    reduced, each pixel is the most central color of the block it
    represents (above); when enlarged, it grows in blocks.
  - When reduced below its own pixel size, it is first averaged down,
    each pixel being the average of the pixels it covers, and then
    dithered at that size.
  - When enlarged, it is dithered at its own size and each pixel becomes a
    block, as every picture grows. (At `full` with Linear, it is enlarged
    smoothly instead.)
  - When mirrored or rotated by quarters, its pixels are moved unchanged,
    after dithering. When rotated to any other angle, it is first
    stretched and rotated in its own colors, in a single sampling pass
    (section 5.5: the pixel under each center, or, when reduced, the
    average of what each pixel covers), and its palette is applied last,
    so the dither is made for the pixels shown and is never rotated
    itself. (The dither is how a photo is displayed, not what it is. If
    the photo were dithered first, the pattern would lose some pixels and
    double others as it rotated, and read as noise.) Two cases follow the
    rules above:
    - When enlarged, it keeps its blocks: it is dithered at its own size,
      and each pixel shown is the block under that pixel's center.
    - At `auto`, nothing is dithered or blended. Each pixel is the palette
      picture's pixel under its center; when reduced, it is the most
      central color of the pixels it covers, just as an upright photo
      takes the most central color of its block, sampled at the grid of
      points used for averaging (section 5.5), so that no pixel is
      skipped. A pixel at the edge with more of its sample points off the
      picture than on it is transparent.

    A photo is dithered again for each new angle, which takes about a
    tenth of a second for a full slide; moving it costs nothing.
  - Resizing: the mouse can make it any size up to its own, since it is
    averaged and dithered again at whatever size it is shown and has no
    blocks to keep even. Dragging a corner keeps its aspect ratio (the
    same factor across and down, relative to its own size); dragging a
    side changes that axis alone. Larger than its own pixel size, it is
    limited to whole multiples, as a bitmap is (each of its pixels is then
    a block), unless it is at `full` and Linear. `Ctrl` stretches it
    freely, and while a corner is dragged the hint line says `Ctrl:stretch
    ?:help`. Untransform returns it to its own size, upright (section
    5.5).
  - While it is moved, nudged, mirrored or rotated by quarters, it is not
    dithered again. It is dithered again only when it is resized, when its
    colors change, or when it is rotated to an angle that is not a multiple
    of 90 degrees.
  - **Choosing its colors again:** `Enter`, a double-click with the Select
    tool, or Object > Image > **Photo colors...** opens the PICTURE box
    for the selected photo (one photo only), at its current colors.
  - **A photo cannot be drawn in.** Object > Image > **Convert to bitmap**
    converts each selected photo to a bitmap that looks exactly the same,
    with the same position, size, rotation and mirroring. (A photo whose
    colors are computed for the pixels shown after rotating, above, has no
    upright pixels that look the same: its bitmap is the pixels it shows,
    upright, in the bounding box they fill. What the author saw is what
    is kept.) Choosing the Pencil or the Floodfill tool while a photo is
    selected first asks, in a box: `CONVERT TO BITMAP?`
    `A photo cannot be edited. Convert it to a bitmap to edit it.` with **Convert**
    (the answer `Enter` gives; the tool is then ready to draw in the
    bitmap) and **Keep photo** (also `Esc`: returns to the Select tool
    with nothing changed). `Ctrl+Z` after converting makes it a photo
    again and returns to the Select tool, without asking again. An undo
    or a redo never asks the question. When an undo or a redo brings back
    a selected photo while the Pencil or the Floodfill tool is active, the
    Select tool becomes active. Replace
    color and Edit frames are gray for a photo, and their help says to
    convert it first. (The author is told before a photo stops being a
    photo.)
    Screen: `convert_to_bitmap`.
  - Edit > Copy as bitmap copies what the photo shows as a bitmap, to
    paste and draw in, leaving the photo unchanged. Copy and Paste give a
    photo.
  - **A photo's colors are not added to the color chooser's memory:**
    none of them joins MOST RECENT (section 8.1), because nobody chose
    them. The same holds for the colors of a JPEG background.
  - A JPEG chosen as a background image covers the slide: it is scaled to
    the size that just covers 320x180 (smaller, with each pixel an
    average, or larger, smoothly), and the overhang is trimmed evenly
    around its middle, so a photograph of any shape fills the slide once,
    with no seam. (A PNG or GIF background is a tile and is repeated,
    section 10.) Its palette is applied once, in the box: a background is
    never resized afterwards. At `auto` the palette is found from the
    file's own pixels, as for an import, and the picture is scaled to
    cover the slide in that palette.
- Animated GIFs stay GIFs. They play in the editor exactly as in present
  mode, so the editor shows what the audience will see; each GIF's clock
  starts when its slide appears. Hold stops a GIF on one of its frames.
- GIF playback has four settings: Loop, Play once or Ping-pong; a speed,
  where each step faster or slower doubles or halves it, up to four steps
  each way (`+` and `-` on a selected GIF); Hold, which is Off or one of
  the GIF's frames; and Start, which is Immediately or a click: Click 1,
  Click 2 and so on. All four are set in the GIF playback box (section
  9.2); Hold can also be set from the frames (section 9.1, Hold on this
  frame).
- **A GIF that starts on a click** waits on its first frame in present
  mode until an advance starts it: the first advance on the slide starts
  Click 1, the second starts Click 2, and so on (section 10). The preview
  (`Space` held) shows it waiting too, and an advance starts it there
  (section 3). In the editor and in every export but Export HTML, it
  plays as soon as its slide appears, as any GIF does.
- **Each slide numbers its click GIFs 1, 2, 3** and so on, with no
  repeats and no gaps. The count covers every GIF on the slide, including
  the GIFs inside groups. A GIF whose Hold is on never plays, so it has
  no number: turning Hold on sets its Start to Immediately.
  - Changing a GIF's number moves the other GIFs along, as when an item
    is moved in a list. When Click 3 is changed to Click 1, the GIF that
    was Click 1 becomes Click 2, and the GIF that was Click 2 becomes
    Click 3. When a GIF is set to Immediately, each higher number moves
    down by one to close the gap.
  - After any other change to the deck, each slide's numbers are put back
    in order, as part of the same undo step (`starts.tidied`, called by
    `Session.commit`). When a GIF is removed, each higher number moves
    down by one to close the gap. A GIF that is new on
    the slide (pasted, duplicated or moved there from another slide) goes
    to the end of the order, and several new GIFs keep their own order
    among themselves. Grouping and ungrouping keep the numbers.
  - A deck read from a file with repeated numbers or gaps is put in order
    by number; GIFs with the same number go in stacking order, bottom
    first. In the deck file, Start is the GIF's `start`: 0 for
    Immediately, and n for Click n. As with `hold`, a value with a
    fraction is truncated to a whole number, and a value below 1 means
    Immediately.
- **A held GIF shows its held frame everywhere it appears:** in the
  editor, in present mode, on the web page (Export HTML, where it is a
  still picture) and in the slides exported as pictures (Export PNGs and
  PDF, which show every other GIF on its first frame); Export GIF writes
  that frame alone. While its frames are being edited, it shows the frame
  being edited, as any GIF does. A GIF holds a particular frame, not a
  position: it holds the same frame when frames are added, removed or
  moved before it, and plays again when that frame is removed or when the
  GIF is left with one frame. In the deck file, Hold is the GIF's `hold`,
  a number: 0 for Off and n for frame n. A `hold` of `true` or `false` is
  read as frame 1 or Off (section 5).
- Untransform returns a bitmap or GIF to its native size, where each of
  its pixels covers exactly one slide pixel, makes it upright and
  unmirrored, and removes its distortion (section 5.5).
- **Export GIF** (in the File menu, the Object menu and the GIF's
  right-click menu) writes the selected GIF to a separate file (section
  11.5). A deck's GIFs play in a deck exported as a web page (Export
  HTML, section 11.5) just as they play in present mode: each from when
  its slide appears or from its click, with its playback mode, its speed
  and its held frame.
- Resizing a bitmap never blurs it, unless its Interpolation is Linear.
  Screen: `resize_gif`.
- **A bitmap or GIF is resized by whole numbers**, as a text object is
  scaled: dragging a corner gives a whole multiple of its own size, or a
  whole fraction of it (1/2, 1/3, ...), the same across and down; dragging
  a side does the same on that axis alone, leaving the other axis
  unchanged. This keeps its pixels square, or evenly oblong, and all the
  same size. When reduced, it keeps every second, third, ... pixel,
  blending none. Holding `Ctrl` while dragging allows any size. A bitmap
  already at an odd size stays that way until it is resized.
  - **While it is dragged**, so that a short drag never looks as if it
    did nothing: its walls follow the pointer (the twinkling outline and
    the grabber on it), while the picture shows the size it will snap to.
    A tag beyond the corner being dragged gives the scale the walls are
    at, relative to its own size, to one decimal place: across for a side
    wall (`1.3x`), down for the top or bottom wall, and both at a corner
    (`1.3x 1.2x`). The tag is Nano letters in a one-pixel outline, both
    50% gray, on black in Dark mode and on white in Light mode. The status
    readout says `INTEGER SCALING MODE`. With `Ctrl` held, none of this
    appears: the walls and the picture move together, and the tag gives
    the size, as for any object. A group resizes freely, whatever it
    contains.
- **Interpolation** (Object > Image, and the Image submenu of a bitmap's
  or GIF's right-click menu) is either Nearest, as above, or Linear. With
  Linear, when a picture is reduced, each new pixel is the average of the
  source pixels it covers, weighted by how much of each it covers; when
  it is enlarged, each new pixel is interpolated between the nearest
  source pixels across and down (bilinear). Colors are weighted by their
  alpha, so a transparent pixel contributes no color. A Linear bitmap or
  GIF has no blocks to keep even, so dragging resizes it freely, without
  `Ctrl`. When rotated, a Linear picture is blended the same way and its
  edge is soft; a Nearest picture takes the pixel under each center
  (section 5.5).
  Linear is for a picture that may take any color: a bitmap, a GIF, or a
  photo at `full`. For a photo in a palette, Linear is gray in both the
  Object menu and the right-click menu, and its help explains why;
  Nearest is marked. (A right-click menu leaves out commands that do not
  apply, section 11.4; an option within a set of choices is the
  exception, shown gray beside an option that applies, so that the
  entire set is visible.) With several pictures selected, Linear is set
  on those that can be blended.
  The file stores the setting only when it is Linear.
- **Distort** (Object > Transform, and the Transform submenu of the
  right-click menu of a bitmap, GIF or photo) gives the picture four
  corner handles. The picture is stretched to fit the 4-sided polygon
  defined by the corner handles (section 5.5). The Interpolation setting
  applies to a distorted picture as it does to a rotated picture: Nearest
  uses nearest-neighbor interpolation, and Linear blends.
  - Every frame of a distorted GIF is stretched to fit the same polygon.
    The GIF's frames are edited upright (section 9.1). Export GIF writes
    the GIF's source pixels, which are not distorted (section 11.5). A
    bitmap that becomes a GIF keeps its `quad`. A GIF that is left with
    one frame and becomes a bitmap also keeps its `quad`.
  - A distorted photo is resampled in its source colors, and its palette
    is applied last. The dither pattern is therefore generated for the
    pixels shown, as for a rotated photo (above). Where the photo is
    shown smaller, it is supersampled. Elsewhere it uses nearest-neighbor
    interpolation, or bilinear interpolation for a photo at `full` with
    Linear. A photo at `auto` is neither dithered nor blended: it uses
    nearest-neighbor interpolation on the palette picture. A distorted
    photo is dithered again at each step of a drag of a corner handle, a
    side or a wall, and at each new angle that is not a multiple of 90
    degrees. The photo is not dithered again while it is moved, mirrored
    or rotated by quarters.
  - Convert to bitmap converts a distorted photo to a bitmap of the
    pixels shown, upright, in their bounding box, as for a rotated
    photo. The bitmap is not distorted.
  - Every export renders a distorted picture as the slide does (PNGs,
    PDF, HTML and Export image).
- **Crop to slide** (Object > Image, and the Image submenu of a
  picture's right-click menu) removes the pixels of each selected bitmap,
  GIF or photo that lie outside the slide.
  - A pixel that lies partly on the slide is kept. Every remaining pixel
    stays where it was, so the slide shows the picture as before. A
    stretched picture keeps its stretch, and a bitmap or GIF with Tools >
    Mirror turned on keeps its folds where they were on the slide.
  - Every frame of a GIF is cropped in the same way, and the GIF then
    keeps its own frames, as an edited GIF does. A photo keeps its palette
    settings. The photo also has a picture in the palette that it was
    drawn in, and the crop also crops that picture in the same way.
  - A photo in a palette is dithered again after the crop, so its dither
    pattern can change slightly. With Linear interpolation, the pixels
    along the cut edge can change slightly too.
  - The command is gray unless a selected picture lies partly outside the
    slide and partly on it. A picture that is rotated, mirrored or
    distorted is not cropped. A photo has no `pin` (section 5.5), so a
    photo is cropped only when whole numbers place the cropped photo
    exactly. A photo at its own size or at a whole multiple of it always
    qualifies.
  - The crop is one undo step. It works at 1x and in the 50% view. The
    50% view shows what lies outside the slide, so the user can drag the
    picture there until the wanted part lies on the slide, and then crop
    the picture.
  - After the PICTURE box for a GIF (above), a GIF can still be larger
    than the slide. For example, a 600x600 GIF of 3x3 blocks is 200x200
    at 1/3. Crop to slide then makes the GIF 200x180.
- **Replace color** (`Shift+R`, Object > Image, and the Image submenu of
  a bitmap's or GIF's right-click menu) opens a box that changes every
  pixel of one exact color to another color, in the selected bitmaps and
  in every frame of the selected GIFs at once. Its rows are **F**rom and
  **T**o, each a color. `↑↓` (or `Tab`) choose a row. The chosen row's
  name is then shown in blue. `←→` step the row's color through the
  deck's most recent colors and then its custom colors (section 7.3).
  `F` and `T` choose their own row. `C`, `Space` or a click on the row's
  swatch opens the color chooser over the box for that row. A click on
  the row's hex code opens the color chooser, ready for the user to type
  the hex code. From starts as the left button's drawing color. To
  starts as the right button's drawing color. Transparent counts as one
  color. A line under the rows says how many pixels change
  (`212 pixels`, `no pixels`). The box stays open after Apply, so that
  the user can replace several colors in turn.
  - **The eyedropper is active while the box is open.** Outside the box,
    the pointer is the eyedropper, and the color chooser's eyedropper tag
    (section 7.3) shows the color that a click picks. A left-click sets
    the highlighted row to that color. The box stays open and the same
    row stays highlighted.
  - **From picks the exact color of the selected picture's own pixel**,
    including its alpha, so the picked color is always in the picture. A
    fully transparent pixel picks Transparent. Where another object covers
    the picture, and outside the picture, From picks the color that
    appears on the slide. To always picks the color that appears on the
    slide. With Preview checked, the eyedropper still reads the colors
    that the slide has without the change.
  - **Preview** is a check box at the right end of the From row. `P` or a
    click checks and unchecks it. The slide shows the change only while
    Preview is checked. Preview is unchecked each time the box opens.
    Apply does not change the setting.
  - **Apply** is a button under Preview, at the right end of the To row.
    `A` or a click makes the change as one undo step, whether or not
    Preview is checked. The box stays open, and both colors stay as they
    are. The From row is highlighted, so that the next click on the slide
    picks the next color to replace. The line under the rows says how many
    pixels were changed (`212 replaced`) until a color changes.
  - **Apply is gray when there is nothing to change:** when no pixel has
    the From color, or when From and To are the same color. `A` and a
    click on the button then do nothing.
  - **`Ctrl+Z` undoes the last Apply operation** while the box is open.
    From and To return to the colors of that Apply operation, so Apply can
    make the same change again. Preview is unchecked, because the preview
    would otherwise show the same change again and hide the undo. `Ctrl+Z`
    in the box never undoes a step from before the box opened.

  `Enter` applies the current change, if there is a change to make, and
  closes the box. `Esc` closes the box without applying the current
  change. Changes that were already applied stay. The box works while a
  GIF's frames are being edited, without ending the editing. Hint lines:
  `↑↓:row ←→:color Space:open`, `Enter:ok Esc:cancel ?:help`. While there
  is an applied change that `Ctrl+Z` can undo, the second line says
  `Esc:close` instead of `Esc:cancel`. Screen: `pick_recolor`.

  When no bitmap or GIF is selected, the command is gray, and `Shift+R`
  activates the Rectangle tool, as `R` does.
- **Draw outline** (`Shift+O`, Object > Image, and the Image submenu of a
  bitmap's or GIF's right-click menu) opens a box that draws an outline
  around the art in the selected bitmaps and in every frame of the
  selected GIFs. The art is every pixel that is not fully transparent.
  - **The outline is one of the picture's own pixels wide.** A fully
    transparent pixel becomes part of the outline if it shares an edge
    with a pixel of the art. A pixel that touches the art only at a corner
    stays transparent. The art itself does not change.
  - **An enclosed hole is outlined only if at least one of its pixels
    stays transparent.** Otherwise, the hole is left as it is. A hole is
    an area of transparent pixels, joined edge to edge, that the art
    separates from the outside of the picture.
  - **The picture grows by one pixel** on each side where the outline lies
    outside the picture. Every pixel that the picture had stays where it
    is on the slide. All frames of a GIF grow together.
  - **The box has one row, Color**, which starts as black. The row, the
    eyedropper and the Preview check box work as in the Replace color box.
    The eyedropper picks the color that appears on the slide. Preview
    is checked each time the box opens.
  - **The command is gray while pixels are selected** with Select pixels,
    because the outline always goes around the art of the entire picture.
    `Shift+O` then activates Select pixels with the Lasso shape, as `O`
    does.

  `Enter` draws the outline as one undo step, whether or not Preview is
  checked, and `Esc` cancels. The box works while a GIF's frames are being
  edited, without ending the editing. Hint lines: `←→:color Space:open`,
  `Enter:ok Esc:cancel ?:help`. Screen: `pick_draw_outline`.
- **Copy** (`Ctrl+C`) copies the selected objects and also places them on
  the system clipboard as one PNG, so other programs can paste them. The
  PNG leaves out any parts off the slide. When the selected objects are
  entirely off the slide, the PNG shows them whole. With Select pixels
  active, Copy copies the selected pixels instead.
- **Objects travel inside that PNG** to another running Pixel Deck, even
  one started after the copying program has quit, as long as the
  clipboard still holds the PNG. Copy and Cut of objects add one more
  chunk to the PNG, of a type specific to Pixel Deck (`pdOB`: private and
  ancillary, so every other program ignores it and gets the picture
  unchanged, and not safe to copy, so a program that edits the picture
  drops it). The chunk holds the copied objects, with everything they
  need (a bitmap's pixels, a GIF's file or frames, a photo's picture), as
  a one-slide deck in the deck file's own structure and format, written
  and read by the code that writes and reads `.pdeck` (`doc/pdeck.py`,
  `objects_dumps`, `objects_loads`). Paste in any Pixel Deck gives the
  objects: text objects stay text objects, shapes stay shapes, GIFs keep
  their frames, groups stay groups. They get new ids and are placed by
  the same rule as a paste within one program (below; Paste here places
  them at the click). Copy as bitmap, a screenshot and pixels copied with
  Select pixels are plain pictures on purpose and carry no objects. A
  chunk that cannot be read (damaged, with a wrong CRC, in a format this
  program does not read, or over 64 MiB packed or unpacked) pastes as the
  picture and never fails: the chunk comes from outside and is read with
  the same checks a deck file gets. Within one program, its own PNG on
  the clipboard means its own copy, kept as objects, and a paste into a
  picture being edited takes the picture. (A second clipboard format
  beside the PNG is not practical with `wl-copy` and `xclip`, which offer
  only one at a time.)
- **Cut** (`Ctrl+X`) copies and then deletes the selected objects. With
  Select pixels active, it copies the selected pixels and clears them in
  their bitmap or GIF frame; **Delete** (`Del`) with Select pixels active
  also clears them (section 6).
- **Copy as bitmap** (`Ctrl+B`) copies the selection, drawn as one
  bitmap that is transparent around the objects; pasting gives that
  bitmap.
- **Paste** (`Ctrl+V`) pastes, in this order of preference: a picture
  that another program put on the system clipboard more recently, as a
  bitmap (or a GIF, if it is animated), going through the PICTURE box if
  it is larger than the slide or has many colors (above), and as text if
  it appears to be a picture but cannot be read; then text on the system
  clipboard, as a new text object; otherwise, what Pixel Deck copied.
  Pixel Deck's own copy replaces the contents of the system clipboard, so
  text copied earlier is no longer there to take precedence over it.
- **Pasted text** becomes a text object in the current font, color and
  scale, in the middle of the slide, or with its top-left corner at the
  click for Paste here. Line breaks are kept and each tab becomes a
  space. Like any paste, the new text object is selected.
- Pasted copies land 4 px down and to the right of the originals if the
  originals are still on the slide; otherwise they land in place.
  **Paste here** (right-click on an empty part of the slide) places them
  at the click. **Duplicate** offsets the copies by 4 px.
- On Linux, pictures reach the system clipboard through `wl-copy` and
  `wl-paste` (Wayland) or `xclip` (X) when they are installed. On Windows
  they reach it directly, in two formats: as the PNG, which is what Pixel
  Deck reads back and what programs that preserve transparency request,
  and as a plain bitmap on white, which is what every other program
  pastes. A bitmap that another program copied is pasted as a picture,
  with every pixel opaque. Text needs none of these tools. While the
  clipboard holds text that Pixel Deck copied, Paste on Linux does not
  start these tools. The tools would wait for Pixel Deck's answer while
  Pixel Deck waits for the tools.

### 9.1 Editing a GIF's frames

Frames are to a GIF what slides are to a deck. A GIF's frames are edited
in place, on the slide; there is no separate screen for them.

- **Starting frame editing:** with a GIF selected, press `Enter`,
  double-click the GIF with the Select tool, or choose **Edit frames** in
  its right-click menu or in the Object menu. The GIF stops on the frame
  that was showing. It is shown pixel for pixel and upright, as a bitmap
  is while the Pencil draws in it, and returns to how it was placed
  (stretched, rotated, mirrored) when the editing ends. If the current
  tool cannot draw in bitmaps, the Pencil becomes the tool, and the
  previous tool returns when the editing ends. The Floodfill tool works
  too: `P` and `F` switch between the two without ending the editing, and
  choosing Floodfill with a GIF selected starts frame editing.
- **Drawing:** the Pencil and the Floodfill tool draw in the frame
  showing, as in a bitmap (section 6), with the drawing aids and
  `Ctrl`+click to pick up a color. **A GIF grows as a bitmap does:** a
  stroke, or placed pixels (a paste, pixels moved by Select pixels), that
  extend past the GIF's edge enlarge its canvas to hold them, for every
  frame at once: the other frames get transparent pixels there and stay
  where they are on the slide. The growth is one undo step together with
  the stroke. Nothing already in the GIF moves, on the slide or in the
  frame being drawn in, however the GIF is stretched or rotated, through
  undo and redo, a step to another frame, or starting the editing again:
  its walls and the position of its pixels are two separate things, as
  for a bitmap (section 5.5). A fully transparent color only clears
  pixels that are already there; the GIF never shrinks by itself; with
  Tiled on, it does not grow (strokes wrap around), as for a bitmap; and
  Floodfill stops at its walls. Its walls are dragged as a bitmap's are
  (below). The frame drawn in grows by the bitmap's own growing code
  (`Bitmap.with_pixels`), and the other frames are given the same new
  canvas once, when the stroke is kept, not at every mouse movement while
  the stroke is drawn (`GifFrame.whole_gif`). (Bitmaps and GIFs are meant
  to be almost entirely the same thing, in the code too.)
- **Select pixels** works in the frame showing too, without ending the
  editing (`Q`, `O`, `B`, `U` or `A` to switch to it, and `P` or `F` to
  switch back), exactly as in a bitmap and with the same code (section
  6): it selects within the frame and moves the selected pixels; `C`
  fills them, `Del` and `Ctrl+X` clear them, `Ctrl+C` copies the frame's
  own selected pixels, transparent ones included, and the by-color
  shapes read the frame's own pixels. `Esc` first clears the selection,
  and only then ends the editing.
- **Pasting** (`Ctrl+V`) puts the pasted pixels in the frame showing as
  pixels lifted by Select pixels, and makes Select pixels the tool (just
  as a paste lands in a bitmap while the Pencil, Floodfill or Select
  pixels is active, section 6). They land where they were copied from if
  that spot is over the frame, and otherwise in its middle. The arrow keys
  and a drag move them, `Enter` places them and `Esc` cancels the paste.
  So part of one frame can be copied into the next frame in the same
  place.
- **The onion skin:** `K`, the last part of the frame bar, or Object >
  Image > Frames > Onion s**k**in shows the previous frame tinted red and
  the next frame tinted blue, faintly under the frame being drawn in, so
  that each pose can follow the last. They do not wrap around: the first
  frame has no previous frame. The onion skin is shown only while a frame
  is being drawn in (not while the GIF plays), never on the slide as
  kept, in present mode or in an export, and it stays on or off, for
  every GIF, until the program quits. Screen: `gif_onion_skin`.
- **The canvas:** with the Pencil, dragging one of the GIF's walls, where
  its twinkling outline runs, enlarges or shrinks the canvas of every
  frame on that side, as a bitmap's wall does for a bitmap: new area is
  transparent and removed area is cut off, never stretched, and a tag by
  the pointer shows the size. A corner moves two walls. A GIF that the
  slide shows stretched or rotated keeps its existing pixels where they
  were. Each canvas change is one undo step.
- **Ending frame editing:** `Esc` ends the editing and leaves the GIF
  selected with the Select tool, as for a bitmap (section 6, Levels);
  `Enter` starts the editing again with the tool it was edited with.
  There is nothing to accept or abandon: every stroke and every change to
  the frames is already one undo step, and `Ctrl+Z` and `Ctrl+Y` step back
  and forth through them one at a time without ending the editing. A note
  by the status readout says `EDITING GIF` and `Esc:done`. As with a
  bitmap being drawn in, a key that belongs to another function (`PgDn`
  for the next slide, `S` for the Select tool) ends the editing, keeps the
  work and does what it always does. Using the menu bar does not end the
  editing, and neither do the frame actions, `?`, or a key that has no
  function (section 6, Levels).
- **The frame bar** sits just outside the GIF's box, below it, or above
  it when there is no room below, and moves as needed to stay on the
  screen. The hint line and the readout keep clear of it (section 12.1).
  It belongs to the object being edited, as the rotation handle belongs
  to a selected object, and it appears only during frame editing:

  | Part | A click does | Key |
  |---|---|---|
  | `◄` `►` | Previous frame, next frame. They wrap around at the ends. | `,` `.` |
  | `2/4` | Opens the frame list | (none: `Tab` still opens the slide list) |
  | Clock (7x7, showing ten past twelve) | Opens the `FRAME 2 TIME, MS` box for the frame showing, as Object > Image > Frames > Frame **t**ime... does. Frame time has no key, so the hint line shows the keys of frame editing, as it does over `2/4` and `+`. | (none: `/` opens Find command, section 14.2) |
  | `▶` | Plays the GIF in place, as the slide plays it (but not held on frame 1); the button changes to `■`, which stops the GIF on the frame showing | (none: holding `Space` previews the slide with the GIF playing) |
  | `+` | Adds a copy of this frame after it and goes to the copy | |
  | Onion skin (two squares, one behind the other; the back square is in the keys' color while the onion skin is on) | Switches the onion skin on or off; the hint line says `K:onion skin on` or `off` | `K` |

  While the pointer hovers over a part, that part is highlighted and the
  pointer is the arrow. Over a part with a key, the hint line names the
  key and what it does (`,:previous frame  ?:help`, `K:onion skin on`);
  over a part without a key (the count, play, add) and anywhere else, the
  hint line gives the keys of frame editing. It never says `Click`:
  nobody needs to be told to click. The keys of frame editing:
  `,.:frame  /:time  Space:preview  Esc:done  ?:help`. Divider lines
  separate `►` from the clock, the clock from `▶`, `▶` from `+` and `+`
  from the onion skin. Screens: `gif_editing`, `gif_frame_time`,
  `gif_onion_skin`.
- **The status readout** reads `EDITING GIF 16x16 FRAME 2/4 100ms`: the frame's
  own size, the frame showing and its time.
- **Object > Image > Add frame** is the way into animation. With a single
  GIF or bitmap selected, even while the Pencil is drawing in a bitmap,
  it starts frame editing if that has not started yet and adds a copy of
  the current frame after it, as `+` does. A bitmap thus becomes a
  two-frame GIF in one step. Add frame is in the Image submenu itself,
  not in Frames, so that it is one click closer.
- **Object > Image > Frames** has every other frame action, each with its
  key: Edit frames (`Enter` for a GIF) first, then Next frame (`.`),
  Previous frame (`,`), Play (checked while the GIF plays), **H**old on
  this frame (checked while the frame showing is the held frame), Onion
  skin (`K`, checked while the onion skin is on), Remove frame (gray when
  there is only one frame), Move earlier, Move later, Frame time... and
  Frame list.... Hold on this frame makes the GIF hold the frame showing,
  as Hold in the GIF playback box does (9.2), as one undo step; chosen on
  the held frame, it lets the GIF play again. On a GIF that is not being
  edited, choosing any of these actions starts frame editing first, and
  so do their keys. On a bitmap only Edit frames applies, because a
  bitmap has one frame. An object's right-click menu also has Add frame
  and Frames, containing the actions that apply.
  **Frame time...** and the frame bar's clock open a one-line box
  for typing the frame's time in milliseconds. The readout updates as
  the time is typed. Only digits can be typed, and the time is kept in tens
  of milliseconds, from 20 to 60000.
- **The frame list** is the slide list's dialog, listing frames. Each row
  shows a frame's number and time, the number in the color of the row's
  text, as in the slide list and the Gradient box, and the highlighted frame is previewed
  beside the rows, as large as whole-number scaling allows (or at 1/N of
  its size, averaged, section 9), on its backdrop, with its size under
  it. The list opens on the frame showing.
  Under the size, three squares, drawn like the color chooser's swatches,
  choose the **backdrop**: black, white or checkerboard. The chosen square
  is outlined in yellow and the others in the edge gray, so that both
  black and white show in either theme. A click on a square chooses it,
  and **B**ackdrop steps through them (black, white, checkerboard, then
  black again). The backdrop belongs to **each GIF**, stored with it in
  the deck (`backdrop`, section 5), not in the GIF's own bytes and not as
  a preference: a backdrop that shows one GIF well may hide the next. A
  GIF starts on the checkerboard. Choosing a backdrop is a change to the
  deck and one undo step, and the frame being edited stays the same. A
  bitmap edited as a one-frame GIF (Edit frames) keeps its backdrop too,
  and a bitmap given a second frame, or a GIF left with one frame, keeps
  the backdrop it had. A GIF of dark outlines is lost on black, a GIF of
  pale sparks is lost on white, and either may be lost in the
  checkerboard's grays.
  `↑↓`, `PgUp`/`PgDn`, `Home`/`End` and a click highlight a frame (the
  wheel scrolls the list, section 7.1); `Enter`, or a double-click on a
  row, goes to that frame;
  `Ctrl+↑↓` moves it earlier or later. **A**dd inserts a copy of the
  frame after it, **R**emove deletes it, **T**ime types its time, Time
  for a**l**l gives every frame the same time, and **B**ackdrop works as
  described above. The list's letters and hint line are drawn the way
  the slide list draws them, and `?` explains it. Each change is one undo
  step.
  The frame the GIF holds is marked `held`, dimmed, at the right of its
  row. Screens: `frame_list`, `frame_list_held`.
- **A bitmap with a second frame is a GIF.** A one-frame GIF comes into a
  deck as a bitmap, and the rule works both ways: a GIF left with one
  frame is kept as a bitmap, and adding a frame to a bitmap makes it a
  GIF. Add frame does that in one step. Edit frames on a bitmap, chosen
  from a menu, works the same as on a GIF, under the same name: the
  bitmap is edited as a one-frame GIF, the frame bar reads `1/1`, and `+`
  gives it its second frame. `Enter` does not do this: on a bitmap,
  `Enter` starts drawing in it, as a double-click does (section 6), so
  the menus show `Enter` beside Edit frames only for a GIF.
  There is no "New GIF" command, and no dialog asking for a size or a
  frame count. Screen: `bitmap_animate`.
- `?` during frame editing gives the help pointer, which explains the
  GIF, each part of the frame bar and the note.
- The playback mode, the speed and Hold stay in GIF playback (the GIF
  playback box, 9.2): they describe how the slide plays the GIF. Hold is
  also in Frames (Hold on this frame, above), where the frame is in view.

Screens: `gif_editing`, `gif_onion_skin`, `gif_frames_menu`, `frame_list`, `bitmap_animate`.

### 9.2 The GIF playback box

Object > Image > GIF **p**layback... opens a single box, headed `GIF
PLAYBACK`, that sets how a GIF plays on the slide (unlike Play, which
previews it during frame editing): its playback mode, its speed, the
frame it holds and when it starts in present mode. Each change shows on
the slide immediately, with the GIF
playing on under the box (or stopped on the held frame). It is a box
rather than a submenu because each submenu entry closes the menu, so
trying speeds would mean reopening the menu for every step (section
11.0, rule 4). Like every box, it opens clear of the GIF (12.3).

- **Rows:** Play (Loop, Once, Ping-pong); Speed (nine bars, taller for
  faster, from four steps slower to four steps faster, with the speed
  written after them: `1x` for the GIF's original speed, `2x`, `1/2x`
  ...); and Hold: `Off`, then `Frame 3` between two arrows, showing the
  held frame, or `Frame 1` dimmed while Hold is off. `←→` on the Hold row
  step through Off, 1, 2 ... up to the last frame, wrapping around; a
  click on an arrow steps the same way, a click on `Off` sets Hold to Off,
  and a click on the frame holds that frame. With several GIFs selected,
  the row offers only the frames that every one of them has. Start:
  `Immediately`, then `Click 2` between two arrows. The Click choice
  shows the GIF's click number. While the GIF starts immediately, the
  Click choice is dimmed and shows the number that a click on it sets,
  which puts the GIF at the end of the order. `←→` on the Start row step
  through Immediately, Click 1, Click 2 ... and wrap around. The row
  offers Click 1 through one past the slide's highest click number, so
  that a GIF can join the end of the order but cannot leave a gap. For a
  GIF that already has a number, the highest choice is the slide's
  highest click number. The Start row is gray while Hold is on, because
  a held GIF never plays. With several GIFs selected, its Click choice
  and arrows are gray, and only Immediately can be chosen.
  The current choice in each row is framed, in yellow in the row that has
  the keys and in white in the others. The box starts from the first
  selected GIF's settings, with the keys on the Speed row.
- **Keys:** `↑↓` (or `Tab`) choose a row, whose name is then shown in
  blue; `←→` choose within it (Speed stops at its ends; the other rows
  wrap around). A row's hot letter (`P`, `S`, `H`, `T`) jumps to it, and `+`
  and `-` change the speed from any row. A click on a choice selects it.
- **Only what was changed is set:** with several GIFs selected, a new
  speed leaves each GIF's playback mode and hold unchanged. `Enter` keeps
  everything as one undo step; `Esc` restores everything.
- **The click numbers on the slide:** while the box is open, every GIF on
  the slide that starts on a click shows its number in a small tag at the
  top-left corner of its bounding box. The tag has Nano digits on the
  panel color, with an outline that is black in Dark mode and white in
  Light mode. The tag of each GIF that the box changes is in
  the selection color. The numbers follow each change in the box, and
  they disappear when the box closes.
- `+` and `-` on a selected GIF still change its speed by one step,
  without the box.
- Hint lines: `↑↓:row ←→:choose`, `+ -:speed Enter:ok`, `Esc:cancel ?:help`.
- Screens: `pick_playback`, `pick_playback_held`, `pick_playback_start`.

### 9.3 QR codes

Tools > New QR c**o**de... opens the `QR CODE` box for a new QR code.
Object > Edit **Q**R code... opens the box for the selected QR code, and
so do `Enter`, a double-click on the QR code and the `↵` mark.

- **The code:** the text is stored as UTF-8 in byte mode. The QR code
  uses the smallest version (1 to 40) that holds the text at the chosen
  error correction level: L, M, Q or H. A scanner can still read a QR
  code with about 7%, 15%, 25% or 30% of it damaged or covered, at L, M,
  Q and H respectively. The mask is chosen by the standard's penalty
  rules, scored as libqrencode scores them, so that a QR code matches
  the code that `qrencode -8` makes for the same text and level
  (`tests/unit/test_qr.py`).
- **A new QR code** is level M, black on white and at 1x: one slide pixel
  per module. Its corner handles enlarge it. Its right edge is 8 slide
  pixels from the slide's right edge and its middle is halfway down. The
  box opens clear of the square of 64 slide pixels there.
- **On the slide:** the object includes the quiet zone of 4 modules.
  Resizing snaps to whole multiples of one slide pixel per module unless
  `Ctrl` is held. Rotating the QR code snaps to quarter rotations. `C`
  opens the color chooser with two colors: `DARK COLOR` sets the dark
  modules, and `LIGHT COLOR` sets the light modules and the quiet zone.
  The light color may be No color. When the text changes, the QR code
  keeps its module size, and its middle stays where it was.
- **The box:** a text area 39 characters wide and 8 lines high, which
  scrolls. A long line wraps after its last space within 39 characters,
  or after 39 characters if it has no space there. Editing works as it
  does in a text object (section 7): the cursor keys, `Ctrl` with the
  arrows, selecting with `Shift` and the mouse, double-clicks and
  triple-clicks, and undo and redo one word at a time. `Enter` starts a
  new line, and every other character is typed, including `?`. `Ctrl+A`
  selects the entire text, and `Ctrl+X`, `Ctrl+C` and `Ctrl+V` cut, copy
  and paste the selected characters. The line under the text shows the
  bytes used, the bytes that fit at the current level and the version.
- **The level:** `Tab` moves to Error correction, where `Left` and
  `Right` choose L, M, Q or H, and `Tab` moves back to the text. A level
  that cannot hold the text cannot be chosen. A typed character that
  does not fit is refused. A paste that does not fit is refused, and a
  `CANNOT PASTE` message says why.
- **Live:** the QR code on the slide follows each change. `Enter` on
  Error correction, `Ctrl+Enter` anywhere in the box, or a click outside
  the box keeps the change as one undo step. In the text, `Enter` starts
  a new line instead. `Esc` returns the QR code to what it was. Deleting all of the text deletes
  the QR code, and a new QR code is created only when it has text.
- Hint line: in the text, `Enter:ok Tab:next Esc:cancel`, with `Enter:ok`
  grayed out because `Enter` starts a new line there. On Error
  correction, `Enter:ok ←→:level Tab:next Esc:cancel`. A grayed hint is
  drawn in the color of a menu's grayed entries (`Grayed`,
  ui/widgets.py).

## 10. Slides and presenting

- **Navigation:** `PgUp` and `PgDn`.
- **Slide title:** a slide has no name apart from its title, and the title
  is a text object on the slide. Slide > Title... opens a small box
  for typing the title, and the slide behind it updates with each key.
  Under the title, **Show on the slide** is a checkbox: `Tab` moves the
  keyboard focus to it (it becomes blue), and `Space` checks and unchecks
  it, as a click does. The slide updates for this too. When the box is
  unchecked, the title is hidden on the slide, for a slide that should
  not display its title. The hidden title still names the slide in the
  slide list, just as a visible title does, and the list shows no mark for
  it (a mark there looked as if the slide itself were hidden). `Esc`
  discards both the typed text and the checkbox change. A new slide copies
  its title's font, color, scale, alignment and position from the
  previous slide. Screen: `slide_title`.
- **Slide list (`Tab`):** the numbered slide titles with each slide's
  transition. Beside the list is a preview of the highlighted slide, drawn
  the way Open previews a deck: at a quarter of its size, each pixel the
  average of the 4x4 block it represents, with the note `1/4 averaged`
  (section 9). The preview shows the slide as it appears at its start (a
  GIF on its first frame) and follows the highlight. There is no strip of
  miniatures and no miniatures of the other slides. The list offers
  **A**dd, **D**uplicate, **R**emove, **T**itle, Tra**n**sition;
  `Enter:go` (or a double-click on a slide), `Ctrl+↑↓:move`, `Esc:close`.
  The wheel and the scroll bar scroll it (section 7.1). `Ctrl+Z` and
  `Ctrl+Y` (`Ctrl+Shift+Z`) undo and redo while the list is open, and the
  list highlights the slide that the step affected, so a slide removed by
  mistake can be restored immediately. After an undo, that slide is
  numbered as it was before the step. After a redo, it is numbered as it
  is after the step. Removing a slide other than the current slide keeps
  the same slide current. Screens: `slide_list`, `slide_list_long`.
- **Background:** a color, a dither, a gradient or an image, with Apply to
  all. It is available from Slide > Background or by right-clicking an
  empty area of the slide.
- **Image** chooses a PNG, GIF or JPEG file from the file list (section 9).
  A PNG or GIF smaller than the slide is tiled from the top-left corner,
  and a JPEG, which is a photograph, is scaled to cover the slide (section
  9). When the slide's background image came from a file that still
  exists, the file list opens in that file's folder with the file
  highlighted and previewed, so the source of the slide's picture is
  always easy to find. Otherwise the list opens in the folder Import uses
  (section 9). The showcase's tiled background is `docs/tile.png`, next to
  `docs/showcase.pdeck`.
- **Edit background** (Slide > Background > **E**dit, and the right-click
  menu of an empty area) turns the background into a bitmap. The bitmap is
  at the bottom of the stacking order and is selected. Every tool and
  command for bitmaps works on it.
  - A color, a dither or a gradient becomes a bitmap of 320x180 pixels.
  - An image becomes a single bitmap of its own size, at the position that
    the background stores. A GIF gives its first frame.
  - The slide's background becomes plain black, in Dark mode and in Light
    mode. An image background is drawn over black, so a transparent pixel
    looks the same during editing as it did in the background.
  - When the background repeats its image across the slide, Tiled is
    turned on (section 6), so the slide keeps showing the repeats. The
    Pencil tool becomes active, unless the Floodfill tool is already
    active. The 50% view returns to 1x. For any other background, the
    active tool does not change.
  - The settings of a color, a dither or a gradient are not kept. Undo
    restores them.
- **Fuse into background** (Object > Fuse into bac**k**ground, and an
  object's right-click menu) draws the selected objects into the
  background, where they are, and removes them from the slide. The
  background becomes an image of 320x180 pixels. The area around the
  objects keeps the current background. Parts of the objects that lie off
  the slide are lost. An unselected object that was covered by a selected
  object now covers the fused pixels.
- **Tile as background** (Object > Tile **a**s background, and an object's
  right-click menu) replaces the background with the selected objects,
  repeated across the slide, and removes the objects from the slide. The
  tile is the bounding box of the selected objects. Its transparent pixels
  show black. The background stores the position of the tile, so the
  pixels stay where they were, and Edit background returns the tile to the
  same place.
- Fuse into background and Tile as background accept the same objects as
  Fuse into bitmap (section 11.2). A GIF contributes its first frame. The
  slide's title is excluded. Both commands are gray when nothing is
  selected, and when only the title is selected. A background made
  by either command records no file.
- Edit background, Fuse into background and Tile as background are each a
  single undo step.
- **Gradient:** runs through up to nine colors, spaced evenly, from one
  edge of the slide to the opposite edge. Its angle is the direction it
  points, counterclockwise from pointing right: 0 points right, 90 up,
  180 left and 270 down, which is the default. The first color is at the
  edge that the gradient points away from, and the last color is at the
  edge that it points to. Two check boxes, Dither and Smooth, choose how
  the gradient goes from one color to the next:

  | Dither | Smooth | Between two colors |
  |---|---|---|
  | checked | unchecked | A chosen number of bands of ordered dither, in the two colors only (the default) |
  | checked | checked | Floyd-Steinberg error diffusion, in the two colors only, with no steps |
  | unchecked | unchecked | A chosen number of flat bands, each a blend of the two colors |
  | unchecked | checked | Each pixel takes the color blended between the two |

  A gradient without Dither is the only fill that blends two colors into
  a third. Floyd-Steinberg works across the gradient's own area, so its
  pattern changes when the area or the angle changes. The slide itself
  serves as the preview.
  The Gradient box, which also sets the interior of shapes (section 8.1),
  has a row for each color, numbered from 1, then Bands (1 to 16), Angle,
  and a row with the Dither and Smooth check boxes. `↑↓` (or `Tab`)
  select a row, and `Home` and `End` go to the first and last row. `←→`
  change the row: on a color, they step through the deck's most recent
  colors and then its custom colors (section 7.3); on Angle, they rotate
  the gradient in steps of 15 degrees, wrapping around from 345 to 0, and
  an angle between the steps goes to the nearest step that way; on the
  check boxes' row, they select Dither or Smooth, and `Space` checks or
  unchecks the selected check box. `D` and `S` select their check box. A
  small square beside the angle shows the direction. With Smooth checked,
  the Bands row is gray. `+` and `-` set the bands from any row. `C`, `Space` on a color, or a click on its
  swatch opens the color chooser for that color (`COLOR 2`), and a click
  on its hex code opens the chooser with the hex code being typed. `A`
  adds a color after the selected color, in the same color, and `R` or
  `Del` removes the selected color, unless it is the only one. A click on
  Color, Add or Remove does what `C`, `A` or `R` does. Hint lines:
  `↑↓:row ←→:choose Space:open`, `Enter:ok Esc:cancel ?:help`.
  A gradient saved in the old form, whose stops are at heights of their
  own, is drawn as it was saved. Opened in the box, it shows its colors
  in order, and the slide keeps the old drawing until the first change,
  which spaces the colors evenly (section 5). Screen: `pick_gradient`.
- **Transitions:** each slide has one, chosen from Cut, Dissolve, Fade,
  Wipe left, Wipe right, Blinds and Push, with Apply to all. Screens:
  `present_dissolve`, `present_blinds`, `present_fade`.
- **Fade** steps through black and is never blended: four steps darker,
  then four steps brighter. `present_fade` shows it 0.1 s in, at the
  second step down (the exact halfway frame is black).
- **Transition length:** every transition except Cut lasts 0.5 seconds.
  The screens that show a transition halfway show the frame at 0.25
  seconds. A slide's transition plays when the deck advances from that
  slide to the next one; going back plays the same transition again;
  `Home` and `End` cut without a transition.
- **Present mode** is a separate mode with no interface at all, except
  for the key card. The mouse pointer is the ordinary arrow, which shows
  only while the mouse moves (section 4). `Esc` returns to the editor.

  | In present mode | Keys and buttons |
  |---|---|
  | Next slide | `PgDn`, `Right`, `Down`, `Space`, `Enter`, left click |
  | Previous slide | `PgUp`, `Left`, `Up`, `Backspace`, right click |
  | First, last slide | `Home`, `End` |

  Advancing from the last slide does nothing; the deck stays on its last
  slide until `Esc` is pressed. Going back from the first slide does
  nothing either.
- **Fullscreen while presenting.** Present and Present here always start
  the show fullscreen, even when fullscreen is off in the editor. `F11`
  toggles fullscreen during the show, as it does in the editor. The slide
  does not change. `Esc` returns to the editor with the window as
  it was before the show, fullscreen or not.
- **Restarting the slide of a one-slide deck.** In a deck that has only
  one slide, every key and button that would change slides restarts the
  slide instead: the Next slide keys and the left click, the Previous
  slide keys and the right click, and `Home` and `End`. A presenter can
  then show the slide's GIFs again from a remote, because most remotes
  send only `PgDn` and `PgUp`. The restart is a cut, without a transition.
  Every GIF starts again from its first frame, and every GIF that starts
  on a click is waiting again. An advance still starts the slide's
  waiting GIFs first, and the advance after the last of them restarts the
  slide. In a deck of several slides, the first and last slides never
  restart. To show a slide's GIFs again, go to another slide and then
  return to the slide.
- **GIFs that start on a click** (section 9) wait on their first frame.
  On a slide with a waiting GIF, an advance (any of the Next slide keys,
  or a left click) starts the waiting GIF with the lowest number and does
  not change slides. Once all of the slide's click GIFs have started, the
  next advance goes to the next slide; on the last slide, an advance
  still starts its waiting GIFs first. A started GIF plays from its first
  frame, timed from the moment it started, in its own playback mode and
  speed. Whenever a slide appears, from either direction or by `Home` or
  `End`, its click GIFs are all waiting again. Going back always goes to
  the previous slide and never undoes a start. While the key card is
  showing, advances do nothing: they neither start a GIF nor change
  slides. A slide whose only GIFs are waiting does not change, so the
  program stays idle until the next key or click. Screen: `present_gif_waiting`.
- **The key card.** Pressing `?` while presenting shows a help box in the
  middle of the screen, over the running slide: `PRESENTING`, `?:close`,
  "The keys and mouse buttons:", then every key and button in the table
  above, and `Esc:back to editing`. Pressing `?` again hides it. While the
  card is visible, the keys and buttons that change slides do nothing, so
  reading the card never loses your place; `Esc` still returns to the
  editor immediately. The slide keeps running underneath: its GIFs keep
  their timing, and a transition in progress finishes. Presenting looks
  the same in every mode, so the card uses Dark mode's colors in Light
  mode too. The help topics for Present and Present here mention the card,
  so it can be learned before a presentation. Screen: `present_keys`.
- **The PRESENTING hint.** An action that works only in the editor shows
  a hint line in the bottom-left corner: `PRESENTING`, `Esc:edit` and
  `?:keys`. These actions are a key that present mode does not use, a
  tapped `Alt`, the mouse wheel, and a drag of more than 2 canvas pixels.
  `Shift` and `Ctrl` on their own do not show the hint. A click does not
  show the hint either, because a click advances the presentation. The hint shows for 3
  seconds and fades out over the last half second. Each new action of
  this kind starts the 3 seconds again. The hint does not show while the
  key card is visible. Like the key card, the hint uses Dark mode's
  colors in every mode. Screen: `present_hint`.
- There are no speaker notes.
- **A deck as a web page.** Export HTML (section 11.5) writes a single
  file that works like present mode in a browser: the same pixels, GIFs
  and transitions, enlarged by the largest whole-number factor that fits
  the screen. The factor is measured in the screen's physical pixels (on
  a display scaled to 150%, or in a zoomed browser, the page uses the
  real pixels, not the browser's units). The slide is centered, and the
  rest of the screen is black. The factor is never below 1x; a window
  that is too small cuts off part of the slide. The page has present
  mode's keys and buttons, plus a few more that a browser needs. As in
  present mode, an advance (including a tap) first starts the slide's
  next waiting GIF. In a deck that has only one slide, the keys, buttons
  and taps that would change slides restart the slide:

  | On the page | Keys, buttons and touch |
  |---|---|
  | Next slide | `PgDn`, `Right`, `Down`, `Space`, `Enter`, left click, a tap |
  | Previous slide | `PgUp`, `Left`, `Up`, `Backspace`, right click, a tap in the left third |
  | First, last slide | `Home`, `End` |
  | Fullscreen on and off | `F` (and the browser's `F11`; `Esc` leaves it) |
  | The card of the keys | `?` |

  The key card is the same as present mode's, with `F:fullscreen` in
  place of `Esc:back to editing`. A browser allows a page to enter full
  screen only in response to a key press or a click, so the page cannot
  open in fullscreen. For the first three seconds, a hint line at the
  bottom of the page says `→:next  F:fullscreen  ?:keys`. The program
  draws the card and the hint when it writes the file, so the page
  contains no font. The pointer hides after two seconds without movement.
  The page opens on slide 1, and its address tracks the current slide
  (`deck.html#5`): reloading the page stays on that slide, and a link can
  point to a specific slide. The page title is the deck's name, and each
  slide's title and text objects are included as hidden text, which a
  screen reader reads when the slide appears. Dissolve uses the page's
  own random pattern, the same every time, rather than the program's;
  every other transition matches the program's pixel for pixel. A
  partially transparent pixel of a GIF, or of something drawn over a GIF,
  may be off by 1 in 255, because of how a browser reads images. The page
  does not include speaker notes, a slide overview, automatic advancing or
  printing.

## 11. Menus

### 11.0 Where a command goes

The menu bar and the right-click menus hold the same commands, organized
by one rule, so that the place for a new command is determined rather
than chosen (`editor/menus.py`; a rule test enforces it):

1. **The menu bar is the complete catalog.** Every command has exactly one
   home there, always in the same place. The Tools menu holds the
   commands for what the mouse does next. The Object menu holds the
   commands for the selected object. The Slide menu holds the commands
   for the slide. The View menu holds the commands for what the screen
   shows. The Help menu holds the explanations. The Edit and File menus
   hold the remaining commands. An entry that does not apply at the
   moment is gray, not hidden, so the menu always shows everything
   available. Its hot letters make every command reachable from the
   keyboard (`Alt`), which no right-click menu can do, including styling
   the next object (11.1).
2. **A right-click menu is the menu bar as seen from the clicked item.**
   It holds the commands that apply to that item and nothing else, with
   the same names and hot letters, in the same order, collected from
   whichever bar menus they belong to. An object's menu has the clipboard
   commands and Group from Edit, followed by the Object menu's entries;
   the slide's menu has the background, transition and title commands
   from Slide (11.4).
3. **No command appears only in a right-click menu,** unless the command
   acts on the clicked location (Paste here). A command may appear only
   in the menu bar, where no right-click menu applies; currently no
   command does.
4. **A choice that is adjusted while watching the result is a box, not a
   menu.** A menu is a one-time choice: clicking an entry runs it, and the
   menu closes. Where a choice is tried and adjusted while watching the
   slide, the entry ends in `...` and opens a box (Outline..., Text
   style..., the color choosers). The box stays open until `Enter` or
   `Esc` and can be moved.
5. **Whatever opens avoids covering what it affects, whenever possible.**
   Boxes open clear of what they change (12.3); the Object menu's
   submenus, and an object's right-click menu and its submenus, open clear
   of the selection (11.1, 11.4).

When a menu becomes too long, a group of its entries moves into a submenu,
as with Order and Transform, or a group of settings moves into a box, as with
the Outline box; no command leaves the menu bar to make room.

### 11.1 Rules

- The menu bar has seven menus: **F**ile, **E**dit, **V**iew, **S**lide,
  **T**ools, **O**bject and **H**elp. There is no Text menu.
- The Help menu's bar item reads `Help:?`, with a yellow `H` and a yellow
  `?`. `Alt+H` and `Alt+?` both open the Help menu.
- While the deck has unsaved changes, the bar shows a yellow `*` at its
  right end. This item is the unsaved mark. A click on the unsaved mark,
  `Alt+*` or `Alt+8` opens the unsaved mark's menu. When the deck has no
  unsaved changes, the unsaved mark is hidden and `Alt+*` and `Alt+8` do
  nothing. `Left` and `Right` move along the bar to the unsaved mark and
  past it to File. Screens: `menu_bar_unsaved`, `menu_unsaved`.
- View is "what the screen shows". Help explains the program.
- Tools is "what the mouse does next": selecting objects or pixels, or
  drawing. Object is "the thing I selected".
- While `Alt` is held, a single letter opens a menu (section 3).
- Within an open menu, every entry has a unique hot letter, shown in
  yellow.
- The menu bar's hot letters are F, E, V, S, T, O and H, the `?` of
  `Help:?`, and the unsaved mark's `*`. While a menu from the menu bar is
  open, a letter that is pressed goes to the open menu. The menu bar's hot
  letters are therefore gray. On the highlighted menu name, the hot letter
  has the gray of a highlighted gray entry. Screens: `menu_file`,
  `menu_unsaved`.
- While `Alt` is held with a menu open, a letter that is pressed goes to
  the menu bar (section 3) and never to the open menu. The menu bar's hot
  letters are therefore yellow, and all the hot letters in the open menu
  and its submenus are gray. The rest of each entry keeps its usual color,
  because clicks, the arrow keys and `Enter` still work in the open menu.
- When the menu closes and only the menu bar is visible, the menu bar's
  hot letters are yellow again.
- An action keeps the same hot letter in every menu where it appears.
- A submenu opens when its entry is clicked or chosen with the keyboard
  (`→`, `Enter`, or its letter). Moving the pointer over the entry only
  highlights it, so a submenu never covers anything unless it was
  requested. An open submenu stays open while the pointer moves elsewhere,
  until another entry is clicked; clicking its own entry a second time
  closes it (`ui/menu.py`).
- A submenu opens to the right of its parent menu, beside its entry, or
  to the left when there is no room on the right. When it fits on neither
  side, it overlaps its parent menu and is placed against the right edge
  of the screen. There it opens beside its entry if it covers none of the
  parent's entry names. Otherwise it opens below its entry, or above its
  entry when there is no room below, so the entry stays visible. A wide
  submenu of a wide menu then covers the shortcuts and the ends of a few
  long names, and the entry names stay readable (Tools > Select pixels,
  `menu_tools_select_pixels`).
- A submenu that overlaps its parent menu keeps its left edge at least
  8 px from the parent's left edge, so the two menus look separate
  (`SUB_OFFSET`). A submenu never opens apart from its parent menu.
- A menu about the selection (the Object menu, or an object's right-click
  menu) keeps its submenus clear of the selection. Of the possible
  positions above, it uses the first position that covers none of the
  selected objects and none of the parent's entry names. If no position
  meets both conditions, keeping the selection uncovered takes priority
  over keeping the parent's entry names uncovered. When the submenu beside its parent menu would cover the
  selection, the submenu can open over the parent menu instead: below or
  above its entry, 8 px right of the parent's left edge (Interior in the
  right-click menu of several objects, `context_several`). The submenu
  then covers the parent's other entries, but never its own entry.
  Submenus keep no margin around the selection, so a submenu beside its
  parent menu can open close to the selected objects. The other bar menus
  do not move to avoid the selection.
- One more position is over the parent menu, as high as it can go, 8 px
  from the parent's left edge. That position may cover the submenu's own
  entry. The submenu takes that position when none of the other positions
  fits (Frames in a GIF's Image submenu, `gif_frames_menu`). In a menu
  about the selection, the submenu also takes that position when every
  other position covers part of the selection and that position covers
  none of it (Order in the right-click menu of the circle,
  `context_shape`). The rules are in `ui/menu.py`, `place_sub`. Screens:
  `menu_object_gif`, `gif_frames_menu`, `context_shape`,
  `context_several`.
- **Entries with a mark: a check mark for an on/off setting, a radio ring
  for one of several choices.** An on/off entry shows a check mark (`✓`)
  while it is on and nothing while it is off. Each of several choices
  shows a radio ring, 5x5 pixels, in the check mark's position, drawn in
  the color of the hot letters (`HOT`); the ring of the choice in use has
  its center filled with the strongest ink color (`FRONT`: white in Dark,
  black in Light). A gray entry's mark is gray, like its text, including
  the center. A row that opens a submenu of choices and is itself one of
  several choices (Tools > Select pixels, a tool chosen by its shapes)
  also has a ring. The keys follow one rule for each kind of entry
  (`ui/menu.py`):

  | | `Space` | A click on the row | Its letter | `Enter` |
  |---|---|---|---|---|
  | On or off (`✓`): Tools > Mirror > Horizontal and Vertical, Tools > Tiled, View > Crosshairs, View > Fullscreen, a GIF's Play and Onion skin | Switches it; the menu stays open | Same as `Space` | Switches it and highlights it; the menu stays open | Same as `Space` |
  | One of several (ring): a tool, a shape of Select pixels, a tip size, a transition, Interpolation's Nearest and Linear | Selects it: the ring fills, and the menu stays open | Same as `Space` | Selects it and closes the menus | Selects it and closes the menus |

  This way, several on/off entries can be set in one visit (Mirror's
  Horizontal and Vertical: `Alt`+`T`, `M`, `H`, `V`), and `Enter` never
  reverses a setting just switched: on an on/off entry, `Enter` does the
  same as `Space`. `Esc` backs out one level at a time, first the submenu,
  then the menu; tapping `Alt` (or clicking outside the menus) closes all
  menus at once. Settings that were switched or selected remain in
  effect. Selecting a choice with `Enter` or its letter closes the menus,
  so a tool or tip size chosen from the keyboard returns straight to the
  canvas. On any other entry (a command, an entry that opens a submenu, a
  gray entry), `Space` does nothing. After a switch, the open menus show
  the new state: the marks and which entries are gray (once the Pencil is
  selected, Swap colors is no longer gray). Screens:
  `menu_tools_pencil_tip`, `menu_tools_select_pixels`,
  `menu_slide_transition`, `context_gif`, `help_gray_entry`.
- **A shape of Select pixels is marked as in use only while Select pixels
  is the active tool.** While another tool is active, no shape is marked.
- An entry that does not apply to the current selection is gray in the bar
  menus and absent from right-click menus.
- **A gray entry can be highlighted**, so that it can be explained: `↑`
  and `↓` stop on it, the pointer highlights it, and its letter highlights
  it. Its text stays dim while highlighted (role `SEL_GRAYED`). Nothing
  runs it: `Enter`, its letter, a click and, on a gray submenu entry, `→`
  all do nothing (`→` does not move to the next bar menu either). Pressing
  `?` on a gray entry first states what the entry requires, which is the
  same condition that makes it gray ("Select one bitmap or GIF to
  floodfill its pixels."), followed by its usual help (`gray:` in the
  help file; a test requires one for every entry that can be gray).
  Screen: `help_gray_entry`.
- **Which entry `?` explains.** Moving the pointer over a row gives that
  row the help focus, whether it is in a submenu or in a menu beneath an
  open submenu. The next key that moves the highlight returns the help
  focus to the most recently opened menu, even while the pointer rests on
  another row.
- **Styling the next object.** When the Line, Rectangle, Circle, Polygon
  or Text tool is active and nothing is selected, the Object menu's style
  entries for the kind of object that tool creates are enabled, and they
  set the style of the next object: width, dashes, arrow ends, the two
  colors and the dither fill for a line or shape (each only where that
  kind supports it); font, scale and color for a text object. They are
  reached through the same entries used for an existing object (the
  Outline box, Interior, Text; section 11.2). The check marks and the
  Outline box show the next object's style, and the Outline box is titled
  for that object (`Line...` with the Line tool). The keyboard shortcuts
  for those entries work too (`Ctrl+Shift`+arrows with the Text tool).
  `C` opens the color chooser for the next object's colors: the outline
  and interior of the next shape, or the color of the next line or text
  object (section 8.1).
  Nothing on the slide changes until the object is drawn. Because a newly
  drawn object is selected (section 6), the Object menu then restyles
  that object (and the next object follows the same style); press `Esc`
  to deselect it and style only the next object. Screen:
  `menu_object_next`.
- The **status readout** shows the current tool or the selected object and
  its size, then the slide number and slide count. Each part is separated
  from the next by a one-pixel rule in the panel's edge color, with
  padding on both sides. Here, `|` stands for that rule: `SELECT | 1/8`,
  `LINE 74x21 SELECTED | 5/8`, `TEXT SELECTED | 1/8`,
  `GIF 32x32 FRAME 2/4 SELECTED | 7/8`, `PENCIL 5x5 | 5/8`, and
  `EDITING GIF 16x16 FRAME 2/4 100ms | 7/8` while a GIF's frames are being
  edited. The zoom appears as a separate part when it is not 1x
  (`CIRCLE 48x48 SELECTED | 4x | 5/8`). The separators keep the slide number from
  reading as part of the text before it.
  - When the readout names an object, it says whether the object is
    selected or being edited (section 5.4). `EDITING` comes before the
    object and `SELECTED` after the object, as English puts them:
    `EDITING BITMAP 8x8` and `BITMAP 8x8 SELECTED`. A text object is
    named `TEXT` alone, without its font and scale: `EDITING TEXT` and
    `TEXT SELECTED`. A tool's own readout has no such
    word: `SELECT`, `PENCIL 5x5`, `DISTORT`, the selected pixels
    of Select pixels and `INTEGER SCALING MODE`. The 50% view names the
    object under the pointer without `SELECTED` or `EDITING`, because that object need
    not be selected.
  - The readout appears only when it has something to report. It
    appears while something is being dragged, resized, rotated or drawn.
    It appears for 1.5 seconds after the tool, the slide or the zoom
    changes. After a save succeeds, the readout says `SAVED` for 1.5
    seconds, as in `SAVED | 5/8`. The next key or click ends `SAVED`
    earlier, and so does a change of the tool, the slide or the zoom.
    While something is dragged or drawn, the readout gives its size
    instead. It appears while the menu bar is visible. The menu bar is
    visible while `Alt` is held, after `Alt` is tapped, and while a bar
    menu is open. The readout also appears for as long as the editor is
    in a special mode, together with that mode's note. Editing a GIF's
    frames is a special mode, and so is `EDITING 1:1`. The readout also
    appears for as long as a zoomed view shows no part of the selection's
    outline. Otherwise it is hidden. It is also hidden under right-click
    menus, pickers, dialogs and the title menu, and present mode has no
    readout.
  - While a zoomed view shows no part of the selection's outline, the
    readout names the selection, as in `POLYGON 49x46 SELECTED | 3x | 5/8`.
    The readout is hidden when part of the outline comes into view, or
    when the view returns to 1x.
  - Its default position is the bottom-right corner, and it moves out of
    the way by the rule in section 12.1. Its other positions, in order of
    preference, are the bottom-left corner, the top-right corner (below
    the menu bar when the bar is visible), and the top-right corner one
    row lower, under a hint line that occupies the top edge. So when a
    hint line is in the bottom-left corner (the hint on an empty slide),
    the readout moves from its default position to the top-right; and a
    hint line long enough to reach the readout's default position (a
    polygon in progress) occupies the entire bottom edge, so the readout
    stays in the top-right corner wherever the pointer is. Screens:
    `status_out_of_the_way`, `status_above_a_hint`.
  - A note attached to the readout (section 6) sits right next to it and
    moves with it; anything near either one moves both.

In the tables below, the hot letter is bold.

### 11.2 Bar menus

**File** (`menu_file`, `menu_file_recent`)

The File menu shows the deck's filename in a heading band above its
entries. This heading band has no grip and no `?:help`. The heading band
does not drag the menu. The heading band shows at most 30 characters. A
longer filename keeps its extension. `…` replaces the middle of the part
before the extension. For example,
`quarterly-business-review-2026-final.pdeck` is shown as
`quarterly-bu…-2026-final.pdeck`. Screen: `menu_file_long_name`.

The highlight can land on the heading band. The menu never opens with the
highlight on the heading band. In the cycle of the arrow keys, the
heading band comes before the first entry. Pressing `↑` while the
highlight is on New deck highlights the heading band. Pressing `↑` again
highlights Quit. Pressing `↓` while the highlight is on Quit highlights
the heading band. `Home` and `End` highlight the first and the last entry,
never the heading band. The heading band also takes the highlight when the
pointer hovers over the heading band. The hover area is exactly the drawn
heading band. `Enter`, `Space` and a click on the heading band do nothing.
`Right` and `Left` go to the next and the previous bar menu. Pressing `?`
while the highlight is on the heading band explains the deck's filename.
The highlighted heading band uses the highlight colors of a row. The
keyline under the heading band stays.

One second after the highlight lands on the heading band, the heading band
shows the deck's full path, with `~` for the home folder. The full path
starts with its right end where the filename ends. Then the full path moves
right, one screen pixel every 30 ms, until the left end of the full path
reaches the left margin of the heading band. The full path waits there for
one second. Then the full path moves back and waits one second at the
filename. The motion repeats for as long as the highlight stays on the
heading band. The full path is clipped to the margins of the heading band,
and the menu does not grow wider. A shortened filename changes to the full
path once, when the motion starts. When the highlight leaves the heading
band, the heading band shows the filename at once. When the highlight
comes back, the wait of one second starts again. An untitled deck has no
path, so its heading band shows `untitled.pdeck` and never moves. The
motion is always on. Screen: `menu_file_path`.

Open recent works the same way. One second after the highlight lands on an
entry, the entry shows the deck's full path with the same motion. The full
path stays between the entry's key, such as `2`, and the right margin of
the menu. The entry's key does not move. Screen: `menu_file_recent_path`.

| Entry | Shortcut |
|---|---|
| **N**ew deck | `Ctrl+N` |
| **O**pen... | `Ctrl+O` |
| Open **r**ecent ▸ | each deck on its own key: `1`-`9`, `0`, `A`... (not `R`); Clear **r**ecent, at the bottom, empties the list |
| **S**ave | `Ctrl+S` |
| Save **a**s... | |
| **I**mport image/GIF... | `Ctrl+I` |
| **E**xport ▸ | All slides as **P**NGs..., Selected **G**IF... (gray unless a GIF is selected), Deck as P**D**F..., Deck as **H**TML..., Selection as **i**mage... (gray unless something is selected) (`menu_file_export`) |
| **P**references... | (`preferences`, section 11.5) |
| **Q**uit | `Ctrl+Q` |

**Edit** (`menu_edit`)

| Entry | Shortcut |
|---|---|
| **U**ndo | `Ctrl+Z` |
| **R**edo | `Ctrl+Y` (and `Ctrl+Shift+Z`, as in most drawing programs) |
| Cu**t** | `Ctrl+X` |
| **C**opy | `Ctrl+C` |
| Copy as **b**itmap | `Ctrl+B` |
| **S**creenshot | `F12` |
| **P**aste | `Ctrl+V` |
| **D**uplicate | `Ctrl+D` |
| D**e**lete | `Del` (or `Backspace`) |
| Select **a**ll | `Ctrl+A` |
| Select **n**one | |
| **G**roup (Un**g**roup when a single group is selected) | `Ctrl+G` |

Character map is in the Object menu; `F2` opens it whenever a text object
is selected or being typed.

Screenshot copies the entire 320x180 screen as a bitmap, including the
pointer and any open menu or box. `F12` works while a menu or box is
open, because the program takes the screenshot before the menu or box
receives the key. Paste places the screenshot at full size, covering the
whole slide; another program receives it as an image.

Graying depends only on the selection: Undo, Redo and Paste are never
gray. While Select pixels has pixels selected, Cut, Copy and Delete are
enabled (section 6).

**Slide** (`menu_slide_background`, `menu_slide_transition`)

| Entry | Shortcut |
|---|---|
| **A**dd slide | `Ctrl+M` |
| **D**uplicate slide | |
| **R**emove slide | |
| Move **e**arlier | |
| Move **l**ater | |
| **T**itle... (with Show on the slide, section 10) | |
| **B**ackground ▸ | **C**olor..., **D**ither..., **G**radient..., **I**mage..., **E**dit, **A**pply to all |
| Tra**n**sition ▸ | **C**ut, **D**issolve, **F**ade, Wipe **l**eft, Wipe **r**ight, **B**linds, **P**ush, Apply to **a**ll |
| Ne**x**t | `PgDn` |
| Pre**v**ious | `PgUp` |
| Slide l**i**st... | `Tab` |

**Tools** (`menu_tools_pencil_tip`, `menu_tools_select_pixels`)

| Entry | Shortcut |
|---|---|
| **S**elect objects | `S` |
| Select pi**x**els ▸ | Mar**q**uee `Q`, Lass**o** `O`, By color, contig**u**ous `U`, By color, **a**nywhere `A`; **I**nvert selection `V`, gray unless Select pixels is active; **F**ill with color... `C`, gray until pixels are selected; C**r**op to selection `Shift+C`, gray until part of the picture is selected (section 6) |
| **L**ine | `L` |
| **R**ectangle | `R` |
| C**i**rcle | `I` |
| Poly**g**on | `G` |
| **P**encil | `P` |
| **F**lood fill | `F` |
| **T**ext | `T` |
| New QR c**o**de... | |
| Tip si**z**e ▸ (`+ -`) | **1** px, **2** px, **3** px, **5** px, **7** px, **9** px, each with a drawn sample |
| **M**irror ▸ | **H**orizontal `M+H`, **V**ertical `M+V`, **C**enter `M+C` (section 6) |
| Til**e**d | |
| **C**olors... | `C` |
| S**w**ap colors (gray except with the Pencil and Floodfill tools) | `X` |

The current tool and tip size are checked. Select pixels is checked
while it is the active tool. In its submenu, the shape that it selects
with is checked. Mirror's directions and Tiled are checked while they are
on. Swap colors
exchanges the two drawing colors, the left button's and the right
button's; the pencil's tip patch (section 15) updates immediately. Tip
size is the Pencil's, but while Select pixels' Brush is active it is the
Brush's, which is separate; `+` and `-` step through the sizes without
opening the menu.

**View** (`menu_view`, `menu_view_1x`, `menu_view_edge`)

| Entry | Shortcut |
|---|---|
| Zoom **i**n | `Ctrl++` |
| Zoom **o**ut | `Ctrl+-` |
| **A**ctual size | `Ctrl+0` |
| Pa**n**: `←↑→↓` | `Shift+arrows` |
| Previe**w** | `Space` (held) |
| **P**resent | `F5` |
| Present **h**ere | `Shift+F5` |
| **F**ullscreen (checked when on) | `F11` |
| **C**rosshairs (checked when on) | `F6` |
| **T**itle menu | `Esc` |

The pan row holds four arrows. Each arrow is a character of the menu font.
The arrows are 6 pixels apart. Only the highlighted arrow takes the
highlight, which fills that arrow's 6x8 character cell. The pan row's
shortcut, `Shift+arrows`, is gray at the right like every shortcut.

- The hot letter `N` highlights the left arrow. The menu stays open.
- `Left` and `Right` move the highlight between the arrows. The highlight
  stops at the first arrow and at the last arrow.
- `Space` or `Enter` pans the view one step in the direction of the
  highlighted arrow. The menu stays open.
- `Shift`+an arrow key pans the view and moves the highlight to that
  arrow.
- A click on an arrow pans the view one step. The click target is exactly
  that arrow's 6x8 character cell. A click on `Pan:` does nothing.
- Hovering over an arrow highlights the arrow.
- At 1x the entire pan row is gray. An arrow is gray when the view
  already shows that edge of the slide. `?` on a gray arrow states why
  the arrow is gray.

**Object** (`menu_object_text`, `menu_object_gif`, `menu_object_next`,
`menu_object_transform`, `gif_frames_menu`)

The menu has fourteen rows: the commands that apply to any object, then an
entry for each kind of content an object can be made of, plus an
additional entry for a polygon, two additional entries for a text object
and an additional entry for a QR code.
Each entry for a kind of content is a box or a submenu. The menu
never scrolls. An entry that does not apply to the selection is gray.

| Entry | Shortcut | For |
|---|---|---|
| **O**rder ▸ | Raise to **t**op `}`, **R**aise `]`, **L**ower `[`, Lower to **b**ottom `{` | Everything |
| T**r**ansform ▸ | Rotate **r**ight `Ctrl+R`, Rotate **l**eft `Ctrl+L`, Rotate **1**80 degrees, Flip **h**orizontal, Flip **v**ertical, then **D**istort: a picture gets four corner handles to drag (section 5.5) | Everything; Distort for a bitmap, GIF or photo (one) |
| **U**ntransform (section 5.5) | | Everything (gray when nothing would change) |
| **F**use into bitmap | | Everything |
| Fuse into bac**k**ground (section 10) | | Everything except the slide's title |
| Tile **a**s background (section 10) | | Everything except the slide's title |
| Out**l**ine... (**L**ine... for a line or an open polygon): the Outline box (section 8.3) | | Line, Rectangle, Circle, Polygon |
| I**n**terior ▸ | see below | Rectangle, Circle, closed Polygon |
| Edit **p**oints (section 5.4) | `Enter` | Polygon (one) |
| Text **s**tyle...: the Text style box (section 7.3) | | Text (a group of text objects: its color) |
| Edit te**x**t | `Enter` | Text (one) |
| Character **m**ap... | `F2` | Text (one) |
| Edit **Q**R code... (section 9.3) | `Enter` | QR code (one) |
| **I**mage ▸ | see below | Bitmap, GIF, Photo |

| Submenu | Entry | Shortcut | For |
|---|---|---|---|
| Interior | **C**olor... | | Rectangle, Circle, closed Polygon |
| | **D**ither... | | Rectangle, Circle, closed Polygon |
| | **G**radient...: the Gradient box (section 8.2) | | Rectangle, Circle, closed Polygon |
| Image | Photo **c**olors...: the PICTURE box (section 9) | `Enter` | Photo (one) |
| | Convert to **b**itmap (section 9) | | Photo |
| | **I**nterpolation ▸: **N**earest, **L**inear | | Bitmap, GIF, Photo |
| | Replace co**l**or...: the Replace color box (section 9) | `Shift+R` | Bitmap, GIF |
| | Draw **o**utline...: the Draw outline box (section 9) | `Shift+O` | Bitmap, GIF (gray while pixels are selected) |
| | Crop to **s**lide: removes the pixels that lie outside the slide (section 9) | | Bitmap, GIF, Photo |
| | (a separator) | | |
| | **A**dd frame: a bitmap becomes a GIF (section 9.1) | | Bitmap, GIF (one) |
| | Fram**e**s ▸: Edit fra**m**es (bitmap or GIF; `Enter` for a GIF), then **N**ext frame `.`, **P**revious frame `,`, Pla**y**, **H**old on this frame, Onion s**k**in `K`, **R**emove frame, Move **e**arlier, Move **l**ater, Frame **t**ime..., Frame l**i**st... (GIF) | | Bitmap, GIF (one) |
| | GIF **p**layback...: the GIF playback box (section 9.2) | | GIF |
| | Export **G**IF... | | GIF (one) |

The GIF playback box holds the playback options; the Outline box holds
the width, dashes and arrow ends, and the Text style box holds the
alignment. The text scale has no menu entries: `Ctrl+Shift`+arrows change
it on a selected text object, while a text object is being typed, and in
the Text style box.

The "For" column refers to the selection. When a drawing tool is active
and nothing is selected, it refers to the kind of object that tool creates
(section 11.1), for the color, dither, outline and text style entries. A
text object's color is set in the Text style box and changes only text
objects; the Outline box's color changes only lines and shapes, whatever
else is selected. A group offers its members' colors and styles, so a
group of text objects has Text style..., with only the color available.

The entries for specific kinds of object are in the Object menu as well as
in the right-click menus, by the rule in 11.0: the menu bar is the only
way to reach them from the keyboard, and styling the next object is done
there.

**Fuse into bitmap** replaces the selected objects with a single bitmap of
them, pixel for pixel as they are drawn, at the stacking position of the
topmost one; the slide does not change by a single pixel. A former line,
shape or text object becomes pixels: the pencil can draw on it, and it
can no longer be restyled or retyped. A GIF contributes its first frame.
Parts that lie off the slide are kept. The slide's title is excluded,
just as it is excluded from groups. A title that is stacked between the
selected objects moves just above the new bitmap, as it does for a group.
For a group, the menu offers whatever
its members' styles offer.

**Help** (`menu_help`, `menu_help_examples`)

| Entry | Shortcut |
|---|---|
| **E**xplain | `?` |
| **S**earch help | |
| **F**ind command | `/` |
| **K**eyboard shortcuts | |
| E**x**amples ▸ | **T**utorial, **S**howcase |
| A**b**out Pixel Deck... | The version, the license, Check for updates (`about`, section 11.5) |

Explain turns the pointer into the help pointer (section 14). Search help
opens the help search. In a box of help, `/` also opens the help search.
Find command opens the command bar, which finds a command by its name
(section 14.2). Elsewhere, `/` also opens the command bar. Keyboard
shortcuts opens the keys page.

Examples lists the sample decks, and each entry opens its sample deck.
An entry is named after the sample deck's file: `tutorial.pdeck` is
Tutorial, with the hot letter `T`. The release puts the sample decks in
`decks/`, next to the `pixeldeck` package (section 11.6). In a git
checkout, the sample decks are in `docs/`. A sample deck that is missing
is left out of the submenu. A copy of Pixel Deck with no sample decks,
such as a pip install, shows Examples gray. A sample deck in the installed
program's folder is a template (section 11.5).

**Unsaved mark** (`menu_unsaved`)

The unsaved mark's menu shows the deck's filename in a heading band, as
the File menu does. The highlight lands on this heading band, which shows
the deck's full path, as in the File menu. The menu opens against the
right edge of the screen.

| Entry | Shortcut |
|---|---|
| **S**ave | `Ctrl+S` |
| Save **a**s... | |

### 11.3 Menus that are too long

A menu taller than the screen scrolls. A row at the cut-off end says how
many entries are hidden: `▾ 11 more` at the bottom, `▴ 11 more` at the
top. Open recent is the example (no bar menu scrolls). Pressing an
entry's letter, or using the arrow keys, scrolls that entry into view.
The drop-down of the command bar has the same bands, but its bands are
added to its rows (section 14.2).
Screens: `menu_file_recent`, `menu_file_recent_scrolled`.

### 11.4 Right-click menus

Right-click menus are deliberately complete: they offer everything that
can be done to the clicked item.

**On an object** (`context_shape`, `context_line`, `context_text`,
`context_gif`):

1. A heading naming the object (`CIRCLE 50x50`, `TEXT Arcade 7x7 4x1`,
   `GIF 16x16 FRAME 1/4`), with `?:help` and a box's grip at its right.
2. Cu**t**, **C**opy, Copy as **b**itmap, **D**uplicate, D**e**lete, and
   **G**roup or Un**g**roup when it applies. Paste is not here (Paste here
   is in the empty slide's menu, and `Ctrl+V` works everywhere).
3. **O**rder ▸, T**r**ansform ▸, **U**ntransform, **F**use into bitmap,
   Fuse into bac**k**ground and Tile **a**s background.
   Transform holds **D**istort only when the menu is for one bitmap, GIF
   or photo. Its letter is `R` because `T` belongs to Cu**t**.
4. The Object menu's entries that apply to that kind of object
   (Out**l**ine... or **L**ine..., I**n**terior, Edit **p**oints, Text
   **s**tyle..., Edit te**x**t, Character **m**ap..., **I**mage), each
   submenu holding only the entries that apply. A line gets Line... and
   no Interior. An open polygon gets Line... and Edit points, and no
   Interior. A text object gets Text style..., Edit text and Character
   map. A GIF gets Image with Interpolation, Replace color..., Draw
   outline..., Crop to **s**lide, **A**dd frame, Fram**e**s (Edit
   fra**m**es `Enter` and the rest), GIF playback... and Export
   **G**IF.... A bitmap gets Image with Interpolation, Replace color...,
   Draw outline..., Crop to slide, Add frame, and Frames containing only
   Edit frames. A photo gets Image with Photo **c**olors..., Convert to
   **b**itmap, Interpolation and Crop to slide. For a photo in a
   palette, the Linear entry of Interpolation is gray rather than
   omitted (section 9). When several objects are selected, the menu has
   every entry that any of them has, except the entries that require
   exactly one object (Edit text, Character map, Distort, Add frame,
   Frames, Export GIF); Interpolation, like GIF playback, sets every
   selected bitmap and GIF.

So the rule in 11.1 also holds inside the submenus: an entry that does not
apply is gray in the Object menu and absent from the right-click menu.
Image > Frames is in the right-click menu as well. Its commands are for a
GIF being edited, where the tools that draw on pictures use the right
button, so no right-click menu opens; but before editing starts, each of
those commands starts it.

With the Pencil and Floodfill tools, the right button draws instead, and
with Select pixels it removes pixels from the selection (sections 4 and
6); every other tool keeps the right-click menu.

**On an empty area of the slide** (`context_background`), under the
heading `SLIDE 6 OF 8`:

| Entry | Shortcut |
|---|---|
| **P**aste here | `Ctrl+V` |
| Select **a**ll | `Ctrl+A` |
| Background **c**olor... | |
| Background **d**ither... | |
| Background **g**radient... | |
| Background **i**mage... | |
| **E**dit background | |
| Appl**y** to all slides | |
| Tra**n**sition ▸ | |
| **T**itle... | |
| Ne**w** slide after | `Ctrl+M` |
| D**u**plicate slide | |
| Slide **l**ist... | `Tab` |
| Present **h**ere | `Shift+F5` |

**Where it opens.** An object's right-click menu opens as close to the
pointer as it can without covering the objects it applies to, keeping a
6 px margin around them, by the same rule as boxes (section 12.3,
`box_spot`). When no position is clear (a menu too large to avoid a large
object), it uses the position that covers the least. Its submenus also
stay clear of those objects (11.1). The empty slide's menu, which applies
to the entire slide, opens below and to the right of the pointer, shifting
as needed to stay on screen. Either menu scrolls by the rule in 11.3 if it
is still too tall. Screens: `context_shape`, `context_text`,
`context_several`.

**Moving it.** Dragging the heading moves the menu, as with a box's
heading (section 12.3): the pointer becomes four arrows over it, and any
open submenus follow, each repositioned beside its entry by the rule it
opened with. The entries still work at the new position. Unlike a box,
the menu does not remember that position: the next menu opens according
to what is clicked. The highlight never lands on the heading of a
right-click menu.

### 11.5 Files, questions and errors

- **Open** previews the highlighted deck's first slide and shows its slide
  count.
- **A dialog with parts** (the file dialogs, the one-line prompts, the
  color chooser) follows one rule, implemented once (`ui/parts.py`):
  `Tab` moves the keyboard focus from part to part (`Shift+Tab` moves
  back); the focused part is blue and receives the arrow keys; clicking a
  part gives it the focus and also does whatever a click there normally
  does; the hint line shows the focused part's keys, keeping `Enter` and
  `Tab` and adding `Esc` and `?:help` while they fit. In a text field,
  `←→`, `Home` and `End` move the cursor, `Backspace` and `Del` delete,
  and a click places the cursor where it is clicked; the cursor blinks,
  and stays steady while keys are typed. Screens: `save_as`,
  `export_image`, `slide_title`.
- **The file dialogs' parts:** a name field for typing a file name, the
  folder list, an export's scale (`SCALE - 3x +`, 1x to 12x, set with the
  arrow keys or by clicking `-` or `+`), and Export image's format (radio
  buttons, PNG and JPEG). The keyboard focus starts on the name field, or
  on the list when there is no name field. In the list, the arrow keys,
  typing and clicking select an entry; `Enter` or a double-click opens a
  folder (and, in a list without a name field, a file) but never saves;
  and `Backspace` goes up one folder, as far as the top of the tree, `/`.
  On Windows, the top level holds the drives (`C:/`, `D:/`), so that every
  drive is reached the same way as any folder, and a folder on a drive
  reads `C:/Users/ada/`. Folders the system hides are omitted: those whose
  names start with a period, and on Windows those marked as hidden.
  Screen: `open_deck_drives`. The wheel and the scroll bar scroll the list
  (section 7.1). `Enter` in any other part saves (or exports into the
  folder shown).
  - **A file's name and the name field.** Clicking a file copies its name
    into the name field, and so does moving the highlight over it with
    the keys, as long as the name field still holds a name that was filled
    in automatically (the deck's own name, or another file's). Once the
    author has typed in the name field, moving the highlight over files
    leaves it unchanged, so a name typed first is not lost on the way to
    a folder. `Enter` on a file in the list copies its name regardless of
    what was typed and moves the focus to the name field, where `Enter`
    saves (and asks before replacing a file); the hint says
    `Enter:use this name` on a file and `Enter:open folder` on a folder.
  - **When exporting to a folder** (PNGs, PDF, HTML), the files already in
    it are listed to show what is there: `Enter` on a file exports into
    the folder shown, as on `./`, and the hint says `Enter:export`; on a
    folder it says `Enter:open folder`.
  - **Typing jumps** to the first name that starts with the typed letters.
    Letters typed within a second of each other form one search; after a
    pause, or when no name starts with them, the next letter starts a new
    search. A click also starts over.
  The list's selected row is filled blue while the list has the focus and
  gray while another part has it: one indicator for the selection, a
  fill, blue where the focus is and gray where it is not. (In Nano's
  8-pixel rows an outline would cross the descenders, and two indicators
  for the same thing would be one too many.) A file's extension
  (`.pdeck`, `.gif`, `.png`, `.jpg`) is supplied by the dialog, shown dim
  after the name and never typed; if one is typed anyway, it is removed.
- **Save as** asks for the name and the folder in this way.
- **Nothing is saved in the installed program's folder** (section 11.6).
  An update replaces that folder and an uninstall removes it, and the
  sample decks are in it. A deck opened from that folder is a template:
  **Save** opens Save as, which starts in the home folder with the deck's
  name filled in, and the sample deck stays as it was installed. The
  exports start in the home folder too. Save as and every export refuse a
  location inside that folder: a box titled `CANNOT SAVE` or
  `CANNOT EXPORT` says "This folder belongs to the installed program. An
  update replaces everything in it, and an uninstall removes it. Choose
  another folder.", and the file list stays open. Screen:
  `cannot_save_program_folder`. A copy of Pixel Deck that the installer
  did not install (a git checkout, a pip install) has no such folder, and
  saves a deck where the deck was opened.
- **New deck, Open and Quit with unsaved changes** ask first: **S**ave,
  **D**iscard or **C**ancel. Screen: `ask_unsaved`. The window's close
  button does what File > Quit does. During a presentation of a deck
  with unsaved changes, the close button ends the presentation first.
  The question then shows over the editor. While the question for quitting is
  open, another click on the close button does nothing. Before the question, everything in
  progress on the slide is finished, so that the question covers every
  change: a drag is canceled, lifted pixels are placed, a polygon in
  progress is finished as an open polygon, and a text object or a picture
  being edited is finished. Lifted pixels and the points of a polygon in
  progress are not yet in the deck. Without this step, the close button
  would quit without asking and lose them. If the question is canceled,
  the finished polygon stays on the slide.
- **Save as with the name of an existing file** asks first:
  `pitch-1.pdeck already exists. Replace it?` with **R**eplace or
  **C**ancel. `Enter` chooses Cancel, which returns to the file list with
  the name as typed. Saving over the deck's own file does not ask, since
  that is what Save does. Whether a file exists is decided the way the
  system compares names: on Windows, where capitalization does not
  distinguish files, `Notes.pdeck` exists when `notes.pdeck` is typed.
  Screen: `ask_replace`.
- **Errors** have a red frame and a `!`, and say what failed and what it
  means for the open deck. Screen: `error_box`.
- **An unexpected error** (a fault in the program while handling a key, a
  click, a timer or drawing) is never silent. Its details are appended to
  `pixeldeck-error.log` in the config folder (with the time and the
  version; a log larger than 1 MB starts over), and an error box,
  `SOMETHING WENT WRONG`, says "Your deck is still open. The details are
  in ...". Only one box appears, however many errors occur. When drawing
  fails, the program first closes the part that failed. Then it draws the
  frame again, so the screen never freezes. The program closes the topmost box or
  menu, the presentation, the preview, or the editing in place of a text
  object, a bitmap or a GIF. If even the editor alone cannot be drawn, the deck is
  written to `recovered.pdeck` in the config folder, and a plain screen
  says so and where the details are, with `Esc` to quit. A Save that
  fails for any reason says `CANNOT SAVE`. A read-only file is never
  replaced on any system: Save says `CANNOT SAVE`, and an export says
  `CANNOT EXPORT`. If File > Export > All slides as PNGs... cannot write one
  of its files, the export stops at that file. The `CANNOT EXPORT` box
  names the file and says how many files were written before it:
  "pitch-03.png could not be written to ~/decks. The first 2 pictures of
  8 were written. Your deck is unchanged." When there is no terminal to
  print to, a failure during startup is written to `pixeldeck-error.txt`
  in the home folder.
- **Save refuses a deck that could not be opened again** (section 5),
  with a `CANNOT SAVE` box that names the slide and the kind of object
  and says what to do: "pitch.pdeck was not saved. A
  text object on slide 3 is too large to save. Make that object smaller or
  delete it, then save again. Your deck is still open." The file on the
  disk keeps its bytes and the deck keeps its unsaved mark, and a Quit
  that was waiting for the save does not quit. The details are appended
  to the error log. Screen: `cannot_save_too_large`. Two objects with the
  same `id` are a fault in the program, and the editor is built not to
  cause that fault. Save repairs the two objects without a message,
  because the author cannot act on an id: the second object takes a new
  id, the fault is written to the error log, and the deck is saved.
- **Save refuses a deck that is too large to open again** (section 5).
  The `CANNOT SAVE` box says what to change. For a deck over 512 MB, the
  box says: "pitch.pdeck was not saved. The deck is too large to save. A
  deck can take at most 512 MB, and most of that size is its pictures and
  GIFs. Make some pictures or GIFs smaller or delete them, or move some
  slides to another deck. Then save again. Your deck is still open." For
  a deck.json over 32 MB, the box says that the objects of a deck, apart
  from their pictures, can take at most 32 MB, and suggests deleting some
  text objects or polygons. The file on the disk keeps its bytes and the
  deck keeps its unsaved mark. Nothing is written to the error log,
  because the author made the deck this large.
- **Paste of text that is too long for one text object** (section 5) is
  refused with a plain box titled `CANNOT PASTE`: "The text on the
  clipboard is too long for one text object. Nothing was pasted." The same
  box appears when the text would be pasted into a text object that is
  being typed in. Screen: `cannot_paste`.
- **Browsing the file list is inexpensive.** A picture's size, shown in
  the list, is read from the first 64 KB of its file. The highlighted
  entry's preview is generated in the background, one at a time, and the
  preview pane says `reading...` meanwhile. A GIF's preview is made from
  its first frame alone (its frames are only counted), and a PNG larger
  than 24 megapixels is not decoded for the preview
  (`too large to preview`).
- **File > Preferences...** opens a box in the middle of the screen with a
  heading band and its grip, like the question boxes (section 12.3):
  `PREFERENCES`, then a row for each preference with radio buttons side by
  side, and the keys `Enter:ok  Esc:cancel  ←→:choose  Tab:next  ?:help`.
  `Tab`, `↑` and `↓` move the focus from one row to the other, and `←→`
  choose along the row that has the focus; each row's letters and clicks
  work whichever row has the focus. `Enter` saves the choices for
  the next time the program starts; `Esc` restores the settings the box
  opened with.
  - `Mode  (•) Dark  ( ) Light`. `D`, `L`, `←→` and a click
    choose, and the entire screen switches to the chosen mode
    immediately, including the box; nothing behind the box is dimmed, so
    the slide and the status readout show the change too.
  - `Bars  (•) Default  ( ) Custom...  ■`: the color of the bars beside
    the picture, which appear where the window does not match the
    picture's shape, at its sides or above and below it (section 2).
    Default (`F`) is the mode's own gray. Custom... (`C`, `←→` or a
    click, and again each time it is chosen, to change the color) opens
    the color chooser over the box, titled `BAR COLOR`, set to the bars'
    current color; the bars follow the chooser as it changes. The
    chooser's `Enter` returns to the box with that color, and its `Esc`
    returns with the previous choice. It is a single color, the same in
    every mode. The bars are always solid, whatever the chooser's alpha
    strip says; the color is not added to any deck's recent colors; and
    presenting keeps its black bars. The square at the end of the row
    shows the bars' color, since a window with the picture's own shape
    (fullscreen on a 16:9 screen) has no bars to show it.

  The preferences are stored in `prefs.json` next to the recent list, in
  `~/.config/pixeldeck/` (`$XDG_CONFIG_HOME/pixeldeck/` when that is set)
  on Linux and in `%APPDATA%\pixeldeck\` on Windows: `mode`; `bars`,
  three numbers (red, green, blue) or nothing for Default; and
  `import_folder`, the folder the last picture was imported from (section
  9). A missing or damaged file, or a mode the program does not
  recognize, means Dark; a bars color it cannot read means Default.
  Screens: `preferences`, `light_preferences`, `preferences_bars`.
- **Help > About Pixel Deck...** (`B`, at the bottom of the Help menu)
  opens a question box (described above) titled `ABOUT PIXEL DECK`: the
  version, "Slide decks in pixel art.", the license and the web address,
  one line each, and the buttons **Check for &updates** and **&Close**.
  The version is `pixeldeck.__version__`, the program's single version
  number (`pyproject.toml` reads it; `pixeldeck --version` prints it).
  Checking requests the `VERSION` file from the release address, in the
  background (the same way a large picture is loaded, section 9), while
  the box says `Checking for updates...`, and waits at most 10 seconds.
  The check ends in one of four ways: up to date (`&Close`); a newer
  version, with **&Update now** and **&Later**; a newer version for a copy
  that the installer did not install (a git checkout, a pip install), with
  an explanation of how to update such a copy (`&Close`); or the update
  server could not be reached (**Check &again**, `&Close`). Update now does what
  `pixeldeck --update` does (section 11.6) and then says "Version X is
  installed. To use the new version, quit Pixel Deck and start it again.", with
  **&Quit now** (which asks about unsaved changes first, as File > Quit
  does) and **&Later**: the program's files have just been replaced, and
  the running program should not continue reading them. This is the only
  time the program connects to the internet, and only when the user
  chooses to check (section 18). Screens: `about`, `about_newer`,
  `about_current`.
- **A message** that a requested action cannot be done here, although
  nothing went wrong, is a plain box with **O**K: no red frame and no
  `!`. It ends by saying what was and was not changed.
- **File > Export** is a submenu: PNGs, GIF, PDF, HTML and Image, each
  label saying what it exports: All slides as PNGs..., Selected GIF...,
  Deck as PDF..., Deck as HTML..., Selection as image.... The labels are
  short enough to keep the submenu beside File (141 px wide, at x 176 to
  316). The image formats (PNG or JPEG) are chosen in the dialog, not
  named in the menu, since naming them would push the submenu below its
  entry (a test checks that it stays beside File). Screen:
  `menu_file_export`.
- **Export PNGs** asks for a folder and a whole-number scale, 1x to 12x,
  defaulting to the screen's scale. The first row, `./`, means "export
  here"; `Enter` on any other folder opens it; `Tab` moves the focus to
  the scale. The files are named after the deck: `deckname-01.png`,
  `deckname-02.png`. If any of the files it is about to write already
  exists in the folder, it asks first, once for the entire export, using
  the same box as Save as, titled `REPLACE FILES`:
  `pitch-01.png and 2 other files already exist. Replace
  them?` When only one file would be replaced, the box is titled
  `REPLACE FILE` and says `pitch-02.png already exists.
  Replace it?` The buttons are **R**eplace and **C**ancel. `Enter`
  chooses Cancel, which returns to the file list without writing
  anything. Screens:
  `export_pngs`, `ask_replace_pngs`.
- **Export PDF** asks the same way, for a folder and a scale, and writes
  a single file, `deckname.pdf`: one page for each slide, in order, each
  page a single image of the slide at that scale, losslessly compressed
  and marked not to be smoothed. Every page is 960x540 points, a 16:9
  slide. A GIF shows its first frame. If `deckname.pdf` already exists in
  the folder, it asks before replacing it, as Save as does. It requires
  nothing to be installed. Screen: `export_pdf`.
- **Export HTML** asks for a folder, as Export PDF does, but not for a
  scale: the page uses the largest whole-number factor that fits whatever
  screen displays it. Beside the folder list it shows `WEB PAGE`, the
  number of slides, that GIFs play, and the file name. It writes a single
  file, `deckname.html`, a web page that presents the deck (section 10),
  and asks before replacing an existing file. The file contains everything
  it displays, with the images embedded in it, and needs no other files:
  it loads nothing and sends nothing, and a policy in its header forbids
  it to, so this holds even when it is hosted on a website. Any browser
  from the last ten years opens it, on a computer or a phone. It requires
  nothing to be installed. Screen: `export_html`.
- **Export GIF** writes the selected GIF as a single `.gif` file. It asks
  the way Save as does, for a name (initially the deck's name and the
  GIF's number in the deck, `pitch-gif2`), with the same keys, and for a
  whole-number scale, 1x to 12x (initially 1x); if a file with that name
  already exists, it asks first. The file contains the GIF's own pixels,
  upright, not stretched or rotated as on the slide, each pixel enlarged
  to a block of the chosen scale. It plays the way the slide plays it:
  its speed setting changes the frame times, Ping-pong is written out
  forward and back, Play once does not loop, and a held frame is written
  as that frame alone. A GIF that plays as it was imported, at 1x, is
  written byte for byte as the original file. Each frame time is rounded
  to hundredths of a second and is never under 20 ms, which viewers would
  slow down. A pixel is transparent in the file when it is less than 50%
  opaque. A GIF frame holds at most 256 colors, with transparency counting
  as one: a frame with more is refused, with `Frame 3 has 300 colors and a GIF holds
  256. Nothing was written.`, since colors are never reduced (section 18).
  Screen: `export_gif`.
- **Export image** writes the selected objects, of any kind, as a single
  image file: drawn together as the slide draws them, complete (including
  any parts off the slide), within their combined bounding box, with a
  GIF on its first frame. It asks the way Export GIF does, for a name
  (initially `pitch-image`) and a scale, 1x to 12x (initially 1x), each
  pixel enlarged to a block of the chosen scale; if a file with that name
  already exists, it asks first. The format is chosen with the radio
  buttons beside the list, PNG by default, and sets the file's extension.
  The preview pane shows the size of the resulting file. A PNG is
  transparent around the objects and wherever they are transparent. A
  JPEG cannot be transparent, so the objects are drawn over the slide's
  background (black where they extend off the slide). It is written at
  quality 95 with every pixel's color kept (no 4:2:0 subsampling, which
  smears the colors of pixel art), and it requires Pillow, as reading a
  JPEG does (section 9). Without Pillow: `Pixel Deck needs
  Pillow to write pic.jpg as a JPEG. Install Pillow, or export a PNG
  instead. Nothing was written.` PNG and JPEG are the only formats: BMP and TIFF offer nothing
  beyond PNG, WebP is not supported everywhere, and SVG viewers can show
  seams between the squares that make up its pixels. Screen:
  `export_image`.

### 11.6 Installing, updating and removing

Pixel Deck is installed for a single user, in that user's own folders,
without administrator rights. A release consists of six files:
`pixeldeck.zip` (the program, two sample decks, the README and the
license), `VERSION`, `SHA256SUMS`, and the scripts that start an install:
`install.sh` (Linux: `curl -fsSL <address>/install.sh | sh`) and
`install.ps1` with `install.cmd` (Windows: `irm <address>/install.ps1 |
iex`, or a double-click on `install.cmd`). `make release` writes them into
`dist/release/` (`devtools/release.py`), and `make install` builds the
release and runs its install script. The scripts find a Python 3.10 or
newer that includes tkinter, by running it. The installed program is
started by that Python, so it needs a Python that will remain installed.
On Linux, the system's own Python (`/usr/bin/python3`) is preferred, and
one inside an active virtual or conda environment is skipped unless
`PIXELDECK_PYTHON` names it. On Windows, the Microsoft Store Python is
skipped, identified by the path Python reports for itself, because it
redirects writes under `%LOCALAPPDATA%`. When no suitable Python is found,
the scripts show the single command that installs Python, exactly as it will
be run, and offer to run it (on Linux, the distribution's package, with
sudo; on Windows, `winget ... --scope user`, whose options accept
Python's license, which the script states), and then search again. They
offer to install Pillow and, on Linux, the clipboard tool, each as a
separate question. Then they download the zip, verify it against
`SHA256SUMS`, unpack it, and run `pixeldeck/installer.py` from it, which
does the rest the same way on both systems. `install.sh` does all of this
inside one function that is called on its last line, so a download cut
off partway runs nothing. `PIXELDECK_SOURCE`, a folder or a web address,
replaces the release address everywhere, so the entire process can be
tested from `dist/release/` before anything is published. A web address
must use `https://`, and must keep using it through redirects, unless
`PIXELDECK_SOURCE` names it (a test server). Windows' own programs are
called by their full paths under `%SystemRoot%\System32`, never by a bare
name, which would be looked up in the current folder first.

| | Linux | Windows |
|---|---|---|
| The program | `~/.local/share/pixeldeck/app/` | `%LOCALAPPDATA%\Programs\PixelDeck\app\` |
| Started by | `~/.local/bin/pixeldeck` | the Start menu's Pixel Deck (no console window); `pixeldeck` in a terminal, from `bin\` on the user PATH |
| Menu entry, file type | `~/.local/share/applications/`, `mime/packages/` | the Start menu; `HKCU\Software\Classes` |
| Removed with | `pixeldeck --uninstall`; `uninstall.sh` | the same; Settings > Apps; `uninstall.cmd` |
| The record | `install.json` beside `app/` | the same |

**The icon** is a fanned-out deck of slides with stepped pixel edges,
drawn at 16, 32 and 48 pixels (`icons/`). `devtools/icons.py` generates
the files the program uses, in `pixeldeck/data/icons/`: the three
drawings; 64, 128 and 256, which are the 32-pixel drawing enlarged 2x, 4x
and 8x by repeating each pixel, never resampled; and `pixeldeck.ico` with
16, 32, 48 and 256 for Windows. The window shows the icon (in the title
bar, the taskbar and the window switcher), and so do the menu entry and
the Start menu shortcut. The window's class is `Pixeldeck`, which the
Linux menu entry names, so the desktop associates the two; on Windows the
program has its own taskbar identity (`PixelDeck.PixelDeck`), so the
taskbar shows its icon rather than Python's. Once its window is shown,
the program also gives the window the command, name and icon that start
Pixel Deck again. A taskbar pin of the window therefore starts Pixel Deck
rather than Python. A copy run from the source, which has no `launch.py`,
does not set them. The file type names Pixel Deck and its icon for
Explorer's Open with list, which would otherwise show Python's. Deck
files show the icon in the file manager on both systems.

Installing again repairs the installation, and is also how an update is
installed. Neither installing nor updating ever touches the preferences
or the recent list. An existing `app/` folder with no install record is
not replaced unless the installer is run with `--force`. Pillow in `lib/`
is updated by every install and update (`pip --upgrade`), since it reads
untrusted files, and a copy built for an older Python stops importing
under a newer one.

**A failed install or update leaves a working program and a true record.**

- The new copy of the program is built in `app.new/` next to `app/` and
  swapped in by two renames: `app/` to `app.old/`, then `app.new/` to
  `app/`. If the first rename fails because the folder is in use, nothing
  has moved. If the second rename fails, `app.old/` is renamed back.
  Either way the previous version still works, and the message says so.
  On Windows a refused rename is tried again for two seconds, because a
  folder that a program has just stopped using can stay locked for a
  moment. If the previous program could not be renamed back, the next
  install restores the previous program before it does anything else.
- The record names the version that is really in `app/`. The new version
  is written to the record only after the new program is in place.
  `pixeldeck --update` compares the release with the version it reads
  from the program in `app/`, not with the record.
- The record marks an install as unfinished from its start to its end
  (`finished`). An install can stop after the swap, for example because
  the disk is full or a folder cannot be written. The new program is
  then in place and the record still says unfinished. `pixeldeck
  --update` then installs the same release again to finish the install,
  and `installer.py status` says that the installation did not finish.
- `pixeldeck --update` downloads `VERSION` and, when it is newer, the
  release, and installs it with the release's own installer. When that
  installer fails, the message says which version is installed now, read
  from `app/`: the previous version, the new version with its
  installation unfinished, or no version.
- Anything that the system refuses is reported in one sentence that
  names the step, never as a traceback, and says to run the installer
  again.

**The installer replaces only files it owns.** Outside the program's
folder it writes the launcher, the menu entry, the file-type entry, the
icons, and on Windows the Start menu shortcut. A file that already exists
at one of those locations is replaced only if the installer wrote the
file and nobody has changed the file since. The installer accepts any of
three signs of that:

- The record lists the file, and the file's checksum is still the
  checksum in the record.
- The file already holds exactly what the installer would write.
- The file carries the installer's mark (`pixeldeck-installer`) and no
  record lists the file. An install that stopped partway leaves a file
  in that state.

Any other file is kept: a file of another program, a link, and a file
that was changed after the installer wrote it. The summary lists each
kept file, and says to move or delete the kept file and run the
installer again to get Pixel Deck's own file. The rest of the install
still works: when the launcher was kept, the menu entry starts the
program directly instead of through the launcher. A kept file is never
added to the record, so no uninstall removes a kept file. The installer
writes each file completely under a temporary name in the same folder
and then moves the file into place, and it never writes through a link.
When a file cannot be written, for example because its folder has no
write permission or because Windows fails to make the shortcut, the
installer skips that file. The install finishes, the summary lists the
skipped file, and only the feature that the file provides is missing.

**The sample decks are templates.** They are in `app/decks/`, which an
update replaces and an uninstall removes. Help > Examples opens the
sample decks (section 11.2). Pixel Deck never saves a file in the
program's folder (section 11.5), so nothing a user saves is in the
folder that is replaced.

The launcher (`~/.local/bin/pixeldeck`, `bin\pixeldeck.cmd`) checks that
its Python still exists; if it is missing, the launcher says so and tells the
user to run the installer again. On Windows, the two batch files, the
launcher and `uninstall.cmd`, are plain ASCII, since `cmd.exe` reads a
batch file in the console's code page and never as UTF-8. Paths inside
the installation are referenced through the batch file's own folder
(`%~dp0`), other paths through `%LOCALAPPDATA%`, `%APPDATA%` or
`%USERPROFILE%`, and a literal `%` is doubled. Only if some non-ASCII
text still remains (a Python in a folder that no variable covers) does
the file switch the console to UTF-8 first. The Linux menu entry's `Exec`
line is quoted according to the Desktop Entry rules, so a home folder
with any characters in its name works.

**Removal is designed to be safe, since it is done often.** It removes
what the record lists and nothing else, and only in the locations an
install writes to; a record naming any other location is refused. A file
outside the program's folder is removed only if it is unchanged since it
was written (its checksum is in the record); a changed file is kept, and
the uninstaller reports it. Inside the program's folder, it removes its
own folders and files by name, never the folder as a whole; the folder
itself is removed only when that leaves it empty. Links are removed as
links, never followed. A registry value is removed only if it still holds
what was written, and only Pixel Deck's own entry is removed from the user
PATH. Folders the install created are removed if they are empty or
contain only caches generated by the desktop's own tools. It asks before
removing the preferences, and keeps them by default. It can be run again
after a failure or after files were removed by hand. A registry value that
cannot be read for any reason other than being absent stops the install
or uninstall, so the user PATH is never mistaken for empty and overwritten
with only Pixel Deck's entry. The scripts `uninstall.sh` and
`uninstall.cmd`, written next to `app/`, remove the same files without
Python, in case Python has been removed first. They follow the same rule
for a file outside the program's folder: each compares the file's SHA-256
with the record's and removes the file only if they are equal.
`uninstall.sh` uses `sha256sum`, `shasum` or `openssl`, whichever the
system has, and `uninstall.cmd` uses PowerShell's `Get-FileHash`. A file
that was changed, and every file whose checksum cannot be computed, is
kept, and the script says so. `uninstall.sh` also
rebuilds the desktop's caches and removes the folders the install created
(only if they are empty), and `uninstall.cmd` removes Pixel Deck's entry
from the user PATH as it is stored, leaving its `%VARIABLES%` unexpanded
and keeping its type. The tests install, update, repair and remove into a
simulated home folder, with a stand-in registry for Windows
(`tests/unit/test_installer.py`).

## 12. Hints

- Wherever the program tells the user what a key does, the hint is
  written `key:action`, with no space, and the key is drawn in yellow:
  `Enter:import  type:jump  Esc:cancel`.
- **The action is drawn with a capital letter**, and the key is drawn as
  written: `Enter:Import  type:Jump  Esc:Cancel`, because lowercase letters
  are harder to read in Nano 3x5. `ok` is drawn `OK`. This document, the
  code and the help text write hints in lowercase; only the drawing
  capitalizes them, so the written and drawn forms differ only in that
  one letter.
- **Two adjacent arrows in a key are separated.** Nano's `←` and `→` each
  fill their cell, so in a key such as `←→:Value` the program inserts one
  pixel between two arrows that would otherwise touch. The font itself
  stays fixed-width.
- Every picker, dialog and multi-step tool ends with a line of hints.
- Every box with more than one line of keys ends with the same line,
  `Enter:OK  Esc:Cancel  ?:Help`: the color choosers, the Outline, Text
  style, Replace color, Draw outline, PICTURE, Playback and Gradient
  boxes, and the dither chooser.
- Every hint line includes `?:help`.
- **Gesture hints.** When nothing else claims the hint line (the help
  pointer's hint, a GIF's keys, a tool's steps and the empty slide's hint
  all take priority), the hint line shows a key that changes the gesture
  in progress. It shows that key only while the key can still affect the
  gesture, and only while the editor is in front, not under a menu or a
  box:

  | Moment | Hint line |
  |---|---|
  | Dragging a rectangle | `Shift:square  ?:help` |
  | Resizing a bitmap or GIF that keeps to whole multiples of its size (Nearest) | `Ctrl:free resize  ?:help` |
  | Resizing a photo by a corner, which preserves its aspect ratio | `Ctrl:stretch  ?:help` |
  | `Shift` held with the Pencil, while the line a click would draw is shown (section 6) | `Click:draw line  ?:help` |
  | For 2 seconds after the Pencil is selected or its background color changes | `Rt.clk.:erase  ?:help` while that color is fully transparent; otherwise `Rt.clk.:background  ?:help` |
  | Pixels selected with Select pixels, until the selection is cleared | `Ctrl+Shift+drag:move outline  C:color  ?:help`, or a shorter version where that does not fit (section 6), in a bitmap and in a GIF's frame alike |
  | Select pixels active, with no pixels selected yet | `Shift:add  Ctrl/Rt.clk.:remove  ?:help`. This tells the user what the two keys and the right mouse button do with every shape before the user needs them; nothing else on the screen says so. The Brush adds pixels without any key, so with the Brush the line is `Ctrl/Rt.clk.:remove  +-:size  ?:help`, or `Ctrl/Rt.clk.:remove  ?:help` where that does not fit. The line is too long to share the bottom row with the readout, so the readout moves to the top-right corner. (`Rt.clk.` keeps the line short; everywhere else the right mouse button is spelled out.) Screen: `pixels_in_hand` |

  A gesture hint goes in a corner where it can be shown safely: following
  the rule of section 12.1, it stays clear of what is being edited, of the
  tag that measures the drag and of the pointer, and it leaves the readout
  a place of its own whether the readout is showing or has faded. If no
  corner can hold the long line that way, the program tries the shorter
  line without its second key. If no corner can hold any line, the hint
  is not hidden by what is on the slide: the program shows the longest
  line that a corner can hold clear of the tag, the pointer and the
  readout, drawn over what is being edited, in the corner where it covers
  the least. This happens with a picture zoomed to fill the screen, or
  with a picture that leaves less than 8 px above and below it. Only the
  pointer and the tag, which move, can leave the hint without a corner,
  and only briefly. The tool's help always describes the entire gesture.
  Screens: `drag_rectangle`, `resize_gif`, `editing_1_to_1`,
  `marquee_hint`.
- Where each item in a set is selected by its own letter, the items are
  named with that letter highlighted (**S**elect, **L**ine) instead of
  being listed as bare keys.

### 12.1 Keeping out of the way

The program always runs fullscreen, with no space around the slide to
put things in. So the items it shows over the slide while the user works
on it, the editor's hint line and the status readout with its note, must
never get in the way. Each has a home corner and alternative positions:
the hint line's home is the bottom-left corner and its alternative is the
top-left corner (below the menu bar when the menu bar is showing); the
readout's positions are listed in section 11.1. Each item is placed where
it covers none of the following:

- **Another part of the interface.** An item is never placed where it
  would overlap or touch another part of the interface. The hint line is
  placed first, then the readout.
- **What is being edited in place:** a text object being typed in, a
  bitmap the pencil is drawing in, a GIF's frame and its frame bar; and,
  when nothing is being edited, the `↵` mark next to a selected text
  object or GIF (section 12.2). The item keeps 8 px clear of these,
  because that is where the pointer is about to go.
- **The pointer.** The item leaves its position when the pointer comes
  within 8 px of it, and returns home once the pointer is 24 px clear of
  home. The two distances differ so that the item does not flicker when
  the pointer is near the boundary.
- **The tag that measures a drag** (`44x96`): the hint line also keeps
  8 px clear of the tag.
- **A color chooser kept open** (section 8.1): both items keep 8 px clear
  of it, wherever it is dragged.

The hint line is repositioned after every event, even while the readout
is hidden.

An item stays at home whenever home is free; otherwise it stays where it
is while that position is free, and otherwise it moves to the first of
its positions that is free. When no position is free (for example, with
a GIF zoomed to fill the screen), it takes the position that covers the
least of what is being edited. What is on the slide never hides either
item, nor a gesture hint (section 12). While the help pointer is active,
both items stay where they are so that they can be clicked, and the help
pointer's own hint (`Click:explain  /:search help  Esc:cancel`) serves as
the hint line. If that hint would reach the readout at home, the readout
moves to the top-right corner while the help pointer is active. While a menu or a box is open over the slide, the tool's gesture
hint is not shown, and the readout returns home if home is clear of the
current hint line and of what is being edited. (So a readout that Select
pixels' hint line pushed up comes back down when the Tools menu opens.)
A GIF's frame bar belongs to the GIF and is placed before anything else
(section 9.1). The frame bar is a part of the interface, so the hint line
and the readout never overlap it. When the frame bar and the hint line
take every corner that the readout can use, the readout moves along the
right edge of the screen. It stops just below or just above one of those
parts, so that no two parts of the interface overlap.

Hint lines inside pickers and dialogs are part of their panels and do
not move.

### 12.2 The `↵` mark

`Enter` edits a selected text object (or a GIF's frames, or a bitmap with
the Pencil), and a small mark on the screen indicates this.

- **What it looks like:** a small `↵` (the down-and-left arrow of the
  Enter key), white with a black outline so that it shows on any slide.
- **When it appears:** when exactly one text object, GIF or bitmap is
  selected. It does not appear when several objects are selected, or
  while the selected object is being typed in, drawn in, dragged, resized
  or rotated.
- **Where it goes:** next to the lower-right corner of the selection box,
  placed by one rule in every case. Of the possible positions on the
  screen around that corner, the mark takes the one that best meets these
  goals, in order of priority:
  1. It stays clear of the rotation handle, with its nearest pixel at
     least 2 px from the handle so that one slide pixel shows between
     them. Its own box also stays clear of the twinkling outline and of
     the pixel just outside it, so a click on the mark is never mistaken
     for a resize.
  2. Its nearest pixel is exactly 2 px from the selection box.
  3. Its middle is as close to that corner as possible.

  Around a selection of one or two characters (at most 10 by 12 px), the
  rotation handle can leave no position 2 px out, so the mark keeps clear
  of the handle 3 or 4 px out instead. The mark is placed in screen
  pixels, so it stays the same size at any zoom.
- **Always on screen:** when the corner is off the screen (because the
  selection is near or past an edge of the slide, or partly scrolled out
  of view when zoomed in), the rule uses the nearest point inside the
  screen as the corner. The mark is moved onto the screen and still
  follows as much of the rule as it can. Whenever the mark shows, it is on
  the screen, even when its object has been scrolled entirely out of
  view, and it is below the menu bar when the menu bar is showing. Screen:
  `enter_mark_off_view`.
- **Clicking it** does what `Enter` does: it starts typing in the text
  object with the cursor at the end, edits the GIF's frames, or makes the
  Pencil the active tool for drawing in the bitmap. The mark is an easier
  target than double-clicking the single-pixel strokes of a thin font.
- The status readout and the hint line keep out of its way (12.1).
- No single key starts typing in a selected text object, because single
  letters are tool and drawing keys. The mark serves as the hint.

### 12.3 Where boxes open, and moving them

The choosers (color, dither, gradient, font, character map, the Outline
and Text style boxes) and the one-line prompts change something on the
slide while they are open, so they open where that change can be seen.
The dialogs (the file lists, the slide and frame lists, the questions and
messages, Preferences) open in the middle of the screen.

- **Where:** as close to the pointer as possible (a prompt opens in the
  middle of the screen) without covering what it changes, keeping 6 px
  clear of each object it acts on (the text object being typed in, or
  otherwise each selected object), of what is being edited in place, and
  of a GIF's frame bar. When no position is clear (for example, a chooser
  too large to avoid a large selection), the box takes the position that
  covers the least. A box is always entirely on the screen
  (`editor/placing.py`, `box_spot`).
- **Moving:** every box that pops up can be moved. The heading row of
  every such box, of every dialog, and of every help box and Search help
  (section 14) is a lighter band, the same color as a right-click menu's
  heading, which also drags that menu (section 11.4). At its right end is
  a grip of 3 by 3 dots (3 by 4 in a right-click menu's taller heading).
  Pressing the heading and dragging moves the box; the pointer shows four
  arrows (section 15) over the heading and while dragging. Text at the
  right of a heading stops short of the grip. In the dither chooser, the
  two colors' keys in the heading are clicked, not dragged.
- **Partly off the screen:** every box opens entirely on the screen, but
  the user can drag it partly off, as long as enough of its heading stays
  on the screen to grab it again: the full height of the heading and
  24 px of its width (at least the grip when the box extends off the left
  edge, and the start of its title when it extends off the right). This
  lets the user push a box almost entirely out of the way of what it
  would cover. This applies to every box, dialog, help box and Search
  help; a right-click menu always stays entirely on the screen. Screen:
  `box_off_screen`.
- **Remembered:** until the program quits, each kind of box opens as
  close as it can to where the user last moved it, by the same rule (so
  it is entirely on the screen again). A dialog opens exactly there if
  all of it fits on the screen, and otherwise as close to there as keeps
  all of it on the screen. (A question opened partly off the screen could
  show only a sliver of its heading, and `Enter` would answer it unread.)
  A color chooser opened from another box counts as a color chooser, and
  all the file lists count as one kind.
- **Help:** clicking a heading with the help pointer explains it
  (`box.heading`).
- Screen: `box_dragged`.

## 13. Scrolling

- Lists that can outgrow their panel (fonts, files, slides) have a 3 px
  scroll bar at their right edge. It is drawn only when the list has more
  items than fit.
- Menus use the `N more` rows of section 11.3.

## 14. Help

`?` (`Shift+/`) shows the help for the current situation. The table
lists the situations in the order that they are checked. The Help menu (section 11.2) lists `?` as the shortcut of
Explain.

| Situation | `?` does | Screen |
|---|---|---|
| A menu is open | Explains the highlighted entry, or the menu itself if no entry is highlighted. | `help_menu_item` |
| A GIF's frames are being edited | Changes the mouse pointer into the help pointer, so that the user can click the frame bar and the note. | |
| A menu is open, with a gray entry highlighted | First says what the entry requires, then explains it (section 11.1). In a right-click menu with nothing highlighted, explains how menus work, under the menu's own heading (`SLIDE 1 OF 1`). | `help_gray_entry` |
| No menu is open (whether or not something is selected) | Changes the mouse pointer into the help pointer. A left click explains what it is on: an object explains itself and lists what can be done to it. `Click:explain`, `/:search help`, `Esc:cancel`. A selection does not change this, because a newly drawn object is always selected (section 6). | `help_pointer`, `help_clicked`, `help_selected_object` |
| Presenting | Shows the card of present mode's keys (section 10). | `present_keys` |

Anything can be clicked with the help pointer, including parts of the
interface such as the deck name or the status readout.

While the help pointer is active, every key does what it normally does,
and only the mouse buttons behave differently. The help pointer stays
active until it is closed:

- **The keys work as usual.** A tool key changes the tool, `PgDn` shows
  the next slide, and holding `Space` shows the preview. Holding `Alt`
  shows the menu bar, and tapping `Alt` leaves the bar visible.
  `Alt`+letter or `↓` opens a menu, `↑` and `↓` highlight its entries,
  and `→` opens a submenu. The menu opens beneath the help pointer, and
  moving the pointer over an entry highlights it.
- **A left click explains** whatever it is on, including a menu's name
  on the menu bar, a menu entry, and an entry that has a submenu. The
  click does not run the entry or open the menu, and the menu stays
  open.
- **A right-click opens the right-click menu**, whatever tool is active.
  While a menu is open, a right-click explains, as a left click does.
- **With the Pencil or Floodfill**, the arrow keys move the pointer, and
  `;` explains what is under the pointer. `'` opens the right-click
  menu. Holding `Ctrl` does not switch the pointer to the eyedropper.
- **The help pointer keeps three keys.** `/` opens Search help, also
  while a GIF's frames are being edited. `?` explains the highlighted
  entry when a menu is open, and otherwise closes the help pointer.
  `Esc` closes the innermost open item first (section 3), so a menu that
  is open over the slide closes before the help pointer does.
- **A key that opens a dialog or a picker closes the help pointer**, for
  example `Ctrl+O` or `C`, and so does a menu entry that opens one.
- While a help box is open, the keys are the help box's (below).

A **help box** has a yellow frame, a heading (`?` and the name of the
item it explains), `Esc:close`, a few lines of plain text, and the
relevant keys as hints. For a menu entry, the hints give its shortcut and
its path from the menu bar (`Alt+F A`). The box opens beside the
highlighted menu entry, or hangs below the pointer with its right edge
just past the pointer.

A help box is never taller than the screen. When its text has more lines
than fit, the box is as tall as the screen, the keys stay at the bottom,
a scroll bar appears to the right of the text, and `↑↓:scroll` joins
`Esc:close` in the heading (or follows the keys if the heading has no
room). The mouse wheel scrolls the text three lines at a time, wherever
the pointer is; `Up` and `Down` scroll one line, `PgUp` and `PgDn` one
page, and `Home` and `End` go to the top and the end. The scroll bar can
be pressed and dragged. Screen: `help_scrolled`.

A click inside a help box is a click on the box: the box stays open, and
nothing beneath it is clicked or explained. A click anywhere else closes
the box and, if the help pointer is active, explains what was clicked.

Dragging a help box's heading moves the box, as with any other box
(section 12): the heading is a lighter band with the grip at its right
end, its hints stop short of the grip, and the pointer shows four arrows
over it and while dragging. The user can therefore move a help box off
what it covers and keep it open. Like a right-click menu, a help box
always opens next to what it explains, never where the previous help box
was moved. Dragging Search help's heading also moves it, and like a
dialog, Search help then opens where the user moved it, until the
program quits. (The card of present mode's keys is not an editor box and
does not move.)

### 14.1 Searching help

Pressing `/` while the help pointer is active, or in any help box, opens
**Search help** over it (`editor/search.py`, `HelpSearch` in
`editor/help.py`). Every help box ends its keys with `/:search help`, and
the help pointer's hint line includes it. Elsewhere, `/` opens Find
command (section 14.2). While text is typed in a text object or a box,
`/` is an ordinary character.

- The query field has keyboard focus from the start. Typing filters the
  list below it, best match first. `↑↓` and a click select a row, `PgUp`
  `PgDn` move by a page (the number of rows shown, minus one), `Home` and
  `End` go to the first and last rows, and the mouse wheel scrolls. When
  the list is longer than its eleven rows, it has a scroll bar, which can
  be dragged. Each row names a topic and, at the right, the shortcut of
  the topic's command. The line below the list gives the highlighted
  topic's menu route in words (`Tools > Pencil`).
- `Enter` or a double-click opens the highlighted topic in a help box over
  the list (with its shortcut and `Alt` path, as when opened from a
  menu). `Esc` in that help box returns to the list, with its query and
  highlighted row unchanged. `Esc` in the search returns to the help box
  or help pointer it was opened from, with the menu, selection or dialog
  beneath unchanged.
- What it finds: every help topic, listed once, under every name the
  topic goes by. These names are the labels of the commands the topic
  explains (an alias such as Paste here, or a slide list's Add, leads to
  the same topic and is listed once), the topic's title, and everyday
  words for it (`also:` in the help file: "eraser" for the Pencil,
  "arrowhead" for the Outline box, "make a GIF" for Add frame and Edit
  frames). When two topics share a name, each is listed with the last two
  steps of its menu route (`Tools > Floodfill`, `Object > Interior`).
- Ranking: a name that equals the query ranks first. Next comes a name
  that begins with the query, then an everyday word that equals the
  query or begins with it, then a name or everyday word that contains
  the query as whole words. A name that begins with the query therefore
  ranks above an everyday word that equals the query: `keyboard` finds
  Keyboard shortcuts before Shortcut keys. Next come topics where each
  word of the query starts a word of a name, of an everyday word, of the
  menu route, or, ranked lowest, of the text.
- An empty query lists every topic by name, for browsing. A query that
  finds nothing says so and remains editable.
- The box is 176 px wide and centered on the screen; a long query shows
  its end. Screen: `help_search`.

Every feature must be easy to discover. The menu bar therefore shows
`Help:?`. The heading of every right-click menu, every hint line and the
title menu show `?:help`.

### 14.2 Finding a command

Pressing `/` opens **Find command**, the command bar
(`editor/commands.py`). Help > Find command opens it too. The command bar
is an alternative to navigating the menus. It finds a command by its name
and runs the command as the command's menu entry does.

- In a box of help and while the help pointer is active, `/` opens
  Search help instead (section 14.1). While text is typed in a text
  object or a box, `/` types a slash.
- Opening the command bar ends nothing. The text being typed, the drawing
  in a picture, a GIF's frame editing, the pixels lifted by Select pixels
  and the 50% view all stay as they are. The command that the user then
  runs follows its own rules, as it does when its menu entry runs it. In
  the 50% view, a command that is not for the 50% view first returns to
  1x and runs there, as the command's key does.
- The command bar has two parts. The field's row takes the place and the
  height of the menu bar, with the rule below the row. The row starts
  with the mark `/` in the color of keys, and the field follows the mark,
  with a block cursor. The query field has keyboard focus from the start.
  Below the field's row, the matches drop down as a menu: a panel with
  the rows of a bar menu, in the menu font. The drop-down is always as
  wide as the screen, and its width never changes while the user types.
  Unlike a box, the command bar does not move.
- The drop-down shows 6 commands. When more commands match, the bands
  `▴ N more` and `▾ N more` show above and below the 6 rows, as in a menu
  that scrolls (section 11.3). The bands are added to the 6 rows. They
  never take the place of a command.
- The background of the field's row and the drop-down is blurred and
  semi-transparent, as every panel's background is (section 16).
- What it lists: every command that the menu bar holds, once. The list
  is read from the menus each time the command bar opens, so a command
  that moves in the menus moves in the list too. An entry that opens a
  submenu is not listed, but the entries of its submenu are. The four
  targets of View > Pan are listed as Pan left, Pan up, Pan right and Pan
  down. The decks in File > Open recent and Help > Examples are not
  listed. The unsaved mark's menu repeats Save and Save as, which are
  listed once, in the File menu.
- Each row shows the command's menu route in a dim color
  (`Object > Image > Frames >`), then the command's label as the menu
  shows it now (`Frame time...`), and its shortcut at the right. A label
  that depends on the selection shows the current label, such as Ungroup
  for a selected group. An on/off entry shows its check mark while it is
  on, and a choice shows its radio ring, as in the menu. The label has no
  hot letter, because typing a letter enters that letter in the field.
- The label and the shortcut are never shortened. When a row is too long,
  the route loses its middle steps first and keeps the top menu:
  `Object > ... > Frame time...`. The highlighted row reveals its full
  route by scrolling, as a highlighted entry of Open recent reveals its
  full path (section 11.2).
- A command that the menu bar shows gray is listed in gray. While a gray
  command is highlighted, a box as wide as the screen replaces the hint
  line at the bottom of the screen. The box states what the command
  requires: the `gray:` text of the command's help topic, wrapped, in the
  menu font. The box is as tall as the statement needs. `Enter` and a
  click do nothing on a gray command.
- Ranking: the ranking of Search help (section 14.1). The command's label
  is its name, and the `also:` words of its help topic are its everyday
  words. Commands that rank the same are listed in menu-bar order. An
  empty query lists every command in menu-bar order: the menus from File
  to Help, each from top to bottom, with the entries of each submenu in
  place of the entry that opens the submenu.
- Typing updates the list and highlights its first row. `Backspace`
  deletes the last character. `↑↓`, `PgUp` `PgDn`, `Home` and `End`
  highlight a row, as in Search help. `Tab` fills the field with the
  highlighted command's name and keeps that command highlighted. `Enter`
  closes the command bar and runs the highlighted command. `?` explains
  the highlighted command in a help box below its row, and `Esc` in the
  help box returns to the command bar. `Esc` or a second `/` closes the
  command bar and changes nothing, as `Alt` closes the menu bar.
- Hovering over a row highlights the row. A click on a row runs the
  command. A click on a band scrolls the list by one command, and the
  wheel scrolls the list. A click on the hint line or on the box of a
  gray command's statement does nothing. A click anywhere else outside
  the command bar closes the command bar.
- The command bar draws its own hint line at the bottom-left of the
  screen, and the editor's hint line does not show. For a command that
  can run, the hint line reads `Alt+S B C:by menu  Tab:complete
  Esc:close`: the highlighted command's keys through the menu bar, then
  the keys of the command bar.
- A query that finds nothing says so and remains editable.
- Screens: `find_command`, `find_command_scrolled`, `find_command_gray`,
  `find_command_long_reason`, `find_command_busy_slide`.

## 15. Mouse pointers

No pointer is drawn in fixed colors, except the grabbers and the laser
dot. The grabbers are marks on the twinkling outline and are drawn the
same way as the outline and the rotation handle, in plain white and black
(section 5.4). The laser dot is red. Each pixel
of every other pointer is the color of the pixel underneath, blended
toward white or black. This keeps the hue and never goes out of range,
so a pointer shows on anything and looks like a lighter or darker part
of what it is over. Nothing switches abruptly as the pointer moves: each
pointer pixel follows the pixel under it (`pixeldeck/ui/pointers.py`).

The pointer moves freely, in fullscreen and in a window, and Pixel Deck
never moves the system pointer when the mouse moves. Which pointer shows
depends on where its hot spot is:

- **Over the canvas**, Pixel Deck draws the current pointer, and
  the system pointer is hidden. Near the edge of the canvas, the part of
  the pointer beyond the edge is cut off.
- **Over the bars**, Pixel Deck shows the arrow, or the laser dot while
  presenting. It is the same size as on the canvas, and its colors are
  blended with the bars' color. Where it reaches over the canvas, it is
  drawn on top of the canvas. It hides when the pointer over the canvas
  would hide (section 4).
- **Outside the window**, the system pointer shows.

While a mouse button is held down, a drag that leaves the canvas
continues at the nearest canvas pixel at the edge, so that a drag cannot
end off the slide.

| Pointer | Shape |
|---|---|
| Every pointer | Leaves the pixel at its hot spot uncovered, so the pixel being pointed at stays visible. The grabbers, which lie on the twinkling outline, and the laser dot are the exceptions. |
| Arrow: selecting, menus, dialogs | A 9x9 arrow, symmetric about its own diagonal. The head is a right triangle with its right-angle corner at the hot spot; the stem leaves the middle of the long side at exactly 45 degrees. Every edge is horizontal, vertical or a clean diagonal. Its fill is the color under it, blended halfway to white. Its one-pixel outline is blended halfway to black, or, over a pixel too dark to darken (brightness under 64), three quarters of the way to white, lighter than the fill, so that the edge also shows on black. On white, only the outline shows. |
| Laser dot: present mode | A fuzzy red (255, 32, 32) dot, 7x7, centered on its hot spot. It is solid within 1 pixel of the hot spot. Beyond that distance it fades evenly, and 3.5 pixels from the hot spot it is fully transparent. It is blended with the pixels under it, and it covers its hot spot. |
| Help (after `?`) | The same arrow at 16x16, large enough to hold a 5x7 `?` inside its head, with at least one fill pixel between the `?` and the outline on every side, diagonals included. The fill and outline are blended like the arrow's; the `?` is blended like the outline. |
| Everything else: drawing, filling | A thin 9x9 crosshair with arms 3 pixels long and its middle 3x3 left clear, so the pixel being pointed at and its neighbors all show. Each line pixel is the color under it, blended three quarters of the way to white over a dark pixel (brightness under 128) and to black over a light pixel. |
| Line tool, where a drag draws a new line | Two thin lines that meet at the hot spot, 5x6: a vertical line of 5 pixels directly above the hot spot, and a horizontal line of 4 pixels directly to its right. The pixel at the hot spot, the lower-left corner, is left clear, so the pixel where the line starts shows. Drawn like the crosshair. |
| Rectangle and Circle tools, where a drag draws a new shape | The crosshair inside a 9x9 outline that its arms reach: a square for Rectangle and a circle (a square with its corners cut by two pixels) for Circle, so the pointer shows the shape the tool draws. Drawn like the crosshair. |
| Polygon tool, where a click starts or adds a point | The crosshair inside an 11x11 diamond, with arms 2 pixels long, each stopping one pixel short of a corner of the diamond. Drawn like the crosshair. |
| Text tool, where a click starts a new text object | The bold letter T of Console 7x7, 6x7, with its top-left corner at the hot spot, where the new text object starts. Its bar is two rows deep. The pixel at the hot spot is left clear, and the bar closes around it on the right and below, as the arrow's outline closes around its corner, so the pixel where the text object starts shows. Drawn like the crosshair. |
| Picking a color: `Ctrl` held with the Pencil or Floodfill, the eyedropper of a color chooser (`E`), and the Replace color and Draw outline boxes while the pointer is outside the box | A 12x12 pipette: its bulb at the upper right, and its glass tube running down to the hot spot at its tip, the pixel whose color a click picks. The tip is open: that pixel is left clear, with the outline closing above it and to its right, as the arrow's outline does around its corner, so the pixel and its color show. Drawn like the arrow, with a light fill inside a dark outline. |
| Floodfill tool | Four pixels on the hot spot's diagonal neighbors, the corners of a 3x3 square, so the pixel that a click floods shows between them. Drawn like the crosshair. |
| Select pixels with `Shift` or `Ctrl` held (adding or removing, section 6) | The crosshair with a small sign one pixel beyond the end of its lower-right arm: a 3x3 `+` for `Shift`, a 3-pixel `-` for `Ctrl`. Drawn like the crosshair. |
| Moving: over a box's heading, over an object that a drag with the Select tool would move, whether or not the object is selected, over the pixels selected with Select pixels where a drag moves the selection or its pixels, over the handle of a polygon's point or of a distorted picture's corner, and while dragging any of these | The crosshair with an arrowhead on each arm: four thin arrows, 11x11, extending from a clear 3x3 middle, each with a 3-pixel shaft and a 3-pixel head, indicating that a drag moves what is under the pointer. Drawn like the crosshair. |
| Resizing: over the twinkling outline where it grabs a wall or a corner (section 5.4), and while dragging it | A grabber, drawn on the twinkling outline of the grabbed box rather than at the pointer: a bar 15 pixels long along the wall, centered on the pointer's position along it, or, at a corner, the corner's two arms, each 9 pixels long. It is white with a black border, or black with a white border where most of what it lies on is light. Plain white and black, not blended, like the rotation handle. |
| Over a side of the selected polygon, or an end of the selected line, and while dragging it (section 5.4) | A grabber on the outline: the grabbed slide pixels drawn white (when zoomed, the entire block each one covers), with a black border around them. For a side, up to 15 of its pixels are lit, centered under the pointer. |
| Over a mirror line where it can be grabbed, and while dragging it (section 6) | A grabber across the line on the twinkling outline, at the end nearer the pointer: a white bar 8 pixels long (9 across a dotted line), with a black border around it. |
| Rotating: over the rotation handle, and while rotating | A curved line with an arrowhead at each end, 11x6: a half circle arched over the hot spot, so that it arches around the handle, whose clear middle shows through. Each end is a 3-pixel arrowhead pointing down. Drawn like the crosshair. |
| Pencil | The tip itself, a square of its actual size and in its actual place (the 2x2 tip extends above and to the left of the pixel under the pointer), in the left button's color (always that color, whichever button was used last), inside a one-pixel ring that leaves out the corners, colored like the crosshair's lines. When zoomed, the ring stays one screen pixel thin. A fully transparent color (the eraser) is shown as a small light and dark gray checkerboard in the tip, so the tip never disappears. `X` (Tools > Swap colors) updates it immediately. |
| Select pixels' Brush | The same ring around the Brush's own tip, with nothing inside it, because the Brush does not paint a color. |

View > Crosshairs (`F6`, section 6) adds a horizontal line and a
vertical line across the screen through the hot spot of any pointer,
colored like the crosshair's lines. The lines stop one screen pixel
short of the pointer's own pixels and leave the pointer unchanged. For
a grabber, which is drawn on the twinkling outline, they stop one pixel
short of the hot spot.

Brightness is 0.299 R + 0.587 G + 0.114 B.

## 16. Interface style

- Minimal. Flat panels with a one-pixel border; a dedicated color for
  keys and hot letters, and another for the highlighted row.
- **Blurred panels.** The background of every panel that covers the
  slide is semi-transparent: menus, the menu bar, boxes, help boxes, the
  command bar, the hint line, the status readout, notes and tags. The
  pixels beneath a panel are blurred by the kernel
  `[1 2 1; 2 4 2; 1 2 1] / 16`, and 1/4 of the blurred pixels is mixed
  into 3/4 of the panel color (`BG`). In Dark mode, the slide therefore
  looks darker behind a panel. In Light mode, the slide looks lighter
  behind a panel. Only the panel color is semi-transparent. The heading bands,
  the highlighted rows, the fields, the scroll tracks, the swatches, the
  bands of a menu, the rules, the edges, the keylines and the text are
  opaque. The blur runs again whenever the pixels beneath a panel change,
  so a GIF beneath a panel keeps playing. Each call that draws a panel
  states whether the panel's background is blurred
  (`frosted`, `ui/frost.py`).
  - Behind the title menu, the slide list and the frame list, the entire
    screen is blurred in the same way (`Layer.blurs_screen`). Their panels
    are then blurred over that screen. Screens: `title_menu_mid_edit`,
    `slide_list`, `frame_list`.
  - Three panels are opaque. The card of the keys and the opening hint on
    an exported web page are opaque, because the browser shows them over
    a moving slide (section 10). The screen that reports a failure to draw
    the screen is opaque, so that the screen does not depend on the blur.
- Two text sizes: menus, the hint line and the readout use Calculator
  5x7; everything inside a box uses the smaller Nano 3x5 (section 7.1).
- **The ellipsis.** Where the interface writes three periods in
  Calculator 5x7 (a menu's `Save as...`, `Colors...`), it draws the font's
  own ellipsis, a single glyph of three dots in a 6-pixel cell, instead of
  three periods 18 pixels wide, which makes the menus that much narrower.
  Nano 3x5 has no such glyph, because three dots do not fit in its 4-pixel
  cell, so inside a box three periods are drawn as three periods (as in a
  shortened name, section 7.1). This document writes `...` in both cases.
  (`spelled` in `ui/widgets.py`.)
- **Two modes, Dark and Light** (File > Preferences..., section 11.5).
  Dark is the default and is what a fresh install starts in. Dark has dark
  panels with a light border, yellow for keys and blue for the
  highlighted row; Light has pale panels, burnt orange for keys and a pale
  blue highlighted row with black text. Light was designed color by
  color, not produced by inverting Dark with a formula. The program does
  not follow the desktop's dark or light setting: it is mostly used full
  screen, with no desktop beside it to match.
- **Colors by role.** Every interface color is a role, with a color
  defined for each mode (`pixeldeck/ui/theme.py`):

  | Role | For | Dark | Light |
  |---|---|---|---|
  | `BACK` | Behind everything: keylines, wells, a field without keyboard focus | 0, 0, 0 | 255, 255, 255 |
  | `BARS` | The window area beside the picture, while editing (section 2), unless a separate color was chosen for it (File > Preferences..., section 11.5) | 64, 64, 64 | 192, 192, 192 |
  | `FRONT` | The strongest ink: headings, the ring around what is selected | 255, 255, 255 | 0, 0, 0 |
  | `BG` | A panel | 14, 14, 20 | 238, 238, 243 |
  | `EDGE` | A panel's border, rules | 104, 104, 124 | 110, 110, 130 |
  | `TEXT` | Text | 206, 206, 216 | 40, 40, 52 |
  | `DIM` | Secondary text | 120, 120, 138 | 112, 112, 130 |
  | `HOT` | Keys and the letter to press | 255, 214, 64 | 184, 68, 0 |
  | `SEL` | The highlighted row | 40, 84, 190 | 184, 210, 255 |
  | `SEL_IDLE` | The selected row of a list without keyboard focus (gray, not blue) | 44, 44, 60 | 212, 212, 224 |
  | `SEL_TEXT` | Text on a highlighted row | 255, 255, 255 | 0, 0, 0 |
  | `SEL_DIM` | Secondary text on a highlighted row | 190, 200, 235 | 64, 78, 124 |
  | `SEL_GRAYED` | The text of a gray menu entry, highlighted so that it can be explained (section 11.1) | 128, 146, 206 | 112, 128, 168 |
  | `TITLE_BG` | A heading band | 38, 38, 52 | 210, 210, 224 |
  | `TITLE_TEXT` | A right-click menu's heading | 160, 160, 180 | 84, 84, 104 |
  | `SCROLL_TRACK` | A scroll bar's track | 56, 56, 74 | 198, 198, 212 |
  | `ALERT` | The frame of an error message | 230, 80, 80 | 204, 44, 44 |
  | `GRAYED` | An entry that cannot be used | 72, 72, 88 | 178, 178, 192 |
  | `LOGO` | PIXEL, DECK and their shadow | 255,214,64 / 255,241,214 / 92,50,110 | 226,120,0 / 92,50,110 / 255,214,140 |
  | `PAPER` | A new deck's slide | 0, 0, 0 | 255, 255, 255 |
  | `INK` | A new deck's drawing color | 255, 255, 255 | 0, 0, 0 |

  In every mode, text keeps a minimum contrast ratio with the color roles
  that it is drawn on. The minimum ratio is 7 for text and headings. It
  is 4.5 for the hot letter and for highlighted text. It is 4 for
  secondary text. It is 3 for the hot letter on a highlighted row. A test
  enforces these minimum ratios. The ratios apply to the colors of the
  roles themselves, not to a blurred panel background (Blurred panels,
  above). The contrast on a blurred panel depends on the slide beneath
  the panel, and no minimum applies to it. A large white area beneath a
  panel in Dark mode, or a large black area in Light mode, gives the
  least contrast. The owner reviewed that case and accepted it.
- **What never changes with the mode:** the decks themselves; presenting
  and exporting, which belong to the deck (the bars are black while
  presenting, and Fade passes through black); and the marks that lie over
  a slide and must show on any slide (the rotation handle, twinkling
  outlines, the `↵` mark, a strip's knob, the pointers), which are drawn
  in plain black and white. The untouched untitled deck shown at launch
  is the one exception among decks: it is empty, so when the mode
  changes, it is replaced by a new deck in the new mode.
- Nothing is docked. Apart from the overlay, the status readout and a
  tool's hint line, which move out of their corners for the pointer and
  for what is being edited (section 12.1), the interface appears only on
  demand: menus and help boxes at the pointer; pickers as close to the
  pointer as possible without covering what they change (section 12.3);
  dialogs in the middle of the screen until the user moves them. Only one
  box stays open while the user works on the slide, and only when the
  user asks for it: the color chooser with Keep open checked
  (section 8.1). It is not docked either: like every box, it can be
  placed anywhere, including partly off the screen.
- The entire interface is drawn with the same hard pixels as the slides.

## 17. The screens and where things are

| Where | What it holds |
|---|---|
| `tests/golden/approved/` | The approved screens: one compressed 320x180 frame for each, and `order.txt` |
| `docs/screens/` | The same screens as pictures (`NN_name.png`, at three times actual size) and `contact_sheet.png` |
| `tests/golden/scenarios.py` | For each screen, the scripted input that brings the program to it |
| `devtools/screens.py` | Lists the screens a change alters, accepts them, and writes the pictures |
| `tests/fixtures/pitch.pdeck` | The eight-slide sample deck the screens show, a pitch for Pixel Deck itself |
| `pixeldeck/data/fonts/` | The twenty-three bitmap fonts, in the form the program reads |
| `fonts/` | Fonts kept as BDF sources (Calculator 5x7, Nano 3x5); `devtools/bdf.py` builds their font files |
| `pixeldeck/data/help/help.txt` | The text of every help topic |
| `tests/unit/raster_pinned.json` | Digests that pin shapes, fonts, resizing and pointers to exactly what they draw |

The screens are ordered in three parts:

1. **Menus.** The title menu, the menu bar, every drop-down menu with its
   submenus, and the right-click menus.
2. **Help.** Each situation in section 14.
3. **No menu open.** Drawing, text, pickers, images, the slide list and
   present mode. The overlay is hidden on nearly all of these screens, as
   it is in normal work; the status readout shows wherever it has
   something to report.

The screens are drawn for a 1920x1080 display, where the scale is 6, and
in Dark mode, except for the last ones: the Preferences box
(`preferences`), followed by fifteen screens repeated in Light mode, each
named `light_` plus the name of the Dark screen it repeats
(`light_launch`, `light_menu_file`, ..., `light_preferences`). They are
the same scenarios, run with the preference starting at Light. (A few
more screens follow these, in Dark mode.) Every other scenario is checked
to draw in Light mode without errors, and the presenting screens are
checked to draw the same frames in both modes.

## 18. Deliberately not in Pixel Deck

- A thumbnail strip or a row of slide miniatures. (The slide list
  previews only the highlighted slide, section 10.)
- Snap-to-grid
- Speaker notes
- Text boxes, word wrap, bullets, text shadows, mixed styles within a
  text object
- Rounded rectangles
- Anti-aliasing, interpolation or resampling of any kind, except a
  bitmap's or GIF's own Linear interpolation (section 9)
- Docked toolbars or panels
- An enforced or indexed palette
- A Text menu
- Network access the user did not request: no update check at startup
  and no reporting of any kind. The only network request the program
  makes is Check for updates, when the user chooses it (Help > About
  Pixel Deck..., section 11.5)

Undecided, and absent until it goes through the process in section 1.2:
locking objects.

Decided against, each listed with its reference number:

| # | What | Why |
|---|---|---|
| B6 | A palette | Not built: the color chooser keeps the deck's recent and custom colors (section 8.1), and a panel would take space from the 320x180 screen |
| B7 | HSV sliders | Built instead as a hue and saturation rectangle with brightness and alpha strips (section 8.1); a hex value can also be typed |
| B10 | A pixel grid | Not built: zooming in (up to 16x) shows every pixel individually |
| C1 | Builds | Not built: a slide shows everything at once; a step-by-step reveal is made of consecutive slides |
| C3 | Align, distribute, center on slide | Not built: objects are positioned by dragging and with the arrow keys, one slide pixel at a time |
| C4, in part | Exporting a deck as a GIF | A deck can be exported as PNGs, as a PDF, or as a web page that plays it, including its GIFs (Export HTML, sections 10 and 11.5). A single GIF from a deck can be saved as a file (Export GIF, section 11.5) |
| C6 | Autosave and recovery | Not built (the README says so). The deck is written to `recovered.pdeck` only when the program cannot continue drawing (section 11.5) |
| C9, in part | A larger nudge | Not built: an arrow key moves the selection one slide pixel, and repeats when held. (Each nudge is one undo step, which is the other half of C9: section 5) |
| C10 | Resizing several objects at once | Grouping them does this |
| D3 | Moving Circle and Polygon off `I` and `G` (the eyedropper and bucket keys in other programs) | Nothing left to gain: the eyedropper is `Ctrl`+click, and Floodfill has `F`. (`X` swaps the drawing colors) |
| D4 | `Esc` stopping before the title menu | Not considered a problem. Pressing `Esc`, `Esc`, `S` on a deck that has a file saves it immediately without a message, because `S` is Save in the title menu and Select in the editor. Nothing is lost |

## 19. Not yet defined

Known work that is not yet done (features left for later) is listed in
`TODO.md`, not here.

Recorded as the program currently behaves, and awaiting a decision:

- Opening a menu ends typing in a text object, so a menu entry can never
  act on a text object while it is being typed in; only the keys of
  section 4 can.
- Two screens show no pointer even though the mouse was used to reach
  them (`help_selected_object`, `background_image`): in their scenarios,
  the pointer has left the window.
