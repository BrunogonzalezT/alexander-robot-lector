# Contexto del proyecto: Robot Mascota Lectora

*Versión 4, actualizada el 1 de noviembre de 2026. Sustituye a la versión 3.*

**Cambio principal (retroalimentación del profesor):** el proyecto se limita a **una mascota robótica que detecta si el niño está leyendo**. La lógica tipo Tamagotchi se mantiene: la mascota **se alimenta de los minutos de lectura**. Si el niño lee, está feliz y con energía; si deja de leer, se entristece y lo invita a volver, sin castigos.

Consecuencias:
- La visión deja de detectar "distracción en general" y pasa a clasificar **LEYENDO / DUDA / NO_LEYENDO**.
- Se agrega la detección del **libro** (clase `book`) además del celular.
- Voz, LLM, ruedas, sensores de borde, carga por pogo-pins y app completa pasan a **trabajo futuro** (ver "Fuera de alcance").
- Quedan **3 semanas** (2 al 22 de noviembre aprox.). La prioridad es una demo de punta a punta que funcione.

---

## 1. Instrucciones para Claude CLI (leer primero)

### Rol
Eres ingeniero experto en sistemas embebidos y visión computacional. **Tu trabajo es programar**: implementar, probar y documentar el código de visión. Las explicaciones de conceptos y la preparación para la defensa las hace el encargado de visión en otra conversación (Claude chat), **no aquí**. Responde siempre en español y de forma breve.

### Reglas de trabajo
1. **Programa en pasos pequeños** que se puedan probar. Comentarios y docstrings en español, explicando el *porqué* de las decisiones no obvias.
2. **No expliques teoría** ni des clases; solo lo necesario para entender el cambio. Si hay una decisión de diseño con alternativas reales, pregúntala en una línea; si no, avanza.
3. **Registra decisiones técnicas** en `decisiones_vision.md` con fecha.
4. **No modifiques `aprendizajes.md`**: lo mantiene el encargado de visión desde Claude chat.
5. **No tienes acceso directo a la placa.** Cuando algo se deba correr en la STM32MP257F-DK, da los comandos exactos y pide la salida. No inventes rutas ni nombres de paquetes: pide verificarlos (`ls`, `apt-cache search`, `cat` del archivo de etiquetas).
6. **Mantén la paridad PC ↔ placa:** todo lo nuevo debe funcionar con los backends `tflite`/`ultralytics` (PC) y `stai` (placa), para desarrollar en la PC y medir en la placa.
7. **Respeta el registro de decisiones** (sección 12). Si hay una razón técnica fuerte para cambiar algo, dilo explícitamente antes de cambiarlo.
8. **Prioriza que funcione de punta a punta** sobre que sea perfecto. Si algo amenaza el calendario, avísalo y propone el atajo.
9. Commits pequeños con mensajes en español que digan qué cambia.

### Resumen de entrega (al terminar cada tarea)
Al cerrar cada tarea, escribe un resumen corto con este formato. El encargado de visión lo copiará a Claude chat para que se lo expliquen:

```
## Entrega Vx — <nombre de la tarea>
- Archivos: <creados / modificados>
- Qué hace: <2–4 líneas, entrada → salida>
- Decisiones tomadas: <qué se eligió y por qué, una línea cada una>
- Cómo probar: <comando exacto en PC y en la placa>
- Resultados: <mediciones o salidas obtenidas>
- Pendiente / dudas: <lo que falta o hay que decidir>
```

### Archivos de referencia
- `decisiones_vision.md`: historial técnico de la visión (modelo, mediciones, experimento 01).
- Repositorio `vision_mascota`: `camera.py`, `window.py`, `baseline.py`, `states.py`, `pipeline.py`, `scripts/replay_session.py`, `scripts/analyze_exp01.py`, datos en `data/`.

> Sugerencia: en la raíz de `vision_mascota`, crear un `CLAUDE.md` que importe este archivo y `decisiones_vision.md` (`@docs/contexto_robot_mascota.md`, `@docs/decisiones_vision.md`) para que Claude CLI los cargue en cada sesión.

---

## 2. Datos generales
- **Materia:** Sistemas Embebidos Avanzados. **Equipo:** 5 integrantes.
- **Tiempo:** quedan unas 3 semanas al 1 de noviembre de 2026. Fecha exacta de entrega: por confirmar.
- **Requisito de la materia:** IA (ML/DL/LLM) y visión computacional. Queda cubierto con **pose + detección de objetos con deep learning en la NPU** y la línea base con Mahalanobis.
- **Nombre:** pendiente. "Robot Mascota" es el nombre de trabajo.
- **Presupuesto:** por definir; se reutiliza lo que el equipo ya tiene.

