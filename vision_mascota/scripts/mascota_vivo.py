#!/usr/bin/env python3
"""Visión completa en vivo: pose + detector de celular/libro + AttentionPipeline -> estado.

Es lo que la mascota va a "escuchar". Al empezar calibra (por defecto 90 s): durante ese
tiempo hay que estar haciendo la tarea normal. Después imprime cada cambio de estado.

PC:     python scripts/mascota_vivo.py --src 0
        python scripts/mascota_vivo.py --src 0 --calib 30        # calibración corta para probar
Placa:  python3 scripts/mascota_vivo.py --backend stai --model auto --src /dev/video7 --headless --stream 8080
Red:    --src http://192.168.50.10:81/stream
Guion:  ... --guion        anuncia los pasos de la prueba en vivo (380 s), guarda el paso en
                           el CSV y al final imprime la tabla por paso (mascota_vision/guion.py)
        ... --guion exp02 --participante P01 --sesion robot2fps --altura-persona 169 --cam-altura 15 --cam-dist 50
                           guion del experimento 02 (700 s) y CSV/JSON de exp02 con el sistema real
                           (2 fps, detector en hilo). Enter = inicio observable del evento (observador)

Privacidad (RNF-06): el CSV (--log) solo lleva números y estados, nunca imágenes.
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from mascota_vision.camera import LatestFrameCamera  # noqa: E402
from mascota_vision.detector import create_detector, dibujar, resumen, zona_trabajo  # noqa: E402
from mascota_vision.draw import draw_person  # noqa: E402
from mascota_vision.features import FeatureExtractor  # noqa: E402
from mascota_vision import guion as G  # noqa: E402
from mascota_vision.grabador import GrabadorExp02, Marcas, pasos_exp02  # noqa: E402
from mascota_vision.mqtt import Publicador, Sesion  # noqa: E402
from mascota_vision.pipeline import AttentionPipeline  # noqa: E402
from mascota_vision.window import WindowParams, hits_from_dets  # noqa: E402
from mascota_vision.pose import create_backend  # noqa: E402
from mascota_vision.states import DETECCION  # noqa: E402
from mascota_vision.vivo import Republicador, SoloNuevos  # noqa: E402

class DetectorHilo:
    """Corre el detector en otro hilo sobre el cuadro más reciente, alternando vistas.

    En la placa el detector va en CPU (~250-300 ms por vista) y la pose en la NPU (~30 ms):
    si fueran en serie, el ciclo bajaría de 2 fps. Aquí la pose nunca espera al detector.
    """

    def __init__(self, det, max_edad: float = 3.0):
        self.det, self.max_edad = det, max_edad
        self._frame = self._person = None
        self._ev = threading.Event()
        self._lock = threading.Lock()
        self._vivo = True
        self.dets, self.r, self.t_res, self.ms = [], {"celular": 0.0, "libro": 0.0}, 0.0, []
        self._por_vista = {"completo": [], "zona": []}
        self.errores = 0
        threading.Thread(target=self._loop, daemon=True).start()

    def enviar(self, frame, person):
        with self._lock:
            self._frame, self._person = frame.copy(), person
        self._ev.set()

    def _loop(self):
        vista = "completo"
        while self._vivo:
            if not self._ev.wait(0.5):
                continue
            self._ev.clear()
            with self._lock:
                frame, person = self._frame, self._person
            t = time.time()
            try:
                if vista == "completo":
                    d = self.det.detect(frame, "completo")
                else:
                    x1, y1, x2, y2 = zona_trabajo(frame.shape, person)
                    d = self.det.detect(frame[y1:y2, x1:x2], "zona", (x1, y1)) if x2 - x1 > 32 and y2 - y1 > 32 else []
            except Exception as e:      # antes el hilo moría en silencio y el celular dejaba de detectarse
                self.errores += 1
                if self.errores <= 3:
                    print(f"[det] ERROR en el detector ({vista}): {e!r}", flush=True)
                d = []
            self.ms.append((time.time() - t) * 1000)
            self._por_vista[vista] = d
            todas = self._por_vista["completo"] + self._por_vista["zona"]
            self.dets, self.r, self.t_res = todas, resumen(todas), time.time()
            vista = "zona" if vista == "completo" else "completo"

    def ultimo(self):
        if time.time() - self.t_res > self.max_edad:
            return [], {"celular": 0.0, "libro": 0.0}
        return self.dets, self.r

    def cerrar(self):
        self._vivo = False


COLORES = {"CALIBRANDO": (200, 200, 200), "LEYENDO": (60, 200, 60), "DUDA": (0, 140, 255),
           "NO_LEYENDO": (40, 40, 230)}


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="tflite", choices=["tflite", "ultralytics", "stai"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--src", default="0")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--conf", type=float, default=0.4, help="umbral de persona")
    ap.add_argument("--kpt-thr", type=float, default=0.4)
    ap.add_argument("--calib", type=float, default=90.0, help="segundos de calibración")
    ap.add_argument("--det", default="onnx", choices=["onnx", "stai", "no"], help="detector de objetos")
    ap.add_argument("--det-model", default=None)
    ap.add_argument("--phone-conf", type=float, default=0.25, help="confianza mínima para contar celular")
    ap.add_argument("--phone-max-area", type=float, default=0.08,
                    help="área máxima de la caja del celular (fracción del cuadro); más grande = libro")
    ap.add_argument("--phone-min-area", type=float, default=0.02,
                    help="área mínima de la caja del celular; más chica = celular sobre la mesa")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--stream", type=int, default=0, help="puerto del visor MJPEG (0 = apagado)")
    ap.add_argument("--duration", type=float, default=0)
    ap.add_argument("--log", action="store_true", help="CSV de estados en data/")
    ap.add_argument("--mqtt", default="", metavar="HOST[:PUERTO]",
                    help="publica en mascota/vision/estado y obedece mascota/vision/control")
    ap.add_argument("--esperar-inicio", action="store_true",
                    help="con --mqtt: no evalúa hasta recibir {\"cmd\": \"inicio\"}")
    ap.add_argument("--guion", nargs="?", const="vivo", default=None, choices=["vivo", "exp02"],
                    help=f"prueba guiada: anuncia pasos, implica --log y termina sola. vivo = {G.total():.0f} s; "
                         "exp02 = guion del experimento 02 (700 s) y graba CSV/JSON de exp02")
    g = ap.add_argument_group("solo --guion exp02")
    g.add_argument("--participante", help="id anónimo P01, P02... (sin nombres)")
    g.add_argument("--sesion", default="robot2fps", help="letras y números, p. ej. robot2fps")
    g.add_argument("--altura-persona", type=float, help="estatura aprox. (cm)")
    g.add_argument("--cam-altura", type=float, help="altura de la cámara sobre la mesa (cm)")
    g.add_argument("--cam-dist", type=float, help="distancia cámara-persona (cm)")
    g.add_argument("--cam-angulo", type=float, default=45)
    g.add_argument("--notas", default="", help="luz, libro... (sin nombres)")
    g.add_argument("--prueba-min", type=float, default=0, help="escala el guion a N minutos (solo probar)")
    g.add_argument("--out", default=str(ROOT / "data" / "exp02"))
    a = ap.parse_args()
    a.pasos, a.etiquetas = (pasos_exp02(a.prueba_min) if a.guion == "exp02" else (G.PASOS, None))
    if a.guion:
        a.log = True
        if a.calib > a.pasos[0].segundos:
            ap.error(f"--calib {a.calib:.0f} no cabe en el paso de calibración ({a.pasos[0].segundos:.0f} s)")
    if a.guion == "exp02":
        faltan = [f"--{k.replace('_', '-')}" for k in ("participante", "altura_persona", "cam_altura", "cam_dist")
                  if getattr(a, k) is None]
        if faltan:
            ap.error(f"--guion exp02 necesita {', '.join(faltan)}")
        if a.esperar_inicio:
            ap.error("--guion exp02 no se combina con --esperar-inicio")
    return a


def hud(img, est, d, thr, phone, infer_ms):
    """Letrero para la demo: estado, motivo y d en letras grandes (solo dibujo, no toca la lógica)."""
    h, w = img.shape[:2]
    nombre = est.estado if est else "CALIBRANDO"
    col = COLORES.get(nombre, (255, 255, 255))
    f = cv2.FONT_HERSHEY_SIMPLEX
    esc = w / 640                                   # mismo tamaño relativo en VGA o en otra resolución
    alto = int(118 * esc)
    cv2.rectangle(img, (0, 0), (w, alto), (0, 0, 0), -1)
    cv2.putText(img, nombre, (int(10 * esc), int(44 * esc)), f, 1.5 * esc, col, max(2, int(4 * esc)))
    motivo = est.motivo if est and est.motivo else "-"
    cv2.putText(img, motivo, (int(10 * esc), int(84 * esc)), f, 1.1 * esc, (255, 255, 255), max(2, int(3 * esc)))
    cv2.putText(img, f"d={d:.1f} / {thr:.1f}", (int(w - 260 * esc), int(84 * esc)), f, 1.0 * esc,
                (255, 255, 255), max(2, int(3 * esc)))
    txt = f"cel={phone:.2f}  {infer_ms:.0f} ms"
    cv2.putText(img, txt, (int(10 * esc), int(108 * esc)), f, 0.5 * esc, (200, 200, 200), 1)


def latido(pipe, est, feats, t) -> str:
    """Línea de diagnóstico: presencia de la última ventana, cara del cuadro y progreso de calibración."""
    pres = f"{est.presencia:.2f}" if est else "-"
    linea = f"[{t:6.1f}s] latido: presencia {pres}, cara {feats.get('n_face_pts', 0)}/5"
    if pipe is not None and pipe.baseline is None:
        c = pipe.progreso_calib()
        linea += (f" | calib {c['activo_s']:.0f}/{c['calib_s']:.0f} s, cuadros con cara {c['cuadros']}/{c['min_cuadros']},"
                  f" ventanas válidas {c['ventanas']}/{c['min_ventanas']}")
    return linea


def paso_csv(t: float, pasos=G.PASOS) -> str:
    """Paso del guion en el segundo t de la sesión, p. ej. '3_mirar_lado' ('' fuera del guion)."""
    i = G.paso_en(t, pasos)
    return "" if i is None else f"{i + 1}_{pasos[i].corto}"


def main():
    a = parse_args()
    if not a.headless and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        a.headless = True
    pose = create_backend(a.backend, a.model, conf=a.conf)
    det = None if a.det == "no" else create_detector(a.det, a.det_model, conf=0.05)   # igual que record_exp02; los umbrales van en WindowParams
    hilo = DetectorHilo(det) if det else None
    cam = LatestFrameCamera(a.src, a.width, a.height)
    print(f"[pose] {pose.name} | [det] {det.name if det else 'apagado'} | [cam] {a.src} {cam.resolution}")
    streamer = None
    if a.stream:
        from mascota_vision.stream import MjpegServer
        streamer = MjpegServer(a.stream)

    fx = FeatureExtractor(a.kpt_thr)
    wp = WindowParams(phone_conf=a.phone_conf, phone_max_area=a.phone_max_area,
                      phone_min_area=a.phone_min_area)

    def fabrica():
        return AttentionPipeline(calib_s=a.calib, min_calib_frames=int(a.calib * a.fps * 0.5), window_params=wp)

    ses = Sesion(fabrica, activa=not (a.mqtt and a.esperar_inicio))
    pub = None
    if a.mqtt:
        host, _, port = a.mqtt.partition(":")
        pub = Publicador(host, int(port or 1883))
        pub.conectar()
        print(f"[mqtt] {host}:{port or 1883} {'conectado' if pub.esperar(3) else 'SIN CONEXIÓN (reintenta solo)'}")
    log = None
    if a.log:
        (ROOT / "data").mkdir(exist_ok=True)
        ruta_log = ROOT / "data" / f"vivo_{datetime.now():%Y%m%d_%H%M%S}_{pose.name}.csv"
        fh = open(ruta_log, "w", newline="")
        log = csv.writer(fh)
        log.writerow(["t", "estado", "motivo", "d", "thr", "celular", "libro", "pose_ms", "det_ms", "paso"])
        print(f"[log] {ruta_log}")

    grab, fin_por = None, "ctrl_c"
    if a.guion == "exp02":
        marcas = Marcas()
        grab = GrabadorExp02(Path(a.out), ROOT, {
            "modo": "guion_prueba" if a.prueba_min else "guion",
            "altura_persona_cm": a.altura_persona,
            "camara": {"altura_cm": a.cam_altura, "distancia_cm": a.cam_dist, "angulo_deg": a.cam_angulo,
                       "dispositivo": {"dev": a.src}, "resolucion": list(cam.resolution)},
            "backends": {"pose": a.backend, "pose_model": str(getattr(pose, "model_path", a.model)),
                         "pose_input": pose.input_size, "pose_conf": a.conf, "kpt_thr": a.kpt_thr,
                         "detector": a.det, "det_model": a.det_model or "yolo26_320 (por defecto)",
                         "det_conf_min": 0.05, "det_esquema": "hilo, vistas alternadas"},
            "umbrales": {"window": wp.__dict__, "calib_s": a.calib},
            "fps_objetivo": a.fps, "notas": a.notas}, a.participante, a.sesion, a.pasos, a.etiquetas, marcas)
        marcas.start()
        print(f"[exp02] {grab.csv_path}\n[exp02] Enter = el OBSERVADOR ve que empieza (o termina) lo pedido")
    anuncia = G.Anunciador(a.pasos) if a.guion else None
    registros = []                  # (t, estado, motivo) de cada mensaje publicado, para la tabla del guion
    if a.guion:
        print("GUION: " + " / ".join(f"{p.corto} {p.segundos:.0f} s" for p in a.pasos)
              + (" (empieza al recibir 'inicio')" if not ses.activa else ""))
    print(f"Calibrando {a.calib:.0f} s: haz la tarea normal. q o Ctrl+C para salir.")
    period, t0 = 1.0 / a.fps, ses.t0 or time.time()
    next_t, est, ultimo, d, thr = t0, None, None, 0.0, 0.0
    lat_pose, lat_det = [], []
    t_latido = time.time()          # --headless solo imprime cambios de estado: latido cada 10 s
    edad, ts_vistos = [], set()   # edad = llegada del JPEG -> pose lista; ts_vistos: cuadros distintos
    filtro = SoloNuevos()         # hueco del stream: no procesar el mismo cuadro otra vez (vivo.py)
    repub = Republicador(3.0)     # hueco del stream: repetir el último estado cada > 3 s
    try:
        while not (a.duration and time.time() - t0 > a.duration):
            if anuncia and ses.activa:
                anuncia(time.time() - ses.t0)
                if time.time() - ses.t0 > G.total(a.pasos) + 1:
                    fin_por = "guion"
                    break
            espera = next_t - time.time()
            if espera > 0:
                if not a.headless:
                    if cv2.waitKey(max(1, int(espera * 1000))) & 0xFF == ord("q"):
                        fin_por = "q"
                        break
                else:
                    time.sleep(espera)
                continue
            next_t = max(next_t + period, time.time())

            if pub:
                for cmd in pub.comandos():
                    if ses.comando(cmd):
                        print(f"[mqtt] control: {cmd}" + (f" (sesión {ses.sesion})" if cmd == "inicio" else ""))
                        if cmd in ("inicio", "fin"):
                            repub.olvidar()
                        if cmd == "inicio":
                            est, ultimo = None, None
                            if anuncia:
                                anuncia.reiniciar()
                                registros.clear()

            frame, ts = cam.read()
            if frame is None:
                print("[cam] sin cuadros")
                fin_por = "camara"
                break
            if not filtro.nuevo(ts):
                rep_est = repub.toca() if (pub and ses.activa) else None
                if rep_est is not None:
                    pub.publicar(rep_est, ses.sesion)
                continue
            t1 = time.time()
            people = pose.infer(frame)
            lat_pose.append((time.time() - t1) * 1000)
            edad.append((time.time() - ts) * 1000)
            ts_vistos.add(ts)
            feats, person = fx(people)

            dets, r = [], {"celular": 0.0, "libro": 0.0}
            ph_hit = bk_hit = None              # sin detector: no cuentan en phone_frac/book_frac
            if hilo:
                hilo.enviar(frame, person)
                dets, r = hilo.ultimo()
                lat_det = hilo.ms
                ph_hit, bk_hit = hits_from_dets(dets, frame.shape, wp)
            phone = r.get("celular", 0.0)

            nuevo = ses.push(ts - ses.t0, feats, ph_hit, bk_hit)
            if grab:
                if not ses.activa:                     # llegó "fin" por MQTT
                    fin_por = "mqtt_fin"
                    break
                grab.fila(ts, ses.t0, frame.shape, feats, person, dets, ph_hit, bk_hit, lat_pose[-1],
                          lat_det[-1] if lat_det else 0.0, (time.time() - hilo.t_res) if hilo and hilo.t_res else None,
                          nuevo, ses.pipe.en_pausa)
            if nuevo is not None and pub:
                pub.publicar(nuevo, ses.sesion)
                repub.ventana(nuevo)
            elif pub and ses.activa:
                rep_est = repub.toca()
                if rep_est is not None:
                    pub.publicar(rep_est, ses.sesion)
            if nuevo is not None:
                est, d, thr = nuevo, nuevo.d, nuevo.thr
                registros.append((nuevo.t, nuevo.estado, nuevo.motivo))
                if nuevo.clave != ultimo:
                    marca = "  <- detección" if nuevo.estado in DETECCION else ""
                    if not grab:          # exp02: quien marca con Enter no debe ver los estados
                        print(f"[{nuevo.t:6.1f}s] {nuevo.estado:12s} {nuevo.motivo or '':14s} d={d:.1f} thr={thr:.1f}{marca}")
                    ultimo = nuevo.clave
                if log:
                    log.writerow([f"{nuevo.t:.1f}", nuevo.estado, nuevo.motivo, d, thr,
                                  f"{phone:.2f}", f"{r.get('libro', 0):.2f}",
                                  f"{lat_pose[-1]:.0f}", f"{lat_det[-1]:.0f}" if lat_det else "",
                                  paso_csv(nuevo.t, a.pasos) if a.guion else ""])

            if time.time() - t_latido >= 10:
                t_latido = time.time()
                print(latido(ses.pipe, est, feats, ts - ses.t0))

            if not a.headless or streamer:
                vis = frame
                for p in people:
                    draw_person(vis, p, a.kpt_thr, main=p is person)
                if det:
                    dibujar(vis, dets, zona_trabajo(frame.shape, person))
                hud(vis, est, d, thr, phone, lat_pose[-1] + (lat_det[-1] if lat_det else 0))
                if streamer:
                    streamer.publish(vis)
                if not a.headless:
                    cv2.imshow("Mascota - estado (q para salir)", vis)
        else:
            fin_por = "duracion"
    except KeyboardInterrupt:
        pass
    except Exception:
        fin_por = "error"
        raise
    finally:
        if grab:
            grab.cerrar(fin_por, {
                "cuadros_repetidos_saltados": filtro.repetidos, "reconexiones": getattr(cam, "reconnects", 0),
                "detector_errores": hilo.errores if hilo else None,
                "ms": {n: {"p50": round(float(np.percentile(x, 50)), 1), "p95": round(float(np.percentile(x, 95)), 1)}
                       for n, x in (("pose", lat_pose), ("detector", lat_det), ("edad_cuadro", edad)) if x}})
        if hilo:
            hilo.cerrar()
        if pub:
            pub.cerrar()
        cam.close()
        pose.close()
        if streamer:
            streamer.close()
        if not a.headless:
            cv2.destroyAllWindows()
        if a.guion and registros:
            txt = G.tabla(G.resumen(registros, a.pasos))
            print("\nRESUMEN DEL GUION (segundos desde el inicio de cada paso)\n" + txt)
            if log:
                fh.close()
                ruta_txt = ruta_log.with_name(ruta_log.stem + "_guion.txt")
                ruta_txt.write_text(txt + "\n", encoding="utf-8")
                print(f"[log] {ruta_txt}")
        dur = time.time() - t0
        if lat_pose and dur > 0:
            # Si el stream se atasca, read() repite el último cuadro: ya no se procesa (SoloNuevos).
            print(f"ciclo: {len(lat_pose) / dur:.2f} fps ({len(lat_pose)} ciclos, {len(ts_vistos)} cuadros nuevos, "
                  f"{filtro.repetidos} repetidos sin procesar, {repub.veces} estados repetidos por MQTT, "
                  f"{getattr(cam, 'reconnects', 0)} reconexiones)")
        for nombre, xs in (("pose", lat_pose), ("detector", lat_det), ("edad del cuadro", edad)):
            if xs:
                print(f"{nombre}: p50 {np.percentile(xs, 50):.0f} ms, p95 {np.percentile(xs, 95):.0f} ms ({len(xs)} cuadros)")


if __name__ == "__main__":
    main()
