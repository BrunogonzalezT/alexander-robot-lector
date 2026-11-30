/*
  ROBOT LECTOR - cuerpo (ESP32 WROOM). Requiere U8g2, PubSubClient y ArduinoJson 7.

  Flujo:  red (vision + voz)  ->  logica  ->  ojos + panza + actuadores
    logica.cpp     : los 9 estados, energia, voz -> control, pausa, juego (funcion pura,
                     probada en la laptop: sentidos/pruebas_logica/correr.sh)
    red.cpp        : Wi-Fi y MQTT (mascota/vision/estado, mascota/voz, mascota/vision/control)
    cara.cpp       : los 2 ojos (misma imagen, expresiones simetricas)
    panza.cpp      : energia y texto por estado (Wire1)
    actuadores.cpp : TB6612 y servo; los motores solo se mueven en JUEGO
    config.h       : pines y red
*/
#include <Wire.h>
#include "config.h"
#include "logica.h"
#include "red.h"
#include "cara.h"
#include "panza.h"
#include "actuadores.h"

Logica logica;
static Estado anterior = (Estado)255;

// Diagnostico permanente: direcciones que contestan en cada bus I2C
static void escanear(TwoWire& bus, const char* nombre) {
  Serial.printf("[i2c] %s:", nombre);
  int n = 0;
  for (uint8_t a = 1; a < 127; a++) {
    bus.beginTransmission(a);
    if (bus.endTransmission() == 0) { Serial.printf(" 0x%02X", a); n++; }
  }
  Serial.println(n ? "" : " (nada)");
}

void setup() {
  pinMode(PIN_STBY, OUTPUT);                 // lo primero: motores sin corriente
  digitalWrite(PIN_STBY, LOW);

  Serial.begin(115200);
  actuadoresIniciar();
  randomSeed(esp_random());

  Wire.begin(PIN_SDA, PIN_SCL);              // ojos (+ VL53L0X)
  Wire1.begin(PIN_PANZA_SDA, PIN_PANZA_SCL, PANZA_I2C_HZ);   // panza
  escanear(Wire,  "Wire  (21/22, ojos 0x3C, VL53L0X 0x29)");
  escanear(Wire1, "Wire1 (18/19, panza 0x3C)");
  caraIniciar();
  panzaIniciar();

  logicaIniciar(logica, millis());
  redIniciar(logica);
  Serial.println("[cuerpo] listo: voz + vision por MQTT, sin boton");
}

void loop() {
  redAtender(logica);                        // mensajes -> logica, comandos -> vision
  uint32_t ms = millis();
  logicaActualizar(logica, ms);
  actuadores(logica);

  if (logica.estado != anterior) {
    Serial.printf("[estado] %s%s%s  energia %.0f %%\n", nombreEstado(logica.estado),
                  logica.motivo[0] ? " / " : "", logica.motivo, logica.energia);
    anterior = logica.estado;
  }

  caraDibujar(logica, ms);
  panzaDibujar(logica, ms);
}
