"""STM32MP257: inferencia en la NPU con la API unificada STAI_MPU de X-LINUX-AI.

Acepta un modelo .nb (NBG, compilado para la NPU: lo más rápido), .tflite u .onnx.
Con --model auto busca el modelo de pose que instala X-LINUX-AI.
"""
from __future__ import annotations

import glob
from pathlib import Path
import numpy as np

from .base import PoseBackend, PersonPose, letterbox, decode_yolov8_pose

SEARCH = [
    "/usr/local/x-linux-ai/pose-estimation/**/*.nb",
    "/usr/local/x-linux-ai/**/*pose*.nb",
    "/usr/local/x-linux-ai/**/*pose*.tflite",
]


def find_board_model() -> str:
    for pat in SEARCH:
        hits = sorted(glob.glob(pat, recursive=True))
        # Preferir la versión cuantizada por tensor (pt), la más rápida en la NPU
        hits.sort(key=lambda p: ("_pt_" not in p, len(p)))
        if hits:
            return hits[0]
    local = Path(__file__).resolve().parents[3] / "models" / "yolov8n_256_quant_pt_uf_pose_coco-st.tflite"
    if local.exists():
        return str(local)
    raise FileNotFoundError("No encontré un modelo de pose. Instala X-LINUX-AI o usa --model ruta/al/modelo")


class StaiPose(PoseBackend):
    name = "stai"

    def __init__(self, model: str | None = None, conf: float = 0.4, iou: float = 0.5, hw: bool = True):
        from stai_mpu import stai_mpu_network  # solo existe en la placa
        path = find_board_model() if model in (None, "auto") else model
        print(f"[stai] modelo: {path}  (NPU={'sí' if hw else 'no'})")
        self.model_path = str(path)
        self.net = stai_mpu_network(model_path=path, use_hw_acceleration=hw)
        self.conf, self.iou = conf, iou

        self.in_info = self.net.get_input_infos()[0]
        self.out_info = self.net.get_output_infos()[0]
        shape = list(self.in_info.get_shape())          # típicamente [1, 256, 256, 3]
        self.nchw = len(shape) == 4 and shape[1] == 3
        self.input_size = int(shape[2] if self.nchw else shape[1])
        self.in_dtype = self.in_info.get_dtype()
        print(f"[stai] entrada {shape} {self.in_dtype} | salida {list(self.out_info.get_shape())}")

    @staticmethod
    def _qparams(info):
        try:
            return float(info.get_scale()), int(info.get_zero_point())
        except Exception:
            return 0.0, 0

    def _prepare(self, rgb: np.ndarray) -> np.ndarray:
        x = rgb.transpose(2, 0, 1) if self.nchw else rgb
        dt = np.dtype(self.in_dtype)
        if dt == np.uint8:
            return x[None]
        if dt == np.int8:
            s, zp = self._qparams(self.in_info)
            return np.clip(np.round(x / 255.0 / (s or 1 / 255.0) + zp), -128, 127).astype(np.int8)[None]
        return (x.astype(np.float32) / 255.0)[None]

    def infer(self, frame_bgr: np.ndarray) -> list[PersonPose]:
        rgb, lb = letterbox(frame_bgr, self.input_size)
        self.net.set_input(0, self._prepare(rgb))
        self.net.run()
        raw = np.asarray(self.net.get_output(0))
        if raw.dtype != np.float32:
            s, zp = self._qparams(self.out_info)
            raw = (raw.astype(np.float32) - zp) * (s or 1.0)
        return decode_yolov8_pose(raw, lb, self.conf, self.iou)
