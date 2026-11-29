#!/usr/bin/env python3
"""V9: tabla final contra los RNF (contexto §7.8), con la definición de latencia del 25 nov 2026.

    python scripts/evaluate.py                                   # ensayo con las sesiones de AJUSTE
    python scripts/evaluate.py data/exp02/20261123_P03_robot.csv # ensayo con algunas de ajuste
    python scripts/evaluate.py --abrir-prueba data/exp02/20261130_P06_robot2fps.csv \\
                                              data/exp02/20261130_P07_robot2fps.csv --md data/exp02/V9_final.md

Con --abrir-prueba: solo sesiones de PRUEBA, código en commit sin cambios, valores por defecto
(no acepta umbrales por línea de comandos) y queda registro en data/exp02/aperturas_prueba.log.

Reporta, por sesión y en total:
  RNF-01  latencia por evento, L_obs (decide) y L_anuncio, contra < 10 s (celular, ausente) y < 20 s
          (mirando_fuera, sin_libro); "no" = no se detectó, "ya" = venía en alarma (no cumple).
  RNF-02  falsas alarmas cada 10 min de lectura, FA_obs (decide) y FA_anuncio, contra < 1.
  Sistema herramienta, fps real, cámara (distancia/altura/ángulo), ms de cómputo por cuadro (pose, detector;
          p50/p95) y edad del cuadro si existe; más la nota fija de condiciones ajuste vs. prueba.
  Estados mascota_vivo: los PUBLICADOS en vivo (columna `estado` del CSV); el replay es solo comprobación
          (% de ventanas iguales). record_exp02 no corre la tubería en vivo: replay (decidido el 28 nov 2026).
  Extra   matriz por ventana: etiqueta del guion (lectura / distracción) contra estado publicado.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mascota_vision import latencia as L  # noqa: E402
from mascota_vision import split  # noqa: E402
from mascota_vision.evaluacion import coincidencia, publicado, replay  # noqa: E402
from mascota_vision.exp02 import git_info  # noqa: E402
from mascota_vision.states import DETECCION  # noqa: E402

EVENTOS = [("celular", "c"), ("mirando_fuera", "m"), ("ausente", "a"), ("sin_libro", "s")]
RNF02 = 1.0
CONDICIONES = ("**Condiciones (fijas, 27 nov 2026):** el ajuste del robot (P03, P04 y P05) se grabó con `record_exp02` a "
               "~1.35 fps (2 vistas del detector en serie, sin marcas: L_obs estimado); P05 a 55 cm y las demás a 50 cm. "
               "La prueba (P06 y P07) va con `mascota_vivo --guion exp02` a 2 fps (detector en un hilo, vistas alternadas, "
               "marcas del observador), con montaje fijo: 50 cm (cinta), 15 cm de altura, 45°. Las sesiones de webcam "
               "(P01–P04) se grabaron con `record_exp02` a 2.0 fps. La herramienta, los fps y la cámara de cada sesión salen "
               "de su JSON, en la tabla de abajo.")


def _celda(x) -> str:
    return "no" if x is None else x if isinstance(x, str) else f"{x:.1f}"


def _pct(xs, q):
    xs = [x for x in xs if x == x]
    return float(np.percentile(xs, q)) if xs else float("nan")


def sistema(path: Path) -> dict:
    meta = json.loads(path.with_suffix(".json").read_text()) if path.with_suffix(".json").exists() else {}
    with open(path) as fh:
        filas = list(csv.DictReader(fh))
    col = lambda k: [float(r[k]) for r in filas if r.get(k) not in (None, "")]  # noqa: E731
    pose, det = col("pose_ms"), col("det_ms")
    edad = (meta.get("ms") or {}).get("edad_cuadro") or {}
    cam = meta.get("camara") or {}
    return dict(fps=meta.get("fps_real"), herramienta="mascota_vivo" if "marcas" in meta else "record_exp02",
                cam=f"{cam.get('distancia_cm', '?'):g} / {cam.get('altura_cm', '?'):g} / {cam.get('angulo_deg', '?'):g}"
                if all(isinstance(cam.get(k), (int, float)) for k in ("distancia_cm", "altura_cm", "angulo_deg")) else "?",
                marcas=len(meta.get("marcas") or []), pose50=_pct(pose, 50), pose95=_pct(pose, 95),
                det50=_pct(det, 50), det95=_pct(det, 95), edad95=edad.get("p95"),
                repetidos=meta.get("cuadros_repetidos_saltados"))


def calibracion_en_vivo(path: Path) -> dict:
    """Sesión de mascota_vivo: replay con la misma calibración que corrió en vivo (calib_s y el mínimo de
    cuadros = calib_s × fps × 0.5, como en mascota_vivo.py). record_exp02 no corre la tubería en vivo."""
    js = path.with_suffix(".json")
    meta = json.loads(js.read_text()) if js.exists() else {}
    if "marcas" not in meta:
        return {}
    calib = float((meta.get("umbrales") or {}).get("calib_s", 90.0))
    return {"calib_s": calib, "min_calib_frames": int(calib * float(meta.get("fps_objetivo", 2.0)) * 0.5)}


def estados(p: Path, abrir: bool):
    """(resultado que se mide, fuente, (iguales, total) del replay contra lo publicado o None)."""
    pub = publicado(p, candado=not abrir)
    try:
        rep = replay(p, candado=not abrir, **calibracion_en_vivo(p))
    except ValueError:                        # la calibración no terminó en el replay
        if pub is None:
            raise
        rep = None
    if pub is None:
        return rep, "replay", None
    return pub, "vivo", (coincidencia(pub, rep) if rep else (0, len(pub.filas)))


def matriz(res) -> dict:
    """Ventanas tras calibrar: (lectura|distracción) × (LEYENDO|DUDA|NO_LEYENDO)."""
    m = {(g, e): 0 for g in ("lectura", "distracción") for e in ("LEYENDO", "DUDA", "NO_LEYENDO")}
    for f in res.filas:
        if f["estado"] == "CALIBRANDO" or f["etiqueta"] in ("x", ""):
            continue
        m[("lectura" if f["etiqueta"] == "l" else "distracción", f["estado"])] += 1
    return m


def evaluar(rutas, abrir: bool) -> str:
    out = [f"## V9 — evaluación contra RNF ({'PRUEBA' if abrir else 'ensayo con AJUSTE'}), "
           f"{datetime.now():%d/%m/%Y %H:%M}", ""]
    g = git_info(ROOT)
    out.append(f"Código: {g.get('hash')}{' (con cambios sin commit)' if g.get('dirty') else ''}. "
               "Definición de latencia y falsa alarma: decisiones_vision.md, 25 nov 2026 (L_obs y FA_obs deciden).")
    out.append("Estados: en las sesiones de `mascota_vivo` se miden los **publicados en vivo** (lo que hizo el sistema); "
               "el replay del CSV es solo comprobación (columna «Replay = vivo»). En las de `record_exp02` no hubo "
               "tubería en vivo y se mide el replay (decidido el 28 nov 2026).\n")
    por_ses, tot = [], {e: [] for e, _ in EVENTOS}
    fa = {"obs": [0, 0.0], "anuncio": [0, 0.0]}
    mat_tot: dict = {}
    for p in rutas:
        res, fuente, coinc = estados(p, abrir)
        ps = L.pasos_de(p)
        m = L.medir(res, ps)
        por_ses.append((p, m, dict(sistema(p), fuente=fuente, coinc=coinc), {x.nombre: x for x in ps}))
        for e, _ in EVENTOS:
            if e in m["eventos"]:
                tot[e].append(m["eventos"][e])
        for k in fa:
            fa[k][0] += m[f"fa_{k}"]
            fa[k][1] += m[f"min_{k}"]
        for k, v in matriz(res).items():
            mat_tot[k] = mat_tot.get(k, 0) + v

    out.append("### RNF-01: latencia por evento (s), **observable** / anuncio\n")
    out.append("«no» = no detectó antes del paso siguiente; «ya» = venía en alarma (no cumple); `*` = otro motivo; "
               "fuente del inicio observable: M = marca del observador, ~ = estimado (solo ajuste), = = anuncio.\n")
    out.append("| Evento | Límite | " + " | ".join(p.stem for p, *_ in por_ses) + " | Cumplen (obs) | Cumplen (anuncio) |")
    out.append("|---|---|" + "---|" * (len(por_ses) + 2))
    n_ok_o = n_ok_a = n_ev = 0
    for e, et in EVENTOS:
        celdas = []
        for p, m, _, pasos in por_ses:
            d = m["eventos"].get(e)
            if d is None:
                celdas.append("—")
                continue
            f = pasos[e].fuente
            celdas.append(f"{'✔' if d['ok_obs'] else '✗'} {_celda(d['obs'])} / {_celda(d['anuncio'])}"
                          + ("" if d["motivo_ok"] or d["anuncio"] in (None, "ya") else "*") + f" ({f})")
        ok_o, ok_a = sum(d["ok_obs"] for d in tot[e]), sum(d["ok_anuncio"] for d in tot[e])
        n_ok_o, n_ok_a, n_ev = n_ok_o + ok_o, n_ok_a + ok_a, n_ev + len(tot[e])
        out.append(f"| {e} | < {L.RNF01[et]:.0f} s | " + " | ".join(celdas) + f" | {ok_o}/{len(tot[e])} | {ok_a}/{len(tot[e])} |")
    out.append(f"\n**RNF-01: {n_ok_o}/{n_ev} eventos cumplen con L_obs** ({n_ok_a}/{n_ev} con L_anuncio).\n")

    out.append("### RNF-02: falsas alarmas cada 10 min de lectura real (límite < 1)\n")
    out.append("| Sesión | FA_obs (n / min) | FA_anuncio (n / min) | Dónde (obs) |\n|---|---|---|---|")
    for p, m, *_ in por_ses:
        r = lambda k: f"{m[f'fa_{k}'] / (m[f'min_{k}'] / 10) if m[f'min_{k}'] else float('nan'):.2f} ({m[f'fa_{k}']} / {m[f'min_{k}']:.1f})"  # noqa: E731
        out.append(f"| {p.stem} | {r('obs')} | {r('anuncio')} | {'; '.join(m['donde_obs']) or '—'} |")
    tasa = {k: (n / (mi / 10) if mi else float("nan")) for k, (n, mi) in fa.items()}
    out.append(f"| **Total** | **{tasa['obs']:.2f}** ({fa['obs'][0]} / {fa['obs'][1]:.1f}) | {tasa['anuncio']:.2f} "
               f"({fa['anuncio'][0]} / {fa['anuncio'][1]:.1f}) | |")
    out.append(f"\n**RNF-02: {'cumple' if tasa['obs'] < RNF02 else 'NO cumple'}** con FA_obs = {tasa['obs']:.2f} "
               f"(FA_anuncio = {tasa['anuncio']:.2f}).\n")

    out.append("### Sistema (por sesión)\n")
    out.append(CONDICIONES + "\n")
    out.append("| Sesión | Herramienta | Marcas | fps real | Cámara: distancia / altura (cm) / ángulo (°) | pose ms p50/p95 "
               "| detector ms p50/p95 | edad del cuadro p95 | Repetidos sin procesar | Estados | Replay = vivo |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for p, _, s, _ in por_ses:
        out.append(f"| {p.stem} | {s['herramienta']} | {s['marcas']} | {s['fps']} | {s['cam']} | {s['pose50']:.0f} / {s['pose95']:.0f} | "
                   f"{s['det50']:.0f} / {s['det95']:.0f} | {s['edad95'] if s['edad95'] is not None else '—'} | "
                   f"{s['repetidos'] if s['repetidos'] is not None else '—'} | {s['fuente']} | "
                   + (f"{s['coinc'][0]}/{s['coinc'][1]} ({100 * s['coinc'][0] / max(1, s['coinc'][1]):.0f} %)"
                      if s["coinc"] else "—") + " |")

    out.append("\n### Ventanas por etiqueta y estado (tras calibrar, todas las sesiones)\n")
    out.append("| Guion \\ estado | LEYENDO | DUDA | NO_LEYENDO |\n|---|---|---|---|")
    for gr in ("lectura", "distracción"):
        fila = [mat_tot.get((gr, e), 0) for e in ("LEYENDO", "DUDA", "NO_LEYENDO")]
        n = sum(fila) or 1
        out.append(f"| {gr} | " + " | ".join(f"{x} ({100 * x / n:.0f} %)" for x in fila) + " |")
    out.append("\nLas ventanas de distracción incluyen el retraso de la persona y de la ventana de 10 s; "
               "la matriz es descriptiva, los RNF se juzgan con las dos tablas de arriba.")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="*", type=Path)
    ap.add_argument("--abrir-prueba", action="store_true", help="medir P06–P07 (una vez, código en commit)")
    ap.add_argument("--md", type=Path)
    a = ap.parse_args()
    if a.abrir_prueba:
        if not a.csv:
            sys.exit("--abrir-prueba necesita las sesiones de prueba explícitas")
        split.abrir_prueba(a.csv, "evaluate_V9", git_info(ROOT), por_defecto=True)
        rutas = a.csv
    else:
        rutas = a.csv or split.sesiones_ajuste()
        split.exigir_ajuste(rutas)
    txt = evaluar(rutas, a.abrir_prueba)
    print(txt)
    if a.md:
        a.md.write_text(txt + "\n", encoding="utf-8")
        print(f"\n[V9] {a.md}", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except split.CandadoError as e:
        sys.exit(f"[candado] {e}")
