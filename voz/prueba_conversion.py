#!/usr/bin/env python3
"""Prueba (b): la conversión con numpy da EXACTAMENTE los mismos bytes que la de la entrega.

    python3 voz/prueba_conversion.py        (en la laptop o en la mp1)

Compara a_pcm16() contra el código original (struct + comprensión de lista, copiado tal cual
de voz/entrega_robot/reconocimiento.py) con bloques aleatorios, extremos de int32, silencio y
tamaños que no son múltiplos de 6 muestras. También mide cuánto tarda cada una.
"""
import struct
import sys
import time
import types
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from reconocimiento import a_pcm16
except ImportError:                       # laptop sin vosk/paho: solo hace falta a_pcm16
    for nombre in ("vosk", "paho", "paho.mqtt", "paho.mqtt.client"):
        sys.modules.setdefault(nombre, types.ModuleType(nombre))
    sys.modules["vosk"].Model = sys.modules["vosk"].KaldiRecognizer = sys.modules["vosk"].SetLogLevel = None
    from reconocimiento import a_pcm16


def original(datos):
    muestras = struct.unpack(
        "<" + "i" * (len(datos)//4), datos
    )

    mono = [
        (muestras[i] + muestras[i+2] +
         muestras[i+4]) // (3 * 65536)
        for i in range(0, len(muestras)-5, 6)
    ]

    return struct.pack(
        "<" + "h" * len(mono), *mono
    )


def main():
    rng = np.random.default_rng(20261130)
    casos = []
    for n in (38400, 38400, 38400, 24, 48, 4 * 7, 4 * 11, 4 * 600 + 8, 0, 4):
        casos.append(("aleatorio", rng.integers(-2**31, 2**31, n // 4, dtype=np.int64).astype("<i4").tobytes()))
    extremos = np.array([2**31 - 1, 0, 2**31 - 1, 0, 2**31 - 1, 0,
                         -2**31, 0, -2**31, 0, -2**31, 0,
                         -1, 0, -1, 0, -1, 0,
                         65535, 0, 65536, 0, -65537, 0], dtype="<i4")
    casos.append(("extremos", np.tile(extremos, 400).tobytes()))
    casos.append(("silencio", bytes(38400)))
    # como el INMP441: 24 bits útiles con el byte bajo en 0 y el canal derecho en 0
    inmp = (rng.integers(-2**23, 2**23, 9600, dtype=np.int64) << 8).astype("<i4")
    inmp[1::2] = 0
    casos.append(("inmp441", inmp.tobytes()))

    fallos = 0
    for nombre, datos in casos:
        a, b = original(datos), a_pcm16(datos)
        ok = a == b
        fallos += not ok
        print(f"{'OK   ' if ok else 'FALLA'} {nombre:10s} {len(datos):6d} B -> {len(a):5d} B")

    datos = casos[0][1]
    for f in (original, a_pcm16):
        t0 = time.perf_counter()
        for _ in range(50):
            f(datos)
        print(f"{f.__name__:9s}: {(time.perf_counter() - t0) / 50 * 1000:.2f} ms por bloque de 38400 B (0.2 s de audio)")

    print("TODO IGUAL" if not fallos else f"{fallos} CASOS DISTINTOS")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
