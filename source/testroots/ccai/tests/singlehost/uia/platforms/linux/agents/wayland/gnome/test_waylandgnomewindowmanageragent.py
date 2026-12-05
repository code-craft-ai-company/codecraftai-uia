"""
    Display-free tests for the ``/dev/uinput`` lifecycle of
    :class:`WaylandGnomeWindowManagerAgent`: the explicit, idempotent
    :meth:`close`, context-manager support, the ``__del__`` fallback, and the
    release of the descriptor when the device setup fails part way.

    The device is the stand-in from :mod:`ccai.testshared.fakes.uia.fakeuinput`,
    which hands out a real descriptor (on the null device) and records the ioctl
    requests, so no uinput device, Wayland session or X display is needed.
"""

import gc
import os

from contextlib import ExitStack
from unittest.mock import patch

from ccai import testbase
from ccai.errors.exceptions import SkipError
from ccai.testbase.properties import run_property, st

from ccai.uia.exceptions import InteractionError
from ccai.uia.platforms.linux.agents.wayland.gnome import waylandgnomewindowmanageragent as agentmodule
from ccai.uia.platforms.linux.agents.wayland.gnome.waylandgnomewindowmanageragent import WaylandGnomeWindowManagerAgent

from ccai.testshared.fakes.uia.fakeuinput import (
    UI_DEV_CREATE,
    UI_DEV_DESTROY,
    FakeBrokerClient,
    FakeUinputDevice,
    enter_fake_wayland_session,
)


def _require_posix_open_flags() -> None:
    """
        The agent opens ``/dev/uinput`` with ``os.O_NONBLOCK``, which Windows does
        not define, so the setup path can only be exercised on POSIX hosts.

        :raises: SkipError on hosts without ``os.O_NONBLOCK``.
    """
    if not hasattr(os, "O_NONBLOCK"):
        raise SkipError("the uinput setup uses os.O_NONBLOCK, which this host does not define")
    return


def test_close_destroys_the_device_and_closes_the_descriptor():
    """
        ``close`` issues ``UI_DEV_DESTROY`` for the device the constructor created
        and closes its descriptor.
    """
    _require_posix_open_flags()

    device = FakeUinputDevice()
    with ExitStack() as stack:
        enter_fake_wayland_session(stack, device)
        agent = WaylandGnomeWindowManagerAgent()

        testbase.assert_true(device.fd is not None, "the constructor opened /dev/uinput")
        testbase.assert_true(UI_DEV_CREATE in device.requests(), "the constructor created the device")
        testbase.assert_true(device.is_open(), "the descriptor is open before close()")

        agent.close()

        testbase.assert_equal(device.requests()[-1], UI_DEV_DESTROY)
        testbase.assert_equal(device.ioctls[-1][0], device.fd)
        testbase.assert_false(device.is_open(), "close() closed the descriptor")

    return


def test_close_is_idempotent():
    """
        A second ``close`` does nothing: the device is destroyed once and no
        error is raised.
    """
    _require_posix_open_flags()

    device = FakeUinputDevice()
    with ExitStack() as stack:
        enter_fake_wayland_session(stack, device)
        agent = WaylandGnomeWindowManagerAgent()

        agent.close()
        agent.close()

        destroy_count = device.requests().count(UI_DEV_DESTROY)
        testbase.assert_equal(destroy_count, 1)
        testbase.assert_false(device.is_open(), "the descriptor stays closed")

    return


def test_context_manager_closes_the_device_on_exit():
    """
        ``with agent`` yields the agent and closes it when the block exits.
    """
    _require_posix_open_flags()

    device = FakeUinputDevice()
    with ExitStack() as stack:
        enter_fake_wayland_session(stack, device)

        with WaylandGnomeWindowManagerAgent() as agent:
            testbase.assert_true(isinstance(agent, WaylandGnomeWindowManagerAgent), "the agent is yielded")
            testbase.assert_true(device.is_open(), "the device is open inside the block")

        testbase.assert_true(UI_DEV_DESTROY in device.requests(), "the device was destroyed on exit")
        testbase.assert_false(device.is_open(), "the descriptor was closed on exit")

    return


