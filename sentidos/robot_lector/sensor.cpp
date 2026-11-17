#include "sensor.h"
#include "config.h"

// ============================================================
//  SENSOR: unico lugar que decide si el nino esta leyendo.
//  FUENTE_SENSOR (config.h):
//    SENSOR_BOTON  -> cada pulsacion alterna leyendo / distraido (modo prueba)
//    SENSOR_VISION -> el veredicto llega de la mp1 por MQTT
//                     (topico mascota/vision/estado, contrato §7.6)
//                     y el boton manda inicio / fin de sesion.
//  La interfaz (sensor.h) no cambia: estados.cpp no se entera.
// ============================================================

#if FUENTE_SENSOR == SENSOR_VISION
#include <WiFi.h>
#include <PubSubClient.h>   // Nick O'Leary
#include <ArduinoJson.h>    // Benoit Blanchon, v7
#include "secrets.h"        // WIFI_SSID, WIFI_PASS, MQTT_HOST (no subir a git)
#endif

// ---------- Boton (comun a los dos modos) ----------
static bool previo = HIGH;
static unsigned long ultimoCambio = 0;

// true solo en el instante en que se presiona (flanco de bajada, antirrebote 200 ms)
static bool botonPresionado() {
  bool b = digitalRead(PIN_BOTON);
  bool flanco = (previo == HIGH && b == LOW && millis() - ultimoCambio > 200);
  if (flanco) ultimoCambio = millis();
  previo = b;
  return flanco;
}

#if FUENTE_SENSOR == SENSOR_BOTON
// ======================= MODO BOTON =========================
static bool estado = true;

void sensorIniciar() {
  pinMode(PIN_BOTON, INPUT_PULLUP);
}

bool sensorNinoLeyendo() {
  if (botonPresionado()) estado = !estado;
  return estado;
}

#else
// ======================= MODO VISION ========================
static WiFiClient wifi;
static PubSubClient mqtt(wifi);

static bool leyendo = true;               // ultimo veredicto de la vision
static unsigned long ultimoMensaje = 0;
static unsigned long ultimoIntento = 0;
static bool hayMensajes = false;          // llego al menos un estado de la vision
static bool avisoCaida = false;
static bool wifiPrevio = false;
static char ultimoEstado[16] = "";
static char ultimoMotivo[16] = "";

// La vision publica un JSON cada 2 s:
// {"ts":..,"sesion":"..","estado":"LEYENDO","motivo":null,"d":1.2,"umbral":3.4,
//  "presencia":0.95,"libro":0.8,"celular":0.0,"segundos_en_estado":42}
static void alRecibir(char* topico, byte* payload, unsigned int largo) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, largo)) {
    Serial.println("[vision] JSON invalido, se ignora");
    return;
  }
  const char* estado = doc["estado"] | "";
  const char* motivo = doc["motivo"] | "-";     // motivo null -> "-"

  // Traduccion del estado de la vision a "leyendo si/no".
  //  CALIBRANDO: el nino esta leyendo para que la vision lo conozca -> si.
  //  DUDA: la vision ya espero ~10-20 s; aqui se trata como "no" para que la
  //        mascota reaccione. (Version 2: que DUDA solo pregunte y no quite
  //        energia; requiere cambiar estados.cpp.)
  if (!strcmp(estado, "LEYENDO") || !strcmp(estado, "CALIBRANDO")) {
    leyendo = true;
  } else if (!strcmp(estado, "DUDA") || !strcmp(estado, "NO_LEYENDO")) {
    leyendo = false;
  } else {
    Serial.printf("[vision] estado desconocido '%s', se conserva el anterior\n", estado);
    return;
  }

  ultimoMensaje = millis();
  hayMensajes = true;
  if (avisoCaida) { avisoCaida = false; Serial.println("[vision] mensajes de nuevo"); }

  // Imprimir solo cuando cambia (estado, motivo), para no llenar el monitor serie
  if (strcmp(estado, ultimoEstado) || strcmp(motivo, ultimoMotivo)) {
    Serial.printf("[vision] %s (%s)  d=%.1f umbral=%.1f pres=%.2f cel=%.2f  -> leyendo=%d\n",
                  estado, motivo,
                  (float)(doc["d"] | 0.0f), (float)(doc["umbral"] | 0.0f),
                  (float)(doc["presencia"] | 0.0f), (float)(doc["celular"] | 0.0f),
                  leyendo);
    strlcpy(ultimoEstado, estado, sizeof ultimoEstado);
    strlcpy(ultimoMotivo, motivo, sizeof ultimoMotivo);
  }
}

