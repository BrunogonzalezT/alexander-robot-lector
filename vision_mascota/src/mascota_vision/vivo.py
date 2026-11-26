"""Piezas del bucle en vivo que se prueban sin cámara ni red (22 nov 2026).

Corrección de un error (no cambia umbrales): cuando el stream de la ESP32-CAM se atora
(~4.5 s sin cuadros), `LatestFrameCamera.read()` devuelve el mismo cuadro con el mismo `ts`.
Antes, el bucle a 2 fps lo procesaba ~9 veces y la ventana de 10 s lo contaba ~9 veces:
un solo cuadro con celular subía `phone_frac` de 0.08 a 0.45 (regla: 0.20) y uno sin cara
bajaba la presencia de 0.92 a 0.55 (regla: 0.5). El replay con el que se ajustaron los
umbrales nunca tuvo cuadros repetidos.
"""
from __future__ import annotations

import time
from typing import Callable

from .states import Estado


class SoloNuevos:
    """Deja pasar un cuadro solo si su `ts` es distinto del último que pasó.

    Los cuadros que no llegan quedan fuera de la ventana (y de su denominador)."""

    def __init__(self):
        self.ts: float | None = None
        self.repetidos = 0

    def nuevo(self, ts: float) -> bool:
        if self.ts is not None and ts == self.ts:
            self.repetidos += 1
            return False
        self.ts = ts
        return True


class Republicador:
    """Si pasan más de `max_s` sin ventana nueva, vuelve a entregar el último estado.

    Durante un hueco del stream no se forman ventanas y el silencio por MQTT podía llegar
    a ~6.5 s (2 s de salto + 4.5 s de hueco); el cuerpo cuenta > 6 s sin mensajes como
    "sin sesión". Con esto el cuerpo recibe algo al menos cada `max_s` (el campo `ts` del
    mensaje es la hora de envío; el estado es el mismo)."""

    def __init__(self, max_s: float = 3.0, reloj: Callable[[], float] = time.time):
        self.max_s, self._reloj = max_s, reloj
        self.ultimo: Estado | None = None
        self._t = 0.0
        self.veces = 0

    def ventana(self, est: Estado):
        """Llamar cada vez que se publica un estado de una ventana nueva."""
        self.ultimo, self._t = est, self._reloj()

    def olvidar(self):
        """`fin` o `inicio`: no repetir un estado de otra sesión."""
        self.ultimo = None

    def toca(self) -> Estado | None:
        """El estado a repetir, o None si todavía no toca (o no hay qué repetir)."""
        if self.ultimo is None or self._reloj() - self._t <= self.max_s:
            return None
        self._t = self._reloj()
        self.veces += 1
        return self.ultimo
