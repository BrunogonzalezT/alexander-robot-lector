#pragma once
// ============================================================
//  CONFIGURACION GENERAL - aqui ajustas pines y tiempos
// ============================================================

// ---- Pines ----
// Cara:   I2C por hardware (Uno/Nano: SDA=A4, SCK=A5 | ESP32: SDA=21, SCK=22)
// Cuerpo: I2C por software en estos pines (las 2 pantallas tienen la misma direccion 0x3C)
#define CUERPO_SCK   4
#define CUERPO_SDA   5
// OJO en ESP32: GPIO2 es pin de arranque y en muchas DevKit tiene el LED azul
// a tierra; ese LED pelea con el INPUT_PULLUP y el boton puede leer LOW solo.
// Si el boton se comporta raro, pasalo a GPIO 27 o 32.
#define PIN_BOTON    2      // a GND

// ---- Fuente del sensor ----
#define SENSOR_BOTON   0    // modo prueba: el boton alterna leyendo/distraido
#define SENSOR_VISION  1    // veredicto de la mp1 por MQTT; el boton = inicio/fin
#ifndef FUENTE_SENSOR               // se puede forzar al compilar con -DFUENTE_SENSOR=0
#define FUENTE_SENSOR  SENSOR_VISION
#endif

// ---- MQTT (contrato §7.6) ----
#define MQTT_PORT       1883
#define MQTT_CLIENT_ID  "mascota-cuerpo"
#define TOPICO_ESTADO   "mascota/vision/estado"
#define TOPICO_CONTROL  "mascota/vision/control"
#define MS_SIN_VISION   6000    // sin mensajes en 6 s = vision caida

// ---- Reglas de energia ----
#define SEG_GRACIA            5.0f    // tolerancia antes de empezar a perder energia
#define SEG_POR_PUNTO_GANA    2.0f    // leyendo: +1% cada 2 s
#define SEG_POR_PUNTO_PIERDE  1.5f    // distraido: -1% cada 1.5 s
#define SEG_META              300.0f  // 5 min de lectura continua = 1 estrella

// ---- Umbrales de animo (energia %) ----
#define UMBRAL_FELIZ     80
#define UMBRAL_CONTENTO  55
#define UMBRAL_ENOJO     35   // distraido: >= enojado, < triste
#define UMBRAL_CANSADO   35   // leyendo:   <  muy cansado

// ---- Duracion de eventos (ms) ----
#define MS_REGRESO    2000
#define MS_META       2500
#define MS_DESPIERTA  1500
