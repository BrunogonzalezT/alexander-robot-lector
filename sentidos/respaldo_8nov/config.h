#pragma once
// ============================================================
//  CONFIGURACION GENERAL - aqui ajustas pines y tiempos
// ============================================================

// ---- Pines ----
// Cara:   I2C por hardware (Uno/Nano: SDA=A4, SCK=A5 | ESP32: SDA=21, SCK=22)
// Cuerpo: I2C por software en estos pines (las 2 pantallas tienen la misma direccion 0x3C)
#define CUERPO_SCK   4
#define CUERPO_SDA   5
#define PIN_BOTON    2      // boton de prueba (a GND) mientras no hay sensor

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
