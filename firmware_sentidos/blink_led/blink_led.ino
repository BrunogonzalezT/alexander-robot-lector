// Prueba mínima de la ESP32-CAM: parpadea el LED rojo (GPIO 33, activo en bajo)
// y escribe por serie cada segundo. El flash blanco (GPIO 4) da un destello corto al arrancar.
#define LED_ROJO 33
#define LED_FLASH 4

void setup() {
  Serial.begin(115200);
  pinMode(LED_ROJO, OUTPUT);
  pinMode(LED_FLASH, OUTPUT);
  digitalWrite(LED_FLASH, HIGH); delay(80); digitalWrite(LED_FLASH, LOW);
  Serial.println("\n== blink_led ==");
}

void loop() {
  static int n = 0;
  digitalWrite(LED_ROJO, LOW);  delay(500);   // encendido
  digitalWrite(LED_ROJO, HIGH); delay(500);   // apagado
  Serial.printf("parpadeo %d\n", ++n);
}
