# Comandos para P06 y P07 (prueba, lunes 30 nov 2026)

**Montaje fijo para P06 y P07** (decidido el 27 nov 2026, antes de ver la prueba): cámara a **50 cm** de la persona, con **marcas de cinta en la mesa**, a **15 cm de altura** y en **diagonal a 45°**. En el paso del celular, el celular **a la vista de la cámara**, como en P03 y P04. Antes de empezar se revisan las marcas de cinta; si se movió algo, se corrige antes de calibrar, no durante la sesión.

Herramienta: `mascota_vivo --guion exp02` con marcas del observador. Es la que fija la definición de latencia; con `record_exp02` no hay marcas, y en una sesión de prueba no se puede estimar el inicio observable. Protocolo: `contexto_2/protocolo_observador.md`.

**Probado el 28 nov en la mp1 con la cámara real del robot** (3 min, `20261128_P01_encuadre`): 1.79 fps (40 repetidos por huecos del stream), detector p95 259 ms, edad p95 239 ms, replay = publicado 88/88. Las marcas con la cámara real se comprueban en una corrida aparte (`--sesion marcas`).

```bash
# 0) laptop: el código de la mp1 debe ser el del commit con la etiqueta vision-congelada
cd vision_mascota && git describe --tags && git status --porcelain -- . | wc -l   # -> vision-congelada y 0 (lo que revisa el candado; el firmware y board/red_ap quedan fuera)
(cd src/mascota_vision && ls *.py | grep -v propuestas) | sed "s#^#src/mascota_vision/#" | xargs md5sum scripts/mascota_vivo.py src/mascota_vision/pose/*.py | ssh mp1c "cd /home/root/vision_mascota && md5sum -c --quiet" && echo "mp1 = laptop"

# 1) hora de la mp1 (se reinicia sola en cada arranque: sin NTP)
ssh mp1c "date -s @$(date +%s)"

# 2) el dashboard quedó deshabilitado el 27 nov: solo comprobar (debe decir disabled / inactive o failed)
ssh mp1c "systemctl is-enabled dashboard; systemctl is-active dashboard"

# 3) cerrar otros lectores del stream y verificar la cámara
ssh mp1c "pkill -f '[m]ascota_vivo'; pkill -f '[r]ecord_exp02'; pkill -f '[m]easure_stream'; pkill -f '[v]2b_libro'; sleep 1; pgrep -af '[m]ascota_vivo|[r]ecord_exp02|[m]easure_stream|[v]2b_libro' || echo 'sin lectores'; curl -s -m 3 -o /dev/null -w 'stream %{http_code}\n' http://192.168.50.10:81/stream"

# 4) 3 min de encuadre (fuera del split). Revisar al final: ciclo ≥ 1.9 fps, edad del cuadro p95, detector p95, repetidos
ssh -t mp1c "cd /home/root/vision_mascota && python3 scripts/mascota_vivo.py --backend stai --model auto --src http://192.168.50.10:81/stream --headless --guion exp02 --prueba-min 3 --calib 20 --participante P06 --sesion encuadre --altura-persona <cm> --cam-altura 15 --cam-dist 50 --cam-angulo 45 --notas 'encuadre' --out data/pruebas; sync"

# 5) P06 (el observador marca con Enter en esta terminal; x = anular, # = nota)
ssh -t mp1c "cd /home/root/vision_mascota && python3 scripts/mascota_vivo.py --backend stai --model auto --src http://192.168.50.10:81/stream --headless --guion exp02 --participante P06 --sesion robot2fps --altura-persona <cm> --cam-altura 15 --cam-dist 50 --cam-angulo 45 --notas 'ESP32-CAM OV5640; diagonal ~45; luz ...; mesa solo con el libro'; sync"

# 6) P07: igual que el 5, con --participante P07 y su estatura

# 7) laptop: copiar y verificar (el nombre lleva la fecha de la mp1; si se repitió: robot2fpsb)
for p in P06 P07; do scp -p mp1c:/home/root/vision_mascota/data/exp02/20261130_${p}_robot2fps.{csv,json} data/exp02/; done
ssh mp1c "cd /home/root/vision_mascota/data/exp02 && md5sum 20261130_P0[67]_robot2fps.*" | md5sum -c

# 8) V9, UNA sola vez (código en commit, sin umbrales por línea de comandos; queda en aperturas_prueba.log).
#    Mide los estados PUBLICADOS en vivo; el replay solo comprueba (columna «Replay = vivo», debe ser ~100 %)
.venv/bin/python scripts/evaluate.py --abrir-prueba data/exp02/20261130_P06_robot2fps.csv data/exp02/20261130_P07_robot2fps.csv --md data/exp02/V9_final.md
```

- **Detector: en la CPU** (`--det onnx`, el valor por defecto; no se agrega nada). El YOLO26 en la NPU no pasó la regla fija el 28 nov (libro 56 % de ventanas iguales; ver `decisiones_vision.md`).
- **Riesgo conocido:** el ajuste del robot (P03–P05) se grabó con `record_exp02` a 1.35 fps; la prueba va con `mascota_vivo` a 2 fps (detector en un hilo). La comparación vivo = replay de la e2e fue 100 % en la laptop, pero no con la cámara real.
