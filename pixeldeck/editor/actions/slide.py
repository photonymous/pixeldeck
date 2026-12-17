from ...doc.deck import TRANSITIONS
from .registry import action, alias


def transition_action(name: str) -> str:
    """The action that sets this transition: "wipe left" -> trans.wipe_left."""
    return "trans." + name.replace(" ", "_")


action("slide.add", "&Add slide", "Ctrl+M", run=lambda ed: ed.slides.add())
action("slide.duplicate", "&Duplicate slide", run=lambda ed: ed.slides.duplicate())
action("slide.remove", "&Remove slide", run=lambda ed: ed.slides.remove())
action("slide.earlier", "Move &earlier", run=lambda ed: ed.slides.move(-1))
action("slide.later", "Move &later", run=lambda ed: ed.slides.move(1))
action("slide.title", "&Title...", run=lambda ed: ed.slides.title_prompt())
action("slide.background", "&Background", sub="background", run=lambda ed: None)
action("slide.transition", "Tra&nsition", sub="transition", run=lambda ed: None)
action("slide.next", "Ne&xt", "PgDn", run=lambda ed: ed.slides.go(1))
action("slide.previous", "Pre&vious", "PgUp", run=lambda ed: ed.slides.go(-1))
action("slide.list", "Slide l&ist...", "Tab", run=lambda ed: ed.slides.open_list())
action("slide.present", "&Present", "F5", run=lambda ed: ed.app.start_present(0))
# Held Space is the app's own (App.can_preview): here it is only shown.
action("slide.preview", "Previe&w", "Space", bind=False, run=lambda ed: ed.app.start_preview(),
       while_sketching=True)
action("slide.present_here", "Present &here", "Shift+F5",
       run=lambda ed: ed.app.start_present(ed.session.slide_no))

# The zoom from the keys, as the wheel zooms (editor/halfview.py, `zoom_key`), in
# the View menu. Ctrl+= is Ctrl++ without Shift, shown nowhere; the numeric
# keypad's + and - arrive as + and -.
action("view.zoom_in", "Zoom &in", "Ctrl++", run=lambda ed: ed.halfview.zoom_key(-1), help="view.zoom",
       views=True, while_typing=True, while_sketching=True, also=("Ctrl+=",))
action("view.zoom_out", "Zoom &out", "Ctrl+-", run=lambda ed: ed.halfview.zoom_key(1), help="view.zoom",
       views=True, while_typing=True, while_sketching=True)
action("view.actual", "&Actual size", "Ctrl+0", run=lambda ed: ed.halfview.zoom_actual(), help="view.zoom",
       views=True, while_typing=True, while_sketching=True)

# The pan row of the View menu: its label, then an arrow for each step of
# Shift+arrows (editor/editor.py, `arrow_key`), which keep their own handling.
# The row is gray at 1x; an arrow is gray where the view already shows the
# edge of the slide it points to.
PAN_STEPS = (("view.pan_left", "Pan &left", "←", "Left", (-1, 0)), ("view.pan_up", "Pan &up", "↑", "Up", (0, -1)),
             ("view.pan_right", "Pan &right", "→", "Right", (1, 0)), ("view.pan_down", "Pan &down", "↓", "Down", (0, 1)))
for _name, _label, _glyph, _key, (_dx, _dy) in PAN_STEPS:
    action(_name, _label, bind=False, help="view.pan_step", views=True, while_typing=True, while_sketching=True,
           applies=lambda ed, d=(_dx, _dy): ed.view.can_pan(*d), run=lambda ed, d=(_dx, _dy): ed.view.pan(*d))
action("view.pan", "Pa&n:", "Shift+arrows", bind=False, applies=lambda ed: ed.view.zoomed, run=lambda ed: None,
       cells=tuple((name, glyph, key) for name, _label, glyph, key, _d in PAN_STEPS))

# Slide > Background
action("bg.color", "&Color...", run=lambda ed: ed.slides.pick_background("color"))
action("bg.dither", "&Dither...", run=lambda ed: ed.slides.pick_background("dither"))
action("bg.gradient", "&Gradient...", run=lambda ed: ed.slides.pick_background("gradient"))
action("bg.image", "&Image...", run=lambda ed: ed.files.background_dialog())
action("bg.edit", "&Edit", run=lambda ed: ed.slides.edit_background())
action("bg.apply_all", "&Apply to all", run=lambda ed: ed.slides.background_to_all())

# Slide > Transition
for _t in TRANSITIONS:
    action(transition_action(_t.name), _t.label,
           checked=lambda ed, n=_t.name: ed.slides.transition_target().transition == n,
           run=lambda ed, n=_t.name: ed.slides.set_transition(n), help="slide.transition")
action("trans.apply_all", "Apply to &all", run=lambda ed: ed.slides.transition_to_all())

# The right-click menu of an empty slide
alias("ctx.bg_color", "Background &color...", of="bg.color")
alias("ctx.bg_dither", "Background &dither...", of="bg.dither")
alias("ctx.bg_gradient", "Background &gradient...", of="bg.gradient")
alias("ctx.bg_image", "Background &image...", of="bg.image")
alias("ctx.bg_edit", "&Edit background", of="bg.edit")
alias("ctx.bg_apply", "Appl&y to all slides", of="bg.apply_all")
alias("ctx.new_slide", "Ne&w slide after", of="slide.add", shortcut="Ctrl+M")
alias("ctx.duplicate_slide", "D&uplicate slide", of="slide.duplicate")
alias("ctx.slide_list", "Slide &list...", of="slide.list", shortcut="Tab")

# The title menu's Present (its other entries are with the file actions)
alias("title.present", "&PRESENT", of="slide.present", applies=lambda ed: ed.session.have_deck)

# The slide list's own letters
action("list.add", "&Add", run=lambda ed: ed.slides.list_add(), help="slide.add")
action("list.duplicate", "&Duplicate", run=lambda ed: ed.slides.list_duplicate(), help="slide.duplicate")
action("list.remove", "&Remove", run=lambda ed: ed.slides.list_remove(), help="slide.remove")
action("list.title", "&Title", run=lambda ed: ed.slides.list_title(), help="slide.title")
action("list.transition", "Tra&nsition", run=lambda ed: ed.slides.list_transition(), help="slide.transition")