## 3. Descripción del proyecto
Mascota robótica de escritorio para niños de 6 a 12 años que **detecta si el niño está leyendo** y refleja ese esfuerzo en su estado emocional. Mientras el niño lee, la mascota gana energía y se ve feliz; cuando deja de leer (se va, toma el celular, mira a otro lado o deja el libro), primero duda y pregunta, y después se entristece y lo invita a retomar la lectura. Registra los minutos efectivos de lectura por sesión. Todo funciona en local, sin internet.

### Objetivo general
Desarrollar una mascota robótica de escritorio que determine, con visión computacional e inteligencia artificial en la NPU de la STM32MP257, si un niño de 6 a 12 años está leyendo, y que refleje ese esfuerzo en su estado emocional para motivarlo a seguir leyendo.

### Objetivos específicos
1. Clasificar cada momento de la sesión como **LEYENDO**, **DUDA** o **NO_LEYENDO**.
2. Detectar que dejó de leer en < 10 s por ausencia o celular, y en < 20 s (entrando a DUDA) por mirada fuera o falta de libro.
3. Tener < 1 falsa alarma cada 10 min de lectura real.
4. Hacer que la energía de la mascota suba con la lectura y baje sin ella, expresándolo con ojos LED, servo y sonido.
5. Registrar minutos efectivos de lectura por sesión y mostrarlos en una página web local.
6. Funcionar 100 % local, sin almacenar video ni audio.

### Alcance
- **Entra:** visión en la NPU (presencia, libro, celular, orientación de la cabeza), clasificación de lectura, estado de la mascota, reacciones (ojos, servo de la cabeza, sonido), estadísticas básicas, página web local.
- **Fuera de alcance (trabajo futuro):** comprender qué lee el niño o evaluar comprensión lectora; seguimiento ocular; asistente de voz y LLM; ruedas y desplazamiento; sensores de borde; regreso solo a la casa; carga por pogo-pins; app móvil completa; nube.
- **Limitación declarada:** el sistema no distingue *leer* de *mirar el libro sin leer*. Sin seguimiento ocular ningún sistema con cámara de este tipo puede hacerlo; se declara como limitación, no se esconde.

---

## 4. Definición operativa de "leyendo" (corazón del proyecto)

> **LEYENDO** = el niño está **presente**, hay un **libro** frente a él, su **cabeza** está orientada hacia el libro (dentro de su línea base personal), **no hay celular**, y esto se sostiene en el tiempo.

| Situación | Señal | Estado | Tiempo (propuesta) |
|---|---|---|---|
| Libro + cabeza dentro de la línea base + sin celular | detector + Mahalanobis baja | LEYENDO | — |
| Mira fuera brevemente | Mahalanobis alta | LEYENDO (tolerancia) | < 15 s |
| Mira fuera sostenido | Mahalanobis alta | DUDA (la mascota pregunta) | 15–35 s |
| Mira fuera prolongado, o d > 2·umbral sostenido | Mahalanobis | NO_LEYENDO (`mirando_fuera`) | ≥ 35 s, o 6 s si d > 2·umbral |
| Celular visible | detector `cell phone` | NO_LEYENDO (`celular`) | ≥ 5 s sostenido |
| Nadie frente a la cámara | presencia (pose) | NO_LEYENDO (`ausente`) | ≥ 10 s |
| Sin libro detectado | detector `book` | DUDA → NO_LEYENDO (`sin_libro`) | DUDA ≥ 15 s, NO_LEYENDO ≥ 35 s |

- Los tiempos son una propuesta inicial; se ajustan con los datos del experimento 02.
- "Libro presente" y "celular presente" se miden como **fracción de cuadros de la ventana** en que se detectan (no por un solo cuadro), para tolerar fallos aislados del detector.
- **Histéresis** en todas las transiciones de salida, como en la versión actual de `states.py`.
- Detección (para RNF-03) = entrar a DUDA o a NO_LEYENDO.

---

## 5. Arquitectura

