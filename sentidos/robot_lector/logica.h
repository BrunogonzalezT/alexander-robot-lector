#pragma once
// ============================================================
//  LOGICA DEL CUERPO (funcion pura: sin Arduino, sin pines, sin red)
//  Entra:  mensajes de la vision, palabras de la voz, distancia del VL53L0X y el reloj (ms).
//  Sale:   estado, energia, estrellas, evento para la cara, comandos para la vision
//          y la velocidad de los motores (solo en JUEGO).
//  Se prueba en la laptop con g++:  sentidos/pruebas_logica/correr.sh
// ============================================================
#include <stdint.h>

// ---- Tiempos y reglas (ms salvo que diga otra cosa) ----
#define MS_SIN_VISION         6000UL    // > 6 s sin mensajes en sesion = SIN_VISION
#define MS_SIN_VISION_A_FIN  60000UL    // 1 min en SIN_VISION = la sesion termino sola -> RESUMEN
#define MS_PAUSA             30000UL    // igual que la vision (max_pausa_s = 30)
#define MS_RESUMEN           10000UL
#define MS_ANTIRREBOTE_VOZ    2000UL    // la misma palabra dentro de 2 s se ignora
#define MS_SALUDO             3000UL
#define MS_ESPERA_INICIO      6000UL    // "Iniciando..." mientras llega el primer mensaje
#define MS_REENVIO_FIN        3000UL    // si la sesion terminada sigue publicando, se repite "fin"
#define CONF_MIN_VOZ          0.85f

#define SEG_POR_PUNTO_GANA    2.0f      // LEYENDO: +1 % cada 2 s
#define SEG_POR_PUNTO_PIERDE  1.5f      // NO_LEYENDO: -1 % cada 1.5 s (sin gracia: la vision ya espero)
#define SEG_META            300.0f      // 5 min de lectura seguida = 1 estrella
#define MS_REGRESO            2000UL
#define MS_META               2500UL
#define MS_DESPIERTA          1500UL

// ---- Juego (VL53L0X) ----
#define MM_MANO_ENTRAR        100       // < 10 cm durante 3 s desde SIN_SESION -> JUEGO
#define MS_MANO_ENTRAR        3000UL
#define MM_PARA                80       // < 8 cm: para
#define MM_AVANZA_MIN         100       // 10-30 cm: avanza despacio
#define MM_AVANZA_MAX         300
#define VEL_JUEGO             0.35f
#define MS_JUEGO_MAX        120000UL
#define MS_JUEGO_SIN_MANO    10000UL
#define MS_LECTURA_VIEJA       300UL    // sin lectura nueva en 300 ms = falla: motores parados

enum Estado : uint8_t {
  SIN_SESION, CALIBRANDO, LEYENDO, DUDA, NO_LEYENDO, PAUSA, SIN_VISION, RESUMEN, JUEGO
};
enum Evento : uint8_t { EV_NINGUNO, EV_REGRESO, EV_META, EV_DESPIERTA };   // solo para la cara
enum Cmd    : uint8_t { CMD_NINGUNO, CMD_INICIO, CMD_FIN, CMD_PAUSA, CMD_REANUDA };
enum Palabra: uint8_t { P_NINGUNA, P_HOLA, P_INICIAR, P_TERMINAR, P_PAUSA };

struct Logica {
  Estado   estado;
  uint32_t tEstado;            // ms en que se entro al estado actual
  Estado   visto;              // ultimo estado de la vision (a donde vuelve la PAUSA)
  char     motivo[16];         // motivo de NO_LEYENDO ("" si no hay)

  // sesion
  char     sesion[32];         // id de la sesion de la vision que se sigue
  char     terminada[32];      // id de la sesion a la que se le mando "fin"
  uint32_t tFin;
  uint32_t ultimoMsg;
  bool     hayMsg;
  uint32_t esperaInicioHasta;  // > 0: se mando "inicio" y aun no llega nada

  // energia (se conserva la logica de estados.cpp de la companera)
  float    energia;            // 0 - 100
  uint8_t  estrellas;
  float    tLeyendo;           // s leyendo en la sesion
  float    tContinuo;          // s leyendo sin NO_LEYENDO (para la estrella)
  uint16_t distracciones;      // entradas a NO_LEYENDO

  Evento   evento;
  uint32_t finEvento;
  uint32_t saludoHasta;        // "hola": saludo en las pantallas
  uint32_t finPausa;

  // voz
  Palabra  ultimaPalabra;
  uint32_t tUltimaPalabra;

  // juego
  bool     contandoMano;
  uint32_t manoDesde;
  bool     soltar;             // tras salir de JUEGO hay que retirar la mano antes de volver a entrar
  uint32_t ultimaMano;
  uint32_t ultimaLectura;
  bool     hayLectura;
  int      mm;                 // ultima distancia (-1 = falla)
  float    motor;              // 0..1, solo distinto de 0 en JUEGO

  // comandos pendientes para mascota/vision/control (cola corta)
  Cmd      cola[4];
  uint8_t  nCola;

  uint32_t ultimoMs;
};

void        logicaIniciar(Logica& l, uint32_t ms);
// Mensaje de mascota/vision/estado. Devuelve false si se ignoro.
bool        logicaVision(Logica& l, uint32_t ms, const char* estado, const char* motivo, const char* sesion);
// Palabra de mascota/voz. Devuelve false si se ignoro (desconocida, baja confianza, repetida o sin efecto).
bool        logicaVoz(Logica& l, uint32_t ms, const char* palabra, float conf);
// Lectura del VL53L0X en mm; mm < 0 = la lectura fallo.
void        logicaDistancia(Logica& l, uint32_t ms, int mm);
// Relojes: energia, PAUSA, RESUMEN, SIN_VISION, eventos y limites del juego.
void        logicaActualizar(Logica& l, uint32_t ms);
// Saca el siguiente comando para la vision (CMD_NINGUNO si no hay).
Cmd         logicaTomarComando(Logica& l);

bool        enSesion(Estado e);          // CALIBRANDO, LEYENDO, DUDA, NO_LEYENDO
uint32_t    pausaRestanteMs(const Logica& l, uint32_t ms);
bool        saludando(const Logica& l, uint32_t ms);
bool        iniciando(const Logica& l, uint32_t ms);
const char* nombreEstado(Estado e);
const char* nombreCmd(Cmd c);
