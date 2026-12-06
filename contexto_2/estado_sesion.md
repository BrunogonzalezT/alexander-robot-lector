# Actualización (30 nov 2026, ~13:33 laptop / 19:33 mp1) — país del AP + overlay: 5/5 reinicios OK (autorizado por Bruno, límite de 45 min, usados ~25)
- **País:**
  - Se agregó `/etc/systemd/system/hostapd.service.d/pais.conf`, que hace `ExecStartPre=iw reg set MX` y espera hasta 5 s a que `iw reg get` diga MX. `country_code=MX` sigue en `/etc/hostapd/mascota.conf`, sin tocarlo.
  - Respaldo del drop-in existente: `/home/root/red_ap/hostapd_mascota.conf.antes_pais_20261130` (no se modificó).
  - **Para revertir:** borrar `pais.conf` y hacer `systemctl daemon-reload`.
  - **Por qué:** hostapd solo espera en COUNTRY_UPDATE si el país actual difiere del pedido. Al arrancar el kernel está en "00" y espera el aviso de brcmfmac (phy autogestionado, "country 99"), que llegó a tardar ~4 min.
- **Overlay:** `cp extlinux.conf.con_microfono_20261129 extlinux.conf`. Respaldo con fecha: `extlinux.conf.antes_microfono_20261130` (md5 a61de298…; el nuevo, c5ac8b25…).
- **5 reinicios** (uptime en que todo estaba OK: AP ENABLED, DHCP con cámara y cuerpo, mosquitto, stream 200, cuerpo por ping en cualquier IP y MicExterno; más la voz publicando):

  | # | AP ENABLED | Todo OK | Voz en `mascota/voz` |
  |---|---|---|---|
  | 1 | 14.4 s | 616 s* | hola, iniciar, pausa, terminar (14 mensajes, conf 1.0) |
  | 2 | 14.4 s | 25 s | hola, iniciar |
  | 3 | 14.4 s | 24 s | hola, iniciar |
  | 4 | 14.6 s | 26 s | hola, iniciar |
  | 5 | 15.5 s | 25 s | hola, iniciar, hola |

  \* En el 1, la cámara y el cuerpo estaban apagados (ya había 0 clientes antes de cambiar nada). Bruno los encendió y conectaron enseguida; la mp1 estaba lista a los 14–18 s. Antes del cambio: 15–18 s (22 nov), 40 s, ~4 min y 70 s (29 nov).
- **Voz:**
  - Con la gramática, Vosk da `conf` = 1.0 siempre, así que el umbral de 0.85 ya no filtra nada; el rechazo lo hace `[unk]`.
  - Sin visión corriendo, el cuerpo pasa a SIN_VISION tras "iniciar" y vuelve a SIN_SESION, así que "pausa" y "terminar" no tienen efecto (es lo esperado). Para la cadena completa hay que usar `main.py`.
- **Siguiente:** la medición de 3 min con la voz + la prueba de marcas (comandos abajo; los corre Bruno). Pendiente después de P06/P07: la concesión fija del cuerpo nuevo y el servicio de arranque (deshabilitado por defecto).

# Actualización (30 nov 2026, ~19:15) — voz terminada (sin micro), main.py con cámara real, commit dd06ee3
- **Estado real de la voz en la mp1 (solo lectura, 19:03):**
  - **el overlay NO está aplicado:** sin `FDTOVERLAYS`, y `extlinux.conf` es idéntico a `extlinux.conf.antes_microfono_20261129`;
  - `/proc/asound/cards` solo muestra `STM32MP25DK`;
  - anoche la voz sí funcionó **con** el overlay, pero se restauró el respaldo cuando falló el reinicio 2 (regla de Bruno);
  - `/home/root/voz/reconocimiento.py` era la versión (c)+(e) que publica en `mascota/voz`. Ahora está respaldada como `reconocimiento_29nov.py` (md5 2c55f93a…).
- **Voz terminada** (`voz/reconocimiento.py`, copiada a la mp1):
  - (a) gramática `["hola","iniciar","terminar","pausa","[unk]"]`;
  - (b) `a_pcm16()` con numpy;
  - (c) publica en `mascota/voz`;
  - (e) modelo en `/home/root/voz/`.
  - **`voz/prueba_conversion.py`:** 13 casos idénticos byte por byte, en la laptop y en la mp1 (aleatorios, extremos de int32, silencio, tipo INMP441, tamaños que no son múltiplos de 6). En la mp1 tarda 8.54 → **0.34 ms** por bloque de 0.2 s.
  - En la mp1, con la gramática: el modelo carga en 6.3 s y 10 s de silencio se procesan en 2.8 s, con texto vacío.
  - **Falta probar palabras reales:** se necesita el micrófono.
- **`main.py` con la cámara real** (Bruno, 19:03, `--visor`): broker OK, cámara con stream 200 en 0 s, visión lanzada con el visor en :8080, voz NO (sin MicExterno). La visión usa ~127 % de CPU.
  - El cuerpo ahora se acepta en cualquier IP: `main.py` hace ping a .11 y a las IPs que `ip neigh` y las concesiones de `networkctl` asocian a la MAC vieja o a la nueva. Probado: `OK (192.168.50.130, sin la concesión fija)`.
  - El `main.py` que corría desde las 19:03 era la versión anterior. La nueva toma efecto al relanzarlo.
- **Commit `dd06ee3`** en `limpieza`:
  - entra: cuerpo con la panza, pruebas del cuerpo, `mp1/main.py`, voz (con la entrega y el overlay `.dts`/`.dtbo`), `camara_stream.ino` y `.gitignore`;
  - no entra: `build/`, `secrets.h`, el modelo de Vosk ni `sentidos/respaldo_29nov/` (redundante con la historia de git);
  - `git status -- vision_mascota` vacío y sin diferencias contra `vision-congelada`;
  - los documentos de `contexto_2/` siguen sin commit.
- **Bloqueado por el micrófono:** la medición de 3 min con la voz y la prueba de marcas. Antes hay que: (1) arreglar la espera `COUNTRY_UPDATE` de hostapd; (2) reaplicar el overlay (`cp extlinux.conf.con_microfono_20261129 extlinux.conf`) y hacer 3 reinicios. Las dos cosas necesitan permiso.
- **Comando para la medición** (sin `main.py`; fuera del split; mismos datos de encuadre que el sábado):
  - T1: `ssh -t mp1c "cd /home/root/voz && (top -b -d 5 -n 45 > /tmp/top_voz.txt &); nice -n 10 python3 reconocimiento.py"`;
  - T2: `ssh -t mp1c "date -s @$(date +%s) >/dev/null; cd /home/root/vision_mascota && python3 scripts/mascota_vivo.py --backend stai --model auto --src http://192.168.50.10:81/stream --headless --mqtt localhost --guion exp02 --prueba-min 3 --calib 20 --participante P01 --sesion voz --altura-persona 169 --cam-altura 15 --cam-dist 50 --out data/pruebas"`.
- **Base del sábado** (`20261128_P01_encuadre`): 1.79 fps; pose p95 28 ms; detector p95 259 ms; edad p95 239 ms.
- **Concesión fija del cuerpo nuevo:** después de P06/P07.

