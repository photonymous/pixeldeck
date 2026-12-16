"""Rule tests over the registries (PLAN.md, 4.4)."""

import re

import pytest

from pixeldeck.editor import menus
from pixeldeck.editor.actions import ACTIONS, KEYMAP, parse_shortcut
from pixeldeck.editor.actions.registry import never, todo
from pixeldeck.editor.dialogs.slides import FRAME_LETTERS, LETTERS
from pixeldeck.editor.help import PLACEHOLDER, topics
from pixeldeck.editor.title import ENTRIES, tool_rows
from pixeldeck.doc.objects import KINDS
from pixeldeck.editor.tools import TOOLS
from pixeldeck.pixels.surface import H
from pixeldeck.ui import theme as T
from pixeldeck.ui.menu import menu_size, menu_window
from pixeldeck.ui.widgets import hot_letter

from devtools.driver import Driver


def sample_objects():
    d = Driver().open_sample(4)
    deck = d.session.deck
    tags = d.tags
    pick = lambda n, t: deck.slides[n].find(tags[n][t][0])
    return d, {"line": pick(4, "arrow"), "rect": pick(4, "rect"), "circle": pick(4, "circle"),
               "polygon": pick(4, "star"), "text": pick(3, "wide"), "pencil": pick(4, "pen0"),
               "gif": pick(6, "slime1")}


def letters(items):
    return [i.letter for i in items if i is not None]


def every_open_menu():
    d, objs = sample_objects()
    ed = d.app.editor
    out = {name: menus.bar_menu_items(ed, name) for name in ("File", "Edit", "Slide", "Tools", "Object")}
    out.update({f"sub {k}": menus.submenu(ed, k) for k in menus.SUBMENUS})
    out["Right-click slide"] = menus.background_context_items(ed)
    for k, o in objs.items():
        out[f"Right-click {k}"] = menus.object_context_items(ed, [o])
    out["Right-click several"] = menus.object_context_items(ed, list(objs.values()))
    for name, items in list(out.items()):
        if name.startswith("Right-click"):
            add_submenus(out, name, items)
    return out


def add_submenus(out, name, items):
    """Every submenu of a right-click menu, all the way down, as it is offered."""
    for i in items:
        if i is not None and i.submenu is not None:
            sub = i.submenu()
            out[f"{name} > {i.plain}"] = sub
            add_submenus(out, f"{name} > {i.plain}", sub)


def test_hot_letters_are_unique_in_every_menu():
    for name, items in every_open_menu().items():
        ls = letters(items)
        assert "" not in ls, name
        assert len(ls) == len(set(ls)), (name, ls)
    for group in (ENTRIES, LETTERS, FRAME_LETTERS, menus.MENU_BAR):
        ls = [hot_letter(ACTIONS[n].label) if n in ACTIONS else hot_letter(n) for n in group]
        assert len(ls) == len(set(ls)) and "" not in ls


def test_every_action_can_be_found():
    reachable = set(ENTRIES) | set(LETTERS) | set(FRAME_LETTERS)
    for names in menus.every_menu().values():
        reachable |= {n for n in names if n}
    for group in menus.OBJECT_GROUPS:
        reachable |= set(group)
    reachable |= set(menus.CLIPBOARD)
    # The text scale's keys: the Text style box shows them and changes the scale
    # with them; they work while typing too.
    reachable |= {"scale.wider", "scale.narrower", "scale.taller", "scale.shorter"}
    # A GIF's speed keys: the Playback box shows them and changes the speed with them.
    reachable |= {"gif.faster", "gif.slower"}
    # The zoom keys, as the wheel: the slide's help and the keys page show them.
    reachable |= {"view.zoom_in", "view.zoom_out", "view.actual"}
    unreachable = [n for n in ACTIONS if n not in reachable]
    assert not unreachable, unreachable


def test_no_action_is_left_unbuilt():
    assert [n for n, a in ACTIONS.items() if a.run is todo] == []


