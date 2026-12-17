# Pixel Deck: change log

Each version lists its new features and fixes in brief. The commit
messages have the details. This change log answers the user's
question: why should I update to this version?

## 0.13.0 (December 17, 2026)

- You can now draw on a slide's background. Slide > Background > Edit turns
  the background into a bitmap. Object > Fuse into background draws the
  selected objects into the background.
- Object > Tile as background repeats the selected objects across the
  slide as its background. Slide > Background > Edit returns the tile for
  more changes.
- With Tools > Tiled on, the repeats cover the entire slide in their full
  colors, and they update while you draw.
- Decks saved by this version do not open in version 0.12.0 or earlier.
- The title menu, the slide list and the frame list now blur the screen
  behind them, as menus do, instead of covering the screen with a
  checkerboard pattern.
- While a menu is open, the menu bar's letters are gray, because the open
  menu receives each letter that you press. While you hold `Alt`, the menu
  bar's letters are yellow and the open menu's letters are gray.

## 0.12.0 (December 16, 2026)

- Object > Image > Draw outline... (`Shift+O`) outlines the art in a
  bitmap or GIF.
- Replace color can stay open while you replace several colors. It has a
  shortcut, `Shift+R`.
- Tools and boxes start in the same state each time, instead of preserving
  state between interactions.
- Clicking back into the Pixel Deck window no longer draws on the slide.

## 0.11.0 (December 16, 2026)

- A new interior color, chosen with Interior > Color... or `C`, now
  reverts a dithered interior to solid color. A similar annoyance
  was fixed with gradients.
- The Line tool has a new pointer: a corner with the hot spot at its
  lower left, where the line starts.
- In the Replace color box, the eyedropper is active as soon as the box
  opens. A click anywhere on the slide sets the color of the highlighted
  row, From or To. `F` and `T` now highlight their row and no longer open
  the color chooser.
- The Replace color box has a Preview check box (`P`). Before, the slide
  always showed the change.

## 0.10.1 (December 15, 2026)

- While presenting, a click no longer shows the hidden laser dot. The
  laser dot shows again when the mouse moves more than 1 slide pixel.
- The status readout now names the selection when the view is zoomed in
  entirely inside the selection.
- On Linux, pasting text that was copied in Pixel Deck no longer freezes
  the program for 1 or 2 seconds.
- Paste now pastes an object that was copied while the object was
  entirely off the slide. Before, Paste could paste text that was copied
  earlier.

## 0.10.0 (December 14, 2026)

- In fullscreen, the pointer moves freely into the bars and on to another
  monitor. Before, Pixel Deck moved the pointer back to the edge of the
  slide.
- Over the bars, the pointer is Pixel Deck's arrow. Outside the window,
  the system pointer shows.
- While presenting, the pointer is a red laser dot.
- While presenting, a key, a drag or the mouse wheel that works only in
  the editor shows a hint line: `PRESENTING Esc:edit ?:keys`.
- With several monitors, the window after F11 takes its size from the
  monitor that the window filled. Before, on Linux, the size came from
  all of the monitors together, and the window could be too large.

## 0.9.0 (December 13, 2026)

- The Select pixels help topic now says that Rotate and Flip lift the
  selected pixels.
- The command bar now drops down from the menu bar's place as a menu. It
  shows 6 commands over a blurred, semi-transparent background. Press `/`
  again to close the command bar.
- Menus, boxes, the hint line, the status readout and the other panels
  over the slide now have the same blurred, semi-transparent background
  as the command bar.
- The status readout says whether an object is selected or being edited:
  `POLYGON 49x46 SELECTED` or `EDITING POLYGON 49x46`. A text object is
  named `TEXT` alone, without its font and scale.
- While a zoomed view hides the entire selection, the status readout
  stays on the screen and names the selection.
- Save refuses a deck that is too large to open again, with a CANNOT
  SAVE box. Before, such a deck was saved, and Open then reported that
  the file was damaged.
- New deck, Open and Quit finish a polygon in progress as an open
  polygon before they ask about unsaved changes. Before, quitting lost
  the polygon without asking.
- Redo shows the slide that the step changed. Before, Redo after a move
  to another slide stayed on that other slide.
- When File > Export > All slides as PNGs... cannot write a file, the
  CANNOT EXPORT box names the file and says how many pictures were
  written.
- The hint on an empty slide shows `/:find command`.
- After a save, the status readout says `SAVED` for a moment.

## 0.8.0 (December 12, 2026)

- Selected pixels have a marching outline. Its pattern moves along the
  outline, so a selection is clear even when the entire picture is
  selected.
- The new Help > Examples submenu opens the sample decks: Tutorial and
  Showcase.
- Present and Present here moved from the Slide menu to the View menu.
  In the View menu, Pan's hot letter is now N, and Crosshairs' hot
  letter is now C.
- The preview (Space held, or View > Preview) presents the current slide
  alone. GIFs that start on a click wait, and Right or a click starts
  them. The window does not switch to fullscreen.
- View > Preview ends with Esc.
- The new Help > Find command function finds a command by name. Press `/`
  and type part of the command's name. The list shows each command's
  menu route, label and shortcut. Press Enter to run the highlighted
  command.
- Frame time no longer has the `/` key. The frame bar's clock and the
  Frames submenu still open Frame time.
- In Search help, a name that begins with the query ranks above an
  everyday word that equals the query.
- The File menu's heading band can be highlighted. After one second, the
  heading band scrolls to show the deck's full path. A highlighted entry
  in Open recent shows its full path the same way.