# Actualización (30 nov 2026, ~18:50) — panza arreglada y arranque con un comando
- **Panza (Wire1 18/19):** `U8G2_..._2ND_HW_I2C` no manda nada en el core ESP32: U8g2 solo activa Wire1 si existe `WIRE_INTERFACES_COUNT`, y el core no lo define. Se cambió a un callback propio sobre Wire1. A 400 kHz no contestaba (err 5), así que se dejó a 100 kHz (`PANZA_I2C_HZ`). Ahora la comprobación de 0x3C hace 1 intento + 3 reintentos y el arranque escanea los dos buses por serie. **Bruno confirmó que funciona.**
- **`mp1/main.py`** (en la mp1: `/home/root/main.py`), con los requisitos de Bruno del 30 nov. Solo lanza procesos y no toca `vision_mascota`.
  - **Correr:** `ssh -t mp1c "date -s @$(date +%s) >/dev/null; python3 /home/root/main.py"`. Con `--visor` añade `--stream 8080` (demo); con `--sin-voz`, no lanza la voz.
  - **Detener:** Ctrl+C, o `ssh mp1c python3 /home/root/main.py --parar`, que manda SIGTERM y espera a que no quede ningún lector del stream.
  - **Al arrancar:**
    - se niega si ya corre `mascota_vivo`, `record_exp02`, `measure_stream` u otro `main.py`, y dice cuál;
    - espera al broker (1883) y al stream (200);
    - lanza la visión con los argumentos de siempre (`--backend stai --model auto --src …:81/stream --headless --mqtt localhost --esperar-inicio`) y la voz con `nice -n 10`, si existe `MicExterno`;
    - imprime un resumen: broker, cámara, cuerpo (ping a .11; si no responde, busca la MAC nueva en `ip neigh`), visión y voz.
  - **Si un proceso se cae:** lo relanza con espera creciente (2, 4, 8 … 60 s; vuelve a 2 s si corrió más de 60 s). Lo anota en `/home/root/mascota_main.log` con las últimas 5 líneas.
  - **Apagado:**
    - SIGINT, SIGTERM o SIGHUP detienen al grupo completo de cada hijo (SIGINT → SIGTERM → SIGKILL);
    - con `PR_SET_PDEATHSIG`, si a `main.py` lo matan con `kill -9`, los hijos reciben SIGTERM.
  - **No es un servicio de arranque:** se hace después de P06/P07, deshabilitado por defecto.
- **Probado:**
  - **En la laptop:** las esperas de relanzamiento (2/4/8/16 s) y que el grupo se detiene completo, sin nietos.
  - **En la mp1:**
    - se niega con un `measure_stream.py` falso;
    - sin cámara, espera; `--parar` lo detiene, y sin nada corriendo dice que no hay nada;
    - el `kill -9` al padre elimina al hijo.
  - **La versión anterior** lanzó la visión real en la NPU con un stream falso, que se borró. **Falta la prueba con la cámara y el cuerpo reales.**
- **Sin overlay no hay voz:** `main.py` lo dice en el resumen. Para iniciar: `mosquitto_pub -t mascota/voz -m '{"palabra":"iniciar","conf":1}'`.
- **Ojo:** `pkill -f` con la ruta mata también al `sh -c` de ssh que la contiene. Usar `--parar`.

# Actualización (29 nov 2026, ~21:05) — micrófono y voz en la mp1 (autorizado por Bruno)
- **Pines confirmados:** CN5 12 = PD2 (SAI4_SCK_A), 35 = PD0 (SAI4_FS_A), 38 = PD1 (SAI4_SD_A).
  - La tabla del CN5 viene de la búsqueda sobre UM3385 y la wiki de ST (no se pudieron descargar). El AF5 = SAI4 lo confirma `pinconf-pins` del kernel.
  - Son los mismos 3 pines del overlay, con los papeles bien cableados (en el mensaje el orden PD0/1/2 estaba cambiado).
- **Overlay:**
  - Respaldo `/boot/mmc0_extlinux/extlinux.conf.antes_microfono_20261129`.
  - `microfono.dtbo` en `/boot/devicetree/`, más una línea `FDTOVERLAYS`. `fdtoverlay` sobre el dtb real: OK.
  - Tras reiniciar sale la tarjeta `MicExterno` (card 0); la del DK pasa a card 1.
- **Micrófono:**
  - Primero daba ceros exactos. Bruno corrigió el cableado y aparecieron datos: 24 bits, el byte bajo en 0, el canal derecho en 0 (L/R a GND).
  - En banda de voz (100 Hz–4 kHz): silencio −68 dBFS; aplausos −26 a −33 dBFS RMS (picos de −2 dBFS); "hola" fuerte de cerca −24 dBFS.
  - La voz normal a 30 cm casi no se distingue del ruido: hay que hablar cerca.
  - Sin filtrar, la deriva < 10 Hz (el micro se asienta al arrancar el reloj) tapa la voz.
  - Las grabaciones se hicieron en `/tmp` (RAM) y se borraron.
- **vosk 0.3.45** (rueda aarch64) **y srt 3.5.3** (rueda pura, porque vosk importa `srt`), con `pip --no-deps`.
  - Ruedas en `/home/root/voz/ruedas/` y modelo en `/home/root/voz/vosk-model-small-es-0.42`.
  - Carga en 4.6 s.
  - Escuchando usa 52–75 % de un núcleo y ~165 MB.
- **`reconocimiento.py` tal cual:** 8/8 palabras (hola, iniciar, pausa, terminar ×2).
- **Agregado solo (c) + (e):** en `voz/reconocimiento.py` (la entrega queda intacta; en la mp1, como `reconocimiento_entrega.py`). Publica `{"palabra","conf"}` en `mascota/voz` (paho, `connect_async`), con el modelo por defecto en `/home/root/voz/`.
- **Cadena completa con el cuerpo real:** voz real → cuerpo → visión falsa. 2 sesiones y 9/9 palabras; todo en el mismo segundo.
  - inicio → CALIBRANDO → LEYENDO;
  - pausa → PAUSA 30;
  - iniciar → reanuda;
  - terminar → fin → RESUMEN 10 s → SIN_SESION;
  - hola: sin comando;
  - la pausa en NO_LEYENDO congela la energía en 93.4.
- **Cuerpo nuevo grabado:** otra MAC, `80:f3:da:53:80:8c`. Recibe **.130** del DHCP, no .11 (la concesión fija es de la MAC vieja `…f4:40`). Funciona; **falta** cambiar la MAC en `40-wlan0-ap.network` (no se tocó).
- **Reinicios:**
  - Arranque con overlay: OK, todo en ~25 s.
  - **Reinicio 1: OK** (clientes a los 40 s).
  - **Reinicio 2: FALLA.** hostapd se quedó en `COUNTRY_UPDATE` y el AP no emitió durante ~4 min; ni cámara ni cuerpo (llegaron a los ~4 min).
  - Siguiendo la regla, **se restauró `extlinux.conf`** (copia con overlay en `extlinux.conf.con_microfono_20261129`).
  - Reinicio de verificación sin overlay: todo OK salvo el micro; los clientes, a los 70 s (el 22 nov eran 15–18 s).
  - **El retraso del AP también ocurre sin overlay** (es hostapd/brcmfmac con `country_code=MX`, no el SAI4).
