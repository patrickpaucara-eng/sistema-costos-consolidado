# Propuesta de cierre del sistema A: Pedido, Costos y Planta (28-nov-2026)

Estado: **planteada, sin aprobar.** No se toca código hasta el visto bueno del dueño.
Queda fuera de alcance: «Aprendizaje» y «Futuro» (los revisa el dueño) y «Operación» (solo se deja diseñada, §5).

## 1. La tesis: una sola idea que pueda aceptar cada uno

> **El sistema calcula todo con un mismo mecanismo y muestra por qué confía en cada número.**

| Quién | Qué necesita ver | Cómo lo cumple la propuesta |
|---|---|---|
| **Tino (MCD/DBD)** | Todo es dato, nada está escondido en el código. Cada cifra se rastrea hasta el hecho. Un solo mecanismo para el costo real, el contable y el proyectado. | La cotización es una **orden estimada** que pasa por el mismo reparto P1–P7. Su fundamento sale del contrato de resultados. Al cerrarse, se compara lo estimado con lo real (R42). |
| **Oria (cátedra)** | Criterio de reparto directamente proporcional, demostrado por correlación (SEM 03). Criterio compuesto. Relevancia del 10 %. Escenarios de capacidad para el pedido especial (SEM 11). ABC contra tradicional (SEM 07 P10). | Cada actividad muestra su R, R², número de meses y nivel de evidencia. El precio cambia según el escenario de capacidad. La distorsión del tradicional (subvención cruzada) se prueba con el oráculo P10. |
| **Dueño / usuario** | Poco que escribir y una razón visible para confiar. | El cliente da lo que sabe. El sistema propone el resto y muestra una **ficha de fundamento** en lenguaje simple. |

## 2. La pieza común: la «ficha de fundamento» (la usan OT, Cotizador y B)

Lo que falta hoy no es el cálculo. Es **mostrarlo**. El sistema ya calcula estándares y tasas con método, pero ninguna pantalla lo explica:

- **Tasa de actividad** = costo de la actividad ÷ capacidad práctica. El ocio se separa (por ejemplo, PRU 160 de 200 h).
- **Estándar de material:**
  - parte del valor del libro (`COMPONENTE.CMP_CAN_EST` y `CMP_MERMA`);
  - el sistema aprende la **mediana** de los meses reales y marca los atípicos con la MAD;
  - el valor aprendido se **aplica solo si** cambia ±20 % o menos **y** predice mejor que el del libro (error medio, mes a mes, fuera de muestra) (`aprendizaje.calibrar_mediana`).
- **Receta de familia** = mínimos cuadrados sobre la historia REAL (C37-5).

La ficha publica en el contrato, por cada número que usa una OT o una cotización:

| Campo | Ejemplo (SERVITEC, agosto 2025) |
|---|---|
| Qué es | Bobinado: S/ 17.27 por hora |
| De dónde sale | Costo de la actividad ÷ capacidad práctica (h) |
| Criterio y su prueba (Oria SEM 03) | Horas · R, R² y n meses · nivel: «sin datos suficientes» / «débil» / «sustentado» |
| Relevancia | % del costo de la orden; si pasa del 10 %, el criterio es obligatorio |
| Estándar de material | Libro 3.0 kg por traza · aprendido (mediana de los meses reales) · cuál se aplicó y por qué |
| Vigencia | Mes de origen y fecha de cálculo |

**Oráculo del método estadístico:** el caso **MINCUAD de Oria (SEM 03)**, con 24 meses. El sistema debe reproducir **R² = 0.9655** con horas máquina y **R² = 0.3019** con horas de MOD. Así la ficha queda validada con un caso del profesor y no con datos propios.

**Límite que hay que decir de frente:**
- SERVITEC es sintético: 8 meses generados con factores. Su R² será alto por construcción y **no es evidencia**.
- Frenosa tiene un solo mes real.

Por eso, en estos casos, la ficha dirá «sin datos suficientes» y el respaldo estadístico se demuestra con MINCUAD. Es lo honesto, y es la escalera de evidencia (M11).

## 3. Módulo «Pedido» cerrado

1. **Qué pide el cliente.** Familia y atributos que el cliente sabe. Si el libro no tiene familias, actividades y materiales a mano (hoy). El sistema convierte atributos → horas por actividad con la receta. Si el criterio compuesto correlaciona mejor que el simple, se usa el compuesto (Oria SEM 03, C43-5).
2. **Resultado: cotización por escenarios de capacidad** (C44, SEM 11):
   - Horas libres por actividad = capacidad práctica − horas comprometidas en las OT abiertas. Se comparan con las horas que pide el pedido.
   - **Hay ocio y es por única vez:** el **piso** es el costo variable más los fijos específicos.
   - **Pedido recurrente:** el **costo completo ABC** (sin ocio, según NIC 2).
   - **No hay capacidad:** además se suma el **margen sacrificado** (o el recargo por horas extra, cuando exista R35).
   - Se muestra la cifra del escenario elegido, con la otra como referencia, y el rango calculado con el error histórico.
   - Debajo va la **ficha de fundamento** de cada línea.
