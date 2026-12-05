"""
    Tests for :class:`BrokerClient`, the Automation Broker's Unix-socket client: a
    broker that accepts a call but never answers must time out instead of blocking
    the caller, and the runtime directory fallback must belong to the current user
    (MYT-828).

    The silent broker is a listener on a Unix socket in a private temporary
    directory served by a thread of this process, so no GNOME session and no
    network is involved.  Hosts without Unix sockets or ``os.getuid`` skip.
"""

import os
import shutil
import socket
import tempfile
import threading
import time

from unittest.mock import patch

from ccai import testbase
from ccai.errors.exceptions import SkipError

from ccai.uia.platforms.linux.agents.wayland.gnome import broker_client as broker_module


def test_call_times_out_on_a_silent_broker():
    """
        A broker that accepts the connection and never answers makes the call fail
        with ``RuntimeError`` after the client's timeout.
    """
    if not hasattr(socket, "AF_UNIX"):
        raise SkipError("the Automation Broker client uses Unix sockets, which this host does not provide")

    workdir = tempfile.mkdtemp(prefix="brk")
    original_cwd = os.getcwd()
    # A relative socket path keeps sun_path short on hosts with long temporary directories.
    os.chdir(workdir)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    held = []
    try:
        listener.bind("b.sock")
        listener.listen(1)

        def accept_and_hold() -> None:
            try:
                connection, _address = listener.accept()
                held.append(connection)
            except OSError:
                # The listener is closed when the test ends.
                pass
            return

        threading.Thread(target=accept_and_hold, daemon=True).start()

        client = broker_module.BrokerClient(timeout=0.5)
        client._token = "token"
        client._sock_path = broker_module.pathlib.Path("b.sock")

        started = time.monotonic()
        raised = None
        try:
            client.list_windows()
        except RuntimeError as xcpt:
            raised = xcpt
        elapsed = time.monotonic() - started

        testbase.assert_true(raised is not None, "RuntimeError raised")
        testbase.assert_true("timed out" in str(raised), "the timeout is reported: {}".format(raised))
        testbase.assert_true(elapsed < 5.0, "the call gave up after {:.1f}s".format(elapsed))
    finally:
        for connection in held:
            connection.close()
        listener.close()
        os.chdir(original_cwd)
        shutil.rmtree(workdir, ignore_errors=True)

    return


def test_runtime_dir_fallback_uses_the_current_uid():
    """
        Without ``XDG_RUNTIME_DIR`` the client looks in the current user's
        ``/run/user/<uid>`` rather than uid 1000's.
    """
    if not hasattr(os, "getuid"):
        raise SkipError("the runtime directory fallback uses os.getuid, which this host does not provide")

    environ = {name: value for name, value in os.environ.items() if name != "XDG_RUNTIME_DIR"}
    with patch.dict(os.environ, environ, clear=True), patch.object(broker_module.os, "getuid", lambda: 4321):
        client = broker_module.BrokerClient()

    testbase.assert_equal(client._runtime_dir.as_posix(), "/run/user/4321")

    return


def test_runtime_dir_comes_from_xdg_runtime_dir():
    """
        ``XDG_RUNTIME_DIR`` names the directory holding the broker socket and token.
    """
    with patch.dict(os.environ, {"XDG_RUNTIME_DIR": "/run/user/777"}):
        client = broker_module.BrokerClient()

    testbase.assert_equal(client._runtime_dir.as_posix(), "/run/user/777")
    testbase.assert_equal(client._sock_path.name, broker_module.BrokerClient.SOCK_FILE)

    return
