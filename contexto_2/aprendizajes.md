# Bitácora de aprendizaje

Conceptos clave del proyecto, en pocas líneas. Claude agrega viñetas al cerrar cada tarea. Sirve para estudiar y para la defensa.

## Visión en la NPU (18 oct 2026)
- **Cuantización INT8:** el modelo usa enteros de 8 bits en lugar de flotantes. Es ~4× más pequeño y la NPU lo corre mucho más rápido, a cambio de perder un poco de precisión. Cuantizado "por tensor" es el formato que mejor aprovecha la NPU de la MP257 (~18 ms frente a ~100 ms "por canal").
- **NBG:** el modelo ya compilado para la NPU de la MP257. Se carga directo, sin convertirlo en cada arranque.
- **Letterbox:** reducir la imagen sin deformarla, rellenando los bordes. Después hay que deshacer la escala para regresar las coordenadas a la imagen original.
- **NMS (non-maximum suppression):** el modelo propone muchas cajas para la misma persona; NMS se queda con la mejor y descarta las que se enciman.
- **Hilo de "cuadro más reciente":** a 2 fps no hay que procesar cuadros viejos que se quedaron en el búfer de la cámara. Un hilo lee sin parar y el algoritmo toma siempre el último cuadro.

## Experimento 01 y línea base (18 oct 2026)
- **AUC:** probabilidad de que un cuadro de "distraído" tenga un valor más extremo que uno de "concentrado". 0.5 = el rasgo no sirve; 1 = separa perfecto. Es más honesto que comparar medianas, porque no depende de unos pocos cuadros.
- **Mahalanobis:** es como un z-score para varios rasgos a la vez. Divide cada diferencia entre la variación normal de ese rasgo y considera la correlación entre rasgos: "cabeza baja + nariz baja" juntos cuentan como una sola señal, no como dos.
- **Calibración robusta y piso de varianza:** se descarta el 10 % de cuadros más raros de la calibración (por si el niño se distrae justo ahí). Además, un rasgo casi constante recibe una varianza mínima; si no, cualquier cambio diminuto daría una distancia enorme.
- **Histéresis:** se entra a "anómalo" con d > umbral y se sale con d < 0.8·umbral. Evita que el estado parpadee cuando d ronda el umbral, igual que el termostato de un calentador.

## ESP32-CAM transmitiendo (1 nov 2026)
- **MJPEG por HTTP:** el servidor manda una "página" que nunca termina, con un JPEG tras otro separados por una marca (`multipart/x-mixed-replace`). Es más simple que UDP porque TCP ya reenvía lo que se pierde y no hay que partir los JPEG en paquetes.
- **Pines de arranque (strapping) del ESP32:** si IO0 está en bajo al reiniciar, el chip entra en modo de grabación ("waiting for download") en lugar de correr el programa. La base MB controla IO0 con las líneas DTR/RTS del USB; por eso a veces se queda atorada.
- **OTA (over-the-air):** grabar el firmware por Wi-Fi. Necesita dos particiones de programa: escribe la nueva mientras corre la vieja y, al terminar, cambia de una a otra.

## Detector de libro y celular (1 nov 2026)
- **COCO-80:** conjunto de datos con 80 clases de objetos comunes. Un YOLO entrenado en él detecta `book` (73) y `cell phone` (67) sin entrenar nada nuevo. Hay que verificar los índices con las etiquetas del modelo.
- **Cajas normalizadas:** algunos modelos dan las coordenadas como fracción (0–1) del tamaño de la entrada y otros en píxeles. Si se interpretan mal, todas las cajas salen diminutas o fuera de lugar. Se valida con una imagen conocida antes de confiar en el modelo.
- **Dos vistas (cuadro completo + recorte):** reducir VGA a 320 hace que un celular de ~35 px quede en ~17 px; recortar la zona de trabajo lo mantiene grande para el detector.

