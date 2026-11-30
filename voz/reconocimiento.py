# Reconocimiento de voz de la mp1 (entrega de la compañera en voz/entrega_robot/).
# Cambios sobre la entrega:
#   (a) gramática restringida a las 4 palabras + "[unk]" (lo demás cae en [unk] y se ignora);
#   (b) conversión 48 kHz estéreo S32 -> 16 kHz mono S16 con numpy, idéntica byte por byte a la
#       original (prueba: voz/prueba_conversion.py);
#   (c) publica cada palabra en mascota/voz {"palabra", "conf"};
#   (e) modelo por defecto en /home/root/voz/.
# No guarda audio (RNF-06): arecord escribe a una tubería y los bloques se descartan al procesarlos.
import subprocess
import json
import os
import threading
import queue
import numpy as np
import paho.mqtt.client as mqtt
from vosk import Model, KaldiRecognizer, SetLogLevel

TOPICO_VOZ = "mascota/voz"
MODELO = "/home/root/voz/vosk-model-small-es-0.42"

COMANDOS = {
    "hola": "Hola, ¿qué tal? ¿Comenzamos?",
    "iniciar": "Iniciando en 3, 2, 1",
    "terminar": "Cancelación exitosa",
    "pausa": "Pausa..."
}
GRAMATICA = ["hola", "iniciar", "terminar", "pausa", "[unk]"]


def a_pcm16(datos):
    """S32_LE estéreo a 48 kHz -> S16_LE mono a 16 kHz, igual que la entrega:
    toma el canal izquierdo de 3 cuadros seguidos, promedia y deja los 16 bits altos
    (suma // (3 * 65536), división entera hacia abajo)."""
    m = np.frombuffer(datos, dtype="<i4", count=len(datos) // 4)
    k = len(range(0, len(m) - 5, 6))          # mismas salidas que el range() de la entrega
    izq = m[:6 * k].reshape(k, 6)[:, 0::2].astype(np.int64)
    return (izq.sum(axis=1) // (3 * 65536)).astype("<i2").tobytes()


def crear_reconocedor(ruta=None):
    SetLogLevel(-1)
    model = Model(ruta or os.getenv("VOSK_MODEL", MODELO))
    recognizer = KaldiRecognizer(model, 16000, json.dumps(GRAMATICA))
    recognizer.SetWords(True)
    return recognizer


def escuchar(modelo=None):
    recognizer = crear_reconocedor(modelo)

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

            if recognizer.AcceptWaveform(a_pcm16(datos)):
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
                        yield texto, confianza

    finally:
        audio.terminate()
        audio.wait()


if __name__ == "__main__":
    # El broker está en la misma mp1. connect_async + loop_start reconecta solo,
    # así que si mosquitto tarda en arrancar no se pierde el reconocimiento.
    cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="voz")
    cliente.connect_async(os.getenv("MQTT_HOST", "localhost"), 1883, 30)
    cliente.loop_start()
    try:
        for comando, confianza in escuchar():
            cliente.publish(TOPICO_VOZ, json.dumps(
                {"palabra": comando, "conf": round(confianza, 3)}))
    except KeyboardInterrupt:
        print("\nPrograma detenido")
    finally:
        cliente.loop_stop()
