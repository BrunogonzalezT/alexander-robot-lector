"""Pruebas de la semana 2 (ventanas, línea base, máquina de estados) con datos sintéticos."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mascota_vision.baseline import fit_baseline  # noqa: E402
from mascota_vision.pipeline import AttentionPipeline  # noqa: E402
from mascota_vision.states import (AttentionStateMachine, AUSENTE, CONCENTRADO, DISTRAIDO,  # noqa: E402
                                   DUDA, PENSANDO, CALIBRANDO)
from mascota_vision.window import BASE_FEATURES  # noqa: E402

RNG = np.random.default_rng(0)


def _frame(pitch=25.0, present=1, nose_conf=0.95):
    if not present:
        return {"present": 0}
    return {"present": 1, "n_wrists": 0,
            "head_pitch_deg": pitch + RNG.normal(0, 3), "nose_drop": 0.4 + RNG.normal(0, 0.05),
            "head_height": 0.6 + RNG.normal(0, 0.05), "nose_ear_dx": 0.8 + RNG.normal(0, 0.08),
            "eye_balance": 0.2 + RNG.normal(0, 0.05), "n_face_pts": 4, "nose_conf": nose_conf,
            "motion_head": abs(RNG.normal(0.07, 0.02))}


def test_baseline_ignores_constant_and_sparse_features():
    X = np.array([[_frame()[k] for k in BASE_FEATURES] for _ in range(150)])
    X[:, 0][::2] = np.nan                         # head_pitch visible en 50 % -> se descarta
    b = fit_baseline(X, [], BASE_FEATURES)
    assert "head_pitch_deg" not in b.names
    assert "n_face_pts" in b.names               # constante, pero con piso de varianza
    assert np.isfinite(b.distance(X[1])) and b.distance(X[1]) < 5


def test_state_machine_tolerates_then_asks():
    sm = AttentionStateMachine()
    seq = [(t, sm.update(t, 1.0, 0.0, 3.0, 2.0, {"head_pitch_deg": -4.0}).estado) for t in range(0, 40, 2)]
    states = dict(seq)
    assert states[0] == PENSANDO and states[14] == PENSANDO
    assert states[16] == DUDA
    assert states[38] == DISTRAIDO
    # histéresis: d un poco abajo del umbral todavía no regresa a CONCENTRADO
    assert sm.update(40, 1.0, 0.0, 1.8, 2.0, {}).estado != CONCENTRADO
    assert sm.update(42, 1.0, 0.0, 1.0, 2.0, {}).estado == CONCENTRADO
    # anomalía muy fuerte (d > 2·thr) sostenida 6 s: distracción clara sin pasar por DUDA
    assert [sm.update(t, 1.0, 0.0, 9.0, 2.0, {}).estado for t in (44, 46, 48, 50)][-1] == DISTRAIDO


def test_hard_rules():
    sm = AttentionStateMachine()
    assert sm.update(0, 0.1, 0.0, 0.0, 2.0, {}).estado == AUSENTE
    assert sm.update(2, 0.5, 0.0, 0.0, 2.0, {}).estado == AUSENTE        # histéresis de salida
    assert sm.update(4, 0.9, 0.0, 0.0, 2.0, {}).estado == CONCENTRADO
    assert sm.update(6, 1.0, 0.5, 0.0, 2.0, {}).estado == DISTRAIDO      # celular


def test_pipeline_end_to_end():
    pipe = AttentionPipeline(calib_s=60)
    out = {}
    t = 0.0
    for phase, n, kw in [("calib", 130, {}), ("ok", 40, {}), ("arriba", 80, {"pitch": -15.0}),
                         ("ok2", 40, {}), ("fuera", 40, {"present": 0})]:
        for _ in range(n):
            e = pipe.push(t, _frame(**kw))
            if e is not None:
                out.setdefault(phase, []).append(e.estado)
            t += 0.5
    assert set(out["calib"]) <= {CALIBRANDO, CONCENTRADO}
    assert out["ok"].count(CONCENTRADO) >= len(out["ok"]) - 1
    assert out["arriba"].index(PENSANDO) < max(out["arriba"].index(s) for s in (DUDA, DISTRAIDO) if s in out["arriba"])
    assert AUSENTE in out["fuera"]