- **Mañana (P06/P07):**
  - la mp1 arranca sin overlay;
  - si la cámara no aparece, esperar hasta 5 min o (con permiso de Bruno) `ssh mp1c 'systemctl restart hostapd'`;
  - antes de grabar, `date -s`.
- **Pendiente, con permiso:**
  - arreglar la espera de COUNTRY_UPDATE (propuesta: `ExecStartPre=/usr/sbin/iw reg set MX` en el override de hostapd), y luego reaplicar el overlay (`cp extlinux.conf.con_microfono_20261129 extlinux.conf`) y hacer 3 reinicios;
  - (a) gramática, (b) numpy, (d) servicio systemd;
  - la medición de 3 min con la voz corriendo.

# Actualización (29 nov 2026, ~17:25) — cuerpo nuevo: lógica, ojos, panza y actuadores
- **Diseño aprobado (Bruno), con cambios:**
  - sin botón: la sesión se controla con la voz y, de respaldo, con `mosquitto_pub`;
  - TB6612FNG: STBY 4, PWMA 25, AIN1 26, AIN2 27, PWMB 32, BIN1 33, BIN2 23;
  - servo en el 17, fijo en `SERVO_ANGULO` (90 provisional; se elige con el visor);
  - se entra a JUEGO con la mano a < 10 cm durante 3 s.
  - Anotado en el registro de decisiones del contexto (§12).
- **`sentidos/robot_lector/` reescrito:**
  - `logica.cpp`: función pura con los 9 estados;
  - `red.cpp`: suscrito a `mascota/vision/estado` y `mascota/voz`; publica en `mascota/vision/control` y `mascota/cuerpo/estado`;
  - `cara.cpp`: un ojo simétrico por pantalla;
  - `panza.cpp`: en Wire1 18/19;
  - `actuadores.cpp`: STBY en LOW como lo primero de `setup()`.
  - Los archivos viejos están en `sentidos/respaldo_29nov/`.
- **Medido:**
  - `pruebas_logica/correr.sh`: 473/473 comprobaciones.
  - Compila con `esp32:esp32:esp32`: 975 KB (74 %), sin advertencias propias.
  - Prueba de punta a punta con el cuerpo simulado (la misma `logica.cpp` por ctypes) y `vision_falsa.py --prueba` sobre el broker de la mp1: todo bien. La pausa dura 30.1 s, SIN_VISION llega a ~6 s y RESUMEN dura 10.0 s.
- **`camara_stream.ino` modificado:** es el firmware de diagnóstico de huecos del 22 nov, escrito por Claude y grabado por OTA. Es lo que corre la cámara hoy; nunca se le hizo commit.
- **Falta:**
  - que Bruno grabe el cuerpo;
  - la prueba de punta a punta con el ESP32 real (`prueba_cuerpo.sh` y `vision_falsa.py --prueba`);
  - confirmar que la placa es WROOM;
  - el VL53L0X (biblioteca de Pololu) para el modo juego, si sobra tiempo.
- **Mañana, después de P06 y P07:** voz (a)–(e), vosk, overlay con respaldo de `extlinux.conf`, 5 reinicios y la medición de 3 min.

# Actualización (29 nov 2026, ~16:50) — integración cuerpo + voz, punto 1 (solo lectura)
- **Resuelto:** el reinicio de la mp1 del 28 nov lo causó Bruno (la desconectó); no fue la placa. Hoy a las 16:43 la mp1 llevaba 3 min encendida y su reloj marcaba 04:31 UTC (hay que correr `date -s` antes de grabar).
- **Voz** descomprimida en `voz/entrega_robot/` (el modelo de Vosk está en `.gitignore`).
- **Estado de la voz en la mp1:**
  - el overlay no está aplicado: sin `FDTOVERLAYS` en `extlinux.conf` y sin la tarjeta `MicExterno`;
  - `vosk` no está instalado (sí `cffi`, `requests`, `tqdm`, `paho` 2.0 y `numpy` 1.26; faltan `srt` y `websockets`);
  - no hay `voz/` ni en `/root` ni en `/home/root`.
- **Overlay:** PD0/PD1/PD2 en AF5 (SAI4). Esos pines están libres en la mp1 (`UNCLAIMED`) y solo los nombra el `ospi-port1` sin usar. Probado en la laptop con `fdtoverlay`: se aplica sin error.
- **Cuerpo (`sentidos/robot_lector`):**
  - ojos en I2C por hardware (21/22);
  - segunda pantalla en I2C por software (4/5);
  - botón en GPIO2 (pin de arranque);
  - sin código de VL53L0X, motores ni servo;
  - sin sesión cuenta como "leyendo" (la energía sube).
- **Siguiente:** que Bruno apruebe el diseño (punto 2), con los pines del puente H y del servo.

# Actualización (28 nov 2026, ~20:40) — NPU no pasa; congelamiento
- **YOLO26 `.nb` (Developer Cloud, ~92 % NPU):** motor NPU, 26 ms por inferencia, 64/136 ms por cuadro (CPU 240/490). Celular 99.7 % de ventanas iguales, 0 falsas; **libro 56 %** (69.7 % con `book_conf` 0.05) → **no pasa, el detector se queda en la CPU.** Antes se corrigió un error de entrada NCHW no contigua (0 detecciones en la 1ª corrida).
- `vision-congelada`: pruebas, commit con etiqueta, mp1 = laptop (md5), `/home/root/npu_prueba/` borrado. Detalle en `decisiones_vision.md`.
- **Pendiente antes del lunes:** corrida de 3 min con la cámara real presionando Enter ×3 y `# prueba` (`--sesion marcas`) y revisar el JSON y la columna `marca`.

# Actualización (28 nov 2026, ~17:00) — cámara real y stream
- 3 min con la cámara real: 1.79 fps (40 repetidos = huecos del stream), detector p95 259 ms, edad p95 239 ms; CSV completo, replay = vivo 88/88. Marcas: Bruno no presionó; **pendiente la corrida de 3 min presionando Enter ×3 y `# prueba`.**
- Stream con el robot montado: 4.87 fps, 0 huecos > 2 s, RSSI −45/−50 (mejor que el 22 nov). Los huecos son envíos TCP lentos (limitación conocida); repetidos 11 % ≈ P04/P05 (15/14 %).

# Actualización (28 nov 2026, 16:45) — V9 con estados publicados en vivo; nuevo calendario
- **Calendario nuevo (Bruno):** 3 min con la cámara real ahora; Developer Cloud después; **límite NPU 18:30**; `vision-congelada` en cuanto se decida (~19:00).
- **V9 mide lo publicado en vivo** en las sesiones de `mascota_vivo` (P06, P07); el replay solo comprueba (columna «Replay = vivo», %). `record_exp02` sigue con replay. Sesión de la mp1 del 27 nov: 87/87. 171 pruebas pasan. Anotado en `decisiones_vision.md`.
- Pendiente antes de congelar: resultado de los 3 min con cámara real, `.nb` (o detector en CPU con el porqué), pruebas, commit + etiqueta, copiar a la mp1 lo que difiera (con respaldo y md5), borrar `/home/root/npu_prueba/`.

