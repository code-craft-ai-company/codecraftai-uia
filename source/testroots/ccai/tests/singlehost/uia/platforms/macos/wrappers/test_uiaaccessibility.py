"""
    Display-free tests for the Python of :class:`UiaAccessibilityElement` (MYT-141).

    The class body was damaged by an edit that replaced half of it with members
    calling an unimported ``ApplicationServices`` module and dropped the members
    the rest of the package calls (``children``, ``find_first_by_role``,
    ``find_by_title``, ``find_by_contents``, ``_get_value_text``); the lost half was
    restored from git history.  These tests patch the AX and Quartz entry points
    with stubs, so they run on any host and check only the wrapper's own Python;
    the accessibility semantics still need a macOS host.
"""

from unittest.mock import patch

from ccai import testbase

from ccai.testshared.fakes.uia.fakeappkit import import_macos_module


axmodule = import_macos_module("ccai.uia.platforms.macos.wrappers.uiaaccessibility")
UiaAccessibilityElement = axmodule.UiaAccessibilityElement

AX_ERROR_ATTRIBUTE_UNSUPPORTED = -25205


class _Controller:
    """
        Stands in for MacOSAutomation; the element only holds it through a weak reference.
    """
    pass


class _Point:

    def __init__(self, x: float, y: float):
        self.x = x
        self.y = y
        return


class _Size:

    def __init__(self, width: float, height: float):
        self.width = width
        self.height = height
        return


class _AXNode:
    """
        A native accessibility object: a dictionary of AX attributes.
    """

    def __init__(self, **attributes):
        self.attributes = attributes
        return


def _copy_attribute_value(native: _AXNode, attribute: str, _unused) -> tuple:
    """
        AXUIElementCopyAttributeValue over :class:`_AXNode`: (error, value).
    """
    if isinstance(native, _AXNode) and attribute in native.attributes:
        rtnval = (0, native.attributes[attribute])
    else:
        rtnval = (AX_ERROR_ATTRIBUTE_UNSUPPORTED, None)
    return rtnval


def _value_get_value(value, value_type, _unused) -> tuple:
    """
        AXValueGetValue for already unpacked values: (ok, value).
    """
    rtnval = (True, value)
    return rtnval


class _PatchedAX:
    """
        Patches the AX attribute names and entry points onto the module for the life of a ``with`` block.
    """

    def __enter__(self) -> "_PatchedAX":
        self._patches = [
            patch.object(axmodule, "AXUIElementCopyAttributeValue", _copy_attribute_value),
            patch.object(axmodule, "AXValueGetValue", _value_get_value),
            patch.object(axmodule, "CGPointMake", lambda x, y: (x, y)),
            patch.object(axmodule, "CGSizeMake", lambda w, h: (w, h)),
            patch.object(axmodule, "kAXRoleAttribute", "AXRole"),
            patch.object(axmodule, "kAXTitleAttribute", "AXTitle"),
            patch.object(axmodule, "kAXIdentifierAttribute", "AXIdentifier"),
            patch.object(axmodule, "kAXEnabledAttribute", "AXEnabled"),
            patch.object(axmodule, "kAXChildrenAttribute", "AXChildren"),
            patch.object(axmodule, "kAXValueAttribute", "AXValue"),
            patch.object(axmodule, "kAXPositionAttribute", "AXPosition"),
            patch.object(axmodule, "kAXSizeAttribute", "AXSize"),
        ]
        for active in self._patches:
            active.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        for active in reversed(self._patches):
            active.stop()
        return False


def _button_tree() -> _AXNode:
    """
        A window holding a group with an OK button and a text field.
    """
    ok_button = _AXNode(AXRole="AXButton", AXTitle="OK", AXEnabled=True,
                        AXPosition=_Point(10, 20), AXSize=_Size(30, 40))
    field = _AXNode(AXRole="AXTextField", AXTitle="", AXIdentifier="amount", AXValue="42.50")
    group = _AXNode(AXRole="AXGroup", AXTitle="", AXChildren=[ok_button, field])
    window = _AXNode(AXRole="AXWindow", AXTitle="Calculator", AXChildren=[group])
    return window