def test_context_manager_closes_the_device_and_propagates_an_error():
    """
        An exception raised inside the ``with`` block still closes the device and
        is not suppressed.
    """
    _require_posix_open_flags()

    device = FakeUinputDevice()
    with ExitStack() as stack:
        enter_fake_wayland_session(stack, device)

        raised = None
        try:
            with WaylandGnomeWindowManagerAgent():
                raise ValueError("failure inside the block")
        except ValueError as xcpt:
            raised = xcpt

        testbase.assert_true(raised is not None, "the error propagated out of the block")
        testbase.assert_false(device.is_open(), "the descriptor was closed on exit")

    return


def test_del_falls_back_to_close():
    """
        An agent that is dropped without ``close`` releases the device when it is
        finalized.
    """
    _require_posix_open_flags()

    device = FakeUinputDevice()
    with ExitStack() as stack:
        enter_fake_wayland_session(stack, device)
        agent = WaylandGnomeWindowManagerAgent()
        testbase.assert_true(device.is_open(), "the device is open while the agent is alive")

        del agent
        gc.collect()

        testbase.assert_true(UI_DEV_DESTROY in device.requests(), "the finalizer destroyed the device")
        testbase.assert_false(device.is_open(), "the finalizer closed the descriptor")

    return


def test_failed_setup_releases_the_descriptor():
    """
        When a configuration ioctl fails after ``/dev/uinput`` was opened, the
        descriptor is closed instead of dropped, and the agent falls back to no
        uinput device.
    """
    _require_posix_open_flags()

    device = FakeUinputDevice(fail_request=UI_DEV_CREATE)
    with ExitStack() as stack:
        enter_fake_wayland_session(stack, device)
        agent = WaylandGnomeWindowManagerAgent()

        testbase.assert_true(device.fd is not None, "/dev/uinput was opened")
        testbase.assert_false(device.is_open(), "the descriptor was released after the failed setup")

        # close() after a failed setup has nothing left to release.
        request_count = len(device.ioctls)
        agent.close()
        testbase.assert_equal(len(device.ioctls), request_count)

    return


EV_KEY = 0x01
EV_REL = 0x02
REL_X = 0x00
REL_Y = 0x01


class _OutputsBrokerClient(FakeBrokerClient):
    """
        A broker stand-in that reports two outputs, the second one primary.
    """

    def list_outputs(self) -> list:
        rtnval = [{"id": 1, "primary": False, "scale": 1.0}, {"id": 2, "primary": True, "scale": 2.0}]
        return rtnval


class _FailingBrokerClient(FakeBrokerClient):
    """
        A broker stand-in whose queries fail the way BrokerClient reports a broker that is not running.
    """

    def list_outputs(self) -> list:
        raise RuntimeError("Automation Broker socket not found")


def _create_recording_agent(stack: ExitStack, device: FakeUinputDevice, **kwargs) -> WaylandGnomeWindowManagerAgent:
    """
        Creates the agent in a fake session and replaces its uinput writer with one that records the
        (type, code, value) events in ``agent.emitted``.
    """
    enter_fake_wayland_session(stack, device)
    agent = WaylandGnomeWindowManagerAgent(**kwargs)
    stack.callback(agent.close)
    agent.emitted = []

    def record(ev_type: int, code: int, value: int) -> None:
        agent.emitted.append((ev_type, code, value))
        return

    agent._emit = record
    return agent


def _rel_totals(events: list) -> tuple:
    """
        The summed REL_X and REL_Y motion of an event list.
    """
    rel_x = sum(value for ev_type, code, value in events if ev_type == EV_REL and code == REL_X)
    rel_y = sum(value for ev_type, code, value in events if ev_type == EV_REL and code == REL_Y)
    rtnval = (rel_x, rel_y)
    return rtnval


def test_move_mouse_relative_motion_adds_up_for_negative_deltas():
    """
        A move with a negative delta emits motion that adds up to the scaled
        distance; truncating each step toward zero used to lose most of it (MYT-525).
    """
    _require_posix_open_flags()

    with ExitStack() as stack:
        agent = _create_recording_agent(stack, FakeUinputDevice(), input_scale_factor=0.5)
        agent._last_x = 500
        agent._last_y = 500

        agent.move_mouse(450, 475, sync=False)

        rel_x, rel_y = _rel_totals(agent.emitted)
        testbase.assert_equal(rel_x, -25)
        testbase.assert_true(abs(rel_y - (-12.5)) <= 0.5, "y motion {} is the rounded -12.5".format(rel_y))
        testbase.assert_equal((agent._last_x, agent._last_y), (450, 475))

    return


