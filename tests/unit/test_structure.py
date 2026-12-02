"""Structure rules (PLAN.md, 3.3 and 4.6), checked by reading the source."""

import ast
import os
import sys

import pytest

from ..source import nodes, sources

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKG = os.path.join(ROOT, "pixeldeck")

# package -> packages it may import (PLAN.md, 3.3). Imports go downward only.
ALLOWED = {
    "pixels": set(),
    "doc": {"pixels"},
    "ui": {"pixels"},
    "edit": {"doc", "pixels"},
    "present": {"doc", "pixels"},
    "editor": {"ui", "edit", "doc", "pixels"},
    "app": {"editor", "present", "ui", "edit", "doc", "pixels"},
    "platform": {"pixels"},
}

# Rules about the code, not about what the program does: they run before a
# commit, not after every change.
pytestmark = pytest.mark.commit

_IMPORTS = {}


def imports(rel, tree):
    """Module names imported by one file (worked out once per file)."""
    if rel not in _IMPORTS:
        _IMPORTS[rel] = _imports(rel, tree)
    return _IMPORTS[rel]


def _imports(rel, tree):
    pkg_parts = ["pixeldeck"] + rel.split("/")[:-1]
    out = []
    for node in nodes(rel):
        if isinstance(node, ast.Import):
            out += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg_parts[:len(pkg_parts) - node.level + 1]
                out.append(".".join(base + ([node.module] if node.module else [])))
            else:
                out.append(node.module or "")
    return out


def test_imports_go_downward_only():
    bad = []
    for rel, tree in sources():
        layer = rel.split("/")[0] if "/" in rel else None
        if layer not in ALLOWED:
            continue
        for mod in imports(rel, tree):
            parts = mod.split(".")
            if parts[0] == "pixeldeck" and len(parts) > 1:
                other = parts[1]
                if other != layer and other in ALLOWED and other not in ALLOWED[layer]:
                    bad.append(f"{rel} imports {mod}")
    assert not bad, bad


def test_only_the_tk_backend_imports_tkinter():
    users = [rel for rel, tree in sources()
             if any(m.split(".")[0] == "tkinter" for m in imports(rel, tree))]
    assert users == ["platform/tk_backend.py"] or users == [], users


def test_what_differs_between_the_systems_is_in_one_module_each():
    """Windows is reached through ctypes in `platform/windows.py` and
    nowhere else; the desktop's own programs are started from
    `platform/linux.py` and nowhere else. Only the platform package knows
    of either module, and `tk_backend` is where one of them is picked.
    (`installer.py` is apart: it stands alone, imports nothing of the
    program's, and runs before the program is installed.)"""
    uses = {name: sorted(rel for rel, tree in sources()
                         if rel != "installer.py" and any(m.split(".")[0] == name for m in imports(rel, tree)))
            for name in ("ctypes", "subprocess")}
    assert uses == {"ctypes": ["platform/windows.py"], "subprocess": ["platform/linux.py"]}, uses
    for module in ("pixeldeck.platform.windows", "pixeldeck.platform.linux"):
        users = sorted(rel for rel, tree in sources()
                       if any(m == module or m.startswith(module + ".") for m in imports(rel, tree))
                       or (rel.startswith("platform/") and module.rsplit(".", 1)[1] in from_names(rel)))
        assert users and all(rel.startswith("platform/") or rel == "__main__.py" for rel in users), (module, users)


def from_names(rel):
    """The names a file takes with `from . import a, b`."""
    return [a.name for node in nodes(rel) if isinstance(node, ast.ImportFrom) and node.level and not node.module
            for a in node.names]


def test_the_installer_imports_nothing_of_the_program():
    """It runs from the unpacked release before anything is installed, and
    an uninstall runs it from a copy outside the folder it removes."""
    assert not [m for m in imports("installer.py", dict(sources())["installer.py"])
                if m.startswith("pixeldeck") or m.startswith(".")]


