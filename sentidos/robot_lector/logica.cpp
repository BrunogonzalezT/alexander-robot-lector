#include "logica.h"
#include <string.h>

// ---------- auxiliares ----------
static void copiar(char* dst, const char* src, size_t n) {
  if (!src) src = "";
  strncpy(dst, src, n - 1);
  dst[n - 1] = 0;
}

static void entrar(Logica& l, Estado e, uint32_t ms) {
  if (l.estado == e) return;
  l.estado = e;
  l.tEstado = ms;
  if (e != JUEGO) l.motor = 0;
}

static void encolar(Logica& l, Cmd c) {
  if (l.nCola < sizeof(l.cola) / sizeof(l.cola[0])) l.cola[l.nCola++] = c;
}

static void lanzarEvento(Logica& l, Evento e, uint32_t ms, uint32_t dur) {
  l.evento = e;
  l.finEvento = ms + dur;
}

static void nuevaSesion(Logica& l, const char* id) {
  copiar(l.sesion, id, sizeof l.sesion);
  l.energia = 100;
  l.estrellas = 0;
  l.tLeyendo = l.tContinuo = 0;
  l.distracciones = 0;
  l.evento = EV_NINGUNO;
}

static void salirDeJuego(Logica& l, uint32_t ms) {
  entrar(l, SIN_SESION, ms);
  l.motor = 0;
  l.soltar = true;
  l.contandoMano = false;
}

static Estado deVision(const char* s) {
  if (!strcmp(s, "CALIBRANDO")) return CALIBRANDO;
  if (!strcmp(s, "LEYENDO"))    return LEYENDO;
  if (!strcmp(s, "DUDA"))       return DUDA;
  if (!strcmp(s, "NO_LEYENDO")) return NO_LEYENDO;
  return SIN_SESION;            // desconocido
}

static Palabra dePalabra(const char* s) {
  if (!s) return P_NINGUNA;
  if (!strcmp(s, "hola"))     return P_HOLA;
  if (!strcmp(s, "iniciar"))  return P_INICIAR;
  if (!strcmp(s, "terminar")) return P_TERMINAR;
  if (!strcmp(s, "pausa"))    return P_PAUSA;
  return P_NINGUNA;
}

// ---------- API ----------
bool enSesion(Estado e) { return e == CALIBRANDO || e == LEYENDO || e == DUDA || e == NO_LEYENDO; }

void logicaIniciar(Logica& l, uint32_t ms) {
  memset(&l, 0, sizeof l);
  l.estado = SIN_SESION;
  l.tEstado = ms;
  l.visto = SIN_SESION;
  l.energia = 100;
  l.mm = -1;
  l.ultimoMs = ms;
}

bool logicaVision(Logica& l, uint32_t ms, const char* estado, const char* motivo, const char* sesion) {
  Estado nuevo = deVision(estado ? estado : "");
  if (nuevo == SIN_SESION) return false;
  if (!sesion) sesion = "";

  // Sesion a la que ya se le mando "fin": no se sigue. Si sigue publicando, "fin" no llego: se repite.
  if (l.terminada[0] && !strcmp(sesion, l.terminada)) {
    if (ms - l.tFin >= MS_REENVIO_FIN) { encolar(l, CMD_FIN); l.tFin = ms; }
    return false;
  }

  l.ultimoMsg = ms;
  l.hayMsg = true;
  l.esperaInicioHasta = 0;
  if (strcmp(sesion, l.sesion)) nuevaSesion(l, sesion);   // sesion nueva (o la primera)

  Estado previo = l.estado;
  l.visto = nuevo;
  if (previo == PAUSA) return true;                         // en pausa la vision repite el ultimo estado

  if (nuevo == NO_LEYENDO) copiar(l.motivo, motivo, sizeof l.motivo);
  else l.motivo[0] = 0;

  if (previo == NO_LEYENDO && nuevo == LEYENDO)              // volvio a leer
    lanzarEvento(l, l.energia <= 0 ? EV_DESPIERTA : EV_REGRESO, ms,
                 l.energia <= 0 ? MS_DESPIERTA : MS_REGRESO);
  if (nuevo == NO_LEYENDO && previo != NO_LEYENDO) {         // se distrajo: cancela festejos
    l.distracciones++;
    l.evento = EV_NINGUNO;
  }
  if (previo == JUEGO) { l.soltar = true; l.contandoMano = false; }
  entrar(l, nuevo, ms);
  return true;
}

