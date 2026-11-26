"""Grabación del experimento 02 desde `mascota_vivo.py --guion exp02` (25 nov 2026).

Graba lo mismo que `record_exp02.py` (columnas de `exp02.COLUMNS` + JSON), pero con el
sistema REAL del robot: pose a 2 fps y detector en un hilo que alterna vistas. Las cajas
de cada fila son las que el sistema usó en ese cuadro (pueden venir de un cuadro anterior;
`det_edad_s` dice hace cuánto).

Columnas extra: `dets` (todas las cajas book/cell phone, para repetir `hits_from_dets`),
`ph_hit`/`bk_hit` (lo que entró a la ventana), el estado publicado (solo en las filas que
cierran ventana) y `marca` (Enter del observador: inicio observable del evento, ver
"Definición de latencia" en decisiones_vision.md).

Privacidad (RNF-06): solo números, nunca imágenes.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from . import guion as G
from .detector import COCO_BOOK, COCO_PHONE
from .exp02 import COLUMNS, ETIQUETAS, GUION, PARTICIPANTE_RE, Procesador, git_info

EXTRA = ["det_edad_s", "dets", "ph_hit", "bk_hit", "estado", "motivo", "d", "thr", "marca"]
ESPERADO = {"l": (("LEYENDO", None),),
            "c": (("NO_LEYENDO", "celular"),),
            "a": (("NO_LEYENDO", "ausente"),),
            "m": (("DUDA", "mirando_fuera"), ("NO_LEYENDO", "mirando_fuera")),
            "s": (("DUDA", "sin_libro"), ("NO_LEYENDO", "sin_libro"))}


def pasos_exp02(prueba_min: float = 0) -> tuple[list[G.Paso], list[str]]:
    """El guion de exp02 como pasos de `guion.py`, más la etiqueta de cada paso.
    `prueba_min` > 0 lo escala a ese total de minutos (solo para probar la herramienta)."""
    k = prueba_min * 60 / sum(p.dur_s for p in GUION) if prueba_min > 0 else 1.0
    return ([G.Paso(p.instruccion.upper(), max(6.0, p.dur_s * k) if prueba_min > 0 else p.dur_s,
                    ESPERADO[p.etiqueta], p.nombre) for p in GUION],
            [p.etiqueta for p in GUION])


def dets_a_texto(dets, shape) -> str:
    """'b:conf:x1:y1:x2:y2:vista|p:...' con cajas normalizadas al cuadro (sin recortar)."""
    h, w = shape[:2]
    out = []
    for d in dets:
        if d.cls in (COCO_BOOK, COCO_PHONE):
            x1, y1, x2, y2 = (float(v) for v in d.box)
            out.append(f"{'b' if d.cls == COCO_BOOK else 'p'}:{d.score:.4f}:{x1 / w:.5f}:{y1 / h:.5f}:"
                       f"{x2 / w:.5f}:{y2 / h:.5f}:{d.vista}")
    return "|".join(out)


def nombre_base(out: Path, participante: str, sesion: str) -> Path:
    """Si ya existe, agrega 'b', 'c'... a la sesión (robot2fpsb), sin '_': split.py trata
    lo que sigue a un '_' como derivado de la sesión y no la dejaría entrar a ajuste."""
    base0 = Path(out) / f"{datetime.now():%Y%m%d}_{participante}_{sesion}"
    base, n = base0, 0
    while base.with_suffix(".csv").exists() or base.with_suffix(".json").exists():
        n += 1
        base = Path(f"{base0}{'bcdefghijklmnopqrstuvwxyz'[n - 1]}")
    return base


def md5_codigo(root: Path) -> dict[str, str]:
    """La placa no tiene git: así queda constancia de con qué código se grabó."""
    archivos = sorted((root / "src" / "mascota_vision").glob("*.py")) + [root / "scripts" / "mascota_vivo.py"]
    return {f.name: hashlib.md5(f.read_bytes()).hexdigest() for f in archivos if f.exists()}


class Marcas(threading.Thread):
    """Lee Enter de la terminal. Cada Enter = (hora, texto opcional)."""

    def __init__(self, entrada=None, reloj=time.time):
        super().__init__(daemon=True)
        self.entrada, self.reloj = entrada or sys.stdin, reloj
        self._cola, self._lock = [], threading.Lock()

    def run(self):
        try:
            for linea in self.entrada:
                texto = linea.strip()
                with self._lock:
                    self._cola.append((self.reloj(), texto))
                print("   [x: anulé las marcas de este paso; marca de nuevo]" if texto.lower() == "x"
                      else "   [nota]" if texto.startswith("#") else "   [marca]", flush=True)
        except (OSError, ValueError):
            pass

    def nuevas(self) -> list[tuple[float, str]]:
        with self._lock:
            out, self._cola = self._cola, []
        return out


class GrabadorExp02:
    def __init__(self, out: Path, root: Path, meta: dict, participante: str, sesion: str,
                 pasos, etiquetas, marcas: Marcas | None = None):
        if not PARTICIPANTE_RE.match(participante):
            raise ValueError("--participante debe ser P01, P02... (id anónimo, sin nombres)")
        if not sesion.isalnum():        # el split solo reconoce AAAAMMDD_Pnn_<alfanumérico>
            raise ValueError("--sesion: solo letras y números (p. ej. robot2fps)")
        self.pasos, self.etiquetas, self.marcas = pasos, etiquetas, marcas
        self.t0s = G.inicios(pasos)
        Path(out).mkdir(parents=True, exist_ok=True)
        base = nombre_base(out, participante, sesion)
        self.csv_path, self.json_path = Path(f"{base}.csv"), Path(f"{base}.json")
        self.n, self.ts0, self.ts1 = 0, None, None
        self.lista_marcas: list[dict] = []
        self.meta = {"experimento": "exp02", "participante": participante, "sesion": sesion,
                     "herramienta": "mascota_vivo --guion exp02",
                     "inicio": datetime.now().isoformat(timespec="seconds"), "fin": None,
                     **meta, "git": git_info(root), "codigo_md5": md5_codigo(root),
                     "guion": [p.__dict__ for p in GUION], "etiquetas": ETIQUETAS,
                     "save_frames": False, "cajas": "normalizadas 0-1 al cuadro (x1, y1, x2, y2)",
                     "columnas": COLUMNS + EXTRA}
        self._guardar_meta()
        self.fh = open(self.csv_path, "w", newline="")
        self.w = csv.writer(self.fh)
        self.w.writerow(COLUMNS + EXTRA)

    def _guardar_meta(self):
        tmp = Path(f"{self.json_path}.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.meta, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        tmp.replace(self.json_path)

    def paso(self, t: float) -> int | None:
        return G.paso_en(max(0.0, t), self.pasos)

    def fila(self, ts: float, t0: float, shape, feats, person, dets, ph, bk, pose_ms, det_ms,
             det_edad, est, en_pausa: bool):
        """`t0` = hora de inicio de la sesión. Devuelve False si el cuadro ya es del fin del guion."""
        t = ts - t0
        i = self.paso(t)
        if i is None:
            return False
        marca = 0
        for hora, texto in (self.marcas.nuevas() if self.marcas else []):
            j = self.paso(hora - t0)
            self.lista_marcas.append({"t": round(hora - t0, 2), "paso": None if j is None else j + 1,
                                      "t_paso": None if j is None else round(hora - t0 - self.t0s[j], 2),
                                      "texto": texto})
            marca = 1
        mejor = {}
        for cls in (COCO_BOOK, COCO_PHONE):
            ds = [d for d in dets if d.cls == cls]
            mejor[cls] = max(ds, key=lambda d: d.score) if ds else None
        g = self.etiquetas[i]
        e = "x" if en_pausa else g           # gesto del servo: no se evalúa
        r = {"feats": feats, "person": person, "book": mejor[COCO_BOOK], "phone": mejor[COCO_PHONE],
             "pose_ms": pose_ms, "det_ms": det_ms, "shape": shape}
        base = Procesador.fila(r, t, ts, self.n, i + 1, self.pasos[i].corto,
                               max(0.0, t - self.t0s[i]), g, e, e != g)
        b = lambda v: "" if v is None else int(v)                                     # noqa: E731
        self.w.writerow(base + ["" if det_edad is None else f"{det_edad:.2f}", dets_a_texto(dets, shape), b(ph), b(bk)]
                        + (["", "", "", ""] if est is None else [est.estado, est.motivo or "", est.d, est.thr])
                        + [marca])
        if self.n % 10 == 0:
            self.fh.flush()
        self.n += 1
        self.ts0 = ts if self.ts0 is None else self.ts0
        self.ts1 = ts
        return True

    def cerrar(self, fin_por: str, extra: dict | None = None):
        # fsync: en P04 (23 nov) se perdió el final del CSV al apagar la placa sin sync.
        self.fh.flush()
        os.fsync(self.fh.fileno())
        self.fh.close()
        dur = (self.ts1 - self.ts0) if self.n > 1 else 0.0
        fps = round((self.n - 1) / dur, 3) if dur > 0 else None
        obj = self.meta.get("fps_objetivo") or 2.0
        self.meta.update({"fin": datetime.now().isoformat(timespec="seconds"), "fin_por": fin_por,
                          "interrumpida": fin_por != "guion", "filas": self.n, "duracion_s": round(dur, 1),
                          "fps_real": fps, "fps_bajo": bool(fps is not None and fps < 0.9 * obj),
                          "marcas": self.lista_marcas, **(extra or {})})
        self._guardar_meta()
        try:                                  # que el directorio también llegue a la SD
            d = os.open(self.csv_path.parent, os.O_RDONLY)
            os.fsync(d)
            os.close(d)
        except OSError:
            pass
        print(f"[exp02] {self.csv_path}\n[exp02] {self.n} filas, {dur:.0f} s, {fps} fps, "
              f"{len(self.lista_marcas)} marcas, fin: {fin_por}"
              f"{' (INTERRUMPIDA)' if fin_por != 'guion' else ''}")
        if self.meta["fps_bajo"]:
            print(f"[!] fps real {fps} < 90 % de {obj}: revisar antes de usar la sesión")
