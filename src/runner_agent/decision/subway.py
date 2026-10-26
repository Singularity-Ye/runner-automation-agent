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

    def evaluate(self, entities: List[ObstacleEntity]) -> DecisionResult:
        """
        Takes detected entities, calculates perspective track mapping,
        computes continuous threat scores per lane, and executes safe non-erratic avoidance.
        """
        obstacles_in_lanes: Dict[int, List[ObstacleEntity]] = {0: [], 1: [], 2: []}

        for ent in entities:
            # The ground contact point of the obstacle strictly defines which track it is on.
            # Trains/barriers in Subway Surfers travel along a single track.
            lane_idx = self.mapper.classify_lane(ent.norm_center_x, ent.norm_bottom_y)
            obstacles_in_lanes[lane_idx].append(ent)

        # Calculate threat score for each lane (0.0=safe, 1.0=imminent collision)
        lane_threats = [0.0, 0.0, 0.0]
        for l in range(3):
            for obs in obstacles_in_lanes[l]:
                y = obs.norm_bottom_y
                # Objects approaching in y in [0.35, 0.90]
                if y >= 0.35:
                    if obs.is_lethal:
                        # Trains/walls: high threat
                        severity = 1.0 if y > 0.48 else 0.70
                    elif obs.is_jump or obs.is_roll:
                        # Barriers can be jumped or rolled: lower threat
                        severity = 0.45 if y > 0.48 else 0.25
                    else:
                        severity = 0.05
                    score = min(1.0, severity * ((y - 0.30) / 0.55))
                    lane_threats[l] = max(lane_threats[l], score)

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
            elif imm.is_roll:
                action = "DOWN"
                reason = f"钻越横木: {imm.name}"
            elif imm.is_lethal:
                # Lethal obstacle (Train / Wall) -> Must safely switch lane!
                if self.current_lane == 1:
                    # In Center: evaluate Left (0) and Right (2)
                    left_danger = lane_threats[0]
                    right_danger = lane_threats[2]

                    if left_danger < 0.50 and right_danger < 0.50:
                        # Both adjacent lanes are safe, pick the strictly cleaner one
                        if left_danger <= right_danger:
                            action = "LEFT"
                            self.current_lane = 0
                            reason = f"左道最安全({left_danger:.2f})，避开中路列车"
                        else:
                            action = "RIGHT"
                            self.current_lane = 2
                            reason = f"右道最安全({right_danger:.2f})，避开中路列车"
                    elif left_danger < 0.50:
                        action = "LEFT"
                        self.current_lane = 0
                        reason = f"避开中路列车，切向安全左道({left_danger:.2f})"
                    elif right_danger < 0.50:
                        action = "RIGHT"
                        self.current_lane = 2
                        reason = f"避开中路列车，切向安全右道({right_danger:.2f})"
                    else:
                        # Both sides blocked by trains! Never panic ping-pong, try emergency jump
                        action = "UP"
                        reason = "左右两侧均有列车封路，尝试腾空避险"

                elif self.current_lane == 0:
                    # In Left: can move to Center (1)
                    center_danger = lane_threats[1]
                    if center_danger < 0.50:
                        action = "RIGHT"
                        self.current_lane = 1
                        reason = f"避开左道列车({imm.name})，切向中道"
                    else:
                        action = "UP"
                        reason = "中道亦有阻碍，尝试就地起跳"

                elif self.current_lane == 2:
                    # In Right: can move to Center (1)
                    center_danger = lane_threats[1]
                    if center_danger < 0.50:
                        action = "LEFT"
                        self.current_lane = 1
                        reason = f"避开右道列车({imm.name})，切向中道"
                    else:
                        action = "UP"
                        reason = "中道亦有阻碍，尝试就地起跳"

        return DecisionResult(
            action=action,
            reason=reason,
            target_lane=self.current_lane,
            lane_threats=lane_threats
        )
