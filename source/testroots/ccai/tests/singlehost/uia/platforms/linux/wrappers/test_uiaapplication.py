"""
    Display-free tests for :class:`LinuxApplication`: the declarative model is
    initialised although ``UIApplication.__init__`` is not in the constructor
    chain (MYT-524), the model resolves windows to their hints through the role
    name and name patterns (MYT-523), and ``launch`` reports that it cannot
    launch instead of doing nothing (MYT-829).
"""

from ccai import testbase

from ccai.uia.model.declarative import WindowHint
from ccai.uia.platforms.linux.wrappers.uiaapplication import LinuxApplication
from ccai.uia.platforms.linux.wrappers.uiawindow import LinuxWindow

from ccai.testshared.fakes.uia.fakeelements import FakeAccessibilityAgent, FakeNativeNode, FakeWindowManagerAgent


class _RoleEnum:
    """
        Behaves like a pyatspi Role value: ``str(ROLE_FRAME) == 'ROLE_FRAME'``.
    """

    def __init__(self, role_name: str):
        self._text = "ROLE_" + role_name.upper().replace(" ", "_")
        return

    def __str__(self) -> str:
        return self._text

    def __eq__(self, other) -> bool:
        return isinstance(other, _RoleEnum) and other._text == self._text

    def __hash__(self) -> int:
        return hash(self._text)


class _PyatspiLikeAgent(FakeAccessibilityAgent):
    """
        An accessibility agent that reports roles as pyatspi Role values.
    """

    def get_role(self, element: FakeNativeNode) -> _RoleEnum:
        rtnval = _RoleEnum(element.role_name)
        return rtnval


class _CalcModel:
    MainWindow = WindowHint(role="frame", name="~LibreOffice Calc")


def test_declarative_model_is_none_before_attach():
    """
        Reading ``declarative_model`` on a fresh application returns None instead
        of raising ``AttributeError``.
    """
    access = FakeAccessibilityAgent()
    wm = FakeWindowManagerAgent()
    app = LinuxApplication(FakeNativeNode("soffice", "application"), access, wm)

    testbase.assert_true(app.declarative_model is None, "no model before attach")

    return


def test_resolve_to_hint_finds_the_window_hint():
    """
        With a model attached, ``resolve_to_hint`` maps a window whose role is a
        pyatspi enum and whose name contains the hint's '~' pattern to its hint.
    """
    window_node = FakeNativeNode("Untitled 1 - LibreOffice Calc", "frame")
    access = _PyatspiLikeAgent(window_node)
    wm = FakeWindowManagerAgent()
    window = LinuxWindow(window_node, access, wm)
    app = LinuxApplication(FakeNativeNode("soffice", "application"), access, wm)

    app.declarative_model = _CalcModel

    testbase.assert_true(app.resolve_to_hint(window) is _CalcModel.MainWindow, "the main window hint is found")

    return


def test_launch_is_not_implemented():
    """
        ``launch`` raises ``NotImplementedError`` with a reason instead of doing nothing.
    """
    access = FakeAccessibilityAgent()
    wm = FakeWindowManagerAgent()
    app = LinuxApplication(FakeNativeNode("soffice", "application"), access, wm)

    raised = None
    try:
        app.launch()
    except NotImplementedError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "NotImplementedError raised")
    testbase.assert_true("launch_or_attach" in str(raised), "the alternative is named")

    return
