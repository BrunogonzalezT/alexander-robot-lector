# Decisiones del módulo de visión

**11 oct 2026**
- Procesador de visión: **STM32MP257** (NPU + Linux + X-LINUX-AI).
- Algoritmo: **Propuesta B**:
  - línea base personal calibrada en los primeros 60–90 s de cada sesión;
  - distancia de Mahalanobis sobre rasgos de ventanas de 10 s;
  - reglas duras (ausencia, celular);
  - máquina de estados con estado DUDA (la mascota pregunta en vez de regañar).
- Muestreo: 2 fps.
- Modelo de pose: YOLOv8n-pose de ST, 256×256, INT8 cuantizado por tensor (`yolov8n_256_quant_pt_uf_pose_coco-st`). ST reporta ~18 ms en la NPU de la MP257.
  - Verificado: entrada uint8 RGB.
  - Verificado: salida (1, 56, 1344) en float, con coordenadas normalizadas 0–1.
- Código base v0.1 (`vision_mascota`) con tres backends: `tflite` (PC, el mismo modelo que la placa), `ultralytics` (PC) y `stai` (placa).
- Experimento 01: grabar con la cámara de perfil (90°) y en diagonal (~45°), siguiendo el guion de actividades del README, y comparar la tabla de separación de rasgos.
- Hallazgo: con la persona de frente, el ángulo oreja→nariz no sirve para medir la inclinación de la cabeza; ahí se usa `nose_drop`.

**18 oct 2026: pose funcionando en la placa**
- Placa: **STM32MP257F-DK** con OpenSTLinux Scarthgap (v26.02.18, kernel 6.6). Se conservó la SD del proyecto anterior.
- Red: Wi-Fi solo en 2.4 GHz, configurado con wpa_supplicant + systemd-networkd. Acceso por SSH.
- X-LINUX-AI v6.2.0. Paquetes instalados:
  - `packagegroup-x-linux-ai-npu`
  - `python3-libstai-mpu`
  - `pose-estimation-models-yolov8n`
  - `stai-mpu-pose-estimation-python-ovx-npu`
  - Nota: `packagegroup-x-linux-ai-demo` no existe en v6.2; el paquete completo se llama `packagegroup-x-linux-ai-demo-npu`.
- Modelo en la placa: `/usr/local/x-linux-ai/pose-estimation/models/yolov8n_pose/yolov8n_256_quant_pt_uf_pose_coco-st.nb` (NBG en la NPU).
- Webcam USB de desarrollo en `/dev/video7` (MJPG a 640×480, 30 fps). Se abre con V4L2.
  - OpenCV con GStreamer falla con rutas `/dev/videoN`.
  - Forzar `CAP_PROP_BUFFERSIZE=1` atoraba la cámara (`select() timeout`).
- **Resultado medido:** 2 fps estables (120 cuadros en 60 s); 28.4 ms por cuadro en promedio y 33.7 ms en el p95, de punta a punta (incluye preprocesamiento y decodificación en Python).

**18 oct 2026: cambio de hardware del robot y especificación de la cámara**
- La cámara final es una **OV5640 en una ESP32-CAM** (ya no la XIAO ESP32-S3 Sense). Va montada sobre un servo MG90S que la inclina.
- La ESP32-CAM envía **JPEG a 640×480 (VGA) y 2–5 fps** por Wi-Fi/UDP a la MP257 #1.
  - La webcam USB queda solo para desarrollo.
  - Tarea pendiente: agregar en `camera.py` una fuente "JPEG por red", para cambiar `--src` sin tocar el resto del código.
- **Campo de visión recomendado:** ~80–100° horizontal (en módulos OV5640, la lente "120° diagonal").
  - Cálculo: para cubrir 70–90 cm de ancho (cabeza, hombros, manos y zona de trabajo) a 40–50 cm de distancia hacen falta 70–97°.
  - La lente de ~66° solo alcanza a más de 70 cm.
  - No usar ojo de pez de 160°: la cabeza queda en 15–20 px dentro del modelo de 256 px y la distorsión afecta a la pose.
- **Píxeles a 60 cm de distancia** (cálculo, por validar con la cámara real):

  | Campo horizontal | Cabeza en el modelo de 256 px | Celular en VGA (640 px) |
  |---|---|---|
  | 66° | 49 px | 57 px |
  | 90° | 32 px | 37 px |
  | 110° | 22 px | 26 px |

- **Celular:** detector de objetos sobre un **recorte de la imagen VGA alrededor de las muñecas**, no sobre la imagen completa reducida, donde el celular quedaría en 10–15 px.
- **Más características de la cámara:**
  - enfoque fijo, sin autoenfoque;
  - con filtro IR;
  - módulo OV5640 de 24 pines compatible con ESP32-CAM;
  - JPEG por hardware del sensor.
- **Consecuencia para el experimento 01:** la posición relevante es la del robot sobre la mesa, **frente al niño o en diagonal, a la altura de la mesa y a 40–80 cm**. La prueba de perfil queda como comparación.

**18 oct 2026: resultados del experimento 01 y semana 2**
- Se grabó **frente** (648 s) y **diagonal ~45° a ~50 cm, altura de mesa** (406 s) en la MP257 (`data/exp01_20261018_*_{frente,diagonal}_stai.csv`). No se grabó perfil: ya no es una posición posible para el robot.
- **Decisión: cámara en diagonal (~45°).** Rasgos más confiables ahí (AUC frente a escribir/leer):
  - `head_pitch_deg` se puede calcular en el 91 % de los cuadros (de frente, solo en el 46 %);
  - pensando: `head_pitch_deg` 0.99 y `nose_drop` 0.98 (de frente, 0.88);
  - mirando a un lado: `nose_drop` 0.97, `head_height` 0.96 y `eye_balance` 0.91;
  - la línea base es más homogénea: escribir y leer se parecen más (AUC de `head_pitch` 0.67, contra 0.93 de frente).
- **Muñecas casi invisibles** con la cámara a la altura de la mesa (0.4 % de los cuadros escribiendo en diagonal y 13 % de frente). Los rasgos `wrist_*` no sirven para la línea base; las separaciones altas que reporta `analyze_exp01.py` vienen de muy pocos cuadros.
- **El celular no se distingue con pose** en ninguna de las dos posiciones. RF-02 depende del detector de objetos sobre un recorte: pasa de *opcional* a **obligatorio en la semana 3**.
- **"Cabeza sobre los brazos" se parece a "escribir"** desde la altura de la mesa: la mascota no lo detecta en 30 s. SOMNOLIENTO queda como regla de duración (cabeza baja y quieta ≥ 60 s), sin validar todavía con datos.
- **Semana 2 implementada** (`window.py`, `baseline.py`, `states.py`, `pipeline.py`, `scripts/replay_session.py`):
  - ventanas de 10 s con salto de 2 s; el vector de cada ventana es la mediana por rasgo;
  - 8 rasgos candidatos: `head_pitch_deg`, `nose_drop`, `head_height`, `nose_ear_dx`, `eye_balance`, `n_face_pts`, `nose_conf` (nuevo) y `motion_head`; la calibración descarta los que aparecen en menos del 60 % de los cuadros;
  - μ y Σ se estiman con los cuadros de 90 s, con recorte robusto del 10 %, contracción a la diagonal del 0.2 y piso de varianza por rasgo;
  - umbral = 1.3 × p99 de las distancias de las ventanas de calibración (mínimo 1.5);
  - estados: AUSENTE (presencia < 0.3, sale con > 0.7), celular, PENSANDO < 15 s, DUDA de 15 a 35 s, DISTRAÍDO ≥ 35 s o con d > 2·umbral sostenido 6 s; histéresis de salida a 0.8·umbral.
- **Resultado del replay en diagonal:** 0 falsas alarmas (solo 1.7 min de concentrado después de calibrar, insuficiente para validar RNF-04); pensando → DUDA a los 22 s; mirando a un lado → DUDA a los 18 s; ausente a los 11 s; celular y cabeza abajo no se detectan. De frente: umbral 9.4 y 1 falsa alarma en 4.7 min.
- **Pendiente para el equipo:** RNF-03 (< 10 s) choca con la tolerancia de PENSANDO (15 s). Propuesta: < 10 s para celular y ausencia, y < 20 s (con DUDA) para la mirada.

**1 nov 2026: ESP32-CAM transmitiendo (V8)**
- Firmware `firmware_sentidos/camara_stream/`: **MJPEG por HTTP** en `http://camara-mascota.local:81/stream` (VGA, calidad 12, tope 10 fps, `CAMERA_GRAB_LATEST`), más `/capture` y `/status`; mDNS y **OTA** por Wi-Fi.
  - Se eligió HTTP/MJPEG en vez de UDP: no hay que fragmentar los JPEG y en la MP257 basta con un lector de HTTP.
- **El módulo que traía la placa es un OV2640 (PID 0x26), no un OV5640.** El OV5640 de ~100° llega el 2 nov; el firmware detecta el sensor solo y no hay que cambiar código.
- **Medido desde la laptop** (hotspot 2.4 GHz, RSSI −65 a −70 dBm, 60 s): **9.1 fps a 640×480, 0 cortes**, ~9 KB por cuadro, intervalo p50 99 ms y p95 153 ms (un hueco aislado de 2.7 s), chip a 50 °C.
- `camera.py` acepta `--src http://...`. Tiene su propio lector MJPEG (urllib + `cv2.imdecode`) porque el OpenCV de la placa podría no traer FFmpeg. Solo decodifica el cuadro que se pide (la cámara manda 10 fps y la visión usa 2). Reconecta solo si se corta el stream.
  - Prueba en la laptop: antigüedad media del cuadro de 57 ms; pose con tflite a 2 fps sobre el stream, de punta a punta.
- **La base ESP32-CAM-MB**: al abrir el puerto serie o después de grabar por USB, la placa se queda en modo de grabación; hay que desconectar y reconectar el USB. No afecta al robot: ahí la placa va sin base MB, se alimenta a 5 V y se actualiza por OTA.
- Pendiente: probar desde la `mp1` (necesita estar en la misma red; con el router de viaje) y repetir la medición con el OV5640.

**1 nov 2026: detector de libro y celular (V3, parte de la PC)**
- ST solo publica en `tflite` los YOLO de detección de personas (`coco-person`). Los de COCO-80 están en **ONNX INT8 (YOLO26, 256 y 320)**: se usa `yolo26_320_qdq_int8_od_coco_80.onnx` con onnxruntime en la PC. Las etiquetas del propio modelo confirman `cell phone`=67 y `book`=73.
- Salida `[1, 84, 2100]`: cajas (cx, cy, w, h) **normalizadas 0–1** + 80 puntajes, sin NMS (el NMS se hace en `detector.py`).
- Se corre sobre el cuadro completo y sobre la zona de trabajo (desde los hombros hacia abajo; sin pose, la franja inferior central). Tiempo en la laptop: 41 ms p50 con ambas vistas.
- Pendiente: V2 con libro real; V1 (qué trae X-LINUX-AI) y el backend `stai`.

**7 nov 2026: red de desarrollo sin internet (V8.1)**
- **Decisión: red de desarrollo = SoftAP de la ESP32-CAM + Ethernet laptop↔placa; red de la demo = por decidir (SoftAP o router de viaje).** Motivo: la ESP32-CAM no alcanza el Wi-Fi del módem y la red cámara↔placa no necesita internet.
  - Firmware `camara_stream`: si `secrets.h` define `AP_SSID`, crea `mascota-cam` (WPA2, canal 6, 192.168.4.1, máx. 4 clientes). `/status` reporta modo, IP, clientes y RSSI de cada cliente. Sin cambios en resolución, calidad, fps ni `CAMERA_GRAB_LATEST`. Con AP, el OTA solo se puede hacer desde un cliente del AP (la placa).
  - Cable: laptop `enp108s0` perfil NM `cable-mp1` 192.168.1.2/24 sin gateway; placa `end0` 192.168.1.1/24 (ya venía en `01-default-static.network`, no se tocó). `ssh mp1c`, ping 0.5 ms.
  - Placa: bloque `mascota-cam` con `priority=10` agregado a `wpa_supplicant-wlan0.conf` (respaldo `.bak`); la red del módem se queda como respaldo.
