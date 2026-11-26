#!/usr/bin/env python3
"""Graba puertos serie con marca de tiempo (epoch), SOLO LEYENDO: nunca responde a la consola.

Sirve para ver el arranque de la mp1 sin detener U-Boot (una terminal normal contesta el
ESC[6n de U-Boot y esa respuesta corta el autoboot). Si un puerto desaparece (se desconectó
el USB), espera a que vuelva y lo reabre.

    /usr/bin/python3 board/log_consola.py --seg 900 --out /tmp/arranque consola=/dev/ttyACM0 cuerpo=/dev/ttyUSB1

Ojo: abrir el puerto del ESP32 cuerpo lo reinicia (por DTR/RTS de su base).
"""
import argparse
import os
import threading
import time

import serial


def grabar(nombre, puerto, fin, out):
    with open(os.path.join(out, f"{nombre}.txt"), "a") as f:
        def nota(txt):
            f.write("%.1f [log] %s\n" % (time.time(), txt)); f.flush()
        while time.time() < fin:
            try:
                s = serial.Serial(); s.port = puerto; s.baudrate = 115200
                s.dtr = False; s.rts = False; s.timeout = 0.2; s.open()
            except (serial.SerialException, OSError):
                time.sleep(0.5); continue
            nota(f"abierto {puerto}")
            buf = b""
            try:
                while time.time() < fin:
                    buf += s.read(4096)
                    while b"\n" in buf:
                        linea, buf = buf.split(b"\n", 1)
                        f.write("%.1f %s\n" % (time.time(), linea.decode(errors="replace").rstrip())); f.flush()
            except (serial.SerialException, OSError):
                nota(f"se perdió {puerto}")
            finally:
                s.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seg", type=float, default=600)
    ap.add_argument("--out", default=".")
    ap.add_argument("puertos", nargs="+", help="nombre=/dev/ttyX")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fin = time.time() + a.seg
    hs = [threading.Thread(target=grabar, args=(*p.split("=", 1), fin, a.out)) for p in a.puertos]
    for h in hs:
        h.start()
    for h in hs:
        h.join()


if __name__ == "__main__":
    main()
