"""Tubería completa de la semana 2: rasgos por cuadro -> estado de atención.

    pipe = AttentionPipeline()
    for t, feats in ...:              # 2 fps
        est = pipe.push(t, feats)     # None casi siempre; un Estado cada 2 s
"""
from __future__ import annotations

import numpy as np

from .baseline import Baseline, fit_baseline
from .states import AttentionStateMachine, Estado, StateParams, CALIBRANDO
from .window import BASE_FEATURES, WindowAggregator, WindowParams, present_hit


class AttentionPipeline:
    def __init__(self, calib_s: float = 90.0, min_calib_frames: int = 100,
                 window_s: float = 10.0, hop_s: float = 2.0, params: StateParams | None = None,
                 window_params: WindowParams | None = None):
        self.calib_s = calib_s
        self.min_calib_frames = min_calib_frames
        self.agg = WindowAggregator(window_s, hop_s, params=window_params or WindowParams())
        self.sm = AttentionStateMachine(params)
        self.window_s = window_s
        self.baseline: Baseline | None = None
        self._t0: float | None = None
        self._calib_frames: list[np.ndarray] = []
        self._calib_windows: list[np.ndarray] = []
        self.last_window = None

    def push(self, t: float, feats: dict, phone: bool | None = None,
             book: bool | None = None) -> Estado | None:
        """`phone`/`book`: detección en este cuadro (ver window.phone_hit / hits_from_dets),
        o None si el detector no corrió."""
        if self._t0 is None:
            self._t0 = t
        w = self.agg.push(t, feats, phone, book)
        if w is not None:
            self.last_window = w            # para el HUD/log (book_frac, presencia)
        if self.baseline is None:
            return self._calibrate(t, feats, w)
        if w is None:
            return None
        d = self.baseline.distance(w.x) if w.present_frac > 0 else 0.0
        z = self.baseline.zscores(w.x) if w.present_frac > 0 else {}
        return self.sm.update(t, w.present_frac, w.phone_frac, d, self.baseline.thr, z)

    def _calibrate(self, t, feats, w) -> Estado | None:
        if present_hit(feats, self.agg.params):
            self._calib_frames.append(WindowAggregator.frame_vector(feats))
        full = t - self._t0 >= self.window_s
        if w is not None and full and w.present_frac >= 0.7:
            self._calib_windows.append(w.x)
        if t - self._t0 >= self.calib_s and len(self._calib_frames) >= self.min_calib_frames:
            self.baseline = fit_baseline(np.array(self._calib_frames), self._calib_windows, BASE_FEATURES)
        if w is None:
            return None
        return Estado(t, CALIBRANDO, f"{len(self._calib_frames)} cuadros")
