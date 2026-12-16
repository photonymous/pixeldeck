"""The help page of keyboard shortcuts (topic `keys` in help.txt) against
the code, both ways, so the two cannot drift apart.

The page lists the editor-wide keys, under headings that say where each
works. The keys of a box of its own (a picker, a dialog, the title menu,
help) are left to that box's foot and help topic (EXCLUDED_TOPICS); the
color chooser, used everywhere, is on the page.

The code's tables are:
- the actions (`ACTIONS`): every shortcut and further key, each action
  sorted into the page's sections by ACTION_SECTIONS;
- the `keys:` lines of the help topics, each sorted by TOPIC_SECTIONS;
- the key hints the code draws in editor-wide places (HINT_SOURCES);
- for keys no table names (typing, menus, a polygon's points), the keys
  that the modules handling them read (MODULE_SOURCES).

Code to page: every key in a table is on the page, in one of the sections
that table is sorted into. Page to code: every key on the page is in a
table, or read by a module, sorted into the section it is listed under.
A new action with a key, or a new topic with a `keys:` line, fails until
it is sorted here.
"""

import ast
import re

import pytest

from pixeldeck.editor import gifedit, help as H, menus, readout
from pixeldeck.editor.actions import ACTIONS
from pixeldeck.editor.dialogs import slides as slide_lists
from pixeldeck.editor.pickers import color
from pixeldeck.present import player
from pixeldeck.ui.widgets import HELP, hot_letter

from ..source import nodes

# -- reading keys ---------------------------------------------------------------------------------

NAMED = {"Esc", "Enter", "Tab", "Space", "Backspace", "Del", "Home", "End", "PgUp", "PgDn",
         "Up", "Down", "Left", "Right", "Alt"} | {f"F{n}" for n in range(1, 13)}
ARROWS = {"→": "Right", "←": "Left", "↑": "Up", "↓": "Down"}
MODS = ("Ctrl", "Shift", "Alt")
KEY_MODS = MODS + ("M",)        # M is held as a modifier for the Mirror keys, M+H and M+V
MOUSE = ("click", "right-click", "double-click", "drag", "wheel", "type")
DIGITS = "0-9"                  # the digits, typed as a value
HOT = "HOT"                     # an entry's or a row's yellow letter


def atom(mods, base) -> str:
    """One key as the test compares it: 'Ctrl+Shift+Up', 'A', or a
    modifier held with the mouse alone: 'Shift'."""
    return "+".join([m for m in KEY_MODS if m in mods] + ([base] if base else []))


def keys_of(text: str):
    """The keys a key text names, as atoms: 'Ctrl+X, Ctrl+C', '] [',
    'PgDn → ↓ Space Enter', 'Ctrl+↑↓', 'Shift+arrows', 'PgUp/PgDn',
    'Up, Down or Tab', ',.', 'Shift (moving)', 'Ctrl+click'. None for an
    entry about the mouse alone ('Drag', 'Wheel out twice at 1x') or a way
    through the menus ('Edit > Redo'). A word that is no key fails."""
    if text == " ":                     # the space bar, as a key event's own text
        return {"Space"}
    text = re.sub(r"\s*\([^)]*\)", "", text).strip()
    text = re.sub(r"(?i)yellow letter", HOT, text)
    if ">" in text or text.split()[0].lower() in MOUSE:
        return None
    out = set()
    words = text.replace(" or ", " ").split()
    held = ""
    for n, word in enumerate(words):
        if word.capitalize() in MODS and n + 1 < len(words):
            held += word + "+"                  # 'Ctrl +/-', 'Ctrl 0': held with the key that follows
            continue
        if len(word) > 1:
            word = word.rstrip(",")
        out |= word_keys(held + word, text)
        held = ""
    return out


def word_keys(word: str, text: str):
    mods, base = [], word
    while True:                                 # 'Ctrl+Shift+Up', 'Ctrl++', 'Ctrl++/-'
        m = next((m for m in KEY_MODS if base.lower().startswith(m.lower() + "+") and len(base) > len(m) + 1), None)
        if m is None:
            break
        mods.append(m)
        base = base[len(m) + 1:]
    if base.lower() in MOUSE:
        return {atom(mods, None)}
    if base in MODS:
        return {atom(mods + [base], None)}
    if base.lower() == "arrows":
        bases = ["Up", "Down", "Left", "Right"]
    elif base in NAMED or base in (DIGITS, HOT):
        bases = [base]
    elif base == " ":
        bases = ["Space"]
    elif "/" in base and len(base) > 1:
        bases = base.split("/")
    elif len(base) > 1 and all(not ch.isalnum() for ch in base):
        bases = [ARROWS.get(ch, ch) for ch in base]      # '↑↓', ',.'
    elif len(base) == 1:
        bases = [ARROWS.get(base, base.upper())]
    else:
        raise AssertionError(f"not a key: {word!r} in {text!r}")
    for b in bases:
        assert b in NAMED or len(b) == 1 or b in (DIGITS, HOT), (word, text)
    return {atom(mods, b) for b in bases}


