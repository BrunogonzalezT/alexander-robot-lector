// Pruebas de sentidos/robot_lector/logica.cpp en la laptop (sin ESP32).
// Correr:  sh sentidos/pruebas_logica/correr.sh
#include "logica.h"
#include <cmath>
#include <cstdio>
#include <cstring>

static int fallas = 0, total = 0;
#define CHECK(c) do { total++; if (!(c)) { fallas++; std::printf("  FALLA %s:%d  %s\n", __FILE__, __LINE__, #c); } } while (0)
#define PRUEBA(nombre) static void nombre(); \
  static struct Reg_##nombre { Reg_##nombre() { std::printf("%s\n", #nombre); nombre(); } } reg_##nombre; \
  static void nombre()

// Simula el paso del tiempo con la vision publicando `est` cada 2 s (como mascota_vivo).
static uint32_t correr(Logica& l, uint32_t ms, uint32_t dur, const char* est, const char* motivo = nullptr,
                       const char* sesion = "S1") {
  uint32_t fin = ms + dur;
  for (; ms < fin; ms += 100) {
    if (est && ms % 2000 == 0) logicaVision(l, ms, est, motivo, sesion);
    logicaActualizar(l, ms);
  }
  return ms;
}

static Cmd tomar(Logica& l) { return logicaTomarComando(l); }

static void vaciar(Logica& l) { while (tomar(l) != CMD_NINGUNO) {} }

// ---------------------------------------------------------------- estados basicos
PRUEBA(arranca_sin_sesion_y_sigue_a_la_vision) {
  Logica l; logicaIniciar(l, 0);
  CHECK(l.estado == SIN_SESION);
  uint32_t t = correr(l, 0, 20000, "CALIBRANDO");
  CHECK(l.estado == CALIBRANDO);
  CHECK(std::fabs(l.energia - 100) < 1e-3);               // calibrando: la energia no se mueve
  t = correr(l, t, 4000, "LEYENDO");
  CHECK(l.estado == LEYENDO);
  CHECK(!strcmp(l.sesion, "S1"));
}

PRUEBA(energia_sube_en_leyendo_baja_en_no_leyendo_sin_gracia) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 2000, "LEYENDO");
  l.energia = 50;
  float e0 = l.energia;
  t = correr(l, t, 10000, "LEYENDO");                     // +1 % cada 2 s
  CHECK(std::fabs(l.energia - (e0 + 5)) < 0.2f);
  e0 = l.energia;
  t = correr(l, t, 1500, "NO_LEYENDO", "celular");        // baja desde el primer instante
  CHECK(l.estado == NO_LEYENDO);
  CHECK(!strcmp(l.motivo, "celular"));
  CHECK(l.energia < e0 - 0.5f);
  t = correr(l, t, 600, "DUDA");                          // llega DUDA en t = 14000
  CHECK(l.estado == DUDA);
  e0 = l.energia;
  t = correr(l, t, 6000, "DUDA");                         // DUDA: pausada
  CHECK(l.energia == e0);
}

PRUEBA(energia_queda_entre_0_y_100) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 60000, "LEYENDO");
  CHECK(l.energia <= 100.0f);
  t = correr(l, t, 200000, "NO_LEYENDO", "ausente");
  CHECK(l.energia == 0.0f);
}

PRUEBA(estrella_a_los_5_min_y_se_reinicia_con_no_leyendo) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 200000, "LEYENDO");
  t = correr(l, t, 4000, "NO_LEYENDO", "celular");        // corta la racha
  t = correr(l, t, 200000, "LEYENDO");
  CHECK(l.estrellas == 0);
  t = correr(l, t, 101000, "LEYENDO");
  CHECK(l.estrellas == 1);
  CHECK(l.evento == EV_META);
}

PRUEBA(regreso_y_despierta) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "NO_LEYENDO", "ausente");
  t = correr(l, t, 2000, "LEYENDO");
  CHECK(l.evento == EV_REGRESO);
  t = correr(l, t, 200000, "NO_LEYENDO", "ausente");      // energia a 0
  CHECK(l.energia == 0.0f);
  t = correr(l, t, 100, "LEYENDO");
  CHECK(l.evento == EV_DESPIERTA);
  t = correr(l, t, 1500, "LEYENDO");
  CHECK(l.evento == EV_REGRESO);                            // DESPIERTA encadena REGRESO
  CHECK(l.distracciones == 2);
}

