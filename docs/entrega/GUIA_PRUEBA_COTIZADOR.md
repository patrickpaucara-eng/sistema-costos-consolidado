# Guía de prueba del Cotizador (EXE final, empresa SERVITEC, período 2025-08)

**Preparación:** abre el EXE → Empresa «segundo» (SERVITEC), período `2025-08` → «Cargar». Pestaña **Cotizador**. SERVITEC no tiene familias (FAMILIA_PARAM), así que el paso 1 ya muestra «Cotizar por actividades y materiales», abierto, con las cantidades vacías.

**Tasas que usa (último mes calculado, ago-2025):** Desarmado S/ 17.27/h · Bobinado S/ 17.27/h · Pruebas S/ 19.00/h · Cobre S/ 42.909/kg. Margen objetivo por defecto 30 %.

**Cómo se usa:** elige tipo (Actividad/Material) → elige el nombre → escribe la cantidad → «Agregar a la lista» (una línea por clic) → repite → «Cotizar». El precio de mercado es opcional.

## Casos con resultado esperado

| # | Qué cargar | Precio | Debe dar |
|---|---|---|---|
| 1 | **2 rebobinados**: Desarmado 40 h, Bobinado 100 h, Pruebas 20 h, Cobre 29.4 kg | vacío | Costo **S/ 4,059.71** y aviso «sin precio de mercado: indícalo para ver objetivo y brecha» |
| 2 | Lo mismo que el 1 | 6000 | Costo 4,059.71 · objetivo **4,200.00** · brecha **−140.29** (el costo queda por debajo del objetivo: hay margen) |
| 3 | **1 rebobinado**: Desarmado 20, Bobinado 50, Pruebas 10, Cobre 14.7 | vacío | **S/ 2,029.85** (la mitad del caso 1) |
| 4 | Solo Bobinado 10 h | vacío | **S/ 172.73** |
| 5 | Desarmado 5 h + Pruebas 10 h | 1000 | Costo **S/ 276.36** · objetivo 700.00 · brecha −423.64 |

## Pruebas de uso (lo que arreglamos en E47–E51; verifica que ya no pasen)

1. **Una línea por «Agregar»:** agrega 4 líneas → la lista debe tener exactamente 4 (el cobre no se repite).
2. **Quitar y vaciar:** «Quitar» borra solo esa línea y el total se recalcula; «Vaciar lista» deja todo en blanco.
3. **Nombres, no códigos:** los desplegables deben decir «Bobinado (h) · BOB» y «Cobre (kg) · MAT_COBRE».
4. **Día 1 sin bloqueo:** puedes cotizar sin precio y sin pasar a otro paso.
5. **Cantidad vacía:** «Agregar» con la cantidad vacía no debe agregar nada.
6. **Cantidad 0 o negativa:** debe rechazarla o avisar, no sumar.

## Casos para romperlo (anota lo que pase como E52+)

- Cantidad enorme (p. ej. Bobinado 100000 h): ¿avisa que se sale de la capacidad o lo cotiza sin más? (hoy no hay aviso de extrapolación: pendiente C42-1).
- Mismo código dos veces (Bobinado 10 y luego Bobinado 5): ¿suma una línea o dos? El total debe ser el mismo (15 h = 259.09).
- Cotizar con la lista vacía: debe decir «Agrega al menos una línea…».
- Precio 0, precio negativo, texto: debe rechazar el negativo y el texto.
- Cambiar de período (2025-07) y volver a cotizar: las tasas deben cambiar (julio: Desarmado y Bobinado S/ 19/h, Pruebas S/ 23.75/h, cobre ≈ S/ 42/kg).
- Aceptar la cotización (si aparece el paso): debe crear una OT sin errores.

## Qué reportarme
Captura + qué esperabas + qué salió. Yo lo registro como E52+ y no corrijo hasta tener el lote.
