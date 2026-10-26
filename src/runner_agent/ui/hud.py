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

    Guarantees:
    - Zero gray-screen bug: uses WINDOW_AUTOSIZE with internal frame resizing.
    - ASCII safe window title to prevent Windows GDI font encoding hangs.
    - Always-On-Top floating preview docked neatly to the screen edge.
    """
    LANE_NAMES = ["左车道", "中车道", "右车道"]

    def __init__(
        self,
        window_name: str = "Subway Surfers AI HUD [Press Q to Quit]",
        screen_w: int = 1920,
        screen_h: int = 1080,
        preview_width: int = 460
    ):
        self.window_name = window_name
        self.fps_count = 0
        self.fps_start = time.time()
        self.current_fps = 0.0
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.preview_width = preview_width
        self._window_initialized = False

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

        # 1. Draw 3D perspective guide points (cyan dots)
        if mapper is not None:
            for y_s in [0.25, 0.45, 0.65, 0.85]:
                lb, rb = mapper.get_lane_boundaries(y_s)
                py = int(y_s * h)
                lx = int(lb * w)
                rx = int(rb * w)
                cv2.circle(hud_frame, (lx, py), 5, (255, 255, 0), -1)
                cv2.circle(hud_frame, (rx, py), 5, (255, 255, 0), -1)

        # 2. Draw danger reaction line (red line)
        danger_y_pix = int(danger_threshold_y * h)
        cv2.line(hud_frame, (0, danger_y_pix), (w, danger_y_pix), (0, 0, 255), 2)

        # 3. HUD telemetry box
        box_h = 80
        cv2.rectangle(hud_frame, (4, 4), (w - 4, box_h), (20, 20, 20), -1)
        cv2.rectangle(hud_frame, (4, 4), (w - 4, box_h), (80, 80, 80), 1)

        # Threat gauges
        t = decision.lane_threats
        threat_text = f"Threat: L:[{t[0]:.2f}] C:[{t[1]:.2f}] R:[{t[2]:.2f}]"
        cv2.putText(hud_frame, threat_text, (12, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (200, 240, 255), 2)

        # Lane & Action
        curr_lane_str = ["LEFT", "CENTER", "RIGHT"][decision.target_lane] if 0 <= decision.target_lane <= 2 else "UNKNOWN"
        action_text = f"Lane: {curr_lane_str} | Action: {decision.action}"
        if decision.action != "NOOP":
            action_text += " SENT" if decision.dispatched else " NOT SENT"
        action_color = (0, 255, 0) if decision.action == "NOOP" else (0, 215, 255)
        if decision.blocked:
            action_color = (0, 0, 255)
        cv2.putText(hud_frame, action_text, (12, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.62, action_color, 2)

        # Reason & FPS
        fps = self.update_fps()
        cv2.putText(hud_frame, f"Reason: {decision.reason} | FPS: {fps:.1f}", (12, 72),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.46, (180, 180, 180), 1)

        return hud_frame

    def show(self, frame: np.ndarray) -> bool:
        """
        Displays frame in an OpenCV window safely.
        Resizes frame directly to preview_width before displaying.
        """
        h, w = frame.shape[:2]
        disp_w = self.preview_width
        disp_h = int(h * (disp_w / max(1, w)))
        disp_frame = cv2.resize(frame, (disp_w, disp_h), interpolation=cv2.INTER_LINEAR)

        if not self._window_initialized:
            cv2.namedWindow(self.window_name, cv2.WINDOW_AUTOSIZE)
            try:
                cv2.setWindowProperty(self.window_name, cv2.WND_PROP_TOPMOST, 1)
            except Exception:
                pass

            target_x = max(0, self.screen_w - disp_w - 25)
            target_y = int(self.screen_h * 0.05)
            cv2.moveWindow(self.window_name, target_x, target_y)
            self._window_initialized = True

        cv2.imshow(self.window_name, disp_frame)
        key = cv2.waitKey(2) & 0xFF
        if key == ord('q') or key == 27:
            return False
        return True

    def close(self):
        cv2.destroyAllWindows()
