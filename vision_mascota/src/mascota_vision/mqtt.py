"""Publicador MQTT de la visión y tópico de control (V7, contrato del contexto §7.6).

  mascota/vision/estado    visión -> mascota   un JSON por ventana (cada 2 s) y en cada cambio
  mascota/vision/control   mascota -> visión   {"cmd": "inicio" | "fin" | "pausa" | "reanuda"}

La visión solo informa; la energía y las reacciones las decide el ESP32 cuerpo (antes, MP257 #2).
Privacidad: el mensaje solo lleva números y textos del contrato, nunca imágenes.

`Sesion` es la lógica (sin red, se prueba sola); `Publicador` es el cliente paho.
"""
from __future__ import annotations

import json
import math
import queue
import time
from datetime import datetime
from typing import Callable

from .pipeline import AttentionPipeline
from .states import ESTADOS, MOTIVOS, Estado

TOPICO_ESTADO = "mascota/vision/estado"
TOPICO_CONTROL = "mascota/vision/control"
COMANDOS = ("inicio", "fin", "pausa", "reanuda")
CAMPOS = ("ts", "sesion", "estado", "motivo", "d", "umbral", "presencia", "libro", "celular",
          "segundos_en_estado")


def mensaje(est: Estado, sesion: str, ts: float) -> dict:
    """Estado -> dict con exactamente los campos del contrato."""
    assert est.estado in ESTADOS and (est.motivo is None or est.motivo in MOTIVOS), est

    def num(v, nd=2):
        v = float(v)
        return 0.0 if math.isnan(v) or math.isinf(v) else round(v, nd)
    return {"ts": round(float(ts), 3), "sesion": sesion, "estado": est.estado, "motivo": est.motivo,
            "d": num(est.d), "umbral": num(est.thr), "presencia": num(est.presencia),
            "libro": num(est.libro), "celular": num(est.celular),
            "segundos_en_estado": int(max(0, est.segundos_en_estado))}


def parse_control(payload) -> str | None:
    """Devuelve el comando o None si el mensaje no es válido (nunca lanza)."""
    try:
        if isinstance(payload, (bytes, bytearray)):
            payload = payload.decode("utf-8")
        cmd = json.loads(payload).get("cmd")
    except (ValueError, AttributeError, TypeError):
        return None
    return cmd if cmd in COMANDOS else None


def id_sesion(ts: float | None = None) -> str:
    # Con segundos: fin + inicio en el mismo minuto no deben compartir id.
    return datetime.fromtimestamp(ts if ts is not None else time.time()).strftime("%Y%m%d_%H%M%S")


class Sesion:
    """Aplica los comandos de control a la tubería.

    - inicio: sesión nueva (tubería nueva = calibración nueva). Se ignora si ya hay una
      sesión activa: para reiniciar hay que mandar `fin` primero.
    - fin: se deja de evaluar y de publicar hasta el siguiente inicio.
    - pausa / reanuda: gestos del servo (§7.5); se reanuda `settle_s` después.
    """

    def __init__(self, fabrica: Callable[[], AttentionPipeline], activa: bool = True,
                 settle_s: float = 1.0, reloj: Callable[[], float] = time.time):
        self._fabrica, self.settle_s, self._reloj = fabrica, settle_s, reloj
        self.pipe: AttentionPipeline | None = None
        self.sesion = ""
        self.t0 = 0.0
        if activa:
            self.comando("inicio")

    @property
    def activa(self) -> bool:
        return self.pipe is not None

    def comando(self, cmd: str, t: float | None = None) -> bool:
        """`t` = segundos de sesión (mismo reloj que `push`). Devuelve si cambió algo."""
        ahora = self._reloj()
        if cmd == "inicio":
            if self.pipe is not None:       # doble clic o mensaje repetido: no tirar la calibración
                return False
            self.pipe, self.t0, self.sesion = self._fabrica(), ahora, id_sesion(ahora)
            return True
        if self.pipe is None:
            return False
        t = ahora - self.t0 if t is None else t
        if cmd == "fin":
            self.pipe = None
        elif cmd == "pausa":
            self.pipe.pausar(t)
        elif cmd == "reanuda":
            self.pipe.reanudar(t, self.settle_s)
        else:
            return False
        return True

    def push(self, t: float, feats: dict, phone=None, book=None) -> Estado | None:
        return self.pipe.push(t, feats, phone, book) if self.pipe is not None else None


class Publicador:
    """Cliente MQTT: publica estados y recibe comandos (se leen con `comandos()`).

    La red corre en el hilo de paho; si el broker se cae, reconecta solo y mientras tanto
    los mensajes se descartan (un estado viejo no sirve)."""

    def __init__(self, host: str = "localhost", port: int = 1883, client=None, qos: int = 0,
                 client_id: str = "mascota-vision"):
        self.host, self.port, self.qos = host, port, qos
        self._cola: queue.Queue[str] = queue.Queue()
        self.conectado = False
        self.publicados = 0
        if client is None:
            import paho.mqtt.client as mqtt
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
            client.reconnect_delay_set(1, 10)
        self.client = client
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message

    def conectar(self):
        self.client.connect_async(self.host, self.port, keepalive=30)
        self.client.loop_start()

    def esperar(self, timeout: float = 5.0) -> bool:
        fin = time.time() + timeout
        while not self.conectado and time.time() < fin:
            time.sleep(0.05)
        return self.conectado

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        self.conectado = not getattr(reason_code, "is_failure", bool(reason_code))
        if self.conectado:
            client.subscribe(TOPICO_CONTROL, qos=1)      # se vuelve a suscribir al reconectar

    def _on_disconnect(self, client, userdata, *args):
        self.conectado = False

    def _on_message(self, client, userdata, msg):
        cmd = parse_control(msg.payload)
        if cmd and not getattr(msg, "retain", False):    # un comando retenido es viejo: se ignora
            self._cola.put(cmd)

    def comandos(self) -> list[str]:
        out = []
        while True:
            try:
                out.append(self._cola.get_nowait())
            except queue.Empty:
                return out

    def publicar(self, est: Estado, sesion: str, ts: float | None = None) -> dict:
        m = mensaje(est, sesion, time.time() if ts is None else ts)
        if self.conectado:
            self.client.publish(TOPICO_ESTADO, json.dumps(m, ensure_ascii=False), qos=self.qos)
            self.publicados += 1
        return m

    def cerrar(self):
        self.client.loop_stop()
        self.client.disconnect()
