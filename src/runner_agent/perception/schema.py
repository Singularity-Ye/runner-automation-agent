from dataclasses import dataclass
from typing import Tuple

@dataclass
class ObstacleEntity:
    name: str
    cls_id: int
    confidence: float
    box: Tuple[int, int, int, int]  # x1, y1, x2, y2 in pixels
    norm_bottom_y: float
    norm_center_x: float
    norm_w: float
    is_lethal: bool
    is_jump: bool
    is_roll: bool
    track_id: int | None = None
    is_coin: bool = False
    is_player: bool = False
    is_mushroom: bool = False
    is_powerup: bool = False
