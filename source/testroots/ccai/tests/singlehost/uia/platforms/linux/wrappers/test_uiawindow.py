"""
    Display-free tests for :meth:`LinuxWindow.activate` and window keyboard focus:
    activation that no strategy achieved is reported, and an active window
    accepts typed keys (MYT-531).
"""

from unittest.mock import patch

from ccai import testbase

from ccai.uia.exceptions import InteractionError
from ccai.uia.platforms.linux.wrappers.uiawindow import LinuxWindow

from ccai.testshared.fakes.uia.fakeclock import FakeClock
from ccai.testshared.fakes.uia.fakeelements import FakeAccessibilityAgent, FakeNativeNode, FakeWindowManagerAgent


class _RefusingWindowManagerAgent(FakeWindowManagerAgent):
    """
        A window manager agent that cannot find any window to focus.
    """

    def focus_window(self, window_name: str) -> bool:
        self.focused.append(window_name)
        return False


def test_activate_reports_failure_when_nothing_focused_the_window():
    """
        When AT-SPI, the window manager and the application-name fallback all fail
        and the window is not active, ``activate`` raises ``InteractionError``.
    """
    node = FakeNativeNode("Untitled 1 - LibreOffice Calc", "frame")
    wm = _RefusingWindowManagerAgent()
    access = FakeAccessibilityAgent(node)
    window = LinuxWindow(node, access, wm)

    raised = None
    with patch("time.sleep", FakeClock().sleep):
        try:
            window.activate()
        except InteractionError as xcpt:
            raised = xcpt

    testbase.assert_true(raised is not None, "InteractionError raised")
    testbase.assert_equal(wm.focused, ["Untitled 1 - LibreOffice Calc"])

    return


def test_activate_succeeds_through_the_window_manager():
    """
        A window the window manager focuses is activated without error.
    """
    node = FakeNativeNode("Calculator", "frame")
    wm = FakeWindowManagerAgent()
    access = FakeAccessibilityAgent(node)
    window = LinuxWindow(node, access, wm)

    with patch("time.sleep", FakeClock().sleep):
        window.activate()

    testbase.assert_equal(wm.focused, ["Calculator"])

    return


def test_type_keys_into_an_active_window():
    """
        A window takes the focus by activation, so an active window accepts keys
        even though AT-SPI grabFocus is not available for it.
    """
    node = FakeNativeNode("Calculator", "frame", states=["STATE_VISIBLE", "STATE_ACTIVE"])
    wm = FakeWindowManagerAgent()
    access = FakeAccessibilityAgent(node)
    window = LinuxWindow(node, access, wm)

    window.type_keys("%f")

    testbase.assert_equal(wm.sent, [(None, "%f")])

    return


def test_type_keys_into_an_inactive_window_is_refused():
    """
        An inactive window that cannot take the focus does not receive keys.
    """
    node = FakeNativeNode("Calculator", "frame", states=["STATE_VISIBLE"])
    wm = FakeWindowManagerAgent()
    access = FakeAccessibilityAgent(node)
    window = LinuxWindow(node, access, wm)

    raised = None
    try:
        window.type_keys("%f")
    except InteractionError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "InteractionError raised")
    testbase.assert_equal(wm.sent, [])

    return
