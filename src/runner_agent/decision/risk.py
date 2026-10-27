"""Stateful lane risk assessment; it never selects or dispatches actions."""
import math
from dataclasses import dataclass
from .tracking import EncounterMemory


@dataclass(frozen=True)
class LaneRisk:
    threats: list[float]
    ttc: list[float | None]
    safe: list[bool]
    corridor: bool


class LaneRiskEstimator:
    def __init__(self, config):
        self.config = config
        self.smooth_threats = [0.0] * 3
        self.lethal_until = [-math.inf] * 3
        self.primary_lethal_until = [-math.inf] * 3
        self.last_evaluation = None

    def assess(self, by_lane, risk_by_lane, encounters, cleared_lanes, *,
               now, geometry_ready, eta_for, safe_window):
        raw = [0.0, 0.0, 0.0]
        lane_ttc = [None,None,None]
        proven_far = [False]*3

        def expires(lane, obs):
            encounter = encounters.get(EncounterMemory.key(lane, obs))
            last_seen = encounter.last_seen if encounter is not None else now
            return last_seen+self.config.obstacle_memory_seconds

        for lane, items in risk_by_lane.items():
            lethal_objects = [o for o in items if o.is_lethal]
            estimates = [eta_for(lane,o) for o in lethal_objects]
            if estimates and all(t is not None for t in estimates):
                lane_ttc[lane] = round(min(estimates),3)
            urgent_objects = [o for o,t in zip(lethal_objects,estimates)
                              if t is None or t <= safe_window]
            urgent = bool(urgent_objects)
            proven_far[lane] = bool(estimates) and not urgent
            if urgent:
                self.lethal_until[lane] = max(expires(lane,o) for o in urgent_objects)
            elif proven_far[lane]:
                self.lethal_until[lane] = -math.inf
            primary = [o for o in by_lane[lane] if o.is_lethal]
            primary_urgent = [o for o in primary if
                              (eta := eta_for(lane,o)) is None or eta <= safe_window]
            if primary_urgent:
                self.primary_lethal_until[lane] = max(expires(lane,o) for o in primary_urgent)
            elif primary:
                self.primary_lethal_until[lane] = -math.inf
            for obs in items:
                if obs.norm_bottom_y < 0.30:
                    continue
                depth = min(1.0, (obs.norm_bottom_y - 0.30) / 0.40)
                score = 0.45 + 0.55 * depth if obs.is_lethal else min(0.70, 0.20 + 0.50 * depth)
                if obs.is_lethal:
                    eta = eta_for(lane,obs)
                    if eta is not None and eta > safe_window:
                        score = .35*safe_window/eta
                raw[lane] = max(raw[lane], score)
        dt = 0.0 if self.last_evaluation is None else max(0.0, now - self.last_evaluation)
        decay = math.exp(-dt / self.config.threat_decay_seconds)
        # Never decay below an obstacle that is still visible, including equal scores.
        self.smooth_threats = [max(r, old * decay) for r, old in zip(raw, self.smooth_threats)]
        for lane in range(3):
            if proven_far[lane]:
                self.smooth_threats[lane] = raw[lane]
        self.last_evaluation = now
        if geometry_ready:
            for encounter in encounters.values():
                lane = encounter.lane
                if encounter.has_exited_side(now) and not any(o.is_lethal for o in risk_by_lane[lane]):
                    cleared_lanes.add(lane)
            for lane in cleared_lanes:
                if not any(o.is_lethal for o in risk_by_lane[lane]):
                    self.lethal_until[lane] = self.primary_lethal_until[lane] = -math.inf
                    self.smooth_threats[lane] = raw[lane]
        threats = [round(t, 3) for t in self.smooth_threats]
        lethal = [now <= until for until in self.lethal_until]
        safe = [not lethal[lane] and self.smooth_threats[lane] < self.config.lane_danger_limit
                for lane in range(3)]
        # A side train's long box can overlap center in the image without being
        # a center obstacle. Occupancy vetoes destinations; primary lanes drive actions.
        corridor = not safe[0] and not safe[2] and now > self.primary_lethal_until[1]

        return LaneRisk(threats, lane_ttc, safe, corridor)
