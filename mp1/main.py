#!/usr/bin/env python3
"""Arranque del robot mascota en la mp1 con un solo comando (solo lanza procesos).

Desde la laptop:
    ssh -t mp1c "date -s @$(date +%s) >/dev/null; python3 /home/root/main.py"
    ssh -t mp1c "date -s @$(date +%s) >/dev/null; python3 /home/root/main.py --visor"   # demo
Detener: Ctrl+C en esa terminal, o desde otra:  ssh mp1c python3 /home/root/main.py --parar

1. Se niega si alguien más lee el stream de la cámara (atiende un solo lector).
2. Espera al broker (localhost:1883) y a la cámara (stream 200).
3. Lanza la visión con los argumentos de siempre y la voz con nice (si existe MicExterno).
4. Si uno se cae, lo relanza con espera creciente (2, 4, 8… hasta 60 s) y lo anota en el log.
5. Ctrl+C, SIGTERM o SIGHUP detienen todo lo que lanzó (grupo de procesos completo).

No modifica nada de vision_mascota (congelada) ni graba imágenes o audio (RNF-06).
"""
import argparse
import collections
import ctypes
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request

VISION_DIR = "/home/root/vision_mascota"
VOZ = "/home/root/voz/reconocimiento.py"
STREAM = "http://192.168.50.10:81/stream"
CUERPO_IP = "192.168.50.11"                # concesión fija (de la MAC vieja, hasta cambiarla tras P06/P07)
CUERPO_MACS = ("80:f3:da:53:f4:40", "80:f3:da:53:80:8c")   # cuerpo viejo y nuevo: se acepta en cualquier IP
LOG = "/home/root/mascota_main.log"
LECTORES = ("mascota_vivo.py", "record_exp02.py", "measure_stream.py", "main.py")
ESPERA_MAX = 60.0
ESTABLE_S = 60.0                           # si corrió más que esto, la espera vuelve a 2 s

_log_lock = threading.Lock()


def log(quien, texto, archivo=True):
    linea = f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{quien}] {texto}"
    with _log_lock:
        print(linea[11:], flush=True)
        if archivo:
            try:
                with open(LOG, "a") as f:
                    f.write(linea + "\n")
            except OSError:
                pass


# ---------- comprobaciones (solo leen) ----------

