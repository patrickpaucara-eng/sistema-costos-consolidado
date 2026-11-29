# B (MN 02): respuesta a la crítica técnica y plan V2 (28-nov-2026)

**Origen:** crítica de DeepSeek al «PAQUETE B PRESUPUESTO» (10 secciones).
**Respuesta:** Claude revisó cada punto contra el código real de las piezas 1–4. El veredicto es: **la crítica tiene razón en casi todo.** Hay dos matices:
- Las restricciones del solver ya están escritas como balances en `calculadora.py`. El error está en el texto de `spec.py` y en el mapa, no en el código.
- El oráculo de dominancia (N8) sí se puede falsar si se formula bien.

Este documento reemplaza a `B_PLAN_DESARROLLO.md` donde se contradigan.

---

## Parte 1 · Veredicto punto por punto y decisión tomada

| § | Crítica | Veredicto | Decisión V2 |
|---|---|---|---|
| 1 | Marbell costea con tasa única por HH y MP estándar; B lee ABC. N5 y N8 no serían comparables | **Correcta** | **Un solo motor de costeo, dos configuraciones.** A ya calcula el tradicional como paquete de reglas (R4, `abc_vs_tradicional.py`, verificado con el caso P10 de Oria). Para el oráculo, A se configura con **una actividad «Planta» y criterio horas-hombre**, y B lee esa tasa por el mismo contrato. N8 compara dos decisiones con **el mismo costeo**. Se agrega como riesgo y como configuración explícita del caso |
| 2a | Un solo `monto` no sirve para descuento por pronto pago ni incobrables | **Correcta** | **Regla de partición:** una línea = un hecho económico. La venta va como INGRESO 100 (devengo en la venta, caja en el cobro). El descuento va como EGRESO financiero 4 % del contado (devengo y caja en el cobro). El incobrable va como EGRESO de 2 % del crédito, **sin caja** (`fecha_caja = null`). Se suma «sin caja» y «solo caja» (cobro de una cuenta por cobrar inicial: `fecha_devengo = null`) |
| 2b | El préstamo de 10 cuotas no cabe en un ticket con una sola fecha de pago | **Correcta** (en `spec.py`) | **Un ticket tiene N líneas.** El préstamo es un ticket. Sus líneas son: el desembolso (FINANCIAMIENTO, entrada), cada amortización (FINANCIAMIENTO, salida) y cada interés (EGRESO financiero). `deuda.py` genera el cronograma **como líneas**: no hay una tabla aparte |
| 2c | Faltan `actividad`, `producto` y `ticket` en la línea | `ticket` ya existe en `sintesis.CAMPOS`; `spec.py` está desactualizado. Lo demás es **correcto** | La línea V2 se define en la Parte 2 |
| 3 | Kardex, impuesto y balance no son «filtro + suma» | **Correcta** | **Se reconocen tres procesos con estado antes de la síntesis:** kardex a promedio ponderado → impuesto (línea calculada desde el resultado) → balance con saldos de apertura. La síntesis queda para los informes. Se agrega la clase **DEPRECIACION** (sin caja) |
| 4a | No se eligió la clase del modelo de optimización | **Correcta** | **Plan agregado por períodos mensuales (MILP).** La programación detallada de órdenes con secuencias **queda fuera** de la MN 02 y se declara así |
| 4b | «Material ≤ stock» y «pagos ≤ caja» como cotas | El código **ya usa balances** (`calculadora.py` R2: inicial + llegadas + compras − consumo ≥ 0; préstamo como variable). El texto de `spec.py` y el mapa están mal | Se corrigen `spec.py` y el mapa |
| 4c | Objetivo incompleto: inversiones, descuento contra nominal, antes o después de impuestos, dividendos | **Correcta** | El objetivo pasa a ser **la utilidad neta nominal después de impuestos del horizonte + el valor terminal de las inversiones** (VAN de sus flujos fuera del horizonte), sujeto a caja mínima. Los dividendos son política fija (parámetro), no se deciden. **Préstamos en múltiplos de 1,000 en ambos modos** (entero) |
| 5 | Faltan simulación (sem. 14), CPPC y período de recuperación | **Correcta** | Se agregan **N6b** (CPPC desde la estructura de Superiora, y período de recuperación) y **N11** (Monte Carlo sobre demanda y costo, reusando el estocástico de A). NIIF 16, impuesto diferido y FCD quedan **fuera del alcance**, por escrito |
| 6 | Al contrato A→B le faltan stock inicial, tasa con fijo/variable, tasas proyectadas y versión | **Correcta** | **C39 ampliado** (lo hace Claude): stock inicial valorizado del kardex; tasa por actividad (la ficha R1 ya publica tasa, base y capacidad); fijo/variable (`decidir.estructura`); tasas proyectadas (proyección de A); **versión = sello del resultado publicado** (B guarda la versión con la que leyó) |
| 6b | La fecha de entrega es dato de B, no de A | **Correcta** | La fecha de entrega vive en el **ticket de B**. A publica el código de la orden; el enlace es ese código. Se descarta `EST_FEC_ENT` en A |
| 7 | Estados inconsistentes, «disponible» no es estado, falta aprobar el plan, falta linaje | **Correcta** | Se definen en la Parte 2: versión del plan, aprobación en bloque, linaje y fórmula de disponible |
| 8 | Oráculos débiles (N2, N4/N5 solo totales, N8, N9) | **Correcta**, con un matiz en N8 | N2 se valida con valores. N4 y N5 se comparan **mes por mes (12 columnas)**. **N8:** la solución de política se carga como punto factible del modelo óptimo; si el óptimo da menos, es error del modelo, no hay «explicación». Se suma una instancia pequeña con óptimo calculado a mano. **N9:** las cifras esperadas se calculan a mano en Excel, como el oráculo SERVITEC de A |
| 9 | Tasa de impuesto 30 %; catálogo como dato; eventos 1:N; vocabulario; frontera del pedido; zona congelada; productos de Marbell | Correcta | 30 % como parámetro del caso Marbell. El catálogo SINTESIS pasa a ser una **hoja de PLAN.xlsx**. Un evento lleva una **lista de tickets afectados**. El pedido **nace en A** (cotizador) y llega a B como ticket comprometido; el evento «pedido entra» de B se elimina. **Zona congelada** = N períodos que no se reprograman (parámetro). **Marbell tiene 2 productos** (verificado: cuadro de inventarios con dos bloques) |