```
                 Wi-Fi "mascota-red" (AP en la MP257 #1, 192.168.50.1, canal 1, sin internet)
ROBOT                                         CASA
┌───────────────────────────────┐ MJPEG VGA  ┌──────────────────────────────────────┐
│ ESP32-CAM + OV5640 (.10)       │ ─────────► │ MP257 #1 (AP + DHCP, .1)              │
│                                │  HTTP :81  │  visión (pose NPU + detector CPU)     │
│ ESP32 "cuerpo" (.11):          │            │   → estado de lectura                 │
│  2 OLED SH1106 (cara + energía)│ ◄───────── │  Mosquitto :1883 (broker)             │
│  energía, estrellas y ánimo    │  estado    │                                       │
│  botón inicio/fin de sesión    │ ─────────► │  mascota/vision/estado  (visión→cuerpo)│
│                                │  control   │  mascota/vision/control (cuerpo→visión)│
└───────────────────────────────┘            └──────────────────────────────────────┘
                                              MP257 #2: estadísticas y página web (pendiente)
```

- **Cambio del 16 nov:** el cuerpo ya no lleva ojos WS2812, servo ni bocina: expresa el ánimo con **2 pantallas OLED SH1106** (cara kawaii + corazones de energía y estrellas) y **calcula la energía él mismo** (`sentidos/robot_lector`, `estados.cpp`). El **broker Mosquitto va en la MP257 #1**, en la misma red `mascota-cam`; la MP257 #2 ya no está en el camino crítico de la demo.

- **Plan B de cámara (decisión el miércoles 4 de noviembre):** si la ESP32-CAM no transmite JPEG VGA estable a la MP257 #1, se usa la **webcam USB conectada a la MP257 #1**, colocada a la altura de la cabeza del robot. El robot queda como "cuerpo" (ojos, servo, bocina por MQTT). El código de visión ya funciona con la webcam, así que la demo no depende de la ESP32-CAM.
- Por eso `camera.py` debe tener dos fuentes intercambiables con `--src`: V4L2 (webcam) y JPEG por red (ESP32-CAM).
- **Estado (16 nov): el plan B no hizo falta.** La ESP32-CAM con OV5640 transmite MJPEG por HTTP en su propia red **SoftAP `mascota-cam`** (192.168.4.1); la MP257 #1 se conecta a ella por Wi-Fi y lee `http://192.168.4.1:81/stream`. Medido 5 min: 4.97 fps (tope 5), 0 huecos > 2 s.
- **Cambio del 22 nov: la MP257 #1 es el punto de acceso.** Red `mascota-red` (hostapd, WPA2, canal 1, 192.168.50.0/24, DHCP con IP fija por MAC): cámara en modo estación **192.168.50.10** (`http://192.168.50.10:81/stream`), cuerpo **192.168.50.11**, broker en **192.168.50.1**. Se mide igual o un poco mejor que el SoftAP (4.51 contra 4.34 fps; 2 contra 4 huecos > 2 s en 5 min). Para regresar al SoftAP: `vision_mascota/board/red_ap/red_ap.sh regresar` y el firmware de `firmware_sentidos/respaldo_red/`.

## 6. Hardware (simplificado; confirmar con el equipo)

| Bloque | Componente | Nota |
|---|---|---|
| Cámara | ESP32-CAM + OV5640 (~100° horizontal, enfoque fijo, filtro IR) | Plan B: webcam USB |
| Cuerpo | ESP32 clásico (Wi-Fi a `mascota-red`, MQTT) | Pantallas, energía, botón |
| Expresión | **2 OLED SH1106 128×64**: cara (I2C por hardware, 21/22) y energía/estrellas/mensaje (I2C por software, 4/5) | Cambio del 16 nov: sin ojos WS2812, sin servo y sin bocina |
| Entrada | Botón de inicio/fin de sesión (GPIO2, a GND) | Sustituye a la voz (RNF-08); publica `inicio`/`fin` en `mascota/vision/control` |
| Energía | Propuesta: **alimentación USB por cable para la demo** | Si se usa la LiPo 2S: BMS con balanceo obligatorio, fusible y corte por software a 3.3 V/celda |
| Casa | 2 × STM32MP257F-DK | La #1 hace visión, es el broker MQTT **y** el punto de acceso `mascota-red` (22 nov; sin router de viaje) |

Propuesta del 1 de noviembre (por confirmar con el equipo): **sin ruedas**. Así desaparecen motores, puente H, sensores de borde y el requisito de bordes. Desde el 16 nov la mascota se expresa con las 2 pantallas OLED. Sin servo, la pausa por gestos (7.5) ya no hace falta en la demo (los comandos `pausa`/`reanuda` se quedan en el contrato).

