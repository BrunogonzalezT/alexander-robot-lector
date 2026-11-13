"""Máquina de estados de lectura (V6): lo que la visión le dice a la mascota.

Contexto §4 y contrato MQTT §7.6. Entrada: un resumen de ventana cada 2 s (fracciones de
presencia, celular y libro) y su distancia de Mahalanobis `d` contra la línea base.
Salida: estado ∈ {CALIBRANDO, LEYENDO, DUDA, NO_LEYENDO} + motivo.

Prioridad de las reglas (la primera que se cumple gana):
  1. ausente        presencia < absent_enter           -> NO_LEYENDO (ausente)
  2. celular        phone_frac >= phone_enter          -> NO_LEYENDO (celular)
  3. mirando_fuera  d > umbral: tolerancia (LEYENDO) -> DUDA -> NO_LEYENDO;
                    d > 2·umbral sostenido t_strong    -> NO_LEYENDO directo.
                    Si en la ventana se ve el libro (book_frac >= book_ok) la cabeza
                    "rara" se tolera: leer con el libro en las manos cambia la postura.
  4. sin_libro      book_frac bajo sostenido           -> DUDA -> NO_LEYENDO
                    (apagada por defecto: con la cámara horizontal el libro plano no se
                    ve; decisión del 8 nov, `book` es solo evidencia)

Histéresis en todas las salidas: se entra con un umbral y se sale con otro más exigente
(presencia 0.5/0.7, celular 0.20/0.10, d > thr / d < 0.8·thr), para que el estado no
parpadee cuando la señal ronda el umbral.
"""
from __future__ import annotations

from dataclasses import dataclass

CALIBRANDO = "CALIBRANDO"
LEYENDO = "LEYENDO"
DUDA = "DUDA"
NO_LEYENDO = "NO_LEYENDO"
ESTADOS = (CALIBRANDO, LEYENDO, DUDA, NO_LEYENDO)

AUSENTE = "ausente"
CELULAR = "celular"
MIRANDO_FUERA = "mirando_fuera"
SIN_LIBRO = "sin_libro"
MOTIVOS = (AUSENTE, CELULAR, MIRANDO_FUERA, SIN_LIBRO)

DETECCION = {DUDA, NO_LEYENDO}      # §4: detección = entrar a DUDA o a NO_LEYENDO


@dataclass
class StateParams:
    absent_enter: float = 0.5      # presencia de la ventana por debajo de esto -> ausente (5 s de 10)
    absent_exit: float = 0.7
    phone_enter: float = 0.20      # fracción de cuadros con celular (4 de 20) -> celular
    phone_exit: float = 0.10
    exit_ratio: float = 0.8        # salir de la anomalía con d < 0.8·thr
    t_tol: float = 10.0            # tolerancia: mirar fuera menos de esto sigue siendo LEYENDO
    t_duda: float = 20.0           # tiempo en DUDA antes de NO_LEYENDO (10 + 20 = 30 s)
    strong_ratio: float = 2.0      # d > 2·thr sostenido = clarísimo, sin pasar por DUDA
    t_strong: float = 6.0
    n_exit: int = 2                # ventanas buenas seguidas para salir de la anomalía
    book_exit: float = 0.1         # histéresis del libro visible
    book_ok: float = 0.2           # book_frac >= esto: se ve el libro, la cabeza rara se tolera (0 = apagado)
    book_rule: bool = False        # regla sin_libro (ver encabezado)
    book_min: float = 0.05         # book_frac por debajo = "no se ve libro"
    t_book_duda: float = 15.0
    t_book_no: float = 35.0


@dataclass
class Estado:
    t: float
    estado: str
    motivo: str | None = None
    d: float = 0.0
    thr: float = 0.0
    presencia: float = 0.0
    libro: float = 0.0
    celular: float = 0.0
    segundos_en_estado: float = 0.0
    detalle: str = ""              # depuración: rasgo que más se aleja de la línea base

    @property
    def clave(self) -> tuple[str, str | None]:
        return self.estado, self.motivo