def hint_keys(pairs):
    out = set()
    for key, _what in pairs:
        out |= keys_of(key) or set()
    return out


# Keys that work and are shown nowhere, on purpose: `=` is `+` without
# Shift, and it is in no help and no key list.
UNLISTED = {"gif.faster": {"="}, "view.zoom_in": {"Ctrl+="}}


def action_keys(a):
    keys = set().union(*(keys_of(k) or set() for k in (a.shortcut, *a.also) if k))
    return keys - UNLISTED.get(a.name, set())


# -- the page ---------------------------------------------------------------------------------------

def page():
    """{heading: set of atoms} of the shortcuts page. Its first line says
    what it is; then a heading, its items ('- keys: what they do'), the
    next heading..."""
    sections, heading = {}, None
    for line in H.topic("keys")["text"].split("\n")[1:]:
        if not line.startswith("- "):
            heading = line.split(" (")[0]
            assert heading == heading.upper(), f"a heading in capitals, or an item with '- ': {line!r}"
            sections[heading] = set()
            continue
        assert heading and ": " in line, f"an item is '- keys: what they do': {line!r}"
        keys = keys_of(line[2:].split(": ")[0])
        assert keys, f"an item names keys: {line!r}"
        sections[heading] |= keys
    return sections


# -- the code's tables, sorted into the page's sections ------------------------------------------------

ANYWHERE, FILE, EDIT, SLIDES, TOOLS = "ANYWHERE", "FILE", "EDIT", "SLIDES", "TOOLS"
OBJECTS, VIEW, MOUSE_HELD, DRAWING = "SELECTED OBJECTS", "VIEW", "HOLDING A KEY WITH THE MOUSE", "PENCIL AND FLOODFILL"
PIXELS, POLYGON, TYPING, FRAMES = "SELECT PIXELS", "POLYGON", "TYPING TEXT", "GIF FRAMES"
LISTS, MENUS, BOXES, COLORS, PRESENTING = ("SLIDE LIST AND FRAME LIST", "MENUS", "BOXES AND DIALOGS",
                                           "COLOR CHOOSER", "PRESENTING")

# Undo, redo and the clipboard work in many places, listed where they mean
# something of their own; the first section is where each is listed first.
_EVERYWHERE = (EDIT, POLYGON, TYPING, PIXELS, LISTS, FRAMES)

ACTION_SECTIONS = {
    "file.fullscreen": (ANYWHERE,), "file.title_menu": (ANYWHERE,), "edit.screenshot": (ANYWHERE,),
    "help.explain": (ANYWHERE,), "help.find": (ANYWHERE,),
    "edit.char_map": (TYPING,), "obj.group": (EDIT, OBJECTS),
    "draw.colors": (DRAWING,), "draw.swap": (DRAWING,), "draw.tip": (DRAWING, PIXELS),
    "mirror.across": (TOOLS,), "mirror.down": (TOOLS,),
    "mirror.center": (TOOLS,), "draw.crosshairs": (TOOLS,),
}
PREFIX_SECTIONS = {
    "view": (VIEW,),
    "file": (FILE,), "edit": _EVERYWHERE, "slide": (SLIDES,), "ctx": (SLIDES,), "tool": (TOOLS,),
    "pixels": (PIXELS,), "obj": (OBJECTS,), "rotate": (OBJECTS,), "scale": (OBJECTS, TYPING),
    "gif": (OBJECTS,), "frame": (FRAMES,),
}

TOPIC_SECTIONS = {
    "edit.redo": _EVERYWHERE,
    "region.deck_name": (FILE,),
    "region.unsaved_mark": (FILE, ANYWHERE),
    "view.pan": (VIEW,),
    "region.slide": (SLIDES, VIEW),
    "gif.editing": (FRAMES, EDIT), "region.gif_note": (FRAMES,),
    "frame.list": (LISTS,),
    "picker.color": (COLORS,),
    **{k: (OBJECTS, EDIT, TOOLS) for k in ("kind.line", "kind.rect", "kind.circle", "kind.polygon", "kind.text",
                                           "kind.bitmap", "kind.photo", "kind.gif", "kind.group", "kind.qr",
                                           "selection.several")},
}
# Boxes of their own: their keys are in their foot and their help topic.
EXCLUDED_TOPICS = {"title.menu", "picker.playback", "picker.photo", "picker.gif_size", "obj.recolor", "picker.recolor",
                   "obj.draw_outline", "picker.draw_outline",
                   "picker.outline", "picker.text", "picker.screen", "picker.dither", "picker.font",
                   "picker.gradient", "dialog.files", "dialog.preferences", "box.working", "dialog.about", "box.qr"}


