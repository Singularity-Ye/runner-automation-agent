"""
Runner Automation Agent - High-performance modular game automation framework.
"""

from .capture.screen import MssScreenCapture
from .capture.playwright_browser import PlaywrightBrowserSession
from .perception.schema import ObstacleEntity
from .perception.detector import RunnerDetector
from .decision.perspective import PerspectiveMapper
from .decision.subway import SubwayDecisionEngine, DecisionResult
from .control.keyboard import KeyboardActionController
from .ui.hud import RunnerHUD
from .ui.stream_server import LiveStreamBroadcaster
from .ui.ar_mask import SubwayARMask

__all__ = [
    "MssScreenCapture",
    "PlaywrightBrowserSession",
    "ObstacleEntity",
    "RunnerDetector",
    "PerspectiveMapper",
    "SubwayDecisionEngine",
    "DecisionResult",
    "KeyboardActionController",
    "RunnerHUD",
    "LiveStreamBroadcaster",
    "SubwayARMask",
]
