"""Replay de sesiones del experimento 02 por la tubería y métricas contra las etiquetas (V6).

  * línea de tiempo de estados;
  * latencia por evento: desde que empieza un paso de distracción (c, m, a, s) hasta la
    primera ventana en DUDA o NO_LEYENDO (§4: eso es "detección"). Si la tubería ya venía
    en detección (una falsa alarma previa), el evento se marca `ya_en_deteccion` y no
    tiene latencia: no se le da crédito;
  * falsas alarmas: episodios de DUDA/NO_LEYENDO durante lectura (`l`). Cuentan los que
    EMPIEZAN en lectura ("nueva") y los que vienen de un paso de distracción y siguen
    después de la gracia ("arrastrada": la tubería no se recuperó a tiempo). La gracia
    existe porque la ventana de 10 s aún contiene el paso anterior;
  * `pct_lectura_det`: % de ventanas de lectura (sin la gracia) en DUDA/NO_LEYENDO.

Los cuadros `x` (pausa del guion) se tratan como una pausa real de la tubería, así el
replay ejercita el mismo mecanismo que usará el tópico de control.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from . import split
from .exp02 import ETIQUETAS, hits_from_row
from .pipeline import AttentionPipeline
from .states import CALIBRANDO, DETECCION, LEYENDO, StateParams
from .window import WindowParams

MOTIVO_ESPERADO = {"c": "celular", "m": "mirando_fuera", "a": "ausente", "s": "sin_libro"}


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


@dataclass
class Evento:
    paso: str
    etiqueta: str
    t0: float                 # inicio del paso (s de sesión)
    dur: float
    latencia: float | None    # s hasta la primera detección; None = no se detectó
    estado: str | None
    motivo: str | None
    motivo_ok: bool
    ya_en_deteccion: bool = False     # venía en DUDA/NO_LEYENDO desde antes del paso


@dataclass
class Resultado:
    sesion: str
    thr: float
    rasgos: list[str]
    t_calib: float
    filas: list[dict] = field(default_factory=list)       # una por ventana
    eventos: list[Evento] = field(default_factory=list)
    falsas: list[dict] = field(default_factory=list)
    min_lectura: float = 0.0
    pct_lectura_det: float = 0.0     # % de ventanas de lectura en DUDA/NO_LEYENDO (sin la gracia)

    @property
    def falsas_por_10min(self) -> float:
        return len(self.falsas) / (self.min_lectura / 10) if self.min_lectura else float("nan")

    def cambios(self) -> list[dict]:
        out, prev = [], None
        for r in self.filas:
            k = (r["estado"], r["motivo"])
            if k != prev:
                out.append(r)
                prev = k
        return out


def replay(path, sp: StateParams | None = None, wp: WindowParams | None = None,
           calib_s: float = 90.0, gracia_s: float = 12.0, candado: bool = True,
           fabrica=None, hits=None, min_calib_frames: int | None = None) -> Resultado:
    """`candado=False` solo para datos sintéticos o cuando el script ya llamó a
    `split.abrir_prueba`. `fabrica` (-> tubería) y `hits` (fila -> (celular, libro)) son para
    probar variantes (`propuestas.py`); por defecto es el sistema tal cual. `min_calib_frames`: el que usó
    la grabación en vivo (mascota_vivo: calib_s × fps × 0.5); None = el de AttentionPipeline (100)."""
    if candado:
        split.exigir_ajuste([path])
    wp = wp or WindowParams()
    extra = {} if min_calib_frames is None else {"min_calib_frames": min_calib_frames}
    pipe = fabrica() if fabrica else AttentionPipeline(calib_s=calib_s, params=sp, window_params=wp, **extra)
    filas, pasos = [], []                     # pasos: [nombre, etiqueta_guion, t0, t1]
    with open(path) as fh:
        for r in csv.DictReader(fh):
            t = _f(r["t"])
            if r["etiqueta"] == "x":
                pipe.pausar(t)
                continue
            if pipe.en_pausa:
                pipe.reanudar(t, settle_s=0.0)
            if not pasos or pasos[-1][0] != r["paso_nombre"]:
                pasos.append([r["paso_nombre"], r["etiqueta_guion"], t, t])
            pasos[-1][3] = t
            ph, bk = hits(r) if hits else hits_from_row(r, wp)
            e = pipe.push(t, {k: _f(v) for k, v in r.items()
                              if k not in ("paso_nombre", "etiqueta", "etiqueta_guion", "book_vista",
                                           "phone_vista")}, ph, bk)
            if e is not None:
                filas.append(dict(t=e.t, paso=r["paso_nombre"], etiqueta=r["etiqueta"], estado=e.estado,
                                  motivo=e.motivo, d=e.d, thr=e.thr, presencia=e.presencia,
                                  libro=e.libro, celular=e.celular, detalle=e.detalle))
    b = pipe.baseline
    if b is None:
        raise ValueError(f"{path}: la calibración no terminó")
    post = [f for f in filas if f["estado"] != CALIBRANDO]
    res = Resultado(Path(path).stem, b.thr, list(b.names), post[0]["t"] if post else float("nan"), filas)

    # Latencia por evento
    for nombre, et, t0, t1 in pasos:
        if et == "l" or t0 < res.t_calib:
            continue
        antes = next((f for f in reversed(post) if f["t"] < t0), None)
        if antes is not None and antes["estado"] in DETECCION:
            res.eventos.append(Evento(nombre, et, t0, t1 - t0, None, antes["estado"], antes["motivo"],
                                      False, ya_en_deteccion=True))
            continue
        det = next((f for f in post if t0 <= f["t"] <= t1 and f["estado"] in DETECCION), None)
        res.eventos.append(Evento(nombre, et, t0, t1 - t0,
                                  None if det is None else round(det["t"] - t0, 1),
                                  det and det["estado"], det and det["motivo"],
                                  bool(det) and det["motivo"] == MOTIVO_ESPERADO[et]))

    # Falsas alarmas: un episodio de detección cuenta una vez si toca lectura fuera de la gracia
    fin_distr = [t1 for _, et, _, t1 in pasos if et != "l"]
    prev_det = contado = False
    n_lect = n_lect_det = 0
    for f in post:
        es_det = f["estado"] in DETECCION
        if not es_det:
            contado = False
        lectura = f["etiqueta"] == "l"
        en_gracia = any(0 <= f["t"] - t1 <= gracia_s for t1 in fin_distr)
        if lectura and not en_gracia:
            n_lect += 1
            n_lect_det += es_det
            if es_det and not contado:
                res.falsas.append(dict(f, tipo="nueva" if not prev_det else "arrastrada"))
                contado = True
        prev_det = es_det
    res.min_lectura = n_lect * pipe.agg.hop_s / 60
    res.pct_lectura_det = 100 * n_lect_det / n_lect if n_lect else 0.0
    return res


def publicado(path, candado: bool = True) -> Resultado | None:
    """Estados que el sistema PUBLICÓ en vivo (mascota_vivo --guion exp02: columnas `estado`/`motivo` en las
    filas que cierran ventana). None si la sesión no los tiene (record_exp02 no corre la tubería en vivo).
    Solo llena `filas` y `t_calib`, que es lo que usa `latencia.medir` (decidido el 28 nov 2026)."""
    if candado:
        split.exigir_ajuste([path])
    with open(path) as fh:
        rd = csv.DictReader(fh)
        if "estado" not in (rd.fieldnames or []):
            return None
        filas = [dict(t=_f(r["t"]), paso=r["paso_nombre"], etiqueta=r["etiqueta"], estado=r["estado"],
                      motivo=r["motivo"] or None, d=_f(r["d"]), thr=_f(r["thr"]))
                 for r in rd if r["estado"]]
    if not filas:
        return None
    post = [f for f in filas if f["estado"] != CALIBRANDO]
    return Resultado(Path(path).stem, post[-1]["thr"] if post else float("nan"), [],
                     post[0]["t"] if post else float("nan"), filas)


def coincidencia(a: Resultado, b: Resultado) -> tuple[int, int]:
    """(ventanas con el mismo estado y motivo, ventanas en total), emparejadas por t al 0.1 s."""
    ka = {round(f["t"], 1): (f["estado"], f["motivo"]) for f in a.filas}
    kb = {round(f["t"], 1): (f["estado"], f["motivo"]) for f in b.filas}
    return sum(ka[t] == kb.get(t) for t in ka), len(ka.keys() | kb.keys())


def tabla_estados(res: Resultado) -> dict[str, dict[str, float]]:
    """% de ventanas de cada paso en cada estado (clave 'ESTADO' o 'NO_LEYENDO/motivo')."""
    out: dict[str, dict[str, float]] = {}
    for f in res.filas:
        k = f["estado"] if f["estado"] in (CALIBRANDO, LEYENDO) else f"{f['estado']}/{f['motivo']}"
        out.setdefault(f["paso"], {}).setdefault(k, 0)
        out[f["paso"]][k] += 1
    for d in out.values():
        n = sum(d.values())
        for k in d:
            d[k] = round(100 * d[k] / n)
    return out


__all__ = ["replay", "tabla_estados", "Resultado", "Evento", "ETIQUETAS"]
