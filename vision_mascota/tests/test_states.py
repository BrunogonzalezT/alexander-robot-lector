"""Ventanas, línea base, máquina de estados de lectura (V6) y pausa, con datos sintéticos."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mascota_vision.baseline import fit_baseline  # noqa: E402
from mascota_vision.pipeline import AttentionPipeline  # noqa: E402
from mascota_vision.states import (AUSENTE, CALIBRANDO, CELULAR, DUDA, LEYENDO, MIRANDO_FUERA,  # noqa: E402
                                   NO_LEYENDO, SIN_LIBRO, ReadingStateMachine, StateParams)
from mascota_vision.window import BASE_FEATURES  # noqa: E402

RNG = np.random.default_rng(0)
P = StateParams(t_tol=15.0, t_duda=20.0, absent_enter=0.3)     # tiempos de §4, fijos para las pruebas


def _frame(pitch=25.0, present=1, nose_conf=0.95):
    if not present:
        return {"present": 0}
    return {"present": 1, "n_wrists": 0,
            "head_pitch_deg": pitch + RNG.normal(0, 3), "nose_drop": 0.4 + RNG.normal(0, 0.05),
            "head_height": 0.6 + RNG.normal(0, 0.05), "nose_ear_dx": 0.8 + RNG.normal(0, 0.08),
            "eye_balance": 0.2 + RNG.normal(0, 0.05), "n_face_pts": 4, "nose_conf": nose_conf,
            "motion_head": abs(RNG.normal(0.07, 0.02))}


def _up(sm, t, pres=1.0, phone=0.0, book=0.0, d=0.0, thr=2.0):
    e = sm.update(t, pres, phone, book, d, thr, {})
    return e.estado, e.motivo


def test_baseline_ignores_constant_and_sparse_features():
    X = np.array([[_frame()[k] for k in BASE_FEATURES] for _ in range(150)])
    X[:, 0][::2] = np.nan                         # head_pitch visible en 50 % -> se descarta
    b = fit_baseline(X, [], BASE_FEATURES)
    assert "head_pitch_deg" not in b.names
    assert "n_face_pts" in b.names               # constante, pero con piso de varianza
    assert np.isfinite(b.distance(X[1])) and b.distance(X[1]) < 5


def test_mirando_fuera_tolera_duda_y_no_leyendo():
    sm = ReadingStateMachine(P)
    s = {t: _up(sm, t, d=3.0) for t in range(0, 40, 2)}
    assert s[0] == (LEYENDO, None) and s[14] == (LEYENDO, None)       # tolerancia < 15 s
    assert s[16] == (DUDA, MIRANDO_FUERA)
    assert s[34] == (DUDA, MIRANDO_FUERA) and s[36] == (NO_LEYENDO, MIRANDO_FUERA)   # >= 35 s
    # histéresis: d un poco abajo del umbral todavía no regresa a LEYENDO
    assert _up(sm, 40, d=1.8) == (NO_LEYENDO, MIRANDO_FUERA)
    assert _up(sm, 42, d=1.0) == (LEYENDO, None)
    # d > 2·thr sostenido 6 s: NO_LEYENDO sin pasar por DUDA
    assert [_up(sm, t, d=9.0) for t in (44, 46, 48, 50)] == [(LEYENDO, None)] * 3 + [(NO_LEYENDO, MIRANDO_FUERA)]


def test_reglas_duras_con_histeresis():
    sm = ReadingStateMachine(P)
    assert _up(sm, 0, pres=0.1) == (NO_LEYENDO, AUSENTE)
    assert _up(sm, 2, pres=0.5) == (NO_LEYENDO, AUSENTE)              # sale hasta 0.7
    assert _up(sm, 4, pres=0.9) == (LEYENDO, None)
    assert _up(sm, 6, phone=0.5) == (NO_LEYENDO, CELULAR)
    assert _up(sm, 8, phone=0.15) == (NO_LEYENDO, CELULAR)            # sale hasta 0.10
    assert _up(sm, 10, phone=0.05) == (LEYENDO, None)
    assert _up(sm, 12, phone=0.15) == (LEYENDO, None)                 # entra hasta 0.20
    assert _up(sm, 14, pres=0.1, phone=0.9) == (NO_LEYENDO, AUSENTE)  # ausente gana


def test_ausencia_borra_el_tiempo_mirando_fuera():
    sm = ReadingStateMachine(P)
    for t in range(0, 20, 2):
        _up(sm, t, d=3.0)
    assert sm.state == DUDA
    _up(sm, 20, pres=0.0)
    assert _up(sm, 22, d=3.0) == (LEYENDO, None)                      # vuelve: tolerancia nueva


def test_libro_visible_tolera_cabeza_rara():
    sm = ReadingStateMachine(StateParams(book_ok=0.2))
    assert all(_up(sm, t, d=5.0, book=0.4) == (LEYENDO, None) for t in range(0, 60, 2))
    assert [_up(sm, t, d=3.0, book=0.1)[0] for t in (60, 70)] == [LEYENDO, DUDA]   # libro ya no se ve
    sm = ReadingStateMachine(StateParams(book_ok=0.0, t_tol=10))
    assert _up(sm, 0, d=3.0, book=0.4) == (LEYENDO, None) and _up(sm, 10, d=3.0, book=0.4)[0] == DUDA


def test_regla_sin_libro_opcional():
    sm = ReadingStateMachine(StateParams(book_rule=True, book_ok=0.0))
    s = {t: _up(sm, t, book=0.0) for t in range(0, 40, 2)}
    assert s[14] == (LEYENDO, None) and s[16] == (DUDA, SIN_LIBRO) and s[36] == (NO_LEYENDO, SIN_LIBRO)
    assert _up(sm, 40, book=0.5) == (LEYENDO, None)
    sm = ReadingStateMachine()                                        # apagada por defecto
    assert all(_up(sm, t, book=0.0) == (LEYENDO, None) for t in range(0, 60, 2))


def test_segundos_en_estado_y_campos_del_contrato():
    sm = ReadingStateMachine(P)
    e = [sm.update(t, 0.95, 0.0, 0.8, 1.0, 2.0, {}) for t in (0, 2, 4)][-1]
    assert (e.estado, e.motivo, e.segundos_en_estado) == (LEYENDO, None, 4.0)
    assert (e.presencia, e.libro, e.celular, e.thr) == (0.95, 0.8, 0.0, 2.0)
    e = sm.update(6, 0.0, 0.0, 0.0, 0.0, 2.0, {})
    assert (e.estado, e.motivo, e.segundos_en_estado) == (NO_LEYENDO, AUSENTE, 0.0)


def _correr(pipe, fases, t=0.0, out=None):
    out = {} if out is None else out
    for fase, n, kw in fases:
        for _ in range(n):
            e = pipe.push(t, _frame(**kw))
            if e is not None:
                out.setdefault(fase, []).append(e)
            t += 0.5
    return out, t


def test_pipeline_end_to_end():
    pipe = AttentionPipeline(calib_s=60, params=P)
    out, _ = _correr(pipe, [("calib", 130, {}), ("ok", 40, {}), ("arriba", 100, {"pitch": -15.0}),
                            ("ok2", 40, {}), ("fuera", 40, {"present": 0})])
    est = {k: [e.estado for e in v] for k, v in out.items()}
    assert set(est["calib"]) <= {CALIBRANDO, LEYENDO}
    assert est["ok"].count(LEYENDO) >= len(est["ok"]) - 1
    assert est["arriba"][0] == LEYENDO and est["arriba"][-1] == NO_LEYENDO   # tolera y luego detecta
    assert {e.motivo for e in out["arriba"] if e.estado != LEYENDO} == {MIRANDO_FUERA}
    assert out["fuera"][-1].clave == (NO_LEYENDO, AUSENTE)


def test_pausa_no_cuenta_y_descarta_la_ventana():
    pipe = AttentionPipeline(calib_s=60, params=P)
    out, t = _correr(pipe, [("calib", 130, {}), ("ok", 20, {})])
    assert out["ok"][-1].estado == LEYENDO
    # Gesto del servo: 20 s con la imagen "movida" (cabeza muy distinta). No debe contar.
    pipe.pausar(t)
    out, t = _correr(pipe, [("gesto", 40, {"pitch": -40.0})], t, out)
    assert "gesto" not in out and pipe.en_pausa
    pipe.reanudar(t, settle_s=1.0)
    out, t = _correr(pipe, [("tras", 30, {})], t, out)
    assert not pipe.en_pausa
    assert out["tras"][0].t - (t - 15) >= 1.0 + 4.0 - 0.5        # espera 1 s + ventana mínima de 4 s
    assert all(e.estado == LEYENDO for e in out["tras"])          # nada del gesto quedó en la ventana


def test_pausa_en_calibracion_no_cuenta_como_tiempo():
    pipe = AttentionPipeline(calib_s=60, params=P)
    _, t = _correr(pipe, [("a", 20, {})])                         # 10 s
    pipe.pausar(t)
    t += 100                                                      # pausa larga
    pipe.reanudar(t, settle_s=0)
    out, t = _correr(pipe, [("b", 90, {})], t)                    # 45 s más: total activo 55 s
    assert pipe.baseline is None and all(e.estado == CALIBRANDO for e in out["b"])
    _correr(pipe, [("c", 30, {})], t)
    assert pipe.baseline is not None


def test_pausa_nueva_cancela_el_reanuda_pendiente():
    pipe = AttentionPipeline(calib_s=60, params=P)
    _, t = _correr(pipe, [("calib", 130, {})])
    pipe.pausar(t)
    pipe.reanudar(t + 2, settle_s=1.0)
    pipe.pausar(t + 2.5)                          # otro gesto antes de que termine la espera
    assert pipe.push(t + 3.5, _frame()) is None and pipe.en_pausa
    pipe.reanudar(t + 5, settle_s=1.0)
    pipe.push(t + 6.5, _frame())
    assert not pipe.en_pausa


def test_calibracion_no_termina_sin_ventanas_completas():
    pipe = AttentionPipeline(calib_s=30, min_calib_frames=10, params=P)
    t = 0.0
    for _ in range(30):                           # pausa cada 6 s: ninguna ventana llega a 8 s
        _, t = _correr(pipe, [("a", 12, {})], t)
        pipe.pausar(t)
        t += 2
        pipe.reanudar(t, settle_s=0)
    assert pipe.baseline is None                  # sigue calibrando en vez de usar el umbral mínimo
    _correr(pipe, [("b", 80, {})], t)
    assert pipe.baseline is not None and pipe.baseline.thr >= 1.5


def test_libro_que_parpadea_no_reinicia_la_tolerancia():
    sm = ReadingStateMachine(StateParams(book_ok=0.2, t_tol=10, t_duda=20))
    # d alta 80 s; el libro aparece 1 de cada 4 ventanas: debe terminar detectando
    est = [_up(sm, t, d=3.0, book=0.25 if (t // 2) % 4 == 0 else 0.1)[0] for t in range(0, 80, 2)]
    assert DUDA in est and est[-1] in (DUDA, NO_LEYENDO)