def test_every_action_kind_tool_and_region_has_help():
    missing = sorted({a.topic for a in ACTIONS.values() if a.topic not in topics()})
    missing += [c.HELP for c in KINDS.values() if c.HELP not in topics()]
    missing += [t for t in ("region.deck_name", "region.status", "region.slide", "selection.several",
                            "picker.color", "picker.dither", "picker.font", "picker.gradient", "picker.playback",
                            "picker.photo", "picker.gif_size", "picker.screen", "dialog.files", "region.enter_mark") if t not in topics()]
    for m in menus.MENU_BAR:
        if f"menu.{m.replace('&', '')}" not in topics():
            missing.append(m)
    assert not missing, missing
    assert all(t["text"] and t["text"] != PLACEHOLDER for t in topics().values())
    # A comment line reads "# text" or "# ----"; a # on its own is the hex code key (picker.color).
    assert not [n for n, t in topics().items() if re.search(r"#\s+[-A-Za-z]", t["text"])], \
        "a comment leaked into help text"


def test_every_menu_fits_or_scrolls_and_only_the_expected_ones_scroll():
    """A right-click menu, with its heading, fits the screen or scrolls; a
    bar menu, which drops from under the menu bar and has no heading, fits
    below it (the Object menu too, now that it has a submenu for each kind)."""
    room = H - 12
    for name, items in every_open_menu().items():
        if name in menus.BAR:
            w, h = menu_size(items)
            assert w <= 318, name
            assert T.BAR_H + 1 + h <= H, name                    # none scrolls
            continue
        w, h = menu_size(items, title="TEXT Tiny Caps 3x5 16x16", max_h=room)
        assert w <= 318 and h <= room, name
        if name != "Right-click several":
            assert menu_window(items, 0, room - 14) == (0, len(items)), name


def test_the_object_menu_grays_exactly_what_right_click_leaves_out():
    """In the Object menu and in its submenus for each kind. (One of
    several choices may be gray in a right-click menu too, beside a choice
    that fits: Linear, for a photo in a palette.)"""
    d, objs = sample_objects()
    ed = d.app.editor
    for kind, o in objs.items():
        d.session.slide_no = next(n for n, s in enumerate(d.session.deck.slides) if s.find(o.id))
        d.session.select({o.id})
        pairs = [(menus.bar_menu_items(ed, "Object"), menus.object_context_items(ed, [o]))]
        for group in menus.OBJECT_GROUPS[1:]:
            for n in group:
                sub = menus.ACTIONS[n].sub
                if sub is None:                      # Outline... opens a box, not a submenu
                    continue
                pairs.append((menus.submenu(ed, sub), menus.context_submenu(ed, sub, [o])))
        for bar, context in pairs:
            gray = {i.name for i in bar if i and i.disabled}
            offered = {i.name for i in context if i and not i.disabled}
            for i in bar:
                if i is not None and i.name not in menus.BAR_ONLY:
                    assert (i.name in gray) == (i.name not in offered), (kind, i.name)


def test_every_right_click_entry_has_a_home_in_the_menu_bar():
    """A right-click menu is the menu bar seen from the thing clicked: no
    command is there only, unless it acts at the place clicked."""
    from pixeldeck.editor.help import menu_path
    for name, items in every_open_menu().items():
        if not name.startswith("Right-click"):
            continue
        for i in items:
            if i is None or i.name in menus.POSITIONAL:
                continue
            home = ACTIONS[i.name].alias_of or i.name
            assert menu_path(home), (name, i.plain)


def test_shortcuts_parse():
    assert parse_shortcut("Ctrl+S") == ("s", frozenset({"ctrl"}))
    assert parse_shortcut("Shift+F5") == ("F5", frozenset({"shift"}))
    assert parse_shortcut("+") == ("+", frozenset())
    assert parse_shortcut("Ctrl+→") == ("Right", frozenset({"ctrl"}))
    assert parse_shortcut("Ctrl+Shift+↑") == ("Up", frozenset({"ctrl", "shift"}))


