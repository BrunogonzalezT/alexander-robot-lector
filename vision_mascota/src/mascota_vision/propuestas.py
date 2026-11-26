"""Variantes de la máquina de estados para decidir con las sesiones del robot (25 nov 2026).

SOLO para replay: nada de esto lo usa el sistema en vivo y no cambia ningún valor por
defecto. Si una se aprueba, se pasa a `states.py`/`window.py` y se borra de aquí.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .exp02 import hits_from_row
from .pipeline import AttentionPipeline
from .states import ReadingStateMachine, StateParams
from .window import WindowAggregator, WindowParams


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


@dataclass(frozen=True)
class Variante:
    nombre: str
    desc: str = ""
    sp: dict = field(default_factory=dict)
    wp: dict = field(default_factory=dict)
    cabeza_arriba: float = 0.0     # A1: el libro no tolera si la cabeza se levantó más de k desviaciones
    tope_libro: float = 0.0        # A2: el libro tolera como mucho estos segundos seguidos de anomalía
    libro_en_mano: float = 0.0     # A3: solo tolera el libro levantado (su centro sube > esto vs. calibración)
    salida_corta: float = 0.0      # C2: sale de ausente/celular con los últimos s limpios

    def mas(self, otra: "Variante", nombre: str) -> "Variante":
        return Variante(nombre, "", {**self.sp, **otra.sp}, {**self.wp, **otra.wp},
                        otra.cabeza_arriba or self.cabeza_arriba, otra.tope_libro or self.tope_libro,
                        otra.libro_en_mano or self.libro_en_mano, otra.salida_corta or self.salida_corta)


class MaquinaVar(ReadingStateMachine):
    def __init__(self, v: Variante):
        super().__init__(StateParams(**v.sp))
        self.v, self.agg = v, None
        self._tolerado, self._buenas, self._tp = 0.0, 0, None

    def update(self, t, present_frac, phone_frac, book_frac, d, thr, z=None):
        v, libro = self.v, book_frac
        if v.cabeza_arriba and z:
            # Cabeza levantada: nariz más alta respecto a las orejas y cabeza más alta sobre los
            # hombros. Promedio de los rasgos que haya, en desviaciones de la calibración.
            c = [-z["nose_drop"]] * ("nose_drop" in z) + [z["head_height"]] * ("head_height" in z)
            if c and sum(c) / len(c) > v.cabeza_arriba:
                libro = 0.0
        if v.tope_libro:
            dt = 0.0 if self._tp is None else t - self._tp
            self._buenas = 0 if d > thr * self.p.exit_ratio else self._buenas + 1
            if self._buenas >= self.p.n_exit or present_frac < self.p.absent_enter:
                self._tolerado = 0.0
            elif d > thr and book_frac >= self.p.book_exit:
                self._tolerado += dt
            if self._tolerado > v.tope_libro:
                libro = 0.0
        self._tp = t
        pres, cel = present_frac, phone_frac
        if v.salida_corta and self.agg is not None and (self.absent or self.phone):
            buf = [b for b in self.agg.buf if b[0] > t - v.salida_corta]
            if len(buf) >= 4:
                limpio = (sum(b[1] for b in buf) >= 0.8 * len(buf)) and not any(b[3] for b in buf)
                if limpio:            # la ventana olvida lo anterior: si no, volvería a entrar
                    self.agg.buf = deque(buf)
                    pres, cel, self.absent = 1.0, 0.0, False
        est = super().update(t, pres, cel, libro, d, thr, z)
        est.libro = round(book_frac, 2)
        return est


class HitsVar:
    """(celular, libro para tolerar) por fila. A3 guarda dónde estaba el libro al calibrar (90 s)."""

    def __init__(self, v: Variante, calib_s: float = 90.0):
        self.v, self.wp, self.calib_s, self.ys = v, WindowParams(**v.wp), calib_s, []

    def __call__(self, r):
        ph, bk = hits_from_row(r, self.wp)
        if self.v.libro_en_mano and bk and _f(r["book_conf"]) >= self.wp.book_conf:
            y = (_f(r["book_y1"]) + _f(r["book_y2"])) / 2
            if _f(r["t"]) <= self.calib_s:
                self.ys.append(y)
            ref = sorted(self.ys)[len(self.ys) // 2] if len(self.ys) >= 5 else 0.90
            bk = y < ref - self.v.libro_en_mano
        return ph, bk


def preparar(v: Variante):
    """(fabrica, hits) para `evaluacion.replay`."""
    def fabrica():
        pipe = AttentionPipeline(params=StateParams(**v.sp), window_params=WindowParams(**v.wp))
        pipe.sm = MaquinaVar(v)
        pipe.sm.agg = pipe.agg
        return pipe
    return fabrica, HitsVar(v)


ACTUAL = Variante("actual", "valores por defecto")
A = [
    Variante("A0 sin book_ok", "referencia: apagar la regla", sp=dict(book_ok=0.0)),
    Variante("A1 cabeza 1.5", "libro tolera salvo cabeza levantada > 1.5σ", cabeza_arriba=1.5),
    Variante("A1 cabeza 2.0", "idem > 2.0σ", cabeza_arriba=2.0),
    Variante("A2 tope 4 s", "libro tolera máx. 4 s de anomalía", tope_libro=4.0),
    Variante("A2 tope 8 s", "idem 8 s", tope_libro=8.0),
    Variante("A2 tope 15 s", "idem 15 s", tope_libro=15.0),
    Variante("A3 libro en mano", "solo tolera el libro levantado (> 0.08 sobre su lugar)", libro_en_mano=0.08),
]
B = [Variante(f"B piso {x:.1%}", "área mínima del celular", wp=dict(phone_min_area=x)) for x in (0.015, 0.012, 0.010)]
B.append(Variante("B 1.2–4.5%", "piso 1.2 % y techo 4.5 %", wp=dict(phone_min_area=0.012, phone_max_area=0.045)))
C = [
    Variante("C1 salidas", "absent_exit 0.6, phone_exit 0.15", sp=dict(absent_exit=0.6, phone_exit=0.15)),
    Variante("C2 corta 5 s", "sale con los últimos 5 s limpios", salida_corta=5.0),
    Variante("C2 corta 4 s", "sale con los últimos 4 s limpios", salida_corta=4.0),
    Variante("C3 n_exit 1", "1 ventana buena para salir de mirando_fuera", sp=dict(n_exit=1)),
]

_por = {v.nombre: v for v in A + B + C}
_A1, _B, _C2, _C3 = _por["A1 cabeza 2.0"], _por["B piso 1.2%"], _por["C2 corta 4 s"], _por["C3 n_exit 1"]
COMBOS = [
    _C2.mas(_C3, "C2+C3"),
    _A1.mas(_C3, "A1(2.0)+C3"),
    _A1.mas(_C2, "").mas(_C3, "A1(2.0)+C2+C3"),
    _A1.mas(_B, "").mas(_C2, "").mas(_C3, "A1(2.0)+B1.2%+C2+C3"),
    _por["A3 libro en mano"].mas(_C2, "").mas(_C3, "A3+C2+C3"),
]