static void reportarWifi() {
  bool ahora = (WiFi.status() == WL_CONNECTED);
  if (ahora && !wifiPrevio) Serial.printf("[wifi] conectado a %s, IP %s, RSSI %d dBm\n",
                                          WIFI_SSID, WiFi.localIP().toString().c_str(), WiFi.RSSI());
  if (!ahora && wifiPrevio) Serial.println("[wifi] desconectado (reintenta solo)");
  wifiPrevio = ahora;
}

// Reintenta MQTT cada 2 s sin bloquear la animacion entre intentos.
// Ojo: cada intento fallido puede congelar las pantallas ~2-3 s (timeout TCP).
static void mantenerConexion() {
  if (WiFi.status() != WL_CONNECTED || mqtt.connected()) return;
  if (millis() - ultimoIntento < 2000) return;
  ultimoIntento = millis();
  Serial.printf("[mqtt] conectando a %s:%d ... ", MQTT_HOST, MQTT_PORT);
  if (mqtt.connect(MQTT_CLIENT_ID)) {
    mqtt.subscribe(TOPICO_ESTADO);
    Serial.println("ok, suscrito a " TOPICO_ESTADO);
  } else {
    Serial.printf("fallo (rc=%d)\n", mqtt.state());
  }
}

static bool enviarComando(const char* cmd) {
  char buf[32];
  snprintf(buf, sizeof buf, "{\"cmd\":\"%s\"}", cmd);
  bool ok = mqtt.connected() && mqtt.publish(TOPICO_CONTROL, buf);
  Serial.printf("[boton] %s %s\n", buf, ok ? "enviado" : "NO enviado (sin MQTT)");
  return ok;
}

void sensorIniciar() {
  Serial.begin(115200);
  pinMode(PIN_BOTON, INPUT_PULLUP);

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);          // menos latencia en MQTT (va con cable USB)
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);

  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(alRecibir);
  mqtt.setBufferSize(512);       // el JSON mide ~200 B; el default (256) va justo
  mqtt.setSocketTimeout(2);
  wifi.setConnectionTimeout(1000); // si la mp1 no responde, cada intento congela la cara 1 s (no 3)
  Serial.println("[cuerpo] modo VISION");
}

bool sensorNinoLeyendo() {
  reportarWifi();
  mantenerConexion();
  mqtt.loop();

  // La vision no tiene testamento (LWT): > 6 s sin mensajes = sin sesion o vision caida.
  bool visionFresca = hayMensajes && millis() - ultimoMensaje < MS_SIN_VISION;

  // Boton = inicio / fin de sesion (RF-09). "Hay sesion" se decide por los mensajes que
  // llegan y no por una variable local: asi no se desincroniza si la vision arranco ya
  // activa (sin --esperar-inicio) o si alguno de los dos se reinicia.
  if (botonPresionado()) enviarComando(visionFresca ? "fin" : "inicio");

  // Sin sesion o sin vision: no se castiga (antes se conservaba el ultimo veredicto y,
  // si era "no", la energia seguia bajando despues de "fin"). Version 2: que estados.cpp
  // pause la energia en este caso en vez de tratarlo como "leyendo".
  if (hayMensajes && !visionFresca) {
    if (!avisoCaida) {
      avisoCaida = true;
      Serial.println("[vision] > 6 s sin mensajes: sin sesion, cuenta como leyendo");
    }
    leyendo = true;
  }
  return leyendo;
}
#endif
