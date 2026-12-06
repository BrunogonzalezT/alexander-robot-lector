#include "estados.h"
#include "config.h"

static void lanzarEvento(Robot& r, Estado e, unsigned long ms, Estado sig) {
  r.enEvento     = true;
  r.estado       = e;
  r.siguiente    = sig;
  r.inicioEvento = millis();
  r.finEvento    = r.inicioEvento + ms;
}

static Estado estadoBase(const Robot& r) {
  if (r.energia <= 0)               return DORMIDO;
  if (r.leyendo)                    return LEYENDO;
  if (r.tDistraido <= SEG_GRACIA)   return DUDA;
  return (r.energia >= UMBRAL_ENOJO) ? ENOJADO : TRISTE;
}

void estadosIniciar(Robot& r) {
  memset(&r, 0, sizeof(r));
  r.energia     = 100;
  r.leyendo     = true;
  r.estado      = LEYENDO;
  r.siguiente   = NINGUNO;
  r.sigParpadeo = 3000;
}

void estadosActualizar(Robot& r, bool ninoLeyendo, float dt) {
  Estado previo = r.estado;
  unsigned long ahora = millis();
  r.t += dt;

  // 1) Transiciones por cambio de comportamiento del nino
  if (ninoLeyendo && !r.leyendo) {                       // regreso a leer
    if (r.energia <= 0)               lanzarEvento(r, DESPIERTA, MS_DESPIERTA, REGRESO);
    else if (r.tDistraido > SEG_GRACIA) lanzarEvento(r, REGRESO, MS_REGRESO, NINGUNO);
  }
  if (!ninoLeyendo && r.leyendo) r.enEvento = false;     // se distrajo: cancela festejos
  r.leyendo = ninoLeyendo;

  // 2) Energia y metas
  if (ninoLeyendo) {
    r.tLeyendo += dt;
    r.tContinuo += dt;
    r.tDistraido = 0;
    r.energia += dt / SEG_POR_PUNTO_GANA;
    if (r.energia > 100) r.energia = 100;
    if (r.tContinuo >= SEG_META) {
      r.tContinuo = 0;
      if (r.estrellas < 99) r.estrellas++;
      lanzarEvento(r, META, MS_META, NINGUNO);
    }
  } else {
    r.tContinuo = 0;
    r.tDistraido += dt;
    if (r.tDistraido > SEG_GRACIA) {
      r.energia -= dt / SEG_POR_PUNTO_PIERDE;
      if (r.energia < 0) r.energia = 0;
    }
  }

  // 3) Fin de eventos temporales
  if (r.enEvento && ahora >= r.finEvento) {
    if (r.siguiente != NINGUNO) lanzarEvento(r, r.siguiente, MS_REGRESO, NINGUNO);
    else r.enEvento = false;
  }
  if (!r.enEvento) r.estado = estadoBase(r);

  // 4) Parpadeo aleatorio
  if (ahora >= r.sigParpadeo) {
    r.finParpadeo = ahora + 150;
    r.sigParpadeo = ahora + random(2000, 5000);
  }

  r.cambio = (r.estado != previo);
}

bool robotParpadea(const Robot& r) {
  return millis() < r.finParpadeo;
}
