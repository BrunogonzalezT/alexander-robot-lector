"""V5: reglas por cuadro (presencia con cara, celular con filtro de área, libro) y fracciones por ventana."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mascota_vision.detector import COCO_BOOK, COCO_PHONE, Detection  # noqa: E402
from mascota_vision.exp02 import hits_from_row  # noqa: E402
from mascota_vision.window import (WindowAggregator, WindowParams, book_hit, hits_from_dets,  # noqa: E402
                                   phone_hit, present_hit)

LEE = {"present": 1, "n_face_pts": 4, "n_wrists": 0, "head_pitch_deg": 10.0}
FONDO = {"present": 1, "n_face_pts": 0}          # persona de espaldas / al fondo: sin cara
NADIE = {"present": 0}


def test_present_hit_requires_face():
    assert present_hit(LEE)
    assert not present_hit(FONDO)
    assert not present_hit(NADIE)
    assert not present_hit({"present": 1, "n_face_pts": float("nan")})
    assert not present_hit({"present": 1, "n_face_pts": 1}, WindowParams(min_face_pts=2))


def test_phone_hit_area_filter():
    assert phone_hit(0.6, 0.05)                   # celular real (~6 % del cuadro)
    assert not phone_hit(0.7, 0.20)               # libro sostenido tomado por celular
    assert not phone_hit(0.2, 0.05)               # confianza baja
    assert not phone_hit(0.5, 0.01)               # celular quieto sobre la mesa (~1 %)
    assert not phone_hit(0.6, float("nan"))       # sin caja
    assert not phone_hit("", "")                  # celdas vacías del CSV
    assert book_hit(0.10) and not book_hit(0.05) and not book_hit("")


def test_hits_from_dets_uses_pixel_area():
    shape = (480, 640, 3)
    cel = Detection(np.array([100, 100, 220, 200.]), 0.5, COCO_PHONE)   # 12000 px = 3.9 %
    libro = Detection(np.array([0, 0, 320, 240.]), 0.7, COCO_PHONE)     # 25 %
    assert hits_from_dets([cel], shape) == (True, False)
    assert hits_from_dets([libro], shape) == (False, True)       # caja grande de "celular" = libro
    assert hits_from_dets([libro, Detection(np.array([0, 0, 1, 1.]), 0.3, COCO_BOOK)], shape) == (False, True)
    assert hits_from_dets([], shape) == (False, False)


def test_hits_from_row_matches_csv_columns():
    row = {"phone_conf": "0.500", "phone_x1": "0.1", "phone_y1": "0.1", "phone_x2": "0.3",
           "phone_y2": "0.4", "book_conf": "0.000"}                       # área 0.06
    assert hits_from_row(row) == (True, False)
    row.update(phone_x2="0.6")                                           # área 0.15 -> libro
    assert hits_from_row(row) == (False, True)
    assert hits_from_row({"phone_conf": "0.000", "phone_x1": "", "book_conf": "0.300"}) == (False, True)


def _run(frames, phones=None, books=None):
    agg = WindowAggregator(window_s=10.0, hop_s=2.0)
    for i, f in enumerate(frames):
        agg.push(i * 0.5, f, None if phones is None else phones[i], None if books is None else books[i])
    return agg.summary(len(frames) * 0.5)        # resumen con los 20 cuadros (10 s a 2 fps)


def test_window_presence_counts_only_faces():
    w = _run([LEE] * 10 + [FONDO] * 10)
    assert math.isclose(w.present_frac, 0.5)
    assert math.isclose(w.extra["present_raw_frac"], 1.0)
    assert w.x[0] == 10.0                         # la mediana solo usa cuadros con cara


def test_window_det_fracs_ignore_frames_without_detector():
    n = 20
    phones = [True, False, None, None] * 5        # el detector corrió en 10 de 20 cuadros
    books = [None] * n
    w = _run([LEE] * n, phones, books)
    assert math.isclose(w.phone_frac, 0.5)
    assert w.extra["n_det"] == 10
    assert w.book_frac == 0.0                     # nunca corrió: 0, no NaN


def test_window_book_frac():
    w = _run([LEE] * 20, [False] * 20, [True] * 5 + [False] * 15)
    assert math.isclose(w.book_frac, 0.25)
