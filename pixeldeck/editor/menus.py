"""Every menu, as a list of action names and separators.

Where a command goes (SPECIFICATION.md, section 11.0):

* The menu bar is the whole catalog. Every command has one home there,
  always in the same place, gray when it cannot apply to the selection.
* A right-click menu is the menu bar seen from the thing clicked: what
  applies to it, under the same names and letters, gathered from the bar
  menus they live in, and nothing else.
* So no command is in a right-click menu only, unless what it does is the
  place clicked (`POSITIONAL`: Paste here). A bar menu may hold what no
  right-click menu can (`BAR_ONLY`); nothing is, at present.
"""

from __future__ import annotations

import posixpath
from typing import List, Optional

from ..doc import pdeck
from ..doc.deck import TRANSITIONS
from ..pixels.events import MouseDown, MouseMove
from ..pixels.geom import clamp
from ..pixels.surface import H, W
from ..ui import theme as T
from ..ui.menu import SUB_MAX_H, Cell, Item, MenuChain, MenuLevel, menu_size
from ..ui.widgets import hot_letter, menu_bar_layout, parse_hot
from .actions import ACTIONS
from .actions.registry import never
from .actions.slide import transition_action
from .boxes import Movable
from .tools.pixshapes import SHAPES
from .placing import box_spot
from .tools import TOOLS
from .tools.base import TIP_SIZES

SEP = None

MENU_BAR = ["&File", "&Edit", "&View", "&Slide", "&Tools", "&Object", "&Help"]
BAR_NAMES = [parse_hot(m)[0] for m in MENU_BAR]
# What the bar shows after a menu's name: a second key that opens it, in the
# key color (Alt+? opens Help).
BAR_AFTER = {"Help": ":&?"}
BAR_KEYS = {"?": "Help"}
# The unsaved mark: a yellow * at the right end of the bar while the deck
# has unsaved changes. It opens its own menu, as Alt+* and Alt+8 do.
UNSAVED = "Unsaved"
UNSAVED_LABEL = "&*"
UNSAVED_KEYS = ("*", "8")

BAR = {
    "File": ["file.new", "file.open", "file.recent", "file.save", "file.save_as", SEP,
             "file.import", "file.export_menu", SEP, "file.preferences", "file.quit"],
    "Edit": ["edit.undo", "edit.redo", SEP, "edit.cut", "edit.copy", "edit.copy_bitmap", "edit.screenshot",
             "edit.paste", "edit.duplicate", "edit.delete", SEP, "edit.select_all", "edit.select_none",
             "obj.group"],
    "View": ["view.zoom_in", "view.zoom_out", "view.actual", "view.pan", SEP,
             "slide.preview", "slide.present", "slide.present_here", SEP,
             "file.fullscreen", "draw.crosshairs", SEP, "file.title_menu"],
    "Slide": ["slide.add", "slide.duplicate", "slide.remove", "slide.earlier", "slide.later", SEP,
              "slide.title", "slide.background", "slide.transition", SEP,
              "slide.next", "slide.previous", "slide.list"],
    "Tools": [f"tool.{t.name}" for t in TOOLS] + [SEP, "draw.new_qr", "draw.tip", "draw.mirror", "draw.tiled",
                                                  SEP, "draw.colors", "draw.swap"],
    "Help": ["help.explain", "help.search", "help.find", "help.keys", "help.examples", SEP, "file.about"],
}

# What can be done to an object: what any object can have done to it, then
# a submenu for each kind of thing an object can be made of (its outline or
# line, its fill, its text, its image). Each action's `needs` says which
# kinds it is for. The Object menu and an object's right-click menu are the
# same groups and submenus: gray in the one, left out of the other.
OBJECT_GROUPS = [
    ["obj.order", "obj.transform", "obj.untransform", "obj.merge"],
    ["obj.outline", "obj.fill_menu", "obj.edit_points", "obj.text", "obj.edit_text", "edit.char_map", "obj.edit_qr", "obj.image"],
]
# What the right-click menus never hold: nothing at present. (Image >
# Frames is there too: before a GIF is edited, each of its actions starts
# the editing.)
BAR_ONLY: frozenset = frozenset()
# What does something at the place clicked, and so has no home in the bar.
POSITIONAL = {"edit.paste_here"}
CLIPBOARD = ["edit.cut", "edit.copy", "edit.copy_bitmap", "edit.duplicate", "edit.delete"]
SINGLE_ONLY = {"obj.edit_text", "obj.edit_points", "file.export_gif", "obj.edit_frames", "obj.distort"}  # exactly one

