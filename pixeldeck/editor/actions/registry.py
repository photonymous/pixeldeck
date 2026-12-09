"""One definition per thing the user can do.

An action carries its label (with the hot letter, written once), its
shortcut, whether it can be used right now (`applies`), whether it is the
current choice (`checked`), whether it is an on/off switch (`toggle`: its
check mark can be flipped with `Space` in a menu; any other action with
`checked` is one choice of several, with a radio ring, which `Space`
picks), what it does (`run`) and its help topic (its name). Bar menus, right-click menus, the title menu and direct keys are all
built from these, so the same action has the same letter everywhere.

`applies` is about the selection: a bar menu draws an action gray when it is
False, and a right-click menu leaves it out.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, FrozenSet, List, Optional, Tuple

from ...pixels.events import Key


def always(ed) -> bool:
    return True


def never(ed) -> bool:
    return False


def todo(ed) -> None:
    """Placeholder for an action not built yet. A test lists every one."""


@dataclass(frozen=True)
class Action:
    name: str
    label: str
    shortcut: str = ""                     # shown in menus
    menu_key: str = ""                     # a shorter way a menu shows the shortcut, where the shortcut
                                           # would make the menu too wide (Shift+C as Sh.+C)
    applies: Callable = always
    checked: Callable = never
    toggle: bool = False                   # an on/off switch: `checked` is whether it is on, `run` flips it
    run: Callable = todo
    sub: Optional[str] = None              # name of the submenu it opens
    bind: bool = True                      # does the shortcut act as a direct key?
    needs: str = ""                        # object property the selection must have
    sample: Optional[Callable] = None      # draws a preview in the menu row
    sample_w: int = 0
    help: str = ""                         # help topic; defaults to the name
    label_for: Optional[Callable] = None   # (ed) -> label, when it depends on the selection
    while_typing: bool = False             # running it does not end the text being typed
    while_sketching: bool = False          # running it does not end the pencil's drawing
    styles_next: bool = False              # with a drawing tool and nothing selected, it sets the
                                           # style of the next object that tool makes
    alias_of: str = ""                     # the action it is another name for (`alias`)
    also: Tuple[str, ...] = ()             # further keys that run it, not shown in menus
    key_needs: str = ""                    # object property its key also needs (a menu still offers it
                                           # without); the menu shows the key only where it acts
    views: bool = False                    # it only changes the view (the zoom): it ends nothing, puts
                                           # nothing down, and is nothing done in the 50% view (`Editor.run`)
    on_pixels: bool = False                # with Select pixels in hand it is about the pixels chosen: it keeps
                                           # the editing in place, and acts on lifted pixels, which every
                                           # other command puts down first (`Editor.run`)
    takes_turns: bool = False              # with a picture drawn in, it leaves the editing in place: always in
                                           # a GIF's frames, in a bitmap while pixels are chosen in it (the
                                           # tools that draw in pictures, undo and redo: `Editor.keeps_drawing`)
    keeps: Optional[Callable] = None       # (ed) -> True when running it now leaves the drawing in place too
    half_view: bool = True                 # False: not for the 50% view, which is for arranging (a tool other
                                           # than Select, what edits in place): its key goes back to 1x first
    cells: Tuple[Tuple[str, str, str], ...] = ()   # a row of targets after its label, each (action, glyph,
                                           # the arrow key that runs it with Shift): the pan row (ui/menu.py)
    beside: str = ""                       # the choice it is listed beside: where that one fits and this one
                                           # does not, a right-click menu shows this one gray instead of leaving
                                           # it out, so the choice is seen whole (Linear beside Nearest)

    def key_fits(self, objs) -> bool:
        """Does its key act on these objects? Only where they have `key_needs`."""
        return not self.key_needs or any(self.key_needs in o.props() for o in objs)

    def shortcut_for(self, objs) -> str:
        """The shortcut a menu shows beside it for these objects."""
        return (self.menu_key or self.shortcut) if self.key_fits(objs) else ""

    def label_now(self, ed) -> str:
        return self.label_for(ed) if self.label_for else self.label

    @property
    def topic(self) -> str:
        return self.help or self.name


ACTIONS: Dict[str, Action] = {}
# The direct keys: (key, modifiers) -> the actions bound to it, in the order
# they were defined. Filled as actions are defined; looked up by `actions_for`.
KEYMAP: Dict[Tuple[str, FrozenSet[str]], List[str]] = {}


def action(name: str, label: str, shortcut: str = "", **kw) -> Action:
    if name in ACTIONS:
        raise ValueError(f"action {name} defined twice")
    a = Action(name, label, shortcut, **kw)
    ACTIONS[name] = a
    if a.bind and a.shortcut and a.sub is None:
        for key in (a.shortcut,) + a.also:
            KEYMAP.setdefault(parse_shortcut(key), []).append(name)
    return a


def alias(name: str, label: str, of: str, shortcut: str = "", **kw) -> Action:
    """The action `of` under another label, for another menu. It does the same
    thing, applies when the original does and shares its help; `shortcut` is
    only shown (the original owns the key)."""
    a = ACTIONS[of]
    kw = {"applies": a.applies, "checked": a.checked, "toggle": a.toggle, "run": a.run, "needs": a.needs,
          "while_typing": a.while_typing, "while_sketching": a.while_sketching,
          "styles_next": a.styles_next, **kw}
    return action(name, label, shortcut, bind=False, help=a.topic, alias_of=of, **kw)


def on_selection(change: Callable, *args, **kw) -> Callable:
    """`run` for an action that changes the selected objects of the current
    slide: `change(slide, selection, ...)` (see edit/ops.py) gives the new slide."""
    def run(ed) -> None:
        s = ed.session
        s.commit_slide(change(s.current, s.selection, *args, **kw))
    return run


# ---------------------------------------------------------------------------
# Shortcuts as keys
# ---------------------------------------------------------------------------
ARROWS = {"→": "Right", "←": "Left", "↑": "Up", "↓": "Down"}


def parse_shortcut(text: str):
    """'Ctrl+S' -> ('s', {'ctrl'}); 'Shift+F5' -> ('F5', {'shift'}); ']' -> (']', set())."""
    if not text:
        return None
    parts = text.split("+") if text not in ("+",) else ["+"]
    if text.endswith("++"):
        parts = text[:-2].split("+") + ["+"]
    *mods, key = parts
    key = ARROWS.get(key, key)
    mods = {m.lower() for m in mods}
    if len(key) == 1 and key.isalpha():
        key = key.lower()
    return key, frozenset(mods)


def actions_for(ev: Key) -> List[str]:
    """The actions bound to this key, in the order they were defined.

    Shift is overlooked where a layout needs it to type the key at all
    (? } { +), and for a letter without Ctrl (S and s both pick the Select
    tool); it counts wherever the shortcut itself names it. A shortcut that
    names Shift comes first (Shift+C crops to the selection), and the
    actions of the key without Shift follow it, for when it is gray."""
    k = ev.key.lower() if len(ev.key) == 1 and ev.key.isalpha() else ev.key
    mods = frozenset(ev.mods)
    names = list(KEYMAP.get((k, mods), ()))
    if "shift" in mods and len(k) == 1:
        rest = mods - {"shift"}
        if not k.isalnum() or (k.isalpha() and "ctrl" not in rest):
            names += sorted(KEYMAP.get((k, rest), ()), key=list(ACTIONS).index)
    return names
