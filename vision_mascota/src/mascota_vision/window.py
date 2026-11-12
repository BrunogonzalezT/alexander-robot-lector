"""Ventanas deslizantes de 10 s sobre los rasgos por cuadro.

Cada `hop_s` segundos se resume la última ventana en un vector robusto (mediana
de cada rasgo) más fracciones de presencia/muñecas/celular/libro. La mediana hace que
un par de cuadros con pose mala no muevan la ventana.

V5 (exp02, 9 nov 2026): las reglas por cuadro viven aquí (`WindowParams`, `present_hit`,
`phone_hit`, `book_hit`) para que el sistema en vivo y el análisis de los CSV usen
exactamente las mismas:
  * presencia = hay persona Y se ve al menos un punto de la cara. Una persona de pie al
    fondo o de espaldas sale como "persona" sin cara; con eso el paso `ausente` de P01
    pasó de 18 % a 91 % de ventanas detectadas, sin ausencias falsas en los demás pasos.
  * celular = confianza >= 0.25 Y caja entre 2 % y 8 % del cuadro. El libro sostenido se
    detecta como "cell phone" con cajas de 10-50 %; el celular en la mano mide 3-6 %; un
    celular quieto sobre la mesa (o un reflejo) mide ~1 % y no cuenta (P03, 12 nov).
  * libro = confianza >= 0.10. Solo evidencia: con la cámara horizontal falta en lecturas
    enteras (P02 calibración: 0 %), así que no puede ser requisito.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np

# Rasgos candidatos para la línea base (la calibración descarta los que casi no
# se ven con esa posición de cámara; p. ej. head_pitch_deg de frente).
BASE_FEATURES = [
    "head_pitch_deg",    # cabeza arriba/abajo (perfil y 3/4)
    "nose_drop",         # cabeza arriba/abajo (sirve también de frente)
    "head_height",       # cabeza baja respecto a los hombros
    "nose_ear_dx",       # giro de cabeza
    "eye_balance",       # giro de cabeza (un ojo se deja de ver)
    "n_face_pts",        # giro fuerte: se pierden puntos de la cara
    "nose_conf",         # confianza de la nariz: baja al voltear
    "motion_head",       # quietud (dormido) o mucho movimiento
]


@dataclass(frozen=True)
class WindowParams:
    """Umbrales por cuadro (ajustados con exp02 P01-P04 = conjunto de ajuste, 12 nov 2026)."""
    min_face_pts: int = 1          # presencia: puntos de la cara visibles (conf >= kpt_thr)
    phone_conf: float = 0.25
    phone_max_area: float = 0.08   # área de la caja / área del cuadro; más grande = libro
    book_conf: float = 0.10
    phone_min_area: float = 0.02   # más chico = celular sobre la mesa o falso


DEFAULT_PARAMS = WindowParams()


@dataclass
class WindowSummary:
    t: float                         # fin de la ventana (s)
    n_frames: int
    present_frac: float              # presencia con cara (ver present_hit)
    wrist_frac: float
    phone_frac: float                # sobre los cuadros en los que corrió el detector
    x: np.ndarray                    # mediana de BASE_FEATURES (NaN si no hay datos)
    coverage: np.ndarray             # fracción de cuadros con dato válido por rasgo
    book_frac: float = 0.0
    extra: dict = field(default_factory=dict)


def _num(v) -> float:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return math.nan
    return v


def present_hit(feats: dict, p: WindowParams = DEFAULT_PARAMS) -> bool:
    """Persona presente para la mascota: detectada y con la cara (parcialmente) visible."""
    if _num(feats.get("present")) != 1:
        return False
    n = _num(feats.get("n_face_pts"))
    return not math.isnan(n) and n >= p.min_face_pts


def phone_hit(conf, area, p: WindowParams = DEFAULT_PARAMS) -> bool:
    """Celular en este cuadro. `area` = fracción del cuadro que ocupa la caja (NaN = sin caja)."""
    conf, area = _num(conf), _num(area)
    return conf >= p.phone_conf and not math.isnan(area) and p.phone_min_area <= area < p.phone_max_area


def book_hit(conf, p: WindowParams = DEFAULT_PARAMS) -> bool:
    return _num(conf) >= p.book_conf


def book_like_phone(conf, area, p: WindowParams = DEFAULT_PARAMS) -> bool:
    """Caja de "cell phone" demasiado grande para ser celular: es un libro sostenido."""
    conf, area = _num(conf), _num(area)
    return conf >= p.phone_conf and not math.isnan(area) and area >= p.phone_max_area


def hits_from_dets(dets, shape, p: WindowParams = DEFAULT_PARAMS) -> tuple[bool, bool]:
    """(celular, libro) a partir de una lista de `detector.Detection` (cajas en píxeles)."""
    from .detector import COCO_BOOK, COCO_PHONE
    h, w = shape[:2]
    phone = book = False
    for d in dets:
        if d.cls == COCO_PHONE:
            x1, y1, x2, y2 = d.box
            area = max(0.0, x2 - x1) * max(0.0, y2 - y1) / float(w * h)
            phone = phone or phone_hit(d.score, area, p)
            book = book or book_like_phone(d.score, area, p)
        elif d.cls == COCO_BOOK:
            book = book or book_hit(d.score, p)
    return phone, book


class WindowAggregator:
    """Acumula cuadros y entrega un resumen cada `hop_s` segundos."""

    def __init__(self, window_s: float = 10.0, hop_s: float = 2.0, features=BASE_FEATURES,
                 params: WindowParams = DEFAULT_PARAMS):
        self.window_s = window_s
        self.hop_s = hop_s
        self.features = list(features)
        self.params = params
        self.buf: deque = deque()
        self._next_emit: float | None = None

    def reset(self):
        """Vacía la ventana (tras una pausa: no mezclar cuadros de antes y después)."""
        self.buf.clear()
        self._next_emit = None

    @staticmethod
    def frame_vector(feats: dict, features=BASE_FEATURES) -> np.ndarray:
        return np.array([_num(feats.get(k)) for k in features], dtype=float)

    def push(self, t: float, feats: dict, phone: bool | None = None,
             book: bool | None = None) -> WindowSummary | None:
        """`phone`/`book`: si hubo detección en este cuadro (ya con `phone_hit`/`book_hit`),
        o None si el detector no corrió (ese cuadro no cuenta en el denominador)."""
        raw = _num(feats.get("present")) == 1
        present = present_hit(feats, self.params)
        n_wr = _num(feats.get("n_wrists"))
        self.buf.append((t, present, (n_wr > 0) if present and not math.isnan(n_wr) else False,
                         None if phone is None else bool(phone),
                         None if book is None else bool(book),
                         self.frame_vector(feats, self.features), raw))
        while self.buf and self.buf[0][0] < t - self.window_s:
            self.buf.popleft()
        if self._next_emit is None:
            self._next_emit = t + self.hop_s
        if t < self._next_emit:
            return None
        self._next_emit += self.hop_s
        if self._next_emit < t:
            self._next_emit = t + self.hop_s
        return self.summary(t)

    def summary(self, t: float) -> WindowSummary:
        n = len(self.buf)
        pres = np.array([b[1] for b in self.buf], bool)
        wr = np.array([b[2] for b in self.buf], bool)
        ph = [b[3] for b in self.buf if b[3] is not None]
        bk = [b[4] for b in self.buf if b[4] is not None]
        raw = np.array([b[6] for b in self.buf], bool)
        X = np.array([b[5] for b in self.buf])[pres] if pres.any() else np.empty((0, len(self.features)))
        if len(X):
            valid = ~np.isnan(X)
            cov = valid.mean(axis=0)
            with np.errstate(all="ignore"):
                x = np.array([np.median(X[valid[:, j], j]) if valid[:, j].any() else math.nan
                              for j in range(X.shape[1])])
        else:
            cov = np.zeros(len(self.features))
            x = np.full(len(self.features), math.nan)
        return WindowSummary(
            t=t, n_frames=n,
            present_frac=float(pres.mean()) if n else 0.0,
            wrist_frac=float(wr[pres].mean()) if pres.any() else 0.0,
            phone_frac=float(np.mean(ph)) if ph else 0.0,
            book_frac=float(np.mean(bk)) if bk else 0.0,
            x=x, coverage=cov,
            extra={"present_raw_frac": float(raw.mean()) if n else 0.0,
                   "n_det": len(ph),
                   "span_s": float(self.buf[-1][0] - self.buf[0][0]) if n else 0.0},
        )