SUBMENUS = {
    "fill": ["obj.fill", "obj.dither", "obj.gradient"],
    # Add frame is the image's own: it is how a bitmap becomes a GIF. The
    # rest of the frame actions, Edit frames (`Enter`) first, are in Frames.
    "image": ["obj.photo_colors", "obj.to_bitmap", "obj.interpolation", "obj.recolor", "obj.draw_outline",
              "obj.crop", SEP, "frame.add", "obj.frames", "obj.gif", "file.export_gif"],
    "export": ["file.export", "export.gif", "file.export_pdf", "file.export_html", "file.export_image"],
    "background": ["bg.color", "bg.dither", "bg.gradient", "bg.image", SEP, "bg.apply_all"],
    "transition": [transition_action(t.name) for t in TRANSITIONS] + [SEP, "trans.apply_all"],
    "pixels": [f"pixels.{shape.name}" for shape in SHAPES] + [SEP, "pixels.invert", "pixels.fill", "pixels.crop"],
    "tip": [f"tip.{r}" for r in range(len(TIP_SIZES))],
    "mirror": ["mirror.across", "mirror.down", SEP, "mirror.center"],
    "order": ["obj.top", "obj.raise", "obj.lower", "obj.bottom"],
    "transform": ["rotate.right", "rotate.left", "rotate.half", SEP, "rotate.across", "rotate.down", SEP,
                  "obj.distort"],
    "interpolation": ["interp.nearest", "interp.linear"],
    "frames": ["obj.edit_frames", SEP, "frame.next", "frame.previous", "frame.play", "frame.hold", "frame.onion", SEP,
               "frame.remove", "frame.earlier", "frame.later", SEP, "frame.time", "frame.list"],
}

BACKGROUND_CONTEXT = [
    "edit.paste_here", "edit.select_all", SEP,
    "ctx.bg_color", "ctx.bg_dither", "ctx.bg_gradient", "ctx.bg_image", "ctx.bg_apply", SEP,
    "slide.transition", "slide.title", SEP,
    "ctx.new_slide", "ctx.duplicate_slide", SEP,
    "ctx.slide_list", "slide.present_here",
]

# The keys of the decks in Open recent. R is left out: it belongs to Clear
# recent, at the bottom of the list.
RECENT_KEYS = "1234567890ABCDEFGHIJKLMNOPQSTUVWXYZ"


def bar_letter(name: str) -> str:
    """The hot letter of a bar menu (File: F)."""
    return hot_letter(MENU_BAR[BAR_NAMES.index(name)])


def menu_route(name: str) -> Optional[list]:
    """How an action is reached from the menu bar: [its bar menu, the
    actions whose submenus lead to it, the action itself], the shortest way
    if there are several; None if no menu has it."""
    queue = [(names, [menu]) for menu, names in BAR.items()]
    while queue:
        names, path = queue.pop(0)
        names = [n for n in names if n is not None]
        if name in names:
            return path + [name]
        queue += [(SUBMENUS[ACTIONS[n].sub], path + [n]) for n in names if ACTIONS[n].sub in SUBMENUS]
    return None


def bar_menu_for(key: str, unsaved: bool = False) -> Optional[str]:
    """The bar menu that `key` opens, if any: the menu whose hot letter it
    is (F = File), Help for `?`, and while the deck has unsaved changes
    (`unsaved`) the unsaved mark's menu for `*` and `8`."""
    if key in BAR_KEYS:
        return BAR_KEYS[key]
    if unsaved and key in UNSAVED_KEYS:
        return UNSAVED
    for name in BAR_NAMES:
        if len(key) == 1 and bar_letter(name) == key.upper():
            return name
    return None


def bar_keys(unsaved: bool = False) -> frozenset:
    """Every key that `bar_menu_for` gives a menu for: the menus' hot
    letters, `?`, and while the deck has unsaved changes `*` and `8`."""
    keys = {bar_letter(name) for name in BAR_NAMES} | set(BAR_KEYS)
    return frozenset(keys | set(UNSAVED_KEYS) if unsaved else keys)


def bar_names(ed) -> List[str]:
    """The menus along the bar, in order: the unsaved mark's last, while
    the deck has unsaved changes."""
    return BAR_NAMES + ([UNSAVED] if ed.session.modified else [])


def bar_places(ed) -> dict:
    """{menu name: (x, width)} along the menu bar, as it is now."""
    return menu_bar_layout(MENU_BAR, BAR_AFTER, (UNSAVED, UNSAVED_LABEL) if ed.session.modified else None)


