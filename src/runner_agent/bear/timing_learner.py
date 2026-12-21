"""Human keypress & ADB-latency timing learner for Bear Run obstacle triggers."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import json
from pathlib import Path
from statistics import median
import time
from typing import Iterable

from runner_agent.perception.schema import ObstacleEntity

from .boardwalk import BoardwalkMapper
from .planner import BearPlannerConfig

DEFAULT_LOG_PATH = Path("datasets/bear-run/human_timing.jsonl")
DEFAULT_PROFILE_PATH = Path("datasets/bear-run/timing_profile.json")

_MIN_TRIGGER_Y = 0.34
_MAX_TRIGGER_Y = 0.56
_HUMAN_KEY_LATENCY_MS = 45.0
_Y_PER_SEC_ESTIMATE = 0.24


@dataclass
class TimingProfile:
    jump_human_y: float | None = None
    roll_human_y: float | None = None
    dodge_human_y: float | None = None
    avg_adb_ms: float = 210.0
    human_jump_n: int = 0
    human_roll_n: int = 0
    human_dodge_n: int = 0
    ai_samples_n: int = 0


def _clamp_trigger_y(val: float) -> float:
    return round(max(_MIN_TRIGGER_Y, min(_MAX_TRIGGER_Y, float(val))), 3)


def adb_lead_compensation(avg_adb_ms: float) -> float:
    """Convert excess ADB swipe+roundtrip delay over direct keyboard press into screen-Y lead."""
    excess_s = max(0.0, (float(avg_adb_ms) - _HUMAN_KEY_LATENCY_MS) / 1000.0)
    return round(max(0.015, min(0.075, excess_s * _Y_PER_SEC_ESTIMATE)), 3)


def _match_target_obstacle(
    action: str,
    entities: Iterable[ObstacleEntity],
    ego_lane: int,
    mapper: BoardwalkMapper,
    *,
    min_conf: float = 0.25,
) -> tuple[ObstacleEntity, int] | None:
    """Pick the front-most relevant obstacle that explains a human/AI reaction."""
    cands: list[tuple[ObstacleEntity, int]] = []
    for ent in entities:
        if ent.is_coin or ent.is_player or ent.confidence < min_conf:
            continue
        if ent.norm_bottom_y > 0.85:
            continue
        if ent.name == "tiger" and 0.36 <= ent.norm_center_x <= 0.64 and ent.norm_bottom_y >= 0.62:
            continue
        lanes = mapper.occupied_lanes(ent.norm_center_x, ent.norm_bottom_y, ent.norm_w)
        if action == "UP":
            if (ent.is_jump or ent.name == "ground_hazard") and ego_lane in lanes:
                cands.append((ent, ego_lane))
        elif action == "DOWN":
            if ent.is_roll and ego_lane in lanes:
                cands.append((ent, ego_lane))
        elif action in ("LEFT", "RIGHT"):
            step = -1 if action == "LEFT" else 1
            dest = max(0, min(2, ego_lane + step))
            if (ent.is_lethal or ent.name == "ground_hazard") and ego_lane in lanes and ent.norm_bottom_y <= 0.62:
                cands.append((ent, ego_lane))
            elif ent.is_mushroom and dest in lanes:
                cands.append((ent, dest))
    if not cands:
        return None
    return max(cands, key=lambda item: item[0].norm_bottom_y)


class BearTimingLearner:
    """Logs human keyboard reactions + AI ADB execution latency to tune trigger thresholds."""

    def __init__(
        self,
        log_path: Path | str = DEFAULT_LOG_PATH,
        profile_path: Path | str = DEFAULT_PROFILE_PATH,
        *,
        persist: bool = True,
    ) -> None:
        self.log_path = Path(log_path)
        self.profile_path = Path(profile_path)
        self.persist = bool(persist)
        self.profile = TimingProfile()
        self._jump_ys: list[float] = []
        self._roll_ys: list[float] = []
        self._dodge_ys: list[float] = []
        self._adb_ms_hist: list[float] = []
        if self.persist:
            self._load_existing()

    def _load_existing(self) -> None:
        if self.profile_path.is_file():
            try:
                raw = json.loads(self.profile_path.read_text(encoding="utf-8"))
                self.profile = TimingProfile(**{k: raw[k] for k in TimingProfile.__dataclass_fields__ if k in raw})
            except Exception:
                pass
        if self.log_path.is_file():
            try:
                for line in self.log_path.read_text(encoding="utf-8").splitlines()[-240:]:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    if row.get("source") == "human":
                        self._ingest_human(row.get("action", ""), float(row["bottom_y"]))
                    elif row.get("source") == "ai" and row.get("adb_ms"):
                        self._adb_ms_hist.append(float(row["adb_ms"]))
            except Exception:
                pass

    def reset(self) -> None:
        self.profile = TimingProfile()
        self._jump_ys.clear()
        self._roll_ys.clear()
        self._dodge_ys.clear()
        self._adb_ms_hist.clear()
        if self.persist:
            for p in (self.log_path, self.profile_path):
                if p.exists():
                    p.unlink()

    def _ingest_human(self, action: str, bottom_y: float) -> None:
        if action == "UP":
            self._jump_ys.append(bottom_y)
            self._jump_ys = self._jump_ys[-40:]
            self.profile.human_jump_n += 1
            self.profile.jump_human_y = round(median(self._jump_ys), 3)
        elif action == "DOWN":
            self._roll_ys.append(bottom_y)
            self._roll_ys = self._roll_ys[-40:]
            self.profile.human_roll_n += 1
            self.profile.roll_human_y = round(median(self._roll_ys), 3)
        elif action in ("LEFT", "RIGHT"):
            self._dodge_ys.append(bottom_y)
            self._dodge_ys = self._dodge_ys[-40:]
            self.profile.human_dodge_n += 1
            self.profile.dodge_human_y = round(median(self._dodge_ys), 3)

    def _append_row(self, row: dict) -> None:
        if not self.persist:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.profile_path.parent.mkdir(parents=True, exist_ok=True)
        self.profile_path.write_text(json.dumps(asdict(self.profile), ensure_ascii=False, indent=2), encoding="utf-8")

    def record_human_action(
        self,
        action: str,
        entities: Iterable[ObstacleEntity],
        *,
        ego_lane: int,
        mapper: BoardwalkMapper,
        fps: float = 0.0,
    ) -> dict | None:
        matched = _match_target_obstacle(action, entities, ego_lane, mapper)
        if matched is None:
            return None
        ent, lane = matched
        by = round(float(ent.norm_bottom_y), 3)
        self._ingest_human(action, by)
        row = {
            "ts": round(time.time(), 3),
            "source": "human",
            "action": action,
            "cls_name": ent.name,
            "lane": int(lane),
            "ego_lane": int(ego_lane),
            "bottom_y": by,
            "fps": round(float(fps), 1),
        }
        self._append_row(row)
        return row

    def record_ai_action(
        self,
        action: str,
        entities: Iterable[ObstacleEntity],
        *,
        ego_lane: int,
        mapper: BoardwalkMapper,
        adb_ms: float,
        fps: float = 0.0,
    ) -> dict | None:
        self._adb_ms_hist.append(float(adb_ms))
        self._adb_ms_hist = self._adb_ms_hist[-60:]
        self.profile.avg_adb_ms = round(median(self._adb_ms_hist), 1)
        self.profile.ai_samples_n += 1
        matched = _match_target_obstacle(action, entities, ego_lane, mapper)
        row = {
            "ts": round(time.time(), 3),
            "source": "ai",
            "action": action,
            "cls_name": matched[0].name if matched else "none",
            "bottom_y": round(float(matched[0].norm_bottom_y), 3) if matched else None,
            "ego_lane": int(ego_lane),
            "adb_ms": round(float(adb_ms), 1),
            "fps": round(float(fps), 1),
        }
        self._append_row(row)
        return row

    def apply_to_config(self, cfg: BearPlannerConfig) -> BearPlannerConfig:
        """Apply learned human trigger thresholds compensated by observed ADB swipe delay."""
        lead = adb_lead_compensation(self.profile.avg_adb_ms)
        updates: dict[str, float] = {}
        if self.profile.jump_human_y is not None and len(self._jump_ys) >= 3:
            updates["jump_trigger_y"] = _clamp_trigger_y(self.profile.jump_human_y - lead)
        if self.profile.roll_human_y is not None and len(self._roll_ys) >= 3:
            updates["roll_trigger_y"] = _clamp_trigger_y(self.profile.roll_human_y - lead)
        if self.profile.dodge_human_y is not None and len(self._dodge_ys) >= 3:
            updates["lookahead_y"] = _clamp_trigger_y(self.profile.dodge_human_y - lead * 0.7)
        return replace(cfg, **updates) if updates else cfg
