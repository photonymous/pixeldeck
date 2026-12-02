"""Every action in the specification. Importing this package defines them."""

from . import edit, file, object, slide, draw  # noqa: F401
from .registry import ACTIONS, KEYMAP, Action, action, actions_for, alias, parse_shortcut  # noqa: F401
