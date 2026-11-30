#pragma once
#include "logica.h"

// TB6612FNG (2 motores) y servo de la camara.
void actuadoresIniciar();               // STBY ya en LOW (setup), motores en 0, servo al angulo fijo
// UNICA funcion que mueve los motores: fuera de JUEGO los deja sin corriente (STBY en LOW).
// El servo no se toca nunca despues de arrancar.
void actuadores(const Logica& l);