bool logicaVoz(Logica& l, uint32_t ms, const char* palabra, float conf) {
  Palabra p = dePalabra(palabra);
  if (p == P_NINGUNA || conf < CONF_MIN_VOZ) return false;
  if (p == l.ultimaPalabra && ms - l.tUltimaPalabra < MS_ANTIRREBOTE_VOZ) return false;
  l.ultimaPalabra = p;
  l.tUltimaPalabra = ms;

  Estado e = l.estado;
  switch (p) {
    case P_HOLA:
      l.saludoHasta = ms + MS_SALUDO;
      return true;

    case P_INICIAR:
      if (e == PAUSA) {                                      // reanuda
        encolar(l, CMD_REANUDA);
        entrar(l, l.visto, ms);
        return true;
      }
      if (enSesion(e)) return false;                         // ya hay sesion
      if (e == JUEGO) salirDeJuego(l, ms);
      if (e == RESUMEN) entrar(l, SIN_SESION, ms);
      encolar(l, CMD_INICIO);
      l.esperaInicioHasta = ms + MS_ESPERA_INICIO;
      return true;

    case P_PAUSA:
      if (!enSesion(e)) return false;
      encolar(l, CMD_PAUSA);
      l.finPausa = ms + MS_PAUSA;
      l.evento = EV_NINGUNO;
      entrar(l, PAUSA, ms);
      return true;

    case P_TERMINAR:
      if (e == JUEGO) { salirDeJuego(l, ms); return true; }
      if (!(enSesion(e) || e == PAUSA || e == SIN_VISION)) {
        if (l.esperaInicioHasta) { encolar(l, CMD_FIN); l.esperaInicioHasta = 0; return true; }
        return false;
      }
      encolar(l, CMD_FIN);
      copiar(l.terminada, l.sesion, sizeof l.terminada);
      l.tFin = ms;
      l.evento = EV_NINGUNO;
      entrar(l, RESUMEN, ms);
      return true;

    default:
      return false;
  }
}

void logicaDistancia(Logica& l, uint32_t ms, int mm) {
  l.mm = mm;
  l.ultimaLectura = ms;
  l.hayLectura = true;
  bool valida = mm >= 0;

  if (l.estado == SIN_SESION) {
    bool cerca = valida && mm < MM_MANO_ENTRAR;
    if (l.soltar) {                                          // primero hay que retirar la mano
      if (valida && !cerca) l.soltar = false;
      return;
    }
    if (!cerca) { l.contandoMano = false; return; }
    if (!l.contandoMano) { l.contandoMano = true; l.manoDesde = ms; }
    if (ms - l.manoDesde >= MS_MANO_ENTRAR && !iniciando(l, ms)) {
      l.contandoMano = false;
      l.ultimaMano = ms;
      entrar(l, JUEGO, ms);
    }
    return;
  }

  if (l.estado == JUEGO) {
    if (valida && mm <= MM_AVANZA_MAX) l.ultimaMano = ms;
    l.motor = (valida && mm >= MM_AVANZA_MIN && mm <= MM_AVANZA_MAX) ? VEL_JUEGO : 0;  // < 8 cm y 8-10 cm: para
  }
}

