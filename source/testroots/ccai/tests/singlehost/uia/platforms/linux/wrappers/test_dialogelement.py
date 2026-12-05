"""
    Display-free tests for the Linux dialog wrappers: a file-exists confirmation
    without a confirm button is reported (MYT-829) and file names are typed
    literally (MYT-140).
"""

import os

from ccai import testbase

from ccai.uia.exceptions import InteractionError
from ccai.uia.platforms.linux.agents.linuxbaseagents import escape_send_keys
from ccai.uia.platforms.linux.wrappers.dialogelement import LinuxModalDialogFileAlreadyExists, LinuxSaveDialog

from ccai.testshared.fakes.uia.fakeelements import FakeAccessibilityAgent, FakeNativeNode, FakeWindowManagerAgent


def test_confirm_overwrite_without_a_confirm_button_is_reported():
    """
        A dialog with neither a 'Yes' nor a 'Replace' button raises
        ``InteractionError`` instead of returning as if it had confirmed.
    """
    node = FakeNativeNode("File exists", "dialog")
    node.add_child("Ersetzen", "push button")
    node.add_child("Abbrechen", "push button")
    access = FakeAccessibilityAgent(node)
    dialog = LinuxModalDialogFileAlreadyExists(node, access, FakeWindowManagerAgent())

    raised = None
    try:
        dialog.confirm_overwrite()
    except InteractionError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "InteractionError raised")
    testbase.assert_equal(access.actions, [])

    return


def test_confirm_overwrite_clicks_replace():
    """
        The 'Replace' button is clicked when there is no 'Yes' button.
    """
    node = FakeNativeNode("File exists", "dialog")
    replace = node.add_child("Replace", "push button")
    node.add_child("Cancel", "push button")
    access = FakeAccessibilityAgent(node)
    dialog = LinuxModalDialogFileAlreadyExists(node, access, FakeWindowManagerAgent())

    dialog.confirm_overwrite()

    testbase.assert_equal(access.actions, [(replace, 0)])

    return


def test_save_dialog_types_the_file_name_literally():
    """
        A path containing send_keys metacharacters is typed literally into the
        file name field (MYT-140).
    """
    node = FakeNativeNode("Save", "dialog")
    node.add_child("Name", "text", states=["visible", "enabled", "focused"])
    access = FakeAccessibilityAgent(node)
    wm = FakeWindowManagerAgent()
    dialog = LinuxSaveDialog(node, access, wm)

    dialog.set_filename("a+b%c^d{e}.ods")

    expected = escape_send_keys(os.path.abspath("a+b%c^d{e}.ods"))
    testbase.assert_true(expected.endswith("a{+}b{%}c{^}d{{}e}.ods"), "metacharacters escaped: {}".format(expected))
    testbase.assert_equal(wm.sent, [(None, expected)])

    return
