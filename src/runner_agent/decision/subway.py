import time
from dataclasses import dataclass
from typing import List, Dict, Tuple
from ..perception.schema import ObstacleEntity
from .perspective import PerspectiveMapper

@dataclass
class DecisionResult:
    action: str          # 'NOOP', 'UP', 'DOWN', 'LEFT', 'RIGHT'
    reason: str
    target_lane: int
    lane_threats: List[float]

class SubwayDecisionEngine:
    def __init__(self, mapper: PerspectiveMapper | None = None):
        self.mapper = mapper or PerspectiveMapper()
        self.current_lane = 1  # 0: Left, 1: Center, 2: Right (game starts in center)
        self.smooth_threats = [0.0, 0.0, 0.0]
        self.airborne_until = 0.0
        self.lane_locked_until = 0.0

    def evaluate(self, entities: List[ObstacleEntity]) -> DecisionResult:
        """
        Takes detected entities, calculates perspective track mapping,
        computes temporal continuous threat scores per lane, and executes safe non-erratic avoidance.
        """
        now = time.time()
        obstacles_in_lanes: Dict[int, List[ObstacleEntity]] = {0: [], 1: [], 2: []}

        for ent in entities:
            # The ground contact point of the obstacle strictly defines which track it is on.
            lane_idx = self.mapper.classify_lane(ent.norm_center_x, ent.norm_bottom_y)
            obstacles_in_lanes[lane_idx].append(ent)

        # 1. Calculate raw threat score for each lane (0.0=safe, 1.0=imminent collision)
        raw_threats = [0.0, 0.0, 0.0]
        for l in range(3):
            for obs in obstacles_in_lanes[l]:
                y = obs.norm_bottom_y
                if y >= 0.35:
                    if obs.is_lethal:
                        severity = 1.0 if y > 0.48 else 0.70
                    elif obs.is_jump or obs.is_roll:
                        severity = 0.45 if y > 0.48 else 0.25
                    else:
                        severity = 0.05
                    score = min(1.0, severity * ((y - 0.30) / 0.55))
                    raw_threats[l] = max(raw_threats[l], score)

        # 2. Temporal Decay Smoothing (prevents train flicker / temporary misses from causing panic steering)
        for l in range(3):
            if raw_threats[l] > self.smooth_threats[l]:
                self.smooth_threats[l] = raw_threats[l]
            else:
                self.smooth_threats[l] = max(0.0, self.smooth_threats[l] * 0.85)

        lane_threats = [round(x, 2) for x in self.smooth_threats]

        # 3. Airborne state check: if player jumped recently, never abort mid-air with lateral steering!
        if now < self.airborne_until:
            return DecisionResult(
                action="NOOP",
                reason="腾空翻越保护中",
                target_lane=self.current_lane,
                lane_threats=lane_threats
            )

        # Check immediate threat in player's current lane (reaction zone: y between 0.42 and 0.86)
        current_threats = [o for o in obstacles_in_lanes[self.current_lane] if 0.42 <= o.norm_bottom_y <= 0.86]

        action = "NOOP"
        reason = "当前跑道安全"

        if current_threats:
            # Sort closest obstacle first
            current_threats.sort(key=lambda o: o.norm_bottom_y, reverse=True)
            imm = current_threats[0]

            if imm.is_jump:
                action = "UP"
                reason = f"翻越矮路障: {imm.name}"
                self.airborne_until = now + 0.55
            elif imm.is_roll:
                action = "DOWN"
                reason = f"钻越横木: {imm.name}"
                self.airborne_until = now + 0.40
            elif imm.is_lethal:
                # If recently switched lanes and not critically about to hit (y < 0.75), suppress ping-pong
                if now < self.lane_locked_until and imm.norm_bottom_y < 0.72:
                    return DecisionResult(
                        action="NOOP",
                        reason="变道平稳期，抑制过度震荡",
                        target_lane=self.current_lane,
                        lane_threats=lane_threats
                    )

                # Lethal obstacle (Train / Wall) -> Must safely switch lane!
                if self.current_lane == 1:
                    left_danger = lane_threats[0]
                    right_danger = lane_threats[2]

                    if left_danger < 0.50 and right_danger < 0.50:
                        if left_danger <= right_danger:
                            action = "LEFT"
                            self.current_lane = 0
                            self.lane_locked_until = now + 0.45
                            reason = f"左道最安全({left_danger:.2f})，避开中路列车"
                        else:
                            action = "RIGHT"
                            self.current_lane = 2
                            self.lane_locked_until = now + 0.45
                            reason = f"右道最安全({right_danger:.2f})，避开中路列车"
                    elif left_danger < 0.50:
                        action = "LEFT"
                        self.current_lane = 0
                        self.lane_locked_until = now + 0.45
                        reason = f"避开中路列车，切向安全左道({left_danger:.2f})"
                    elif right_danger < 0.50:
                        action = "RIGHT"
                        self.current_lane = 2
                        self.lane_locked_until = now + 0.45
                        reason = f"避开中路列车，切向安全右道({right_danger:.2f})"
                    else:
                        action = "UP"
                        self.airborne_until = now + 0.50
                        reason = "左右两侧均有列车封路，尝试腾空避险"

                elif self.current_lane == 0:
                    center_danger = lane_threats[1]
                    if center_danger < 0.50:
                        action = "RIGHT"
                        self.current_lane = 1
                        self.lane_locked_until = now + 0.45
                        reason = f"避开左道列车({imm.name})，切向中道"
                    else:
                        action = "UP"
                        self.airborne_until = now + 0.50
                        reason = "中道亦有阻碍，尝试就地起跳"

                elif self.current_lane == 2:
                    center_danger = lane_threats[1]
                    if center_danger < 0.50:
                        action = "LEFT"
                        self.current_lane = 1
                        self.lane_locked_until = now + 0.45
                        reason = f"避开右道列车({imm.name})，切向中道"
                    else:
                        action = "UP"
                        self.airborne_until = now + 0.50
                        reason = "中道亦有阻碍，尝试就地起跳"

        return DecisionResult(
            action=action,
            reason=reason,
            target_lane=self.current_lane,
            lane_threats=lane_threats
        )
