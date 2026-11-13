"""Replay de un CSV sintético de exp02: latencias, falsas alarmas y pausas `x`."""
import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mascota_vision.evaluacion import replay, tabla_estados  # noqa: E402
from mascota_vision.states import AUSENTE, CELULAR, NO_LEYENDO  # noqa: E402

RNG = np.random.default_rng(1)
COLS = ["t", "paso_nombre", "etiqueta_guion", "etiqueta", "present", "n_face_pts", "head_pitch_deg",
        "nose_drop", "head_height", "nose_ear_dx", "eye_balance", "nose_conf", "motion_head",
        "book_conf", "phone_conf", "phone_x1", "phone_y1", "phone_x2", "phone_y2"]


def _csv(tmp_path, pasos):
    """pasos: (nombre, etiqueta_guion, etiqueta, segundos, modo)."""
    p, t = tmp_path / "20260101_P99_guion.csv", 0.0
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, COLS)
        w.writeheader()
        for nombre, eg, e, dur, modo in pasos:
            for _ in range(int(dur * 2)):
                r = dict(t=f"{t:.1f}", paso_nombre=nombre, etiqueta_guion=eg, etiqueta=e, present=0,
                         book_conf="0.000", phone_conf="0.000")
                if modo != "nadie":
                    r.update(present=1, n_face_pts=4, head_pitch_deg=20 + RNG.normal(0, 2),
                             nose_drop=0.3 + RNG.normal(0, 0.03), head_height=0.6 + RNG.normal(0, 0.03),
                             nose_ear_dx=0.8 + RNG.normal(0, 0.05), eye_balance=0.2 + RNG.normal(0, 0.05),
                             nose_conf=0.9, motion_head=abs(RNG.normal(0.05, 0.01)))
                if modo == "celular":
                    r.update(phone_conf="0.600", phone_x1="0.4", phone_y1="0.5", phone_x2="0.6", phone_y2="0.7")
                if modo == "basura":                       # pausa: cuadros que no deben contar
                    r.update(head_pitch_deg=-60, nose_drop=-2)
                w.writerow(r)
                t += 0.5
    return p


def test_replay_latencias_falsas_y_pausa(tmp_path):
    p = _csv(tmp_path, [("calibracion", "l", "l", 30, "lee"), ("calibracion", "l", "x", 40, "basura"),
                        ("calibracion", "l", "l", 60, "lee"), ("lectura_1", "l", "l", 60, "lee"),
                        ("celular", "c", "c", 30, "celular"), ("lectura_2", "l", "l", 40, "lee"),
                        ("ausente", "a", "a", 40, "nadie"), ("lectura_3", "l", "l", 40, "lee")])
    r = replay(p, candado=False)
    assert 128 <= r.t_calib <= 134                 # 90 s activos + 40 s de pausa `x`
    assert [e.paso for e in r.eventos] == ["celular", "ausente"]
    cel, aus = r.eventos
    assert (cel.estado, cel.motivo, cel.motivo_ok) == (NO_LEYENDO, CELULAR, True) and cel.latencia <= 4
    assert (aus.estado, aus.motivo) == (NO_LEYENDO, AUSENTE) and 4 <= aus.latencia <= 8
    assert r.falsas == [] and r.pct_lectura_det == 0
    assert 1.8 <= r.min_lectura <= 2.0               # 60 + 40 + 40 s de lectura menos 2 gracias de 12 s
    tab = tabla_estados(r)
    assert tab["ausente"]["NO_LEYENDO/ausente"] >= 60 and tab["lectura_1"]["LEYENDO"] >= 95
    assert [c["estado"] for c in r.cambios()][:2] == ["CALIBRANDO", "LEYENDO"]


def _modo_fuera(tmp_path, pasos):
    """Como _csv, pero el modo 'fuera' gira la cabeza (d alta) con la persona presente."""
    p = _csv(tmp_path, pasos)
    filas = list(csv.DictReader(open(p)))
    modos = [m for _, _, _, dur, m in pasos for _ in range(int(dur * 2))]
    for r, m in zip(filas, modos):
        if m == "fuera":
            r.update(head_pitch_deg="-30", nose_drop="-0.5", nose_ear_dx="0.1")
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, COLS)
        w.writeheader()
        w.writerows(filas)
    return p


def test_falsa_arrastrada_y_evento_ya_en_deteccion(tmp_path):
    # La persona sigue "fuera" 60 s después del paso m (etiquetado como lectura): es una falsa
    # arrastrada. Luego hay otra falsa en lectura que sigue hasta el paso c: ese evento no
    # recibe latencia.
    p = _modo_fuera(tmp_path, [("calibracion", "l", "l", 90, "lee"), ("lectura_1", "l", "l", 40, "lee"),
                               ("mirando_fuera", "m", "m", 30, "fuera"), ("lectura_2", "l", "l", 60, "fuera"),
                               ("lectura_2", "l", "l", 40, "lee"), ("lectura_2", "l", "l", 40, "fuera"),
                               ("celular", "c", "c", 30, "fuera"), ("lectura_3", "l", "l", 30, "lee")])
    r = replay(p, candado=False)
    assert [f["tipo"] for f in r.falsas] == ["arrastrada", "nueva"]
    mir, cel = r.eventos
    assert mir.latencia is not None and not mir.ya_en_deteccion
    assert cel.ya_en_deteccion and cel.latencia is None and not cel.motivo_ok
    assert r.pct_lectura_det > 20


def test_replay_tiene_candado(tmp_path):
    import pytest
    from mascota_vision.split import CandadoError
    p = _csv(tmp_path, [("calibracion", "l", "l", 10, "lee")])
    with pytest.raises(CandadoError):
        replay(p)                                  # P99 no está en el split
