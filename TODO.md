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
- **Animated GIFs larger than the slide**, whether imported or pasted.
  These GIFs are still added at full size. They need the handling that
  large still pictures already get through the PICTURE box: fitting to the
  slide, choosing colors only when needed, and showing the progress box
  during long operations. This handling must apply to every frame and use
  one palette for all frames.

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
