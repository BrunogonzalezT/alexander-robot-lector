#!/usr/bin/env python3
"""Reproduce un CSV del experimento 01 a través de la tubería de la semana 2.

    python scripts/replay_session.py data/exp01_XXXX.csv [--start-at-label]

Simula una sesión: calibra con los primeros 90 s y luego emite un estado cada 2 s.
Reporta, contra las etiquetas manuales:
  * falsas alarmas (DUDA/NO_LEYENDO mientras escribe o lee),
  * latencia de reacción en cada actividad de distracción,
  * qué estado dio la tubería en cada actividad (% de ventanas).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pandas as pd  # noqa: E402

from mascota_vision.labels import LABELS, BASELINE  # noqa: E402
from mascota_vision.pipeline import AttentionPipeline  # noqa: E402
from mascota_vision.states import AUSENTE, CALIBRANDO, DETECCION  # noqa: E402


def load(path):
    df = pd.read_csv(path)
    if "nose_conf" not in df.columns:              # CSV anteriores a este rasgo
        df["nose_conf"] = df["nariz_c"]
    return df


def run(df, calib_s=90.0):
    pipe = AttentionPipeline(calib_s=calib_s)
    out = []
    for r in df.to_dict("records"):
        r = {k: (None if pd.isna(v) else v) for k, v in r.items()}
        est = pipe.push(r["t"], r)
        if est is not None:
            out.append(dict(t=est.t, label=int(r["label"]), estado=est.estado, motivo=est.motivo or "",
                            d=est.d, thr=est.thr))
    return pd.DataFrame(out), pipe


def segments(df):
    seg = (df["label"] != df["label"].shift()).cumsum()
    return df.groupby(seg).agg(label=("label", "first"), t0=("t", "first"), t1=("t", "last")).reset_index(drop=True)


def report(df, E, pipe):
    b = pipe.baseline
    print(f"Línea base: {b.n_frames} cuadros, rasgos {b.names}, umbral d = {b.thr:.2f}")
    E = E[E.estado != CALIBRANDO]
    t_cal = E.t.min()
    print(f"Calibración terminó en t = {t_cal:.0f} s\n")

    # --- línea de tiempo compacta
    print("Línea de tiempo (cambios de estado):")
    prev = None
    for r in E.itertuples():
        if r.estado != prev:
            print(f"  {r.t:6.0f} s  {r.estado:12s} {r.motivo:16s} d={r.d:5.2f}   [{LABELS[r.label]}]")
            prev = r.estado

    # --- falsas alarmas: episodios de reacción que empiezan durante la línea base
    E = E.assign(react=E.estado.isin(DETECCION) & (E.motivo != AUSENTE))
    starts = E[E.react & ~E.react.shift(fill_value=False)]
    fa = starts[starts.label.isin(BASELINE)]
    base_s = 2.0 * E.label.isin(BASELINE).sum()
    rate = len(fa) / (base_s / 600) if base_s else float("nan")
    print(f"\nFalsas alarmas: {len(fa)} en {base_s / 60:.1f} min concentrado -> {rate:.1f} cada 10 min "
          f"(meta RNF-04: < 1)")

    # --- latencia por actividad de distracción
    print("\nReacción por actividad (después de la calibración):")
    print(f"  {'actividad':14s} {'inicio':>6s} {'dura':>5s}  {'1ª reacción':>11s}  estados")
    for s in segments(df).itertuples():
        if s.label in BASELINE or s.label == 0 or s.t0 < t_cal:
            continue
        w = E[(E.t >= s.t0) & (E.t <= s.t1 + 6)]          # +6 s: la ventana va retrasada
        on = (w.motivo == AUSENTE) if LABELS[s.label] == "fuera" else w.estado.isin(DETECCION)
        hit = w[on & ~on.shift(fill_value=True)]           # solo reacciones que EMPIEZAN aquí
        lat = f"{hit.t.iloc[0] - s.t0:5.0f} s" if len(hit) else "    —"
        seen = " → ".join(dict.fromkeys(w.estado))
        print(f"  {LABELS[s.label]:14s} {s.t0:6.0f} {s.t1 - s.t0:5.0f}  {lat:>11s}  {seen}")

    # --- tabla: % de ventanas de cada actividad en cada estado
    tab = pd.crosstab(E.label.map(LABELS), E.estado, normalize="index").mul(100).round(0)
    print("\n% de ventanas por actividad:\n" + tab.to_string())
    return dict(fa=len(fa), base_min=base_s / 60)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--start-at-label", action="store_true",
                    help="empezar la sesión en el primer cuadro etiquetado (ignora el acomodo inicial)")
    ap.add_argument("--calib", type=float, default=90.0)
    a = ap.parse_args()
    df = load(a.csv)
    if a.start_at_label:
        df = df[df.index >= df.index[df.label != 0][0]].reset_index(drop=True)
    print(f"== {Path(a.csv).name}: {len(df)} cuadros, {df.t.iloc[-1] - df.t.iloc[0]:.0f} s")
    E, pipe = run(df, a.calib)
    report(df, E, pipe)


if __name__ == "__main__":
    main()
