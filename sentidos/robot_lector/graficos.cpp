#include "graficos.h"

const uint8_t BMP_CORAZON[6]       = {0x36, 0x7F, 0x7F, 0x3E, 0x1C, 0x08};
const uint8_t BMP_CORAZON_VACIO[6] = {0x36, 0x49, 0x41, 0x22, 0x14, 0x08};
const uint8_t BMP_ESTRELLA[6]      = {0x08, 0x1C, 0x7F, 0x3E, 0x36, 0x41};

void dibujarBits(U8G2& d, const uint8_t* m, int x, int y, uint8_t escala, bool mitad) {
  for (uint8_t j = 0; j < 6; j++) {
    for (uint8_t i = 0; i < 7; i++) {
      uint8_t mascara = 0x40 >> i;
      bool on = (m[j] & mascara) || (mitad && i < 4 && (BMP_CORAZON[j] & mascara));
      int px = x + i * escala, py = y + j * escala;
      if (on && px >= 0 && py >= 0) d.drawBox(px, py, escala, escala);
    }
  }
}

void dibujarArco(U8G2& d, int x, int y, int radio, uint8_t cuadrantes, uint8_t grosor) {
  for (uint8_t g = 0; g < grosor; g++) d.drawCircle(x, y, radio - g, cuadrantes);
}
