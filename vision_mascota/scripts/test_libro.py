#!/usr/bin/env python3
"""V2: prueba rápida del libro y el celular a la altura del robot (por tecla).

Muestra el video con las cajas del detector (cuadro completo + zona de trabajo). Al
presionar ESPACIO guarda una fila en data/v2_libro.csv con el caso, la altura y la
confianza máxima de `book` y `cell phone` con el tamaño de su caja en px.

Teclas:  1 libro_plano  2 libro_inclinado  3 libro_sostenido  4 celular_mesa
         5 celular_mano  0 vacio   |  h cambia altura 12 <-> 20 cm
         ESPACIO guarda fila       |  q / Esc sale e imprime la tabla

    python scripts/test_libro.py --src auto --altura 12
    python scripts/test_libro.py --tabla              # solo reimprime la tabla del CSV

--save-frames guarda el cuadro crudo de cada fila (solo con adultos que consientan; RNF-06).
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from mascota_vision.camera import LatestFrameCamera  # noqa: E402
from mascota_vision.detector import (COCO_BOOK, COCO_PHONE, create_detector,  # noqa: E402
                                     detectar_vistas, dibujar, zona_trabajo)

CASOS = {ord("1"): ("libro_plano", "book"), ord("2"): ("libro_inclinado", "book"),
         ord("3"): ("libro_sostenido", "book"), ord("4"): ("celular_mesa", "cell phone"),
         ord("5"): ("celular_mano", "cell phone"), ord("0"): ("vacio", "-")}
COLS = ["ts", "caso", "altura_cm", "clase", "book_conf", "book_w_px", "book_h_px", "book_vista",
        "phone_conf", "phone_w_px", "phone_h_px", "phone_vista", "frame"]


def mejor(dets, cls, shape=None):
    """(conf, w, h, vista) de la detección de mayor confianza de esa clase (caja recortada al cuadro)."""
    ds = [d for d in dets if d.cls == cls]
    if not ds:
        return 0.0, 0, 0, ""
    d = max(ds, key=lambda d: d.score)
    x1, y1, x2, y2 = d.box
    if shape is not None:
        h, w = shape[:2]
        x1, x2 = np.clip([x1, x2], 0, w)
        y1, y2 = np.clip([y1, y2], 0, h)
    return d.score, int(round(x2 - x1)), int(round(y2 - y1)), d.vista


def tabla(path: Path, umbral: float):
    if not path.exists():
        print(f"No existe {path}")
        return
    with open(path) as f:
        rows = list(csv.DictReader(f))
    if not rows:
        print("CSV vacío")
        return
    grupos: dict[tuple, list] = {}
    for r in rows:
        grupos.setdefault((r["caso"], r["altura_cm"]), []).append(r)
    print(f"\n### V2: detección por caso y altura (umbral {umbral})\n")
    print("| Caso | Altura | Filas | ¿Se detecta? | Conf. mediana (clase esperada) | Caja mediana px | "
          "Conf. máx. libro | Conf. máx. celular |")
    print("|---|---|---|---|---|---|---|---|")
    for (caso, alt), rs in sorted(grupos.items(), key=lambda kv: (float(kv[0][1]), kv[0][0])):
        bc = np.array([float(r["book_conf"]) for r in rs])
        pc = np.array([float(r["phone_conf"]) for r in rs])
        clase = rs[0]["clase"]
        if clase == "book":
            c, w, h = bc, [int(r["book_w_px"]) for r in rs], [int(r["book_h_px"]) for r in rs]
        elif clase == "cell phone":
            c, w, h = pc, [int(r["phone_w_px"]) for r in rs], [int(r["phone_h_px"]) for r in rs]
        else:
            c, w, h = np.maximum(bc, pc), [0], [0]
        frac = float(np.mean(c >= umbral))
        si = "sí" if frac >= 0.8 else ("a veces" if frac > 0 else "no")
        si = f"falsos: {frac:.0%}" if clase == "-" else f"{si} ({frac:.0%})"   # vacío: lo deseable es NO detectar
        con = c > 0                                        # caja mediana solo de las filas con detección
        caja = (f"{int(np.median(np.array(w)[con]))}×{int(np.median(np.array(h)[con]))}"
                if clase != "-" and con.any() else "—")
        print(f"| {caso} | {alt} cm | {len(rs)} | {si} | {np.median(c):.2f} | {caja} | "
              f"{bc.max():.2f} | {pc.max():.2f} |")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default="auto", help="auto = webcam USB externa; o /dev/videoN, http://...")
    ap.add_argument("--altura", type=int, default=12, help="altura de la cámara sobre la mesa (cm)")
    ap.add_argument("--model", default=None, help="ONNX (por defecto yolo26 320)")
    ap.add_argument("--conf", type=float, default=0.05, help="confianza mínima que reporta el detector")
    ap.add_argument("--umbral", type=float, default=0.25, help="umbral para contar 'se detecta'")
    ap.add_argument("--out", default=str(ROOT / "data" / "v2_libro.csv"))
    ap.add_argument("--save-frames", action="store_true", help="guarda el cuadro de cada fila (RNF-06)")
    ap.add_argument("--tabla", action="store_true", help="solo imprime la tabla del CSV y sale")
    a = ap.parse_args()
    out = Path(a.out)
    if a.tabla:
        return tabla(out, a.umbral)

    det = create_detector("onnx", a.model, conf=a.conf)
    cam = LatestFrameCamera(a.src)
    out.parent.mkdir(parents=True, exist_ok=True)
    nuevo = not out.exists()
    if not nuevo:
        with open(out) as f:
            if f.readline().strip().split(",") != COLS:
                sys.exit(f"{out} tiene otras columnas; usa --out con un archivo nuevo")
    fh = open(out, "a", newline="")
    w = csv.writer(fh)
    if nuevo:
        w.writerow(COLS)
    fdir = out.parent / "v2_frames"
    if a.save_frames:
        fdir.mkdir(exist_ok=True)
        print(f"[!] --save-frames: se guardan IMÁGENES en {fdir} (solo adultos con consentimiento)")

    caso, clase = CASOS[ord("1")]
    altura, n_filas = a.altura, 0
    print(__doc__.split("\n\n")[1])
    try:
        while True:
            frame, _ = cam.read()
            if frame is None:
                print("[cam] sin cuadros")
                break
            dets = detectar_vistas(det, frame)
            b, p = mejor(dets, COCO_BOOK, frame.shape), mejor(dets, COCO_PHONE, frame.shape)
            vis = dibujar(frame.copy(), dets, zona_trabajo(frame.shape))
            cv2.putText(vis, f"{caso} @ {altura} cm  filas={n_filas}", (8, 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            cv2.putText(vis, f"libro {b[0]:.2f}  celular {p[0]:.2f}", (8, 46),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
            # nitidez (varianza del Laplaciano): esta webcam enfocada da 250-600; < 50 = desenfocada
            nit = cv2.Laplacian(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
            cv2.putText(vis, f"nitidez {nit:.0f}", (8, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                        (0, 255, 0) if nit >= 200 else (0, 0, 255), 2)
            if a.save_frames:
                cv2.putText(vis, "GUARDANDO IMAGENES", (8, vis.shape[0] - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
            cv2.imshow("V2 libro (ESPACIO guarda, q sale)", vis)
            k = cv2.waitKey(1) & 0xFF
            if k in (ord("q"), 27):
                break
            if k in CASOS:
                caso, clase = CASOS[k]
                print(f"--> caso {caso}")
            elif k == ord("h"):
                altura = 20 if altura != 20 else 12
                print(f"--> altura {altura} cm")
            elif k in (ord(" "), 13):
                ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
                fname = ""
                if a.save_frames:
                    fname = f"{ts}_{caso}_{altura}cm.jpg"
                    cv2.imwrite(str(fdir / fname), frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
                w.writerow([ts, caso, altura, clase, f"{b[0]:.3f}", b[1], b[2], b[3],
                            f"{p[0]:.3f}", p[1], p[2], p[3], fname])
                fh.flush()
                n_filas += 1
                print(f"[fila {n_filas}] {caso} {altura} cm  libro {b[0]:.2f} ({b[1]}×{b[2]} {b[3]})  "
                      f"celular {p[0]:.2f} ({p[1]}×{p[2]} {p[3]})")
            time.sleep(0.01)
    except KeyboardInterrupt:
        pass
    finally:
        cam.close()
        fh.close()
        cv2.destroyAllWindows()
    tabla(out, a.umbral)


if __name__ == "__main__":
    main()
