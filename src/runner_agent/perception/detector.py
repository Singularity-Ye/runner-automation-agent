from pathlib import Path
from typing import List, Tuple
from importlib.util import find_spec
import numpy as np
import torch
from ultralytics import YOLO

from .schema import ObstacleEntity

LETHAL_CLASSES = {"train", "boxtrain", "wall", "block", "tiger", "excavator"}
JUMP_CLASSES = {
    "jump-barrier",
    "jump-electric",
    "jump-hedge",
    "jump-trash",
    "jump-roll-barrier",
    "jump_barrier",
    "ground_hazard",
    "rolling_log",
    "gopher_pit",
}
ROLL_CLASSES = {"roll-barrier", "undercover-barrier", "roll_barrier"}
COIN_CLASSES = {"coin"}
PLAYER_CLASSES = {"character", "player", "boy", "bear_run", "bear_air", "bear_roll"}
MUSHROOM_CLASSES = {"mushroom"}
POWERUP_CLASSES = {"tiger_egg", "chest", "glider"}


class RunnerDetector:
    def __init__(self, weights_path: Path | str, conf_threshold: float = 0.22, imgsz: int | tuple[int,int] = 640,
                 tracking: bool = False, aux_weights_path: Path | str | None = None,
                 coin_conf_threshold: float = 0.40, player_conf_threshold: float = 0.45,
                 aux_stride: int = 1):
        self.weights_path = Path(weights_path)
        if not self.weights_path.is_file():
            raise FileNotFoundError(f"Model weights not found at: {self.weights_path}")
        if tracking and find_spec('lap') is None:
            raise RuntimeError('ByteTrack requires lap; install with: python -m pip install -e ".[tracking]"')
        self.model = YOLO(str(self.weights_path), task="detect")
        self.aux_model = None
        if aux_weights_path is not None:
            aux_path = Path(aux_weights_path)
            if not aux_path.is_file():
                raise FileNotFoundError(f"Aux model weights not found at: {aux_path}")
            self.aux_model = YOLO(str(aux_path), task="detect")
        self.conf_threshold = conf_threshold
        self.coin_conf_threshold = coin_conf_threshold
        self.player_conf_threshold = player_conf_threshold
        self.imgsz = imgsz
        self.tracking = tracking
        self.aux_stride = max(1, int(aux_stride))
        self._detect_index = 0
        self.half = torch.cuda.is_available()

    def _predict(self, frame):
        if self.tracking:
            return self.model.track(source=frame, imgsz=self.imgsz, conf=self.conf_threshold,
                                    tracker='bytetrack.yaml', persist=True, verbose=False,
                                    quantize=16 if getattr(self,'half',False) else None)
        return self.model.predict(source=frame, imgsz=self.imgsz, conf=self.conf_threshold, verbose=False,
                                  quantize=16 if getattr(self,"half",False) else None)

    def _predict_aux(self, frame):
        aux_model = getattr(self, "aux_model", None)
        if aux_model is None:
            return None
        conf = min(getattr(self, "coin_conf_threshold", 0.40), getattr(self, "player_conf_threshold", 0.45))
        return aux_model.predict(source=frame, imgsz=self.imgsz, conf=conf, verbose=False,
                                 quantize=16 if getattr(self, "half", False) else None)

    def warmup(self):
        """Complete first-inference allocation before the game starts moving."""
        h,w = (self.imgsz,self.imgsz) if isinstance(self.imgsz,int) else self.imgsz
        dummy = np.zeros((h,w,3), dtype=np.uint8)
        self._predict(dummy)
        if self.aux_model is not None:
            self._predict_aux(dummy)
        self.reset_tracking()

    def reset_tracking(self):
        if self.tracking:
            for tracker in self.model.predictor.trackers:
                tracker.reset()

    def _to_entities(self, result, w: int, h: int, *, aux: bool = False) -> List[ObstacleEntity]:
        entities: List[ObstacleEntity] = []
        if result.boxes is None or len(result.boxes) == 0:
            return entities
        for box in result.boxes:
            cls_id = int(box.cls[0])
            conf = float(box.conf[0])
            raw_name = str(result.names[cls_id])
            name = raw_name.lower()
            is_coin = name in COIN_CLASSES
            is_player = name in PLAYER_CLASSES
            if aux:
                if is_coin and conf < getattr(self, "coin_conf_threshold", 0.40):
                    continue
                if is_player and conf < getattr(self, "player_conf_threshold", 0.45):
                    continue
                if not (is_coin or is_player):
                    continue
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            entities.append(ObstacleEntity(
                name=name if (is_coin or is_player) else raw_name,
                cls_id=cls_id,
                confidence=conf,
                box=(int(x1), int(y1), int(x2), int(y2)),
                norm_bottom_y=y2 / h,
                norm_center_x=((x1 + x2) / 2.0) / w,
                norm_w=(x2 - x1) / w,
                is_lethal=name in LETHAL_CLASSES,
                is_jump=name in JUMP_CLASSES,
                is_roll=name in ROLL_CLASSES,
                track_id=int(box.id[0]) if box.id is not None else None,
                is_coin=is_coin,
                is_player=is_player,
                is_mushroom=name in MUSHROOM_CLASSES,
                is_powerup=name in POWERUP_CLASSES,
            ))
        return entities

    def detect(self, frame: np.ndarray, *, run_aux: bool | None = None) -> Tuple[List[ObstacleEntity], object]:
        """
        Runs object detection on a BGR frame.
        Returns a list of ObstacleEntity objects and the raw Ultralytics result.
        """
        h, w = frame.shape[:2]
        result = self._predict(frame)[0]
        entities = self._to_entities(result, w, h)
        should_run_aux = (
            run_aux
            if run_aux is not None
            else (getattr(self, "_detect_index", 0) % max(1, getattr(self, "aux_stride", 1)) == 0)
        )
        self._detect_index = getattr(self, "_detect_index", 0) + 1
        if should_run_aux:
            aux_results = self._predict_aux(frame)
            if aux_results is not None:
                entities.extend(self._to_entities(aux_results[0], w, h, aux=True))
        return entities, result