---

## 7. Módulo de visión (responsabilidad del encargado de visión)

### 7.1 Lo que ya funciona (al 18 de octubre)
- YOLOv8n-pose de ST, 256×256, INT8 por tensor, NBG en la NPU de la MP257 #1: **28.4 ms promedio, 33.7 ms p95**, 2 fps estables.
- Webcam USB en `/dev/video7` (MJPG 640×480) por V4L2.
- Semana 2 implementada: ventanas de 10 s con salto de 2 s, 8 rasgos de cabeza, línea base con μ y Σ robustas, Mahalanobis, umbral = 1.3 × p99 de calibración (mínimo 1.5), máquina de estados con DUDA, `replay_session.py`.
- Experimento 01: la **diagonal (~45°)** es la mejor posición; `head_pitch_deg` y `nose_drop` son los rasgos más fuertes; **las muñecas casi no se ven** desde la altura de la mesa; la pose **no distingue el celular**.

### 7.2 Pipeline objetivo

```
cuadro JPEG VGA (2 fps)
   ├─► pose (NPU) ──────────► rasgos de cabeza + presencia
   └─► detector (NPU) ──────► libro / celular (cuadro completo + recorte de la zona de trabajo)
                    │
          ventana de 10 s (salto 2 s): medianas de rasgos + fracciones de libro y celular
                    │
          Mahalanobis contra la línea base (calibrada leyendo, 60–90 s)
                    │
          máquina de estados: CALIBRANDO → LEYENDO / DUDA / NO_LEYENDO (+ motivo)
                    │
          MQTT mascota/vision/estado
```

### 7.3 Detector de objetos (libro y celular)
- **Primero verificar** qué modelo de detección trae X-LINUX-AI v6.2 y si está entrenado en **COCO (80 clases)**. En COCO de 80 clases (índice desde 0): `cell phone` = 67, `book` = 73. Confirmar con el archivo de etiquetas del modelo, no de memoria.
- Si no hay un modelo COCO listo para la NPU: (a) buscar un YOLOv8n de detección COCO en el ST Model Zoo y compilarlo a NBG; (b) como último recurso, correr el detector en CPU a ≤ 1 fps (el libro cambia lento, alcanza).
- **El recorte alrededor de las muñecas ya no es viable**: en el experimento 01 las muñecas se vieron en el 0.4 % de los cuadros en diagonal. En su lugar:
  - detector sobre el cuadro completo reducido (encuentra libros grandes o sostenidos);
  - detector sobre un **recorte de la "zona de trabajo"** del cuadro VGA: la región debajo de la cara, derivada de los hombros/nariz de la pose, a mayor resolución (el celular en VGA ocupa ~35 px; reducido a 256 quedaría en ~15 px).
- **Riesgo clave — altura de la cámara:** un libro plano sobre la mesa, visto desde ~10–14 cm de altura a 50 cm, aparece muy escorzado (~30 px de alto en VGA). Hay que probar pronto si se detecta. Si no: subir la cámara (cuello más alto), inclinarla hacia abajo con el servo, o que el niño use un atril. Documentar el resultado.
- Medir el tiempo del detector en la NPU. Presupuesto: pose + detector + lógica < 500 ms por cuadro (2 fps).

### 7.4 Rasgos por ventana
- De cabeza (ya existen): `head_pitch_deg`, `nose_drop`, `head_height`, `nose_ear_dx`, `eye_balance`, `n_face_pts`, `nose_conf`, `motion_head`. La calibración descarta los que aparecen en < 60 % de los cuadros.
- Nuevos (no entran a Mahalanobis, son reglas): `book_frac` y `phone_frac` (fracción de cuadros con detección sobre un umbral de confianza), `presence_frac`.
- La calibración se hace **mientras el niño lee** (la mascota lo pide: "lee un poquito para conocerte"). Si durante la calibración `book_frac` es bajo, la calibración se marca como dudosa y se repite.

### 7.5 Pausa por gestos del servo
La cámara va sobre el servo: cuando la mascota gesticula, la imagen se mueve. La visión **pausa la evaluación** al recibir `mascota/vision/control {"cmd":"pausa"}` y la reanuda ~1 s después de `{"cmd":"reanuda"}`. Las ventanas que cruzan un gesto se descartan.

### 7.6 Contrato MQTT (visión → mascota)
- Tópico `mascota/vision/estado`, publicado cada 2 s (al cerrar cada ventana) y en cada cambio de estado:

```json
{
  "ts": 1793577600.0,
  "sesion": "20261101_2130",
  "estado": "LEYENDO",
  "motivo": null,
  "d": 1.2,
  "umbral": 3.4,
  "presencia": 0.95,
  "libro": 0.80,
  "celular": 0.00,
  "segundos_en_estado": 42
}
```

- `estado` ∈ {`CALIBRANDO`, `LEYENDO`, `DUDA`, `NO_LEYENDO`}; `motivo` ∈ {`ausente`, `celular`, `mirando_fuera`, `sin_libro`, `null`}.
- Tópico de control `mascota/vision/control`: `{"cmd": "inicio" | "fin" | "pausa" | "reanuda"}`.
- La visión **no** decide la energía ni las reacciones; eso es del **ESP32 cuerpo** (desde el 16 nov; antes, MP257 #2). Así cada parte se prueba por separado.

### 7.7 Experimento 02: datos de lectura
- Posición: diagonal ~45°, 50 cm, cámara a la altura de la cabeza del robot (~10–14 cm sobre la mesa). Repetir una sesión corta a ~20 cm de altura para comparar la detección del libro.
- Guion por participante (~11 min):
  1. 90 s leyendo (calibración);
  2. 3 min leyendo;
  3. 30 s con el celular;
  4. 2 min leyendo;
  5. 30 s mirando a un lado / platicando;
  6. 1 min leyendo con el libro sostenido en las manos;
  7. 40 s ausente;
  8. 1 min leyendo;
  9. 30 s sin libro (libro cerrado y apartado);
  10. 1 min leyendo.
- Mínimo **3 personas distintas** (idealmente de distinta estatura) y algunas sesiones de lectura larga (≥ 10 min seguidos) para medir falsas alarmas.
- Etiquetado en vivo con teclado (`l` leyendo, `c` celular, `m` mirando fuera, `a` ausente, `s` sin libro, `x` descartar).
- Se guardan **solo rasgos y detecciones en CSV**. Guardar cuadros JPEG (`--save-frames`) solo con integrantes adultos del equipo que den su consentimiento y nunca con niños (RNF-06).

### 7.8 Evaluación
- **Separación entrenamiento/prueba por persona:** se ajustan umbrales y tiempos con unas personas y se mide con otras (o *leave-one-person-out*). Si se ajusta y se mide con los mismos datos, el resultado no vale.
- Métricas:
  - matriz de confusión por ventana (LEYENDO vs NO_LEYENDO, DUDA aparte);
  - latencia de detección por evento (RNF-03);
  - falsas alarmas por cada 10 min de lectura (RNF-04);
  - latencia de cómputo por cuadro en la placa (p50/p95).
- Script `scripts/evaluate.py` que produce una tabla en Markdown lista para pegar en el documento.

### 7.9 Tareas de visión, en orden

| ID | Tarea | Criterio de terminado |
|---|---|---|
| V1 | Verificar el detector de X-LINUX-AI en la NPU: modelo, etiquetas, formato de salida, latencia | Saber si detecta `book` y `cell phone` y en cuántos ms |
| V2 | Prueba rápida de libro a la altura del robot (fotos a 10–14 cm y ~20 cm, libro plano y sostenido) | Tabla: ¿se detecta? confianza por caso |
| V3 | `detector.py` con backends PC y `stai`, sobre cuadro completo + recorte de zona de trabajo | Corre en PC y en placa; dibuja cajas en modo depuración |
| V4 | `scripts/record_exp02.py`: rasgos + detecciones + etiquetas por teclado a CSV | Una sesión grabada y legible |
| V5 | Rasgos `book_frac`, `phone_frac`, `presence_frac` en `window.py` | Pruebas con el CSV de V4 |
| V6 | Máquina de estados de lectura (`states.py`) con motivos e histéresis | `replay_session.py` muestra la línea de tiempo de estados |
| V7 | Publicador MQTT y control (pausa/inicio/fin) | Mensajes visibles con `mosquitto_sub` |
| V8 | Fuente "JPEG por red" en `camera.py` | Cambiar `--src` sin tocar nada más |
| V9 | `scripts/evaluate.py` y medición contra RNF | Tabla de resultados para el documento |

### 7.10 Plan de esta noche (1 de noviembre)
1. Preparar `CLAUDE.md` en el repositorio.
2. **V1** (1 h): verificar el detector en la placa. Es la decisión que más cambia el plan.
3. **V2** (30 min): fotos con libro a la altura del robot.
4. **V3** (1–2 h): `detector.py`.
5. **V4** (1 h) y grabar una primera sesión propia.
6. Si sobra tiempo: **V5**.

### 7.11 Estado al 16 de noviembre
- **V1–V8 hechos** (detalle en `decisiones_vision.md`). Falta **V9** (evaluación final con P05–P06).
- **Cámara final funcionando de punta a punta en la placa:** imagen derecha, nitidez ~190–230 (meta ≥ 200), pose con 4–5/5 puntos de cara.
- **Primera corrida con la cámara final (`mascota_vivo`, 270 s):** sale de CALIBRANDO a los 92 s (umbral 3.1); ciclo 2.00 fps, **edad del cuadro p95 276 ms** (RNF-03 < 500 ms ✔), pose p95 55 ms, detector p95 621 ms, 0 reconexiones. No sirvió para evaluar los estados porque no se siguió un guion.
- **Bug corregido el 16 nov:** el detector nunca había funcionado en la placa (el OpenCV de la placa no trae `cv2.dnn` y el hilo moría en silencio). Ya detecta celular y libro en la placa.
- **Pendiente:** prueba en vivo con guion; grabar una sesión de ajuste con la cámara del robot; P05–P06 y V9.

---

## 8. Requisitos funcionales (reducidos)
Prioridad MoSCoW: M = obligatorio, S = debería, C = deseable.

| ID | Requisito | Prioridad |
|---|---|---|
| RF-01 | Detectar la presencia del niño frente al escritorio | M |
| RF-02 | Detectar el uso de un celular durante la sesión | M |
| RF-03 | Detectar si hay un libro frente al niño | M |
| RF-04 | Clasificar el estado como LEYENDO, DUDA o NO_LEYENDO | M |
| RF-05 | Calibrar una línea base personal al inicio de la sesión, mientras el niño lee | M |
| RF-06 | Mantener la energía/felicidad de la mascota: sube leyendo, baja sin leer | M |
| RF-07 | Mostrar el estado emocional con los ojos LED | M |
| RF-08 | Reaccionar de forma escalonada (gesto → sonido → frase pregrabada) | M |
| RF-09 | Iniciar y terminar la sesión con un botón | M |
| RF-10 | Registrar minutos efectivos de lectura por sesión | S |
| RF-11 | Mostrar las estadísticas en una página web local | S |
| RF-12 | Gesticular con la cabeza (servo) | S |
| RF-13 | Ciclos de lectura y descanso tipo Pomodoro | C |
| RF-14 | Comandos por voz | C (trabajo futuro) |

## 9. Requisitos no funcionales

| ID | Requisito | Criterio medible |
|---|---|---|
| RNF-01 | Tiempo de detección | < 10 s para ausencia y celular; < 20 s (entrando a DUDA) para mirada fuera y sin libro |
| RNF-02 | Precisión | < 1 falsa alarma cada 10 min de lectura real, medida con personas no usadas para ajustar |
| RNF-03 | Latencia de cómputo | Pose + detector + lógica < 500 ms por cuadro en la MP257 (p95) |
| RNF-04 | Privacidad | Todo local; video y audio nunca se almacenan ni salen de la red local |
| RNF-05 | Privacidad de la página | Solo estadísticas, nunca imágenes |
| RNF-06 | Seguridad física | Sin piezas pequeñas desmontables, bordes filosos ni partes calientes |
| RNF-07 | Tamaño | Cabe en 15 × 15 × 15 cm |
| RNF-08 | Usabilidad | Un niño de 6 años inicia una sesión sin ayuda (botón) |
| RNF-09 | Autonomía | Solo si se usa batería: ≥ 1 h |

---

## 10. Cronograma (3 semanas)
- **Semana 1 (2–8 nov), datos y piezas sueltas:**
  - visión: V1–V5, experimento 02 con ≥ 3 personas;
  - cámara: ESP32-CAM transmitiendo, o plan B el **miércoles 4**;
  - cuerpo: ojos, servo y bocina respondiendo a MQTT;
  - mecánica: diseño de la carcasa y reserva de impresora.
- **Semana 2 (9–15 nov), integración de punta a punta:**
  - visión: V6–V8;
  - MP257 #2: energía de la mascota, reacciones, estadísticas y página web;
  - carcasa impresa;
  - **meta del viernes 13:** demo completa funcionando, aunque sea fea.
- **Semana 3 (16–22 nov), pruebas y defensa:**
  - V9: medición contra los RNF con sesiones nuevas;
  - ajustes, video de respaldo de la demo, documento y presentación.

**Reparto sugerido:** visión y detector · datos y evaluación · firmware del robot · integración (MQTT, energía, estadísticas, web) · mecánica y documento (el documento se llena desde la semana 1).

## 11. Riesgos principales
1. **El libro no se detecta desde la altura del robot** (libro plano y escorzado). Mitigación: probar esta noche (V2); subir o inclinar la cámara, atril.
2. **No hay detector COCO listo para la NPU.** Mitigación: ST Model Zoo o detector en CPU a ≤ 1 fps.
3. **ESP32-CAM inestable** (brownout, calor, compatibilidad del OV5640). Mitigación: plan B con webcam. *16 nov:* stream estable 5 min; pero la cámara se reinició sola una vez (causa no vista) y la ESP32 sube de 41 a 53 °C en 5 min. Vigilar en corridas largas.
8. **La MP257 #1 se cambia de red si la cámara se cae** (salta a la red de la casa y no regresa). Mitigación: **hecha el 16 nov**, IZZI deshabilitada; la mp1 queda solo en `mascota-cam` con IP fija 192.168.4.200. *22 nov:* ya no aplica; la mp1 es el AP y la red no depende de la cámara.
9. **Huecos de 1–4.5 s en el stream** (con cualquier canal y topología, sin reconexión). **Medido el 22 nov:** la captura está lista (`fb_get` ≤ 1 ms); el envío TCP de la cámara se bloquea (retransmisión por pérdida en el Wi-Fi, probablemente). **Limitación conocida:** la visión ya no cuenta cuadros repetidos y vuelve a publicar el estado cada 3 s durante un hueco.
4. **Pocos datos o de pocas personas:** los umbrales no generalizan. Mitigación: ≥ 3 personas y evaluación por persona.
5. **El servo mueve la cámara:** falsas alarmas durante gestos. Mitigación: pausa de visión (7.5).
6. **Contraluz o poca luz:** empeora pose y detección. Mitigación: indicar en el manual dónde colocar la mascota.
7. **Impresoras saturadas** al final del semestre: reservar ya.

## 12. Registro de decisiones

| Decisión | Resultado |
|---|---|
| Alcance (1 nov) | **Solo detectar si el niño está leyendo**; la mascota se alimenta de minutos de lectura |
| Estados (1 nov) | CALIBRANDO, LEYENDO, DUDA, NO_LEYENDO (con motivo) |
| Libro y celular (1 nov) | Detector de objetos en la NPU; cuadro completo + recorte de zona de trabajo (no de muñecas, que no se ven) |
| Plan B de cámara (1 nov) | Webcam USB en la MP257 #1 si la ESP32-CAM no funciona el 4 de noviembre |
| Ruedas (1 nov) | Propuesta: quitarlas. **Por confirmar con el equipo** |
| Voz y LLM (1 nov) | Fuera de alcance; trabajo futuro. Inicio de sesión con botón |
| Procesamiento | En la casa, con 2 × STM32MP257F-DK |
| Visión | YOLOv8n-pose en la NPU + línea base personal con Mahalanobis. Ver `decisiones_vision.md` |
| Posición de la cámara (18 oct) | Diagonal ~45°, 40–80 cm. Altura exacta: definir con V2 |
| Protocolo | MQTT para estados y comandos; UDP/WebSocket para video |
| Red | ~~Router de viaje propio; MP257 por Ethernet~~ → ~~15–16 nov: SoftAP `mascota-cam` de la ESP32-CAM~~ → **22 nov: AP `mascota-red` en la MP257 #1** (hostapd, canal 1, DHCP fijo: cámara .10, cuerpo .11, mp1 .1) |
| Nube | No |
| Cámara final (15 nov) | ESP32-CAM + OV5640, antena de 2.4 GHz por IPEX; desde el 22 nov en **modo estación** de `mascota-red` (antes SoftAP `mascota-cam`), MJPEG VGA, calidad 12, tope 5 fps; la visión toma 2 fps. Plan B (webcam) descartado |
| Detector (16 nov) | YOLO COCO en **CPU** (ONNX) en un hilo aparte, alternando cuadro completo y zona de trabajo: p50 361 ms, p95 621 ms; la pose (NPU) nunca lo espera |
| Orientación de la cámara (16 nov) | El giro de 180° venía del montaje físico; firmware con `vflip 0 / hmirror 1` y cámara reacomodada → imagen derecha |
| Cuerpo con pantallas (16 nov) | El ESP32 cuerpo usa **2 OLED SH1106** en lugar de ojos WS2812, servo MG90S y MAX98357A + bocina |
| Energía de la mascota (16 nov) | La calcula el **ESP32 cuerpo** (`estados.cpp`) con el estado que publica la visión; ya no la MP257 #2 |
| Broker MQTT (16 nov) | **Mosquitto en la MP257 #1**, listener 1883 en 0.0.0.0, anónimo (red cerrada). Desde el 22 nov en **192.168.50.1** (antes 192.168.4.200 en `mascota-cam`) |
| Puntos negros del OV5640 (16 nov) | No se corrigen: una prueba A/B con controles mostró que no afectan a pose, rasgos ni detector |
| Cuerpo final (29 nov) | **3 pantallas SH1106**: 2 ojos en el mismo bus (21/22) y con la misma dirección, que muestran lo mismo (por eso las expresiones son simétricas), y la panza en Wire1 (18/19). Además, VL53L0X (21/22), TB6612FNG (STBY 4, PWMA 25, AIN1 26, AIN2 27, PWMB 32, BIN1 33, BIN2 23) y servo en el 17, fijo en `SERVO_ANGULO`. ESP32 WROOM (por confirmar) |
| Control de sesión (29 nov) | **Sin botón.** Voz en la mp1 → `mascota/voz` → el cuerpo traduce a `mascota/vision/control`. Respaldo: `mosquitto_pub` desde la laptop. Sustituye al botón de RF-09 y RNF-08 |
| Estados del cuerpo (29 nov) | SIN_SESION, CALIBRANDO, LEYENDO, DUDA, NO_LEYENDO, PAUSA (30 s con cuenta regresiva), SIN_VISION (> 6 s sin mensajes), RESUMEN (10 s) y JUEGO. La energía sube en LEYENDO, baja en NO_LEYENDO **sin gracia** y se pausa en los demás estados. Lógica pura en `logica.cpp`, probada con g++ |
| Motores (29 nov) | Solo se mueven en JUEGO: se entra desde SIN_SESION con la mano a < 10 cm durante 3 s; avanza al 35 % con la mano a 10–30 cm y se para a < 8 cm o si falla la lectura; máximo 2 min. En sesión, STBY en LOW |
| Micrófono de voz (29 nov) | **INMP441 en el CN5 de la mp1**: VDD 1, GND 6, SCK 12 (PD2, SAI4_SCK_A), WS 35 (PD0, SAI4_FS_A), SD 38 (PD1, SAI4_SD_A), L/R 39 a GND (canal izquierdo). Overlay `microfono.dtbo` (tarjeta `MicExterno`) y vosk 0.3.45 con `vosk-model-small-es-0.42` en `/home/root/voz/`. Funciona (8/8 palabras), pero el overlay **queda sin aplicar** hasta resolver el arranque lento del AP (hostapd en COUNTRY_UPDATE) |
| País del AP y overlay del micro (30 nov) | **`iw reg set MX` antes de hostapd** (drop-in `hostapd.service.d/pais.conf`), dejando `country_code=MX` en `mascota.conf`. hostapd solo espera en COUNTRY_UPDATE si el país del kernel difiere del suyo; al arrancar es "00" y el aviso de brcmfmac llegó a tardar ~4 min. Con el país puesto antes, el AP queda ENABLED a los 14–15.5 s. **Overlay del micrófono aplicado.** 5/5 reinicios OK: todo listo a los 24–26 s y la voz publica en `mascota/voz` en cada uno |

## 13. Decisiones abiertas
- Guion de la prueba en vivo de 4 min (pasos y tiempos) para validar los estados con la cámara final.
- Altura e inclinación final de la cámara (depende de V2).
- Modelo de detección exacto (depende de V1).
- Ruedas sí o no; batería o cable USB para la demo.
- Tiempos finales de la máquina de estados (dependen del experimento 02).
- Fecha exacta de entrega y demo.
- Nombre definitivo.

## 14. Hardware fuera del diseño actual
XIAO ESP32-S3 Sense, PCA9685 y servos de patas, pantalla ST7796, PAM8403, MCXN947, STM32F411, Arduino Nano y Raspberry Pi 4. Motores N20, puente H y sensores de borde, si se confirma quitar las ruedas. INMP441, si no se usa la voz.
