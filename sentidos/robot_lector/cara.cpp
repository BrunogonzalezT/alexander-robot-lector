#include "cara.h"
#include "config.h"
#include "graficos.h"

static U8G2_SH1106_128X64_NONAME_1_HW_I2C pantalla(U8G2_R0, U8X8_PIN_NONE);

// ---------- Particulas (corazones/estrellas al festejar) ----------
struct Particula { float x, y, v; bool estrella, viva; };
static Particula parts[8];

// ---------- Piezas de la cara ----------
enum Ojo  { O_ABIERTO, O_MEDIO, O_FELIZ, O_CERRADO, O_ENOJO };
enum Boca { B_W, B_SONRISA, B_YAY, B_RECTA, B_O, B_ONDA };

const int OJO_IZQ = 38, OJO_DER = 90, OJO_Y = 26;

static void ojo(int x, int y, Ojo m, int mirar, int parpado, int lado) {
  switch (m) {
    case O_ABIERTO:
    case O_MEDIO:
      pantalla.drawDisc(x + mirar, y, 11);
      pantalla.setDrawColor(0);                              // brillos kawaii
      pantalla.drawDisc(x + mirar - 4, y - 4, 3);
      pantalla.drawDisc(x + mirar + 4, y + 4, 1);
      if (m == O_MEDIO && parpado > 0) pantalla.drawBox(x - 13, y - 13, 27, parpado);
      pantalla.setDrawColor(1);
      if (m == O_MEDIO && parpado > 0) pantalla.drawBox(x - 10, y - 13 + parpado, 21, 2);
      break;
    case O_FELIZ:   // ^
      dibujarArco(pantalla, x, y + 5, 9, U8G2_DRAW_UPPER_LEFT | U8G2_DRAW_UPPER_RIGHT, 3);
      break;
    case O_CERRADO: // u
      dibujarArco(pantalla, x, y - 3, 9, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT, 3);
      break;
    case O_ENOJO:   // >  <
      for (int g = -1; g <= 1; g++) {
        pantalla.drawLine(x - 7 * lado, y - 7 + g, x + 6 * lado, y + g);
        pantalla.drawLine(x + 6 * lado, y + g, x - 7 * lado, y + 7 + g);
      }
      break;
  }
}

static void ojos(Ojo m, int y, int mirar = 0, int parpado = 0) {
  ojo(OJO_IZQ, y, m, mirar, parpado, 1);
  ojo(OJO_DER, y, m, mirar, parpado, -1);
}

static void cachetes(int y) {           // sonrojo con patron de puntos
  const int cx[2] = {22, 106};
  for (int k = 0; k < 2; k++)
    for (int dx = -7; dx <= 7; dx++)
      for (int dy = -3; dy <= 3; dy++)
        if (dx * dx * 9 + dy * dy * 49 <= 441 && ((dx + dy) & 1) == 0)
          pantalla.drawPixel(cx[k] + dx, y + dy);
}

static void boca(Boca b, int y = 46) {
  switch (b) {
    case B_W:
      dibujarArco(pantalla, 60, y, 4, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT, 2);
      dibujarArco(pantalla, 68, y, 4, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT, 2);
      break;
    case B_SONRISA:
      dibujarArco(pantalla, 64, y - 5, 6, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT, 2);
      break;
    case B_YAY:
      pantalla.drawDisc(64, y - 1, 7, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT);
      break;
    case B_RECTA:
      pantalla.drawBox(59, y + 1, 10, 2);
      break;
    case B_O:
      dibujarArco(pantalla, 64, y + 2, 3, U8G2_DRAW_ALL, 2);
      break;
    case B_ONDA:
      for (int g = 0; g < 2; g++)
        for (int i = 0; i < 4; i++)
          pantalla.drawLine(56 + i * 4, y + 3 - (i % 2 ? 0 : 3) + g, 60 + i * 4, y + 3 - (i % 2 ? 3 : 0) + g);
      break;
  }
}

static void venita(int x, int y) {      // simbolo de enojo anime
  pantalla.drawCircle(x,     y,     4, U8G2_DRAW_LOWER_RIGHT);
  pantalla.drawCircle(x + 9, y,     4, U8G2_DRAW_LOWER_LEFT);
  pantalla.drawCircle(x,     y + 9, 4, U8G2_DRAW_UPPER_RIGHT);
  pantalla.drawCircle(x + 9, y + 9, 4, U8G2_DRAW_UPPER_LEFT);
}

static void lagrima(int x, int y) {
  pantalla.drawDisc(x, y, 2);
  pantalla.drawTriangle(x - 2, y, x, y - 6, x + 2, y);
}

