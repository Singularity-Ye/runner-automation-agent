"""
Subway Surfers Tactical AR Mask (战术目镜 / 透明HUD覆盖层)
=============================================================
Directly attaches to the user's snipped game screen region.
Features:
  - 100% Transparent click-through overlay (WS_EX_LAYERED | WS_EX_TRANSPARENT).
  - Screen capture exclusion (SetWindowDisplayAffinity WDA_EXCLUDEFROMCAPTURE)
    ensures YOLO captures ONLY the pristine game underneath without feedback loops.
  - 3D holographic perspective lane guides.
  - Real-time YOLO target bounding boxes & lane threat meters.
  - Real-time autopilot toggle (F8: ON/OFF, F9: Re-snip, ESC: Exit).
"""

import ctypes
import time
import tkinter as tk
from typing import Dict, List, Optional, Tuple
import win32api
import win32con

from ..decision.perspective import PerspectiveMapper
from ..decision.subway import DecisionConfig, DecisionResult
from ..perception.schema import ObstacleEntity

TRANSPARENT_KEY = "#000001"
COLOR_CYAN = "#00E5FF"
COLOR_BLUE = "#00B0FF"
COLOR_RED = "#FF1744"
COLOR_ORANGE = "#FF9100"
COLOR_YELLOW = "#FFD600"
COLOR_GREEN = "#00E676"
COLOR_PURPLE = "#E040FB"
COLOR_WHITE = "#FFFFFF"
COLOR_BG_CARD = "#10141E"

