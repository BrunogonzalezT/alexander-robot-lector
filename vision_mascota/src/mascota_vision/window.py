"""Ventanas deslizantes de 10 s sobre los rasgos por cuadro.

Cada `hop_s` segundos se resume la última ventana en un vector robusto (mediana
de cada rasgo) más fracciones de presencia/muñecas/celular. La mediana hace que
un par de cuadros con pose mala no muevan la ventana.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np

# Rasgos candidatos para la línea base (la calibración descarta los que casi no
# se ven con esa posición de cámara; p. ej. head_pitch_deg de frente).
BASE_FEATURES = [
    "head_pitch_deg",    # cabeza arriba/abajo (perfil y 3/4)
    "nose_drop",         # cabeza arriba/abajo (sirve también de frente)
    "head_height",       # cabeza baja respecto a los hombros
    "nose_ear_dx",       # giro de cabeza
    "eye_balance",       # giro de cabeza (un ojo se deja de ver)
    "n_face_pts",        # giro fuerte: se pierden puntos de la cara
    "nose_conf",         # confianza de la nariz: baja al voltear
    "motion_head",       # quietud (dormido) o mucho movimiento
]


@dataclass
class WindowSummary:
    t: float                         # fin de la ventana (s)
    n_frames: int
    present_frac: float
    wrist_frac: float
    phone_frac: float
    x: np.ndarray                    # mediana de BASE_FEATURES (NaN si no hay datos)
    coverage: np.ndarray             # fracción de cuadros con dato válido por rasgo
    extra: dict = field(default_factory=dict)


def _num(v) -> float:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return math.nan
    return v


class WindowAggregator:
    """Acumula cuadros y entrega un resumen cada `hop_s` segundos."""

    def __init__(self, window_s: float = 10.0, hop_s: float = 2.0, features=BASE_FEATURES):
        self.window_s = window_s
        self.hop_s = hop_s
        self.features = list(features)
        self.buf: deque = deque()
        self._next_emit: float | None = None

    @staticmethod
    def frame_vector(feats: dict, features=BASE_FEATURES) -> np.ndarray:
        return np.array([_num(feats.get(k)) for k in features], dtype=float)

    def push(self, t: float, feats: dict, phone: float | None = None) -> WindowSummary | None:
        present = _num(feats.get("present")) == 1
        n_wr = _num(feats.get("n_wrists"))
        self.buf.append((t, present, (n_wr > 0) if present and not math.isnan(n_wr) else False,
                         phone, self.frame_vector(feats, self.features)))
        while self.buf and self.buf[0][0] < t - self.window_s:
            self.buf.popleft()
        if self._next_emit is None:
            self._next_emit = t + self.hop_s
        if t < self._next_emit:
            return None
        self._next_emit += self.hop_s
        if self._next_emit < t:
            self._next_emit = t + self.hop_s
        return self.summary(t)

    def summary(self, t: float) -> WindowSummary:
        n = len(self.buf)
        pres = np.array([b[1] for b in self.buf], bool)
        wr = np.array([b[2] for b in self.buf], bool)
        ph = [b[3] for b in self.buf if b[3] is not None]
        X = np.array([b[4] for b in self.buf])[pres] if pres.any() else np.empty((0, len(self.features)))
        if len(X):
            valid = ~np.isnan(X)
            cov = valid.mean(axis=0)
            with np.errstate(all="ignore"):
                x = np.array([np.median(X[valid[:, j], j]) if valid[:, j].any() else math.nan
                              for j in range(X.shape[1])])
        else:
            cov = np.zeros(len(self.features))
            x = np.full(len(self.features), math.nan)
        return WindowSummary(
            t=t, n_frames=n,
            present_frac=float(pres.mean()) if n else 0.0,
            wrist_frac=float(wr[pres].mean()) if pres.any() else 0.0,
            phone_frac=float(np.mean(ph)) if ph else 0.0,
            x=x, coverage=cov,
        )