---

## Parte 2 · Modelo de datos V2

**LÍNEA (el átomo):**

| Campo | Regla |
|---|---|
| `ticket` | Obligatorio |
| `version_plan` | Obligatorio |
| `recurso` | Obligatorio |
| `actividad` | Opcional |
| `producto` | Opcional |
| `cantidad` | Opcional |
| `monto` | ≥ 0 |
| `fecha_devengo` | Fecha o null (solo caja) |
| `fecha_caja` | Fecha o null (sin caja) |
| `clase` | INGRESO, EGRESO, INVERSION, FINANCIAMIENTO, APORTE, DIVIDENDO, IMPUESTO o DEPRECIACION |
| `sentido` | Solo en FINANCIAMIENTO y APORTE |
| `estado` | Derivado del ticket |

- Al menos una de las dos fechas debe existir.
- DEPRECIACION exige `fecha_caja = null`.

**TICKET:**
- Campos: id, tipo (ORDEN, COMPRA, PRESTAMO, INVERSION, APORTE, DIVIDENDO, IMPUESTO, APERTURA), producto, cantidad, fecha de entrega, origen (A: código de orden), ticket de origen (linaje).
- **Estados del ticket:** propuesto → comprometido → en ejecución → terminado o cancelado.
- **Estado de la línea (derivado):**
  - programado: el ticket está propuesto;
  - comprometido: el ticket está comprometido o en ejecución y la línea todavía no ocurre;
  - ejecutado: el hecho real ya ocurrió.

