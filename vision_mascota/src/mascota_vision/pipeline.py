"""Tubería completa: rasgos por cuadro -> estado de lectura (V6).

    pipe = AttentionPipeline()
    for t, feats in ...:              # 2 fps
        est = pipe.push(t, feats, phone, book)   # None casi siempre; un Estado cada 2 s

Pausa (contexto 7.5, gestos del servo): `pausar(t)` / `reanudar(t)`. Mientras está en
pausa los cuadros se ignoran; al reanudar la ventana empieza vacía (no se mezclan cuadros
de antes y de después del gesto) y los relojes no cuentan el tiempo pausado.
"""
from __future__ import annotations

import numpy as np

from .baseline import Baseline, fit_baseline
from .states import CALIBRANDO, Estado, ReadingStateMachine, StateParams
from .window import BASE_FEATURES, WindowAggregator, WindowParams, present_hit


class AttentionPipeline:
    def __init__(self, calib_s: float = 90.0, min_calib_frames: int = 100,
                 window_s: float = 10.0, hop_s: float = 2.0, params: StateParams | None = None,
                 window_params: WindowParams | None = None, min_span_s: float = 4.0,
                 min_calib_windows: int = 10, max_pausa_s: float = 30.0):
        self.calib_s = calib_s
        self.min_calib_frames = min_calib_frames
        self.min_calib_windows = min_calib_windows   # sin ventanas el umbral quedaría en el mínimo
        self.agg = WindowAggregator(window_s, hop_s, params=window_params or WindowParams())
        self.sm = ReadingStateMachine(params)
        self.window_s = window_s
        self.max_pausa_s = max_pausa_s      # pausa sin `reanuda`: se reanuda sola
        self.min_span_s = min_span_s        # ventana más corta que esto: no se decide nada
        self.baseline: Baseline | None = None
        self._calib_frames: list[np.ndarray] = []
        self._calib_windows: list[np.ndarray] = []
        self._activo = 0.0                  # segundos de sesión sin contar pausas
        self._t_prev: float | None = None
        self._pausa_desde: float | None = None
        self._reanuda_en: float | None = None

    # ---- pausa
    @property
    def en_pausa(self) -> bool:
        return self._pausa_desde is not None

    def pausar(self, t: float):
        if self._pausa_desde is None:
            self._pausa_desde = t
        self._reanuda_en = None             # una pausa nueva cancela un "reanuda" pendiente

    def reanudar(self, t: float, settle_s: float = 1.0):
        """Reanuda `settle_s` segundos después de `t` (la imagen tarda en estabilizarse)."""
        if self._pausa_desde is not None and self._reanuda_en is None:   # repetido: no pospone
            self._reanuda_en = t + settle_s

    def _pausado(self, t: float) -> bool:
        if self._pausa_desde is None:
            return False
        if self._reanuda_en is None and t - self._pausa_desde >= self.max_pausa_s:
            self._reanuda_en = t            # el "reanuda" nunca llegó: no quedarse mudo
        if self._reanuda_en is None or t < self._reanuda_en:
            return True
        self.sm.desplazar(t - self._pausa_desde)
        self._pausa_desde = self._reanuda_en = None
        self._t_prev = None                 # el hueco no cuenta como tiempo activo
        self.agg.reset()
        return False

    # ---- cuadros
    def push(self, t: float, feats: dict, phone: bool | None = None,
             book: bool | None = None) -> Estado | None:
        """`phone`/`book`: detección en este cuadro (ver window.phone_hit / hits_from_dets),
        o None si el detector no corrió."""
        if self._pausado(t):
            return None
        if self._t_prev is not None:
            self._activo += max(0.0, t - self._t_prev)
        self._t_prev = t
        w = self.agg.push(t, feats, phone, book)
        if self.baseline is None:
            est = self._calibrate(t, feats, w)
        elif w is None or w.extra["span_s"] < self.min_span_s:
            return None
        else:
            d = self.baseline.distance(w.x) if w.present_frac > 0 else 0.0
            z = self.baseline.zscores(w.x) if w.present_frac > 0 else {}
            est = self.sm.update(t, w.present_frac, w.phone_frac, w.book_frac, d, self.baseline.thr, z)
        return est

    def progreso_calib(self) -> dict:
        """Lo que falta para salir de CALIBRANDO (las 3 condiciones de `_calibrate`)."""
        return {"activo_s": self._activo, "calib_s": self.calib_s,
                "cuadros": len(self._calib_frames), "min_cuadros": self.min_calib_frames,
                "ventanas": len(self._calib_windows), "min_ventanas": self.min_calib_windows}

    def _calibrate(self, t, feats, w) -> Estado | None:
        if present_hit(feats, self.agg.params):
            self._calib_frames.append(WindowAggregator.frame_vector(feats))
        if w is not None and w.extra["span_s"] >= 0.8 * self.window_s and w.present_frac >= 0.7:
            self._calib_windows.append(w.x)
        if (self._activo >= self.calib_s and len(self._calib_frames) >= self.min_calib_frames
                and len(self._calib_windows) >= self.min_calib_windows):
            self.baseline = fit_baseline(np.array(self._calib_frames), self._calib_windows, BASE_FEATURES)
        if w is None:
            return None
        return Estado(t, CALIBRANDO, None, presencia=round(w.present_frac, 2),
                      libro=round(w.book_frac, 2), celular=round(w.phone_frac, 2),
                      segundos_en_estado=round(self._activo, 1),
                      detalle=f"{len(self._calib_frames)} cuadros")
