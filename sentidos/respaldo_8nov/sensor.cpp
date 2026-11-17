#include "sensor.h"
#include "config.h"

static bool estado = true;
static bool previo = HIGH;
static unsigned long ultimoCambio = 0;

void sensorIniciar() {
  pinMode(PIN_BOTON, INPUT_PULLUP);
}

// Modo prueba: cada pulsacion alterna "leyendo" / "distraido"
bool sensorNinoLeyendo() {
  bool b = digitalRead(PIN_BOTON);
  if (previo == HIGH && b == LOW && millis() - ultimoCambio > 200) {
    estado = !estado;
    ultimoCambio = millis();
  }
  previo = b;
  return estado;
}
