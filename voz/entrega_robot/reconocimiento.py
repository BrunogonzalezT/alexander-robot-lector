import subprocess
import struct
import json
import os
import threading
import queue
from vosk import Model, KaldiRecognizer, SetLogLevel

COMANDOS = {
    "hola": "Hola, ¿qué tal? ¿Comenzamos?",
    "iniciar": "Iniciando en 3, 2, 1",
    "terminar": "Cancelación exitosa",
    "pausa": "Pausa..."
}

def escuchar(modelo=None):
    SetLogLevel(-1)

    ruta = modelo or os.getenv(
        "VOSK_MODEL",
        "/root/voz/vosk-model-small-es-0.42"
    )

    model = Model(ruta)
    recognizer = KaldiRecognizer(model, 16000)
    recognizer.SetWords(True)

    cola = queue.Queue()

    audio = subprocess.Popen([
        "arecord", "-q",
        "--buffer-time=2000000",
        "-D", "hw:CARD=MicExterno,DEV=0",
        "-f", "S32_LE",
        "-r", "48000",
        "-c", "2",
        "-t", "raw"
    ], stdout=subprocess.PIPE)

    def capturar():
        try:
            while True:
                datos = audio.stdout.read(38400)
                if not datos:
                    break
                cola.put(datos)
        finally:
            cola.put(None)

    threading.Thread(
        target=capturar, daemon=True
    ).start()

    print("Escuchando...", flush=True)

    try:
        while True:
            datos = cola.get()

            if datos is None:
                raise RuntimeError("Captura detenida")

            muestras = struct.unpack(
                "<" + "i" * (len(datos)//4), datos
            )

            mono = [
                (muestras[i] + muestras[i+2] +
                 muestras[i+4]) // (3 * 65536)
                for i in range(0, len(muestras)-5, 6)
            ]

            pcm = struct.pack(
                "<" + "h" * len(mono), *mono
            )

            if recognizer.AcceptWaveform(pcm):
                resultado = json.loads(
                    recognizer.Result()
                )

                texto = resultado.get("text", "")
                palabras = resultado.get("result", [])

                if texto in COMANDOS and palabras:
                    confianza = min(
                        p["conf"] for p in palabras
                    )

                    if confianza >= 0.85:
                        print(COMANDOS[texto], flush=True)
                        yield texto

    finally:
        audio.terminate()
        audio.wait()

if __name__ == "__main__":
    try:
        for comando in escuchar():
            pass
    except KeyboardInterrupt:
        print("\nPrograma detenido")
