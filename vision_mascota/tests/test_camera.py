"""Pruebas de camera.py sin abrir cámaras: FrameFolder, resolve_source('auto') y open_source(carpeta)."""
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mascota_vision import camera  # noqa: E402
from mascota_vision.camera import FrameFolder, open_source, resolve_source  # noqa: E402


def _img(path: Path, valor: int, size=(48, 64)):
    cv2.imwrite(str(path), np.full((*size, 3), valor, np.uint8))


@pytest.fixture
def carpeta(tmp_path):
    d = tmp_path / "frames"
    d.mkdir()
    _img(d / "000002.jpg", 200)
    _img(d / "000000.png", 10)
    _img(d / "000001.jpeg", 100)
    _img(d / "000003.JPG", 250)                     # extensión en mayúsculas
    (d / "notas.txt").write_text("no soy imagen")
    (d / "meta.json").write_text("{}")
    (d / "000004.bmp").write_bytes(b"BM")             # extensión no admitida
    return d


def test_framefolder_orden_por_nombre_e_ignora_no_imagenes(carpeta):
    ff = FrameFolder(str(carpeta))
    assert len(ff) == 4
    nombres, valores = [], []
    while True:
        ok, img = ff.read()
        if not ok:
            break
        nombres.append(ff.name)
        valores.append(int(np.median(img)))
    assert nombres == ["000000.png", "000001.jpeg", "000002.jpg", "000003.JPG"]
    assert valores[0] == 10 and valores[-1] >= 245
    assert valores == sorted(valores)
    assert ff.read() == (False, None)


def test_framefolder_salta_imagen_corrupta(carpeta):
    (carpeta / "000001b.jpg").write_bytes(b"no es jpeg")
    ff = FrameFolder(str(carpeta))
    leidos = []
    while (r := ff.read())[0]:
        leidos.append(ff.name)
    assert "000001b.jpg" not in leidos and len(leidos) == 4


def test_framefolder_fps_y_interfaz(carpeta):
    ff = FrameFolder(str(carpeta), fps=5.0)
    assert ff.isOpened()
    assert ff.get(cv2.CAP_PROP_FPS) == 5.0
    assert ff.get(cv2.CAP_PROP_FRAME_WIDTH) == 0.0
    ff.release()


def test_framefolder_vacia_error(tmp_path):
    with pytest.raises(RuntimeError):
        FrameFolder(str(tmp_path))


def test_framefolder_sin_imagenes_error(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    (tmp_path / "b.csv").write_text("x")
    with pytest.raises(RuntimeError):
        FrameFolder(str(tmp_path))


# ---------------------------------------------------------------- resolve_source
INTEGRADA = [
    {"dev": "/dev/video0", "name": "Integrated Camera", "index": "0", "removable": "fixed", "usb": "1-8"},
    {"dev": "/dev/video1", "name": "Integrated Camera", "index": "1", "removable": "fixed", "usb": "1-8"},
]
EXTERNA = [
    {"dev": "/dev/video2", "name": "USB Webcam", "index": "0", "removable": "removable", "usb": "3-1"},
    {"dev": "/dev/video3", "name": "USB Webcam", "index": "1", "removable": "removable", "usb": "3-1"},
]


def _sin_sysfs(monkeypatch, cams):
    monkeypatch.setattr(camera, "list_cameras", lambda: [dict(c) for c in cams])


def test_auto_solo_integrada_error(monkeypatch):
    _sin_sysfs(monkeypatch, INTEGRADA)
    with pytest.raises(RuntimeError, match="no hay webcam USB externa"):
        resolve_source("auto")


def test_auto_sin_camaras_error(monkeypatch):
    _sin_sysfs(monkeypatch, [])
    with pytest.raises(RuntimeError, match="ninguna"):
        resolve_source("auto")


def test_auto_integrada_mas_externa(monkeypatch):
    _sin_sysfs(monkeypatch, INTEGRADA + EXTERNA)
    assert resolve_source("auto") == "/dev/video2"


def test_auto_externa_salta_nodo_de_metadatos(monkeypatch):
    cams = INTEGRADA + [dict(EXTERNA[1], dev="/dev/video2"), dict(EXTERNA[0], dev="/dev/video3")]
    _sin_sysfs(monkeypatch, cams)
    assert resolve_source("auto") == "/dev/video3"     # el de index 0, no el primero


def test_fuente_explicita_no_consulta_camaras(monkeypatch):
    def boom():
        raise AssertionError("no debía llamar list_cameras")
    monkeypatch.setattr(camera, "list_cameras", boom)
    for s in ("/dev/video7", "0", "http://192.168.1.5:81/stream", "data/frames"):
        assert resolve_source(s) == s


# ---------------------------------------------------------------- open_source
def test_open_source_carpeta(carpeta, monkeypatch, capsys):
    monkeypatch.setattr(camera.cv2, "VideoCapture",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no debe abrir cámara")))
    cap = open_source(str(carpeta), 640, 480)
    assert isinstance(cap, FrameFolder) and len(cap) == 4
    assert "carpeta de cuadros" in capsys.readouterr().out
    cap2 = open_source(str(carpeta) + "/", 640, 480, verbose=False)
    assert isinstance(cap2, FrameFolder)
    ok, img = cap2.read()
    assert ok and img.shape == (48, 64, 3)


def test_open_source_carpeta_vacia_error(tmp_path):
    with pytest.raises(RuntimeError):
        open_source(str(tmp_path), 640, 480, verbose=False)
