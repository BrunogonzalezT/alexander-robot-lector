"""Pruebas del decodificador y de los rasgos con datos sintéticos (no requiere cámara)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mascota_vision.pose.base import Letterbox, decode_yolov8_pose, PersonPose  # noqa: E402
from mascota_vision.features import FeatureExtractor  # noqa: E402
from mascota_vision import keypoints as K  # noqa: E402


def _raw_with_person(norm=True):
    raw = np.zeros((56, 1344), np.float32)
    k = 1.0 if norm else 256.0
    raw[0:4, 10] = np.array([0.5, 0.5, 0.4, 0.8]) * k
    raw[4, 10] = 0.9
    raw[0:4, 11] = np.array([0.51, 0.5, 0.4, 0.8]) * k       # duplicado -> NMS
    raw[4, 11] = 0.8
    raw[5 + 3 * K.NOSE: 8 + 3 * K.NOSE, 10] = [0.6 * k, 0.3 * k, 0.95]
    return raw[None]


def test_decode_normalized_and_pixels():
    lb = Letterbox(scale=256 / 640, pad_x=0, pad_y=32, size=256)  # 640x480 -> 256x192 + relleno
    for norm in (True, False):
        out = decode_yolov8_pose(_raw_with_person(norm), lb, conf_thr=0.5)
        assert len(out) == 1, "NMS debería dejar una sola persona"
        p = out[0]
        assert abs(p.kpts[K.NOSE, 0] - 0.6 * 256 / lb.scale) < 1e-3
        assert abs(p.kpts[K.NOSE, 1] - (0.3 * 256 - 32) / lb.scale) < 1e-3


def _profile_person(nose_dy=0.0):
    """Persona de perfil mirando a la derecha: nariz a la derecha de la oreja."""
    kp = np.zeros((17, 3), np.float32)
    kp[K.L_EAR] = [300, 200, 0.9]
    kp[K.NOSE] = [340, 200 + nose_dy, 0.9]
    kp[K.L_EYE] = [330, 192, 0.9]
    kp[K.L_SHOULDER] = [290, 300, 0.9]
    kp[K.L_WRIST] = [420, 330, 0.9]
    return PersonPose(np.array([250, 150, 450, 450], np.float32), 0.9, kp)


def test_features_profile():
    fx = FeatureExtractor()
    f, _ = fx([_profile_person(0)])
    assert f["facing"] == 1.0
    assert abs(f["head_pitch_deg"]) < 1
    assert f["wrist_fwd"] > 0
    f2, _ = fx([_profile_person(30)])          # mira hacia abajo
    assert f2["head_pitch_deg"] > 30
    assert f2["motion_head"] > 0


def test_absent():
    f, p = FeatureExtractor()([])
    assert f["present"] == 0 and p is None


def test_decode_nms_numpy_igual_a_cv2_dnn():
    """El NMS en numpy (la placa no tiene cv2.dnn) da lo mismo que NMSBoxesBatched."""
    import cv2
    import numpy as np
    import pytest
    from mascota_vision.detector import decode
    if not hasattr(cv2, "dnn"):
        pytest.skip("cv2.dnn no disponible")
    rng = np.random.default_rng(1)
    for _ in range(20):
        n = 300
        raw = np.zeros((84, n), np.float32)
        raw[0:2] = rng.uniform(0.2, 0.8, (2, n))           # cx, cy normalizados
        raw[2:4] = rng.uniform(0.05, 0.4, (2, n))          # w, h
        for j in range(n):
            raw[4 + rng.choice([0, 67, 73]), j] = rng.uniform(0, 1)
        b, s, c = decode(raw, 0.05, 0.5, size=320)
        # referencia con OpenCV
        bx = raw[:4].T * 320; sc_all = raw[4:].T; cl = sc_all.argmax(1); sc = sc_all[np.arange(n), cl]
        k = sc >= 0.05; bx, sc, cl = bx[k], sc[k], cl[k]
        xywh = np.column_stack([bx[:, 0] - bx[:, 2] / 2, bx[:, 1] - bx[:, 3] / 2, bx[:, 2], bx[:, 3]])
        idx = np.array(cv2.dnn.NMSBoxesBatched(xywh.tolist(), sc.tolist(), cl.tolist(), 0.05, 0.5), int).reshape(-1)
        assert sorted(np.round(s, 5)) == sorted(np.round(sc[idx], 5))
        assert len(b) == len(idx)