- **Mediciones pendientes:** la ESP32-CAM de reemplazo no responde por serie (0 bytes del ROM al presionar RST; esptool "No serial data received"). Falta medir voltajes 5V/3V3 o probar otro módulo.
- **El OV5640 no se puede conectar directo a la MP257F-DK:** el módulo de la ESP32-CAM es DVP paralelo (FPC de 24 pines) y la DK solo trae conector de cámara MIPI CSI-2. Haría falta adaptador, cableado de ~12 señales y cambiar el device tree; no vale la pena para la entrega. **Mientras tanto la visión se desarrolla en la laptop (webcam integrada, backend tflite + detector ONNX)** y en la placa con webcam USB.

**7 nov 2026: visión completa en vivo (`scripts/mascota_vivo.py`)**
- Une pose + detector (celular/libro) + `AttentionPipeline` y muestra/imprime el estado. Funciona en la laptop (tflite + ONNX) y en la placa (stai en NPU + ONNX en CPU, webcam USB `/dev/video7`).
- **El detector ONNX en CPU de la placa es lento:** ~250–300 ms por vista solo, ~480 ms con la pose corriendo (p95 680 ms). En serie bajaba el ciclo a ~1.2 fps (693 ms p50 con dos vistas).
- **Decisión: detector en un hilo aparte**, sobre el cuadro más reciente, alternando cuadro completo y zona de trabajo. La pose se mantiene en 2 fps (37 ms p50, 67 ms p95 en la NPU); el resultado del celular se renueva ~cada 1 s, suficiente para la regla de 10 s.
- Pendiente: compilar el YOLO26 a NBG para la NPU (V1) si la CPU saturada afecta a otras tareas.

**8 nov 2026: V2, prueba del libro a la altura del robot (webcam USB externa en la laptop, YOLO26 INT8 320, cuadro completo + zona)**
- **Intento 1 (inválido):** imagen desenfocada (nitidez = varianza del Laplaciano, p50 **3**) y cámara apuntando hacia arriba (la mesa no entraba en el cuadro). `book` nunca pasó de 0.05; el libro borroso salía como `cell phone` (hasta 0.42). No sirve para decidir.
- **Diagnóstico código / modelo / cuantización:**
  - Código correcto: `names[73]='book'` en los metadatos del modelo; salida `[84, N]` = 4 de caja + 80 clases; `person` en la fila 4 da 0.94.
  - Cuantización descartada: el YOLO26n **flotante** (ultralytics 8.4.208, `imgsz=320`) da lo mismo que el INT8 de ST. En COCO val2017 #632 (librero nítido): `book` 0.12 vs 0.12; en flotante a 640, 0.22. ST no publica el YOLO26 COCO-80 en flotante (solo `coco-person`).
  - **`book` es una clase débil en YOLO26n incluso con imágenes limpias.**
- **Intento 2 (válido):** enfocada (nitidez p50 313 a 12 cm y 345 a 20 cm; mínimo 219). `data/v2_libro_b.csv`. Umbral 0.25 / 0.10:

| Caso | Altura | Filas | Conf. mediana | Detectado ≥ 0.25 | Detectado ≥ 0.10 | Caja mediana px |
|---|---|---|---|---|---|---|
| celular_mano | 12 cm | 18 | 0.79 | 100 % | 100 % | 151×172 |
| celular_mesa | 12 cm | 17 | 0.00 | 0 % | 0 % | 50×65 |
| libro_inclinado | 12 cm | 14 | 0.12 | 0 % | 64 % | 315×279 |
| libro_plano | 12 cm | 10 | 0.00 | 0 % | 0 % | — |
| libro_sostenido | 12 cm | 17 | 0.16 | 35 % | 65 % | 443×378 |
| vacio | 12 cm | 22 | 0.00 | 0 % (falsos) | 0 % (falsos) | — |
| celular_mano* | 20 cm | 6 | 0.66 | 100 % | 100 % | — |
| celular_mesa* | 20 cm | 6 | 0.00 | 0 % | 0 % | — |
| libro_inclinado | 20 cm | 6 | 0.14 | 0 % | 100 % | 200×183 |
| libro_plano | 20 cm | 8 | 0.00 | 0 % | 0 % | — |
| libro_sostenido | 20 cm | 13 | 0.12 | 8 % | 54 % | 410×383 |
| vacio | 20 cm | 8 | 0.00 | 0 % (falsos) | 0 % (falsos) | — |

  \* En el CSV las 12 filas de 20 cm dicen `celular_mesa`, pero en los cuadros 6–11 el celular está **en la mano** (verificado a ojo; conf. 0.27–0.66). El CSV crudo no se modificó.
  - Flotante vs INT8 (12 cm): `book` en libro_inclinado 0.17 vs 0.12 (mediana); libro_sostenido 0.03 vs 0.12; celular en la mano 0.86 vs 0.81. Sin diferencia sistemática.
  - **El libro plano y el celular sobre la mesa no entran en el cuadro ni a 12 ni a 20 cm:** en ambas alturas la cámara apuntaba horizontal (la cabeza tocando el borde superior, la mesa como una franja en el borde inferior). Subir la cámara sin inclinarla no cambió nada: **el problema es la inclinación, no la altura**. Falta probar con la cámara inclinada hacia abajo (~15–25°) para que la mesa ocupe el tercio inferior.
- **Conclusiones (por decidir con el equipo):** el celular en la mano se detecta bien a ambas alturas (100 % ≥ 0.25) → la regla dura de celular es viable. `book` con umbral 0.25 no funciona; a 0.10 detecta el libro sostenido/inclinado en 54–100 % de los cuadros sin falsos en `vacio` (30 filas). El libro plano y el celular en la mesa no son detectables con la cámara horizontal.
- **Intento 3: cámara inclinada ~20° hacia abajo, 12 cm** (`data/v2_libro_incl.csv`, umbral 0.25):

| Caso | Filas | Conf. mediana | Detectado ≥ 0.25 | Nota |
|---|---|---|---|---|
| libro_plano | 9 | 0.34 | 78 % | ahora sí entra en el cuadro |
| libro_inclinado | 9 | 0.16 | 44 % | |
| libro_sostenido | 8 | 0.00 | 0 % | el libro sube y se sale por arriba |
| celular_mesa | 12 | 0.00 | 0 % | visible (~200×50 px), pero no se reconoce como `cell phone` (máx. 0.12) |
| celular_mano | 12 | 0.12 | 8 % | peor que horizontal (100 %) |
| vacio | 14 | 0.00 | 0 % falsos | |

  - **Con ~20° la cabeza queda fuera del cuadro:** el borde superior corta a la altura de la barbilla; la pose ve a la persona en el 100 % de los cuadros pero con **0 puntos de la cara** (`head_pitch_deg` válido en 0 %). Sin cabeza no hay rasgos para la línea base: **esta inclinación no sirve**.
  - Conclusión: con esta webcam a ~50 cm **no caben la cabeza y la mesa a la vez**. El libro plano sí es detectable cuando se ve (0.34), pero ganar la mesa cuesta la cabeza.
- **Decisión (8 nov, Bruno): opción 1, priorizar la cabeza.** Cámara horizontal (≤ 5°), cabeza completa con margen arriba; `book` solo como evidencia a favor (sostenido/inclinado), sin regla dura de `sin_libro`; la regla dura del celular se mantiene. Exp02 se graba así: 12 cm, ~50 cm, diagonal 45°. Alternativa descartada por ahora: alejar la cámara / lente de 80–100° (se puede reevaluar con el OV5640).
- **Nitidez de esta webcam:** enfocada 219–604 en escena de escritorio (145 cuadros); desenfocada ≈ 3. Se usa ≥ 200 como "nítido" en `test_libro.py`.

**8 nov 2026: herramientas del experimento 02 (V4)**
- `scripts/record_exp02.py`: 2 fps, guion de §7.7 en pantalla (instrucción, cuenta regresiva, aviso "Ahora sigue" 5 s antes), etiqueta del guion corregible con `l c m a s x` (dura hasta el siguiente paso; `g` regresa al guion; ESPACIO pausa = `x`), `--libre`, `--prueba-min`. CSV: 8 rasgos de cabeza + presencia + mejor `book`/`cell phone` (conf. y caja **normalizada 0–1**, vista) + tiempos + 17 puntos clave normalizados; se saltan cuadros repetidos. JSON aparte: id `P\d\d`, estatura, cámara (altura, distancia, ángulo, dispositivo), backends, git hash, `fin_por`. Sin imágenes salvo `--save-frames` (aviso en pantalla).
- `scripts/replay_frames.py`: carpeta de cuadros como cámara (PC o placa) con el mismo `Procesador`; hereda los parámetros del JSON de la sesión. **La comparación PC vs NPU válida es replay contra replay** (ambos sobre los mismos JPEG).
- `--src auto`: elige la webcam USB externa por sysfs (no hace falta `v4l2-ctl`).
- **Diferencia conocida con el sistema en vivo:** la grabación corre las dos vistas del detector en cada cuadro con conf ≥ 0.05; `mascota_vivo.py` las alterna en un hilo. Al ajustar `book_frac`/`phone_frac` (V5) hay que simular la alternancia.

**8 nov 2026: pruebas de `record_exp02` (estado del experimento 02)**
- Encuadre elegido: cámara horizontal, 12 cm, ~50 cm, diagonal 45°, webcam USB `/dev/video1` 640×480, pose tflite + detector onnx.
- 2 pruebas de 2 min (`20261108_P01_prueba`, `_prueba_2`) y 1 de teclas (`_prueba_teclas`), todas en `data/exp02/` (solo pruebas, **no entran a `split.json`**). Resultado: CSV de 85 columnas legible, **2.00 filas/s**, 0 cuadros repetidos, cómputo p50 ~53 ms / p95 ~81 ms, 10/10 pasos, etiquetas cambian < 0.4 s después de cada cambio de paso. Teclas `m` y ESPACIO (pausa → `x`, cuenta del paso congelada) verificadas.
- Cara presente en 95–100 % de los pasos de lectura. `head_height` vacío en 30–43 % de cuadros (hombros tapados por la mesa/libro).
- Reacción humana: ~2.5–5 s de retraso al cambiar de paso (ausente → regreso). **Propuesta:** descartar los primeros 3 s de cada paso al analizar (no al grabar). Pendiente confirmar.
- Celular en la mano débil en el paso `celular` (máx. 0.12 / 0.34, contra 100 % en V2); pasos de 6 s, revisar en la sesión real.
- `--prueba-min 1` deja pasos de 6 s: demasiado rápido para seguirlo; para pruebas usar ≥ 2 min.
- **Falta:** sesión real P01 (guion 700 s con `--save-frames`), sesiones de los demás participantes, `split.json` (paso 3) y V5.

