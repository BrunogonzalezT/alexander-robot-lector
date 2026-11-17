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
