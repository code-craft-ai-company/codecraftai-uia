"""
    Display-free tests for :class:`LinuxElement`: weak agent references, keyboard
    delegation to the window-manager agent, search over a fake accessibility tree,
    the click fallback chain and value writes.  No AT-SPI or X11 is involved; the
    agents are the recording fakes from :mod:`ccai.testshared.fakes.uia.fakeelements`,
    or, for value writes, :class:`PyAtspiAccessibilityAgent` over the pyatspi
    stand-ins from :mod:`ccai.testshared.fakes.uia.fakepyatspi`.
"""

import gc
import types

from ccai import testbase

from ccai.uia.exceptions import InteractionError, PlatformNotSupportedError
from ccai.uia.platforms.linux.wrappers.uiaelement import LinuxElement
from ccai.uia.platforms.linux.wrappers.uiawindow import LinuxWindow

from ccai.testshared.fakes.uia.fakeelements import FakeAccessibilityAgent, FakeNativeNode, FakeWindowManagerAgent
from ccai.testshared.fakes.uia.fakepyatspi import FakeAccessible, FakeValueInterface, create_pyatspi_agent
from ccai.testshared.fakes.uia.fakexlib import FakeXlibEnvironment


# An element that already holds the keyboard focus; type_keys() refuses to type into an element that neither
# takes the focus nor has it.
FOCUSED_STATES = ["visible", "enabled", "focused"]


def _build_window() -> FakeNativeNode:
    """
        A frame with a panel holding three buttons and a text display.
    """
    window = FakeNativeNode("Calculator", "frame")
    panel = window.add_child("", "panel")
    panel.add_child("OK", "push button", coordinates=(10, 20, 30, 40))
    panel.add_child("Cancel", "push button")
    panel.add_child("Calculate", "push button")
    panel.add_child("Display", "text", text="36")
    return window


def test_agents_are_held_weakly():
    """
        The element does not keep its agents alive; once they are collected the
        agent properties read as ``None``.
    """
    access = FakeAccessibilityAgent()
    wm = FakeWindowManagerAgent()
    element = LinuxElement(FakeNativeNode("x", "panel"), access, wm)

    testbase.assert_true(element.access_agent is access, "access agent resolves while alive")
    testbase.assert_true(element.wm_agent is wm, "wm agent resolves while alive")

    del access
    del wm
    gc.collect()

    testbase.assert_true(element.access_agent is None, "access agent released")
    testbase.assert_true(element.wm_agent is None, "wm agent released")

    return


def test_window_manager_agent_is_optional():
    """
        An element built without a window-manager agent reports ``None`` for it.
    """
    access = FakeAccessibilityAgent()
    element = LinuxElement(FakeNativeNode("x", "panel"), access, None)

    testbase.assert_true(element.wm_agent is None, "no wm agent")

    return


def test_agents_must_be_weak_referenceable():
    """
        Agents are held through ``weakref.ref``, so a ``types.SimpleNamespace`` fake
        is rejected at construction; test doubles for agents must be real classes.
    """
    raised = None
    try:
        LinuxElement(FakeNativeNode("x", "panel"), types.SimpleNamespace(), None)
    except TypeError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "TypeError for a SimpleNamespace agent")

    return


def test_type_keys_requires_a_window_manager_agent():
    """
        Without a window-manager agent keyboard input is unsupported.
    """
    access = FakeAccessibilityAgent()
    element = LinuxElement(FakeNativeNode("x", "text"), access, None)

    raised = None
    try:
        element.type_keys("12")
    except PlatformNotSupportedError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "PlatformNotSupportedError raised")

    return


def test_type_keys_delegates_to_the_window_manager_agent():
    """
        Keys are sent through the window-manager agent's ``send_keys``.
    """
    access = FakeAccessibilityAgent()
    wm = FakeWindowManagerAgent()
    element = LinuxElement(FakeNativeNode("x", "text", states=FOCUSED_STATES), access, wm)

    element.type_keys("12*3=")

    testbase.assert_equal(wm.sent, [(None, "12*3=")])

    return


