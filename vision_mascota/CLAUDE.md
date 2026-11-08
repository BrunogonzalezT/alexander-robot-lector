# Robot Mascota · Módulo de visión

Proyecto escolar de **Sistemas Embebidos Avanzados**. Un robot mascota acompaña a un niño mientras hace la tarea y reacciona con cariño cuando se distrae. Este repositorio es el **módulo de visión**.

Las reglas de trabajo (modo asistente) están en el `CLAUDE.md` de la raíz.

## Contexto del proyecto completo

Lee estos archivos al empezar (copias de los documentos del proyecto en claude.ai, en la carpeta `contexto/` de la raíz):
- `../contexto/contexto_robot_mascota.md`: el sistema completo (robot, casa, voz, requisitos RF/RNF, cronograma y riesgos).
- `../contexto/decisiones_vision.md`: registro de decisiones del módulo de visión.

**Arquitectura final:**
- El robot ahora tiene **dos ruedas** (motores N20), **ojos LED WS2812** y un servo que mueve la cámara. Ya no es cuadrúpedo ni usa la XIAO.
- La cámara va **en el robot**: una **OV5640 en una ESP32-CAM** que envía JPEG VGA a 2–5 fps por Wi-Fi/UDP a la **MP257 #1**, que hace la visión.
- **Lente recomendada:** ~80–100° horizontal, con enfoque fijo. El celular se detecta sobre un recorte VGA alrededor de las muñecas.
- La **MP257 #2** tiene el broker MQTT, la máquina de estados de la mascota, la voz y las estadísticas.
- La webcam USB es **solo para desarrollo**. Por eso la fuente de video debe poder cambiarse: hoy `--src /dev/video7`; después, un receptor de JPEG por red.

## Decisiones tomadas

- **Hardware:** STM32MP257F-DK (NPU) con webcam USB.
- **Algoritmo: Propuesta B, línea base personal.**
  1. YOLOv8n-pose a 2 fps.
  2. Rasgos por cuadro (`features.py`).
  3. Ventanas de 10 s.
  4. Calibración de 60–90 s al inicio de cada sesión: media μ y covarianza Σ.
  5. Distancia de Mahalanobis respecto a la línea base, con umbral en el percentil 99.
  6. Reglas duras para ausencia y celular.
  7. Máquina de estados: CONCENTRADO, PENSANDO (tolerancia de ~15 s), PAUSA/AUSENTE (ir al baño no es distracción), SOMNOLIENTO, DISTRAÍDO y **DUDA**.
- **Estado DUDA:** cuando no está segura, la mascota **pregunta** en vez de regañar.
- **Privacidad (RNF-06):** nunca guardar imágenes; los CSV solo llevan números. `--stream` es solo para desarrollo.

## Estado al 18 oct 2026

✅ **Pose corriendo en la NPU de la placa:**
- 2 fps estables.
- 28 ms de media de punta a punta (34 ms p95).

**Placa:**
- **Sistema:** OpenSTLinux Scarthgap (v26.02.18, kernel 6.6), X-LINUX-AI v6.2.0.
- **Acceso:** `ssh mp1` (alias en `~/.ssh/config`; root por Wi-Fi, solo 2.4 GHz).
- **Paquetes instalados:**
  - `packagegroup-x-linux-ai-npu`
  - `python3-libstai-mpu`
  - `pose-estimation-models-yolov8n`
  - `stai-mpu-pose-estimation-python-ovx-npu`
- **Ruta del proyecto en la placa:** `/home/root/vision_mascota`
- **Modelo:** `/usr/local/x-linux-ai/pose-estimation/models/yolov8n_pose/yolov8n_256_quant_pt_uf_pose_coco-st.nb`
  - Entrada [1,256,256,3] uint8 RGB.
  - Salida [1,56,1344] float, con coordenadas normalizadas 0–1.
- **Webcam:** `/dev/video7` (MJPG 640×480). `video0`–`video6` son de la propia placa (DCMIPP y codec).

