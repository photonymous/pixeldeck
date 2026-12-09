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

## Bugs left for later

These bugs were found in the bug hunt of 2026-12-09. Each bug is rare or
small, so the fix waits.

- **A deck larger than 512 MB saves but cannot be opened.** Reading a
  deck limits the total unpacked size of all entries to 512 MB
  (`UNPACKED_LIMIT` in `doc/pdeck.py`), and the size of `deck.json` to
  `JSON_LIMIT`. Saving checks each object alone and never checks either
  total. A deck with several large GIFs at full size therefore saves
  without a message, and Open then reports that the file is damaged.
  Save should refuse such a deck with CANNOT SAVE.
- **The file list shows the unrotated size of a rotated JPEG.** A phone
  photo in portrait orientation stores its pixels sideways, with an EXIF
  orientation tag. The import applies the tag, but the size in the file
  list, the preview's size line and the `1/N averaged` note use the
  stored size (`jpeg.size` in `FileOps.size_note` and `FileOps.preview`).
  A 60x120 photo is listed as 120x60.
- **Export of an image over a `.jpeg` file writes a `.jpg` file.** In
  File > Export > Selection as image..., a click on `logo.jpeg` and then
  Enter writes `logo.jpg` beside `logo.jpeg`, without the Replace
  question. The dialog removes the `.jpeg` extension and always adds
  `.jpg` (`dialogs/files.py`).
- **GIF frames of 10 ms or less play at that speed.** Browsers and most
  viewers show such a frame for 100 ms, so a GIF made for them plays ten
  times too fast in Pixel Deck and in the exported page. A delay of 0 is
  already shown for 100 ms (`Gif.times` in `doc/objects/gif.py`).
- **Shift+click with the Pencil starts at an undone stroke.** After
  Ctrl+Z undoes the last stroke, Shift+click draws the straight line from
  the end of the undone stroke. The line should start where the previous
  stroke ended (specification section 6). Undo does not update
  `PencilTool.ended`.
- **Fuse into bitmap changes semi-transparent colors slightly.** Where
  semi-transparent shapes overlap, the fused bitmap differs from the
  slide by up to 2 levels per channel. The specification says that the
  slide does not change by a single pixel. Nobody can see a difference
  this small.
- **Copy as bitmap leaves out what lies off the slide.** Ctrl+B crops an
  object at the slide's edge, and does nothing for an object entirely off
  the slide. Fuse into bitmap keeps those pixels. `copy_bitmap` calls
  `clipboard.flatten` without `whole=True`. Cropping may be the intended
  behavior, because nothing off the slide is ever presented.
- **Enlarged pixel art with many colors is not offered at a lossless
  size.** The PICTURE box detects pixel art that was enlarged by a whole
  factor, and then offers the lossless 1/N size first. The detection
  runs only for pictures with at most 256 colors and no transparency
  (`block_scale` in `pixels/incoming.py`). A 160x90 picture with 14,400
  colors enlarged 3x is therefore offered only fit and 1/2, and not the
  lossless 1/3.
- **Redo after an undo on another slide shows the wrong slide.** Ctrl+Z
  correctly moves to the slide that the step changed. Ctrl+Y then moves to
  the slide where Ctrl+Z was pressed, so the redone change is not shown
  (`History._step` in `edit/history.py`).
- **Scaling a long text object can make the text object too large to
  save.** Typing and pasting check `pdeck.fits`. Ctrl+Shift with the
  arrow keys, the Text style box and dragging the walls do not check
  `pdeck.fits`. Ctrl+S then refuses to save the deck and shows a clear
  message. Undo works.