## Red sin internet y cámara (7 nov 2026)
- **SoftAP:** el ESP32 hace de "router": crea su propia red Wi-Fi, se pone una IP fija (192.168.4.1) y reparte IPs por DHCP a quien se conecte. No necesita módem ni internet.
- **`priority` en wpa_supplicant:** si varias redes guardadas están visibles, se conecta a la de mayor prioridad; si esa desaparece, cae a la otra. Así la placa usa la cámara cuando existe y el módem cuando no.
- **systemd-networkd usa el primer archivo `.network` que coincide** (orden alfabético): un `05-...` no le gana a un `01-...` para la misma interfaz.
- **DVP vs MIPI CSI-2:** DVP manda los píxeles en paralelo (8 cables de datos + relojes); CSI-2 en serie diferencial a alta velocidad. No son compatibles sin un puente.
- **Hilo para la tarea lenta:** si la pose tarda 30 ms y el detector 500 ms, correrlos en serie hace que todo vaya al paso del lento. En un hilo aparte que siempre toma el cuadro más nuevo, la pose sigue a 2 fps y el detector "se pone al día" cuando puede.

## V2: libro y celular (8 nov 2026)
- **Nitidez = varianza del Laplaciano:** el Laplaciano resalta bordes; si la imagen está borrosa casi no hay bordes y la varianza es baja (aquí 3 desenfocada vs ~300 enfocada). Sirve para revisar el enfoque antes de grabar.
- **Separar causas con controles:** para saber si fallaba la cámara, el código o la cuantización se cambió una cosa a la vez: imagen limpia de COCO (descarta la cámara), mismo modelo en flotante (descarta la cuantización), índices verificados con los metadatos (descarta el código).
- **Clase débil:** aunque un modelo "conozca" una clase, su confianza puede ser baja siempre (`book` ≈ 0.1–0.2 en YOLO26n). El umbral se ajusta por clase y se mide con casos vacíos para controlar los falsos positivos.

## Experimento 02: grabación (8 nov 2026)
- **Reloj monotónico:** para programar "cada 0.5 s" se usa `time.monotonic()`, que nunca salta hacia atrás; la hora del sistema puede cambiar si NTP la corrige y descuadra los tiempos.
- **Latencia humana en etiquetas por guion:** la persona tarda 2–5 s en hacer lo que pide la pantalla, así que los primeros segundos de cada paso tienen etiqueta "equivocada". Se descartan al analizar en vez de corregirlos a mano.
- **Encuadre como decisión de diseño:** con una sola cámara de campo angosto no caben cabeza y mesa; se prioriza la señal principal (pose de la cabeza) y el detector queda como evidencia auxiliar.

## Experimento 02: sesiones reales (9 nov 2026)
- **Confusión entre clases:** un detector puede tomar un objeto por otro parecido (libro sostenido → "cell phone" con 0.7). Antes de crear una regla dura con una clase, hay que medir sus falsos positivos en los casos que se le parecen, no solo en el cuadro vacío.
- **Rasgos geométricos para desempatar:** el tamaño de la caja (celular ~6 % del cuadro contra libro > 10 %) separa clases que el modelo confunde, sin reentrenar.
- **Línea base por persona:** dos personas leyendo dan pitch de ~5° y ~35°. Un umbral fijo fallaría con una de las dos; por eso se calibra en los primeros 90 s de cada sesión.
- **Piso de ruido:** pasar los mismos cuadros por el modelo después de recomprimirlos en JPEG ya cambia el pitch ~1° en la mediana y ~7° en el p95. Cualquier comparación (PC contra NPU, un modelo contra otro) se juzga contra ese ruido base: una diferencia más chica que él no significa nada.

## PC contra NPU (9 nov 2026)
- **Validar el despliegue contra el ruido base:** la NPU difiere de la PC lo mismo que una recompresión JPEG (pitch ~0.6° mediana, ~8° p95), así que se declara equivalente; no hace falta reajustar umbrales para la placa.
- **Cuantización de la salida:** un modelo INT8 entrega coordenadas en escalones (~4.3 px aquí). Si la señal es una diferencia pequeña (nariz contra oreja), cae en el mismo escalón y sale 0 exacto; promediar varios cuadros "suaviza" los escalones.
- **Privacidad en la práctica:** los cuadros con cara se copian a la placa solo para la prueba y se borran al terminar; se conserva únicamente el CSV de rasgos.

## V5: reglas por ventana (9 nov 2026)
- **Definir "presente" según lo que importa:** la pose detecta cuerpos, pero a la mascota le importa un niño frente a la tarea. Pedir al menos un punto de la cara elimina a quien pasa de espaldas o está al fondo.
- **Filtro geométrico contra confusiones:** un umbral de área (< 8 % del cuadro) quitó el 100 % de los "celulares" que en realidad eran libros, sin reentrenar el modelo.
- **Fracción con denominador correcto:** si el detector no corre en un cuadro, ese cuadro no cuenta como "sin celular"; se excluye del denominador (`None`), si no, la fracción se diluye.

