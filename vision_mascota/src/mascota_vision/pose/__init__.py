"""Backends de estimación de pose con una interfaz común.

    ultralytics -> PC, PyTorch (rápido para prototipar)
    tflite      -> PC, el MISMO modelo cuantizado de ST que corre en la placa
    stai        -> STM32MP257, NPU vía la API unificada STAI_MPU
"""
from .base import PoseBackend, PersonPose


def create_backend(name: str, model: str | None = None, **kw) -> PoseBackend:
    name = name.lower()
    if name == "ultralytics":
        from .ultralytics_backend import UltralyticsPose
        return UltralyticsPose(model or "yolov8n-pose.pt", **kw)
    if name == "tflite":
        from .tflite_backend import TFLitePose
        return TFLitePose(model, **kw)
    if name == "stai":
        from .stai_backend import StaiPose
        return StaiPose(model, **kw)
    raise ValueError(f"Backend desconocido: {name} (usa ultralytics | tflite | stai)")


__all__ = ["PoseBackend", "PersonPose", "create_backend"]
