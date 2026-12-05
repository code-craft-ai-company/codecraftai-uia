"""
    Display-free tests for the macOS control wrappers: the members that were
    empty placeholders raise ``NotImplementedError`` with a reason instead of
    reporting success (MYT-829).  Runs on any host; ``AppKit`` is a stand-in off
    macOS.
"""

from ccai import testbase

from ccai.testshared.fakes.uia.fakeappkit import import_macos_module


controlsmodule = import_macos_module("ccai.uia.platforms.macos.wrappers.controls")


class _Controller:
    """
        Stands in for MacOSAutomation; the wrappers only hold it through a weak reference.
    """
    pass


def _assert_not_implemented(action, label: str) -> None:
    """
        Asserts that ``action`` raises ``NotImplementedError`` with a message.
    """
    raised = None
    try:
        action()
    except NotImplementedError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "{} raises NotImplementedError".format(label))
    testbase.assert_true(len(str(raised)) > 0, "{} gives a reason".format(label))
    return


def test_menu_placeholders_are_not_implemented():
    """
        ``MacUIMenu.is_open`` and ``MacUIMenu.close`` no longer answer True / do
        nothing.
    """
    controller = _Controller()
    menu = controlsmodule.MacUIMenu(controller, object())

    _assert_not_implemented(lambda: menu.is_open, "MacUIMenu.is_open")
    _assert_not_implemented(menu.close, "MacUIMenu.close")

    return


def test_list_scroll_to_item_is_not_implemented():
    """
        ``MacUIList.scroll_to_item`` no longer returns as if it had scrolled.
    """
    controller = _Controller()
    item_list = controlsmodule.MacUIList(controller, object())

    _assert_not_implemented(lambda: item_list.scroll_to_item(3), "MacUIList.scroll_to_item")

    return
