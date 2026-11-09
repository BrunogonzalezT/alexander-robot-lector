#!/usr/bin/env python3
"""Pasa una carpeta de cuadros (de record_exp02.py --save-frames) por pose + detector,
como si fuera una cámara, y escribe un CSV con las MISMAS columnas que record_exp02.

Procesa TODOS los cuadros en orden (sin tirar ninguno), así motion_head se calcula igual.
Sirve igual en la PC (tflite/onnx) y en la placa (stai), para comparar rasgos PC vs NPU.

PC:     python scripts/replay_frames.py --src data/exp02/20261108_P01_guion_frames/ --backend tflite
Placa:  python3 scripts/replay_frames.py --src data/exp02/20261108_P01_guion_frames/ \\
            --backend stai --model auto --det-backend ninguno
Comparar dos CSV (por número de cuadro):
        python scripts/replay_frames.py --comparar pc.csv npu.csv

Si la carpeta se llama <base>_frames, lee <base>.json (parámetros de la grabación: conf,
kpt_thr, det_conf) y <base>.csv (tiempos, paso y etiquetas). Los argumentos explícitos
mandan. Escribe además <salida>.json con backend, modelo, parámetros, versiones y git.

OJO: los cuadros se guardaron como JPEG (calidad 95), así que el replay ve una imagen
recomprimida y el CSV en vivo no. La comparación PC vs NPU válida es replay contra replay
(los dos sobre los mismos JPEG), no replay contra el CSV en vivo.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import platform
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from mascota_vision.camera import FrameFolder  # noqa: E402
from mascota_vision.exp02 import COLUMNS, HEAD_FEATURES, Procesador  # noqa: E402

COPIAR = ["t", "ts", "paso", "paso_nombre", "t_paso", "etiqueta_guion", "etiqueta", "corregida"]


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return math.nan


def leer(path):
    with open(path) as f:
        return {int(r["frame"]): r for r in csv.DictReader(f)}


def comparar(a_path, b_path, umbral=0.25):
    A, B = leer(a_path), leer(b_path)
    comunes = sorted(set(A) & set(B))
    print(f"\n### Comparación por cuadro: {Path(a_path).name} vs {Path(b_path).name}\n")
    print(f"Cuadros: A={len(A)}, B={len(B)}, comunes={len(comunes)}\n")
    if not comunes:
        return
    pa = np.array([_f(A[i]["present"]) == 1 for i in comunes])
    pb = np.array([_f(B[i]["present"]) == 1 for i in comunes])
    print(f"Presencia igual en {np.mean(pa == pb):.1%} de los cuadros (A {pa.mean():.1%}, B {pb.mean():.1%})\n")
    print("| Rasgo | n (ambos) | Media A | Media B | Dif. abs. media | Dif. abs. p95 | Correlación |")
    print("|---|---|---|---|---|---|---|")
    for k in HEAD_FEATURES:
        x = np.array([_f(A[i][k]) for i in comunes])
        y = np.array([_f(B[i][k]) for i in comunes])
        ok = ~np.isnan(x) & ~np.isnan(y)
        if ok.sum() < 3:
            print(f"| {k} | {ok.sum()} | — | — | — | — | — |")
            continue
        d = np.abs(x[ok] - y[ok])
        r = np.corrcoef(x[ok], y[ok])[0, 1] if x[ok].std() > 0 and y[ok].std() > 0 else math.nan
        print(f"| {k} | {ok.sum()} | {x[ok].mean():.3f} | {y[ok].mean():.3f} | {d.mean():.3f} | "
              f"{np.percentile(d, 95):.3f} | {r:.3f} |")
    for c in ("book", "phone"):
        x = np.array([_f(A[i][f"{c}_conf"]) for i in comunes])
        y = np.array([_f(B[i][f"{c}_conf"]) for i in comunes])
        ok = ~np.isnan(x) & ~np.isnan(y)
        if ok.any():
            acuerdo = np.mean((x[ok] >= umbral) == (y[ok] >= umbral))
            print(f"\n{c}: conf. media A {x[ok].mean():.3f} / B {y[ok].mean():.3f}; "
                  f"misma decisión (≥ {umbral}) en {acuerdo:.1%}")
    for c in ("pose_ms", "det_ms"):
        x = np.array([_f(A[i][c]) for i in comunes])
        y = np.array([_f(B[i][c]) for i in comunes])
        print(f"{c}: p50 A {np.nanpercentile(x, 50):.1f} / B {np.nanpercentile(y, 50):.1f} ms; "
              f"p95 A {np.nanpercentile(x, 95):.1f} / B {np.nanpercentile(y, 95):.1f} ms")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", help="carpeta de cuadros (000000.jpg, 000001.jpg, ...)")
    ap.add_argument("--csv", help="CSV original de la sesión: copia tiempos y etiquetas")
    ap.add_argument("--out", help="CSV de salida (por defecto <carpeta>_replay_<backend>.csv)")
    ap.add_argument("--backend", default="tflite", choices=["tflite", "ultralytics", "stai"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--det-backend", default="onnx", choices=["onnx", "stai", "ninguno"])
    ap.add_argument("--det-model", default=None)
    ap.add_argument("--det-conf", type=float, default=None, help="por defecto: el de la sesión, o 0.05")
    ap.add_argument("--conf", type=float, default=None, help="por defecto: el de la sesión, o 0.4")
    ap.add_argument("--kpt-thr", type=float, default=None, help="por defecto: el de la sesión, o 0.4")
    ap.add_argument("--max", type=int, default=0, help="procesar solo N cuadros (0 = todos)")
    ap.add_argument("--comparar", nargs=2, metavar=("A.csv", "B.csv"), help="solo compara dos CSV")
    a = ap.parse_args()
    if a.comparar:
        return comparar(*a.comparar)
    if not a.src:
        ap.error("falta --src carpeta/ (o usa --comparar A.csv B.csv)")

    src = Path(a.src.rstrip("/"))
    base = src.with_name(src.name[:-len("_frames")]) if src.name.endswith("_frames") else None
    sesion = {}
    if base is not None and base.with_suffix(".json").exists():
        sesion = json.loads(base.with_suffix(".json").read_text()).get("backends", {})
        print(f"[replay] parámetros de {base.with_suffix('.json').name}")
    if a.csv is None and base is not None and base.with_suffix(".csv").exists():
        a.csv = str(base.with_suffix(".csv"))
    for arg, clave, defecto in (("conf", "pose_conf", 0.4), ("kpt_thr", "kpt_thr", 0.4),
                                ("det_conf", "det_conf_min", 0.05)):
        if getattr(a, arg) is None:
            setattr(a, arg, sesion.get(clave, defecto))

    from mascota_vision.pose import create_backend
    pose = create_backend(a.backend, a.model, conf=a.conf)
    det = None
    if a.det_backend != "ninguno":
        from mascota_vision.detector import create_detector
        det = create_detector(a.det_backend, a.det_model, conf=a.det_conf)
    proc = Procesador(pose, det, a.kpt_thr)
    cap = FrameFolder(a.src)
    orig = leer(a.csv) if a.csv else {}
    out = Path(a.out) if a.out else src.with_name(f"{src.name}_replay_{a.backend}.csv")
    print(f"[replay] {len(cap)} cuadros de {src} -> {out} (pose {a.backend}, detector {a.det_backend})")

    n = 0
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNS)
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            try:
                idx = int(Path(cap.name).stem)
            except ValueError:
                idx = n
            r = proc(frame)
            o = orig.get(idx, {})
            t = _f(o.get("t"))
            t = idx / 2.0 if math.isnan(t) else t
            ts = _f(o.get("ts"))
            row = Procesador.fila(r, t, 0.0 if math.isnan(ts) else ts, idx,
                                  o.get("paso", ""), o.get("paso_nombre", ""),
                                  _f(o["t_paso"]) if o.get("t_paso") else None,
                                  o.get("etiqueta_guion", ""), o.get("etiqueta", ""),
                                  o.get("corregida", "0") == "1")
            w.writerow(row)
            n += 1
            if n % 100 == 0:
                print(f"  {n}/{len(cap)}")
            if a.max and n >= a.max:
                break
    pose.close()
    print(f"[replay] {n} filas escritas")
    import cv2
    meta = {"origen_cuadros": str(src), "csv_original": a.csv, "filas": n,
            "fecha": datetime.now().isoformat(timespec="seconds"),
            "backends": {"pose": a.backend, "pose_model": getattr(pose, "model_path", a.model),
                         "pose_input": pose.input_size, "pose_conf": a.conf, "kpt_thr": a.kpt_thr,
                         "detector": a.det_backend, "det_model": a.det_model or "yolo26_320 (por defecto)",
                         "det_conf_min": a.det_conf},
            "versiones": {"python": platform.python_version(), "numpy": np.__version__,
                          "opencv": cv2.__version__, "maquina": platform.machine()}}
    try:
        from mascota_vision.exp02 import git_info
        meta["git"] = git_info(ROOT)
    except Exception:                       # en la placa puede no haber git
        meta["git"] = None
    out.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    if a.csv:
        comparar(a.csv, out)


if __name__ == "__main__":
    main()