def test_every_direct_key_runs_exactly_one_action():
    """A key may be shared only by actions for kinds that never meet: Enter
    edits a text, and edits a GIF's frames (animates a bitmap). One decided
    exception: C colors the selection when it has a color of its own, fills
    the pixels Select pixels has chosen, and otherwise opens the drawing
    colors."""
    for key, names in KEYMAP.items():
        if key == ("c", frozenset()):
            assert names == ["pixels.fill", "draw.colors"]   # the selected pixels first
            continue
        if len(names) > 1:
            needs = [ACTIONS[n].needs for n in names]
            assert all(needs) and len(set(needs)) == len(needs), key
            assert not any(len(set(needs) & c.PROPS) > 1 for c in KINDS.values()), key
    bound = {n for names in KEYMAP.values() for n in names}
    assert bound == {n for n, a in ACTIONS.items() if a.bind and a.shortcut and a.sub is None}


def test_which_actions_leave_typing_and_drawing_alone_is_a_decision():
    """Running any other action ends the text being typed, or the pencil's
    drawing in a bitmap, first."""
    typing = {n for n, a in ACTIONS.items() if a.while_typing}
    zoom = {"view.zoom_in", "view.zoom_out", "view.actual",           # the view alone, as the wheel
            "view.pan_left", "view.pan_up", "view.pan_right", "view.pan_down"}     # and as Shift+arrows
    assert typing == zoom | {"edit.undo", "edit.redo", "edit.char_map", "scale.wider", "scale.narrower",
                      "scale.taller", "scale.shorter",
                      "edit.cut", "edit.copy", "edit.paste", "edit.select_all"}   # on the text's characters
    sketching = {n for n, a in ACTIONS.items() if a.while_sketching}
    frames = {"frame.next", "frame.previous", "frame.play", "frame.hold", "frame.onion", "frame.add", "frame.remove", "frame.earlier",
              "frame.later", "frame.time", "frame.list", "list.frame_add", "list.frame_remove",
              "list.frame_time", "list.frame_time_all", "list.frame_backdrop"}  # a GIF's editing goes on
    assert sketching == ({"draw.tip", "draw.colors", "draw.swap",
                          "draw.mirror", "mirror.across", "mirror.down", "mirror.center", "draw.tiled",   # the drawing aids
                          "draw.crosshairs",
                          "obj.recolor",                  # a GIF's colors, replaced while it is edited
                          "obj.draw_outline",             # and an outline drawn in all its frames
                          "slide.preview",                # the slide as presented, a look and no more
                          "help.explain", "help.search", "help.find", "help.keys"}   # asking changes nothing, as `?` does
                         | {f"tip.{r}" for r in range(6)} | frames | zoom)
    for n in typing:                         # none of their keys is a key that types
        a = ACTIONS[n]
        if a.bind and a.shortcut:
            key, mods = parse_shortcut(a.shortcut)
            assert "ctrl" in mods or (len(key) > 1 and key.startswith("F")), n


def test_an_alias_does_what_its_original_does_and_shares_its_help():
    aliases = {n: a for n, a in ACTIONS.items() if a.alias_of}
    assert len(aliases) == 14
    for n, a in aliases.items():
        o = ACTIONS[a.alias_of]
        assert a.run is o.run and a.topic == o.topic and not a.bind, n


def test_tools_transitions_and_backgrounds_are_each_listed_once_and_everything_follows():
    """A new tool is one module and one entry in tools/__init__.py; a new
    transition one record and one function; a new background one class."""
    from pixeldeck.doc.background import BACKGROUNDS, Background
    from pixeldeck.doc.deck import TRANSITION_NAMES, TRANSITIONS
    from pixeldeck.editor.actions.slide import transition_action
    from pixeldeck.editor.slides import BACKGROUND_PICKERS
    from pixeldeck.present.transitions import FRAMES

    names = [t.name for t in TOOLS]
    assert len(set(names)) == len(names) and set(Driver().app.editor.tools) == set(names)
    assert menus.BAR["Tools"][:len(TOOLS)] == [f"tool.{n}" for n in names]
    assert [label for row in tool_rows() for label in row] == [t.label for t in TOOLS]
    for t in TOOLS:
        a = ACTIONS[f"tool.{t.name}"]
        assert (a.label, a.shortcut, a.topic, a.sub) == (t.menu_label or t.label, t.shortcut, t.help, t.submenu)
        # A tool with shapes (Select pixels) is picked by its shapes' keys, one
        # each: the rows of its submenu that are checked when chosen.
        picks = [n for n in menus.SUBMENUS[t.submenu] if n and ACTIONS[n].checked is not never] \
            if t.submenu else [a.name]
        for name in picks:
            assert KEYMAP[parse_shortcut(ACTIONS[name].shortcut)] == [name]

    assert set(FRAMES) == set(TRANSITION_NAMES) and len(set(TRANSITION_NAMES)) == len(TRANSITIONS)
    assert menus.SUBMENUS["transition"][:len(TRANSITIONS)] == [transition_action(n) for n in TRANSITION_NAMES]
    assert [ACTIONS[transition_action(t.name)].label for t in TRANSITIONS] == [t.label for t in TRANSITIONS]

    assert set(BACKGROUND_PICKERS) <= set(BACKGROUNDS)
    for kind, cls in BACKGROUNDS.items():
        assert cls.TYPE == kind and cls.to_json is not Background.to_json
        if kind in BACKGROUND_PICKERS:
            start = cls.from_colors([(1, 2, 3, 255)])
            assert cls.made(*start.choice()) == start and cls.from_json(start.to_json(), None) == start


