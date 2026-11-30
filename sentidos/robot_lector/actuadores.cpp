#include "actuadores.h"
#include "config.h"
#include <Arduino.h>

static void motoresApagados() {
  digitalWrite(PIN_STBY, LOW);                       // primero: el TB6612 en reposo
  ledcWrite(PIN_PWMA, 0);
  ledcWrite(PIN_PWMB, 0);
  digitalWrite(PIN_AIN1, LOW); digitalWrite(PIN_AIN2, LOW);
  digitalWrite(PIN_BIN1, LOW); digitalWrite(PIN_BIN2, LOW);
}

static void adelante(uint8_t in1, uint8_t in2, bool invertido) {
  digitalWrite(in1, invertido ? LOW : HIGH);
  digitalWrite(in2, invertido ? HIGH : LOW);
}

void actuadoresIniciar() {
  pinMode(PIN_STBY, OUTPUT);
  digitalWrite(PIN_STBY, LOW);
  pinMode(PIN_AIN1, OUTPUT); pinMode(PIN_AIN2, OUTPUT);
  pinMode(PIN_BIN1, OUTPUT); pinMode(PIN_BIN2, OUTPUT);
  ledcAttach(PIN_PWMA, PWM_MOTOR_HZ, PWM_MOTOR_BITS);
  ledcAttach(PIN_PWMB, PWM_MOTOR_HZ, PWM_MOTOR_BITS);
  motoresApagados();

  // Servo: 50 Hz, 14 bits. Va al angulo fijo una sola vez y el pulso se mantiene solo.
  ledcAttach(PIN_SERVO, 50, 14);
  uint32_t us = SERVO_US_MIN + (uint32_t)(SERVO_US_MAX - SERVO_US_MIN) * SERVO_ANGULO / 180;
  ledcWrite(PIN_SERVO, us * 16384UL / 20000UL);
  Serial.printf("[actuadores] motores apagados (STBY LOW), servo fijo en %d grados (%lu us)\n",
                SERVO_ANGULO, (unsigned long)us);
}

void actuadores(const Logica& l) {
  static bool encendidos = false;
  bool mover = (l.estado == JUEGO) && l.motor > 0;
  if (!mover) {
    if (encendidos) Serial.println("[actuadores] motores apagados");
    encendidos = false;
    motoresApagados();
    return;
  }
  uint32_t duty = (uint32_t)(l.motor * ((1 << PWM_MOTOR_BITS) - 1));
  adelante(PIN_AIN1, PIN_AIN2, MOTOR_A_INVERTIDO);
  adelante(PIN_BIN1, PIN_BIN2, MOTOR_B_INVERTIDO);
  ledcWrite(PIN_PWMA, duty);
  ledcWrite(PIN_PWMB, duty);
  digitalWrite(PIN_STBY, HIGH);
  if (!encendidos) Serial.printf("[actuadores] avanza al %d %%\n", (int)(l.motor * 100));
  encendidos = true;
}
