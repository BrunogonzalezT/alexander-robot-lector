# Protocolo del observador (exp02, marcas con Enter)

Fijado el 25 nov 2026. Es el mismo para P01–P05 robot y para la prueba P06–P07. Léelo antes de cada sesión.

## Quién
- **Un observador**, que no es el participante. Se sienta en la terminal de `mascota_vivo --guion exp02`, lee en voz alta cada instrucción que aparece y **mira a la persona, no la pantalla**.
- No abre el visor (`--stream`) ni mira estados ni el robot. En exp02 la terminal no los imprime.

## Cuándo presionar Enter (8 veces por sesión)
Presiona en cuanto **lo ves**, no cuando lo anuncias. No anticipes.

| Paso | Enter cuando… |
|---|---|
| celular | el celular está **en la mano** y a la vista de la cámara |
| lectura_2 | el celular **ya no está en la mano** |
| mirando_fuera | la cara **dejó de apuntar** al libro |
| libro_en_manos | la cara **vuelve a apuntar** al libro |
| ausente | la cabeza **salió completa** del encuadre (o ya está de pie y se aleja) |
| lectura_3 | está **sentada con la cara en cuadro** |
| sin_libro | el libro está **cerrado y fuera** del lugar de lectura |
| lectura_4 | el libro está **abierto frente** a la persona |

En calibración y lectura_1 no se marca nada.

## Si te equivocas
- **Te adelantaste** (presionaste antes de que pasara): escribe `x` y Enter de inmediato. Eso anula tus marcas de ese paso. Luego presiona Enter cuando sí pase.
- **Presionaste dos veces:** no hagas nada; cuenta la primera.
- **Se te pasó o llegaste tarde:** no hagas nada. Sin marca, o con marca a más de 20 s del anuncio, cuenta el anuncio (lo más estricto).
- **La persona no hizo lo pedido** (no se levantó, no tomó el celular): escribe `# lo que pasó` y Enter. Es una nota, no una marca. Repítelo en `--notas` o en la bitácora **antes** de ver resultados.
- **Ctrl+C por error:** la sesión queda `interrumpida` y no vale. Muévela a `data/exp02/descartadas/` y graba otra vez (el archivo nuevo se llama `…_robot2fpsb`).

## Antes de empezar (30 s)
0. **Montaje (fijo desde el 27 nov 2026, para P06 y P07):** cámara a 50 cm (marcas de cinta en la mesa), 15 cm de altura, diagonal a 45°. En el paso del celular, recuérdale al participante que lo tenga **a la vista de la cámara**, como en P03 y P04 (a 55 cm, el celular de P05 no se detectó).
1. Pon la hora de la mp1 (`date -s`) y verifica que el stream de la cámara responde.
2. Ten el visor cerrado. En la mesa, solo el libro; el celular, fuera del cuadro hasta su paso.
3. Revisa que el participante y la sesión sean correctos (`P0n`, `robot2fps`). Es un id, no un nombre.