**9 nov 2026: sesiones reales del experimento 02 (P01 y P02)**
- `20261109_P01_guion` (708.8 s, 1417 filas) y `20261109_P02_guion` (699.4 s, 1400 filas): las dos `fin_por: guion`, 10/10 pasos, 2.00 filas/s, 0 cuadros repetidos, 0 fallos al guardar, cómputo p50 56–60 ms / p95 111–115 ms, git `b23d2a5` limpio, webcam `/dev/video0` (la misma USB 1-2). **Las dos con `--save-frames`.** P01 tiene 18 filas `x` (pausa en el paso `celular`). `altura_persona_cm` = 169 en las dos: P02 medido; P01 sin medir, un poco más alto que P02 (169 queda como estimación; nota en su JSON).
- `20261108_P01_guion` es un intento cortado con Ctrl+C a los 113 s (1 de 10 pasos). **No entra al split.**
- **Hallazgo 1: libro sostenido = "cell phone".** En `libro_en_manos` el detector ve `cell phone` en el 41 % (P01) y el 47 % (P02) de los cuadros, con confianza de hasta 0.66 y 0.73, y la caja es el libro. La regla dura del celular, tal como está, daría falsos positivos. Celular real (P01, 24 cuadros): área de caja p50 0.058 (p90 0.069). Libro tomado por celular: p10 0.08–0.09, p50 0.11–0.23. **Para V5:** filtrar por área (< ~0.08) y/o por solape con `book`; hay pocos datos de celular real.
- **Hallazgo 2: el celular real casi no se detecta.** P01 31 % de cuadros > 0.1 (máx. 0.79); P02 **0 %**, porque el teléfono queda en el borde inferior, cortado. Con la cámara horizontal, el celular en el regazo queda fuera del cuadro; la señal útil ahí es la cabeza (pitch P02: 18° con celular contra 32–38° leyendo).
- **Hallazgo 3: "ausente" no siempre está vacío.** P01 sale del cuadro de forma intermitente (45 % presente); P02 se queda **de pie al fondo** (25 % presente, 10 s de reacción). La pose detecta personas lejanas, así que la presencia necesita un tamaño o distancia mínimos.
- **Hallazgo 4: segunda persona en cuadro.** En `mirando_fuera` de P02 aparece otra persona en el 82 % de los cuadros (con la que platica). En los cuadros revisados los rasgos salen de P02, pero falta asegurar que siempre se elija a la persona más cercana o más grande.
- **Hallazgo 5: la línea base difiere mucho entre personas.** El pitch al leer es ~0–9° en P01 y ~32–38° en P02, y `nose_ear_dx` es 0.6–1.6 contra 0.15–0.2 (P02 más de frente). Esto confirma la calibración por persona. P02 tiene `head_pitch_deg` vacío en el 35–50 % de los cuadros de lectura (el cabello tapa las orejas) contra 0–7 % en P01: **riesgo para niños con cabello largo.**
- El libro plano casi no se ve: en P02 `book` 0 % en calibración y `lectura_1`.
- **Replay de P01 en la PC (tflite + onnx), 9 nov:** `data/exp02/20261109_P01_guion_frames_replay_tflite.csv`, con 1417/1417 cuadros en 33 s. Comparado con el CSV en vivo, **la única diferencia es la recompresión JPEG (calidad 95)**, así que esto marca el "piso de ruido" del sistema:
  - Presencia igual en el 99.2 % de los cuadros.
  - `head_pitch_deg`: diferencia mediana ~1° y p95 ~7° (13–18° en `celular`, `mirando_fuera` y `ausente`); correlación 0.91. Hay 30 cuadros con pitch vacío en una sola de las dos corridas.
  - `nose_ear_dx` es el rasgo menos estable: correlación 0.79, p95 1.0–1.25 en `lectura_4` y `sin_libro` (cabeza más de perfil).
  - Estables: `eye_balance`, `nose_conf` y `motion_head` (correlación ≥ 0.98).
  - `book` da la misma decisión (≥ 0.25) en el 92 % de los cuadros; `phone` en el 98.5 %.
  - **Consecuencias:** (1) al comparar PC contra NPU, cualquier diferencia de este tamaño o menor no se le puede atribuir a la NPU; (2) en V5 hay que usar estadísticos robustos por ventana (mediana o fracción), no cuadros sueltos; (3) hay que vigilar `nose_ear_dx` al elegir rasgos.

**9 nov 2026 (tarde): replay de P01 en la `mp1` (NPU) — PC contra NPU**
- La `mp1` se volvió a quedar en el prompt de U-Boot al encender (basura por la serie corta la cuenta regresiva); se arrancó con `boot` por `/dev/ttyACM0`. Conexión por cable (`ssh mp1c`).
- Código de la placa sincronizado con la laptop (faltaban `replay_frames.py`, `record_exp02.py`, `test_libro.py`, `exp02.py`; `camera.py` y los backends de pose estaban atrasados). Cuadros copiados, procesados y **borrados de la placa** (RNF de privacidad); solo quedó el CSV.
- `20261109_P01_guion_frames_replay_stai.csv`: 1417/1417 cuadros en 60 s, pose stai **p50 23.7 ms / p95 25.3 ms** (sin detector).
- **Replay PC (tflite) contra replay NPU (stai), mismos JPEG:** presencia igual en el 99.1 %. `head_pitch_deg` mediana 0.58° / p95 8.0° (corr. 0.89); `nose_drop` 0.010 / 0.146; `nose_ear_dx` 0.041 / 1.05 (corr. 0.75); `eye_balance`, `nose_conf`, `motion_head` corr. ≥ 0.98. Medianas de pitch por paso casi iguales (máx. 1.9°, en `sin_libro`).
- **Es del mismo tamaño que el piso de ruido del JPEG** (vivo contra replay: pitch 0.81° / 7.5°; `nose_drop` 0.012 / 0.144; `nose_ear_dx` 0.035 / 1.0). **Decisión: la NPU es equivalente a la PC**; los umbrales que se ajusten con datos de la PC valen en la placa. En ventanas de 5 s (mediana) la diferencia de pitch baja a 0.49° / p95 5.7°.
- **Hallazgo: cuantización de los puntos clave.** Las coordenadas de la pose (yolov8n 256 INT8) caen en una rejilla de **~4.3 px** en la imagen de 480 px. Por eso `head_pitch_deg` y `nose_drop` valen **exactamente 0 en el ~25 %** de los cuadros de P01 (nariz y oreja en el mismo escalón) y el pitch salta en valores fijos (±4.6°, 8.1°, 9.2°…). Esto explica buena parte del p95 de ~7–8°: no es la NPU ni el JPEG, es la resolución del modelo. **Para V5:** usar estadísticos por ventana (media/mediana de varios cuadros promedia los escalones) y no umbrales finos de pitch en un cuadro; una cara más grande en el cuadro (cámara más cerca) reduce el error relativo.

**9 nov 2026 (noche): V5 — fracciones por ventana (`window.py`)**
- Reglas por cuadro en un solo lugar (`WindowParams`, `present_hit`, `phone_hit`, `book_hit`; adaptadores `hits_from_dets` en vivo y `exp02.hits_from_row` para los CSV). Evaluación: `scripts/eval_v5.py <csv...>` (ventanas de 10 s cada 2 s; descarta las que tocan los primeros 10 s del paso o cuadros `x`). 85 pruebas pasan (7 nuevas en `tests/test_window.py`).
- **Presencia = persona + ≥ 1 punto de la cara.** En `ausente` la persona que se ve está de espaldas o al fondo: 0 puntos de cara y `det_score` ~0.5. Ventanas AUSENTE en `ausente`: P01 18 % → **93 %**, P02 80 %; 0 % en todos los pasos de lectura. El tamaño mínimo (cabeza-hombros ≥ 0.3 del alto) solo llegó a 27 % en P01: descartado.
- **Celular = conf ≥ 0.25 y caja < 8 % del cuadro.** Ventanas con celular en `libro_en_manos`: 50–58 % → **0 %** en P01 y P02. Sin solape con `book`: un niño que esconde el celular detrás del libro abierto quedaría filtrado. `StateParams.phone_enter` 0.3 → **0.15** (3 de 20 cuadros): 0 ventanas falsas en lecturas. Recall bajo: P01 `celular` 33 % de ventanas (solo 6 ventanas válidas por la pausa), P02 0 % (celular fuera de cuadro). `mascota_vivo.py`: `--phone-conf 0.25 --phone-max-area 0.08`.
- **Libro = conf ≥ 0.10, solo evidencia.** `book_frac` en lectura: P01 0.38–0.60, P02 **0.00** en calibración y `lectura_1`, 0.14–0.86 en el resto; en `celular`/`mirando_fuera`/`sin_libro` ≤ 0.03. **Decisión:** no usar `book_frac` bajo para marcar la calibración como dudosa (§7.4 del contexto lo proponía): rechazaría la calibración de P02. Queda como evidencia a favor de "leyendo".
- **Ojo:** estos umbrales se fijaron con P01 y P02; si alguno queda en el conjunto de prueba del split, hay que reportarlo como sesgo o validar con P03–P04.
- Pendiente: simular la alternancia de vistas de `mascota_vivo` (en vivo el resultado del detector se repite hasta 3 s en varios cuadros).

**11 nov 2026: sesiones P03 y P04 (revisión de calidad, sin correr `eval_v5`)**
- `20261111_P03_guion` (164 cm) y `_P04_guion` (172 cm): 10/10 pasos, `fin_por: guion`, 2.00 filas/s, 0 fallos de cámara, sin `--save-frames`. `git.dirty: true` (cambios de V5 sin commit en b23d2a5).
- **Pausas al inicio de `calibracion`:** P03 84 filas `x` (desde t_paso 2 s), P04 153 (desde 0.6 s). El reloj del guion se detuvo; quedan los 90 s de `l` completos. `eval_v5` ya salta las ventanas con `x`. **Ojo:** el código que calibre por persona también debe saltarlas.
- **La cámara quedó del otro lado:** en P01–P02 la nariz cae a la izquierda de la oreja (> 98 % de cuadros); en P03–P04 a la derecha (~93 %). No hay espejo en el código y es la misma webcam. Los rasgos usan `facing` y la calibración es por persona, así que **no se regraba**: el split cubre ambos lados. Sí cambia el signo de `eye_balance`. El encuadre también cambió: nariz en y ≈ 0.30 (P01–P02: 0.47–0.66).
- **Celular visible (objetivo cumplido):** cuadros con celular (conf ≥ 0.25 y área < 0.08) en el paso `celular`: P03 78 %, P04 53 % (P01 14 %, P02 0 %). Los falsos por libro se van con el filtro de área: P04 `libro_en_manos` 80 % → 0 %.
- Ausente: presencia cruda 15–16 %; segunda persona en cuadro ≤ 3.4 % (P02 tenía 82 % en `mirando_fuera`).
- P04 `libro_en_manos`: `head_pitch_deg` válido solo en 17.5 % (cara de frente a la cámara, |dx| < 0.15); queda `nose_drop`.

**12 nov 2026: split, reajuste de V5, V6 (máquina de lectura) y V7 (MQTT)**

*Split (decisión de Bruno).* Ajuste = `20261109_P01`, `20261109_P02`, `20261111_P03`, `20261111_P04` (`_guion`). Prueba = P05 y P06, **pendientes de grabar con la cámara del robot**. `data/exp02/split.json` + candado en `split.py`: los scripts (`eval_v5`, `replay_exp02`, `replay_mqtt`) y `evaluacion.replay()` rechazan lo que no sea de ajuste; la prueba solo se abre con `--abrir-prueba`, con el código en commit, sin umbrales por línea de comandos, y queda registro en `aperturas_prueba.log`.

