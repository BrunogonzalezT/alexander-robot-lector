/*
 * camara_stream: ESP32-CAM (AI-Thinker) + OV5640 -> MJPEG por HTTP.
 *
 * Endpoints:
 *   http://IP:81/stream   MJPEG continuo (multipart/x-mixed-replace). Lo lee OpenCV directo.
 *   http://IP/capture     un solo JPEG (para pruebas rápidas en el navegador).
 *   http://IP/status      JSON con modo de red, IP, clientes, fps, calidad, heap y temperatura.
 *
 * Red (secrets.h):
 *   - Si define AP_SSID: modo SoftAP. La cámara crea su propia red WPA2 (IP 192.168.4.1)
 *     y la MP257 se conecta a ella. No necesita módem ni internet (V8.1).
 *   - Si no: modo estación, se conecta a WIFI_SSID como antes.
 *
 * Por qué HTTP/MJPEG y no UDP: no hay que fragmentar ni reensamblar JPEG de ~30 KB,
 * TCP retransmite lo perdido y en la MP257 basta con cv2.VideoCapture(url).
 * Privacidad (RNF-04): la cámara no guarda nada; solo transmite en la red local.
 */
#include <WiFi.h>
#include <ESPmDNS.h>
#include <ArduinoOTA.h>
#include "esp_camera.h"
#include "esp_http_server.h"
#include "esp_wifi.h"
#include "secrets.h"   // AP_SSID/AP_PASS o WIFI_SSID/WIFI_PASS, y OTA_PASS (no se comparte)

#ifdef AP_SSID
#define MODO_AP 1
#else
#define MODO_AP 0
#endif
#ifndef AP_CANAL
#define AP_CANAL 6         // canal fijo de 2.4 GHz; cambiar si hay interferencia
#endif
#define AP_MAX_CLIENTES 4

// ---- Ajustes ----
#define FRAME_SIZE   FRAMESIZE_VGA   // 640x480, lo que espera la visión
#define JPEG_QUALITY 12              // 0-63, menor = mejor calidad y más bytes
#define FPS_MAX       5              // tope del stream; la visión usa 2 fps y toma el más reciente
#ifndef XCLK_MHZ
#define XCLK_MHZ     20              // reloj del sensor; el 22 nov se prueba 16 si los huecos son de la captura
#endif

// ---- Pines ESP32-CAM AI-Thinker ----
#define PWDN_GPIO_NUM  32
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM   0
#define SIOD_GPIO_NUM  26
#define SIOC_GPIO_NUM  27
#define Y9_GPIO_NUM    35
#define Y8_GPIO_NUM    34
#define Y7_GPIO_NUM    39
#define Y6_GPIO_NUM    36
#define Y5_GPIO_NUM    21
#define Y4_GPIO_NUM    19
#define Y3_GPIO_NUM    18
#define Y2_GPIO_NUM     5
#define VSYNC_GPIO_NUM 25
#define HREF_GPIO_NUM  23
#define PCLK_GPIO_NUM  22
#define LED_FLASH_GPIO  4

static httpd_handle_t srv_ctrl = NULL;
static httpd_handle_t srv_stream = NULL;
static volatile float fps_medido = 0;
static volatile uint32_t bytes_ultimo = 0;

// ---- Diagnóstico de huecos del stream (22 nov 2026) ----
// Los huecos de ~4.5 s salen igual en cualquier canal y topología, sin reconexión.
// Se mide cuánto tarda cada fb_get (captura) y cada envío (TCP); > 1 s cuenta como lento.
// Los últimos 8 eventos van en /status con su millis(), para cruzarlos con measure_stream.
#define LENTO_MS 1000
enum { EV_FB_NULL = 0, EV_FB_LENTO = 1, EV_ENVIO_LENTO = 2, EV_WIFI_CAIDA = 3 };
struct Evento { uint32_t ms, dur_ms; uint8_t tipo; };
static Evento eventos[8];
static volatile uint32_t n_eventos = 0;
static volatile uint32_t n_fb_null = 0, n_fb_lento = 0, n_envio_lento = 0, n_wifi_caidas = 0;
static volatile uint32_t fb_max_ms = 0, envio_max_ms = 0, n_streams = 0;
static void anotar(uint8_t tipo, uint32_t dur_ms) {
  Evento &e = eventos[n_eventos % 8];
  e.ms = millis(); e.dur_ms = dur_ms; e.tipo = tipo;
  n_eventos++;
  Serial.printf("DIAG %lu ms: tipo %u, %lu ms\n", (unsigned long)e.ms, tipo, (unsigned long)dur_ms);
}

#define BOUNDARY "frame"
static const char *STREAM_CT = "multipart/x-mixed-replace;boundary=" BOUNDARY;
static const char *STREAM_SEP = "\r\n--" BOUNDARY "\r\n";
static const char *STREAM_HDR = "Content-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n";

