#include "panza.h"
#include "config.h"
#include "graficos.h"
#include <Arduino.h>
#include <Wire.h>

// Segundo bus I2C por hardware (Wire1, pines 18/19).
// OJO: no usar U8G2_..._2ND_HW_I2C. U8g2 solo activa Wire1 si la placa define
// WIRE_INTERFACES_COUNT > 1, y el core ESP32 no lo define: la clase compila pero su
// funcion de bus esta vacia y no manda ni un byte. Por eso va un callback propio.
static uint8_t byteWire1(u8x8_t* u8x8, uint8_t msg, uint8_t n, void* datos) {
  switch (msg) {
    case U8X8_MSG_BYTE_SEND:           Wire1.write((uint8_t*)datos, n); break;
    case U8X8_MSG_BYTE_INIT:           Wire1.setClock(u8x8->bus_clock); break;  // Wire1.begin() va en setup()
    case U8X8_MSG_BYTE_SET_DC:         break;
    case U8X8_MSG_BYTE_START_TRANSFER: Wire1.beginTransmission(u8x8_GetI2CAddress(u8x8) >> 1); break;
    case U8X8_MSG_BYTE_END_TRANSFER:   Wire1.endTransmission(); break;
    default: return 0;
  }
  return 1;
}

class PanzaSH1106 : public U8G2 {
 public:
  PanzaSH1106() : U8G2() {
    u8g2_Setup_sh1106_i2c_128x64_noname_f(&u8g2, U8G2_R0, byteWire1, u8x8_gpio_and_delay_arduino);
    u8x8_SetPin_HW_I2C(getU8x8(), U8X8_PIN_NONE);
  }
};

static PanzaSH1106 pantalla;

static void centrado(const char* s, int y) {
  int w = pantalla.getUTF8Width(s);
  pantalla.drawUTF8((128 - w) / 2, y, s);
}

static void encabezado(const Logica& l, const char* titulo) {
  char buf[6];
  pantalla.setFont(u8g2_font_6x10_tf);
  pantalla.drawUTF8(2, 9, titulo);
  dibujarBits(pantalla, BMP_ESTRELLA, 98, 2);
  snprintf(buf, sizeof buf, "x%d", l.estrellas);
  pantalla.drawStr(108, 9, buf);
}

static void corazones(const Logica& l, float t) {
  bool festejo = (l.evento == EV_REGRESO || l.evento == EV_META);
  bool flash = l.energia <= 20 && l.energia > 0 && l.estado == NO_LEYENDO && ((int)(t * 3) % 2);
  for (int i = 0; i < 5; i++) {
    float v = l.energia - i * 20;                    // cada corazon = 20 %
    int x = 7 + i * 24;
    int y = 13 - (festejo ? (int)(fabs(sin(t * 8 + i)) * 3) : 0);
    if (flash && v > 0) continue;
    if (v >= 15)     dibujarBits(pantalla, BMP_CORAZON, x, y, 2);
    else if (v >= 5) dibujarBits(pantalla, BMP_CORAZON_VACIO, x, y, 2, true);
    else             dibujarBits(pantalla, BMP_CORAZON_VACIO, x, y, 2);
  }
}

static void barra(const Logica& l, int y = 29) {
  pantalla.drawFrame(4, y, 120, 7);
  int w = (int)(116 * l.energia / 100);
  if (w > 0) pantalla.drawBox(6, y + 2, w, 3);
}

static const char* textoMotivo(const char* m) {
  if (!strcmp(m, "celular"))       return "Veo un celular";
  if (!strcmp(m, "ausente"))       return "¿Dónde estás?";
  if (!strcmp(m, "mirando_fuera")) return "Mira tu libro";
  if (!strcmp(m, "sin_libro"))     return "¿Y tu libro?";
  return "";
}

static void mmss(char* buf, size_t n, float s) {
  int k = (int)s;
  snprintf(buf, n, "%02d:%02d", k / 60, k % 60);
}

// Linea de abajo en las pantallas con barra (mensajes de la companera)
static void mensaje(const Logica& l, float t, uint32_t ms) {
  char buf[28], tiempo[16];
  buf[0] = 0;
  switch (l.evento) {
    case EV_REGRESO:   strcpy(buf, "¡Volviste! <3"); break;
    case EV_META:      strcpy(buf, "¡Ganaste estrella!"); break;
    case EV_DESPIERTA: strcpy(buf, "¡Me despertaste!"); break;
    default:
      switch (l.estado) {
        case CALIBRANDO: strcpy(buf, "Conociéndote..."); break;
        case LEYENDO:    mmss(tiempo, sizeof tiempo, l.tLeyendo); snprintf(buf, sizeof buf, "Leyendo %s", tiempo); break;
        case DUDA:       strcpy(buf, "¿Sigues ahí?"); break;
        case NO_LEYENDO:
          if (l.energia <= 0)                 strcpy(buf, "Zzz... léeme");
          else if (l.energia >= UMBRAL_ENOJO) strcpy(buf, ((int)(t * 2) % 2) ? "¡Hey! Lee conmigo" : "");
          else                                strcpy(buf, "Me estoy apagando");
          break;
        default: break;
      }
  }
  if (saludando(l, ms)) strcpy(buf, "¡Hola! ¿Comenzamos?");
  pantalla.setFont(u8g2_font_6x10_tf);
  centrado(buf, 60);
  if (l.estado == NO_LEYENDO && l.motivo[0]) centrado(textoMotivo(l.motivo), 48);
}

