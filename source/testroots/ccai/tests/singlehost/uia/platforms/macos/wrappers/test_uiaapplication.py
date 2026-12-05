"""
    Display-free test for :class:`MacApplication`: the declarative model is
    initialised although ``WrappedObject.__init__`` does not chain to
    ``UIApplication.__init__`` (MYT-524).  Runs on any host; ``AppKit`` is a
    stand-in off macOS.
"""

from ccai import testbase

from ccai.testshared.fakes.uia.fakeappkit import import_macos_module


appmodule = import_macos_module("ccai.uia.platforms.macos.wrappers.uiaapplication")


class _Controller:
    """
        Stands in for MacOSAutomation; the application only holds it through a weak reference.
    """
    pass


def test_declarative_model_is_none_before_attach():
    """
        Reading ``declarative_model`` on a fresh application returns None instead
        of raising ``AttributeError``, and an attached model reads back.
    """
    controller = _Controller()
    app = appmodule.MacApplication(controller, object())

    testbase.assert_true(app.declarative_model is None, "no model before attach")

    model = object()
    app.declarative_model = model
    testbase.assert_true(app.declarative_model is model, "the attached model reads back")

    return