static bool iniciar_camara() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM; c.pin_d1 = Y3_GPIO_NUM; c.pin_d2 = Y4_GPIO_NUM; c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM; c.pin_d5 = Y7_GPIO_NUM; c.pin_d6 = Y8_GPIO_NUM; c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk = XCLK_GPIO_NUM; c.pin_pclk = PCLK_GPIO_NUM;
  c.pin_vsync = VSYNC_GPIO_NUM; c.pin_href = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM; c.pin_sccb_scl = SIOC_GPIO_NUM;
  c.pin_pwdn = PWDN_GPIO_NUM; c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = XCLK_MHZ * 1000000;
  c.pixel_format = PIXFORMAT_JPEG;   // el OV5640 comprime por hardware
  c.frame_size = FRAME_SIZE;
  c.jpeg_quality = JPEG_QUALITY;
  // GRAB_LATEST: siempre entrega el cuadro más nuevo, no uno viejo del búfer.
  c.grab_mode = CAMERA_GRAB_LATEST;
  if (psramFound()) {
    c.fb_count = 2;
    c.fb_location = CAMERA_FB_IN_PSRAM;
  } else {
    c.fb_count = 1;
    c.fb_location = CAMERA_FB_IN_DRAM;
  }

  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    Serial.printf("ERROR esp_camera_init 0x%x\n", err);
    return false;
  }
  sensor_t *s = esp_camera_sensor_get();
  // PID: OV2640=0x26, OV3660=0x3660, OV5640=0x5640
  Serial.printf("Sensor PID=0x%04x\n", s->id.PID);
  // Orientación por sensor (si la imagen sale de cabeza, cambiar aquí).
  if (s->id.PID == OV5640_PID) {
    // 15 nov: con vflip=1 el OV5640 salía girado 180° (lámpara del techo abajo) y la pose
    // no veía a nadie -> CALIBRANDO eterno. Girar 180° = invertir los dos ejes.
    s->set_vflip(s, 0);
    s->set_hmirror(s, 1);
  } else {
    s->set_vflip(s, 1);   // OV2640/OV3660: como estaba
    s->set_hmirror(s, 0);
  }
  return true;
}

static esp_err_t h_stream(httpd_req_t *req) {
  char hdr[64];
  esp_err_t res = httpd_resp_set_type(req, STREAM_CT);
  if (res != ESP_OK) return res;
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");

  const int64_t periodo_us = 1000000 / FPS_MAX;
  int64_t t_ant = esp_timer_get_time();
  uint32_t n = 0;
  int64_t t_ventana = t_ant;
  n_streams++;

  while (true) {
    int64_t t_fb = esp_timer_get_time();
    camera_fb_t *fb = esp_camera_fb_get();
    uint32_t d_fb = (esp_timer_get_time() - t_fb) / 1000;
    if (d_fb > fb_max_ms) fb_max_ms = d_fb;
    if (!fb) { n_fb_null++; anotar(EV_FB_NULL, d_fb); Serial.println("fb_get falló"); res = ESP_FAIL; break; }
    if (d_fb >= LENTO_MS) { n_fb_lento++; anotar(EV_FB_LENTO, d_fb); }
    size_t len = snprintf(hdr, sizeof(hdr), STREAM_HDR, fb->len);
    int64_t t_env = esp_timer_get_time();
    res = httpd_resp_send_chunk(req, STREAM_SEP, strlen(STREAM_SEP));
    if (res == ESP_OK) res = httpd_resp_send_chunk(req, hdr, len);
    if (res == ESP_OK) res = httpd_resp_send_chunk(req, (const char *)fb->buf, fb->len);
    uint32_t d_env = (esp_timer_get_time() - t_env) / 1000;
    if (d_env > envio_max_ms) envio_max_ms = d_env;
    if (d_env >= LENTO_MS) { n_envio_lento++; anotar(EV_ENVIO_LENTO, d_env); }
    bytes_ultimo = fb->len;
    esp_camera_fb_return(fb);
    if (res != ESP_OK) break;   // el cliente cerró la conexión

    // fps medido en ventanas de 2 s
    n++;
    int64_t ahora = esp_timer_get_time();
    if (ahora - t_ventana >= 2000000) {
      fps_medido = n * 1e6f / (ahora - t_ventana);
      Serial.printf("stream %.1f fps, %u B/cuadro\n", fps_medido, bytes_ultimo);
      n = 0; t_ventana = ahora;
    }
    // Tope de fps: no saturar el Wi-Fi ni calentar el módulo sin necesidad.
    int64_t espera = periodo_us - (ahora - t_ant);
    if (espera > 0) delay(espera / 1000);
    t_ant = esp_timer_get_time();
  }
  fps_medido = 0;
  return res;
}

