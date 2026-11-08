#!/usr/bin/env python3
"""Analiza un CSV del experimento 01 (correr en la PC).

    python scripts/analyze_exp01.py data/exp01_XXXX.csv

Genera:
  * <csv>_series.png : cada rasgo en el tiempo, con el fondo coloreado por etiqueta
  * En consola: mediana de cada rasgo por etiqueta y un puntaje de separación
    respecto a la línea base (escribiendo/leyendo/computadora).

El puntaje es |mediana_etiqueta - mediana_base| / dispersión_base (en unidades de
dispersión robusta). Mayor que 2 = el rasgo distingue bien esa actividad.
Esto te dice qué rasgos usar en la propuesta B y si la posición de la cámara sirve.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from mascota_vision.labels import LABELS, BASELINE  # noqa: E402

PLOT_FEATURES = [
    ("present", "persona presente"),
    ("n_face_pts", "puntos de cara visibles"),
    ("head_pitch_deg", "inclinación cabeza (°)"),
    ("neck_fwd_deg", "cuello adelantado (°)"),
    ("nose_ear_dx", "giro cabeza (nariz-oreja)"),
    ("wrist_fwd", "muñeca adelante"),
    ("wrist_nose_dist", "distancia mano-cara"),
    ("motion_head", "movimiento cabeza"),
    ("motion_arms", "movimiento brazos"),
]
SCORE_FEATURES = ["n_wrists"] + [f for f, _ in PLOT_FEATURES] + ["head_height", "nose_drop", "wrist_drop", "eye_balance", "motion_all"]

# Paleta categórica fija (una por etiqueta, mismo orden siempre)
PALETTE = ["#d9d9d6", "#2a78d6", "#1baf7a", "#eda100", "#6250d6", "#e34948", "#e87ba4", "#008300", "#8a8a85"]


DISCRETE = {"present", "n_wrists", "n_face_pts"}


def robust_spread(x, name=""):
    x = x.dropna()
    if len(x) < 4:
        return np.nan
    q1, q3 = np.percentile(x, [25, 75])
    floor = 0.5 if name in DISCRETE else 1e-2   # evita dividir entre ~0 en rasgos enteros
    return max((q3 - q1) / 1.35, floor)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = Path(sys.argv[1])
    df = pd.read_csv(path)
    print(f"{path.name}: {len(df)} cuadros, {df['t'].iloc[-1]:.0f} s, "
          f"inferencia media {df['infer_ms'].mean():.1f} ms")
    counts = df["label_name"].value_counts()
    print("Cuadros por etiqueta:\n" + counts.to_string())

    # ---- tabla de medianas y separación
    base = df[df["label"].isin(BASELINE)]
    if len(base) < 10:
        print("\n!! Menos de 10 cuadros de línea base (etiquetas 1, 2 o 7). Etiqueta más tiempo concentrado.")
    else:
        rows = []
        for lab in sorted(df["label"].unique()):
            if lab in BASELINE or lab == 0:
                continue
            sub = df[df["label"] == lab]
            r = {"etiqueta": LABELS[lab], "n": len(sub)}
            for f in SCORE_FEATURES:
                sp = robust_spread(base[f], f)
                m_b, m_l = base[f].median(), sub[f].median()
                r[f] = min(abs(m_l - m_b) / sp, 99) if np.isfinite(sp) and pd.notna(m_l) else np.nan
            rows.append(r)
        if rows:
            sep = pd.DataFrame(rows).set_index("etiqueta")
            pd.set_option("display.width", 200)
            print("\nSeparación respecto a la línea base (>2 = buen rasgo para esa actividad):")
            print(sep.round(1).to_string())
            best = sep.drop(columns="n").max().sort_values(ascending=False)
            print("\nRasgos más útiles en esta grabación:", ", ".join(best.index[:6]))
        print("\nMedianas por etiqueta:")
        print(df.groupby("label_name")[SCORE_FEATURES].median().round(2).T.to_string())

    # ---- gráfica: un panel por rasgo (un solo eje cada uno)
    t = df["t"].values
    fig, axes = plt.subplots(len(PLOT_FEATURES), 1, figsize=(12, 1.55 * len(PLOT_FEATURES)), sharex=True)
    # segmentos de etiqueta
    seg_start = 0
    labels = df["label"].values
    segments = []
    for i in range(1, len(labels) + 1):
        if i == len(labels) or labels[i] != labels[seg_start]:
            segments.append((t[seg_start], t[min(i, len(t) - 1)], labels[seg_start]))
            seg_start = i
    for ax, (f, title) in zip(axes, PLOT_FEATURES):
        for a, b, lab in segments:
            ax.axvspan(a, b, color=PALETTE[lab % len(PALETTE)], alpha=0.18, lw=0)
        ax.plot(t, df[f].values, color="#333333", lw=1.2)
        ax.set_ylabel(title, rotation=0, ha="right", va="center", fontsize=8.5, color="#444")
        ax.tick_params(labelsize=7.5, colors="#666")
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.grid(axis="y", color="#e6e6e6", lw=0.6)
    axes[-1].set_xlabel("tiempo (s)")
    present = sorted(set(labels))
    fig.legend(handles=[Patch(color=PALETTE[l % len(PALETTE)], alpha=0.5, label=LABELS[l]) for l in present],
               loc="upper center", ncol=min(len(present), 5), frameon=False, fontsize=8.5)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    out = path.with_name(path.stem + "_series.png")
    fig.savefig(out, dpi=130)
    print(f"\nGráfica: {out}")


if __name__ == "__main__":
    main()