**VERSIÓN DEL PLAN:**
- Campos: id, fecha, modo (política u óptimo), versión del contrato de A leída, estado (borrador, aprobada, reemplazada).
- **Aprobar** una versión pasa en bloque sus tickets de propuesto a comprometido.
- **Presupuesto maestro** = síntesis de la versión aprobada.
- **Reprogramar** crea una versión nueva. Los tickets nuevos apuntan a su ticket de origen. La versión anterior queda «reemplazada» y no se borra.

**APERTURA:** saldos iniciales como líneas del ticket APERTURA: caja, inventario de MP y PT (cantidad y valor), cuentas por cobrar, deuda y capital. El balance parte de ahí.

**Disponible** = presupuesto aprobado − comprometido − ejecutado, por recurso y período. Es una medida calculada, no un estado.

---

## Parte 3 · Orden de cálculo (pipeline)

1. Tickets → líneas de la versión.
2. **Kardex** a promedio ponderado, en orden por fecha. Valoriza el consumo y el inventario final.
3. **Estado de resultados devengado,** incluida la DEPRECIACION.
4. **Impuesto:** 30 % del resultado si es positivo. Genera la línea IMPUESTO (devengo en el período; caja según el calendario de pago).
5. **Caja,** con préstamo automático en el modo política o decidido por el optimizador en el modo óptimo.
6. **Balance:** apertura + movimientos. Control: activo = pasivo + patrimonio, cada mes.
7. **Síntesis** del catálogo (hoja de PLAN.xlsx) para los informes.

En el modo óptimo, los pasos 2–6 son restricciones lineales dentro del modelo MILP: el kardex como balance de unidades con costo promedio fijo por período, y el impuesto lineal sobre la utilidad, con una variable para la pérdida.

---

## Parte 4 · Plan V2 (en serie, cada pieza con su oráculo **mes por mes**)

| Paso | Pieza | Oráculo |
|---|---|---|
| N0 | Actualizar `spec.py`, `sintesis.py` y las pruebas a la línea V2. Las pruebas de las piezas 1–4 se adaptan, declarándolo | 61 pruebas en verde con el modelo V2 |
| N1 | Parámetros con vigencia | Cambiar el valor cierra el anterior; la consulta a una fecha devuelve el vigente |
| N2 | PLAN.xlsx + lector | **Los valores** de los cuadros 1–6 de Marbell, no solo que «cargue» |
| N3 | Modo política: producción, usos y compras | Cuadros 8–10, **12 meses × 2 productos** |
| N4 | Kardex + caja con préstamo automático | Cuadro 15 **mes por mes**; caja final 768,950; préstamos 38,000 / 228,000 / 80,000 / 109,000 |
| N5 | Resultado, impuesto y balance (pipeline) | Estado de resultados y balance **mensuales**; utilidad neta 1,258,843; balance 4,427,588 |
| N6 | Deuda (cronograma como líneas) y evaluación | Superiora: cuota 194,257; flujo neto del semestre 1 171,757; tabla completa |
| N6b | CPPC y período de recuperación | CPPC con la estructura deuda/acciones de Superiora (cálculo a mano en Excel) |
| N7 | Lector del contrato A (C39 ampliado) | SERVITEC 2025-08: tasas iguales a la ficha R1 (Pruebas 19.00 sobre capacidad 200; Bobinado 9,500 / 550 h) |
| N8 | Modo óptimo | (a) Instancia de 2 períodos × 1 producto con el óptimo calculado a mano. (b) Marbell: la solución de política es factible y el óptimo es ≥ (prueba de aprobado o fallido). (c) Todas las líneas pasan la validación V2 |
| N9 | Reprogramación con versión y linaje | Marbell con julio −20 %: cifras esperadas de agosto a diciembre, calculadas a mano |
| N10 | Integración + salida a Excel | Una corrida de la plantilla al Excel |
| N11 | Monte Carlo (sem. 14) | Con dispersión cero reproduce N5; con dispersión, P05 ≤ P50 ≤ P95 y la semilla da el mismo resultado |

**Fuera de alcance (por escrito):** programación detallada de órdenes con secuencia, NIIF 16, impuesto diferido, valorización FCD, reprogramación en tiempo real (solo reprogramación mensual con zona congelada).
