"""Detector: decodificación del SSD de X-LINUX-AI (backend stai)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


# ---------------------------------------------------------------- SSD de X-LINUX-AI (backend stai, 26 nov)
def test_decode_ssd_indices_y_cajas():
    from mascota_vision.detector import COCO_BOOK, COCO_PHONE, decode_ssd
    n = 5
    sc = np.zeros((n, 81), np.float16)
    sc[0, COCO_PHONE + 1] = 0.9          # columna 68 del SSD = "cell phone" (la 0 es el fondo)
    sc[1, COCO_BOOK + 1] = 0.6           # columna 74 = "book"
    sc[2, 1] = 0.99                      # persona: no es clase de interés
    sc[3, COCO_PHONE + 1] = 0.85         # duplicado del celular: lo quita el NMS
    anc = np.tile(np.array([0.25, 0.25, 0.5, 0.5], np.float16), (n, 1))
    enc = np.zeros((n, 4), np.float16)
    enc[1] = [0.0, 0.0, 0.4, 0.4]        # xmax = 0.4*0.25 + 0.5 = 0.6
    b, s, c = decode_ssd(sc, enc, anc, conf=0.25, iou=0.5, clases={COCO_BOOK, COCO_PHONE}, size=256)
    got = {int(k): (float(v), bb) for k, v, bb in zip(c, s, b)}
    assert set(got) == {COCO_PHONE, COCO_BOOK} and len(c) == 2
    assert got[COCO_PHONE][0] == pytest.approx(0.9, abs=1e-3)
    assert np.allclose(got[COCO_PHONE][1], [64, 64, 128, 128])
    assert np.allclose(got[COCO_BOOK][1], [64, 64, 0.6 * 256, 0.6 * 256], atol=0.2)


def test_create_detector_stai_existe():
    from mascota_vision import detector as D
    assert D.create_detector.__code__.co_names.count("StaiDetector") == 1


def test_stai_entrega_nchw_contiguo():
    """La NPU lee el búfer de entrada tal cual: un transpose sin copiar le llega como NHWC (28 nov 2026)."""
    import numpy as np
    from mascota_vision.detector import StaiDetector

    class Red:
        def set_input(self, i, x):
            self.x = x

        def run(self):
            pass

        def get_output(self, i):
            return np.zeros((1, 84, 10), np.float32)

    class Info:
        def get_scale(self):
            return 1 / 255

        def get_zero_point(self):
            return -128

    d = object.__new__(StaiDetector)
    d.net, d.in_info, d.out_infos, d.nchw, d.formato = Red(), Info(), [Info()], True, "yolo"
    d.in_dtype = np.dtype(np.int8)
    img = np.zeros((4, 4, 3), np.uint8)
    img[..., 2] = 255                       # BGR: rojo -> canal 0 en RGB
    d._run(img)
    x = d.net.x
    assert x.flags["C_CONTIGUOUS"] and x.shape == (1, 3, 4, 4)
    assert np.frombuffer(x.tobytes(), np.int8)[:16].tolist() == [127] * 16     # primer plano = R
