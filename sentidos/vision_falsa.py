#!/usr/bin/env python3
"""Vision falsa que obedece mascota/vision/control, para probar el cuerpo sin camara.

Se comporta como mascota_vivo --mqtt --esperar-inicio:
  inicio  -> sesion nueva: CALIBRANDO `--calib` s y luego un guion de estados que se repite
  pausa   -> deja de avanzar y repite el ultimo estado (como la vision); se reanuda sola a los 30 s
  reanuda -> sigue el guion
  fin     -> deja de publicar
Publica cada 2 s en mascota/vision/estado.

Uso (laptop por cable; la mp1 es el broker):
  vision_mascota/.venv/bin/python -I sentidos/vision_falsa.py --host 192.168.1.1
  vision_mascota/.venv/bin/python -I sentidos/vision_falsa.py --host 192.168.1.1 --prueba
      --prueba: ademas manda las palabras a mascota/voz y revisa lo que contesta el cuerpo
      (mascota/vision/control y mascota/cuerpo/estado). Necesita el cuerpo encendido.
"""
import argparse
import json
import sys
import threading
import time
from datetime import datetime

import paho.mqtt.client as mqtt

T_ESTADO, T_CONTROL, T_VOZ, T_CUERPO = ("mascota/vision/estado", "mascota/vision/control",
                                        "mascota/voz", "mascota/cuerpo/estado")
GUION = [("LEYENDO", None, 20), ("NO_LEYENDO", "celular", 20), ("LEYENDO", None, 16),
         ("DUDA", None, 12), ("NO_LEYENDO", "ausente", 20), ("LEYENDO", None, 16)]
MAX_PAUSA_S = 30.0


class VisionFalsa:
    def __init__(self, cli, calib_s):
        self.cli, self.calib_s = cli, calib_s
        self.lock = threading.Lock()
        self.sesion = None
        self.t_guion = 0.0          # segundos de guion avanzados (no cuenta la pausa)
        self.pausa_desde = None
        self.mudo = False           # simula una caida (deja de publicar sin "fin")
        self.ultimo = ("CALIBRANDO", None)

    def comando(self, cmd):
        with self.lock:
            if cmd == "inicio":
                if self.sesion:
                    return log(f"[vision] inicio ignorado: ya hay sesion {self.sesion}")
                self.sesion, self.t_guion, self.pausa_desde, self.mudo = \
                    datetime.now().strftime("%Y%m%d_%H%M%S"), 0.0, None, False
                log(f"[vision] inicio -> sesion {self.sesion}")
            elif not self.sesion:
                log(f"[vision] {cmd} ignorado: sin sesion")
            elif cmd == "fin":
                log(f"[vision] fin de {self.sesion}")
                self.sesion = None
            elif cmd == "pausa":
                if self.pausa_desde is None:
                    self.pausa_desde = time.time()
                log("[vision] pausa")
            elif cmd == "reanuda":
                self.pausa_desde = None
                log("[vision] reanuda")

    def estado(self):
        if self.t_guion < self.calib_s:
            return "CALIBRANDO", None
        t = (self.t_guion - self.calib_s) % sum(s for _, _, s in GUION)
        for est, motivo, seg in GUION:
            if t < seg:
                return est, motivo
            t -= seg

    def paso(self, dt):
        with self.lock:
            if not self.sesion or self.mudo:
                return
            if self.pausa_desde is not None and time.time() - self.pausa_desde >= MAX_PAUSA_S:
                self.pausa_desde = None
                log("[vision] pausa de 30 s: se reanuda sola")
            if self.pausa_desde is None:
                self.t_guion += dt
                self.ultimo = self.estado()
            est, motivo = self.ultimo
            msg = {"ts": round(time.time(), 3), "sesion": self.sesion, "estado": est, "motivo": motivo,
                   "d": 1.0, "umbral": 3.1, "presencia": 0.1 if motivo == "ausente" else 0.95,
                   "libro": 0.5, "celular": 0.6 if motivo == "celular" else 0.0,
                   "segundos_en_estado": 0}
            self.cli.publish(T_ESTADO, json.dumps(msg))


