"""Etiquetas que el experimentador marca con el teclado mientras se graba.
Dan la "verdad" para ver qué rasgos separan cada actividad."""

LABELS = {
    0: "sin_etiqueta",
    1: "escribiendo",
    2: "leyendo",
    3: "pensando",          # mira arriba / al vacío, mano en la barbilla
    4: "mirando_lado",      # voltea a un lado, habla con alguien
    5: "celular",
    6: "cabeza_abajo",      # recargado / simulando dormir
    7: "computadora",
    8: "fuera",             # se levanta (simula ir al baño)
}

# Las que la propuesta B considera "línea base" (concentrado)
BASELINE = {1, 2, 7}


def help_text() -> str:
    return "  ".join(f"[{k}] {v}" for k, v in LABELS.items())