def _object_menu() -> List[Optional[str]]:
    out: List[Optional[str]] = []
    for group in OBJECT_GROUPS:
        if out:
            out.append(SEP)
        out.extend(group)
    return out


# The Object menu is its groups with separators between; the right-click menu
# of an object is made from the same groups (object_context_items).
BAR["Object"] = _object_menu()
# The unsaved mark's menu, last, so that Save and Save as are found in File first (`menu_route`).
BAR[UNSAVED] = ["file.save", "file.save_as"]


def every_menu() -> dict:
    """{menu name: list of action names}, for the rule tests."""
    menus = dict(BAR)
    menus.update({f"sub:{k}": list(v) for k, v in SUBMENUS.items()})
    menus.update({f"right-click sub:{k}": [n for n in v if n not in BAR_ONLY] for k, v in SUBMENUS.items()})
    menus["Right-click slide"] = BACKGROUND_CONTEXT
    menus.update({f"cells:{n}": [c[0] for c in a.cells] for n, a in ACTIONS.items() if a.cells})
    return menus


# ---------------------------------------------------------------------------
# Building items for the current state
# ---------------------------------------------------------------------------
def fits(ed, name: str, objs=None) -> bool:
    """Can this action apply to these objects (default: the selection)?"""
    a = ACTIONS[name]
    if a.needs:
        if objs is None and a.styles_next and a.needs in ed.next_props():
            return a.applies(ed)             # it sets the style of the next object the tool makes
        objs = ed.targets() if objs is None else objs
        if not any(a.needs in o.props() for o in objs):
            return False
    return a.applies(ed)


def item(ed, name: str, disabled: bool = False, objs=None) -> Item:
    """A menu row for this action. `objs`: the objects of a right-click
    menu, whose submenus leave out what does not fit them."""
    a = ACTIONS[name]
    sub = None
    if a.sub and objs is not None:
        sub = (lambda s=a.sub: context_submenu(ed, s, objs))
    elif a.sub:
        sub = (lambda s=a.sub: submenu(ed, s))
    shortcut = a.shortcut_for(ed.targets() if objs is None else objs)
    # One choice of several: what has a mark to move and is no on/off
    # switch. A row that opens a submenu (Select pixels, chosen by its
    # shapes) has the radio ring too, but is picked in its submenu.
    radio = a.checked is not never and not a.toggle
    choice = radio and not a.sub
    cells = [Cell(glyph, run=lambda n=n: ed.run(n), disabled=not fits(ed, n), key=key, help=ACTIONS[n].topic)
             for n, glyph, key in a.cells]
    return Item(a.label_now(ed), shortcut, sub=bool(a.sub), checked=lambda: a.checked(ed), toggle=a.toggle,
                choice=choice, radio=radio, sample=a.sample, sample_w=a.sample_w, disabled=disabled, run=lambda: ed.run(name),
                submenu=sub, help=a.topic, name=name, cells=cells)


def bar_items(ed, names) -> List[Optional[Item]]:
    """A bar menu: everything, gray where it does not fit the selection."""
    return [None if n is None else item(ed, n, disabled=not fits(ed, n)) for n in names]


def submenu(ed, name: str) -> List[Optional[Item]]:
    if name == "recent":
        return recent_items(ed)
    if name == "examples":
        return example_items(ed)
    return bar_items(ed, SUBMENUS[name])


def offered(ed, name: str, objs) -> bool:
    """Is this action in the right-click menu of these objects?"""
    return (fits(ed, name, objs) and name not in BAR_ONLY
            and not (len(objs) > 1 and name in SINGLE_ONLY))


def context_submenu(ed, name: str, objs) -> List[Optional[Item]]:
    """A submenu of a right-click menu: only what fits (a submenu only if
    something in it does), without stray separators. One of several
    choices that does not fit where the choice beside it does (`beside`:
    Linear, for a photo in a palette) is shown gray, not left out."""
    out: List[Optional[Item]] = []
    for n in SUBMENUS[name]:
        if n is None:
            if out and out[-1] is not None:
                out.append(None)
        elif offered(ed, n, objs) and (ACTIONS[n].sub is None or context_submenu(ed, ACTIONS[n].sub, objs)):
            out.append(item(ed, n, objs=objs))
        elif ACTIONS[n].beside and offered(ed, ACTIONS[n].beside, objs):
            out.append(item(ed, n, disabled=True, objs=objs))
    return out[:-1] if out and out[-1] is None else out