T0 = time.time()


def log(s):
    print(f"{time.time() - T0:7.1f}  {s}", flush=True)


# ------------------------------------------------------------------ prueba con palabras
class Prueba:
    def __init__(self, cli, vision):
        self.cli, self.v = cli, vision
        self.msgs = []              # (t, topico, dict)
        self.fallas = 0

    def recibido(self, topico, d):
        self.msgs.append((time.time(), topico, d))

    def voz(self, palabra, conf=0.93):
        log(f"[prueba] voz: {palabra}")
        self.cli.publish(T_VOZ, json.dumps({"palabra": palabra, "conf": conf}))

    def esperar(self, pred, timeout, desde=None):
        desde = time.time() if desde is None else desde
        fin = time.time() + timeout
        while time.time() < fin:
            for t, top, d in list(self.msgs):
                if t >= desde and pred(top, d):
                    return d
            time.sleep(0.05)
        return None

    def control(self, cmd, timeout=3, desde=None):
        return self.esperar(lambda top, d: top == T_CONTROL and d.get("cmd") == cmd, timeout, desde)

    def cuerpo(self, estado, timeout, desde=None):
        return self.esperar(lambda top, d: top == T_CUERPO and d.get("estado") == estado, timeout, desde)

    def check(self, ok, que):
        log(("  ok     " if ok else "  FALLA  ") + que)
        self.fallas += not ok

    def ultimo_cuerpo(self):
        c = [d for _, top, d in self.msgs if top == T_CUERPO]
        return c[-1] if c else {}

    def correr(self):
        log("[prueba] esperando al cuerpo (publica cada 5 s)...")
        c = self.esperar(lambda top, d: top == T_CUERPO, 8)
        self.check(c is not None, "el cuerpo publica en mascota/cuerpo/estado")
        if c is None:
            return 1
        if c.get("estado") != "SIN_SESION":
            self.voz("terminar")
            self.check(self.cuerpo("SIN_SESION", 15) is not None, "parte de SIN_SESION")

        t = time.time(); self.voz("iniciar")
        self.check(self.control("inicio", desde=t) is not None, "iniciar -> {\"cmd\":\"inicio\"}")
        self.check(self.cuerpo("CALIBRANDO", 5, t) is not None, "cuerpo en CALIBRANDO")
        t = time.time(); self.voz("iniciar")
        self.check(self.control("inicio", 2, t) is None, "iniciar repetido dentro de 2 s: ignorado")

        self.check(self.cuerpo("LEYENDO", self.v.calib_s + 6) is not None, "tras calibrar: LEYENDO")
        t = time.time(); self.voz("hola")
        time.sleep(1.5)
        self.check(not [1 for tt, top, _ in self.msgs if tt >= t and top == T_CONTROL], "hola: sin comandos")

        self.check(self.cuerpo("NO_LEYENDO", 25) is not None, "guion: NO_LEYENDO (celular)")
        e0 = self.ultimo_cuerpo().get("energia", 0)
        time.sleep(10.5)
        e1 = self.ultimo_cuerpo().get("energia", 0)
        self.check(e1 < e0 - 3, f"NO_LEYENDO baja la energia ({e0} -> {e1})")

        t = time.time(); self.voz("pausa")
        self.check(self.control("pausa", desde=t) is not None, "pausa -> {\"cmd\":\"pausa\"}")
        p = self.cuerpo("PAUSA", 3, t)
        self.check(p is not None and 28 <= p.get("pausa_s", 0) <= 30, f"cuerpo en PAUSA con cuenta de 30 s ({p})")
        e0 = self.ultimo_cuerpo().get("energia", 0)
        time.sleep(6)
        e1 = self.ultimo_cuerpo().get("energia", 0)
        self.check(e1 == e0, f"en PAUSA la energia no cambia ({e0} -> {e1})")
        t = time.time(); self.voz("iniciar")
        self.check(self.control("reanuda", desde=t) is not None, "iniciar en pausa -> {\"cmd\":\"reanuda\"}")
        self.check(self.esperar(lambda top, d: top == T_CUERPO and d.get("estado") != "PAUSA", 3, t) is not None,
                   "sale de PAUSA")

        time.sleep(2.1)
        t = time.time(); self.voz("pausa")
        self.check(self.control("pausa", desde=t) is not None, "segunda pausa")
        self.check(self.control("reanuda", 34, t) is not None, "a los 30 s el cuerpo manda reanuda solo")
        r = self.control("reanuda", 0.1, t)
        dur = [tt for tt, top, d in self.msgs if tt >= t and top == T_CONTROL and d.get("cmd") == "reanuda"]
        self.check(bool(dur) and 29 <= dur[0] - t <= 32, f"duracion de la pausa {dur[0] - t if dur else 0:.1f} s")

        self.v.mudo = True
        log("[prueba] la vision deja de publicar (caida simulada)")
        t = time.time()
        s = self.cuerpo("SIN_VISION", 9, t)
        self.check(s is not None, "sin mensajes: SIN_VISION")
        self.v.mudo = False
        self.check(self.esperar(lambda top, d: top == T_CUERPO and d.get("estado") != "SIN_VISION", 6) is not None,
                   "vuelven los mensajes: sale de SIN_VISION")

        t = time.time(); self.voz("terminar")
        self.check(self.control("fin", desde=t) is not None, "terminar -> {\"cmd\":\"fin\"}")
        self.check(self.cuerpo("RESUMEN", 3, t) is not None, "cuerpo en RESUMEN")
        s = self.cuerpo("SIN_SESION", 13, t)
        dur = [tt for tt, top, d in self.msgs if tt >= t and top == T_CUERPO and d.get("estado") == "SIN_SESION"]
        self.check(s is not None and 9 <= dur[0] - t <= 11.5, f"RESUMEN ~10 s y SIN_SESION ({dur[0] - t if dur else 0:.1f} s)")

        t = time.time(); self.voz("pausa")
        time.sleep(1.5)
        self.check(self.control("pausa", 0.1, t) is None, "pausa sin sesion: ignorada")
        self.voz("iniciar", conf=0.5)
        time.sleep(1.5)
        self.check(self.control("inicio", 0.1, t) is None, "confianza 0.5: ignorada")
        log(f"[prueba] {'TODO BIEN' if not self.fallas else f'{self.fallas} FALLAS'}")
        return 1 if self.fallas else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--calib", type=float, default=20.0, help="segundos de CALIBRANDO")
    ap.add_argument("--prueba", action="store_true", help="manda las palabras y revisa al cuerpo")
    a = ap.parse_args()

    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="vision-falsa")
    vision = VisionFalsa(cli, a.calib)
    prueba = Prueba(cli, vision) if a.prueba else None

    def al_conectar(c, ud, flags, rc, props=None):
        c.subscribe([(T_CONTROL, 0), (T_CUERPO, 0), (T_VOZ, 0)])
        log(f"[mqtt] conectado a {a.host}")

    def al_recibir(c, ud, m):
        try:
            d = json.loads(m.payload)
        except ValueError:
            return
        if m.topic == T_CONTROL:
            log(f"[control] {d}")
            vision.comando(d.get("cmd"))
        elif m.topic == T_CUERPO and (not prueba or not prueba.msgs or prueba.msgs[-1][2] != d):
            log(f"[cuerpo] {d.get('estado')} energia {d.get('energia')} pausa {d.get('pausa_s')}")
        if prueba:
            prueba.recibido(m.topic, d)

    cli.on_connect, cli.on_message = al_conectar, al_recibir
    cli.connect(a.host, 1883, 30)
    cli.loop_start()

    def latir():
        while True:
            vision.paso(2.0)
            time.sleep(2.0)
    threading.Thread(target=latir, daemon=True).start()

    try:
        if prueba:
            time.sleep(1)
            sys.exit(prueba.correr())
        log("[vision] esperando {\"cmd\":\"inicio\"} (Ctrl+C para salir)")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        cli.loop_stop()


if __name__ == "__main__":
    main()
