#!/usr/bin/env python3
"""Mide el stream MJPEG de la ESP32-CAM: fps recibidos, cortes y tamaño del cuadro.

Uso:  python3 probar_stream.py http://IP:81/stream [--seg 60] [--ver]
No guarda imágenes (RNF-04); --ver solo muestra una ventana en vivo.
"""
import argparse
import time

import cv2
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--seg", type=float, default=60, help="duración de la prueba")
    ap.add_argument("--ver", action="store_true", help="mostrar ventana")
    a = ap.parse_args()

    cap = cv2.VideoCapture(a.url)
    if not cap.isOpened():
        raise SystemExit(f"No se pudo abrir {a.url}")

    t0 = time.time()
    tiempos, cortes, forma = [], 0, None
    t_ant = t0
    while time.time() - t0 < a.seg:
        ok, img = cap.read()
        ahora = time.time()
        if not ok:
            cortes += 1
            print(f"[{ahora - t0:6.1f}s] corte, reabriendo")
            cap.release()
            time.sleep(1)
            cap = cv2.VideoCapture(a.url)
            continue
        forma = img.shape
        tiempos.append(ahora - t_ant)
        t_ant = ahora
        if a.ver:
            cv2.imshow("esp32cam", img)
            if cv2.waitKey(1) == 27:
                break

    dur = time.time() - t0
    dt = np.array(tiempos[1:]) * 1000 if len(tiempos) > 1 else np.array([0.0])
    print(f"\nCuadros: {len(tiempos)} en {dur:.1f} s -> {len(tiempos) / dur:.2f} fps")
    print(f"Resolución: {forma}")
    print(f"Intervalo entre cuadros: p50 {np.percentile(dt, 50):.0f} ms, "
          f"p95 {np.percentile(dt, 95):.0f} ms, máx {dt.max():.0f} ms")
    print(f"Cortes: {cortes}")


if __name__ == "__main__":
    main()
