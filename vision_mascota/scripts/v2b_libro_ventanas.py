#!/usr/bin/env python3
"""V2b: ¿`book_frac` separa "con libro" de "sin libro" con la cámara final (OV5640 ~100°)?

Pregunta: ¿ya se puede encender la regla `sin_libro` (apagada desde el 8 nov)? Antes de
tocar umbrales se miden los números. Casos de ~60 s, anunciados en la terminal:

  libro_mesa_leyendo / libro_sostenido / sin_libro_mirando_mesa /
  sin_libro_sin_hacer_nada / celular_mano

Reproduce exactamente lo que ve `mascota_vivo`: pose (presencia) + detector en su hilo
(vistas alternadas, conf ≥ 0.05) y la misma regla por cuadro (`book_hit` o caja de
"cell phone" grande = libro sostenido). Luego ventanas de 10 s cada 2 s, solo las que
caen completas dentro del caso y sin sus primeros 10 s (cambio de postura).

Placa:  python3 scripts/v2b_libro_ventanas.py --backend stai --model auto --src http://192.168.50.10:81/stream
Tabla:  python scripts/v2b_libro_ventanas.py --tabla data/v2b_<...>.csv      # recalcula sin cámara

CSV por cuadro (solo números; RNF-04, nunca imágenes) en data/v2b_*.csv.
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402

from mascota_vision.guion import Anunciador, Paso, paso_en, total  # noqa: E402

CASOS = (
    Paso("LIBRO SOBRE LA MESA: léelo normal", 60, (), "libro_mesa_leyendo"),
    Paso("LIBRO EN LAS MANOS: léelo sosteniéndolo", 60, (), "libro_sostenido"),
    Paso("SIN LIBRO, mirando la mesa (como si leyeras, pero sin libro)", 60, (), "sin_libro_mirando_mesa"),
    Paso("SIN LIBRO, sin hacer nada (sentado, manos quietas)", 60, (), "sin_libro_sin_hacer_nada"),
    Paso("CELULAR EN LA MANO, úsalo (sin libro)", 60, (), "celular_mano"),
)
CON_LIBRO = ("libro_mesa_leyendo", "libro_sostenido")
SIN_LIBRO = ("sin_libro_mirando_mesa", "sin_libro_sin_hacer_nada")
CONFS = (0.10, 0.05)          # umbral de `book` por cuadro: el actual (0.10) y uno más permisivo
COLS = ["t", "caso", "presente", "book_conf", "book_area", "book_vista", "phone_conf", "phone_area",
        "phone_hit", "libro_como_celular"]


# ---------------------------------------------------------------- análisis (sin cámara)
def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return math.nan


def libro_en_cuadro(fila: dict, conf: float) -> bool:
    """Misma regla que `window.hits_from_dets`, con el umbral de `book` como parámetro."""
    return _f(fila["book_conf"]) >= conf or str(fila["libro_como_celular"]) in ("1", "True")


def ventanas(filas: list[dict], caso: str, inicio: float, fin: float, win: float = 10.0,
             hop: float = 2.0, descarte: float = 10.0) -> list[dict]:
    """Ventanas de `win` s cada `hop` s dentro de [inicio + descarte, fin]."""
    fs = [f for f in filas if f["caso"] == caso]
    out, t_fin = [], inicio + descarte + win
    while t_fin <= fin + 1e-6:
        w = [f for f in fs if t_fin - win < _f(f["t"]) <= t_fin]
        if w:
            r = {"t": t_fin, "n": len(w),
                 "presencia": float(np.mean([str(f["presente"]) in ("1", "True") for f in w])),
                 "phone_frac": float(np.mean([str(f["phone_hit"]) in ("1", "True") for f in w]))}
            for c in CONFS:
                r[f"book_frac_{c:.2f}"] = float(np.mean([libro_en_cuadro(f, c) for f in w]))
            out.append(r)
        t_fin += hop
    return out


def tabla_casos(filas: list[dict], casos=CASOS) -> tuple[str, dict]:
    """Tabla Markdown por caso + ventanas por caso (para la separación)."""
    t0s = {}
    t = 0.0
    for p in casos:
        t0s[p.corto] = (t, t + p.segundos)
        t += p.segundos
    por_caso, lineas = {}, []
    lineas.append("| Caso | Ventanas | Presencia | book_frac ≥0.10 (mediana [mín–máx]) | book_frac ≥0.05 "
                  "(mediana [mín–máx]) | Conf. book mediana / máx | Área caja book (mediana) | phone_frac |")
    lineas.append("|---|---|---|---|---|---|---|---|")
    for p in casos:
        ini, fin = t0s[p.corto]
        ws = ventanas(filas, p.corto, ini, fin)
        por_caso[p.corto] = ws
        fs = [f for f in filas if f["caso"] == p.corto]
        confs = np.array([_f(f["book_conf"]) for f in fs])
        areas = np.array([_f(f["book_area"]) for f in fs])
        con = confs[confs >= 0.05]
        def rango(k):
            v = [w[k] for w in ws]
            return f"{np.median(v):.2f} [{min(v):.2f}–{max(v):.2f}]" if v else "-"
        lineas.append(
            f"| {p.corto} | {len(ws)} | {np.mean([w['presencia'] for w in ws]) if ws else math.nan:.2f} | "
            f"{rango('book_frac_0.10')} | {rango('book_frac_0.05')} | "
            f"{(f'{np.median(con):.2f} / {con.max():.2f}' if len(con) else 'sin cajas')} "
            f"({len(con)}/{len(fs)} cuadros) | "
            f"{(f'{np.nanmedian(areas[confs >= 0.05]):.3f}' if len(con) else '-')} | "
            f"{np.median([w['phone_frac'] for w in ws]) if ws else math.nan:.2f} |")
    return "\n".join(lineas), por_caso


def separacion(por_caso: dict, conf: float) -> dict:
    """¿Algún umbral τ de book_frac separa las ventanas con libro de las sin libro?

    Con libro por debajo de τ = falsa alarma de sin_libro; sin libro en ≥ τ = no se detecta.
    """
    k = f"book_frac_{conf:.2f}"
    con = np.array([w[k] for c in CON_LIBRO for w in por_caso.get(c, [])])
    sin = np.array([w[k] for c in SIN_LIBRO for w in por_caso.get(c, [])])
    if not len(con) or not len(sin):
        return {"conf": conf, "ok": False, "nota": "faltan ventanas"}
    mejor = None
    for tau in np.round(np.arange(0.05, 1.0001, 0.05), 2):
        fa, miss = float(np.mean(con < tau)), float(np.mean(sin >= tau))
        if mejor is None or fa + miss < mejor["fa"] + mejor["miss"]:
            mejor = {"tau": float(tau), "fa": fa, "miss": miss}
    return {"conf": conf, "con_min": float(con.min()), "con_p10": float(np.percentile(con, 10)),
            "sin_max": float(sin.max()), "sin_p90": float(np.percentile(sin, 90)),
            "separa": bool(con.min() > sin.max()), **mejor, "n_con": len(con), "n_sin": len(sin)}


def texto_separacion(s: dict) -> str:
    if "tau" not in s:
        return f"conf ≥ {s['conf']:.2f}: {s.get('nota', '')}"
    veredicto = "SEPARA" if s["separa"] else "se traslapan"
    return (f"conf ≥ {s['conf']:.2f}: {veredicto}. Con libro: mín {s['con_min']:.2f}, p10 {s['con_p10']:.2f} "
            f"({s['n_con']} ventanas) | sin libro: máx {s['sin_max']:.2f}, p90 {s['sin_p90']:.2f} "
            f"({s['n_sin']}). Mejor τ = {s['tau']:.2f}: {s['fa']:.0%} de ventanas con libro caerían en "
            f"sin_libro, {s['miss']:.0%} sin libro pasarían como libro.")


def reporte(filas: list[dict]) -> str:
    tabla, por_caso = tabla_casos(filas)
    partes = [tabla, "", "Separación con libro (mesa + sostenido) vs sin libro (mirando mesa + nada):"]
    partes += ["- " + texto_separacion(separacion(por_caso, c)) for c in CONFS]
    cm = por_caso.get("celular_mano", [])
    if cm:
        partes.append(f"- celular_mano: book_frac ≥0.10 mediana {np.median([w['book_frac_0.10'] for w in cm]):.2f} "
                      f"(lo cubre la regla del celular de todos modos).")
    return "\n".join(partes)


def leer_csv(ruta) -> list[dict]:
    with open(ruta, newline="") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------- captura en vivo
def mejor(dets, cls, w, h):
    """(conf, área relativa, vista) de la caja más confiable de la clase `cls`."""
    ds = [d for d in dets if d.cls == cls]
    if not ds:
        return 0.0, math.nan, ""
    d = max(ds, key=lambda d: d.score)
    x1, y1, x2, y2 = d.box
    return float(d.score), max(0.0, x2 - x1) * max(0.0, y2 - y1) / float(w * h), d.vista


def capturar(a) -> Path:
    from mascota_vision.camera import LatestFrameCamera
    from mascota_vision.detector import COCO_BOOK, COCO_PHONE, create_detector
    from mascota_vision.features import FeatureExtractor
    from mascota_vision.pose import create_backend
    from mascota_vision.window import WindowParams, book_like_phone, hits_from_dets, present_hit
    from mascota_vivo import DetectorHilo        # el mismo hilo del sistema en vivo

    pose = create_backend(a.backend, a.model, conf=0.4)
    det = create_detector("onnx", None, conf=0.05)      # como mascota_vivo
    hilo = DetectorHilo(det)
    cam = LatestFrameCamera(a.src, 640, 480)
    fx, wp = FeatureExtractor(0.4), WindowParams()
    (ROOT / "data").mkdir(exist_ok=True)
    ruta = ROOT / "data" / f"v2b_{datetime.now():%Y%m%d_%H%M%S}_{pose.name}.csv"
    fh = open(ruta, "w", newline="")
    log = csv.writer(fh)
    log.writerow(COLS)
    print(f"[pose] {pose.name} | [cam] {a.src} | [log] {ruta}")
    print("CASOS: " + " / ".join(f"{p.corto} {p.segundos:.0f} s" for p in CASOS))
    print(f"Empieza en {a.espera:.0f} s. No mires la terminal durante el caso: suena una campana al cambiar.")
    time.sleep(a.espera)
    anuncia = Anunciador(CASOS)
    t0, n, ult = time.time(), 0, -1
    try:
        while True:
            t = time.time() - t0
            if t > total(CASOS):
                anuncia(t)
                break
            i = anuncia(t)
            frame, _ = cam.read()
            if frame is None:
                print("[cam] sin cuadros")
                break
            people = pose.infer(frame)
            feats, person = fx(people)
            hilo.enviar(frame, person)
            dets, _ = hilo.ultimo()
            h, w = frame.shape[:2]
            bc, ba, bv = mejor(dets, COCO_BOOK, w, h)
            pc, pa, _ = mejor(dets, COCO_PHONE, w, h)
            ph, _ = hits_from_dets(dets, frame.shape, wp)
            como_cel = any(book_like_phone(d.score, mejor([d], COCO_PHONE, w, h)[1], wp)
                           for d in dets if d.cls == COCO_PHONE)
            if i is not None:
                log.writerow([f"{t:.2f}", CASOS[i].corto, int(present_hit(feats, wp)), f"{bc:.3f}",
                              f"{ba:.4f}", bv, f"{pc:.3f}", f"{pa:.4f}", int(ph), int(como_cel)])
                n += 1
                if i != ult or n % 20 == 0:
                    print(f"      [{t:5.0f} s] book {bc:.2f} | celular {pc:.2f} | presente {int(present_hit(feats, wp))}")
                    ult = i
            time.sleep(max(0.0, 0.5 - (time.time() - t0 - t)))     # ~2 fps, como mascota_vivo
    except KeyboardInterrupt:
        pass
    finally:
        hilo.cerrar()
        cam.close()
        pose.close()
        fh.close()
    return ruta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="tflite", choices=["tflite", "ultralytics", "stai"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--src", default="http://192.168.50.10:81/stream")
    ap.add_argument("--espera", type=float, default=10.0, help="segundos antes del primer caso")
    ap.add_argument("--tabla", default=None, metavar="CSV", help="solo recalcula la tabla de un CSV")
    a = ap.parse_args()
    ruta = Path(a.tabla) if a.tabla else capturar(a)
    txt = reporte(leer_csv(ruta))
    print("\n### V2b: book_frac por caso (ventanas de 10 s, sin los primeros 10 s de cada caso)\n")
    print(txt)
    if not a.tabla:
        out = ruta.with_name(ruta.stem + "_tabla.md")
        out.write_text(txt + "\n", encoding="utf-8")
        print(f"\n[log] {out}")


if __name__ == "__main__":
    main()
