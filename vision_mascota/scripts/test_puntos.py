#!/usr/bin/env python3
"""¿Los puntos negros del OV5640 afectan a la visión?

Toma N capturas de /capture de la ESP32-CAM (solo en memoria, nunca a disco: RNF-06),
borra los puntos interpolando entre la fila de arriba y la de abajo, y corre pose,
rasgos y detector dos veces por cuadro: tal cual y reparado. Imprime las diferencias.

Los puntos: guiones oscuros de 1 fila en columnas fijas, cada 16 filas (y % 16 == 7).
Las columnas se aprenden de los propios cuadros (las que repiten el patrón).

    python3 scripts/test_puntos.py --n 40 --url http://192.168.50.10/capture
"""
from __future__ import annotations

import argparse
import math
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mascota_vision.detector import create_detector, detectar_vistas, resumen  # noqa: E402
from mascota_vision.features import FeatureExtractor  # noqa: E402
from mascota_vision.pose import create_backend  # noqa: E402

FASE = 7          # fila dentro del bloque de 16 donde caen los puntos
UMBRAL = 30       # cuánto más oscuro que sus vecinos horizontales para contar como punto
RASGOS = ["n_face_pts", "nose_drop", "head_pitch_deg", "neck_fwd_deg", "head_height", "nose_ear_dx"]


def capturar(url: str) -> np.ndarray:
    with urllib.request.urlopen(url, timeout=10) as r:
        buf = np.frombuffer(r.read(), np.uint8)
    img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError("JPEG inválido")
    return img