## Calidad de datos del exp02: P03–P04 (12 nov 2026)
- **Revisar antes de regrabar:** primero se mide por paso (presencia, puntos de la cara, celular, pausas). Regrabar solo si falta lo que el experimento necesita. Aquí no faltaba nada.
- **Un cambio de montaje también es dato:** la cámara quedó del lado contrario. Como los rasgos se normalizan con `facing`, esas sesiones prueban que el sistema no depende del lado.
- **Las pausas se etiquetan, no se borran:** las filas `x` siguen en el CSV y el evaluador las salta. Así se sabe qué se excluyó y por qué.

## Split, máquina de estados y MQTT (12 nov 2026)
- **Candado ajuste/prueba:** si ajustas umbrales y mides con los mismos datos, el resultado sale mejor de lo que es. El candado está en el código (no en la buena voluntad): la prueba solo se abre con el código en commit y deja registro.
- **Histéresis:** se entra a un estado con un umbral y se sale con otro más exigente (presencia 0.5 / 0.7). Así el estado no parpadea cuando la señal ronda el umbral.
- **Una métrica también tiene errores:** contar solo las alarmas que "empiezan" en lectura escondía las que venían arrastradas, y redondear 20.5 a 20 escondía un incumplimiento. Hay que auditar el evaluador igual que el código.
- **MQTT desacopla:** la visión publica un JSON con un contrato fijo y la mascota se suscribe; cada parte se prueba sola (`replay_mqtt.py` + `mosquitto_sub`). El tópico de control va en sentido contrario.
- **Evidencia a favor contra regla dura:** el libro no se ve siempre, así que no puede ser requisito; pero cuando sí se ve, sirve para perdonar una postura rara.

## Limpieza de código sin cambiar el comportamiento (12 nov 2026)
- **Foto antes y después:** se guarda la salida de los scripts de evaluación antes de limpiar y se compara con `diff` al final. Si cambia un número, la "limpieza" cambió el comportamiento.
- **"Sin uso" no es lo mismo que "muerto":** las herramientas (`ruff`, `vulture`) marcan funciones que llama una librería (`do_GET`, callbacks de MQTT) o que solo corren en la placa. Cada hallazgo se revisa a mano.
- **Reportar primero, borrar después:** de 6 candidatos se quitaron 4; los otros 2 eran código duplicado y datos sin leer, que no estorban y sí tenían riesgo.

## 15 nov 2026 — ESP32-CAM en configuración final
- **Servidor HTTP de un solo hilo:** el httpd de ESP-IDF atiende las peticiones de un servidor en serie; un handler de stream que nunca regresa bloquea a cualquier otro cliente de ese puerto. Por eso `/status` vive en otro servidor (puerto 80).
- **Ajustes del radio después de levantar la red:** `setSleep`/`setTxPower` antes de `softAP()` o `begin()` pueden perderse porque el driver se reinicializa; se aplican después.
- **"Funciona" ≠ "sirve":** el stream iba a 2 fps sin cortes, pero la imagen estaba girada 180° y la pose no veía a nadie. Antes de culpar al algoritmo, mira una foto real y mide nitidez (varianza del Laplaciano).

## 16 nov 2026 — verificación de la orientación de la cámara
- **Girar 180° ≠ voltear:** un giro de 180° invierte los dos ejes; el texto queda de cabeza *y* se lee de derecha a izquierda. Si al girar la foto 180° el texto se lee bien, no hay espejo extra. Un solo volteo vertical deja el texto de cabeza pero en orden normal.
- **Verifica que el cambio realmente corre:** si la imagen no cambia después de "corregir" el firmware, primero confirma que lo grabado es lo nuevo (versión o volteos en `/status`) antes de cambiar la lógica.
- **La pose puede detectar a una persona de cabeza** (aquí 5/5 puntos de la cara), pero los rasgos geométricos (pitch, caída de la nariz) salen invertidos; que detecte no significa que la imagen esté bien.
- **Un defecto periódico delata su origen:** puntos en las mismas columnas y cada 16 filas en todas las fotos no son ruido aleatorio (ese cambiaría de lugar); el 16 coincide con los bloques del JPEG, así que apunta al sensor o al codificador, no al Wi-Fi.
- **Prueba A/B con control:** para saber si un defecto importa, compara "con defecto" contra "sin defecto" *y* contra un cambio que sabes que no importa (subir 1 nivel de brillo). Si el defecto cambia lo mismo que el control, el cambio es ruido del modelo, no culpa del defecto.
- **Una métrica también puede engañar:** los puntos negros son bordes falsos y suben la varianza del Laplaciano (~20 %); la "nitidez" medía en parte el defecto.
- **Los hilos que mueren en silencio son peligrosos:** una excepción dentro de un `Thread` no detiene el programa; el sistema siguió "funcionando" sin detector. Siempre `try` + mensaje en el ciclo del hilo.

