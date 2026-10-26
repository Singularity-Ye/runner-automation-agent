import time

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
