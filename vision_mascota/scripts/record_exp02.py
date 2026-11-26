#!/usr/bin/env python3
"""V4: grabación del experimento 02 (contexto 7.7) a 2 fps -> CSV + JSON de metadatos.

Por cuadro guarda: tiempo, paso del guion, etiqueta (del guion, corregible), presencia,
los 8 rasgos de cabeza, la mejor detección de `book` y de `cell phone` (confianza y caja
normalizada 0-1), tiempos de cómputo y los 17 puntos clave normalizados.

En pantalla: el paso actual, la instrucción para el participante y la cuenta regresiva.

Teclas (en la ventana):
    l c m a s x   corrige la etiqueta (leyendo, celular, mirando_fuera, ausente,
                  sin_libro, descartar). En guion dura hasta el siguiente paso.
    g             vuelve a la etiqueta del guion
    ESPACIO       pausa / reanuda el guion (mientras tanto todo es `x`)
    q / Esc       termina (en guion queda "interrumpida"; en --libre es el fin normal)

    python scripts/record_exp02.py --participante P01 --sesion guion --altura-persona 172 \\
        --cam-altura 12 --cam-dist 50
    python scripts/record_exp02.py --participante P01 --sesion libre1 --libre ...
    python scripts/record_exp02.py ... --prueba-min 2      # guion acortado a ~2 min (prueba)

Archivos: data/exp02/<AAAAMMDD>_<id>_<sesion>.csv y .json. Sin imágenes salvo --save-frames.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from mascota_vision.camera import LatestFrameCamera, list_cameras, resolve_source  # noqa: E402
from mascota_vision.detector import create_detector, dibujar, zona_trabajo  # noqa: E402
from mascota_vision.draw import draw_person  # noqa: E402
from mascota_vision.exp02 import (COLUMNS, ETIQUETAS, GUION, PARTICIPANTE_RE, Etiquetador,  # noqa: E402
                                  Paso, Procesador, git_info)
from mascota_vision.pose import create_backend  # noqa: E402

COLOR = {"l": (60, 180, 60), "c": (40, 40, 220), "m": (0, 160, 230), "a": (160, 160, 160),
         "s": (200, 120, 40), "x": (90, 90, 90)}


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--participante", required=True, help="id anónimo P01, P02... (sin nombres)")
    ap.add_argument("--sesion", required=True, help="nombre corto: guion, libre1, alto20...")
    ap.add_argument("--altura-persona", type=float, required=True, help="estatura aprox. (cm)")
    ap.add_argument("--cam-altura", type=float, required=True, help="altura de la cámara sobre la mesa (cm)")
    ap.add_argument("--cam-dist", type=float, required=True, help="distancia cámara-persona (cm)")
    ap.add_argument("--cam-angulo", type=float, default=45, help="ángulo respecto al frente (°)")
    ap.add_argument("--notas", default="", help="texto libre: luz, libro, ropa... (sin nombres)")
    ap.add_argument("--libre", action="store_true", help="sin guion: todo `l` salvo correcciones")
    ap.add_argument("--duracion", type=float, default=0, help="--libre: segundos (0 = hasta q)")
    ap.add_argument("--prueba-min", type=float, default=0, help="escala el guion a N minutos (prueba)")
    ap.add_argument("--src", default="auto", help="auto = webcam USB externa; /dev/videoN; http://...")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--backend", default="tflite", choices=["tflite", "ultralytics", "stai"])
    ap.add_argument("--model", default=None, help="modelo de pose")
    ap.add_argument("--det-backend", default="onnx", choices=["onnx", "stai", "ninguno"])
    ap.add_argument("--det-model", default=None)
    ap.add_argument("--det-conf", type=float, default=0.05, help="confianza mínima registrada")
    ap.add_argument("--conf", type=float, default=0.4, help="umbral de persona (pose)")
    ap.add_argument("--kpt-thr", type=float, default=0.4)
    ap.add_argument("--save-frames", action="store_true", help="guarda los cuadros JPEG (solo adultos, RNF-06)")
    ap.add_argument("--out", default=str(ROOT / "data" / "exp02"))
    ap.add_argument("--headless", action="store_true", help="sin ventana (sin guion visual ni teclas)")
    return ap.parse_args()


# ---------- texto con acentos (PIL si existe; si no, sin acentos) ----------
try:
    from PIL import Image, ImageDraw, ImageFont
    _FONT_PATH = next((p for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                                   "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") if os.path.exists(p)), None)
except ImportError:                         # pragma: no cover
    Image = None
    _FONT_PATH = None
_FONTS: dict = {}


def textos(img, items):
    """items: lista de (texto, (x, y), tamaño_px, color BGR)."""
    if Image is not None and _FONT_PATH:
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(pil)
        for txt, xy, size, col in items:
            f = _FONTS.get(size) or _FONTS.setdefault(size, ImageFont.truetype(_FONT_PATH, size))
            d.text(xy, txt, font=f, fill=col[::-1])
        img[:] = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
        return img
    for txt, (x, y), size, col in items:
        txt = unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode()
        cv2.putText(img, txt, (x, y + size), cv2.FONT_HERSHEY_SIMPLEX, size / 30, col, 2)
    return img


def panel(width, et: Etiquetador, e_final, corregida, libre, save_frames, n, fps_real):
    h = 230
    p = np.full((h, width, 3), 30, np.uint8)
    items = []
    if libre:
        items.append(("Lectura libre", (16, 10), 26, (255, 255, 255)))
        items.append(("Lee con calma", (16, 50), 44, (255, 255, 255)))
        m, s = divmod(int(et.t_activo), 60)
        items.append((f"{m}:{s:02d}", (width - 150, 10), 40, (200, 200, 200)))
    else:
        i, paso, tp = et.paso()
        if paso is not None:
            resta = max(0, paso.dur_s - tp)
            items.append((f"Paso {i + 1}/{len(et.guion)}", (16, 10), 26, (200, 200, 200)))
            items.append((paso.instruccion, (16, 48), 40, (255, 255, 255)))
            m, s = divmod(int(np.ceil(resta)), 60)
            items.append((f"{m}:{s:02d}", (width - 150, 6), 48, (0, 230, 255) if resta <= 5 else (255, 255, 255)))
            if resta <= 5 and i + 1 < len(et.guion) and not et.pausado:   # no encimar con PAUSA
                items.append((f"Ahora sigue: {et.guion[i + 1].instruccion}", (16, 105), 26, (0, 230, 255)))
            # barra de progreso del paso
            cv2.rectangle(p, (16, 145), (16 + int((width - 32) * tp / paso.dur_s), 155), (0, 200, 255), -1)
    if et.pausado:
        items.append(("PAUSA (ESPACIO para seguir)", (16, 105), 26, (0, 200, 255)))
    lab = f"etiqueta: {ETIQUETAS[e_final]}" + ("  (corregida)" if corregida else "")
    cv2.rectangle(p, (0, 165), (width, 200), COLOR.get(e_final, (90, 90, 90)), -1)
    items.append((lab, (16, 168), 24, (255, 255, 255)))
    pie = f"filas {n}  {fps_real:.1f} fps   teclas: l c m a s x | g guion | ESPACIO pausa | q salir"
    items.append((pie, (16, 206), 15, (170, 170, 170)))
    textos(p, items)
    if save_frames:
        cv2.rectangle(p, (0, 0), (width - 1, h - 1), (0, 0, 255), 4)
    return p


def guion_escalado(minutos: float) -> list[Paso]:
    if minutos <= 0:
        return list(GUION)
    k = minutos * 60 / sum(p.dur_s for p in GUION)
    return [Paso(max(6.0, p.dur_s * k), p.etiqueta, p.nombre, p.instruccion) for p in GUION]


def nombre_base(out: Path, participante: str, sesion: str) -> Path:
    fecha = datetime.now().strftime("%Y%m%d")
    base = out / f"{fecha}_{participante}_{sesion}"
    n = 2
    def ocupado(b: Path) -> bool:
        return (b.with_suffix(".csv").exists() or b.with_suffix(".json").exists()
                or Path(str(b) + "_frames").exists())
    while ocupado(base):
        base = out / f"{fecha}_{participante}_{sesion}_{n}"
        n += 1
    return base


def main():
    a = parse_args()
    if not PARTICIPANTE_RE.match(a.participante):
        sys.exit("--participante debe ser P01, P02... (id anónimo, sin nombres)")
    if not a.sesion.replace("_", "").replace("-", "").isalnum():
        sys.exit("--sesion: solo letras, números, _ y -")
    has_display = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    if not a.headless and not has_display:
        sys.exit("No hay pantalla: el guion necesita ventana (o usa --headless --libre)")
    if a.headless and not a.libre:
        print("[exp02] --headless con guion: los pasos se anuncian en la terminal (sin teclas ni pausa)")

    src = resolve_source(a.src)
    cam_info = next((c for c in list_cameras() if c["dev"] == src), {"dev": src})
    guion = None if a.libre else guion_escalado(a.prueba_min)

    pose = create_backend(a.backend, a.model, conf=a.conf)
    det = None if a.det_backend == "ninguno" else create_detector(a.det_backend, a.det_model, conf=a.det_conf)
    proc = Procesador(pose, det, a.kpt_thr)
    cam = LatestFrameCamera(src, a.width, a.height)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = nombre_base(out, a.participante, a.sesion)
    csv_path, json_path = base.with_suffix(".csv"), base.with_suffix(".json")
    frames_dir = Path(str(base) + "_frames")
    if a.save_frames:
        frames_dir.mkdir()
        print("\n" + "!" * 70 + f"\n  --save-frames: SE GUARDAN IMÁGENES en {frames_dir}\n"
              "  Solo integrantes adultos con consentimiento. Nunca con niños (RNF-06).\n" + "!" * 70 + "\n")

    meta = {
        "experimento": "exp02",
        "participante": a.participante, "sesion": a.sesion,
        "modo": "libre" if a.libre else ("guion_prueba" if a.prueba_min else "guion"),
        "inicio": datetime.now().isoformat(timespec="seconds"), "fin": None,
        "altura_persona_cm": a.altura_persona,
        "camara": {"altura_cm": a.cam_altura, "distancia_cm": a.cam_dist, "angulo_deg": a.cam_angulo,
                   "dispositivo": cam_info, "resolucion": list(cam.resolution)},
        "backends": {"pose": a.backend, "pose_model": getattr(pose, "model_path", a.model),
                     "pose_input": pose.input_size, "pose_conf": a.conf, "kpt_thr": a.kpt_thr,
                     "detector": a.det_backend, "det_model": a.det_model or "yolo26_320 (por defecto)",
                     "det_conf_min": a.det_conf},
        "fps_objetivo": a.fps,
        "git": git_info(ROOT),
        "guion": None if guion is None else [p.__dict__ for p in guion],
        "etiquetas": ETIQUETAS,
        "save_frames": bool(a.save_frames),
        "frames_dir": frames_dir.name if a.save_frames else None,
        "cajas": "normalizadas 0-1 al cuadro (x1, y1, x2, y2)",
        "notas": a.notas,
        "columnas": COLUMNS,
    }

    def guardar_meta():
        tmp = json_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2))
        tmp.replace(json_path)

    guardar_meta()
    fh = open(csv_path, "w", newline="")
    w = csv.writer(fh)
    w.writerow(COLUMNS)
    print(f"[exp02] {csv_path}\n[exp02] {json_path}")

    et = Etiquetador(guion)
    period = 1.0 / a.fps
    next_t = time.monotonic()          # monotónico: no salta si NTP corrige la hora
    n, cam_fallo, dups, fallos_jpg = 0, False, 0, 0
    fin_por, error = None, None        # guion | duracion | q | ctrl_c | camara | error
    tiempos, ts_hist, last_paso = [], [], -1
    vis_frame = None
    win = "Experimento 02"

    def tecla(k: int) -> bool:
        """Atiende una tecla de la ventana. Regresa True si hay que salir."""
        if k == 255:
            return False
        c = chr(k).lower()
        if c == "q" or k == 27:
            return True
        if c in "lcmasxg ":
            et.tecla(c)
            if c != " ":
                print(f"[tecla] {c} -> {et.etiqueta()[1]}")
            if vis_frame is not None:          # refrescar el panel al momento
                g_, e_, c_ = et.etiqueta()
                cv2.imshow(win, np.vstack([vis_frame, panel(vis_frame.shape[1], et, e_, c_, a.libre,
                                                            a.save_frames, n, 0)]))
        return False

    try:
        while True:
            now = time.monotonic()
            et.avanzar(now)
            if et.terminado:
                fin_por = "guion"
                break
            if a.libre and a.duracion and et.t_activo >= a.duracion:
                fin_por = "duracion"
                break
            if now < next_t:
                if not a.headless:
                    if tecla(cv2.waitKey(max(1, int(min(0.05, next_t - now) * 1000))) & 0xFF):
                        fin_por = "q"
                        break
                else:
                    time.sleep(min(0.05, next_t - now))
                continue

            frame, ts = cam.read()
            if frame is None:
                print("[cam] sin cuadros: se detiene la grabación")
                cam_fallo, fin_por = True, "camara"
                break
            if ts_hist and ts == ts_hist[-1]:
                dups += 1                      # la cámara no entregó cuadro nuevo: no grabar duplicado
                next_t = now + 0.05
                continue
            next_t += period
            if next_t < now:
                next_t = now + period

            i, paso, t_paso = et.paso()
            if guion is not None and i != last_paso:
                print(f"\a[paso {i + 1}/{len(guion)}] {paso.nombre}: {paso.instruccion}")
                last_paso = i
            g, e, corr = et.etiqueta()
            r = proc(frame)
            tiempos.append(r["pose_ms"] + r["det_ms"])
            ts_hist.append(ts)
            if a.save_frames and not cv2.imwrite(str(frames_dir / f"{n:06d}.jpg"), frame,
                                                 [cv2.IMWRITE_JPEG_QUALITY, 95]):
                fallos_jpg += 1
                print(f"[!] no se pudo guardar el cuadro {n}")
            w.writerow(Procesador.fila(r, ts - ts_hist[0], ts, n, i + 1 if guion else 0,
                                       paso.nombre if paso else "libre", t_paso if guion else None,
                                       g, e, corr))
            if n % 10 == 0:
                fh.flush()
            n += 1

            if not a.headless:
                k = min(10, len(ts_hist) - 1)
                dt = ts_hist[-1] - ts_hist[-1 - k] if k else 0.0
                fps_real = k / dt if dt > 0 else 0.0
                vis = frame
                for p in r["people"]:
                    draw_person(vis, p, a.kpt_thr, main=p is r["person"])
                dibujar(vis, r["dets"], zona_trabajo(frame.shape, r["person"]))
                if a.save_frames:
                    cv2.putText(vis, "GUARDANDO IMAGENES", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
                vis_frame = vis
                cv2.imshow(win, np.vstack([vis, panel(vis.shape[1], et, e, corr, a.libre, a.save_frames,
                                                      n, fps_real)]))
                # siempre atender la ventana, aunque el cómputo no deje tiempo de espera
                if tecla(cv2.waitKey(1) & 0xFF):
                    fin_por = "q"
                    break
            elif n % 20 == 0:
                print(f"[{n:5d}] {e} presente={r['feats']['present']} "
                      f"libro={r['book'].score if r['book'] else 0:.2f} "
                      f"celular={r['phone'].score if r['phone'] else 0:.2f}")
    except KeyboardInterrupt:
        fin_por = "ctrl_c"
    except Exception as ex:                    # cualquier otro error: queda registrado en el JSON
        fin_por, error = "error", repr(ex)
        raise
    finally:
        fh.close()
        cam.close()
        pose.close()
        if not a.headless:
            cv2.destroyAllWindows()
        dur = (ts_hist[-1] - ts_hist[0]) if len(ts_hist) > 1 else 0.0
        fps_real = round((n - 1) / dur, 3) if dur > 0 else None
        # En libre, q / duración son el fin normal; en guion solo terminarlo completo lo es.
        normal = fin_por in (("q", "duracion") if a.libre else ("guion",))
        meta.update({
            "fin": datetime.now().isoformat(timespec="seconds"),
            "fin_por": fin_por, "interrumpida": not normal, "error": error,
            "fallo_camara": cam_fallo,
            "filas": n, "duracion_s": round(dur, 1),
            "fps_real": fps_real, "fps_bajo": bool(fps_real is not None and fps_real < 0.9 * a.fps),
            "cuadros_repetidos_saltados": dups, "fallos_guardar_cuadro": fallos_jpg,
            "computo_ms": {"p50": round(float(np.percentile(tiempos, 50)), 1),
                           "p95": round(float(np.percentile(tiempos, 95)), 1)} if tiempos else None,
            "pasos_completados": (et.paso()[0] if guion else None),
        })
        guardar_meta()
        print(f"\n[exp02] {n} filas, {dur:.0f} s, {fps_real} fps, cómputo p50/p95 {meta['computo_ms']} ms, "
              f"fin: {fin_por}{' (INTERRUMPIDA)' if meta['interrumpida'] else ''}")
        if meta["fps_bajo"]:
            print(f"[!] fps real {fps_real} < 90 % de {a.fps}: revisar antes de usar la sesión")

if __name__ == "__main__":
    main()