def hint_sources():
    """(keys, sections) of the key hints the code draws in editor-wide places."""
    return [
        (hint_keys([HELP, H.SEARCH] + readout.EMPTY_HINT), (ANYWHERE,)),
        ({f"Alt+{menus.bar_letter(n)}" for n in menus.BAR_NAMES}
         | {f"Alt+{k}" for k in (*menus.BAR_KEYS, *menus.UNSAVED_KEYS)}, (ANYWHERE,)),
        (hint_keys(gifedit.KEYS_HINT) - hint_keys([HELP]), (FRAMES,)),
        (hint_keys(slide_lists.SLIDE_KEYS) - hint_keys([HELP]), (LISTS,)),
        ({hot_letter(ACTIONS[n].label) for n in slide_lists.LETTERS + slide_lists.FRAME_LETTERS}, (LISTS,)),
        (hint_keys(color.EYEDROPPER_LINE), (COLORS,)),
        (hint_keys(player.CARD_KEYS + [player.CARD_CLOSE]), (PRESENTING,)),
        ({k for key in player.NEXT_KEYS | player.PREVIOUS_KEYS for k in keys_of(key)}, (PRESENTING,)),
    ]


# The modules that read the keys of the sections no table covers whole.
MODULE_SOURCES = {
    ANYWHERE: ["app/app.py", "editor/editor.py", "editor/help.py"],
    EDIT: ["editor/editor.py"],
    OBJECTS: ["editor/editor.py"],
    VIEW: ["editor/editor.py", "editor/keypointer.py"],
    MOUSE_HELD: ["editor/tools/select.py", "editor/tools/shapes.py", "editor/tools/base.py", "editor/editor.py",
                 "editor/objects.py"],
    DRAWING: ["editor/tools/pencil.py", "editor/tools/fill.py", "editor/editor.py", "editor/keypointer.py"],
    PIXELS: ["editor/tools/marquee.py", "editor/editor.py"],
    POLYGON: ["editor/tools/polygon.py"],
    TYPING: ["editor/tools/text.py", "editor/textedit.py"],
    FRAMES: ["editor/gifedit.py", "app/app.py", "editor/editor.py"],
    LISTS: ["editor/dialogs/slides.py"],
    MENUS: ["ui/menu.py", "editor/menus.py", "app/menubar.py"],
    BOXES: ["editor/pickers/rows.py", "editor/pickers/base.py", "editor/boxes.py", "ui/parts.py",
            "editor/dialogs/message.py"],
    COLORS: ["editor/pickers/color/picker.py", "editor/pickers/color/parts.py"],
}


def _keyish(n) -> bool:
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("lower", "upper"):
        n = n.func.value
    return (isinstance(n, ast.Name) and n.id in ("k", "key", "ch")) or \
        (isinstance(n, ast.Attribute) and n.attr in ("key", "char"))


def _strings(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, str):
        return [n.value]
    if isinstance(n, (ast.Tuple, ast.List, ast.Set)):
        return [s for e in n.elts for s in _strings(e)]
    return []


def module_keys(rel):
    """(keys, modifiers) a module reads: the named keys and key combinations
    it writes, the characters it compares a key with, digits if it asks
    whether a key is one, the yellow letters if it finds them, and the
    modifiers it looks at."""
    keys, mods = set(), set()
    for n in nodes(rel):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            v = n.value
            if v in NAMED or v == " ":
                keys.add("Space" if v == " " else v)
            elif re.fullmatch(r"((Ctrl|Shift|Alt)\+)+\S+", v):
                try:
                    keys |= keys_of(v) or set()
                except AssertionError:
                    pass
            elif v.lower() in ("ctrl", "shift", "alt"):
                mods.add(v.capitalize())
        elif isinstance(n, ast.Attribute) and n.attr in ("ctrl", "shift"):
            mods.add(n.attr.capitalize())
        elif isinstance(n, ast.Attribute) and n.attr == "isdigit":
            keys.add(DIGITS)
        elif isinstance(n, ast.Name) and n.id in ("hot_letter", "parse_hot"):
            keys.add(HOT)
        elif isinstance(n, ast.Compare) and _keyish(n.left):
            keys |= {s.upper() if len(s) == 1 else s for c in n.comparators for s in _strings(c) if len(s) == 1}
    for k in list(keys):
        mods |= set(k.split("+")[:-1])
    return keys, mods


