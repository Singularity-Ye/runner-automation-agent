"""Separate high-altitude travel from ordinary jumps and supported roofs."""
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class MovementState:
    phase: str
    scene_changed: bool = False


class MovementEstimator:
    def __init__(self):
        self.phase = 'ground'
        self.previous_height = None

    def observe(self, *, height=None, grounded=None, powerups=None, roof=None):
        valid_height = isinstance(height, (int, float)) and math.isfinite(height)
        old = self.phase
        modes = powerups or {}
        active = modes.get('jetpack') is True or modes.get('pogo') is True
        falling = valid_height and self.previous_height is not None and height < self.previous_height-1
        supported_roof = (valid_height and height <= 50 and
                          self.previous_height is not None and abs(height-self.previous_height) < .5
                          and isinstance(roof, dict) and roof.get('source') == 'browser-physics-v1'
                          and roof.get('can_jump') is True and roof.get('jumping') is False)
        if active or valid_height and height >= 60:
            self.phase = 'descent' if falling else 'flight'
        elif old != 'ground':
            self.phase = 'ground' if grounded is True or supported_roof else 'descent'
        if valid_height:
            self.previous_height = height
        return MovementState(self.phase, (old == 'ground') != (self.phase == 'ground'))
