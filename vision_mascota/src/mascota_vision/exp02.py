"""Experimento 02 (contexto 7.7): guion, etiquetas, columnas del CSV y procesamiento por cuadro.

Lo comparten `record_exp02.py` (en vivo) y `replay_frames.py` (carpeta de cuadros, PC o
placa) para que ambos calculen EXACTAMENTE lo mismo y sus CSV se puedan comparar.

Privacidad (RNF-06): el CSV solo lleva números (rasgos, puntos clave normalizados,
detecciones). Las imágenes solo se guardan con --save-frames.
"""
from __future__ import annotations

import math
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import keypoints as K
from .detector import COCO_BOOK, COCO_PHONE, detectar_vistas
from .features import FeatureExtractor
from .window import BASE_FEATURES, DEFAULT_PARAMS, WindowParams, book_hit, book_like_phone, phone_hit

# Etiquetas por teclado (contexto 7.7)
ETIQUETAS = {
    "l": "leyendo",
    "c": "celular",
    "m": "mirando_fuera",
    "a": "ausente",
    "s": "sin_libro",
    "x": "descartar",
}


@dataclass(frozen=True)
class Paso:
    dur_s: float
    etiqueta: str          # clave de ETIQUETAS
    nombre: str
    instruccion: str       # lo que lee el participante en pantalla


# Guion de ~11 min (contexto 7.7). El paso 1 es la calibración.
GUION = [
    Paso(90, "l", "calibracion", "Lee tu libro con calma"),
    Paso(180, "l", "lectura_1", "Sigue leyendo"),
    Paso(30, "c", "celular", "Toma tu celular y úsalo"),
    Paso(120, "l", "lectura_2", "Deja el celular y vuelve a leer"),
    Paso(30, "m", "mirando_fuera", "Voltea a un lado y platica"),
    Paso(60, "l", "libro_en_manos", "Lee con el libro sostenido en las manos"),
    Paso(40, "a", "ausente", "Levántate y sal de la vista"),
    Paso(60, "l", "lectura_3", "Regresa y lee"),
    Paso(30, "s", "sin_libro", "Cierra el libro y apártalo"),
    Paso(60, "l", "lectura_4", "Abre el libro y lee hasta el final"),
]

PARTICIPANTE_RE = re.compile(r"^P\d{2}\Z")    # \Z: no acepta "P01\n"

HEAD_FEATURES = list(BASE_FEATURES)        # los 8 rasgos de cabeza (contexto 7.4)
DET_COLS = [f"{p}_{c}" for p in ("book", "phone") for c in ("conf", "x1", "y1", "x2", "y2", "vista")]
KP_COLS = [f"{n}_{c}" for n in K.NAMES for c in ("x", "y", "c")]
COLUMNS = (["t", "ts", "frame", "paso", "paso_nombre", "t_paso", "etiqueta_guion", "etiqueta",
            "corregida", "present", "n_persons", "det_score"] + HEAD_FEATURES + DET_COLS
           + ["pose_ms", "det_ms"] + KP_COLS)


class Etiquetador:
    """Etiqueta actual a partir del guion (o modo libre) + correcciones por teclado.

    - Guion: la corrección dura hasta que empieza el siguiente paso, o hasta `g`.
    - Libre: todo es `l`; la corrección dura hasta otra tecla (`l` o `g` regresan).
    - Pausa (ESPACIO): el reloj del guion se detiene y todo se etiqueta `x`.
    """

    def __init__(self, guion: list[Paso] | None):
        self.guion = guion
        self.override: str | None = None
        self.pausado = False
        self._t_activo = 0.0               # segundos de guion transcurridos (sin pausas)
        self._t_ultimo: float | None = None
        self._paso_override = -1

    def avanzar(self, now: float):
        if self._t_ultimo is not None and not self.pausado:
            self._t_activo += now - self._t_ultimo
        self._t_ultimo = now

    @property
    def t_activo(self) -> float:
        return self._t_activo

    def paso(self) -> tuple[int, Paso | None, float]:
        """(índice 0.., paso, segundos dentro del paso). Índice = len(guion) al terminar."""
        if self.guion is None:
            return 0, None, self._t_activo
        t = self._t_activo
        for i, p in enumerate(self.guion):
            if t < p.dur_s:
                return i, p, t
            t -= p.dur_s
        return len(self.guion), None, t

    @property
    def terminado(self) -> bool:
        return self.guion is not None and self.paso()[0] >= len(self.guion)

    def etiqueta_guion(self) -> str:
        if self.guion is None:
            return "l"
        _, p, _ = self.paso()
        return p.etiqueta if p else "x"

    def tecla(self, k: str):
        if k == " ":
            self.pausado = not self.pausado
        elif k == "g":
            self.override = None
        elif k in ETIQUETAS:
            self.override = k
            self._paso_override = self.paso()[0]

    def etiqueta(self) -> tuple[str, str, bool]:
        """(etiqueta_guion, etiqueta_final, corregida)."""
        g = self.etiqueta_guion()
        if self.guion is not None and self.override is not None and self._paso_override != self.paso()[0]:
            self.override = None            # empezó otro paso: se vuelve al guion
        if self.pausado:
            return g, "x", g != "x"
        e = self.override or g
        return g, e, e != g