void logicaActualizar(Logica& l, uint32_t ms) {
  float dt = (ms - l.ultimoMs) / 1000.0f;
  l.ultimoMs = ms;

  // Vision caida: en sesion o en pausa, > 6 s sin mensajes
  if ((enSesion(l.estado) || l.estado == PAUSA) && ms - l.ultimoMsg > MS_SIN_VISION) {
    l.evento = EV_NINGUNO;
    entrar(l, SIN_VISION, ms);
  }
  if (l.estado == SIN_VISION && ms - l.tEstado >= MS_SIN_VISION_A_FIN) entrar(l, RESUMEN, ms);

  if (l.estado == PAUSA && (int32_t)(ms - l.finPausa) >= 0) {   // fin de la cuenta regresiva
    encolar(l, CMD_REANUDA);
    entrar(l, l.visto, ms);
  }
  if (l.estado == RESUMEN && ms - l.tEstado >= MS_RESUMEN) entrar(l, SIN_SESION, ms);
  if (l.esperaInicioHasta && (int32_t)(ms - l.esperaInicioHasta) >= 0) l.esperaInicioHasta = 0;

  // Energia: sube en LEYENDO, baja en NO_LEYENDO, se pausa en todo lo demas
  if (l.estado == LEYENDO) {
    l.tLeyendo += dt;
    l.tContinuo += dt;
    l.energia += dt / SEG_POR_PUNTO_GANA;
    if (l.energia > 100) l.energia = 100;
    if (l.tContinuo >= SEG_META) {
      l.tContinuo = 0;
      if (l.estrellas < 99) l.estrellas++;
      lanzarEvento(l, EV_META, ms, MS_META);
    }
  } else if (l.estado == NO_LEYENDO) {
    l.tContinuo = 0;
    l.energia -= dt / SEG_POR_PUNTO_PIERDE;
    if (l.energia < 0) l.energia = 0;
  }

  // Eventos de la cara (DESPIERTA encadena REGRESO, como en estados.cpp)
  if (l.evento != EV_NINGUNO && (int32_t)(ms - l.finEvento) >= 0) {
    if (l.evento == EV_DESPIERTA) lanzarEvento(l, EV_REGRESO, ms, MS_REGRESO);
    else l.evento = EV_NINGUNO;
  }

  // Juego: limites de tiempo y falla del sensor
  if (l.estado == JUEGO) {
    if (ms - l.tEstado >= MS_JUEGO_MAX || ms - l.ultimaMano >= MS_JUEGO_SIN_MANO) salirDeJuego(l, ms);
    else if (!l.hayLectura || ms - l.ultimaLectura > MS_LECTURA_VIEJA) l.motor = 0;
  }
  if (l.estado != JUEGO) l.motor = 0;
}

Cmd logicaTomarComando(Logica& l) {
  if (!l.nCola) return CMD_NINGUNO;
  Cmd c = l.cola[0];
  for (uint8_t i = 1; i < l.nCola; i++) l.cola[i - 1] = l.cola[i];
  l.nCola--;
  return c;
}

uint32_t pausaRestanteMs(const Logica& l, uint32_t ms) {
  if (l.estado != PAUSA || (int32_t)(l.finPausa - ms) <= 0) return 0;
  return l.finPausa - ms;
}

bool saludando(const Logica& l, uint32_t ms) { return l.saludoHasta && (int32_t)(l.saludoHasta - ms) > 0; }
bool iniciando(const Logica& l, uint32_t ms) { return l.esperaInicioHasta && (int32_t)(l.esperaInicioHasta - ms) > 0; }

const char* nombreEstado(Estado e) {
  static const char* n[] = {"SIN_SESION", "CALIBRANDO", "LEYENDO", "DUDA", "NO_LEYENDO",
                            "PAUSA", "SIN_VISION", "RESUMEN", "JUEGO"};
  return e <= JUEGO ? n[e] : "?";
}

const char* nombreCmd(Cmd c) {
  static const char* n[] = {"", "inicio", "fin", "pausa", "reanuda"};
  return c <= CMD_REANUDA ? n[c] : "";
}
