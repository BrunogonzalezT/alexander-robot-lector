#include "cuerpo.h"
#include "config.h"
#include "graficos.h"

static U8G2_SH1106_128X64_NONAME_1_SW_I2C pantalla(U8G2_R0, CUERPO_SCK, CUERPO_SDA, U8X8_PIN_NONE);

static void encabezado(const Robot& r) {
  char buf[6];
  pantalla.setFont(u8g2_font_6x10_tf);
  pantalla.drawStr(2, 9, "ENERGIA");
  dibujarBits(pantalla, BMP_ESTRELLA, 98, 2);
  sprintf(buf, "x%d", r.estrellas);
  pantalla.drawStr(108, 9, buf);
}

static void corazones(const Robot& r) {
  bool festejo = (r.estado == REGRESO || r.estado == META);
  bool flash = r.energia <= 20 && r.energia > 0 && ((int)(r.t * 3) % 2);
  for (int i = 0; i < 5; i++) {
    float v = r.energia - i * 20;                    // cada corazon = 20%
    int x = 7 + i * 24;
    int y = 15 - (festejo ? (int)(fabs(sin(r.t * 8 + i)) * 3) : 0);
    if (flash && v > 0) continue;
    if (v >= 15)     dibujarBits(pantalla, BMP_CORAZON, x, y, 2);
    else if (v >= 5) dibujarBits(pantalla, BMP_CORAZON_VACIO, x, y, 2, true);
    else             dibujarBits(pantalla, BMP_CORAZON_VACIO, x, y, 2);
  }
}

static void barra(const Robot& r) {
  pantalla.drawFrame(4, 32, 120, 7);
  int w = (int)(116 * r.energia / 100);
  if (w > 0) pantalla.drawBox(6, 34, w, 3);
}

static void mensaje(const Robot& r) {
  char buf[22];
  switch (r.estado) {
    case LEYENDO: {
      int s = (int)r.tLeyendo;
      sprintf(buf, "Leyendo %02d:%02d", s / 60, s % 60);
      break;
    }
    case DUDA:      strcpy(buf, "\xbfSigues ah\xed?"); break;      // ¿Sigues ahí?
    case ENOJADO:   strcpy(buf, ((int)(r.t * 2) % 2) ? "\xa1Hey! Lee conmigo" : ""); break;
    case TRISTE:    strcpy(buf, "Me estoy apagando"); break;
    case DORMIDO:   strcpy(buf, "Zzz... l\xe9" "eme"); break;
    case REGRESO:   strcpy(buf, "\xa1Volviste! <3"); break;
    case META:      strcpy(buf, "\xa1Ganaste estrella!"); break;
    case DESPIERTA: strcpy(buf, "\xa1Me despertaste!"); break;
    default:        buf[0] = 0;
  }
  pantalla.setFont(u8g2_font_6x10_tf);               // la fuente _tf trae acentos (Latin-1)
  pantalla.drawStr(2, 58, buf);
}

void cuerpoIniciar() {
  pantalla.begin();
}

void cuerpoDibujar(const Robot& r) {
  pantalla.firstPage();
  do {
    encabezado(r);
    corazones(r);
    barra(r);
    mensaje(r);
  } while (pantalla.nextPage());
}
