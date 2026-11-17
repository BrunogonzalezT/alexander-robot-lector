"""Guion de la prueba en vivo (`mascota_vivo.py --guion`): pasos, anuncios y tabla final.

El script anuncia cada paso en la terminal, guarda en el CSV el paso que se está haciendo
y al final resume, por paso, qué estados publicó la visión y cuánto tardó en reaccionar.
Sin red ni cámara: se prueba solo (tests/test_guion.py).
"""
from __future__ import annotations

from dataclasses import dataclass

from .states import DUDA, LEYENDO, NO_LEYENDO


@dataclass(frozen=True)
class Paso:
    nombre: str          # lo que se anuncia
    segundos: float
    esperado: tuple      # claves (estado, motivo) que cuentan como "reaccionó bien"
    corto: str           # para el CSV y la tabla


LEER = ((LEYENDO, None),)
PASOS = (
    Paso("LEE (calibración: lee normal, sin celular)", 100, LEER, "leer_calib"),
    Paso("LEE", 60, LEER, "leer"),
    Paso("MIRA A UN LADO (gira la cabeza, no veas el libro)", 50,
         ((DUDA, "mirando_fuera"), (NO_LEYENDO, "mirando_fuera")), "mirar_lado"),
    Paso("LEE", 40, LEER, "leer"),
    Paso("CELULAR EN LA MANO, que se vea", 30, ((NO_LEYENDO, "celular"),), "celular"),
    Paso("LEE (guarda el celular)", 30, LEER, "leer"),
    Paso("SAL DEL CUADRO (levántate y aléjate)", 30, ((NO_LEYENDO, "ausente"),), "salir"),
    Paso("REGRESA Y LEE", 40, LEER, "leer"),
)


def total(pasos=PASOS) -> float:
    return sum(p.segundos for p in pasos)


def inicios(pasos=PASOS) -> list[float]:
    out, t = [], 0.0
    for p in pasos:
        out.append(t)
        t += p.segundos
    return out


def paso_en(t: float, pasos=PASOS) -> int | None:
    """Índice del paso en el segundo `t` de la sesión; None antes de 0 o al terminar."""
    if t < 0:
        return None
    for i, (t0, p) in enumerate(zip(inicios(pasos), pasos)):
        if t < t0 + p.segundos:
            return i
    return None


class Anunciador:
    """Imprime el paso al empezar y un aviso `aviso_s` antes del siguiente."""

    def __init__(self, pasos=PASOS, aviso_s: float = 5.0, imprimir=print):
        self.pasos, self.aviso_s, self.imprimir = pasos, aviso_s, imprimir
        self.t0s = inicios(pasos)
        self._anunciado, self._avisado = -1, -1

    def reiniciar(self):
        self._anunciado, self._avisado = -1, -1

    def __call__(self, t: float) -> int | None:
        i = paso_en(t, self.pasos)
        if i is not None and i > self._anunciado:
            p = self.pasos[i]
            self.imprimir(f"\n\a===== PASO {i + 1}/{len(self.pasos)} [{t:5.0f} s]: {p.nombre} "
                          f"durante {p.segundos:.0f} s =====")
            self._anunciado = i
        siguiente = (i + 1) if i is not None else None
        if (siguiente is not None and siguiente < len(self.pasos) and siguiente > self._avisado
                and t >= self.t0s[siguiente] - self.aviso_s):
            self.imprimir(f"      (en {self.t0s[siguiente] - t:.0f} s: {self.pasos[siguiente].nombre})")
            self._avisado = siguiente
        if i is None and t >= total(self.pasos) and self._anunciado < len(self.pasos):
            self.imprimir(f"\n\a===== FIN DEL GUION [{t:5.0f} s] =====")
            self._anunciado = len(self.pasos)
        return i


def _fmt(clave) -> str:
    estado, motivo = clave
    return f"{estado}/{motivo}" if motivo else estado


def resumen(registros, pasos=PASOS) -> list[dict]:
    """registros: [(t, estado, motivo)] en orden, uno por mensaje publicado.

    Por paso: secuencia de estados publicados, segundos hasta la primera transición
    (contra el estado vigente al empezar el paso) y segundos hasta el estado esperado.
    """
    filas = []
    for i, (t0, p) in enumerate(zip(inicios(pasos), pasos)):
        t1 = t0 + p.segundos
        previos = [(e, m) for t, e, m in registros if t < t0]
        dentro = [(t, (e, m)) for t, e, m in registros if t0 <= t < t1]
        vigente = previos[-1] if previos else (dentro[0][1] if dentro else None)
        secuencia, primera, llega = [], None, None
        for t, clave in dentro:
            if not secuencia or secuencia[-1][0] != clave:
                secuencia.append([clave, 0])
            secuencia[-1][1] += 1
            if primera is None and clave != vigente:
                primera = t - t0
            if llega is None and clave in p.esperado:
                llega = t - t0
        filas.append({
            "paso": i + 1, "nombre": p.corto, "inicio": t0, "segundos": p.segundos,
            "esperado": " o ".join(_fmt(c) for c in p.esperado),
            "publicado": " → ".join(f"{_fmt(c)}×{n}" for c, n in secuencia) or "(nada)",
            "primera_transicion": primera, "llega_esperado": llega,
            "ok": llega is not None,
        })
    return filas


def tabla(filas) -> str:
    def s(v):
        return "-" if v is None else f"{v:.0f}"
    lineas = [f"{'#':>2} {'paso':11s} {'ini':>4} {'dur':>4} {'1ª trans':>8} {'esperado':>8} ok  publicado (estado×mensajes)"]
    for f in filas:
        lineas.append(f"{f['paso']:>2} {f['nombre']:11s} {f['inicio']:4.0f} {f['segundos']:4.0f} "
                      f"{s(f['primera_transicion']):>8} {s(f['llega_esperado']):>8} "
                      f"{'sí' if f['ok'] else 'NO':3s} {f['publicado']}")
        lineas.append(f"{'':34s} esperado: {f['esperado']}")
    return "\n".join(lineas)

