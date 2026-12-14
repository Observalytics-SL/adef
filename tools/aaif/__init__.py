"""Deprecated alias of the `adef` package (SPECIFICATION §AB). Removed in 4.0."""
import sys
import warnings

from adef import *  # noqa: F401,F403
from adef import info, load, loads, validate  # noqa: F401
from adef import converters

warnings.warn("the 'aaif' package is now called 'adef'; 'aaif' will be removed in 4.0",
              DeprecationWarning, stacklevel=2)

sys.modules[__name__ + ".converters"] = converters