PRUEBA(sin_vision_a_los_6_s_y_resumen_al_minuto) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 10000, "LEYENDO");             // ultimo mensaje en t = 8000
  float e0 = l.energia;
  t = correr(l, t, 4000, nullptr);                         // 6 s desde el ultimo: aun no
  CHECK(l.estado == LEYENDO);
  t = correr(l, t, 1000, nullptr);
  CHECK(l.estado == SIN_VISION);
  CHECK(std::fabs(l.energia - e0) < 3.5f);                 // solo lo de los 6 s previos
  float e1 = l.energia;                                    // SIN_VISION desde t = 14100
  t = correr(l, t, 59000, nullptr);                        // t = 74000
  CHECK(l.estado == SIN_VISION);
  CHECK(l.energia == e1);                                  // en SIN_VISION no se mueve
  t = correr(l, t, 200, nullptr);
  CHECK(l.estado == RESUMEN);
  t = correr(l, t, 10000, nullptr);
  CHECK(l.estado == SIN_SESION);
}

PRUEBA(sin_vision_regresa_si_vuelven_los_mensajes) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "LEYENDO");
  t = correr(l, t, 8000, nullptr);
  CHECK(l.estado == SIN_VISION);
  t = correr(l, t, 2100, "DUDA");
  CHECK(l.estado == DUDA);
}

PRUEBA(estado_desconocido_se_ignora) {
  Logica l; logicaIniciar(l, 0);
  CHECK(!logicaVision(l, 0, "BAILANDO", nullptr, "S1"));
  CHECK(!logicaVision(l, 0, nullptr, nullptr, "S1"));
  CHECK(l.estado == SIN_SESION);
}

// ---------------------------------------------------------------- voz -> control
PRUEBA(iniciar_sin_sesion_manda_inicio) {
  Logica l; logicaIniciar(l, 0);
  CHECK(logicaVoz(l, 1000, "iniciar", 0.93f));
  CHECK(tomar(l) == CMD_INICIO);
  CHECK(tomar(l) == CMD_NINGUNO);
  CHECK(iniciando(l, 1500));
  logicaVision(l, 3000, "CALIBRANDO", nullptr, "S1");
  CHECK(l.estado == CALIBRANDO);
  CHECK(!iniciando(l, 3000));
}

PRUEBA(iniciar_en_sesion_no_hace_nada) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "LEYENDO");
  CHECK(!logicaVoz(l, t, "iniciar", 0.95f));
  CHECK(tomar(l) == CMD_NINGUNO);
}

PRUEBA(confianza_baja_o_palabra_desconocida_se_ignora) {
  Logica l; logicaIniciar(l, 0);
  CHECK(!logicaVoz(l, 0, "iniciar", 0.80f));
  CHECK(!logicaVoz(l, 0, "[unk]", 1.0f));
  CHECK(!logicaVoz(l, 0, "Iniciar", 1.0f));
  CHECK(!logicaVoz(l, 0, nullptr, 1.0f));
  CHECK(tomar(l) == CMD_NINGUNO);
}

PRUEBA(misma_palabra_dentro_de_2_s_se_ignora) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "LEYENDO");
  CHECK(logicaVoz(l, t, "pausa", 0.9f));
  CHECK(!logicaVoz(l, t + 1999, "pausa", 0.9f));            // repetida: ignorada
  vaciar(l);
  CHECK(logicaVoz(l, t + 500, "iniciar", 0.9f));            // otra palabra: si cuenta (reanuda)
  CHECK(tomar(l) == CMD_REANUDA);
  CHECK(!logicaVoz(l, t + 1500, "iniciar", 0.9f));          // iniciar repetido
  CHECK(logicaVoz(l, t + 2600, "pausa", 0.9f));             // > 2 s desde la ultima "pausa" aceptada
  CHECK(tomar(l) == CMD_PAUSA);
}

PRUEBA(pausa_30_s_con_cuenta_regresiva_y_reanuda_sola) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "NO_LEYENDO", "celular");
  CHECK(logicaVoz(l, t, "pausa", 0.9f));
  CHECK(tomar(l) == CMD_PAUSA);
  CHECK(l.estado == PAUSA);
  CHECK(pausaRestanteMs(l, t) == 30000);
  float e0 = l.energia;
  uint32_t t2 = correr(l, t, 20000, "NO_LEYENDO", "celular");   // la vision repite el ultimo estado
  CHECK(l.estado == PAUSA);
  CHECK(l.energia == e0);                                        // energia pausada
  CHECK(pausaRestanteMs(l, t2) <= 10000 && pausaRestanteMs(l, t2) > 9000);
  CHECK(!logicaVoz(l, t2, "pausa", 0.9f));                       // otra pausa no reinicia la cuenta
  t2 = correr(l, t2, 10100, "NO_LEYENDO", "celular");
  CHECK(tomar(l) == CMD_REANUDA);
  CHECK(l.estado == NO_LEYENDO);
}

PRUEBA(iniciar_en_pausa_reanuda) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "LEYENDO");
  logicaVoz(l, t, "pausa", 0.9f);
  vaciar(l);
  t = correr(l, t, 5000, "LEYENDO");
  CHECK(logicaVoz(l, t, "iniciar", 0.9f));
  CHECK(tomar(l) == CMD_REANUDA);
  CHECK(l.estado == LEYENDO);
}

