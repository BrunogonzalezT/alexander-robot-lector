#pragma once
// ============================================================
//  CONFIGURACION GENERAL - pines y red del cuerpo (ESP32 WROOM)
//  Las reglas de energia, voz, pausa y juego estan en logica.h
// ============================================================

// ---- Pines (mapa aprobado el 29 nov 2026) ----
// I2C 0 (Wire): los 2 ojos SH1106 (misma direccion 0x3C, muestran lo mismo) + VL53L0X (0x29)
#define PIN_SDA        21
#define PIN_SCL        22
// I2C 1 (Wire1): la panza (su direccion no se puede cambiar)
#define PIN_PANZA_SDA  18
#define PIN_PANZA_SCL  19
#define PANZA_I2C_ADDR 0x3C   // 7 bits (0x78 en U8g2)
#define PANZA_I2C_HZ   100000 // a 400 kHz no contesta (err 5); el escaner a 100 kHz si la ve

// TB6612FNG. STBY en LOW = motores sin corriente (lo primero en setup()).
// Recomendado: resistencia de 10 k de STBY a GND, para que siga en LOW mientras arranca el ESP32.
#define PIN_STBY        4
#define PIN_PWMA       25
#define PIN_AIN1       26
#define PIN_AIN2       27
#define PIN_PWMB       32
#define PIN_BIN1       33
#define PIN_BIN2       23
#define MOTOR_A_INVERTIDO  0   // 1 si el motor A gira al reves al "avanzar"
#define MOTOR_B_INVERTIDO  0
#define PWM_MOTOR_HZ   20000   // fuera del oido
#define PWM_MOTOR_BITS     8

// Servo de la camara: va a un angulo fijo al arrancar y ahi se queda.
// El angulo se elige con el visor para que el encuadre sea el del sabado 28 nov.
#define PIN_SERVO      17
#define SERVO_ANGULO   90      // grados (0-180)
#define SERVO_US_MIN  500      // pulso a 0 grados (MG90S)
#define SERVO_US_MAX 2400      // pulso a 180 grados

// ---- MQTT (contrato §7.6) ----
#define MQTT_PORT       1883
#define MQTT_CLIENT_ID  "mascota-cuerpo"
#define TOPICO_ESTADO   "mascota/vision/estado"    // vision -> cuerpo
#define TOPICO_CONTROL  "mascota/vision/control"   // cuerpo -> vision {"cmd": ...}
#define TOPICO_VOZ      "mascota/voz"              // voz -> cuerpo {"palabra": "iniciar", "conf": 0.93}
#define TOPICO_CUERPO   "mascota/cuerpo/estado"    // cuerpo -> quien escuche (diagnostico y pruebas)
#define MS_PUBLICAR_CUERPO 5000                    // ademas de en cada cambio de estado

// ---- Umbrales de animo (energia %) para la cara ----
#define UMBRAL_FELIZ     80
#define UMBRAL_CONTENTO  55
#define UMBRAL_ENOJO     35   // NO_LEYENDO: >= enojado, < triste
#define UMBRAL_CANSADO   35   // LEYENDO:    <  muy cansado
