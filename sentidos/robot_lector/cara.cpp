#include "cara.h"
#include "config.h"
#include "graficos.h"
#include <Arduino.h>

// Pantalla de un ojo (las 2 reciben lo mismo). Bufer completo: un envio por cuadro.
static U8G2_SH1106_128X64_NONAME_F_HW_I2C pantalla(U8G2_R0, U8X8_PIN_NONE);

// ---------- Particulas (corazones/estrellas al festejar) ----------
struct Particula { float x, y, v; bool estrella, viva; };
static Particula parts[8];

// ---------- Ojo (centrado; todas las formas son simetricas izquierda-derecha) ----------
enum Ojo { O_ABIERTO, O_MEDIO, O_FELIZ, O_CERRADO, O_LINEA, O_ENOJO, O_TRISTE };
static const int CX = 64, CY = 32, R = 22;

static void brillos(int x, int y) {
  pantalla.setDrawColor(0);
  pantalla.drawDisc(x - 8, y - 8, 6);
  pantalla.drawDisc(x + 9, y + 9, 2);
  pantalla.setDrawColor(1);
}

// parpado: pixeles tapados desde arriba (0 = nada)
static void ojo(Ojo m, int dx = 0, int dy = 0, int parpado = 0) {
  int x = CX + dx, y = CY + dy;
  switch (m) {
    case O_ABIERTO:
    case O_MEDIO:
      pantalla.drawDisc(x, y, R);
      brillos(x, y);
      if (m == O_MEDIO && parpado > 0) {
        pantalla.setDrawColor(0);
        pantalla.drawBox(x - R - 1, y - R - 1, 2 * R + 3, parpado);
        pantalla.setDrawColor(1);
        pantalla.drawBox(x - R + 3, y - R - 1 + parpado, 2 * R - 5, 3);      // borde del parpado
      }
      break;
    case O_FELIZ:      // ^
      dibujarArco(pantalla, x, y + 8, R - 2, U8G2_DRAW_UPPER_LEFT | U8G2_DRAW_UPPER_RIGHT, 6);
      break;
    case O_CERRADO:    // u
      dibujarArco(pantalla, x, y - 6, R - 2, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT, 5);
      break;
    case O_LINEA:      // dormido / parpadeo
      pantalla.drawRBox(x - R, y - 2, 2 * R + 1, 5, 2);
      break;
    case O_ENOJO:      // parpado plano: el ojo cortado en recto por arriba y un ceno grueso
      pantalla.drawDisc(x, y + 4, R);
      brillos(x, y + 6);
      pantalla.setDrawColor(0);
      pantalla.drawBox(x - R - 1, 0, 2 * R + 3, y - 4);
      pantalla.setDrawColor(1);
      pantalla.drawBox(x - R - 4, y - 10, 2 * R + 9, 5);
      break;
    case O_TRISTE:     // parpado caido y lagrima al centro
      pantalla.drawDisc(x, y + 4, R - 2);
      brillos(x, y + 4);
      pantalla.setDrawColor(0);
      pantalla.drawBox(x - R - 1, 0, 2 * R + 3, y - 6);
      pantalla.setDrawColor(1);
      pantalla.drawBox(x - R + 2, y - 7, 2 * R - 3, 3);
      break;
  }
}

static void lagrima(float t) {
  int y = 40 + (int)fmod(t * 14, 22);
  pantalla.drawDisc(CX, y, 3);
  pantalla.drawTriangle(CX - 3, y, CX, y - 7, CX + 3, y);
}

static void zetas(float t) {   // centradas: salen arriba del ojo
  pantalla.setFont(u8g2_font_6x10_tf);
  int k = (int)(t * 6) % 18;
  pantalla.drawStr(CX - 3, 20 - k / 2, "z");
}

// ---------- Parpadeo aleatorio ----------
static uint32_t finParpadeo = 0, sigParpadeo = 3000;
static bool parpadea(uint32_t ms) {
  if (ms >= sigParpadeo) { finParpadeo = ms + 150; sigParpadeo = ms + random(2000, 5000); }
  return ms < finParpadeo;
}