*V5 reajustado con P01–P04.*
- **Celular = conf ≥ 0.25 y área entre 2 % y 8 % del cuadro** (antes solo < 8 %). En P03 un celular quieto sobre la mesa (área ~1 %) daba 22 ventanas falsas; el celular en la mano mide 3–6 %. `phone_enter` 0.15 → **0.20** (4 de 20 cuadros), salida en 0.10. Resultado: 0 ventanas falsas en las 4 sesiones; celular detectado en P03 y P04 (100 % de ventanas), P01 a medias y P02 no (en ambas quedó fuera de cuadro).
- **Una caja de "cell phone" de área ≥ 8 % cuenta como libro** (`book_like_phone`): es el libro sostenido.

*V6: `states.py` reescrito* (`ReadingStateMachine`): CALIBRANDO / LEYENDO / DUDA / NO_LEYENDO con motivo `ausente`, `celular`, `mirando_fuera`, `sin_libro`. Prioridad: ausente > celular > mirando_fuera > sin_libro. Desaparecen PENSANDO (ahora es LEYENDO con tolerancia) y SOMNOLIENTO (no está en el contrato).
- **Cambios respecto a §4, ajustados con P01–P04:** tolerancia de mirar fuera **10 s** (§4: 15) y NO_LEYENDO a los **30 s** (§4: 35); ausente con presencia < **0.5** de la ventana (antes 0.3), sale con 0.7; celular con 4 de 20 cuadros (§4: "≥ 5 s").
- **Libro visible tolera la cabeza "rara"** (`book_ok` 0.2): si `book_frac` ≥ 0.2, la anomalía no escala y su reloj se congela. Sin esta regla, leer con el libro en las manos da falsas alarmas (8 en vez de 3–4).
- **`sin_libro` queda apagado** (decisión del 8 nov: el libro plano no se ve con la cámara horizontal). Consecuencia: **el RNF-01 de "sin libro" no se puede cumplir** con este encuadre; cuando se detecta es porque cambia la postura (22–26 s, con otro motivo).
- **Pausa** (`pipeline.pausar/reanudar`, §7.5): se ignoran los cuadros, la ventana empieza vacía al reanudar (mínimo 4 s para decidir) y los relojes no cuentan la pausa. Las filas `x` del exp02 se reproducen como pausas. La calibración exige 90 s activos y ≥ 10 ventanas completas.

*Resultado de V6 en el conjunto de AJUSTE* (`scripts/replay_exp02.py`; no es la medición final, esa es con P05–P06):

| Evento | RNF-01 | P01 | P02 | P03 | P04 | Cumplen |
|---|---|---|---|---|---|---|
| celular | < 10 s | 28.0 | no | ya en falsa alarma | 8.5 | 1 de 4 |
| mirando_fuera | < 20 s | 20.5 | 22.5 | ya en falsa alarma | 20.5 | 0 de 4 |
| ausente | < 10 s | 10.5 | 14.5 | 10.0 | 10.5 | 0 de 4 |
| sin_libro | < 20 s | 24.5 | 26.5 | 24.0 | 22.5 | 0 de 4 |

- **Falsas alarmas: 4 en 28.7 min de lectura = 1.4 cada 10 min** (RNF-02: < 1). P01 1 (arrastrada: tarda en volver a LEYENDO después de `mirando_fuera`), P02 0, **P03 3** (14.9 % de su lectura en DUDA/NO_LEYENDO; umbral d = 3.79), P04 0.
- **Lectura honesta:** hoy no se cumple ni RNF-01 ni RNF-02, por poco en `mirando_fuera` y `ausente` (0.5 s) y por P03 en falsas alarmas. La ausencia tiene un piso de ~8–10 s por diseño (ventana de 10 s + salto de 2 s + lo que tarda la persona en salir). Con `absent_enter` 0.7 bajaría a 8–8.5 s sin ausencias falsas en ajuste, pero es frágil (3 s sin cara ya es "ausente"): **sin decidir**.
- **Riesgos para P05–P06 (cámara del robot, lente ~100°):** las áreas del celular (2–8 % del cuadro) dependen de la lente; con el OV5640 el celular puede caer bajo 2 %. Hay que grabar al menos una sesión de AJUSTE con la cámara final antes de abrir la prueba, o normalizar el área por el tamaño de la cabeza.
- **Estabilidad (tras el probador):** el nivel de `mirando_fuera` nunca baja mientras dure la anomalía (NO_LEYENDO ya no regresa a DUDA); salir pide **2 ventanas buenas seguidas** (`n_exit`); el libro visible tiene histéresis (entra con 0.2, sale con 0.1). Los números de ajuste casi no cambiaron (P02 `mirando_fuera` 20.5 → 22.5 s).
- Pendiente: el replay usa la mejor caja por cuadro y el vivo todas, y el vivo alterna vistas; si la persona no está durante la calibración se queda en CALIBRANDO sin avisar; el candado mira nombre y carpeta, no contenido.

*V7: `mqtt.py`* (paho-mqtt 2.x). `mascota/vision/estado`: un JSON por ventana (cada 2 s) con exactamente los campos de §7.6. `mascota/vision/control`: `inicio` (sesión y calibración nuevas; se ignora si ya hay sesión activa), `fin` (deja de publicar), `pausa`, `reanuda` (+1 s; repetido no pospone; una pausa sin `reanuda` termina sola a los 30 s). El id de sesión lleva segundos (`AAAAMMDD_HHMMSS`; §7.6 mostraba `AAAAMMDD_HHMM`: **avisar a quien programa la mascota**). Comandos inválidos o retenidos se ignoran. `mascota_vivo.py --mqtt HOST[:PUERTO] [--esperar-inicio]`; `scripts/replay_mqtt.py <csv>` publica una sesión grabada como si fuera en vivo (sirve para desarrollar la mascota sin cámara). **Probado con `mosquitto_sub`/`mosquitto_pub`** contra un broker local: 316–348 mensajes válidos por sesión y los 4 comandos. Sin testamento (LWT): la mascota debe tratar > 6 s sin mensajes como "visión caída". El detector en vivo ahora corre con conf 0.05, igual que en la grabación.

*Revisión con agentes (auditor y probador).* El auditor encontró y se corrigió: la métrica de falsas alarmas no contaba episodios arrastrados; la latencia daba crédito a una falsa alarma previa (P03 salía con 0 s); la tabla redondeaba 20.5 a 20; una segunda `pausa` durante la espera de `reanuda` se perdía; el vivo filtraba libros con conf < 0.2 aunque el umbral es 0.10; `--abrir-prueba` aceptaba cambiar umbrales. El probador (33 mutaciones, secuencias adversas, MQTT de punta a punta) encontró y se corrigió: el estado parpadeaba DUDA ↔ LEYENDO con el libro rondando el umbral; NO_LEYENDO bajaba a DUDA; un `inicio` repetido desfasaba `replay_mqtt`; el candado se saltaba con una copia en otra carpeta o un enlace simbólico. Quedan 111 pruebas.

**15 nov 2026: ESP32-CAM (OV5640) en configuración final y diagnóstico de "CALIBRANDO eterno"**
- **Firmware `camara_stream` final:** SoftAP `mascota-cam` (canal 6, 192.168.4.1), antena de PCB (no se mueve la resistencia de 0 Ω). `WiFi.setSleep(false)` + `setTxPower(19.5 dBm)` en `radio_al_maximo()`, llamada **después** de `softAP()`/conexión (antes el driver puede ignorarlo). Tope de stream **10 → 5 fps** (la visión usa 2); VGA, calidad 12 y `GRAB_LATEST` sin cambio.
- **El servidor de stream atiende un solo cliente:** el httpd de ESP-IDF tiene un hilo por servidor y `h_stream` no regresa mientras el cliente siga conectado; un 2.º cliente de `:81/stream` queda aceptado pero con 0 cuadros. `/status` y `/capture` (puerto 80) sí responden. No explica los 0.41 fps de la laptop del 14 nov (era el único cliente; `/status` marcaba fps 0 al inicio): eso fue la señal de −82 dBm. **Nunca correr dos lectores del stream a la vez.**
- `measure_stream.py` ya no usa `statistics` (no existe en la placa) e imprime el RSSI de `/status`. `mascota_vivo.py` imprime al salir fps del ciclo, cuadros nuevos, reconexiones y edad del cuadro (llegada del JPEG → pose lista; no incluye captura ni Wi-Fi), y un **latido cada 10 s** (presencia, puntos de cara, progreso de calibración).
- **Primera corrida en la mp1 (150 s, cámara real):** `mp1` asociada a `mascota-cam`, RSSI visto por la cámara −57 dBm. Ciclo **2.00 fps**, 300 cuadros nuevos, 0 reconexiones; pose p95 48 ms (NPU), detector p95 613 ms (CPU, en hilo aparte). Transporte OK. **Pero nunca salió de CALIBRANDO.**
- **Condición para salir de CALIBRANDO** (`pipeline._calibrate`, las tres a la vez): ≥ 90 s activos **y** ≥ `calib·fps·0.5` = 90 cuadros con persona y ≥ 1 punto de la cara (`present_hit`, kpt ≥ 0.4) **y** ≥ 10 ventanas con `span ≥ 8 s` y presencia ≥ 0.7. En `--headless` solo se imprime al cambiar `(estado, motivo)`, por eso se veía una sola línea.
- **Causa (3 capturas de `/capture`, borradas de placa y laptop):**
  1. **Imagen girada 180°** (lámpara del techo abajo). Con la imagen tal cual la pose no detecta persona en 0/3 → 0 cuadros de calibración → CALIBRANDO para siempre. Corregido en firmware por PID: OV5640 `vflip 0, hmirror 1`; OV2640/OV3660 como estaban. El espejo horizontal no se pudo confirmar (no había texto en escena): verificar con una captura sosteniendo una hoja con letras.
  2. **Calidad de imagen mala aun girada:** nitidez (var. Laplaciano) **47–51** (meta ≥ 200; webcam enfocada 250–600), brillo 76–79/255, tinte morado y **niebla morada sobre la mitad derecha** (huella/película en la lente o algo pegado a ella). Girada, la pose solo detecta persona en 1 de 3 (score 0.44, 4/5 puntos de cara).
  3. Encuadre: cabeza y torso completos (cabeza ~100 px de ancho), pero la cámara mira hacia arriba y la lámpara entra en cuadro (contraluz).
- **Pendiente:** limpiar la lente y quitar película, inclinar la cámara ~10–15° hacia abajo, regrabar firmware, repetir `/capture` (nitidez ≥ 200, pose con 5/5) y la corrida de 4 min con guion. Si la nitidez sigue < 100 con la lente limpia: revisar si el módulo es OV5640 **autofocus** (el driver no carga el firmware de AF y la lente queda en posición por defecto). Falta también la medición de 5 min con `measure_stream.py`.

