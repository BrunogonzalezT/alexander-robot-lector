#!/usr/bin/env python3
"""Detector CPU (onnx) contra NPU (stai) sobre los MISMOS cuadros (regla fija del 26 nov 2026).

En la placa (corre los dos detectores y la pose para la zona de trabajo; solo guarda números):
    python3 scripts/comparar_detector.py correr data/exp02/20261109_P01_guion.csv \\
        --cuadros /home/root/cuadros/20261109_P01_guion_frames --out data/detector/cmp_P01.csv
En la laptop o en la placa:
    python3 scripts/comparar_detector.py analizar data/detector/cmp_P01.csv [otro.csv ...]

Regla (decisiones_vision.md, 26 nov): se acepta si la decisión de celular (phone_frac >= 0.20) y
la de libro (book_frac >= 0.2) coinciden en >= 95 % de las ventanas de 10 s (salto de 2 s) y no
hay ventanas falsas de celular en lectura (NPU dice celular y la CPU no, en un tramo de lectura).
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mascota_vision.detector import COCO_BOOK, COCO_PHONE, create_detector, detectar_vistas  # noqa: E402
from mascota_vision.window import WindowParams, hits_from_dets  # noqa: E402

PHONE_FRAC, BOOK_FRAC, MIN_COINCIDE = 0.20, 0.2, 95.0
VENTANA_S, SALTO_S = 10.0, 2.0
CAMPOS = ["t", "frame", "etiqueta", "lado"] + [f"{b}_{k}" for b in ("cpu", "npu")
                                               for k in ("book", "phone", "phone_area", "ph", "bk", "ms")]


def _max(dets, cls, shape):
    h, w = shape[:2]
    best, area = 0.0, float("nan")
    for d in dets:
        if d.cls == cls and d.score > best:
            x1, y1, x2, y2 = d.box
            best, area = d.score, max(0.0, x2 - x1) * max(0.0, y2 - y1) / float(w * h)
    return best, area


def correr(a):
    import cv2
    from mascota_vision.pose import create_backend
    filas = list(csv.DictReader(open(a.sesion)))
    cuadros = Path(a.cuadros)
    pose = create_backend(a.pose_backend, "auto" if a.pose_backend == "stai" else None, conf=0.4)
    dets = {"cpu": create_detector("onnx", None, conf=0.05),
            "npu": create_detector(a.npu_backend, a.npu_model, conf=0.05,
                                   **({"estirar": True} if a.estirar else {}))}
    print(f"[npu] motor: {getattr(dets['npu'], 'motor', '?')}")
    wp = WindowParams()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, CAMPOS)
        w.writeheader()
        for r in filas[:a.max or None]:
            jpg = cuadros / f"{int(r['frame']):06d}.jpg"
            img = cv2.imread(str(jpg))
            if img is None:
                continue
            ps = pose.infer(img)
            persona = max(ps, key=lambda p: p.score) if ps else None
            fila = dict(t=r["t"], frame=r["frame"], etiqueta=r.get("etiqueta", ""), lado=img.shape[1])
            for b, det in dets.items():
                t0 = time.perf_counter()
                ds = detectar_vistas(det, img, persona)
                ms = (time.perf_counter() - t0) * 1000
                ph, bk = hits_from_dets(ds, img.shape, wp)
                bc, _ = _max(ds, COCO_BOOK, img.shape)
                pc, pa = _max(ds, COCO_PHONE, img.shape)
                fila.update({f"{b}_book": f"{bc:.4f}", f"{b}_phone": f"{pc:.4f}", f"{b}_phone_area": f"{pa:.4f}",
                             f"{b}_ph": int(ph), f"{b}_bk": int(bk), f"{b}_ms": f"{ms:.1f}"})
            w.writerow(fila)
            n += 1
            if n % 100 == 0:
                print(f"  {n}/{len(filas)} cuadros", flush=True)
        fh.flush()
    print(f"[ok] {n} cuadros -> {a.out}")


def ventanas(filas):
    """Ventanas de 10 s cada 2 s: (frac celular cpu, npu, frac libro cpu, npu, toda en lectura)."""
    t = np.array([float(r["t"]) for r in filas])
    out = []
    te = t[0] + VENTANA_S
    while te <= t[-1] + 1e-9:
        idx = np.where((t > te - VENTANA_S) & (t <= te))[0]
        if len(idx):
            g = lambda k: float(np.mean([int(filas[i][k]) for i in idx]))  # noqa: E731
            lect = all(filas[i]["etiqueta"] == "l" for i in idx)
            out.append((g("cpu_ph"), g("npu_ph"), g("cpu_bk"), g("npu_bk"), lect, te))
        te += SALTO_S
    return out


def analizar(rutas) -> bool:
    todas_ok = True
    for ruta in rutas:
        filas = list(csv.DictReader(open(ruta)))
        print(f"\n## {Path(ruta).name}: {len(filas)} cuadros")
        for cls in ("book", "phone"):
            c = np.array([float(r[f"cpu_{cls}"]) for r in filas])
            n = np.array([float(r[f"npu_{cls}"]) for r in filas])
            m = np.maximum(c, n) >= 0.05                      # cuadros donde alguno vio la clase
            d = (n - c)[m]
            if len(d):
                print(f"  {cls:5s}: {m.sum()} cuadros con conf >= 0.05 en alguno | NPU-CPU mediana {np.median(d):+.3f}, "
                      f"|dif| mediana {np.median(np.abs(d)):.3f}, p95 {np.percentile(np.abs(d), 95):.3f} | "
                      f"conf mediana CPU {np.median(c[m]):.3f} NPU {np.median(n[m]):.3f}")
            else:
                print(f"  {cls:5s}: ningún cuadro con conf >= 0.05")
        for k in ("ph", "bk"):
            igual = np.mean([r[f"cpu_{k}"] == r[f"npu_{k}"] for r in filas]) * 100
            nc = sum(int(r[f"cpu_{k}"]) for r in filas)
            nn = sum(int(r[f"npu_{k}"]) for r in filas)
            print(f"  {k}_hit por cuadro: coincide {igual:.1f} % (CPU {nc}, NPU {nn} cuadros con hit)")
        vs = ventanas(filas)
        cel = np.mean([(a >= PHONE_FRAC) == (b >= PHONE_FRAC) for a, b, *_ in vs]) * 100
        lib = np.mean([(c >= BOOK_FRAC) == (d >= BOOK_FRAC) for _, _, c, d, *_ in vs]) * 100
        falsas = [round(te, 1) for a, b, _, _, lect, te in vs if lect and b >= PHONE_FRAC and a < PHONE_FRAC]
        npu_lect = sum(1 for a, b, _, _, lect, _ in vs if lect and b >= PHONE_FRAC)
        ms = {b: np.array([float(r[f"{b}_ms"]) for r in filas]) for b in ("cpu", "npu")}
        print(f"  ventanas: {len(vs)} | celular coincide {cel:.1f} % | libro coincide {lib:.1f} %")
        print(f"  celular en lectura: NPU {npu_lect} ventanas, falsas (NPU sí y CPU no) {len(falsas)} {falsas[:8]}")
        print("  ms por cuadro (2 vistas): " + ", ".join(
            f"{b} p50 {np.median(x):.0f} p95 {np.percentile(x, 95):.0f}" for b, x in ms.items()))
        ok = cel >= MIN_COINCIDE and lib >= MIN_COINCIDE and not falsas
        print(f"  **{'SE ACEPTA' if ok else 'NO se acepta'}** (≥ {MIN_COINCIDE:.0f} % en celular y libro, 0 falsas en lectura)")
        todas_ok &= ok
    return todas_ok


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("correr")
    c.add_argument("sesion", help="CSV de la sesión (columnas t, frame, etiqueta)")
    c.add_argument("--cuadros", required=True, help="carpeta con 000000.jpg ...")
    c.add_argument("--npu-model", default=None, help=".nb (auto = yolo26_320*.nb en models/ o el SSD de X-LINUX-AI)")
    c.add_argument("--out", required=True)
    c.add_argument("--pose-backend", default="stai", help="tflite solo para probar en la laptop")
    c.add_argument("--npu-backend", default="stai", help="onnx solo para probar la herramienta (CPU contra CPU)")
    c.add_argument("--estirar", action="store_true", help="NPU: resize sin letterbox (como la demo SSD de ST)")
    c.add_argument("--max", type=int, default=0, help="solo los primeros N cuadros (probar)")
    z = sub.add_parser("analizar")
    z.add_argument("csv", nargs="+")
    a = ap.parse_args()
    if a.cmd == "correr":
        correr(a)
    else:
        sys.exit(0 if analizar(a.csv) else 1)


if __name__ == "__main__":
    main()