def test_the_program_imports_nothing_outside_the_standard_library():
    stdlib = set(sys.stdlib_module_names)
    bad = []
    for rel, tree in sources():
        for mod in imports(rel, tree):
            top = mod.split(".")[0]
            if top and top != "pixeldeck" and top not in stdlib:
                bad.append(f"{rel}: {mod}")
    assert not bad, bad


def test_only_the_jpeg_reader_asks_for_an_optional_package_and_only_for_pillow():
    """Pillow is the one package outside the standard library the program
    can use. It is optional, so it is asked for by name when a JPEG is read
    (importlib.import_module), which the test above does not see. Nothing
    else may do that."""
    asks = {}
    for rel, tree in sources():
        for node in nodes(rel):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "import_module":
                asks.setdefault(rel, []).extend(a.value for a in node.args if isinstance(a, ast.Constant))
    assert asks == {"pixels/jpeg.py": ["PIL.Image", "PIL.ImageOps"]}, asks


def test_the_headless_program_never_imports_tkinter():
    import subprocess
    code = ("import sys; from pixeldeck.app.app import App; from pixeldeck.platform.headless import Headless;"
            "App(Headless()).frame(); print('tkinter' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.stdout.strip() == "False", out.stderr



def test_nothing_outside_the_object_kinds_asks_an_object_for_its_kind():
    """Objects answer for themselves (props, animates, members, defaults...);
    comparing KIND elsewhere breaks as soon as a kind is added or contains
    another."""
    bad = []
    for rel, tree in sources():
        if rel.startswith("doc/objects/"):
            continue
        for node in nodes(rel):
            if isinstance(node, ast.Compare):
                for side in [node.left] + node.comparators:
                    if isinstance(side, ast.Attribute) and side.attr == "KIND":
                        bad.append(f"{rel}:{node.lineno}")
    assert not bad, bad


# Asking a value whether it has an attribute, where it could declare one.
# These ask something other than an object of the program: a library.
PROBES_ALLOWED = {
    "pixels/jpeg.py",          # Pillow's resampling filters moved in version 9.1
    "pixels/patterns.py",      # `as_paint`: a paint, or a bare color to make one of
}
OBJECT_KINDS = {"Obj", "Line", "Rect", "Ellipse", "Polygon", "BoxShape", "Text", "Bitmap", "Gif", "GifFrame",
                "Group", "Photo"}


def test_nothing_probes_an_object_or_asks_its_class():
    """An object (or a background, a box, a part) declares what it has, with
    a default on its base class; nothing asks `hasattr` or `getattr` with a
    name, and nothing outside the object kinds asks `isinstance` of one."""
    bad = []
    for rel, tree in sources():
        for node in nodes(rel):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            name, args = node.func.id, node.args
            if rel not in PROBES_ALLOWED and (
                    name == "hasattr" or
                    (name == "getattr" and len(args) >= 2 and isinstance(args[1], ast.Constant))):
                bad.append(f"{rel}:{node.lineno} {name}")
            if name == "isinstance" and not rel.startswith("doc/objects/") and len(args) == 2:
                kinds = args[1].elts if isinstance(args[1], ast.Tuple) else [args[1]]
                if any(isinstance(k, ast.Name) and k.id in OBJECT_KINDS for k in kinds):
                    bad.append(f"{rel}:{node.lineno} isinstance")
    assert not bad, bad


def test_the_storage_of_surfaces_and_drawings_is_private_to_pixels():
    """A surface's bytes (`.buf`) and a drawing's recorded steps (`.ops`)
    are read and written in pixels/ only (PLAN.md, 3.6); everyone else asks
    them to copy, read or answer."""
    bad = []
    for rel, tree in sources():
        if rel.startswith("pixels/"):
            continue
        for node in nodes(rel):
            if isinstance(node, ast.Attribute) and node.attr in ("buf", "ops"):
                bad.append(f"{rel}:{node.lineno} .{node.attr}")
    assert not bad, bad


def test_only_the_session_assigns_its_deck():
    """`session.deck` is the deck as kept; changes reach it through
    `Session.commit` only. (The player holds a deck of its own.)"""
    bad = []
    for rel, tree in sources():
        if rel in ("edit/session.py", "present/player.py"):
            continue
        for node in nodes(rel):
            targets = node.targets if isinstance(node, ast.Assign) else \
                [node.target] if isinstance(node, (ast.AugAssign, ast.AnnAssign)) else []
            for t in targets:
                for part in ast.walk(t):
                    if isinstance(part, ast.Attribute) and part.attr == "deck":
                        bad.append(f"{rel}:{node.lineno}")
    assert not bad, bad


# Where an import inside a function is meant: the program starts without
# loading a window library it may not need, and the color-picker helper
# runs under another Python with bindings this one may not have.
# installer.py stands alone (it runs before anything is installed), and
# reaches the Windows registry, which exists only there.
LOCAL_IMPORTS_ALLOWED = {"__main__.py", "installer.py"}


def test_imports_are_at_the_top_of_the_module():
    """An import tucked inside a function usually hides a cycle, which means
    something is in the wrong module. Fix that; do not add to the list."""
    bad = []
    for rel, tree in sources():
        if rel in LOCAL_IMPORTS_ALLOWED:
            continue
        top = {id(n) for n in tree.body}
        bad += [f"{rel}:{n.lineno}" for n in nodes(rel)
                if isinstance(n, (ast.Import, ast.ImportFrom)) and id(n) not in top]
    assert not bad, bad


def test_every_layer_keeps_the_frame_clock():
    """The app calls `tick(now)` on every open layer each frame; a layer
    whose own `tick` takes something else would crash the frame loop."""
    import importlib
    import inspect
    import pkgutil
    import pixeldeck
    from pixeldeck.ui.layers import Layer
    for m in pkgutil.walk_packages(pixeldeck.__path__, "pixeldeck."):
        importlib.import_module(m.name)
    seen, todo = set(), [Layer]
    while todo:
        cls = todo.pop()
        for sub in cls.__subclasses__():
            if sub not in seen:
                seen.add(sub)
                todo.append(sub)
    assert len(seen) > 10
    for cls in seen:
        params = list(inspect.signature(cls.tick).parameters)
        assert params[:2] == ["self", "now"], (cls.__name__, params)


def _theme_roles():
    from pixeldeck.ui import theme
    return set(theme.PALETTES[theme.DEFAULT_MODE])


def _role_reads(node, roles, skip=frozenset()):
    """Lines where `T.ROLE` is read anywhere under `node`, except in the
    nodes whose ids are in `skip`."""
    return [n.lineno for n in ast.walk(node)
            if id(n) not in skip and isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
            and n.value.id == "T" and n.attr in roles]


def _read_when_defined(body, roles):
    """Lines where a role is read when the statements in `body` run: at
    import for a module, when a class is made for a class body. A function's
    own body runs later, but its default arguments are worked out now."""
    out = []
    for stmt in body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = stmt.args
            for part in list(a.defaults) + [d for d in a.kw_defaults if d is not None] + stmt.decorator_list:
                out += _role_reads(part, roles)
        elif isinstance(stmt, ast.ClassDef):
            for part in stmt.bases + stmt.keywords + stmt.decorator_list:
                out += _role_reads(part, roles)
            out += _read_when_defined(stmt.body, roles)
        else:
            # A lambda's body runs later too (its defaults do not).
            later = {id(m) for n in ast.walk(stmt) if isinstance(n, ast.Lambda) for m in ast.walk(n.body)}
            out += _role_reads(stmt, roles, later)
    return out


def test_no_color_role_is_read_from_the_theme_at_import():
    """The theme's colors change with the mode (theme.use), so a role read
    when a module is imported or a class made, or kept as a default
    argument, would keep the color of whichever mode was in force then. A
    role is looked up when something is drawn: `color=None`, then
    `T.TEXT if color is None else color`."""
    roles = _theme_roles()
    bad = []
    for rel, tree in sources():
        if rel == "ui/theme.py":
            continue
        bad += [f"{rel}:{line}" for line in _read_when_defined(tree.body, roles)]
    assert not bad, bad
