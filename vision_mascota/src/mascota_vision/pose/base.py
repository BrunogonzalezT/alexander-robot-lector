from __future__ import annotations

from dataclasses import dataclass
import numpy as np


@dataclass
class PersonPose:
    """Una persona detectada, en coordenadas de PÍXELES de la imagen original."""
    box: np.ndarray        # (4,) x1, y1, x2, y2
    score: float           # confianza de la detección de persona
    kpts: np.ndarray       # (17, 3) x, y, confianza

    @property
    def area(self) -> float:
        x1, y1, x2, y2 = self.box
        return max(0.0, x2 - x1) * max(0.0, y2 - y1)


class PoseBackend:
    """Interfaz común: recibe un fotograma BGR (OpenCV) y regresa personas."""
    name = "base"
    input_size = 256

    def infer(self, frame_bgr: np.ndarray) -> list[PersonPose]:
        raise NotImplementedError

    def close(self) -> None:
        pass


# ---------------------------------------------------------------------------
# Utilidades compartidas por los backends TFLite y STAI (mismo modelo de ST)
# ---------------------------------------------------------------------------

@dataclass
class Letterbox:
    scale: float
    pad_x: int
    pad_y: int
    size: int


def letterbox(frame_bgr: np.ndarray, size: int = 256, pad_value: int = 114):
    """Redimensiona conservando la proporción y rellena hasta size x size.
    Regresa la imagen RGB uint8 (size, size, 3) y los parámetros para deshacerlo."""
    import cv2
    h, w = frame_bgr.shape[:2]
    s = size / max(h, w)
    nw, nh = int(round(w * s)), int(round(h * s))
    resized = cv2.resize(frame_bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((size, size, 3), pad_value, dtype=np.uint8)
    px, py = (size - nw) // 2, (size - nh) // 2
    canvas[py:py + nh, px:px + nw] = resized
    rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
    return rgb, Letterbox(s, px, py, size)


def _iou(box: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    x1 = np.maximum(box[0], boxes[:, 0]); y1 = np.maximum(box[1], boxes[:, 1])
    x2 = np.minimum(box[2], boxes[:, 2]); y2 = np.minimum(box[3], boxes[:, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    a = (box[2] - box[0]) * (box[3] - box[1])
    b = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    return inter / (a + b - inter + 1e-9)


def nms(boxes: np.ndarray, scores: np.ndarray, iou_thr: float) -> list[int]:
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size:
        i = order[0]
        keep.append(int(i))
        if order.size == 1:
            break
        ious = _iou(boxes[i], boxes[order[1:]])
        order = order[1:][ious < iou_thr]
    return keep


def decode_yolov8_pose(raw: np.ndarray, lb: Letterbox, conf_thr: float = 0.4,
                       iou_thr: float = 0.5, max_det: int = 5) -> list[PersonPose]:
    """Decodifica la salida de YOLOv8-pose.

    raw: (1, 56, N) o (56, N) o (N, 56). Cada columna:
         [cx, cy, w, h, conf_persona, (x, y, conf) x 17]
    El modelo de ST entrega coordenadas NORMALIZADAS (0..1) respecto a la
    entrada de 256x256; un modelo exportado por Ultralytics las da en píxeles.
    Se detecta automáticamente.
    """
    a = np.asarray(raw, dtype=np.float32)
    a = a.reshape(a.shape[-2], a.shape[-1]) if a.ndim == 3 else a
    if a.shape[0] != 56 and a.shape[1] == 56:
        a = a.T                                   # -> (56, N)
    if a.shape[0] != 56:
        raise ValueError(f"Salida inesperada {raw.shape}: se esperaban 56 canales")

    conf = a[4]
    if conf.max() > 1.0 or conf.min() < 0.0:      # logits -> probabilidad
        conf = 1.0 / (1.0 + np.exp(-conf))
    sel = np.where(conf >= conf_thr)[0]
    if sel.size == 0:
        return []

    a = a[:, sel]; conf = conf[sel]
    norm = float(np.abs(a[0:4]).max()) <= 2.0     # coordenadas normalizadas?
    k = lb.size if norm else 1.0

    cx, cy, w, h = a[0] * k, a[1] * k, a[2] * k, a[3] * k
    boxes = np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1)
    kp = a[5:].T.reshape(-1, 17, 3).copy()
    kp[..., 0] *= k; kp[..., 1] *= k
    kc = kp[..., 2]
    if kc.max() > 1.0 or kc.min() < 0.0:
        kp[..., 2] = 1.0 / (1.0 + np.exp(-kc))

    keep = nms(boxes, conf, iou_thr)[:max_det]
    out = []
    for i in keep:
        b = boxes[i].copy()
        b[[0, 2]] = (b[[0, 2]] - lb.pad_x) / lb.scale
        b[[1, 3]] = (b[[1, 3]] - lb.pad_y) / lb.scale
        p = kp[i].copy()
        p[:, 0] = (p[:, 0] - lb.pad_x) / lb.scale
        p[:, 1] = (p[:, 1] - lb.pad_y) / lb.scale
        out.append(PersonPose(b, float(conf[i]), p))
    return out
