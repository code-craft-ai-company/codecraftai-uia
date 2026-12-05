"""
    .. module:: test_automation_find_window
        :synopsis: Tests for LinuxAutomation.find_window over fake AT-SPI desktops: a defunct application or an
                   unnamed window is skipped and the search continues (MYT-654), and dialogs are found as well as
                   frames.
"""

from ccai import testbase

from ccai.uia.platforms.linux.automation import LinuxAutomation

from ccai.testshared.fakes.uia.fakeelements import FakeAccessibilityAgent


class _DefunctApplication:
    """
        An application that exited while the desktop was walked: AT-SPI raises for its children.
    """

    @property
    def childCount(self) -> int:  # noqa: N802 - mirrors AT-SPI
        raise RuntimeError("The application no longer exists")


class _Node:
    """
        The slice of a pyatspi Accessible that find_window reads.
    """

    def __init__(self, name, role_name: str, children: tuple = ()):
        self.name = name
        self._role_name = role_name
        self._children = list(children)
        return

    @property
    def childCount(self) -> int:  # noqa: N802 - mirrors AT-SPI
        return len(self._children)

    def getChildAtIndex(self, index: int):  # noqa: N802 - mirrors AT-SPI
        return self._children[index]

    def getRoleName(self) -> str:  # noqa: N802 - mirrors AT-SPI
        return self._role_name


def _automation_over(desktop: _Node) -> LinuxAutomation:
    """
        Builds a LinuxAutomation whose accessibility agent's root is ``desktop``, without platform detection.
    """
    access = FakeAccessibilityAgent()
    access.get_root = lambda: desktop
    automation = LinuxAutomation.__new__(LinuxAutomation)
    automation._access_agent = access
    automation._wm_agent = None
    automation._shut_down = False
    return automation


def test_find_window_skips_a_defunct_application():
    """
        An application that raises while it is enumerated is skipped; the target
        window of a later application is still found.
    """
    target = _Node("Untitled 1 - LibreOffice Calc", "frame")
    desktop = _Node("desktop", "desktop", (_DefunctApplication(), _Node("soffice", "application", (target,))))

    found = _automation_over(desktop).find_window("Calc")

    testbase.assert_true(found is not None, "the window was found")
    testbase.assert_true(found.native_obj is target, "the target window was found")

    return


def test_find_window_skips_an_unnamed_frame():
    """
        A frame whose name is None does not end the search.
    """
    target = _Node("Untitled 1 - LibreOffice Calc", "frame")
    desktop = _Node("desktop", "desktop", (_Node("app", "application", (_Node(None, "frame"),)),
                                           _Node("soffice", "application", (target,))))

    found = _automation_over(desktop).find_window("Calc")

    testbase.assert_true(found is not None and found.native_obj is target, "the target window was found")

    return


def test_find_window_finds_dialogs():
    """
        Dialog windows are found as well as frames.
    """
    target = _Node("Save Document?", "dialog")
    desktop = _Node("desktop", "desktop", (_Node("soffice", "application", (target,)),))

    found = _automation_over(desktop).find_window("Save Document")

    testbase.assert_true(found is not None and found.native_obj is target, "the dialog was found")

    return