class ReadingStateMachine:
    def __init__(self, params: StateParams | None = None):
        self.p = params or StateParams()
        self.state = CALIBRANDO
        self.motivo: str | None = None
        self.since: float | None = None      # cuándo se entró al estado actual
        self.absent = False
        self.phone = False
        self.anom_since: float | None = None
        self.strong_since: float | None = None
        self.nobook_since: float | None = None
        self._t_prev: float | None = None
        self._ok_n = 0
        self.libro = False
        self.nivel = 0                       # mirando_fuera: 0 tolerado, 1 DUDA, 2 NO_LEYENDO

    def desplazar(self, dt: float):
        """Corre los relojes `dt` s (una pausa no cuenta como tiempo mirando fuera)."""
        for k in ("since", "anom_since", "strong_since", "nobook_since", "_t_prev"):
            v = getattr(self, k)
            if v is not None:
                setattr(self, k, v + dt)

    def update(self, t: float, present_frac: float, phone_frac: float, book_frac: float,
               d: float, thr: float, z: dict[str, float] | None = None) -> Estado:
        p = self.p
        estado, motivo = self._decidir(t, present_frac, phone_frac, book_frac, d, thr)
        if (estado, motivo) != (self.state, self.motivo) or self.since is None:
            self.state, self.motivo, self.since = estado, motivo, t
        detalle = max(z, key=lambda k: abs(z[k])) if z and d > thr * p.exit_ratio else ""
        return Estado(t, estado, motivo, round(d, 2), round(thr, 2), round(present_frac, 2),
                      round(book_frac, 2), round(phone_frac, 2), round(t - self.since, 1), detalle)

    def _decidir(self, t, present_frac, phone_frac, book_frac, d, thr) -> tuple[str, str | None]:
        p = self.p
        # 1) Ausencia
        self.absent = present_frac < (p.absent_exit if self.absent else p.absent_enter)
        if self.absent:
            # Al volver, la persona empieza de cero: no hereda tiempo "mirando fuera".
            self.anom_since = self.strong_since = self.nobook_since = None
            self.phone = False
            self.nivel = self._ok_n = 0
            return NO_LEYENDO, AUSENTE

        # 2) Celular
        self.phone = phone_frac >= p.phone_enter or (self.phone and phone_frac > p.phone_exit)
        if self.phone:
            return NO_LEYENDO, CELULAR

        # 3) Cabeza fuera de la línea base
        limite = thr * (p.exit_ratio if self.anom_since is not None else 1.0)
        dt = t - self._t_prev if self._t_prev is not None else 0.0
        self._t_prev = t
        # Salir de la anomalía pide n_exit ventanas buenas seguidas: una sola ventana baja
        # no borra lo acumulado ni saca de DUDA/NO_LEYENDO.
        self._ok_n = 0 if d > limite else self._ok_n + 1
        anomalo = d > limite or (self.anom_since is not None and self._ok_n < p.n_exit)
        # Libro visible, con histéresis (entra con book_ok, sale con book_exit).
        self.libro = p.book_ok > 0 and (book_frac >= p.book_ok or (self.libro and book_frac > p.book_exit))
        if not anomalo:
            self.anom_since = self.strong_since = None
            self.nivel = 0
        elif self.libro:
            # Se ve el libro: se tolera la postura. El reloj se congela (no se reinicia),
            # así un libro que aparece un instante no borra la tolerancia ya gastada.
            if self.anom_since is not None:
                self.anom_since += dt
            self.strong_since = None
            self.nivel = 0
        else:
            if self.anom_since is None:
                self.anom_since = t
            if d > p.strong_ratio * thr:
                if self.strong_since is None:
                    self.strong_since = t
            elif d <= limite or self.nivel < 2:
                self.strong_since = None
            dur = t - self.anom_since
            fuerte = self.strong_since is not None and t - self.strong_since >= p.t_strong
            nivel = 2 if fuerte or dur >= p.t_tol + p.t_duda else 1 if dur >= p.t_tol else 0
            self.nivel = max(self.nivel, nivel)      # mientras dure la anomalía, nunca baja
            if self.nivel:
                return (NO_LEYENDO if self.nivel == 2 else DUDA), MIRANDO_FUERA

        # 4) Sin libro (opcional)
        if p.book_rule:
            if book_frac < p.book_min:
                if self.nobook_since is None:
                    self.nobook_since = t
                dur = t - self.nobook_since
                if dur >= p.t_book_no:
                    return NO_LEYENDO, SIN_LIBRO
                if dur >= p.t_book_duda:
                    return DUDA, SIN_LIBRO
            else:
                self.nobook_since = None
        return LEYENDO, None
