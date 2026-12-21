"""Clean, modular obstacle & mushroom decision planner for Bear Run."""
from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Iterable

import cv2
import numpy as np

from runner_agent.perception.schema import ObstacleEntity

from .boardwalk import BoardwalkMapper

POWERUP_PRIORITY: dict[str, int] = {
    "glider": 4,      # Mandatory broken-track flight pickup to cross chasm
    "chest": 3,       # Converts all obstacles ahead into gold coins (highest non-traversal reward)
    "tiger_egg": 2,   # Grants invincible tiger mount rampage
    "mushroom": 1,    # Launches Bear over rear hazards and rivers
}


def _detect_plank_seam_peaks(frame: np.ndarray, col_wood: np.ndarray) -> list[float]:
    """Locate up to 2 dominant dark longitudinal plank seam troughs across the lower boardwalk."""
    h, w = frame.shape[:2]
    if w < 40 or h < 40:
        return []
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
    band = gray[int(h * 0.80) : int(h * 0.85), :].mean(axis=0)
    smooth = np.convolve(band, np.ones(5, dtype=np.float32) / 5.0, mode="same")
    win = max(7, int(round(w * 0.048)) | 1)
    pad = win // 2
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(smooth, pad, mode="edge"), win)
    base = np.median(windows, axis=-1)
    dark_score = base - smooth
    # Mask by neighborhood wood density (not single-column) so dark plank cracks surrounded by wood stay detectable.
    local_wood = np.convolve(col_wood.astype(np.float32), np.ones(max(9, win // 2), dtype=np.float32) / max(9, win // 2), mode="same")
    dark_score[local_wood < 0.45] = 0.0

    lo, hi = int(w * 0.14), int(w * 0.86)
    if hi <= lo:
        return []
    peaks: list[float] = []
    min_sep = max(6, int(w * 0.14))
    ds = dark_score.copy()
    for _ in range(3):
        idx = int(np.argmax(ds[lo:hi])) + lo
        if ds[idx] < 14.0:
            break
        peaks.append(idx / float(w))
        ds[max(0, idx - min_sep) : min(w, idx + min_sep)] = 0.0
    peaks.sort()
    return peaks


def observe_bear_lane(frame: np.ndarray, mapper: BoardwalkMapper | None = None) -> int | None:
    """Detect Bear's active lane (0/1/2) via plank seams and shadow-resistant multi-band curbs."""
    if frame is None or frame.size == 0:
        return None
    h, w = frame.shape[:2]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    strip = hsv[int(h * 0.78) : int(h * 0.90), :, :]
    wood_mask = (
        (strip[:, :, 0] >= 10)
        & (strip[:, :, 0] <= 28)
        & (strip[:, :, 1] >= 45)
        & (strip[:, :, 1] <= 170)
        & (strip[:, :, 2] >= 110)
    )
    col_wood = wood_mask.mean(axis=0)
    wl = float(col_wood[int(w * 0.02) : int(w * 0.16)].mean())
    wm = float(col_wood[int(w * 0.40) : int(w * 0.60)].mean())
    wr = float(col_wood[int(w * 0.84) : int(w * 0.98)].mean())
    # Ignore frames where center boardwalk is occluded (ocean, canyon, or foreground popups).
    if wm < 0.55:
        return None

    # Beach boardwalk cyan-blue side rails sit at x=0.08..0.30 (L0) or x=0.70..0.92 (L2);
    # check them BEFORE symmetric plank-seam checks because outer cliff dirt/sand can match wood_mask.
    rail_mask = (
        (strip[:, :, 0] >= 88)
        & (strip[:, :, 0] <= 116)
        & (strip[:, :, 1] >= 105)
        & (strip[:, :, 2] >= 115)
    )
    rail_l = float(rail_mask[:, int(w * 0.08) : int(w * 0.30)].mean())
    rail_r = float(rail_mask[:, int(w * 0.70) : int(w * 0.92)].mean())
    if rail_l >= 0.16 and rail_r < 0.06 and wr >= 0.45:
        return 0
    if rail_r >= 0.16 and rail_l < 0.06 and wl >= 0.45:
        return 2

    if max(wl, wr) < 0.70:
        return None

    # Genuine off-road edges show forest grass (H=28..85) OR beach boardwalk blue curb/lagoon (H=85..118),
    # whereas Bear shadows or passing wood/rock obstacles on L1 lack sustained off-road color across heights.
    off_mask = (strip[:, :, 0] >= 28) & (strip[:, :, 0] <= 118) & (strip[:, :, 1] >= 40) & (strip[:, :, 2] >= 60)
    off_l = float(off_mask[:, int(w * 0.02) : int(w * 0.15)].mean())
    off_r = float(off_mask[:, int(w * 0.85) : int(w * 0.98)].mean())

    # 1. Symmetric inner plank divider seams directly confirm center lane L1 even under partial curb shadows.
    if min(wl, wr) >= 0.40:
        peaks = _detect_plank_seam_peaks(frame, col_wood)
        if len(peaks) >= 2:
            left_seams = [x for x in peaks if 0.22 <= x <= 0.39]
            right_seams = [x for x in peaks if 0.61 <= x <= 0.78]
            if left_seams and right_seams:
                s1 = min(left_seams, key=lambda x: abs(x - 0.30))
                s2 = min(right_seams, key=lambda x: abs(x - 0.70))
                if abs(0.5 * (s1 + s2) - 0.50) <= 0.08:
                    return 1

    # Lower verification strip below Bear's shadow and most foreground barriers (skipped if frame ends above y=0.94).
    bot = hsv[int(h * 0.91) : int(h * 0.97), :, :]
    bot_wood = (
        (bot[:, :, 0] >= 10)
        & (bot[:, :, 0] <= 28)
        & (bot[:, :, 1] >= 45)
        & (bot[:, :, 1] <= 170)
        & (bot[:, :, 2] >= 110)
    )
    bot_wm = float(bot_wood[:, int(w * 0.40) : int(w * 0.60)].mean())
    if bot_wm >= 0.45:
        bot_wl = float(bot_wood[:, int(w * 0.02) : int(w * 0.15)].mean())
        bot_wr = float(bot_wood[:, int(w * 0.85) : int(w * 0.98)].mean())
        bot_off = (bot[:, :, 0] >= 28) & (bot[:, :, 0] <= 118) & (bot[:, :, 1] >= 40) & (bot[:, :, 2] >= 60)
        bot_off_l = float(bot_off[:, int(w * 0.02) : int(w * 0.15)].mean())
        bot_off_r = float(bot_off[:, int(w * 0.85) : int(w * 0.98)].mean())
    else:
        bot_wl, bot_wr, bot_off_l, bot_off_r = wl, wr, off_l, off_r

    # 2. Curb asymmetry requires genuine persistent off-road grass/rail evidence on the outer edge (no shadow flips).
    diff = wr - wl
    if diff >= 0.36 and wr >= 0.70 and off_l >= 0.32 and off_r < 0.20 and bot_off_l >= 0.25 and bot_wl <= 0.65:
        return 0
    if diff <= -0.36 and wl >= 0.70 and off_r >= 0.32 and off_l < 0.20 and bot_off_r >= 0.25 and bot_wr <= 0.65:
        return 2
    if abs(diff) < 0.36 and min(wl, wr) >= 0.55 and off_l < 0.20 and off_r < 0.20:
        return 1
    return None


def observe_bear_airborne(frame: np.ndarray) -> bool:
    """Detect whether Bear is visibly mid-jump (torso lifted above feet band y=0.64..0.70)."""
    if frame is None or frame.size == 0:
        return False
    h, w = frame.shape[:2]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    up = hsv[int(h * 0.43) : int(h * 0.50), int(w * 0.41) : int(w * 0.59)]
    lo = hsv[int(h * 0.64) : int(h * 0.70), int(w * 0.43) : int(w * 0.57)]
    up_red = float((((up[:, :, 0] <= 10) | (up[:, :, 0] >= 172)) & (up[:, :, 1] >= 95) & (up[:, :, 2] >= 75)).mean())
    lo_red = float((((lo[:, :, 0] <= 10) | (lo[:, :, 0] >= 172)) & (lo[:, :, 1] >= 95) & (lo[:, :, 2] >= 75)).mean())
    return up_red >= 0.14 and lo_red <= 0.20 and up_red > lo_red


@dataclass(frozen=True)
class BearPlannerConfig:
    min_confidence: float = 0.28
    behind_y_cutoff: float = 0.83
    lookahead_y: float = 0.34
    excavator_lookahead_y: float = 0.27
    tiger_lookahead_y: float = 0.29
    lethal_danger_y: float = 0.46
    jump_trigger_y: float = 0.45
    roll_trigger_y: float = 0.45
    mushroom_min_y: float = 0.22
    mushroom_max_y: float = 0.64
    mushroom_cooldown_seconds: float = 0.65
    jump_lock_seconds: float = 0.72
    roll_lock_seconds: float = 0.58
    lateral_lock_seconds: float = 0.34


@dataclass
class BearDecision:
    action: str
    reason: str
    target_lane: int
    source_lane: int
    lane_threats: list[float]
    blocked: bool = False


class BearRunPlanner:
    """Tracks ego lane and turns projected Bear Run YOLO detections into safe swipes."""

    def __init__(self, mapper: BoardwalkMapper | None = None, config: BearPlannerConfig | None = None) -> None:
        self.mapper = mapper or BoardwalkMapper()
        self.cfg = config or BearPlannerConfig()
        self.ego_lane = 1
        self._jump_until = 0.0
        self._last_jump_at = -99.0
        self._roll_until = 0.0
        self._last_roll_at = -99.0
        self._lateral_until = 0.0
        self._last_lateral_at = -99.0
        self._last_excavator_at = -99.0
        self._sync_block_until = 0.0
        self._prev_lane: int | None = None
        self._last_mushroom_at = -99.0
        self._vis_lane_streak = 0
        self._vis_lane_candidate: int | None = None
        self._mount_streak = 0
        self._mounted_until = 0.0
        self._tiger_egg_until = 0.0
        self._airborne_until = 0.0
        self._airborne_started_at = -99.0
        self._airborne_run_streak = 0
        self._wide_jump_mem_until = 0.0
        self._last_coin_at = -99.0
        self.last_bear_pose: str | None = None

    def reset(self) -> None:
        self.ego_lane = 1
        self.mapper.apply_lane(1, only_if_calibrated=True)
        self._jump_until = 0.0
        self._last_jump_at = -99.0
        self._roll_until = 0.0
        self._last_roll_at = -99.0
        self._lateral_until = 0.0
        self._last_lateral_at = -99.0
        self._last_excavator_at = -99.0
        self._sync_block_until = 0.0
        self._prev_lane = None
        self._last_mushroom_at = -99.0
        self._vis_lane_streak = 0
        self._vis_lane_candidate = None
        self._mount_streak = 0
        self._mounted_until = 0.0
        self._tiger_egg_until = 0.0
        self._airborne_until = 0.0
        self._airborne_started_at = -99.0
        self._airborne_run_streak = 0
        self._wide_jump_mem_until = 0.0
        self._last_coin_at = -99.0
        self.last_bear_pose = None

    def is_mushroom_airborne(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        return now < self._airborne_until

    def sync_visual_lane(self, visual_lane: int | None, *, now: float | None = None) -> bool:
        """Self-heal ego_lane if an ADB swipe was dropped or Bear spawned offset."""
        if visual_lane is None:
            self._vis_lane_streak = 0
            self._vis_lane_candidate = None
            return False
        now = time.monotonic() if now is None else now
        if now - self._last_lateral_at < 0.42 or now < self._sync_block_until:
            self._vis_lane_streak = 0
            return False
        if visual_lane == self.ego_lane:
            self._vis_lane_streak = 0
            self._vis_lane_candidate = visual_lane
            return False
        if visual_lane == self._vis_lane_candidate:
            self._vis_lane_streak += 1
        else:
            self._vis_lane_candidate = visual_lane
            self._vis_lane_streak = 1
        if self._vis_lane_streak >= 3:
            self.ego_lane = visual_lane
            self.mapper.apply_lane(self.ego_lane, only_if_calibrated=True)
            self._vis_lane_streak = 0
            return True
        return False

    def mapper_lane(self, visual_lane: int | None, *, now: float | None = None) -> int:
        """During active post-swipe animation lock, trust ego_lane instead of stale visual curb."""
        now = time.monotonic() if now is None else now
        if now < self._sync_block_until:
            return self.ego_lane
        return visual_lane if visual_lane is not None else self.ego_lane

    def notify_executed(self, action: str, *, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        prev = self.ego_lane
        if action == "LEFT":
            self.ego_lane = max(0, self.ego_lane - 1)
            self.mapper.apply_lane(self.ego_lane, only_if_calibrated=True)
            self._prev_lane = prev
            self._lateral_until = now + self.cfg.lateral_lock_seconds
            self._last_lateral_at = now
            self._sync_block_until = now + 0.42
        elif action == "RIGHT":
            self.ego_lane = min(2, self.ego_lane + 1)
            self.mapper.apply_lane(self.ego_lane, only_if_calibrated=True)
            self._prev_lane = prev
            self._lateral_until = now + self.cfg.lateral_lock_seconds
            self._last_lateral_at = now
            self._sync_block_until = now + 0.42
        elif action == "DOUBLE_LEFT":
            self.ego_lane = 0
            self.mapper.apply_lane(self.ego_lane, only_if_calibrated=True)
            self._prev_lane = prev
            self._lateral_until = now + max(0.75, self.cfg.lateral_lock_seconds * 2.4)
            self._last_lateral_at = now
            self._sync_block_until = now + 0.85
        elif action == "DOUBLE_RIGHT":
            self.ego_lane = 2
            self.mapper.apply_lane(self.ego_lane, only_if_calibrated=True)
            self._prev_lane = prev
            self._lateral_until = now + max(0.75, self.cfg.lateral_lock_seconds * 2.4)
            self._last_lateral_at = now
            self._sync_block_until = now + 0.85
        elif action == "UP":
            self._jump_until = now + self.cfg.jump_lock_seconds
            self._last_jump_at = now
        elif action == "DOWN":
            self._roll_until = now + self.cfg.roll_lock_seconds
            self._last_roll_at = now

    def _adjacent_order(self) -> list[int]:
        if self.ego_lane == 0:
            return [1]
        if self.ego_lane == 2:
            return [1]
        return [0, 2]

    def _lane_move_action(self, target_lane: int) -> str:
        if target_lane == self.ego_lane:
            return "NOOP"
        if target_lane - self.ego_lane <= -2:
            return "DOUBLE_LEFT"
        if target_lane - self.ego_lane >= 2:
            return "DOUBLE_RIGHT"
        return "LEFT" if target_lane < self.ego_lane else "RIGHT"

    def decide(
        self,
        entities: Iterable[ObstacleEntity],
        *,
        now: float | None = None,
        visual_airborne: bool = False,
    ) -> BearDecision:
        now = time.monotonic() if now is None else now
        lane_threats = [0.0, 0.0, 0.0]
        lane_obstacles: list[list[tuple[ObstacleEntity, tuple[int, ...]]]] = [[], [], []]
        mushrooms: list[tuple[ObstacleEntity, int]] = []
        powerups: list[tuple[ObstacleEntity, int]] = []
        coins: list[tuple[ObstacleEntity, int]] = []
        best_bear_pose: tuple[float, str] | None = None
        saw_mount = False
        recently_jumped = (now - self._last_jump_at) < 1.35

        for ent in entities:
            if ent.confidence < self.cfg.min_confidence:
                continue
            if ent.is_player:
                if ent.name in ("bear_run", "bear_air", "bear_roll") and ent.confidence >= 0.42:
                    if best_bear_pose is None or ent.confidence > best_bear_pose[0]:
                        best_bear_pose = (ent.confidence, ent.name)
                continue
            if ent.is_coin:
                if (
                    ent.confidence >= 0.38
                    and 0.26 <= ent.norm_bottom_y <= 0.60
                    and 0.14 <= ent.norm_center_x <= 0.84
                    and not (ent.norm_center_x < 0.27 and ent.norm_bottom_y < 0.54)
                ):
                    c_lane = self.mapper.classify_lane(ent.norm_center_x, ent.norm_bottom_y)
                    coins.append((ent, c_lane))
                continue
            # Detect underfoot mushroom launch BEFORE behind_y_cutoff (close mushrooms often hit by=0.85..0.98 at takeoff).
            # Require >= 0.58 confidence AND wide dome pixel aspect (h/w <= 0.86 on real boxes) so giant round
            # foreground coins flying into the camera (h/w ~ 0.95..1.10) NEVER trigger a false airborne freeze!
            if ent.is_mushroom:
                bx1, by1, bx2, by2 = ent.box
                pw, ph = max(1, bx2 - bx1), max(1, by2 - by1)
                looks_like_round_coin = pw >= 40 and (ph / pw) >= 0.86
                if (
                    ent.confidence >= 0.58
                    and not looks_like_round_coin
                    and (
                        (ent.norm_bottom_y >= 0.58 and ent.norm_w >= 0.36)
                        or (ent.norm_bottom_y >= 0.72 and ent.norm_w >= 0.45 and 0.28 <= ent.norm_center_x <= 0.72)
                    )
                ):
                    m_cov = self.mapper.occupied_lanes(ent.norm_center_x, min(ent.norm_bottom_y, 0.88), ent.norm_w)
                    if self.ego_lane in m_cov or (ent.norm_bottom_y >= 0.72 and 0.30 <= ent.norm_center_x <= 0.70):
                        if now >= self._airborne_until:
                            self._airborne_started_at = now
                            self._airborne_run_streak = 0
                        self._airborne_until = max(self._airborne_until, now + 2.45)
                if ent.norm_bottom_y <= self.cfg.behind_y_cutoff and self.cfg.mushroom_min_y <= ent.norm_bottom_y <= self.cfg.mushroom_max_y:
                    m_lane = self.mapper.classify_lane(ent.norm_center_x, ent.norm_bottom_y)
                    mushrooms.append((ent, m_lane))
                continue
            # Detect mount Tiger BEFORE behind_y_cutoff (mounted tiger under Bear often sits at bottom_y=0.75..0.95).
            mount_min_y = 0.45 if now < self._tiger_egg_until else 0.62
            if ent.name == "tiger" and 0.32 <= ent.norm_center_x <= 0.68 and ent.norm_bottom_y >= mount_min_y:
                saw_mount = True
                continue
            if ent.norm_bottom_y > self.cfg.behind_y_cutoff:
                continue
            if ent.is_powerup or ent.name in ("glider", "chest", "tiger_egg"):
                min_y = 0.18 if ent.name == "glider" else self.cfg.mushroom_min_y
                if min_y <= ent.norm_bottom_y <= self.cfg.mushroom_max_y:
                    p_lane = self.mapper.classify_lane(ent.norm_center_x, ent.norm_bottom_y)
                    if ent.name == "tiger_egg" and p_lane == self.ego_lane and ent.norm_bottom_y >= 0.42:
                        self._tiger_egg_until = max(self._tiger_egg_until, now + 2.4)
                        self._mounted_until = max(self._mounted_until, now + 2.2)
                    powerups.append((ent, p_lane))
                continue
            if not (ent.is_lethal or ent.is_jump or ent.is_roll):
                continue
            # Do not re-trigger UP on the exact same wide gopher_pit / rolling_log still passing underfoot after a jump.
            if recently_jumped and ent.name in ("gopher_pit", "rolling_log") and ent.norm_bottom_y >= 0.58:
                continue
            # Rolling logs, gopher pits, and wide 3-lane jump/roll billboards always span all 3 lanes.
            if ent.name in ("rolling_log", "gopher_pit") or (
                ent.name in ("jump_barrier", "roll_barrier")
                and ((ent.norm_w >= 0.34 and ent.norm_bottom_y <= 0.68) or ent.norm_w >= 0.45)
            ):
                lanes = (0, 1, 2)
            # L-shaped excavators always span exactly 2 lanes (bucket + cab toward one curb), never all 3.
            elif ent.name == "excavator":
                bl_e, br_e = self.mapper.get_lane_boundaries(ent.norm_bottom_y)
                center_w = max(0.04, br_e - bl_e)
                e_mid = 0.5 * (bl_e + br_e)
                ex1 = ent.norm_center_x - 0.5 * ent.norm_w
                ex2 = ent.norm_center_x + 0.5 * ent.norm_w
                pen_l0 = max(0.0, bl_e - ex1)
                pen_l2 = max(0.0, ex2 - br_e)
                # Scale side-penetration threshold proportionally to lane width so far L0+L1 excavators never flip to (1,2).
                pen_tol = min(0.035, 0.22 * center_w)
                deep_side = max(0.065, 0.45 * center_w)
                if self.ego_lane == 0 and pen_l0 > deep_side:
                    lanes = (0, 1)
                elif self.ego_lane == 2 and pen_l2 > deep_side:
                    lanes = (1, 2)
                elif self.ego_lane == 0 and ent.norm_center_x > bl_e + 0.15 * center_w and pen_l2 >= pen_tol:
                    lanes = (1, 2)
                elif self.ego_lane == 2 and ent.norm_center_x < br_e - 0.15 * center_w and pen_l0 >= pen_tol:
                    lanes = (0, 1)
                elif self.ego_lane == 0 and pen_l0 >= max(0.025, 0.30 * center_w) and pen_l0 >= pen_l2:
                    lanes = (0, 1)
                elif self.ego_lane == 2 and pen_l2 >= max(0.025, 0.30 * center_w) and pen_l2 >= pen_l0:
                    lanes = (1, 2)
                elif pen_l0 > pen_l2 + pen_tol * 0.5:
                    lanes = (0, 1)
                elif pen_l2 > pen_l0 + pen_tol * 0.5:
                    lanes = (1, 2)
                elif pen_l0 <= pen_tol and ent.norm_center_x >= bl_e + 0.35 * center_w:
                    lanes = (1, 2)
                elif pen_l2 <= pen_tol and ent.norm_center_x <= br_e - 0.35 * center_w:
                    lanes = (0, 1)
                else:
                    lanes = (1, 2) if ent.norm_center_x >= e_mid else (0, 1)
            # Single-lane obstacles (including tigers with wide swinging arms and normal wood crates) stay in their center lane;
            # giant wide rolling boulders labeled as `block` (w >= max(0.16, 1.55*center_w)) fall through to multi-lane occupied_lanes()
            # even at y=0.36..0.44 where perspective makes their raw norm_w ~ 0.18..0.28 (< 0.30).
            elif (
                ent.name in ("tiger", "ground_hazard")
                or (
                    ent.name == "block"
                    and ent.norm_w < max(0.16, 1.55 * max(0.04, self.mapper.get_lane_boundaries(ent.norm_bottom_y)[1] - self.mapper.get_lane_boundaries(ent.norm_bottom_y)[0]))
                )
                or (ent.name in ("jump_barrier", "roll_barrier") and ent.norm_w < 0.34)
            ):
                lanes = (self.mapper.classify_lane(ent.norm_center_x, ent.norm_bottom_y),)
            else:
                lanes = self.mapper.occupied_lanes(ent.norm_center_x, ent.norm_bottom_y, ent.norm_w)
            for lane in lanes:
                lane_obstacles[lane].append((ent, lanes))
                if ent.norm_bottom_y > lane_threats[lane]:
                    lane_threats[lane] = round(ent.norm_bottom_y, 3)

        # Only the mushroom's stem lane (and close center overlaps within 0.12) reliably launches Bear over rear hazards;
        # do NOT zero out adjacent lanes just because a mushroom's wide round cap overhangs them!
        safe_mushroom_lanes: set[int] = set()
        safe_powerup_lanes: set[int] = set()
        lane_reward_rank: dict[int, int] = {}
        safe_rewards: list[tuple[int, float, int, ObstacleEntity]] = []
        dodge_threats = list(lane_threats)
        ego_safe_mushroom_y = -1.0
        for m_ent, m_lane in mushrooms:
            bl_m, br_m = self.mapper.get_lane_boundaries(m_ent.norm_bottom_y)
            cand_lanes = {m_lane}
            for adj_l, seam_x in ((0, bl_m), (1, bl_m), (1, br_m), (2, br_m)):
                if abs(m_ent.norm_center_x - seam_x) <= 0.06:
                    cand_lanes.add(adj_l)
            for ml in cand_lanes:
                front_blockers = [
                    obs.norm_bottom_y
                    for obs, _ in lane_obstacles[ml]
                    if obs.norm_bottom_y >= m_ent.norm_bottom_y - 0.03
                ]
                if not front_blockers:
                    safe_mushroom_lanes.add(ml)
                    if ml == self.ego_lane:
                        ego_safe_mushroom_y = max(ego_safe_mushroom_y, m_ent.norm_bottom_y)
                    dodge_threats[ml] = 0.0
                    rank = POWERUP_PRIORITY["mushroom"]
                    lane_reward_rank[ml] = max(lane_reward_rank.get(ml, 0), rank)
                    # Only target the mushroom's true stem lane (m_lane) for active chasing so overhanging cap edges
                    # near a lane seam never lure Bear off the real river mushroom onto an adjacent coin-trap lane!
                    if ml == m_lane:
                        safe_rewards.append((rank, m_ent.norm_bottom_y, ml, m_ent))

        for p_ent, p_lane in powerups:
            front_blockers = [
                obs.norm_bottom_y
                for obs, _ in lane_obstacles[p_lane]
                if obs.norm_bottom_y >= p_ent.norm_bottom_y - 0.04
            ]
            if not front_blockers:
                safe_powerup_lanes.add(p_lane)
                rank = POWERUP_PRIORITY.get(p_ent.name, 2)
                lane_reward_rank[p_lane] = max(lane_reward_rank.get(p_lane, 0), rank)
                safe_rewards.append((rank, p_ent.norm_bottom_y, p_lane, p_ent))

        def _trigger_y_for(obs: ObstacleEntity) -> float:
            if obs.name == "gopher_pit":
                return round(min(0.50, self.cfg.jump_trigger_y + 0.02), 3)
            is_leg_wide = obs.name == "jump_barrier" and (
                (obs.norm_w >= 0.34 and obs.norm_bottom_y <= 0.65) or obs.norm_w >= 0.48
            )
            if obs.name == "rolling_log" or is_leg_wide:
                return round(max(0.35, self.cfg.jump_trigger_y - 0.09), 3)
            if obs.is_roll:
                return round(self.cfg.roll_trigger_y, 3)
            return round(self.cfg.jump_trigger_y, 3)

        def _eval_move_risk(lane: int) -> tuple[float, float, bool]:
            """Evaluate target lane risk across the frontmost obstacle and immediate 2nd-wave follow-up."""
            if lane in safe_mushroom_lanes or dodge_threats[lane] == 0.0:
                return 0.0, 0.0, False
            # Account for real ~170ms ADB swipe + ~150ms lateral slide (~0.10 y per lane crossed).
            step_lead = 0.10 * abs(lane - ego)
            ordered_lane = sorted(lane_obstacles[lane], key=lambda item: -item[0].norm_bottom_y)
            front_in_lane = ordered_lane[0][0]
            proj_y = front_in_lane.norm_bottom_y + step_lead
            if front_in_lane.is_lethal and proj_y >= self.cfg.lethal_danger_y:
                front_risk = 2.0 + proj_y
            elif front_in_lane.is_jump or front_in_lane.is_roll:
                trig = _trigger_y_for(front_in_lane)
                if proj_y >= trig:
                    front_risk = 1.6 + proj_y
                elif proj_y >= trig - 0.05:
                    front_risk = 0.65 + proj_y
                else:
                    front_risk = 0.15 + proj_y
            else:
                front_risk = 0.25 + proj_y

            second_obs = next(
                (obs for obs, _ in ordered_lane[1:] if front_in_lane.norm_bottom_y - obs.norm_bottom_y >= 0.045),
                None,
            )
            if second_obs is None:
                return front_risk, front_risk, False

            gap = front_in_lane.norm_bottom_y - second_obs.norm_bottom_y
            proj_y2 = second_obs.norm_bottom_y + step_lead
            landing_trap = (
                (front_in_lane.is_jump or front_in_lane.is_roll)
                and second_obs.is_lethal
                and gap <= 0.14
                and proj_y2 >= 0.24
            )
            if landing_trap:
                return front_risk + 0.90, front_risk, True
            if proj_y2 >= 0.22:
                return front_risk + 0.16 + 0.25 * max(0.0, proj_y2 - 0.22), front_risk, False
            return front_risk, front_risk, False

        def _post_move_risk(lane: int) -> float:
            return _eval_move_risk(lane)[0]

        if saw_mount:
            self._mount_streak += 1
            if self._mount_streak >= (1 if (now < self._tiger_egg_until or now < self._mounted_until + 0.60) else 2):
                self._mounted_until = max(self._mounted_until, now + (0.60 if now < self._tiger_egg_until else 0.45))
        else:
            self._mount_streak = 0

        ego = self.ego_lane
        self.last_bear_pose = best_bear_pose[1] if best_bear_pose is not None else None
        yolo_airborne = self.last_bear_pose == "bear_air"
        yolo_rolling = self.last_bear_pose == "bear_roll"
        if now < self._mounted_until:
            return BearDecision("NOOP", "tiger_mount_rampage", ego, ego, lane_threats)
        ego_obs = sorted(lane_obstacles[ego], key=lambda item: -item[0].norm_bottom_y)
        # During a mushroom bounce flight, stay on lane until landing; unlock early if YOLO confirms sustained bear_run touchdown.
        if now < self._airborne_until:
            if (
                (now - self._airborne_started_at) >= 0.32
                and best_bear_pose is not None
                and best_bear_pose[1] == "bear_run"
                and best_bear_pose[0] >= 0.78
            ):
                self._airborne_run_streak += 1
                if self._airborne_run_streak >= 3:
                    self._airborne_until = 0.0
                    self._airborne_run_streak = 0
            else:
                self._airborne_run_streak = 0
            if now < self._airborne_until:
                return BearDecision("NOOP", "mushroom_airborne", ego, ego, lane_threats)
        # Only let YOLO bear_air / bear_roll extend vertical lock after a real UP / DOWN action so boost-pad sprint crouch
        # (detected as bear_roll) or stray bear_air never blocks proactive early_dodge_excavator!
        yolo_air_active = yolo_airborne and ((now - self._last_jump_at) < 1.35 or now < self._airborne_until)
        yolo_roll_active = yolo_rolling and (now - self._last_roll_at) < 1.05
        jump_airborne = now < self._jump_until or yolo_air_active or (visual_airborne and (now - self._last_jump_at) < 1.25)
        in_vertical = jump_airborne or now < self._roll_until or yolo_roll_active
        in_lateral = now < self._lateral_until

        lane_safe_coins = [0, 0, 0]
        for c_ent, c_lane in coins:
            if not lane_obstacles[c_lane] or dodge_threats[c_lane] < c_ent.norm_bottom_y - 0.05:
                lane_safe_coins[c_lane] += 1

        wide_jump_ahead_y = max(
            (obs.norm_bottom_y for obs, lanes in lane_obstacles[ego] if len(lanes) == 3 and obs.is_jump),
            default=0.0,
        )
        if wide_jump_ahead_y >= 0.25:
            self._wide_jump_mem_until = max(self._wide_jump_mem_until, now + 0.45)
        wide_jump_guard = wide_jump_ahead_y >= 0.25 or now < self._wide_jump_mem_until

        def _chase_mushroom_decision() -> BearDecision | None:
            if not (safe_rewards and not in_lateral and not in_vertical):
                return None
            # Sort by priority rank (glider > chest > tiger_egg > mushroom), then prefer holding ego if already aligned, then coin bonus, then closest.
            ordered_rewards = sorted(
                safe_rewards,
                key=lambda item: (-item[0], 0 if item[2] == ego else 1, -lane_safe_coins[item[2]], -item[1]),
            )
            top_rank, _, top_lane, top_ent = ordered_rewards[0]
            # Hold ego lane when already aligned with an equal-or-higher-priority glider/chest/tiger_egg/mushroom
            # so Tier-4 chase_coin can NEVER lure Bear off a river mushroom onto an adjacent coin trap!
            if top_lane == ego and top_ent.name in ("glider", "chest", "tiger_egg", "mushroom"):
                return BearDecision("NOOP", f"hold_{top_ent.name}", ego, ego, lane_threats)
            urgent_pickup = top_ent.name in ("glider", "chest", "tiger_egg") or top_ent.norm_bottom_y >= 0.40
            if not urgent_pickup and (now - self._last_mushroom_at) < self.cfg.mushroom_cooldown_seconds:
                return None
            for _rank, _by, r_lane, r_ent in ordered_rewards:
                if r_lane == ego:
                    # Wait on ego mushroom rather than swiping away toward a lower-rank reward.
                    if _rank >= top_rank:
                        return None
                    continue
                # Do not stall ADB with a lateral/double swipe right before a full-track rolling_log/gopher_pit jump,
                # and never veer back into L1 for a distant mushroom while a just-dodged excavator is still passing beside Bear!
                if wide_jump_guard and r_ent.norm_bottom_y < max(wide_jump_ahead_y, 0.30) + 0.08:
                    continue
                if (r_lane == 1 or abs(r_lane - ego) == 2) and r_ent.is_mushroom and r_ent.norm_bottom_y < 0.45 and (now - self._last_excavator_at) < 1.50:
                    continue
                tag = "mushroom" if r_ent.is_mushroom else r_ent.name
                if abs(r_lane - ego) == 1:
                    self._last_mushroom_at = now
                    if r_ent.name == "tiger_egg" and r_ent.norm_bottom_y >= 0.34:
                        self._tiger_egg_until = max(self._tiger_egg_until, now + 2.4)
                        self._mounted_until = max(self._mounted_until, now + 2.0)
                    return BearDecision(self._lane_move_action(r_lane), f"chase_{tag}", r_lane, ego, lane_threats)
                if (
                    abs(r_lane - ego) == 2
                    and (1 in safe_mushroom_lanes or 1 in safe_powerup_lanes or lane_threats[1] < 0.36)
                    and lane_threats[r_lane] < 0.38
                ):
                    self._last_mushroom_at = now
                    # For optional 2-lane mushrooms that are still far or have ANY obstacle in L1/target lane,
                    # step cleanly to L1 first instead of a blind 0.85s DOUBLE swipe (prevents 20261221_124250 desync).
                    if r_ent.is_mushroom and (r_ent.norm_bottom_y < 0.39 or lane_threats[1] > 0.0 or lane_threats[r_lane] > 0.0):
                        return BearDecision(self._lane_move_action(1), "chase_mushroom_step", 1, ego, lane_threats)
                    if r_ent.name == "tiger_egg" and r_ent.norm_bottom_y >= 0.34:
                        self._tiger_egg_until = max(self._tiger_egg_until, now + 2.4)
                        self._mounted_until = max(self._mounted_until, now + 2.0)
                    return BearDecision(self._lane_move_action(r_lane), f"chase_{tag}2", r_lane, ego, lane_threats)
            return None

        if ego_obs:
            front, front_lanes = ego_obs[0]
            by = front.norm_bottom_y
            ego_mushroom_ahead = (
                ego in safe_mushroom_lanes
                and ego_safe_mushroom_y >= by - 0.05
                and ego_safe_mushroom_y >= 0.36
            )
            adj = self._adjacent_order()
            bl, br = self.mapper.get_lane_boundaries(by)
            l1_mid = 0.5 * (bl + br)
            # For L-shaped excavators, prefer moving AWAY from the excavator's body center toward the open side.
            pref_side = 0 if (front.name == "excavator" and front.norm_center_x >= l1_mid) else 2 if front.name == "excavator" else None
            best_adj = min(
                adj,
                key=lambda l: (
                    round(_post_move_risk(l), 3),
                    dodge_threats[l],
                    -lane_reward_rank.get(l, 0),
                    -lane_safe_coins[l],
                    0 if (pref_side is not None and l == pref_side) else 1,
                    1 if (l == self._prev_lane and now - self._last_lateral_at < 0.75) else 0,
                    abs(l - 1),
                ),
            )
            all_blocked = all(dodge_threats[l] >= self.cfg.lookahead_y for l in (0, 1, 2))

            # 1. Immediate ego-lane lethal danger (highest emergency override; skip if already stepping on launch mushroom)
            # Fast oncoming `tiger` closes from y=0.36 to Bear's face in ~300ms at 5,000m+ speed (matching ADB + slide latency),
            # so trigger emergency dodge at y=0.34 whenever an adjacent lane's obstacle is further away than the tiger!
            emergency_y = (
                min(self.cfg.lethal_danger_y, 0.40 if safe_rewards else 0.34)
                if front.name == "tiger"
                else self.cfg.lethal_danger_y
            )
            if front.is_lethal and by >= emergency_y and not in_lateral and not ego_mushroom_ahead:
                best_risk = _post_move_risk(best_adj)
                # Never sidestep from outer clear side straight toward an excavator's body, or ping-pong back within 0.55s!
                safe_to_adj = not (pref_side is not None and ego == pref_side and best_adj == 1 and dodge_threats[1] >= by - 0.12)
                just_left_adj = best_adj == self._prev_lane and (now - self._last_lateral_at) < 0.55
                if just_left_adj and dodge_threats[best_adj] >= by - 0.06:
                    safe_to_adj = False
                adj_margin = 0.01 if front.name == "tiger" else 0.03
                # Post-action lookahead: avoid jumping straight into an un-clearable close obstacle if another option exists.
                if safe_to_adj and (best_risk < 1.5 or all_blocked) and (dodge_threats[best_adj] < by - adj_margin or all_blocked):
                    target = best_adj
                    if target != ego and (best_risk == 0.0 or dodge_threats[target] < by):
                        if front.name == "excavator":
                            self._last_excavator_at = now
                        act = self._lane_move_action(target)
                        return BearDecision(act, f"dodge_{front.name}", target, ego, lane_threats)
                other_lanes = [l for l in (0, 1, 2) if l != ego]
                furthest_safe = min(
                    other_lanes,
                    key=lambda l: (round(_post_move_risk(l), 3), dodge_threats[l], -lane_reward_rank.get(l, 0), -lane_safe_coins[l]),
                )
                reversing_escape2 = furthest_safe == self._prev_lane and (now - self._last_lateral_at) < 0.95
                if not reversing_escape2 and _post_move_risk(furthest_safe) < 1.6 and dodge_threats[furthest_safe] < dodge_threats[best_adj] - 0.12:
                    if front.name == "excavator":
                        self._last_excavator_at = now
                    act = self._lane_move_action(furthest_safe)
                    return BearDecision(act, f"escape2_{front.name}", furthest_safe, ego, lane_threats)
                if safe_to_adj and dodge_threats[best_adj] < by - 0.03:
                    if front.name == "excavator":
                        self._last_excavator_at = now
                    act = self._lane_move_action(best_adj)
                    return BearDecision(act, f"dodge_{front.name}", best_adj, ego, lane_threats)
                return BearDecision("NOOP", f"hold_wait_{front.name}", ego, ego, lane_threats, blocked=True)

            rear_lethal = next(
                (
                    obs
                    for obs, _ in ego_obs[1:]
                    if obs.is_lethal and 0.045 <= (by - obs.norm_bottom_y) <= 0.14
                ),
                None,
            )

            if front.is_jump and not in_vertical:
                # Only sidestep single-lane traps (ground_hazard) or jump->lethal landing traps into a clear adjacent lane.
                if (
                    len(front_lanes) == 1
                    and by >= self.cfg.lookahead_y
                    and not in_lateral
                    and (front.name == "ground_hazard" or rear_lethal is not None)
                ):
                    if dodge_threats[best_adj] == 0.0:
                        reason = (
                            "mushroom_dodge_hazard"
                            if best_adj in safe_mushroom_lanes
                            else f"sidestep_{front.name}"
                        )
                        act = self._lane_move_action(best_adj)
                        return BearDecision(act, reason, best_adj, ego, lane_threats)
                    mush_escape = [l for l in (0, 1, 2) if l != ego and l in safe_mushroom_lanes]
                    if mush_escape:
                        target = mush_escape[0]
                        act = self._lane_move_action(target)
                        return BearDecision(act, "mushroom_escape2", target, ego, lane_threats)
                if by >= _trigger_y_for(front):
                    return BearDecision("UP", f"jump_{front.name}", ego, ego, lane_threats)

            if front.is_roll and not in_vertical:
                if (
                    len(front_lanes) == 1
                    and rear_lethal is not None
                    and by >= self.cfg.lookahead_y
                    and not in_lateral
                    and dodge_threats[best_adj] == 0.0
                ):
                    act = self._lane_move_action(best_adj)
                    return BearDecision(act, f"sidestep_{front.name}", best_adj, ego, lane_threats)
                if by >= _trigger_y_for(front):
                    return BearDecision("DOWN", f"roll_{front.name}", ego, ego, lane_threats)

            # 1.5 Mushroom-first priority: actively steer onto any reachable safe mushroom ahead of early dodges!
            mush_dec = _chase_mushroom_decision()
            if mush_dec is not None:
                return mush_dec

            # 2. Early proactive sidestep (with 2-deep lookahead to avoid stepping into a landing trap or dead end)
            # Only genuinely narrow single-lane wooden `block` signs may hold briefly for front coins (and never past y=0.41);
            # wide boulders spanning >1.25x center lane width must dodge immediately so Bear never clips their rounded side!
            front_center_w = max(0.04, br - bl)
            single_static_block = (
                front.name == "block"
                and len(front_lanes) == 1
                and front.norm_w < max(0.15, 1.28 * front_center_w)
            )
            ego_coins_in_front = single_static_block and any(
                c_lane == ego and c_ent.norm_bottom_y >= by + 0.015 for c_ent, c_lane in coins
            )
            if (
                ego_coins_in_front
                and by < 0.41
                and not in_lateral
                and not in_vertical
                and dodge_threats[best_adj] < 0.38
            ):
                return BearDecision("NOOP", "hold_coins_before_block", ego, ego, lane_threats)

            other_lanes_clear = all(dodge_threats[l] == 0.0 for l in (0, 1, 2) if l != ego)
            early_y = (
                self.cfg.excavator_lookahead_y
                if front.name == "excavator"
                else self.cfg.tiger_lookahead_y
                if front.name == "tiger"
                else max(self.cfg.lookahead_y, 0.41)
                if (single_static_block and other_lanes_clear and lane_safe_coins[best_adj] == 0)
                else self.cfg.lookahead_y
            )
            if front.is_lethal and by >= early_y and not in_lateral and not in_vertical:
                def _front_is_clearable(lane: int) -> bool:
                    if not lane_obstacles[lane]:
                        return False
                    lead = max(lane_obstacles[lane], key=lambda item: item[0].norm_bottom_y)[0]
                    return lead.is_jump or lead.is_roll

                rev_win = 1.20 if (now - self._last_excavator_at) < 1.35 else 1.05
                reversing = best_adj == self._prev_lane and (now - self._last_lateral_at) < rev_win
                _, best_front_risk, best_trap = _eval_move_risk(best_adj)
                if (
                    not reversing
                    and not best_trap
                    and best_front_risk < 0.65
                    and (
                        dodge_threats[best_adj] == 0.0
                        or dodge_threats[best_adj] < by - 0.14
                        or _front_is_clearable(best_adj)
                    )
                ):
                    if front.name == "excavator":
                        self._last_excavator_at = now
                    act = self._lane_move_action(best_adj)
                    return BearDecision(act, f"early_dodge_{front.name}", best_adj, ego, lane_threats)
                other_lanes = [l for l in (0, 1, 2) if l != ego]
                furthest_safe = min(
                    other_lanes,
                    key=lambda l: (round(_post_move_risk(l), 3), dodge_threats[l], -lane_reward_rank.get(l, 0), -lane_safe_coins[l]),
                )
                reversing_escape2 = furthest_safe == self._prev_lane and (now - self._last_lateral_at) < 0.95
                # A 2-lane early escape (L0<->L2) must pass through L1: never plow sideways through another closer L1 lethal obstacle or a just-escaped L1!
                l1_blocker_y = max(
                    (obs.norm_bottom_y for obs, _ in lane_obstacles[1] if obs is not front and obs.is_lethal),
                    default=0.0,
                )
                mid_lane_unsafe = abs(furthest_safe - ego) == 2 and (
                    l1_blocker_y >= 0.34
                    or dodge_threats[1] >= 0.42
                    or (self._prev_lane == 1 and (now - self._last_lateral_at) < 1.25)
                )
                _, far_front_risk, far_trap = _eval_move_risk(furthest_safe)
                if (
                    not wide_jump_guard
                    and not reversing_escape2
                    and not mid_lane_unsafe
                    and not far_trap
                    and far_front_risk < 0.65
                    and (
                        dodge_threats[furthest_safe] == 0.0
                        or dodge_threats[furthest_safe] < dodge_threats[best_adj] - 0.14
                        or _front_is_clearable(furthest_safe)
                    )
                ):
                    if front.name == "excavator":
                        self._last_excavator_at = now
                    act = self._lane_move_action(furthest_safe)
                    return BearDecision(act, f"early_escape2_{front.name}", furthest_safe, ego, lane_threats)

        # 3. Positive mushroom/powerup chase when ego lane has no obstacles
        mush_dec = _chase_mushroom_decision()
        if mush_dec is not None:
            return mush_dec

        # 4. Safe opportunistic coin-trail chase (lowest priority: strictly obstacle-free corridor,
        #    OR far clearable jump/roll sections with >= 0.08y lead and zero lethal obstacles so Bear aligns onto the coin lane before jumping/rolling).
        def _lane_clear_for_coin(lane: int) -> bool:
            for obs, _lanes in lane_obstacles[lane]:
                if not (obs.is_jump or obs.is_roll) or obs.name == "ground_hazard":
                    return False
                if obs.norm_bottom_y >= _trigger_y_for(obs) - 0.08:
                    return False
            return True

        wide_jump_soon = wide_jump_ahead_y >= 0.30 and not _lane_clear_for_coin(ego)
        if (
            _lane_clear_for_coin(ego)
            and coins
            and not in_lateral
            and not in_vertical
            and not wide_jump_soon
            and (now - self._last_coin_at) >= 0.90
        ):
            lane_coins = [0, 0, 0]
            for _c_ent, c_lane in coins:
                if _lane_clear_for_coin(c_lane):
                    lane_coins[c_lane] += 1
            if lane_coins[ego] == 0:
                coin_cands = [
                    l
                    for l in self._adjacent_order()
                    if lane_coins[l] >= 2
                    and _lane_clear_for_coin(l)
                    and not (l == self._prev_lane and (now - self._last_lateral_at) < 1.40)
                ]
                if coin_cands:
                    best_coin_lane = max(coin_cands, key=lambda l: (lane_coins[l], -abs(l - 1)))
                    self._last_coin_at = now
                    return BearDecision(
                        self._lane_move_action(best_coin_lane),
                        "chase_coin",
                        best_coin_lane,
                        ego,
                        lane_threats,
                    )

        return BearDecision("NOOP", "clear", ego, ego, lane_threats)
