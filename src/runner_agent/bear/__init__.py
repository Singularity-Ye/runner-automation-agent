"""Dedicated Bear Run perception-to-action modules decoupled from Subway Surfers."""

from .boardwalk import BoardwalkMapper
from .planner import (
    BearDecision,
    BearPlannerConfig,
    BearRunPlanner,
    observe_bear_airborne,
    observe_bear_lane,
)
from .timing_learner import BearTimingLearner, TimingProfile
from .screen_state import (
    HOME_START_TAP,
    REVIVE_GIVEUP_TAP,
    SCORE_RESTART_TAP,
    classify_bear_screen,
)

__all__ = [
    "BearDecision",
    "BearPlannerConfig",
    "BearRunPlanner",
    "BearTimingLearner",
    "BoardwalkMapper",
    "HOME_START_TAP",
    "REVIVE_GIVEUP_TAP",
    "SCORE_RESTART_TAP",
    "TimingProfile",
    "classify_bear_screen",
    "observe_bear_airborne",
    "observe_bear_lane",
]
