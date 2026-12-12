"""Search inside help: the index and how it ranks what it finds.

Every help topic is one entry, under every name it goes by: its own name,
the labels of the commands it explains (an alias, like Paste here or a
slide list's Add, leads to the same topic, so it is listed once), its
title, and the everyday words a person might use instead (`also:` in the
help file: "eraser" for the Pencil). An entry for a command carries its
shortcut and its menu route, in words (Tools > Floodfill).

A name or an everyday word that matches ranks ahead of a word buried in a
topic's text. An empty query lists every topic, to browse.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from ..ui.widgets import parse_hot
from . import menus
from .actions import ACTIONS


@dataclass
class Entry:
    topic: str
    name: str                    # as it is listed
    action: Optional[str]        # the command it is about, if it is one
    names: List[str]             # every name it goes by, lowercase
    also: List[str]              # everyday words for it, lowercase
    route: str                   # "Tools > Floodfill": where it is in the menu bar, or ""
    shortcut: str
    text: str                    # its help, lowercase


def plain(label: str) -> str:
    """A menu label as a name: no hot letter, no '...'."""
    return parse_hot(label)[0].rstrip(".").strip()


def route(name: str) -> str:
    """Where an action is in the menu bar, in words: "Object > Image >
    Add frame" (the shortest way, if there are several), or ""."""
    r = menus.menu_route(name)
    return "" if r is None else " > ".join([r[0]] + [plain(ACTIONS[n].label) for n in r[1:]])


def build(topics: Dict[str, dict]) -> List[Entry]:
    """One entry per help topic."""
    commands: Dict[str, List[str]] = {}
    for n, a in ACTIONS.items():
        commands.setdefault(a.topic, []).append(n)
    out = []
    for key, t in topics.items():
        acts = commands.get(key, [])
        # The command the topic is named after, else one with a place in the
        # menu bar, else any.
        main = key if key in acts else next((n for n in acts if route(n)), acts[0] if acts else None)
        if t.get("name"):
            name = t["name"]
        elif main is not None:
            name = plain(ACTIONS[main].label)
        elif t["title"]:
            name = t["title"].capitalize()
        else:
            name = key
        names = {name.lower()} | {plain(ACTIONS[n].label).lower() for n in acts}
        if t["title"]:
            names.add(t["title"].lower())
        out.append(Entry(key, name, main, sorted(names), [w.lower() for w in t.get("also") or []],
                         route(main) if main else "", ACTIONS[main].shortcut if main else "",
                         t["text"].lower()))
    # Two entries listed under one name (Color... is in several menus) are
    # told apart by the menu each is in.
    seen: Dict[str, int] = {}
    for e in out:
        seen[e.name] = seen.get(e.name, 0) + 1
    for e in out:
        if seen[e.name] > 1 and e.route:
            e.name = " > ".join(e.route.split(" > ")[-2:])
    return out


def words(text: str) -> List[str]:
    return re.findall(r"[a-z0-9+]+", text.lower())


def _word_match(token: str, text: str) -> bool:
    """Is `token` the start of a word of `text`?"""
    return any(w.startswith(token) for w in words(text))


# What a match is worth. The whole query against a name or an everyday word
# (the same, its start, a word in it) ranks ahead of the query's words found
# one by one, each by where it is found. A name that starts with the query
# ranks ahead of an everyday word that equals the query: "keyboard" finds
# Keyboard shortcuts first, and Shortcut keys after it.
PHRASE_IN_NAME = (1000, 800, 600)
PHRASE_IN_ALSO = (750, 700, 500)
WORD_IN_NAME, WORD_IN_ALSO, WORD_IN_ROUTE, WORD_IN_TEXT = 60, 50, 30, 5


def _phrase(phrase: str, names: List[str], worth) -> int:
    """The best of `worth` (the same, its start, a word in it) that the
    phrase earns against these names."""
    same, start, inside = worth
    best = 0
    for n in names:
        if n == phrase:
            best = max(best, same)
        elif n.startswith(phrase):
            best = max(best, start)
        elif f" {phrase}" in f" {n}":
            best = max(best, inside)
    return best


def score(e: Entry, query: str) -> int:
    """How well an entry answers the query; 0 is not at all."""
    phrase = " ".join(words(query))
    tokens = phrase.split()
    if not tokens:
        return 1
    best = max(_phrase(phrase, e.names, PHRASE_IN_NAME), _phrase(phrase, e.also, PHRASE_IN_ALSO))
    total = 0
    for tok in tokens:
        if any(_word_match(tok, n) for n in e.names):
            total += WORD_IN_NAME
        elif any(_word_match(tok, a) for a in e.also):
            total += WORD_IN_ALSO
        elif _word_match(tok, e.route):
            total += WORD_IN_ROUTE
        elif _word_match(tok, e.text):
            total += WORD_IN_TEXT
        else:
            return best          # every word must be found somewhere, unless the phrase was
    return max(best, total)


def by_name(e: Entry) -> str:
    return e.name.lower()


def search(entries: List[Entry], query: str, order: Callable[[Entry], object] = by_name) -> List[Entry]:
    """The entries that match, best first. Entries that score the same are
    listed in `order`, by name unless another order is given. With no
    query, every entry is listed in that order."""
    if not words(query):
        return sorted(entries, key=order)
    scored = [(score(e, query), e) for e in entries]
    return [e for s, e in sorted((p for p in scored if p[0] > 0), key=lambda p: (-p[0], order(p[1])))]
