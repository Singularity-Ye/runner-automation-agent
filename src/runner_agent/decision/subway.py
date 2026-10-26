from dataclasses import dataclass
from typing import List, Dict, Tuple
from ..perception.schema import ObstacleEntity
from .perspective import PerspectiveMapper

@dataclass
class DecisionResult:
    action: str          # 'NOOP', 'UP', 'DOWN', 'LEFT', 'RIGHT', 'DOUBLE_LEFT', 'DOUBLE_RIGHT'
    reason: str
    target_lane: int
    lane_threats: List[float]

class SubwayDecisionEngine:
    def __init__(self, mapper: PerspectiveMapper | None = None):
        self.mapper = mapper or PerspectiveMapper()
        self.current_lane = 1  # 0: Left, 1: Center, 2: Right

    def evaluate(self, entities: List[ObstacleEntity]) -> DecisionResult:
        """
        Takes raw detected entities, calculates perspective lane mapping,
        computes threat scores across lanes, and outputs the optimal driving action.
        """
        obstacles_in_lanes: Dict[int, List[ObstacleEntity]] = {0: [], 1: [], 2: []}

        for ent in entities:
            # Main lane where base touches ground
            primary_lane = self.mapper.classify_lane(ent.norm_center_x, ent.norm_bottom_y)
            spill_lanes = [primary_lane]

            # If obstacle is wide (e.g. big train), account for lane spill
            if ent.norm_w > 0.30:
                left_edge = ent.norm_center_x - ent.norm_w / 2.0
                right_edge = ent.norm_center_x + ent.norm_w / 2.0
                l_lane = self.mapper.classify_lane(left_edge, ent.norm_bottom_y)
                r_lane = self.mapper.classify_lane(right_edge, ent.norm_bottom_y)
                spill_lanes = list(set([primary_lane, l_lane, r_lane]))

            for lane_idx in spill_lanes:
                obstacles_in_lanes[lane_idx].append(ent)

        # Calculate threat score for each lane (0.0 to 1.0)
        lane_threats = [0.0, 0.0, 0.0]
        for l in range(3):
            for obs in obstacles_in_lanes[l]:
                y = obs.norm_bottom_y
                if y >= 0.35:
                    if obs.is_lethal:
                        severity = 1.0 if y > 0.48 else 0.70
                    elif obs.is_jump or obs.is_roll:
                        severity = 0.50 if y > 0.48 else 0.30
                    else:
                        severity = 0.05
                    score = min(1.0, severity * ((y - 0.30) / 0.55))
                    lane_threats[l] = max(lane_threats[l], score)

        # Check immediate threat in player's current lane (reaction zone: y between 0.44 and 0.88)
        current_threats = [o for o in obstacles_in_lanes[self.current_lane] if 0.44 <= o.norm_bottom_y <= 0.88]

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
                # Lethal obstacle -> MUST CHANGE LANE!
                if self.current_lane == 1:
                    # In Center: pick strictly safer side
                    if lane_threats[0] < lane_threats[2] and lane_threats[0] < 0.45:
                        action = "LEFT"
                        self.current_lane = 0
                        reason = f"避开中路列车，切向左道(威胁度{lane_threats[0]:.2f})"
                    elif lane_threats[2] <= lane_threats[0] and lane_threats[2] < 0.45:
                        action = "RIGHT"
                        self.current_lane = 2
                        reason = f"避开中路列车，切向右道(威胁度{lane_threats[2]:.2f})"
                    else:
                        # Both sides blocked, pick lesser threat
                        if lane_threats[2] < lane_threats[0]:
                            action = "RIGHT"
                            self.current_lane = 2
                            reason = "两侧均有阻碍，右道突围"
                        else:
                            action = "LEFT"
                            self.current_lane = 0
                            reason = "两侧均有阻碍，左道突围"

                elif self.current_lane == 0:
                    # In Left: escape towards center
                    if lane_threats[1] < 0.65:
                        action = "RIGHT"
                        self.current_lane = 1
                        reason = f"躲避左侧列车: {imm.name}"
                    else:
                        action = "DOUBLE_RIGHT"
                        self.current_lane = 2
                        reason = "中路亦封死，双击直插右侧"

                elif self.current_lane == 2:
                    # In Right: escape towards center
                    if lane_threats[1] < 0.65:
                        action = "LEFT"
                        self.current_lane = 1
                        reason = f"躲避右侧列车: {imm.name}"
                    else:
                        action = "DOUBLE_LEFT"
                        self.current_lane = 0
                        reason = "中路亦封死，双击直插左侧"

        return DecisionResult(
            action=action,
            reason=reason,
            target_lane=self.current_lane,
            lane_threats=lane_threats
        )
