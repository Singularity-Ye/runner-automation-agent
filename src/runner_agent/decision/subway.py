"""Conservative three-lane decisions with explicit input acknowledgement.

Obstacle layout is never evidence of the player's lane. Without a player
observation, current_lane is an estimate based on successfully dispatched inputs.
"""

import math
import time
from collections import deque
from dataclasses import dataclass, field

from ..perception.schema import ObstacleEntity
from .perspective import PerspectiveMapper


@dataclass(frozen=True)
class DecisionConfig:
    lane_danger_limit: float = 0.40
    lethal_trigger_y: float = 0.45
    jump_trigger_y: float = 0.68
    roll_trigger_y: float = 0.68
    jump_seconds: float = 0.65
    roll_seconds: float = 0.55
    lane_change_seconds: float = 0.30
    obstacle_memory_seconds: float = 0.30
    threat_decay_seconds: float = 0.15
    # Short-horizon screen motion compensates frame age, not world-space physics.
    input_lead_seconds: float = 0.08
    max_prediction_y: float = 0.12
    max_frame_age_seconds: float = 0.30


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


@dataclass
class _Approach:
    """Nearest encounter of a given class in one lane; not a full tracker."""

    ident: int
    bottom_y: float
    last_seen: float
    handled: bool = False
    samples: deque = field(default_factory=lambda: deque(maxlen=6))

    @property
    def velocity(self) -> float:
        if len(self.samples) < 2:
            return 0.0
        t0, y0 = self.samples[0]
        t1, y1 = self.samples[-1]
        return max(0.0, (y1 - y0) / (t1 - t0)) if t1 - t0 >= 0.04 else 0.0


