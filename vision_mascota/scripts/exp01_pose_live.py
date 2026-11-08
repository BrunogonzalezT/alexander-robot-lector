#!/usr/bin/env python3
"""Experimento 01: pose en vivo a 2 fps + rasgos + etiquetas manuales -> CSV.

Objetivo: ver qué rasgos (cabeza, hombros, manos, movimiento) cambian cuando
escribes, lees, piensas, miras a un lado, usas el celular o te sales del cuadro.
Esto alimenta directamente la propuesta B.

PC (ventana):     python scripts/exp01_pose_live.py --backend tflite
PC (PyTorch):     python scripts/exp01_pose_live.py --backend ultralytics
Placa (sin GUI):  python3 scripts/exp01_pose_live.py --backend stai --model auto --headless --stream 8080
Una imagen:       python scripts/exp01_pose_live.py --image foto.jpg

Etiquetas: teclas 0-8 en la ventana, o escribiendo el número + Enter en la terminal.
Salir: q (ventana) o Ctrl+C.

Privacidad: el CSV solo guarda números (rasgos y coordenadas de puntos clave),
nunca imágenes.
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import select
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from mascota_vision.pose import create_backend  # noqa: E402
from mascota_vision.features import FeatureExtractor, FEATURE_NAMES  # noqa: E402
from mascota_vision.labels import LABELS, help_text  # noqa: E402
from mascota_vision import keypoints as K  # noqa: E402
from mascota_vision.draw import draw_person, draw_hud  # noqa: E402


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", default="tflite", choices=["tflite", "ultralytics", "stai"])
    ap.add_argument("--model", default=None, help="ruta al modelo (stai: 'auto' busca el de X-LINUX-AI)")
    ap.add_argument("--src", default="0", help="cámara (0, /dev/video0), archivo de video o stream http://IP:81/stream")
    ap.add_argument("--image", help="procesa una sola imagen y termina")
    ap.add_argument("--fps", type=float, default=2.0, help="fotogramas analizados por segundo")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--conf", type=float, default=0.4, help="umbral de detección de persona")
    ap.add_argument("--kpt-thr", type=float, default=0.4, help="umbral para considerar visible un punto")
    ap.add_argument("--headless", action="store_true", help="sin ventana (placa o SSH)")
    ap.add_argument("--stream", type=int, default=0, help="puerto del visor MJPEG (0 = apagado)")
    ap.add_argument("--out", default=str(ROOT / "data"), help="carpeta para el CSV")
    ap.add_argument("--tag", default="", help="texto para el nombre del CSV, p.ej. 'perfil' o 'diag45'")
    ap.add_argument("--no-log", action="store_true")
    ap.add_argument("--duration", type=float, default=0, help="segundos (0 = hasta salir)")
    return ap.parse_args()


class StdinLabels:
    """Lee etiquetas escritas en la terminal (número + Enter) sin bloquear."""
    def __init__(self):
        self.value: int | None = None
        self.quit = False
        if sys.stdin is not None and sys.stdin.isatty():
            threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            r, _, _ = select.select([sys.stdin], [], [], 0.5)
            if not r:
                continue
            line = sys.stdin.readline().strip().lower()
            if line == "q":
                self.quit = True
            elif line.isdigit() and int(line) in LABELS:
                self.value = int(line)


def make_writer(args):
    if args.no_log:
        return None, None
    Path(args.out).mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    tag = f"_{args.tag}" if args.tag else ""
    path = Path(args.out) / f"exp01_{stamp}{tag}_{args.backend}.csv"
    f = open(path, "w", newline="")
    kp_cols = [f"{n}_{c}" for n in K.NAMES for c in ("x", "y", "c")]
    cols = ["t", "frame", "infer_ms", "label", "label_name"] + FEATURE_NAMES + kp_cols
    w = csv.writer(f)
    w.writerow(cols)
    print(f"[log] guardando en {path}")
    return f, w


def row_values(t, idx, infer_ms, label, feats, person, img_w, img_h):
    vals = [f"{t:.3f}", idx, f"{infer_ms:.1f}", label, LABELS[label]]
    for k in FEATURE_NAMES:
        v = feats[k]
        vals.append("" if isinstance(v, float) and math.isnan(v) else (f"{v:.4f}" if isinstance(v, float) else v))
    if person is None:
        vals += [""] * (17 * 3)
    else:
        for x, y, c in person.kpts:      # normalizados al tamaño de la imagen
            vals += [f"{x / img_w:.4f}", f"{y / img_h:.4f}", f"{c:.3f}"]
    return vals


def run_image(args, backend):
    img = cv2.imread(args.image)
    if img is None:
        sys.exit(f"No pude leer {args.image}")
    t0 = time.time()
    people = backend.infer(img)
    ms = (time.time() - t0) * 1000
    feats, person = FeatureExtractor(args.kpt_thr)(people)
    for p in people:
        draw_person(img, p, args.kpt_thr, main=p is person)
    draw_hud(img, feats, "-", ms, 0, backend.name)
    out = Path(args.image).with_name(Path(args.image).stem + "_pose.jpg")
    cv2.imwrite(str(out), img)
    print(f"{len(people)} persona(s), {ms:.0f} ms -> {out}")
    for k in FEATURE_NAMES:
        print(f"  {k:16s} {feats[k]}")


def main():
    args = parse_args()
    has_display = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    if not args.headless and not has_display and not args.image:
        print("[info] no hay pantalla: activando --headless")
        args.headless = True

    kw = {"conf": args.conf}
    backend = create_backend(args.backend, args.model, **kw)
    print(f"[pose] backend {backend.name}, entrada {backend.input_size}x{backend.input_size}")

    if args.image:
        return run_image(args, backend)

    from mascota_vision.camera import LatestFrameCamera
    cam = LatestFrameCamera(args.src, args.width, args.height)
    print(f"[cam] {args.src} -> {cam.resolution[0]}x{cam.resolution[1]}")
    streamer = None
    if args.stream:
        from mascota_vision.stream import MjpegServer
        streamer = MjpegServer(args.stream)

    fx = FeatureExtractor(args.kpt_thr)
    stdin_labels = StdinLabels()
    fh, writer = make_writer(args)
    print("Etiquetas:", help_text())
    print("Cambia la etiqueta cada vez que cambies de actividad. q para salir.")

    label = 0
    period = 1.0 / args.fps
    t_start = time.time()
    next_t = t_start
    idx, fps_eff, last_loop = 0, 0.0, time.time()
    infer_hist = []
    try:
        while True:
            now = time.time()
            if args.duration and now - t_start > args.duration:
                break
            if now < next_t:
                # esperar al siguiente turno, atendiendo el teclado mientras tanto
                if not args.headless:
                    k = cv2.waitKey(max(1, int((next_t - now) * 1000))) & 0xFF
                    if k == ord("q"):
                        break
                    if ord("0") <= k <= ord("8"):
                        label = k - ord("0")
                        print(f"[etiqueta] {LABELS[label]}")
                else:
                    time.sleep(min(0.05, next_t - now))
                continue
            next_t += period
            if next_t < now:                       # si vamos atrasados, no acumular
                next_t = now + period

            if stdin_labels.value is not None:
                label, stdin_labels.value = stdin_labels.value, None
                print(f"[etiqueta] {LABELS[label]}")
            if stdin_labels.quit:
                break

            frame, ts = cam.read()
            if frame is None:
                print("[cam] sin cuadros (fin del video o cámara desconectada)")
                break

            t0 = time.time()
            people = backend.infer(frame)
            infer_ms = (time.time() - t0) * 1000
            infer_hist.append(infer_ms)
            feats, person = fx(people)

            if writer:
                writer.writerow(row_values(ts - t_start, idx, infer_ms, label, feats, person,
                                           frame.shape[1], frame.shape[0]))
                if idx % 10 == 0:
                    fh.flush()

            dt = time.time() - last_loop
            last_loop = time.time()
            fps_eff = 0.8 * fps_eff + 0.2 * (1.0 / dt) if dt > 0 else fps_eff

            if not args.headless or streamer:
                vis = frame
                for p in people:
                    draw_person(vis, p, args.kpt_thr, main=p is person)
                draw_hud(vis, feats, LABELS[label], infer_ms, fps_eff, backend.name)
                if streamer:
                    streamer.publish(vis)
                if not args.headless:
                    cv2.imshow("Mascota - pose (q para salir)", vis)
            elif idx % 10 == 0:
                print(f"[{idx:5d}] presente={feats['present']} pitch={feats['head_pitch_deg']:.0f} "
                      f"munecas={feats['n_wrists']} infer={infer_ms:.0f} ms  etiqueta={LABELS[label]}")
            idx += 1
    except KeyboardInterrupt:
        pass
    finally:
        cam.close()
        if fh:
            fh.close()
        if streamer:
            streamer.close()
        backend.close()
        if not args.headless:
            cv2.destroyAllWindows()
        if infer_hist:
            a = np.array(infer_hist)
            print(f"\nCuadros: {len(a)} | inferencia media {a.mean():.1f} ms, p95 {np.percentile(a, 95):.1f} ms")


if __name__ == "__main__":
    main()
