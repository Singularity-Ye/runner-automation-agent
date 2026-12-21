import ctypes
import ctypes.wintypes as wt
import sys
import time

_ARROW_VK = {
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
}

_INPUT_KEYBOARD = 1
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wt.WORD),
        ("wScan", wt.WORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wt.LONG),
        ("dy", wt.LONG),
        ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wt.DWORD),
        ("wParamL", wt.WORD),
        ("wParamH", wt.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", _MOUSEINPUT),
        ("ki", _KEYBDINPUT),
        ("hi", _HARDWAREINPUT),
    ]


class _INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wt.DWORD),
        ("union", _INPUT_UNION),
    ]


def _win32_send_key(key: str, *, hold_seconds: float = 0.035) -> None:
    """Send a hardware-scancode extended arrow key press via Win32 SendInput."""
    vk = _ARROW_VK.get(key.lower())
    if vk is None:
        import pyautogui
        pyautogui.press(key)
        return
    user32 = ctypes.windll.user32
    scan = user32.MapVirtualKeyW(vk, 0)
    down = _INPUT(
        type=_INPUT_KEYBOARD,
        union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=_KEYEVENTF_EXTENDEDKEY, time=0, dwExtraInfo=0)),
    )
    up = _INPUT(
        type=_INPUT_KEYBOARD,
        union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=_KEYEVENTF_EXTENDEDKEY | _KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)),
    )
    if user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(_INPUT)) != 1:
        raise OSError(f"SendInput keydown failed for {key!r}")
    time.sleep(hold_seconds)
    if user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(_INPUT)) != 1:
        raise OSError(f"SendInput keyup failed for {key!r}")


class KeyboardActionController:
    """
    Translates high-level decisions (UP, DOWN, LEFT, RIGHT) into physical key events
    with strict cooldown debouncing to prevent erratic key spam.
    """
    def __init__(self, cooldown_seconds: float = 0.22, *, press=None, clock=time.monotonic):
        self.cooldown_seconds = cooldown_seconds
        self.last_action_time = float('-inf')
        self._clock = clock
        if press is None:
            if sys.platform == "win32":
                press = _win32_send_key
            else:
                import pyautogui
                pyautogui.PAUSE = 0.01
                press = pyautogui.press
        self._press = press

    def execute(self, action: str) -> bool:
        """
        Executes action if cooldown has elapsed. Returns True if action was sent.
        """
        if action == "NOOP":
            return False

        now = self._clock()
        if now - self.last_action_time < self.cooldown_seconds:
            return False

        if action == "UP":
            self._press("up")
            self.last_action_time = now
            return True
        elif action == "DOWN":
            self._press("down")
            self.last_action_time = now
            return True
        elif action == "LEFT":
            self._press("left")
            self.last_action_time = now
            return True
        elif action == "RIGHT":
            self._press("right")
            self.last_action_time = now
            return True
        elif action == "DOUBLE_LEFT":
            self._press("left")
            time.sleep(0.06)
            self._press("left")
            self.last_action_time = now + 0.12
            return True
        elif action == "DOUBLE_RIGHT":
            self._press("right")
            time.sleep(0.06)
            self._press("right")
            self.last_action_time = now + 0.12
            return True

        return False
