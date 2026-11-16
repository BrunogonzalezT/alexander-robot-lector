"""Detector de objetos (libro y celular) con YOLO COCO-80.

Backends:
    onnx -> PC, onnxruntime con el YOLO26 INT8 de ST (yolo26_*_qdq_int8_od_coco_80.onnx)
    stai -> STM32MP257, NPU vía STAI_MPU (modelo por definir en V1)

Salida cruda del modelo: [1, 84, N] = (cx, cy, w, h) + 80 puntajes de clase, SIN NMS;
el NMS se hace aquí. En el YOLO26 de ST las cajas vienen NORMALIZADAS 0-1 (verificado
1 nov 2026); decode() acepta ambos formatos con el parámetro `size`.

Se corre sobre dos vistas (ver contexto 7.3):
    - el cuadro completo reducido (libros grandes o sostenidos);
    - un recorte de la "zona de trabajo" a mayor resolución (celular pequeño, libro plano).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .pose.base import nms

# Índices COCO-80 (verificados con los metadatos del modelo de ST, 1 nov 2026)
COCO_PERSON, COCO_PHONE, COCO_BOOK = 0, 67, 73
CLASES_INTERES = {COCO_BOOK: "libro", COCO_PHONE: "celular"}

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Detection:
    box: np.ndarray        # x1, y1, x2, y2 en píxeles del cuadro original
    score: float
    cls: int
    vista: str = "completo"   # "completo" o "zona"

    @property
    def nombre(self) -> str:
        return CLASES_INTERES.get(self.cls, str(self.cls))


def letterbox(img: np.ndarray, size: int):
    """Reduce sin deformar y rellena con gris. Regresa (imagen, escala, (dx, dy))."""
    h, w = img.shape[:2]
    s = size / max(h, w)
    nw, nh = int(round(w * s)), int(round(h * s))
    out = np.full((size, size, 3), 114, np.uint8)
    dx, dy = (size - nw) // 2, (size - nh) // 2
    out[dy:dy + nh, dx:dx + nw] = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
    return out, s, (dx, dy)


def decode(raw: np.ndarray, conf: float, iou: float, clases=None, size: int | None = None):
    """raw [84, N] -> (cajas xyxy en píxeles de la entrada, puntajes, clases) tras NMS.

    size: lado de la entrada; si se da, las cajas se tratan como normalizadas 0-1.
    """
    boxes_cxcywh = raw[:4].T * (size if size else 1)
    scores_all = raw[4:].T                       # (N, 80)
    if clases is not None:
        mask = np.zeros(scores_all.shape[1], bool)
        mask[list(clases)] = True
        scores_all = np.where(mask, scores_all, 0)
    cls = scores_all.argmax(1)
    sc = scores_all[np.arange(len(cls)), cls]
    keep = sc >= conf
    if not keep.any():
        return np.zeros((0, 4)), np.zeros(0), np.zeros(0, int)
    b, sc, cls = boxes_cxcywh[keep], sc[keep], cls[keep]
    xywh = np.column_stack([b[:, 0] - b[:, 2] / 2, b[:, 1] - b[:, 3] / 2, b[:, 2], b[:, 3]])
    xyxy = np.column_stack([xywh[:, 0], xywh[:, 1], xywh[:, 0] + xywh[:, 2], xywh[:, 1] + xywh[:, 3]])
    # NMS por clase con numpy: el OpenCV de la placa no trae cv2.dnn (16 nov 2026).
    # Truco "batched": desplazar cada clase lejos de las demás para que nunca se traslapen.
    desp = (cls * (float(np.abs(xyxy).max()) + 1.0))[:, None]
    idx = np.array(nms(xyxy + desp, sc, iou), int)
    return xyxy[idx], sc[idx], cls[idx]


class OnnxDetector:
    name = "onnx"

    def __init__(self, model: str | None = None, conf: float = 0.25, iou: float = 0.5, clases=None):
        import onnxruntime as ort
        model = model or str(ROOT / "models" / "yolo26_320_qdq_int8_od_coco_80.onnx")
        self.sess = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
        inp = self.sess.get_inputs()[0]
        self.in_name = inp.name
        self.size = int(inp.shape[2])
        self.conf, self.iou = conf, iou
        self.clases = set(CLASES_INTERES) if clases is None else clases

    def _run(self, img_lb: np.ndarray) -> np.ndarray:
        x = cv2.cvtColor(img_lb, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        x = x.transpose(2, 0, 1)[None]
        return self.sess.run(None, {self.in_name: x})[0][0]

    def detect(self, img_bgr: np.ndarray, vista: str = "completo",
               offset: tuple[int, int] = (0, 0)) -> list[Detection]:
        lb, s, (dx, dy) = letterbox(img_bgr, self.size)
        boxes, scores, cls = decode(self._run(lb), self.conf, self.iou, self.clases, size=self.size)
        out = []
        for b, sc, c in zip(boxes, scores, cls):
            # deshacer letterbox y regresar al cuadro original
            x1, y1, x2, y2 = (b - [dx, dy, dx, dy]) / s
            out.append(Detection(np.array([x1 + offset[0], y1 + offset[1], x2 + offset[0], y2 + offset[1]]),
                                 float(sc), int(c), vista))
        return out


def zona_trabajo(shape, pose=None, frac_default=(0.15, 0.35, 0.85, 1.0)):
    """Rectángulo (x1, y1, x2, y2) de la zona de trabajo en el cuadro original.

    Con pose: desde los hombros (o la nariz) hacia abajo, con un ancho de ~3 veces
    la distancia entre hombros. Sin pose: la franja inferior central del cuadro.
    """
    h, w = shape[:2]
    if pose is not None:
        kp = pose.kpts  # (17, 3): x, y, conf
        hombros = kp[[5, 6]]
        vis = hombros[hombros[:, 2] > 0.3]
        if len(vis):
            cx = float(vis[:, 0].mean())
            ancho = max(float(np.ptp(vis[:, 0])) * 3, 0.45 * w) if len(vis) == 2 else 0.6 * w
            y1 = float(vis[:, 1].min())
            return (int(max(0, cx - ancho / 2)), int(max(0, y1)), int(min(w, cx + ancho / 2)), h)
        if kp[0, 2] > 0.3:
            cx, ny = float(kp[0, 0]), float(kp[0, 1])
            return (int(max(0, cx - 0.3 * w)), int(ny), int(min(w, cx + 0.3 * w)), h)
    fx1, fy1, fx2, fy2 = frac_default
    return (int(fx1 * w), int(fy1 * h), int(fx2 * w), int(fy2 * h))


def detectar_vistas(det, frame: np.ndarray, pose=None, zona: bool = True) -> list[Detection]:
    """Corre el detector sobre el cuadro completo y sobre la zona de trabajo."""
    out = det.detect(frame, "completo")
    if zona:
        x1, y1, x2, y2 = zona_trabajo(frame.shape, pose)
        if x2 - x1 > 32 and y2 - y1 > 32:
            out += det.detect(frame[y1:y2, x1:x2], "zona", (x1, y1))
    return out


def resumen(dets: list[Detection]) -> dict:
    """Confianza máxima por clase de interés (0 si no se detectó)."""
    r = {n: 0.0 for n in CLASES_INTERES.values()}
    for d in dets:
        if d.cls in CLASES_INTERES:
            r[d.nombre] = max(r[d.nombre], d.score)
    return r


def create_detector(name: str = "onnx", model: str | None = None, **kw):
    name = name.lower()
    if name == "onnx":
        return OnnxDetector(model, **kw)
    if name == "stai":
        raise NotImplementedError("Backend stai del detector: pendiente de V1 (modelo en la placa)")
    raise ValueError(f"Backend de detector desconocido: {name}")


def dibujar(img: np.ndarray, dets: list[Detection], zona=None):
    if zona is not None:
        cv2.rectangle(img, zona[:2], zona[2:], (255, 200, 0), 1)
    for d in dets:
        color = (0, 200, 0) if d.cls == COCO_BOOK else (0, 0, 255)
        x1, y1, x2, y2 = d.box.astype(int)
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
        cv2.putText(img, f"{d.nombre} {d.score:.2f} {d.vista[0]}", (x1, max(12, y1 - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
    return img
