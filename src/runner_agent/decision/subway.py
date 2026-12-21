"""Decision orchestration: observe → remember → assess → select → acknowledge.

Dispatch acknowledgement updates estimates, never proves game acceptance.
"""
import time
from dataclasses import replace

from ..perception.schema import ObstacleEntity
from .perspective import PerspectiveMapper
from .models import DecisionConfig, DecisionResult
from .tracking import Approach as _Approach, EncounterMemory
from .obstacle_geometry import ObstacleGeometry
from .timing import ActionTiming
from .risk import LaneRiskEstimator
from .roof import RoofPlanner
from .movement import MovementEstimator


class SubwayDecisionEngine:
    PLAYER_CLASSES = {"character", "player", "boy"}

    def __init__(self, mapper: PerspectiveMapper | None = None,
                 config: DecisionConfig | None = None, initial_lane: int = 1):
        self.mapper = mapper or PerspectiveMapper()
        self.config = config or DecisionConfig()
        self.geometry = ObstacleGeometry(self.mapper)
        self.reset(initial_lane)

    def reset(self, initial_lane: int = 1):
        if initial_lane not in (0, 1, 2):
            raise ValueError("initial_lane must be 0, 1, or 2")
        self.current_lane = initial_lane
        self.movement = MovementEstimator()
        self._reset_scene()

    def _reset_scene(self):
        """Discard estimates tied to a camera/ground context, keep measured lane."""
        self.risk = LaneRiskEstimator(self.config)
        self.airborne_until = 0.0
        self.lane_locked_until = 0.0
        self.coin_locked_until = 0.0
        self.pending_lane = None
        self.memory = EncounterMemory(self.config, self.locate_obstacle)
        self.roof = RoofPlanner()
        self._roof_assessment = None
        self.lane_releases = {}
        self._proposal: DecisionResult | None = None
        self._proposal_is_coin = False
        self._last_projection = None
        self.motion_stable = True

    @property
    def smooth_threats(self):
        return self.risk.smooth_threats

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

    def _observe_lane(self, entities, observed_lane, *, now: float | None = None):
        if observed_lane is not None:
            if observed_lane not in (0, 1, 2):
                raise ValueError("observed_lane must be 0, 1, or 2")
            self.current_lane = observed_lane
            return
        min_conf = getattr(self.config, "player_min_confidence", 0.50)
        players = [e for e in entities if (e.is_player or e.name.lower() in self.PLAYER_CLASSES)
                   and e.confidence >= min_conf and e.norm_bottom_y >= 0.50
                   and 0.12 <= e.norm_center_x <= 0.88]
        if players:
            player = max(players, key=lambda e: e.confidence)
            portrait_view = (
                bool(getattr(self.mapper, "is_portrait", False))
                or (self.mapper.near_right - self.mapper.near_left > 0.55)
            )
            if not portrait_view:
                # Wide landscape view: project onto ground plane.
                self.current_lane = self.mapper.classify_lane(
                    player.norm_center_x, self.mapper.near_y)
            elif now is not None and now >= self.lane_locked_until and player.norm_bottom_y >= 0.60:
                # Portrait view: camera pans horizontally (~0.34 / 0.50 / 0.66),
                # so deadbanded screen X catches missed swipes and train bounce-backs.
                if player.norm_center_x <= 0.39:
                    self.current_lane = 0
                elif 0.43 <= player.norm_center_x <= 0.57:
                    self.current_lane = 1
                elif player.norm_center_x >= 0.61:
                    self.current_lane = 2

    _encounter_key = staticmethod(EncounterMemory.key)
    _same_ramp = staticmethod(ObstacleGeometry.same_ramp)
    _background_wall = staticmethod(ObstacleGeometry.background_wall)

    @property
    def _approaches(self):
        """Compatibility view for existing replay diagnostics; memory owns mutation."""
        return self.memory.encounters

    def _off_road_near_box(self, obs):
        return self.geometry.off_road_near_box(obs)

    def locate_obstacle(self, obs):
        return self.geometry.locate_obstacle(obs)

    def evaluate(self, entities: list[ObstacleEntity], *, observed_lane: int | None = None,
                 captured_at: float | None = None, now: float | None = None,
                 frame=None, observed_grounded: bool | None = None, road_projection=None,
                 observed_height: float | None = None, observed_jumping: bool | None = None,
                 roof_observation: dict | None = None, powerups: dict | None = None) -> DecisionResult:
        now = time.monotonic() if now is None else now
        sample_at = now if captured_at is None else min(now, captured_at)
        self._proposal = None
        self._proposal_is_coin = False
        self._roof_assessment = None
        self.lane_releases = {}
        if now - sample_at > self.config.max_frame_age_seconds:
            return DecisionResult("NOOP", "画面已过期，等待新帧", self.current_lane,
                                  list(self.smooth_threats), self.current_lane)
        self._observe_lane(entities, observed_lane, now=now)
        movement = self.movement.observe(height=observed_height, grounded=observed_grounded,
                                         powerups=powerups, roof=roof_observation)
        if movement.scene_changed:
            self._reset_scene()
        if movement.phase != 'ground':
            return DecisionResult('NOOP',
                '高空飞行：地面风险未评估' if movement.phase == 'flight' else
                '下降中：等待支撑确认，准备重建地面观测',
                self.current_lane, [0.,0.,0.], self.current_lane)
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
        self.memory.update(by_lane, sample_at, motion_valid=self.motion_stable)
        self.memory.discard_tracks(ignored_tracks)
        fresh_tracks = {obs.track_id for items in by_lane.values() for obs in items
                        if obs.track_id is not None}
        for encounter in self.memory.encounters.values():
            obs = encounter.observation
            if (obs.is_lethal and obs.track_id is not None and obs.track_id not in fresh_tracks
                    and sample_at-encounter.last_seen <= self.config.obstacle_memory_seconds):
                if (self.motion_stable and observed_grounded is True and
                        encounter.clears_lane_change(now, self.mapper, self.current_lane,
                                                    self.config.lane_change_seconds)):
                    cleared_lanes.add(encounter.lane)
                    self.lane_releases[encounter.lane] = {
                        'track_id':obs.track_id,
                        'missing_seconds':round(now-encounter.last_seen,3),
                        'basis':'outward_edge_clears_swept_path'}
                    continue
                by_lane[encounter.lane].append(obs)
                risk_by_lane[encounter.lane].append(obs)
        predicted = set()
        for encounter in self.memory.encounters.values():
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
                                   now <= self.risk.primary_lethal_until[self.current_lane]):
            return DecisionResult("NOOP", "轨道几何不足，等待清晰画面", self.current_lane,
                                  list(self.smooth_threats), self.current_lane, blocked=True)

        safe_window = (2*self.config.lane_change_seconds + self.config.escape_margin_seconds
                       + max(0,now-sample_at))

        def eta_for(lane, obs):
            if observed_grounded is not True or obs.track_id is None or not self.motion_stable:
                return None
            encounter = self.memory.encounters.get(self._encounter_key(lane,obs))
            return (encounter.time_to_y(self.config.lethal_contact_y,now,self.mapper.horizon_y)
                    if encounter is not None else None)

        risk = self.risk.assess(by_lane, risk_by_lane, self.memory.encounters, cleared_lanes,
                                now=now, geometry_ready=geometry_ready,
                                eta_for=eta_for, safe_window=safe_window)
        self._roof_assessment = self.roof.assess(roof_observation, frame_age=now-sample_at)
        coin_candidate = (
            self._coin_chase_target(entities, risk_by_lane, risk, now=now, ramp_conflict=ramp_conflict)
            if self.config.coin_chase_enabled and geometry_ready and self.motion_stable
            else None
        )
        return self._select_action(by_lane, predicted, risk, eta_for, safe_window,
                                   now=now, sample_at=sample_at, observed_lane=observed_lane,
                                   observed_height=observed_height,
                                   observed_jumping=observed_jumping, ramp_conflict=ramp_conflict,
                                   coin_candidate=coin_candidate, risk_by_lane=risk_by_lane)

    def _coin_chase_target(self, entities, risk_by_lane, risk, *, now, ramp_conflict):
        if ramp_conflict or risk.corridor or now < self.coin_locked_until or risk_by_lane[self.current_lane]:
            return None
        if risk.threats and max(risk.threats) > getattr(self.config, "coin_max_any_threat", 1.0):
            return None
        scores = [0.0, 0.0, 0.0]
        for obs in entities:
            if not (obs.is_coin or obs.name.lower() == 'coin'):
                continue
            if not (self.config.coin_min_y <= obs.norm_bottom_y <= self.config.coin_max_y):
                continue
            lane = self.mapper.classify_lane(obs.norm_center_x, obs.norm_bottom_y)
            depth = max(0.0, (obs.norm_bottom_y - self.config.coin_min_y) / max(0.01, self.config.coin_max_y - self.config.coin_min_y))
            scores[lane] += 1.0 + 0.5 * depth
        current_score = scores[self.current_lane]
        adjacent = [
            lane for lane in (self.current_lane - 1, self.current_lane + 1)
            if 0 <= lane <= 2 and risk.safe[lane]
            and risk.threats[lane] <= self.config.coin_max_lane_threat
            and risk.ttc[lane] is None and not risk_by_lane[lane]
            and scores[lane] >= current_score + self.config.coin_switch_min_gain
        ]
        if not adjacent:
            return None
        best = max(adjacent, key=lambda lane: (scores[lane], -risk.threats[lane], -lane))
        return best, round(scores[best] - current_score, 2)

    def _select_action(self, by_lane, predicted, risk, eta_for, safe_window, *,
                       now, sample_at, observed_lane, observed_height,
                       observed_jumping, ramp_conflict, coin_candidate=None, risk_by_lane=None):
        """Priority: lane lock → corridor guard → lethal escape → barrier → hold."""
        threats, lane_ttc, safe, corridor = risk.threats, risk.ttc, risk.safe, risk.corridor

        def result(action, reason, target=None, encounter=None, blocked=False):
            d = DecisionResult(action, reason, self.current_lane if target is None else target,
                               threats, self.current_lane,
                               encounter.ident if encounter is not None else None,
                               blocked=blocked,lane_ttc=list(lane_ttc))
            if action != "NOOP":
                self._proposal = d
            return d

        def find_encounter(obs):
            direct = self.memory.encounters.get(self._encounter_key(self.current_lane, obs))
            if direct is not None:
                return direct
            for lane in range(3):
                cand = self.memory.encounters.get(self._encounter_key(lane, obs))
                if cand is not None:
                    return cand
            return None

        def due_barriers(items, overlap_items):
            due = [o for o in items if not o.is_lethal and timing.due(o)]
            if due or not self.config.allow_corridor_barrier_vertical or not overlap_items:
                return due
            matched = []
            for o in overlap_items:
                if o.is_lethal:
                    continue
                enc = find_encounter(o)
                if enc is None:
                    continue
                t_alt = ActionTiming(self.config, self.mapper, self.memory.encounters,
                                     enc.lane, now, sample_at, predicted, eta_for, safe_window)
                if t_alt.due(o):
                    matched.append(o)
            return matched

        lateral_locked = now < self.lane_locked_until
        # Measured target-lane arrival permits a vertical action; an input-based
        # lane estimate alone cannot unlock it during a lateral transition.
        vertical_ready = (not lateral_locked) or (
            observed_lane is not None and observed_lane == self.pending_lane)
        if not vertical_ready and not self.config.allow_vertical_during_lateral:
            return result("NOOP", "等待变道稳定，禁止连续横跳")
        if self._roof_assessment is not None:
            roof = self._roof_assessment
            # A measured roof support supersedes ground-plane train boxes.
            # Never enable this override from height or YOLO boxes alone.
            return result(roof.action, roof.reason)
        timing = ActionTiming(self.config, self.mapper, self.memory.encounters,
                              self.current_lane, now, sample_at, predicted, eta_for, safe_window)
        current = by_lane[self.current_lane]
        overlap_current = risk_by_lane[self.current_lane] if risk_by_lane is not None else current
        approaching_trains = [o for o in current if o.is_lethal and timing.due(o)]

        if corridor and self.current_lane != 1 and observed_lane is None:
            if (self.config.allow_corridor_barrier_vertical
                    and not approaching_trains and now >= self.airborne_until):
                barriers = due_barriers(current, overlap_current)
                if barriers:
                    obs = max(barriers, key=lambda o: o.norm_bottom_y)
                    encounter = find_encounter(obs)
                    if encounter is not None and not encounter.handled:
                        return result("DOWN" if obs.is_roll and obs.name != 'jump-roll-barrier' else "UP",
                                      f"走廊护栏直通：处理近距障碍 {obs.name}", encounter=encounter)
            return result("NOOP", "两侧封闭，车道待确认；禁止横向动作", blocked=True)

        if approaching_trains:
            if lateral_locked:
                return result('NOOP', '目标道出现列车，横向动作尚未完成', blocked=True)
            # A lethal object may only cause a safe adjacent change, never UP/DOWN.
            candidates = [lane for lane in (self.current_lane - 1, self.current_lane + 1)
                          if 0 <= lane <= 2 and safe[lane]
                          and (not corridor or (observed_lane is not None and self.current_lane != 1))]
            if candidates:
                target = min(candidates, key=lambda lane: (self.smooth_threats[lane], lane))
                return result("LEFT" if target < self.current_lane else "RIGHT",
                              "列车避让：侧车已让出预计变道路径" if target in self.lane_releases else
                              "列车避让：相邻道满足变道与返道时间余量", target)
            if self.config.allow_double_lane_escape and self.current_lane in (0, 2):
                far_lane = 2 - self.current_lane
                if safe[far_lane] and self.smooth_threats[1] < 0.85:
                    action = "DOUBLE_RIGHT" if far_lane == 2 else "DOUBLE_LEFT"
                    return result(action, "双步急避让：借道跨入远端安全车道", far_lane)
            return result("NOOP", "前方列车且无安全变道；无刹车动作，需人工干预", blocked=True)

        if now < self.airborne_until:
            return result("NOOP", "等待跳跃/翻滚完成")
        barriers = due_barriers(current, overlap_current)
        if barriers:
            obs = max(barriers, key=lambda o: o.norm_bottom_y)
            encounter = find_encounter(obs)
            if encounter is None:
                return result("NOOP", "障碍跟踪初始化中")
            if encounter.handled:
                return result("NOOP", "当前障碍已处理，等待通过")
            elevated = (obs.is_roll and observed_height is not None
                        and observed_height >= self.config.roof_min_height
                        and observed_jumping is False)
            if elevated:
                return result("UP", "车顶过渡：跳越横栏", encounter=encounter)
            # Recorded dual barriers have a lower board: DOWN intersects it.
            # Keep this semantic guard for callers supplying older schema flags.
            return result("DOWN" if obs.is_roll and obs.name != 'jump-roll-barrier' else "UP",
                          ("短暂漏检预测：" if encounter.ident in predicted else
                           "中路走廊保持：" if corridor else "") + f"处理近距障碍 {obs.name}",
                          encounter=encounter)
        if lateral_locked:
            return result("NOOP", "等待变道稳定，禁止连续横跳")
        if coin_candidate is not None:
            target_lane, gain = coin_candidate
            self._proposal_is_coin = True
            return result("LEFT" if target_lane < self.current_lane else "RIGHT",
                          f"安全贪金：切向多金轨道 (+{gain})", target_lane)
        return result("NOOP", "相机移动：等待稳定接近趋势" if not self.motion_stable else
                      "斜坡同框类别冲突：保持车道" if ramp_conflict else
                      "中路走廊锁定，等待障碍进入动作窗口" if corridor else "保持车道，等待动作窗口")

    def acknowledge(self, decision: DecisionResult, sent: bool, *, now: float | None = None) -> bool:
        """Commit an estimate only after dispatch. This does not prove game acceptance."""
        decision.dispatched = bool(sent)
        if decision is not self._proposal:
            return False
        self._proposal = None
        is_coin = self._proposal_is_coin
        self._proposal_is_coin = False
        if not sent:
            return False
        self.roof.acknowledge(self._roof_assessment, sent)
        now = time.monotonic() if now is None else now
        if decision.action in ("LEFT", "RIGHT", "DOUBLE_LEFT", "DOUBLE_RIGHT"):
            self.current_lane = decision.target_lane
            self.pending_lane = decision.target_lane
            mult = 1.6 if decision.action.startswith("DOUBLE_") else 1.0
            self.lane_locked_until = now + self.config.lane_change_seconds * mult
            if is_coin:
                self.coin_locked_until = now + self.config.coin_cooldown_seconds
            # Camera motion during a lane change is not object approach/exit motion.
            self.memory.clear_motion()
        else:
            self.airborne_until = now + (self.config.jump_seconds if decision.action == "UP"
                                         else self.config.roll_seconds)
            self.memory.mark_handled(decision.obstacle_id)
        return True