# ---------------------------------------------------------------------------
# The palettes: every mode names the same roles, and its text can be read
# ---------------------------------------------------------------------------
def _luminance(c):
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    """The contrast ratio of two colors (1 to 21), as WCAG measures it."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# (ink role, surface role, the least contrast between them). The floors hold
# for the roles' own colors. A blurred panel background (ui/frost.py) depends
# on the slide beneath it and has no floor (SPECIFICATION.md, section 16).
CONTRAST_FLOORS = [
    ("TEXT", "BG", 7), ("FRONT", "TITLE_BG", 7), ("FRONT", "BG", 7),
    ("HOT", "BG", 4.5), ("SEL_TEXT", "SEL", 4.5),
    ("DIM", "BG", 4), ("SEL_DIM", "SEL", 4),
    ("HOT", "SEL", 3),
    ("TEXT", "SEL_IDLE", 7), ("HOT", "SEL_IDLE", 3), ("DIM", "SEL_IDLE", 3),   # a chosen row without the keys
    ("SEL_GRAYED", "SEL", 2),     # dim on purpose (a gray entry, highlighted to be explained), still legible
]


def test_every_mode_has_exactly_the_same_roles():
    roles = set(T.PALETTES[T.DEFAULT_MODE])
    for mode, palette in T.PALETTES.items():
        assert set(palette) == roles, (mode, set(palette) ^ roles)


@pytest.mark.parametrize("mode", list(T.PALETTES))
def test_text_in_every_mode_stands_out_from_what_it_is_drawn_on(mode):
    p = T.PALETTES[mode]
    low = [(ink, on, round(contrast(p[ink], p[on]), 2), floor) for ink, on, floor in CONTRAST_FLOORS
           if contrast(p[ink], p[on]) < floor]
    assert not low, low


def test_the_title_menus_tools_never_leave_its_box_a_name_that_does_not_fit_goes_to_the_next_row():
    """`Floodfill` ran past the right edge while a row was four names
    whatever their width."""
    from pixeldeck.editor.title import KEYS_X, PANEL, PANEL_H, TOOLS_RIGHT
    from pixeldeck.ui.widgets import parse_hot, text_w

    def width(row):
        return sum(text_w(parse_hot(t)[0]) for t in row) + T.CHAR_W * (len(row) - 1)

    rows = tool_rows()
    assert len(rows) <= 3 and PANEL_H == PANEL[3]                 # the box has room for three rows
    assert all(KEYS_X + width(row) <= TOOLS_RIGHT < PANEL[0] + PANEL[2] - 1 for row in rows)
    assert ["&Floodfill"] in [[t for t in row if "Flood" in t] for row in rows]      # whole, on one row
    # Whatever the names: none is cut, none shares a row it does not fit, and a
    # name wider than a row has a row to itself.
    assert tool_rows(["&Aa", "&Bb", "&Cc"], room=30) == [["&Aa", "&Bb"], ["&Cc"]]
    assert tool_rows(["&Aa", "A &long name", "&Cc"], room=30) == [["&Aa"], ["A &long name"], ["&Cc"]]