class SubwayARMask:
    def __init__(self, region: Dict[str, int], mapper: Optional[PerspectiveMapper] = None):
        self.region = region
        self.mapper = mapper or PerspectiveMapper()
        self.width = region["width"]
        self.height = region["height"]
        self.left = region["left"]
        self.top = region["top"]

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("SubwaySurfersARMask")
        self.root.overrideredirect(True)
        self.root.geometry(f"{self.width}x{self.height}+{self.left}+{self.top}")
        self.root.wm_attributes("-topmost", True)
        self.root.attributes("-transparentcolor", TRANSPARENT_KEY)
        self.root.configure(bg=TRANSPARENT_KEY)

        self.canvas = tk.Canvas(
            self.root,
            width=self.width,
            height=self.height,
            bg=TRANSPARENT_KEY,
            highlightthickness=0
        )
        self.canvas.pack(fill="both", expand=True)

        self.root.update_idletasks()
        self._setup_win32_styles()
        self.root.deiconify()
        self.root.update()

        self.autopilot_enabled = True
        self.last_f8_state = False
        self.last_f9_state = False
        self.last_f10_state = False
        self.resnip_requested = False
        self.capture_burst_requested = False
        self.burst_banner_until = 0.0
        self.burst_banner_text = ""

    def set_status_banner(self, text: str, duration: float = 2.5) -> None:
        self.burst_banner_text = text
        self.burst_banner_until = time.monotonic() + max(0.2, float(duration))

    def _setup_win32_styles(self):
        user32 = ctypes.windll.user32
        # Use this Tk window's handle, never another instance with the same title.
        user32.GetParent.argtypes = [ctypes.c_void_p]
        user32.GetParent.restype = ctypes.c_void_p
        user32.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        user32.SetWindowDisplayAffinity.restype = ctypes.c_bool
        user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
        hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()

        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_NOACTIVATE = 0x08000000

        old_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, old_style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)

        # Exclude this window from desktop captures (e.g. BitBlt / mss)
        WDA_EXCLUDEFROMCAPTURE = 0x00000011
        if not user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE):
            self.root.destroy()
            raise RuntimeError("Windows could not exclude the AR overlay from screen capture")

    def update_region(self, region: Dict[str, int]) -> None:
        left = int(region["left"])
        top = int(region["top"])
        width = int(region["width"])
        height = int(region["height"])
        if (left, top, width, height) == (self.left, self.top, self.width, self.height):
            return
        self.region = region
        self.left, self.top, self.width, self.height = left, top, width, height
        self.root.geometry(f"{width}x{height}+{left}+{top}")
        self.canvas.config(width=width, height=height)

    def poll_hotkeys(self) -> bool:
        """
        Polls global hotkeys. Returns False if user pressed ESC to quit.
        """
        # ESC
        if win32api.GetAsyncKeyState(win32con.VK_ESCAPE) & 0x8000:
            return False

        # F8: Toggle Autopilot
        f8_down = bool(win32api.GetAsyncKeyState(win32con.VK_F8) & 0x8000)
        if f8_down and not self.last_f8_state:
            self.autopilot_enabled = not self.autopilot_enabled
            print(f"[*] [AR Mask] 自动代练状态切换: {'【已启用 ON】' if self.autopilot_enabled else '【已暂停 OFF - 纯战术透视向导】'}")
        self.last_f8_state = f8_down

        # F9: Re-snip
        f9_down = bool(win32api.GetAsyncKeyState(win32con.VK_F9) & 0x8000)
        if f9_down and not self.last_f9_state:
            self.resnip_requested = True
            return False
        self.last_f9_state = f9_down

        # F10: Manual burst capture for hard examples (e.g. brick walls / false wall boxes)
        f10_down = bool(win32api.GetAsyncKeyState(win32con.VK_F10) & 0x8000)
        if f10_down and not self.last_f10_state:
            self.capture_burst_requested = True
        self.last_f10_state = f10_down

        return True

    def render(
        self,
        entities: List[ObstacleEntity],
        decision: DecisionResult,
        fps: float = 0.0,
        latency_ms: float = 0.0
    ):
        """
        Clears and redraws all tactical AR HUD elements directly over the game screen.
        """
        c = self.canvas
        c.delete("all")

        w, h = self.width, self.height

        # 1. Holographic Corner Framing (战术目镜四角准星)
        corner_len = min(40, w // 10)
        thick = 3
        # Top-Left
        c.create_line(0, 0, corner_len, 0, fill=COLOR_CYAN, width=thick)
        c.create_line(0, 0, 0, corner_len, fill=COLOR_CYAN, width=thick)
        # Top-Right
        c.create_line(w - corner_len, 0, w, 0, fill=COLOR_CYAN, width=thick)
        c.create_line(w - 1, 0, w - 1, corner_len, fill=COLOR_CYAN, width=thick)
        # Bottom-Left
        c.create_line(0, h - 1, corner_len, h - 1, fill=COLOR_CYAN, width=thick)
        c.create_line(0, h - corner_len, 0, h - 1, fill=COLOR_CYAN, width=thick)
        # Bottom-Right
        c.create_line(w - corner_len, h - 1, w, h - 1, fill=COLOR_CYAN, width=thick)
        c.create_line(w - 1, h - corner_len, w - 1, h - 1, fill=COLOR_CYAN, width=thick)

        # 2. 3D Perspective Track Guide Lines (3D轨道透视线)
        hy = self.mapper.horizon_y * h
        ny = self.mapper.near_y * h
        lb_far, rb_far = self.mapper.get_lane_boundaries(self.mapper.horizon_y)
        lb_near, rb_near = self.mapper.get_lane_boundaries(self.mapper.near_y)

        # Outer track limits
        far_left_outer = (lb_far - (rb_far - lb_far)) * w
        near_left_outer = (lb_near - (rb_near - lb_near)) * w
        far_right_outer = (rb_far + (rb_far - lb_far)) * w
        near_right_outer = (rb_near + (rb_near - lb_near)) * w

        c.create_line(far_left_outer, hy, near_left_outer, ny, fill="#005577", width=1, dash=(4, 4))
        c.create_line(far_right_outer, hy, near_right_outer, ny, fill="#005577", width=1, dash=(4, 4))

        # Lane dividers
        c.create_line(lb_far * w, hy, lb_near * w, ny, fill=COLOR_BLUE, width=2, dash=(6, 3))
        c.create_line(rb_far * w, hy, rb_near * w, ny, fill=COLOR_BLUE, width=2, dash=(6, 3))

        # These are configurable trigger lines, not measured collision boundaries.
        config = DecisionConfig()
        for norm_y, color, label in (
            (config.lethal_trigger_y, COLOR_RED, "列车规避触发线"),
            (config.jump_trigger_y, COLOR_ORANGE, "跳跃/翻滚触发线"),
        ):
            danger_y = norm_y * h
            dl_b, dr_b = self.mapper.get_lane_boundaries(norm_y)
            c.create_line(dl_b * w - 50, danger_y, dr_b * w + 50, danger_y,
                          fill=color, width=2, dash=(4, 2))
            c.create_text(w // 2, danger_y - 10, text=label, fill=color,
                          font=("Consolas", 9, "bold"))

        # 3. Draw Detected Obstacles (高亮目标框与标签)
        for ent in entities:
            x1, y1, x2, y2 = ent.box
            cls_name = ent.name.lower()

            if ent.is_lethal:
                border_color = COLOR_RED
                box_width = 3
                badge_text = f"TRAIN ⚠️ [威胁度 {ent.confidence:.2f}]"
            elif ent.is_jump:
                border_color = COLOR_ORANGE
                box_width = 2
                badge_text = f"BARRIER ⬆ [跳跃 {ent.confidence:.2f}]"
            elif ent.is_roll:
                border_color = COLOR_PURPLE
                box_width = 2
                badge_text = f"BARRIER ⬇ [翻滚 {ent.confidence:.2f}]"
            elif "coin" in cls_name:
                border_color = COLOR_YELLOW
                box_width = 1
                badge_text = "COIN"
            else:
                border_color = COLOR_CYAN
                box_width = 2
                badge_text = f"{cls_name} [{ent.confidence:.2f}]"

            # Bounding box
            c.create_rectangle(x1, y1, x2, y2, outline=border_color, width=box_width)

            # Ground anchor dot & line
            cx = (x1 + x2) // 2
            c.create_oval(cx - 3, y2 - 3, cx + 3, y2 + 3, fill=border_color, outline=COLOR_WHITE)

            # Label badge
            c.create_text(
                x1 + 4, max(12, y1 - 8),
                anchor="w",
                text=badge_text,
                fill=border_color,
                font=("Consolas", 10, "bold")
            )

        # 4. Top Tactical HUD Dashboard (顶部战术仪表板)
        narrow = w < 900
        hud_h = 96 if narrow else 75
        c.create_rectangle(15, 10, w - 15, hud_h, fill=COLOR_BG_CARD, outline=COLOR_CYAN, width=1)

        # Sub-header: App Title + FPS
        status_mode = "⚡ AI 自动: ON" if (narrow and self.autopilot_enabled) else (
            "👁️ 向导: OFF" if narrow else (
                "⚡ [AI 自动代练: 运行中]" if self.autopilot_enabled else "👁️ [战术目镜: 纯人工向导]"
            )
        )
        mode_color = COLOR_GREEN if self.autopilot_enabled else COLOR_YELLOW

        c.create_text(
            25, 25,
            anchor="w",
            text="AR VISOR" if narrow else "SUBWAY SURFERS TACTICAL AR VISOR",
            fill=COLOR_CYAN,
            font=("Consolas", 10 if narrow else 11, "bold")
        )
        c.create_text(
            w - 25, 25,
            anchor="e",
            text=f"{fps:.1f} FPS | {latency_ms:.1f}ms | {status_mode}",
            fill=mode_color,
            font=("Consolas", 9 if narrow else 10, "bold")
        )

        # 3-Lane Threat Meters
        def threat_color(val: float) -> str:
            if val >= 0.60:
                return COLOR_RED
            if val >= 0.35:
                return COLOR_ORANGE
            return COLOR_GREEN

        lt = decision.lane_threats[0] if len(decision.lane_threats) > 0 else 0.0
        ct = decision.lane_threats[1] if len(decision.lane_threats) > 1 else 0.0
        rt = decision.lane_threats[2] if len(decision.lane_threats) > 2 else 0.0

        c.create_text(
            25, 50 if narrow else 52,
            anchor="w",
            text="威胁度: " if narrow else "轨道威胁度评估: ",
            fill=COLOR_WHITE,
            font=("Consolas", 9 if narrow else 10)
        )
        c.create_text(
            90 if narrow else 150, 50 if narrow else 52,
            anchor="w",
            text=f"左: {lt:.2f}",
            fill=threat_color(lt),
            font=("Consolas", 10 if narrow else 11, "bold")
        )
        c.create_text(
            175 if narrow else 240, 50 if narrow else 52,
            anchor="w",
            text=f"中: {ct:.2f}",
            fill=threat_color(ct),
            font=("Consolas", 10 if narrow else 11, "bold")
        )
        c.create_text(
            260 if narrow else 330, 50 if narrow else 52,
            anchor="w",
            text=f"右: {rt:.2f}",
            fill=threat_color(rt),
            font=("Consolas", 10 if narrow else 11, "bold")
        )

        # Decision Action Output
        action_map = {
            "LEFT": "⬅ 变道左轨 (LEFT)",
            "RIGHT": "➡ 变道右轨 (RIGHT)",
            "UP": "⬆ 起跳翻越 (JUMP)",
            "DOWN": "⬇ 翻滚钻越 (ROLL)",
            "NOOP": "● 巡航保持 (STAY)"
        }
        action_str = action_map.get(decision.action, decision.action)
        if decision.blocked:
            action_str = "无法安全规避，需人工干预"
        if decision.action != "NOOP":
            action_str += " [已派发]" if decision.dispatched else " [未派发]"
        action_color = COLOR_GREEN if decision.action == "NOOP" else COLOR_YELLOW
        if decision.blocked:
            action_color = COLOR_RED
        if decision.action in ("LEFT", "RIGHT", "UP", "DOWN") and (lt > 0.6 or ct > 0.6 or rt > 0.6):
            action_color = COLOR_RED

        if narrow:
            c.create_text(
                25, 76,
                anchor="w",
                text=f"指令: {action_str} [{decision.reason}]",
                fill=action_color,
                font=("Consolas", 9, "bold")
            )
        else:
            c.create_text(
                w - 25, 52,
                anchor="e",
                text=f"决策指令: {action_str}  [{decision.reason}]",
                fill=action_color,
                font=("Consolas", 11, "bold")
            )

        # 5. Bottom Hotkey Help Bar
        if self.burst_banner_text and time.monotonic() < self.burst_banner_until:
            c.create_rectangle(
                max(20, w // 2 - 140), hud_h + 8, min(w - 20, w // 2 + 140), hud_h + 34,
                fill="#1E293B", outline=COLOR_YELLOW, width=2,
            )
            c.create_text(
                w // 2, hud_h + 21,
                text=self.burst_banner_text,
                fill=COLOR_YELLOW,
                font=("Consolas", 10, "bold"),
            )

        help_text = (
            "[F8] 开关AI  |  [F9] 重框  |  [F10] 连拍砖墙/难例  |  [ESC] 退出"
            if narrow
            else "[F8] 开关AI自动代练  |  [F9] 重新框选区域  |  [F10] 一键连拍砖墙/难例  |  [ESC] 安全退出目镜"
        )
        c.create_text(
            w // 2, h - 15,
            text=help_text,
            fill="#88AABB",
            font=("Consolas", 9)
        )

        self.root.update()

    def close(self):
        try:
            self.root.destroy()
        except Exception:
            pass
