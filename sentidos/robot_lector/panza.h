#pragma once
#include "logica.h"

// Pantalla de la panza en Wire1 (18/19): barra de energia y un texto o icono por estado.
void panzaIniciar();
void panzaDibujar(const Logica& l, uint32_t ms);
