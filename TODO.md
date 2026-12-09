# Pixel Deck: to do

This file lists known work that is not done yet. When work on a feature
listed here begins, the feature still goes through the steps in
specification section 1.2: build, try, look at the screens, accept,
document. Remove an item once it is done, or move it to section 18 of the
specification if the decision is made not to build it.

## Features left for later

- **Edit the tile** directly from a slide's background image: open the
  bitmap behind Slide > Background > Image for drawing, with Tiled
  switched on. This was left out when Tiled was built, because Tiled works
  on a bitmap placed on the slide.
- **Fit and fill for animated GIFs larger than the slide.** The PICTURE
  box for a GIF offers only whole fractions of the GIF's size. Still
  pictures are also offered fit and fill, and their colors are chosen
  when needed. For a GIF, these sizes must apply to every frame and use
  one palette for all frames. Object > Image > Crop to slide already
  removes what lies outside the slide.

## After the menu reorganization

The menu bar now has View and Help menus. Several entries moved. The
movie and the included decks show the old menus, so they probably need
updating.

- The demonstration movie (`movies/zero2hero`) opens the File and Tools
  menus.
- `docs/tutorial.pdeck` is made by `devtools/tutorial.py`, which drives
  the menus.
- The README pictures are made by `devtools/readme.py`. One picture
  presses `Down` 9 times in the File menu. The File menu now has fewer
  entries.
- `docs/showcase.pdeck` names no moved entry, but its pictures may show
  the old menu bar.

## The showcase deck

`docs/showcase.pdeck` is made and polished in the program. These changes
are made there too.

- The page number on slides 2 to 21 says "/22", but the deck has 23
  slides. The QR code slide (slide 22) has no title and no page number.
- Slide 16 names File > Export > Selected GIF. The menu item is
  File > Export > Export GIF... (the keys Alt+F E G are right).
- Slide 16 says "START FROM ANY BITMAP OR SKETCH". Tools > New sketch was
  removed in 0.4.0.
- Slide 5, "Rotate and flip", can show the Distort function: a distorted
  picture, and Alt+O R D on its TRY line.
- Slide 14, "Animated GIFs", can show a GIF that starts on a click
  (Start: Click 1 in the GIF playback box).
