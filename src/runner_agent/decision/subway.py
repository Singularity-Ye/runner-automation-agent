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
                if y >= 0.30:
                    depth_ratio = min(1.0, max(0.0, (y - 0.30) / 0.40))
                    if obs.is_lethal:
                        score = min(1.0, 0.45 + 0.55 * depth_ratio)
                    elif obs.is_jump or obs.is_roll:
                        score = min(0.70, 0.20 + 0.50 * depth_ratio)
                    else:
                        score = 0.05
                    raw_threats[l] = max(raw_threats[l], score)

        # 2. Fast Decay Smoothing (clears stale obstacles quickly, zero ghost threats)
        for l in range(3):
            if raw_threats[l] > self.smooth_threats[l]:
                self.smooth_threats[l] = raw_threats[l]
            else:
                self.smooth_threats[l] = max(0.0, self.smooth_threats[l] * 0.40)

        lane_threats = [round(x, 2) for x in self.smooth_threats]

        # 3. Contextual Lane Self-Healing (环境几何反向推导车道)
        # If Left and Right both have oncoming trains, Jake physically CANNOT be on Left or Right; he is in Center!
        if lane_threats[0] >= 0.50 and lane_threats[2] >= 0.50 and lane_threats[1] < 0.40:
            self.current_lane = 1
        elif lane_threats[0] >= 0.50 and lane_threats[1] >= 0.50 and lane_threats[2] < 0.40:
            self.current_lane = 2
        elif lane_threats[1] >= 0.50 and lane_threats[2] >= 0.50 and lane_threats[0] < 0.40:
            self.current_lane = 0

        # Check immediate threat in player's current lane (reaction zone: y between 0.38 and 0.90)
        current_threats = [o for o in obstacles_in_lanes[self.current_lane] if 0.38 <= o.norm_bottom_y <= 0.90]

        # 4. SAFETY CORRIDOR LOCK (两侧夹心安全走廊绝对锁定)
        # When Left and Right both have trains, Center is the ONLY life path!
        # Strictly forbid lateral steering into side trains!
        if lane_threats[0] >= 0.50 and lane_threats[2] >= 0.50 and self.current_lane == 1:
            has_center_lethal = any(o.is_lethal and o.norm_bottom_y >= 0.45 for o in current_threats)
            if not has_center_lethal:
                # Center is clear or only has jump/roll barriers
                if current_threats:
                    current_threats.sort(key=lambda o: o.norm_bottom_y, reverse=True)
                    imm = current_threats[0]
                    if imm.is_jump:
                        self.airborne_until = now + 0.35
                        return DecisionResult(action="UP", reason="安全走廊锁定：起跳翻越", target_lane=1, lane_threats=lane_threats)
                    elif imm.is_roll:
                        self.airborne_until = now + 0.30
                        return DecisionResult(action="DOWN", reason="安全走廊锁定：翻滚钻越", target_lane=1, lane_threats=lane_threats)
                return DecisionResult(
                    action="NOOP",
                    reason="两侧列车夹道，死守中路安全走廊",
                    target_lane=1,
                    lane_threats=lane_threats
                )

        # 5. Airborne state check: only blocks if NO lethal threat is rushing into our lane!
        has_imminent_lethal = any(o.is_lethal and o.norm_bottom_y >= 0.44 for o in current_threats)
        if now < self.airborne_until and not has_imminent_lethal:
            return DecisionResult(
                action="NOOP",
                reason="腾空翻越保护中",
                target_lane=self.current_lane,
                lane_threats=lane_threats
            )
        elif has_imminent_lethal:
            self.airborne_until = 0.0

        action = "NOOP"
        reason = "当前跑道安全"

        if current_threats:
            # Sort closest obstacle first
            current_threats.sort(key=lambda o: o.norm_bottom_y, reverse=True)
            imm = current_threats[0]

            if imm.is_jump and not has_imminent_lethal:
                action = "UP"
                reason = f"翻越矮路障: {imm.name}"
                self.airborne_until = now + 0.35
            elif imm.is_roll and not has_imminent_lethal:
                action = "DOWN"
                reason = f"钻越横木: {imm.name}"
                self.airborne_until = now + 0.30
            elif imm.is_lethal:
                # Lethal obstacle (Train / Wall) -> Must switch to an open lane!
                if self.current_lane == 1:
                    left_danger = lane_threats[0]
                    right_danger = lane_threats[2]

                    # Only steer into a lane that is genuinely open (< 0.40)
                    if left_danger < 0.40 and right_danger < 0.40:
                        if left_danger <= right_danger:
                            action = "LEFT"
                            self.current_lane = 0
                            self.lane_locked_until = now + 0.35
                            reason = f"左道绝对安全({left_danger:.2f})，避开中路列车"
                        else:
                            action = "RIGHT"
                            self.current_lane = 2
                            self.lane_locked_until = now + 0.35
                            reason = f"右道绝对安全({right_danger:.2f})，避开中路列车"
                    elif left_danger < 0.40:
                        action = "LEFT"
                        self.current_lane = 0
                        self.lane_locked_until = now + 0.35
                        reason = f"避开中路列车，切向通畅左道({left_danger:.2f})"
                    elif right_danger < 0.40:
                        action = "RIGHT"
                        self.current_lane = 2
                        self.lane_locked_until = now + 0.35
                        reason = f"避开中路列车，切向通畅右道({right_danger:.2f})"
                    else:
                        # Both sides are blocked by trains!
                        # NEVER steer into them! Hold center and emergency jump
                        action = "UP"
                        self.airborne_until = now + 0.40
                        reason = "两翼列车包夹，严防侧撞，尝试紧急起跳"

                elif self.current_lane == 0:
                    center_danger = lane_threats[1]
                    if center_danger < 0.50:
                        action = "RIGHT"
                        self.current_lane = 1
                        self.lane_locked_until = now + 0.35
                        reason = f"避开左道列车({imm.name})，切向中道(中道威胁:{center_danger:.2f})"
                    else:
                        action = "UP"
                        self.airborne_until = now + 0.40
                        reason = "中道亦有阻碍，紧急起跳"

                elif self.current_lane == 2:
                    center_danger = lane_threats[1]
                    if center_danger < 0.50:
                        action = "LEFT"
                        self.current_lane = 1
                        self.lane_locked_until = now + 0.35
                        reason = f"避开右道列车({imm.name})，切向中道(中道威胁:{center_danger:.2f})"
                    else:
                        action = "UP"
                        self.airborne_until = now + 0.40
                        reason = "中道亦有阻碍，紧急起跳"

        return DecisionResult(
            action=action,
            reason=reason,
            target_lane=self.current_lane,
            lane_threats=lane_threats
        )
