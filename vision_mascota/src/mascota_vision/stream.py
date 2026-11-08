"""Visor MJPEG por HTTP para cuando la placa no tiene pantalla.
Abre http://IP_DE_LA_PLACA:8080 desde el navegador de tu PC.

SOLO PARA DESARROLLO en tu red local: transmite imagen en vivo.
El producto final no debe incluir esto (RNF-06: el video no sale del sistema)."""
from __future__ import annotations

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

PAGE = b"""<!doctype html><html><head><meta charset="utf-8"><title>Mascota vision</title>
<style>body{background:#111;color:#ddd;font-family:sans-serif;margin:16px}img{max-width:100%}</style>
</head><body><h3>Robot Mascota - experimento de pose</h3><img src="/stream"></body></html>"""


class MjpegServer:
    def __init__(self, port: int = 8080, host: str = "0.0.0.0", quality: int = 70):
        self._jpg = None
        self._cond = threading.Condition()
        self.quality = quality
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(PAGE)
                    return
                if self.path != "/stream":
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                try:
                    while True:
                        with server._cond:
                            server._cond.wait(timeout=5)
                            jpg = server._jpg
                        if jpg is None:
                            continue
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.httpd = ThreadingHTTPServer((host, port), Handler)
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        print(f"[stream] visor en http://<ip-de-este-equipo>:{port}  (solo desarrollo)")

    def publish(self, img):
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, self.quality])
        if ok:
            with self._cond:
                self._jpg = buf.tobytes()
                self._cond.notify_all()

    def close(self):
        self.httpd.shutdown()
