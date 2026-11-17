/*
  ROBOT LECTOR - programa principal
  Requiere la libreria U8g2 (olikraus).

  Flujo:  sensor  ->  maquina de estados  ->  cara + cuerpo
    sensor.cpp   : decide si el nino esta leyendo
    estados.cpp  : energia, estrellas y estado actual del robot
    cara.cpp     : dibuja la pantalla 1 segun el estado
    cuerpo.cpp   : dibuja la pantalla 2 segun el estado
    config.h     : pines y tiempos ajustables
*/
#include "config.h"
#include "sensor.h"
#include "estados.h"
#include "cara.h"
#include "cuerpo.h"

Robot robot;
unsigned long ultimo;

void setup() {
  randomSeed(analogRead(A0));
  sensorIniciar();
  caraIniciar();
  cuerpoIniciar();
  estadosIniciar(robot);
  ultimo = millis();
}

void loop() {
  unsigned long ahora = millis();
  float dt = (ahora - ultimo) / 1000.0f;
  ultimo = ahora;

  estadosActualizar(robot, sensorNinoLeyendo(), dt);
  caraDibujar(robot);
  cuerpoDibujar(robot);
}