// Requiere Wire1.begin(PIN_PANZA_SDA, PIN_PANZA_SCL, PANZA_I2C_HZ) antes (en setup()).
void panzaIniciar() {
  uint8_t err = 0xFF;
  for (int intento = 1; intento <= 4; intento++) {   // 1 + 3 reintentos
    Wire1.beginTransmission(PANZA_I2C_ADDR);
    err = Wire1.endTransmission();                   // 0 = la pantalla contesto el ACK
    Serial.printf("[panza] intento %d: 0x%02X %s (err %u)\n", intento, PANZA_I2C_ADDR,
                  err == 0 ? "responde" : "NO responde", err);
    if (err == 0) break;
    if (intento < 4) delay(50);
  }
  if (err != 0) Serial.println("[panza] me rindo: sigo sin panza (revisa cables y pull-ups)");
  pantalla.setI2CAddress(PANZA_I2C_ADDR << 1); // U8g2 usa la direccion de 8 bits (0x78)
  pantalla.setBusClock(PANZA_I2C_HZ);
  pantalla.begin();                            // si no respondio, solo se pierden los bytes
}

void panzaDibujar(const Logica& l, uint32_t ms) {
  float t = ms / 1000.0f;
  char buf[28];
  pantalla.clearBuffer();
  pantalla.setFont(u8g2_font_6x10_tf);

  switch (l.estado) {
    case SIN_SESION:
      encabezado(l, "");
      pantalla.setFont(u8g2_font_7x13B_tf);
      if (saludando(l, ms))      { centrado("¡Hola!", 30); centrado("¿Comenzamos?", 46); }
      else if (iniciando(l, ms)) centrado("Iniciando...", 38);
      else                       { centrado("Di \"iniciar\"", 30); pantalla.setFont(u8g2_font_6x10_tf);
                                   centrado("o acerca tu mano", 48); }
      break;

    case PAUSA: {
      uint32_t s = (pausaRestanteMs(l, ms) + 999) / 1000;
      encabezado(l, "PAUSA");
      pantalla.setFont(u8g2_font_logisoso24_tn);
      snprintf(buf, sizeof buf, "0:%02lu", (unsigned long)s);
      centrado(buf, 44);
      barra(l, 52);
      break;
    }

    case SIN_VISION:
      encabezado(l, "SIN VISIÓN");
      pantalla.setFont(u8g2_font_7x13B_tf);
      centrado("Buscando la", 32);
      centrado("cámara...", 48);
      break;

    case RESUMEN: {
      char tiempo[16];
      encabezado(l, "¡Bien hecho!");
      mmss(tiempo, sizeof tiempo, l.tLeyendo);
      pantalla.setFont(u8g2_font_7x13B_tf);
      snprintf(buf, sizeof buf, "Leíste %s", tiempo);
      centrado(buf, 30);
      pantalla.setFont(u8g2_font_6x10_tf);
      snprintf(buf, sizeof buf, "Estrellas: %d", l.estrellas);
      centrado(buf, 46);
      snprintf(buf, sizeof buf, "Distracciones: %d", l.distracciones);
      centrado(buf, 58);
      break;
    }

    case JUEGO:
      encabezado(l, "¡A JUGAR!");
      pantalla.setFont(u8g2_font_logisoso24_tn);
      if (l.mm >= 0 && l.mm < 1000) snprintf(buf, sizeof buf, "%d", (l.mm + 5) / 10); else strcpy(buf, "--");
      centrado(buf, 44);
      pantalla.setFont(u8g2_font_6x10_tf);
      centrado(l.motor > 0 ? "cm  ¡Voy!" : (l.mm >= 0 && l.mm < MM_AVANZA_MIN ? "cm  ¡Muy cerca!" : "Acerca tu mano"), 60);
      break;

    default:   // CALIBRANDO, LEYENDO, DUDA, NO_LEYENDO
      encabezado(l, "ENERGÍA");
      corazones(l, t);
      barra(l);
      mensaje(l, t, ms);
      break;
  }
  pantalla.sendBuffer();
}
