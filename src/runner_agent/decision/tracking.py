"""Encounter identity, bounded history and image-depth prediction."""

from collections import deque
from dataclasses import dataclass, field
from statistics import median
from ..perception.schema import ObstacleEntity

@dataclass
class Approach:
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

    def clears_lane_change(self, at, mapper, source_lane, duration):
        """A missing side car may clear the swept player path before screen exit.

        Requires stable camera history (caller), >=100 ms missing, a clipped
        lethal track and a consistently outward inner edge. Do not use a frozen
        bottom-Y/TTC=0 to keep an already passing side car locked forever.
        """
        obs = self.observation
        if (not obs.is_lethal or obs.track_id is None or obs.norm_bottom_y < .97
                or at-self.last_seen < .10 or len(self.edges) < 3 or duration <= 0):
            return False
        right = obs.norm_center_x > .8
        if not right and obs.norm_center_x >= .2:
            return False
        target = 2 if right else 0
        if abs(target-source_lane) != 1:
            return False
        outer_edge = obs.norm_center_x + (obs.norm_w/2 if right else -obs.norm_w/2)
        if (right and outer_edge < .99) or (not right and outer_edge > .01):
            return False
        index = 1 if right else 2
        edges = list(self.edges)[-3:]
        if edges[-1][0]-edges[0][0] < .08:
            return False
        rates = [(b[index]-a[index])/(b[0]-a[0]) for i,a in enumerate(edges)
                 for b in edges[i+1:] if b[0]-a[0] >= .04]
        if not rates or (min(rates) <= .25 if right else max(rates) >= -.25):
            return False
        speed = min(rates) if right else max(rates)
        left, bound = mapper.get_lane_boundaries(1.)
        pitch = bound-left
        if pitch <= 0:
            return False
        center = (left+bound)/2
        start = center+(source_lane-1)*pitch
        finish = center+(target-1)*pitch
        # Approximate player half-width is 2 units in a 20-unit lane. Include
        # the whole transition, not only its final position.
        margin = .10*pitch
        for step in range(7):
            t = duration*step/6
            player = start+(finish-start)*step/6
            edge = edges[-1][index]+speed*(at-self.last_seen+t)
            intersects = player+margin >= edge if right else player-margin <= edge
            if intersects:
                return False
        return True


class EncounterMemory:
    """Own encounter lifecycle. No risk scores, action selection or game I/O."""
    def __init__(self, config, locate_obstacle):
        self.config = config
        self.locate_obstacle = locate_obstacle
        self.encounters = {}
        self.next_id = 0

    def update(self, by_lane, sample_at, motion_valid=True):
        if not motion_valid:
            self.clear_motion()
        nearest = {}
        for lane, items in by_lane.items():
            for obs in items:
                key = self.key(lane, obs)
                if key not in nearest or obs.norm_bottom_y > nearest[key].norm_bottom_y:
                    nearest[key] = obs
        for key, obs in nearest.items():
            old = self.encounters.get(key)
            retention = (self.config.obstacle_memory_seconds if obs.is_lethal
                         else self.config.barrier_memory_seconds)
            # A receding nearest object indicates the next obstacle in that lane.
            if (old is None or sample_at - old.last_seen > retention
                    or (obs.track_id is None and obs.norm_bottom_y < old.bottom_y - 0.12)):
                self.next_id += 1
                old = Approach(self.next_id, obs.norm_bottom_y, sample_at)
                self.encounters[key] = old
            if motion_valid and (not old.samples or sample_at > old.last_seen):
                old.samples.append((sample_at, obs.norm_bottom_y))
                old.edges.append((sample_at, obs.norm_center_x-obs.norm_w/2,
                                  obs.norm_center_x+obs.norm_w/2))
            old.bottom_y = obs.norm_bottom_y
            old.last_seen = sample_at
            old.observation = obs
            old.lane = self.locate_obstacle(obs)[0]
        self.encounters = {
            k: v for k, v in self.encounters.items()
            if sample_at - v.last_seen <= (self.config.obstacle_memory_seconds
                if v.observation.is_lethal else self.config.barrier_memory_seconds)
        }

    @staticmethod
    def key(lane, obs):
        return ('track', obs.track_id) if obs.track_id is not None else (lane, obs.name)

    def discard_tracks(self, track_ids):
        for track_id in track_ids:
            if track_id is not None:
                self.encounters.pop(('track', track_id), None)

    def clear_motion(self):
        """Camera movement invalidates approach rates, not encounter identity."""
        for encounter in self.encounters.values():
            encounter.samples.clear()
            encounter.edges.clear()

    def mark_handled(self, ident):
        for encounter in self.encounters.values():
            if encounter.ident == ident:
                encounter.handled = True
