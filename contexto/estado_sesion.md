# Actualización (8 nov 2026, noche): experimento 02 listo para grabar
## Hecho hoy
- Commits `cbce63d`…`79ff789`: `test_libro.py` (V2), `record_exp02.py` + `exp02.py` + `replay_frames.py` (V4), `--src auto` por sysfs, 78 pruebas pasan.
- V2 terminado (ver `decisiones_vision.md`): celular en la mano 100 %; libro sostenido/inclinado 54–100 % a umbral 0.10; libro plano y celular en la mesa fuera de cuadro con cámara horizontal; inclinada 20° sale la cabeza. **Decisión: opción 1, priorizar la cabeza** (cámara horizontal, `book` solo evidencia a favor).
- Pruebas de `record_exp02` OK (2.00 filas/s, etiquetas y teclas verificadas). Archivos de prueba en `data/exp02/*prueba*` (no van al split).
- venv flotante YOLO26 en el scratchpad (temporal, puede borrarse).

## Siguiente, en orden (9 nov)
1. **Sesión real P01** (~12 min, con imágenes; cambiar 170 por la estatura real):
   `cd vision_mascota && .venv/bin/python scripts/record_exp02.py --participante P01 --sesion guion --altura-persona 170 --cam-altura 12 --cam-dist 50 --save-frames --notas "sesión real, cámara horizontal"`
   Clic en la ventana antes de usar teclas; no presionar `q`.
2. Revisar el CSV de P01; `replay_frames.py --src data/exp02/20261109_P01_guion_frames/` en la PC (luego en la placa para PC vs NPU).
3. Sesiones P02–P04 (sin `--save-frames`), mismo encuadre. Luego probador + auditor y "Entrega V4".
4. Paso 3: `data/exp02/split.json` (ajuste/prueba; Bruno dice quién va en cada uno) con el candado en código.
5. Paso 4 (V5): `book_frac`, `phone_frac`, `presence_frac` en `window.py`.

## Preguntas abiertas
- ¿Descartar los primeros 3 s de cada paso al analizar? (propuesta: sí)
- ¿Simular la alternancia de vistas de `mascota_vivo` en V5?
- ¿Qué número de RNF es privacidad (RNF-06 en CLAUDE.md vs RNF-04/05 en §9)?
- Grupo B (placa): `--src auto` debe exigir USB; detector en serie lento; `--det-backend stai` sin implementar.

# Actualización (7 nov 2026, noche) — V8.1 red sin internet
- Firmware `camara_stream` con modo SoftAP `mascota-cam` (192.168.4.1, canal 6, WPA2; clave en `secrets.h`). Compila. **Sin grabar:** la ESP32-CAM nueva no responde por serie (0 bytes al presionar RST, esptool "No serial data received"). Revisar LED rojo, asiento y modelo, o probar el módulo viejo en la base.
- Cable laptop↔placa listo: laptop `enp108s0` perfil `cable-mp1` 192.168.1.2/24; placa `end0` 192.168.1.1 (de `01-default-static.network`, sin tocar). `ssh mp1c`.
- Bloque `mascota-cam` (priority=10) YA agregado a `/etc/wpa_supplicant/wpa_supplicant-wlan0.conf` en la placa (respaldo `.conf.bak`); placa sigue en IZZI hasta que exista el AP.
- `vision_mascota/scripts/measure_stream.py` creado (fps, p50/p95, huecos > 1 s).

# Actualización (5 nov 2026, noche)
- **Entrega: aprox. 25 nov.** Según el usuario, la electrónica y el diseño ya están resueltos. Falta: lógica de la "mascota", visión y pruebas.
- Ya llegó el OV5640. Laptop en IZZI-291E (192.168.0.18); `secrets.h` de la cámara apunta a IZZI-291E.
- La `mp1` apareció detenida en el prompt de U-Boot (sin red). Consola por STLINK en `/dev/ttyACM0`, 115200.

# Dónde nos quedamos (1 nov 2026, ~20:00)

## Hecho hoy
- **ESP32-CAM transmitiendo** (`firmware_sentidos/camara_stream/`): MJPEG VGA en `http://camara-mascota.local:81/stream`, `/capture`, `/status`; mDNS; OTA (falta probarlo).
  - Medido: 9.1 fps, 0 cortes en 60 s, ~9 KB por cuadro, 50 °C.
  - El módulo actual es **OV2640** (~65°). **El OV5640 llega el 2 nov**; no hay que tocar el código.
  - Red de prueba: hotspot del teléfono "Galaxy" (2.4 GHz). La credencial está en `secrets.h` (no se comparte). La ESP32 tuvo la IP 10.53.153.127.
- **V8 terminado:** `camera.py` acepta `--src http://...` (lector MJPEG propio, reconecta solo y decodifica solo el cuadro que se usa). La pose (tflite) corrió sobre el stream.
- **V3, parte de la PC:** `vision_mascota/src/mascota_vision/detector.py`, con el YOLO26 COCO-80 INT8 de ST en ONNX (`models/yolo26_{320,256}_qdq_int8_od_coco_80.onnx`), que detecta `book`=73 y `cell phone`=67.
  - Corre sobre el cuadro completo y sobre la zona de trabajo.
  - Validado con `bus.jpg`. Las cajas del modelo vienen normalizadas de 0 a 1.
  - 41 ms p50 en la laptop. `onnxruntime` quedó instalado en el `.venv`.
- `scripts/v2_libro_vivo.py`: tabla por caso de la detección de libro y celular.

## Siguiente, en orden
1. **V2 (prueba del libro).** Correrlo en una terminal propia, no con `!`:
   `cd vision_mascota && .venv/bin/python scripts/v2_libro_vivo.py --ver`
   Casos: `plano_12cm`, `sostenido_12cm`, `plano_20cm`, `celular_12cm`, `vacio` (~20 s cada uno, con buena luz). Pegar la tabla a Claude. Repetir con el OV5640.
2. **Probar OTA:** abrir el puerto en ufw (`sudo ufw allow from <subred> to any port 40000 proto tcp`) y luego
   `python3 ~/.arduino15/packages/esp32/hardware/esp32/3.3.12/tools/espota.py -i <IP> -a <OTA_PASS> -P 40000 -f <bin> -r`
3. **V1 en la `mp1`:** ver qué detector trae X-LINUX-AI v6.2 (`apt-cache search object-detection`, etiquetas, formato y latencia). Hace falta que la laptop, la `mp1` y la ESP32-CAM estén en la **misma red**; hoy la `mp1` está en IZZI-291E (192.168.0.19). Si no trae uno COCO-80, compilar el YOLO26 a NBG y escribir el backend `stai` del detector (hoy lanza `NotImplementedError`).
4. Medir el stream y la pose + detector desde la `mp1` (RNF-03 < 500 ms). Así se toma la **decisión del miércoles 4** (ESP32-CAM o webcam).
5. V4 (`record_exp02.py`) y V5 (`book_frac`, `phone_frac`, `presence_frac`).

## Notas prácticas
- Compilar y grabar: `~/.local/bin/arduino-cli compile|upload --fqbn esp32:esp32:esp32cam:PartitionScheme=min_spiffs firmware_sentidos/camara_stream -p /dev/ttyUSB0`
- **Base ESP32-CAM-MB:** después de grabar o al abrir el puerto, la placa se queda en modo de grabación. Hay que **desconectar y reconectar el USB**. Para leer el puerto serie: pyserial con `dtr=False, rts=False` antes de `open()`.
- La laptop vuelve sola a IZZI-291E: revisar con `iwgetid -r`.
