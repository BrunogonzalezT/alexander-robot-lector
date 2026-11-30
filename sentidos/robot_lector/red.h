#pragma once
#include "logica.h"

// Wi-Fi + MQTT. Los mensajes que llegan van a la logica; los comandos de la logica
// salen a mascota/vision/control; el estado del cuerpo sale a mascota/cuerpo/estado.
void redIniciar(Logica& l);
void redAtender(Logica& l);          // llamar en cada vuelta de loop()
