"""Captura con un hilo que siempre guarda el fotograma MÁS RECIENTE.

Así, aunque procesemos a 2 fps, nunca analizamos un cuadro viejo que se quedó
en el búfer de la cámara (problema típico con OpenCV + webcams USB).

Para cámaras (/dev/videoN o un índice) se prueban varias formas de abrirlas y
se usa la primera que REALMENTE entregue un cuadro. En la STM32MP257, OpenCV
intenta GStreamer por defecto con rutas /dev/videoN y falla; por eso V4L2 va primero.

Fuente de red (ESP32-CAM): --src http://IP:81/stream. Se lee el MJPEG con un lector
propio (urllib) en vez de cv2.VideoCapture(url) porque OpenCV de la placa puede no
traer FFmpeg. Además el hilo guarda el JPEG crudo y solo se decodifica el cuadro que
se pide en read(): la cámara manda ~10 fps y la visión usa 2, así no se gasta CPU.
"""
from __future__ import annotations

import re
import threading
import time
import urllib.request

import cv2
import numpy as np


def _is_net(src: str) -> bool:
    return src.startswith(("http://", "https://"))


class HttpMjpegCapture:
    """Lector de multipart/x-mixed-replace (MJPEG por HTTP). Entrega JPEG crudo."""

    def __init__(self, url: str, timeout: float = 5.0):
        self.url, self.timeout = url, timeout
        self._resp = None
        self.open()

    def open(self):
        self.release()
        self._resp = urllib.request.urlopen(self.url, timeout=self.timeout)

    def isOpened(self) -> bool:
        return self._resp is not None

    def read_jpeg(self) -> bytes | None:
        """Lee la siguiente parte del multipart usando Content-Length."""
        if self._resp is None:
            return None
        try:
            length = None
            while True:                                  # cabeceras de la parte
                line = self._resp.readline()
                if not line:
                    return None                          # conexión cerrada
                line = line.strip()
                if line.lower().startswith(b"content-length:"):
                    length = int(line.split(b":")[1])
                elif not line and length is not None:
                    break                                # línea vacía: empieza el JPEG
            data = self._resp.read(length)
            return data if len(data) == length else None
        except (OSError, ValueError):
            return None

    def read(self):
        """Interfaz tipo cv2.VideoCapture (decodifica siempre)."""
        jpg = self.read_jpeg()
        if jpg is None:
            return False, None
        img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
        return img is not None, img

    def get(self, prop):
        return 0.0

    def release(self):
        if self._resp is not None:
            try:
                self._resp.close()
            except OSError:
                pass
        self._resp = None


def _is_device(src: str) -> bool:
    return src.isdigit() or src.startswith("/dev/video")


def _device_index(src: str) -> int | None:
    m = re.search(r"(\d+)$", src)
    return int(m.group(1)) if m else None


def _configure(cap, width: int, height: int, mjpg: bool):
    # Tiempo máximo por lectura: sin esto OpenCV espera 10 s por cada intento fallido
    for prop in ("CAP_PROP_READ_TIMEOUT_MSEC", "CAP_PROP_OPEN_TIMEOUT_MSEC"):
        if hasattr(cv2, prop):
            cap.set(getattr(cv2, prop), 3000)
    if mjpg:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))   # menos carga USB
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    # OJO: no se fuerza CAP_PROP_BUFFERSIZE=1. Con algunas webcams UVC deja el
    # flujo atorado ("select() timeout"). El hilo lector ya descarta cuadros viejos.


def _first_frame_ok(cap, tries: int = 4, budget_s: float = 8.0) -> bool:
    if not cap.isOpened():
        return False
    t0 = time.time()
    for _ in range(tries):                      # algunas webcams tardan en entregar el 1er cuadro
        ok, frame = cap.read()
        if ok and frame is not None and frame.size:
            return True
        if time.time() - t0 > budget_s:
            break
        time.sleep(0.1)
    return False


