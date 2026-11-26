"""Latencia y falsas alarmas con las dos definiciones fijadas el 25 nov 2026 (decisiones_vision.md).

  L_anuncio: desde que el guion anuncia el paso.
  L_obs:     desde el inicio observable del evento:
               1. marca humana (primer Enter del observador dentro del paso; JSON `marcas`;
                  "x" + Enter anula las marcas anteriores de ese paso);
               2. si la sesión se grabó sin marcas (hasta el 23 nov): estimación por señales
                  crudas con las reglas fijas de aquí abajo ("~"). Solo diagnóstico en AJUSTE;
               3. si nada de lo anterior: el anuncio ("=" , lo más estricto).
Detección = primera ventana en DUDA o NO_LEYENDO entre el inicio y el siguiente anuncio.
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .evaluacion import MOTIVO_ESPERADO, Resultado
from .states import DETECCION
from .window import present_hit

RNF01 = {"a": 10.0, "c": 10.0, "m": 20.0, "s": 20.0}
GRACIA_S = 12.0
MAX_OBS_S = 20.0          # una marca/estimación más tardía que esto no se acepta: cuenta el anuncio
TOL_MARCA_S = 2.0         # error del observador: detectar hasta 2 s antes de la marca vale como 0 s
CAB = ("nose_drop", "head_height", "nose_ear_dx", "eye_balance")


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


@dataclass
class Paso:
    nombre: str
    et: str
    t0: float
    t1: float
    obs: float | None = None       # inicio observable (s de sesión)
    fuente: str = "="              # M marca humana, ~ estimado, = anuncio


def _racha(ts, ok, dur):
    """Inicio de la primera racha de True que dura >= `dur` s."""
    ini = None
    for t, v in zip(ts, ok):
        if not v:
            ini = None
            continue
        ini = t if ini is None else ini
        if t - ini >= dur:
            return ini
    return None


def _estimar(p: Paso, previo: Paso | None, filas) -> float | None:
    """Reglas fijas sobre señales crudas (NO son los umbrales del sistema)."""
    fs = [r for r in filas if p.t0 <= _f(r["t"]) <= p.t0 + MAX_OBS_S + 3 and r["paso_nombre"] == p.nombre]
    if not fs:
        return None
    ts = [_f(r["t"]) for r in fs]
    cara = [present_hit(r) for r in fs]

    def ref():      # cabeza en los 20 s de lectura previos al paso de mirar fuera
        base = p if p.et != "l" else previo
        return [r for r in filas if base.t0 - 20 <= _f(r["t"]) < base.t0]

    def rara():
        med, esc = {}, {}
        for k in CAB:
            v = np.array([_f(r[k]) for r in ref()])
            v = v[~np.isnan(v)]
            if len(v) >= 10:
                med[k] = np.median(v)
                esc[k] = max(1.4826 * np.median(np.abs(v - med[k])), 0.05)
        return [any(abs(_f(r[k]) - med[k]) / esc[k] > 3 for k in med) for r in fs]

    tipo = p.et if p.et != "l" else (previo.et if previo else "l")
    if p.et == "a":
        return _racha(ts, [not c for c in cara], 3.0)
    if p.et == "c":
        return next((t for t, r in zip(ts, fs) if _f(r["phone_conf"]) >= 0.10), None)
    if p.et == "m":
        return _racha(ts, rara(), 2.0)
    if p.et == "s":
        v = [t for t, r in zip(ts, fs) if _f(r["book_conf"]) >= 0.05]
        return v[-1] if v else None
    # regreso a la lectura
    if tipo == "a":
        return _racha(ts, cara, 2.0)
    if tipo == "c":
        v = [t for t, r in zip(ts, fs) if _f(r["phone_conf"]) >= 0.25]
        return v[-1] if v else None
    if tipo == "m":
        return _racha(ts, [not x for x in rara()], 2.0)
    if tipo == "s":
        return next((t for t, r in zip(ts, fs) if _f(r["book_conf"]) >= 0.05), None)
    return None


ANULA = "x"               # "x" + Enter: el observador se adelantó; borra sus marcas previas de ese paso
NOTA = "#"                # "# texto" + Enter: nota (p. ej. "# no se levantó"), no es marca


def _marcas_validas(marcas: list[dict], t0: float, t1: float) -> list[float]:
    """Horas de las marcas del paso [t0, t1] en orden, ya sin las anuladas con 'x'."""
    out: list[float] = []
    for x in sorted(marcas, key=lambda x: x["t"]):
        if not t0 <= x["t"] <= t1:
            continue
        texto = (x.get("texto") or "").strip().lower()
        if texto.startswith(NOTA):
            continue
        if texto == ANULA:
            out = []
        else:
            out.append(x["t"])
    return [t for t in out if t <= t0 + MAX_OBS_S]


def pasos_de(path: Path) -> list[Paso]:
    path = Path(path)
    with open(path) as fh:
        filas = [r for r in csv.DictReader(fh) if r["etiqueta"] != "x"]
    ps: list[Paso] = []
    for r in filas:
        t = _f(r["t"])
        if not ps or ps[-1].nombre != r["paso_nombre"]:
            ps.append(Paso(r["paso_nombre"], r["etiqueta_guion"], t, t))
        ps[-1].t1 = t
    js = path.with_suffix(".json")
    meta = json.loads(js.read_text()) if js.exists() else {}
    marcas = meta.get("marcas")               # None = sesión de antes de las marcas
    for i, p in enumerate(ps):
        previo = ps[i - 1] if i else None
        if p.et == "l" and (previo is None or previo.et == "l"):
            continue                          # lectura que no viene de una distracción
        if marcas is not None:                # grabada con marcas: nunca se estima, aunque falte una
            m = _marcas_validas(marcas, p.t0, p.t1)
            obs, f = (m[0], "M") if m else (None, "=")
        else:
            obs, f = _estimar(p, previo, filas), "~"
        if obs is not None and obs - p.t0 <= MAX_OBS_S:
            p.obs, p.fuente = obs, f
        else:
            p.obs, p.fuente = p.t0, "="
    return ps


def medir(res: Resultado, ps: list[Paso]) -> dict:
    """Latencias por evento y falsas alarmas (anuncio y observable) de un replay."""
    post = [f for f in res.filas if f["estado"] != "CALIBRANDO"]
    det = lambda f: f["estado"] in DETECCION                                           # noqa: E731
    eventos = {}
    for i, p in enumerate(ps):
        if p.et == "l" or p.t0 < res.t_calib:
            continue
        fin = ps[i + 1].t0 if i + 1 < len(ps) else p.t1 + 1e-6

        def lat(t_ini, tol):
            antes = next((f for f in reversed(post) if f["t"] < t_ini - tol), None)
            if antes is not None and det(antes):
                return "ya", antes["motivo"]
            h = next((f for f in post if t_ini - tol <= f["t"] < fin and det(f)), None)
            return (None, None) if h is None else (round(max(0.0, h["t"] - t_ini), 1), h["motivo"])
        la, ma = lat(p.t0, 0.0)
        lo, mo = lat(p.obs, TOL_MARCA_S if p.fuente != "=" else 0.0)
        lim = RNF01[p.et]
        eventos[p.nombre] = dict(et=p.et, anuncio=la, obs=lo, motivo=ma if la not in (None, "ya") else mo,
                                 motivo_ok=ma == MOTIVO_ESPERADO[p.et], retraso=round(p.obs - p.t0, 1), fuente=p.fuente,
                                 ok_anuncio=isinstance(la, float) and la < lim,
                                 ok_obs=isinstance(lo, float) and lo < lim)

    def falsas(observable: bool):
        tramos = []                           # distracción + gracia: no es lectura
        for i, p in enumerate(ps):
            if p.et == "l":
                continue
            sig = ps[i + 1] if i + 1 < len(ps) else None
            fin = p.t1 if sig is None else (sig.obs if observable and sig.obs is not None else p.t1)
            tramos.append((p.t0, fin + GRACIA_S))
        n, n_l, n_d, contado, donde = 0, 0, 0, False, []
        for f in post:
            d = det(f)
            contado = contado and d
            if f["etiqueta"] == "l" and not any(a <= f["t"] <= b for a, b in tramos):
                n_l += 1
                n_d += d
                if d and not contado:
                    n, contado = n + 1, True
                    donde.append(f"{f['t']:.0f} s {f['paso']} {f['motivo']}")
        return n, n_l * 2.0 / 60, 100 * n_d / n_l if n_l else 0.0, donde
    fa, mina, pa, da = falsas(False)
    fo, mino, po, do = falsas(True)
    return dict(eventos=eventos, fa_anuncio=fa, min_anuncio=mina, pct_anuncio=pa, donde_anuncio=da,
                fa_obs=fo, min_obs=mino, pct_obs=po, donde_obs=do)