def _box_norm(d, w: int, h: int):
    if d is None:
        return ["0.000", "", "", "", "", ""]
    x1, y1, x2, y2 = d.box
    cl = lambda v, s: min(1.0, max(0.0, float(v) / s))   # noqa: E731
    return [f"{d.score:.3f}", f"{cl(x1, w):.4f}", f"{cl(y1, h):.4f}", f"{cl(x2, w):.4f}",
            f"{cl(y2, h):.4f}", d.vista]


def _fmt(v):
    if isinstance(v, (float, np.floating)):      # np.float32 no es subclase de float
        return "" if math.isnan(v) else f"{float(v):.4f}"
    if isinstance(v, np.integer):
        return int(v)
    return v


class Procesador:
    """Pose + rasgos + detector sobre un cuadro. Con estado (motion_head usa el cuadro previo)."""

    def __init__(self, pose, detector=None, kpt_thr: float = 0.4, zona: bool = True):
        self.pose, self.det, self.zona = pose, detector, zona
        self.fx = FeatureExtractor(kpt_thr)

    def __call__(self, frame) -> dict:
        t0 = time.perf_counter()
        people = self.pose.infer(frame)
        pose_ms = (time.perf_counter() - t0) * 1000
        feats, person = self.fx(people)
        dets, det_ms = [], 0.0
        if self.det is not None:
            t0 = time.perf_counter()
            dets = detectar_vistas(self.det, frame, person, zona=self.zona)
            det_ms = (time.perf_counter() - t0) * 1000
        best = {}
        for cls in (COCO_BOOK, COCO_PHONE):
            ds = [d for d in dets if d.cls == cls]
            best[cls] = max(ds, key=lambda d: d.score) if ds else None
        return {"feats": feats, "person": person, "people": people, "dets": dets,
                "book": best[COCO_BOOK], "phone": best[COCO_PHONE],
                "pose_ms": pose_ms, "det_ms": det_ms, "shape": frame.shape}

    @staticmethod
    def fila(r: dict, t: float, ts: float, frame_idx: int, paso_idx, paso_nombre, t_paso,
             e_guion, e_final, corregida) -> list:
        h, w = r["shape"][:2]
        f = r["feats"]
        vals = [f"{t:.3f}", f"{ts:.3f}", frame_idx, paso_idx, paso_nombre,
                "" if t_paso is None else f"{t_paso:.1f}", e_guion, e_final, int(bool(corregida)),
                _fmt(f["present"]), _fmt(f["n_persons"]), _fmt(f["det_score"])]
        vals += [_fmt(f[k]) for k in HEAD_FEATURES]
        vals += _box_norm(r["book"], w, h) + _box_norm(r["phone"], w, h)
        vals += [f"{r['pose_ms']:.1f}", f"{r['det_ms']:.1f}"]
        p = r["person"]
        if p is None:
            vals += [""] * len(KP_COLS)
        else:
            for x, y, c in p.kpts:
                vals += [f"{x / w:.4f}", f"{y / h:.4f}", f"{c:.3f}"]
        return vals


def git_info(path: Path) -> dict:
    """Hash del commit y si hay cambios sin commit (para el JSON de metadatos)."""
    def run(*args):
        try:
            return subprocess.run(["git", "-C", str(path), *args], capture_output=True,
                                  text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    h = run("rev-parse", "--short", "HEAD")
    return {"hash": h or None, "dirty": bool(run("status", "--porcelain", "--", ".")) if h else None}


def hits_from_row(row: dict, p: WindowParams = DEFAULT_PARAMS) -> tuple[bool, bool]:
    """(celular, libro) de una fila del CSV de exp02 (cajas normalizadas 0-1). Mismas reglas
    que `window.hits_from_dets` en vivo."""
    def f(k):
        try:
            return float(row.get(k))
        except (TypeError, ValueError):
            return math.nan
    if row.get("dets") is not None:            # grabado con mascota_vivo: todas las cajas, como en vivo
        phone = book = False
        for c in filter(None, row["dets"].split("|")):
            cls, conf, x1, y1, x2, y2, _ = c.split(":")
            conf = float(conf)
            area = max(0.0, float(x2) - float(x1)) * max(0.0, float(y2) - float(y1))
            if cls == "p":
                phone = phone or phone_hit(conf, area, p)
                book = book or book_like_phone(conf, area, p)
            else:
                book = book or book_hit(conf, p)
        return phone, book
    area = (f("phone_x2") - f("phone_x1")) * (f("phone_y2") - f("phone_y1"))
    return (phone_hit(f("phone_conf"), area, p),
            book_hit(f("book_conf"), p) or book_like_phone(f("phone_conf"), area, p))