static esp_err_t h_capture(httpd_req_t *req) {
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) { httpd_resp_send_500(req); return ESP_FAIL; }
  httpd_resp_set_type(req, "image/jpeg");
  esp_err_t res = httpd_resp_send(req, (const char *)fb->buf, fb->len);
  esp_camera_fb_return(fb);
  return res;
}

// Se llama DESPUÉS de levantar el AP o conectarse: antes, el driver puede ignorarlo.
// Sin ahorro de energía (menos latencia y cortes) y potencia máxima (antena de PCB dentro de la carcasa).
static void radio_al_maximo() {
  WiFi.setSleep(false);
  WiFi.setTxPower(WIFI_POWER_19_5dBm);
  Serial.printf("Wi-Fi: sleep off, TX %.1f dBm\n", WiFi.getTxPower() / 4.0f);
}

static IPAddress ip_actual() { return MODO_AP ? WiFi.softAPIP() : WiFi.localIP(); }

static esp_err_t h_status(httpd_req_t *req) {
  char j[1024];
  int n = 0;
#if MODO_AP
    // Clientes conectados al AP, con su RSSI (cómo llega la señal de cada uno).
    wifi_sta_list_t lista = {};
    esp_wifi_ap_get_sta_list(&lista);
    n = snprintf(j, sizeof(j), "{\"modo\":\"ap\",\"ssid\":\"%s\",\"canal\":%d,\"ip\":\"%s\",\"clientes\":%d,\"clientes_rssi\":[",
                 AP_SSID, AP_CANAL, ip_actual().toString().c_str(), lista.num);
    for (int i = 0; i < lista.num && n < (int)sizeof(j) - 16; i++)
      n += snprintf(j + n, sizeof(j) - n, "%s%d", i ? "," : "", lista.sta[i].rssi);
    n += snprintf(j + n, sizeof(j) - n, "],");
#else
    n = snprintf(j, sizeof(j), "{\"modo\":\"sta\",\"ssid\":\"%s\",\"ip\":\"%s\",\"rssi\":%d,",
                 WIFI_SSID, ip_actual().toString().c_str(), WiFi.RSSI());
#endif
  n += snprintf(j + n, sizeof(j) - n,
           "\"fps\":%.1f,\"bytes\":%u,\"calidad\":%d,\"heap\":%u,\"psram\":%u,\"temp_c\":%.1f,\"uptime_s\":%lu,",
           fps_medido, bytes_ultimo, JPEG_QUALITY, ESP.getFreeHeap(), ESP.getFreePsram(),
           temperatureRead(), millis() / 1000);
  // Diagnóstico: contadores desde el arranque y los últimos eventos [ms, tipo, dur_ms]
  // (tipo 0 fb NULL, 1 fb lento, 2 envío lento, 3 Wi-Fi caído).
  uint32_t ne = n_eventos;
  n += snprintf(j + n, sizeof(j) - n,
           "\"ms\":%lu,\"xclk_mhz\":%d,\"streams\":%lu,\"fb_null\":%lu,\"fb_lento\":%lu,\"fb_max_ms\":%lu,"
           "\"envio_lento\":%lu,\"envio_max_ms\":%lu,\"wifi_caidas\":%lu,\"ultimo_lento_s\":%ld,\"eventos\":[",
           (unsigned long)millis(), XCLK_MHZ, (unsigned long)n_streams, (unsigned long)n_fb_null,
           (unsigned long)n_fb_lento, (unsigned long)fb_max_ms, (unsigned long)n_envio_lento,
           (unsigned long)envio_max_ms, (unsigned long)n_wifi_caidas,
           ne ? (long)(eventos[(ne - 1) % 8].ms / 1000) : -1L);
  uint32_t desde = ne > 8 ? ne - 8 : 0;
  for (uint32_t i = desde; i < ne && n < (int)sizeof(j) - 40; i++) {
    const Evento &e = eventos[i % 8];
    n += snprintf(j + n, sizeof(j) - n, "%s[%lu,%u,%lu]", i > desde ? "," : "",
                  (unsigned long)e.ms, e.tipo, (unsigned long)e.dur_ms);
  }
  snprintf(j + n, sizeof(j) - n, "]}");
  httpd_resp_set_type(req, "application/json");
  return httpd_resp_send(req, j, strlen(j));
}

