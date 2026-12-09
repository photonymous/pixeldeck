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
