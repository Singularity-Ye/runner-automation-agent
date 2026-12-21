"""Shared decision configuration and output contract; no runtime dependencies."""

from dataclasses import dataclass, field

@dataclass(frozen=True)
class DecisionConfig:
    lane_danger_limit: float = 0.40
    lethal_trigger_y: float = 0.45
    jump_trigger_y: float = 0.68
    roll_trigger_y: float = 0.68
    # Live 20261027: dual barrier was seen at .564, then collision before .68.
    dual_barrier_trigger_y: float = 0.58
    jump_seconds: float = 0.65
    roll_seconds: float = 0.55
    lane_change_seconds: float = 0.30
    obstacle_memory_seconds: float = 0.30
    barrier_memory_seconds: float = 0.65
    threat_decay_seconds: float = 0.15
    # Short-horizon screen motion compensates frame age, not world-space physics.
    input_lead_seconds: float = 0.12
    max_prediction_y: float = 0.12
    max_frame_age_seconds: float = 0.30
    camera_motion_limit: float = 0.08  # normalized projected coordinates per second
    uncertain_lethal_confirmation_seconds: float = .15
    single_lane_lethal_confirmation_seconds: float = .06
    roof_min_height: float = 30.0  # this game's standing roof height is about 34.6
    lethal_contact_y: float = .60
    escape_margin_seconds: float = .35
    coin_chase_enabled: bool = False
    coin_max_lane_threat: float = 0.15
    coin_max_any_threat: float = 1.0
    coin_min_y: float = 0.34
    coin_max_y: float = 0.85
    coin_switch_min_gain: float = 1.5
    coin_cooldown_seconds: float = 0.70
    player_min_confidence: float = 0.50
    allow_corridor_barrier_vertical: bool = False
    allow_double_lane_escape: bool = False
    allow_vertical_during_lateral: bool = False


@dataclass
class DecisionResult:
    action: str
    reason: str
    target_lane: int
    lane_threats: list[float]
    source_lane: int = 1
    obstacle_id: int | None = None
    dispatched: bool | None = None
    blocked: bool = False
    lane_ttc: list[float | None] = field(default_factory=list)