def test_properties_read_the_ax_attributes():
    """
        ``role``, ``title``, ``name``, ``is_enabled`` and ``bounds`` read the AX
        attributes instead of raising ``NameError``.
    """
    controller = _Controller()
    button = _button_tree().attributes["AXChildren"][0].attributes["AXChildren"][0]
    element = UiaAccessibilityElement(controller, button)

    with _PatchedAX():
        testbase.assert_equal(element.role, "AXButton")
        testbase.assert_equal(element.role_name, "AXButton")
        testbase.assert_equal(element.title, "OK")
        testbase.assert_equal(element.name, "OK")
        testbase.assert_true(element.is_enabled, "enabled")
        testbase.assert_equal(element.bounds, (10, 20, 30, 40))
        testbase.assert_equal(element.position, (10, 20))
        testbase.assert_equal(element.size, (30, 40))

    return


def test_name_falls_back_to_the_identifier():
    """
        An element without a title is named by its AXIdentifier.
    """
    controller = _Controller()
    field = _AXNode(AXRole="AXTextField", AXTitle="", AXIdentifier="amount")
    element = UiaAccessibilityElement(controller, field)

    with _PatchedAX():
        testbase.assert_equal(element.name, "amount")
        testbase.assert_equal(element.identifier, "amount")

    return


def test_center_point_is_returned():
    """
        ``_get_center_point`` returns the centre of the element's rectangle.
    """
    controller = _Controller()
    element = UiaAccessibilityElement(controller, _AXNode(AXPosition=_Point(10, 20), AXSize=_Size(30, 40)))

    with _PatchedAX():
        center = element._get_center_point()

    testbase.assert_equal(center, (25.0, 40.0))

    return


def test_click_posts_a_mouse_down_and_up_at_the_centre():
    """
        Without a press action ``click`` posts a mouse down and up at the centre of
        the element instead of raising ``NameError``.
    """
    controller = _Controller()
    element = UiaAccessibilityElement(controller, _AXNode(AXPosition=_Point(10, 20), AXSize=_Size(30, 40)))
    posted = []

    with _PatchedAX(), \
         patch.object(axmodule, "AXUIElementPerformAction", None), \
         patch.object(axmodule, "CGEventCreateMouseEvent", lambda source, kind, point, button: point), \
         patch.object(axmodule, "CGEventPost", lambda tap, event: posted.append(event)):
        element.click()

    testbase.assert_equal(posted, [(25.0, 40.0), (25.0, 40.0)])

    return


def test_children_and_searches():
    """
        The members the rest of the package calls exist and walk the AX tree:
        ``children``, ``find_first_by_role``, ``find_by_title``,
        ``find_by_contents`` and ``find_element``.
    """
    controller = _Controller()
    window = UiaAccessibilityElement(controller, _button_tree())

    with _PatchedAX():
        children = window.children()
        testbase.assert_equal([child.role for child in children], ["AXGroup"])

        button = window.find_first_by_role("AXButton")
        testbase.assert_true(button is not None and button.title == "OK", "first button found")

        titled = window.find_by_title("OK")
        testbase.assert_equal([element.role for element in titled], ["AXButton"])

        by_contents = window.find_by_contents("42.5")
        testbase.assert_equal([element.role for element in by_contents], ["AXTextField"])

        by_pattern = window.find_element(name="*moun*")
        testbase.assert_true(by_pattern is not None and by_pattern.role == "AXTextField",
                             "'*moun*' matches a name containing 'moun' (MYT-830)")

    return


def test_value_text_is_the_string_value():
    """
        ``_get_value_text`` returns the AXValue when it is a string, else None.
    """
    controller = _Controller()

    with _PatchedAX():
        text_value = UiaAccessibilityElement(controller, _AXNode(AXValue="42.50"))._get_value_text()
        number_value = UiaAccessibilityElement(controller, _AXNode(AXValue=7))._get_value_text()

    testbase.assert_equal(text_value, "42.50")
    testbase.assert_true(number_value is None, "a non-string value has no text")

    return
