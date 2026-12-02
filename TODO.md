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
