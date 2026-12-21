"""Three-lane wooden boardwalk ground projection for Bear Run."""
from __future__ import annotations

import math
import time
from typing import Tuple

import cv2
import numpy as np


class BoardwalkMapper:
    """Projects normalized detections onto Bear Run's 3 boardwalk lanes (0=left, 1=mid, 2=right)."""

    def __init__(
        self,
        horizon_y: float = 0.225,
        far_x: float = 0.50,
        near_left: float = 0.25,
        near_right: float = 0.75,
        *,
        ready_timeout_seconds: float = 0.45,
    ) -> None:
        self.horizon_y = float(horizon_y)
        self.near_y = 1.0
        self.far_x = float(far_x)
        self.near_left = float(near_left)
        self.near_right = float(near_right)
        self._active_left = float(near_left)
        self._active_right = float(near_right)
        self.ready_timeout_seconds = max(0.05, float(ready_timeout_seconds))
        self._last_good_at: float | None = None
        self._quality = 0.0

    def get_lane_boundaries(self, norm_y: float) -> Tuple[float, float]:
        y = max(self.horizon_y, min(self.near_y, float(norm_y)))
        t = (y - self.horizon_y) / max(1e-4, self.near_y - self.horizon_y)
        left = self.far_x + t * (self.near_left - self.far_x)
        right = self.far_x + t * (self.near_right - self.far_x)
        return left, right

    def classify_lane(self, norm_x: float, norm_y: float) -> int:
        left, right = self.get_lane_boundaries(norm_y)
        return 0 if norm_x < left else 2 if norm_x > right else 1

    def occupied_lanes(self, norm_x: float, norm_y: float, norm_w: float) -> tuple[int, ...]:
        """Project horizontal box footprint onto Bear Run lanes 0/1/2 without curb bleed."""
        primary = self.classify_lane(norm_x, norm_y)
        if norm_w <= 0:
            return (primary,)
        lo, hi = norm_x - norm_w / 2.0, norm_x + norm_w / 2.0
        left, right = self.get_lane_boundaries(norm_y)
        center_w = max(0.04, right - left)
        # Bear Run's left/right boardwalk curbs sit outside screen at near_y; cap outer span to ~1.35x center lane.
        outer_lo = left - center_w * 1.35
        outer_hi = right + center_w * 1.35
        intervals = ((outer_lo, left), (left, right), (right, outer_hi))
        min_overlap = min(center_w * 0.20, max(0.02, norm_w * 0.30))
        hits = tuple(
            lane
            for lane, (a, b) in enumerate(intervals)
            if (min(hi, b) - max(lo, a) >= min_overlap) or lane == primary
        )
        return hits or (primary,)

    def is_ready(self, now: float | None = None) -> bool:
        if self._last_good_at is None:
            return False
        now = time.monotonic() if now is None else now
        return (now - self._last_good_at) <= self.ready_timeout_seconds

    def update(self, frame: np.ndarray, *, observed_lane: int | None = None, now: float | None = None) -> bool:
        """Fit boardwalk plank dividers and horizon vanishing point via Hough lines."""
        now = time.monotonic() if now is None else now
        self._quality = 0.0
        if frame is None or frame.size == 0:
            return False
        h, w = frame.shape[:2]
        if w > 480:
            small = cv2.resize(frame, (480, round(h * 480 / w)))
            sh, sw = small.shape[:2]
        else:
            small, sh, sw = frame, h, w

        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        ed = cv2.Canny(gray, 45, 120)
        ed[: int(sh * 0.36)] = 0
        lines = cv2.HoughLinesP(ed, 1, np.pi / 180, 22, minLineLength=sh * 0.10, maxLineGap=16)
        if lines is None:
            return False

        rows = []
        for x1, y1, x2, y2 in lines.reshape(-1, 4):
            if abs(y2 - y1) < sh * 0.08:
                continue
            slope = (x2 - x1) * sh / (y2 - y1) / sw
            inter = x1 / sw - slope * y1 / sh
            if abs(slope) < 1.5 and -0.35 < (slope + inter) < 1.35:
                rows.append((slope, inter, min(float(np.hypot(x2 - x1, y2 - y1)) / sh, 0.6)))
        if len(rows) < 4:
            return False

        data = np.array(sorted(rows, key=lambda r: -r[2])[:60])
        a, b, weights = data.T
        ii, jj = np.triu_indices(len(data), 1)
        den = a[ii] - a[jj]
        valid = abs(den) > 0.25
        yy = (b[jj[valid]] - b[ii[valid]]) / den[valid]
        xx = a[ii[valid]] * yy + b[ii[valid]]
        valid = (yy > 0.10) & (yy < 0.35) & (xx > 0.34) & (xx < 0.66)
        xx, yy = xx[valid], yy[valid]
        if not len(xx):
            return False

        residual = abs(xx[:, None] - a[None, :] * yy[:, None] - b)
        scores = np.maximum(0.0, 1.0 - residual / 0.015) @ weights
        best = int(np.argmax(scores))
        vx, vy = float(xx[best]), float(yy[best])
        inliers = residual[best] < 0.022
        if int(inliers.sum()) < 3:
            return False

        near = a[inliers] + b[inliers]
        # Camera stays centered on the active lane (~[0.24, 0.76] at y=1.0), then observed_lane shifts to L1.
        centers = np.linspace(0.42, 0.58, 17)
        lane_ws = np.linspace(0.44, 0.58, 15)
        c_grid, lw_grid = np.meshgrid(centers, lane_ws)
        c_flat, lw_flat = c_grid.ravel(), lw_grid.ravel()
        slots = c_flat[:, None] + lw_flat[:, None] * np.array([-0.5, 0.5])
        dist = np.min(abs(slots[:, :, None] - near[None, None, :]), axis=2)
        support = np.maximum(0.0, 1.0 - dist / 0.045).sum(axis=1)
        prior_pen = abs(c_flat - 0.50) * 0.25 + abs(lw_flat - 0.52) * 0.15
        bi = int(np.argmax(support - prior_pen))
        if support[bi] < 0.95:
            return False

        c_best, lw_best = float(c_flat[bi]), float(lw_flat[bi])
        alpha = 0.45 if self._last_good_at is not None else 1.0
        self.horizon_y = alpha * vy + (1.0 - alpha) * self.horizon_y
        self.far_x = alpha * vx + (1.0 - alpha) * self.far_x
        self._active_left = alpha * (c_best - 0.5 * lw_best) + (1.0 - alpha) * self._active_left
        self._active_right = alpha * (c_best + 0.5 * lw_best) + (1.0 - alpha) * self._active_right
        self.apply_lane(1 if observed_lane is None else int(observed_lane))
        self._last_good_at = now
        self._quality = float(support[bi] / 2.0)
        return True

    def apply_lane(self, lane: int, *, only_if_calibrated: bool = False) -> None:
        """Project current camera-centered lane bounds to L1 boundaries for the given ego lane (0/1/2)."""
        if only_if_calibrated and self._last_good_at is None:
            return
        lw_s = max(0.25, self._active_right - self._active_left)
        lane_i = max(0, min(2, int(lane)))
        if lane_i == 0:
            lw_side = min(0.62, max(0.52, lw_s * 1.05))
            self.near_left = min(0.68, max(0.58, self._active_right - 0.02))
            self.near_right = self.near_left + lw_side
        elif lane_i == 2:
            lw_side = min(0.62, max(0.52, lw_s * 1.05))
            self.near_right = max(0.32, min(0.42, self._active_left + 0.02))
            self.near_left = self.near_right - lw_side
        else:
            self.near_left = self._active_left
            self.near_right = self._active_right