**16 nov 2026: `/capture` tras limpiar la lente y grabar `vflip 0 / hmirror 1`** (1 captura, borrada de placa y laptop)
- **Sigue girada 180° exactos** (mesa arriba, cabeza abajo). Texto de la playera: girando la foto 180° se lee bien; con solo un volteo vertical sale al revés → no hay error de espejo aparte, solo falta girar 180°. Como `vflip 1/hmirror 0` (15 nov) también salía girada 180°, o el firmware nuevo no quedó grabado, o el driver del OV5640 no aplica los volteos como se espera. `/status` no dice qué versión ni qué volteos corren: no se pudo distinguir.
- **Nitidez 171** (meta ≥ 200; antes 47–51): centro 264, mitades 140 / 208. Brillo 100/255, color neutro (B 104, G 96, R 105; ya sin tinte morado), 8.4 % saturado (pared/ventana blanca).
- **Pose (NPU, conf 0.25):** tal cual (de cabeza) 1 persona, score 0.77, **5/5** cara; enderezada 1 persona, score 0.84, 4/5 (ojos y nariz 0.90–0.98, una oreja 0.20 por la cabeza girada). Detectar de cabeza no basta: pitch y `nose_drop` saldrían invertidos.
- **Repetida con la cámara reacomodada y hoja en mano** (borrada): **sigue girada 180° exactos**, sin espejo extra (el texto de la playera se lee bien al girar 180°). Nitidez 173 (mitades 229 / 118, centro 203), brillo 99/255, 11.6 % saturado. Pose **tal cual: score 0.33, 0/5 cara** → así no calibraría; **enderezada: score 0.81, 4/5** (nariz y ojos 0.90–0.98, una oreja 0.35). Hay que enderezar la imagen (firmware o `cv2.rotate` en la mp1).
- **Tras reacomodar físicamente la cámara (mismo firmware `vflip 0 / hmirror 1`): imagen derecha y sin espejo** (texto de la playera se lee normal). La causa del giro era el montaje, no el driver. Nitidez **232** (≥ 200 ✔; mitades 198 / 269, centro 178), brillo 109/255, 6.1 % saturado. Pose: score 0.87, **4/5** cara (nariz y ojos 0.90–0.98, una oreja 0.37 por el ángulo). Encuadre bueno: cara al centro, libro y manos en cuadro. Capturas borradas.
- **Puntos negros:** guiones oscuros de 2–4 px en **columnas fijas** (x ≈ 205 y ≈ 238, más ≈ 607 y ≈ 635 en otras capturas) y **cada 16 filas** (y ≡ 7 mód 16), igual en 4 capturas con escenas distintas; 55–220 píxeles por cuadro (< 0.1 %). El paso de 16 coincide con las filas de bloques del JPEG (MCU 16×16 en YUV420) → defecto fijo del sensor o del codificador JPEG del OV5640, no ruido de Wi-Fi. No afecta a la pose. Prueba pendiente (firmware): activar `set_bpc`/`set_wpc` (corrección de píxeles muertos) y, si sigue, bajar `xclk` de 20 a 10–16 MHz o `jpeg_quality` 12 → 10.

**16 nov 2026: ¿los puntos negros afectan a la visión? → No (prueba A/B con controles)**
- `scripts/test_puntos.py`: 40 capturas (cada 2 s, solo en memoria, nunca a disco), Bruno leyendo, volteando y con celular. Cada cuadro se analiza tal cual y en 3 variantes: **sin_puntos** (fila del punto interpolada con la de arriba y la de abajo; ~317 px por cuadro), y dos **controles invisibles**: **brillo+1** y **recomprimir JPEG 95**. Los controles miden cuánto se mueve el modelo INT8 ante *cualquier* cambio mínimo.
- **Resultado: quitar los puntos cambia lo mismo que un cambio invisible.** Persona: 0 cuadros distintos en las tres. Puntos clave movidos > 0.5 px: 238/428 contra 230 y 245 (controles). Pitch por cuadro p50/p95 1.3/7.9° contra 1.3/10.9°. En ventanas de 10 s: `nose_drop` 0.01/0.07 contra 0.02/0.14 y 0.01/0.06. Celular que cruza 0.25: 7 cuadros contra 5 y 4 (de 40; dentro del ruido). **Los puntos no se quitan.**
- **Hallazgo colateral 1: el jitter del INT8 es grande.** Un cambio de 1 nivel de brillo mueve más de la mitad de los puntos clave (desplazamiento máx p50 ~18 px) y el pitch hasta 11° en un cuadro. Coincide con la rejilla de ~4.3 px (9 nov). Por eso V5 usa estadísticos por ventana.
- **Hallazgo colateral 2: los puntos inflan la nitidez ~20 %** (var. Laplaciano 146 → 116 sin ellos). El 232 de la captura de hoy sería ~190 sin puntos. Para medir enfoque, usar la imagen reparada o excluir las filas y ≡ 7 (mód 16).
- **Bug real encontrado (corregido): en la placa el detector nunca funcionaba.** `detector.decode` usaba `cv2.dnn.NMSBoxesBatched` y el OpenCV 4.9 de la placa no trae `dnn`. El hilo del detector de `mascota_vivo` moría en silencio con el primer objeto ≥ 0.05 → **el celular jamás se habría detectado en la placa**. Ahora: NMS por clase con numpy (`pose.base.nms` + desplazamiento por clase), prueba que lo compara con `cv2.dnn` en la PC (112 pruebas OK), `try` en el hilo que imprime el error. También: el CSV de `mascota_vivo` buscaba `"cell phone"`/`"book"` pero `resumen` devuelve `"celular"`/`"libro"` → la columna celular siempre 0 (las decisiones no se afectaban: usan `hits_from_dets`). Con el arreglo, en la placa el celular salió ≥ 0.25 en 12/40 cuadros.

**16 nov 2026: `measure_stream` 5 min desde la `mp1` (SoftAP, cámara final, sin otros lectores)**
- **1493 cuadros en 300.2 s → 4.97 fps** (tope del firmware: 5). Intervalo p50 200 ms, p95 247 ms, máx 1588 ms. **Huecos > 2 s: 0**, reconexiones 0. 14.0 KB/cuadro (0.57 Mbit/s). RSSI de la `mp1` visto por la cámara −62 → −67 dBm. **Cumple el criterio** (≥ 5 fps al tope, sin huecos > 2 s).
- Temperatura de la ESP32 40.6 → 52.8 °C en 5 min de stream: vigilar en corridas largas.
- **Riesgo encontrado:** la cámara se reinició sola (uptime 39 s; causa no vista) y la `mp1` **saltó a IZZI-291E** (red 0 en `wpa_supplicant`, va antes que `mascota-cam`) y no regresó. Se volvió con `wpa_cli select_network 1` (no persiste). En el robot final la `mp1` debe conectarse solo a `mascota-cam` (quitar IZZI o darle prioridad menor): cambio de configuración pendiente de confirmar.

**16 nov 2026: primera corrida de `mascota_vivo` con la cámara final (270 s, `data/vivo_20261116_223127_stai.csv`)**
- Sale de CALIBRANDO a los **92 s** (d ~1.0–1.9, umbral 3.1). Ciclo **2.00 fps**, 536 cuadros nuevos de 540, **edad del cuadro p50 156 / p95 276 ms**, pose p50 28 / p95 55 ms (NPU), detector p50 361 / p95 621 ms (CPU, hilo aparte), 0 reconexiones. Cumple el criterio de transporte y latencia.
- Detector en la placa funcionando tras el arreglo: celular hasta 0.27, libro hasta 0.58.
- **No sirve para evaluar estados:** no se siguió un guion (Bruno hizo cosas libres). Solo hubo una detección (`celular` a los 256 s); la presencia marcó 1.00 todo el tiempo. Repetir con un guion que el propio script anuncie paso a paso.

## 16 nov 2026 (noche) — modo `--guion` y broker en la mp1
- `mascota_vivo.py --guion`: guion fijo de 380 s (leer 100 calib / leer 60 / mirar a un lado 50 / leer 40 / celular 30 / leer 30 / salir 30 / leer 40), en `src/mascota_vision/guion.py`. Anuncia cada paso y avisa 5 s antes del siguiente; columna `paso` en el CSV (vacía sin guion); termina sola; tabla por paso con la secuencia publicada, 1.ª transición (contra el estado vigente al empezar el paso) y segundos hasta el estado esperado; se guarda como `*_guion.txt`. Con `--esperar-inicio` el guion arranca al recibir `inicio`. `--calib` debe ser ≤ 100 s. 4 pruebas nuevas (115 pasan).
- Broker: Mosquitto en la mp1 (`board/mosquitto_mascota.conf`: listener 1883 0.0.0.0, anónimo, sin persistencia). Instalación pendiente de confirmar.

## 22 nov 2026 — la mp1 como punto de acceso (`mascota-red`)
- **Corrección: la ESP32-CAM usa el conector IPEX, no la antena de PCB.** La nota del 15 nov ("antena de PCB, no se mueve la resistencia de 0 Ω") estaba mal: el RSSI cambió con cada antena externa (GPS −82 → −57/−70; 2.4 GHz −41/−60 visto por la mp1), así que el IPEX es el que está en uso. Hoy lleva una antena de 2.4 GHz.
- **La antena de 2.4 GHz mejoró el RSSI, pero el canal 6 está lleno.** Línea base con el SoftAP de la cámara (canal 6): la mp1 ve −41/−60 dBm (antes −67/−70), y aun así `measure_stream` 5 min dio **4.34 fps y 4 huecos > 2 s** (máx. 4.5 s); el 16 nov habían salido 4.97 fps y 0 huecos. En el escaneo de la mp1 el canal 6 tiene **7 redes** (incluido el módem IZZI-291E a −76), el 9 tiene 5 (la más fuerte a −61) y el 1 tiene una sola (−81). Los huecos se deben a la interferencia, no a la señal.
- **El ESP32 del cuerpo traía otro programa** (CAN con MCP2515: `ERROR iniciando MCP2515` en bucle, a otra velocidad del serie). Se regrabó con `robot_lector`. Hay 4 placas iguales compradas juntas → **etiquetar las placas** (cuerpo, repuestos, otros proyectos).
- **Topología nueva:** la mp1 es el AP (`hostapd` 2.10, que ya venía instalado; brcmfmac soporta AP). SSID `mascota-red`, WPA2-CCMP, 802.11n, 192.168.50.1/24, servidor DHCP de systemd-networkd con fijas **cámara .10** (3c:8a:1f:c2:38:a0) y **cuerpo .11** (80:f3:da:53:f4:40). El broker queda en 192.168.50.1. Archivos y script de ida y vuelta en `vision_mascota/board/red_ap/` (`red_ap.sh instalar|activar|regresar|estado`); la clave está en `clave_red.secret` (no se sube). `40-wlan0-ap.network` usa `WLANInterfaceType=ap`: solo aplica con hostapd encendido; con wpa_supplicant vuelven a valer los `.network` de `mascota-cam`, sin borrar nada.
  - La cámara se pasó a modo estación **por OTA desde la mp1** (`espota.py`, puerto 3232), sin USB ni RST. Respaldo del SoftAP (`.bin` y `secrets.h`) en `firmware_sentidos/respaldo_red/` (no se sube). El `AP_PASS` del `secrets.h` de la cámara **sí** es la clave real (comprobada contra el PSK de la mp1); la nota del 19 nov estaba mal.
  - Lecciones: networkd no lee un `.network` nuevo sin `networkctl reload` (`daemon-reload` no basta); un `.network` con permisos 600 no lo puede leer networkd (corre como `systemd-network`); `hostapd -t` no valida la configuración (solo agrega marcas de tiempo); `iw dev wlan0 scan` se colgó con wpa_supplicant activo (usar `wpa_cli scan`); **brcmfmac en modo AP no reporta la señal por cliente** (`station dump` sin `signal:`, `hostapd_cli` con `signal=0`), así que el RSSI se toma de cada cliente (`/status` de la cámara, el serie del cuerpo).
  - El reloj de la mp1 está en 17 nov (no tiene NTP sin internet): las fechas de sus logs y respaldos no son confiables.
- **Medición antes/después (5 min cada una, `measure_stream` desde la mp1 + `prueba_cuerpo.sh 1`; detalle en `vision_mascota/board/red_ap/mediciones.md`):**

  | | Línea base (SoftAP cámara, canal 6) | (a) AP mp1, canal 1 | (b) AP mp1, canal 6 |
  |---|---|---|---|
  | fps (tope 5) | 4.34 | **4.51** | 4.42 |
  | p95 del intervalo | 386 ms | 318 ms | **253 ms** |
  | Huecos > 2 s (máx.) | 4 (4.47 s) | **2 (4.38 s)** | 3 (4.68 s) |
  | RSSI cámara ↔ mp1 | −56/−64 | −58/−52 | −57/−58 |
  | Cuerpo | 6/6, 0 cortes | 6/6, 0 cortes | 6/6, 0 cortes |

  **Decisión: la mp1 se queda como AP, en el canal 1.** No es peor que el SoftAP; el canal 1 tuvo la mitad de huecos. Los huecos de ~4.5 s salen igual con cualquier canal y topología, sin reconexión del stream → la causa probable es la cámara (captura o TCP), no el radio: **pendiente** diagnosticarlos con el serie de la cámara o con contadores en `/status`.
