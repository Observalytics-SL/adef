"""Deprecated alias: `python -m aaif` runs `python -m adef`."""
import sys

from adef.__main__ import main

print("note: 'python -m aaif' is deprecated, use 'python -m adef'", file=sys.stderr)
main()