// ---------- Particulas: se actualizan una vez por cuadro ----------
static Evento eventoPrevio = EV_NINGUNO;
static void actualizarParticulas(const Logica& l) {
  if (l.evento != eventoPrevio) { for (auto& p : parts) p.viva = false; eventoPrevio = l.evento; }
  bool festejo = (l.evento == EV_REGRESO || l.evento == EV_META || l.estado == RESUMEN);
  if (festejo && random(100) < 25) {
    for (auto& p : parts) if (!p.viva) {
      p = {(float)random(6, 118), 64, (float)random(20, 40) / 60.0f, l.evento == EV_META && random(2), true};
      break;
    }
  }
  for (auto& p : parts) if (p.viva) { p.y -= p.v * 3; if (p.y < -8) p.viva = false; }
}

static void dibujarParticulas() {
  for (auto& p : parts)
    if (p.viva) dibujarBits(pantalla, p.estrella ? BMP_ESTRELLA : BMP_CORAZON, (int)p.x, (int)p.y);
}

// ---------- Una expresion por estado ----------
static void dibujarOjo(const Logica& l, uint32_t ms) {
  float t = ms / 1000.0f;
  bool parp = parpadea(ms);
  int bob = (int)round(sin(t * 4) * 1.5);

  if (saludando(l, ms) && l.estado != JUEGO) { ojo(O_FELIZ, 0, -(int)(fabs(sin(t * 8)) * 4)); return; }

  switch (l.evento) {                                  // eventos de la companera (encima del estado)
    case EV_REGRESO:
    case EV_META:     ojo(O_FELIZ, 0, -(int)(fabs(sin(t * 8)) * 4)); return;
    case EV_DESPIERTA: {
      float p = (int32_t)(l.finEvento - ms) / (float)MS_DESPIERTA;   // 1 -> 0
      if (p > 0.7f) ojo(O_LINEA); else ojo(O_MEDIO, 0, 0, (int)(2 * R * p));
      return;
    }
    default: break;
  }

  switch (l.estado) {
    case SIN_SESION:
      if (iniciando(l, ms)) { ojo(parp ? O_LINEA : O_ABIERTO, 0, bob); break; }
      ojo(parp ? O_LINEA : O_ABIERTO, (int)(sin(t * 0.7) * 6), 0);        // mira alrededor, despacio
      break;
    case CALIBRANDO:
      ojo(parp ? O_LINEA : O_ABIERTO, 0, 5);                                // mira hacia el libro
      break;
    case LEYENDO:
      if (parp)                               ojo(O_LINEA);
      else if (l.energia >= UMBRAL_FELIZ)     ojo(O_ABIERTO, 0, bob);
      else if (l.energia >= UMBRAL_CONTENTO)  ojo(O_ABIERTO);
      else if (l.energia >= UMBRAL_CANSADO)   ojo(O_MEDIO, 0, 0, 12);
      else                                    { ojo(O_MEDIO, 0, 0, 20); zetas(t); }
      break;
    case DUDA:
      ojo(parp ? O_LINEA : O_ABIERTO, sin(t * 2.2) > 0 ? 8 : -8);           // los 2 ojos miran igual
      break;
    case NO_LEYENDO:
      if (l.energia <= 0)                     { ojo(O_LINEA); zetas(t); }   // DORMIDO
      else if (l.energia >= UMBRAL_ENOJO)     ojo(O_ENOJO);
      else                                    { ojo(O_TRISTE); lagrima(t); }
      break;
    case PAUSA:
      ojo(O_CERRADO, 0, (int)round(sin(t * 1.5) * 2));                       // descansa
      break;
    case SIN_VISION:
      ojo(O_MEDIO, (int)(sin(t * 1.2) * 10), 0, 14);                         // busca
      break;
    case RESUMEN:
      ojo(O_FELIZ, 0, -(int)(fabs(sin(t * 6)) * 3));
      break;
    case JUEGO:
      ojo(parp ? O_LINEA : O_ABIERTO, 0, l.motor > 0 ? (int)(sin(t * 10) * 2) : 0);
      break;
  }
}

// ---------- API publica ----------
void caraIniciar() {
  pantalla.setBusClock(400000);
  pantalla.begin();
}

void caraDibujar(const Logica& l, uint32_t ms) {
  actualizarParticulas(l);
  pantalla.clearBuffer();
  dibujarOjo(l, ms);
  dibujarParticulas();
  pantalla.sendBuffer();
}
