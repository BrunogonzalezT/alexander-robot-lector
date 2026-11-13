#!/usr/bin/env python3
"""V7: reproduce una sesión del experimento 02 y la publica por MQTT, como si fuera en vivo.

Sirve para probar el contrato (§7.6) y el tópico de control sin cámara ni placa, y para que
quien programe la mascota (MP257 #2) tenga mensajes reales con qué desarrollar.

    mosquitto_sub -h localhost -t 'mascota/vision/#' -v            # en otra terminal
    python scripts/replay_mqtt.py data/exp02/20261111_P03_guion.csv --velocidad 10
    mosquitto_pub -h localhost -t mascota/vision/control -m '{"cmd": "pausa"}'

Candado del split: solo sesiones de AJUSTE.
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mascota_vision import split  # noqa: E402
from mascota_vision.exp02 import hits_from_row  # noqa: E402
from mascota_vision.mqtt import Publicador, Sesion  # noqa: E402
from mascota_vision.pipeline import AttentionPipeline  # noqa: E402

NO_RASGOS = ("paso_nombre", "etiqueta", "etiqueta_guion", "book_vista", "phone_vista")


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", type=Path)
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--velocidad", type=float, default=1.0, help="10 = diez veces más rápido")
    ap.add_argument("--esperar-inicio", action="store_true")
    ap.add_argument("--hasta", type=float, default=0, help="segundos de sesión a reproducir (0 = todo)")
    a = ap.parse_args()
    if a.velocidad <= 0:
        ap.error("--velocidad debe ser mayor que 0")
    split.exigir_ajuste([a.csv])

    pub = Publicador(a.host, a.port, client_id="mascota-vision-replay")
    pub.conectar()
    if not pub.esperar(5):
        sys.exit(f"No hay broker MQTT en {a.host}:{a.port}")
    ses = Sesion(AttentionPipeline, activa=not a.esperar_inicio)
    print(f"[mqtt] conectado a {a.host}:{a.port}; sesión {ses.sesion or '(esperando inicio)'}")
    ultimo, t_ini, t_csv0, desfase, pausa_ctl = None, time.time(), None, 0.0, False
    with open(a.csv) as fh:
        for r in csv.DictReader(fh):
            t = _f(r["t"])
            t_csv0 = t if t_csv0 is None else t_csv0
            if a.hasta and t - t_csv0 > a.hasta:
                break
            espera = t_ini + (t - t_csv0) / a.velocidad - time.time()
            if espera > 0:
                time.sleep(espera)
            for cmd in pub.comandos():
                if cmd == "inicio" and not ses.activa:
                    desfase = t                          # la sesión nueva empieza en este cuadro
                pausa_ctl = {"pausa": True, "reanuda": False, "fin": False}.get(cmd, pausa_ctl)
                if ses.comando(cmd, t - desfase):
                    print(f"[control] t={t:.0f} s: {cmd}")
            if r["etiqueta"] == "x":                     # pausa del guion = pausa de la tubería
                if ses.activa:
                    ses.pipe.pausar(t - desfase)
                continue
            if ses.activa and ses.pipe.en_pausa and not pausa_ctl:
                ses.pipe.reanudar(t - desfase, 0.0)
            ph, bk = hits_from_row(r)
            e = ses.push(t - desfase, {k: _f(v) for k, v in r.items() if k not in NO_RASGOS}, ph, bk)
            if e is None:
                continue
            m = pub.publicar(e, ses.sesion)
            if e.clave != ultimo:
                print(f"[estado] t={t:.0f} s: {m['estado']} {m['motivo'] or ''}  ({r['paso_nombre']})")
                ultimo = e.clave
    time.sleep(0.3)
    print(f"[mqtt] {pub.publicados} mensajes publicados")
    pub.cerrar()


if __name__ == "__main__":
    try:
        main()
    except split.CandadoError as e:
        sys.exit(f"[candado] {e}")
