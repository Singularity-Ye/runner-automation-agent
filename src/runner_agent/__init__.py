"""Public components, loaded on demand so core logic and --help need no GUI."""

from importlib import import_module

_EXPORTS = {
    "MssScreenCapture": ".capture.screen",
    "PlaywrightBrowserSession": ".capture.playwright_browser",
    "ObstacleEntity": ".perception.schema",
    "RunnerDetector": ".perception.detector",
    "PerspectiveMapper": ".decision.perspective",
    "SubwayDecisionEngine": ".decision.subway",
    "DecisionResult": ".decision.models",
    "DecisionConfig": ".decision.models",
    "KeyboardActionController": ".control.keyboard",
    "AdbTouchController": ".control.adb_touch",
    "RunnerHUD": ".ui.hud",
    "LiveStreamBroadcaster": ".ui.stream_server",
    "SubwayARMask": ".ui.ar_mask",
}
__all__ = list(_EXPORTS)


def __getattr__(name):
    if name not in _EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(_EXPORTS[name], __name__), name)
    globals()[name] = value
    return value