- **Para regresar al SoftAP, el orden importa:** (1) con el AP de la mp1 aún encendido, grabar por OTA el respaldo SoftAP en la cámara (`red_ap.sh camara-softap`); (2) `red_ap.sh regresar`; (3) grabar el cuerpo por USB con `respaldo_red/cuerpo_mascota-cam`. Al revés, la cámara queda buscando `mascota-red` y solo se recupera por USB con RST. `regresar` revisa `/status` y se niega si la cámara sigue en modo estación (`FORZAR=1` lo salta). Lista de arranque en `vision_mascota/board/ARRANQUE.md`; incluye `ssh mp1c "date -s @$(date +%s)"` antes de cada sesión, porque la mp1 no tiene NTP.
- **Corrección de un error (no cambia umbrales ni `states.py`): cuadros repetidos durante los huecos del stream.** En un hueco (~4.5 s), `LatestFrameCamera.read()` devuelve el mismo cuadro con el mismo `ts`, y `mascota_vivo` lo procesaba en cada ciclo (~9 veces): la ventana de 10 s lo contaba ~9 veces, cerca del 45 % de sus cuadros. Simulado: un solo cuadro con celular antes del hueco subía `phone_frac` de 0.08 a **0.45** (regla: 0.20 → NO_LEYENDO/celular falso); uno sin cara bajaba la presencia de 0.92 a **0.55** (regla: 0.5). El replay con el que se ajustaron los umbrales nunca tuvo cuadros repetidos, así que el vivo no se comportaba como lo medido.
  - (a) `vivo.SoloNuevos`: un cuadro con el mismo `ts` que el anterior no se procesa; los cuadros que no llegan quedan fuera del denominador de la ventana.
  - (b) `vivo.Republicador`: si pasan > 3 s sin ventana nueva, se vuelve a publicar el último estado (con el `ts` de envío). Antes, el silencio por MQTT podía llegar a ~6.5 s (2 s de salto + 4.5 s de hueco), más que los 6 s tras los que el cuerpo cuenta "sin sesión". Se olvida con `fin`/`inicio`.
  - Los comandos de control se leen antes del cuadro, para que se atiendan aunque el cuadro sea repetido. El resumen final imprime "repetidos sin procesar" y "estados repetidos por MQTT".
  - Probado: 5 pruebas nuevas (`tests/test_vivo.py`; **124 pasan**); en la PC con un stream falso que se calla 4.5 s, 9 repetidos sin procesar; en la mp1 con el broker real, el silencio máximo entre mensajes bajó a **3.5 s** (1 estado repetido). Copiado a la mp1 (md5 igual).
- **Huecos del stream: causa medida (22 nov, firmware de diagnóstico por OTA).** `/status` cuenta los `fb_get` NULL o > 1 s y los envíos (`httpd_resp_send_chunk`) > 1 s, con su `millis()`. `measure_stream` de 5 min desde la mp1: 4.56 fps, 25 huecos > 1 s (1.2–2.0 s; ninguno > 2 s esta vez), 0 reconexiones. **Cámara: `fb_get` máx. 1 ms, 0 NULL, 0 lentos; 25 envíos lentos (máx. 1.87 s).** Los 8 envíos lentos con hora guardada empiezan 0.0–0.2 s después de un hueco de la mp1. **No es la captura: el cuadro está listo y el envío TCP se bloquea.** Por eso no se probó xclk 16 MHz (el binario quedó compilado, sin usar).
  - Hipótesis (no probada): pérdida de un paquete en el Wi-Fi y retransmisión por tiempo (RTO) de lwIP. Con el búfer de envío de Arduino (~4 segmentos) no llegan 3 ACK duplicados para la retransmisión rápida, así que se espera el RTO (~1–1.5 s); dos pérdidas seguidas lo duplican (~4.5 s, los huecos largos de antes).
  - **Decisión: se queda como limitación conocida.** La corrección de cuadros repetidos (`SoloNuevos` + `Republicador`) ya protege a la visión y al cuerpo. El firmware de diagnóstico se queda en la cámara (solo agrega campos a `/status`). Si un día molesta: bajar el tamaño del cuadro (calidad JPEG) o recompilar lwIP con más búfer de envío (no se puede con el core de Arduino precompilado).
- **Arranque: `roottimeout=30 init_fatal_sh=1` en el `APPEND` de `extlinux.conf` (22 nov, aprobado por Bruno).** El initrd espera la SD hasta 30 s (antes 5 s) y, si no aparece, deja un shell en la consola en vez de quedarse mudo. 5 reinicios grabando la consola: los 5 OK (SD a 2.5–4.1 s, hostapd a ~14 s de Linux, clientes y MQTT solos).

- **2026-11-23 — split.json:** ajuste = P01–P05, prueba = P06–P07 (antes prueba = P05–P06). Las sesiones con la cámara del robot se nombran `--sesion robot`. `record_exp02.py --headless` ya permite guion (pasos anunciados en terminal).

**23 nov 2026 (noche): primeras sesiones con la cámara del robot (P03 y P04, `_robot`) — solo diagnóstico, umbrales sin cambio**
- Copiadas por `mp1c` (md5 iguales) y agregadas a `ajuste` (6 sesiones: 4 webcam + 2 robot). 10/10 pasos, 1.35 / 1.34 fps, cómputo p50 ~580 ms / p95 ~1.14 s (dos vistas del detector en serie, en CPU). P04: 2 huecos (4.2 y 2.7 s, en lectura). El último renglón de P04 está cortado (faltan puntos clave de 1 cuadro y 1 cuadro entero): compatible con apagar la placa sin `sync`. No afecta.
- **1.35 fps (simulado submuestreando las 4 sesiones webcam, 5 sorteos c/u, `motion_head` recalculado de forma aproximada):** P02–P04 casi igual (±1–3.5 s, ±1 falsa alarma). **P01 inestable:** umbral d 8.7 → 6.2–17.5 y en 2 de 5 sorteos se pierden `mirando_fuera` y `sin_libro`. No es lo que corre el robot (pose a 2 fps, detector alternado en un hilo).
- **Replay con los umbrales actuales:** celular 12.3 / 10.3 s; ausente 11.2 / 12.5 s; mirando_fuera no / no; sin_libro no / no. Falsas 3 + 1 = 2.8 cada 10 min (14.2 min). Cumplen RNF-01: 0 de 8.
- **`mirando_fuera` se pierde por `book_ok`:** con la cámara del robot el libro plano se ve (book_frac 0.2–1.0 mientras voltean) y la regla congela la anomalía. Contraprueba con `--book-ok 0`: 19.5 / 23.7 s, pero falsas 3 → 6 (P03) y 1 → 2 (P04). Quitarla sola no es la solución.
- **`book_frac` no separa por ventana:** con el libro ya fuera (t ≥ 13 s) es 0.00 con ambos umbrales, pero leyendo también llega a 0 (ventanas en 0: P03 16 % / P04 38 % con 0.10; 2 % / 18 % con 0.05). Rachas leyendo sin libro: P04 hasta 70 s (0.10) y 36 s (0.05). `--book-rule`: detecta 1 de 2 (28.5 s) y sube falsas a 4 y 5.
- **Celular más chico con el OV5640:** área p50 0.022 / 0.025 (webcam 0.03–0.06); 10 de 27 y 2 de 20 cajas caen bajo el piso de 2 %. Falso celular de área 0.051 en P03 (mismo lugar que el libro sobre la mesa, 6 cuadros).
- **Retraso humano:** el celular aparece a los 6.4 / 7.3 s; cara visible hasta 5.0 / 4.2 s en `ausente`; P03 quita el libro a los 11.8 s. Parte de la latencia y 2 de 4 falsas (arrastradas de P03 y P04) vienen de ahí o de salir tarde del estado.

**25 nov 2026: DEFINICIÓN DE LATENCIA Y FALSA ALARMA (fija antes de abrir la prueba P06–P07)**

Implementada en `src/mascota_vision/latencia.py`. Después de abrir la prueba no se cambia; si hubiera que cambiarla, se reportan los dos resultados.

- **Detección** = primera ventana publicada en DUDA o NO_LEYENDO (§4), con cualquier motivo; se reporta aparte si el motivo no es el esperado. Se busca hasta el anuncio del paso siguiente; si no llega, «no» (no cumple).
- **L_anuncio** = t(detección) − t(anuncio). *Anuncio* = primer cuadro del paso en el CSV (en cuanto el guion lo imprime; `t_paso` ≈ 0). Incluye lo que tarda la persona en obedecer.
- **L_obs** = t(detección) − t(inicio observable). *Inicio observable* = el momento en que una persona que mira ve que el evento ya empezó:

| Evento | El observador presiona Enter cuando… | Fin observable (siguiente paso de lectura): Enter cuando… |
|---|---|---|
| celular | el celular está en la mano y a la vista de la cámara | el celular ya no está en la mano |
| mirando_fuera | la cara dejó de apuntar al libro | la cara vuelve a apuntar al libro |
| ausente | la cabeza salió por completo del encuadre (o la persona ya está de pie y alejándose) | la persona está sentada con la cara en cuadro |
| sin_libro | el libro está cerrado y fuera del lugar de lectura | el libro está abierto frente a la persona |

- **Cómo se marca (prueba):** `mascota_vivo.py --guion exp02`; un **observador que no es el participante** presiona Enter en la terminal. Cuenta la **primera** marca dentro del paso. Queda en el JSON (`marcas`) y en la columna `marca`. *(Agregado el 25 nov, antes de abrir la prueba:)* `x` + Enter anula las marcas anteriores de ese paso (se adelantó), y una línea que empieza con `#` es nota, no marca. Protocolo para leer antes de cada sesión: `contexto_2/protocolo_observador.md`. El observador no ve los estados que publica el sistema mientras marca (el visor `--stream` apagado y sin mirar las líneas de estado). Su error esperado es < 1 s.
- **Reglas de borde:** (1) sin marca, o marca a más de 20 s del anuncio → cuenta el **anuncio** (lo más estricto). (2) Detectar hasta 2 s antes de la marca vale 0 s; antes de eso es «ya» (venía en alarma) y **no cumple**. (3) Un evento que el participante no hizo se descarta solo si se anota **antes** de ver los resultados, y se reporta. (4) Vale la primera sesión completa de cada participante; una interrumpida se aparta con su razón.
- **Sesiones sin marcas (hasta el 23 nov, solo AJUSTE):** el inicio se estima con reglas fijas sobre señales crudas (sin cara ≥ 3 s; primer celular ≥ 0.10; cabeza > 3 MAD durante ≥ 2 s; último libro ≥ 0.05). Usan los mismos sensores que el sistema, así que son **optimistas**: sirven para diagnosticar, no para reportar RNF-01. Nunca se usan en sesiones grabadas con la herramienta de marcas.
- **Falsa alarma (RNF-02):** episodio de DUDA/NO_LEYENDO que toca lectura fuera de la gracia de 12 s; las arrastradas cuentan. *FA_anuncio*: gracia desde el anuncio de volver a leer. *FA_obs*: gracia desde el fin observable, y lo previo no es lectura real. Se divide entre los minutos de lectura que quedan.
- **Cuál decide:** RNF-01 dice "detectar **que dejó de leer** en < 10/20 s" y RNF-02 "lectura **real**"; ambos se juzgan con **L_obs y FA_obs**, y **siempre se reportan al lado L_anuncio y FA_anuncio**. ~~Pendiente: que Bruno lo confirme~~ **Confirmado por Bruno el 26 nov 2026:** deciden L_obs y FA_obs, siempre reportadas al lado de L_anuncio y FA_anuncio. **Aprobadas el 26 nov** las reglas `x` (anula las marcas del paso) y `#` (nota) del observador.