def shown_path(ed, path: str) -> str:
    """A deck's full path as the menus reveal it, with `~` for the home folder."""
    return ed.app.platform.display_path(path.replace("\\", "/"))


def recent_items(ed) -> List[Optional[Item]]:
    """Open recent: one entry for each deck, named by its file name. A
    highlighted entry reveals the deck's full path (ui/menu.py)."""
    out = []
    for n, path in enumerate(ed.app.platform.recent()[:len(RECENT_KEYS)]):
        name = posixpath.basename(path.replace("\\", "/"))
        out.append(Item(f"&{RECENT_KEYS[n]} {name}", run=lambda p=path: ed.files.open_path(p),
                        help="file.recent", name="file.recent", path=shown_path(ed, path)))
    if out:
        out += [None, Item("Clear &recent", run=ed.app.platform.clear_recent, help="file.clear_recent")]
    return out


def example_items(ed) -> List[Optional[Item]]:
    """One entry for each sample deck, named after its file: tutorial.pdeck
    is Tutorial, with the hot letter T."""
    out = []
    for path in ed.app.platform.sample_decks():
        stem = posixpath.basename(path)[:-len(pdeck.EXTENSION)]
        out.append(Item("&" + stem.capitalize(), run=lambda p=path: ed.files.open_path(p),
                        help="help.examples", name="help.examples"))
    return out


def bar_menu_items(ed, menu: str) -> List[Optional[Item]]:
    return bar_items(ed, BAR[menu])


def object_context_items(ed, objs) -> List[Optional[Item]]:
    """Right-click on objects: the clipboard and grouping, then the Object
    menu's groups and submenus, only what fits (and a submenu only if
    something in it does)."""
    out: List[Optional[Item]] = [item(ed, n) for n in CLIPBOARD]
    if fits(ed, "obj.group", objs):
        out.append(item(ed, "obj.group"))
    for group in OBJECT_GROUPS:
        names = [n for n in group if offered(ed, n, objs)
                 and (ACTIONS[n].sub is None or context_submenu(ed, ACTIONS[n].sub, objs))]
        if names:
            out.append(None)
            out.extend(item(ed, n, objs=objs) for n in names)
    return out


def background_context_items(ed) -> List[Optional[Item]]:
    return [None if n is None else item(ed, n) for n in BACKGROUND_CONTEXT if n is None or fits(ed, n)]


# ---------------------------------------------------------------------------
# Opening them
# ---------------------------------------------------------------------------
HEADING_MOST = 30         # the characters of a filename that the File menu's heading shows


def heading_name(filename: str, most: int = HEADING_MOST) -> str:
    """The filename as the File menu's heading shows it: at most `most`
    characters. A longer filename keeps its extension, and `…` takes the
    place of the middle of the part before the extension
    (`quarterly-bu…-2026-final.pdeck`)."""
    if len(filename) <= most:
        return filename
    stem, dot, ext = filename.rpartition(".")
    ext = dot + ext if dot else ""
    stem = stem if dot else filename
    keep = max(2, most - len(ext) - 1)
    head = (keep + 1) // 2
    return stem[:head] + "…" + stem[len(stem) - (keep - head):] + ext


