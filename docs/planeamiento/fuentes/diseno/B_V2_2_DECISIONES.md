# Decisiones V2.2: anomalías de Marbell, multa y las seis instancias (28-nov-2026)

Verifiqué tus tres hallazgos contra `Marbell_solucion.txt`. Los dos primeros **existen**:
- **CIF:** cuadro 6 = 1,450,000 con 7,250,000 HH y cuota 0.20. Los cuadros 11 y 12 aplican 2.00 por unidad de plástico (10 HH) y 3.00 por unidad de metal (15 HH): 760,000 + 795,000 = 1,555,000 sobre 380,000 + 265,000 unidades = 7,775,000 HH.
- **Incobrable:** el cuadro 18 suma 206,740 de incobrables al activo. El cuadro 16 no los resta de la utilidad.

Pero tu opción (b) tiene **dos errores de cálculo**:

1. **El signo de la sobreaplicación está al revés.** Si lo aplicado supera a lo incurrido, el ajuste **reduce** el costo de ventas y **aumenta** la utilidad: +, no −.
2. **El monto no es 105,000.** Eso supone que todo el CIF es fijo. El cuadro 6 separa fijo 1,084,300 (0.15/HH) y variable 365,700 (0.05/HH). Con presupuesto flexible, el variable a 7,775,000 HH es 388,750 = lo aplicado, así que no hay diferencia. El fijo aplicado es 0.15 × 7,775,000 = 1,166,250, contra 1,084,300 → **sobreaplicación de 81,950** (variación de volumen). Además, una parte de lo aplicado se queda en el inventario final de productos terminados (cuadro 14), no todo va al costo de ventas.

## Decisión 1 · N5: ni (a) ni (b) a secas. **Opción (c): conciliación exacta**
B calcula **lo contablemente correcto** y el oráculo se cumple con una **identidad de conciliación**:

> resultado correcto de B − ajustes por las anomalías declaradas = cifras del PDF, **al dólar**, mes por mes

Las anomalías declaradas son:
- **M-1:** CIF aplicado con la cuota presupuestada sin cerrar la sobreaplicación. Se calcula el monto exacto y cómo se reparte entre el costo de ventas y el inventario final.
- **M-2:** incobrable registrado como activo y no como gasto.

Así B no repite un error. El jurado ve que B **explica** al PDF y que nada queda sin explicar. Si la identidad no cierra al dólar, hay una tercera anomalía o un error de B: las dos cosas son hallazgos.

**Tu tarea en 3(a):** las cifras del PDF por cuadro y mes, el monto exacto de M-1 y M-2 (con el reparto entre inventario y costo de ventas) y las cifras «correctas» resultantes. Si para el reparto hace falta un supuesto (por ejemplo, el costo de ventas por promedio del cuadro 14), escríbelo.

## Decisión 2 · Multa
Marbell **no tiene multa por atraso**. La regla R4 (multa) se prueba con una instancia pequeña. En Marbell, la multa = 0 y debe salir 0.

## Decisión 3 · Las seis instancias
Apruebo tu tabla (a)–(f) tal como la propusiste, con tres condiciones:
1. Completa los datos que faltan; por ejemplo, en (b) los montos de venta y compra de cada período, y en (d) el precio, la demanda y la capacidad por actividad.
2. **Cada instancia debe tener un óptimo único** que se pueda verificar a mano en menos de una página. Si hay empate, cambia un dato para romperlo.
3. Agrega **(g) multa**: una OT que conviene entregar tarde porque la multa es menor que el margen que se pierde.

Tus datos quedan como compuerta de la otra IA: ella programa y debe reproducir tus óptimos.

## Ya puedes entregar todo
- Sección 2: MILP V2.2 completo, con una prueba mínima por bloque.
- Sección 3: (a) Marbell con la conciliación de la opción (c); (b) Superiora, ya verificado (aclara que 7.12 % es después de impuestos); (c) las instancias (a)–(g).
- Sección 4: la partición de líneas, como sección fija.