def test_type_keys_wraps_agent_failures():
    """
        A failure inside the agent is reported as ``InteractionError`` carrying the
        original message.
    """
    access = FakeAccessibilityAgent()
    wm = FakeWindowManagerAgent(failure=RuntimeError("no keyboard"))
    element = LinuxElement(FakeNativeNode("x", "text", states=FOCUSED_STATES), access, wm)

    raised = None
    try:
        element.type_keys("1")
    except InteractionError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "InteractionError raised")
    testbase.assert_true("no keyboard" in str(raised), "cause carried in the message")

    return


def test_name_text_and_role_come_from_the_access_agent():
    """
        The element's identity properties are read through the accessibility agent.
    """
    node = FakeNativeNode("Display", "text", text="36", states=["visible"])
    access = FakeAccessibilityAgent()
    element = LinuxElement(node, access, None)

    testbase.assert_equal(element.name, "Display")
    testbase.assert_equal(element.text, "36")
    testbase.assert_equal(element.role_name, "text")
    testbase.assert_true(element.is_visible, "visible state")
    testbase.assert_false(element.is_enabled, "no enabled state")

    return


def test_find_element_matches_name_grammar():
    """
        ``find_element`` honours ``~substring``, ``prefix*`` and ``*suffix`` names
        as well as exact names and roles, and returns ``None`` for no match.
    """
    access = FakeAccessibilityAgent()
    window = LinuxElement(_build_window(), access, None)

    testbase.assert_equal(window.find_element(name="~anc").name, "Cancel")
    testbase.assert_equal(window.find_element(name="Calc*").name, "Calculate")
    testbase.assert_equal(window.find_element(name="*OK").name, "OK")
    testbase.assert_equal(window.find_element(role="text").name, "Display")
    testbase.assert_equal(window.find_element(name="OK", role="push button").name, "OK")
    testbase.assert_true(window.find_element(name="OK", role="text") is None, "name and role must both match")
    testbase.assert_true(window.find_element(name="Nope") is None, "no match")

    return


def test_find_elements_recursive_and_shallow():
    """
        ``find_elements`` searches the whole subtree by default and only direct
        children when ``recursive`` is false.
    """
    access = FakeAccessibilityAgent()
    window = LinuxElement(_build_window(), access, None)

    deep = window.find_elements(role="push button")
    shallow = window.find_elements(role="push button", recursive=False)
    panels = window.find_elements(role="panel", recursive=False)

    testbase.assert_equal([button.name for button in deep], ["OK", "Cancel", "Calculate"])
    testbase.assert_equal(shallow, [])
    testbase.assert_equal(len(panels), 1)

    return


def test_click_uses_the_accessibility_action_first():
    """
        When the accessibility action succeeds the window manager is not involved.
    """
    access = FakeAccessibilityAgent()
    wm = FakeWindowManagerAgent()
    window = LinuxElement(_build_window(), access, wm)
    button = window.find_element(name="OK")

    button.click()

    testbase.assert_equal(len(access.actions), 1)
    testbase.assert_equal(access.actions[0][1], 0)
    testbase.assert_equal(wm.clicks, [])

    return


def test_click_falls_back_to_the_window_manager_at_the_centre():
    """
        When the accessibility action fails the element's centre is clicked through
        the window-manager agent.
    """
    access = FakeAccessibilityAgent()
    access.action_result = False
    wm = FakeWindowManagerAgent()
    window = LinuxElement(_build_window(), access, wm)
    button = window.find_element(name="OK")

    button.click()

    testbase.assert_equal(wm.clicks, [(25, 40)])

    return


def test_click_raises_when_no_action_and_no_coordinates():
    """
        With no working action and no coordinates to fall back on, the click is an
        ``InteractionError``.
    """
    access = FakeAccessibilityAgent()
    access.action_result = False
    wm = FakeWindowManagerAgent()
    window = LinuxElement(_build_window(), access, wm)
    button = window.find_element(name="Cancel")

    raised = None
    try:
        button.click()
    except InteractionError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "InteractionError raised")

    return


