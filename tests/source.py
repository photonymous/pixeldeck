"""The program's source, parsed once per run, for the tests that read it
rather than run it (tests/unit/test_structure.py, tests/unit/test_bdf.py)."""

import ast
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "pixeldeck")


def _parse_all():
    out = []
    for folder, _dirs, files in os.walk(PKG):
        for f in sorted(files):
            if f.endswith(".py"):
                path = os.path.join(folder, f)
                rel = os.path.relpath(path, PKG).replace(os.sep, "/")
                with open(path, encoding="utf-8") as fp:
                    out.append((rel, ast.parse(fp.read())))
    return out


_PARSED = {}


def _parsed():
    """Every file parsed, and every node of every file listed, once, the
    first time a test needs them (not when a test file is collected, so a
    run that leaves these tests out does not pay for it)."""
    if not _PARSED:
        _PARSED["sources"] = _parse_all()
        _PARSED["nodes"] = {rel: list(ast.walk(tree)) for rel, tree in _PARSED["sources"]}
    return _PARSED


def sources():
    """(path in pixeldeck/, its parsed tree) of every file."""
    return iter(_parsed()["sources"])


def nodes(rel):
    """Every node of the file at `rel`, as ast.walk lists them."""
    return _parsed()["nodes"][rel]


def every_node(outside=()):
    """(path in pixeldeck/, node) for every node of every file whose path
    starts with none of the paths in `outside`."""
    for rel, _tree in sources():
        if not rel.startswith(tuple(outside)):
            for node in nodes(rel):
                yield rel, node
