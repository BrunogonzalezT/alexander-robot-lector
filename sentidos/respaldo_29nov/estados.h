#pragma once
#include <Arduino.h>

// ============================================================
//  MAQUINA DE ESTADOS DEL ROBOT
//  Estados base (dependen de la energia y del nino):
//    LEYENDO, DUDA, ENOJADO, TRISTE, DORMIDO
//  Eventos (duran unos segundos y luego regresan al estado base):
//    DESPIERTA, REGRESO, META
// ============================================================

enum Estado : uint8_t {
  LEYENDO,     // el nino lee (la cara cambia segun la energia)
  DUDA,        // se acaba de distraer, dentro del tiempo de gracia
  ENOJADO,     // sigue distraido, energia >= UMBRAL_ENOJO
  TRISTE,      // sigue distraido, energia <  UMBRAL_ENOJO
  DORMIDO,     // energia en 0
  DESPIERTA,   // evento: vuelve a leer estando dormido
  REGRESO,     // evento: vuelve a leer despues de distraerse
  META,        // evento: gano una estrella
  NINGUNO
};

struct Robot {
  float energia;          // 0 - 100
  bool  leyendo;          // ultima lectura del sensor
  float tDistraido;       // segundos distraido seguidos
  float tLeyendo;         // segundos leyendo en total
  float tContinuo;        // segundos leyendo sin parar (para la meta)
  float t;                // reloj para animaciones (s)
  uint8_t estrellas;

  Estado estado;          // estado actual (lo que se dibuja)
  Estado siguiente;       // evento encadenado (DESPIERTA -> REGRESO)
  bool   enEvento;
  bool   cambio;          // true en el primer ciclo de un estado nuevo
  unsigned long inicioEvento, finEvento;
  unsigned long finParpadeo, sigParpadeo;
};

void estadosIniciar(Robot& r);
void estadosActualizar(Robot& r, bool ninoLeyendo, float dt);
bool robotParpadea(const Robot& r);