- During a presentation of a deck with unsaved changes, the window's
  close button now ends the presentation and asks whether to save the
  changes.
- Shortened the help text. Fewer help boxes scroll.

## 0.7.0 (December 10, 2026)

- Reorganized the menus.
- Presenting is always fullscreen. While fullscreen is off, the pointer
  can leave the window.
- Fixed three errors that caused Pixel Deck to hang.
- Fixed a bug that lost changes when the open deck was opened again.
- Fixed smaller bugs in text, polygons, the slide list and the title menu.
- The line that marks an object off the slide blinks twice when you go to
  the slide, and then it disappears.
- Pixel Deck opens directly in fullscreen. The screen stays black until
  the window reaches its final size. The slide then appears once. F11
  works the same way.
- A PNG, GIF or JPEG file copied in a file manager can be pasted. An
  animated GIF stays animated.
- In the 50% view, a new slide's empty title no longer shows a dotted box
  in the corner of the slide.

## 0.6.0 (December 8, 2026)

- Each submenu opens next to its parent menu.
- A GIF larger than the slide can be imported at 1/2, 1/3 and so on.
- By default, upscaled pixel art is imported at its native size.
- Object > Image > Crop to slide removes the pixels outside the slide.
- Tools > Select pixels > Crop to selection (`Shift+C`) crops a bitmap or
  GIF to the selected pixels.
- While a GIF's frames are edited, the hint line, the readout and the
  frame bar no longer overlap.
- Tools > Crosshairs draws softer lines.
- A GIF's preview no longer plays frames in the wrong location.
- The pointer changes to the move pointer over a Distort corner handle or
  a polygon's point handle.
- Large animated GIFs play without redrawing every frame on every loop.

## 0.5.0 (December 8, 2026)

- Color chooser UI tweaks.
- Tools > Crosshairs (F6) shows lines across the screen through the pointer,
  to help line up pixels and objects.
- Holding shift between clicks in pencil mode previews the line that
  is about to be drawn.
- Present mode shows the mouse pointer while the mouse moves, and hides
  it after 5 seconds without movement.
- GIF playback has a Start setting: Immediately, or Click 1, Click 2 and
  so on. In present mode and in exported web pages, a GIF set to start
  on a click waits on its first frame, and each click starts the next
  GIF before the presentation moves to the next slide. While the GIF
  playback box is open, each GIF that starts on a click shows its number.
- In a deck that has only one slide, the keys and mouse buttons that
  would change slides restart the slide, in present mode and in exported
  web pages, so that a presenter can show the slide's GIFs again from a
  remote.
- Object > Rotate is now Object > Transform. It holds the rotations and
  the flips, as before, and the new Distort function.
- Object > Transform > Distort lets you drag each of the four corners of
  a bitmap, GIF or photo to a new position. The picture is stretched to
  fit the 4-sided polygon defined by the handles. Nearest-neighbor or
  Linear interpolation is used for rasterization. Untransform
  removes the distortion.
- The deck file format is now version 5. GIFs can now be told when to
  start, and pictures can be distorted. Decks saved by this version do
  not open in 0.4.0 or earlier.
- Refactoring to reduce and simplify the code.

## 0.4.0 (December 7, 2026)

- Tools > New QR code... makes a QR code from typed or pasted text.
- Removed Tools > New sketch (N) since it was redundant.
- At brightness 0, choosing a hue or saturation in the color chooser
  sets full brightness.
- The deck file format is now version 4, which adds QR codes. Decks
  saved by this version do not open in 0.3.0 or earlier.
- Decks saved by every version since 0.1.0 open, and will keep opening
  in later versions.

## 0.3.0 (December 6, 2026)

- Added screenshots to the README and tweaked its text.
- Improved the behavior / friendliness of the Text style box.
- Fixed: the font picker, dragged partly off the screen, no longer draws
  part of its list at the other side of the screen.
- Gradients have evenly spaced colors and an angle in steps of 15
  degrees. Two check boxes, Dither and Smooth, choose between dithered
  bands, flat bands of blended colors, Floyd-Steinberg dithering and a
  smooth blend.
- New Interior > Gradient... for rectangles, circles and closed polygons.
- UI tweaks.
- The Text tool's pointer is a bold T with a notched-out pixel
  showing at its top-left corner indicating the click location.
- The file format is now version 3, which adds the new gradients.
  This version opens decks saved by 0.1.0 and 0.2.0, and draws their
  gradients as they were saved. Decks saved by this version do not open
  in 0.2.0 or earlier.

## 0.2.0 (December 5, 2026)

- New 2x2 tip size for the Pencil and the Select pixels Brush.
- The keys work normally while the help pointer is active.
- New File > Open recent > Clear recent entry.
- Returning to a slide selects the objects that were selected there.
- Space on a Color row opens the color chooser, and Space on the Font
  row opens the font picker.
- `C`, Tools > Colors... and Interior > Color... open the same color
  chooser, which can stay open while you work.
- The drawing colors are also the colors of the next object.
- More clicks work in the Gradient box and on hex codes.
- The slide can be zoomed while a box is open.
- For contributors: `./check` scales its time limits to the machine.
- The deck file format is now version 2, which renames three keys. This
  version opens decks saved by 0.1.0. Decks saved by this version do not
  open in 0.1.0, and objects copied from this version do not paste into
  0.1.0.

## 0.1.0 (December 2, 2026)

- The first public release.
