"""Rasgos por fotograma a partir de los 17 puntos clave.

Diseñados para funcionar tanto de FRENTE como de PERFIL. La propuesta B no
necesita que todos sean perfectos: aprende qué rasgos son estables para cada
niño y cada posición de cámara durante la calibración.

Convenciones:
  * Coordenadas de imagen: y crece hacia ABAJO.
  * `facing` = +1 si la persona mira hacia la derecha de la imagen, -1 si a la izquierda.
    Los rasgos "hacia adelante" se multiplican por `facing` para que el signo no
    dependa de qué lado del escritorio esté la cámara.
  * Las distancias se normalizan con `scale` (distancia cabeza-hombros), así no
    dependen de qué tan lejos esté la cámara.
  * Un rasgo que no se puede calcular vale NaN (en el CSV queda vacío).
"""
from __future__ import annotations

import math
import numpy as np

from . import keypoints as K
from .pose.base import PersonPose

NAN = float("nan")

FEATURE_NAMES = [
    "present", "n_persons", "det_score", "scale_px",
    "n_face_pts",        # 0..5 puntos de la cara visibles (giro de cabeza hacia/lejos de la cámara)
    "eye_balance",       # conf ojo izq - ojo der (en perfil cambia al voltear)
    "facing",            # +1 / -1
    "head_pitch_deg",    # ángulo oreja->nariz bajo la horizontal (+ = mirando abajo). Mejor en perfil
    "nose_drop",         # (nariz_y - oreja_y)/scale (+ = nariz más abajo que la oreja)
    "neck_fwd_deg",      # ángulo hombro->oreja respecto a la vertical (+ = cabeza adelantada)
    "head_height",       # (hombros_y - nariz_y)/scale (+ = cabeza por encima de hombros)
    "nose_ear_dx",       # avance horizontal nariz vs oreja, /scale (giro de cabeza en perfil)
    "torso_lean_deg",    # hombro->cadera vs vertical (suele faltar detrás del escritorio)
    "n_wrists",
    "wrist_fwd",         # muñeca más adelantada respecto a hombros, /scale
    "wrist_drop",        # muñeca más baja respecto a hombros, /scale (+ = más abajo)
    "wrist_nose_dist",   # distancia mínima muñeca-nariz, /scale (mano en la cara / celular)
    "motion_head",       # desplazamiento medio de puntos de la cabeza desde el cuadro anterior, /scale
    "motion_arms",       # idem para codos y muñecas
    "motion_all",        # idem para toda la parte superior
    "nose_conf",         # confianza de la nariz (baja al voltear la cabeza)
]

HEAD = [K.NOSE, K.L_EYE, K.R_EYE, K.L_EAR, K.R_EAR]
ARMS = [K.L_ELBOW, K.R_ELBOW, K.L_WRIST, K.R_WRIST]


def pick_main_person(people: list[PersonPose], prev: PersonPose | None) -> PersonPose | None:
    """La persona principal: la más cercana a la anterior, o la de mayor área."""
    if not people:
        return None
    if prev is not None:
        pc = (prev.box[:2] + prev.box[2:]) / 2
        return min(people, key=lambda p: float(np.linalg.norm((p.box[:2] + p.box[2:]) / 2 - pc)) - 1e-6 * p.area)
    return max(people, key=lambda p: p.area)


