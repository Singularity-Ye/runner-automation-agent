import time
from typing import List, Optional
import cv2
import numpy as np

from ..decision.perspective import PerspectiveMapper
from ..decision.subway import DecisionResult

class RunnerHUD:
    """
    OpenCV-based visual telemetry overlay (HUD).
    Draws 3D perspective track guidelines, lane danger thresholds,
    real-time multi-lane threat scores, and AI decision rationale.

    Supports:
    - Always-On-Top (置顶悬浮，绝不被全屏浏览器遮挡)
    - Auto-docking to left/right screen margins (充分利用竖屏游戏两侧空白区域)
    """
    LANE_NAMES = ["左车道", "中车道", "右车道"]

    def __init__(
        self,
        window_name: str = "Subway Surfers AI HUD (按 Q 键退出)",
        topmost: bool = True,
        auto_dock: str = "right",  # "right", "left", or "none"
        screen_w: int = 1920,
        screen_h: int = 1080
    ):
        self.window_name = window_name
        self.fps_count = 0
        self.fps_start = time.time()
        self.current_fps = 0.0
        self.topmost = topmost
        self.auto_dock = auto_dock
        self.screen_w = screen_w
        self.screen_h = screen_h
        self._window_initialized = False

    def _setup_window(self):
        cv2.namedWindow(self.window_name, cv2.WINDOW_NORMAL)
        if self.topmost:
            try:
                cv2.setWindowProperty(self.window_name, cv2.WND_PROP_TOPMOST, 1)
            except Exception:
                pass

        if self.auto_dock in ("right", "left"):
            # Compute a nice vertical HUD preview size on the side
            target_w = max(380, int(self.screen_w * 0.26))
            target_h = max(600, int(self.screen_h * 0.85))
            target_y = int(self.screen_h * 0.06)

            if self.auto_dock == "right":
                target_x = max(0, self.screen_w - target_w - 20)
            else:
                target_x = 20

            cv2.resizeWindow(self.window_name, target_w, target_h)
            cv2.moveWindow(self.window_name, target_x, target_y)

        self._window_initialized = True

    def update_fps(self) -> float:
        self.fps_count += 1
        now = time.time()
        if now - self.fps_start >= 1.0:
            self.current_fps = self.fps_count / (now - self.fps_start)
            self.fps_count = 0
            self.fps_start = now
        return self.current_fps

    def render(
        self,
        base_frame: np.ndarray,
        decision: DecisionResult,
        mapper: Optional[PerspectiveMapper] = None,
        danger_threshold_y: float = 0.48
    ) -> np.ndarray:
        """
        Overlays guidelines, threat gauges, and status text on the frame.
        """
        hud_frame = base_frame.copy()
        h, w = hud_frame.shape[:2]

        # 1. Draw 3D perspective guide points
        if mapper is not None:
            for y_s in [0.25, 0.45, 0.65, 0.85]:
                lb, rb = mapper.get_lane_boundaries(y_s)
                py = int(y_s * h)
                lx = int(lb * w)
                rx = int(rb * w)
                cv2.circle(hud_frame, (lx, py), 4, (255, 255, 0), -1)
                cv2.circle(hud_frame, (rx, py), 4, (255, 255, 0), -1)

        # 2. Draw danger reaction line
        danger_y_pix = int(danger_threshold_y * h)
        cv2.line(hud_frame, (0, danger_y_pix), (w, danger_y_pix), (0, 0, 255), 1)

        # 3. HUD telemetry box
        box_h = 78
        cv2.rectangle(hud_frame, (5, 5), (w - 5, box_h), (25, 25, 25), -1)

        # Threat gauge text
        threats = decision.lane_threats
        threat_text = f"威胁度 -> 左:[{threats[0]:.2f}] 中:[{threats[1]:.2f}] 右:[{threats[2]:.2f}]"
        cv2.putText(hud_frame, threat_text, (15, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (200, 240, 255), 1)

        # Current lane & Action text
        curr_lane_str = self.LANE_NAMES[decision.target_lane] if 0 <= decision.target_lane <= 2 else "未知"
        status_text = f"当前: {curr_lane_str} | 动作: {decision.action}"
        action_color = (0, 255, 0) if decision.action == "NOOP" else (0, 220, 255)
        cv2.putText(hud_frame, status_text, (15, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.60, action_color, 2)

        # Rationale & FPS
        fps = self.update_fps()
        cv2.putText(hud_frame, f"原因: {decision.reason} | FPS: {fps:.1f}", (15, 69),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (180, 180, 180), 1)

        return hud_frame

    def show(self, frame: np.ndarray) -> bool:
        """
        Displays frame in OpenCV window. Returns True to continue, False if 'q' is pressed.
        """
        if not self._window_initialized:
            self._setup_window()

        cv2.imshow(self.window_name, frame)
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q') or key == 27:
            return False
        return True

    def close(self):
        cv2.destroyAllWindows()
