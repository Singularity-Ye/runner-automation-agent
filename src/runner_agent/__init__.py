"""
Runner Automation Agent - High-performance modular game automation framework.
"""

from .capture import MssScreenCapture
from .perception.schema import ObstacleEntity
from .perception.detector import RunnerDetector
from .decision.perspective import PerspectiveMapper
from .decision.subway import SubwayDecisionEngine, DecisionResult
from .control.keyboard import KeyboardActionController
from .ui.hud import RunnerHUD

__all__ = [
    "MssScreenCapture",
    "ObstacleEntity",
    "RunnerDetector",
    "PerspectiveMapper",
    "SubwayDecisionEngine",
    "DecisionResult",
    "KeyboardActionController",
    "RunnerHUD",
]
