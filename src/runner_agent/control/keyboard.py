import time
import pyautogui

class KeyboardActionController:
    """
    Translates high-level decisions (UP, DOWN, LEFT, RIGHT) into physical key events
    with strict cooldown debouncing to prevent erratic key spam.
    """
    def __init__(self, cooldown_seconds: float = 0.22):
        self.cooldown_seconds = cooldown_seconds
        self.last_action_time = 0.0
        pyautogui.PAUSE = 0.01

    def execute(self, action: str) -> bool:
        """
        Executes action if cooldown has elapsed. Returns True if action was sent.
        """
        if action == "NOOP":
            return False

        now = time.time()
        if now - self.last_action_time < self.cooldown_seconds:
            return False

        if action == "UP":
            pyautogui.press("up")
            self.last_action_time = now
            return True
        elif action == "DOWN":
            pyautogui.press("down")
            self.last_action_time = now
            return True
        elif action == "LEFT":
            pyautogui.press("left")
            self.last_action_time = now
            return True
        elif action == "RIGHT":
            pyautogui.press("right")
            self.last_action_time = now
            return True
        elif action == "DOUBLE_LEFT":
            pyautogui.press("left")
            time.sleep(0.06)
            pyautogui.press("left")
            self.last_action_time = now + 0.12
            return True
        elif action == "DOUBLE_RIGHT":
            pyautogui.press("right")
            time.sleep(0.06)
            pyautogui.press("right")
            self.last_action_time = now + 0.12
            return True

        return False