## 16 nov 2026 (noche) — cuerpo por MQTT y guion en vivo
- **El estado se deduce de lo que llega, no de una variable local:** un botón que "recuerda" si la sesión está activa se desincroniza en cuanto el otro lado se reinicia; preguntar "¿me están llegando estados?" siempre dice la verdad.
- **Las tolerancias se suman en serie:** si la visión ya espera ~10 s antes de DUDA y el cuerpo agrega 5 s de gracia, el niño ve la reacción a los ~25 s. Cada capa debe saber qué tolerancia ya aplicó la anterior.
- **Un `bool` pierde información:** "leyendo sí/no" no puede decir "no sé" (DUDA) ni "no hay sesión"; por eso hay que mandar el estado completo hasta la capa que decide la reacción.

## 18 nov 2026 — cuerpo completo y prueba sin visión
- **Arduino solo compila lo que está en la carpeta del sketch:** los `.cpp/.h` sueltos en otra carpeta no existen para el compilador; por eso todo va en `sentidos/robot_lector/`.
- **Un `#define` se puede forzar desde fuera:** con `#ifndef FUENTE_SENSOR` en `config.h`, `--build-property compiler.cpp.extra_flags=-DFUENTE_SENSOR=0` compila el modo botón sin editar el archivo.
- **Probar cada pieza con entradas falsas:** publicar con `mosquitto_pub` los mismos JSON que mandaría la visión prueba el cuerpo solo; si algo falla, ya sabes que no es la cámara.
- **Las pruebas dependen del entorno:** con el python del sistema fallaban 7 (sin tflite, OpenCV distinto); en `.venv` pasan las 119. Antes de culpar al código, confirma que corres con el mismo intérprete.
- **Nombra los puertos por su chip, no por su número:** `/dev/serial/by-id/...CP2102...` siempre es el cuerpo; `/dev/ttyUSB1` puede cambiar al reconectar.

## 19 nov 2026 — demo: cuerpo conectado
- **WPA2 guarda la clave como PSK = PBKDF2(contraseña, SSID):** con eso se puede comparar qué contraseña es la correcta sin mostrarla, y el ESP32 acepta el PSK de 64 hex directo en `WiFi.begin`.
- **`error -71` en USB = señal corrupta (cable/alimentación), no código:** el kernel lo dice en `journalctl -k`; primero cambia el cable.
- **−80 dBm o peor en 2.4 GHz = enlace que se cae:** los mensajes se pierden aunque todo el software esté bien; la solución es antena/posición, no reintentos.


