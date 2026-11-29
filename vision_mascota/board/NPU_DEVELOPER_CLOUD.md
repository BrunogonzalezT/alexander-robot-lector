# YOLO26 a NBG (.nb) con ST Edge AI Developer Cloud (plan A del detector en la NPU)

Escrito el 27 nov 2026. **Los nombres de los botones son de memoria:** la documentación de ST no cargó (timeout en wiki.st.com). Si en pantalla dicen otra cosa, sigue la idea de cada paso. Lo que cuenta se verifica al final en la placa con `probar_nb.py`.

## Pasos
1. Entra a **https://stedgeai-dc.st.com**, presiona **Start now** e inicia sesión con tu cuenta **myST**.
2. **Sube el modelo:** `vision_mascota/models/yolo26_320_qdq_int8_od_coco_80.onnx` (3.0 MB). Espera a que lo analice; debe mostrar entrada `[1, 3, 320, 320]` y salida `[1, 84, 2100]`.
3. **Plataforma:** elige **STM32 MPUs** (no MCUs) y, como destino, **STM32MP2** (STM32MP25x con NPU).
4. **Cuantización:** **sáltala**. El modelo ya es INT8 (QDQ); volver a cuantizar cambiaría las confianzas.
5. **Optimizar / generar:** acepta las opciones por defecto para la NPU del MP2. Si pregunta por el formato, pide **NBG** (o "STM32MP2 NPU").
6. **Benchmark (si aparece):** elige una **STM32MP257F** de la granja de placas (EV1 o DK). Antes de bajar nada, **toma captura** de:
   - el tiempo de inferencia;
   - el reparto por unidad: cuánto corre en **NPU**, en **GPU** y en **CPU**.
7. **Descarga** el modelo optimizado. Debe ser un archivo **`.nb`** (puede venir dentro de un `.zip`). Guárdalo en `~/Descargas/`. **No necesitas** el `.c`, el `.h` ni el código de la aplicación.

## Qué vigilar
- **Riesgo medido en la laptop (27 nov):** el ONNX de ST tiene los pesos cuantizados **por canal** (204 de 207 `DequantizeLinear`) y capas de atención (4 `MatMul`, 2 `Softmax`). La NPU del MP2 rinde mejor por tensor, así que es probable que parte del modelo caiga en la GPU: revísalo en el reparto del paso 6.
- **Si la mayor parte cae en la GPU o la CPU** (por ejemplo, por una cuantización por canal), repite los pasos con `yolo26_256_qdq_int8_od_coco_80.onnx`. Si la herramienta ofrece **cuantización por tensor**, esa es la que mejor corre en la NPU del MP2; el modelo de pose que usamos es `_pt_` (por tensor).
- **Si da error al subir u optimizar,** copia el mensaje exacto: va a `decisiones_vision.md`.

## Después (lo corro yo, o tú en la laptop)
```bash
cd vision_mascota
scripts/validar_npu.sh ~/Descargas/<archivo>.nb      # ~15 min; la mp1 no debe estar grabando
```
El script:
- copia el `.nb` a la laptop y a `/home/root/npu_prueba/` de la mp1, sin tocar `vision_mascota` de la placa;
- muestra el motor, que debe ser `STAI_MPU_OVX_NPU_ENGINE`, y los ms;
- compara CPU contra NPU en los 1417 cuadros de P01 webcam;
- aplica la regla fija: ≥ 95 % de ventanas iguales en celular y en libro, y 0 falsas de celular en lectura.

**Límite: sábado 28 a las 13:00.** Si no pasa, el detector se queda en la CPU y se anota por qué.