# Actualización (27 nov 2026, noche) — montaje fijo, dashboard deshabilitado, mascota_vivo probado en la mp1
- **Confirmado (Bruno):** la regla decide si una variante reemplaza a la actual; se queda la actual; RNF-02 es un riesgo anotado. **Montaje fijo P06–P07:** 50 cm con cinta, 15 cm de altura, 45°, celular a la vista (en `comandos_P06_P07.md`, `protocolo_observador.md` y `decisiones_vision.md`). P05: 55 cm y celular no detectado, anotado.
- **dashboard.service deshabilitado** (autorizado): CPU libre 74 → 97 %, weston ya no se reinicia. Revertir: `systemctl enable --now dashboard.service` (copia y nota en `/home/root/respaldo_dashboard_20261127/`).
- **`mascota_vivo --guion exp02` funciona en la mp1** (stream falso local): 1.95 fps, edad p95 230 ms, detector p95 247 ms, 9 repetidos, marcas guardadas. **Falta la cámara real: sáb 28 a las 9:00.** Plan B del lunes, si falla: `record_exp02` con solo L_anuncio/FA_anuncio (ya anotado).
- **V9:** herramienta, fps, cámara (distancia/altura/ángulo) por sesión y nota fija de condiciones (ajuste del robot con `record_exp02` a 1.35 fps; prueba con `mascota_vivo` a 2 fps). Replay con la misma calibración que corrió en vivo (mínimo de 90 cuadros, no 100). 169 pruebas pasan.
- `scripts/stream_falso.py` ahora vive en el repo (el scratchpad se borra solo).
- **Sábado 28:**
  1. 9:00: 3 min con la cámara real.
  2. Developer Cloud, y `validar_npu.sh` antes de las 13:00.
  3. Si pasa, copiar `detector.py` y el `.nb` (autorizado, con respaldo y md5).
  4. 14:00: pruebas, `decisiones_vision.md` y commit con la etiqueta `vision-congelada`.
  5. Copiar a la mp1 los archivos del commit que difieran, con md5.
  6. Borrar `/home/root/npu_prueba/` y confirmar.

# Actualización (27 nov 2026, noche) — P05 dentro, no cambia ningún umbral, plan B del detector rechazado
- **P05:** `20261126_P05_robot` (`record_exp02`, 1.345 fps, 10/10 pasos, `fin_por: guion`, sin marcas) copiada y en `ajuste`. P01 robot no se graba.
- **Propuestas con P03 + P04 + P05 robot:** ninguna pasa la regla, así que **se queda la actual y no cambia ningún valor por defecto**. Ojo: la actual da FA_obs 1.515 en el robot; **RNF-02 (< 1) en riesgo para el lunes.** Detalle en `decisiones_vision.md` (27 nov).
- **Detector en la NPU:**
  - Plan B (SSD) **rechazado**: libro 66.6 % de ventanas iguales.
  - `scripts/validar_npu.sh <archivo.nb>` probado de punta a punta (~15 min).
  - **Plan A:** Bruno sube el YOLO26 a la Developer Cloud el 28 por la mañana (`vision_mascota/board/NPU_DEVELOPER_CLOUD.md`). Riesgo: pesos por canal y capas de atención, así que puede caer en la GPU.
  - **Límite: sáb 28 a las 13:00**; si no pasa, se queda en la CPU.
- **V9 listo:** `scripts/evaluate.py` (RNF-01 por evento con L_obs/L_anuncio, RNF-02 con FA_obs/FA_anuncio, fps y ms, matriz por ventana), probado con ajuste; el candado rechaza `--abrir-prueba` con sesiones de ajuste. **168 pruebas pasan.**
- **Comandos del lunes:** `contexto_2/comandos_P06_P07.md`. **`mascota_vivo --guion exp02` nunca se ha corrido en la mp1 con la cámara real:** hacer los 3 min de encuadre el sábado.
- **dashboard.service:** es de otro proyecto (12 jun 2026). Se cae y se reinicia 3 veces por minuto (~9 % de CPU). Se detiene el lunes con `systemctl stop`; hoy no se tocó.
- **Sábado 28:**
  1. Validar el `.nb` (si llega).
  2. Si pasa, copiar a la mp1 `detector.py` y el `.nb` (pedir permiso).
  3. Correr todas las pruebas.
  4. Actualizar `decisiones_vision.md`.
  5. Hacer el commit con la etiqueta `vision-congelada` a las 14:00.
  6. Borrar `/home/root/npu_prueba/` de la mp1 y confirmar.
  7. Hacer los 3 min de encuadre.

# Actualización (26 nov 2026) — bloque A listo, B con P03/P04, C empezado
- **Calendario nuevo:** P01 y P05 robot hoy 26; umbrales congelados el **sáb 28 a las 14:00** (etiqueta `vision-congelada`); P06–P07 el **lun 30**. Detector en la NPU con plazo el **vie 27 a las 20:00**.
- **A (hecho):** commit `e3a70cf` (solo visión y `contexto_2/`; fuera `board/red_ap/`, `sentidos/`, `firmware_sentidos/`). En la mp1, respaldo en `vision_mascota/respaldo_20261126_antes_e3a70cf/` y 5 archivos copiados, md5 OK. Comandos de grabación en el chat del 26 nov. La cámara no respondía a las 23:03 (hora de la mp1 sin ajustar). En la mp1 hay un `dashboard.service` (GTK) en reinicio continuo: no se tocó.
- **B, regla fija** (en `decisiones_vision.md`), ahora en el reporte de `propuestas_exp02.py`, con parpadeo (episodios < 4 s y cambios por minuto) y % del paso celular en alarma. **Con P03/P04 robot pasan `actual` y `C1`; gana `actual`.**
  - C2+C3 falla en parpadeo (+1 episodio de 3.9 s en P04) y en celular (P01 webcam 43 → 29 %).
  - C3 falla en parpadeo (2 → 3).
  - Las variantes con A1 fallan en las falsas alarmas del robot (2.2) y empeoran la webcam.
  - **Falta repetirlo con P01 y P05.**
- **C:** backend `stai` del detector implementado (YOLO `.nb` o SSD de X-LINUX-AI; misma letterbox, NMS y cadencia) y `scripts/comparar_detector.py` (regla fija). 164 pruebas pasan.
  - SSD en la NPU: 75 ms por cuadro con 2 vistas (CPU en la mp1: 252 ms). En 60 cuadros de P01 webcam, el libro coincide en 0 % de las ventanas (conf mediana 0.05 contra 0.21): **no pasa así**.
  - **Plan A bloqueado:** falta `stedgeai` (ST Edge AI Core o Developer Cloud, con cuenta myST).
  - Cuadros de P01 webcam en `/home/root/npu_prueba/` de la mp1: **se borran al terminar la validación**.