**Lecciones aprendidas:**
- En OpenCV, las rutas `/dev/videoN` deben abrirse con `CAP_V4L2`; con GStreamer fallan.
- **No** forzar `CAP_PROP_BUFFERSIZE=1`: provoca `select() timeout`.
- En v6.2 no existe el paquete `packagegroup-x-linux-ai-demo`; el completo es `packagegroup-x-linux-ai-demo-npu`.
- Al usar el puerto serie, pegar comandos de **una línea a la vez**. Para todo lo demás, usar SSH.

## Comandos

```bash
# PC (backend tflite = el mismo modelo cuantizado que corre en la placa)
bash setup_pc.sh && source .venv/bin/activate && pytest -q
python scripts/exp01_pose_live.py --backend tflite --tag prueba

# Placa (por SSH)
python3 scripts/exp01_pose_live.py --backend stai --model auto --src /dev/video7 --headless --stream 8080 --tag perfil
# Etiquetas: número + Enter en la terminal. Salir: q + Enter. Visor: http://IP_PLACA:8080

# Copiar a la placa / traer datos
tar --exclude=.venv --exclude=data -czf - . | ssh root@IP_PLACA "mkdir -p /home/root/vision_mascota && tar -xzf - -C /home/root/vision_mascota"
scp root@IP_PLACA:/home/root/vision_mascota/data/*.csv data/
python scripts/analyze_exp01.py data/<archivo>.csv
```

## Estructura

- `src/mascota_vision/pose/`: backends con una interfaz común (`ultralytics`, `tflite`, `stai`). El decodificador y el NMS están en `base.py`.
- `src/mascota_vision/features.py`: rasgos de cabeza, hombros, muñecas y movimiento. Funcionan tanto de frente como de perfil.
- `src/mascota_vision/camera.py`: hilo de captura que siempre entrega el cuadro más reciente, con varios métodos de respaldo para abrir la cámara.
- `scripts/exp01_pose_live.py`: experimento en vivo con etiquetas y CSV.
- `scripts/analyze_exp01.py`: gráficas y tabla de separación de rasgos.
- `src/mascota_vision/window.py`, `baseline.py`, `states.py`, `pipeline.py`: semana 2 (ventanas de 10 s, línea base y Mahalanobis, máquina de estados).
- `scripts/replay_session.py`: pasa un CSV por la tubería y mide falsas alarmas y latencias.
- `tests/`: pruebas del decodificador y de los rasgos.

## Plan (5 semanas; meta: terminar en 3 y usar 2 para pruebas)

1. **Semana 1 (casi lista):** pose en la NPU ✅. Grabar el experimento 01 en dos posiciones de cámara, perfil (90°) y diagonal (~45°), con el guion del README, y analizar qué rasgos separan cada actividad.
2. **Semana 2:** ventanas de 10 s, calibración de la línea base, Mahalanobis, reglas duras y máquina de estados con filtro temporal e histéresis.
3. **Semana 3:** publicar eventos por MQTT (`vision/estado`) hacia la mascota y **detección de celular** con YOLOv8n COCO sobre el recorte de las muñecas (obligatoria: la pose sola no lo distingue).
4. **Semanas 4–5:** pruebas medidas (falsas alarmas cada 10 min, latencia de detección), ajuste de umbrales, demo y reporte.

**Hecho (18 oct):** experimento 01 (frente y diagonal) → se eligió la **diagonal**. Semana 2 implementada y probada con replay (`scripts/replay_session.py`). Resultados en `../contexto/decisiones_vision.md`.

**Siguiente tarea:**
- Conectar `AttentionPipeline` al script en vivo y grabar una sesión larga (≥ 15 min) de estudio real en diagonal para medir RNF-04.
- Semana 3: detector de celular (ahora obligatorio) y MQTT.

## Reglas para Claude

- Antes de correr en la placa (`ssh root@...`) cualquier comando que borre, instale o reinicie algo, explícame qué hace y pídeme confirmación.
- Probar en la PC con el backend `tflite` antes de llevar cambios a la placa.
- Mantener `pytest` pasando.
