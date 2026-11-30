#!/usr/bin/env python3
"""Cuerpo simulado en la laptop: la MISMA logica.cpp del ESP32 (por ctypes) conectada al broker.
Sirve para probar vision_falsa.py --prueba sin grabar el ESP32.
  sh sentidos/pruebas_logica/cuerpo_simulado.sh 192.168.1.1
"""
import ctypes, json, sys, time
import paho.mqtt.client as mqtt

lib = ctypes.CDLL(sys.argv[1])
host = sys.argv[2] if len(sys.argv) > 2 else "localhost"
lib.l_nueva.restype = ctypes.c_void_p
lib.l_json.restype = ctypes.c_char_p
lib.l_nombre_cmd.restype = ctypes.c_char_p
for f in ("l_vision", "l_voz", "l_actualizar", "l_cmd", "l_json", "l_estado"):
    getattr(lib, f).argtypes = [ctypes.c_void_p] + {"l_vision": [ctypes.c_uint32] + [ctypes.c_char_p] * 3,
                                                   "l_voz": [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_float],
                                                   "l_actualizar": [ctypes.c_uint32], "l_json": [ctypes.c_uint32]}.get(f, [])
T0 = time.monotonic()
ms = lambda: int((time.monotonic() - T0) * 1000)
L = lib.l_nueva(ms())
cola = []

def al_recibir(c, ud, m):
    try:
        d = json.loads(m.payload)
    except ValueError:
        return
    cola.append((m.topic, d))

cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="mascota-cuerpo-simulado")
cli.on_message = al_recibir
cli.on_connect = lambda c, *a: c.subscribe([("mascota/vision/estado", 0), ("mascota/voz", 0)])
cli.connect(host, 1883, 30)
cli.loop_start()
anterior, t_pub = None, 0
b = lambda s: (s or "").encode() if not isinstance(s, bytes) else s
while True:
    while cola:
        top, d = cola.pop(0)
        if top == "mascota/vision/estado":
            lib.l_vision(L, ms(), b(d.get("estado")), b(d.get("motivo")), b(d.get("sesion")))
        else:
            ok = lib.l_voz(L, ms(), b(d.get("palabra")), float(d.get("conf", 1.0)))
            print(f"[voz] {d.get('palabra')} -> {'aceptada' if ok else 'ignorada'}", flush=True)
    while (c := lib.l_cmd(L)):
        cmd = lib.l_nombre_cmd(c).decode()
        cli.publish("mascota/vision/control", json.dumps({"cmd": cmd}))
        print(f"[control] {cmd}", flush=True)
    lib.l_actualizar(L, ms())
    e = lib.l_estado(L)
    if e != anterior or ms() - t_pub >= 5000:
        cli.publish("mascota/cuerpo/estado", lib.l_json(L, ms()).decode())
        anterior, t_pub = e, ms()
    time.sleep(0.05)
