"""Three-lane ground projection, calibrated from visible rails with OpenCV.

The six-rail template is fitted to the current image, so the vanishing point
and near-road center can move with bends and camera tracking. It is not a
world-space reconstruction or an obstacle classifier.
"""

import math
import time
from typing import Tuple


class PerspectiveMapper:
    def __init__(self, horizon_y=0.22, near_y=1.0, far_left=0.5,
                 near_left=0.375, far_right=0.5, near_right=0.625):
        self.horizon_y = horizon_y
        self.near_y = near_y
        self.far_left = far_left
        self.near_left = near_left
        self.far_right = far_right
        self.near_right = near_right
        self._visual_mode = False
        self._last_good_at = None
        self._quality = 0.0

    def get_lane_boundaries(self, norm_y: float) -> Tuple[float, float]:
        y = max(self.horizon_y, min(self.near_y, norm_y))
        t = (y - self.horizon_y) / (self.near_y - self.horizon_y)
        return (self.far_left + t * (self.near_left - self.far_left),
                self.far_right + t * (self.near_right - self.far_right))

    def classify_lane(self, norm_x: float, norm_y: float) -> int:
        left, right = self.get_lane_boundaries(norm_y)
        return 0 if norm_x < left else 2 if norm_x > right else 1

    def occupied_lanes(self, norm_x: float, norm_y: float, norm_width: float) -> tuple[int, ...]:
        """Conservative box footprint for destination checks, not ego-lane inference."""
        primary = self.classify_lane(norm_x, norm_y)
        if norm_width <= 0:
            return (primary,)
        lo, hi = norm_x - norm_width / 2, norm_x + norm_width / 2
        left, right = self.get_lane_boundaries(norm_y)
        intervals = ((-math.inf, left), (left, right), (right, math.inf))
        return tuple(lane for lane, (a, b) in enumerate(intervals)
                     if min(hi, b) - max(lo, a) > 1e-6 or lane == primary)

    def is_ready(self, now=None) -> bool:
        if not self._visual_mode:
            return True  # Explicit static geometry remains usable by offline callers.
        now = time.monotonic() if now is None else now
        return self._last_good_at is not None and now - self._last_good_at <= 0.35

    def diagnostics(self) -> dict:
        return {"visual": self._visual_mode, "quality": round(self._quality, 3),
                "horizon_y": round(self.horizon_y, 4),
                "far_left": round(self.far_left, 4), "far_right": round(self.far_right, 4),
                "near_left": round(self.near_left, 4), "near_right": round(self.near_right, 4)}

    def update(self, frame, *, now=None) -> bool:
        """Fit existing OpenCV line detections to a three-track rail pattern.

        Failed fits retain a previous calibration for at most 350ms. They never
        silently turn an unobserved destination into a safe lane.
        """
        import cv2
        import numpy as np

        now = time.monotonic() if now is None else now
        self._visual_mode = True
        self._quality = 0.0
        if frame is None or frame.size == 0:
            return False
        h, w = frame.shape[:2]
        if w > 640:
            frame = cv2.resize(frame, (640, round(h * 640 / w)))
            h, w = frame.shape[:2]
        edges = cv2.Canny(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), 70, 150)
        edges[:int(h * 0.48)] = 0
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180, 25,
                               minLineLength=h * 0.15, maxLineGap=12)
        if lines is None:
            return False
        rows = []
        for x1, y1, x2, y2 in lines.reshape(-1, 4):
            if abs(y2 - y1) < h * 0.12:
                continue
            a = (x2 - x1) * h / (y2 - y1) / w
            b = x1 / w - a * y1 / h
            if abs(a) < 1.5 and -0.35 < a + b < 1.35:
                rows.append((a, b, min(float(np.hypot(x2-x1, y2-y1)) / h, 0.6)))
        if len(rows) < 8:
            return False
        data = np.array(sorted(rows, key=lambda r: -r[2])[:80])
        a, b, weights = data.T
        ii, jj = np.triu_indices(len(data), 1)
        den = a[ii] - a[jj]
        valid = abs(den) > 0.2
        yy = (b[jj[valid]] - b[ii[valid]]) / den[valid]
        xx = a[ii[valid]] * yy + b[ii[valid]]
        valid = (yy > 0.08) & (yy < 0.40) & (xx > 0.1) & (xx < 0.9)
        xx, yy = xx[valid], yy[valid]
        if not len(xx):
            return False
        residual = abs(xx[:, None] - a[None, :] * yy[:, None] - b)
        scores = np.maximum(0, 1 - residual / 0.015) @ weights
        best = int(np.argmax(scores))
        vx, vy = float(xx[best]), float(yy[best])
        inliers = residual[best] < 0.02
        if int(inliers.sum()) < 8:
            return False
        near = a[inliers] + b[inliers]

        # Pairwise rail spacing is 40% of lane pitch in this game's track mesh.
        centers, pitches = np.meshgrid(np.linspace(0.10, 0.85, 76),
                                        np.linspace(0.20, 0.45, 51))
        centers, pitches = centers.ravel(), pitches.ravel()
        slots = centers[:, None] + pitches[:, None] * np.array([-1.2, -.8, -.2, .2, .8, 1.2])
        distance = np.min(abs(slots[:, :, None] - near[None, None, :]), axis=2)
        support = np.maximum(0, 1 - distance / 0.04)
        score = support.sum(axis=1)
        previous_center = (self.near_left + self.near_right) / 2
        previous_pitch = self.near_right - self.near_left
        score -= abs(centers - previous_center) * .25 + abs(pitches - previous_pitch) * .25
        if self._last_good_at is not None:
            max_shift = max(.04, min(.25, (now - self._last_good_at) * .8))
            score[abs(centers - previous_center) > max_shift] = -1
        best = int(np.argmax(score))
        if score[best] < 4.5 or int((distance[best] < .04).sum()) < 5:
            return False
        center, pitch = float(centers[best]), float(pitches[best])
        alpha = 1.0 if self._last_good_at is None else .65
        self.horizon_y = alpha * vy + (1-alpha) * self.horizon_y
        self.far_left = self.far_right = alpha * vx + (1-alpha) * self.far_left
        self.near_y = 1.0
        self.near_left = alpha * (center-pitch/2) + (1-alpha) * self.near_left
        self.near_right = alpha * (center+pitch/2) + (1-alpha) * self.near_right
        self._last_good_at = now
        self._quality = float(support[best].mean())
        return True
