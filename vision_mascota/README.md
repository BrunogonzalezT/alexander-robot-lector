# Robot Mascota · Módulo de visión

Base de código de la **propuesta B** (línea base personal + detección de anomalías).
Este primer entregable cubre la etapa de **detección**: pose a 2 fps → rasgos → CSV
etiquetado. El mismo código corre en la PC y en la STM32MP257; solo cambia el backend.

```
src/mascota_vision/
  pose/            backends con la misma interfaz
    ultralytics_backend.py   PC, PyTorch (modelo flotante original)
    tflite_backend.py        PC, el MISMO modelo cuantizado de ST que usa la placa
    stai_backend.py          MP257, NPU vía STAI_MPU (X-LINUX-AI)
    base.py                  letterbox, decodificador YOLOv8-pose, NMS
  features.py      rasgos de cabeza, hombros, manos y movimiento (frente y perfil)
  camera.py        captura en hilo: siempre el cuadro más reciente
  labels.py        etiquetas del experimento
  draw.py, stream.py   dibujo y visor web (solo desarrollo)
scripts/
  exp00_check_camera.py   ¿la cámara funciona? fps reales
  exp01_pose_live.py      experimento principal
  analyze_exp01.py        gráficas y tabla de qué rasgo separa cada actividad
setup_pc.sh, setup_board.sh
```

## 1. Entorno en la PC (Linux)

```bash
bash setup_pc.sh          # venv + OpenCV + LiteRT + Ultralytics + modelo de ST
# o, si no quieres PyTorch (~1 GB):
bash setup_pc.sh --lite
source .venv/bin/activate
pytest -q                 # 3 pruebas del decodificador y los rasgos
python scripts/exp00_check_camera.py --src 0
```

Recomendación: usa el backend **`tflite`** en la PC. Es el mismo modelo cuantizado
(256×256, int8 por tensor) que correrá en la NPU, así que lo que veas en la PC es
lo que verás en la placa. `ultralytics` sirve para comparar contra el modelo sin cuantizar.

## 2. Entorno en la STM32MP257

1. La placa necesita OpenSTLinux (ecosistema 6.x) e internet para usar `apt`.
2. Copia el proyecto (sin `.venv`) y ejecuta el setup:
   ```bash
   # desde la PC
   rsync -av --exclude .venv --exclude data ./ root@<ip-placa>:/home/root/vision_mascota/
   # en la placa
   cd /home/root/vision_mascota && sh setup_board.sh
   ```
   Al final lista los modelos de pose que instaló X-LINUX-AI. Si el nombre del
   paquete cambió en tu versión, consulta `x-linux-ai -l`.
3. Conecta la webcam USB y verifica que aparezca (`v4l2-ctl --list-devices`).

En la placa **no** se usa venv: X-LINUX-AI ya trae Python, NumPy, OpenCV y `stai_mpu`
como paquetes del sistema.

## 3. Experimento 01: pose de perfil vs. diagonal

**Hipótesis a probar:** ¿desde qué posición de la cámara se distinguen mejor las actividades?

| Posición | Ventaja | Desventaja |
|---|---|---|
| **Perfil (90°)** | Inclinación de cabeza y postura muy claras: leer vs. dormir | Voltear a izquierda o derecha casi no se ve; la mano del lado lejano queda oculta |
| **Diagonal (~45°, a la altura del escritorio)** | Se ven ambos ojos, ambas manos y el giro de cabeza; es donde estará el robot | La inclinación de cabeza es algo menos precisa |

Graba **las dos** con el mismo guion y compara la tabla de separación.

### Guion (~4 min por posición)

Arranca, y presiona la tecla de cada actividad **en el momento en que empiezas a hacerla**:

| Tecla | Actividad | Tiempo |
|---|---|---|
| 1 | Escribir en un cuaderno | 60 s |
| 2 | Leer un libro sobre la mesa | 40 s |
| 3 | Pensar: mirar arriba o al vacío, mano en la barbilla | 20 s |
| 1 | Escribir otra vez | 20 s |
| 4 | Voltear a un lado como si hablaras con alguien | 15 s |
| 5 | Usar el celular (en la mano, a la altura del pecho) | 30 s |
| 6 | Cabeza sobre los brazos, quieto | 30 s |
| 8 | Levantarte y salir del cuadro | 20 s |
| 1 | Volver y escribir | 20 s |

```bash
# PC
python scripts/exp01_pose_live.py --backend tflite --tag perfil
python scripts/exp01_pose_live.py --backend tflite --tag diag45

# Placa (sin pantalla): visor en http://<ip-placa>:8080, etiquetas con número + Enter
python3 scripts/exp01_pose_live.py --backend stai --model auto --headless --stream 8080 --tag diag45

# Analizar (en la PC)
python scripts/analyze_exp01.py data/exp01_<fecha>_diag45_tflite.csv
```

### Qué buscar en el resultado

- **Inferencia**: en la PC unos pocos ms; en la MP257 ST reporta ~18 ms con este modelo
  en la NPU. Si ves ~100 ms, el modelo está corriendo en la GPU/CPU (revisa que sea el `.nb`
  o la versión `_pt_`).
- **Rasgos útiles**: separación > 2 en la tabla. Ejemplos esperados: `present` para *fuera*,
  `motion_*` para *cabeza abajo* (casi cero), `wrist_nose_dist`/`wrist_drop` para *celular*,
  `n_face_pts`/`nose_ear_dx` para *mirando a un lado*.
- **Estabilidad en la línea base**: durante *escribir/leer* los rasgos deben variar poco.
  Si un rasgo es ruidoso incluso concentrado, la propuesta B lo descartará sola (su varianza
  será grande), pero conviene saberlo.

## 4. Notas importantes

- **"Manos" = muñecas.** YOLOv8-pose usa los 17 puntos de COCO, que no incluyen dedos. Para
  detectar el celular en la mano hará falta el detector de objetos (siguiente etapa).
- **Privacidad (RNF-06):** el CSV guarda solo números (rasgos y coordenadas normalizadas de
  los puntos clave), nunca imágenes. El visor `--stream` transmite video en tu red local y
  es **solo para desarrollo**; no debe quedar en la versión final. Graba solo a personas
  que hayan dado su consentimiento.
- Las coordenadas de los 17 puntos van en el CSV, así que más adelante se pueden probar
  rasgos nuevos **sin volver a grabar**.

## Siguiente etapa

1. Ventanas de 10 s (20 cuadros) → vector de rasgos agregados (media, desviación).
2. Calibración de 60–90 s → media μ y covarianza Σ → umbral en el percentil 99.
3. Distancia de Mahalanobis por ventana + reglas duras (ausencia, celular) + máquina de estados.
