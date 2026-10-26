from typing import Tuple

class PerspectiveMapper:
    """
    Handles 3D perspective projection for endless runner tracks (converging horizon lines).
    """
    def __init__(self, horizon_y: float = 0.18, near_y: float = 0.90,
                 far_left: float = 0.44, near_left: float = 0.28,
                 far_right: float = 0.56, near_right: float = 0.72):
        self.horizon_y = horizon_y
        self.near_y = near_y
        self.far_left = far_left
        self.near_left = near_left
        self.far_right = far_right
        self.near_right = near_right

    def get_lane_boundaries(self, norm_y: float) -> Tuple[float, float]:
        """
        Calculates (left_boundary_x, right_boundary_x) at normalized vertical depth y.
        """
        y_clamped = max(self.horizon_y, min(self.near_y, norm_y))
        progress = (y_clamped - self.horizon_y) / (self.near_y - self.horizon_y)
        left_b = self.far_left - progress * (self.far_left - self.near_left)
        right_b = self.far_right + progress * (self.near_right - self.far_right)
        return left_b, right_b

    def classify_lane(self, norm_x: float, norm_y: float) -> int:
        """
        Returns 0 (Left), 1 (Center), or 2 (Right).
        """
        lb, rb = self.get_lane_boundaries(norm_y)
        if norm_x < lb:
            return 0
        elif norm_x > rb:
            return 2
        else:
            return 1
