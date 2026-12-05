
from abc import ABC, abstractmethod
from typing import Any, List

# The characters that carry meaning in the :meth:`WindowManagerAgent.send_keys` grammar: the modifiers
# ('%' Alt, '^' Control, '+' Shift) and the opening brace of a '{TOKEN}'.  A closing brace outside a token
# is already typed literally.
SEND_KEYS_SPECIAL_CHARACTERS = ('%', '^', '+', '{')


def escape_send_keys(text: str) -> str:
    """
        Escapes literal text for :meth:`WindowManagerAgent.send_keys`, so every character of ``text`` is typed
        as itself instead of being read as a modifier or a '{TOKEN}'.

        :param text: The literal text to type.

        :returns: The text with each special character wrapped in braces ('+' becomes '{+}', '{' becomes '{{}').
    """
    escaped_parts = []
    for char in text:
        if char in SEND_KEYS_SPECIAL_CHARACTERS:
            escaped_parts.append("{" + char + "}")
        else:
            escaped_parts.append(char)

    rtnval = "".join(escaped_parts)
    return rtnval


class AccessibilityAgent(ABC):
    """
    Abstract base class for interacting with the Accessibility layer (e.g., AT-SPI).
    """

    def close(self) -> None:
        """
            Releases operating-system resources held by the agent.  Calling :meth:`close` more than once is safe.
            Agents that hold no such resources do nothing; agents that do (for example the Wayland agent's
            virtual input device) override this.
        """
        return

    @abstractmethod
    def get_root(self) -> Any:
        pass

    @abstractmethod
    def get_application_by_name(self, name: str) -> Any:
        pass

    @abstractmethod
    def get_role(self, element: Any) -> Any:
        pass

    @abstractmethod
    def get_role_name(self, element: Any) -> str:
        pass

    @abstractmethod
    def get_name(self, element: Any) -> str:
        pass

    @abstractmethod
    def get_text(self, element: Any) -> str:
        pass
        
    @abstractmethod
    def get_children(self, element: Any) -> List[Any]:
        pass
        
    @abstractmethod
    def get_states(self, element: Any) -> List[Any]:
        pass

    @abstractmethod
    def do_action(self, element: Any, action_index: int) -> bool:
        pass

    @abstractmethod
    def get_value(self, element: Any) -> float:
        """
            Returns the numeric value of a value-bearing element such as a
            slider or progress bar.
        """
        pass

    @abstractmethod
    def set_value(self, element: Any, value: float) -> None:
        """
            Sets the numeric value of a value-bearing element such as a slider.
        """
        pass

class WindowManagerAgent(ABC):
    """
    Abstract base class for interacting with the Window Manager (e.g., X11, Wayland).
    """

    def close(self) -> None:
        """
            Releases operating-system resources held by the agent.  Calling :meth:`close` more than once is safe.
            Agents that hold no such resources do nothing; agents that do (for example the Wayland agent's
            virtual input device) override this.
        """
        return

    

    @abstractmethod
    def get_active_window(self) -> Any:
        pass

    @abstractmethod
    def get_all_windows(self) -> List[Any]:
        pass

    @abstractmethod
    def get_default_display(self) -> Any:
        pass

    @abstractmethod
    def focus_window(self, window_name: str) -> bool:
        pass

    @abstractmethod
    def send_keys(self, window: Any, keys: str) -> None:
        pass
        
    @abstractmethod
    def click(self, x: int, y: int) -> None:
         pass

    @abstractmethod
    def drag_and_drop(self, start_x: int, start_y: int, end_x: int, end_y: int, duration: float = 0.5) -> None:
         pass

    @abstractmethod
    def move_mouse(self, x: int, y: int) -> None:
         pass

    @abstractmethod
    def get_displays(self) -> List[dict]:
        """
        Returns a list of dictionaries describing connected displays.
        Each dict should contain: id, x, y, width, height, primary (bool).
        """
        pass

    @abstractmethod
    def get_desktops(self) -> List[dict]:
        """
        Returns a list of dictionaries describing desktops/workspaces.
        Each dict should contain: id, name, is_active (bool).
        """
        pass

class DesktopAgent(ABC):
    """
    Abstract base class for interacting with the Desktop Environment (e.g., GNOME, KDE).
    """
    @abstractmethod
    def launch_app(self, command: str) -> Any:
        pass
