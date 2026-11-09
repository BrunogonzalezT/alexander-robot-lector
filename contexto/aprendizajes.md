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
