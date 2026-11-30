#pragma once
#include "logica.h"

// Los 2 ojos: dos SH1106 con la misma direccion en el mismo bus (21/22) reciben los mismos
// bytes, asi que cada pantalla dibuja UN ojo centrado y la expresion tiene que ser simetrica.
void caraIniciar();
void caraDibujar(const Logica& l, uint32_t ms);