def test_move_mouse_relative_motion_adds_up_for_any_delta():
    """
        For any start and target the emitted motion is the scaled distance, rounded.
    """
    _require_posix_open_flags()

    def check(start_x: int, start_y: int, x: int, y: int) -> None:
        with ExitStack() as stack:
            agent = _create_recording_agent(stack, FakeUinputDevice(), input_scale_factor=0.5)
            agent._last_x = start_x
            agent._last_y = start_y

            agent.move_mouse(x, y, sync=False)

            rel_x, rel_y = _rel_totals(agent.emitted)
            testbase.assert_equal(rel_x, round((x - start_x) * 0.5))
            testbase.assert_equal(rel_y, round((y - start_y) * 0.5))
        return

    run_property(check, max_examples=30, start_x=st.integers(0, 2000), start_y=st.integers(0, 2000),
                 x=st.integers(0, 2000), y=st.integers(0, 2000))

    return


def test_short_drag_moves_the_full_distance():
    """
        A short drag emits the full scaled distance between the button press and
        release; truncating each of the twenty steps used to drop most of it (MYT-525).
    """
    _require_posix_open_flags()

    with ExitStack() as stack:
        agent = _create_recording_agent(stack, FakeUinputDevice(), input_scale_factor=0.5)

        agent.drag_and_drop(100, 100, 110, 130)

        press_index = agent.emitted.index((EV_KEY, 0x110, 1))
        release_index = agent.emitted.index((EV_KEY, 0x110, 0))
        rel_x, rel_y = _rel_totals(agent.emitted[press_index:release_index])
        testbase.assert_equal((rel_x, rel_y), (5, 15))

    return


def test_input_scale_factor_is_configurable():
    """
        A scale given to the constructor is used as is, without asking the broker.
    """
    _require_posix_open_flags()

    with ExitStack() as stack:
        agent = _create_recording_agent(stack, FakeUinputDevice(), input_scale_factor=1.25)

        testbase.assert_equal(agent.input_scale_factor, 1.25)

    return


def test_input_scale_factor_defaults_to_the_broker_output_scale():
    """
        Without a configured scale the primary output's scale reported by the
        Automation Broker is used.
    """
    _require_posix_open_flags()

    with ExitStack() as stack:
        device = FakeUinputDevice()
        enter_fake_wayland_session(stack, device)
        stack.enter_context(patch.object(agentmodule, "BrokerClient", _OutputsBrokerClient))
        agent = WaylandGnomeWindowManagerAgent()
        stack.callback(agent.close)

        testbase.assert_equal(agent.input_scale_factor, 2.0)

    return


def test_input_scale_factor_falls_back_without_a_broker_answer():
    """
        When the broker cannot report an output scale the fallback scale is used.
    """
    _require_posix_open_flags()

    with ExitStack() as stack:
        device = FakeUinputDevice()
        enter_fake_wayland_session(stack, device)
        stack.enter_context(patch.object(agentmodule, "BrokerClient", _FailingBrokerClient))
        agent = WaylandGnomeWindowManagerAgent()
        stack.callback(agent.close)

        testbase.assert_equal(agent.input_scale_factor, agentmodule.FALLBACK_INPUT_SCALE_FACTOR)

    return


def test_click_failure_is_reported_before_the_button_is_pressed():
    """
        A uinput write that fails surfaces as ``InteractionError`` chained to the
        OS error, and a failed move aborts the click before the button is pressed
        (MYT-528).
    """
    _require_posix_open_flags()

    with ExitStack() as stack:
        agent = _create_recording_agent(stack, FakeUinputDevice(), input_scale_factor=0.5)
        failure = OSError(19, "No such device")
        attempted = []

        def broken(ev_type: int, code: int, value: int) -> None:
            attempted.append((ev_type, code, value))
            raise failure

        agent._emit = broken

        raised = None
        try:
            agent.click(10, 10)
        except InteractionError as xcpt:
            raised = xcpt

        testbase.assert_true(raised is not None, "InteractionError raised")
        testbase.assert_true(raised.__cause__ is failure, "the OS error is chained")
        testbase.assert_false((EV_KEY, 0x110, 1) in attempted, "the button was never pressed")

    return
