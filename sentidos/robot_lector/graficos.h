#pragma once
#include <U8g2lib.h>

// Mini mapas de bits 7x6 (bit 6 = columna izquierda)
extern const uint8_t BMP_CORAZON[6];
extern const uint8_t BMP_CORAZON_VACIO[6];
extern const uint8_t BMP_ESTRELLA[6];

// Dibuja un mapa 7x6 escalado. mitad=true rellena la mitad izquierda (medio corazon)
void dibujarBits(U8G2& d, const uint8_t* m, int x, int y, uint8_t escala = 1, bool mitad = false);

// Circulo/arco grueso usando cuadrantes de U8g2 (U8G2_DRAW_UPPER_LEFT, etc.)
void dibujarArco(U8G2& d, int x, int y, int radio, uint8_t cuadrantes, uint8_t grosor);