**25 nov 2026: propuestas con P03 y P04 robot (solo replay; nada activo)**
- `src/mascota_vision/propuestas.py` (variantes), `scripts/propuestas_exp02.py` (reporte), `scripts/propuestas_p01_p05.sh FECHA` (copia por `mp1c`, valida, agrega a `ajuste` y vuelve a correr). La variante «actual» reproduce el sistema ventana por ventana en las 6 sesiones. `evaluacion.replay` ganó `fabrica`/`hits` opcionales; umbrales y `states.py` sin cambio.
- FA = por cada 10 min, por anuncio / observable (n por anuncio). RNF-01 por anuncio / observable.

| Variante | Robot P03+P04: RNF-01 | Robot: FA | Webcam: RNF-01 | Webcam: FA |
|---|---|---|---|---|
| actual | 0 / 4 de 8 | 2.8 / 1.5 (4) | 1 / 7 de 16 | 1.4 / 1.1 (4) |
| A0 sin `book_ok` (referencia) | 2 / 7 | 5.6 / 4.5 (8) | 3 / 8 | 4.2 / 4.0 (12) |
| A1 libro no tolera cabeza levantada > 2σ | 2 / 6 | 3.5 / 2.2 (5) | 1 / 7 | 1.7 / 1.5 (5) |
| A2 tope de 8 s al libro | 0 / 4 | 4.9 / 3.7 (7) | 1 / 6 | 3.1 / 2.9 (9) |
| A3 solo tolera libro levantado | 2 / 7 | 5.6 / 4.5 (8) | 2 / 7 | 2.4 / 2.2 (7) |
| B piso 1.5 / 1.2 / 1.0 % (iguales) | 0 / 4 | 2.8 / 1.5 (4) | 1 / 7 | 1.7 / 1.5 (5) |
| B piso 1.2 % y techo 4.5 % | 0 / 4 | 2.8 / 1.5 (4) | 0 / 6 | 1.7 / 1.5 (5) |
| C1 umbrales de salida (0.6 / 0.15) | 0 / 4 | 2.8 / 1.5 (4) | 1 / 7 | 1.4 / 1.1 (4) |
| C2 salida con 4 s limpios | 0 / 4 | 2.1 / 1.5 (3) | 1 / 7 | 1.4 / 1.1 (4) |
| C3 `n_exit` 1 | 0 / 4 | 2.1 / 0.7 (3) | 1 / 7 | 1.4 / 1.1 (4) |
| **C2 + C3** | 0 / 4 | **1.4 / 0.7 (2)** | 1 / 7 | 1.4 / 1.1 (4) |
| A1 + C2 + C3 | 1 / 6 | 2.8 / 2.2 (4) | 1 / 7 | 1.7 / 1.5 (5) |

- **Lectura honesta:** con 2 sesiones, 1 falsa alarma de diferencia es ruido, y las variantes se diseñaron mirando esas mismas sesiones. Deciden P01 y P05. Ninguna A baja falsas: recuperan `mirando_fuera` a costa de alarmas, porque P03 lee con d > umbral el 21 % del tiempo (el problema de fondo es la línea base, no `book_ok`). El piso de área no cambia nada en el robot (el celular ya llega a `phone_frac` 0.2) y en webcam agrega 1 falsa (P03, celular en la mesa): **no hay razón para bajarlo todavía**. Riesgos: C2 acorta el celular sostenido en P01 webcam (43 → 29 % del paso) y en P04 robot (67 → 60 %); C3 quita la protección contra parpadeo (en estas sesiones no subió el número de cambios de estado).

**25 nov 2026: `mascota_vivo --guion exp02` probado en la laptop (stream falso con los cuadros de P01, 700 s en tiempo real, hueco de 4.5 s)**
- 1392 filas, 1.99 fps, `fin_por: guion`, 10/10 pasos, 3 marcas guardadas, 0 reconexiones. Replay de su CSV contra lo publicado en vivo: 347 de 347 ventanas con el mismo estado y motivo (2 cierran un cuadro antes, por redondear `t` a ms); los hits coinciden en todas las filas (columna `dets`). Con Ctrl+C queda `interrumpida: true` y el archivo completo (`fsync`). El `--guion` de 380 s sigue igual.
- **Repetida el 25 nov, noche** (los archivos de la primera se perdieron al limpiarse el scratchpad): ciclo **1.99 fps** (1391 filas), **9 cuadros repetidos sin procesar** (= el hueco de 4.5 s del stream × 2 fps), 0 reconexiones, `fin_por: guion`. Replay del CSV contra lo publicado en vivo: **347/347 ventanas (100 %) con el mismo estado y motivo**; 2 ventanas cierran 0.58 s (un cuadro) antes en el replay porque el `t` del CSV va redondeado a ms y ese cuadro cae justo en el borde del salto de 2 s; 4 más difieren 0.05 s por el redondeo a 0.1 s del log en vivo. Laptop: pose p50 2 ms, detector p50 17 ms, edad del cuadro p95 194 ms.
- En `exp02` la terminal no imprime los estados durante la sesión (el observador marca ahí). **Falta la cámara real y la mp1:** solo ahí se sabe si llega a 2 fps con el detector a ~300 ms por vista.

**26 nov 2026: calendario y reglas fijas (Bruno)**
- Calendario: P01 y P05 robot se graban el jueves 26; **umbrales de visión congelados el sábado 28 a las 14:00** (commit con etiqueta `vision-congelada`); integración el sábado y el domingo; **P06 y P07 el lunes 30**.
- **Regla de decisión de las propuestas (fija antes de ver P01/P05 robot):** una variante se acepta si (1) las falsas alarmas observables del robot quedan ≤ 1.5 cada 10 min, (2) no empeora la webcam (ni falsas ni RNF-01), (3) no aumenta el parpadeo y (4) el % del paso celular en alarma no baja más de 10 puntos. Entre las que pasen gana la de más RNF-01 observable; si empatan, la más simple.
- **Nuevo requisito: detector de libro y celular en la NPU**, con plazo el viernes 27 a las 20:00. Validación contra la CPU sobre los mismos cuadros: se acepta si la decisión de celular (`phone_frac` ≥ 0.20) y la de libro (`book_frac` ≥ 0.2) coinciden en ≥ 95 % de las ventanas, sin ventanas falsas de celular en lectura. Solo se puede reajustar `phone_conf`/`book_conf`, nunca los umbrales de estados. Si no queda validado, se queda en la CPU y se anota por qué.

**26 nov 2026: detector en la NPU, primeras mediciones**
- `stai_mpu` no carga el ONNX del YOLO26 (`Could not load onnx model. Please consider installing stai-mpu-ort package first`), y con `stai-mpu-ort` correría en la CPU de todos modos. Para la NPU hace falta un `.nb` (plan A, `stedgeai`, no instalado en la laptop).
- Plan B: `ssd_mobilenet_v2_fpnlite_10_256_int8_per_tensor.nb` de X-LINUX-AI corre en `STAI_MPU_OVX_NPU_ENGINE`: 26 ms p50 / 31 ms p95 por inferencia, entrada [1,256,256,3] uint8 y salidas [1,6820,81] (fondo en la columna 0) + 2 × [1,6820,4] float16. Etiquetas: `cell phone` en la línea 69 y `book` en la 75 del archivo (0 = fondo), es decir, COCO-80 67 y 73 + 1.
- Prueba corta, 60 cuadros de P01 webcam (calibración), CPU contra NPU con 2 vistas: 252 contra 75 ms por cuadro. Libro: NPU − CPU mediana −0.154 (CPU 0.21, NPU 0.05), `bk_hit` coincide en 40 % de los cuadros y 0 % de las ventanas. Celular: 0 hits en los dos, pero el SSD da conf ~0.09 donde la CPU da 0. **El SSD no es intercambiable por el YOLO26 tal cual;** falta la corrida completa (P01 webcam + sesión `detector`).

**27 nov 2026: P05 robot y decisión de propuestas (regla fija del 26 nov). No se cambia ningún valor por defecto.**
- `20261126_P05_robot`, grabada con **`record_exp02`** (no con `mascota_vivo`): 10/10 pasos, `fin_por: guion`, 942 filas, 699 s, **1.345 fps** (como P03/P04), 158 cuadros repetidos sin procesar, sin marcas (L_obs estimado `~`, solo diagnóstico). Estatura 173 cm, cámara a 15 cm, **55 cm** y 45°. md5 igual en la laptop y la mp1. En `ajuste` vía `propuestas_p01_p05.sh 20261126 robot mp1c P05`. P01 robot no se graba (decisión de Bruno).
- Con P03 + P04 + P05 robot (`reporte_propuestas_20261127_2157.md`), **ninguna variante pasa las cuatro condiciones**:
  - C3 y C2+C3 bajan las falsas observables del robot a 1.01 cada 10 min, pero suben el parpadeo (4 → 5 episodios de menos de 4 s); C2+C3 además baja el celular de P01 webcam de 43 a 29 %.
  - C1 queda igual que la actual.
  - Las A y las B suben las falsas del robot (2.5–6.6) y empeoran la webcam.
- **"actual" tampoco cumple la condición (1):** FA_obs del robot = **1.515** (3 en 19.8 min: P03 dos veces `mirando_fuera` en lectura, P05 un `celular` a los 160 s de lectura_1). Interpretación: la regla decide si una variante **reemplaza** a la actual; como ninguna pasa, se queda la actual.
- **Riesgo para RNF-02 (< 1 cada 10 min):** con los datos de ajuste del robot, la actual da 1.52 y no cumpliría.
- **Celular de P05:** 0 % del paso en alarma con la actual. Con el piso de área en 1.2 % sube a 53 % y con 1.0 % a 60 %: el celular de P05 se veía más chico (cámara a 55 cm). Bajar el piso cuesta falsas alarmas: robot 1.5 → 2.5 y webcam 1.1 → 1.5, así que no pasa la regla.
- V9 (`scripts/evaluate.py`) con P03–P05 robot (ensayo): RNF-01 6/12 con L_obs (1/12 con L_anuncio); RNF-02 FA_obs 1.52 (FA_anuncio 3.27); detector en la CPU p50 ~550 ms / p95 ~1100 ms por cuadro (2 vistas en serie).

**27 nov 2026: `dashboard.service` en la mp1 (no se tocó)**
- `/etc/systemd/system/dashboard.service` y `/home/root/dashboard_v2.py`, con fecha del **12 jun 2026** (antes del proyecto; el reloj de la placa no es confiable) y dueño `root`. Es otro proyecto: un tablero GTK con detección de fatiga (Haar), mapa, música, Bluetooth y sensores por RPMsg (M33). Habilitado (`WantedBy=multi-user.target`, `Restart=on-failure`).
- Sin pantalla se cae al arrancar (`Gtk.StyleContext.add_provider_for_screen … TypeError: Argument 0 does not allow None`) y systemd lo relanza **3 veces por minuto**, a **3.6 s de CPU por intento**: ~11 s de CPU por minuto (~9 % de los 2 núcleos); la placa queda al 24 % sin visión. También cicla `weston-graphical-session`. Se detendrá (`systemctl stop`) antes de grabar P06–P07.

