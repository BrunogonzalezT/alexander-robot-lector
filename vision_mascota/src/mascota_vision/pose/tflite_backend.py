"""Corre en la PC el MISMO modelo .tflite de ST que usará la placa.
Sirve para validar preprocesamiento y decodificación antes de portar."""
from __future__ import annotations

from pathlib import Path
import numpy as np

from .base import PoseBackend, PersonPose, letterbox, decode_yolov8_pose

DEFAULT_MODEL = Path(__file__).resolve().parents[3] / "models" / "yolov8n_256_quant_pt_uf_pose_coco-st.tflite"


def _load_interpreter(path: str, threads: int):
    try:
        from ai_edge_litert.interpreter import Interpreter
    except ImportError:
        try:
            from tflite_runtime.interpreter import Interpreter
        except ImportError:
            from tensorflow.lite import Interpreter  # type: ignore
    return Interpreter(model_path=path, num_threads=threads)


class TFLitePose(PoseBackend):
    name = "tflite"

    def __init__(self, model: str | None = None, conf: float = 0.4, iou: float = 0.5, threads: int = 4):
        path = str(model or DEFAULT_MODEL)
        if not Path(path).exists():
            raise FileNotFoundError(f"No existe {path}. Ejecuta: bash scripts/get_models.sh")
        self.model_path = str(path)
        self.it = _load_interpreter(path, threads)
        self.it.allocate_tensors()
        self.inp = self.it.get_input_details()[0]
        self.out = self.it.get_output_details()[0]
        self.input_size = int(self.inp["shape"][1])
        self.conf, self.iou = conf, iou

    def _prepare(self, rgb: np.ndarray) -> np.ndarray:
        dt = self.inp["dtype"]
        if dt == np.uint8:
            return rgb[None]
        scale, zp = self.inp["quantization"]
        if dt == np.int8:
            return np.clip(np.round(rgb / 255.0 / scale + zp), -128, 127).astype(np.int8)[None]
        return (rgb.astype(np.float32) / 255.0)[None]

    def infer(self, frame_bgr: np.ndarray) -> list[PersonPose]:
        rgb, lb = letterbox(frame_bgr, self.input_size)
        self.it.set_tensor(self.inp["index"], self._prepare(rgb))
        self.it.invoke()
        raw = self.it.get_tensor(self.out["index"])
        scale, zp = self.out["quantization"]
        if raw.dtype != np.float32 and scale:
            raw = (raw.astype(np.float32) - zp) * scale
        return decode_yolov8_pose(raw, lb, self.conf, self.iou)
