#!/usr/bin/env python3
"""V2: ¿se detecta el libro (y el celular) desde la altura del robot?

Corre el detector a ~2 fps sobre el stream y agrupa los resultados por "caso". Escribe
el nombre del caso + Enter al cambiar de situación (p. ej. `plano_12cm`, `sostenido_12cm`,
`plano_20cm`, `celular_mano`). Escribe `q` + Enter para terminar e imprimir la tabla.

    python scripts/v2_libro_vivo.py --src http://camara-mascota.local:81/stream --ver

No guarda imágenes (RNF-04). La tabla final va en Markdown para pegarla en decisiones_vision.md.
"""
from __future__ import annotations

import argparse
import select
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mascota_vision.camera import LatestFrameCamera  # noqa: E402
from mascota_vision.detector import (create_detector, detectar_vistas, dibujar,  # noqa: E402
                                     zona_trabajo, COCO_BOOK, COCO_PHONE)


def leer_stdin():
    r, _, _ = select.select([sys.stdin], [], [], 0)
    return sys.stdin.readline().strip() if r else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="http://camara-mascota.local:81/stream")
    ap.add_argument("--model", default=None, help="ONNX (por defecto yolo26 320)")
    ap.add_argument("--conf", type=float, default=0.10, help="umbral mínimo a registrar")
    ap.add_argument("--umbral", type=float, default=0.25, help="umbral para contar 'detectado'")
    ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--sin-zona", action="store_true", help="solo cuadro completo")
    ap.add_argument("--ver", action="store_true", help="ventana con cajas (solo desarrollo)")
    a = ap.parse_args()

    det = create_detector("onnx", a.model, conf=a.conf)
    cam = LatestFrameCamera(a.src)
    caso = "sin_caso"
    # por caso: lista de (conf libro completo, conf libro zona, conf celular máx)
    datos: dict[str, list] = defaultdict(list)
    tiempos = []
    print("Escribe el nombre del caso + Enter. q + Enter para terminar.")
    print(f"Caso actual: {caso}")
    try:
        while True:
            t0 = time.time()
            linea = leer_stdin()
            if linea == "q":
                break
            if linea:
                caso = linea
                print(f"--> caso: {caso}")
            frame, _ = cam.read()
            if frame is None:
                continue
            ti = time.time()
            dets = detectar_vistas(det, frame, zona=not a.sin_zona)
            tiempos.append((time.time() - ti) * 1000)
            lc = max([d.score for d in dets if d.cls == COCO_BOOK and d.vista == "completo"], default=0.0)
            lz = max([d.score for d in dets if d.cls == COCO_BOOK and d.vista == "zona"], default=0.0)
            cel = max([d.score for d in dets if d.cls == COCO_PHONE], default=0.0)
            datos[caso].append((lc, lz, cel))
            n = len(datos[caso])
            if n % 2 == 0:
                print(f"[{caso:>16}] libro completo {lc:.2f} | zona {lz:.2f} | celular {cel:.2f}")
            if a.ver:
                vis = dibujar(frame.copy(), dets, None if a.sin_zona else zona_trabajo(frame.shape))
                cv2.putText(vis, caso, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                cv2.imshow("V2 libro", vis)
                if cv2.waitKey(1) == 27:
                    break
            dt = 1.0 / a.fps - (time.time() - t0)
            if dt > 0:
                time.sleep(dt)
    except KeyboardInterrupt:
        pass
    finally:
        cam.close()
        cv2.destroyAllWindows()

    u = a.umbral
    print(f"\n### V2: detección de libro y celular (umbral {u}, detector {Path(det.sess._model_path).name if hasattr(det.sess, '_model_path') else 'yolo26'})\n")
    print("| Caso | Cuadros | Libro (completo) | Libro (zona) | Libro (cualquiera) | Conf. mediana libro | Celular |")
    print("|---|---|---|---|---|---|---|")
    for c, v in datos.items():
        v = np.array(v)
        if not len(v):
            continue
        cualq = np.maximum(v[:, 0], v[:, 1])
        print(f"| {c} | {len(v)} | {np.mean(v[:, 0] >= u):.0%} | {np.mean(v[:, 1] >= u):.0%} | "
              f"{np.mean(cualq >= u):.0%} | {np.median(cualq):.2f} | {np.mean(v[:, 2] >= u):.0%} |")
    if tiempos:
        print(f"\nTiempo del detector en la PC (completo + zona): p50 {np.percentile(tiempos, 50):.0f} ms, "
              f"p95 {np.percentile(tiempos, 95):.0f} ms")


if __name__ == "__main__":
    main()
