#pragma once
#include <Arduino.h>

// Unico lugar que decide si el nino esta leyendo.
// Hoy: boton de prueba. Despues: ultrasonico, paso de pagina, camara, etc.
void sensorIniciar();
bool sensorNinoLeyendo();
