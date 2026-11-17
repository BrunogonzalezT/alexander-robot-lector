# Robot Mascota (proyecto completo)

Proyecto escolar de **Sistemas Embebidos Avanzados**, en un equipo de 5. Es un robot mascota de escritorio que acompaña a un niño de 6 a 12 años mientras hace la tarea: detecta distracciones con visión y reacciona con cariño, sin castigos.


## Cómo trabajar conmigo (modo asistente)
- **Prioridad: terminar rápido y bien.** Ve directo a la solución: escribe el código, pruébalo y avísame cuando funcione. Nada de lecciones largas si no las pido.
- **Español, respuestas cortas.** Al terminar una tarea, di qué hiciste, qué mediste y qué sigue, en 3–5 líneas.
- **Una línea de "por qué"** solo en decisiones de diseño importantes, por ejemplo: *"Usé Mahalanobis porque considera la correlación entre rasgos"*.
- **Explicaciones solo cuando las pida**, con frases como "explícame…", "¿por qué…?" o "enséñame…". Ahí sí, explica como maestro: con un ejemplo y sin jerga innecesaria.
- **Bitácora de aprendizaje:** al cerrar cada tarea, agrega 2–3 viñetas a `contexto_2/aprendizajes.md` con el concepto clave, en una o dos líneas cada uno. Es para que yo estudie después y para preparar la defensa ante el profesor.
- **Decide tú lo que sea rutinario** (nombres, estructura, librerías estándar). Pregúntame solo si la decisión cambia el diseño, cuesta dinero o es irreversible.
- **Confirmación obligatoria** antes de borrar, instalar o reiniciar algo en una placa (`ssh mp1 ...`).

## Lee primero
- `contexto_2/contexto_robot_mascota.md`: el sistema completo: arquitectura, hardware, energía, requisitos RF/RNF, cronograma, riesgos y registro de decisiones. **Es la fuente de verdad.**
- `contexto_2/decisiones_vision.md`: decisiones y mediciones del módulo de visión.
- La placa de visión (MP257 #1) se accede con `ssh mp1` (alias en `~/.ssh/config`). Proyecto en `/home/root/vision_mascota`.

## Estructura del repositorio
| Carpeta | Contenido | Estado |
|---|---|---|
| `contexto_2/` | Documentos de diseño (copias de los del proyecto en claude.ai) | Al día al 18 oct 2026 |
| `vision_mascota/` | Visión en la STM32MP257 #1 (NPU). Tiene su propio `CLAUDE.md` | Pose en la NPU funcionando |
| `firmware_sentidos/` | ESP32-CAM: JPEG del OV5640 + audio del INMP441 | Por crear |
| `firmware_cuerpo/` | ESP32: motores N20, servo, ojos WS2812, audio, sensores de borde, batería | Por crear |
| `casa/` | MP257 #2: MQTT, máquina de estados de la mascota, voz, estadísticas, app | Por crear |

## Reglas
- Antes de correr en una placa (`ssh root@...`) un comando que borre, instale o reinicie algo, explícame qué hace y pide confirmación.
- Cuando se tome una decisión importante, anótala en el documento de `contexto_2/` que corresponda (sección "Registro de decisiones" o `decisiones_vision.md`). Recuérdame subir esos cambios al proyecto de claude.ai.
- Privacidad (RNF-06): nunca guardar imágenes ni audio del niño en el producto final.
