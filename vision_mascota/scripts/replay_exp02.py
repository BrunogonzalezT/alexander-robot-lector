#!/usr/bin/env python3
"""V6: pasa sesiones del experimento 02 por la tubería completa (calibración, Mahalanobis,
máquina de estados de lectura) y reporta en Markdown la línea de tiempo, la latencia por
evento y las falsas alarmas.

    python scripts/replay_exp02.py                 # todas las sesiones de ajuste del split
    python scripts/replay_exp02.py data/exp02/20261111_P03_guion.csv --linea
    python scripts/replay_exp02.py --abrir-prueba data/exp02/2026XXXX_P05_guion.csv

Candado del split: sin --abrir-prueba solo acepta sesiones de AJUSTE.
"""
from __future__ import annotations

import argparse
import statistics
import sys
from dataclasses import fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mascota_vision import split  # noqa: E402
from mascota_vision.evaluacion import replay, tabla_estados  # noqa: E402
from mascota_vision.exp02 import git_info  # noqa: E402
from mascota_vision.states import StateParams  # noqa: E402

RNF01 = {"a": 10.0, "c": 10.0, "m": 20.0, "s": 20.0}     # s máximos de detección por etiqueta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="*", type=Path)
    ap.add_argument("--abrir-prueba", action="store_true")
    ap.add_argument("--linea", action="store_true", help="imprime la línea de tiempo de cada sesión")
    ap.add_argument("--calib", type=float, default=90.0)
    for f in fields(StateParams):                 # cada parámetro de la máquina es una opción
        if f.type == "bool":
            ap.add_argument(f"--{f.name.replace('_', '-')}", action="store_true")
        else:
            ap.add_argument(f"--{f.name.replace('_', '-')}", type=float, default=f.default)
    a = ap.parse_args()
    rutas = a.csv or split.sesiones_ajuste()
    sp = StateParams(**{f.name: getattr(a, f.name) for f in fields(StateParams)})
    if a.abrir_prueba:
        split.abrir_prueba(rutas, "replay_exp02", git_info(ROOT),
                           por_defecto=sp == StateParams() and a.calib == 90.0)
    else:
        split.exigir_ajuste(rutas)
    print(f"Parámetros: {sp}\n")

    res = [replay(p, sp, calib_s=a.calib, candado=not a.abrir_prueba) for p in rutas]
    for r in res:
        print(f"### {r.sesion}\n")
        print(f"Línea base: rasgos {r.rasgos}; umbral d = {r.thr:.2f}; calibración hasta t = {r.t_calib:.0f} s\n")
        if a.linea:
            print("| t (s) | Estado | Motivo | d | Paso (etiqueta) |\n|---|---|---|---|---|")
            for c in r.cambios():
                print(f"| {c['t']:.0f} | {c['estado']} | {c['motivo'] or ''} | {c['d']:.1f} | {c['paso']} ({c['etiqueta']}) |")
            print()
        print("| Paso | % de ventanas por estado |\n|---|---|")
        for paso, d in tabla_estados(r).items():
            print(f"| {paso} | " + ", ".join(f"{k} {v} %" for k, v in sorted(d.items(), key=lambda kv: -kv[1])) + " |")
        print()

    print("### Latencia por evento (s desde el inicio del paso hasta DUDA o NO_LEYENDO)\n")
    print("«no» = no se detectó; «ya» = venía en falsa alarma (sin latencia); entre paréntesis, el motivo "
          "si no es el esperado.\n")
    print("| Evento | RNF-01 | " + " | ".join(r.sesion.split("_")[1] for r in res)
          + " | Mediana | Cumplen |\n|---|---|" + "---|" * (len(res) + 2))
    nombres = list(dict.fromkeys(e.paso for r in res for e in r.eventos))
    for nombre in nombres:
        celdas, lats, et = [], [], None
        for r in res:
            e = next((e for e in r.eventos if e.paso == nombre), None)
            if e is None:
                celdas.append("—")
                continue
            et = e.etiqueta
            if e.ya_en_deteccion:
                celdas.append("ya")
            elif e.latencia is None:
                celdas.append("no")
            else:
                lats.append(e.latencia)
                celdas.append(f"{e.latencia:.1f}" + ("" if e.motivo_ok else f" ({e.motivo})"))
        med = f"{statistics.median(lats):.1f}" if lats else "—"
        ok = sum(x < RNF01[et] for x in lats)
        print(f"| {nombre} | < {RNF01[et]:.0f} | " + " | ".join(celdas) + f" | {med} | {ok} de {len(celdas)} |")

    print("\n### Falsas alarmas en lectura (RNF-02: < 1 cada 10 min)\n")
    print("Cuenta episodios nuevos en lectura y los arrastrados de una distracción que siguen tras la gracia.\n")
    print("| Sesión | Min de lectura | Falsas | Cada 10 min | % de lectura en DUDA/NO_LEYENDO | Dónde |\n|---|---|---|---|---|---|")
    tot_f = tot_m = 0
    for r in res:
        tot_f += len(r.falsas)
        tot_m += r.min_lectura
        donde = "; ".join(f"{f['t']:.0f} s {f['paso']} {f['estado']}/{f['motivo']} ({f['tipo']})" for f in r.falsas)
        print(f"| {r.sesion} | {r.min_lectura:.1f} | {len(r.falsas)} | {r.falsas_por_10min:.1f} "
              f"| {r.pct_lectura_det:.1f} | {donde} |")
    print(f"| **Total** | {tot_m:.1f} | {tot_f} | {tot_f / (tot_m / 10):.1f} | | |")


if __name__ == "__main__":
    try:
        main()
    except split.CandadoError as e:
        sys.exit(f"[candado] {e}")
