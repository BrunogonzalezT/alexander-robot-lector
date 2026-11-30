// Envoltura C de logica.cpp para usarla desde Python (cuerpo_simulado.py)
#include "logica.h"
#include <stdlib.h>
#include <stdio.h>
extern "C" {
void* l_nueva(uint32_t ms) { Logica* l = (Logica*)calloc(1, sizeof(Logica)); logicaIniciar(*l, ms); return l; }
int   l_vision(void* l, uint32_t ms, const char* e, const char* m, const char* s) { return logicaVision(*(Logica*)l, ms, e, m, s); }
int   l_voz(void* l, uint32_t ms, const char* p, float c) { return logicaVoz(*(Logica*)l, ms, p, c); }
void  l_actualizar(void* l, uint32_t ms) { logicaActualizar(*(Logica*)l, ms); }
int   l_cmd(void* l) { return logicaTomarComando(*(Logica*)l); }
// estado en JSON, como lo publica red.cpp
const char* l_json(void* p, uint32_t ms) {
  static char b[256]; Logica& l = *(Logica*)p;
  snprintf(b, sizeof b, "{\"estado\":\"%s\",\"motivo\":%s%s%s,\"energia\":%.1f,\"estrellas\":%d,\"leyendo_s\":%d,"
           "\"distracciones\":%d,\"pausa_s\":%u,\"sesion\":\"%s\",\"motor\":%.2f,\"mm\":%d}",
           nombreEstado(l.estado), l.motivo[0] ? "\"" : "", l.motivo[0] ? l.motivo : "null", l.motivo[0] ? "\"" : "",
           l.energia, l.estrellas, (int)l.tLeyendo, l.distracciones, (pausaRestanteMs(l, ms) + 999) / 1000,
           l.sesion, l.motor, l.mm);
  return b;
}
int l_estado(void* l) { return ((Logica*)l)->estado; }
const char* l_nombre_cmd(int c) { return nombreCmd((Cmd)c); }
}
