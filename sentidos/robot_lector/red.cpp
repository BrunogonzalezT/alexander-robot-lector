#include "red.h"
#include "config.h"
#include <WiFi.h>
#include <PubSubClient.h>   // Nick O'Leary
#include <ArduinoJson.h>    // Benoit Blanchon, v7
#include "secrets.h"        // WIFI_SSID, WIFI_PASS, MQTT_HOST (no subir a git)

static WiFiClient wifi;
static PubSubClient mqtt(wifi);
static Logica* logica = nullptr;
static unsigned long ultimoIntento = 0, ultimaPublicacion = 0;
static bool wifiPrevio = false;
static Estado publicado = (Estado)255;

// Vision: {"ts":..,"sesion":"..","estado":"LEYENDO","motivo":null,"d":1.2,...}  (cada <= 2 s)
// Voz:    {"palabra":"iniciar","conf":0.93}
static void alRecibir(char* topico, byte* payload, unsigned int largo) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, largo)) {
    Serial.printf("[mqtt] JSON invalido en %s, se ignora\n", topico);
    return;
  }
  unsigned long ms = millis();
  if (!strcmp(topico, TOPICO_ESTADO)) {
    Estado antes = logica->estado;
    bool ok = logicaVision(*logica, ms, doc["estado"] | "", doc["motivo"] | "", doc["sesion"] | "");
    if (!ok && antes == logica->estado)
      Serial.printf("[vision] ignorado: %s (sesion %s)\n", (const char*)(doc["estado"] | "?"),
                    (const char*)(doc["sesion"] | "?"));
  } else if (!strcmp(topico, TOPICO_VOZ)) {
    const char* p = doc["palabra"] | "";
    float conf = doc["conf"] | 1.0f;                 // a mano sin "conf" = 1.0
    bool ok = logicaVoz(*logica, ms, p, conf);
    Serial.printf("[voz] \"%s\" conf %.2f -> %s (estado %s)\n", p, conf, ok ? "aceptada" : "ignorada",
                  nombreEstado(logica->estado));
  }
}

static void reportarWifi() {
  bool ahora = (WiFi.status() == WL_CONNECTED);
  if (ahora && !wifiPrevio) Serial.printf("[wifi] conectado a %s, IP %s, RSSI %d dBm\n",
                                          WIFI_SSID, WiFi.localIP().toString().c_str(), WiFi.RSSI());
  if (!ahora && wifiPrevio) Serial.println("[wifi] desconectado (reintenta solo)");
  wifiPrevio = ahora;
}

// Reintenta MQTT cada 2 s. Ojo: cada intento fallido congela las pantallas ~1 s.
static void mantenerConexion() {
  if (WiFi.status() != WL_CONNECTED || mqtt.connected()) return;
  if (millis() - ultimoIntento < 2000) return;
  ultimoIntento = millis();
  Serial.printf("[mqtt] conectando a %s:%d ... ", MQTT_HOST, MQTT_PORT);
  if (mqtt.connect(MQTT_CLIENT_ID)) {
    mqtt.subscribe(TOPICO_ESTADO);
    mqtt.subscribe(TOPICO_VOZ);
    Serial.println("ok, suscrito a " TOPICO_ESTADO " y " TOPICO_VOZ);
    publicado = (Estado)255;                         // vuelve a anunciar el estado
  } else {
    Serial.printf("fallo (rc=%d)\n", mqtt.state());
  }
}

static void enviarComandos() {
  for (Cmd c = logicaTomarComando(*logica); c != CMD_NINGUNO; c = logicaTomarComando(*logica)) {
    char buf[32];
    snprintf(buf, sizeof buf, "{\"cmd\":\"%s\"}", nombreCmd(c));
    bool ok = mqtt.connected() && mqtt.publish(TOPICO_CONTROL, buf);
    Serial.printf("[control] %s %s\n", buf, ok ? "enviado" : "NO enviado (sin MQTT)");
  }
}

static void publicarCuerpo() {
  const Logica& l = *logica;
  if (!mqtt.connected()) return;
  if (l.estado == publicado && millis() - ultimaPublicacion < MS_PUBLICAR_CUERPO) return;
  JsonDocument d;
  d["estado"] = nombreEstado(l.estado);
  if (l.motivo[0]) d["motivo"] = l.motivo; else d["motivo"] = nullptr;
  d["energia"] = round(l.energia * 10) / 10.0;
  d["estrellas"] = l.estrellas;
  d["leyendo_s"] = (int)l.tLeyendo;
  d["distracciones"] = l.distracciones;
  d["pausa_s"] = (pausaRestanteMs(l, millis()) + 999) / 1000;
  d["sesion"] = l.sesion;
  d["motor"] = l.motor;
  d["mm"] = l.mm;
  char buf[256];
  size_t n = serializeJson(d, buf, sizeof buf);
  mqtt.publish(TOPICO_CUERPO, (const uint8_t*)buf, n);
  publicado = l.estado;
  ultimaPublicacion = millis();
}

void redIniciar(Logica& l) {
  logica = &l;
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);            // menos latencia en MQTT
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);

  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(alRecibir);
  mqtt.setBufferSize(512);         // el JSON de la vision mide ~200 B
  mqtt.setSocketTimeout(2);
  wifi.setConnectionTimeout(1000); // si la mp1 no responde, cada intento congela la cara 1 s (no 3)
}

void redAtender(Logica& l) {
  (void)l;
  reportarWifi();
  mantenerConexion();
  mqtt.loop();
  enviarComandos();
  publicarCuerpo();
}