def mis_ancestros():
    pids, pid = set(), os.getpid()
    while pid > 1:
        pids.add(pid)
        try:
            with open(f"/proc/{pid}/stat") as f:
                pid = int(f.read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return pids


def otros_lectores(nombres=LECTORES):
    """(pid, argv) de procesos python con mascota_vivo.py, record_exp02.py, measure_stream.py u otro main.py."""
    propios, hallados = mis_ancestros(), []
    for d in os.listdir("/proc"):
        if not d.isdigit() or int(d) in propios:
            continue
        try:
            with open(f"/proc/{d}/cmdline", "rb") as f:
                argv = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
        except OSError:
            continue
        if (argv and os.path.basename(argv[0]).startswith("python")
                and any(os.path.basename(x) in nombres for x in argv[1:4])):
            hallados.append((int(d), " ".join(argv)))
    return hallados


def broker_listo():
    try:
        with socket.create_connection(("127.0.0.1", 1883), timeout=2):
            return True
    except OSError:
        return False


def stream_listo():
    try:
        with urllib.request.urlopen(STREAM, timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def esperar(nombre, prueba, parar, aviso_s=15):
    t0, aviso = time.time(), 0.0
    while not parar.is_set():
        if prueba():
            return time.time() - t0
        if time.time() - aviso > aviso_s:
            aviso = time.time()
            log("main", f"esperando {nombre}... ({time.time() - t0:.0f} s)", archivo=False)
        parar.wait(2)
    return None


def _ips_del_cuerpo():
    """IPs que el AP asocia a una MAC del cuerpo: tabla de vecinos y concesiones del DHCP."""
    ips = []
    try:
        vecinos = subprocess.run(["ip", "neigh"], capture_output=True, text=True, timeout=3).stdout
        leases = subprocess.run(["networkctl", "status", "wlan0"], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return ips
    for l in vecinos.splitlines():                     # "192.168.50.130 dev wlan0 lladdr 80:f3:... REACHABLE"
        if any(m in l.lower() for m in CUERPO_MACS) and "FAILED" not in l:
            ips.append(l.split()[0])
    for l in leases.splitlines():                      # "... 192.168.50.130 (to 80:f3:da:53:80:8c)"
        if "(to " in l and any(m in l.lower() for m in CUERPO_MACS):
            ips.append(l.split("(to")[0].split()[-1])
    return ips


def cuerpo():
    """Ping al cuerpo en .11 o en la IP que tenga su MAC (cualquier IP vale)."""
    vistos = []
    for ip in [CUERPO_IP] + _ips_del_cuerpo():
        if ip in vistos:
            continue
        vistos.append(ip)
        if subprocess.run(["ping", "-c", "2", "-W", "1", ip], capture_output=True).returncode == 0:
            return f"OK ({ip}{'' if ip == CUERPO_IP else ', sin la concesión fija'})"
    return f"NO responde (probé {', '.join(vistos)})"


def hay_microfono():
    try:
        with open("/proc/asound/cards") as f:
            return "MicExterno" in f.read()
    except OSError:
        return False


# ---------- procesos ----------

_libc = ctypes.CDLL("libc.so.6", use_errno=True)


def _al_hijo():
    os.setsid()                       # grupo propio: se detiene completo (p. ej. voz + arecord)
    _libc.prctl(1, signal.SIGTERM)    # PR_SET_PDEATHSIG: si main.py muere de golpe, el hijo recibe SIGTERM


class Proceso:
    def __init__(self, nombre, cmd, cwd, parar):
        self.nombre, self.cmd, self.cwd, self.parar = nombre, cmd, cwd, parar
        self.p = None
        self.cola = collections.deque(maxlen=5)
        self.hilo = threading.Thread(target=self._vigilar, daemon=True)
        self.lanzado = threading.Event()

    def _vigilar(self):
        espera = 2.0
        while not self.parar.is_set():
            t0 = time.time()
            self.p = subprocess.Popen(self.cmd, cwd=self.cwd, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True, bufsize=1,
                                      env={**os.environ, "PYTHONUNBUFFERED": "1"}, preexec_fn=_al_hijo)
            log(self.nombre, f"lanzado (pid {self.p.pid}): {' '.join(self.cmd)}")
            self.lanzado.set()
            for linea in self.p.stdout:
                linea = linea.rstrip()
                self.cola.append(linea)
                print(f"{time.strftime('%H:%M:%S')} [{self.nombre}] {linea}", flush=True)
            codigo = self.p.wait()
            if self.parar.is_set():
                return
            if time.time() - t0 > ESTABLE_S:
                espera = 2.0
            log(self.nombre, f"se cayó (código {codigo}, tras {time.time() - t0:.0f} s); "
                             f"relanzo en {espera:.0f} s. Últimas líneas: {' | '.join(self.cola)}")
            if self.parar.wait(espera):
                return
            espera = min(espera * 2, ESPERA_MAX)

    def detener(self):
        p = self.p
        if not p or p.poll() is not None:
            return
        for sig, t in ((signal.SIGINT, 8), (signal.SIGTERM, 4), (signal.SIGKILL, 2)):
            try:
                os.killpg(p.pid, sig)
            except ProcessLookupError:
                break
            try:
                p.wait(t)
                break
            except subprocess.TimeoutExpired:
                continue
        try:
            os.killpg(p.pid, signal.SIGKILL)   # restos del grupo (arecord, etc.)
        except ProcessLookupError:
            pass
        log(self.nombre, f"detenido (código {p.returncode})")


def parar_otro():
    """SIGTERM al main.py que corre (él detiene a sus hijos) y espera a que todo termine."""
    otros = otros_lectores(("main.py",))
    if not otros:
        print("no hay ningún main.py corriendo")
        return 0
    for pid, cmd in otros:
        print(f"deteniendo pid {pid}: {cmd}")
        os.kill(pid, signal.SIGTERM)
    t0 = time.time()
    while time.time() - t0 < 25:
        if not otros_lectores():
            print("detenido: no queda ningún lector del stream")
            return 0
        time.sleep(0.5)
    print("SIGUE CORRIENDO tras 25 s:", otros_lectores())
    return 1


def main():
    ap = argparse.ArgumentParser(description="Arranca visión + voz del robot mascota en la mp1")
    ap.add_argument("--visor", action="store_true", help="visor MJPEG en el puerto 8080 (demo)")
    ap.add_argument("--sin-voz", action="store_true")
    ap.add_argument("--parar", action="store_true", help="detiene el main.py que esté corriendo")
    a = ap.parse_args()
    if a.parar:
        sys.exit(parar_otro())

    parar = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, lambda n, f: parar.set())

    log("main", f"arrancando{' con visor' if a.visor else ''}")
    otros = otros_lectores()
    if otros:
        log("main", "ME NIEGO: la cámara atiende un solo lector y ya hay otro:")
        for pid, cmd in otros:
            log("main", f"  pid {pid}: {cmd}")
        sys.exit(1)

    t_broker = esperar("al broker (localhost:1883)", broker_listo, parar)
    t_cam = None if t_broker is None else esperar(f"a la cámara ({STREAM})", stream_listo, parar)
    if t_cam is None:
        log("main", "detenido antes de lanzar nada")
        return
    time.sleep(1)                     # que la cámara suelte la conexión de prueba

    vision_cmd = [sys.executable, "scripts/mascota_vivo.py", "--backend", "stai", "--model", "auto",
                  "--src", STREAM, "--headless", "--mqtt", "localhost", "--esperar-inicio"]
    if a.visor:
        vision_cmd += ["--stream", "8080"]
    procesos = [Proceso("vision", vision_cmd, VISION_DIR, parar)]
    if a.sin_voz:
        voz = "NO (--sin-voz)"
    elif not hay_microfono():
        voz = "NO (no hay tarjeta MicExterno: falta el overlay)"
    else:
        procesos.append(Proceso("voz", ["nice", "-n", "10", sys.executable, VOZ], os.path.dirname(VOZ), parar))
        voz = "lanzada (nice 10)"
    for p in procesos:
        p.hilo.start()
        p.lanzado.wait(5)
    estado_cuerpo = cuerpo()

    resumen = [f"broker  OK ({t_broker:.0f} s)",
               f"cámara  OK, stream 200 ({t_cam:.0f} s)",
               f"cuerpo  {estado_cuerpo}",
               f"visión  lanzada (pid {procesos[0].p.pid}){', visor en :8080' if a.visor else ''}",
               f"voz     {voz}"]
    log("main", "===== RESUMEN =====\n  " + "\n  ".join(resumen) + "\n===================")
    if not voz.startswith("lanzada"):
        log("main", """sin voz, iniciar con: mosquitto_pub -t mascota/voz -m '{"palabra":"iniciar","conf":1}'""",
            archivo=False)

    while not parar.wait(1):          # con timeout para que las señales se atiendan
        pass
    log("main", "deteniendo...")
    for p in reversed(procesos):
        p.detener()
    log("main", "todo detenido")


if __name__ == "__main__":
    main()
