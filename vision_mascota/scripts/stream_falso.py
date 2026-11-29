#!/usr/bin/env python3
"""MJPEG por HTTP como la ESP32-CAM, con cuadros de una carpeta (solo para probar sin cámara).

    python3 scripts/stream_falso.py CARPETA_CUADROS [--puerto 8099] [--fps 5] [--ritmo 2] [--hueco 300]
--fps: cuadros enviados por segundo (la cámara manda ~5); --ritmo: cuadros de la carpeta por segundo
(las sesiones se guardaron a 2 fps). --hueco T: deja de mandar 4.5 s a partir de T s (como los huecos reales).
El reloj arranca con el primer cliente.
"""
import argparse
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("carpeta")
ap.add_argument("--puerto", type=int, default=8099)
ap.add_argument("--fps", type=float, default=5.0)
ap.add_argument("--ritmo", type=float, default=2.0)
ap.add_argument("--hueco", type=float, default=-1)
a = ap.parse_args()
CUADROS = sorted(Path(a.carpeta).glob("*.jpg"))
T0 = None


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        global T0
        T0 = T0 or time.time()
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.end_headers()
        try:
            while True:
                t = time.time() - T0
                if a.hueco >= 0 and a.hueco <= t < a.hueco + 4.5:
                    time.sleep(0.05)
                    continue
                jpg = CUADROS[min(int(t * a.ritmo), len(CUADROS) - 1)].read_bytes()
                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpg)
                                 + jpg + b"\r\n")
                time.sleep(1.0 / a.fps)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass


print(f"[stream falso] {len(CUADROS)} cuadros en http://127.0.0.1:{a.puerto}/stream", flush=True)
ThreadingHTTPServer(("127.0.0.1", a.puerto), H).serve_forever()
