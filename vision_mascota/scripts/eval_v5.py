#!/usr/bin/env python3
"""V5: pasa CSV del experimento 02 por WindowAggregator y resume, por paso del guion,
las fracciones por ventana (presencia, celular, libro) y cuántas ventanas dispararían
las reglas duras de la máquina de estados (AUSENTE y celular).

    python scripts/eval_v5.py data/exp02/20261109_P01_guion.csv data/exp02/20261109_P02_guion.csv

Se descartan las ventanas que terminan en los primeros --descartar-s segundos de cada
paso (latencia humana al seguir el guion) y las que tocan cuadros `x` (pausa).
Candado del split (data/exp02/split.json): solo acepta sesiones de AJUSTE. Las de PRUEBA
se miden con --abrir-prueba, con el código en commit; queda registro.
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mascota_vision import split  # noqa: E402
from mascota_vision.exp02 import GUION, git_info, hits_from_row  # noqa: E402
from mascota_vision.states import StateParams  # noqa: E402
from mascota_vision.window import WindowAggregator, WindowParams  # noqa: E402


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def evaluar(path: Path, wp: WindowParams, sp: StateParams, descartar_s: float, window_s: float):
    agg = WindowAggregator(window_s=window_s, hop_s=2.0, params=wp)
    por_paso = defaultdict(list)
    ventana_x: list[float] = []                       # tiempos de cuadros 'x' recientes
    with open(path) as fh:
        for r in csv.DictReader(fh):
            t = _f(r["t"])
            feats = {k: _f(v) for k, v in r.items() if k not in ("paso_nombre", "etiqueta", "etiqueta_guion")}
            ph, bk = hits_from_row(r, wp)
            if r["etiqueta"] == "x":
                ventana_x.append(t)
            w = agg.push(t, feats, ph, bk)
            if w is None or _f(r["t_paso"]) < max(descartar_s, window_s):
                continue                              # la ventana aún mezcla el paso anterior
            if any(t - window_s <= tx <= t for tx in ventana_x):
                continue
            por_paso[r["paso_nombre"]].append(w)
    filas = []
    for p in GUION:
        ws = por_paso.get(p.nombre, [])
        if not ws:
            filas.append((p.nombre, p.etiqueta, 0, *[float("nan")] * 6))
            continue
        n = len(ws)
        mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
        filas.append((p.nombre, p.etiqueta, n,
                      mean([w.extra["present_raw_frac"] for w in ws]),
                      mean([w.present_frac for w in ws]),
                      sum(w.present_frac < sp.absent_enter for w in ws) / n,
                      mean([w.phone_frac for w in ws]),
                      sum(w.phone_frac >= sp.phone_enter for w in ws) / n,
                      mean([w.book_frac for w in ws])))
    return filas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="+", type=Path)
    ap.add_argument("--descartar-s", type=float, default=3.0)
    ap.add_argument("--window-s", type=float, default=10.0)
    ap.add_argument("--min-face-pts", type=int, default=WindowParams.min_face_pts)
    ap.add_argument("--phone-conf", type=float, default=WindowParams.phone_conf)
    ap.add_argument("--phone-max-area", type=float, default=WindowParams.phone_max_area)
    ap.add_argument("--phone-min-area", type=float, default=WindowParams.phone_min_area)
    ap.add_argument("--book-conf", type=float, default=WindowParams.book_conf)
    ap.add_argument("--abrir-prueba", action="store_true",
                    help="medir sesiones de PRUEBA (exige código en commit; queda registrado)")
    a = ap.parse_args()
    wp = WindowParams(a.min_face_pts, a.phone_conf, a.phone_max_area, a.book_conf, a.phone_min_area)
    if a.abrir_prueba:
        split.abrir_prueba(a.csv, "eval_v5", git_info(ROOT), por_defecto=wp == WindowParams())
    else:
        split.exigir_ajuste(a.csv)
    sp = StateParams()
    print(f"Parámetros: {wp}; AUSENTE si presencia < {sp.absent_enter}; celular si phone_frac >= {sp.phone_enter}\n")
    for path in a.csv:
        print(f"### {path.name}\n")
        print("| Paso | Etiq. | Ventanas | Pres. cruda | Pres. con cara | % vent. AUSENTE "
              "| phone_frac | % vent. celular | book_frac |")
        print("|---|---|---|---|---|---|---|---|---|")
        for nom, et, n, pr, pc, aus, ph, cel, bk in evaluar(path, wp, sp, a.descartar_s, a.window_s):
            if not n:
                print(f"| {nom} | {et} | 0 | | | | | | |")
                continue
            print(f"| {nom} | {et} | {n} | {pr:.2f} | {pc:.2f} | {aus:.0%} | {ph:.2f} | {cel:.0%} | {bk:.2f} |")
        print()


if __name__ == "__main__":
    try:
        main()
    except split.CandadoError as e:
        sys.exit(f"[candado] {e}")