**27 nov 2026: plan B del detector (SSD MobileNet V2 de X-LINUX-AI en la NPU) RECHAZADO con la regla fija**
- `scripts/validar_npu.sh` con `ssd_mobilenet_v2_fpnlite_10_256_int8_per_tensor.nb`, 1417 cuadros de P01 webcam, 2 vistas, misma zona de trabajo que da la pose en la NPU. Motor `STAI_MPU_OVX_NPU_ENGINE`, inferencia 26.2 ms p50 / 26.5 p95; por cuadro (2 vistas) NPU 79 / 170 ms contra CPU 280 / 972 ms.
- Ventanas (350): **celular coincide 98.3 %, libro 66.6 %** (pide ≥ 95 % en los dos) → **no se acepta**. Sin ventanas falsas de celular en lectura.
- Por cuadro: `ph_hit` coincide 99.0 % (CPU 12 cuadros con hit, NPU 2: **el SSD pierde el celular**), `bk_hit` 61.4 % (496 contra 477 cuadros, pero en cuadros distintos). Confianzas NPU − CPU: libro mediana +0.021, |dif| p95 0.417; celular +0.086 (el SSD da ~0.09 de fondo donde el YOLO26 da 0). **No es un corrimiento parejo:** reajustar `book_conf`/`phone_conf` no lo arregla.
- Queda el plan A (YOLO26 → `.nb` con la Developer Cloud, 28 nov por la mañana). Instrucciones en `vision_mascota/board/NPU_DEVELOPER_CLOUD.md`.

**27 nov 2026 (tarde): confirmaciones de Bruno, antes de abrir la prueba**
- **Regla de decisión:** confirmada la interpretación: decide si una variante **reemplaza** a la actual. Como ninguna pasa, se queda la actual. **RNF-02 queda como riesgo anotado** (la actual da FA_obs 1.515 en el ajuste del robot). La regla no se cambia.
- **P05 se grabó a 55 cm** (las demás robot a 50 cm) y **su celular no se detectó** (0 % del paso en alarma; latencia «no»). Se anota como diferencia de montaje, no como dato para ajustar.
- **Montaje fijo para P06 y P07:** cámara a **50 cm** de la persona, con **marcas de cinta en la mesa**, a **15 cm de altura** y en **diagonal a 45°**. En el paso del celular, el celular **a la vista de la cámara**, como en P03 y P04. Antes de empezar se revisan las marcas de cinta; si se movió algo, se corrige antes de calibrar, no durante la sesión.
- **Condiciones distintas entre ajuste y prueba (se reportan en el V9):** el ajuste del robot (P03, P04 y P05) se grabó con **`record_exp02` a ~1.35 fps** (2 vistas del detector en serie, sin marcas: L_obs estimado). La prueba (P06 y P07) va con **`mascota_vivo --guion exp02` a 2 fps** (detector en un hilo, vistas alternadas, marcas del observador). El webcam P01–P04 se grabó con `record_exp02` a 2.0 fps.
- **Plan B del lunes,** si `mascota_vivo --guion exp02` no funciona en la mp1 con la cámara real antes del sáb 28 a las 14:00: grabar P06–P07 con `record_exp02` (1.35 fps, como el ajuste del robot) y reportar **solo L_anuncio y FA_anuncio** (sin marcas no hay inicio observable, y en prueba no se estima). Queda escrito antes de abrir la prueba.
- `dashboard.service` deshabilitado (`systemctl disable --now`, autorizado): la CPU libre de la mp1 pasó de **74 % a 97 %** y `weston-graphical-session` dejó de reiniciarse (quedó en `failed`; la visión no la usa). Respaldo y forma de revertir en `/home/root/respaldo_dashboard_20261127/COMO_REVERTIR.txt` (`systemctl enable --now dashboard.service`).
- Autorizado: si el `.nb` pasa la regla, copiar a la mp1 `detector.py` y el `.nb`, con respaldo y md5.

**27 nov 2026 (noche): `mascota_vivo --guion exp02` probado EN LA MP1** (pose stai, detector onnx en un hilo; stream falso en la misma placa con los cuadros de P01 webcam y un hueco de 4.5 s; la cámara del robot no respondía)
- 3 min (`--prueba-min 3 --calib 20`): **ciclo 1.95 fps** (352 filas), **edad del cuadro p50 138 / p95 230 ms**, **detector p50 235 / p95 247 ms**, pose p95 28 ms, **9 cuadros repetidos sin procesar** (= el hueco × 2 fps), 0 reconexiones, 0 errores del detector, `fin_por: guion`. **Marcas guardadas** (Enter, `x` y `# nota`), y `latencia.py` las aplica bien (la `x` anuló la marca adelantada).
- Vivo contra replay: 74/87 ventanas iguales con el replay por defecto. La causa es que `mascota_vivo` calibra con un mínimo de `calib_s × fps × 0.5` cuadros con cara y `replay` usaba 100 (con `--calib 20`: 20 contra 100). **Arreglado en la evaluación, sin tocar el sistema:** `evaluate.py` (V9) hace el replay de cada sesión de `mascota_vivo` con su `calib_s` y ese mínimo (en sesiones reales: 90 cuadros, no 100) → **87/87 (100 %)**.
- Falta solo la cámara real (sáb 28 a las 9:00).

**28 nov 2026 (16:45, antes del congelamiento): el V9 mide los estados PUBLICADOS en vivo** (pedido de Bruno)
- Antes, `evaluate.py` medía todas las sesiones con un **replay** del CSV. Ahora, en las sesiones de `mascota_vivo --guion exp02` (P06 y P07) mide los estados **publicados en vivo** (columnas `estado`/`motivo` de las filas que cierran ventana, `evaluacion.publicado`): eso es lo que hizo el sistema.
- El replay queda **solo como comprobación**: columna «Replay = vivo» con las ventanas iguales (estado y motivo, emparejadas por tiempo) y su %. No cambia ningún número de las tablas.
- Las sesiones de `record_exp02` (todo el ajuste) no corrieron la tubería en vivo: se siguen midiendo con replay (columna «Estados» = `replay`).
- Comprobado con la sesión de la mp1 del 27 nov (stream falso): fuente `vivo`, 87/87 ventanas iguales al replay. Prueba nueva: si una ventana publicada difiere del replay, el V9 cuenta la publicada.
- Nuevo límite del detector en la NPU: **sáb 28 a las 18:30**; `vision-congelada` en cuanto se decida (~19:00).

**28 nov 2026 (tarde): `mascota_vivo --guion exp02` con la cámara REAL del robot montado (3 min, `20261128_P01_encuadre`, fuera del split)**
- Ciclo **1.79 fps** (322 cuadros nuevos + **40 repetidos sin procesar**: el faltante a 2 fps son justo los huecos del stream), pose p95 28 ms, detector p95 259 ms, edad del cuadro p95 239 ms, 0 reconexiones, `fin_por: guion`. 0 marcas: Bruno no presionó Enter (normal); las marcas con la cámara real se prueban aparte.
- CSV completo: `estado` en las 88 filas que cierran ventana, `marca` en las 322 (todas 0), `dets` en las 149 con cajas, `ph_hit`/`bk_hit` en todas. **Replay = publicado: 88/88 (100 %).**
- **Stream con el robot montado (carcasa, motores, antena): no empeoró.** `measure_stream` 2 min desde la mp1, sin otro lector: **4.87 fps**, p95 253 ms, 4 huecos > 1 s (máx. 1.4 s), **0 > 2 s**, 0 reconexiones; RSSI visto por la cámara **−45 a −50 dBm**. El 22 nov (AP canal 1, 5 min): 4.51 fps, 2 huecos > 2 s, RSSI −52/−58.
- `/status` de la cámara: 0 `fb_get` NULL o lentos (máx. 1 ms); todos los huecos son **envíos TCP lentos**: 4 en los 2 min de `measure_stream` (máx. 1.2 s) y ~15 durante los 3 min de `mascota_vivo` (máx. 2.5 s). Es la limitación ya conocida (el envío se bloquea, la captura no), más frecuente cuando el lector es la tubería completa en la mp1.
- Proporción de repetidos: encuadre **11.0 %** contra P03 robot 1.3 %, **P04 15.0 %**, **P05 14.4 %** (`record_exp02`). Mismo orden que el ajuste: no se cambia nada antes de congelar; los repetidos ya se saltan (no entran a la ventana) y la prueba lo reporta en el V9.

**28 nov 2026 (20:30): YOLO26 en la NPU (`.nb` de la Developer Cloud) NO pasa la regla fija → el detector se queda en la CPU**
- `.nb`: `yolo26_320_qdq_int8_od_coco_80_1.nb` (md5 `32fbd3172dda1190aca5668fa579b43b`, de `yolo26_320_qdq_int8_od_coco_80.onnx`). Benchmark de la Developer Cloud (captura de Bruno): **~92 % en la NPU, ~8 % en la GPU, 0 % en la CPU**.
- En la mp1: motor **`STAI_MPU_OVX_NPU_ENGINE`**, entrada `[1,3,320,320]` int8, inferencia **26.0 ms p50 / 26.2 ms p95**. Por cuadro con 2 vistas: **NPU 64 / 136 ms** contra **CPU 240 / 490 ms** (p50/p95): 3.7 veces más rápido.
- **Error mío, corregido antes de juzgar:** la primera corrida dio 0 detecciones en la NPU. `StaiDetector._run` hacía `transpose(2,0,1)` sin copiar y `set_input` lee el búfer tal cual: la NPU recibía NHWC como si fuera NCHW. Arreglado con `np.ascontiguousarray` (prueba nueva en `test_detector.py`). No afecta al SSD del 27 nov (su entrada es NHWC, sin transpose).
- Con el arreglo (1417 cuadros de P01 webcam, 350 ventanas):
  - **Celular: coincide 99.7 %** de las ventanas; por cuadro 99.7 % (CPU 12, NPU 14 con hit); **0 ventanas falsas de celular en lectura**. Confianza NPU − CPU: mediana +0.054, |dif| p95 0.232.
  - **Libro: coincide 56.0 %** de las ventanas (pide ≥ 95 %); por cuadro 71.5 % (CPU 496, NPU 112 con hit). Confianza NPU − CPU: mediana −0.119, |dif| p95 0.417; mediana CPU 0.161 contra NPU 0.000.
  - **Reajuste permitido de `book_conf` (solo para la NPU):** 0.10 → 50.9 %, 0.08 → 57.7 %, 0.06 y 0.05 (piso del detector) → **69.7 %**. Ninguno llega a 95 %: la NPU no ve el libro en la mayoría de los cuadros donde la CPU sí; no es un corrimiento parejo.
- **Decisión: el detector se queda en la CPU** (`--det onnx`, sin cambios en P06–P07). Corre ~92 % en la NPU y es 3.7 veces más rápido, pero **no decide igual** con el libro (probablemente por la cuantización por canal del ONNX de ST, el riesgo anotado el 27 nov). Se hizo después del límite de las 18:30 porque el `.nb` llegó a las 20:03.

**28 nov 2026 (~20:50): visión congelada** — commit `a863878`, etiqueta `vision-congelada` (172 pruebas pasan). La mp1 quedó igual al commit: 49 archivos de `src/` y `scripts/` verificados con md5 (respaldo de `detector.py` y `evaluacion.py` en `/home/root/vision_mascota/respaldo_20261128_antes_vision_congelada/`). `/home/root/npu_prueba/` (con los 1417 cuadros de P01 webcam) **borrado** de la mp1; quedan 0 cuadros de P01 en la placa. `board/red_ap/` se excluye solo en la laptop (`.git/info/exclude`) para que el candado no lo vea como cambio sin commit; no se sube.
