"""PC con PyTorch: el YOLOv8n-pose original de Ultralytics (flotante).
Útil para comparar contra el modelo cuantizado de ST."""
from __future__ import annotations

import numpy as np
from .base import PoseBackend, PersonPose


class UltralyticsPose(PoseBackend):
    name = "ultralytics"

    def __init__(self, model: str = "yolov8n-pose.pt", conf: float = 0.4, iou: float = 0.5, imgsz: int = 256):
        from ultralytics import YOLO
        self.model = YOLO(model)            # descarga los pesos la primera vez
        self.conf, self.iou, self.input_size = conf, iou, imgsz

    def infer(self, frame_bgr: np.ndarray) -> list[PersonPose]:
        r = self.model.predict(frame_bgr, imgsz=self.input_size, conf=self.conf,
                               iou=self.iou, verbose=False)[0]
        if r.keypoints is None or r.boxes is None or len(r.boxes) == 0:
            return []
        boxes = r.boxes.xyxy.cpu().numpy()
        scores = r.boxes.conf.cpu().numpy()
        kp = r.keypoints.data.cpu().numpy()        # (n, 17, 3)
        return [PersonPose(boxes[i], float(scores[i]), kp[i]) for i in range(len(boxes))]