# Actualización (25 nov 2026, noche) — listo para decidir el jueves 26 (plan A o B)
- **Regla:** si el robot no vuelve el jueves 26 a las 12:00, se decide solo con P03 y P04 robot (**plan B**). Umbrales, `states.py`, `window.py`, `baseline.py` y `pipeline.py` sin cambio; **los valores por defecto los decide Bruno el 26**.
- **Script de decisión:** `scripts/propuestas_p01_p05.sh` sin argumentos = plan B; `… 20261126` = copia P01/P05 `robot2fps` por `mp1c`, valida y agrega a `ajuste`. Probado con una placa falsa: agrega, es idempotente, no pisa un archivo distinto y rechaza P06 o una sesión interrumpida.
- **Corregido:** la prueba saltada (buscaba `contexto/`, hoy `contexto_2/`); una sesión repetida ahora se llama `robot2fpsb` y no `_2`, porque el candado dejaba `_2` fuera del ajuste. `--calib` contra `a.pasos[0]` ya tiene prueba. **160 pruebas pasan, 0 saltadas.**
- **e2e repetida:** 1.99 fps, 9 repetidos (el hueco de 4.5 s) y 347/347 ventanas iguales vivo = replay.
- **Protocolo del observador:** `contexto_2/protocolo_observador.md`. `x`+Enter anula las marcas del paso y `#` es nota. Agregado a la definición de latencia **antes** de abrir la prueba.
- **Pendiente:**
  1. Bruno confirma que L_obs/FA_obs deciden y aprueba `x`/`#`.
  2. Copiar a la mp1 `mascota_vivo.py`, `grabador.py`, `latencia.py`, `exp02.py` y `evaluacion.py` (**con confirmación**).
  3. Probar con la cámara real.
  4. Grabar P01 y P05.
  5. Decidir.
- `record_exp02.py` sigue nombrando `_2` las repetidas: si se usa, mover la fallida a `descartadas/` antes de repetir.

# Actualización (25 nov 2026) — propuestas, definición de latencia y grabación con el sistema real
- **El robot no estuvo disponible; P01 y P05 siguen sin grabar.** Umbrales y `states.py` sin cambio.
- `mascota_vivo --guion exp02` graba guion, CSV y JSON de exp02 con el sistema real (2 fps, detector en hilo) y marcas del observador con Enter. `--guion` solo sigue siendo el de 380 s. **Falta copiarlo a la mp1 y probarlo con la cámara real.**
- **Definición de latencia fija** y tabla de propuestas en `decisiones_vision.md` (25 nov).
- **Siguiente:** grabar P01 y P05 → `scripts/propuestas_p01_p05.sh AAAAMMDD` (agrega a `ajuste` y reporta) → decidir `book_ok`, piso del celular y salida. Confirmar que L_obs/FA_obs deciden RNF-01/02.

# Actualización (23 nov 2026, noche) — P03 y P04 con la cámara del robot
- `20261123_P03_robot` y `_P04_robot` copiadas y en `ajuste`; diagnóstico en `decisiones_vision.md`. Umbrales sin cambio.
- **Siguiente:** grabar P01 y P05 con la misma herramienta (poner la hora, `sync` al final); decidir `book_ok` y piso de área del celular con las 4 robot; decidir con qué herramienta se graba P06–P07 antes de abrirlas.

# Actualización (22 nov 2026, noche) — initrd, huecos explicados, V2b lista
- `extlinux.conf`: `roottimeout=30 init_fatal_sh=1` aplicado (respaldo `.antes_roottimeout_20261122`); 5 reinicios OK.
- **Huecos del stream:** firmware de diagnóstico en la cámara (OTA). `fb_get` ≤ 1 ms; los 25 huecos coinciden con envíos TCP lentos → no es la captura, no se tocó xclk. Limitación conocida (ver `decisiones_vision.md`).
- **Siguiente:** V2b (`v2b_libro_ventanas.py`, 5 casos de 60 s) para decidir `sin_libro`.

# Actualización (22 nov 2026, tarde) — arranque, U-Boot y huecos
- **Corrección de los cuadros repetidos** en `mascota_vivo` (`vivo.py`: `SoloNuevos` + `Republicador`), 124 pruebas, copiado a la mp1. Ver `decisiones_vision.md`.
- **Arranque probado:** 1 en frío + 6 reinicios: AP, DHCP, mosquitto y clientes solos en ~15–18 s de Linux. Tablas en `vision_mascota/board/red_ap/mediciones.md`; lista en `vision_mascota/board/ARRANQUE.md`.
- `extlinux.conf`: `DEFAULT`/`PROMPT 0`/`TIMEOUT 10` (respaldo `.orig_20261122`). Laptop: regla udev `99-stlink-sin-modemmanager.rules` (ModemManager mandaba `AT` a la consola).
- **Riesgo abierto:** 1 de 8 arranques la SD tardó 13 s y el initrd (`roottimeout` 5 s) se quedó mudo. **Propuesto, sin aplicar:** `roottimeout=30 init_fatal_sh=1` en el `APPEND`.
- Respaldo de la SD: `~/respaldo_mp1_sd_20261122.img.gz` (restaurar: ver `ARRANQUE.md`).
- **Siguiente:** OTA de diagnóstico de la cámara (contadores en `/status`, cruzar con `measure_stream`; si es la captura, `xclk` 20 → 16 MHz). Luego V2b (`v2b_libro_ventanas.py`) para decidir `sin_libro`.

# Actualización (22 nov 2026) — la mp1 es el punto de acceso `mascota-red`
- **Red nueva, activa y persistente:** hostapd habilitado (wpa_supplicant deshabilitado) en la mp1, `mascota-red`, canal 1, 192.168.50.1. Cámara en modo estación en **.10** (stream `http://192.168.50.10:81/stream`), cuerpo en **.11**, broker en **.1**. Archivos y script en `vision_mascota/board/red_ap/` (`red_ap.sh estado|regresar`); clave en `clave_red.secret` y respaldos de firmware en `firmware_sentidos/respaldo_red/` (no se suben).
- **Medido (tabla en `vision_mascota/board/red_ap/mediciones.md` y `decisiones_vision.md`):** línea base 4.34 fps / 4 huecos; AP canal 1 **4.51 fps / 2 huecos**; AP canal 6 4.42 / 3. Cuerpo 6/6 sin cortes en las tres. Se queda el canal 1.
- **Pendiente 1:** los huecos de ~4.5 s salen con cualquier canal y topología → diagnosticar en la cámara (serie o contadores en `/status` con `fb_get` y `send_chunk` lentos).
- **Pendiente 2:** **no se probó un reinicio de la mp1** con hostapd habilitado (que levante solo el AP, la IP .1 y el DHCP). Hacerlo antes de la entrega. Por el cable `mp1c` hay acceso aunque falle.
- **Pendiente 3:** `mascota_vivo` ahora se corre con `--src http://192.168.50.10:81/stream --mqtt localhost`. `mascota_vivo.py` en la mp1 no se actualizó (solo cambió el texto de ayuda).
- El ESP32 del cuerpo traía otro programa (CAN/MCP2515); se regrabó. **Etiquetar las placas.**
- El reloj de la mp1 marca 17 nov (sin NTP): no confiar en las fechas de sus logs.
- **Subir a claude.ai:** `contexto_robot_mascota.md` (§5, §6, riesgos 8–9, registro de decisiones), `decisiones_vision.md` (22 nov) y `aprendizajes.md`.