def test_set_value_writes_through_the_accessibility_agent():
    """
        ``set_value`` writes the element's Value interface through the
        accessibility agent.
    """
    agent = create_pyatspi_agent()
    value_iface = FakeValueInterface()
    element = LinuxElement(FakeAccessible("Zoom", "slider", value_iface=value_iface), agent, None)

    element.set_value(125)

    testbase.assert_equal(value_iface.currentValue, 125.0)

    return


def test_set_value_raises_when_the_value_interface_is_missing():
    """
        An element without the Value interface raises the agent's
        ``InteractionError`` (naming the element and value, chained to the original
        error) instead of printing the failure and returning.
    """
    agent = create_pyatspi_agent()
    element = LinuxElement(FakeAccessible("Title", "label"), agent, None)

    raised = None
    try:
        element.set_value(3.5)
    except InteractionError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "InteractionError raised")
    message = str(raised)
    testbase.assert_true("Title" in message, "element name in the message")
    testbase.assert_true("label" in message, "element role in the message")
    testbase.assert_true("3.5" in message, "value in the message")
    testbase.assert_true(isinstance(raised.__cause__, NotImplementedError), "original error chained")

    return


def test_set_value_raises_when_the_assignment_fails():
    """
        A Value interface that rejects the assignment surfaces as an
        ``InteractionError`` chained to the original failure.
    """
    agent = create_pyatspi_agent()
    failure = RuntimeError("value is read-only")
    value_iface = FakeValueInterface(failure=failure)
    element = LinuxElement(FakeAccessible("Progress", "progress bar", value_iface=value_iface), agent, None)

    raised = None
    try:
        element.set_value(50)
    except InteractionError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "InteractionError raised")
    testbase.assert_true(raised.__cause__ is failure, "original error chained")

    return


class _FocusComponent:
    """
        The AT-SPI Component interface reduced to ``grabFocus``.
    """

    def __init__(self, result: bool):
        self.result = result
        return

    def grabFocus(self) -> bool:  # noqa: N802 - mirrors AT-SPI
        return self.result


class _FocusableNode(FakeNativeNode):
    """
        A native node whose Component interface answers ``grabFocus`` with ``focus_result``.
    """

    def __init__(self, name: str, role_name: str, focus_result: bool = True, **kwargs):
        super().__init__(name, role_name, **kwargs)
        self.focus_result = focus_result
        return

    def queryComponent(self) -> _FocusComponent:  # noqa: N802 - mirrors AT-SPI
        rtnval = _FocusComponent(self.focus_result)
        return rtnval


def test_type_keys_refuses_to_type_when_focus_fails():
    """
        When the element neither takes the focus nor has it, ``type_keys`` raises
        ``InteractionError`` and sends nothing, so keys never land in another
        window (MYT-531).
    """
    wm = FakeWindowManagerAgent()
    access = FakeAccessibilityAgent()
    element = LinuxElement(_FocusableNode("field", "text", focus_result=False), access, wm)

    raised = None
    try:
        element.type_keys("secret")
    except InteractionError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "InteractionError raised")
    testbase.assert_equal(wm.sent, [])

    return


def test_type_keys_types_when_the_element_takes_the_focus():
    """
        An element whose ``grabFocus`` succeeds is typed into.
    """
    wm = FakeWindowManagerAgent()
    access = FakeAccessibilityAgent()
    element = LinuxElement(_FocusableNode("field", "text", focus_result=True), access, wm)

    element.type_keys("abc")

    testbase.assert_equal(wm.sent, [(None, "abc")])

    return


def test_type_keys_without_required_focus_types_into_the_focused_widget():
    """
        ``require_focus=False`` sends the keys to whatever has the focus even when
        the element cannot take it.
    """
    wm = FakeWindowManagerAgent()
    access = FakeAccessibilityAgent()
    element = LinuxElement(_FocusableNode("canvas", "panel", focus_result=False), access, wm)

    element.type_keys("abc", require_focus=False)

    testbase.assert_equal(wm.sent, [(None, "abc")])

    return


