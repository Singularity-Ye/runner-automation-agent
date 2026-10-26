from typing import Dict, Optional, Tuple
import cv2
import mss
import numpy as np
import pyautogui

class MssScreenCapture:
    """
    High-performance desktop screen capture using python-mss.
    Supports preset aspect-ratio crops (for runner vertical games) or manual coordinates.
    """
    def __init__(self, region: Optional[Dict[str, int]] = None, monitor_index: int = 1):
        self.sct = mss.mss()
        self.monitor_index = monitor_index
        primary = self.sct.monitors[monitor_index]
        self.screen_w = primary["width"]
        self.screen_h = primary["height"]

        if region is not None:
            self.region = region
        else:
            # Default to full screen if no region provided
            self.region = {
                "top": 0,
                "left": 0,
                "width": self.screen_w,
                "height": self.screen_h
            }

    @property
    def width(self) -> int:
        return self.region["width"]

    @property
    def height(self) -> int:
        return self.region["height"]

    @classmethod
    def create_subway_surfers_preset(cls, mode: str = "fullscreen", monitor_index: int = 1) -> "MssScreenCapture":
        """
        Factory method for standard Subway Surfers setups.
        mode:
          - 'fullscreen': Browser maximized / Poki Fullscreen (central ~46% width)
          - 'windowed': Standard 1080p/2K window centered
          - 'interactive': Prompts user to click top-left and bottom-right
        """
        temp_sct = mss.mss()
        primary = temp_sct.monitors[monitor_index]
        sw = primary["width"]
        sh = primary["height"]

        if mode == "fullscreen":
            w = int(sw * 0.46)
            h = int(sh * 0.92)
            left = (sw - w) // 2
            top = int(sh * 0.04)
        elif mode == "windowed":
            w = int(sw * 0.42)
            h = int(sh * 0.82)
            left = (sw - w) // 2
            top = int(sh * 0.10)
        elif mode == "interactive":
            print("\n[!] 自定义定位模式：")
            input(" -> 请将鼠标移动到游戏画面的【左上角】，按回车...")
            p1 = pyautogui.position()
            input(" -> 请将鼠标移动到游戏画面的【右下角】，按回车...")
            p2 = pyautogui.position()
            left = min(p1.x, p2.x)
            top = min(p1.y, p2.y)
            w = abs(p2.x - p1.x)
            h = abs(p2.y - p1.y)
        else:
            w, h, left, top = sw, sh, 0, 0

        region = {"top": top, "left": left, "width": w, "height": h}
        return cls(region=region, monitor_index=monitor_index)

    def grab(self) -> np.ndarray:
        """
        Captures the defined region and returns a BGR numpy array.
        """
        raw = self.sct.grab(self.region)
        return cv2.cvtColor(np.array(raw), cv2.COLOR_BGRA2BGR)

    def close(self):
        if self.sct:
            self.sct.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