3. **Aceptar** → OT estimada (T09→T13). Pasa a B como **ticket comprometido** con su devengo y su caja. Al cerrarse, la diferencia entre lo estimado y lo real alimenta el aprendizaje.

También se arregla E52: sin familias, la cotización por actividades recorre los mismos tres pasos.

## 4. Módulo «Costos»

- **Órdenes:** cada OT muestra su ficha de fundamento (§2). Así se ve **cómo se calcularon el estándar y la tasa**, y no solo el monto.
- **Prueba de precisión ABC contra tradicional (C43-2):**
  - Primero con el **oráculo P10 de Oria** (tradicional TV19 135.51 frente a ABC 89.72; TV20 54.21 frente a 83.64), mostrando la **subvención cruzada** (quién queda sobrecosteado y quién subcosteado).
  - Luego con SERVITEC, presentado como demostración del mecanismo.
- **Planta del costo (E53):**
  - Hoy los gráficos de abajo (evolución, composición, relevancia, hallazgos) **no** cambian con el bloque elegido. Solo dependen de empresa, síntesis y período, aunque parecen enlazados.
  - Corrección: separar dos zonas con su título, «Explorar el costo (tu selección)» y «Resumen del mes (cambia con empresa, síntesis y período)».
  - Además, al elegir una **orden**, se resaltan su barra en «Composición» y sus hallazgos.
  - Principio de usabilidad (propio, no citado de Tino): cada elemento de la pantalla declara qué consulta responde. Nada parece interactivo si no lo es.

## 5. Módulo «Operación» (diseñado, sin construir)

**Por qué no se hizo cuando se pidió (responsabilidad de Claude):**
- Se priorizó que el cálculo fuera correcto: oráculo, auditoría S1–S9 y recíproco. Un formulario cómodo sobre costos sin verificar era peor.
- Se dio por bueno que el libro Excel bastaba como entrada para la MN 01.
- No se cuestionó el formulario en JSON que dejó Codex.

**Lo que sí existe:** el motor ya ejecuta **22 transacciones** con guardas y atomicidad:
- compra T14, consumo T15, T17, horas T18, merma T19, terminación T20;
- órdenes T09, T12, T13, y otras.

Solo falta la pantalla.

**Diseño (fiel a Tino):** un **formulario genérico** que se arma solo con la definición de cada transacción en el catálogo del libro (campos, tipos, listas). Nada de un formulario programado a mano por cada transacción. Una transacción nueva en el catálogo da un formulario nuevo sin tocar código. Además:
- el formulario muestra antes de grabar qué saldos cambiarán;
- al grabar, deja la traza.

## 6. Ruta más corta (congelamiento del código: 6-dic 18:00)

| Paso | Qué | Quién | Depende de | Prueba que lo cierra |
|---|---|---|---|---|
| R1 | Ficha de fundamento en el contrato (tasa, capacidad, criterio con R/R²/n/nivel, relevancia, estándar libro/aprendido/MAE) | Claude (es cálculo) | — | Reproduce MINCUAD (0.9655 / 0.3019); SERVITEC dice «sin datos suficientes» o «sintético» |
| R2 | La OT muestra la ficha | Codex | R1 | E2E: se abre la OT de rebobinado y se ve la tasa de Bobinado con su origen |
| R3 | Cotizador por escenarios + ficha + E52 | Codex (pantalla), Claude (horas libres en el contrato) | R1 | Los 5 casos de la guía dan el mismo costo; un caso sin capacidad suma el margen sacrificado |
| R4 | ABC contra tradicional con subvención cruzada | Claude o agente | — | Oráculo P10 (6 cifras de Oria) |
| R5 | Planta: dos zonas + resaltado de la orden (E53) | Codex | — | E2E: elegir una orden resalta su barra |
| R6 | Criterio compuesto (C43-5) | después del 6-dic si no alcanza | R1 | Solo se acepta si su R² supera al simple |

R1 y R4 pueden ir en paralelo. R2, R3 y R5 dependen de R1, salvo R5. Al cerrar R1–R5, los módulos **Pedido, Costos y Planta** quedan con su propia justificación a la vista, y solo quedan pendientes Aprendizaje y Futuro.

## 7. Lo que no se promete

- Que el sistema le gane hoy al pronóstico ingenuo en el total mensual (C41: no le gana; se informa tal cual).
- Que SERVITEC o Frenosa demuestren estadística: no tienen historia real suficiente.
- Las horas extra con recargo (R35): no hay datos.
