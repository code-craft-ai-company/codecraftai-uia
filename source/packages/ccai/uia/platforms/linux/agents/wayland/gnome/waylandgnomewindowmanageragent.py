
"""
Wayland Gnome Window Manager Agent

Provides window management and input capabilities for Gnome Wayland sessions.
Uses the Automation Broker extension to bypass Wayland security restrictions for window enumeration.
"""

from types import TracebackType
from typing import Any, List, Optional, Type
import os
import time
from ccai.uia.exceptions import InteractionError
from ccai.uia.platforms.linux.agents.x11.x11windowmanageragent import X11WindowManagerAgent
from ccai.uia.platforms.linux.agents.wayland.gnome.broker_client import BrokerClient

# The uinput ioctl that destroys the virtual device created with UI_DEV_CREATE (0x5501).
UI_DEV_DESTROY = 0x5502

# The uinput relative-motion units per logical pixel used when no scale is configured and the Automation
# Broker cannot report its output scale (the value the agent used unconditionally before it was configurable).
FALLBACK_INPUT_SCALE_FACTOR = 0.5

class WaylandGnomeWindowManagerAgent(X11WindowManagerAgent):
    """
    Window Manager Agent for Gnome Wayland sessions.
    
    Inherits from X11WindowManagerAgent to handle XWayland applications,
    while adding Wayland-specific capability detection and using the 
    Automation Broker for window management.

    The agent owns a uinput virtual mouse device (``/dev/uinput``).  Release it with
    :meth:`close`, or use the agent as a context manager; ``__del__`` only calls
    :meth:`close` as a fallback for agents that were never closed.
    """

    def __init__(self, input_scale_factor: Optional[float] = None):
        """
            Initialize Wayland Gnome agent.

            :param input_scale_factor: The uinput relative-motion units emitted per logical pixel of pointer
                                       travel.  When omitted, the scale of the primary output reported by the
                                       Automation Broker is used, and :data:`FALLBACK_INPUT_SCALE_FACTOR` when the
                                       broker cannot report one.
        """
        # Set first so close() and __del__ find it even when the constructor raises below.
        self._uinput_fd = None
        self._input_scale_factor = input_scale_factor

        self._wayland_display = os.environ.get('WAYLAND_DISPLAY')
        if not self._wayland_display:
            raise RuntimeError(
                "Not running in Wayland session. "
                "WAYLAND_DISPLAY environment variable not set."
            )
        
        # Initialize X11 support for XWayland apps
        try:
            super().__init__()
            self._has_xwayland = True
        except Exception:
            self._has_xwayland = False
            
        # Initialize UInput for mouse/keyboard injection
        self._last_x = 0
        self._last_y = 0
        self._setup_uinput()

        # Initialize Broker Client
        self._broker = None
        try:
            self._broker = BrokerClient()
            # Test connection
            # version = self._broker.get_version()
            # print(f"Connected to Automation Broker: {version}")
        except Exception as e:
            print(f"Warning: Failed to connect to Automation Broker: {e}")
            print("Window enumeration and positioning will be limited.")

        # Initialize GDK for screen info (fallback)
        try:
            import gi
            gi.require_version('Gdk', '3.0')
            from gi.repository import Gdk
            self._gdk = Gdk
            self._gdk_display = Gdk.Display.get_default()
        except ImportError:
            # print("Warning: GDK not available.")
            self._gdk = None
            self._gdk_display = None

        return

    @property
    def input_scale_factor(self) -> float:
        """
            The uinput relative-motion units emitted per logical pixel of pointer travel.  Unless one was given to
            the constructor, it is read once, on first use, from the scale of the Automation Broker's primary
            output (the first output when none is primary), falling back to :data:`FALLBACK_INPUT_SCALE_FACTOR`
            when the broker is unavailable or reports no scale.
        """
        if self._input_scale_factor is None:
            scale = None
            if self._broker is not None:
                try:
                    outputs = self._broker.list_outputs()
                    chosen = None
                    for output in outputs or []:
                        if output.get('primary'):
                            chosen = output
                            break
                    if chosen is None and outputs:
                        chosen = outputs[0]
                    if chosen is not None:
                        scale = chosen.get('scale')
                except RuntimeError as xcpt:
                    # BrokerClient reports every broker failure as RuntimeError; without a broker answer the
                    # fallback scale below is used, as the agent does for its other broker queries.
                    print(f"Warning: Automation Broker output scale unavailable: {xcpt}")

            if not scale:
                scale = FALLBACK_INPUT_SCALE_FACTOR

            self._input_scale_factor = float(scale)

        rtnval = self._input_scale_factor
        return rtnval

    def find_native_window(self, name_pattern: str) -> Any:
        """
        Attempts to find a native window using the Broker.
        Returns a dict with window info if found.
        """
        if not self._broker:
            return None
            
        try:
            windows = self._broker.list_windows()
            
            # Simple match
            for win in windows:
                title = win.get('title', '')
                app_id = win.get('app_id', '')
                
                if name_pattern.lower() in title.lower() or \
                   (app_id and name_pattern.lower() in app_id.lower()):
                    return win
                    
        except Exception as e:
            print(f"Broker find_window failed: {e}")
            
        return None

    def get_window_rect(self, window_obj: Any) -> Optional[tuple]:
        """
        Extracts (x, y, w, h) from a window object returned by find_native_window.
        """
        if not window_obj: return None
        
        try:
            # Broker returns 'rect_logical' and 'rect_physical'
            # logical is usually what we want for coordinate space, 
            # but depends on if uinput scales to logical or physical.
            # Usually uinput is mapped to the "screen" size which matches logical geometry in Gnome.
            
            rect = window_obj.get('rect_logical')
            if rect:
                return (rect['x'], rect['y'], rect['w'], rect['h'])
        except Exception:
            # A broker window record without a well-formed 'rect_logical' has no known rect; report None.
            pass
        return None

    def get_screen_geometry(self) -> tuple:
        """Returns (width, height) of the primary screen."""
        if self._broker:
            try:
                outputs = self._broker.list_outputs()
                for o in outputs:
                    if o.get('primary'):
                        r = o.get('logical_rect')
                        return (r['w'], r['h'])
                # If no primary, take first
                if outputs:
                    r = outputs[0].get('logical_rect')
                    return (r['w'], r['h'])
            except Exception:
                # The broker is optional; when its output query fails, fall back to GDK below.
                pass

        # Fallback to GDK
        if self._gdk_display:
            try:
                monitor = self._gdk_display.get_primary_monitor() or self._gdk_display.get_monitor(0)
                if monitor:
                    geo = monitor.get_geometry()
                    return (geo.width, geo.height)
            except Exception:
                # GDK monitor queries can fail on headless or partially initialized displays; use the default below.
                pass
                
        return (1920, 1080)

    def get_displays(self) -> List[dict]:
        """
        Returns a list of connected displays using the Automation Broker.
        """
        displays = []
        if self._broker:
            try:
                outputs = self._broker.list_outputs()
                for o in outputs:
                    r = o.get('logical_rect')
                    displays.append({
                        'id': o.get('id'),
                        'name': o.get('name', 'Unknown'),
                        'x': r['x'],
                        'y': r['y'],
                        'width': r['w'],
                        'height': r['h'],
                        'primary': o.get('primary', False),
                        'scale': o.get('scale', 1.0)
                    })
                return displays
            except Exception as e:
                print(f"Broker get_displays failed: {e}")
        
        # Fallback to inherited X11/RandR (via XWayland) or GDK
        # X11 RandR often works on XWayland for logical geometry
        return super().get_displays()

    # ... Include existing uinput methods (_setup_uinput, _emit, move_mouse, click, drag_and_drop) ...
    # For brevity in this turn, I will assume I need to copy them back in.
    # I will paste the uinput implementation from the original file.
    
    def _setup_uinput(self):
        """Sets up the uinput virtual mouse device."""
        import struct
        import fcntl
        
        try:
            # Constants
            EV_SYN, EV_KEY, EV_REL = 0x00, 0x01, 0x02
            REL_X, REL_Y = 0x00, 0x01
            BTN_LEFT, BTN_RIGHT, BTN_MIDDLE = 0x110, 0x111, 0x112
            UI_SET_EVBIT = 0x40045564
            UI_SET_KEYBIT = 0x40045565
            UI_SET_RELBIT = 0x40045566
            UI_DEV_CREATE = 0x5501
            UI_DEV_SETUP = 0x405c5503
            BUS_USB = 0x03
            
            self._uinput_fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
            
            # Configure capabilities
            fcntl.ioctl(self._uinput_fd, UI_SET_EVBIT, EV_KEY)
            fcntl.ioctl(self._uinput_fd, UI_SET_KEYBIT, BTN_LEFT)
            fcntl.ioctl(self._uinput_fd, UI_SET_KEYBIT, BTN_RIGHT)
            fcntl.ioctl(self._uinput_fd, UI_SET_KEYBIT, BTN_MIDDLE)
            
            fcntl.ioctl(self._uinput_fd, UI_SET_EVBIT, EV_REL)
            fcntl.ioctl(self._uinput_fd, UI_SET_RELBIT, REL_X)
            fcntl.ioctl(self._uinput_fd, UI_SET_RELBIT, REL_Y)
            
            # Setup device via UI_DEV_SETUP
            name = b"CodeCraftAI Virtual Mouse"
            name_pad = name + b'\0' * (80 - len(name))
            input_id = struct.pack('HHHH', BUS_USB, 0x1, 0x1, 1)
            ff_effects_max = struct.pack('I', 0)
            setup_payload = input_id + name_pad + ff_effects_max
            
            fcntl.ioctl(self._uinput_fd, UI_DEV_SETUP, setup_payload)
            fcntl.ioctl(self._uinput_fd, UI_DEV_CREATE)
            
            # Wait for device registration
            time.sleep(0.5)
            
        except PermissionError:
            print("WARNING: Failed to open /dev/uinput (Permission denied). Mouse control will be limited.")
            # An EPERM from a configuration ioctl also lands here after /dev/uinput was opened; release the
            # descriptor rather than dropping it.
            self.close()
        except Exception as e:
            print(f"WARNING: Failed to setup uinput: {e}")
            # /dev/uinput may already be open when a later configuration step fails; release it rather
            # than dropping the descriptor.
            self.close()

    def _emit(self, type, code, value):
        if self._uinput_fd is None: return
        import struct
        timestamp = time.time()
        sec = int(timestamp)
        usec = int((timestamp - sec) * 1000000)
        event = struct.pack('llHHi', sec, usec, type, code, value)
        os.write(self._uinput_fd, event)

    def _emit_syn(self):
        self._emit(0x00, 0, 0)

    def move_mouse(self, x: int, y: int, sync: bool = True) -> None:
        """
            Moves the pointer with uinput relative motion.

            :param x: The target x coordinate, in logical pixels.
            :param y: The target y coordinate, in logical pixels.
            :param sync: True to first drive the pointer into the top-left corner so the motion starts from (0, 0).

            :raises: InteractionError, chained to the OS error, when the uinput device rejects an event.
        """
        if self._uinput_fd is None:
            return super().move_mouse(x, y)
            
        try:
            if sync:
                # Reset to 0,0
                for _ in range(10):
                     self._emit(0x02, 0x00, -5000)
                     self._emit(0x02, 0x01, -5000)
                     self._emit_syn()
                     time.sleep(0.005)
                time.sleep(0.05)
                self._last_x = 0
                self._last_y = 0

            dx = x - self._last_x
            dy = y - self._last_y
            
            # The exact (fractional) travel in uinput units.  Each step emits the difference between the rounded
            # cumulative target and what was already emitted, so the steps always add up to the rounded total.
            target_rel_x = dx * self.input_scale_factor
            target_rel_y = dy * self.input_scale_factor
            
            steps = 10
            emitted_x = 0
            emitted_y = 0
            for step in range(1, steps + 1):
                want_x = round(target_rel_x * step / steps)
                want_y = round(target_rel_y * step / steps)
                self._emit(0x02, 0x00, want_x - emitted_x)
                self._emit(0x02, 0x01, want_y - emitted_y)
                self._emit_syn()
                emitted_x = want_x
                emitted_y = want_y
                time.sleep(0.005)
                
            self._last_x = x
            self._last_y = y
            time.sleep(0.05)
            
        except OSError as xcpt:
            errmsg = "Wayland move_mouse to ({}, {}) failed: {}".format(x, y, xcpt)
            raise InteractionError(errmsg) from xcpt

        return None

    def click(self, x: int, y: int) -> None:
        """
            Moves to screen coordinates and clicks the left button with uinput.  A failed move aborts the click
            before the button is pressed.

            :raises: InteractionError, chained to the OS error, when the uinput device rejects an event.
        """
        if self._uinput_fd is None:
            return super().click(x, y)
            
        self.move_mouse(x, y)

        try:
            time.sleep(0.1)
            self._emit(0x01, 0x110, 1) # Press
            self._emit_syn()
            time.sleep(0.05)
            self._emit(0x01, 0x110, 0) # Release
            self._emit_syn()
            time.sleep(0.1)
        except OSError as xcpt:
            errmsg = "Wayland click at ({}, {}) failed: {}".format(x, y, xcpt)
            raise InteractionError(errmsg) from xcpt

        return None

    def drag_and_drop(self, start_x: int, start_y: int, end_x: int, end_y: int, duration: float = 0.5) -> None:
        """
            Drags with the left button held from the start to the end coordinates using uinput relative motion.

            :raises: InteractionError, chained to the OS error, when the uinput device rejects an event.
        """
        if self._uinput_fd is None:
            return super().drag_and_drop(start_x, start_y, end_x, end_y, duration)

        self.move_mouse(start_x, start_y)

        try:
            time.sleep(0.2)
            self._emit(0x01, 0x110, 1)
            self._emit_syn()
            time.sleep(0.2)
            
            steps = 20
            dt = duration / steps
            
            # The exact travel in uinput units; each step emits the rounded cumulative target minus what was
            # already emitted, so short drags are not truncated to zero and the steps add up to the total.
            target_rel_x = (end_x - start_x) * self.input_scale_factor
            target_rel_y = (end_y - start_y) * self.input_scale_factor
            emitted_x = 0
            emitted_y = 0

            for i in range(steps):
                want_x = round(target_rel_x * (i + 1) / steps)
                want_y = round(target_rel_y * (i + 1) / steps)
                
                # Relative move
                self._emit(0x02, 0x00, want_x - emitted_x)
                self._emit(0x02, 0x01, want_y - emitted_y)
                self._emit_syn()
                
                emitted_x = want_x
                emitted_y = want_y
                time.sleep(dt)
                
            self._emit(0x01, 0x110, 0)
            self._emit_syn()
            time.sleep(0.1)
            
        except OSError as xcpt:
            errmsg = "Wayland drag_and_drop from ({}, {}) to ({}, {}) failed: {}".format(
                start_x, start_y, end_x, end_y, xcpt)
            raise InteractionError(errmsg) from xcpt

        return None
    
    def close(self) -> None:
        """
            Destroys the uinput virtual mouse device and closes its ``/dev/uinput`` descriptor.

            Calling :meth:`close` more than once is safe; calls after the first do nothing.  Once
            closed, :meth:`move_mouse`, :meth:`click` and :meth:`drag_and_drop` fall back to the
            inherited X11 (XWayland) implementations, as they do when uinput could not be set up.

            :raises: OSError when the ``/dev/uinput`` descriptor cannot be closed.
        """
        uinput_fd = self._uinput_fd
        if uinput_fd is not None:
            # Forget the descriptor before the teardown so a repeated close(), or __del__ after close(),
            # never touches a descriptor number the process may have reused.
            self._uinput_fd = None

            import fcntl
            try:
                fcntl.ioctl(uinput_fd, UI_DEV_DESTROY)
            except OSError:
                # The device may never have been created (setup failed part way) or may already be gone; the
                # kernel also destroys it when the descriptor is closed below, so the close still releases it.
                pass

            os.close(uinput_fd)
        return

    def __enter__(self) -> "WaylandGnomeWindowManagerAgent":
        """
            Returns the agent for use in a ``with`` block; :meth:`close` runs when the block exits.

            :returns: This agent.
        """
        return self

    def __exit__(self, exc_type: Optional[Type[BaseException]], exc_value: Optional[BaseException],
                 exc_tb: Optional[TracebackType]) -> bool:
        """
            Closes the agent at the end of a ``with`` block.

            :param exc_type: The type of the exception that ended the block, or None.
            :param exc_value: The exception that ended the block, or None.
            :param exc_tb: The traceback of the exception that ended the block, or None.

            :returns: False, so an exception raised inside the block is never suppressed.
        """
        self.close()
        rtnval = False
        return rtnval

    def __del__(self):
        """
            Fallback teardown for an agent that was never closed; see :meth:`close`.
        """
        try:
            self.close()
        except Exception:
            # A finalizer must never raise; it can run during interpreter shutdown when module globals
            # are already torn down.
            pass
        return