class SubwayDecisionEngine:
    PLAYER_CLASSES = {"character", "player", "boy"}

    def __init__(self, mapper: PerspectiveMapper | None = None,
                 config: DecisionConfig | None = None, initial_lane: int = 1):
        self.mapper = mapper or PerspectiveMapper()
        self.config = config or DecisionConfig()
        self.reset(initial_lane)

    def reset(self, initial_lane: int = 1):
        if initial_lane not in (0, 1, 2):
            raise ValueError("initial_lane must be 0, 1, or 2")
        self.current_lane = initial_lane
        self.smooth_threats = [0.0, 0.0, 0.0]
        self.airborne_until = 0.0
        self.lane_locked_until = 0.0
        self._lethal_until = [-math.inf] * 3
        self._primary_lethal_until = [-math.inf] * 3
        self._last_evaluation = None
        self._approaches: dict[tuple[int, str], _Approach] = {}
        self._next_id = 0
        self._proposal: DecisionResult | None = None

    def _observe_lane(self, entities, observed_lane):
        if observed_lane is not None:
            if observed_lane not in (0, 1, 2):
                raise ValueError("observed_lane must be 0, 1, or 2")
            self.current_lane = observed_lane
            return
        players = [e for e in entities if e.name in self.PLAYER_CLASSES
                   and e.confidence >= 0.5 and e.norm_bottom_y >= 0.50]
        if players:
            player = max(players, key=lambda e: e.confidence)
            # Use the player's ground plane even while the sprite is jumping.
            self.current_lane = self.mapper.classify_lane(
                player.norm_center_x, self.mapper.near_y)

    def _update_approaches(self, by_lane, sample_at):
        nearest = {}
        for lane, items in by_lane.items():
            for obs in items:
                key = (lane, obs.name)
                if key not in nearest or obs.norm_bottom_y > nearest[key].norm_bottom_y:
                    nearest[key] = obs
        for key, obs in nearest.items():
            old = self._approaches.get(key)
            # A receding nearest object indicates the next obstacle in that lane.
            if (old is None or sample_at - old.last_seen > self.config.obstacle_memory_seconds
                    or obs.norm_bottom_y < old.bottom_y - 0.12):
                self._next_id += 1
                old = _Approach(self._next_id, obs.norm_bottom_y, sample_at)
                self._approaches[key] = old
            if not old.samples or sample_at > old.last_seen:
                old.samples.append((sample_at, obs.norm_bottom_y))
            old.bottom_y = obs.norm_bottom_y
            old.last_seen = sample_at
        self._approaches = {
            k: v for k, v in self._approaches.items()
            if sample_at - v.last_seen <= self.config.obstacle_memory_seconds
        }

    def evaluate(self, entities: list[ObstacleEntity], *, observed_lane: int | None = None,
                 captured_at: float | None = None, now: float | None = None,
                 frame=None) -> DecisionResult:
        now = time.monotonic() if now is None else now
        sample_at = now if captured_at is None else min(now, captured_at)
        self._proposal = None
        if now - sample_at > self.config.max_frame_age_seconds:
            return DecisionResult("NOOP", "画面已过期，等待新帧", self.current_lane,
                                  list(self.smooth_threats), self.current_lane)
        if frame is not None:
            self.mapper.update(frame, now=sample_at)
        if not self.mapper.is_ready(now):
            return DecisionResult("NOOP", "轨道几何不足，等待清晰画面", self.current_lane,
                                  list(self.smooth_threats), self.current_lane, blocked=True)
        self._observe_lane(entities, observed_lane)
        by_lane: dict[int, list[ObstacleEntity]] = {0: [], 1: [], 2: []}
        risk_by_lane: dict[int, list[ObstacleEntity]] = {0: [], 1: [], 2: []}
        for obs in entities:
            if obs.is_lethal or obs.is_jump or obs.is_roll:
                lane = self.mapper.classify_lane(obs.norm_center_x, obs.norm_bottom_y)
                by_lane[lane].append(obs)
                for occupied in self.mapper.occupied_lanes(
                        obs.norm_center_x, obs.norm_bottom_y, obs.norm_w):
                    risk_by_lane[occupied].append(obs)
        self._update_approaches(by_lane, sample_at)

        raw = [0.0, 0.0, 0.0]
        for lane, items in risk_by_lane.items():
            if any(o.is_lethal for o in items):
                self._lethal_until[lane] = now + self.config.obstacle_memory_seconds
            if any(o.is_lethal for o in by_lane[lane]):
                self._primary_lethal_until[lane] = now + self.config.obstacle_memory_seconds
            for obs in items:
                if obs.norm_bottom_y < 0.30:
                    continue
                depth = min(1.0, (obs.norm_bottom_y - 0.30) / 0.40)
                score = 0.45 + 0.55 * depth if obs.is_lethal else min(0.70, 0.20 + 0.50 * depth)
                raw[lane] = max(raw[lane], score)
        dt = 0.0 if self._last_evaluation is None else max(0.0, now - self._last_evaluation)
        decay = math.exp(-dt / self.config.threat_decay_seconds)
        # Never decay below an obstacle that is still visible, including equal scores.
        self.smooth_threats = [max(r, old * decay) for r, old in zip(raw, self.smooth_threats)]
        self._last_evaluation = now
        threats = [round(t, 3) for t in self.smooth_threats]
        lethal = [now <= until for until in self._lethal_until]
        safe = [not lethal[lane] and self.smooth_threats[lane] < self.config.lane_danger_limit
                for lane in range(3)]
        # A side train's long box can overlap center in the image without being
        # a center obstacle. Occupancy vetoes destinations; primary lanes drive actions.
        corridor = not safe[0] and not safe[2] and now > self._primary_lethal_until[1]

        def result(action, reason, target=None, encounter=None, blocked=False):
            d = DecisionResult(action, reason, self.current_lane if target is None else target,
                               threats, self.current_lane,
                               encounter.ident if encounter is not None else None,
                               blocked=blocked)
            if action != "NOOP":
                self._proposal = d
            return d

        if now < self.lane_locked_until:
            return result("NOOP", "等待变道稳定，禁止连续横跳")
        if corridor and self.current_lane != 1:
            return result("NOOP", "两侧封闭，车道待确认；禁止横向动作", blocked=True)

        def due(obs):
            encounter = self._approaches[(self.current_lane, obs.name)]
            line = (self.config.lethal_trigger_y if obs.is_lethal else
                    self.config.roll_trigger_y if obs.is_roll else self.config.jump_trigger_y)
            compensation = min(self.config.max_prediction_y, encounter.velocity *
                               (max(0.0, now - sample_at) + self.config.input_lead_seconds))
            return obs.norm_bottom_y + compensation >= line

        current = by_lane[self.current_lane]
        approaching_trains = [o for o in current if o.is_lethal and due(o)]
        if approaching_trains:
            # A lethal object may only cause a safe adjacent change, never UP/DOWN.
            candidates = [lane for lane in (self.current_lane - 1, self.current_lane + 1)
                          if 0 <= lane <= 2 and safe[lane] and not corridor]
            if candidates:
                target = min(candidates, key=lambda lane: (self.smooth_threats[lane], lane))
                return result("LEFT" if target < self.current_lane else "RIGHT",
                              "前方列车：切向已检查的相邻空道", target)
            return result("NOOP", "前方列车且无安全变道；无刹车动作，需人工干预", blocked=True)

        if now < self.airborne_until:
            return result("NOOP", "等待跳跃/翻滚完成")
        barriers = [o for o in current if not o.is_lethal and due(o)]
        if barriers:
            obs = max(barriers, key=lambda o: o.norm_bottom_y)
            encounter = self._approaches[(self.current_lane, obs.name)]
            if encounter.handled:
                return result("NOOP", "当前障碍已处理，等待通过")
            return result("DOWN" if obs.is_roll else "UP",
                          ("中路走廊保持：" if corridor else "") + f"处理近距障碍 {obs.name}",
                          encounter=encounter)
        return result("NOOP", "中路走廊锁定，等待障碍进入动作窗口" if corridor else "保持车道，等待动作窗口")

    def acknowledge(self, decision: DecisionResult, sent: bool, *, now: float | None = None) -> bool:
        """Commit an estimate only after dispatch. This does not prove game acceptance."""
        decision.dispatched = bool(sent)
        if decision is not self._proposal:
            return False
        self._proposal = None
        if not sent:
            return False
        now = time.monotonic() if now is None else now
        if decision.action in ("LEFT", "RIGHT"):
            self.current_lane = decision.target_lane
            self.lane_locked_until = now + self.config.lane_change_seconds
        else:
            self.airborne_until = now + (self.config.jump_seconds if decision.action == "UP"
                                         else self.config.roll_seconds)
            for encounter in self._approaches.values():
                if encounter.ident == decision.obstacle_id:
                    encounter.handled = True
        return True