# -- the tests ---------------------------------------------------------------------------------------

def sections_of_action(name):
    if name in ACTION_SECTIONS:
        return ACTION_SECTIONS[name]
    prefix = name.split(".")[0]
    assert prefix in PREFIX_SECTIONS, f"{name} has a key: say in ACTION_SECTIONS where the shortcuts page lists it"
    return PREFIX_SECTIONS[prefix]


def tables():
    """(where it comes from, keys, sections) of every table of the code."""
    out = [(f"action {n}", action_keys(a), sections_of_action(n)) for n, a in ACTIONS.items() if action_keys(a)]
    for name, t in H.topics().items():
        if t["keys"] is None or name == "keys":
            continue
        assert name in TOPIC_SECTIONS or name in EXCLUDED_TOPICS, \
            f"help topic {name} has keys: sort it into TOPIC_SECTIONS, or EXCLUDED_TOPICS for a box of its own"
        if name in TOPIC_SECTIONS:
            out.append((f"keys of help topic {name}", hint_keys(t["keys"]), TOPIC_SECTIONS[name]))
    out += [(f"hints {n}", keys, where) for n, (keys, where) in enumerate(hint_sources())]
    return out


def test_every_key_in_the_codes_tables_is_on_the_shortcuts_page_where_it_works():
    sections = page()
    missing = []
    for source, keys, where in tables():
        assert all(w in sections for w in where), (source, where, sorted(sections))
        listed = set().union(*(sections[w] for w in where))
        missing += [f"{k} ({source}) under {' or '.join(where)}" for k in sorted(keys - listed)]
    assert not missing, "not on the Keyboard shortcuts page (help.txt, == keys):\n" + "\n".join(missing)


@pytest.mark.commit          # it reads the source of every module (tests/source.py): 0.3 s the first time
def test_every_key_on_the_shortcuts_page_is_one_the_code_has_where_the_page_says():
    known = {}
    for _source, keys, where in tables():
        for w in where:
            known.setdefault(w, set()).update(keys)
    read = {w: [module_keys(rel) for rel in rels] for w, rels in MODULE_SOURCES.items()}

    def found(key, heading):
        if key in known.get(heading, ()):
            return True
        *mods, base = key.split("+")
        if base in MODS:                      # a modifier held with the mouse
            mods, base = mods + [base], None
        return any((base is None or base in keys) and set(mods) <= ms for keys, ms in read.get(heading, ()))

    stray = [f"{k} under {heading}" for heading, keys in page().items() for k in sorted(keys) if not found(k, heading)]
    assert not stray, "on the Keyboard shortcuts page but not in the code for that section:\n" + "\n".join(stray)


def test_the_keys_of_a_key_text_are_read_as_written():
    assert keys_of("Ctrl+X, Ctrl+C or Ctrl+v") == {"Ctrl+X", "Ctrl+C", "Ctrl+V"}
    assert keys_of("PgDn → ↓ Space Enter") == {"PgDn", "Right", "Down", "Space", "Enter"}
    assert keys_of("Ctrl+↑↓") == {"Ctrl+Up", "Ctrl+Down"}
    assert keys_of("Shift+arrows") == {"Shift+Up", "Shift+Down", "Shift+Left", "Shift+Right"}
    assert keys_of(", .") == keys_of(",.") == {",", "."}
    assert keys_of("] [") == {"]", "["} and keys_of("+ -") == {"+", "-"}
    assert keys_of("Shift (moving)") == {"Shift"} and keys_of("Ctrl+click") == {"Ctrl"}
    assert keys_of("Enter or the yellow letter".replace("the ", "")) == {"Enter", HOT}
    assert keys_of("Wheel out twice at 1x") is None and keys_of("Edit > Redo") is None
    assert keys_of("Ctrl +/-") == keys_of("Ctrl++, Ctrl+-") == {"Ctrl++", "Ctrl+-"}
    assert keys_of("Ctrl 0") == {"Ctrl+0"} and keys_of("Shift, Ctrl") == {"Shift", "Ctrl"}


def test_the_keys_shown_nowhere_are_keys_the_code_has_and_the_page_does_not_list():
    sections = page()
    for name, keys in UNLISTED.items():
        a = ACTIONS[name]
        assert keys <= set().union(*(keys_of(k) or set() for k in a.also)), name
        listed = set().union(*(sections[w] for w in sections_of_action(name)))
        assert not keys & listed, (name, keys & listed)
