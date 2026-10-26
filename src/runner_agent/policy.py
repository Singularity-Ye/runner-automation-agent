from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class Action(str, Enum):
    NONE = "none"
    LEFT = "left"
    RIGHT = "right"
    JUMP = "jump"
    ROLL = "roll"


@dataclass(frozen=True)
class Detection:
    """One object detection with normalized xyxy coordinates in [0, 1]."""

    class_name: str
    confidence: float
    xyxy: tuple[float, float, float, float]

    @property
    def center_x(self) -> float:
        return (self.xyxy[0] + self.xyxy[2]) / 2

    @property
    def bottom_y(self) -> float:
        return self.xyxy[3]


@dataclass(frozen=True)
class Advice:
    action: Action
    current_lane: int | None
    target_lane: int | None
    reason: str
    hazard_class: str | None = None


@dataclass(frozen=True)
class PolicyConfig:
    # Approximate screen-space centers ordered left, middle, right.
    lane_centers: tuple[float, float, float] = (1 / 6, 0.5, 5 / 6)
    # A detection is considered actionable when its box reaches this normalized Y.
    trigger_line: float = 0.76
    player_class: str = "character"
    jump_class: str = "jump-barrier"
    roll_class: str = "roll-barrier"
    # Obstacles with no jump/roll mapping are treated as lane blockers.
    blocker_classes: tuple[str, ...] = ("train", "wall-left", "wall-right")


class LanePolicy:
    """Rule-based single-frame advisor; emits advice and never sends input."""

    def __init__(self, config: PolicyConfig | None = None) -> None:
        self.config = config or PolicyConfig()
        if len(self.config.lane_centers) != 3:
            raise ValueError("lane_centers must contain left, middle, and right centers")
        if not 0 < self.config.trigger_line < 1:
            raise ValueError("trigger_line must be between 0 and 1")

    def _lane(self, x: float) -> int:
        return min(range(3), key=lambda lane: abs(x - self.config.lane_centers[lane]))

    def advise(self, detections: Iterable[Detection]) -> Advice:
        items = list(detections)
        players = [item for item in items if item.class_name == self.config.player_class]
        if not players:
            return Advice(Action.NONE, None, None, "未检测到玩家，暂不建议动作")

        player = max(players, key=lambda item: item.confidence)
        current_lane = self._lane(player.center_x)
        hazards = [
            item for item in items
            if item.class_name != self.config.player_class
            and item.class_name not in ("coin",)
            and item.bottom_y >= self.config.trigger_line
        ]
        by_lane: dict[int, list[Detection]] = {0: [], 1: [], 2: []}
        for hazard in hazards:
            by_lane[self._lane(hazard.center_x)].append(hazard)

        current_hazards = by_lane[current_lane]
        if not current_hazards:
            return Advice(Action.NONE, current_lane, current_lane, "当前车道未发现进入触发线的障碍")

        hazard = max(current_hazards, key=lambda item: item.bottom_y)
        if hazard.class_name == self.config.jump_class:
            return Advice(Action.JUMP, current_lane, current_lane, "当前车道近距障碍建议跳跃", hazard.class_name)
        if hazard.class_name == self.config.roll_class:
            return Advice(Action.ROLL, current_lane, current_lane, "当前车道近距障碍建议下滑", hazard.class_name)

        is_blocker = hazard.class_name in self.config.blocker_classes
        if is_blocker:
            candidates = [lane for lane in (current_lane - 1, current_lane + 1)
                          if 0 <= lane < 3 and not by_lane[lane]]
            if candidates:
                # Prefer the closest open lane; ties resolve to the left.
                target_lane = min(candidates, key=lambda lane: (abs(lane - current_lane), lane))
                action = Action.LEFT if target_lane < current_lane else Action.RIGHT
                return Advice(action, current_lane, target_lane, "当前车道被障碍占据，建议切换到空车道", hazard.class_name)
            return Advice(Action.NONE, current_lane, None, "相邻车道也有近距障碍，无法确认安全换道", hazard.class_name)

        return Advice(Action.NONE, current_lane, current_lane,
                      f"未配置障碍类别 {hazard.class_name!r} 的动作映射", hazard.class_name)
