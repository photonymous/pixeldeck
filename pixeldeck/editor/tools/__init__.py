"""The tools, in the order of the Tools menu. Each declares its name, label,
shortcut, pointer, mouse handling, marks, hint line and status readout; its
action, its Tools menu entry, its place on the title menu and its direct key
are made from that, so a new tool is one module and one entry here."""

from .fill import FillTool
from .marquee import MarqueeTool
from .pencil import PencilTool
from .polygon import PolygonTool
from .select import SelectTool
from .shapes import CircleTool, LineTool, RectTool
from .text import TextTool

TOOLS = (SelectTool, MarqueeTool, LineTool, RectTool, CircleTool, PolygonTool, PencilTool, FillTool,
         TextTool)