# Actualización (19 nov 2026, demo) — cuerpo grabado y probado con la mp1
- mp1 ya en Linux; mosquitto activo; `mascota_vivo.py` y `prueba_cuerpo.sh` copiados (md5 igual).
- **Cuerpo no conectaba al Wi-Fi: contraseña equivocada.** Ni `sentidos/robot_lector/secrets.h` ni `firmware_sentidos/camara_stream/secrets.h` coinciden con la clave real de la cámara (la mp1 la tiene como PSK hex). Se puso en el `secrets.h` del cuerpo el **PSK de 64 hex de la mp1** y se regrabó → `[wifi]` a 2.8 s, `[mqtt] ok` a 3.2 s. Respaldo del `secrets.h` viejo en el scratchpad. **Pendiente:** actualizar `camara_stream/secrets.h` con la clave real.
- USB del cuerpo: `usb1-port6 disabled by hub (EMI?)` + `error -71`; se arregló cambiando el cable.
- `prueba_cuerpo.sh 1`: el cuerpo recibió LEYENDO, celular, ausente y LEYENDO final; **perdió DUDA y parte de LEYENDO** por 2 cortes (Wi-Fi caído 68–88 s; MQTT sin mensajes 94–120 s). RSSI −77 a −85 dBm en todos (antes −57) → enlace débil.
- **Segunda prueba (cámara en cargador de pared, antena GPS, mp1 a ~50 cm): sin cortes.** El cuerpo recibió los 6 pasos, cada uno <1 s después de publicarlo; 0 desconexiones, 0 reinicios, 0 `cmd`. RSSI: cámara ve −49/−53 y −71/−74; mp1 ve −67/−70. Suficiente para la demo; sigue pendiente una antena de 2.4 GHz.
- **Botón fantasma:** en cada arranque sale `{"cmd":"inicio"}` a los 1.9 s sin tocar (GPIO2). Se pierde porque MQTT aún no conecta; no llegó nada a `mascota/vision/control` durante la prueba.

# Actualización (19 nov 2026) — verificación antes de la demo
- Re-verificado: `estados.*` = los de Descargas; compila visión (964 KB) y botón (319 KB); visor con letras grandes revisado en imagen; 119 pruebas pasan **con `.venv`** (con el python del sistema fallan 7 por falta de tflite/cv2 viejo, no por el cambio).
- Puerto del cuerpo: CP2102 = `/dev/ttyUSB1` (el CH340 `/dev/ttyUSB0` es la base de la ESP32-CAM).
- mp1 sin respuesta por `mp1` ni `mp1c`: **falta copiar `mascota_vivo.py` y `prueba_cuerpo.sh`**.

# Actualización (18 nov 2026) — cuerpo completo, prueba sin visión y visor para la demo
- `estados.h/.cpp` reales (de Descargas) copiados a `sentidos/robot_lector/`. Se dejó el `sensor.cpp` corregido (= `mqtt_nuevo` + las 4 correcciones del 16 nov); `config.h` y `secrets.h` (`MQTT_HOST 192.168.4.200`) ya estaban.
- **Compila** con `esp32:esp32:esp32`: visión 964 KB, botón (`-DFUENTE_SENSOR=0`) 319 KB. **Sin grabar** (lo graba Bruno).
- `sentidos/prueba_cuerpo.sh`: publica cada 2 s LEYENDO → NO_LEYENDO/celular → LEYENDO → DUDA → NO_LEYENDO/ausente → LEYENDO (104 s por vuelta; argumento = vueltas). Probado en seco con un `mosquitto_pub` falso; **falta copiarlo a la mp1** (no respondía).
- Visor `--stream`: `hud()` de `mascota_vivo.py` ahora muestra estado, motivo y `d / umbral` en letras grandes (solo dibujo; 119 pruebas pasan). **Falta copiarlo a la mp1.** Umbrales y `states.py` sin cambios.

# Actualización (17 nov 2026) — prueba con --stream y V2b preparada
- **Prueba con `--stream` (180 s, Bruno):** celular y DUDA sí funcionan con la cámara final. **Defecto principal:** sin libro, sin celular y sin hacer nada marca LEYENDO, porque `sin_libro` está apagada desde el 8 nov (con la webcam el libro plano no entraba en cuadro). Con el OV5640 (~100°) el libro y las manos sí salen.
- **Con poca luz la imagen sale morada.** Pendiente medir si afecta a la pose (presencia y puntos de la cara con luz normal vs. poca luz).
- **V2b lista** (`scripts/v2b_libro_ventanas.py`, ya en la mp1; 4 pruebas nuevas, 119 pasan): 5 casos de 60 s anunciados; book_frac por ventana con conf ≥ 0.10 y ≥ 0.05, conf. mediana/máx de book, área de la caja, presencia; separación con libro vs sin libro y mejor umbral. **No se cambiaron umbrales ni `states.py`.**

# Actualización (17 nov 2026, madrugada) — primera corrida con --guion (no válida)
- `vivo_20261117_031202_stai` (+ `_guion.txt`): 2.00 fps, edad p95 364 ms, detector p95 625 ms, 0 reconexiones, MQTT conectado. **No sirve para evaluar los estados:** Bruno miraba la terminal para seguir los pasos (calibró girando la cabeza; ausente falso en "leer"; en "salir" siguió en cuadro; en "regresa" no estaba). Celular 0.00 en todo el paso 5 (sí aparece 0.12 en pasos 1 y 6).
- Señal real a vigilar: presencia 0.5–0.9 aun sentado (cuadros sin persona). Revisar el encuadre con `--stream` antes de repetir.
- **Siguiente (con el equipo):** repetir el guion con un compañero que lea los pasos en voz alta; quien lee no ve la terminal.
- **Regla (Bruno, 17 nov):** quien hace el guion en vivo debe ser **P01–P04** (ajuste). P05–P06 no participan en nada antes de la prueba final; si no, lo que se ajuste con su corrida contamina la medición de RNF-01/RNF-02.