def test_set_text_escapes_send_keys_metacharacters():
    """
        ``set_text`` hands the window-manager agent an escaped string, so '+', '^',
        '%' and '{' are typed rather than read as modifiers or tokens (MYT-140).
    """
    wm = FakeWindowManagerAgent()
    access = FakeAccessibilityAgent()
    element = LinuxElement(FakeNativeNode("cell", "text", states=FOCUSED_STATES), access, wm)

    element.set_text("=A1+B1 50% a^b {x}")

    testbase.assert_equal(wm.sent, [(None, "=A1{+}B1 50{%} a{^}b {{}x}")])

    return


def test_set_text_types_formula_characters_literally_through_x11():
    """
        Through the real X11 agent, ``set_text`` presses exactly the keys of the
        text and never Control or Alt (MYT-140).
    """
    text = "=A1+B1 50% a^b {x}"
    with FakeXlibEnvironment(environ={"DISPLAY": ":99", "XDG_SESSION_TYPE": "x11"}) as env:
        agent = env.create_agent()
        access = FakeAccessibilityAgent()
        element = LinuxElement(_FocusableNode("cell", "text"), access, agent)

        element.set_text(text)

        pressed = [detail for kind, detail in env.xtest.key_events() if kind == "KeyPress"]
        testbase.assert_false(env.keycode_of("Control_L") in pressed, "Control was never pressed")
        testbase.assert_false(env.keycode_of("Alt_L") in pressed, "Alt was never pressed")
        shift = env.keycode_of("Shift_L")
        typed = [keycode for keycode in pressed if keycode != shift]
        expected = [env.keycode_of(char if char != " " else "space") for char in text]
        testbase.assert_equal(typed, expected)

    return


def _offset_window_tree() -> tuple:
    """
        A window whose compositor position (100, 200) differs from its AT-SPI
        origin (0, 0), as under GNOME Wayland.
    """
    window_node = FakeNativeNode("Doc - App", "frame", coordinates=(0, 0, 800, 600))
    access = FakeAccessibilityAgent(window_node)
    wm = FakeWindowManagerAgent()
    window = LinuxWindow(window_node, access, wm, native_window={"rect_logical": {"x": 100, "y": 200}})
    rtnval = (window_node, access, wm, window)
    return rtnval


def test_click_fallback_uses_the_offset_corrected_bounds():
    """
        The coordinate fallback clicks the centre of the element's corrected
        bounds, not of its raw window-relative AT-SPI rectangle (MYT-530).
    """
    window_node, access, wm, window = _offset_window_tree()
    window_node.add_child("OK", "push button", coordinates=(300, 40, 50, 30))
    access.action_result = False
    button = window.find_element(name="OK", recursive=False)

    button.click()

    testbase.assert_equal(button.bounds, (400, 240, 50, 30))
    testbase.assert_equal(wm.clicks, [(425, 255)])

    return


def test_nested_element_keeps_its_window_offset():
    """
        An element found below an intermediate wrapper keeps its parent chain after
        a collection, so its bounds still carry the window offset (MYT-532).
    """
    window_node, access, wm, window = _offset_window_tree()
    panel = window_node.add_child("", "panel", coordinates=(5, 5, 400, 300))
    panel.add_child("OK", "push button", coordinates=(10, 20, 50, 30))

    found = window.find_element(name="OK")
    gc.collect()

    testbase.assert_true(found.parent is not None, "the intermediate panel wrapper is still reachable")
    testbase.assert_equal(found.bounds, (110, 220, 50, 30))

    return


def test_find_element_star_pattern_matches_a_substring():
    """
        ``*text*`` matches names containing *text*, like ``~text`` (MYT-830).
    """
    access = FakeAccessibilityAgent()
    window = LinuxElement(_build_window(), access, None)

    testbase.assert_equal(window.find_element(name="*alcul*").name, "Calculate")
    testbase.assert_true(window.find_element(name="*zzz*") is None, "no match")

    return