PRUEBA(pausa_fuera_de_sesion_no_hace_nada) {
  Logica l; logicaIniciar(l, 0);
  CHECK(!logicaVoz(l, 0, "pausa", 0.9f));
  CHECK(tomar(l) == CMD_NINGUNO);
}

PRUEBA(vision_muda_en_pausa_es_sin_vision) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "LEYENDO");
  logicaVoz(l, t, "pausa", 0.9f);
  t = correr(l, t, 8000, nullptr);
  CHECK(l.estado == SIN_VISION);
}

PRUEBA(terminar_manda_fin_resumen_10_s_y_sin_sesion) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 60000, "LEYENDO");
  CHECK(logicaVoz(l, t, "terminar", 0.9f));
  CHECK(tomar(l) == CMD_FIN);
  CHECK(l.estado == RESUMEN);
  CHECK(l.tLeyendo > 50);
  t = correr(l, t, 9900, nullptr);
  CHECK(l.estado == RESUMEN);
  t = correr(l, t, 200, nullptr);
  CHECK(l.estado == SIN_SESION);
}

PRUEBA(terminar_en_pausa_y_en_sin_vision) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "LEYENDO");
  logicaVoz(l, t, "pausa", 0.9f); vaciar(l);
  CHECK(logicaVoz(l, t + 3000, "terminar", 0.9f));
  CHECK(tomar(l) == CMD_FIN);
  CHECK(l.estado == RESUMEN);

  Logica m; logicaIniciar(m, 0);
  t = correr(m, 0, 4000, "LEYENDO");
  t = correr(m, t, 8000, nullptr);
  CHECK(m.estado == SIN_VISION);
  CHECK(logicaVoz(m, t, "terminar", 0.9f));
  CHECK(tomar(m) == CMD_FIN);
}

PRUEBA(mensajes_tardios_de_la_sesion_terminada_se_ignoran_y_se_repite_fin) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "LEYENDO");
  logicaVoz(l, t, "terminar", 0.9f); vaciar(l);
  CHECK(!logicaVision(l, t + 500, "LEYENDO", nullptr, "S1"));   // en vuelo: se ignora
  CHECK(tomar(l) == CMD_NINGUNO);
  CHECK(l.estado == RESUMEN);
  CHECK(!logicaVision(l, t + 3500, "LEYENDO", nullptr, "S1"));  // sigue publicando: "fin" no llego
  CHECK(tomar(l) == CMD_FIN);
  CHECK(logicaVision(l, t + 4000, "CALIBRANDO", nullptr, "S2"));  // sesion nueva: si se sigue
  CHECK(l.estado == CALIBRANDO);
  CHECK(l.energia == 100.0f && l.estrellas == 0 && l.tLeyendo == 0);
}

PRUEBA(terminar_fuera_de_sesion_no_hace_nada) {
  Logica l; logicaIniciar(l, 0);
  CHECK(!logicaVoz(l, 0, "terminar", 0.9f));
  CHECK(tomar(l) == CMD_NINGUNO);
}

PRUEBA(hola_solo_saluda) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "LEYENDO");
  CHECK(logicaVoz(l, t, "hola", 0.9f));
  CHECK(tomar(l) == CMD_NINGUNO);
  CHECK(l.estado == LEYENDO);
  CHECK(saludando(l, t + 2999));
  CHECK(!saludando(l, t + 3000));
}

PRUEBA(iniciar_en_resumen_empieza_otra) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "LEYENDO");
  logicaVoz(l, t, "terminar", 0.9f); vaciar(l);
  CHECK(logicaVoz(l, t + 3000, "iniciar", 0.9f));
  CHECK(tomar(l) == CMD_INICIO);
  CHECK(l.estado == SIN_SESION);
}

// ---------------------------------------------------------------- juego
static uint32_t mano(Logica& l, uint32_t ms, uint32_t dur, int mm) {
  for (uint32_t fin = ms + dur; ms < fin; ms += 50) { logicaDistancia(l, ms, mm); logicaActualizar(l, ms); }
  return ms;
}

PRUEBA(juego_entra_con_mano_cerca_3_s_desde_sin_sesion) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = mano(l, 0, 2900, 60);
  CHECK(l.estado == SIN_SESION);
  t = mano(l, t, 200, 60);
  CHECK(l.estado == JUEGO);
  CHECK(l.motor == 0);                                       // a 6 cm no avanza
}

PRUEBA(juego_no_entra_si_la_mano_se_retira) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = mano(l, 0, 2000, 60);
  t = mano(l, t, 100, 400);
  t = mano(l, t, 2000, 60);
  CHECK(l.estado == SIN_SESION);
  t = mano(l, t, 1100, 60);
  CHECK(l.estado == JUEGO);
}