def candidatos(img: np.ndarray) -> np.ndarray:
    """Máscara de píxeles más oscuros que sus vecinos de izquierda y derecha."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.int16)
    m = np.zeros(g.shape, bool)
    vec = (g[:, :-4] + g[:, 4:]) // 2          # vecinos a ±2 px (los guiones miden 2-4 px)
    m[:, 2:-2] = (vec - g[:, 2:-2]) > UMBRAL
    return m


def columnas_fijas(imgs: list[np.ndarray], min_frac: float = 0.3) -> list[int]:
    """Columnas con puntos en la fase 7 en al menos min_frac de los cuadros."""
    cuenta = Counter()
    for img in imgs:
        m = candidatos(img)
        filas = np.arange(m.shape[0]) % 16 == FASE
        cols = np.nonzero(m[filas].sum(0) >= 3)[0]
        cuenta.update(cols.tolist())
    return sorted(c for c, n in cuenta.items() if n >= min_frac * len(imgs))


def reparar(img: np.ndarray, cols: list[int]) -> tuple[np.ndarray, int]:
    """Interpola en vertical (fila de arriba y de abajo) los puntos de las columnas fijas."""
    out = img.copy()
    h, w = img.shape[:2]
    m = candidatos(img)
    for y in range(FASE, h - 1, 16):
        for c in cols:
            x1, x2 = max(0, c - 3), min(w, c + 4)
            if not m[y, x1:x2].any():
                continue
            out[y, x1:x2] = ((img[y - 1, x1:x2].astype(np.int16) + img[y + 1, x1:x2]) // 2).astype(np.uint8)
    return out, int((out != img).any(axis=2).sum())


def nitidez(img):
    return cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()


def analizar(img, pose, fx, det):
    people = pose.infer(img)
    f, p = fx(people)
    d = resumen(detectar_vistas(det, img, p)) if det else {}
    return f, p, d


def pct(v, q):
    v = sorted(x for x in v if not math.isnan(x))
    if not v:
        return float("nan")
    return v[min(len(v) - 1, int(round(q / 100 * (len(v) - 1))))]


def jpeg95(img):
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 95])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def mediana(v):
    v = [x for x in v if not math.isnan(x)]
    return float(np.median(v)) if v else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://192.168.50.10/capture")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--periodo", type=float, default=2.0, help="segundos entre capturas")
    ap.add_argument("--det", default="onnx", help="onnx o no")
    ap.add_argument("--ventana", type=int, default=5, help="cuadros por ventana (5 x 2 s = 10 s)")
    a = ap.parse_args()

    pose = create_backend("stai", "auto", conf=0.25)
    det = None if a.det == "no" else create_detector(a.det, None, conf=0.05)

    print(f"Capturando {a.n} cuadros cada {a.periodo} s (solo en memoria)...", flush=True)
    imgs = []
    for i in range(a.n):
        t = time.time()
        try:
            imgs.append(capturar(a.url))
        except Exception as e:
            print("  captura falló:", e, flush=True)
        time.sleep(max(0.0, a.periodo - (time.time() - t)))
    cols = columnas_fijas(imgs)
    print(f"{len(imgs)} cuadros. Columnas fijas con puntos: {cols}", flush=True)

    # Variantes que se comparan contra el cuadro tal cual. Los controles son cambios
    # invisibles: dicen cuánto se mueve el modelo INT8 ante CUALQUIER cambio mínimo.
    variantes = {
        "sin_puntos": lambda im: reparar(im, cols)[0],
        "brillo+1": lambda im: cv2.add(im, np.full_like(im, 1)),
        "jpeg95": jpeg95,
    }
    nombres = ["tal_cual"] + list(variantes)
    fx = {k: FeatureExtractor(0.4) for k in nombres}
    res = {k: [] for k in nombres}          # por cuadro: (feats, persona, det)
    npx, sharp = [], {k: [] for k in nombres}
    for img in imgs:
        vs = {"tal_cual": img, **{k: f(img) for k, f in variantes.items()}}
        npx.append(int((vs["sin_puntos"] != img).any(axis=2).sum()))
        for k, im in vs.items():
            res[k].append(analizar(im, pose, fx[k], det))
            sharp[k].append(nitidez(im))

    n = len(imgs)
    print(f"\n== {n} cuadros; píxeles reparados p50 {pct(npx, 50):.0f} de {imgs[0].shape[0] * imgs[0].shape[1]} ==")
    print(f"Nitidez p50: " + "  ".join(f"{k} {pct(sharp[k], 50):.0f}" for k in nombres))
    print(f"\n{'|Δ| contra tal cual':34s}" + "".join(f"{k:>14s}" for k in variantes))

    def fila(etq, fn):
        print(f"{etq:34s}" + "".join(f"{fn(k):>14s}" for k in variantes))

    def deltas(k, rasgo):
        return [abs(o[0][rasgo] - v[0][rasgo]) for o, v in zip(res["tal_cual"], res[k])]

    def kp(k):
        mov = tot = 0
        dmax = []
        for (_, po, _), (_, pv, _) in zip(res["tal_cual"], res[k]):
            if po is None or pv is None:
                continue
            ok = (po.kpts[:, 2] >= 0.4) & (pv.kpts[:, 2] >= 0.4)
            d = np.linalg.norm(po.kpts[ok, :2] - pv.kpts[ok, :2], axis=1)
            mov += int((d > 0.5).sum()); tot += int(ok.sum())
            dmax.append(float(d.max()) if len(d) else 0.0)
        return mov, tot, dmax

    fila("persona distinta (cuadros)", lambda k: str(sum((o[1] is None) != (v[1] is None)
                                                      for o, v in zip(res["tal_cual"], res[k]))))
    fila("score persona p50 / máx", lambda k: "{:.3f}/{:.3f}".format(
        pct([abs(o[1].score - v[1].score) for o, v in zip(res["tal_cual"], res[k]) if o[1] is not None and v[1] is not None], 50),
        pct([abs(o[1].score - v[1].score) for o, v in zip(res["tal_cual"], res[k]) if o[1] is not None and v[1] is not None], 100)))
    fila("puntos clave movidos >0.5 px", lambda k: "{}/{}".format(*kp(k)[:2]))
    fila("desplazamiento máx p50 (px)", lambda k: f"{pct(kp(k)[2], 50):.1f}")
    print("Por cuadro (p50 / p95):")
    for r in RASGOS:
        fila("  " + r, lambda k, r=r: f"{pct(deltas(k, r), 50):.2f}/{pct(deltas(k, r), 95):.2f}")
    w = a.ventana
    print(f"Por ventana de {w} cuadros, mediana del rasgo (p50 / máx):")
    for r in RASGOS[1:]:
        def vent(k, r=r):
            d = []
            for i in range(0, n - w + 1, w):
                mo = mediana([res["tal_cual"][j][0][r] for j in range(i, i + w)])
                mv = mediana([res[k][j][0][r] for j in range(i, i + w)])
                if not (math.isnan(mo) or math.isnan(mv)):
                    d.append(abs(mo - mv))
            return f"{pct(d, 50):.2f}/{pct(d, 100):.2f}"
        fila("  " + r, vent)
    if det:
        for c in ("libro", "celular"):
            fila(f"detector {c} |Δ conf| p50/máx", lambda k, c=c: "{:.3f}/{:.3f}".format(
                pct([abs(o[2][c] - v[2][c]) for o, v in zip(res["tal_cual"], res[k])], 50),
                pct([abs(o[2][c] - v[2][c]) for o, v in zip(res["tal_cual"], res[k])], 100)))
            fila(f"detector {c} cruza 0.25 (cuadros)", lambda k, c=c: str(
                sum((o[2][c] >= 0.25) != (v[2][c] >= 0.25) for o, v in zip(res["tal_cual"], res[k]))))
        print("conf. celular tal cual p50 {:.2f}, cuadros >= 0.25: {}".format(
            pct([o[2]["celular"] for o in res["tal_cual"]], 50), sum(o[2]["celular"] >= 0.25 for o in res["tal_cual"])))
    del imgs   # los cuadros nunca se guardaron en disco


if __name__ == "__main__":
    main()
