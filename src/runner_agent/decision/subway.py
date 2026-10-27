"""Conservative three-lane decisions with explicit input acknowledgement.

Obstacle layout is never evidence of the player's lane. Without a player
observation, current_lane is an estimate based on successfully dispatched inputs.
"""

import math
import time
from collections import deque
from dataclasses import dataclass, field, replace
from statistics import median

from ..perception.schema import ObstacleEntity
from .perspective import PerspectiveMapper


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
    roof_min_height: float = 30.0  # this game's standing roof height is about 34.6
    lethal_contact_y: float = .60
    escape_margin_seconds: float = .35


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


@dataclass
class _Approach:
    """Nearest encounter of a given class in one lane; not a full tracker."""

    ident: int
    bottom_y: float
    last_seen: float
    handled: bool = False
    observation: ObstacleEntity | None = None
    samples: deque = field(default_factory=lambda: deque(maxlen=6))
    edges: deque = field(default_factory=lambda: deque(maxlen=6))
    lane: int = 1

    @property
    def velocity(self) -> float:
        if len(self.samples) < 2:
            return 0.0
        t0, y0 = self.samples[0]
        t1, y1 = self.samples[-1]
        return max(0.0, (y1 - y0) / (t1 - t0)) if t1 - t0 >= 0.04 else 0.0

    def _inverse_rates(self, horizon):
        if (self.bottom_y <= horizon + .05 or len(self.samples) < 3
                or self.samples[-1][0] - self.samples[0][0] < .15):
            return []
        samples = [(t, 1 / (y - horizon)) for t, y in self.samples if y > horizon + .05]
        slopes = [(q1-q0)/(t1-t0) for i, (t0, q0) in enumerate(samples)
                  for t1, q1 in samples[i+1:] if t1-t0 >= .08]
        return slopes

    def projected_y(self, at, horizon):
        """Constant ground speed is linear in inverse image depth, not image Y."""
        slopes = self._inverse_rates(horizon)
        if not slopes:
            return None
        rate = median(slopes)
        if rate >= -0.01:
            return None
        inverse_depth = 1 / (self.bottom_y - horizon) + rate * max(0, at-self.last_seen)
        if inverse_depth <= 0:
            return 1.2
        return min(1.2, horizon + 1 / inverse_depth)

    def time_to_y(self, target, at, horizon):
        if self.bottom_y >= target:
            return 0.0
        rates = sorted(self._inverse_rates(horizon))
        if not rates or target <= horizon:
            return None
        # A faster-closing quartile is more conservative than median velocity.
        rate = rates[(len(rates)-1)//4]
        if rate >= -.01:
            return None
        remaining = (1/(target-horizon)-1/(self.bottom_y-horizon))/rate
        return max(0.0, remaining-(at-self.last_seen))

    def has_exited_side(self, at):
        """Confirm the trailing inner edge leaving the viewport after a missed frame."""
        obs = self.observation
        if (not obs.is_lethal or obs.norm_bottom_y < .97 or at-self.last_seen < .10
                or len(self.edges) < 3 or self.edges[-1][0]-self.edges[0][0] < .15):
            return False
        right = obs.norm_center_x > .8
        if not right and obs.norm_center_x >= .2:
            return False
        index = 1 if right else 2
        edges = list(self.edges)[-3:]
        slopes = [(b[index]-a[index])/(b[0]-a[0]) for i, a in enumerate(edges)
                  for b in edges[i+1:] if b[0]-a[0] >= .08]
        if not slopes:
            return False
        speed = median(slopes)
        projected = self.edges[-1][index] + speed * (at-self.last_seen)
        return (speed > .25 and projected > 1.01) if right else (speed < -.25 and projected < -.01)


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
        self._last_projection = None
        self.motion_stable = True

    def _projection_stable(self, projection, sample_at):
        if projection is None:
            self._last_projection = None
            return True
        points = projection['boundaries'] if isinstance(projection, dict) else projection
        values = tuple(value for line in points for point in line
                       for value in (point['x'], point['y']))
        old = self._last_projection
        self._last_projection = sample_at, values
        if old is None:
            return True
        dt = sample_at-old[0]
        return dt > 0 and max(abs(a-b) for a,b in zip(values,old[1]))/dt <= self.config.camera_motion_limit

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

    def _update_approaches(self, by_lane, sample_at, motion_valid=True):
        if not motion_valid:
            for encounter in self._approaches.values():
                encounter.samples.clear()
                encounter.edges.clear()
        nearest = {}
        for lane, items in by_lane.items():
            for obs in items:
                key = self._encounter_key(lane, obs)
                if key not in nearest or obs.norm_bottom_y > nearest[key].norm_bottom_y:
                    nearest[key] = obs
        for key, obs in nearest.items():
            old = self._approaches.get(key)
            retention = (self.config.obstacle_memory_seconds if obs.is_lethal
                         else self.config.barrier_memory_seconds)
            # A receding nearest object indicates the next obstacle in that lane.
            if (old is None or sample_at - old.last_seen > retention
                    or (obs.track_id is None and obs.norm_bottom_y < old.bottom_y - 0.12)):
                self._next_id += 1
                old = _Approach(self._next_id, obs.norm_bottom_y, sample_at)
                self._approaches[key] = old
            if motion_valid and (not old.samples or sample_at > old.last_seen):
                old.samples.append((sample_at, obs.norm_bottom_y))
                old.edges.append((sample_at, obs.norm_center_x-obs.norm_w/2,
                                  obs.norm_center_x+obs.norm_w/2))
            old.bottom_y = obs.norm_bottom_y
            old.last_seen = sample_at
            old.observation = obs
            old.lane = self.locate_obstacle(obs)[0]
        self._approaches = {
            k: v for k, v in self._approaches.items()
            if sample_at - v.last_seen <= (self.config.obstacle_memory_seconds
                if v.observation.is_lethal else self.config.barrier_memory_seconds)
        }

    @staticmethod
    def _encounter_key(lane, obs):
        return ('track', obs.track_id) if obs.track_id is not None else (lane, obs.name)

    @staticmethod
    def _same_ramp(obs, ramps):
        """Class-aware detector NMS can label one ramp as both ramp and boxtrain."""
        if obs.name != 'boxtrain':
            return False
        x1, y1, x2, y2 = obs.box
        area = max(0, x2-x1)*max(0, y2-y1)
        for ramp in ramps:
            if ramp.confidence < obs.confidence:
                continue
            a, b, c, d = ramp.box
            intersection = max(0, min(x2,c)-max(x1,a))*max(0, min(y2,d)-max(y1,b))
            union = area+max(0,c-a)*max(0,d-b)-intersection
            if union > 0 and intersection/union >= .8:
                return True
        return False

    @staticmethod
    def _background_wall(obs):
        """A full-height wall attached to the viewport edge is scene context.

        Forward wall/portal detections that do not reach the top edge still
        participate in collision checks. Do not erase trains using this rule.
        """
        if obs.name != 'wall' or obs.norm_w <= 0 or obs.norm_bottom_y < .97:
            return False
        x1, y1, x2, y2 = obs.box
        width = (x2-x1)/obs.norm_w
        height = y2/obs.norm_bottom_y
        return (width > 0 and height > 0 and y1 <= .01*height
                and (x1 <= .01*width or x2 >= .99*width))

    def _off_road_near_box(self, obs):
        """Near scenery must not become a full-width in-lane obstacle.

        Require camera-ground calibration, a box wider than one lane, its
        midpoint outside the road with margin, and little road overlap.
        """
        if obs.norm_bottom_y < .85 or obs.norm_w <= 0:
            return False
        left,right = self.mapper.get_lane_boundaries(obs.norm_bottom_y)
        pitch = right-left
        if pitch <= 0 or obs.norm_w <= pitch:
            return False
        outer_left,outer_right = left-pitch,right+pitch
        margin = .15*pitch
        if outer_left-margin <= obs.norm_center_x <= outer_right+margin:
            return False
        lo,hi = obs.norm_center_x-obs.norm_w/2,obs.norm_center_x+obs.norm_w/2
        overlap = max(0,min(hi,outer_right)-max(lo,outer_left))
        return overlap < .35*obs.norm_w

    def locate_obstacle(self, obs):
        """Return the same lane/footprint used by policy and blackbox telemetry."""
        lane = self.mapper.classify_lane(obs.norm_center_x, obs.norm_bottom_y)
        occupancy = self.mapper.occupied_lanes(obs.norm_center_x, obs.norm_bottom_y, obs.norm_w)
        if obs.name in {'train','boxtrain'} and obs.norm_bottom_y >= .97 and obs.norm_w > .30:
            left_clipped = obs.norm_center_x-obs.norm_w/2 <= .01
            right_clipped = obs.norm_center_x+obs.norm_w/2 >= .99
            # A clipped side train's visible-box midpoint is not its ground center.
            if left_clipped != right_clipped:
                lane = 0 if left_clipped else 2
                occupancy = (lane,)
        return lane, occupancy

    def evaluate(self, entities: list[ObstacleEntity], *, observed_lane: int | None = None,
                 captured_at: float | None = None, now: float | None = None,
                 frame=None, observed_grounded: bool | None = None, road_projection=None,
                 observed_height: float | None = None, observed_jumping: bool | None = None) -> DecisionResult:
        now = time.monotonic() if now is None else now
        sample_at = now if captured_at is None else min(now, captured_at)
        self._proposal = None
        if now - sample_at > self.config.max_frame_age_seconds:
            return DecisionResult("NOOP", "画面已过期，等待新帧", self.current_lane,
                                  list(self.smooth_threats), self.current_lane)
        self._observe_lane(entities, observed_lane)
        if frame is not None:
            self.mapper.update(frame, now=sample_at,
                               observed_lane=observed_lane if observed_grounded is True else None)
        if road_projection is not None:
            self.mapper.apply_projection(road_projection, now=sample_at)
        self.motion_stable = self._projection_stable(road_projection, sample_at)
        geometry_ready = self.mapper.is_ready(now)
        by_lane: dict[int, list[ObstacleEntity]] = {0: [], 1: [], 2: []}
        risk_by_lane: dict[int, list[ObstacleEntity]] = {0: [], 1: [], 2: []}
        ramps = [obs for obs in entities if obs.name == 'ramp']
        ramp_conflict = False
        cleared_lanes = set()
        ignored_tracks = {obs.track_id for obs in entities if obs.track_id is not None
                          and not (obs.is_lethal or obs.is_jump or obs.is_roll)}
        clearance_y = (road_projection.get('clearance_y')
                       if isinstance(road_projection, dict) and observed_grounded is True else None)
        ground_camera = (road_projection is not None and
                         (observed_grounded is True or
                          observed_height is not None and 2.0 <= observed_height <= 6.5))
        for obs in entities if geometry_ready else []:
            if ground_camera and self._off_road_near_box(obs):
                ignored_tracks.add(obs.track_id)
                continue
            if self._background_wall(obs):
                ignored_tracks.add(obs.track_id)
                continue
            if self._same_ramp(obs, ramps):
                ramp_conflict = True
                ignored_tracks.add(obs.track_id)
                continue
            if obs.is_lethal or obs.is_jump or obs.is_roll:
                lane, occupancy = self.locate_obstacle(obs)
                # A tall side train can remain visible after its far roof edge
                # has passed behind the player. The sandbox supplies a camera
                # plane at conservative roof height 20 and 8 world units behind.
                if (obs.name in {'train','boxtrain'} and lane != self.current_lane
                        and obs.norm_bottom_y >= .97 and obs.box[3] > 0
                        and (obs.norm_center_x < .25 or obs.norm_center_x > .75)
                        and clearance_y is not None and 0 < clearance_y < 1
                        and obs.box[1]/obs.box[3]*obs.norm_bottom_y > clearance_y+.02):
                    cleared_lanes.add(lane)
                    ignored_tracks.add(obs.track_id)
                    continue
                by_lane[lane].append(obs)
                for occupied in occupancy:
                    risk_by_lane[occupied].append(obs)
        self._update_approaches(by_lane, sample_at, motion_valid=self.motion_stable)
        for track_id in ignored_tracks:
            if track_id is not None:
                self._approaches.pop(('track',track_id),None)
        fresh_tracks = {obs.track_id for items in by_lane.values() for obs in items
                        if obs.track_id is not None}
        for encounter in self._approaches.values():
            obs = encounter.observation
            if (obs.is_lethal and obs.track_id is not None and obs.track_id not in fresh_tracks
                    and sample_at-encounter.last_seen <= self.config.obstacle_memory_seconds):
                by_lane[encounter.lane].append(obs)
                risk_by_lane[encounter.lane].append(obs)
        predicted = set()
        for encounter in self._approaches.values():
            obs = encounter.observation
            lane, name = encounter.lane, obs.name
            if obs.is_lethal or encounter.last_seen == sample_at or encounter.handled:
                continue
            if any((o.track_id == obs.track_id if obs.track_id is not None else o.name == name)
                   for o in by_lane[lane]):
                continue
            y = encounter.projected_y(now + self.config.input_lead_seconds, self.mapper.horizon_y)
            if y is None or obs.confidence < .25 or y >= 1.15:
                continue
            # Retain the previously observed world lane; do not reclassify a stale box
            # through a moving camera. Prediction cannot authorize a lane change.
            remembered = replace(obs, norm_bottom_y=y)
            by_lane[lane].append(remembered)
            risk_by_lane[lane].append(remembered)
            predicted.add(encounter.ident)
        if not geometry_ready and (not by_lane[self.current_lane] or
                                   now <= self._primary_lethal_until[self.current_lane]):
            return DecisionResult("NOOP", "轨道几何不足，等待清晰画面", self.current_lane,
                                  list(self.smooth_threats), self.current_lane, blocked=True)

        safe_window = (2*self.config.lane_change_seconds + self.config.escape_margin_seconds
                       + max(0,now-sample_at))

        def eta_for(lane, obs):
            if observed_grounded is not True or obs.track_id is None or not self.motion_stable:
                return None
            encounter = self._approaches.get(self._encounter_key(lane,obs))
            return (encounter.time_to_y(self.config.lethal_contact_y,now,self.mapper.horizon_y)
                    if encounter is not None else None)

        raw = [0.0, 0.0, 0.0]
        lane_ttc = [None,None,None]
        proven_far = [False]*3
        for lane, items in risk_by_lane.items():
            estimates = [eta_for(lane,o) for o in items if o.is_lethal]
            if estimates and all(t is not None for t in estimates):
                lane_ttc[lane] = round(min(estimates),3)
            urgent = any(t is None or t <= safe_window for t in estimates)
            proven_far[lane] = bool(estimates) and not urgent
            if urgent:
                self._lethal_until[lane] = now + self.config.obstacle_memory_seconds
            elif proven_far[lane]:
                self._lethal_until[lane] = -math.inf
            primary = [eta_for(lane,o) for o in by_lane[lane] if o.is_lethal]
            if any(t is None or t <= safe_window for t in primary):
                self._primary_lethal_until[lane] = now + self.config.obstacle_memory_seconds
            elif primary:
                self._primary_lethal_until[lane] = -math.inf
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
        dt = 0.0 if self._last_evaluation is None else max(0.0, now - self._last_evaluation)
        decay = math.exp(-dt / self.config.threat_decay_seconds)
        # Never decay below an obstacle that is still visible, including equal scores.
        self.smooth_threats = [max(r, old * decay) for r, old in zip(raw, self.smooth_threats)]
        for lane in range(3):
            if proven_far[lane]:
                self.smooth_threats[lane] = raw[lane]
        self._last_evaluation = now
        if geometry_ready:
            for encounter in self._approaches.values():
                lane = encounter.lane
                if encounter.has_exited_side(now) and not any(o.is_lethal for o in risk_by_lane[lane]):
                    cleared_lanes.add(lane)
            for lane in cleared_lanes:
                if not any(o.is_lethal for o in risk_by_lane[lane]):
                    self._lethal_until[lane] = self._primary_lethal_until[lane] = -math.inf
                    self.smooth_threats[lane] = raw[lane]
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
                               blocked=blocked,lane_ttc=list(lane_ttc))
            if action != "NOOP":
                self._proposal = d
            return d

        if now < self.lane_locked_until:
            return result("NOOP", "等待变道稳定，禁止连续横跳")
        if corridor and self.current_lane != 1 and observed_lane is None:
            return result("NOOP", "两侧封闭，车道待确认；禁止横向动作", blocked=True)

        def due(obs):
            encounter = self._approaches[self._encounter_key(self.current_lane, obs)]
            # Uncertain merged boxes can suddenly cover the empty corridor
            # between side trains. They veto destinations immediately, but need
            # temporal confirmation before forcing the player out of its lane.
            if obs.is_lethal and obs.confidence < .65 and (
                    len(encounter.samples) < 3 or
                    encounter.samples[-1][0]-encounter.samples[0][0] < .15):
                return False
            if obs.is_lethal:
                eta = eta_for(self.current_lane,obs)
                if eta is not None:
                    return eta <= safe_window
            line = (self.config.lethal_trigger_y if obs.is_lethal else
                    self.config.dual_barrier_trigger_y if obs.name == "jump-roll-barrier" else
                    self.config.roll_trigger_y if obs.is_roll else self.config.jump_trigger_y)
            if encounter.ident in predicted:
                return obs.norm_bottom_y >= line
            projected = encounter.projected_y(now + self.config.input_lead_seconds,
                                               self.mapper.horizon_y)
            if not obs.is_lethal and projected is not None:
                projected = min(projected, obs.norm_bottom_y+self.config.max_prediction_y)
                return projected >= line
            compensation = min(self.config.max_prediction_y, encounter.velocity *
                               (max(0.0, now - sample_at) + self.config.input_lead_seconds))
            return obs.norm_bottom_y + compensation >= line

        current = by_lane[self.current_lane]
        approaching_trains = [o for o in current if o.is_lethal and due(o)]
        if approaching_trains:
            # A lethal object may only cause a safe adjacent change, never UP/DOWN.
            candidates = [lane for lane in (self.current_lane - 1, self.current_lane + 1)
                          if 0 <= lane <= 2 and safe[lane]
                          and (not corridor or (observed_lane is not None and self.current_lane != 1))]
            if candidates:
                target = min(candidates, key=lambda lane: (self.smooth_threats[lane], lane))
                return result("LEFT" if target < self.current_lane else "RIGHT",
                              "列车避让：相邻道满足变道与返道时间余量", target)
            return result("NOOP", "前方列车且无安全变道；无刹车动作，需人工干预", blocked=True)

        if now < self.airborne_until:
            return result("NOOP", "等待跳跃/翻滚完成")
        barriers = [o for o in current if not o.is_lethal and due(o)]
        if barriers:
            obs = max(barriers, key=lambda o: o.norm_bottom_y)
            encounter = self._approaches[self._encounter_key(self.current_lane, obs)]
            if encounter.handled:
                return result("NOOP", "当前障碍已处理，等待通过")
            elevated = (obs.is_roll and observed_height is not None
                        and observed_height >= self.config.roof_min_height
                        and observed_jumping is False)
            if elevated:
                return result("UP", "车顶过渡：跳越横栏", encounter=encounter)
            return result("DOWN" if obs.is_roll else "UP",
                          ("短暂漏检预测：" if encounter.ident in predicted else
                           "中路走廊保持：" if corridor else "") + f"处理近距障碍 {obs.name}",
                          encounter=encounter)
        return result("NOOP", "相机移动：等待稳定接近趋势" if not self.motion_stable else
                      "斜坡同框类别冲突：保持车道" if ramp_conflict else
                      "中路走廊锁定，等待障碍进入动作窗口" if corridor else "保持车道，等待动作窗口")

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
            # Camera motion during a lane change is not object approach/exit motion.
            for encounter in self._approaches.values():
                encounter.samples.clear()
                encounter.edges.clear()
        else:
            self.airborne_until = now + (self.config.jump_seconds if decision.action == "UP"
                                         else self.config.roll_seconds)
            for encounter in self._approaches.values():
                if encounter.ident == decision.obstacle_id:
                    encounter.handled = True
        return True