PRUEBA(juego_no_entra_en_sesion) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = correr(l, 0, 4000, "LEYENDO");
  for (uint32_t fin = t + 5000; t < fin; t += 50) {
    logicaDistancia(l, t, 50);
    if (t % 2000 == 0) logicaVision(l, t, "LEYENDO", nullptr, "S1");
    logicaActualizar(l, t);
    CHECK(l.motor == 0);
  }
  CHECK(l.estado == LEYENDO);
}

PRUEBA(juego_velocidades) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = mano(l, 0, 3100, 50);
  CHECK(l.estado == JUEGO);
  t = mano(l, t, 100, 200);  CHECK(l.motor == VEL_JUEGO);   // 20 cm: avanza
  t = mano(l, t, 100, 100);  CHECK(l.motor == VEL_JUEGO);   // 10 cm: avanza
  t = mano(l, t, 100, 90);   CHECK(l.motor == 0);           // 9 cm: para
  t = mano(l, t, 100, 70);   CHECK(l.motor == 0);           // 7 cm: para
  t = mano(l, t, 100, 310);  CHECK(l.motor == 0);           // 31 cm: fuera
  t = mano(l, t, 100, 200);  CHECK(l.motor == VEL_JUEGO);
  t = mano(l, t, 50, -1);    CHECK(l.motor == 0);           // falla de lectura: para
  t = mano(l, t, 50, 200);   CHECK(l.motor == VEL_JUEGO);
  for (uint32_t fin = t + 400; t < fin; t += 50) logicaActualizar(l, t);   // sin lecturas nuevas
  CHECK(l.motor == 0);
}

PRUEBA(juego_sale_a_los_10_s_sin_mano_y_pide_retirar_la_mano) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = mano(l, 0, 3100, 50);
  t = mano(l, t, 9900, 500);
  CHECK(l.estado == JUEGO);
  t = mano(l, t, 200, 500);
  CHECK(l.estado == SIN_SESION);
  CHECK(l.motor == 0);
  t = mano(l, t, 200, 500);                                  // retiro la mano
  t = mano(l, t, 3100, 50);
  CHECK(l.estado == JUEGO);
}

PRUEBA(juego_maximo_2_min) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = mano(l, 0, 3100, 50);
  t = mano(l, t, 119000, 50);
  CHECK(l.estado == JUEGO);
  t = mano(l, t, 1100, 50);
  CHECK(l.estado == SIN_SESION);
  CHECK(l.motor == 0);
  t = mano(l, t, 5000, 50);                                  // mano todavia cerca: no vuelve a entrar
  CHECK(l.estado == SIN_SESION);
}

PRUEBA(juego_sale_con_iniciar_o_terminar) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = mano(l, 0, 3100, 50);
  t = mano(l, t, 100, 200);
  CHECK(l.estado == JUEGO && l.motor == VEL_JUEGO);
  CHECK(logicaVoz(l, t, "terminar", 0.9f));
  CHECK(l.estado == SIN_SESION && l.motor == 0);
  CHECK(tomar(l) == CMD_NINGUNO);

  Logica m; logicaIniciar(m, 0);
  t = mano(m, 0, 3100, 50);
  t = mano(m, t, 100, 200);
  CHECK(logicaVoz(m, t, "iniciar", 0.9f));
  CHECK(m.estado == SIN_SESION && m.motor == 0);
  CHECK(tomar(m) == CMD_INICIO);
}

PRUEBA(juego_sale_si_llega_una_sesion) {
  Logica l; logicaIniciar(l, 0);
  uint32_t t = mano(l, 0, 3100, 50);
  t = mano(l, t, 100, 200);
  CHECK(l.motor == VEL_JUEGO);
  logicaVision(l, t, "CALIBRANDO", nullptr, "S9");
  CHECK(l.estado == CALIBRANDO);
  CHECK(l.motor == 0);
}

PRUEBA(motores_solo_en_juego_en_ningun_otro_estado) {
  // recorre todos los caminos de arriba: fuera de JUEGO el motor siempre es 0
  Logica l; logicaIniciar(l, 0);
  uint32_t t = 0;
  const char* est[] = {"CALIBRANDO", "LEYENDO", "DUDA", "NO_LEYENDO"};
  for (auto e : est) {
    for (uint32_t fin = t + 3000; t < fin; t += 50) {
      logicaDistancia(l, t, 200);
      if (t % 2000 == 0) logicaVision(l, t, e, "celular", "S1");
      logicaActualizar(l, t);
      CHECK(l.estado == JUEGO || l.motor == 0);
    }
  }
}

int main() {
  std::printf("\n%d/%d comprobaciones bien\n", total - fallas, total);
  return fallas ? 1 : 0;
}
