"""The object kinds. Importing this package registers all of them."""

from .base import KINDS, Obj, half_raster_of, raster_of  # noqa: F401
from .gif import Gif  # noqa: F401
from .ellipse import Ellipse  # noqa: F401
from .line import Line  # noqa: F401
from .bitmap import Bitmap, from_asset, new_sketch  # noqa: F401
from .polygon import Polygon  # noqa: F401
from .rect import Rect  # noqa: F401
from .text import Text  # noqa: F401
from .group import Group  # noqa: F401
from .photo import Photo  # noqa: F401
from .frame import GifFrame  # noqa: F401
from .qr import QrCode  # noqa: F401