## 22 nov 2026 — la mp1 como punto de acceso
- **Para separar dos causas, cambia una sola cosa a la vez:** línea base, luego la topología con el mismo canal y después otro canal. Como los huecos de ~4.5 s salieron en las tres configuraciones, no son del canal ni de quién hace de AP.
- **Basura en el serie a cualquier velocidad = otro programa, no un cable malo:** probando varias velocidades, a 100 000 baud se leyó texto (`MCP2515`). La placa traía un firmware de otro proyecto.
- **systemd-networkd puede elegir la configuración según el modo del Wi-Fi** (`WLANInterfaceType=ap`). Así el mismo `wlan0` es AP o cliente según qué servicio corra, hostapd o wpa_supplicant, y regresar no borra archivos. Ojo: un `.network` nuevo necesita `networkctl reload`.
- **OTA evita el USB:** la cámara se regrabó por Wi-Fi desde la mp1 con `espota.py`, y si falla conserva el firmware anterior, porque OTA escribe en la otra partición.
- **Un cuadro repetido no es un cuadro nuevo:** si la cámara se atora, "el más reciente" sigue siendo el mismo, y contarlo 9 veces inflaba la ventana (un solo celular → 45 %). Se filtra por la marca de tiempo del cuadro, no por cuántas veces se leyó.
- **Una consola serie también es una entrada:** U-Boot detiene el arranque con cualquier byte. Una terminal que contesta `ESC[6n` y ModemManager, que manda `AT` a todo `/dev/ttyACM*`, se lo mandan sin que nadie toque el teclado.
- **Las fallas raras salen al repetir:** la SD apareció tarde en 1 de 8 arranques. Un solo reinicio exitoso no prueba nada; el initrd esperaba solo 5 s (`roottimeout`).
- **Medir cada tramo separa las causas:** cronometrar `fb_get` y el envío por separado mostró que la cámara tenía el cuadro listo en 1 ms y que se atoraba el envío. Sin eso, el cambio de xclk habría sido a ciegas.
- **TCP con poco búfer espera el RTO:** si se pierde un paquete y hay menos de 3 segmentos detrás, no llegan los 3 ACK duplicados de la retransmisión rápida. El emisor espera ~1 s, y el doble si se pierde otra vez.
- **`init_fatal_sh`:** si el initrd falla, deja un shell en vez de colgarse. Ante una falla rara es mejor una placa que se puede revisar que una muda.

## 2026-11-23 — Split final y grabación sin pantalla
- **Split ajuste/prueba por participante:** ajuste = P01–P05, prueba = P06–P07. Separar por persona (no por cuadro) evita que el modelo "conozca" a quien lo evalúa.
- **Guion headless:** en la mp1 sin pantalla, `record_exp02.py --headless` ahora acepta el guion y anuncia cada paso en la terminal; la etiqueta sale del tiempo del guion (sin teclas ni pausa).

## 23 nov 2026 — Diagnóstico de P03 y P04 con la cámara del robot
- **Que una señal valga 0 sin libro no basta:** separa solo si leyendo casi nunca vale 0. `book_frac` falla en lo segundo (P04 leyó 70 s sin que se detectara el libro).
- **Una regla puede volverse dañina al cambiar la cámara:** `book_ok` evitaba falsas alarmas cuando el libro casi no se veía; ahora que se ve siempre, tapa `mirando_fuera`. Contraprueba: apagar solo esa regla y ver qué cambia.
- **Latencia medida = retraso de la persona + del sistema:** el celular apareció 6–7 s después del anuncio, así que medir desde el anuncio hace casi imposible el < 10 s.

## 25 nov 2026 — Propuestas y definición de latencia
- **Definir la métrica antes de ver la prueba:** si se elige "desde el anuncio" o "desde que se ve" después de medir, uno tiende a escoger la que sale mejor. Por eso se fija por escrito y se reportan las dos.
- **El inicio del evento lo marca una persona, no el mismo detector:** si el detector decide cuándo empezó el celular, los segundos que tardó en verlo desaparecen de la latencia.
- **Diseñar con unas sesiones y confirmar con otras, también dentro de "ajuste":** P03–P04 inventan las variantes; P01 y P05 dicen si sirven.

## 25 nov 2026 (noche) — Protocolo del observador y verificaciones
- **Una prueba que se salta sin avisar no prueba nada:** al renombrar `contexto/` a `contexto_2/`, la prueba que compara el guion del código con el documento quedó en "skipped". Un `skip` también se revisa.
- **Errores humanos con regla escrita:** si el observador se adelanta, `x` + Enter anula esa marca. Sin una regla así, cada error se corrige "a ojo" después de ver los resultados, que es lo que se quiere evitar.
- **Los nombres de archivo también son contrato:** el candado trata lo que sigue a `_` como derivado; una sesión repetida `_2` habría quedado fuera del ajuste. Ahora se llama `robot2fpsb`.

## 26 nov 2026 — Regla de decisión y detector en la NPU
- **Regla de decisión escrita antes de ver los datos:** con criterios fijos (falsas, webcam, parpadeo, celular), "actual" también compite; si nadie la supera, no se cambia nada. Así se evita adoptar una mejora que es solo ruido.
- **NPU = modelo compilado (.nb):** el runtime de ST usa la NPU solo con un NBG; un ONNX o un TFLite sin compilar se va a la CPU o la GPU. Por eso hay que convertir el modelo con `stedgeai`, no basta con cambiar el backend.
- **Cambiar de modelo cambia las confianzas:** el SSD ve el libro con 0.05 donde el YOLO26 ve 0.21. Antes de cambiar de modelo se compara la decisión por ventana, no solo los ms.