def _candidates(src: str, width: int, height: int):
    """Genera (descripción, fábrica) en orden de preferencia."""
    dev = src if src.startswith("/dev/") else f"/dev/video{src}"
    idx = _device_index(src)
    yield f"V4L2 {dev} MJPG", lambda: (cv2.VideoCapture(dev, cv2.CAP_V4L2), True)
    if idx is not None:
        yield f"V4L2 índice {idx} MJPG", lambda: (cv2.VideoCapture(idx, cv2.CAP_V4L2), True)
        yield f"V4L2 índice {idx} sin MJPG", lambda: (cv2.VideoCapture(idx, cv2.CAP_V4L2), False)
    gst_jpeg = (f"v4l2src device={dev} ! image/jpeg,width={width},height={height} ! "
                "jpegdec ! videoconvert ! video/x-raw,format=BGR ! appsink drop=true max-buffers=1 sync=false")
    gst_raw = (f"v4l2src device={dev} ! videoconvert ! videoscale ! "
               f"video/x-raw,format=BGR,width={width},height={height} ! appsink drop=true max-buffers=1 sync=false")
    yield "GStreamer MJPEG", lambda: (cv2.VideoCapture(gst_jpeg, cv2.CAP_GSTREAMER), None)
    yield "GStreamer RAW", lambda: (cv2.VideoCapture(gst_raw, cv2.CAP_GSTREAMER), None)


def open_source(src: str, width: int, height: int, verbose: bool = True):
    if _is_net(src):
        try:
            cap = HttpMjpegCapture(src)
        except OSError as e:
            raise RuntimeError(f"No pude abrir el stream '{src}': {e}") from e
        if verbose:
            print(f"[cam] stream HTTP: {src}")
        return cap
    if not _is_device(src):                     # archivo de video
        cap = cv2.VideoCapture(src)
        if not cap.isOpened():
            raise RuntimeError(f"No pude abrir el archivo de video '{src}'")
        return cap

    tried = []
    for desc, make in _candidates(src, width, height):
        try:
            cap, mjpg = make()
            if mjpg is not None and cap.isOpened():
                _configure(cap, width, height, mjpg)
            if _first_frame_ok(cap):
                if verbose:
                    print(f"[cam] abierta con: {desc}")
                return cap
            cap.release()
        except cv2.error:
            pass
        tried.append(desc)
    raise RuntimeError(
        f"No pude leer cuadros de '{src}'. Intenté: {', '.join(tried)}.\n"
        "Revisa con:  v4l2-ctl --list-devices   y   v4l2-ctl -d /dev/videoN --list-formats-ext")


class LatestFrameCamera:
    MAX_FAILS = 50          # lecturas fallidas seguidas antes de rendirse (cámaras en vivo)

    def __init__(self, src: str = "0", width: int = 640, height: int = 480):
        self.src = src
        self.cap = open_source(src, width, height)
        self.is_net = _is_net(src)
        self.is_file = not _is_device(src) and not self.is_net
        self._jpeg = None                       # solo fuente de red: JPEG sin decodificar
        self._jpeg_ts = 0.0
        self.reconnects = 0
        self.file_fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
        self._frame = None
        self._ts = 0.0
        self._lock = threading.Lock()
        self._stop = False
        self.ended = False
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()

    def _loop_net(self):
        """Fuente de red: guarda el JPEG más reciente; si se cae, reconecta sin rendirse."""
        while not self._stop:
            jpg = self.cap.read_jpeg()
            if jpg is None:
                self.reconnects += 1
                print(f"[cam] stream cortado, reconectando ({self.reconnects})")
                time.sleep(1.0)
                try:
                    self.cap.open()
                except OSError:
                    pass
                continue
            with self._lock:
                self._jpeg, self._jpeg_ts = jpg, time.time()

    def _decode_pending(self):
        """Decodifica el JPEG pendiente (llamar con el lock tomado)."""
        if self._jpeg is not None:
            img = cv2.imdecode(np.frombuffer(self._jpeg, np.uint8), cv2.IMREAD_COLOR)
            if img is not None:
                self._frame, self._ts = img, self._jpeg_ts
            self._jpeg = None

    def _loop(self):
        if self.is_net:
            return self._loop_net()
        fails = 0
        while not self._stop:
            ok, frame = self.cap.read()
            if not ok or frame is None:
                fails += 1
                if self.is_file or fails >= self.MAX_FAILS:
                    self.ended = True
                    break
                time.sleep(0.02)
                continue
            fails = 0
            with self._lock:
                self._frame, self._ts = frame, time.time()
            if self.is_file:                     # simular tiempo real con un video
                time.sleep(1.0 / self.file_fps)

    def read(self, timeout: float = 3.0):
        """Regresa (frame, timestamp) del cuadro más reciente."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            with self._lock:
                self._decode_pending()
                if self._frame is not None:
                    return self._frame.copy(), self._ts
            if self.ended:
                break
            time.sleep(0.01)
        return None, 0.0

    @property
    def resolution(self):
        with self._lock:
            self._decode_pending()
            if self._frame is not None:
                h, w = self._frame.shape[:2]
                return w, h
        return (int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))

    def close(self):
        self._stop = True
        self._t.join(timeout=1.0)
        self.cap.release()
