"""
    .. module:: fakeappkit
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Imports the macOS wrapper modules on any host, for display-free tests of their Python.

    The macOS wrapper package imports ``AppKit`` at module level.  On hosts without
    PyObjC the import is served by a stand-in for the duration of the import only:
    the stand-in is withdrawn from ``sys.modules`` afterwards, so no other code
    finds a fake ``AppKit``.  On macOS the real modules are imported unchanged.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


import importlib
import sys

from types import ModuleType
from unittest.mock import MagicMock


def import_macos_module(module_name: str) -> ModuleType:
    """
        Imports a module of the macOS wrapper package.

        :param module_name: The dotted module name, e.g. ``ccai.uia.platforms.macos.wrappers.uiaaccessibility``.

        :returns: The imported module.
    """
    staged = sys.platform != "darwin" and "AppKit" not in sys.modules
    if staged:
        sys.modules["AppKit"] = MagicMock(name="AppKit")
    try:
        rtnval = importlib.import_module(module_name)
    finally:
        # Only the stand-in is withdrawn; the modules imported with it stay cached, so the shared base classes
        # (ccai.uia.platforms.base) are never imported twice.
        if staged:
            del sys.modules["AppKit"]
    return rtnval