## 27 nov 2026 — P05, regla de decisión y V9
- **El redondeo puede esconder un incumplimiento:** las falsas de la actual se veían como "1.5" y eran 1.515. Las condiciones se evalúan con el valor exacto y se reporta con decimales suficientes.
- **Una regla "se acepta si…" sirve para cambiar, no para quedarse:** si ninguna propuesta pasa, se queda lo que hay, aunque lo que hay tampoco cumpla. Eso no lo arregla: es un riesgo que se anota (RNF-02).
- **Por canal vs. por tensor:** en la cuantización por canal, cada filtro tiene su propia escala (más precisa); por tensor, toda la capa comparte una. Los aceleradores simples, como la NPU del MP2, rinden mejor por tensor.

## 27 nov 2026 (noche) — Probar en la placa y replicar lo que corrió en vivo
- **Probar en el hardware real aunque falte la cámara:** un stream falso servido desde la misma mp1 mide lo que importa (fps con pose y detector en la placa) sin depender de la ESP32-CAM.
- **La evaluación debe repetir la misma configuración que corrió en vivo:** un parámetro escondido (mínimo de cuadros para calibrar: 90 en vivo, 100 en el replay) bastó para que vivo y replay no coincidieran. Se arregla en la evaluación, no cambiando el sistema.
- **Un servicio que falla en bucle también cuesta:** el dashboard nunca arrancaba, pero relanzarlo consumía ~23 % de la CPU de la placa.

## 28 nov 2026 — Medir lo que hizo el sistema, no una reconstrucción
- **Publicado vs replay:** el resultado de una prueba es lo que el sistema publicó en vivo (columna `estado` del CSV). Un replay es una reconstrucción: sirve para comprobar que el código evaluado es el mismo, no para sustituir lo que pasó.
- **% de coincidencia como control:** si replay y vivo coinciden ~100 %, el código y los parámetros son los mismos; si no, algo cambió (hilo del detector, calibración, versión) y hay que explicarlo antes de reportar.
- **Una prueba que falla a propósito:** se cambió una ventana publicada y se verificó que el V9 cuenta la publicada y no la del replay. Así se prueba qué fuente manda.

## 28 nov 2026 — Separar radio, cámara y receptor
- **RSSI y fps del stream solo miden el radio:** con −45 dBm y 4.87 fps sin otro lector, la señal no es el problema; los huecos vienen de otra parte.
- **Contadores en el emisor:** `/status` distingue captura lenta (`fb_get`) de envío lento (TCP). Si la captura es de 1 ms y el envío tarda 1–2.5 s, el cuadro estaba listo y lo que se atora es la entrega.
- **Comparar proporciones, no cuentas:** 40 repetidos en 3 min (11 %) se compara con P04/P05 (15 %/14 %) porque las sesiones duran distinto.

## 28 nov 2026 (noche) — Validar el detector en la NPU
- **Strides vs memoria:** `transpose()` en NumPy no mueve datos, solo cambia cómo se recorren. Una API que lee el búfer crudo (como `set_input` de la NPU) ve el orden original; hay que usar `np.ascontiguousarray`. Síntoma: cero detecciones, no detecciones malas.
- **"Corre en la NPU" no es "decide igual":** el modelo corría ~92 % en la NPU y 3.7 veces más rápido, pero el libro coincidió solo 56 % de las ventanas con la CPU. La regla fija mide la decisión, no la velocidad.
- **Reajustar un umbral no arregla un corrimiento disparejo:** bajar `book_conf` hasta el piso (0.05) solo subió el libro a 69.7 %; cuando el modelo no ve el objeto, ningún umbral lo recupera.