static void iniciar_servidores() {
  // Dos servidores: así /status responde aunque el stream esté ocupando el suyo.
  httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
  cfg.server_port = 80;
  cfg.ctrl_port = 32768;
  httpd_uri_t u_cap = {"/capture", HTTP_GET, h_capture, NULL};
  httpd_uri_t u_st = {"/status", HTTP_GET, h_status, NULL};
  if (httpd_start(&srv_ctrl, &cfg) == ESP_OK) {
    httpd_register_uri_handler(srv_ctrl, &u_cap);
    httpd_register_uri_handler(srv_ctrl, &u_st);
  }
  cfg.server_port = 81;
  cfg.ctrl_port = 32769;
  httpd_uri_t u_str = {"/stream", HTTP_GET, h_stream, NULL};
  if (httpd_start(&srv_stream, &cfg) == ESP_OK) {
    httpd_register_uri_handler(srv_stream, &u_str);
  }
}

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n== camara_stream ==");
  pinMode(LED_FLASH_GPIO, OUTPUT);
  digitalWrite(LED_FLASH_GPIO, LOW);   // flash apagado

  if (!iniciar_camara()) {
    delay(3000);
    ESP.restart();
  }

#if MODO_AP
  // SoftAP: la cámara es el "router". IP fija 192.168.4.1, DHCP para los clientes.
  WiFi.onEvent([](WiFiEvent_t e, WiFiEventInfo_t info) {
    Serial.printf("AP: cliente conectado (%d en total)\n", WiFi.softAPgetStationNum());
  }, ARDUINO_EVENT_WIFI_AP_STACONNECTED);
  WiFi.onEvent([](WiFiEvent_t e, WiFiEventInfo_t info) {
    Serial.printf("AP: cliente desconectado (%d en total)\n", WiFi.softAPgetStationNum());
  }, ARDUINO_EVENT_WIFI_AP_STADISCONNECTED);
  WiFi.mode(WIFI_AP);
  WiFi.softAPConfig(IPAddress(192, 168, 4, 1), IPAddress(192, 168, 4, 1), IPAddress(255, 255, 255, 0));
  if (!WiFi.softAP(AP_SSID, AP_PASS, AP_CANAL, 0, AP_MAX_CLIENTES)) {   // WPA2 si AP_PASS >= 8 caracteres
    Serial.println("ERROR softAP, reinicio");
    delay(3000);
    ESP.restart();
  }
  radio_al_maximo();
  Serial.printf("AP %s en canal %d, IP: %s\n", AP_SSID, AP_CANAL, WiFi.softAPIP().toString().c_str());
#else
  // Imprime la causa de cada desconexión (15/204 = contraseña, 201 = red no encontrada).
  WiFi.onEvent([](WiFiEvent_t e, WiFiEventInfo_t info) {
    Serial.printf("\nWi-Fi desconectado, motivo %d\n", info.wifi_sta_disconnected.reason);
    n_wifi_caidas++; anotar(EV_WIFI_CAIDA, info.wifi_sta_disconnected.reason);
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.printf("Conectando a %s", WIFI_SSID);
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
    if (millis() - t0 > 20000) {
      // Antes de reiniciar, lista lo que se ve: distingue "antena/radio" de "red mal escrita".
      WiFi.disconnect();
      int n = WiFi.scanNetworks();
      Serial.printf(" sin Wi-Fi. Redes visibles: %d\n", n);
      for (int i = 0; i < n && i < 10; i++)
        Serial.printf("  canal %2d  %4d dBm  '%s'\n", WiFi.channel(i), WiFi.RSSI(i), WiFi.SSID(i).c_str());
      Serial.println("Reinicio");
      ESP.restart();
    }
  }
  radio_al_maximo();
  Serial.printf("\nIP: %s  RSSI %d dBm\n", WiFi.localIP().toString().c_str(), WiFi.RSSI());
#endif
  // OTA: se reprograma por Wi-Fi (en el robot no hay USB). ArduinoOTA también levanta
  // mDNS, así la MP257 la encuentra como camara-mascota.local aunque cambie la IP.
  ArduinoOTA.setHostname("camara-mascota");
#ifdef OTA_PASS
  ArduinoOTA.setPassword(OTA_PASS);
#endif
  ArduinoOTA.onStart([]() { Serial.println("OTA: inicio"); });
  ArduinoOTA.onEnd([]() { Serial.println("OTA: fin, reinicio"); });
  ArduinoOTA.onError([](ota_error_t e) { Serial.printf("OTA: error %u\n", e); });
  ArduinoOTA.begin();
  MDNS.addService("http", "tcp", 80);
  iniciar_servidores();
  Serial.printf("Stream:  http://%s:81/stream\n", ip_actual().toString().c_str());
  Serial.printf("Captura: http://%s/capture\n", ip_actual().toString().c_str());
}

void loop() {
  ArduinoOTA.handle();
#if !MODO_AP
  // Si se cae el Wi-Fi, reconectar sin reiniciar la cámara (en modo AP no aplica).
  static uint32_t t = 0;
  if (millis() - t > 5000) {
    t = millis();
    if (WiFi.status() != WL_CONNECTED) {
      Serial.println("Wi-Fi caído, reconectando");
      WiFi.reconnect();
    }
  }
#endif
  delay(20);
}
