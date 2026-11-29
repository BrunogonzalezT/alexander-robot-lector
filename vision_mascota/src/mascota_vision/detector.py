"""Detector de objetos (libro y celular) con YOLO COCO-80.

Backends:
    onnx -> PC, onnxruntime con el YOLO26 INT8 de ST (yolo26_*_qdq_int8_od_coco_80.onnx)
    stai -> STM32MP257, NPU vía STAI_MPU con un .nb (26 nov 2026). Acepta dos formatos de salida:
            YOLO  (1 salida [1, 84, N] o [1, N, 84]: el YOLO26 compilado con stedgeai) y
            SSD   (3 salidas: puntajes [1, N, 81] con fondo en 0, cajas y anclas [1, N, 4]:
                   el SSD MobileNet V2 FPN-lite de X-LINUX-AI; clase SSD k = COCO-80 k-1).
            Misma letterbox, mismo NMS en numpy y mismas Detection que onnx.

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

    def _decode(self, raw):
        return decode(raw, self.conf, self.iou, self.clases, size=self.size)

    def detect(self, img_bgr: np.ndarray, vista: str = "completo",
               offset: tuple[int, int] = (0, 0)) -> list[Detection]:
        lb, s, (dx, dy) = letterbox(img_bgr, self.size)
        boxes, scores, cls = self._decode(self._run(lb))
        out = []
        for b, sc, c in zip(boxes, scores, cls):
            # deshacer letterbox y regresar al cuadro original
            x1, y1, x2, y2 = (b - [dx, dy, dx, dy]) / s
            out.append(Detection(np.array([x1 + offset[0], y1 + offset[1], x2 + offset[0], y2 + offset[1]]),
                                 float(sc), int(c), vista))
        return out


SSD_NB = "/usr/local/x-linux-ai/object-detection/models/coco_ssd_mobilenet/ssd_mobilenet_v2_fpnlite_10_256_int8_per_tensor.nb"


def decode_ssd(scores: np.ndarray, enc: np.ndarray, anchors: np.ndarray, conf: float, iou: float,
               clases=None, size: int = 256):
    """Salida SSD de X-LINUX-AI -> (cajas xyxy en píxeles de la entrada, puntajes, clases COCO-80).

    scores [N, 81] (col 0 = fondo), enc y anchors [N, 4] normalizados (xmin, ymin, xmax, ymax).
    Decodificación igual a ssd_mobilenet_pp.py de ST: caja = enc * (w, h, w, h) + ancla."""
    scores = scores.astype(np.float32)[:, 1:]            # quita el fondo: columna k-1 = COCO-80 k-1
    if clases is not None:
        mask = np.zeros(scores.shape[1], bool)
        mask[list(clases)] = True
        scores = np.where(mask, scores, 0)
    cls = scores.argmax(1)
    sc = scores[np.arange(len(cls)), cls]
    keep = sc >= conf
    if not keep.any():
        return np.zeros((0, 4)), np.zeros(0), np.zeros(0, int)
    a, e = anchors[keep].astype(np.float32), enc[keep].astype(np.float32)
    wh = np.column_stack([a[:, 2] - a[:, 0], a[:, 3] - a[:, 1]] * 2)
    xyxy = (e * wh + a) * size
    sc, cls = sc[keep], cls[keep]
    desp = (cls * (float(np.abs(xyxy).max()) + 1.0))[:, None]
    idx = np.array(nms(xyxy + desp, sc, iou), int)
    return xyxy[idx], sc[idx], cls[idx]


class StaiDetector(OnnxDetector):
    """Detector en la NPU (STAI_MPU + .nb). Hereda detect() de OnnxDetector: solo cambia _run/_decode."""
    name = "stai"

    def __init__(self, model: str | None = None, conf: float = 0.25, iou: float = 0.5, clases=None,
                 hw: bool = True, estirar: bool = False):
        from stai_mpu import stai_mpu_network  # solo existe en la placa
        self.estirar = estirar                 # True: resize sin letterbox (como la demo SSD de ST)
        if model in (None, "auto"):
            local = sorted((ROOT / "models").glob("yolo26_320*.nb"))
            model = str(local[0]) if local else SSD_NB
        self.model_path = model
        self.net = stai_mpu_network(model_path=model, use_hw_acceleration=hw)
        self.motor = str(self.net.get_backend_engine())
        self.in_info = self.net.get_input_infos()[0]
        self.out_infos = self.net.get_output_infos()
        shape = list(self.in_info.get_shape())
        self.nchw = len(shape) == 4 and shape[1] == 3
        self.size = int(shape[2] if self.nchw else shape[1])
        self.in_dtype = np.dtype(self.in_info.get_dtype())
        self.formato = "ssd" if len(self.out_infos) == 3 else "yolo"
        self.conf, self.iou = conf, iou
        self.clases = set(CLASES_INTERES) if clases is None else clases
        print(f"[det stai] {Path(model).name} | {self.formato} | entrada {shape} {self.in_dtype} | {self.motor}")

    @staticmethod
    def _q(info):
        try:
            return float(info.get_scale()), int(info.get_zero_point())
        except Exception:
            return 0.0, 0

    def _salida(self, i):
        raw = np.asarray(self.net.get_output(i))
        if raw.dtype.kind in "iu":                      # cuantizada: a flotante
            s, zp = self._q(self.out_infos[i])
            raw = (raw.astype(np.float32) - zp) * (s or 1.0)
        return raw.astype(np.float32)

    def _run(self, img_lb: np.ndarray):
        rgb = cv2.cvtColor(img_lb, cv2.COLOR_BGR2RGB)
        x = rgb.transpose(2, 0, 1) if self.nchw else rgb
        if self.in_dtype == np.uint8:
            x = x[None]
        elif self.in_dtype == np.int8:
            s, zp = self._q(self.in_info)
            x = np.clip(np.round(x / 255.0 / (s or 1 / 255.0) + zp), -128, 127).astype(np.int8)[None]
        else:
            x = (x.astype(np.float32) / 255.0)[None]
        # contiguo: transpose() solo cambia los strides y set_input lee el búfer tal cual (28 nov: con NCHW
        # la NPU recibía NHWC y no detectaba nada)
        self.net.set_input(0, np.ascontiguousarray(x))
        self.net.run()
        if self.formato == "ssd":
            return [self._salida(i)[0] for i in range(3)]
        raw = self._salida(0)[0]
        return raw if raw.shape[0] == 84 else raw.T     # [84, N]

    def detect(self, img_bgr: np.ndarray, vista: str = "completo",
               offset: tuple[int, int] = (0, 0)) -> list[Detection]:
        if not self.estirar:
            return super().detect(img_bgr, vista, offset)
        h, w = img_bgr.shape[:2]                       # como la demo de ST: estirar a size × size
        img = cv2.resize(img_bgr, (self.size, self.size), interpolation=cv2.INTER_AREA)
        boxes, scores, cls = self._decode(self._run(img))
        sx, sy = w / self.size, h / self.size
        return [Detection(np.array([b[0] * sx + offset[0], b[1] * sy + offset[1], b[2] * sx + offset[0],
                                    b[3] * sy + offset[1]]), float(sc), int(c), vista)
                for b, sc, c in zip(boxes, scores, cls)]

    def _decode(self, raw):
        if self.formato == "ssd":
            sc, enc, anc = raw
            return decode_ssd(sc, enc, anc, self.conf, self.iou, self.clases, self.size)
        return decode(raw, self.conf, self.iou, self.clases, size=self.size)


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
        return StaiDetector(model, **kw)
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