# Actualización (16 nov 2026, noche) — cuerpo por MQTT, guion y broker en la mp1
- **Arquitectura nueva** (anotada en contexto §5, §6, §7.6, §12): el ESP32 cuerpo (`sentidos/robot_lector`) usa **2 OLED SH1106** (sin ojos WS2812, servo ni bocina), **calcula la energía él mismo** y el **broker Mosquitto va en la mp1**. La red de todo es la SoftAP `mascota-cam`.
- **Cuerpo con Wi-Fi/MQTT:** `sentidos/sensor.cpp`, `config.h`, `secrets.h` vienen de Claude chat (`sentidos/mqtt_nuevo/`, sin tocar); originales en `sentidos/respaldo_8nov/`. Correcciones: (1) el botón decide `inicio`/`fin` según si llegan estados (antes, una variable local que se desincronizaba); (2) sin mensajes por 6 s cuenta como leyendo (antes conservaba un `NO_LEYENDO` y la energía seguía bajando tras `fin`); (3) `setConnectionTimeout(1000)`; (4) `#ifndef FUENTE_SENSOR`.
- **Compila** (esp32:esp32:esp32, PubSubClient 2.8, ArduinoJson 7.4.2, U8g2 2.36.19) en modo visión (964 KB, 73 %) y botón (318 KB, 24 %), **pero con un `estados.h/.cpp` de relleno**: el real no está en el repo ni en la papelera.
- **Para compilar/grabar de verdad:** el `.ino` está en `sentidos/robot_lector/` y los `.cpp/.h` en `sentidos/`; Arduino solo compila lo que está en la carpeta del sketch → mover todo (con `estados.*` y `secrets.h`) a `sentidos/robot_lector/`. En `secrets.h`, `MQTT_HOST` sigue en `"192.168.4.X"`.
- **`mascota_vivo.py --guion`** (`src/mascota_vision/guion.py`, 4 pruebas nuevas, 115 pasan): anuncia los 8 pasos (380 s) con aviso 5 s antes, columna `paso` en el CSV, termina sola e imprime/guarda la tabla por paso (`*_guion.txt`): estados publicados, 1.ª transición y segundos hasta el estado esperado. Probado en la PC con un stream falso; **falta copiarlo a la mp1**.
- **mp1 (aprobado por Bruno y hecho):**
  - Mosquitto 2.0.22 + `mosquitto-clients` + `python3-paho-mqtt` 2.0.0 instalados (feed ST `scarthgap/untested`, por IZZI con rutas temporales `0.0.0.0/1` y `128.0.0.0/1` vía wlan0, ya quitadas: la ruta estática del cable `default via 192.168.1.254` ganaba).
  - `/etc/mosquitto/conf.d/mascota.conf` = `board/mosquitto_mascota.conf`; `include_dir` agregado a `mosquitto.conf` (original en `mosquitto.conf.orig`). Escucha en `0.0.0.0:1883`; pub/sub probado por localhost y por .200.
  - `/etc/systemd/system/mosquitto.service`: copia de la unidad con `After=network.target` (sin `network-online`): `systemd-networkd-wait-online` falla a los 2 min por `usb0` sin cable y retrasaba al broker. Se deshace con `rm` + `daemon-reload`.
  - Wi-Fi: IZZI con `disabled=1` en `wpa_supplicant-wlan0.conf` (respaldo `.bak_20261116`); queda solo `mascota-cam`. Para volver a IZZI: borrar esa línea y `wpa_cli -i wlan0 reconfigure`.
  - IP fija: `/etc/systemd/network/50-wlan0-mascota.network` (Match SSID=mascota-cam, DHCP + `Address=192.168.4.200/24`). wlan0 tiene .200 y .2. Cámara responde en `/status` (55 °C sin stream).
  - Código de visión copiado a la mp1 (`--guion` y paho verificados). **No se probó un reinicio.**
- **Sketch del cuerpo** movido a `sentidos/robot_lector/` con `MQTT_HOST "192.168.4.200"`. **Falta `estados.h/.cpp`** (los consigue Bruno), luego compilar y grabar.
- **Siguiente:** correr `mascota_vivo --guion --mqtt localhost` en la mp1 (Bruno) y revisar la tabla; con `estados.*`, grabar el cuerpo y probar el botón con `--esperar-inicio`.
- **Latencia (sin cambiar nada):** la visión llega a DUDA `mirando_fuera` a ~20–22 s, ausente ~10–14 s; el cuerpo suma 5 s de gracia. Propuesta: que `estados.cpp` use el estado completo (DUDA de la visión = DUDA del cuerpo, sin quitar energía; NO_LEYENDO = pierde energía sin gracia; sin sesión = energía en pausa).

# Actualización (16 nov 2026) — cámara verificada
- Cámara **derecha y sin espejo** tras reacomodarla físicamente (firmware `vflip 0 / hmirror 1` se queda). Nitidez 232 en `/capture` (~190 sin los puntos), brillo ~110, pose 4/5 cara (score 0.87).
- **Puntos negros** (columnas fijas x ≈ 205/238, cada 16 filas): **no afectan** — `scripts/test_puntos.py` muestra el mismo cambio que un control invisible (brillo+1). No se quitan.
- **Bug corregido:** el detector nunca funcionaba en la placa (`cv2.dnn` no existe) y el hilo moría en silencio. NMS ahora en numpy; ya copiado a la `mp1`. Columna celular del CSV corregida.
- La `mp1` arrancó en U-Boot otra vez (se usó `boot` por `/dev/ttyACM0`); `mp1` (Wi-Fi IZZI) no responde porque wlan0 está en `mascota-cam`: usar `ssh mp1c`.
- **`measure_stream` 5 min: 4.97 fps, 0 huecos > 2 s, 0 reconexiones** → cumple.
- La cámara se reinició sola y la `mp1` saltó a IZZI (prioridad en `wpa_supplicant`); se regresó con `wpa_cli select_network 1` (no persiste). Pendiente: dejar la `mp1` solo en `mascota-cam` (pedir confirmación).
- **`mascota_vivo` 270 s con la cámara final** (`data/vivo_20261116_223127_stai.csv`): LEYENDO a los 92 s (thr 3.1); ciclo 2.00 fps, edad p95 276 ms, pose p95 55 ms, detector p95 621 ms, 0 reconexiones; detector ya marca celular/libro en la placa. **No sirve para evaluar estados:** Bruno no conocía el guion e hizo cosas libres (solo salió `celular` a los 256 s; presencia siempre 1.00).
- **Código de las pantallas** recibido en `sentidos/` (`robot_lector.ino`, `cara`, `graficos`, `cuerpo`, `sensor`, `config.h`); sin revisar. **Esperar instrucciones de Bruno antes de editar nada.**
- Bruno va a discutir con Claude chat cómo seguir. Pendientes: guion escrito para la prueba en vivo (que el script anuncie los pasos), dejar la `mp1` solo en `mascota-cam`.

# Actualización (15 nov 2026) — cámara en configuración final
- `camara_stream` en **SoftAP `mascota-cam`**, sleep off, TX 19.5 dBm, tope 5 fps. `mp1` asociada (RSSI −57 dBm). Transporte OK: `mascota_vivo` a 2.00 fps, 0 reconexiones.
- **CALIBRANDO eterno = imagen del OV5640 girada 180°** (la pose no ve persona). Firmware corregido por PID (OV5640 vflip 0 / hmirror 1), compilado, **falta grabar** (RST varias veces) y verificar espejo con una hoja con letras.
- Imagen borrosa y con niebla morada (nitidez ~48, meta ≥ 200): limpiar lente/quitar película e inclinar la cámara hacia abajo. Si sigue borrosa, ¿OV5640 autofocus?
- `mascota_vivo` imprime latido cada 10 s y resumen de fps/edad del cuadro; `measure_stream` sin `statistics`. Ya copiados a la `mp1`.
- Siguiente: grabar → `/capture` (nitidez, pose 5/5) → `measure_stream` 5 min → `mascota_vivo` 4 min con guion. Criterio: stream ≥ 5 fps sin huecos > 2 s; ciclo 2 fps con edad p95 < 500 ms.

# Actualización (14 nov 2026, noche) — ESP32-CAM + mp1
- ESP32-CAM con **OV5640** funcionando (antes: "camera not supported" = flex mal asentado). `camara_stream` en modo **estación IZZI-291E** (solo para desarrollo; el robot final vuelve a SoftAP `mascota-cam`).
- Base MB: el auto-reset NO funciona; para grabar por USB hay que presionar RST de la ESP32-CAM varias veces. Plan: usar OTA (falta `sudo ufw allow from 192.168.0.0/24 to any port 40000 proto tcp` y señal mejor).
- Antena: puesta una de GPS (1.5 GHz, no es de Wi-Fi). Cámara RSSI −82 dBm. Conseguir antena de 2.4 GHz IPEX.
- Cable laptop↔mp1 OK (0.4 ms, `ssh mp1c`). mp1 en IZZI por wlan0 (192.168.0.25, −66 dBm), cámara 192.168.0.24.
- Stream medido **desde la mp1**: 8.83 fps, p50 100 ms, p95 148 ms, 1 hueco de 2.6 s en 25 s. Desde la laptop solo 0.41 fps (pendiente revisar).
- `measure_stream.py` falla en la placa: no existe el módulo `statistics`.
- Sin grabar aún: escaneo de redes al fallar la conexión (`camara_stream.ino`). `firmware_sentidos/blink_led/` y `diagnostico_cam/` creados.

