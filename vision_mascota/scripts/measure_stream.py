#!/usr/bin/env python3
"""Mide el stream MJPEG de la ESP32-CAM: fps, intervalo p50/p95, huecos > 1 s y reconexiones.

Uso (placa o PC):  python3 scripts/measure_stream.py http://192.168.50.10:81/stream --seg 60
Solo usa la biblioteca estándar (no decodifica JPEG) para medir la red, no la CPU.
No usa `statistics`: la imagen de la MP257 no lo trae.
No guarda imágenes (RNF-06).
"""
import argparse
import json
import time
import urllib.request
from urllib.parse import urlsplit


def leer_partes(url, timeout):
    """Genera (t_llegada, bytes) por cada JPEG del multipart, usando Content-Length."""
    resp = urllib.request.urlopen(url, timeout=timeout)
    try:
        while True:
            largo = None
            while True:
                linea = resp.readline()
                if not linea:
                    return
                linea = linea.strip()
                if linea.lower().startswith(b"content-length:"):
                    largo = int(linea.split(b":")[1])
                elif not linea and largo is not None:
                    break
            datos = resp.read(largo)
            if len(datos) != largo:
                return
            yield time.monotonic(), largo
    finally:
        resp.close()


def status(url):
    p = urlsplit(url)
    try:
        with urllib.request.urlopen(f"http://{p.hostname}/status", timeout=3) as r:
            return json.loads(r.read())
    except (OSError, ValueError) as e:
        return {"error": str(e)}


def rssi(st):
    """RSSI según /status: en SoftAP, cómo oye la cámara a cada cliente; en estación, al router."""
    if "clientes_rssi" in st:
        return f"clientes {st['clientes_rssi']} dBm"
    if "rssi" in st:
        return f"{st['rssi']} dBm"
    return "?"


def pct(xs, q):
    if not xs:
        return float("nan")
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q / 100 * (len(xs) - 1))))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--seg", type=float, default=60)
    ap.add_argument("--hueco", type=float, default=1.0, help="umbral de hueco en segundos")
    ap.add_argument("--timeout", type=float, default=5.0)
    a = ap.parse_args()

    t_st0 = time.monotonic()
    st0 = status(a.url)
    t_st0 = (t_st0 + time.monotonic()) / 2      # el `ms` de la cámara corresponde a este instante
    print("status antes:", json.dumps(st0))
    t0 = time.monotonic()
    llegadas, tamanos, reconexiones = [], [], 0
    while time.monotonic() - t0 < a.seg:
        try:
            for t, n in leer_partes(a.url, a.timeout):
                llegadas.append(t)
                tamanos.append(n)
                if t - t0 >= a.seg:
                    break
            else:
                raise OSError("conexión cerrada")
        except OSError as e:
            reconexiones += 1
            print(f"[{time.monotonic() - t0:6.1f}s] corte ({e}), reconecto")
            time.sleep(0.5)
    dur = time.monotonic() - t0

    dt = [(b - a_) * 1000 for a_, b in zip(llegadas, llegadas[1:])]
    huecos = [d for d in dt if d > a.hueco * 1000]
    print(f"\nCuadros: {len(llegadas)} en {dur:.1f} s -> {len(llegadas) / dur:.2f} fps")
    if dt:
        print(f"Intervalo: p50 {pct(dt, 50):.0f} ms, p95 {pct(dt, 95):.0f} ms, máx {max(dt):.0f} ms")
    if tamanos:
        print(f"Tamaño medio: {sum(tamanos) / len(tamanos) / 1024:.1f} KB/cuadro "
              f"({sum(tamanos) * 8 / dur / 1e6:.2f} Mbit/s)")
    print(f"Huecos > {a.hueco:.0f} s: {len(huecos)}  {[round(h) for h in huecos]}")
    # Cuándo empezó cada hueco (s desde el inicio): sirve para cruzarlo con otros eventos.
    cuando = [round(llegadas[i] - t0, 1) for i, d in enumerate(dt) if d > a.hueco * 1000]
    if cuando:
        print(f"  empiezan en (s): {cuando}")
    print(f"Reconexiones: {reconexiones}")
    st1 = status(a.url)
    print("status después:", json.dumps(st1))
    print(f"RSSI: antes {rssi(st0)}, después {rssi(st1)}")
    eventos_camara(st0, st1, t_st0 - t0)


TIPOS = {0: "fb NULL", 1: "fb lento", 2: "envío lento", 3: "Wi-Fi caído (motivo)"}


def eventos_camara(st0, st1, desfase_s):
    """Firmware con diagnóstico (22 nov): eventos lentos de la cámara en s desde el inicio de la medición."""
    if "ms" not in st0 or "eventos" not in st1:
        return
    claves = ("fb_null", "fb_lento", "envio_lento", "wifi_caidas")
    print("Cámara durante la medición:", {k: st1[k] - st0.get(k, 0) for k in claves},
          f"fb_max_ms {st1['fb_max_ms']}, envio_max_ms {st1['envio_max_ms']}, temp {st1.get('temp_c')} °C")
    for ms, tipo, dur in st1["eventos"]:
        s = (ms - st0["ms"]) / 1000 + desfase_s
        if s >= 0:
            print(f"  [{s:6.1f}s] {TIPOS.get(tipo, tipo)}: {dur}")


if __name__ == "__main__":
    main()