class FeatureExtractor:
    def __init__(self, kpt_thr: float = 0.4):
        self.kpt_thr = kpt_thr
        self.prev_kpts: np.ndarray | None = None
        self.prev_person: PersonPose | None = None

    # -- helpers ---------------------------------------------------------
    def _vis(self, kp, i) -> bool:
        return kp[i, 2] >= self.kpt_thr

    def _mean(self, kp, idx):
        v = [i for i in idx if self._vis(kp, i)]
        if not v:
            return None
        return kp[v, :2].mean(axis=0)

    # -- main ------------------------------------------------------------
    def __call__(self, people: list[PersonPose]) -> tuple[dict, PersonPose | None]:
        f = {k: NAN for k in FEATURE_NAMES}
        f["n_persons"] = len(people)
        person = pick_main_person(people, self.prev_person)
        self.prev_person = person
        if person is None:
            f["present"] = 0
            self.prev_kpts = None
            return f, None

        kp = person.kpts
        f["present"] = 1
        f["det_score"] = person.score

        head = self._mean(kp, HEAD)
        shoulders = self._mean(kp, [K.L_SHOULDER, K.R_SHOULDER])
        ears = self._mean(kp, [K.L_EAR, K.R_EAR])
        nose = kp[K.NOSE, :2] if self._vis(kp, K.NOSE) else None

        # Escala: distancia cabeza-hombros (estable de frente y de perfil)
        scale = None
        if head is not None and shoulders is not None:
            scale = float(np.linalg.norm(head - shoulders))
        if not scale or scale < 5:
            x1, y1, x2, y2 = person.box
            scale = 0.25 * max(y2 - y1, 1.0)       # respaldo: fracción de la caja
        f["scale_px"] = scale

        f["n_face_pts"] = int(sum(self._vis(kp, i) for i in HEAD))
        f["eye_balance"] = float(kp[K.L_EYE, 2] - kp[K.R_EYE, 2])
        f["nose_conf"] = float(kp[K.NOSE, 2])

        # Hacia dónde mira: nariz respecto a las orejas (o a los hombros)
        ref = ears if ears is not None else shoulders
        facing = 1.0
        if nose is not None and ref is not None and abs(nose[0] - ref[0]) > 1e-3:
            facing = 1.0 if nose[0] > ref[0] else -1.0
        f["facing"] = facing

        if nose is not None and ears is not None:
            dx = (nose[0] - ears[0]) * facing
            dy = nose[1] - ears[1]
            # El ángulo solo es fiable si la nariz está claramente delante de la
            # oreja (vista de perfil o 3/4). De frente dx ~ 0 y el ángulo se
            # dispara: ahí se usa nose_drop en su lugar.
            if abs(dx) / scale >= 0.15:
                f["head_pitch_deg"] = math.degrees(math.atan2(dy, abs(dx)))
            f["nose_drop"] = dy / scale
            f["nose_ear_dx"] = dx / scale

        if ears is not None and shoulders is not None:
            v = ears - shoulders
            f["neck_fwd_deg"] = math.degrees(math.atan2(v[0] * facing, -v[1]))

        if nose is not None and shoulders is not None:
            f["head_height"] = (shoulders[1] - nose[1]) / scale

        hips = self._mean(kp, [K.L_HIP, K.R_HIP])
        if hips is not None and shoulders is not None:
            v = shoulders - hips
            f["torso_lean_deg"] = math.degrees(math.atan2(v[0] * facing, -v[1]))

        wrists = [kp[i, :2] for i in (K.L_WRIST, K.R_WRIST) if self._vis(kp, i)]
        f["n_wrists"] = len(wrists)
        if wrists and shoulders is not None:
            f["wrist_fwd"] = max((w[0] - shoulders[0]) * facing for w in wrists) / scale
            f["wrist_drop"] = max(w[1] - shoulders[1] for w in wrists) / scale
        if wrists and nose is not None:
            f["wrist_nose_dist"] = min(float(np.linalg.norm(w - nose)) for w in wrists) / scale

        # Movimiento entre cuadros (clave para distinguir leer vs. dormir)
        if self.prev_kpts is not None:
            for name, idx in (("motion_head", HEAD), ("motion_arms", ARMS), ("motion_all", K.UPPER_BODY)):
                both = [i for i in idx if self._vis(kp, i) and self.prev_kpts[i, 2] >= self.kpt_thr]
                if both:
                    d = np.linalg.norm(kp[both, :2] - self.prev_kpts[both, :2], axis=1)
                    f[name] = float(d.mean() / scale)
        self.prev_kpts = kp.copy()
        return f, person