class BarMenu(MenuChain):
    """A menu dropped from the menu bar, with its submenus. The menu bar is
    visible for as long as one is dropped, and `Esc` out of it leaves the
    bar visible. The File menu has the deck's filename in a heading band,
    which has no grip and does not drag the menu. The highlight can land on
    that heading band, which then reveals the deck's full path. The unsaved
    mark's menu has the same heading band."""

    holds_bar = True
    top_y = T.UNDER_BAR

    def __init__(self, ed, name: str, xs: dict):
        items = bar_menu_items(ed, name)
        title = heading_name(ed.session.filename) if name in ("File", UNSAVED) else None
        w, _h = menu_size(items, title, grip=False)
        x = min(xs[name][0], W - w - 1)
        # A menu taller than the room under the bar would scroll by the rule
        # of every menu that is (`▾ 2 more`); none is.
        root = MenuLevel(items, x, T.UNDER_BAR, title=title, max_h=H - T.BAR_H - 2, grip=False)
        if title:
            root.lands_on_heading = True
            root.title_path = shown_path(ed, ed.session.path) if ed.session.path else ""
        super().__init__(root,
                         sub_max_h=SUB_MAX_H,
                         on_help=ed.help.menu_item,
                         keep_clear=(lambda: clear_of(ed)) if name == "Object" else None,
                         root_items=lambda: bar_menu_items(ed, name))
        self.ed = ed
        self.name = name
        self.xs = xs

    def switch(self, name: str) -> None:
        """Go to another bar menu."""
        self.close()
        self.ed.barkeys.open(name)

    def key(self, ev) -> bool:
        if ev.key == "Esc" and len(self.levels) == 1:
            # Out of the menu, back to the bar, which stays visible with
            # this menu highlighted; a second Esc hides it.
            self.close()
            self.ed.app.bar.back_from(self.name)
            return True
        other = bar_menu_for(ev.key, self.ed.session.modified) if ev.alt else None
        if other:
            if other != self.name:
                self.switch(other)
            return True
        level = self.top
        on_sub = level.selected is not None and level.items[level.selected].sub
        # Right opens the submenu of the entry it is on, and otherwise goes to
        # the next menu along the bar; Left closes a submenu, and in the menu
        # itself goes to the menu before.
        # On a row of targets, Left and Right move between the targets instead (ui/menu.py).
        if level.on_cells() and ev.key in ("Left", "Right"):
            return super().key(ev)
        if (ev.key == "Right" and not on_sub) or (ev.key == "Left" and len(self.levels) == 1):
            names = bar_names(self.ed)
            n = (names.index(self.name) + (1 if ev.key == "Right" else -1)) % len(names)
            self.switch(names[n])
            return True
        return super().key(ev)

    def draw(self, c, ctx=None) -> None:
        """While Alt is held, Alt with a menu bar letter goes to the menu
        bar, so in every open menu that letter is gray."""
        gray = bar_keys(self.ed.session.modified) if self.ed.app.bar.alt_held else frozenset()
        for level in self.levels:
            level.gray_letters = gray
        super().draw(c, ctx)

    def handle(self, ev) -> bool:
        if isinstance(ev, (MouseDown, MouseMove)) and ev.y < T.BAR_H:
            for name, (x, w) in self.xs.items():
                if x <= ev.x < x + w:
                    if name != self.name:
                        self.switch(name)
                    elif isinstance(ev, MouseDown):
                        self.close()
                    return True
        return super().handle(ev)

    def regions(self):
        """The heading band of the File menu and of the unsaved mark's menu
        explains the deck's filename."""
        level = self.levels[0]
        if level.title is None:
            return super().regions()
        return [(level.heading_box(), "region.deck_name")] + super().regions()


def clear_of(ed) -> list:
    """What a menu about the selection (the Object menu, a right-click
    menu) keeps its submenus clear of: the objects that its entries would
    change. The submenus keep no margin around those objects."""
    return ed.changing_boxes()


class ContextMenu(Movable, MenuChain):
    """A right-click menu. On an object: as near the pointer as it can be
    without covering the objects it is about, by the rule of the boxes
    (placing.box_spot). On empty slide: below and to the right of the
    pointer, moved as needed to stay on screen. Either way it scrolls if it
    is still too tall, and its submenus too keep clear of the objects.

    Its heading drags it, as a box's does, its open submenus following;
    it is not remembered where it was put, since it opens by what was
    clicked."""

    head_h = T.TITLE_H - 1        # its heading band, above the keyline
    remembers = False
    off_screen = False
    help_name = "menu"

    def __init__(self, ed, mx: int, my: int, title: str, items):
        room = H - 2
        w, h = menu_size(items, title, max_h=room)
        about = ed.changing_boxes()
        if about:
            x, y = box_spot(w, h, (mx, my), about)
        else:
            x = mx if mx + w <= W - 1 else max(1, mx - w)
            y = clamp(my, 1, H - h - 1)
        super().__init__(MenuLevel(items, x, y, title=title, max_h=room), sub_max_h=None,
                         on_help=ed.help.menu_item, keep_clear=lambda: clear_of(ed))
        self.ed = ed
        self.start_moving()

    @property
    def box(self):
        return self.levels[0].box()

    @box.setter
    def box(self, box) -> None:
        """Put the menu here; each open submenu is placed again beside its
        entry, by the rule it opened by."""
        self.levels[0].x, self.levels[0].y = box[0], box[1]
        for n in range(1, len(self.levels)):
            parent, sub = self.levels[n - 1], self.levels[n]
            sub.x, sub.y = self.place_sub(parent, sub.parent_index, sub.items)

    def handle(self, ev) -> bool:
        return self.drag(ev) or super().handle(ev)

    def regions(self):
        return self.heading_regions() + super().regions()