# Dónde nos quedamos (12 nov 2026, tarde)
## Hecho
- P03 y P04 grabados y revisados (no hay que regrabar).
- **Split:** ajuste = P01–P04; prueba = P05–P06 (sin grabar). `data/exp02/split.json` con candado.
- **V5 reajustado, V6 y V7 terminados y en commit** (111 pruebas). Detalle y números en `decisiones_vision.md` (12 nov).
- MQTT probado con `mosquitto_sub` contra un broker temporal. **En la laptop no está instalado mosquitto** (`sudo apt install mosquitto mosquitto-clients`).
- Auditor y probador (agentes) revisaron todo; correcciones aplicadas.

## Números de V6 en ajuste (aún no cumple)
- mirando_fuera 20.5–22.5 s (meta < 20), ausente 10–14.5 s (meta < 10), celular 8.5 s cuando se ve.
- Falsas alarmas 1.4 cada 10 min (meta < 1); 3 de 4 son de P03.

## Siguiente, en orden
1. Decidir: ¿`absent_enter` 0.7 (ausente en ~8.5 s, más frágil) o aceptar ~10.5 s y ajustar el RNF?
2. Investigar P03 (umbral d bajo, 15 % de lectura en alarma).
   - Avisar al equipo de la mascota: el id de sesión ahora es `AAAAMMDD_HHMMSS` y `inicio` se ignora si ya hay sesión.
3. Grabar **una sesión de ajuste con la cámara del robot** (OV5640) antes de P05–P06: las áreas del celular dependen de la lente.
4. Grabar P05–P06 y medir una sola vez con `--abrir-prueba`.
5. V9 `evaluate.py` (tabla final), V1 en la `mp1` (detector en la NPU), probar `mascota_vivo.py --mqtt` en la placa.
6. Actualizar `vision_mascota/CLAUDE.md` (todavía describe los estados viejos).

# Dónde nos quedamos (9 nov 2026, tarde)
## Hecho
- **Replay de P01 en la NPU** (`ssh mp1c`, por cable): `20261109_P01_guion_frames_replay_stai.csv`, 23.7 ms p50 de pose. Cuadros **borrados de la placa**. Código de la placa sincronizado.
- **PC contra NPU = piso de ruido del JPEG** (pitch 0.58° mediana / 8.0° p95) → NPU equivalente; umbrales de la PC valen en la placa.
- **Hallazgo:** los puntos clave del modelo INT8 caen en una rejilla de ~4.3 px → pitch y `nose_drop` valen 0 exacto en ~25 % de cuadros. En V5, estadísticos por ventana.
- La `mp1` se queda en U-Boot al encender: arrancar con `boot` por `/dev/ttyACM0`.

## Siguiente, en orden
1. Grabar P03–P04 (**personas distintas** a P01/P02; mismo encuadre; celular **visible en el cuadro**).
2. `data/exp02/split.json` (Bruno decide ajuste/prueba) con el candado en código.
3. ~~V5~~ **hecho (noche):** presencia con cara, celular con área < 0.08, `book_frac` solo evidencia; `scripts/eval_v5.py`; `phone_enter` 0.15. Ver `decisiones_vision.md`.
4. Correr `eval_v5.py` con P03–P04 (validación de los umbrales sin reajustar).
5. (Opcional) Evitar que U-Boot se detenga al encender (`bootdelay`/stdin) — tocaría el entorno de U-Boot: **pedir confirmación**.

# Dónde nos quedamos (9 nov 2026, ~12:00)
## Hecho hoy
- **Sesiones reales grabadas:** `data/exp02/20261109_P01_guion` y `_P02_guion` (10/10 pasos, ~700 s, 2.00 filas/s, 0 fallos, **ambas con cuadros**). Estaturas: P02 169 cm (medido); P01 un poco más alto, sin medir (169 como estimación, nota en su JSON).
- `20261108_P01_guion` = intento cortado (113 s), **fuera del split**.
- **Replay de P01 en la PC** hecho → `20261109_P01_guion_frames_replay_tflite.csv`.
- Detalle completo en `decisiones_vision.md` (sección 9 nov).

## Hallazgos (resumen)
1. **El libro sostenido se detecta como `cell phone`** (41–47 % de cuadros, hasta 0.73) → la regla dura del celular daría falsos avisos. Filtro propuesto: área de caja < ~0.08 (celular real ~0.06; libro 0.1–0.5) y/o solape con `book`.
2. **El celular real casi no se ve** (P01 31 %, P02 0 %: queda cortado abajo). La cabeza sí cambia (pitch de P02: 35° → 18°).
3. **"Ausente" no está vacío:** P02 se queda de pie al fondo y cuenta como presente → la presencia necesita tamaño o distancia mínimos.
4. **Segunda persona en cuadro** (P02, `mirando_fuera`, 82 %) → asegurar que se elija a la persona más cercana o más grande.
5. **La línea base cambia mucho entre personas** (pitch al leer: ~5° P01 contra ~35° P02, con estatura casi igual) → calibración por persona confirmada. P02 pierde el pitch en el 35–50 % de los cuadros (cabello sobre las orejas).
6. **Piso de ruido (en vivo contra replay, solo por el JPEG):** pitch con ~1° de mediana y ~7° de p95; `nose_ear_dx` inestable (corr. 0.79). PC contra NPU se compara contra este ruido; en V5 se usan estadísticos por ventana.

## Siguiente, en orden
1. **Replay de P01 en la `mp1` (NPU):** copiar `data/exp02/20261109_P01_guion_frames/` (~100 MB, cara del participante; **pedir confirmación antes de copiar**) y correr allá
   `python3 scripts/replay_frames.py --src data/exp02/20261109_P01_guion_frames/ --backend stai --model auto --det-backend ninguno`
   Luego, en la PC: `replay_frames.py --comparar <replay_tflite.csv> <replay_stai.csv>` (replay contra replay). Al terminar, borrar los cuadros de la placa.
2. Grabar P03–P04 (mismo encuadre; con el celular **visible en el cuadro**).
3. `data/exp02/split.json` (Bruno decide quién va en ajuste y quién en prueba) con el candado en código.
4. V5: `book_frac`, `phone_frac` (con filtro de área), `presence_frac` (con tamaño mínimo) en `window.py`.

## Preguntas abiertas
- ¿Descartar los primeros 3 s de cada paso al analizar? (propuesta: sí; P02 tardó 10 s en salir en `ausente`)
- ¿Cambiar el guion de `celular` para que el teléfono quede a la vista, o aceptar que solo lo detecte la cabeza?
- ¿Simular la alternancia de vistas de `mascota_vivo` en V5?
- ¿Qué número de RNF es privacidad (RNF-06 en CLAUDE.md contra RNF-04/05 en §9)?
- Grupo B (placa): `--src auto` debe exigir USB; detector en serie lento; `--det-backend stai` sin implementar.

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
