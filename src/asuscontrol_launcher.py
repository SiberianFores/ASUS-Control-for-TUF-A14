"""Packaging entry point.

PyInstaller runs its entry script as a top level module, so the package relative
imports used by ``asuscontrol/__main__.py`` cannot be used there.  This small
launcher imports the package by name instead.  ``python -m asuscontrol`` keeps
using ``asuscontrol/__main__.py``.
"""

import sys

from asuscontrol.cli import main

if __name__ == "__main__":
    sys.exit(main())
