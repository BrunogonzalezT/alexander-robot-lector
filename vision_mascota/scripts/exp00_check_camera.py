#!/usr/bin/env python3
"""Experimento 00: ¿la cámara funciona y a qué resolución/fps real entrega?

    python scripts/exp00_check_camera.py --src 0
    python scripts/exp00_check_camera.py --src /dev/video0 --save prueba.jpg
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import cv2  # noqa: E402
from mascota_vision.camera import open_source  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="0", help="índice, /dev/videoX o archivo de video")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--seconds", type=float, default=3.0)
    ap.add_argument("--save", help="guarda UN cuadro de prueba (para encuadrar la cámara)")
    a = ap.parse_args()

    cap = open_source(a.src, a.width, a.height)
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"Fuente {a.src}: {w}x{h}, fps declarados {cap.get(cv2.CAP_PROP_FPS):.1f}")

    n, t0, frame = 0, time.time(), None
    while time.time() - t0 < a.seconds:
        ok, f = cap.read()
        if not ok:
            print("!! La cámara dejó de entregar cuadros")
            break
        frame, n = f, n + 1
    dt = time.time() - t0
    print(f"Fps reales medidos: {n / dt:.1f}  ({n} cuadros en {dt:.1f} s)")

    if frame is not None and a.save:
        cv2.imwrite(a.save, frame)
        print(f"Cuadro guardado en {a.save} (bórralo cuando termines de encuadrar)")
    if frame is not None and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        try:
            cv2.imshow("camara (q para salir)", frame)
            print("Ventana abierta: presiona q")
            while cv2.waitKey(50) & 0xFF != ord("q"):
                ok, f = cap.read()
                if ok:
                    cv2.imshow("camara (q para salir)", f)
            cv2.destroyAllWindows()
        except cv2.error:
            print("(OpenCV sin soporte de ventanas; usa --save)")
    cap.release()


if __name__ == "__main__":
    main()
