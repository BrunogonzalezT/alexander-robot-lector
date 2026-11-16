/* Diagnóstico de una ESP32-CAM (AI-Thinker). No usa secrets.h ni guarda imágenes.
 * Imprime por serie (115200):
 *   1. Chip, flash, PSRAM y MAC.
 *   2. Bus de la cámara (SCCB/I2C en GPIO 26/27): qué dirección responde y su identificador.
 *   3. esp_camera_init a 20 y a 10 MHz, y 5 capturas JPEG VGA (tamaño y tiempo).
 *   4. Redes Wi-Fi visibles (canal y RSSI): prueba la antena y el radio.
 * Al final repite "FIN" cada 5 s; no se reinicia sola.
 */
#include <WiFi.h>
#include <Wire.h>
#include "esp_camera.h"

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

static int leer8(uint8_t dir, uint8_t reg) {
  Wire.beginTransmission(dir); Wire.write(reg);
  if (Wire.endTransmission() != 0) return -1;
  if (Wire.requestFrom(dir, (uint8_t)1) != 1) return -1;
  return Wire.read();
}
static int leer16(uint8_t dir, uint16_t reg) {
  Wire.beginTransmission(dir); Wire.write(reg >> 8); Wire.write(reg & 0xFF);
  if (Wire.endTransmission() != 0) return -1;
  if (Wire.requestFrom(dir, (uint8_t)1) != 1) return -1;
  return Wire.read();
}
static void escribir8(uint8_t dir, uint8_t reg, uint8_t v) {
  Wire.beginTransmission(dir); Wire.write(reg); Wire.write(v); Wire.endTransmission();
}

static void probar_bus() {
  Serial.println("\n[2] Bus de la camara (SCCB)");
  pinMode(PWDN_GPIO_NUM, OUTPUT);
  digitalWrite(PWDN_GPIO_NUM, LOW);          // sensor encendido
  ledcAttach(XCLK_GPIO_NUM, 10000000, 1);    // el sensor necesita reloj para responder
  ledcWrite(XCLK_GPIO_NUM, 1);
  delay(100);
  Wire.begin(SIOD_GPIO_NUM, SIOC_GPIO_NUM, 100000);
  int n = 0;
  for (uint8_t d = 0x08; d < 0x78; d++) {
    Wire.beginTransmission(d);
    if (Wire.endTransmission() != 0) continue;
    n++;
    Serial.printf("  responde 0x%02x\n", d);
    escribir8(d, 0xFF, 0x01);                // OV2640: banco de registros del sensor
    Serial.printf("    reg8  0x0A=%02x 0x0B=%02x  0xF0=%02x 0xF1=%02x  0x00=%02x\n",
                  leer8(d, 0x0A) & 0xFF, leer8(d, 0x0B) & 0xFF, leer8(d, 0xF0) & 0xFF,
                  leer8(d, 0xF1) & 0xFF, leer8(d, 0x00) & 0xFF);
    Serial.printf("    reg16 0x300A=%02x 0x300B=%02x\n", leer16(d, 0x300A) & 0xFF, leer16(d, 0x300B) & 0xFF);
  }
  if (!n) Serial.println("  NADIE responde: flex mal asentado, sensor danado o sin alimentacion");
  Serial.println("  Guia: 0x30 con 0A/0B=26 4x -> OV2640 | 0x3c con 300A/300B=56 40 -> OV5640 | 36 60 -> OV3660");
  Wire.end();
  ledcDetach(XCLK_GPIO_NUM);
}

static bool probar_camara(int xclk_hz) {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0; c.ledc_timer = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM; c.pin_d1 = Y3_GPIO_NUM; c.pin_d2 = Y4_GPIO_NUM; c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM; c.pin_d5 = Y7_GPIO_NUM; c.pin_d6 = Y8_GPIO_NUM; c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk = XCLK_GPIO_NUM; c.pin_pclk = PCLK_GPIO_NUM;
  c.pin_vsync = VSYNC_GPIO_NUM; c.pin_href = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM; c.pin_sccb_scl = SIOC_GPIO_NUM;
  c.pin_pwdn = PWDN_GPIO_NUM; c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = xclk_hz;
  c.pixel_format = PIXFORMAT_JPEG;
  c.frame_size = FRAMESIZE_VGA;
  c.jpeg_quality = 12;
  c.grab_mode = CAMERA_GRAB_LATEST;
  c.fb_count = psramFound() ? 2 : 1;
  c.fb_location = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;
  esp_err_t err = esp_camera_init(&c);
  Serial.printf("  init a %d MHz: %s (0x%x)\n", xclk_hz / 1000000, err == ESP_OK ? "OK" : "FALLA", err);
  if (err != ESP_OK) return false;
  sensor_t *s = esp_camera_sensor_get();
  Serial.printf("  Sensor PID=0x%04x VER=0x%02x\n", s->id.PID, s->id.VER);
  int buenas = 0;
  for (int i = 0; i < 5; i++) {
    uint32_t t0 = millis();
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) { Serial.printf("  captura %d: FALLA\n", i); continue; }
    bool jpg = fb->len > 3 && fb->buf[0] == 0xFF && fb->buf[1] == 0xD8;
    Serial.printf("  captura %d: %ux%u, %u B, %lu ms, %s\n", i, fb->width, fb->height,
                  (unsigned)fb->len, millis() - t0, jpg ? "JPEG valido" : "NO es JPEG");
    buenas += jpg;
    esp_camera_fb_return(fb);
  }
  Serial.printf("  capturas buenas: %d/5\n", buenas);
  return buenas == 5;
}

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n== diagnostico_cam ==");
  Serial.println("[1] Placa");
  Serial.printf("  %s rev %d, %d nucleos, flash %u MB\n", ESP.getChipModel(), ESP.getChipRevision(),
                ESP.getChipCores(), (unsigned)(ESP.getFlashChipSize() >> 20));
  Serial.printf("  PSRAM: %s (%u KB)\n", psramFound() ? "si" : "NO", (unsigned)(ESP.getPsramSize() >> 10));
  Serial.printf("  MAC: %s\n", WiFi.macAddress().c_str());

  probar_bus();

  Serial.println("\n[3] Camara");
  bool cam = probar_camara(20000000);
  if (!cam) { esp_camera_deinit(); cam = probar_camara(10000000); }
  Serial.printf("  RESULTADO CAMARA: %s\n", cam ? "OK" : "FALLA");

  Serial.println("\n[4] Wi-Fi (escaneo)");
  WiFi.mode(WIFI_STA);
  int n = WiFi.scanNetworks();
  Serial.printf("  redes vistas: %d\n", n);
  for (int i = 0; i < n && i < 12; i++)
    Serial.printf("  canal %2d  %4d dBm  %s\n", WiFi.channel(i), WiFi.RSSI(i), WiFi.SSID(i).c_str());
  Serial.printf("  RESULTADO WIFI: %s\n", n > 0 ? "OK" : "FALLA (antena o radio)");
}

void loop() {
  Serial.println("FIN");
  delay(5000);
}
