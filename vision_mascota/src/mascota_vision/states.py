"""Máquina de estados de la atención (lo que la visión le dice a la mascota).

Entrada: un resumen de ventana cada 2 s + su distancia de Mahalanobis.
Salida: estado + motivo. Principios:
  * Reglas duras primero: ausencia (no es distracción: PAUSA/baño) y celular.
  * Anomalía corta = PENSANDO (se tolera ~15 s); si sigue, DUDA (la mascota
    pregunta); solo una anomalía muy fuerte o muy larga es DISTRAÍDO.
  * Histéresis: se entra a "anómalo" con d > thr y se sale con d < 0.8·thr,
    para que el estado no parpadee cuando d ronda el umbral.
"""
from __future__ import annotations

from dataclasses import dataclass

CALIBRANDO = "CALIBRANDO"
CONCENTRADO = "CONCENTRADO"
PENSANDO = "PENSANDO"
DUDA = "DUDA"
DISTRAIDO = "DISTRAIDO"
SOMNOLIENTO = "SOMNOLIENTO"
AUSENTE = "AUSENTE"

REACCIONES = {DUDA, DISTRAIDO, SOMNOLIENTO}     # estados en los que la mascota hace algo


@dataclass
class StateParams:
    absent_enter: float = 0.3      # presencia en la ventana por debajo de esto -> AUSENTE
    absent_exit: float = 0.7
    phone_enter: float = 0.20      # fracción de cuadros con celular -> DISTRAÍDO (exp02: 4 de 20)
    exit_ratio: float = 0.8        # histéresis: salir de anomalía con d < 0.8·thr
    t_think: float = 15.0          # tolerancia de PENSANDO (s)
    t_doubt: float = 20.0          # tiempo en DUDA antes de DISTRAÍDO (s)
    strong_ratio: float = 2.0      # d > 2·thr sostenido = distracción clara
    t_strong: float = 6.0
    t_sleep: float = 60.0          # cabeza baja y quieta tanto tiempo -> SOMNOLIENTO
    low_head_z: float = 1.5


@dataclass
class Estado:
    t: float
    estado: str
    motivo: str = ""
    d: float = 0.0
    thr: float = 0.0


class AttentionStateMachine:
    def __init__(self, params: StateParams | None = None):
        self.p = params or StateParams()
        self.state = CALIBRANDO
        self.absent = False
        self.anom_since: float | None = None
        self.strong_since: float | None = None
        self.low_since: float | None = None

    def _reset_timers(self):
        self.anom_since = self.strong_since = self.low_since = None

    def update(self, t: float, present_frac: float, phone_frac: float,
               d: float, thr: float, z: dict[str, float]) -> Estado:
        p = self.p
        # 1) Ausencia (con histéresis)
        if self.absent:
            self.absent = present_frac < p.absent_exit
        else:
            self.absent = present_frac < p.absent_enter
        if self.absent:
            self._reset_timers()
            return self._set(t, AUSENTE, "no se ve a nadie", d, thr)

        # 2) Celular (regla dura; requiere el detector de objetos)
        if phone_frac >= p.phone_enter:
            return self._set(t, DISTRAIDO, "celular", d, thr)

        motivo = max(z, key=lambda k: abs(z[k])) if z else ""

        # 3) Cabeza baja y quieta por mucho tiempo (independiente del umbral)
        low = z.get("head_height", 0) <= -p.low_head_z or z.get("nose_drop", 0) >= p.low_head_z
        still = z.get("motion_head", 0) <= 0
        self.low_since = (self.low_since if self.low_since is not None else t) if (low and still) else None
        if self.low_since is not None and t - self.low_since >= p.t_sleep:
            return self._set(t, SOMNOLIENTO, "cabeza baja y quieta", d, thr)

        # 4) Anomalía respecto a la línea base (con histéresis)
        limit = thr * (p.exit_ratio if self.anom_since is not None else 1.0)
        if d <= limit:
            self.anom_since = self.strong_since = None
            return self._set(t, CONCENTRADO, "", d, thr)
        if self.anom_since is None:
            self.anom_since = t
        if d > p.strong_ratio * thr:
            self.strong_since = self.strong_since if self.strong_since is not None else t
        else:
            self.strong_since = None
        dur = t - self.anom_since
        if self.strong_since is not None and t - self.strong_since >= p.t_strong:
            return self._set(t, DISTRAIDO, motivo, d, thr)
        if dur < p.t_think:
            return self._set(t, PENSANDO, motivo, d, thr)
        if dur < p.t_think + p.t_doubt:
            return self._set(t, DUDA, motivo, d, thr)
        return self._set(t, DISTRAIDO, motivo, d, thr)

    def _set(self, t, estado, motivo, d, thr) -> Estado:
        self.state = estado
        return Estado(t, estado, motivo, round(d, 2), round(thr, 2))
