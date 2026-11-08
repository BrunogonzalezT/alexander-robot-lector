from __future__ import annotations

import math
import cv2
import numpy as np

from . import keypoints as K
from .pose.base import PersonPose

C_FACE = (60, 200, 255)     # BGR
C_ARM = (90, 220, 90)
C_BODY = (230, 160, 60)
C_TXT = (255, 255, 255)


def _color(i):
    if i <= 4:
        return C_FACE
    if i in (7, 8, 9, 10):
        return C_ARM
    return C_BODY


def draw_person(img, p: PersonPose, thr: float = 0.4, main: bool = True):
    kp = p.kpts
    x1, y1, x2, y2 = p.box.astype(int)
    cv2.rectangle(img, (x1, y1), (x2, y2), (200, 200, 200) if main else (90, 90, 90), 1)
    for a, b in K.SKELETON:
        if kp[a, 2] >= thr and kp[b, 2] >= thr:
            cv2.line(img, tuple(kp[a, :2].astype(int)), tuple(kp[b, :2].astype(int)), _color(b), 2, cv2.LINE_AA)
    for i in K.UPPER_BODY + [K.L_HIP, K.R_HIP]:
        if kp[i, 2] >= thr:
            c = tuple(kp[i, :2].astype(int))
            r = 6 if i in (K.L_WRIST, K.R_WRIST) else 4
            cv2.circle(img, c, r, _color(i), -1, cv2.LINE_AA)
            cv2.circle(img, c, r, (0, 0, 0), 1, cv2.LINE_AA)


def _fmt(v, nd=2):
    return "--" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:.{nd}f}"


def draw_hud(img, feats: dict, label_name: str, infer_ms: float, fps_eff: float, backend: str):
    lines = [
        f"{backend}  inferencia {infer_ms:.0f} ms  |  {fps_eff:.1f} fps",
        f"ETIQUETA: {label_name}",
        f"presente {int(feats.get('present', 0))}  personas {int(feats.get('n_persons', 0))}  cara {_fmt(feats.get('n_face_pts'), 0)}/5",
        f"pitch cabeza {_fmt(feats.get('head_pitch_deg'), 0)} deg   cuello {_fmt(feats.get('neck_fwd_deg'), 0)} deg",
        f"munecas {_fmt(feats.get('n_wrists'), 0)}  adelante {_fmt(feats.get('wrist_fwd'))}  mano-cara {_fmt(feats.get('wrist_nose_dist'))}",
        f"movimiento cabeza {_fmt(feats.get('motion_head'), 3)}  brazos {_fmt(feats.get('motion_arms'), 3)}",
    ]
    h = 20 * len(lines) + 10
    overlay = img.copy()
    cv2.rectangle(overlay, (0, 0), (img.shape[1], h), (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.55, img, 0.45, 0, img)
    for i, t in enumerate(lines):
        cv2.putText(img, t, (8, 20 + 20 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (80, 230, 255) if i == 1 else C_TXT, 1, cv2.LINE_AA)
    return img