## Integración de voz y cuerpo (29 nov)
- **Pinmux del STM32MP2:** `0x3006` = pin 0x30 (48 = puerto D, línea 0 → PD0) y función 6 = AF5. La función 0 es GPIO, la función n+1 es AFn, y 17 es analógico.
- **Probar un overlay sin tocar la placa:** se copia el `.dtb` de la placa y se ejecuta `fdtoverlay -i base.dtb -o nuevo.dtb overlay.dtbo` en la laptop. Si falla aquí, también fallaría en U-Boot. `pinmux-pins` en debugfs dice si algún driver ya usa esos pines.
- **Varios OLED con la misma dirección en un bus I2C reciben los mismos bytes:** muestran la misma imagen y no se pueden reflejar. Por eso los dos ojos necesitan expresiones simétricas.
- **Lógica pura = se prueba sin hardware:** si la máquina de estados no toca pines ni red (recibe el tiempo en ms y devuelve comandos), se compila con g++ en la laptop. La misma `.cpp` se puede cargar desde Python con ctypes para simular el cuerpo entero contra el broker real.
- **Pines del ESP32 que conviene evitar:** 0, 2, 5, 12 y 15 (de arranque), 6–11 (flash), 1 y 3 (USB serie), 34–39 (solo entrada) y 16/17 en los módulos WROVER (PSRAM). Un STBY con resistencia de bajada mantiene los motores apagados mientras el chip arranca.
- **Comandos idempotentes y estado por id de sesión:** el cuerpo ignora los mensajes de la sesión a la que ya mandó "fin". Si esa sesión sigue publicando, repite "fin": así un mensaje perdido no deja al robot desincronizado.

- **Cero exacto ≠ silencio:** un micrófono MEMS siempre tiene ruido; si todas las muestras valen 0 (un solo valor distinto), el micro no está manejando la línea SD (alimentación o cable). El número de valores distintos es una prueba rápida.
- **Medir la voz en su banda:** el INMP441 tarda en asentarse cuando arranca el reloj y deja una deriva < 10 Hz mucho más fuerte que la voz. Filtrar 100 Hz–4 kHz antes del RMS separa silencio (−68 dBFS) de aplausos (−30 dBFS).
- **hostapd con `country_code` espera un evento del driver (COUNTRY_UPDATE):** si el driver tarda en confirmarlo, `systemctl is-active` dice `active` pero el AP no emite. Hay que revisar `hostapd_cli status` (`state=ENABLED`), no solo el servicio.

- **U8g2 y el segundo I2C en ESP32:** las clases `_2ND_HW_I2C` compilan pero no mandan nada, porque U8g2 solo activa Wire1 si la placa define `WIRE_INTERFACES_COUNT > 1` (el core ESP32 no lo define). La solución es un callback de bus propio (`u8g2_Setup_...(&u8g2, rot, miCallback, u8x8_gpio_and_delay_arduino)`).
- **Velocidad I2C:** un esclavo puede contestar a 100 kHz y no a 400 kHz (err 5 = timeout en el core ESP32), por pull-ups débiles o cables largos. Bajar el reloj es la primera prueba.
- **Supervisor de procesos:** un `main.py` que lanza a los hijos en su propia sesión (`start_new_session`) controla el orden de apagado (SIGINT → espera → kill) y puede relanzar al que se caiga, sin depender de systemd.
- **Hijos sin huérfanos:** lanzar cada hijo en su propio grupo (`setsid`) permite detenerlo completo con `killpg` (incluye nietos como `arecord`). `prctl(PR_SET_PDEATHSIG, SIGTERM)` cubre el caso en que al padre lo matan con `kill -9`.
- **Espera exponencial (backoff):** relanzar con 2, 4, 8… s evita martillar un recurso caído (la cámara) y reinicia la cuenta cuando el proceso ya corrió estable.
- **Gramática en Vosk:** `KaldiRecognizer(model, 16000, json.dumps([...palabras, "[unk]"]))` limita el decodificador a esas palabras. Todo lo demás sale como `[unk]` y se ignora, así que hay menos falsos comandos y menos CPU.
- **Vectorizar con numpy sin cambiar el resultado:** `//` de numpy en int64 redondea hacia abajo igual que el de Python. Una prueba byte por byte contra el código original (con extremos y tamaños raros) demuestra que el cambio es solo de velocidad (25× en la mp1).
- **Estado COUNTRY_UPDATE de hostapd:** hostapd solo espera el aviso del driver si el país del kernel difiere del de `country_code`. Fijar el dominio con `iw reg set MX` antes de arrancar hostapd (`ExecStartPre`) quita la espera: el AP quedó listo a los 14 s en 5/5 reinicios.
- **Gramática y confianza en Vosk:** con una gramática cerrada, la confianza por palabra sale en 1.0, así que el umbral deja de filtrar. Lo que no es comando lo descarta la entrada `[unk]`.