// ---------- Una funcion por estado ----------
static void caraLeyendo(const Robot& r, bool parp) {
  if (r.energia >= UMBRAL_FELIZ) {
    int bob = (int)round(sin(r.t * 4) * 1.5);
    ojos(parp ? O_CERRADO : O_ABIERTO, OJO_Y + bob);
    cachetes(42 + bob);
    boca(B_W, 46 + bob);
  } else if (r.energia >= UMBRAL_CONTENTO) {
    ojos(parp ? O_CERRADO : O_ABIERTO, OJO_Y);
    boca(B_SONRISA);
  } else {                                           // recuperandose
    bool muyCansado = r.energia < UMBRAL_CANSADO;
    ojos(parp ? O_CERRADO : O_MEDIO, OJO_Y, 0, muyCansado ? 13 : 9);
    boca(muyCansado ? B_RECTA : B_SONRISA);
    if (muyCansado) { pantalla.setFont(u8g2_font_6x10_tf); pantalla.drawStr(114, 12 - ((int)(r.t * 1.5) % 3) * 2, "z"); }
  }
}

static void caraDuda(const Robot& r, bool parp) {
  int mirar = sin(r.t * 2.2) > 0 ? 4 : -4;
  ojos(parp ? O_CERRADO : O_ABIERTO, OJO_Y, mirar);
  boca(B_O);
  pantalla.setFont(u8g2_font_7x13B_tf);
  pantalla.drawStr(112, 14 - (int)(fabs(sin(r.t * 3)) * 3), "?");
}

static void caraEnojado(const Robot& r) {
  ojos(O_ENOJO, OJO_Y);
  boca(B_O);
  cachetes(42);
  if ((int)(r.t * 3) % 2) venita(108, 4);
}

static void caraTriste(const Robot& r) {
  ojos(O_ABIERTO, OJO_Y);
  for (int g = 0; g < 2; g++) {                       // cejas tristes
    pantalla.drawLine(26, 10 + g, 44, 6 + g);
    pantalla.drawLine(102, 10 + g, 84, 6 + g);
  }
  lagrima(24, 38 + (int)fmod(r.t * 14, 18));
  boca(B_ONDA);
}

static void caraDormido(const Robot& r) {
  ojos(O_CERRADO, OJO_Y);
  boca(B_RECTA, 47);
  int rad = 2 + (int)(fabs(sin(r.t * 1.2)) * 5);       // burbujita
  pantalla.drawCircle(80, 46 - rad / 2, rad);
  float k = fmod(r.t * 8, 24);
  pantalla.setFont(u8g2_font_6x10_tf);
  pantalla.drawStr(110, 22 - (int)(k * 0.6), "z");
  pantalla.setFont(u8g2_font_7x13B_tf);
  pantalla.drawStr(116, 14 - (int)(fmod(k, 12) * 0.4), "Z");
}

static void caraDespierta(const Robot& r) {
  float p = (millis() - r.inicioEvento) / (MS_DESPIERTA * 0.8f);
  if (p > 1) p = 1;
  if (p < 0.3) ojos(O_CERRADO, OJO_Y);
  else ojos(O_MEDIO, OJO_Y, 0, (int)(16 * (1 - p)));
  boca(B_O);
  pantalla.setFont(u8g2_font_7x13B_tf);
  pantalla.drawStr(114, 14, "!");
}

static void caraFestejo(const Robot& r) {           // REGRESO y META
  int bob = -(int)(fabs(sin(r.t * 8)) * 4);
  ojos(O_FELIZ, OJO_Y + bob);
  cachetes(42 + bob);
  boca(B_YAY, 46 + bob);
}

// ---------- Particulas: se actualizan una vez por cuadro ----------
static void actualizarParticulas(const Robot& r) {
  if (r.cambio) for (auto& p : parts) p.viva = false;
  bool festejo = (r.estado == REGRESO || r.estado == META);
  if (festejo && random(100) < 25) {
    for (auto& p : parts) if (!p.viva) {
      p = {(float)random(6, 118), 64, (float)random(20, 40) / 60.0f,
           r.estado == META && random(2), true};
      break;
    }
  }
  for (auto& p : parts) if (p.viva) { p.y -= p.v * 3; if (p.y < -8) p.viva = false; }
}

static void dibujarParticulas() {
  for (auto& p : parts)
    if (p.viva) dibujarBits(pantalla, p.estrella ? BMP_ESTRELLA : BMP_CORAZON, (int)p.x, (int)p.y);
}

// ---------- API publica ----------
void caraIniciar() {
  pantalla.begin();
}

void caraDibujar(const Robot& r) {
  actualizarParticulas(r);
  bool parp = robotParpadea(r);

  pantalla.firstPage();
  do {
    switch (r.estado) {
      case LEYENDO:   caraLeyendo(r, parp); break;
      case DUDA:      caraDuda(r, parp);    break;
      case ENOJADO:   caraEnojado(r);       break;
      case TRISTE:    caraTriste(r);        break;
      case DORMIDO:   caraDormido(r);       break;
      case DESPIERTA: caraDespierta(r);     break;
      case REGRESO:
      case META:      caraFestejo(r);       break;
      default: break;
    }
    dibujarParticulas();
  } while (pantalla.nextPage());
}
