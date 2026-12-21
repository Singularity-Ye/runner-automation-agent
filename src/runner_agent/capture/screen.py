import json
import time
from pathlib import Path
from typing import Dict, Optional, Tuple
import cv2
import mss
import numpy as np
import pyautogui

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent.parent.parent / "runner_roi_config.json"

_TERMINAL_WINDOW_CLASSES = frozenset({"CASCADIA_HOSTING_WINDOW_CLASS", "ConsoleWindowClass"})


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

    @staticmethod
    def _select_mumu_viewport(
        parent_rect: Tuple[int, int, int, int],
        child_rects: list[Tuple[int, int, int, int]],
    ) -> Dict[str, int]:
        px1, py1, px2, py2 = parent_rect
        pw = max(1, px2 - px1)
        ph = max(1, py2 - py1)
        best_child = None
        best_area = 0
        for cx1, cy1, cx2, cy2 in child_rects:
            cw = cx2 - cx1
            ch = cy2 - cy1
            if cw >= pw * 0.85 and ch >= ph * 0.82 and (cy1 - py1) >= 20:
                area = cw * ch
                if area > best_area:
                    best_area = area
                    best_child = (cx1, cy1, cw, ch)
        if best_child is not None:
            left, top, width, height = best_child
            return {"left": int(left), "top": int(top), "width": int(width), "height": int(height)}

        top_bar = max(36, round(ph * 0.044))
        side_pad = 2 if pw > 200 else 0
        return {
            "left": int(px1 + side_pad),
            "top": int(py1 + top_bar),
            "width": int(max(100, pw - side_pad * 2)),
            "height": int(max(100, ph - top_bar - side_pad)),
        }

    @staticmethod
    def _should_skip_mumu_candidate(
        title: str,
        rect: Tuple[int, int, int, int],
        *,
        has_child_viewport: bool,
    ) -> bool:
        """Filter out non-game windows and the bare landscape MuMu launcher hub."""
        low = (title or "").strip().lower()
        if not low or any(
            bad in low
            for bad in (
                "tactical ar mask",
                "dataset collector",
                "powershell",
                "cmd.exe",
                "aetheric",
                "antigravity",
                "visual studio",
            )
        ):
            return True
        if not any(
            tok in low
            for tok in ("mumu", "subway surfers", "地铁跑酷", "地鐵跑酷", "熊出没", "熊大快跑", "boonie")
        ):
            return True
        w = rect[2] - rect[0]
        h = rect[3] - rect[1]
        if w < 250 or h < 350:
            return True
        # The MuMu launcher hub ("MuMu模拟器") is landscape even if its webview child fills the client area.
        return title.strip() == "MuMu模拟器" and w > h

    @staticmethod
    def _rank_mumu_candidate(
        title: str,
        rect: Tuple[int, int, int, int],
        *,
        uncovered_hits: int,
        has_child_viewport: bool,
        z_rank: int,
    ) -> Tuple[int, int, int, int, int, int]:
        w = max(1, rect[2] - rect[0])
        h = max(1, rect[3] - rect[1])
        low = title.lower()
        is_portrait = 1 if h > w else 0
        has_mumu_tag = 1 if ("mumu" in low or "安卓" in low or "device" in low) else 0
        return (
            1 if uncovered_hits > 0 else 0,
            uncovered_hits,
            1 if has_child_viewport else 0,
            is_portrait,
            has_mumu_tag,
            -z_rank,
        )

    @classmethod
    def _find_mumu_window_with_hwnd(cls) -> Optional[Tuple[Dict[str, int], int]]:
        """Locate the visible, uncovered MuMu / Subway Surfers game window and crop out its top bar."""
        try:
            import ctypes
            import ctypes.wintypes as wt
            import win32con
            import win32gui
        except Exception:
            return None
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

        user32 = ctypes.windll.user32
        dwmapi = getattr(ctypes.windll, "dwmapi", None)

        def _is_cloaked(hwnd: int) -> bool:
            if dwmapi is None:
                return False
            cloaked = wt.DWORD(0)
            res = dwmapi.DwmGetWindowAttribute(
                wt.HWND(hwnd), 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
            )
            return res == 0 and bool(cloaked.value)

        z_order = {}
        cur = win32gui.GetTopWindow(0)
        idx = 0
        while cur:
            z_order[cur] = idx
            idx += 1
            cur = win32gui.GetWindow(cur, win32con.GW_HWNDNEXT)

        candidates = []

        def _enum_top(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd) or _is_cloaked(hwnd):
                return
            try:
                cls_name = win32gui.GetClassName(hwnd) or ""
            except Exception:
                cls_name = ""
            if cls_name in _TERMINAL_WINDOW_CLASSES:
                return
            title = (win32gui.GetWindowText(hwnd) or "").strip()
            rect = win32gui.GetWindowRect(hwnd)
            w = rect[2] - rect[0]
            h = rect[3] - rect[1]
            if cls._should_skip_mumu_candidate(title, rect, has_child_viewport=True):
                return

            child_rects = []

            def _enum_child(child_hwnd, _):
                if win32gui.IsWindowVisible(child_hwnd):
                    child_rects.append(win32gui.GetWindowRect(child_hwnd))

            try:
                win32gui.EnumChildWindows(hwnd, _enum_child, None)
            except Exception:
                child_rects = []

            l, t, _, _ = rect
            sample_pts = [
                (int(l + w * 0.50), int(t + h * 0.35)),
                (int(l + w * 0.50), int(t + h * 0.65)),
                (int(l + w * 0.25), int(t + h * 0.50)),
                (int(l + w * 0.75), int(t + h * 0.50)),
                (int(l + w * 0.85), int(t + h * 0.20)),
            ]
            uncovered = 0
            for sx, sy in sample_pts:
                pt_hwnd = user32.WindowFromPoint(wt.POINT(sx, sy))
                if pt_hwnd:
                    root_hwnd = user32.GetAncestor(pt_hwnd, 2)  # GA_ROOT
                    if root_hwnd == hwnd:
                        uncovered += 1

            has_child = any(
                (cx2 - cx1) >= w * 0.85 and (cy2 - cy1) >= h * 0.82 and (cy1 - t) >= 20
                for cx1, cy1, cx2, cy2 in child_rects
            )
            if cls._should_skip_mumu_candidate(title, rect, has_child_viewport=has_child):
                return
            z_rank = z_order.get(hwnd, 99999)
            score = cls._rank_mumu_candidate(
                title, rect,
                uncovered_hits=uncovered,
                has_child_viewport=has_child,
                z_rank=z_rank,
            )
            candidates.append((score, hwnd, title, rect, child_rects, uncovered, has_child))

        win32gui.EnumWindows(_enum_top, None)
        if not candidates:
            return None
        for score, hwnd, title, rect, _, uncovered, has_child in candidates:
            print(
                f"[MUMU-SCAN] hwnd={hwnd} title={title!r} rect={rect} "
                f"uncovered={uncovered}/5 child={has_child}"
            )
        candidates.sort(key=lambda item: item[0], reverse=True)
        _, hwnd, title, parent_rect, child_rects, _, _ = candidates[0]

        region = cls._select_mumu_viewport(parent_rect, child_rects)
        print(f"[+] 自动锁定模拟器窗口: {title!r} -> {region}")
        return region, hwnd

    @classmethod
    def find_mumu_window_region(cls) -> Optional[Dict[str, int]]:
        res = cls._find_mumu_window_with_hwnd()
        return None if res is None else res[0]

    @classmethod
    def from_mumu_window(
        cls, monitor_index: int = 1, config_path: Path | str = DEFAULT_CONFIG_PATH
    ) -> Optional["MssScreenCapture"]:
        found = cls._find_mumu_window_with_hwnd()
        if found is None:
            return None
        region, hwnd = found
        cls.save_roi(region, config_path)
        inst = cls(region=region, monitor_index=monitor_index)
        inst._mumu_parent_hwnd = hwnd
        return inst

    def refresh_mumu_window(self) -> bool:
        """Update capture region if the tracked MuMu window moved or resized."""
        hwnd = getattr(self, "_mumu_parent_hwnd", None)
        if not hwnd:
            return False
        try:
            import win32gui
            if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
                return False
            parent_rect = win32gui.GetWindowRect(hwnd)
            child_rects = []

            def _enum_child(child_hwnd, _):
                if win32gui.IsWindowVisible(child_hwnd):
                    child_rects.append(win32gui.GetWindowRect(child_hwnd))

            try:
                win32gui.EnumChildWindows(hwnd, _enum_child, None)
            except Exception:
                child_rects = []
            new_region = self._select_mumu_viewport(parent_rect, child_rects)
        except Exception:
            return False
        if new_region != self.region:
            self.region = new_region
            return True
        return False

    def is_mumu_window_visible(self) -> bool:
        """Return False when the tracked MuMu window is minimized or mostly covered."""
        hwnd = getattr(self, "_mumu_parent_hwnd", None)
        if not hwnd:
            return True
        try:
            import ctypes
            import ctypes.wintypes as wt
            import win32gui

            if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
                return False
            user32 = ctypes.windll.user32
            l = int(self.region["left"])
            t = int(self.region["top"])
            w = int(self.region["width"])
            h = int(self.region["height"])
            pts = (
                (int(l + w * 0.50), int(t + h * 0.35)),
                (int(l + w * 0.50), int(t + h * 0.65)),
                (int(l + w * 0.25), int(t + h * 0.50)),
                (int(l + w * 0.75), int(t + h * 0.50)),
                (int(l + w * 0.50), int(t + h * 0.85)),
            )
            uncovered = 0
            for sx, sy in pts:
                pt_hwnd = user32.WindowFromPoint(wt.POINT(sx, sy))
                if pt_hwnd and user32.GetAncestor(pt_hwnd, 2) == hwnd:
                    uncovered += 1
            return uncovered >= 3
        except Exception:
            return True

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
