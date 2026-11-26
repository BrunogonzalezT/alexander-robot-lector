"""Huecos del stream en vivo (22 nov 2026): cuadros repetidos y silencio por MQTT."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mascota_vision.states import Estado  # noqa: E402
from mascota_vision.vivo import Republicador, SoloNuevos  # noqa: E402
from mascota_vision.window import WindowAggregator  # noqa: E402

BIEN = {"present": 1, "n_face_pts": 5, "n_wrists": 2}
SIN_CARA = {"present": 1, "n_face_pts": 0, "n_wrists": 0}


def test_solo_nuevos_descarta_el_mismo_ts():
    f = SoloNuevos()
    assert f.nuevo(1.0) and not f.nuevo(1.0) and not f.nuevo(1.0) and f.nuevo(1.5)
    assert f.repetidos == 2
    assert f.nuevo(1.0)          # un ts distinto del anterior pasa aunque ya se haya visto antes


def _hueco(ult_feats, ult_phone, con_filtro):
    """20 s leyendo a 2 fps, un cuadro "raro", hueco de 4.5 s (el bucle sigue a 2 fps) y sigue."""
    w, f, t, sal = WindowAggregator(), SoloNuevos(), 0.0, []
    cuadros = []
    while t < 20:
        cuadros.append((t, BIEN, False)); t += 0.5
    cuadros.append((t, ult_feats, ult_phone))
    cuadros += [(t, ult_feats, ult_phone)] * 9        # read() repite el último cuadro
    t += 4.5
    for _ in range(4):
        cuadros.append((t, BIEN, False)); t += 0.5
    for ts, feats, ph in cuadros:
        if con_filtro and not f.nuevo(ts):
            continue
        s = w.push(ts, feats, ph, False)
        if s is not None and s.t > 20:
            sal.append(s)
    return sal[0]


def test_hueco_con_celular_ya_no_infla_phone_frac():
    antes = _hueco(BIEN, True, con_filtro=False)
    ahora = _hueco(BIEN, True, con_filtro=True)
    assert antes.phone_frac >= 0.20          # el error: un cuadro bastaba para NO_LEYENDO/celular
    assert ahora.phone_frac < 0.10
    assert ahora.n_frames < antes.n_frames


def test_hueco_sin_cara_ya_no_simula_ausencia():
    antes = _hueco(SIN_CARA, False, con_filtro=False)
    ahora = _hueco(SIN_CARA, False, con_filtro=True)
    assert antes.present_frac < 0.6
    assert ahora.present_frac > 0.9


class Reloj:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def test_republicador_repite_solo_tras_3_s_sin_ventana():
    r, reloj = None, Reloj()
    r = Republicador(3.0, reloj)
    assert r.toca() is None                  # nada que repetir todavía
    est = Estado(t=10.0, estado="LEYENDO", motivo=None, d=1.0, thr=3.0)
    r.ventana(est)
    reloj.t += 2.0
    assert r.toca() is None                  # ventanas normales cada 2 s: no repite
    reloj.t += 1.5
    assert r.toca() is est                   # 3.5 s sin ventana: repite
    reloj.t += 1.0
    assert r.toca() is None                  # y no otra vez en cada ciclo
    reloj.t += 2.5
    assert r.toca() is est
    assert r.veces == 2
    r.ventana(est)
    reloj.t += 2.0
    assert r.toca() is None                  # llegó una ventana: se reinicia la cuenta


def test_republicador_olvida_al_terminar_la_sesion():
    reloj = Reloj()
    r = Republicador(3.0, reloj)
    r.ventana(Estado(t=1.0, estado="NO_LEYENDO", motivo="celular", d=1.0, thr=3.0))
    r.olvidar()
    reloj.t += 10
    assert r.toca() is None
