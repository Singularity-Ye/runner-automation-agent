import json
import time
from pathlib import Path
from typing import Dict, Optional, Tuple
import cv2
import mss
import numpy as np
import pyautogui

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent.parent.parent / "runner_roi_config.json"

class MssScreenCapture:
    """
    High-performance desktop screen capture using python-mss.
    Supports preset aspect-ratio crops, visual mouse snip selection,
    and persistent ROI configuration.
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
    def load_saved_roi(cls, config_path: Path | str = DEFAULT_CONFIG_PATH) -> Optional[Dict[str, int]]:
        cfg_file = Path(config_path)
        if cfg_file.is_file():
            try:
                data = json.loads(cfg_file.read_text(encoding="utf-8"))
                if all(k in data for k in ("left", "top", "width", "height")):
                    return data
            except Exception:
                pass
        return None

    @classmethod
    def save_roi(cls, region: Dict[str, int], config_path: Path | str = DEFAULT_CONFIG_PATH):
        cfg_file = Path(config_path)
        try:
            cfg_file.write_text(json.dumps(region, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            print(f"[!] 保存 ROI 配置失败: {e}")

    @classmethod
    def visual_snip_selection(cls, monitor_index: int = 1, config_path: Path | str = DEFAULT_CONFIG_PATH) -> "MssScreenCapture":
        """
        Interactive visual ROI snip tool (like WeChat / Snipaste):
        Gives a 3-second countdown to switch to the game, captures the monitor,
        pops up the fullscreen image for the user to drag-select, and confirms with SPACE/ENTER.
        """
        print("\n" + "=" * 65)
        print(" [!] 准备框选：请在 3 秒内点击切换到浏览器【地铁跑酷】游戏画面！")
        print("=" * 65)

        # Try to minimize terminal on Windows if applicable
        try:
            import ctypes
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
        except Exception:
            pass

        for i in range(3, 0, -1):
            print(f"    >>> {i} 秒后定格截屏...")
            time.sleep(1.0)

        print("[+] 正在截屏定格... 请在弹出的画面中【按住鼠标左键】拉框圈住游戏跑道，按【空格】或【回车】确认！\n")
        
        temp_sct = mss.mss()
        primary = temp_sct.monitors[monitor_index]
        shot = temp_sct.grab(primary)
        full_frame = cv2.cvtColor(np.array(shot), cv2.COLOR_BGRA2BGR)
        temp_sct.close()

        win_title = "Drag mouse to select game track area, then press SPACE/ENTER to confirm"
        cv2.namedWindow(win_title, cv2.WINDOW_NORMAL)
        try:
            cv2.setWindowProperty(win_title, cv2.WND_PROP_TOPMOST, 1)
        except Exception:
            pass
        cv2.resizeWindow(win_title, primary["width"], primary["height"])
        cv2.moveWindow(win_title, 0, 0)

        rect = cv2.selectROI(win_title, full_frame, showCrosshair=True, fromCenter=False)
        cv2.destroyWindow(win_title)

        x, y, w, h = rect
        if w > 30 and h > 30:
            region = {"left": int(x), "top": int(y), "width": int(w), "height": int(h)}
            cls.save_roi(region, config_path)
            print(f"[+] 框选成功并已保存！Left={x}, Top={y}, Width={w}, Height={h}")
            return cls(region=region, monitor_index=monitor_index)
        else:
            print("[!] 框选取消或范围过小，自动回退到居中默认画幅。")
            return cls.create_subway_surfers_preset(mode="windowed", monitor_index=monitor_index)

    @classmethod
    def create_subway_surfers_preset(cls, mode: str = "fullscreen", monitor_index: int = 1) -> "MssScreenCapture":
        temp_sct = mss.mss()
        primary = temp_sct.monitors[monitor_index]
        sw = primary["width"]
        sh = primary["height"]
        temp_sct.close()

        if mode == "fullscreen":
            # For 16:9 / 16:10 fullscreen Poki: central tracks are ~50% width
            w = int(sw * 0.48)
            h = int(sh * 0.90)
            left = (sw - w) // 2
            top = int(sh * 0.05)
        elif mode == "windowed":
            w = int(sw * 0.45)
            h = int(sh * 0.82)
            left = (sw - w) // 2
            top = int(sh * 0.10)
        else:
            w, h, left, top = sw, sh, 0, 0

        region = {"top": top, "left": left, "width": w, "height": h}
        return cls(region=region, monitor_index=monitor_index)

    def grab(self) -> np.ndarray:
        raw = self.sct.grab(self.region)
        return cv2.cvtColor(np.array(raw), cv2.COLOR_BGRA2BGR)

    def close(self):
        if self.sct:
            self.sct.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
