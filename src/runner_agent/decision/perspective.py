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
                 near_left=0.375, far_right=0.5, near_right=0.625,
                 *, ready_timeout_seconds: float = 0.35):
        self.horizon_y = horizon_y
        self.near_y = near_y
        self.far_left = far_left
        self.near_left = near_left
        self.far_right = far_right
        self.near_right = near_right
        self.ready_timeout_seconds = max(0.05, float(ready_timeout_seconds))
        self._visual_mode = False
        self.is_portrait = False
        self._last_good_at = None
        self._quality = 0.0
        self._source = 'static'
        self._vanishing = None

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
        # Roofs and oblique train sides protrude beyond their ground footprint.
        # A few pixels over a divider must not make one train block all tracks.
        minimum_overlap = max(norm_width * .25, (right-left) * .10)
        return tuple(lane for lane, (a, b) in enumerate(intervals)
                     if min(hi, b) - max(lo, a) >= minimum_overlap or lane == primary)

    def is_ready(self, now=None) -> bool:
        if not self._visual_mode:
            return True  # Explicit static geometry remains usable by offline callers.
        now = time.monotonic() if now is None else now
        return self._last_good_at is not None and now - self._last_good_at <= self.ready_timeout_seconds

    def diagnostics(self) -> dict:
        return {"visual": self._visual_mode, "source": self._source, "quality": round(self._quality, 3),
                "horizon_y": round(self.horizon_y, 4),
                "far_left": round(self.far_left, 4), "far_right": round(self.far_right, 4),
                "near_left": round(self.near_left, 4), "near_right": round(self.near_right, 4)}

    def apply_projection(self, boundaries, *, now=None):
        """Calibrate the same mapper from a capture adapter's camera projection."""
        if isinstance(boundaries, dict):
            boundaries = boundaries['boundaries']
        lines = []
        for points in boundaries:
            p, q = points
            values = (p['x'], p['y'], q['x'], q['y'])
            if not all(math.isfinite(v) for v in values) or abs(p['y']-q['y']) < .001:
                raise ValueError('Invalid projected road points')
            slope = (p['x']-q['x'])/(p['y']-q['y'])
            lines.append((slope, p['x']-slope*p['y']))
        if len(lines) != 2 or abs(lines[0][0]-lines[1][0]) < .001:
            raise ValueError('Projected road dividers must converge')
        a, b = lines[0]
        c, d = lines[1]
        horizon = (d-b)/(a-c)
        if not -1 < horizon < .8 or not 0 < (c+d)-(a+b) < 2:
            raise ValueError('Projected road geometry is outside usable range')
        self.horizon_y, self.near_y = horizon, 1.0
        self.far_left = self.far_right = a*horizon+b
        self.near_left, self.near_right = a+b, c+d
        self._visual_mode, self._source, self._quality = True, 'camera', 1.0
        self._last_good_at = time.monotonic() if now is None else now
        if self._vanishing is not None:
            vx, vy, measured_at = self._vanishing
            # The rendered track bends away from the ideal camera's straight
            # ground plane. Keep the camera's near geometry and correct its
            # far endpoint with actual image evidence.
            if (0 <= self._last_good_at-measured_at <= .35 and
                    abs(vx-self.far_left) < .15 and abs(vy-self.horizon_y) < .10):
                self.far_left = self.far_right = vx
                self._source = 'camera+rails'

    def update(self, frame, *, now=None, observed_lane=None) -> bool:
        """Fit existing OpenCV line detections to a three-track rail pattern.

        Failed fits retain a previous calibration for at most 350ms. They never
        silently turn an unobserved destination into a safe lane.
        """
        import cv2
        import numpy as np

        now = time.monotonic() if now is None else now
        self._visual_mode = True
        self._source = 'rails'
        self._quality = 0.0
        if frame is None or frame.size == 0:
            return False
        h, w = frame.shape[:2]
        portrait = w < h
        self.is_portrait = portrait
        if w > 640:
            frame = cv2.resize(frame, (640, round(h * 640 / w)))
            h, w = frame.shape[:2]
        calibrated_portrait = portrait and self._last_good_at is not None
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        def _extract_rows(low_t: int, high_t: int, top_frac: float, min_len_frac: float, min_dy_frac: float):
            ed = cv2.Canny(gray, low_t, high_t)
            ed[:int(h * top_frac)] = 0
            found = cv2.HoughLinesP(
                ed, 1, np.pi / 180, 25,
                minLineLength=h * min_len_frac,
                maxLineGap=12,
            )
            if found is None:
                return []
            out = []
            mdy = h * min_dy_frac
            for x1, y1, x2, y2 in found.reshape(-1, 4):
                if abs(y2 - y1) < mdy:
                    continue
                slope = (x2 - x1) * h / (y2 - y1) / w
                intercept = x1 / w - slope * y1 / h
                if abs(slope) < 1.5 and -0.35 < slope + intercept < 1.35:
                    out.append((slope, intercept, min(float(np.hypot(x2 - x1, y2 - y1)) / h, 0.6)))
            return out

        min_rows = 5 if calibrated_portrait else 8
        rows = _extract_rows(
            70, 150, 0.48,
            0.10 if calibrated_portrait else 0.15,
            0.08 if calibrated_portrait else 0.12,
        )
        if calibrated_portrait and len(rows) < min_rows:
            rows = _extract_rows(35, 95, 0.40, 0.07, 0.05)
        if len(rows) < min_rows:
            return False
        data = np.array(sorted(rows, key=lambda r: -r[2])[:80])
        a, b, weights = data.T
        ii, jj = np.triu_indices(len(data), 1)
        den = a[ii] - a[jj]
        valid = abs(den) > 0.2
        yy = (b[jj[valid]] - b[ii[valid]]) / den[valid]
        xx = a[ii[valid]] * yy + b[ii[valid]]
        if portrait:
            valid = (yy > 0.02) & (yy < 0.45) & (xx > 0.22) & (xx < 0.78)
        else:
            valid = (yy > 0.08) & (yy < 0.40) & (xx > 0.1) & (xx < 0.9)
        xx, yy = xx[valid], yy[valid]
        if not len(xx):
            return False
        residual = abs(xx[:, None] - a[None, :] * yy[:, None] - b)
        scores = np.maximum(0, 1 - residual / 0.015) @ weights
        best = int(np.argmax(scores))
        vx, vy = float(xx[best]), float(yy[best])
        inliers = residual[best] < 0.02
        if int(inliers.sum()) < min_rows:
            return False
        self._vanishing = vx, vy, now
        near = a[inliers] + b[inliers]

        # Pairwise rail spacing is 40% of lane pitch in this game's track mesh.
        if portrait:
            rail_near = near[(near >= 0.02) & (near <= 0.98)]
            if rail_near.size < 2:
                return False
            expected_pitch = max(0.42, min(0.65, 0.30 * (h / w)))
            centers, pitches = np.meshgrid(
                np.linspace(0.18, 0.82, 65),
                np.linspace(expected_pitch * 0.80, min(0.85, expected_pitch * 1.25), 41),
            )
        else:
            rail_near = near
            centers, pitches = np.meshgrid(np.linspace(0.10, 0.85, 76),
                                            np.linspace(0.20, 0.45, 51))
        centers, pitches = centers.ravel(), pitches.ravel()
        rail_offsets = (
            np.array([-1.28, -0.72, -0.28, 0.28, 0.72, 1.28])
            if portrait
            else np.array([-1.2, -.8, -.2, .2, .8, 1.2])
        )
        slots = centers[:, None] + pitches[:, None] * rail_offsets
        distance = np.min(abs(slots[:, :, None] - rail_near[None, None, :]), axis=2)
        if portrait:
            in_bounds = (slots >= 0.02) & (slots <= 0.98)
            support = np.where(in_bounds, np.maximum(0, 1 - distance / 0.04), 0.0)
            hit_counts = ((distance < 0.04) & in_bounds).sum(axis=1)
        else:
            support = np.maximum(0, 1 - distance / 0.04)
            hit_counts = (distance < 0.04).sum(axis=1)
        score = support.sum(axis=1)
        previous_center = (self.near_left + self.near_right) / 2
        previous_pitch = self.near_right - self.near_left
        if portrait:
            score -= abs(centers - vx) * .25 + abs(pitches - expected_pitch) * .10
        else:
            score -= abs(centers - previous_center) * .25 + abs(pitches - previous_pitch) * .25
        if self._last_good_at is not None:
            max_shift = 0.28 if portrait else max(.04, min(.25, (now - self._last_good_at) * .8))
            score[abs(centers - previous_center) > max_shift] = -1
        if observed_lane is not None:
            # The browser reports the settled player's world lane. Its camera
            # keeps the avatar near the center; this resolves repeated rail aliases.
            score[abs(centers + pitches * (observed_lane-1) - .5) > .06] = -1
        if portrait:
            vx_tol = 0.30 if calibrated_portrait else 0.08
            score[(hit_counts < 3) & ~((hit_counts >= 2) & (abs(centers - vx) <= vx_tol))] = -1
        best = int(np.argmax(score))
        if portrait:
            if score[best] < 1.5 or int(hit_counts[best]) < 2:
                return False
        else:
            minimum, count = (3.6, 4) if observed_lane is not None else (4.5, 5)
            if score[best] < minimum or int(hit_counts[best]) < count:
                return False
        center, pitch = float(centers[best]), float(pitches[best])
        alpha = 1.0 if self._last_good_at is None else .65
        self.horizon_y = alpha * vy + (1-alpha) * self.horizon_y
        self.far_left = self.far_right = alpha * vx + (1-alpha) * self.far_left
        self.near_y = 1.0
        self.near_left = alpha * (center-pitch/2) + (1-alpha) * self.near_left
        self.near_right = alpha * (center+pitch/2) + (1-alpha) * self.near_right
        self._last_good_at = now
        self._quality = float(support[best].sum() / max(1, int(in_bounds[best].sum())) if portrait else support[best].mean())
        return True
