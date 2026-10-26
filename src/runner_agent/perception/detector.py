from pathlib import Path
from typing import List, Tuple
import numpy as np
from ultralytics import YOLO

from .schema import ObstacleEntity

LETHAL_CLASSES = {'train', 'boxtrain', 'wall'}
JUMP_CLASSES = {'jump-barrier', 'jump-electric', 'jump-hedge', 'jump-trash'}
ROLL_CLASSES = {'roll-barrier', 'jump-roll-barrier', 'undercover-barrier'}

class RunnerDetector:
    def __init__(self, weights_path: Path | str, conf_threshold: float = 0.22, imgsz: int = 640):
        self.weights_path = Path(weights_path)
        if not self.weights_path.is_file():
            raise FileNotFoundError(f"Model weights not found at: {self.weights_path}")
        self.model = YOLO(str(self.weights_path))
        self.conf_threshold = conf_threshold
        self.imgsz = imgsz

    def warmup(self):
        """Complete first-inference allocation before the game starts moving."""
        self.model.predict(source=np.zeros((self.imgsz, self.imgsz, 3), dtype=np.uint8),
                           imgsz=self.imgsz, conf=self.conf_threshold, verbose=False)

    def detect(self, frame: np.ndarray) -> Tuple[List[ObstacleEntity], object]:
        """
        Runs object detection on a BGR frame.
        Returns a list of ObstacleEntity objects and the raw Ultralytics result.
        """
        h, w = frame.shape[:2]
        results = self.model.predict(source=frame, imgsz=self.imgsz, conf=self.conf_threshold, verbose=False)
        result = results[0]

        entities = []
        if result.boxes is not None and len(result.boxes) > 0:
            for box in result.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                name = result.names[cls_id]
                x1, y1, x2, y2 = box.xyxy[0].tolist()

                norm_center_x = ((x1 + x2) / 2.0) / w
                norm_bottom_y = y2 / h
                norm_w = (x2 - x1) / w

                entity = ObstacleEntity(
                    name=name,
                    cls_id=cls_id,
                    confidence=conf,
                    box=(int(x1), int(y1), int(x2), int(y2)),
                    norm_bottom_y=norm_bottom_y,
                    norm_center_x=norm_center_x,
                    norm_w=norm_w,
                    is_lethal=name in LETHAL_CLASSES,
                    is_jump=name in JUMP_CLASSES,
                    is_roll=name in ROLL_CLASSES,
                )
                entities.append(entity)

        return entities, result
